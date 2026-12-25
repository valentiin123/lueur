#!/usr/bin/env python3
"""Cuts the large meshes of a cooked village into spatial parts.

usage: village_parts.py <in.nvil> <out.nvil>   (cook_village.py calls `add_parts`)

Only the order of the triangles inside a mesh changes: vertices, quantization
and the mesh table stay as they are. A new section `PART` lists, per cut mesh,
runs of the index buffer with their box in mesh space.
"""
import struct
import sys
from pathlib import Path

import numpy as np

# Largest part, in triangles (chosen in docs/tech/optim-sommets.md).
LIMIT = 512
WATER = 2
MESH = struct.Struct("<6I6f")   # first vertex, vertices, index byte offset, indices, bytes per index, material, box
PART = struct.Struct("<3I6f")   # mesh, first index (within the mesh), indices, box


def split(centres, ids, limit, out):
    """Median cuts along the longest side; triangles keep their order in a part."""
    if len(ids) <= limit:
        out.append(np.sort(ids))
        return
    c = centres[ids]
    axis = np.argmax(c.max(0) - c.min(0))
    order = ids[np.argsort(c[:, axis], kind="stable")]
    half = len(order) // 2
    split(centres, order[:half], limit, out)
    split(centres, order[half:], limit, out)


def add_parts(meshes, vertices, indices, limit=LIMIT):
    """`meshes`: MESH records, `vertices`: the cooked vertex array, `indices`:
    a bytearray, reordered in place. Returns the PART records."""
    records = []
    for m, raw in enumerate(meshes):
        first, n, offset, count, size, material, *box = MESH.unpack(raw)
        # Water blends: its order shows, and it is small.
        if material == WATER or count // 3 <= limit:
            continue
        low, high = np.float32(box[:3]), np.float32(box[3:])
        # The positions exactly as the shader unpacks them.
        p = low + vertices["position"][first:first + n, :3].astype(np.float32) / np.float32(65535) * (high - low)
        kind = "<u2" if size == 2 else "<u4"
        tris = np.frombuffer(bytes(indices[offset:offset + count * size]), kind).reshape(-1, 3)
        corners = p[tris]
        parts = []
        split(corners.mean(1), np.arange(len(tris)), limit, parts)
        indices[offset:offset + count * size] = tris[np.concatenate(parts)].tobytes()
        at = 0
        for ids in parts:
            c = corners[ids].reshape(-1, 3)
            records.append(PART.pack(m, at, len(ids) * 3, *c.min(0), *c.max(0)))
            at += len(ids) * 3
    return records


def read(path):
    data = Path(path).read_bytes()
    assert data[:4] == b"NVIL"
    sections = []
    for k in range(struct.unpack_from("<I", data, 8)[0]):
        tag, at, length, count = struct.unpack_from("<4s3I", data, 12 + 16 * k)
        sections.append((tag, data[at:at + length], count))
    return sections


def write(path, sections):
    header = 12 + 16 * len(sections)
    table, body = b"", bytearray()
    for tag, data, count in sections:
        body += b"\0" * (-(header + len(body)) % 16)
        table += struct.pack("<4s3I", tag, header + len(body), len(data), count)
        body += data
    Path(path).write_bytes(struct.pack("<4s2I", b"NVIL", 1, len(sections)) + table + body)


def main():
    from cook_village import VERTEX
    limit = int(sys.argv[3]) if len(sys.argv) > 3 else LIMIT
    sections = {t: (d, c) for t, d, c in read(sys.argv[1])}
    assert b"PART" not in sections, "already cut"
    meshes = [sections[b"MESH"][0][i:i + MESH.size] for i in range(0, len(sections[b"MESH"][0]), MESH.size)]
    indices = bytearray(sections[b"INDX"][0])
    records = add_parts(meshes, np.frombuffer(sections[b"VERT"][0], VERTEX), indices, limit)
    sections[b"INDX"] = (bytes(indices), sections[b"INDX"][1])
    sections[b"PART"] = (b"".join(records), len(records))
    write(sys.argv[2], [(t, *v) for t, v in sections.items()])
    print(len(records), "parts")


if __name__ == "__main__":
    main()
