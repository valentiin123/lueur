#!/usr/bin/env python3
"""The cut keeps the draw order of coplanar overlapping triangles.

usage: test_village_parts.py [village.nvil] [--without-groups]
First the pair search against cases known by construction, then, given a cooked
file, a new cut and reordering of its meshes (water aside) from the order of the file: no pair may
change order. The flag cuts without groups and must fail (negative control).
"""
import sys

import numpy as np

import village_parts as vp


def known():
    flat = lambda x, y, z=0.0: [(x, y, z), (x + 1, y, z), (x, y + 1, z)]
    cases = [
        (flat(0.2, 0.2), True),           # same plane, overlapping
        (flat(0.2, 0.2, 0.0005), True),   # within 1 mm
        (flat(0.2, 0.2, 0.01), False),    # 1 cm above
        (flat(1.0, 0.0), False),          # touches at a corner
        ([(1, 0, 0), (1, 1, 0), (0, 1, 0)], False),  # shares an edge
        (flat(0.2, 0.2)[::-1], True),     # seen from the other side
    ]
    for other, expected in cases:
        found = len(vp.coplanar_pairs(np.float64([flat(0, 0), other]))) > 0
        assert found == expected, (other, expected)


def main():
    known()
    files = [a for a in sys.argv[1:] if not a.startswith("-")]
    if not files:
        print("known cases pass")
        return
    from cook_village import VERTEX
    search = vp.coplanar_pairs
    if "--without-groups" in sys.argv:
        vp.coplanar_pairs = lambda c: np.empty((0, 2), np.int64)
    sections = {t: d for t, d, _ in vp.read(files[0])}
    meshes = [sections[b"MESH"][i:i + vp.MESH.size] for i in range(0, len(sections[b"MESH"]), vp.MESH.size)]
    vertices = np.frombuffer(sections[b"VERT"], VERTEX)
    indices = bytearray(sections[b"INDX"])
    records = vp.add_parts(meshes, vertices, indices)
    pairs = flipped = 0
    for m in range(len(meshes)):
        first, n, offset, count, size, material, *box = vp.MESH.unpack(meshes[m])
        if material == vp.WATER:
            continue
        kind = "<u2" if size == 2 else "<u4"
        old = np.frombuffer(sections[b"INDX"][offset:offset + count * size], kind).reshape(-1, 3)
        new = np.frombuffer(bytes(indices[offset:offset + count * size]), kind).reshape(-1, 3)
        where = {}
        for j, t in enumerate(new.tolist()):
            where.setdefault(tuple(t), []).append(j)
        position = np.array([where[tuple(t)].pop(0) for t in old.tolist()])
        low, high = np.array(box[:3]), np.array(box[3:])
        p = low + vertices["position"][first:first + n, :3] / 65535 * (high - low)
        i, j = search(p[old]).T
        pairs += len(i)
        flipped += int(np.sum((i < j) != (position[i] < position[j])))
    sizes = [vp.PART.unpack(r)[2] // 3 for r in records]
    print(f"{len(records)} parts (largest {max(sizes)}), {pairs} coplanar pairs found, {flipped} flipped")
    sys.exit(1 if flipped else 0)


if __name__ == "__main__":
    main()
