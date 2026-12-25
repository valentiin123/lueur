"""Pompli v8 rig: weight fields, volume-preserving squash/stretch, three damped springs, reactions, clips. Numpy only."""
import math

import numpy as np

import pompli_v9_shape as sh

FPS = 24
S = sh.BODY
PI = math.pi
REST = sh.ARM["out"]
FWD = sh.ARM["fwd"]

# ---------------------------------------------------------------- engine parameters (the whole elasticity)
ELASTIC = dict(
    dt=1 / 480,                                   # integration step, semi-implicit Euler
    sq_min=0.88, sq_max=1.09, bulge=0.20,          # v10: firm and soft, no jelly
    squash=0.45,                                  # every squash/stretch target: sq = 1 + (sq - 1) * squash
    body=dict(freq=4.3, zeta=0.62, gain=0.80),    # sq'' = w^2 (target - sq) - 2 z w sq' - gain * a_vertical
    arms=dict(freq=3.7, zeta=0.66, gain=130.0, lo=-7.0, hi=16.0),   # degrees added to "out": same equation
    tips=dict(freq=4.1, zeta=0.62, gain=0.14),    # metres added to the strand tips (times u^1.6)
    pose=dict(freq=4.8, zeta=0.82),               # arm angles chase their targets (barely any overshoot)
)

# light by emotion: intensity, centre height offset (m), size, colour of the heart, pulse (depth, Hz)
LIGHT = dict(
    calme=(1.00, 0.000, 1.00, (1.00, 0.68, 0.32), (0.06, 0.33)),
    joie=(1.08, 0.012, 1.10, (1.00, 0.62, 0.16), (0.10, 2.0)),
    rire=(1.06, 0.006, 1.06, (1.00, 0.60, 0.18), (0.14, 4.2)),
    surprise=(1.10, 0.022, 1.18, (1.00, 0.90, 0.72), (0.00, 1.0)),
    triste=(0.50, -0.055, 0.82, (0.62, 0.74, 1.00), (0.05, 0.2)),
    sommeil=(0.42, -0.035, 0.95, (1.00, 0.68, 0.40), (0.28, 0.22)),
    effort=(1.08, -0.012, 0.82, (1.00, 0.62, 0.30), (0.12, 5.0)),
    peur=(0.66, -0.020, 0.68, (0.80, 0.88, 1.00), (0.22, 7.0)),
    curiosite=(1.02, 0.028, 0.90, (1.00, 0.68, 0.22), (0.07, 1.2)),
    fierte=(1.10, 0.020, 1.22, (1.00, 0.72, 0.30), (0.05, 0.6)),
    gene=(0.90, -0.022, 0.92, (1.00, 0.58, 0.56), (0.10, 1.4)),
)


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def full(p, mouth="sourire"):
    q = dict(sq=1.0, lean_x=0.0, lean_y=0.0, roll=0.0, hop=0.0, foot_l=(0.0, 0.0), foot_r=(0.0, 0.0),
             arm_l=(REST, FWD, 0.0), arm_r=(REST, FWD, 0.0), blink=0.0, lid_curve=0.0, lid_tilt=0.0,
             gaze=(0.0, 0.0), eye_size=1.0, mouth_size=1.0, sweat=0.0, zzz=0.0, spark=0.0, splay=0.0, eye_asym=0.0, chevron=0.0, blush=1.0, mouth={mouth: 1.0}, light=1.0, light_dz=0.0,
             light_size=1.0, light_tint=LIGHT["calme"][3], hair_lag=0.0, hair_side=0.0, hair_back=0.0, wind=0.04)
    q.update(p)
    return q


def emotion(name, t, amount=1.0, **kw):
    a, b = LIGHT["calme"], LIGHT[name]
    mix = lambda i: a[i] + (b[i] - a[i]) * amount  # noqa: E731
    depth, hz = b[4]
    d = dict(light=mix(0) * (1 + depth * math.sin(2 * PI * hz * t)), light_dz=mix(1), light_size=mix(2),
             light_tint=tuple(a[3][i] + (b[3][i] - a[3][i]) * amount for i in range(3)))
    d.update(kw)
    return d


