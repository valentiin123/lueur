"""Pompli v7 rig: bones as smooth weight fields, pose parameters and the clips. Numpy only."""
import math

import numpy as np

import pompli_v7_shape as sh

FPS = 24
S = sh.BODY
PI = math.pi

# light by emotion: intensity multiplier, centre height offset (m), size multiplier, warm colour, pulse (depth, Hz)
LIGHT = dict(
    calme=(1.00, 0.000, 1.00, (1.000, 0.905, 0.765), (0.06, 0.33)),
    joie=(1.08, 0.012, 1.10, (1.000, 0.850, 0.640), (0.12, 2.0)),
    surprise=(1.08, 0.025, 1.18, (1.000, 0.950, 0.870), (0.00, 1.0)),
    triste=(0.55, -0.050, 0.85, (0.760, 0.840, 1.000), (0.05, 0.2)),
    sommeil=(0.45, -0.030, 0.95, (1.000, 0.780, 0.580), (0.28, 0.22)),
    effort=(1.08, -0.012, 0.80, (1.000, 0.760, 0.520), (0.14, 5.0)),
)


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def full(p, mouth="sourire"):
    q = dict(sq=1.0, lean_x=0.0, lean_y=0.0, roll=0.0, hop=0.0, foot_l=(0.0, 0.0), foot_r=(0.0, 0.0),
             arm_l=(sh.ARM["out"], sh.ARM["fwd"], 0.0), arm_r=(sh.ARM["out"], sh.ARM["fwd"], 0.0),
             blink=0.0, lid_curve=0.0, eye_size=1.0, mouth={mouth: 1.0}, light=1.0, light_dz=0.0, light_size=1.0,
             light_tint=LIGHT["calme"][3], hair_lag=0.0, hair_side=0.0, hair_back=0.0, wind=0.04)
    q.update(p)
    return q


def emotion(name, t, amount=1.0, **kw):
    """Light parameters of an emotion, blended from calm by amount, with its pulse."""
    a, b = LIGHT["calme"], LIGHT[name]
    mix = lambda i: a[i] + (b[i] - a[i]) * amount  # noqa: E731
    depth, hz = b[4]
    d = dict(light=mix(0) * (1 + depth * math.sin(2 * PI * hz * t)), light_dz=mix(1), light_size=mix(2),
             light_tint=tuple(a[3][i] + (b[3][i] - a[3][i]) * amount for i in range(3)))
    d.update(kw)
    return d


def weights(X):
    """Bone weights as functions of the rest position: top (bend), foot_l, foot_r."""
    top = np.clip(X[:, 2] / S["top"], 0, 1.15) ** 2
    low = smooth((0.145 - X[:, 2]) / 0.135)
    left = smooth((-X[:, 0] + 0.012) / 0.065)
    right = smooth((X[:, 0] + 0.012) / 0.065)
    return top, low * left, low * right


def deform(X, q):
    """Rest positions -> posed. Squash/stretch keeps the volume; feet and bend have no joint line."""
    shape = X.shape
    X = X.reshape(-1, 3)
    top, fl, fr = weights(X)
    s = q["sq"]
    bell = np.sin(PI * np.clip(X[:, 2] / S["top"], 0, 1))
    wide = s ** -0.5 * (1 + 0.45 * (1 - s) * (bell - 0.66))
    Y = X * np.stack((wide, wide, np.full(len(X), s)), 1)
    Y[:, 0] += q["lean_x"] * top
    Y[:, 1] += q["lean_y"] * top
    Y[:, 2] -= (q["lean_x"] ** 2 + q["lean_y"] ** 2) * top / (2 * S["top"])
    for w, (dy, dz) in ((fl, q["foot_l"]), (fr, q["foot_r"])):
        Y[:, 1] += dy * w
        Y[:, 2] += dz * w
    if q["roll"]:
        c, sn = math.cos(q["roll"]), math.sin(q["roll"])
        x, z = Y[:, 0].copy(), Y[:, 2].copy()
        Y[:, 0] = c * x + sn * z
        Y[:, 2] = -sn * x + c * z
    Y[:, 2] = np.maximum(Y[:, 2] + q["hop"], 0.0012)
    return Y.reshape(shape)


