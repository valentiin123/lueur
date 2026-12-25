#!/usr/bin/env python3
"""Cooks the validated Pompli v10 (art/blender/pompli_v10*.py) into game/assets/hero/pompli.npom.

Numpy only: the Blender modules are replaced by stubs, and the geometry functions of the
reference renders are called as they are, so the shape and the groom stay the validated ones.
Layout: docs/tech/pompli-moteur.md. Model frame of the sources: Z up, the face looks along -Y.
"""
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
                   ("normal", "i1", 2), ("phase", "u1"), ("radius", "u1"), ("color", "u1", 4), ("info", "u1", 4)])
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
    fur = strands()
    face_v, face_i, morphs, drop_at = face()
    m = meta(drop_at)
    parts = [skin_v.tobytes(), skin_i.tobytes(), fur.tobytes(), face_v.tobytes(), face_i.tobytes(), morphs.tobytes()]
    head = struct.pack("<4s7I", b"NPOM", 1, len(skin_v), skin_i.size, len(fur), len(face_v), face_i.size,
                       morphs.shape[1])
    blob = bytearray(head + struct.pack("<I", len(m)) + m.tobytes())
    for p in parts:
        blob += b"\0" * (-len(blob) % 16)
        blob += p
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(blob)
    print(f"{path.name}: {len(blob)} octets ; peau {skin_i.size // 3} tri, {len(fur)} mèches ({3 * len(fur)} tri), "
          f"visage et accessoires {face_i.size // 3} tri, meta {len(m)}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "game" / "assets" / "hero" / "pompli.npom")