# ---------------------------------------------------------------- deformation
def weights(X):
    top = np.clip(X[:, 2] / S["top"], 0, 1.15) ** 2
    low = smooth((0.145 - X[:, 2]) / 0.135)
    left = smooth((-X[:, 0] + 0.012) / 0.065)
    right = smooth((X[:, 0] + 0.012) / 0.065)
    return top, low * left, low * right


def _bulge_stats():
    """Mean and variance of sin(pi z / H) weighted by the cross-section area: makes the squash keep the volume."""
    h = 0.008
    x, y = np.arange(-0.26, 0.26, h), np.arange(-0.25, 0.25, h)
    z = np.arange(h / 2, S["top"], h)
    X, Y = np.meshgrid(x, y)
    A = np.array([(sh.sdf(np.stack((X, Y, np.full_like(X, k)), -1), S) < 0).sum() for k in z], float)
    bell = np.sin(PI * z / S["top"])
    mean = float((A * bell).sum() / A.sum())
    return mean, float((A * (bell - mean) ** 2).sum() / A.sum()), z, A / A.sum()


BELL_MEAN, BELL_VAR, _Z, _AREA = _bulge_stats()


def widen(sq, z):
    """Horizontal scale at rest height z so that the volume stays that of the rest shape."""
    k = ELASTIC["bulge"] * (1 - sq)
    bell = np.sin(PI * np.clip(z / S["top"], 0, 1))
    return (1 + k * (bell - BELL_MEAN)) / math.sqrt(sq * (1 + k * k * BELL_VAR))


def deform(X, q):
    shape = X.shape
    X = X.reshape(-1, 3)
    top, fl, fr = weights(X)
    s = q["sq"]
    wide = widen(s, X[:, 2])
    Y = X * np.stack((wide, wide, np.full(len(X), s)), 1)
    Y[:, 0] += q["lean_x"] * top
    Y[:, 1] += q["lean_y"] * top
    Y[:, 2] -= (q["lean_x"] ** 2 + q["lean_y"] ** 2) * top / (2 * S["top"])
    for w, (dy, dz) in ((fl, q["foot_l"]), (fr, q["foot_r"])):
        Y[:, 1] += dy * w
        Y[:, 2] += dz * w
    Y[:, 0] += q["splay"] * (fr - fl)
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
    """One joint at the shoulder: swing anywhere, plus roll about the pill's axis."""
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
    if t <= table[0][0]:
        return table[0][1]
    for (a, va), (b, vb) in zip(table, table[1:]):
        if t <= b:
            u = smooth((t - a) / (b - a))
            return va + (vb - va) * u
    return table[-1][1]


# ---------------------------------------------------------------- springs
def elastic(fn, seconds, loop=False):
    """Run the three springs over a clip given by targets fn(t); returns the clip with springs applied."""
    E, dt = ELASTIC, ELASTIC["dt"]
    warm = 3 if loop else 0
    n = int(round(seconds / dt))
    t = np.arange(n) * dt
    raw = [full(fn(x)) for x in t]
    for r in raw:
        r["sq"] = 1 + (r["sq"] - 1) * E["squash"]
    hop = np.array([r["hop"] for r in raw])
    k = np.ones(24) / 24                                        # 50 ms: a footfall is not infinitely hard
    pad = np.r_[hop[-48:], hop, hop[:48]] if loop else np.r_[[hop[0]] * 48, hop, [hop[-1]] * 48]
    vel = np.convolve(np.gradient(pad, dt), k, mode="same")
    acc = np.gradient(vel, dt)[48:-48]
    tgt = np.array([[r["sq"], *r["arm_l"], *r["arm_r"]] for r in raw])
    out = np.zeros((n, 9))                                      # sq, arm_l xyz, arm_r xyz, arm swing, tips
    pos = np.r_[tgt[0], 0.0, 0.0]
    v = np.zeros(9)

    def w_of(p):
        return 2 * PI * p["freq"], p["zeta"]

    (wb, zb), (wa, za), (wh, zh), (wp, zp) = (w_of(E[x]) for x in ("body", "arms", "tips", "pose"))
    W = np.array([wb] + [wp] * 6 + [wa, wh])
    Z = np.array([zb] + [zp] * 6 + [za, zh])
    for cycle in range(warm + 1):
        for i in range(n):
            goal = np.r_[tgt[i], 0.0, 0.0]
            push = np.zeros(9)
            push[0], push[7], push[8] = (-E[x]["gain"] * acc[i] for x in ("body", "arms", "tips"))
            v += (W * W * (goal - pos) - 2 * Z * W * v + push) * dt
            pos = pos + v * dt
            out[i] = pos

    def clip(time):
        tt = time % seconds if loop else min(max(time, 0), seconds - dt)
        r = dict(fn(tt))
        o = out[min(int(round(tt / dt)), n - 1)]
        sq = float(np.clip(o[0], E["sq_min"], E["sq_max"]))
        swing = float(np.clip(o[7], E["arms"]["lo"], E["arms"]["hi"]))
        r.update(sq=sq, arm_l=(o[1] + swing, o[2], o[3]), arm_r=(o[4] + swing, o[5], o[6]),
                 hair_lag=r.get("hair_lag", 0.0) + float(o[8]))
        return r

    return clip


