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


def coplanar_pairs(c, tolerance=0.001):
    """Pairs of triangles (n, 3, 3) in the same plane whose areas overlap: at
    equal depth, the one drawn first shows."""
    normal = np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0])
    length = np.linalg.norm(normal, axis=1)
    flat = np.flatnonzero(length > 1e-7)
    normal[flat] /= length[flat, None]
    low, high = c.min(1) - tolerance, c.max(1) + tolerance
    if len(flat) < 2:
        return np.empty((0, 2), np.int64)
    size = max(float(np.median((high - low)[flat].max(1))), 0.05)
    first = np.floor(low[flat] / size).astype(np.int64)
    span = np.floor(high[flat] / size).astype(np.int64) - first + 1
    # One entry per (triangle, cell it touches).
    count = span.prod(1)
    tri = np.repeat(np.arange(len(flat)), count)
    k = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
    cell = np.empty((len(k), 3), np.int64)
    for axis in (2, 1, 0):
        cell[:, axis] = first[tri, axis] + k % span[tri, axis]
        k = k // span[tri, axis]
    order = np.lexsort(cell.T)
    cell, tri = cell[order], flat[tri[order]]
    starts = np.flatnonzero(np.r_[True, np.any(cell[1:] != cell[:-1], axis=1), True])
    found, batch, held = [], [], 0

    def test():
        i, j = np.concatenate(batch, axis=1)
        keep = np.all((low[i] <= high[j]) & (low[j] <= high[i]), axis=1)
        keep &= np.abs(np.einsum("ij,ij->i", normal[i], normal[j])) > 0.99
        i, j = i[keep], j[keep]
        near = np.abs(np.einsum("ikj,ij->ik", c[j] - c[i, :1], normal[i])).max(1) <= tolerance
        i, j = i[near], j[near]
        # Separating axes in the plane: touching edges do not count.
        for of_second in (False, True):
            for e in range(3):
                t = j if of_second else i
                side = np.cross(normal[t], c[t, (e + 1) % 3] - c[t, e])
                side /= np.maximum(np.linalg.norm(side, axis=1), 1e-12)[:, None]
                a = np.einsum("ikj,ij->ik", c[i] - c[t, e][:, None], side)
                b = np.einsum("ikj,ij->ik", c[j] - c[t, e][:, None], side)
                cross = (a.max(1) > b.min(1) + 1e-4) & (b.max(1) > a.min(1) + 1e-4)
                i, j = i[cross], j[cross]
        found.append(np.stack([i, j], 1))

    sizes = np.diff(starts)
    # All the cells of one size at once.
    for n in np.unique(sizes[sizes > 1]).tolist():
        x, y = np.triu_indices(n, 1)
        cells = starts[:-1][sizes == n]
        step = max(1, 1_000_000 // len(x))
        for at in range(0, len(cells), step):
            base = cells[at:at + step, None]
            batch.append(np.stack([tri[base + x].ravel(), tri[base + y].ravel()]))
            held += batch[-1].shape[1]
            if held > 1_000_000:
                test()
                batch, held = [], 0
    if batch:
        test()
    return np.concatenate(found) if found else np.empty((0, 2), np.int64)


def groups(count, pairs):
    """Union-find: the lowest triangle of the group of each triangle."""
    parent = list(range(count))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i, j in np.unique(pairs, axis=0).tolist():
        a, b = root(i), root(j)
        if a != b:
            parent[max(a, b)] = min(a, b)
    return np.array([root(i) for i in range(count)])


def split(centres, group, ids, limit, out):
    """Median cuts along the longest side, never inside a group (its centres
    are equal); triangles keep their order in a part."""
    if len(ids) > limit:
        c = centres[ids]
        axis = np.argmax(c.max(0) - c.min(0))
        order = ids[np.lexsort((group[ids], c[:, axis]))]
        cuts = np.flatnonzero(group[order][1:] != group[order][:-1]) + 1
        if len(cuts):
            half = cuts[np.argmin(np.abs(cuts - len(order) // 2))]
            split(centres, group, order[:half], limit, out)
            split(centres, group, order[half:], limit, out)
            return
    out.append(np.sort(ids))


def cache_order(tris, group, vertices):
    """`tris` reordered for the GPU's vertex reuse. A coplanar group keeps its
    own order, in the places the reordering gave to its triangles."""
    import meshoptimizer  # here: other cooks import this module without it
    flat = tris.ravel().astype(np.uint32)
    out = np.empty_like(flat)
    meshoptimizer.optimize_vertex_cache(out, flat, len(flat), vertices)
    places = {}
    for i, t in enumerate(tris.tolist()):
        places.setdefault(tuple(t), []).append(i)
    order = np.array([places[tuple(t)].pop(0) for t in out.reshape(-1, 3).tolist()])
    _, label, size = np.unique(group, return_inverse=True, return_counts=True)
    for g in np.flatnonzero(size > 1):
        at = np.flatnonzero(label[order] == g)
        order[at] = np.sort(order[at])
    return tris[order]


def add_parts(meshes, vertices, indices, limit=LIMIT):
    """`meshes`: MESH records, `vertices`: the cooked vertex array, `indices`:
    a bytearray, reordered in place. Returns the PART records."""
    records = []
    for m, raw in enumerate(meshes):
        first, n, offset, count, size, material, *box = MESH.unpack(raw)
        # Water blends: its order shows, and it is small.
        if material == WATER:
            continue
        low, high = np.float32(box[:3]), np.float32(box[3:])
        # The positions exactly as the shader unpacks them.
        p = low + vertices["position"][first:first + n, :3].astype(np.float32) / np.float32(65535) * (high - low)
        kind = "<u2" if size == 2 else "<u4"
        tris = np.frombuffer(bytes(indices[offset:offset + count * size]), kind).reshape(-1, 3)
        corners = p[tris]
        parts = []
        group = groups(len(tris), coplanar_pairs(corners.astype(np.float64)))
        if len(tris) <= limit:
            indices[offset:offset + count * size] = cache_order(tris, group, n).tobytes()
            continue
        # A group goes where its mean centre is.
        total = np.zeros((len(tris), 3))
        np.add.at(total, group, corners.mean(1))
        centres = total[group] / np.bincount(group, minlength=len(tris))[group, None]
        split(centres, group, np.arange(len(tris)), limit, parts)
        ordered = [cache_order(tris[ids], group[ids], n) for ids in parts]
        indices[offset:offset + count * size] = np.concatenate(ordered).tobytes()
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