def arm_dir(side, out, fwd):
    o, f = math.radians(out), math.radians(fwd)
    return np.array((side * math.sin(o) * math.cos(f), -math.sin(f), -math.cos(o) * math.cos(f)))


def rotation_between(a, b):
    v, c = np.cross(a, b), float(a @ b)
    if c < -0.9999:
        return np.diag((1.0, -1.0, -1.0))
    K = np.array(((0, -v[2], v[1]), (v[2], 0, -v[0]), (-v[1], v[0], 0)))
    return np.eye(3) + K + K @ K / (1 + c)


def arm_matrix(a, q, angles):
    """One joint at the shoulder: swing anywhere, plus roll about the stick."""
    side = a["side"]
    out, fwd, roll = angles
    rest = sh.rest_axis(side)
    r = math.radians(roll) * side
    Rz = np.array(((math.cos(r), -math.sin(r), 0), (math.sin(r), math.cos(r), 0), (0, 0, 1)))
    c, sn = math.cos(q["roll"]), math.sin(q["roll"])
    Rb = np.array(((c, 0, sn), (0, 1, 0), (-sn, 0, c)))
    M = Rb @ rotation_between(rest, sh.unit(arm_dir(side, out, fwd))) @ sh.frame(rest) @ Rz
    return M, deform(a["shoulder"][None], q)[0]


def pulse(t, t0, width=0.18):
    u = (t - t0) / width
    return math.sin(PI * u) ** 2 if 0 < u < 1 else 0.0


def keys(t, table):
    """Smooth interpolation of [(time, value), ...]."""
    if t <= table[0][0]:
        return table[0][1]
    for (a, va), (b, vb) in zip(table, table[1:]):
        if t <= b:
            u = smooth((t - a) / (b - a))
            return va + (vb - va) * u
    return table[-1][1]


REST = sh.ARM["out"]


def idle(t):
    br = math.sin(2 * PI * t / 3.0)
    swing = 3.5 * math.sin(2 * PI * t / 3.0 - 0.9)
    return emotion("calme", t, sq=1 + 0.022 * br, light=1 + 0.09 * br, blink=max(pulse(t, 1.15), pulse(t, 2.35, 0.16)),
                   arm_l=(REST + swing, 6, 0), arm_r=(REST + swing, 6, 0), lean_x=0.004 * math.sin(2 * PI * t / 3.0))


def walk(t):
    w = 2 * PI * t / 0.9
    s, c = math.sin(w), math.cos(w)
    return emotion("calme", t, foot_l=(-0.052 * c, 0.042 * max(s, 0)), foot_r=(0.052 * c, 0.042 * max(-s, 0)),
                   roll=0.055 * s, sq=1 + 0.022 * math.cos(2 * w), hop=0.012 * abs(c), lean_y=-0.008,
                   arm_l=(28, 6 - 24 * c, 0), arm_r=(28, 6 + 24 * c, 0), hair_side=0.05 * math.sin(w - 0.8),
                   hair_lag=0.004 * math.sin(2 * w - 1.0))


def run(t):
    w = 2 * PI * t / 0.5
    s, c = math.sin(w), math.cos(w)
    air = abs(s) ** 1.3
    return emotion("joie", t, 0.45, foot_l=(-0.095 * c, 0.092 * max(s, 0)), foot_r=(0.095 * c, 0.092 * max(-s, 0)),
                   roll=0.035 * s, sq=0.90 + 0.19 * air, hop=0.058 * air, lean_y=-0.095,
                   arm_l=(48, -20 - 55 * c, 0), arm_r=(48, -20 + 55 * c, 0), mouth={"rieuse": 1.0},
                   hair_back=-0.30, hair_lag=0.012 * math.cos(2 * w), wind=0.12, blink=0.12, lid_curve=-0.3)


