"""Pompli v7 shape (numpy only): the v6 "Boule" grown into a taller egg, stick arms, morphable mouth.

Axes: Z up, the hero faces -Y, ground at z = 0, metres.
"""
import numpy as np

from pompli_v6_shape import KEPT, march, normal, sdf, surface_nets  # noqa: F401  (same field as v6)

V6 = KEPT[2]                                   # "3 Boule", the base Valentin picked
EYE_FROM_TOP = V6["top"] - V6["eyez"]          # kept in absolute distance

BODY = dict(V6, name="v7 oeuf", rx=0.212, ry=0.196, top=0.472, zc=0.218, nlow=2.5, pear=0.11,
            notchw=0.063, notchh=0.084, blend=0.050, eyex=0.061, eyew=0.0190, eyeh=0.0232)
BODY["eyez"] = BODY["top"] - EYE_FROM_TOP

MOUTH_DZ = 0.041                               # mouth centre below the eye centres
LIGHT_CENTRE = np.array((0.0, 0.0, 0.285))     # well above mid height (0.236)

# ---------------------------------------------------------------- arms: one stick, one joint
ARM = dict(z=0.213, out=36.0, fwd=15.0, r0=0.026, r1=0.0150, inset=0.008)
LENGTHS = {"courts": 0.088, "moyens": 0.110, "longs": 0.132}


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def shoulder(side, s=BODY, z=None):
    """Joint position: just under the skin on the flank. side: -1 or +1 along x."""
    z = ARM["z"] if z is None else z
    o = np.array([(side * 0.5, 0.0, z)])
    d = np.array((-side, 0.0, 0.0))
    _, p = march(o, d, s)
    return p[0] - np.array((side * ARM["inset"], 0.0, 0.0))


def rest_axis(side):
    """Unit vector from the shoulder to the tip at rest: down, a little out and forward."""
    o, f = np.radians(ARM["out"]), np.radians(ARM["fwd"])
    return unit(np.array((side * np.sin(o), -np.sin(f), -np.cos(o) * np.cos(f))))


def arm_radius(u):
    """Radius along the stick, u: 0 joint .. 1 tip. Flared at the root so the coat runs on."""
    flare = np.clip(1 - u / 0.42, 0, 1) ** 2
    return ARM["r1"] + (ARM["r0"] - ARM["r1"]) * flare + 0.0022 * np.clip(1 - u, 0, 1)


def arm_profile(length, n=18):
    """(u along axis in metres, radius, normal (along, radial)) including the round tip."""
    u = np.linspace(0, 1, n)
    z = u * (length - ARM["r1"])
    r = arm_radius(u)
    a = np.linspace(0, np.pi / 2, 7)[1:]
    z = np.concatenate((z, z[-1] + ARM["r1"] * np.sin(a)))
    r = np.concatenate((r, ARM["r1"] * np.cos(a)))
    dz, dr = np.gradient(z), np.gradient(r)
    nrm = unit(np.stack((-dr, dz), 1))
    nrm[-1] = (1, 0)
    return z, r, nrm


def frame(axis):
    """3x3, columns: two radial directions then the axis."""
    ref = np.array((0.0, 1.0, 0.0))
    a = unit(np.cross(ref, axis))
    return np.stack((a, np.cross(axis, a), axis), 1)


def arm_mesh(length, lon=20):
    """Arm in its own frame: joint at origin, axis +Z. Returns verts, faces."""
    z, r, _ = arm_profile(length)
    ph = np.arange(lon) / lon * 2 * np.pi
    V = np.stack((r[:-1, None] * np.cos(ph), r[:-1, None] * np.sin(ph), np.repeat(z[:-1, None], lon, 1)), -1)
    V = V.reshape(-1, 3)
    V = np.concatenate((V, [(0, 0, z[-1]), (0, 0, -0.004)]))
    n = len(z) - 1
    F = []
    for i in range(n - 1):
        for j in range(lon):
            a, b = i * lon + j, i * lon + (j + 1) % lon
            F.append([a, b, b + lon, a + lon])
    for j in range(lon):
        F.append([(n - 1) * lon + j, (n - 1) * lon + (j + 1) % lon, n * lon])
        F.append([(j + 1) % lon, j, n * lon + 1])
    return V, F


