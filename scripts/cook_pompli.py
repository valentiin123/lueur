#!/usr/bin/env python3
"""Cooks the validated Pompli v10 (art/blender/pompli_v10*.py) into game/assets/hero/pompli.npom.

Numpy only: the Blender modules are replaced by stubs, and the geometry functions of the
reference renders are called as they are, so the shape and the groom stay the validated ones.
Layout: docs/tech/pompli-moteur.md. Model frame of the sources: Z up, the face looks along -Y.
"""
import heapq
import math
import struct
import sys
import types
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
for name in ("bpy", "mathutils", "mathutils.kdtree"):
    sys.modules[name] = MagicMock()
sys.path.insert(0, str(ROOT / "art" / "blender"))
import tempfile  # noqa: E402

argv, sys.argv = sys.argv, ["blender", "--", "--out", tempfile.gettempdir()]   # the render script parses its own
import pompli_v10 as v10  # noqa: E402

sys.argv = argv
import pompli_v9_shape as sh  # noqa: E402
import pompli_v10_anim as anim  # noqa: E402

S = sh.BODY
# The reference has 15 000 long and 80 000 under strands: fewer and wider here, same cover.
N_LONG, N_UNDER, N_ARM, N_VELVET = 3600, 17600, 2600, 2200
WIDEN = math.sqrt(95000 / (N_LONG + N_UNDER))


def nearest(points, queries):
    out = np.empty(len(queries), int)
    for i in range(0, len(queries), 4096):
        d = ((queries[i:i + 4096, None, :] - points[None]) ** 2).sum(-1)
        out[i:i + 4096] = d.argmin(1)
    return out


v10.nearest_index = nearest
v10.G.update(n_long=N_LONG, n_under=N_UNDER)


def snorm8(n):
    return np.clip(np.round(n * 127), -127, 127).astype(np.int8)


def unorm8(c):
    return np.clip(np.round(c * 255), 0, 255).astype(np.uint8)


def vertex_normals(V, T):
    n = np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]])
    out = np.zeros_like(V)
    for k in range(3):
        np.add.at(out, T[:, k], n)
    return sh.unit(out)


def triangles(faces):
    return np.array([(f[0], f[i], f[i + 1]) for f in faces for i in range(1, len(f) - 1)], int)


def records(dtype, count, **fields):
    a = np.zeros(count, dtype)
    for k, value in fields.items():
        a[k] = value
    return a


SKIN = np.dtype([("position", "<f4", 3), ("normal", "i1", 4), ("color", "u1", 4), ("info", "u1", 4)])
STRAND = np.dtype([("root", "<i2", 3), ("part", "<u2"), ("mid", "<i2", 3), ("tip", "<i2", 3),
                   ("normal", "i1", 2), ("phase", "u1"), ("radius", "u1"), ("color", "u1", 4), ("info", "u1", 4),
                   ("wet_mid", "i1", 3), ("wet_tip", "i1", 3), ("wet_normal", "i1", 2)])
FACE = np.dtype([("position", "<f4", 3), ("normal", "i1", 4), ("info", "u1", 4), ("morph", "<u4")])


def octahedral(n):
    n = n / np.abs(n).sum(1)[:, None]
    xy = n[:, :2].copy()
    low = n[:, 2] < 0
    xy[low] = (1 - np.abs(n[low][:, 1::-1])) * np.where(n[low][:, :2] >= 0, 1, -1)
    return snorm8(xy)


# ---------------------------------------------------------------- arms
def arm_frames():
    out = []
    for side in (-1, 1):
        rest = sh.rest_axis(side)
        M0 = sh.frame(rest)
        # The engine composes rotation_between(rest, dir) . M0 . roll: at rest that is M0.
        out.append((side, sh.shoulder(side), rest, M0))
    return out


def melted_local(X, origin, M0):
    """Arm points near the joint drawn onto the body (at rest), back in the arm's own frame."""
    world = X @ M0.T + origin
    return (sh.melt(world, origin, M0[:, 2]) - origin) @ M0


