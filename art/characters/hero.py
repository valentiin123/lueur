#!/usr/bin/env python3
"""Stand-in hero: a small upright white furry mascot, until the final Pompli is approved.

The shape idea (one super-egg reaching the ground minus a soft arch, so legs and body are one surface)
comes from art/blender/pompli_v6_shape.py; this file is independent of it.

    python3 art/characters/hero.py        -> build/hero.glb, build/hero_lod1.glb
"""
import os

import numpy as np

import gltf
from common import (BUILD, ellipsoid, keys, lin, mesh_sdf, qmul, qx, qy, qz, ramp, smin, spaced, unit, blades)

S = dict(rx=0.206, rz=0.176, top=0.398, zc=0.194, nlow=2.8, pear=0.11, notchw=0.060, notchh=0.096,
         blend=0.048, eyex=0.066, eyey=0.202, eyew=0.0172, eyeh=0.0208)

BONES = ["root", "body", "head", "leg.L", "foot.L", "leg.R", "foot.R"]
PARENTS = [-1, 0, 1, 1, 3, 1, 5]
HEADS = np.array(((0, 0, 0), (0, .115, 0), (0, .235, 0), (.082, .125, 0), (.092, .045, 0),
                  (-.082, .125, 0), (-.092, .045, 0)), float)


def sdf(p):
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    ry = np.where(y < S["zc"], S["zc"] + 0.006, S["top"] - S["zc"])
    t = np.clip((y - S["zc"]) / ry, -1, 1)
    k = 1 - S["pear"] * t
    q = np.hypot(x / (S["rx"] * k), z / (S["rz"] * k))
    n = 2 + (S["nlow"] - 2) * np.clip((S["zc"] - y) / (0.6 * ry), 0, 1)
    d = ((q ** n + np.abs((y - S["zc"]) / ry) ** n) ** (1 / n) - 1) * np.minimum(ry, S["rz"])
    nh = S["notchh"] * (1 - 0.22 * np.clip(np.abs(z) / S["rz"], 0, 1) ** 2)
    e = (np.abs(x / S["notchw"]) ** 2.4 + (np.maximum(y + 0.004, 0) / (nh + 0.004)) ** 2.4) ** (1 / 2.4)
    d = -smin(-d, (e - 1) * S["notchw"], S["blend"])
    return -smin(-d, y - 0.001, 0.024)


def weights(p):
    """Smooth weights: no joint line between the body and the legs."""
    x, y = p[:, 0], p[:, 1]
    leg = 1 - ramp(0.055, 0.175, y)
    left = ramp(-0.035, 0.035, x)
    foot = 1 - ramp(0.025, 0.085, y)
    head = ramp(0.17, 0.30, y)
    w = np.zeros((len(p), len(BONES)))
    w[:, 1] = (1 - leg) * (1 - head)
    w[:, 2] = (1 - leg) * head
    for bone, side in ((3, left), (5, 1 - left)):
        w[:, bone] = leg * side * (1 - foot)
        w[:, bone + 1] = leg * side * foot
    return w


