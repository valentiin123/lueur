#!/usr/bin/env python3
"""Lossless packing of the cooked files (`.nnat`, `.nvil`, `.nchr`), in place.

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
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

MAGIC = b"NPK1"
# The same, followed by the CRC-32 of everything before it (characters).
CHECKED = b"NPK2"
PLAIN, VERTICES, INDICES, STORED, SKINNED = 0, 1, 2, 3, 4
# Vertex of characters.nchr (`cook_characters.vertices`).
SKIN = 24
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
            top = np.maximum.accumulate(np.concatenate([[-1], result[:-1]])) + 1
            # Vertices not numbered in first-use order (characters): one by one.
            if np.any((top - result) & mask != values):
                top = 0
                for k, code in enumerate(values.tolist()):
                    result[k] = index = (top - code) & mask
                    top = max(top, index + 1)
        else:
            top = np.maximum.accumulate(np.concatenate([[-1], values[:-1]])) + 1
            result = (top - values) & mask
        out[offset:offset + count * width] = result.astype(f"<u{width}").tobytes()
    return bytes(out) if back else planes(bytes(out), 2)


def skin_filter(data, back=False):
    """24 byte skinned vertices: u16 zigzag differences for the position and the
    uv, byte differences for the rest, then byte planes. What is left after the
    last whole vertex (padding) is kept as it is."""
    n = len(data) // SKIN
    whole = n * SKIN
    a = np.frombuffer(planes(data[:whole], SKIN, True) if back else data[:whole], "u1").reshape(n, SKIN)
    out = np.empty_like(a)
    words = np.concatenate([a[:, :6], a[:, 20:]], 1).view("<u2").astype(np.int64)
    if back:
        words = np.cumsum((words >> 1) ^ -(words & 1), axis=0)
        out[:, 6:20] = np.cumsum(a[:, 6:20], axis=0, dtype=np.uint8)
    else:
        d = np.diff(words, axis=0, prepend=0).astype("<i2").astype(np.int64)
        words = (d << 1) ^ (d >> 15)
        out[:, 6:20] = np.diff(a[:, 6:20], axis=0, prepend=np.uint8(0))
    both = words.astype("<u2").view("u1").reshape(n, 10)
    out[:, :6], out[:, 20:] = both[:, :6], both[:, 6:]
    return (out.tobytes() if back else planes(out.tobytes(), SKIN)) + data[whole:]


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


def cuts(raw):
    """Offsets where a plain segment must end: around what the engine reads
    before the rest (table or JSON header, texture headers) and around what it
    writes elsewhere, so that no segment is decoded twice at loading."""
    if raw[:4] == b"NNAT":
        length = struct.unpack_from("<I", raw, 4)[0]
        header = json.loads(raw[8:8 + length])
        base = (8 + length + 15) // 16 * 16
        at = {8 + length}
        for span in header["textures"].values():
            at |= {base + span["offset"], base + span["offset"] + 24, base + span["offset"] + span["size"]}
        return at
    count = struct.unpack_from("<I", raw, 8)[0]
    at = {12 + 16 * count}
    for i in range(count):
        tag, offset, size, _ = struct.unpack_from("<4s3I", raw, 12 + 16 * i)
        if tag in (b"TALB", b"TNRM", b"TFOL", b"TORM"):
            at |= {offset, offset + 24, offset + size}
    return at


def skinned_layout(raw):
    """(end of the header and models, end of the geometry, (vertex offset,
    index offset, index count) of each part, texture offsets) of a `.nchr`."""
    version, models, textures, start, size = struct.unpack_from("<5I", raw, 4)
    assert version == 1
    at = 24 + 4 * textures
    parts = []

    def u32():
        nonlocal at
        at += 4
        return struct.unpack_from("<I", raw, at - 4)[0]

    for _ in range(models):
        at += 16 + 4 + 12 + 24  # name, role, height and speeds, bounds
        bones = u32()
        at += bones * (32 + 4 + 24)
        for _ in range(u32()):
            at += 16
            frames, moving = u32(), u32()
            at += 4 + (moving + 3) // 4 * 4 + frames * bones * 8 + frames * moving * 12
        for _ in range(u32()):
            for _ in range(u32()):
                parts.append(struct.unpack_from("<3I", raw, at))
                at += 24
    assert at <= start
    return start, start + size, sorted(parts), struct.unpack_from(f"<{textures}I", raw, 24)


def pack(raw, step_plain=CHUNK // 4):
    """A `.nvil` or `.nnat` must already be in first-use order (`reorder`)."""
    if raw[:4] == b"NCHR":
        return pack_skinned(raw, step_plain)
    (v_at, v_size), (i_at, i_size), meshes = layout(raw)
    segments = []  # (offset, length, filter, runs)

    bounds = sorted(cuts(raw))

    def plain(start, end):
        segments.extend(plain_segments(start, end, bounds, step_plain))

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
    return seal(raw, segments)


def plain_segments(start, end, bounds, step):
    edges = [start, *(c for c in bounds if start < c < end), end]
    return [(a, min(step, high - a), PLAIN, [])
            for low, high in zip(edges, edges[1:]) for a in range(low, high, step)]


def pack_skinned(raw, step_plain):
    """Nothing is renumbered: the decoded file is the cooked one, byte for byte.
    Each span of vertices or of indices gives a segment (with the padding up to
    the next one). Parts may share a span, or the first bytes of it."""
    start, end, parts, textures = skinned_layout(raw)
    bounds = sorted({24, *textures, *(t + 24 for t in textures)})
    segments = plain_segments(0, start, bounds, step_plain)
    spans = {}                                  # offset -> index count, 0 for vertices
    for vertices, indices, count in parts:
        assert spans.setdefault(vertices, 0) == 0
        assert spans.get(indices) != 0
        spans[indices] = max(count, spans.get(indices, 0))
    offsets = sorted(spans) + [end - start]
    assert not parts or offsets[0] == 0
    for at, following in zip(offsets, offsets[1:]):
        count = spans[at]
        assert at + 2 * count <= following
        kind, runs = (INDICES, [(0, count, 2)]) if count else (SKINNED, [])
        segments.append((start + at, following - at, kind, runs))
    segments += plain_segments(end if parts else start, len(raw), bounds, step_plain)
    return seal(raw, segments, CHECKED)


def seal(raw, segments, magic=MAGIC):
    def encode(segment):
        offset, length, kind, runs = segment
        data = raw[offset:offset + length]
        if kind == VERTICES:
            data = vertex_filter(data)
        elif kind == INDICES:
            data = index_filter(data, runs)
        elif kind == SKINNED:
            data = skin_filter(data)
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
    packed = magic + struct.pack("<IQ", len(segments), len(raw)) + table + body
    return packed + struct.pack("<I", zlib.crc32(packed)) if magic == CHECKED else packed


def unpack(data):
    """Reference decoder; anything not packed is returned as it is."""
    if data[:4] == CHECKED:
        assert len(data) >= 20 and zlib.crc32(data[:-4]) == struct.unpack("<I", data[-4:])[0], "damaged file"
        data = data[:-4]
    elif data[:4] != MAGIC:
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
        elif kind == SKINNED:
            part = skin_filter(part, True)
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


def skinned_sample():
    """Small `.nchr`: one model without bones, two parts, one texture."""
    noise = b"".join(hashlib.sha256(bytes([i, 1])).digest() for i in range(64))
    geometry, parts = bytearray(), b""
    for vertices, indices in ((23, [0, 1, 2, 2, 1, 3, 22, 4, 5]), (40, [0, 1, 2, 39, 2, 1]), (8, [0, 5, 1, 2, 1, 3])):
        v = len(geometry)
        geometry += noise[:vertices * SKIN]
        geometry += b"\0" * (-len(geometry) % 16)
        i = len(geometry)
        geometry += np.array(indices, "<u2").tobytes()
        geometry += b"\0" * (-len(geometry) % 16)
        parts += struct.pack("<IIIiIf", v, i, len(indices), 0, 0, 0.5)
    model = (b"hero".ljust(16, b"\0") + struct.pack("<I9f", 0, 1, 1, 1, 0, 0, 0, 1, 1, 1)
             + struct.pack("<4I", 0, 0, 1, 3) + parts)
    head = 28 + len(model)
    start = head + -head % 16
    texture = struct.pack("<6I", 6, 6, 1, 1, 6, 0) + noise[:16]
    return (b"NCHR" + struct.pack("<6I", 1, 1, 1, start, len(geometry), start + len(geometry)) + model
            + b"\0" * (start - head) + geometry + texture + b"\0" * 8)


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
    Path(folder, "skin.raw").write_bytes(skinned_sample())
    Path(folder, "skin.npk").write_bytes(pack(skinned_sample(), 256))
    Path(folder, "pack.raw").write_bytes(raw)
    Path(folder, "pack.npk").write_bytes(pack(raw, 256))


def layer_bytes(raw, at):
    """(header, layers) of a texture array written by `cook_village.texture`."""
    width, height, count, levels, block, _ = header = struct.unpack_from("<6I", raw, at)
    size = sum((max(width >> l, 1) + block - 1) // block * ((max(height >> l, 1) + block - 1) // block) * 16
               for l in range(levels))
    return header, [raw[at + 24 + i * size:at + 24 + (i + 1) * size] for i in range(count)]


def share_layers(raw):
    """Removes repeated texture layers of a `.nnat`; same ASTC bytes for every
    vertex. A layer equal to an earlier one in albedo, normal and orm goes, and
    its vertices are renumbered; an orm layer repeated alone is kept once, and
    `ormLayers` of the header gives the orm layer of each layer. Anything else
    (or a file already done) is returned as it is."""
    if raw[:4] != b"NNAT":
        return raw
    length = struct.unpack_from("<I", raw, 4)[0]
    header = json.loads(raw[8:8 + length])
    if "ormLayers" in header:
        return raw
    base = (8 + length + 15) // 16 * 16
    blobs = {}
    for name, span in [*header["textures"].items(), ("vertices", header["vertices"]), ("indices", header["indices"])]:
        blobs[name] = raw[base + span["offset"]:base + span["offset"] + span["size"]]
    vertices = bytearray(blobs["vertices"])
    firsts = [m["vertex"] for m in header["meshes"]] + [len(vertices) // STRIDE]
    header["ormLayers"] = {}
    # The order of `ARRAYS` in cook_nature.py: `array` of a mesh.
    for number, array in enumerate(["opaque_1024", "opaque_512", "cutout_1024", "cutout_512"]):
        names = [f"{array}_{kind}" for kind in ("albedo", "normal", "orm")]
        if not all(n in blobs for n in names):
            continue
        read = [layer_bytes(blobs[n], 0) for n in names]
        layers = list(zip(*(r[1] for r in read)))
        first = {}
        same = [first.setdefault(layer, i) for i, layer in enumerate(layers)]
        kept = sorted(first.values())
        remap = np.array([kept.index(j) for j in same], "u1")
        orm = {}
        table = [orm.setdefault(layers[i][2], len(orm)) for i in kept]
        for name, (head, _), body in zip(names, read, [[layers[i][0] for i in kept],
                                                      [layers[i][1] for i in kept], list(orm)]):
            blobs[name] = struct.pack("<6I", *head[:2], len(body), *head[3:]) + b"".join(body)
        if table != list(range(len(table))):
            header["ormLayers"][array] = table
        if len(kept) < len(layers):
            for i, mesh in enumerate(header["meshes"]):
                if mesh["array"] == number:
                    a = np.frombuffer(vertices, "u1", (firsts[i + 1] - firsts[i]) * STRIDE,
                                      firsts[i] * STRIDE).reshape(-1, STRIDE)
                    a[:, 24] = remap[a[:, 24]]
    blobs["vertices"] = bytes(vertices)
    blob = bytearray()

    def put(data):
        blob.extend(b"\0" * (-len(blob) % 16))
        offset = len(blob)
        blob.extend(data)
        return {"offset": offset, "size": len(data)}

    header["textures"] = {name: put(blobs[name]) for name in header["textures"]}
    header["vertices"], header["indices"] = put(blobs["vertices"]), put(blobs["indices"])
    text = json.dumps(header).encode()
    start = 8 + len(text)
    return struct.pack("<4sI", b"NNAT", len(text)) + text + b"\0" * (-start % 16) + bytes(blob)


def check_layers(raw, shared):
    """Raises unless every vertex of every mesh reads the same three layers."""
    files = []
    for data in (raw, shared):
        length = struct.unpack_from("<I", data, 4)[0]
        header = json.loads(data[8:8 + length])
        base = (8 + length + 15) // 16 * 16
        at = base + header["vertices"]["offset"]
        v = np.frombuffer(data, "u1", header["vertices"]["size"], at).reshape(-1, STRIDE)
        i = data[base + header["indices"]["offset"]:][:header["indices"]["size"]]
        textures = {n: layer_bytes(data, base + s["offset"]) for n, s in header["textures"].items()}
        files.append((header, v, i, textures))
    (old, v0, i0, t0), (new, v1, i1, t1) = files
    assert old["meshes"] == new["meshes"] and old["kits"] == new["kits"] and i0 == i1
    others = [k for k in range(STRIDE) if k != 24]
    assert np.array_equal(v0[:, others], v1[:, others])
    arrays = ["opaque_1024", "opaque_512", "cutout_1024", "cutout_512"]
    for name in t0:
        if not name.startswith(tuple(arrays)):
            assert t0[name] == t1[name]
    firsts = [m["vertex"] for m in old["meshes"]] + [len(v0)]
    for i, mesh in enumerate(old["meshes"]):
        array = arrays[mesh["array"]]
        pairs = np.unique(np.stack([v0[firsts[i]:firsts[i + 1], 24], v1[firsts[i]:firsts[i + 1], 24]], 1), axis=0)
        for a, b in pairs.tolist():
            for kind in ("albedo", "normal", "orm"):
                (h0, l0), (h1, l1) = t0[f"{array}_{kind}"], t1[f"{array}_{kind}"]
                layer = new["ormLayers"].get(array, range(256))[b] if kind == "orm" else b
                assert h0[:2] + h0[3:] == h1[:2] + h1[3:] and l0[a] == l1[layer], (array, kind, a, b)


def pack_file(path):
    path = Path(path)
    cooked = unpack(path.read_bytes())
    raw = share_layers(cooked)
    if raw is not cooked:
        check_layers(cooked, raw)
    if raw[:4] == b"NCHR":
        ordered = raw
    else:
        ordered = reorder(raw)
        check(raw, ordered)
    packed = pack(ordered)
    assert unpack(packed) == ordered
    path.write_bytes(packed)
    print(f"{path.name}: {len(cooked) / 1e6:.1f} -> {len(packed) / 1e6:.1f} MB (lossless, checked)", flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "--sample":
        sample(sys.argv[2])
    elif sys.argv[1] == "--unpack":
        Path(sys.argv[3]).write_bytes(unpack(Path(sys.argv[2]).read_bytes()))
    else:
        for name in sys.argv[1:]:
            pack_file(name)
