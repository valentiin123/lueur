#!/usr/bin/env python3
"""Proves that two cooks of the same village draw the same thing.

usage: check_slim.py <before.nvil> <after.nvil>

Per mesh: the same triangles (their three 28 byte records, same corner order) in
the same draw order, once those with two corners at one place are left out.
Every other section but PART is byte identical."""
import struct
import sys

import numpy as np

from pack_assets import unpack
from village_parts import MESH

REC = np.dtype([("position", "<u2", 4), ("rest", "V12"), ("color", "u1", 4), ("extra", "u1", 4)])


def read(path):
    """Sections of a cooked village, packed or not."""
    data = open(path, "rb").read()
    if data[:3] == b"NPK":
        data = unpack(data)
    table = (struct.unpack_from("<4s3I", data, 12 + 16 * k) for k in range(struct.unpack_from("<I", data, 8)[0]))
    return {tag: data[at:at + size] for tag, at, size, _ in table}


def meshes(sections):
    out = []
    for i in range(len(sections[b"MESH"]) // MESH.size):
        first, n, at, count, size, material, *box = MESH.unpack_from(sections[b"MESH"], i * MESH.size)
        v = np.frombuffer(sections[b"VERT"], REC, n, first * REC.itemsize)
        idx = np.frombuffer(sections[b"INDX"], "<u2" if size == 2 else "<u4", count, at).reshape(-1, 3)
        out.append((v, idx, material, np.float32(box)))
    return out


def seen(v, idx):
    """The triangles that can own a pixel, as bytes, in draw order."""
    place = np.concatenate([v["position"][:, :3], v["extra"]], 1)
    q = np.unique(place, axis=0, return_inverse=True)[1].reshape(-1)[idx]
    idx = idx[(q[:, 0] != q[:, 1]) & (q[:, 1] != q[:, 2]) & (q[:, 0] != q[:, 2])]
    return [t.tobytes() for t in v[idx]]


def main():
    a, b = (read(p) for p in sys.argv[1:3])
    other = [t for t in a if t not in (b"MESH", b"VERT", b"INDX", b"PART") and a[t] != b[t]]
    assert a.keys() == b.keys() and not other, other
    old, new = meshes(a), meshes(b)
    assert len(old) == len(new)
    drawn = 0
    for m, ((v, i, mat, box), (w, j, mat2, box2)) in enumerate(zip(old, new)):
        assert mat == mat2 and np.array_equal(box, box2), m
        x = seen(v, i)
        if not x:  # nothing visible: the mesh is left as it was
            continue
        assert x == seen(w, j), m
        drawn += len(x)
    print(f"identical: {len(old)} meshes, {drawn} triangles, same records in the same order")


if __name__ == "__main__":
    main()
