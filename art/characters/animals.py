#!/usr/bin/env python3
"""Animals built from code: cat, dog and mallard, each with skeleton, smooth weights, fur or plumage and clips.

    python3 art/characters/animals.py   -> build/animal_*.glb
"""
import os

import numpy as np

import gltf
from common import (BUILD, blades, capsule, ellipsoid, keys, lin, mesh_sdf, qmul, qx, qy, qz, ramp, smin, spaced,
                    unit)

TAU = 2 * np.pi


class Body:
    """Bones plus tapered capsules; each capsule follows one bone, weights blend where capsules meet."""

    def __init__(self):
        self.names, self.parents, self.heads, self.shapes = [], [], [], []

    def bone(self, name, parent, head):
        self.names.append(name)
        self.parents.append(self.names.index(parent) if parent else -1)
        self.heads.append(head)

    def cap(self, bone, a, b, ra, rb, k=0.02):
        self.shapes.append((self.names.index(bone), np.array(a, float), np.array(b, float), ra, rb, k))

    def sdf(self, p):
        d = None
        for _, a, b, ra, rb, k in self.shapes:
            c = capsule(p, a, b, ra, rb)
            d = c if d is None else smin(d, c, k)
        return d

    def weights(self, p, soft):
        d = np.full((len(p), len(self.names)), 9.0)
        for bone, a, b, ra, rb, _ in self.shapes:
            d[:, bone] = np.minimum(d[:, bone], capsule(p, a, b, ra, rb))
        w = np.exp(-(d - d.min(1, keepdims=True)) / soft)
        w[w < 0.04] = 0
        return w / w.sum(1, keepdims=True)


def quadruped(s):
    """s: metres. y up, +z forward. Legs zig-zag like a real hind leg (stifle forward, hock back)."""
    b = Body()
    H, L, r, lw = s["height"], s["length"], s["girth"], s["leg"]
    hz, cz = -L / 2, L / 2
    b.bone("root", None, (0, 0, 0))
    b.bone("hips", "root", (0, H, hz))
    b.bone("spine", "hips", (0, H, 0))
    b.bone("chest", "spine", (0, H, cz * 0.6))
    neck = np.array((0, H + r * 0.35, cz))
    head = neck + np.array(s["neck"])
    b.bone("neck", "chest", tuple(neck))
    b.bone("head", "neck", tuple(head))
    b.cap("hips", (0, H, hz), (0, H - r * 0.05, hz + L * 0.22), r * 0.98, r * 0.86, 0.04)
    b.cap("spine", (0, H - r * 0.05, hz + L * 0.2), (0, H - r * 0.08, cz - L * 0.2), r * 0.85, r * 0.92, 0.04)
    b.cap("chest", (0, H - r * 0.08, cz - L * 0.22), (0, H - r * 0.02, cz), r * 0.95, r * 1.04, 0.04)
    b.cap("neck", tuple(neck - (0, r * 0.25, r * 0.15)), tuple(head), r * 0.70, s["skull"] * 0.66, 0.03)
    k = s["skull"]
    b.cap("head", tuple(head), tuple(head + (0, k * 0.1, k * 0.35)), k, k * 0.92, 0.02)
    muzzle = head + np.array((0, -k * 0.28, k * 0.95 + s["muzzle"]))
    b.cap("head", tuple(head + (0, -k * 0.25, k * 0.5)), tuple(muzzle), k * 0.52, k * s["nose"], 0.016)
    for side, S in ((1, "L"), (-1, "R")):
        ear = head + np.array((side * k * 0.62, k * 0.72, -k * 0.05))
        b.bone("ear." + S, "head", tuple(ear))
        b.cap("ear." + S, tuple(ear - (0, k * 0.1, 0)), tuple(ear + np.array(s["ear"]) * (side, 1, 1)),
              s["earbase"], s["earbase"] * 0.22, 0.008)
        for part, z, chain in (("hind", hz + L * 0.04, ((0.0, 0.90), (0.20, 0.52), (-0.10, 0.22), (0.0, 0.0))),
                               ("fore", cz - L * 0.07, ((0.0, 0.84), (-0.045, 0.52), (-0.012, 0.18), (0.022, 0.0)))):
            x = side * r * 0.56
            pts = [np.array((x, max(H * fy, lw * 0.8), z + H * fz)) for fz, fy in chain]
            parent = "hips" if part == "hind" else "chest"
            for i, seg in enumerate(("upper", "lower", "paw")):
                name = f"{part}_{seg}.{S}"
                b.bone(name, parent if i == 0 else f"{part}_{('upper', 'lower')[i - 1]}.{S}", tuple(pts[i]))
                ra = (r * (0.52 if part == "hind" else 0.40), lw, lw * 0.82)[i]
                rb = (lw, lw * 0.82, lw * 0.95)[i]
                b.cap(name, tuple(pts[i]), tuple(pts[i + 1]), ra, rb, 0.022 if i == 0 else 0.008)
            b.cap(f"{part}_paw.{S}", tuple(pts[3]), tuple(pts[3] + (0, 0, lw * 1.2)), lw * 0.95, lw * 0.8, 0.008)
    tail = np.array((0, H + r * 0.25, hz - r * 0.85))
    seg = np.array(s["tail"], float)
    parent = "hips"
    for i in range(3):
        name = f"tail{i + 1}"
        b.bone(name, parent, tuple(tail))
        nxt = tail + seg[i]
        b.cap(name, tuple(tail), tuple(nxt), s["tailr"] * (1 - 0.18 * i), s["tailr"] * (1 - 0.18 * (i + 1)), 0.012)
        tail, parent = nxt, name
    eye = head + np.array((0, k * 0.16, k * 0.35))
    return b, dict(head=head, muzzle=muzzle, eye=eye, skull=k)


