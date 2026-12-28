#!/usr/bin/env python3
"""The wild animals of the west wood (docs/design/carte.md): rabbit and roe deer, built with animals.py.

    python3 art/characters/wild.py   -> build/animal_{rabbit,deer}.glb and _lod1.glb

Same skeleton and clips as the pets, plus `peck`: head down, grazing, looped.
"""
import os

import numpy as np

from animals import TAU, build, quad_clips, quadruped
from common import BUILD, keys, lin, qx, qy, ramp


def inside_ear(p, n, info, width):
    """1 on the front face of the ears, 0 on their rim and everywhere else."""
    out = np.zeros(len(p))
    for a, b in info["ears"]:
        ab = b - a
        t = np.clip((p - a) @ ab / (ab @ ab), 0, 1)
        away = p - (a + ab * t[:, None])
        out = np.maximum(out, (np.linalg.norm(away, axis=1) < width) * ramp(0.05, 0.5, n[:, 2]) * ramp(0.1, 0.3, t) * (1 - ramp(0.65, 0.85, t)))
    return out[:, None]


def rabbit_colour(p, n, info, rng):
    x, y, z = p.T
    base = np.tile(lin("9C7450"), (len(p), 1)) * rng.uniform(0.93, 1.07, len(p))[:, None]
    belly = ramp(0.1, 0.7, -n[:, 1])[:, None]
    base += (lin("5F432F") - base) * (ramp(0.15, 0.85, n[:, 1]) * (y < 0.17))[:, None] * 0.85   # darker back: the tail stands out
    muzzle = (1 - ramp(0.022, 0.042, np.linalg.norm(p - info["muzzle"], axis=1)))[:, None]
    base += (lin("FBF3E4") - base) * np.maximum(belly * 0.9, muzzle)
    base += (lin("E8A09C") - base) * inside_ear(p, n, info, 0.021)
    scut = ((z < info["scut"][2] + 0.012) & (np.linalg.norm(p - info["scut"], axis=1) < 0.092))[:, None]
    return np.where(scut, lin("FFFFFF"), base)


def deer_colour(p, n, info, rng):
    x, y, z = p.T
    base = np.tile(lin("94714F"), (len(p), 1)) * rng.uniform(0.94, 1.05, len(p))[:, None]
    base += (lin("DCC7A4") - base) * ramp(0.2, 0.9, -n[:, 1])[:, None]
    base += (lin("EBDDC6") - base) * (1 - ramp(0.040, 0.085, np.linalg.norm(p - info["muzzle"], axis=1)))[:, None]
    base += (lin("D9B48E") - base) * inside_ear(p, n, info, 0.032)
    base += (lin("2A1D16") - base) * (1 - ramp(0.05, 0.075, y))[:, None]          # hooves only: dark legs read as a fox
    rump = ((z < -0.30) & (y > 0.58) & (n[:, 2] < -0.15))[:, None]
    return np.where(rump, lin("FBF6EC"), base)


def tube(points, radii, sides):
    """Tapered open tube closed by a point at its far end, wound outwards."""
    pts = np.array(points, float)
    d = pts[-1] - pts[0]
    d /= np.linalg.norm(d)
    u = np.cross(d, (0, 0, 1) if abs(d[2]) < 0.9 else (1, 0, 0))
    u /= np.linalg.norm(u)
    w = np.cross(d, u)
    a = TAU * np.arange(sides) / sides
    ring = np.cos(a)[:, None] * u + np.sin(a)[:, None] * w
    v = [p + ring * r for p, r in zip(pts[:-1], radii)]
    v = np.concatenate(v + [pts[-1:]])
    f = []
    for k in range(len(pts) - 2):
        for i in range(sides):
            p, q = k * sides + i, k * sides + (i + 1) % sides
            f += [(p, q, q + sides), (p, q + sides, p + sides)]
    last = (len(pts) - 2) * sides
    f += [(last + i, last + (i + 1) % sides, len(v) - 1) for i in range(sides)]
    return v, np.array(f)


def antlers(info):
    """Thick two-point roe antlers; fewer sides and thicker far away, so that they do not vanish."""
    head, k = info["head"], info["skull"]

    def make(lod):
        sides, fat = (3, 1.45) if lod else (5, 1.0)
        meshes = []
        for side in (-1, 1):
            at = lambda x, y, z: head + np.array((side * x, k * 0.7 + y, z))
            beam = [at(0.034, -0.012, 0.008), at(0.090, 0.110, -0.020), at(0.125, 0.250, -0.045)]
            meshes.append(tube(beam, (0.034 * fat, 0.028 * fat), sides))
            meshes.append(tube([beam[1], at(0.105, 0.200, 0.115)], (0.027 * fat,), sides))
        offs = np.cumsum([0] + [len(m[0]) for m in meshes[:-1]])
        v = np.concatenate([m[0] for m in meshes])
        f = np.concatenate([m[1] + o for m, o in zip(meshes, offs)])
        return v, f, np.tile(lin("EDD9B0"), (len(v), 1))

    return make


def ears(b, info, mid, tip, radii):
    """Replaces the pointed cone ears by two-piece leaf shaped ones. `mid`, `tip`: offsets from the ear bone."""
    info["ears"] = []
    for side, S in ((1, "L"), (-1, "R")):
        i = b.names.index("ear." + S)
        b.shapes = [s for s in b.shapes if s[0] != i]
        root = np.array(b.heads[i], float)
        m, t = root + np.array(mid) * (side, 1, 1), root + np.array(tip) * (side, 1, 1)
        b.cap("ear." + S, root - (0, 0.008, 0), m, radii[0], radii[1], 0.008)
        b.cap("ear." + S, m, t, radii[1], radii[2], 0.008)
        info["ears"].append((root, t))