# ---------------------------------------------------------------- skin
def skin():
    V, Q = sh.surface_nets(S, 0.0145)
    for _ in range(3):
        acc, cnt = np.zeros_like(V), np.zeros(len(V))
        for i in range(4):
            np.add.at(acc, Q[:, i], V[Q[:, (i + 1) % 4]] + V[Q[:, i - 1]])
            np.add.at(cnt, Q[:, i], 2)
        V = V + 0.5 * (acc / cnt[:, None] - V)
    V[:, 2] = np.maximum(V[:, 2], 0.0015)
    T = triangles(Q)

    shade = np.zeros(len(V))
    for side in (-1, 1):
        a, d = sh.shoulder(side), sh.rest_axis(side)
        u = np.clip((V - a) @ d, 0.045, 0.140)
        shade = np.maximum(shade, 1 - v10.ramp(0.022, 0.066, np.linalg.norm(V - (a + d * u[:, None]), axis=1)))
    col = v10.gradient(V[:, 2]) * 0.945 * v10.eye_shade(V)[:, None] * (1 - 0.26 * shade)[:, None]
    N = sh.normal(V, S)
    body = records(SKIN, len(V), position=V, normal=snorm8(np.c_[N, 0 * V[:, 0]]),
                   color=unorm8(np.c_[np.sqrt(np.clip(col, 0, 1)), v10.blush(V)]),
                   info=np.c_[0 * V[:, 0], unorm8(v10.face_weight(V, N)), 0 * V[:, 0], 0 * V[:, 0]])
    verts, tris, base = [body], [T], len(V)

    for k, (side, origin, _, M0) in enumerate(arm_frames()):
        X, F = sh.arm_mesh(0.140, side, (1.0, 1.0), lon=16)
        Fa = triangles(F)
        nrm = sh.unit(X - np.stack((0 * X[:, 0], 0 * X[:, 0], np.clip(X[:, 2], 0.01, 0.11)), 1))
        col = v10.gradient((X @ M0.T + origin)[:, 2]) * 0.945
        local = melted_local(X, origin, M0)
        verts.append(records(SKIN, len(X), position=local, normal=snorm8(np.c_[nrm, 0 * X[:, 0]]),
                             color=unorm8(np.c_[np.sqrt(np.clip(col, 0, 1)), 0 * X[:, 0]]),
                             info=np.c_[0 * X[:, 0] + k + 1, 0 * X[:, 0], 0 * X[:, 0], 0 * X[:, 0]]))
        tris.append(Fa + base)
        base += len(X)
    return np.concatenate(verts), np.concatenate(tris).astype("<u2")


# ---------------------------------------------------------------- far level
# Half-edge collapse (quadric error): every vertex gets the vertex it folds onto. The shader
# slides it there with the distance; fully slid, the short index list draws the same triangles.
LOD_DEVIATION = 0.0008   # model units, furthest a removed point may end from the far mesh


def point_triangles(p, a, b, c):
    """Distance from point p to each triangle (a, b, c)."""
    ab, ac, ap = b - a, c - a, p - a
    n = np.cross(ab, ac)
    n2 = np.maximum((n * n).sum(1), 1e-30)
    w = (np.cross(ab, ap) * n).sum(1) / n2
    v = (np.cross(ap, ac) * n).sum(1) / n2
    inside = (v >= 0) & (w >= 0) & (v + w <= 1)
    best = np.where(inside, np.abs((ap * n).sum(1)) / np.sqrt(n2), np.inf)
    for x, y in ((a, b), (b, c), (c, a)):
        e = y - x
        t = np.clip(((p - x) * e).sum(1) / np.maximum((e * e).sum(1), 1e-30), 0, 1)
        best = np.minimum(best, np.linalg.norm(p - x - e * t[:, None], axis=1))
    return best


def shade_at(p, corners, values):
    """What a triangle shows at p: its corner values, linearly (p brought onto it)."""
    a, b, c = corners
    ab, ac = b - a, c - a
    w = np.linalg.lstsq(np.stack((ab, ac), 1), p - a, rcond=None)[0]
    w = np.clip(np.r_[1 - w.sum(), w], 0, 1)
    return (w / w.sum()) @ values