def mallard():
    b = Body()
    b.bone("root", None, (0, 0, 0))
    b.bone("body", "root", (0, 0.17, -0.02))
    b.bone("neck", "body", (0, 0.20, 0.10))
    b.bone("head", "neck", (0, 0.31, 0.135))
    b.bone("tail1", "body", (0, 0.19, -0.14))
    b.cap("body", (0, 0.168, -0.08), (0, 0.172, 0.055), 0.080, 0.094, 0.03)
    b.cap("tail1", (0, 0.182, -0.12), (0, 0.228, -0.235), 0.052, 0.008, 0.035)
    b.cap("neck", (0, 0.195, 0.095), (0, 0.305, 0.135), 0.043, 0.029, 0.03)
    b.cap("head", (0, 0.312, 0.130), (0, 0.318, 0.158), 0.041, 0.037, 0.015)
    for side, S in ((1, "L"), (-1, "R")):
        x = side * 0.04
        b.bone("leg." + S, "body", (x, 0.115, 0.0))
        b.bone("foot." + S, "leg." + S, (x, 0.018, 0.005))
        b.bone("wing." + S, "body", (side * 0.068, 0.20, 0.05))
        b.cap("leg." + S, (x, 0.115, 0.0), (x, 0.018, 0.005), 0.016, 0.009, 0.01)
        b.cap("foot." + S, (x, 0.008, 0.010), (x, 0.005, 0.046), 0.010, 0.022, 0.018)        # the web
        for toe in (-0.028, 0.0, 0.028):
            b.cap("foot." + S, (x, 0.012, 0.0), (x + toe, 0.007, 0.065), 0.010, 0.007, 0.012)
        b.cap("wing." + S, (side * 0.066, 0.190, 0.040), (side * 0.040, 0.208, -0.150), 0.036, 0.008, 0.008)
    return b, dict(head=np.array((0, 0.314, 0.14)), eye=np.array((0, 0.325, 0.152)), skull=0.038)


# looks -----------------------------------------------------------------------
def cat_colour(p, n, info, rng):
    x, y, z = p.T
    base = np.tile(lin("A8743F"), (len(p), 1))
    stripe = ramp(0.35, 0.75, np.sin(z * 120 + 2.2 * np.sin(y * 45 + x * 30)))[:, None]
    base += (lin("5E3A1E") - base) * stripe * ramp(0.20, 0.26, y)[:, None]
    belly = (ramp(0.1, 0.8, -n[:, 1]) * (np.abs(x) < 0.05))[:, None]
    chin = (1 - ramp(0.02, 0.06, np.linalg.norm(p - info["muzzle"], axis=1)))[:, None]
    socks = (1 - ramp(0.02, 0.06, y))[:, None]
    return base + (lin("EFE4D2") - base) * np.maximum(np.maximum(belly * 0.8, chin), socks)