def volume_ratio(sq):
    """Volume of the squashed shape over the rest volume (checked on the mesh by the build)."""
    return sq * float((_AREA * widen(sq, _Z) ** 2).sum())


# ---------------------------------------------------------------- clips (targets)
def idle(t):
    br = math.sin(2 * PI * t / 3.0)
    swing = 3.0 * math.sin(2 * PI * t / 3.0 - 0.9)
    return emotion("calme", t, sq=1 + 0.028 * br, light=1 + 0.09 * br, blink=max(pulse(t, 1.15), pulse(t, 2.35, 0.16)),
                   arm_l=(REST + swing, FWD, 0), arm_r=(REST + swing, FWD, 0), lean_x=0.002 * br)


def walk(t):
    w = 2 * PI * t / 0.9
    s, c = math.sin(w), math.cos(w)
    return emotion("calme", t, foot_l=(-0.070 * c, 0.070 * max(s, 0)), foot_r=(0.070 * c, 0.070 * max(-s, 0)),
                   roll=0.105 * s, sq=1 + 0.022 * math.cos(2 * w), hop=0.015 * abs(c), lean_y=-0.010, arm_l=(32, 6 - 34 * c, 0),
                   arm_r=(32, 6 + 34 * c, 0), hair_side=0.022 * math.sin(w - 0.5))


def run(t):
    w = 2 * PI * t / 0.5
    s, c = math.sin(w), math.cos(w)
    air = abs(s) ** 1.3
    return emotion("joie", t, 0.45, foot_l=(-0.060 * c, 0.105 * max(s, 0) ** 0.6), foot_r=(0.060 * c, 0.105 * max(-s, 0) ** 0.6),
                   splay=0.022, roll=0.095 * s, sq=0.96 + 0.065 * air, hop=0.030 * air, lean_y=-0.090,
                   arm_l=(46, -18 - 62 * c, 0), arm_r=(46, -18 + 62 * c, 0), mouth={"rieuse": 1.0},
                   hair_back=-0.26, wind=0.10, blink=0.12, lid_curve=-0.3)


def jump(t):
    u = min(max((t - 0.72) / 0.76, 0), 1)
    air = smooth((t - 0.74) / 0.15) * (1 - smooth((t - 1.34) / 0.16))
    mouth = {"effort": 1.0} if 0.38 < t < 0.72 else {"joie": float(air), "sourire": float(1 - air)}
    out = keys(t, [(0, REST), (0.3, REST), (0.66, 14), (0.86, 140), (1.18, 112), (1.46, 70), (1.7, REST)])
    fwd = keys(t, [(0, FWD), (0.66, -28), (0.90, 14), (1.45, 24), (1.8, FWD)])
    return emotion("joie", t, float(air), sq=keys(t, [(0, 1), (0.30, 1), (0.62, 0.745), (0.76, 1.19), (1.05, 1.06),
                                                      (1.40, 1.085), (1.50, 0.80), (1.66, 1.02), (1.80, 1.0)]),
                   hop=0.175 * 4 * u * (1 - u), arm_l=(out, fwd, 0), arm_r=(out, fwd, 0), mouth=mouth,
                   foot_l=(0.0, 0.032 * float(air)), foot_r=(0.0, 0.032 * float(air)),
                   blink=keys(t, [(0.4, 0), (0.6, 0.5), (0.8, 0), (1.46, 0), (1.52, 0.9), (1.75, 0)]))