def build(path, body_tris, long_n, under_n, widen):
    rng = np.random.default_rng(7)
    v, f = mesh_sdf(sdf, (-0.25, -0.012, -0.21), (0.25, 0.42, 0.21), 0.0045, body_tris)
    white, root_col, tip_col = lin("F7F5F2"), lin("F0ECE9"), lin("FDFCFB")
    skin_col = np.tile(lin("F1EDEA"), (len(v), 1))

    eyes = []
    for side in (-1, 1):                       # find the skin in front of each eye, set the eye into it
        zs = np.linspace(0.25, 0, 2000)
        probe = np.c_[np.full(2000, side * S["eyex"]), np.full(2000, S["eyey"]), zs]
        hit = probe[np.argmax(sdf(probe) < 0)]
        eps = 0.002
        n = unit(np.array([sdf(hit + d) - sdf(hit - d) for d in np.eye(3) * eps]))
        look = unit(n * 0.45 + np.array((0, 0, 0.55)))
        a = unit(np.cross((0, 1, 0), look))
        up = np.cross(look, a)
        eyes.append((hit, look, a, up))

    def fur(count, length, width, clump):
        r, n = spaced(v, f, count, rng)
        m = r[:, 1] > 0.006
        r, n = r[m], n[m]
        count = len(r)
        # locks: hairs that share a cell point the same, slightly wild, way
        cell = np.floor(r / 0.027).astype(int)
        _, lock = np.unique(cell, axis=0, return_inverse=True)
        wild = unit(rng.normal(0, 1, (lock.max() + 1, 3)))[lock]
        flow = unit(r - np.array((0, S["eyey"], S["rz"]))) * 0.55 + np.array((0, -0.5, -0.1))
        flow[:, 1] += -0.3 * ramp(S["top"] - 0.09, S["top"], r[:, 1])
        d = n * 0.52 + flow * 0.72 + wild * 0.42 + rng.normal(0, 0.12, (count, 3))
        face = (1 - ramp(0.5, 1.5, np.hypot(r[:, 0] / 0.13, (r[:, 1] - S["eyey"] + 0.012) / 0.085))) \
            * ramp(0.0, 0.5, n[:, 2])
        ln = length * (1 - 0.48 * face) * rng.uniform(0.75, 1.2, count)
        ln *= (0.4 + 0.6 * ramp(0.006, 0.085, r[:, 1])) * (1 - 0.35 * ramp(0.35, 0.95, -n[:, 1]))
        near = np.full(count, 99.0)
        for hit, look, a, up in eyes:
            q = r - hit
            e = np.hypot(q @ a / S["eyew"], q @ up / S["eyeh"])
            e[np.linalg.norm(q, axis=1) > 0.085] = 99
            w = (1 - ramp(1.0, 2.6, e))[:, None]
            d = d * (1 - w) + (unit(q - look * (q @ look)[:, None]) + n * 0.3) * w   # coat opens round the eyes
            near = np.minimum(near, e)
        ln *= 0.14 + 0.86 * ramp(1.3, 4.4, near)
        dn = (unit(d) * n).sum(1)
        d = unit(d) + n * np.maximum(0.3 - dn, 0)[:, None]
        bend = unit(rng.normal(0, 1, (count, 3)) + np.array((0, -0.6, 0))) * 0.4
        croot, ctip = np.tile(root_col, (count, 1)), np.tile(tip_col, (count, 1))
        for hit, look, a, up in eyes:                                   # faint cheeks, dyed into the coat
            side = np.sign(hit[0])
            c = hit + np.array((side * 0.030, -0.029, 0.002))
            blush = 0.55 * (1 - ramp(0.008, 0.033, np.linalg.norm((r - c) * (1, 1.35, 0.55), axis=1)))[:, None]
            croot += (lin("FF9FBC") - croot) * blush
            ctip += (lin("FFB9CE") - ctip) * blush
        P, F, C, UV, N = blades(r, n, d, ln, np.full(count, width * widen), bend, croot, ctip, rng)
        # gather each lock towards a shared tip
        d_lock = unit(n * 0.52 + flow * 0.72 + wild * 0.42)
        tip = r + d_lock * ln[:, None]
        centre = np.zeros((lock.max() + 1, 3))
        np.add.at(centre, lock, tip)
        centre /= np.bincount(lock, minlength=len(centre))[:, None]
        pull = (centre[lock] - P.reshape(-1, 5, 3)[:, 4]) * (clump * ramp(2.4, 3.4, near) * (1 - face))[:, None]
        pull[np.linalg.norm(pull, axis=1) > 0.03] *= 0.3
        P = P.reshape(-1, 5, 3) + pull[:, None, :] * np.array((0, 0, 0.3, 0.3, 1.0))[None, :, None]
        P = P.reshape(-1, 3)
        P[:, 1] = np.maximum(P[:, 1], 0.0012)
        keep = np.ones(count, bool)
        pts = P.reshape(-1, 5, 3)
        pts = np.concatenate((pts, (pts[:, :2] + pts[:, 2:4]) / 2, (pts[:, 2:4] + pts[:, 4:]) / 2), 1)
        for hit, look, a, up in eyes:
            q = pts - hit
            keep &= ~((((q @ a) / S["eyew"]) ** 2 + ((q @ up) / S["eyeh"]) ** 2 < 1.45)
                      & (q @ look > -0.014) & (q @ look < 0.09)).any(1)
        k5 = np.repeat(keep, 5)
        nk = keep.sum()
        F = F[:nk * 3]
        weights_ = np.repeat(weights(r[keep]), 5, 0)     # a whole tuft moves with its root
        return P[k5], F, C[k5], UV[k5], N[k5], weights_

    coat = [fur(long_n, 0.048, 0.0018, 0.6), fur(under_n, 0.022, 0.0034, 0.0)]
    offs = np.cumsum([0] + [len(c[0]) for c in coat[:-1]])
    FP, FF, FC, FUV, FN, FW = [np.concatenate([c[i] + (offs[k] if i == 1 else 0) for k, c in enumerate(coat)])
                               for i in range(6)]

    ev, ef, gv, gf = [], [], [], []
    for hit, look, a, up in eyes:
        ew, eh, ed = S["eyew"], S["eyeh"], S["eyew"] * 0.72
        c = hit + look * (0.0135 - ed)
        axes = np.stack((a, up, look))
        p, t = ellipsoid(c, (ew, eh, ed), axes, 14, 20)
        ef.append(t + sum(len(x) for x in ev))
        ev.append(p)
        for du, dv, r in ((0.30, 0.36, 0.27), (-0.34, -0.40, 0.12)):
            pos = c + a * du * ew + up * dv * eh + look * (np.sqrt(1 - du * du - dv * dv) * ed + 0.0002)
            p, t = ellipsoid(pos, (r * ew, r * ew * 1.08, r * ew * 0.22), axes, 5, 10)
            gf.append(t + sum(len(x) for x in gv))
            gv.append(p)
    ev, ef, gv, gf = map(np.concatenate, (ev, ef, gv, gf))

    def on_head(p):
        w = np.zeros((len(p), len(BONES)))
        w[:, 2] = 1
        return w

    prims = [
        dict(name="skin", v=v, f=f, w=weights(v), color=skin_col, material=dict(rough=0.95)),
        dict(name="fur", v=FP, f=FF, w=FW, color=FC, uv=FUV, normal=FN, material=dict(rough=0.75, double=True)),
        dict(name="eyes", v=ev, f=ef, w=on_head(ev), material=dict(color=lin("140F1C"), rough=0.08)),
        dict(name="glints", v=gv, f=gf, w=on_head(gv), material=dict(color=white, rough=0.2)),
    ]
    return gltf.write(path, BONES, PARENTS, HEADS, prims, clips(),
                      {"role": "hero-standin", "height_m": 0.43, "walk_speed_mps": 0.24, "run_speed_mps": 0.75,
                       "glints_are_unlit": True, "fur_uv": "u: 0 root..1 tip, v: phase"})