def dog_colour(p, n, info, rng):
    x, y, z = p.T
    base = np.tile(lin("C08A4E"), (len(p), 1))
    base += (lin("8F5C30") - base) * ramp(0.3, 1.0, n[:, 1])[:, None] * 0.7
    chest = (ramp(0.0, 0.7, n[:, 2] - n[:, 1]) * ramp(0.14, 0.2, z) * (y < info["head"][1] - 0.06))[:, None]
    muzzle = (1 - ramp(0.04, 0.09, np.linalg.norm(p - info["muzzle"], axis=1)))[:, None]
    ears = ((np.abs(x) > info["skull"] * 0.7) & (y > info["head"][1] - 0.08) & (z > info["head"][2] - 0.06))[:, None]
    base += (lin("EBD9BC") - base) * np.maximum(chest, muzzle)
    return np.where(ears, lin("80502A"), base)


def duck_colour(p, n, info, rng):
    x, y, z = p.T
    speck = rng.uniform(0.82, 1.12, len(p))[:, None]
    col = np.tile(lin("8E857A"), (len(p), 1)) * speck
    col[(z > 0.045) & (y < 0.24)] = lin("5B2E20")                           # chestnut breast
    col[(y > 0.205) & (z < 0.04)] = lin("5C5048")                           # brown back
    col[(z < -0.13)] = lin("17161A")                                        # black rump
    col[(z < -0.185)] = lin("E8E6E0")                                       # white tail
    col[(y > 0.205) & (z > 0.05)] = lin("E9E6DC")                           # collar
    col[(y > 0.232) & (z > 0.05)] = lin("12573C")                           # green head
    col[(np.abs(x) > 0.055) & (((z + 0.045) / 0.040) ** 2 + ((y - 0.188 + 0.15 * z) / 0.012) ** 2 < 1)] = lin("2D3A9A")
    col[(y < 0.085)] = lin("E8761E")                                        # legs and webbed feet
    return col


# clips -----------------------------------------------------------------------
def quad_clips(b, s):
    ix, nb = b.names.index, len(b.names)
    H = s["height"]
    heads = np.array(b.heads)

    def rest(i, n):
        return np.tile(heads[i] - (heads[b.parents[i]] if b.parents[i] >= 0 else 0), (n, 1))

    def tail(q, t, period, amount, lift=0.0):
        for i in range(3):
            q[:, ix(f"tail{i + 1}")] = qmul(qy(amount * np.sin(TAU * t / period - i * 0.9)),
                                            qx(np.full(len(t), lift)))

    def gait(seconds, phases, duty, swing, bob, pitch):
        t, q = keys(seconds, 30, nb)
        root = rest(0, len(t))
        root[:, 1] = bob * np.sin(2 * TAU * t / seconds)
        for (part, S), o in phases.items():
            u = (t / seconds + o) % 1
            stance = u < duty
            # foot goes back linearly on the ground, comes forward in the air
            a = np.where(stance, -swing + 2 * swing * u / duty, swing * np.cos(np.pi * (u - duty) / (1 - duty)))
            fold = np.where(stance, 0, np.sin(np.pi * (u - duty) / (1 - duty)))
            sign = 1 if part == "hind" else -1
            q[:, ix(f"{part}_upper.{S}")] = qx(a - sign * 0.35 * fold)
            q[:, ix(f"{part}_lower.{S}")] = qx((0.9 if part == "hind" else -0.55) * fold)
            q[:, ix(f"{part}_paw.{S}")] = qx(-a * 0.6 + (1.1 * fold if part == "fore" else -0.3 * fold))
        q[:, ix("spine")] = qx(pitch * np.sin(TAU * t / seconds))
        q[:, ix("neck")] = qx(0.05 * np.sin(2 * TAU * t / seconds))
        tail(q, t, seconds, 0.22)
        return {"t": t, "rot": q, "pos": {0: root}}

    out = {}
    t, q = keys(4.0, 30, nb)
    look = np.sin(TAU * t / 4.0)
    q[:, ix("neck")] = qy(0.25 * look ** 3)
    q[:, ix("head")] = qmul(qy(0.3 * look ** 3), qz(0.1 * np.sin(TAU * t / 2.0) ** 5))
    for S, o in (("L", 0.0), ("R", 1.3)):
        q[:, ix("ear." + S)] = qx(-0.35 * np.maximum(np.sin(TAU * t / 4.0 + o), 0) ** 16)
    breath = rest(ix("chest"), len(t))
    breath[:, 1] += 0.004 * np.sin(TAU * t / 2.0) * H / 0.3
    tail(q, t, 2.0 if s["wag"] else 4.0, s["wag"] or 0.18)
    out["idle"] = {"t": t, "rot": q, "pos": {ix("chest"): breath}}
    out["walk"] = gait(s["walk"], {("hind", "L"): 0.0, ("fore", "L"): 0.75, ("hind", "R"): 0.5,
                                   ("fore", "R"): 0.25}, 0.64, 0.34, H * 0.012, 0.02)
    out["run"] = gait(s["run"], {("hind", "L"): 0.0, ("hind", "R"): 0.1, ("fore", "L"): 0.55,
                                 ("fore", "R"): 0.45}, 0.38, 0.75, H * 0.09, 0.14)

    # sit: from standing to sitting in one second, then held (play once, do not loop)
    t, q = keys(1.2, 30, nb)
    k = ramp(0.0, 1.0, t)
    tilt = 0.62
    root = rest(ix("hips"), len(t))
    root[:, 1] -= k * H * 0.60
    q[:, ix("hips")] = qx(-tilt * k)
    q[:, ix("neck")] = qx(tilt * 0.6 * k)
    q[:, ix("head")] = qx(tilt * 0.4 * k)
    for S in "LR":
        q[:, ix("fore_upper." + S)] = qx(tilt * k)
        q[:, ix("hind_upper." + S)] = qx((tilt - 1.15) * k)
        q[:, ix("hind_lower." + S)] = qx(1.95 * k)
        q[:, ix("hind_paw." + S)] = qx(-0.80 * k)
    q[:, ix("tail1")] = qx((tilt - 0.7) * k)
    out["sit"] = {"t": t, "rot": q, "pos": {ix("hips"): root}}
    return out