def _on(t, a=0.18, b=0.45):
    """0 -> 1 reaction envelope after a short rest."""
    return float(smooth((t - a) / (b - a)))


def joy(t):
    a = _on(t, 0.05, 0.3)
    b = abs(math.sin(2 * PI * t * 1.5))
    wave = math.sin(2 * PI * t * 3.0)
    return emotion("joie", t, a, hop=0.045 * b * a, sq=1 - 0.03 * a + 0.07 * b * a,
                   arm_l=(REST + (108 + 18 * wave) * a, FWD + 8 * a, 0), arm_r=(REST + (108 - 18 * wave) * a, FWD + 8 * a, 0),
                   mouth={"joie": a, "sourire": 1 - a}, blink=0.93 * a, lid_curve=1.15, blush=1 + 0.4 * a,
                   roll=0.06 * a * math.sin(2 * PI * t * 1.5))


def laugh(t):
    a = _on(t, 0.05, 0.3)
    j = abs(math.sin(2 * PI * t * 4.2)) * a
    return emotion("rire", t, a, sq=1 - 0.08 * a + 0.04 * j, lean_y=0.085 * a, roll=0.10 * a, mouth_size=1 + 0.55 * a,
                   arm_l=(REST + (8 + 8 * j) * a, FWD + (56 + 8 * j) * a, 0), arm_r=(REST + (8 + 8 * j) * a, FWD + (56 + 8 * j) * a, 0),
                   mouth={"joie": a, "sourire": 1 - a}, blink=0.96 * a, lid_curve=1.3, blush=1 + 0.6 * a)


def surprise(t):
    a = keys(t, [(0, 0), (0.25, 0), (0.40, 1), (1.3, 1), (1.6, 0.35)])
    return emotion("surprise", t, a, sq=keys(t, [(0, 1), (0.22, 0.88), (0.38, 1.16), (0.8, 1.05), (1.6, 1)]),
                   hop=0.045 * pulse(t, 0.3, 0.34), eye_size=1 + 0.24 * a, mouth={"o": a, "sourire": 1 - a},
                   arm_l=(REST + 66 * a, FWD + 8 * a, 0), arm_r=(REST + 66 * a, FWD + 8 * a, 0), lean_y=0.028 * a,
                   gaze=(0.0, 0.003 * a))


def sad(t):
    a = _on(t, 0.0, 0.9)
    sigh = pulse(t, 1.3, 0.9)
    return emotion("triste", t, a, sq=1 - 0.095 * a + 0.045 * sigh, lean_y=-0.052 * a,
                   mouth={"triste": a, "sourire": 1 - a}, blink=0.30 * a, lid_curve=-0.5, lid_tilt=0.40 * a,
                   gaze=(0.0, -0.007 * a), arm_l=(REST - 19 * a, FWD - 8 * a, 0), arm_r=(REST - 19 * a, FWD - 8 * a, 0),
                   blush=1 - 0.6 * a)


def sleep(t):
    br = math.sin(2 * PI * t / 3.0)
    nod = max(br, 0)
    return emotion("sommeil", t, sq=0.83 + 0.065 * br, lean_x=0.085, lean_y=-0.060, roll=0.13 - 0.02 * nod,
                   mouth={"dodo": 1.0}, mouth_size=1 + 0.35 * nod, blink=1.0, lid_curve=-1.0, arm_l=(14, 4, 0),
                   arm_r=(14, 4, 0), wind=0.015, zzz=1.0, blush=1.15)


