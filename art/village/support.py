"""What holds what: connected pieces, and whether they reach something that
stands. check.py reports what floats; a room drops it (a shelf whose wall made
way for the stair)."""
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components


def drop_unsupported(mesh, floor, reach=0.05):
    """Removes from `mesh` the pieces that no chain of touching pieces links to
    the floor. Returns how many triangles went."""
    if not mesh.parts:
        return 0
    tris = np.concatenate([part[0][part[6].reshape(-1, 3)] for part in mesh.parts])
    comp = pieces(tris)
    ncomp = comp.max() + 1
    points, which = samples(tris, reach * 1.1)
    label = link(points, comp[which], ncomp, reach)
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


def pieces(tris):
    """Connected component of every triangle (shared corners)."""
    key = np.round(tris.reshape(-1, 3) * 1000).astype(np.int64)
    _, ids = np.unique(key, axis=0, return_inverse=True)
    ids = ids.reshape(-1, 3)
    n = ids.max() + 1
    a, b = ids[:, [0, 0]].ravel(), ids[:, [1, 2]].ravel()
    _, label = connected_components(coo_matrix((np.ones(len(a)), (a, b)), (n, n)), directed=False)
    _, out = np.unique(label[ids[:, 0]], return_inverse=True)
    return out


def samples(tris, spacing):
    """Points covering the surfaces, with the triangle each comes from."""
    e = np.stack([tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0], tris[:, 2] - tris[:, 1]], 1)
    n = np.clip(np.ceil(np.linalg.norm(e, axis=2).max(1) / spacing), 1, 400).astype(int)
    points, which = [], []
    for k in np.unique(n):
        sel = np.nonzero(n == k)[0]
        i, j = np.meshgrid(np.arange(k + 1), np.arange(k + 1))
        ok = i + j <= k
        u, v = i[ok] / k, j[ok] / k
        t = tris[sel]
        p = t[:, None, 0] + u[None, :, None] * (t[:, None, 1] - t[:, None, 0]) + v[None, :, None] * (t[:, None, 2] - t[:, None, 0])
        points.append(p.reshape(-1, 3).astype(np.float32))
        which.append(np.repeat(sel, len(u)))
    if not points:
        return np.zeros((0, 3), np.float32), np.zeros(0, int)
    return np.concatenate(points), np.concatenate(which)


def link(points, comp, ncomp, reach):
    """Group of every component: same voxel in one of eight shifted grids."""
    rows, cols, base = [], [], ncomp
    for shift in np.array(np.meshgrid([0, 0.5], [0, 0.5], [0, 0.5])).T.reshape(-1, 3):
        cell = np.floor(points / reach + shift).astype(np.int64) + 20000
        uniq, inverse = np.unique((cell[:, 0] * 40000 + cell[:, 1]) * 40000 + cell[:, 2], return_inverse=True)
        pair = np.unique(inverse.reshape(-1) * ncomp + comp)
        rows.append(pair % ncomp)
        cols.append(pair // ncomp + base)
        base += len(uniq)
    r, c = np.concatenate(rows), np.concatenate(cols)
    _, label = connected_components(coo_matrix((np.ones(len(r), bool), (r, c)), (base, base)), directed=False)
    return label[:ncomp]