def duck_clips(b):
    ix, nb = b.names.index, len(b.names)
    heads = np.array(b.heads)

    def rest(i, n):
        return np.tile(heads[i] - (heads[b.parents[i]] if b.parents[i] >= 0 else 0), (n, 1))

    out = {}
    t, q = keys(4.0, 30, nb)
    q[:, ix("head")] = qmul(qy(0.55 * np.sin(TAU * t / 4) ** 3), qz(0.15 * np.sin(TAU * t / 2) ** 3))
    q[:, ix("tail1")] = qy(0.3 * np.sin(TAU * t * 4) * np.maximum(np.sin(TAU * t / 4), 0) ** 8)
    out["idle"] = {"t": t, "rot": q}
    t, q = keys(0.6, 30, nb)
    ph = TAU * t / 0.6
    root = rest(0, len(t))
    root[:, 1] = 0.008 * np.abs(np.sin(ph))
    q[:, ix("body")] = qmul(qz(0.13 * np.sin(ph)), qy(0.10 * np.cos(ph)))
    q[:, ix("neck")] = qx(0.14 * np.sin(2 * ph))
    q[:, ix("head")] = qx(-0.10 * np.sin(2 * ph))
    pos = {0: root}
    for S, o in (("L", 0.0), ("R", np.pi)):
        leg = ix("leg." + S)
        q[:, leg] = qx(-0.45 * np.sin(ph + o))
        q[:, ix("foot." + S)] = qx(0.45 * np.sin(ph + o))
        pos[leg] = rest(leg, len(t))
        pos[leg][:, 1] += 0.022 * np.maximum(np.cos(ph + o), 0)
    out["walk"] = {"t": t, "rot": q, "pos": pos}
    t, q = keys(1.6, 30, nb)
    k = np.interp(t, (0, 0.35, 0.55, 0.7, 0.85, 1.0, 1.6), (0, 1, 0.8, 1, 0.8, 1, 0))
    q[:, ix("body")] = qx(0.62 * k)
    q[:, ix("neck")] = qx(1.40 * k)
    q[:, ix("head")] = qx(-0.65 * k)
    q[:, ix("leg.L")] = q[:, ix("leg.R")] = qx(-0.62 * k)
    out["peck"] = {"t": t, "rot": q}
    return out