def effort(t):
    a = _on(t, 0.0, 0.40)
    shake = math.sin(2 * PI * 9 * t) * a * math.exp(-max(t - 0.45, 0) / 0.18)
    push = 0.5 + 0.5 * math.sin(2 * PI * 1.4 * t - 1.2)
    return emotion("effort", t, a, sq=1 - (0.19 + 0.04 * push) * a, lean_y=-0.085 * a, lean_x=0.008 * shake,
                   mouth={"effort": a, "sourire": 1 - a}, blink=0.9 * a, lid_curve=-0.15, lid_tilt=-0.85 * a,
                   mouth_size=1 + 0.45 * a, sweat=a, chevron=a, blush=1 + 1.4 * a,
                   arm_l=(REST + (64 + 8 * push) * a, FWD + (48 + 5 * shake) * a, 0),
                   arm_r=(REST + (64 + 8 * push) * a, FWD + (48 - 5 * shake) * a, 0),
                   foot_l=(-0.040 * a, 0.0), foot_r=(0.040 * a, 0.0), splay=0.014 * a)


def fear(t):
    a = _on(t, 0.2, 0.36)
    sh_ = math.sin(2 * PI * 11 * t) * a * math.exp(-max(t - 0.36, 0) / 0.18)
    return emotion("peur", t, a, sq=1 - 0.13 * a, lean_y=0.050 * a, lean_x=0.006 * sh_,
                   mouth={"peur": a, "sourire": 1 - a}, mouth_size=1 + 0.4 * a, eye_size=1 + 0.20 * a, lid_tilt=0.45 * a,
                   gaze=(0.006 * a * math.sin(2 * PI * 0.9 * t), 0.0), blush=1 - 0.8 * a,
                   arm_l=(REST - 16 * a, FWD + (96 + 4 * sh_) * a, 0), arm_r=(REST - 16 * a, FWD + (96 - 4 * sh_) * a, 0),
                   hop=0.020 * pulse(t, 0.2, 0.22))


def curious(t):
    a = _on(t, 0.15, 0.55)
    look = keys(t, [(0, 0), (0.5, 0.007), (1.3, 0.007), (1.65, -0.007), (2.4, -0.005)])
    return emotion("curiosite", t, a, sq=1 + 0.045 * a, roll=0.21 * a, lean_y=-0.052 * a, mouth_size=1 + 0.2 * a, eye_size=1 + 0.08 * a, eye_asym=0.20 * a, lid_tilt=0.10 * a,
                   mouth={"curieux": a, "sourire": 1 - a}, gaze=(look, 0.003 * a),
                   arm_l=(REST + 6 * a, FWD - 6 * a, 0), arm_r=(REST + 30 * a, FWD + 82 * a, 0),
                   foot_r=(-0.018 * a, 0.0))


def proud(t):
    a = _on(t, 0.15, 0.50)
    bob = math.sin(2 * PI * 1.25 * max(t - 0.5, 0)) * a
    return emotion("fierte", t, a, sq=1 + 0.15 * a + 0.022 * bob, lean_y=0.125 * a, roll=-0.075 * a,
                   mouth={"fier": a, "sourire": 1 - a}, mouth_size=1 + 0.55 * a, blink=0.94 * a, lid_curve=1.0,
                   lid_tilt=-0.18 * a, blush=1 + 0.6 * a, hop=0.028 * pulse(t, 0.3, 0.4), splay=0.012 * a,
                   spark=a, arm_l=(REST + (30 + 3 * bob) * a, FWD - 46 * a, 0), arm_r=(REST + (30 + 3 * bob) * a, FWD - 46 * a, 0),
                   foot_r=(-0.030 * a, 0.0))


def shy(t):
    a = _on(t, 0.15, 0.55)
    sway = math.sin(2 * PI * t / 1.3) * a
    return emotion("gene", t, a, sq=1 - 0.065 * a, roll=0.06 * sway, lean_y=-0.018 * a, mouth={"gene": a, "sourire": 1 - a},
                   blink=0.22 * a, lid_tilt=0.20 * a, lid_curve=-0.3, gaze=(0.0085 * a, -0.006 * a),
                   blush=1 + 1.15 * a, arm_l=(REST - 20 * a, FWD + (64 + 6 * sway) * a, 0),
                   arm_r=(REST - 20 * a, FWD + (64 - 6 * sway) * a, 0), foot_l=(0.012 * a, 0.0))