def arm_sample(length, n, rng):
    """Random points and normals on the stick, plus u (0..1)."""
    z, r, nrm = arm_profile(length, 40)
    area = 0.5 * (r[1:] + r[:-1]) * np.hypot(np.diff(z), np.diff(r))
    i = rng.choice(len(area), n, p=area / area.sum())
    k = rng.random(n)
    zz = z[i] + (z[i + 1] - z[i]) * k
    rr = r[i] + (r[i + 1] - r[i]) * k
    nn = unit(nrm[i] + (nrm[i + 1] - nrm[i]) * k[:, None])
    ph = rng.uniform(0, 2 * np.pi, n)
    P = np.stack((rr * np.cos(ph), rr * np.sin(ph), zz), 1)
    N = np.stack((nn[:, 1] * np.cos(ph), nn[:, 1] * np.sin(ph), nn[:, 0]), 1)
    return P, N, zz / length


# ---------------------------------------------------------------- mouth: one topology, every expression
MX, MZ = 25, 6          # columns, rows of the lip patch


def mouth_shape(kind, t):
    """t: -1..1 across. Returns (half width, top z, bottom z), metres relative to the mouth centre."""
    end = np.sqrt(np.clip(1 - t * t, 0, 1))
    line = 0.0021 * (0.45 + 0.55 * end)                     # half thickness of a drawn line
    if kind == "sourire":
        w, c = 0.0150, 0.0058 * (t * t - 0.55)
        return w, c + line, c - line
    if kind == "rieuse":
        w = 0.0140
        top = 0.0034 * (t * t - 0.2) + 0.0006
        return w, top, top - 0.0016 - 0.0125 * end ** 1.3
    if kind == "chaton":
        w, c = 0.0172, -0.0056 * np.abs(np.sin(np.pi * t)) ** 0.8 + 0.0022 * t ** 4
        return w, c + line * 0.9, c - line * 0.9
    if kind == "o":
        return 0.0070, 0.0078 * end, -0.0094 * end
    if kind == "grand":                                     # surprise, shout
        return 0.0120, 0.0090 * end, -0.0165 * end
    if kind == "triste":
        w, c = 0.0130, -0.0052 * (t * t - 0.45)
        return w, c + line, c - line
    if kind == "dodo":
        w, c = 0.0062, 0.0 * t
        return w, c + 0.0028 * end, c - 0.0030 * end
    if kind == "effort":
        w, c = 0.0135, 0.0016 * np.sin(np.pi * 2.0 * t)
        return w, c + line * 1.3, c - line * 1.3
    if kind == "joie":
        w = 0.0185
        top = 0.0050 * (t * t - 0.3)
        return w, top, top - 0.002 - 0.0175 * end ** 1.2
    raise ValueError(kind)


MOUTHS = ("sourire", "rieuse", "chaton", "o", "grand", "triste", "dodo", "effort", "joie")


def mouth_flat(kind):
    """(MX*MZ, 2) points (x, z) and the tongue's (MX*MZ, 2); tongue collapses when closed."""
    t = np.linspace(-1, 1, MX)
    w, top, bot = mouth_shape(kind, t)
    v = np.linspace(0, 1, MZ)[:, None]
    lips = np.stack((np.broadcast_to(t * w, (MZ, MX)), top + (bot - top) * v), -1)
    open_ = np.clip((top - bot - 0.0055) / 0.008, 0, 1)
    tt = np.clip(t / 0.74, -1, 1)
    base = bot + 0.0011
    height = 0.46 * (top - bot) * open_ * np.sqrt(np.clip(1 - tt * tt, 0, 1))
    tongue = np.stack((np.broadcast_to(t * w * 0.92, (MZ, MX)), base + height * (1 - v)), -1)
    return lips.reshape(-1, 2), tongue.reshape(-1, 2)


def mouth_faces():
    F = []
    for i in range(MZ - 1):
        for j in range(MX - 1):
            a = i * MX + j
            F.append([a, a + MX, a + MX + 1, a + 1])
    return F


def on_face(xz, lift, s=BODY):
    """Drape flat (x, z) points (z relative to the mouth) on the front of the body."""
    p = np.stack((xz[:, 0], np.full(len(xz), -0.45), xz[:, 1] + s["eyez"] - MOUTH_DZ), 1)
    _, hit = march(p, np.array((0.0, 1.0, 0.0)), s, 200)
    return hit + normal(hit, s) * lift