def collapse(V, T, paint=None, tolerance=None):
    """Returns (target of each vertex, far triangles in the order of T)."""
    V = V.astype(float)
    tris = [list(t) for t in T]
    around = [set() for _ in V]
    for k, t in enumerate(tris):
        for i in t:
            around[i].add(k)
    target = np.arange(len(V))
    held = [[] for _ in tris]                  # removed points nearest to each face
    Q = np.zeros((len(V), 4, 4))
    for t in tris:
        a, b, c = V[t]
        n = np.cross(b - a, c - a)
        n /= max(np.linalg.norm(n), 1e-30)
        q = np.outer(np.r_[n, -n @ a], np.r_[n, -n @ a])
        for i in t:
            Q[i] += q

    def ring(i):
        return {j for k in around[i] for j in tris[k]} - {i}

    def cost(u, v):
        h = np.r_[V[v], 1]
        return h @ (Q[u] + Q[v]) @ h + 1e-9 * ((V[u] - V[v]) ** 2).sum()

    heap = [(cost(u, v), u, v) for u in range(len(V)) for v in sorted(ring(u))]
    heapq.heapify(heap)
    while heap:
        c, u, v = heapq.heappop(heap)
        if target[u] != u or target[v] != v or v not in ring(u):
            continue
        now = cost(u, v)
        if now > c * 1.0001 + 1e-15:
            heapq.heappush(heap, (now, u, v))
            continue
        shared = around[u] & around[v]
        if len(shared) != 2 or len(ring(u) & ring(v)) != 2 or len(ring(v)) < 4:
            continue                             # the closed surface would break
        moved = [k for k in around[u] - shared]
        new = np.array([[v if i == u else i for i in tris[k]] for k in moved])
        old = np.array([tris[k] for k in moved])
        n0 = np.cross(V[old[:, 1]] - V[old[:, 0]], V[old[:, 2]] - V[old[:, 0]])
        n1 = np.cross(V[new[:, 1]] - V[new[:, 0]], V[new[:, 2]] - V[new[:, 0]])
        if ((n0 * n1).sum(1) <= 0.6 * np.linalg.norm(n0, axis=1) * np.linalg.norm(n1, axis=1)).any():
            continue                             # a face would fold over
        changed = moved + list(shared)           # only these faces go away
        near = moved + list({k for i in ring(u) for k in around[i]} - set(changed))
        faces = np.concatenate((new, np.array([tris[k] for k in near[len(moved):]]).reshape(-1, 3)))
        A, B, C = V[faces[:, 0]], V[faces[:, 1]], V[faces[:, 2]]
        lost = [u] + [i for k in changed for i in held[k]]
        away = [point_triangles(V[i], A, B, C) for i in lost]
        if any(d.min() > LOD_DEVIATION for d in away):
            continue
        # Colours are per vertex: the far mesh must paint what the removed points did.
        if paint is not None and any(
                (np.abs(shade_at(V[i], V[faces[d.argmin()]], paint[faces[d.argmin()]]) - paint[i]) > tolerance).any()
                for i, d in zip(lost, away)):
            continue
        for k in changed:
            held[k] = []
        for i, d in zip(lost, away):
            held[near[d.argmin()]].append(i)
        for k in shared:
            for i in tris[k]:
                around[i].discard(k)
            tris[k] = None
        for k in list(around[u]):
            tris[k] = [v if i == u else i for i in tris[k]]
            around[v].add(k)
        around[u] = set()
        Q[v] += Q[u]
        target[u] = v
        for w in ring(v):
            heapq.heappush(heap, (cost(w, v), w, v))
            heapq.heappush(heap, (cost(v, w), v, w))
    for i in range(len(V)):
        j = i
        while target[j] != j:
            j = target[j]
        target[i] = j
    far = np.array([t for t in tris if t is not None], int)
    # What the shader draws when fully slid must be exactly the far list.
    slid = target[T]
    slid = slid[(slid[:, 0] != slid[:, 1]) & (slid[:, 1] != slid[:, 2]) & (slid[:, 0] != slid[:, 2])]
    assert np.array_equal(slid, far)
    return target, far


def deviation(V, far):
    A, B, C = V[far[:, 0]], V[far[:, 1]], V[far[:, 2]]
    return max(point_triangles(p, A, B, C).min() for p in V.astype(float))


def with_targets(records_, target):
    records_["info"][:, 2] = target & 255
    records_["info"][:, 3] = target >> 8