def planted(b, q, k, stoop, stride=(0.02, -0.21)):
    """Pitches the spine by `stoop`; one fore hoof steps forward, the other back (two-bone IK), both on the ground."""
    ix = b.names.index
    at = lambda name: np.array(b.heads[ix(name)], float)[1:]                        # (y, z): the sagittal plane
    angle = lambda v: np.arctan2(v[..., 1], v[..., 0])                              # grows with qx
    pivot, t = at("spine"), stoop * k
    q[:, ix("spine")] = qx(t)
    for side, step in zip("LR", stride):
        names = [f"fore_{part}.{side}" for part in ("upper", "lower", "paw")]
        s0, e0, w0 = (at(n) for n in names)
        v = s0 - pivot
        goal = w0 + np.c_[0.035 * np.sin(np.pi * k), step * k]                      # lifted while it steps
        s1 = pivot + np.c_[v[0] * np.cos(t) - v[1] * np.sin(t), v[0] * np.sin(t) + v[1] * np.cos(t)]
        a, c = np.linalg.norm(e0 - s0), np.linalg.norm(w0 - e0)
        d = np.clip(np.linalg.norm(goal - s1, axis=1), abs(a - c) + 1e-4, a + c - 1e-4)
        cross = lambda u, v: u[0] * v[1] - u[1] * v[0]
        bend = np.sign(cross(w0 - s0, e0 - s0))                                     # the knee keeps its side
        up = angle(goal - s1) + bend * np.arccos(np.clip((a * a + d * d - c * c) / (2 * a * d), -1, 1))
        e1 = s1 + a * np.c_[np.cos(up), np.sin(up)]
        turn = lambda x: (x + np.pi) % (2 * np.pi) - np.pi
        up_g = turn(up - angle(e0 - s0)) * (k > 0)
        low_g = turn(angle(goal - e1) - angle(w0 - e0)) * (k > 0)
        for name, local in zip(names, (up_g - t, low_g - up_g, -low_g)):
            q[:, ix(name)] = qx(local)


def grazing(b, s, neck, head, chest, stoop=0.0):
    """`quad_clips` plus a loop with the head in the grass, nibbling."""
    out = quad_clips(b, s)
    ix = b.names.index
    t, q = keys(4.0, 30, len(b.names))
    k = ramp(0.0, 0.8, t) * (1 - ramp(3.2, 4.0, t))
    nibble = 0.07 * np.sin(TAU * t * 2.5) * k
    q[:, ix("chest")] = qx(chest * k)
    q[:, ix("neck")] = qx(neck * k)
    q[:, ix("head")] = qx(head * k + nibble)
    if stoop:
        planted(b, q, k, stoop)
    for side, o in (("L", 0.0), ("R", 1.7)):
        q[:, ix("ear." + side)] = qy(0.2 * np.sin(TAU * t / 2.0 + o))
    out["peck"] = {"t": t, "rot": q}
    return out


def rabbit():
    shape = dict(height=0.13, length=0.13, girth=0.072, leg=0.020, neck=(0, 0.052, 0.030), skull=0.058,
                 muzzle=0.0, nose=0.36, ear=(0.02, 0.13, -0.02), earbase=0.022,
                 tail=((0, 0.006, -0.010), (0, 0.004, -0.006), (0, 0.002, -0.003)), tailr=0.054, walk=0.6,
                 run=0.32, wag=0)
    b, info = quadruped(shape)
    ears(b, info, (0.022, 0.085, -0.014), (0.036, 0.165, -0.032), (0.019, 0.027, 0.014))
    for x in (-1, 1):                                  # the big round haunch and the long hind foot of a sitting rabbit
        S = "L" if x > 0 else "R"
        b.cap("hips", (x * 0.050, 0.108, -0.062), (x * 0.052, 0.082, -0.048), 0.050, 0.044, 0.030)
        b.cap("hind_paw." + S, (x * 0.052, 0.018, -0.075), (x * 0.056, 0.017, 0.005), 0.017, 0.019, 0.016)
    info["scut"] = np.array((0.0, 0.158, -0.150))
    return shape, b, info


def deer():
    shape = dict(height=0.76, length=0.62, girth=0.155, leg=0.042, neck=(0, 0.45, 0.19), skull=0.104,
                 muzzle=0.070, nose=0.44, ear=(0.12, 0.11, -0.03), earbase=0.040,
                 tail=((0, -0.01, -0.030), (0, -0.02, -0.020), (0, -0.02, -0.012)), tailr=0.034, walk=1.1,
                 run=0.55, wag=0)
    b, info = quadruped(shape)
    ears(b, info, (0.095, 0.035, -0.012), (0.175, 0.070, -0.030), (0.032, 0.052, 0.012))
    return shape, b, info


def pair(name, animal, colour, neck, head, chest, look, stoop=0.0):
    shape, b, info = animal
    if name == "deer":
        look = dict(look, extra=antlers(info))
    for lod in (0, 1):
        build(name, b, info, colour, grazing(b, shape, neck, head, chest, stoop), look, lod=lod)


def main():
    os.makedirs(BUILD, exist_ok=True)
    pair("rabbit", rabbit(), rabbit_colour, 1.05, -0.15, 0.28,
         dict(voxel=0.0042, skin_tris=1800, soft=0.010, strands=1379, fur=0.014, width=0.0026, stand=0.35,
              eye=0.0128, iris="140C08", nose=0.0075, nosecol="C4676E"))
    pair("deer", deer(), deer_colour, 2.1, -1.3, 0.0,
         dict(voxel=0.011, skin_tris=3600, soft=0.024, strands=1700, fur=0.024, width=0.0060, stand=0.18,
              eye=0.0230, iris="140C08", nose=0.026, nosecol="120E0C"), stoop=0.35)


if __name__ == "__main__":
    main()