# build -----------------------------------------------------------------------
def build(name, b, info, colour, clips, look, lod=0):
    if lod:                 # far level: coarse skin of the same colours, a few wider tufts, no whiskers
        look = dict(look, voxel=look["voxel"] * 1.6, skin_tris=look["skin_tris"] // 3, strands=look["strands"] // 7,
                    width=look["width"] * 2.8)
    rng = np.random.default_rng(11)
    pts = np.array([q for sh in b.shapes for q in (sh[1], sh[2])])
    pad = max(max(sh[3], sh[4]) for sh in b.shapes) + 0.01
    v, f = mesh_sdf(b.sdf, pts.min(0) - pad, pts.max(0) + pad, look["voxel"], look["skin_tris"])
    n = gltf.vertex_normals(v, f)
    col = colour(v, n, info, np.random.default_rng(3))
    prims = [dict(name="skin", v=v, f=f, w=b.weights(v, look["soft"]), color=col * 0.92, material=dict(rough=0.9))]

    r, rn = spaced(v, f, look["strands"], rng)
    k, head = info["skull"], info["head"]
    eyes = []
    for side in (-1, 1):
        probe = info["eye"] + np.array((side * k * 0.42, 0, 0)) + np.linspace(0.09, -0.04, 600)[:, None] \
            * unit(np.array((side * 0.45, 0.05, 0.9)))
        eyes.append(probe[np.argmax(b.sdf(probe) < 0)])
    keep = np.min([np.linalg.norm(r - e, axis=1) for e in eyes], axis=0) > look["eye"] * 1.9
    keep &= r[:, 1] > look.get("bare", 0.0)
    r, rn = r[keep], rn[keep]
    back = np.tile(np.array((0, -0.35, -1.0)), (len(r), 1))
    back[r[:, 1] < head[1] * 0.45] = (0, -1, -0.15)                                     # down the legs
    d = unit(back - rn * (back * rn).sum(1, keepdims=True)) + rn * look["stand"] + rng.normal(0, 0.18, r.shape)
    face = 1 - 0.6 * (1 - ramp(k * 0.8, k * 2.2, np.linalg.norm(r - (head + (0, 0, k)), axis=1)))
    length = look["fur"] * face * rng.uniform(0.7, 1.3, len(r))
    if "tailfur" in look:
        length *= 1 + look["tailfur"] * ramp(0.0, 0.08, b.heads[b.names.index("tail1")][2] - r[:, 2])
    c = colour(r, rn, info, np.random.default_rng(3))
    FP, FF, FC, FUV, FN = blades(r, rn, d, length, np.full(len(r), look["width"]), rn * -0.25, c * 0.9,
                                 np.clip(c * 1.18 + 0.01, 0, 1), rng)
    prims.append(dict(name="fur", v=FP, f=FF, w=np.repeat(b.weights(r, look["soft"]), 5, 0), color=FC, uv=FUV,
                      normal=FN, material=dict(rough=0.8, double=True)))

    if "extra" in look:                             # bare rigid pieces of the head, merged into the skin's draw
        ev, ef, ec = look["extra"](lod)
        ew = np.zeros((len(ev), len(b.names)))
        ew[:, b.names.index("head")] = 1
        skin = prims[0]
        skin["f"] = np.concatenate((skin["f"], ef + len(skin["v"])))
        for key, more in (("v", ev), ("w", ew), ("color", ec)):
            skin[key] = np.concatenate((skin[key], more))

    def part(pname, meshes, bone, material):
        offs = np.cumsum([0] + [len(m[0]) for m in meshes[:-1]])
        pv = np.concatenate([m[0] for m in meshes])
        w = np.zeros((len(pv), len(b.names)))
        w[:, b.names.index(bone)] = 1
        prims.append(dict(name=pname, v=pv, f=np.concatenate([m[1] + o for m, o in zip(meshes, offs)]), w=w,
                          material=material))

    er = look["eye"]
    out = [unit(np.array((np.sign(e[0]) * 0.45, 0.05, 0.9))) for e in eyes]
    part("eyes", [ellipsoid(e - o * er * 0.35, (er, er, er)) for e, o in zip(eyes, out)], "head",
         dict(color=lin(look["iris"]), rough=0.06))
    part("glints", [ellipsoid(e + o * er * 0.68 + (0, er * 0.35, 0), (er * 0.2,) * 3, lat=5, lon=8)
                    for e, o in zip(eyes, out)], "head", dict(color=(1, 1, 1), rough=0.2))
    if "muzzle" in info:
        zs = info["muzzle"] + np.linspace(0.08, -0.04, 500)[:, None] * np.array((0, 0.1, 1.0))
        tip = zs[np.argmax(b.sdf(zs) < 0)]
        part("nose", [ellipsoid(tip, (look["nose"], look["nose"] * 0.75, look["nose"] * 0.6))], "head",
             dict(color=lin(look["nosecol"]), rough=0.35))
        if name == "cat" and not lod:                                       # whiskers
            m = 12
            side = np.tile((-1.0, 1.0), m // 2)
            root = tip + np.c_[side * 0.014, rng.uniform(-0.016, -0.004, m), np.full(m, -0.008)]
            d_ = np.c_[side, rng.uniform(-0.35, 0.2, m), rng.uniform(0.0, 0.35, m)]
            WP, WF, WC, WUV, WN = blades(root, np.tile((0, 0, 1.0), (m, 1)), d_, np.full(m, 0.06),
                                         np.full(m, 0.00035), np.tile((0, -0.3, -0.2), (m, 1)),
                                         np.tile(lin("F2EEE6"), (m, 1)), np.tile(lin("F2EEE6"), (m, 1)), rng)
            w = np.zeros((len(WP), len(b.names)))
            w[:, b.names.index("head")] = 1
            prims.append(dict(name="fur_whiskers", v=WP, f=WF, w=w, color=WC, uv=WUV, normal=WN,
                              material=dict(rough=0.5, double=True)))
    else:                                                                       # the bill
        bill = [ellipsoid(head + (0, -0.008, 0.052), (0.021, 0.010, 0.042)),
                ellipsoid(head + (0, -0.017, 0.046), (0.017, 0.006, 0.034))]
        part("bill", bill, "head", dict(color=lin("D9A521"), rough=0.35))

    path = os.path.join(BUILD, f"animal_{name}{'_lod1' if lod else ''}.glb")
    heads = np.array(b.heads, float)
    tris = gltf.write(path, b.names, b.parents, heads, prims, clips,
                      {"role": "animal", "height_m": round(float(FP[:, 1].max()), 2), "sit_loops": False,
                       "fur_uv": "u: 0 root..1 tip, v: phase"})
    print(name, tris, "triangles", os.path.getsize(path) // 1024, "KiB", len(b.names), "bones", list(clips))


def both(*args):
    for lod in (0, 1):
        build(*args, lod=lod)


def main():
    os.makedirs(BUILD, exist_ok=True)
    cat = dict(height=0.25, length=0.27, girth=0.078, leg=0.022, neck=(0, 0.06, 0.06), skull=0.066,
               muzzle=0.0, nose=0.34, ear=(0.018, 0.056, -0.006), earbase=0.031,
               tail=((0, 0.03, -0.11), (0, 0.07, -0.07), (0, 0.10, -0.01)), tailr=0.026, walk=0.9, run=0.45, wag=0)
    b, info = quadruped(cat)
    both("cat", b, info, cat_colour, quad_clips(b, cat),
          dict(voxel=0.0042, skin_tris=5000, soft=0.012, strands=7000, fur=0.022, width=0.0016, stand=0.45,
               eye=0.0145, iris="3A4A12", nose=0.008, nosecol="B5656A", tailfur=0.7))
    dog = dict(height=0.45, length=0.48, girth=0.135, leg=0.040, neck=(0, 0.15, 0.10), skull=0.093,
               muzzle=0.06, nose=0.42, ear=(0.060, -0.125, 0.0), earbase=0.050,
               tail=((0, 0.02, -0.12), (0, 0.03, -0.11), (0, 0.05, -0.09)), tailr=0.042, walk=1.0, run=0.5, wag=0.5)
    b, info = quadruped(dog)
    both("dog", b, info, dog_colour, quad_clips(b, dog),
          dict(voxel=0.0065, skin_tris=6000, soft=0.022, strands=8500, fur=0.035, width=0.0028, stand=0.35,
               eye=0.0145, iris="24140A", nose=0.026, nosecol="17100E", tailfur=0.9))
    b, info = mallard()
    both("duck", b, info, duck_colour, duck_clips(b),
          dict(voxel=0.0035, skin_tris=5500, soft=0.010, strands=3800, fur=0.018, width=0.0028, stand=0.12,
               eye=0.0065, iris="100C0A", bare=0.09))


if __name__ == "__main__":
    main()