# ---------------------------------------------------------------- strands
def strand_records(P, C, R, B, part, normal):
    root, mid, tip = P[:, 0], P[:, 3], P[:, -1]
    assert np.abs(P).max() < 0.6
    q = lambda v, s: np.clip(np.round(v / s * 32767), -32767, 32767).astype("<i2")  # noqa: E731
    rng = np.random.default_rng(11 + part)
    colour = C[:, 3, :3]                                                   # middle of the strand
    return records(STRAND, len(P), root=q(root, 0.6), part=part, mid=q(mid - root, 0.15), tip=q(tip - root, 0.15),
                   normal=octahedral(normal), phase=rng.integers(0, 256, len(P)),
                   radius=unorm8(R[:, 0] / 0.002),
                   color=unorm8(np.c_[np.sqrt(np.clip(colour, 0, 1)), np.clip(C[:, 3, 3] / 2, 0, 1)]),
                   info=np.c_[unorm8(B), unorm8(C[:, 0, 0] / np.maximum(C[:, -1, 0], 1e-3)), 0 * B, 0 * B])


def strands():
    rng = np.random.default_rng(700)
    V, Q = v10.body_mesh()
    P, C, R, B = v10.body_fur(V, Q, rng)
    length = np.linalg.norm(np.diff(P, axis=1), axis=2).sum(1)
    velvet = np.nonzero(length < 0.0095)[0]
    velvet = velvet[R[velvet, 0] < 0.0003]
    coat = np.ones(len(P), bool)
    coat[velvet] = False
    keep = rng.permutation(velvet)[:N_VELVET]
    R = R.copy()
    R[coat] *= WIDEN
    R[keep] *= 4.0
    idx = np.r_[np.nonzero(coat)[0], keep]
    # The reference darkens each strand by the shade of the resting arms.
    shade = np.zeros(len(idx))
    for side in (-1, 1):
        a, d = sh.shoulder(side), sh.rest_axis(side)
        u = np.clip((P[idx, 0] - a) @ d, 0.045, 0.140)
        shade = np.maximum(shade, 1 - v10.ramp(0.022, 0.066, np.linalg.norm(P[idx, 0] - (a + d * u[:, None]), axis=1)))
    C = C[idx].copy()
    C[:, :, :3] *= (1 - 0.24 * shade)[:, None, None]
    out = [strand_records(P[idx], C, R[idx], B[idx], 0, sh.normal(P[idx, 0], S))]
    for k, (side, origin, _, M0) in enumerate(arm_frames()):
        P, C, R = v10.arm_fur(0.140, side, (1.0, 1.0), rng, M0, origin)
        pick = rng.permutation(len(P))[:N_ARM // 2]
        P, C, R = P[pick], C[pick], R[pick] * math.sqrt(7500 / (N_ARM // 2))
        nrm = sh.unit(P[:, 0] - np.stack((0 * P[:, 0, 0], 0 * P[:, 0, 0], np.clip(P[:, 0, 2], 0.01, 0.11)), 1))
        melted = melted_local(P[:, 0], origin, M0)
        P = P + (melted - P[:, 0])[:, None, :]
        out.append(strand_records(P, C, R, np.zeros(len(P)), k + 1, nrm))
    out = np.concatenate(out)
    return out[rng.permutation(len(out))]                                  # any prefix is an even coat


# ---------------------------------------------------------------- soaked coat
# docs/tech/eau.md, pass 3: the locks of the wet coat are shaped here, the shader only blends
# towards them. Own random sequence: the dry fields do not move.
WET_STEP = 0.08   # range of the soaked offsets (signed byte); `Scene.metal`
DRY_WAVES = np.array(((41.0, 13.0, 19.0), (-17.0, 37.0, 23.0), (11.0, -29.0, 43.0)))   # `pompli_dries_at`


def dries_at(x):
    """Water held under which the lock at rest point x has dried: patches of a few centimetres."""
    return np.clip(0.44 + 0.17 * np.sin(x @ (0.75 * DRY_WAVES).T + (1.3, 4.1, 2.2)).sum(1), 0.08, 0.80)


def along(v, n):
    """v brought into the plane of normal n."""
    return v - n * (v * n).sum(1)[:, None]


def turned(v, axis, angle):
    """v (in the plane of `axis`) turned around it."""
    return v * np.cos(angle)[:, None] + np.cross(axis, v) * np.sin(angle)[:, None]


def lock_seeds(points, spacing, rng):
    """Indices of points kept at least `spacing` (one value per point) from the earlier ones."""
    kept = []
    for i in rng.permutation(len(points)):
        if not kept or ((points[kept] - points[i]) ** 2).sum(1).min() > spacing[i] ** 2:
            kept.append(i)
    return np.array(kept)


def on_body(x, lift):
    """x brought onto the skin, `lift` above it."""
    for _ in range(3):
        x = x - sh.normal(x, S) * (sh.sdf(x, S) - lift)[:, None]
    return x


def wet_coat(fur):
    rng = np.random.default_rng(1307)
    root = fur["root"] * (0.6 / 32767)
    dry_mid, dry_tip = fur["mid"] * (0.15 / 32767), fur["tip"] * (0.15 / 32767)
    xy = fur["normal"] / 127.0
    normal = np.c_[xy, 1 - np.abs(xy).sum(1)]
    low = normal[:, 2] < 0
    normal[low, :2] = (1 - np.abs(xy[low][:, ::-1])) * np.where(xy[low] >= 0, 1, -1)
    normal = sh.unit(normal)
    blush = fur["info"][:, 0] / 255.0
    length = np.linalg.norm(dry_mid, axis=1) + np.linalg.norm(dry_tip - dry_mid, axis=1)
    eyes = [hit for hit, *_ in v10.FEAT[:2]]
    mouth = sh.on_face(np.array([(0.0, -0.0048)]), 0.0058)[0]
    mid, tip, wet_normal, shade, when = (np.zeros_like(root), np.zeros_like(root), normal.copy(),
                                         np.ones(len(fur)), np.zeros(len(fur)))
    for part in range(3):
        of = np.nonzero(fur["part"] == part)[0]
        r, n = root[of], normal[of]
        shoulder = 0 if part == 0 else arm_frames()[part - 1][1]
        model = r + shoulder
        face = np.min([np.linalg.norm(model - c, axis=1) for c in (*eyes, mouth)], axis=0)
        near_face = v10.ramp(0.035, 0.085, face) if part == 0 else np.ones(len(of))
        seeds = lock_seeds(r, 0.011 + 0.0125 * near_face, rng)
        mine = nearest(r[seeds], r)
        sr, sn = r[seeds], n[seeds]
        # Down the body, or down the arm towards the hand; outward from the crown.
        way = sr * (1.2, 1.2, 0) + (0, 0, -1) if part == 0 else np.tile((0.0, 0.0, 1.0), (len(seeds), 1))
        down = sh.unit(along(way, sn) + 1e-5)
        down = turned(down, sn, rng.uniform(-0.35, 0.35, len(seeds)))
        size = (0.026 + 0.030 * rng.random(len(seeds)) ** 1.6) * (0.4 + 0.6 * near_face[seeds])
        bend = rng.uniform(-0.6, 0.6, len(seeds))
        start = sr - down * 0.004
        half = start + down * (0.55 * size)[:, None]
        end = half + turned(down, sn, bend) * (0.45 * size)[:, None]
        if part == 0:
            half, end = on_body(half, 0.0055), on_body(end, rng.uniform(0.0015, 0.006, len(end)))
        else:
            half, end = half + sn * 0.0045, end + sn * 0.0016
        axis = down[mine]
        aside = np.cross(n, axis)
        off = along(r - sr[mine], n)
        across = np.clip((off * aside).sum(1) / 0.012, -1, 1)
        # Round in section at mid length, gathered at the end: a small tapered tuft.
        m = half[mine] + off * 0.42 + n * (0.0040 * (1 - across ** 2))[:, None]
        t = end[mine] + off * 0.04
        if part == 0:
            m = np.where((m - r).__pow__(2).sum(1)[:, None] > 0.06 ** 2, r, m)
        m, t = m - r, t - r
        # Blush, velvet and the face: lie flat where they are, nothing gathered.
        flat = along(dry_tip[of], n) * 0.3 + sh.unit(along(np.tile((0.0, 0.0, -1.0), (len(of), 1)), n) + 1e-5) * (
            0.5 * length[of])[:, None] + n * 0.0015
        keep = np.clip(1 - 3 * blush[of], 0, 1) * v10.ramp(0.0085, 0.0105, length[of])
        if part == 0:
            for c in eyes:
                keep *= v10.ramp(0.030, 0.050, np.linalg.norm(r + t - c, axis=1))
                flat *= np.maximum(v10.ramp(0.022, 0.045, np.linalg.norm(r - c, axis=1)), 0.15)[:, None]
            keep *= v10.ramp(0.014, 0.030, np.linalg.norm(r + t - mouth, axis=1))
        mid[of] = flat * 0.5 + n * 0.001 + (m - flat * 0.5 - n * 0.001) * keep[:, None]
        tip[of] = flat + (t - flat) * keep[:, None]
        wet_normal[of] = sh.unit(n + aside * (0.85 * across * keep)[:, None])
        tone = rng.uniform(0.86, 1.0, len(seeds))[mine]
        shade[of] = 1 - keep * (1 - tone * (1 - 0.34 * v10.ramp(0.25, 1.0, np.abs(across))))
        when[of] = dries_at(sr + shoulder)[mine]
    q = lambda v: np.clip(np.round(v / WET_STEP * 127), -127, 127).astype(np.int8)  # noqa: E731
    fur["wet_mid"], fur["wet_tip"], fur["wet_normal"] = q(mid), q(tip), octahedral(wet_normal)
    fur["info"][:, 2], fur["info"][:, 3] = unorm8(when), unorm8(shade)
    return fur


# ---------------------------------------------------------------- face and props
# kinds: 0 eye dome, 1 glint, 2 lips, 3 tongue, 4 chevron, 5 sweat drop, 6 spark, 7 "Z", 8 drop glint
def face():
    verts, tris, base = [], [], 0

    def add(X, F, kind, index=0, normal=None, morph=None):
        nonlocal base
        T = triangles(F)
        n = vertex_normals(X, T) if normal is None else normal
        verts.append(records(FACE, len(X), position=X, normal=snorm8(np.c_[n, 0 * X[:, 0]]),
                             info=np.tile(np.array((kind, index, 0, 0), np.uint8), (len(X), 1)),
                             morph=0 if morph is None else morph))
        tris.append(T + base)
        base += len(X)

    feats = v10.FEAT[:2]
    for i, (hit, look, a, up, ew, eh) in enumerate(feats):
        ed = ew * 0.86
        sv, sf = v10.uv_sphere(14, 20)
        dome = sv * (ew, ed, eh)                                           # (right, look, up) of the eye
        add(dome, sf, 0, i, normal=sh.unit(sv / (ew, ed, eh)))
        gv, gf = v10.uv_sphere(4, 10)
        for du, dv, r in ((0.30, 0.36, 0.29), (-0.34, -0.40, 0.13)):
            ny = math.sqrt(1 - du * du - dv * dv)
            add(gv * (r * ew, r * ew * 0.22, r * ew * 1.08) + (du * ew, ny * ed + 0.0001, dv * eh), gf, 1, i)
        cv, cf = v10.uv_sphere(5, 8)
        side = 1.0 if hit[0] > 0 else -1.0
        apex = np.array((-side * 0.85 * ew, ew * 0.86, 0.0))
        for way in (1, -1):
            end = np.array((side * 0.95 * ew, ew * 0.80, way * 0.62 * eh))
            d = end - apex
            n = np.linalg.norm(d)
            M = sh.frame(d / n)
            add((cv * (0.0042, 0.0042, n / 2 + 0.003)) @ M.T + (apex + end) / 2, cf, 4, i)

    mouths = []                                                            # per shape: lips then tongue
    for kind in sh.MOUTHS:
        lips, tongue = sh.mouth_flat(kind)
        mouths.append((sh.on_face(lips * 1.40, 0.0058), sh.on_face(tongue * 1.40, 0.0064)))
    F = sh.mouth_faces()
    count = len(mouths[0][0])
    for part, kind in enumerate((2, 3)):
        rest = mouths[0][part]
        add(rest, F, kind, 0, normal=sh.normal(rest, S), morph=np.arange(count) + part * count)
    morphs = np.stack([np.concatenate(m) for m in mouths]).astype("<f4")   # (13, 2 * count, 3)

    dv, df = v10.uv_sphere(8, 10)
    k = np.clip(dv[:, 2], 0, 1)
    drop = dv * np.stack((1 - 0.75 * k ** 1.5, 1 - 0.75 * k ** 1.5, 1 + 0.9 * k), 1) * 0.0125
    gv, gf = v10.uv_sphere(4, 6)
    for i in range(3):
        add(drop, df, 5, i)
        add(gv * 0.0028, gf, 8, i)
    ang = np.arange(8) * math.pi / 4
    rr = np.where(np.arange(8) % 2 == 0, 1.0, 0.22)
    star = np.r_[np.zeros((1, 3)), np.stack((rr * np.sin(ang), 0 * ang, rr * np.cos(ang)), 1)]
    for i in range(3):
        add(star * 0.02, [(0, 1 + j, 1 + (j + 1) % 8) for j in range(8)], 6, i)
    zed = np.array([(-1, 0, 1), (1, 0, 1), (1, 0, .62), (-.35, 0, -.62), (1, 0, -.62), (1, 0, -1), (-1, 0, -1),
                    (-1, 0, -.62), (.35, 0, .62), (-1, 0, .62)], float)
    for i in range(3):
        add(zed * 0.02, [(0, 1, 2, 9), (9, 2, 3, 8)[:], (8, 2, 3, 7), (7, 3, 4, 6), (6, 4, 5)], 7, i)

    o = np.array([(0.118, -0.45, 0.385)])
    hit = sh.march(o, np.array((0.0, 1.0, 0.0)), S, 200)[1][0]
    drop_at = hit + sh.normal(hit[None], S)[0] * 0.062
    return np.concatenate(verts), np.concatenate(tris).astype("<u2"), morphs, drop_at


# Index ranges of the face, in this order: what is hidden is not sent (core `pompli::groups`).
GROUPS = ((2, 3), (0,), (1,), (4,), (5, 8), (6,), (7,))   # mouth, eyes, glints, chevrons, drops, stars, Z


def meta(drop_at):
    """64 floats shared with the shaders (PompliRig in Scene.metal)."""
    out = []
    for i, (hit, look, a, up, ew, eh) in enumerate(v10.FEAT[:2]):
        c = hit + look * (0.0068 - ew * 0.86)
        out += [*c, ew, *a, eh, *look, 0, *up, 0]
    mouth = sh.on_face(np.array([(0.0, -0.0048)]), 0.0058)[0]
    out += [*mouth, 0, *drop_at, 0, anim.BELL_MEAN, anim.BELL_VAR, S["top"], anim.ELASTIC["bulge"]]
    for side, origin, rest, M0 in arm_frames():
        out += [*origin, 0, *M0[:, 0], 0, *M0[:, 1], 0, *M0[:, 2], 0]
    return np.array(out, "<f4")


def main(path):
    skin_v, skin_i = skin()
    fur = wet_coat(strands())
    face_v, face_i, morphs, drop_at = face()
    m = meta(drop_at)
    V = skin_v["position"].astype(float)
    # Colour, blush (6/255) and the shade under the face (25/255).
    paint = np.c_[skin_v["color"], skin_v["info"][:, 1]] / 255.0
    target, skin_far = collapse(V, skin_i.astype(int), paint, np.array((6, 6, 6, 6, 25)) / 255.0)
    with_targets(skin_v, target)
    skin_dev = deviation(V, skin_far)
    kind = face_v["info"][:, 0]
    group = np.array([next(g for g, kinds in enumerate(GROUPS) if k in kinds) for k in kind])
    order = np.argsort(group[face_i[:, 0]], kind="stable")
    face_i = face_i[order]
    counts = [3 * int((group[face_i[:, 0]] == g).sum()) for g in range(len(GROUPS))]
    dome = face_i[group[face_i[:, 0]] == 1].astype(int)
    used = np.unique(dome)
    local = np.searchsorted(used, dome)
    X = face_v["position"][used].astype(float)
    target, far = collapse(X, local)
    full = np.arange(len(face_v))
    full[used] = used[target]
    with_targets(face_v, full)
    dome_far = used[far].astype("<u2")
    skin_far = skin_far.astype("<u2")
    parts = [skin_v.tobytes(), skin_i.tobytes(), fur.tobytes(), face_v.tobytes(), face_i.tobytes(), morphs.tobytes(),
             skin_far.tobytes(), dome_far.tobytes()]
    head = struct.pack("<4s17I", b"NPOM", 3, len(skin_v), skin_i.size, len(fur), len(face_v), face_i.size,
                       morphs.shape[1], len(m), skin_far.size, dome_far.size, *counts)
    blob = bytearray(head + m.tobytes())
    for p in parts:
        blob += b"\0" * (-len(blob) % 16)
        blob += p
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(blob)
    print(f"{path.name}: {len(blob)} octets ; peau {skin_i.size // 3} tri (loin {len(skin_far)}, écart {1000 * skin_dev:.2f} mm), "
          f"{len(fur)} mèches ({3 * len(fur)} tri), visage {face_i.size // 3} tri {[c // 3 for c in counts]} "
          f"(yeux loin {len(dome_far)}, écart {1000 * deviation(X, far):.2f} mm)")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "game" / "assets" / "hero" / "pompli.npom")
