"""Shared helpers: rotations, implicit shapes -> mesh, opaque fur blades, small solids."""
import os

import numpy as np
from skimage.measure import marching_cubes

from gltf import vertex_normals

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "build")
CACHE = os.path.join(BUILD, "cache")


def lin(hexa):
    """sRGB hex -> linear RGB (glTF vertex colours are linear)."""
    c = np.array([int(hexa[i:i + 2], 16) / 255 for i in (0, 2, 4)])
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def unit(a):
    return a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-9)


def ramp(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# quaternions, xyzw ----------------------------------------------------------
def qaxis(axis, angle):
    angle = np.asarray(angle, float)[..., None]
    return np.concatenate((unit(np.asarray(axis, float)) * np.sin(angle / 2), np.cos(angle / 2)), -1)


def qx(a):
    return qaxis((1, 0, 0), a)


def qy(a):
    return qaxis((0, 1, 0), a)


def qz(a):
    return qaxis((0, 0, 1), a)


def qmul(a, b):
    ax, ay, az, aw = np.moveaxis(a, -1, 0)
    bx, by, bz, bw = np.moveaxis(b, -1, 0)
    return np.stack((aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz), -1)


def qmat(q):
    x, y, z, w = np.moveaxis(np.asarray(q, float), -1, 0)
    return np.stack((1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w),
                     2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w),
                     2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)), -1).reshape(*x.shape, 3, 3)


def mat_q(m):
    """Rotation matrices (...,3,3) -> quaternions."""
    m = np.asarray(m)
    d = np.stack((m[..., 0, 0], m[..., 1, 1], m[..., 2, 2]), -1)
    tr = d.sum(-1)
    q = np.zeros((*tr.shape, 4))
    case = np.where(tr > 0, 3, d.argmax(-1))
    for c in range(4):
        s = case == c
        if not s.any():
            continue
        a = m[s]
        if c == 3:
            r = np.sqrt(np.maximum(1 + a[:, 0, 0] + a[:, 1, 1] + a[:, 2, 2], 1e-12)) * 2
            q[s] = np.stack(((a[:, 2, 1] - a[:, 1, 2]) / r, (a[:, 0, 2] - a[:, 2, 0]) / r,
                             (a[:, 1, 0] - a[:, 0, 1]) / r, r / 4), 1)
        else:
            i, j, k = c, (c + 1) % 3, (c + 2) % 3
            r = np.sqrt(np.maximum(1 + a[:, i, i] - a[:, j, j] - a[:, k, k], 1e-12)) * 2
            out = np.zeros((len(a), 4))
            out[:, i] = r / 4
            out[:, j] = (a[:, j, i] + a[:, i, j]) / r
            out[:, k] = (a[:, k, i] + a[:, i, k]) / r
            out[:, 3] = (a[:, k, j] - a[:, j, k]) / r
            q[s] = out
    return q


def qbetween(a, b):
    """Shortest rotation taking direction a onto direction b."""
    a, b = unit(np.asarray(a, float)), unit(np.asarray(b, float))
    q = np.concatenate((np.cross(a, b), (1 + (a * b).sum(-1))[..., None]), -1)
    return unit(q)


def keys(seconds, fps, nbones):
    """Time array and identity rotations for one clip; the last key repeats the first on loops."""
    t = np.linspace(0, seconds, int(round(seconds * fps)) + 1)
    rot = np.zeros((len(t), nbones, 4))
    rot[..., 3] = 1
    return t, rot


# implicit shapes --------------------------------------------------------------
def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def capsule(p, a, b, ra, rb):
    a, b = np.asarray(a, float), np.asarray(b, float)
    ab = b - a
    t = np.clip((p - a) @ ab / (ab @ ab), 0, 1)
    return np.linalg.norm(p - a - ab * t[..., None], axis=-1) - (ra + (rb - ra) * t)


def mesh_sdf(sdf, lo, hi, h, tris):
    """Watertight mesh of sdf < 0, simplified to about `tris` triangles, normals outwards."""
    import fast_simplification
    ax = [np.arange(lo[i], hi[i] + h, h) for i in range(3)]
    g = np.stack(np.meshgrid(*ax, indexing="ij"), -1)
    v, f, _, _ = marching_cubes(sdf(g), 0.0, spacing=(h, h, h))
    v = (v + np.asarray(lo)).astype(np.float32)
    f = f.astype(np.int32)
    if len(f) > tris:
        v, f = fast_simplification.simplify(v, f, 1 - tris / len(f))
    v, f = np.asarray(v, float), np.asarray(f, int)
    if np.einsum("ij,ij->i", v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])).sum() < 0:
        f = f[:, ::-1].copy()
    return v, f


