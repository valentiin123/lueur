"""Pompli v8 shape (numpy only): taller egg on two wide flat soles, pill arms, morphable mouth.

Axes: Z up, the hero faces -Y, ground at z = 0, metres.
"""
import numpy as np

import pompli_v6_shape as v6
from pompli_v6_shape import KEPT, march, normal, surface_nets  # noqa: F401  (same meshing as v6)

V6 = KEPT[2]                                   # "3 Boule", the base Valentin picked
EYE_FROM_TOP = V6["top"] - V6["eyez"]          # kept in absolute distance

# sink: the egg's lower half is aimed below the floor, so it is cut where it is still wide (broad soles)
BODY = dict(V6, name="v8", rx=0.203, ry=0.188, top=0.482, zc=0.220, nlow=3.2, pear=0.085, sink=0.065,
            square=0.4, sole_square=0.55, sole=0.015, notchw=0.050, notchh=0.078, blend=0.034, eyex=0.062, eyew=0.0200, eyeh=0.0242)
BODY["eyez"] = BODY["top"] - EYE_FROM_TOP


# v9: profile only. The shape is scaled in depth by a smooth factor of the height, so the front view (x, z)
# is mathematically the same as v8. Slimmer belly, legs thinning a little towards the ground.
DEPTH_Z = (0.000, 0.045, 0.095, 0.145, 0.200, 0.270, 0.340, 0.410, 0.482)
DEPTH_K = (0.828, 0.866, 0.898, 0.884, 0.860, 0.870, 0.910, 0.950, 0.970)
_Zs = np.linspace(-0.06, 0.56, 621)
_Ks = np.convolve(np.pad(np.interp(_Zs, DEPTH_Z, DEPTH_K), 25, mode="edge"), np.ones(51) / 51, mode="valid")


def depth(z):
    return np.interp(z, _Zs, _Ks)


def sdf(p, s):
    k = depth(p[..., 2])
    return sdf_v8(np.stack((p[..., 0], p[..., 1] / k, p[..., 2]), -1), s) * 0.9


def sdf_v8(p, s):
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    w = np.clip((s["zc"] - z) / 0.16, 0, 1)
    rz = s["top"] - s["zc"] + (s["zc"] + s["sink"] - s["top"] + s["zc"]) * w * w * (3 - 2 * w)
    t = np.clip((z - s["zc"]) / rz, -1, 1)
    k = 1 - s["pear"] * np.clip((z - s["zc"]) / (s["top"] - s["zc"]), -0.8, 1)
    g = np.clip((0.22 - z) / 0.20, 0, 1)
    f_ = np.clip((0.12 - z) / 0.11, 0, 1)
    m = 2 + s["square"] * g * g * (3 - 2 * g) + s["sole_square"] * f_ * f_ * (3 - 2 * f_)   # squarer soles
    q = (np.abs(x / (s["rx"] * k)) ** m + np.abs(y / (s["ry"] * k)) ** m) ** (1 / m)
    h = np.clip((s["zc"] - z) / (0.8 * rz), 0, 1)
    n = 2 + (s["nlow"] - 2) * h * h * (3 - 2 * h)
    f = (q ** n + np.abs((z - s["zc"]) / rz) ** n) ** (1 / n) - 1
    d = f * np.minimum(rz, s["ry"])
    nh, nw = s["notchh"], s["notchw"]
    nh = nh * (1 - 0.22 * np.clip(np.abs(y) / s["ry"], 0, 1) ** 2)
    e = (np.abs(x / nw) ** 2.4 + (np.maximum(z + 0.004, 0) / (nh + 0.004)) ** 2.4) ** (1 / 2.4)
    d = -v6.smin(-d, (e - 1) * nw, s["blend"])
    return -v6.smin(-d, z - 0.001, s["sole"])                       # flat sole, rounded edge


v6.sdf = sdf                                   # march, normal and surface_nets read the module global

MOUTH_DZ = 0.041                               # mouth centre below the eye centres
LIGHT_CENTRE = np.array((0.0, 0.0, 0.232))     # v9: a tall soft ball near mid height (no forehead spot)

# ---------------------------------------------------------------- arms: one pill, one joint
# radius r all along (no swelling); flat_in: half thickness towards the body, flat_out: away from it (x r)
ARM = dict(z=0.224, out=30.0, fwd=14.0, r=0.0295, taper=0.82, inset=0.017, root=-0.012, flat_in=1.0, flat_out=1.0,
           melt=0.080)  # v9: round, a little thinner at the shoulder, root melted into the flank
LENGTHS = {"longs": 0.140}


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


def pill_profile(length, n=10):
    """(z, radius, normal (along, radial)) of a capsule from ARM['root'] to length."""
    r, z0 = ARM["r"], ARM["root"]
    a = np.linspace(-np.pi / 2, 0, n)
    b = np.linspace(0, np.pi / 2, n)
    mid = np.linspace(z0 + r, length - r, 12)[1:-1]
    z = np.concatenate((z0 + r + r * np.sin(a), mid, length - r + r * np.sin(b)))
    rad = np.concatenate((r * np.cos(a), np.full(len(mid), r), r * np.cos(b)))
    nrm = np.concatenate((np.stack((np.sin(a), np.cos(a)), 1), np.tile((0.0, 1.0), (len(mid), 1)),
                          np.stack((np.sin(b), np.cos(b)), 1)))
    k = np.clip((z - 0.0) / (0.65 * length), 0, 1)
    rad = rad * (ARM["taper"] + (1.04 - ARM["taper"]) * k * k * (3 - 2 * k))
    return z, rad, nrm


