#!/usr/bin/env python3
"""The inhabitants of Noolum: nine original creatures, each with its trade, built from code.

    python3 art/characters/residents.py [name ...]   -> build/res_<name>.glb and res_<name>_lod1.glb

One biped skeleton; legs and arms are solved by two-bone IK from targets given per clip.
The walk moves the planted foot backwards at exactly `walk_speed_mps`, so that a cadence of
speed / walk_speed_mps does not slide.
"""
import os
import sys

import numpy as np

import gltf
from animals import Body
from common import BUILD, blades, ellipsoid, keys, lin, mat_q, mesh_sdf, qaxis, qmat, qmul, ramp, spaced, unit

TAU = 2 * np.pi
DUTY = 0.6


def v3(*a):
    return np.array(a, float)


def mix(a, b, t):
    return a + (b - a) * np.asarray(t)[..., None]


def qconj(q):
    return q * np.array((-1, -1, -1, 1.0))


def rot(q, p):
    return qmat(q) @ p


def smooth(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


# who -------------------------------------------------------------------------
# hip: height of the hips. leg: (thigh, shin). torso: (belly radius, chest radius, chest height over hips).
# neck: head centre from chest. head: radius. arm: (upper, lower), radius. walk: (stride, period, lift).
SPECS = {
    "brioche": dict(hip=0.17, leg=(0.085, 0.085), legr=0.040, torso=(0.155, 0.125, 0.14), neck=(0, 0.14, 0.035),
                    head=0.115, snout=(0.085, 0.040), arm=(0.085, 0.080), armr=0.034, hand=0.046, foot=0.085,
                    coat="4E3A36", belly="8D6A5A", skin="E89A9A", eye=0.011, fur=(2600, 0.020, 0.0030, 0.35),
                    walk=(0.17, 0.62, 0.035), knee=1),
    "sillage": dict(hip=0.52, leg=(0.28, 0.27), legr=0.016, torso=(0.115, 0.095, 0.13), neck=(0, 0.36, 0.09),
                    head=0.062, snout=(0.19, 0.008), arm=(0.17, 0.17), armr=0.022, hand=0.026, foot=0.10,
                    coat="7E93A8", belly="E6E2D8", skin="D9A13A", eye=0.010, fur=(2300, 0.040, 0.0070, 0.10),
                    walk=(0.38, 1.05, 0.10), knee=-1),
    "falot": dict(hip=0.36, leg=(0.19, 0.18), legr=0.018, torso=(0.085, 0.085, 0.17), neck=(0, 0.17, 0.02),
                  head=0.095, snout=(0.0, 0.03), arm=(0.14, 0.13), armr=0.018, hand=0.025, foot=0.055,
                  coat="B9A7CF", belly="F0E4D0", skin="4A3A55", eye=0.026, fur=(2400, 0.028, 0.0032, 0.6),
                  walk=(0.28, 0.85, 0.06), knee=1),
    "mousse": dict(hip=0.15, leg=(0.075, 0.075), legr=0.050, torso=(0.15, 0.13, 0.12), neck=(0, 0.11, 0.17),
                   head=0.085, snout=(0.03, 0.05), arm=(0.10, 0.09), armr=0.036, hand=0.040, foot=0.085,
                   coat="8DAA5E", belly="D8C985", skin="8DAA5E", eye=0.014, fur=None, walk=(0.12, 0.85, 0.025), knee=1),
    "pli": dict(hip=0.32, leg=(0.17, 0.17), legr=0.030, torso=(0.095, 0.085, 0.16), neck=(0, 0.15, 0.025),
                head=0.090, snout=(0.04, 0.042), arm=(0.13, 0.12), armr=0.022, hand=0.028, foot=0.12,
                coat="C28F5C", belly="F1E3CB", skin="D98C86", eye=0.016, fur=(2600, 0.022, 0.0028, 0.35),
                walk=(0.34, 0.66, 0.11), knee=-1),
    "brosse": dict(hip=0.15, leg=(0.075, 0.075), legr=0.030, torso=(0.14, 0.11, 0.13), neck=(0, 0.11, 0.06),
                   head=0.088, snout=(0.09, 0.018), arm=(0.085, 0.08), armr=0.026, hand=0.030, foot=0.075,
                   coat="6B4A33", belly="E3C9A2", skin="3A2A22", eye=0.012, fur=(1600, 0.016, 0.0028, 0.3),
                   walk=(0.14, 0.52, 0.03), knee=1),
    "clapotis": dict(hip=0.18, leg=(0.13, 0.12), legr=0.032, torso=(0.14, 0.11, 0.10), neck=(0, 0.11, 0.035),
                     head=0.11, snout=(0.0, 0.07), arm=(0.12, 0.11), armr=0.030, hand=0.036, foot=0.13,
                     coat="4FAE8C", belly="EAE3A0", skin="4FAE8C", eye=0.030, fur=None,
                     walk=(0.22, 0.72, 0.07), knee=1),
    "farine": dict(hip=0.19, leg=(0.095, 0.095), legr=0.052, torso=(0.17, 0.145, 0.16), neck=(0, 0.16, 0.035),
                   head=0.105, snout=(0.055, 0.060), arm=(0.11, 0.10), armr=0.040, hand=0.042, foot=0.11,
                   coat="8A5530", belly="C79A6A", skin="3B2A22", eye=0.012, fur=(2800, 0.022, 0.0032, 0.3),
                   walk=(0.20, 0.72, 0.04), knee=1),
    "tictac": dict(hip=0.14, leg=(0.072, 0.072), legr=0.022, torso=(0.14, 0.13, 0.11), neck=(0, 0.15, 0.015),
                   head=0.125, snout=(0.0, 0.03), arm=(0.11, 0.11), armr=0.034, hand=0.030, foot=0.07,
                   coat="A9764A", belly="EFDDB8", skin="E2A93B", eye=0.028, fur=(2200, 0.034, 0.0085, 0.12),
                   walk=(0.11, 0.56, 0.03), knee=1),
}


def skeleton(name, s):
    b = Body()
    hip, (th, sh), (rb, rc, up), r = s["hip"], s["leg"], s["torso"], s["head"]
    b.bone("root", None, (0, 0, 0))
    hips = v3(0, hip, 0)
    b.bone("hips", "root", tuple(hips))
    chest = hips + v3(0, up, 0)
    b.bone("chest", "hips", tuple(chest))
    head = chest + v3(*s["neck"])
    b.bone("head", "chest", tuple(head))
    b.cap("hips", hips + v3(0, rb * 0.25, -0.01), hips + v3(0, rb * 0.55, 0), rb, rb * 0.97, 0.05)
    b.cap("chest", chest - v3(0, up * 0.35, 0), chest + v3(0, rc * 0.2, 0.005), rc * 1.05, rc, 0.06)
    b.cap("head", chest + v3(0, rc * 0.3, 0.01), head, min(rc, r) * 0.62, min(rc, r) * 0.55, 0.03)   # neck
    b.cap("head", head, head + v3(0, 0.006, 0.012), r, r * 0.96, 0.03)
    length, tip = s["snout"]
    if length and name != "sillage":
        b.cap("head", head + v3(0, -r * 0.22, r * 0.55), head + v3(0, -r * 0.26, r * 0.9 + length),
              r * 0.52, tip * 0.6, 0.02)
    footy = 0.022
    ankle_z = 0.0
    knee_y = footy + (hip - footy) * 0.5
    bend = s["knee"] * np.sqrt(max((min(th, sh) * 1.0) ** 2 - ((hip - footy) / 2) ** 2, 1e-4))
    for side, S in ((1, "L"), (-1, "R")):
        x = side * rb * 0.55
        p0, p1, p2 = v3(x, hip, 0), v3(x, knee_y, bend), v3(x, footy, ankle_z)
        b.bone("leg_u." + S, "hips", tuple(p0))
        b.bone("leg_l." + S, "leg_u." + S, tuple(p1))
        b.bone("foot." + S, "leg_l." + S, tuple(p2))
        thick = max(s["legr"], 0.04) if name in ("sillage", "falot") else s["legr"]
        b.cap("leg_u." + S, p0, p1, thick * 1.5, s["legr"] * 1.05, 0.025)
        b.cap("leg_l." + S, p1, p2, s["legr"], s["legr"] * 0.85, 0.008)
        fl = s["foot"]
        for toe in (-1, 0, 1) if name in ("sillage", "clapotis", "tictac") else (0,):
            w = min(fl * 0.28, 0.026) if toe or name in ("sillage", "clapotis", "tictac") else s["legr"] * 1.1
            b.cap("foot." + S, p2 - v3(0, 0.004, 0.01), v3(x + toe * fl * 0.38, w * 0.62, fl * 0.75), w * 0.8,
                  w * 0.66, 0.012)
        shoulder = chest + v3(side * rc * 0.86, rc * 0.18, 0)
        a, c = s["arm"]
        elbow = shoulder + unit(v3(side * 0.45, -0.89, -0.08)) * a
        wrist = elbow + unit(v3(side * 0.12, -0.96, 0.22)) * c
        b.bone("arm_u." + S, "chest", tuple(shoulder))
        b.bone("arm_l." + S, "arm_u." + S, tuple(elbow))
        b.bone("hand." + S, "arm_l." + S, tuple(wrist))
        ar = s["armr"]
        b.cap("arm_u." + S, shoulder, elbow, ar * 1.25, ar, 0.022)
        b.cap("arm_l." + S, elbow, wrist, ar, ar * 0.85, 0.008)
        h = s["hand"]
        b.cap("hand." + S, wrist, wrist + v3(0, -h * 0.55, h * 0.1), h * 0.8, h * 0.72, 0.008)
    # what only this species has
    for side, S in ((1, "L"), (-1, "R")):
        if name == "pli":
            a = head + v3(side * r * 0.42, r * 0.75, -0.01)
            b.bone("ear." + S, "head", tuple(a))
            b.cap("ear." + S, a, a + v3(side * 0.04, 0.12, -0.02), 0.030, 0.038, 0.012)
            b.cap("ear." + S, a + v3(side * 0.04, 0.12, -0.02), a + v3(side * 0.075, 0.25, -0.055), 0.038, 0.014, 0.01)
        if name == "tictac":
            a = head + v3(side * r * 0.62, r * 0.68, 0)
            b.bone("ear." + S, "head", tuple(a))
            b.cap("ear." + S, a - v3(side * 0.02, 0.01, 0), a + v3(side * 0.045, 0.065, -0.01), 0.030, 0.004, 0.012)
        if name in ("brioche", "farine", "brosse"):
            a = head + v3(side * r * 0.74, r * 0.62, -r * 0.15)
            b.cap("head", a - v3(side * 0.01, 0.01, 0), a, r * 0.2, r * 0.2, 0.012)
        if name == "clapotis":
            a = head + v3(side * r * 0.55, r * 0.72, r * 0.2)
            b.cap("head", a, a + v3(0, 0.012, 0.005), 0.040, 0.038, 0.012)
        if name == "falot":
            a = chest + v3(side * 0.045, 0.02, -rc * 0.8)
            b.bone("wing." + S, "chest", tuple(a))
    tail = hips + v3(0, rb * 0.25, -rb * 0.85)
    if name == "farine":
        b.bone("tail", "hips", tuple(tail))
    if name in ("pli", "brioche"):
        b.cap("hips", tail, tail + v3(0, 0.02, -0.02), rb * 0.30, rb * 0.33, 0.015)
    if name in ("sillage", "tictac"):
        b.bone("tail", "hips", tuple(tail))
        b.cap("tail", tail + v3(0, 0.03, 0.02), tail + v3(0, -0.05, -0.12), rb * 0.45, 0.012, 0.035)
    info = dict(hips=hips, chest=chest, head=head, r=r, rb=rb, rc=rc, muzzle=head + v3(0, -r * 0.26, r * 0.9 + length))
    return b, info


# looks -----------------------------------------------------------------------
def coat(name, s, info):
    base, belly, skin = lin(s["coat"]), lin(s["belly"]), lin(s["skin"])
    head, r = info["head"], info["r"]

    def colour(p, n):
        x, y, z = p.T
        c = np.tile(base, (len(p), 1))
        front = ramp(0.15, 0.75, n[:, 2]) * (y < head[1] - r * 0.45) * ramp(0.09, 0.05, np.abs(x) - info["rb"] * 0.55)
        c = mix(c, belly, front)
        face = ramp(1.15, 0.65, np.linalg.norm(p - (head + v3(0, -r * 0.25, r * 0.9)), axis=1) / r)
        if name not in ("brioche", "clapotis", "mousse"):
            c = mix(c, belly, face)
        if name == "tictac":                                        # the two discs around the eyes
            for side in (-1, 1):
                d = np.linalg.norm(p - (head + v3(side * r * 0.38, r * 0.08, r * 0.9)), axis=1)
                c = mix(c, lin("F6EBD0"), ramp(0.062, 0.050, d))
                c = mix(c, lin("6E4527"), ramp(0.012, 0.004, np.abs(d - 0.064)) * (z > head[2]))
            c = mix(c, lin("6E4527"), ramp(0.5, 0.9, np.sin(x * 70) * np.sin(y * 95)) * (n[:, 2] < 0.2))
        if name == "brioche":                                       # pink nose and paws
            c = mix(c, skin, ramp(0.055, 0.030, np.linalg.norm(p - info["muzzle"], axis=1)))
            c = mix(c, skin, (np.abs(x) > info["rc"] * 0.8) * ramp(0.02, -0.02, y - info["hips"][1] * 0.95))
            c = mix(c, skin, ramp(0.04, 0.02, y))
        if name == "sillage":
            c = mix(c, belly, ramp(head[1] - r * 1.6, head[1] - r * 0.3, y))
            c = mix(c, lin("22262E"), ramp(0.55, 0.8, (y - head[1]) / r) * (z > head[2] - r))
            c = mix(c, skin, ramp(info["hips"][1] * 0.82, info["hips"][1] * 0.6, y))
        if name == "farine":
            c = mix(c, skin, ramp(0.035, 0.015, y))
        if name in ("clapotis", "mousse"):
            spots = ramp(0.55, 0.8, np.sin(x * 57 + 1) * np.sin(y * 49) * np.sin(z * 61 + 2) * 2.2)
            c = mix(c, base * 0.55, spots * (1 - front))
        if name == "falot":
            c = mix(c, skin, ramp(info["hips"][1] * 0.9, info["hips"][1] * 0.6, y))
        return c
    return colour


class Kit:
    """Collects primitives; `bone` names the single bone a solid follows."""

    def __init__(self, b, lod):
        self.b, self.lod, self.parts, self.covered = b, lod, {}, []

    def add(self, v, f, colour, bone=None, weights=None, group="skin", uv=None, normal=None):
        if weights is None:
            weights = np.zeros((len(v), len(self.b.names)))
            weights[:, self.b.names.index(bone)] = 1
        col = np.broadcast_to(colour, (len(v), 3))
        uv = np.zeros((len(v), 2)) if uv is None else uv
        normal = gltf.vertex_normals(np.asarray(v, float), f) if normal is None else normal
        self.parts.setdefault(group, []).append((v, f, weights, col, uv, normal))

    def ball(self, c, radii, colour, bone, group="skin", axes=None, seg=(8, 12)):
        lat, lon = seg if not self.lod else (4, 6)
        self.add(*ellipsoid(v3(*c), radii, axes, lat, lon), colour, bone, group=group)

    def tube(self, pts, radii, colour, bone, group="skin", n=None, weights=None):
        n = n or (8 if not self.lod else 4)
        pts = np.array(pts, float)
        d = unit(np.gradient(pts, axis=0))
        ref = np.where(np.abs(d[:, 1:2]) > 0.9, v3(1, 0, 0), v3(0, 1, 0))
        u = unit(np.cross(d, ref))
        w = np.cross(d, u)
        a = np.linspace(0, TAU, n, endpoint=False)
        r = np.broadcast_to(radii, (len(pts),))
        ring = pts[:, None] + r[:, None, None] * (np.cos(a)[None, :, None] * u[:, None] + np.sin(a)[None, :, None] * w[:, None])
        f = []
        for i in range(len(pts) - 1):
            for j in range(n):
                p, q = i * n + j, i * n + (j + 1) % n
                f += [(p, q, p + n), (q, q + n, p + n)]
        self.add(ring.reshape(-1, 3), np.array(f), colour, bone, group=group)

    def sheet(self, grid, colour, bone=None, weights=None, group="skin"):
        """grid: (rows, cols, 3) surface; both faces are drawn (no culling)."""
        rows, cols = grid.shape[:2]
        f = []
        for i in range(rows - 1):
            for j in range(cols - 1):
                p = i * cols + j
                f += [(p, p + 1, p + cols), (p + 1, p + cols + 1, p + cols)]
        v, f = grid.reshape(-1, 3), np.array(f)
        n = gltf.vertex_normals(np.asarray(v, float), f)
        self.add(v, f, colour, bone, weights, group, normal=n)
        self.add(v - n * 0.0015, f[:, ::-1], colour, bone, weights, group, normal=-n)

    def drape(self, y0, y1, a0, a1, colour, soft, gap=0.017, centre=(0, 0)):
        """Cloth lying on the body: rays towards the vertical axis find the surface."""
        rows, cols = (6, 12) if not self.lod else (4, 8)
        self.covered.append((y0, y1, a0, a1, centre))
        ys, ang = np.linspace(y0, y1, rows), np.linspace(a0, a1, cols)
        t = np.linspace(0.34, 0.005, 140)
        gap = gap + (0.007 if self.lod else 0.0)
        grid = np.zeros((rows, cols, 3))
        for i, y in enumerate(ys):
            for j, a in enumerate(ang):
                d = v3(np.sin(a), 0, np.cos(a))
                o = v3(centre[0], y, centre[1])
                probe = o + t[:, None] * d
                k = np.argmax(self.b.sdf(probe) < 0)
                grid[i, j] = o + d * ((t[k] if k else 0.05) + gap)
        self.sheet(grid, colour, weights=self.b.weights(grid.reshape(-1, 3), soft))      # front first: normals outwards

    def prims(self):
        mats = {"skin": dict(rough=0.85), "fur": dict(rough=0.8, double=True), "eyes": dict(rough=0.08),
                "glints": dict(color=(1, 1, 1), rough=0.2)}
        out = []
        for name, parts in self.parts.items():
            off = np.cumsum([0] + [len(p[0]) for p in parts[:-1]])
            out.append(dict(name=name, v=np.concatenate([p[0] for p in parts]),
                            f=np.concatenate([p[1] + o for p, o in zip(parts, off)]),
                            w=np.concatenate([p[2] for p in parts]), color=np.concatenate([p[3] for p in parts]),
                            uv=np.concatenate([p[4] for p in parts]), normal=np.concatenate([p[5] for p in parts]),
                            material=mats[name]))
        return out


def dress(name, s, k, b, info):
    """Face, clothes, species features and the thing held."""
    hips, chest, head, r, rb, rc = (info[x] for x in ("hips", "chest", "head", "r", "rb", "rc"))
    muzzle = info["muzzle"]
    hand = {S: np.array(b.heads[b.names.index("hand." + S)]) + v3(0, -s["hand"] * 0.3, 0.004) for S in "LR"}
    front = lambda x, y: head + v3(x, y, np.sqrt(max(r * r - x * x - y * y, 0)) + 0.008)
    # eyes on the surface
    er = s["eye"]
    for side in (-1, 1):
        d = unit(v3(side * 0.42, 0.16, 0.9))
        if name == "clapotis":
            c = head + v3(side * r * 0.55, r * 0.72 + 0.016, r * 0.2)
            d, e = unit(v3(side * 0.3, 0.1, 1)), None
            e = c + d * 0.030
        else:
            t = np.linspace(0.22, 0.02, 400)
            probe = head + t[:, None] * d
            e = probe[np.argmax(b.sdf(probe) < 0)]
        if name in ("brosse", "brioche"):
            e = e + d * 0.008
        if k.lod:                                                   # the coarse head must not cut the eyes
            e = e + d * er * 0.35
        k.ball(e - d * er * 0.45, (er, er * 1.08, er), lin("14100F"), "head", "eyes")
        c = e - d * er * 0.45
        k.ball(c + unit(d + v3(0, 0.55, 0)) * er * 1.0, (er * 0.22,) * 3, (1, 1, 1), "head", "glints", seg=(4, 6))
    dark = lin("2A1C1A")
    wood, metal, cream = lin("9A6A3E"), lin("6D6A70"), lin("EFE6D2")
    if name in ("brioche", "brosse", "farine", "pli"):
        nose = {"brioche": lin("E9868F"), "brosse": dark, "farine": dark, "pli": lin("C9707A")}[name]
        t = np.linspace(0.16, -0.02, 400)
        probe = v3(0, muzzle[1], muzzle[2]) + t[:, None] * v3(0, 0, 1)
        tip = probe[np.argmax(b.sdf(probe) < 0)]
        size = 0.022 if name in ("brioche", "farine") else 0.014
        k.ball(tip, (size, size * 0.75, size * 0.7), nose, "head")
    if name == "farine":
        for side in (-1, 1):
            k.ball(muzzle + v3(side * 0.011, -0.046, -0.004), (0.009, 0.022, 0.006), cream, "head")
        flat = np.array([[hips + v3(u * 0.125 * np.sin(np.pi * (0.10 + 0.82 * t)), 0.05 - 0.13 * t + 0.03 * u * u,
                                    -rb * 0.8 - 0.28 * t) for u in np.linspace(-1, 1, 7)] for t in np.linspace(0, 1, 8)])
        chk = ((np.indices((8, 7)).sum(0)) % 2)[..., None]
        k.sheet(flat, mix(lin("4A3428"), lin("2E201A"), chk[..., 0]).reshape(-1, 3), "tail")
        k.sheet(flat - v3(0, 0.014, 0), lin("33241C"), "tail")
        k.drape(hips[1] - 0.01, chest[1] - 0.01, -1.15, 1.15, lin("6F8FA8"), 0.03)
        k.ball(head + v3(0, r * 0.90, 0), (r * 0.7, r * 0.28, r * 0.7), cream, "head")
        # the sack stays in both arms
        c = hand["R"] + v3(0.01, 0.02, 0.0)
        k.tube([c + v3(0, y, 0) for y in (-0.085, -0.07, -0.02, 0.04, 0.07, 0.088)], (0.03, 0.072, 0.078, 0.066, 0.045, 0.02),
               lin("CDB98E"), "hand.R", n=10 if not k.lod else 6)
        k.tube([c + v3(0, y, 0) for y in (-0.028, -0.012)], 0.080, lin("8E5A44"), "hand.R", n=10 if not k.lod else 6)
        k.ball(c + v3(0, 0.105, 0), (0.036, 0.020, 0.028), lin("CDB98E"), "hand.R")
        k.tube([c + v3(-0.028, 0.082, 0), c + v3(0.028, 0.082, 0)], 0.007, lin("8A5A34"), "hand.R")
    if name == "brioche":
        k.drape(hips[1] - 0.02, chest[1] - 0.005, -1.05, 1.05, cream, 0.03)
        k.ball(head + v3(0, r * 0.93, -0.005), (r * 0.56, r * 0.30, r * 0.56), lin("FBF7EE"), "head")
        k.ball(head + v3(0, r * 1.22, -0.01), (r * 0.74, r * 0.40, r * 0.74), lin("FBF7EE"), "head")
        h = hand["R"]
        k.tube([h - v3(0, 0.06, 0), h + v3(0, 0.20, 0)], 0.010, wood, "hand.R")
        k.sheet(np.array([[h + v3(u, w, 0.0) for u in (-0.062, 0.062)] for w in (0.19, 0.34)]), lin("B98552"), "hand.R")
        k.ball(h + v3(0, 0.27, 0.024), (0.052, 0.038, 0.028), lin("C07C36"), "hand.R")
        for y in (0.255, 0.285):
            k.tube([h + v3(-0.026, y - 0.008, 0.051), h + v3(0.026, y + 0.008, 0.051)], 0.005, lin("F0CD8E"), "hand.R", n=4)
    if name == "sillage":
        base = head + v3(0, -0.008, r * 0.75)
        k.tube([base, base + v3(0, -0.014, 0.10), base + v3(0, -0.034, 0.21)], (0.024, 0.013, 0.002), lin("E0A632"), "head")
        k.tube([head + v3(0, r * 0.7, -r * 0.3), head + v3(0, r * 0.9, -r * 2.2)], (0.006, 0.001), dark, "head")
        k.drape(chest[1] + rc * 0.45, chest[1] + rc * 0.8, -3.14, 3.14, lin("C9574A"), 0.02, 0.012)
        k.ball(head + v3(0, r * 0.82, -0.005), (r * 1.35, r * 0.14, r * 1.35), lin("C9A85C"), "head")
        k.ball(head + v3(0, r * 1.02, -0.01), (r * 0.72, r * 0.38, r * 0.72), lin("C9A85C"), "head")
        h = hand["R"]
        tip = h + v3(0, 0.62, 0)
        k.tube([h - v3(0, 0.12, 0), h + v3(0, 0.30, 0), tip], (0.010, 0.007, 0.003), wood, "hand.R")
        k.tube([tip, tip + v3(0, -0.02, 0.30), tip + v3(0, -0.10, 0.56)], 0.0028, cream, "hand.R", n=3)
        k.ball(tip + v3(0, -0.10, 0.56), (0.012, 0.018, 0.012), lin("D9483B"), "hand.R")
    if name == "falot":
        for side, S in ((1, "L"), (-1, "R")):
            a = head + v3(side * 0.035, r * 0.82, 0.02)
            path = [a, a + v3(side * 0.05, 0.09, 0.01), a + v3(side * 0.12, 0.135, -0.005)]
            k.tube(path, 0.005, lin(s["skin"]), "head")
            for t in np.linspace(0.25, 1.0, 7 if not k.lod else 3):
                q = (1 - t) * (1 - t) * path[0] + 2 * t * (1 - t) * path[1] + t * t * path[2]
                k.ball(q, (0.017 * (1.1 - 0.4 * t), 0.006, 0.010), lin("E8D7A8"), "head", seg=(4, 6))
            root = chest + v3(side * 0.045, 0.02, -rc * 0.8)
            rows, cols = (7, 9) if not k.lod else (4, 5)
            g, col = np.zeros((rows, cols, 3)), np.zeros((rows, cols, 3))
            for i, t in enumerate(np.linspace(0, 1, rows)):          # root to hem
                for j, u in enumerate(np.linspace(0, 1, cols)):      # inner to outer edge
                    spread = 0.012 + (0.02 + 0.19 * u) * np.sin(np.pi * min(t * 0.78 + 0.06, 1))
                    g[i, j] = root + v3(side * spread, 0.07 * (1 - t) * u - 0.34 * t + 0.05 * u * t,
                                        -0.035 - 0.07 * t - 0.02 * u)
                    c = mix(lin("8E78B5"), lin("D9B9C9"), t)
                    if (u - 0.62) ** 2 * 3 + (t - 0.55) ** 2 * 6 < 0.09:
                        c = lin("F4C45A")
                    if u > 0.93 or t > 0.93:
                        c = lin("F1E6D2")
                    col[i, j] = c
            k.sheet(g, col.reshape(-1, 3), "wing." + S)
        h = hand["R"]
        k.tube([h - v3(0, 0.22, 0), h + v3(0, 0.62, 0)], 0.009, wood, "hand.R")
        k.tube([h + v3(0, 0.62, 0), h + v3(0, 0.66, 0)], (0.018, 0.014), metal, "hand.R")
        k.ball(h + v3(0, 0.705, 0), (0.030, 0.042, 0.030), lin("FFA832"), "hand.R", "glints")
        for a in np.arange(4) * TAU / 4:
            e = v3(np.cos(a), 0, np.sin(a))
            k.tube([h + v3(0, 0.66, 0) + e * 0.018, h + v3(0, 0.705, 0) + e * 0.036, h + v3(0, 0.755, 0) + e * 0.012],
                   0.004, metal, "hand.R", n=3)
        k.ball(h + v3(0, 0.757, 0), (0.024, 0.008, 0.024), metal, "hand.R")
        k.drape(chest[1] + rc * 0.35, chest[1] + rc * 0.75, -3.14, 3.14, lin("F4C45A"), 0.02, 0.016)
    if name == "mousse":
        c = hips + v3(0, rb * 0.72, -rb * 0.55)
        lat, lon = (14, 22) if not k.lod else (6, 10)
        v, f = ellipsoid(c, (0.225, 0.215, 0.175), lat=lat, lon=lon)
        d = unit((v - c) / v3(0.225, 0.215, 0.175))
        seeds = unit(np.array([(np.cos(a) * np.sin(t), np.sin(a) * np.sin(t), -np.cos(t))
                               for t, n in ((0, 1), (0.75, 6), (1.4, 10)) for a in np.arange(n) * TAU / n]))
        near = np.sort(1 - d @ seeds.T, axis=1)
        col = mix(lin("7A5A34"), lin("A98148"), ramp(0.0, 0.10, near[:, 0]))
        col = mix(lin("4E3820"), col, ramp(0.0, 0.035, near[:, 1] - near[:, 0]))
        col = mix(col, lin("5E8A3A"), ramp(0.62, 0.85, d[:, 1]))                # moss on top
        k.add(v, f, col, "chest")
        rng = np.random.default_rng(5)
        for i in range(9):
            a, t = rng.uniform(-1.2, 1.2), rng.uniform(0.1, 0.9)
            p = c + v3(np.sin(a) * np.cos(t) * 0.225, np.sin(t) * 0.215, -np.cos(a) * np.cos(t) * 0.175)
            if p[1] > c[1] + 0.06:
                k.ball(p + v3(0, 0.022, 0), (0.016, 0.009, 0.016), lin(("F3A7B8", "FBF1C8", "B9A2EC")[i % 3]), "chest")
                k.tube([p, p + v3(0, 0.022, 0)], 0.006, lin("5E8A3A"), "chest", n=4)
        k.ball(head + v3(0, r * 0.82, -0.01), (r * 1.25, r * 0.13, r * 1.25), lin("D8B466"), "head")
        k.ball(head + v3(0, r * 1.02, -0.01), (r * 0.66, r * 0.36, r * 0.66), lin("D8B466"), "head")
        h = hand["R"]                                                       # the watering can hangs from its handle
        body = h + v3(0, -0.085, 0.02)
        green = lin("5F8F9A")
        k.tube([body - v3(0, 0.048, 0), body + v3(0, 0.048, 0)], 0.052, green, "hand.R", n=12 if not k.lod else 5)
        k.ball(body + v3(0, -0.048, 0), (0.052, 0.008, 0.052), green, "hand.R")
        k.tube([body + v3(0, -0.02, 0.045), body + v3(0, 0.045, 0.135)], (0.015, 0.008), green, "hand.R")
        k.ball(body + v3(0, 0.048, 0.14), (0.022, 0.018, 0.012), metal, "hand.R")
        k.tube([body + v3(0, 0.048, -0.042), h + v3(0, 0.008, 0), body + v3(0, 0.048, 0.042)], 0.008, metal, "hand.R")
    if name == "pli":
        k.drape(chest[1] - 0.085, chest[1] + rc * 0.55, -3.14, 3.14, lin("3F5E8C"), 0.02, 0.012)
        k.ball(head + v3(0, r * 0.90, 0.012), (r * 0.56, r * 0.26, r * 0.60), lin("33507C"), "head")
        k.ball(head + v3(0, r * 0.84, r * 0.66), (r * 0.40, r * 0.06, r * 0.26), dark, "head")
        bag = hips + v3(rb + 0.035, 0.035, -0.01)
        k.ball(bag, (0.042, 0.070, 0.085), lin("8A5A30"), "hips")
        k.ball(bag + v3(0.008, 0.038, 0), (0.042, 0.036, 0.088), lin("A06C3C"), "hips")
        strap = [bag + v3(-0.01, 0.06, 0.03), v3(0.035, chest[1] + 0.01, rc + 0.028), v3(-rc * 0.62, chest[1] + rc * 0.66, 0.045),
                 v3(-rc * 0.78, chest[1] + rc * 0.74, -0.02), v3(-rc * 0.35, chest[1] + 0.02, -rc - 0.022),
                 bag + v3(-0.01, 0.06, -0.04)]
        k.tube(strap, 0.009, lin("6E4524"), "chest")
        h = hand["L"]
        k.sheet(np.array([[h + v3(u, w, 0.022) for u in (-0.048, 0.048)] for w in (-0.01, 0.055)]), cream, "hand.L")
        k.ball(h + v3(0, 0.02, 0.025), (0.010, 0.010, 0.004), lin("C0453A"), "hand.L")
    if name == "brosse":
        k.drape(hips[1] + 0.02, chest[1] - 0.02, -0.95, 0.95, lin("7C9A62"), 0.03)
        k.drape(chest[1] + rc * 0.25, chest[1] + rc * 0.6, -3.14, 3.14, lin("D9643F"), 0.02, 0.012)
        h = hand["R"]
        k.tube([h + v3(0, 0.20, 0), h - v3(0, 0.15, 0)], 0.009, wood, "hand.R")
        rng = np.random.default_rng(8)
        for i in range(22 if not k.lod else 7):
            dx, dz = rng.uniform(-1, 1), rng.uniform(-0.5, 0.5)
            a = h + v3(dx * 0.012, -0.14, dz * 0.012)
            k.tube([a, a + v3(dx * 0.060, -0.10, dz * 0.040)], (0.004, 0.0015), lin("C9A04E"), "hand.R", n=3)
        k.tube([h - v3(0.02, 0.145, 0), h - v3(-0.02, 0.145, 0)], 0.012, lin("8A3A2A"), "hand.R")
    if name == "clapotis":
        mouth = []
        for x in np.linspace(-0.07, 0.07, 11):                     # laid on the face
            a = head + v3(x, -r * 0.34 - 0.014 * (1 - (x / 0.07) ** 2), 0)
            t = np.linspace(0.20, 0.0, 300)
            z = t[np.argmax(b.sdf(a + t[:, None] * v3(0, 0, 1)) < 0)]
            mouth.append(a + v3(0, 0, z + 0.001))
        k.tube(mouth, 0.0042, lin("1F4A3C"), "head")
        k.drape(hips[1] - 0.005, chest[1] - 0.02, -1.9, 1.9, lin("C96A8A"), 0.03, 0.013)
        k.ball(head + v3(0, r * 0.92, -0.05), (r * 0.62, r * 0.36, r * 0.55), lin("E8705F"), "head")
        k.ball(head + v3(0, r * 0.86, -0.12), (0.032, 0.022, 0.045), lin("E8705F"), "head")
        h = hand["R"]                                                                   # a sheet to wash
        g = np.array([[h + v3(u * (0.055 + 0.03 * t) + 0.006 * np.sin(9 * t), -0.09 * t + 0.015, 0.035 + 0.02 * t + 0.012 * np.sin(5 * u + 3 * t))
                       for u in np.linspace(-1, 1, 7)] for t in np.linspace(0, 1, 6)])
        stripe = np.where((np.indices((6, 7))[1] % 2 == 0)[..., None], lin("3F77B8"), cream)
        k.sheet(g, stripe.reshape(-1, 3), "hand.R")
    if name == "tictac":
        base = head + v3(0, -0.012, r * 0.98)
        k.tube([base, base + v3(0, -0.020, 0.028), base + v3(0, -0.046, 0.026)], (0.024, 0.013, 0.001), lin("E2A93B"), "head")
        for side in (-1, 1):
            c = head + v3(side * r * 0.38, r * 0.08, r * 1.02)
            a = np.linspace(0, TAU, 17 if not k.lod else 7)
            k.tube([c + v3(np.cos(t) * 0.047, np.sin(t) * 0.047, 0) for t in a], 0.0042, lin("C99A3A"), "head", n=4)
        k.tube([head + v3(-0.012, 0.012, r * 1.07), head + v3(0.012, 0.012, r * 1.07)], 0.004, lin("C99A3A"), "head", n=4)
        k.drape(hips[1] - 0.01, chest[1], 0.45, 2.3, lin("5B4A7C"), 0.03, 0.02)
        k.drape(hips[1] - 0.01, chest[1], -2.3, -0.45, lin("5B4A7C"), 0.03, 0.02)
        h = hand["R"]                                                                     # the winding key
        brass = lin("D8A840")
        k.tube([h - v3(0, 0.02, 0), h + v3(0, 0.17, 0)], 0.010, brass, "hand.R")
        k.tube([h + v3(np.cos(t) * 0.038, -0.055 + np.sin(t) * 0.036, 0) for t in np.linspace(0, TAU, 13 if not k.lod else 6)],
               0.009, brass, "hand.R")
        k.tube([h + v3(0, 0.155, 0), h + v3(0.042, 0.155, 0)], 0.009, brass, "hand.R")
        k.tube([h + v3(0, 0.115, 0), h + v3(0.030, 0.115, 0)], 0.009, brass, "hand.R")


def build(name, lod):
    s = SPECS[name]
    b, info = skeleton(name, s)
    colour = coat(name, s, info)
    k = Kit(b, lod)
    rng = np.random.default_rng(11)
    pts = np.array([q for sh in b.shapes for q in (sh[1], sh[2])])
    pad = max(max(sh[3], sh[4]) for sh in b.shapes) + 0.012
    soft = 0.012
    v, f = mesh_sdf(b.sdf, pts.min(0) - pad, pts.max(0) + pad, 0.0075 if not lod else 0.010, 4600 if not lod else 1500)
    n = gltf.vertex_normals(v, f)
    k.add(v, f, colour(v, n) * (1.0 if s["fur"] is None else 0.92), weights=b.weights(v, soft))
    dress(name, s, k, b, info)
    head, r = info["head"], info["r"]

    def strands(count, length, width, stand, where, colours, comb=(0, -0.45, -1.0), jitter=0.17):
        pos, nr = spaced(v, f, count, rng)
        keep = where(pos, nr)
        pos, nr = pos[keep], nr[keep]
        back = np.tile(v3(*comb), (len(pos), 1))
        d = unit(back - nr * (back * nr).sum(1, keepdims=True) + 1e-6) + nr * stand + rng.normal(0, jitter, pos.shape)
        c = colours(pos, nr)
        length = length * rng.uniform(0.7, 1.3, len(pos))
        length *= 1 - 0.6 * ramp(r * 1.3, r * 0.5, np.linalg.norm(pos - (head + v3(0, 0, r)), axis=1))
        P, F, C, UV, N = blades(pos, nr, d, length, np.full(len(pos), width), nr * -0.25, c * 0.9,
                               np.clip(c * 1.16 + 0.008, 0, 1), rng)
        k.add(P, F, C, weights=np.repeat(b.weights(pos, soft), 5, 0), group="fur", uv=UV, normal=N)

    eyes = [head + v3(side * r * 0.4, r * 0.15, r * 0.88) for side in (-1, 1)]
    bare = {"brioche": 0.045, "sillage": info["hips"][1] * 0.75, "falot": info["hips"][1] * 0.7, "farine": 0.04,
            "tictac": 0.04}.get(name, 0.035)

    def furry(p, nr):
        keep = p[:, 1] > bare
        keep &= np.min([np.linalg.norm(p - e, axis=1) for e in eyes], axis=0) > s["eye"] * 2.1
        keep &= np.linalg.norm(p - info["muzzle"], axis=1) > 0.035
        for y0, y1, a0, a1, (cx, cz) in k.covered:                        # no tufts through the clothes
            a = np.arctan2(p[:, 0] - cx, p[:, 2] - cz)
            keep &= ~((p[:, 1] > y0 - 0.008) & (p[:, 1] < y1 + 0.004) & (a > a0) & (a < a1))
        if name == "brosse":
            keep &= (nr[:, 2] > 0.25) | (p[:, 1] < info["hips"][1])
        return keep

    wide = 2.6 if lod else 1.0
    share = 4 if lod else 1
    if s["fur"]:
        count, length, width, stand = s["fur"]
        strands(count // share, length, width * wide, stand, furry, colour)
    if name == "brosse":                                                   # spines over the whole back
        dark, light = lin("4A3122"), lin("E8D3AE")

        def spine_colour(p, nr):
            return mix(dark, light, np.random.default_rng(4).uniform(0, 0.55, len(p)))
        strands(1500 // (4 if lod else 1), 0.062, 0.0042 * (2.4 if lod else 1), 0.95,
                lambda p, nr: (nr[:, 2] < 0.3) & (p[:, 1] > info["hips"][1] * 0.85)
                & ((p[:, 2] < head[2] - r * 0.2) | (nr[:, 1] > 0.6)), spine_colour, (0, -0.2, -1), 0.22)
    prims = k.prims()
    heads = np.array(b.heads, float)
    clips, walk_speed = animate(name, s, b)
    every = np.concatenate([p["v"] for p in prims])
    path = os.path.join(BUILD, f"res_{name}{'_lod1' if lod else ''}.glb")
    tris = gltf.write(path, b.names, b.parents, heads, prims, clips,
                      {"role": "resident", "height_m": round(float(every[:, 1].max()), 3),
                       "walk_speed_mps": round(walk_speed, 4)})
    print(f"{name} lod{lod}: {tris} triangles, {len(b.names)} bones, {every[:, 1].max():.2f} m, walk {walk_speed:.3f} m/s")


# motion ----------------------------------------------------------------------
def basis(d, pole):
    d = unit(d)
    p = unit(pole - d * (pole * d).sum())
    return np.stack((d, p, np.cross(d, p)), 1)


class Rig:
    def __init__(self, b):
        self.b = b
        self.heads = np.array(b.heads, float)
        self.ix = b.names.index
        self.offset = np.array([h - (self.heads[p] if p >= 0 else 0) for h, p in zip(self.heads, b.parents)])

    def frame(self):
        self.local = np.tile((0, 0, 0, 1.0), (len(self.b.names), 1))
        self.shift = self.offset.copy()

    def world(self, name):
        i, chain = self.ix(name), []
        while i >= 0:
            chain.append(i)
            i = self.b.parents[i]
        q, p = v3(0, 0, 0), v3(0, 0, 0)
        q = np.array((0, 0, 0, 1.0))
        for i in reversed(chain):
            p = p + rot(q, self.shift[i])
            q = qmul(q, self.local[i])
        return q, p

    def ik(self, upper, lower, end, target, pole):
        """Puts the joint `end` on `target`; the middle joint bends towards `pole`."""
        u, l, e = self.ix(upper), self.ix(lower), self.ix(end)
        a, c = np.linalg.norm(self.offset[l]), np.linalg.norm(self.offset[e])
        pq, _ = self.world(self.b.names[self.b.parents[u]])
        _, start = self.world(upper)
        to = target - start
        d = np.clip(np.linalg.norm(to), abs(a - c) + 1e-4, (a + c) * 0.9995)
        axis = unit(to)
        cos = (a * a + d * d - c * c) / (2 * a * d)
        side = unit(pole - axis * (pole * axis).sum())
        mid = start + axis * a * cos + side * a * np.sqrt(max(1 - cos * cos, 0))
        goal = start + axis * d
        rest_mid = self.heads[l] - self.heads[u]
        rest_end = self.heads[e] - self.heads[l]
        rest_axis = unit(self.heads[e] - self.heads[u])
        rest_pole = unit(rest_mid - rest_axis * (rest_mid * rest_axis).sum())
        if np.linalg.norm(rest_mid - rest_axis * (rest_mid * rest_axis).sum()) < 1e-3:
            rest_pole = unit(pole)
        qu = mat_q(basis(mid - start, side) @ basis(rest_mid, rest_pole).T)
        ql = mat_q(basis(goal - mid, side) @ basis(rest_end, rest_pole).T)
        self.local[u] = qmul(qconj(pq), qu)
        self.local[l] = qmul(qconj(qu), ql)

    def orient(self, name, q):
        i = self.ix(name)
        pq, _ = self.world(self.b.names[self.b.parents[i]])
        self.local[i] = qmul(qconj(pq), q)


def turn(pitch=0.0, yaw=0.0, roll=0.0):
    return qmul(qaxis((0, 1, 0), yaw), qmul(qaxis((1, 0, 0), pitch), qaxis((0, 0, 1), roll)))


# Each activity: seconds and a function of the phase (0..1) giving what differs from standing:
# hands (offsets from the rest hand), tilt of the held thing (pitch, roll), lean, head (pitch, yaw), crouch.
def work(name, clip, p):
    s, c = np.sin(TAU * p), np.cos(TAU * p)
    out = max(s, 0.0)
    pulse = smooth(np.sin(np.pi * p) * 1.6)
    d = dict(R=v3(0, 0, 0), L=v3(0, 0, 0), tool=(0.0, 0.0), lean=0.0, head=(0.0, 0.0), crouch=0.0)
    key = (name, clip)
    if key == ("brioche", "work"):          # slides the peel into the oven and back
        d.update(R=v3(-0.01, 0.06 + 0.01 * s, 0.05 + 0.07 * out), L=v3(-0.09, 0.07, 0.07 + 0.07 * out),
                 tool=(1.05 + 0.25 * out, 0), lean=0.10 + 0.16 * out, head=(0.12, 0))
    elif key == ("brioche", "tend"):        # kneads
        push = np.sin(2 * TAU * p)
        d.update(R=v3(0.01, 0.07 - 0.025 * push, 0.11 + 0.02 * push), L=v3(-0.01, 0.07 + 0.025 * push, 0.11 - 0.02 * push),
                 tool=(0.15, -0.35), lean=0.22 + 0.04 * np.sin(4 * TAU * p), head=(0.2, 0.05 * s))
    elif key == ("sillage", "work"):        # holds the rod, very still, one little tug
        tug = np.exp(-((p - 0.7) / 0.05) ** 2)
        d.update(R=v3(-0.05, 0.14 + 0.05 * tug, 0.16), L=v3(0.10, 0.11, 0.14), tool=(1.0 - 0.30 * tug + 0.02 * s, 0),
                 head=(0.28 - 0.10 * tug, 0.06 * s), lean=0.06)
    elif key == ("sillage", "tend"):        # casts again
        swing = np.interp(p, (0, 0.3, 0.48, 0.65, 1), (1.0, -0.55, 1.35, 1.05, 1.0))
        d.update(R=v3(-0.02, 0.20 - 0.06 * swing, 0.08 + 0.07 * swing), L=v3(0.06, 0.07, 0.08), tool=(float(swing), 0),
                 lean=0.05 + 0.08 * swing, head=(0.1, 0))
    elif key == ("falot", "work"):          # raises the pole to the lamp and waits for the flame
        up = smooth(p / 0.3) * smooth((1 - p) / 0.25)
        d.update(R=v3(0.06 * up, 0.06 + 0.22 * up, 0.08 + 0.05 * up), L=v3(-0.08 * up, 0.04 + 0.10 * up, 0.08 * up),
                 tool=(0.38 * up, 0.0), head=(-0.55 * up, 0), lean=-0.06 * up)
    elif key == ("falot", "tend"):          # trims the wick
        d.update(R=v3(0.01, 0.09, 0.08), L=v3(-0.10, 0.20 + 0.012 * np.sin(4 * TAU * p), 0.11), tool=(0.75, -0.5),
                 head=(0.05, -0.15 + 0.05 * s))
    elif key == ("mousse", "work"):         # waters, slowly
        d.update(R=v3(-0.03, 0.10 * pulse, 0.11 * pulse), tool=(0.75 * smooth(np.sin(np.pi * p) * 2 - 0.8), 0),
                 lean=0.14 * pulse, head=(0.22 * pulse, 0.12 * s * pulse))
    elif key == ("mousse", "tend"):         # bends to a sprout
        d.update(R=v3(0.03, 0.05 * pulse, 0.02), L=v3(-0.02, -0.02 * pulse, 0.13 * pulse), crouch=0.035 * pulse,
                 lean=0.30 * pulse, head=(0.15 * pulse, 0))
    elif key == ("pli", "work"):            # slips a letter in the box
        put = smooth(np.sin(np.pi * p) * 2 - 0.6)
        d.update(L=v3(-0.05, 0.10 + 0.08 * put, 0.09 + 0.11 * put), R=v3(0, 0.01, 0), tool=(0.0, 0), lean=0.10 * put,
                 head=(0.1, 0.1 * put))
    elif key == ("pli", "tend"):            # searches the satchel, ears busy
        d.update(L=v3(-0.02, 0.12, 0.13), R=v3(-0.07 + 0.02 * np.sin(3 * TAU * p), 0.02, -0.02 + 0.03 * np.cos(3 * TAU * p)),
                 lean=0.10, head=(0.32, -0.30 + 0.05 * s))
    elif key == ("brosse", "work"):         # sweeps from right to left
        d.update(R=v3(0.04 + 0.075 * s, 0.085, 0.14 + 0.02 * c), L=v3(-0.11 + 0.055 * s, 0.14, 0.13),
                 tool=(-0.48 - 0.10 * c, -0.35 * s), lean=0.16, head=(0.25, 0.22 * s))
    elif key == ("brosse", "tend"):         # leans on the broom and looks at the sky
        d.update(R=v3(-0.04, 0.09, 0.07), L=v3(-0.12, 0.08, 0.09), tool=(0.0, -0.05), head=(-0.30 * pulse, 0.45 * s), lean=-0.05)
    elif key == ("clapotis", "work"):       # beats and rinses the sheet
        lift = smooth(out * 1.3)
        d.update(R=v3(0.04, 0.02 + 0.13 * lift, 0.11), L=v3(-0.04, 0.02 + 0.13 * lift, 0.11), tool=(-0.5 + 0.8 * lift, 0),
                 crouch=0.075 * (1 - lift), lean=0.34 - 0.28 * lift, head=(0.15, 0))
    elif key == ("clapotis", "tend"):       # hangs it
        d.update(R=v3(0.02, 0.22 * pulse, 0.11 * pulse), L=v3(-0.06 * pulse, 0.22 * pulse, 0.11 * pulse), tool=(0.1 * s, 0),
                 lean=-0.08 * pulse, head=(-0.3 * pulse, 0))
    elif key == ("farine", "work"):         # heaves the sack down and up again
        down = smooth(np.sin(np.pi * p) * 1.8 - 0.4)
        d.update(R=v3(0.09, 0.09 - 0.11 * down, 0.14), L=v3(-0.02, 0.09 - 0.11 * down, 0.15), tool=(0.3 * down, 0),
                 crouch=0.070 * down, lean=0.05 + 0.34 * down, head=(0.1 * down, 0))
    elif key == ("farine", "tend"):         # wipes its brow
        d.update(R=v3(0.09, 0.08, 0.12), L=v3(-0.05 + 0.04 * np.sin(2 * TAU * p) * pulse, 0.25 * pulse, 0.10 * pulse),
                 head=(-0.12 * pulse, 0))
    elif key == ("tictac", "work"):         # winds the clockwork
        d.update(R=v3(-0.02 + 0.015 * np.cos(2 * TAU * p), 0.13 + 0.015 * np.sin(2 * TAU * p), 0.11), L=v3(-0.02, 0.07, 0.08),
                 tool=(1.45, TAU * ((2 * p) % 1) * 0.25 - 0.8 if p < 0.999 else -0.8), head=(0.05, 0.0), lean=0.06)
    elif key == ("tictac", "tend"):         # tilts the head at the hands of the clock
        d.update(R=v3(0.01, 0.04, 0.05), L=v3(0.0, 0.03, 0.03), tool=(0.35, 0), head=(-0.42, 0.25 * s), lean=-0.06)
    return d


def animate(name, s, b):
    rig = Rig(b)
    ix, heads = rig.ix, rig.heads
    stride, period, lift = s["walk"]
    speed = stride / (DUTY * period)
    carried = {"falot": (v3(-0.01, 0.05, 0.08), (0.0, 0)), "brioche": (v3(0, 0.05, 0.05), (0.35, 0)),
               "sillage": (v3(0, 0.10, 0.09), (-0.45, 0)), "brosse": (v3(0, 0.09, 0.07), (0.25, 0)),
               "mousse": (v3(0, 0.02, 0.03), (0.0, 0)), "farine": (v3(0.09, 0.09, 0.13), (0, 0)),
               "clapotis": (v3(0.02, 0.10, 0.11), (0, 0)), "tictac": (v3(0, 0.05, 0.05), (0.5, 0)),
               "pli": (v3(0, 0.0, 0.0), (0, 0))}[name]      # its letter hand is set below
    out = {}
    for clip, seconds in (("idle", 4.0), ("walk", period), ("work", 3.0), ("tend", 4.0)):
        t, q = keys(seconds, 30, len(b.names))
        pos = {ix("hips"): np.zeros((len(t), 3))}
        for i, time in enumerate(t):
            p = (time / seconds) % 1.0
            rig.frame()
            hips = ix("hips")
            breath = np.sin(TAU * p * (2 if clip == "idle" else 1))
            d = dict(R=v3(0, 0, 0), L=v3(0, 0, 0), tool=(0.0, 0.0), lean=0.0, head=(0.0, 0.0), crouch=0.0)
            foot = {S: heads[ix("foot." + S)].copy() for S in "LR"}
            sway = 0.0
            if clip in ("work", "tend"):
                d = work(name, clip, p)
            else:
                hand, tool = carried
                d["R"], d["tool"] = hand.copy(), tool
                if name == "farine":
                    d["L"] = v3(-0.03, 0.09, 0.13)
                if name == "pli":                                   # the letter held in front, to be seen
                    d["L"] = v3(-0.02, 0.09, 0.12)
                if clip == "idle":
                    d["head"] = (0.04 * breath, 0.35 * np.sin(TAU * p) ** 3)
            if clip == "walk":
                for S, o in (("L", 0.0), ("R", 0.5)):
                    u = (p + o) % 1.0
                    if u < DUTY:
                        z, y = stride * (0.5 - u / DUTY), 0.0
                    else:
                        w = (u - DUTY) / (1 - DUTY)
                        z, y = stride * (-0.5 + smooth(w)), lift * np.sin(np.pi * w)
                    foot[S] += v3(0, y, z)
                swing = np.sin(TAU * p)
                sway = 0.06 * swing
                d["crouch"] = 0.012 + 0.008 * (1 + np.cos(2 * TAU * p)) / 2
                d["lean"] = {"pli": 0.20, "sillage": 0.04, "farine": 0.02}.get(name, 0.08)
                reach = min(stride * 0.3, 0.07)
                d["L"] = d["L"] + v3(0, 0, reach * swing * (0.3 if name in ("farine", "clapotis") else 1))
                if name in ("pli", "farine"):
                    d["head"] = (0.04 * np.cos(2 * TAU * p), 0)
                if name == "sillage":
                    d["head"] = (0.10 * np.cos(2 * TAU * p), 0)
            rig.shift[hips] = rig.offset[hips] + v3(0, -d["crouch"] + (0.0025 * breath if clip != "walk" else 0), 0)
            rig.local[hips] = turn(0, sway, sway * 0.5)
            rig.local[ix("chest")] = turn(d["lean"], -sway * 1.6, -sway * 0.3)
            rig.local[ix("head")] = turn(d["head"][0] - d["lean"] * 0.6, d["head"][1])
            for side, S in ((1, "L"), (-1, "R")):
                pole = v3(0, 0, s["knee"])
                rig.ik("leg_u." + S, "leg_l." + S, "foot." + S, foot[S], pole)
                rig.orient("foot." + S, np.array((0, 0, 0, 1.0)))
                chest_q, chest_p = rig.world("chest")
                rest = heads[ix("hand." + S)] - heads[ix("chest")]
                target = chest_p + rot(chest_q, rest) + d[S]
                rig.ik("arm_u." + S, "arm_l." + S, "hand." + S, target, v3(side * 1.0, -0.3, -0.6))
                pitch, roll = d["tool"] if (S == "R" or name == "clapotis") else (0.0, 0.0)
                rig.orient("hand." + S, turn(pitch, 0, roll))
            for side, S in ((1, "L"), (-1, "R")):
                if "ear." + S in b.names:
                    flop = 0.10 * np.sin(TAU * p * (2 if clip == "walk" else 1) - side * 0.6)
                    twitch = np.exp(-(((p - (0.3 if S == "L" else 0.7)) / 0.04) ** 2))
                    rig.local[ix("ear." + S)] = turn(flop - (0.35 if clip == "walk" else 0) - 0.3 * twitch, 0, side * 0.04 * breath)
                if "wing." + S in b.names:
                    beat = np.sin(TAU * p * (2 if clip == "walk" else 1))
                    rig.local[ix("wing." + S)] = turn(0.06 * beat, side * (0.10 + 0.16 * beat * (clip != "idle")), 0)
            if "tail" in b.names:
                rig.local[ix("tail")] = turn(0.07 * np.sin(TAU * p * 2), 0.14 * np.sin(TAU * p), 0)
            q[i] = rig.local
            pos[hips][i] = rig.shift[hips]
        # neighbouring keys on the same side of the quaternion sphere
        for i in range(1, len(t)):
            flip = (q[i] * q[i - 1]).sum(-1) < 0
            q[i][flip] *= -1
        out[clip] = {"t": t, "rot": q, "pos": pos}
    return out, speed


def main():
    os.makedirs(BUILD, exist_ok=True)
    for name in sys.argv[1:] or SPECS:
        for lod in (0, 1):
            build(name, lod)


if __name__ == "__main__":
    main()
