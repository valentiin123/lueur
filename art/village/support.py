"""What holds what: connected pieces, and whether they reach something that
stands. check.py reports what floats; a room drops it (a shelf whose wall made
way for the stair)."""
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

import jobs

CHUNK = 1 << 21     # points sampled and sorted at once
CHUNK_GB = 0.25     # what a thread takes for one chunk, or for one grid, at most


def drop_unsupported(mesh, floor, reach=0.05):
    """Removes from `mesh` the pieces that no chain of touching pieces links to
    the floor. Returns how many triangles went."""
    if not mesh.parts:
        return 0
    tris = np.concatenate([part[0][part[6].reshape(-1, 3)] for part in mesh.parts])
    comp = pieces(tris)
    ncomp = comp.max() + 1
    label, = link(tris, comp, ncomp, reach * 1.1, [(reach, None)])
    held = np.zeros(label.max() + 1, bool)
    held[label[comp[(tris[:, :, 1] < floor + 0.05).any(1)]]] = True
    keep = held[label][comp]
    at, kept = 0, []
    for part in mesh.parts:
        idx = part[6].reshape(-1, 3)
        mask = keep[at:at + len(idx)]
        at += len(idx)
        if mask.all():
            kept.append(part)
        elif mask.any():
            used, remap = np.unique(idx[mask], return_inverse=True)
            kept.append(tuple(a[used] for a in part[:6]) + (remap.reshape(-1, 3),))
    mesh.parts = kept
    return int((~keep).sum())


def row_keys(rows):
    """One integer per row of an (n, 3) integer array, in the rows' own order, so
    that unique() on them answers like unique(axis=0) without comparing records."""
    low = rows.min(0)
    wide = [int(w) for w in rows.max(0) - low + 1]
    assert wide[0] * wide[1] * wide[2] < 2 ** 63
    return ((rows[:, 0] - low[0]) * wide[1] + (rows[:, 1] - low[1])) * wide[2] + (rows[:, 2] - low[2])


def pieces(tris):
    """Connected component of every triangle (shared corners)."""
    key = np.round(tris.reshape(-1, 3) * 1000).astype(np.int64)
    _, ids = np.unique(row_keys(key), return_inverse=True)
    ids = ids.reshape(-1, 3)
    n = ids.max() + 1
    a, b = ids[:, [0, 0]].ravel(), ids[:, [1, 2]].ravel()
    _, label = connected_components(coo_matrix((np.ones(len(a)), (a, b)), (n, n)), directed=False)
    _, out = np.unique(label[ids[:, 0]], return_inverse=True)
    return out