def _jump_tables():
    sq = [(0, 1.0), (0.30, 1.0), (0.68, 0.72), (0.82, 1.22), (1.05, 1.11), (1.25, 1.02), (1.45, 1.10),
          (1.58, 0.72), (1.78, 1.12), (2.00, 0.95), (2.20, 1.0)]
    t = np.arange(0, 2.4, 1 / (FPS * 20))
    s = np.array([keys(x, sq) for x in t])
    u = np.clip((t - 0.78) / 0.76, 0, 1)
    z = np.where((t > 0.78) & (t < 1.54), 0.165 * 4 * u * (1 - u), 0)
    vel = np.convolve(np.gradient(z + 0.23 * s, t), np.ones(50) / 50, mode="same")
    acc = np.gradient(vel, t)
    y, v, w, dt = 0.0, 0.0, 2 * PI * 3.2, t[1] - t[0]
    lag = np.zeros(len(t))
    for i in range(len(t)):
        v += (-w * w * y - 2 * 0.22 * w * v - 2.8 * acc[i]) * dt
        y += v * dt
        lag[i] = y
    return sq, t, z, lag


JUMP = _jump_tables()


def jump(t):
    sq, tt, z, lag = JUMP
    out = keys(t, [(0, REST), (0.66, 16), (0.90, 128), (1.20, 104), (1.55, 70), (1.70, 26), (2.0, REST)])
    fwd = keys(t, [(0, 6), (0.66, -24), (0.90, 14), (1.55, 20), (1.70, 4), (2.2, 6)])
    air = smooth((t - 0.8) / 0.15) * (1 - smooth((t - 1.38) / 0.16))
    mouth = {"rieuse": float(air), "sourire": float(1 - air)}
    if 0.45 < t < 0.8:
        mouth = {"effort": 1.0}
    return emotion("joie", t, float(air), sq=keys(t, sq), hop=float(np.interp(t, tt, z)),
                   hair_lag=float(np.interp(t, tt, lag)), arm_l=(out, fwd, 0), arm_r=(out, fwd, 0), mouth=mouth,
                   foot_l=(0.0, 0.030 * float(air)), foot_r=(0.0, 0.030 * float(air)),
                   blink=keys(t, [(0.4, 0), (0.6, 0.5), (0.82, 0), (1.54, 0), (1.62, 0.9), (1.85, 0)]))


def joy(t):
    b = abs(math.sin(2 * PI * t * 1.6))
    wave = math.sin(2 * PI * t * 3.2)
    return emotion("joie", t, hop=0.028 * b, sq=0.94 + 0.10 * b, arm_l=(132 + 18 * wave, 20, 0),
                   arm_r=(132 - 18 * wave, 20, 0), mouth={"joie": 1.0}, blink=0.92, lid_curve=1.1,
                   roll=0.05 * math.sin(2 * PI * t * 1.6), hair_lag=-0.006 * math.cos(2 * PI * t * 3.2))


def surprise(t):
    a = keys(t, [(0, 0), (0.25, 0), (0.42, 1), (1.3, 1), (1.6, 0.35)])
    return emotion("surprise", t, a, sq=keys(t, [(0, 1), (0.25, 0.92), (0.40, 1.14), (0.62, 1.03), (1.6, 1)]),
                   hop=0.032 * pulse(t, 0.3, 0.3), eye_size=1 + 0.20 * a, mouth={"o": a, "sourire": 1 - a},
                   arm_l=(REST + 62 * a, 16 * a, 0), arm_r=(REST + 62 * a, 16 * a, 0), lean_y=0.022 * a)


def sad(t):
    a = smooth(t / 0.9)
    sigh = pulse(t, 1.3, 0.9)
    return emotion("triste", t, a, sq=1 - 0.055 * a + 0.03 * sigh, lean_y=-0.042 * a, mouth={"triste": a, "sourire": 1 - a},
                   blink=0.34 * a, lid_curve=-0.5, arm_l=(REST - 17 * a, 6, 0), arm_r=(REST - 17 * a, 6, 0))


def sleep(t):
    br = math.sin(2 * PI * t / 3.0)
    return emotion("sommeil", t, sq=0.93 + 0.035 * br, lean_x=0.030, lean_y=-0.012, mouth={"dodo": 1.0},
                   blink=1.0, lid_curve=-0.75, arm_l=(20, 2, 0), arm_r=(20, 2, 0), wind=0.02)