def clips():
    nb, out = len(BONES), {}
    tau = 2 * np.pi

    def rest(i, n):
        return np.tile(HEADS[i] - (HEADS[PARENTS[i]] if PARENTS[i] >= 0 else 0), (n, 1))

    def gait(seconds, swing, lift, bob, lean, roll, flight):
        t, q = keys(seconds, 30, nb)
        ph = tau * t / seconds
        pos = {0: rest(0, len(t)), 3: rest(3, len(t)), 5: rest(5, len(t))}
        pos[0][:, 1] = bob * np.abs(np.sin(ph)) ** (0.8 if flight else 1)
        q[:, 1] = qmul(qx(np.full(len(t), lean)), qmul(qz(roll * np.sin(ph)), qy(roll * 0.6 * np.cos(ph))))
        q[:, 2] = qx(-lean * 0.55 + 0.04 * np.sin(2 * ph))
        for leg, o in ((3, 0.0), (5, np.pi)):
            a = ph + o
            q[:, leg] = qx(-swing * np.sin(a) - lean)            # negative x = forwards
            q[:, leg + 1] = qx(swing * 0.55 * np.sin(a) + lean * 0.3)
            pos[leg][:, 1] += lift * np.maximum(np.cos(a), 0)
        return {"t": t, "rot": q, "pos": pos}

    t, q = keys(3.0, 30, nb)
    s = np.sin(tau * t / 3.0)
    breath = np.sin(tau * t / 1.5)
    head = rest(2, len(t))
    head[:, 1] += 0.0045 * breath
    q[:, 1] = qz(0.025 * s)
    q[:, 2] = qmul(qz(0.06 * s), qy(0.14 * np.sin(tau * t / 3.0 + 1.2) ** 3))
    out["idle"] = {"t": t, "rot": q, "pos": {2: head}}
    out["walk"] = gait(0.72, 0.62, 0.036, 0.012, 0.06, 0.085, False)
    out["run"] = gait(0.46, 1.0, 0.062, 0.042, 0.26, 0.07, True)

    t, q = keys(1.0, 30, nb)
    key = [0, 0.16, 0.26, 0.50, 0.74, 0.82, 1.0]
    root = rest(0, len(t))
    root[:, 1] = np.where((t > 0.2) & (t < 0.76), 0.22 * np.sin(np.pi * np.clip((t - 0.2) / 0.56, 0, 1)), 0)
    crouch = np.interp(t, key, [0, 0.038, -0.012, 0, -0.004, 0.034, 0])
    body = rest(1, len(t))
    body[:, 1] -= crouch
    tuck = np.interp(t, key, [0, 0, -0.1, 0.55, 0.0, 0, 0])
    q[:, 1] = qx(np.interp(t, key, [0, 0.16, -0.05, 0, 0.04, 0.14, 0]))
    pos = {0: root, 1: body}
    for leg, side in ((3, 1), (5, -1)):
        p = rest(leg, len(t))
        p[:, 1] += np.maximum(crouch, 0) * 0.9 + tuck * 0.045
        pos[leg] = p
        q[:, leg] = qmul(qx(-tuck), qz(side * np.maximum(crouch, 0) * 2.5))
        q[:, leg + 1] = qx(tuck * 0.6)
    out["jump"] = {"t": t, "rot": q, "pos": pos}
    return out


def main():
    os.makedirs(BUILD, exist_ok=True)
    for name, args in (("hero", (4200, 9500, 4800, 1.0)), ("hero_lod1", (1400, 2200, 900, 2.1))):
        path = os.path.join(BUILD, name + ".glb")
        tris = build(path, *args)
        print(name, tris, "triangles", os.path.getsize(path) // 1024, "KiB")


if __name__ == "__main__":
    main()