def chunks(tris, spacing):
    """The points covering the surfaces, cut in chunks: (triangles, u, v)."""
    e = np.stack([tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0], tris[:, 2] - tris[:, 1]], 1)
    n = np.clip(np.ceil(np.linalg.norm(e, axis=2).max(1) / spacing), 1, 400).astype(int)
    for k in np.unique(n):
        sel = np.nonzero(n == k)[0]
        i, j = np.meshgrid(np.arange(k + 1), np.arange(k + 1))
        ok = i + j <= k
        u, v = i[ok] / k, j[ok] / k
        step = max(1, CHUNK // len(u))
        for at in range(0, len(sel), step):
            yield sel[at:at + step], u, v


def sample(tris, chunk):
    """The points of a chunk, with the triangle each comes from."""
    sel, u, v = chunk
    t = tris[sel]
    p = t[:, None, 0] + u[None, :, None] * (t[:, None, 1] - t[:, None, 0]) + v[None, :, None] * (t[:, None, 2] - t[:, None, 0])
    return p.reshape(-1, 3).astype(np.float32), np.repeat(sel, len(u))


def samples(tris, spacing):
    """All the points at once, with the triangle each comes from."""
    found = [sample(tris, chunk) for chunk in chunks(tris, spacing)]
    if not found:
        return np.zeros((0, 3), np.float32), np.zeros(0, int)
    return tuple(np.concatenate(x) for x in zip(*found))


class Voxels:
    """Which component has a point in which half voxel, one integer for both.
    The eight voxel grids, shifted by half a voxel, follow from the half voxels:
    floor(q) is h >> 1 and floor(q + 0.5) is (h + 1) >> 1, with h = floor(2 q)."""

    def __init__(self, low, high, ncomp, reach):
        self.reach, self.ncomp = reach, int(ncomp)
        self.low = (np.floor(low / reach * 2).astype(np.int64) - 4) & ~1  # even: see groups()
        self.wide = [int(w) for w in np.floor(high / reach * 2).astype(np.int64) + 5 - self.low]
        assert self.wide[0] * self.wide[1] * self.wide[2] * self.ncomp < 2 ** 63

    def keys(self, points, comp):
        q = points / self.reach
        key = np.zeros(len(q), np.int64)
        for a in range(3):
            column = q[:, a] * np.float64(2)  # exact
            np.floor(column, out=column)
            key *= self.wide[a]
            key += column.astype(np.int64)
            key -= self.low[a]
        key *= self.ncomp
        key += comp
        return _distinct(key[np.concatenate([[True], key[1:] != key[:-1]])] if len(key) else key)

    def groups(self, keys, pool):
        """Group of every component: same voxel in one of the eight grids. Per
        grid, sort "cell, component" integers: two neighbours in the same cell
        are an edge between their components."""
        ncomp = self.ncomp
        cell, comp = np.divmod(keys, ncomp)
        cell, z = np.divmod(cell, self.wide[2])
        x, y = np.divmod(cell, self.wide[1])
        wide = [w // 2 + 2 for w in self.wide]

        def edges(shift):
            key = (x + shift[0]) >> 1
            key *= wide[1]
            key += (y + shift[1]) >> 1
            key *= wide[2]
            key += (z + shift[2]) >> 1
            key *= ncomp
            key += comp
            key.sort()
            cell = key // ncomp
            near = np.flatnonzero((cell[1:] == cell[:-1]) & (key[1:] != key[:-1]))
            return _distinct((key[near] - cell[near] * ncomp) * ncomp + (key[near + 1] - cell[near + 1] * ncomp))

        shifts = [(i, j, k) for i in (0, 1) for j in (0, 1) for k in (0, 1)]
        pairs = _distinct(np.concatenate(list(pool.map(edges, shifts))))
        a, b = pairs // ncomp, pairs % ncomp
        _, label = connected_components(coo_matrix((np.ones(len(a), bool), (a, b)), (ncomp, ncomp)), directed=False)
        return label


def link(tris, comp, ncomp, spacing, views):
    """For each (reach, take) of `views`, the group of every component (`comp`,
    one per triangle): points `spacing` apart on the triangles (those of the
    mask `take` if there is one) that fall in the same voxel of side `reach`."""
    low, high = (tris.min((0, 1)), tris.max((0, 1))) if len(tris) else (np.zeros(3), np.zeros(3))
    voxels = [Voxels(low, high, ncomp, reach) for reach, _ in views]

    def gather(chunk):
        points, which = sample(tris, chunk)
        out = []
        for grid, (_, take) in zip(voxels, views):
            if take is None:
                out.append(grid.keys(points, comp[which]))
            else:
                on = take[which]
                out.append(grid.keys(points[on], comp[which[on]]))
        return out

    with ThreadPoolExecutor(min(4, jobs.fits(CHUNK_GB))) as pool:  # numpy sorts without the GIL
        found = list(pool.map(gather, chunks(tris, spacing)))
        labels = []
        for at, grid in enumerate(voxels):
            keys = np.concatenate([np.zeros(0, np.int64)] + [part[at] for part in found])
            for part in found:
                part[at] = None
            labels.append(grid.groups(_distinct(keys), pool))
    return labels


def _distinct(values):
    values.sort()
    return values[np.concatenate([[True], values[1:] != values[:-1]])] if len(values) else values