def effort(t):
    a = smooth(t / 0.45)
    shake = math.sin(2 * PI * 9 * t) * a
    return emotion("effort", t, a, sq=1 - 0.13 * a + 0.008 * shake, lean_y=-0.05 * a, lean_x=0.004 * shake,
                   mouth={"effort": a, "sourire": 1 - a}, blink=0.62 * a, lid_curve=-0.9,
                   arm_l=(REST + 22 * a, 6 + 66 * a + 3 * shake, 0), arm_r=(REST + 22 * a, 6 + 66 * a - 3 * shake, 0),
                   foot_l=(-0.022 * a, 0.0), foot_r=(0.022 * a, 0.0))


def arms(t):
    """The joint: down, sideways, forward, one circle, spin about the axis."""
    lo = keys(t, [(0, REST), (0.5, 92), (1.0, 92), (1.5, 24), (2.0, 34), (2.6, 34), (3.0, REST)])
    lf = keys(t, [(0, 6), (1.0, 6), (1.5, 88), (2.0, 88), (2.6, 6)])
    roll = keys(t, [(2.0, 0), (3.0, 360)])
    circle = smooth((t - 3.0) / 0.3) * (1 - smooth((t - 3.9) / 0.3))
    w = 2 * PI * (t - 3.0) / 1.1
    out = lo + circle * (62 + 48 * math.cos(w) - lo)
    fwd = lf + circle * (52 * math.sin(w) - lf)
    return emotion("calme", t, arm_l=(out, fwd, roll), arm_r=(out, fwd, roll), blink=pulse(t, 1.7),
                   mouth={"sourire": 1.0})


def light_tour(t):
    """Calm, joy, surprise, sadness, sleep, effort: one second each, cross-faded."""
    names = ("calme", "joie", "surprise", "triste", "sommeil", "effort")
    mouths = ("sourire", "joie", "o", "triste", "dodo", "effort")
    i = min(int(t), 5)
    u = smooth((t - i) / 0.3)
    prev = max(i - 1, 0)
    a, b = emotion(names[prev], t), emotion(names[i], t)
    d = {k: (tuple(np.array(a[k]) * (1 - u) + np.array(b[k]) * u) if k == "light_tint" else a[k] * (1 - u) + b[k] * u)
         for k in a}
    d["mouth"] = {mouths[i]: u, mouths[prev]: 1 - u} if i else {mouths[0]: 1.0}
    d["blink"] = 1.0 * u if i == 4 else (0.9 * u if i == 1 else 0.0)
    d["lid_curve"] = 1.1 if i == 1 else -0.7
    return d


def mouths(t):
    seq = ("sourire", "rieuse", "chaton", "o", "grand", "triste", "dodo", "effort", "joie")
    x = t / 0.42
    i = min(int(x), len(seq) - 1)
    u = smooth((x - i) / 0.5)
    return dict(mouth={seq[i]: u, seq[max(i - 1, 0)]: 1 - u} if i else {seq[0]: 1.0})


CLIPS = {
    "attente": dict(pose=idle, seconds=3.0, az=16),
    "marche": dict(pose=walk, seconds=1.8, az=40, step=1),
    "course": dict(pose=run, seconds=1.0, az=52, step=1),
    "saut": dict(pose=jump, seconds=2.25, az=30, width=1.02, z=0.36, step=1),
    "joie": dict(pose=joy, seconds=1.25, az=12, width=0.88, z=0.28, step=1),
    "surprise": dict(pose=surprise, seconds=1.7, az=18),
    "triste": dict(pose=sad, seconds=2.4, az=22),
    "sommeil": dict(pose=sleep, seconds=3.0, az=18),
    "effort": dict(pose=effort, seconds=1.5, az=40),
    "bras": dict(pose=arms, seconds=4.25, az=26, width=0.90),
    "lumiere": dict(pose=light_tour, seconds=6.0, az=8, step=3),
    "bouches": dict(pose=mouths, seconds=3.8, az=0, width=0.34, z=0.245, step=2, env="jour"),
}