def squash_x(c, side, flat):
    """Half thickness along local x. In the arm frame at rest, local +x points outwards when side = -1."""
    fin, fout = flat or (ARM["flat_in"], ARM["flat_out"])
    return np.where(c * -side > 0, fout, fin)


def frame(axis):
    """3x3, columns: two radial directions then the axis."""
    ref = np.array((0.0, 1.0, 0.0))
    a = unit(np.cross(ref, axis))
    return np.stack((a, np.cross(axis, a), axis), 1)


def arm_mesh(length, side, flat=None, lon=24):
    """Arm in its own frame: joint at origin, axis +Z. Returns verts, faces."""
    z, r, _ = pill_profile(length)
    z, r = z[1:-1], r[1:-1]
    ph = np.arange(lon) / lon * 2 * np.pi
    c = np.cos(ph) * squash_x(np.cos(ph), side, flat)
    V = np.stack((r[:, None] * c, r[:, None] * np.sin(ph), np.repeat(z[:, None], lon, 1)), -1).reshape(-1, 3)
    V = np.concatenate((V, [(0, 0, length), (0, 0, ARM["root"])]))
    n = len(z)
    F = []
    for i in range(n - 1):
        for j in range(lon):
            a, b = i * lon + j, i * lon + (j + 1) % lon
            F.append([a, b, b + lon, a + lon])
    for j in range(lon):
        F.append([(n - 1) * lon + j, (n - 1) * lon + (j + 1) % lon, n * lon])
        F.append([(j + 1) % lon, j, n * lon + 1])
    return V, F


def arm_sample(length, side, n, rng, flat=None):
    """Random points and normals on the pill, plus u (0..1)."""
    z, r, nrm = pill_profile(length, 24)
    area = 0.5 * (r[1:] + r[:-1]) * np.hypot(np.diff(z), np.diff(r))
    i = rng.choice(len(area), n, p=area / area.sum())
    k = rng.random(n)
    zz = z[i] + (z[i + 1] - z[i]) * k
    rr = r[i] + (r[i + 1] - r[i]) * k
    nn = unit(nrm[i] + (nrm[i + 1] - nrm[i]) * k[:, None])
    ph = rng.uniform(0, 2 * np.pi, n)
    f = squash_x(np.cos(ph), side, flat)
    P = np.stack((rr * np.cos(ph) * f, rr * np.sin(ph), zz), 1)
    N = unit(np.stack((nn[:, 1] * np.cos(ph) / f, nn[:, 1] * np.sin(ph), nn[:, 0]), 1))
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
        w, c = 0.0140, -0.0030 * (t * t - 0.4)                  # lips pressed tight
        return w, c + line * 1.6, c - line * 1.6
    if kind == "joie":
        w = 0.0185
        top = 0.0050 * (t * t - 0.3)
        return w, top, top - 0.002 - 0.0175 * end ** 1.2
    if kind == "peur":                                      # small, open, trembling
        wob = 0.0016 * np.sin(3 * np.pi * t)
        return 0.0100, 0.0042 * end + wob * end, -0.0075 * end + wob * end
    if kind == "fier":                                      # broad closed smile, one corner higher
        w, c = 0.0185, 0.0095 * (t * t - 0.5) + 0.0016 * t
        return w, c + line, c - line
    if kind == "gene":                                      # tiny wavy line
        w, c = 0.0095, 0.0022 * np.sin(np.pi * 3.0 * t)
        return w, c + line * 0.85, c - line * 0.85
    if kind == "curieux":                                   # small round "oh?"
        return 0.0048, 0.0052 * end, -0.0050 * end
    raise ValueError(kind)


MOUTHS = ("sourire", "rieuse", "chaton", "o", "grand", "triste", "dodo", "effort", "joie", "peur", "fier", "gene", "curieux")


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


def melt(X, axis_origin, axis):
    """v9 shoulder: arm points near the joint are drawn down onto the body skin (engine: a second skin weight).
    X: posed points (..., 3) at rest scale. Weight 1 at the joint, 0 after ARM['melt'] metres."""
    shape = X.shape
    X = X.reshape(-1, 3)
    u = np.clip((X - axis_origin) @ axis / ARM["melt"], 0, 1)
    w = 1 - u * u * (3 - 2 * u)
    i = np.nonzero(w > 1e-3)[0]
    if len(i):
        d = sdf(X[i], BODY) / 0.9
        n = normal(X[i], BODY)
        pull = np.clip(d - 0.004, 0, 0.05) * w[i] * 0.85
        X = X.copy()
        X[i] -= n * pull[:, None]
    return X.reshape(shape)