def sample(v, f, n, rng):
    """Area-weighted surface points with interpolated normals and source vertex."""
    vn = vertex_normals(v, f)
    area = np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1)
    i = rng.choice(len(f), n, p=area / area.sum())
    r1, r2 = np.sqrt(rng.random(n)), rng.random(n)
    b = np.stack((1 - r1, r1 * (1 - r2), r1 * r2), 1)
    p = (v[f[i]] * b[..., None]).sum(1)
    nrm = unit((vn[f[i]] * b[..., None]).sum(1))
    return p, nrm


def spaced(v, f, n, rng):
    """About n surface points, evenly spread (thinned random points on a jittered grid)."""
    p, nr = sample(v, f, n * 12, rng)
    area = np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1).sum() / 2
    cell = np.sqrt(area / n) * 0.8
    _, first = np.unique(np.floor((p + rng.random(3) * cell) / cell).astype(int), axis=0, return_index=True)
    if len(first) < n:
        first = np.concatenate((first, rng.choice(len(p), n - len(first), replace=False)))
    first = rng.permutation(first)[:n]
    return p[first], nr[first]


def blades(root, nrm, direction, length, width, bend, color_root, color_tip, rng):
    """Opaque tapered hair tufts: 5 vertices and 3 triangles each, no texture, no alpha.

    uv.x = 0 at the root and 1 at the tip (wind weight in the vertex shader), uv.y = random phase.
    The vertex normal is the skin normal, so the coat shades like the body under it.
    """
    n = len(root)
    d = unit(direction)
    side = unit(np.cross(nrm, d) + 1e-6)
    a = rng.uniform(-1.3, 1.3, n)[:, None]          # random twist: never all edge-on at the silhouette
    side = side * np.cos(a) + np.cross(d, side) * np.sin(a)
    b = bend - d * (bend * d).sum(1, keepdims=True)
    t = np.array((0.0, 0.55, 1.0))
    p = root[:, None, :] + (d[:, None, :] * t[None, :, None] + b[:, None, :] * (t ** 2)[None, :, None]) \
        * length[:, None, None]
    w = width[:, None] * side
    verts = np.stack((p[:, 0] - w, p[:, 0] + w, p[:, 1] - w * 0.62, p[:, 1] + w * 0.62, p[:, 2]), 1)
    faces = (np.arange(n)[:, None, None] * 5 + np.array(((0, 1, 3), (0, 3, 2), (2, 3, 4)))[None]).reshape(-1, 3)
    mid = color_root + (color_tip - color_root) * 0.6
    col = np.stack((color_root, color_root, mid, mid, color_tip), 1)
    uv = np.zeros((n, 5, 2))
    uv[..., 0] = (0, 0, 0.55, 0.55, 1)
    uv[..., 1] = rng.random(n)[:, None]
    normals = np.repeat(nrm[:, None, :], 5, 1)
    return (verts.reshape(-1, 3), faces, col.reshape(-1, 3), uv.reshape(-1, 2), normals.reshape(-1, 3))


def ellipsoid(centre, radii, axes=None, lat=10, lon=14):
    th = np.linspace(0, np.pi, lat + 1)
    ph = np.linspace(0, 2 * np.pi, lon, endpoint=False)
    u = np.stack((np.outer(np.sin(th), np.cos(ph)), np.outer(np.cos(th), np.ones(lon)),
                  -np.outer(np.sin(th), np.sin(ph))), -1).reshape(-1, 3)
    v = u * radii
    if axes is not None:
        v = v @ np.asarray(axes)            # rows of axes are the local x, y, z directions
    f = []
    for i in range(lat):
        for j in range(lon):
            a, b = i * lon + j, i * lon + (j + 1) % lon
            c, d = a + lon, b + lon
            if i:
                f.append((a, c, b))
            if i < lat - 1:
                f.append((b, c, d))
    return v + centre, np.array(f)
