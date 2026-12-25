#!/usr/bin/env python3
"""Lossless packing of the cooked files (`.nnat`, `.nvil`), in place.

usage: pack_assets.py <file>...            packs (and checks) each file
       pack_assets.py --unpack <in> <out>

The cooks call `pack_file`. Decoder of the engine: `core/src/pack.rs`, where
the format is described. Algorithm: `docs/tech/optim-suite.md`. Needs numpy and
the `zstd` command.
"""
import hashlib
import json
import struct
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

MAGIC = b"NPK1"
PLAIN, VERTICES, INDICES, STORED = 0, 1, 2, 3
# A segment that zstd shrinks by less than a tenth is stored as it is: decoding
# it would cost loading time for next to nothing (dense ASTC blocks).
WORTH = 0.9
STRIDE = 28
CHUNK = 4 << 20


def layout(raw):
    """(vertex span, index span, meshes) of a cooked file; a mesh is
    (first vertex, vertex count, byte offset in the indices, index count, width)."""
    if raw[:4] == b"NVIL":
        sections = {}
        for i in range(struct.unpack_from("<I", raw, 8)[0]):
            tag, offset, size, _ = struct.unpack_from("<4s3I", raw, 12 + 16 * i)
            sections[tag] = (offset, size)
        start, size = sections[b"MESH"]
        meshes = [struct.unpack_from("<5I", raw, at) for at in range(start, start + size, 48)]
        return sections[b"VERT"], sections[b"INDX"], meshes
    if raw[:4] == b"NNAT":
        length = struct.unpack_from("<I", raw, 4)[0]
        header = json.loads(raw[8:8 + length])
        base = (8 + length + 15) // 16 * 16
        vertices, indices = header["vertices"], header["indices"]
        firsts = [m["vertex"] for m in header["meshes"]] + [vertices["size"] // STRIDE]
        meshes = [(m["vertex"], firsts[i + 1] - m["vertex"], m["index"], m["count"], 4 if m["wide"] else 2)
                  for i, m in enumerate(header["meshes"])]
        return ((base + vertices["offset"], vertices["size"]),
                (base + indices["offset"], indices["size"]), meshes)
    raise ValueError("not a cooked file")


def reorder(raw):
    """Renumbers the vertices of each mesh in the order the triangles first use
    them. Every corner of every triangle keeps its 28 bytes."""
    (v_at, v_size), (i_at, _), meshes = layout(raw)
    out = bytearray(raw)
    vertices = np.frombuffer(raw, f"V{STRIDE}", v_size // STRIDE, v_at)
    end = 0
    for first, count, offset, n, width in sorted(meshes):
        assert first >= end, "meshes share vertices"
        end = first + count
        indices = np.frombuffer(raw, f"<u{width}", n, i_at + offset).astype(np.int64)
        used, at = np.unique(indices, return_index=True)
        order = used[np.argsort(at)]
        assert not len(order) or order[-1] < count and used[-1] < count
        order = np.concatenate([order, np.setdiff1d(np.arange(count), order)]).astype(np.int64)
        new = np.empty(count, np.int64)
        new[order] = np.arange(count)
        a = v_at + first * STRIDE
        out[a:a + count * STRIDE] = vertices[first:first + count][order].tobytes()
        a = i_at + offset
        out[a:a + n * width] = new[indices].astype(f"<u{width}").tobytes()
    return bytes(out)


def planes(data, width, back=False):
    whole = len(data) // width * width
    a = np.frombuffer(data, "u1", whole)
    a = a.reshape(width, -1).T if back else a.reshape(-1, width).T
    return a.tobytes() + data[whole:]


def vertex_filter(data, back=False):
    if back:
        data = planes(data, STRIDE, True)
    a = np.frombuffer(data, "u1").reshape(-1, STRIDE)
    out = np.empty_like(a)
    words = a[:, :12].copy().view("<u2")
    if back:
        z = words.astype(np.int64)
        out[:, :12] = np.cumsum((z >> 1) ^ -(z & 1), axis=0).astype("<u2").view("u1")
        out[:, 12:] = np.cumsum(a[:, 12:], axis=0, dtype=np.uint8)
        return out.tobytes()
    d = np.diff(words.astype(np.int64), axis=0, prepend=0).astype("<i2").astype(np.int64)
    out[:, :12] = ((d << 1) ^ (d >> 15)).astype("<u2").view("u1")
    out[:, 12:] = np.diff(a[:, 12:], axis=0, prepend=np.uint8(0))
    return planes(out.tobytes(), STRIDE)


def index_filter(data, runs, back=False):
    """Each index becomes `next - index`, `next` being one past the largest
    index met in its mesh: 0 for a new vertex, small for a recent one."""
    out = bytearray(planes(data, 2, True) if back else data)
    for offset, count, width in runs:
        values = np.frombuffer(out, f"<u{width}", count, offset).astype(np.int64)
        mask = (1 << 8 * width) - 1
        if back:
            # The largest index grows exactly on the codes equal to zero.
            fresh = np.cumsum(values == 0)
            result = (fresh - (values == 0) - values) & mask
        else:
            top = np.maximum.accumulate(np.concatenate([[-1], values[:-1]])) + 1
            result = (top - values) & mask
        out[offset:offset + count * width] = result.astype(f"<u{width}").tobytes()
    return bytes(out) if back else planes(bytes(out), 2)


def zstd(data, *args):
    return subprocess.run(["zstd", "-q", "-c", *args], input=data, capture_output=True, check=True).stdout


def index_segments(at, size, meshes, step):
    """The index section cut between two meshes, so that several cores decode
    it; runs are relative to their segment."""
    runs = sorted((m[2], m[3], m[4]) for m in meshes)
    start, taken = 0, []
    for i, (offset, count, width) in enumerate(runs):
        taken.append((offset - start, count, width))
        end = runs[i + 1][0] if i + 1 < len(runs) else size
        if end - start >= step or i + 1 == len(runs):
            yield at + start, end - start, INDICES, taken
            start, taken = end, []
    if not runs and size:
        yield at, size, INDICES, []


def pack(raw, step_plain=CHUNK // 4):
    """`raw` must already be in first-use order (`reorder`)."""
    (v_at, v_size), (i_at, i_size), meshes = layout(raw)
    segments = []  # (offset, length, filter, runs)

    def plain(start, end):
        for a in range(start, end, step_plain):
            segments.append((a, min(step_plain, end - a), PLAIN, []))

    done = 0
    for at, size, kind in sorted([(v_at, v_size, VERTICES), (i_at, i_size, INDICES)]):
        plain(done, at)
        if kind == VERTICES:
            step = CHUNK // STRIDE * STRIDE
            segments += [(a, min(step, at + size - a), VERTICES, []) for a in range(at, at + size, step)]
        else:
            segments += index_segments(at, size, meshes, step_plain)
        done = at + size
    plain(done, len(raw))

    def encode(segment):
        offset, length, kind, runs = segment
        data = raw[offset:offset + length]
        if kind == VERTICES:
            data = vertex_filter(data)
        elif kind == INDICES:
            data = index_filter(data, runs)
        frame = zstd(data, "-19")
        if kind == PLAIN and len(frame) > WORTH * length:
            return STORED, data
        return kind, frame

    with ThreadPoolExecutor() as pool:
        frames = list(pool.map(encode, segments))
    table, body = b"", b""
    for (offset, length, _, runs), (kind, frame) in zip(segments, frames):
        table += struct.pack("<Q4I", offset, length, len(frame), kind, len(runs))
        body += b"".join(struct.pack("<3I", *r) for r in runs) + frame
    return MAGIC + struct.pack("<IQ", len(segments), len(raw)) + table + body


def unpack(data):
    """Reference decoder; anything not packed is returned as it is."""
    if data[:4] != MAGIC:
        return data
    count, size = struct.unpack_from("<IQ", data, 4)
    out = bytearray(size)
    at = 16 + 24 * count
    for i in range(count):
        offset, length, stored, kind, n = struct.unpack_from("<Q4I", data, 16 + 24 * i)
        runs = [struct.unpack_from("<3I", data, at + 12 * k) for k in range(n)]
        at += 12 * n
        part = data[at:at + stored]
        if kind != STORED:
            part = zstd(part, "-d")
        at += stored
        if kind == VERTICES:
            part = vertex_filter(part, True)
        elif kind == INDICES:
            part = index_filter(part, runs, True)
        assert len(part) == length
        out[offset:offset + length] = part
    return bytes(out)


def check(raw, ordered):
    """Raises unless both files draw the same corners and agree elsewhere."""
    (v_at, v_size), (i_at, i_size), meshes = layout(raw)
    assert len(raw) == len(ordered) and layout(ordered) == layout(raw)
    at = 0
    for a, size in sorted([(v_at, v_size), (i_at, i_size)]):
        assert raw[at:a] == ordered[at:a], "bytes outside the meshes changed"
        at = a + size
    assert raw[at:] == ordered[at:]
    for first, count, offset, n, width in meshes:
        corners = [np.frombuffer(f, f"V{STRIDE}", count, v_at + first * STRIDE)
                   [np.frombuffer(f, f"<u{width}", n, i_at + offset)].tobytes() for f in (raw, ordered)]
        assert corners[0] == corners[1], "a triangle changed"


def sample(folder):
    """Small packed file and its decoded bytes, for the tests of the decoder."""
    a = np.arange(40 * STRIDE, dtype=np.uint32)
    vertices = ((a * a * 2654435761 >> 13) & 255).astype("u1").tobytes()
    indices = (np.array([0, 1, 2, 2, 1, 3, 19, 0, 4], "<u2").tobytes() + b"\0\0"
               + np.array([0, 1, 2, 3, 2, 1, 5, 19, 0], "<u4").tobytes())
    sections = [(b"MESH", struct.pack("<6I6f6I6f", 0, 20, 0, 9, 2, 0, *[0.0] * 6,
                                      20, 20, 20, 9, 4, 0, *[0.0] * 6)),
                (b"VERT", vertices), (b"INDX", indices), (b"REST", bytes(range(100)) * 3),
                # Does not compress: covers the segments stored as they are.
                (b"NOIS", b"".join(hashlib.sha256(bytes([i])).digest() for i in range(32)))]
    table, body = b"", b""
    for tag, data in sections:
        table += struct.pack("<4s3I", tag, 12 + 16 * len(sections) + len(body), len(data), 1)
        body += data
    raw = reorder(struct.pack("<4s2I", b"NVIL", 1, len(sections)) + table + body)
    Path(folder, "pack.raw").write_bytes(raw)
    Path(folder, "pack.npk").write_bytes(pack(raw, 256))


def pack_file(path):
    path = Path(path)
    raw = unpack(path.read_bytes())
    ordered = reorder(raw)
    check(raw, ordered)
    packed = pack(ordered)
    assert unpack(packed) == ordered
    path.write_bytes(packed)
    print(f"{path.name}: {len(raw) / 1e6:.1f} -> {len(packed) / 1e6:.1f} MB (lossless, checked)", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "--sample":
        sample(sys.argv[2])
    elif sys.argv[1] == "--unpack":
        Path(sys.argv[3]).write_bytes(unpack(Path(sys.argv[2]).read_bytes()))
    else:
        for name in sys.argv[1:]:
            pack_file(name)