def squash(t):
    """The elasticity alone: pushed down, released, then dropped from a small height."""
    u = min(max((t - 1.25) / 0.36, 0), 1)
    return emotion("calme", t, sq=keys(t, [(0, 1), (0.15, 1), (0.45, 0.72), (0.62, 0.72), (0.70, 1.0)]),
                   hop=0.085 * (1 - u * u) * smooth((t - 1.0) / 0.2) if t > 1.0 else 0.0,
                   mouth={"o": 1.0} if 1.05 < t < 1.62 else {"sourire": 1.0})


def mouths(t):
    seq = sh.MOUTHS
    x = t / 0.42
    i = min(int(x), len(seq) - 1)
    u = smooth((x - i) / 0.5)
    return dict(mouth={seq[i]: u, seq[max(i - 1, 0)]: 1 - u} if i else {seq[0]: 1.0})


def start_stop(t):
    """Stand, start walking, stop dead: shows how the body and arms settle."""
    e = float(smooth((t - 0.40) / 0.30) * (1 - smooth((t - 2.05) / 0.22)))
    go, halt = pulse(t, 0.22, 0.38), pulse(t, 2.12, 0.40)
    r = dict(walk(t - 0.40))
    for k in ("foot_l", "foot_r"):
        r[k] = (r[k][0] * e, r[k][1] * e)
    for k in ("roll", "hop", "hair_side"):
        r[k] = r[k] * e
    for k in ("arm_l", "arm_r"):
        r[k] = tuple(b + (v - b) * e for v, b in zip(r[k], (REST, FWD, 0)))
    r.update(sq=1 - 0.07 * go - 0.09 * halt, lean_y=-0.010 * e - 0.045 * go + 0.050 * halt)
    return r


def _clip(fn, seconds, loop=False, **kw):
    return dict(pose=elastic(fn, seconds, loop), seconds=seconds, **kw)


CLIPS = {
    "attente": _clip(idle, 3.0, True, az=18, key=0.6),
    "marche": _clip(walk, 1.8, False, az=24, step=1, key=0.45, width=0.86),
    "course": _clip(run, 1.0, False, az=16, step=1, key=0.3, width=0.90),
    "saut": _clip(jump, 2.4, False, az=30, width=1.04, z=0.36, step=1, key=1.0),
    "elastique": _clip(squash, 2.4, False, az=14, width=0.90, z=0.29, step=1, key=0.55),
    "joie": _clip(joy, 1.6, False, az=14, width=0.92, z=0.30, step=1, key=1.0),
    "rire": _clip(laugh, 1.6, False, az=18, step=1, key=0.99),
    "surprise": _clip(surprise, 1.7, False, az=18, key=0.75),
    "triste": _clip(sad, 2.4, False, az=22, key=2.2),
    "sommeil": _clip(sleep, 3.0, True, az=18, key=0.75),
    "effort": _clip(effort, 1.5, False, az=36, key=1.2),
    "peur": _clip(fear, 1.8, False, az=24, key=1.2),
    "curiosite": _clip(curious, 2.4, False, az=16, key=1.2),
    "fierte": _clip(proud, 2.0, False, az=20, key=1.6),
    "gene": _clip(shy, 2.4, False, az=20, key=1.6),
    "depart-arret": _clip(start_stop, 3.2, False, az=62, step=1, key=1.0, width=0.86),
    "bouches": dict(pose=mouths, seconds=5.5, az=0, width=0.34, z=0.245, step=2, env="jour", key=0),
}
REACTIONS = ["joie", "rire", "surprise", "triste", "sommeil", "effort", "peur", "curiosite", "fierte", "gene"]
# walk and run loop: their springs were warmed up over several cycles
for _n, _f, _T in (("marche", walk, 0.9), ("course", run, 0.5)):
    CLIPS[_n]["pose"] = elastic(_f, _T, True)
