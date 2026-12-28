#!/usr/bin/env python3
"""Compares renders with and without Pompli's savings (docs/tech/pompli-moteur.md, 5 bis),
with the preview's shaders, at iPhone 13 pixel size (1170 px high, 52 degrees).

  xvfb-run -a python scripts/check_pompli_lod.py poses.bin
"""
import math
import sys
from pathlib import Path

import moderngl
import numpy as np

import preview_pompli as P

SIZE, FOV = 1170, math.radians(52)
data = Path(sys.argv[1]).read_bytes()
shots = [np.frombuffer(data, "<f4", 84, i + 16).copy().reshape(21, 4) for i in range(0, len(data), 352)]
rig, skin, skin_i, st, face, face_i, shapes, skin_far, dome_far, counts = P.load()
ctx = moderngl.create_standalone_context(require=330)
progs = [ctx.program(vertex_shader=s, fragment_shader=P.PIXEL) for s in (P.SKIN, P.STRAND, P.FACE)]
tex = ctx.texture((SIZE, SIZE), 4, dtype="f4")
fbo = ctx.framebuffer([tex])
msaa = ctx.framebuffer([ctx.renderbuffer((SIZE, SIZE), 4, samples=4, dtype="f4")],
                       ctx.depth_renderbuffer((SIZE, SIZE), samples=4))
skin_vaos = {i: P.skin_vao(ctx, progs[0], skin, index) for i, index in enumerate((skin_i, skin_far))}
fur = P.vao(ctx, progs[1], {"a_root": st["root"], "a_mid": st["mid"], "a_tip": st["tip"], "a_normal": st["normal"],
                            "a_color": st["color"], "a_info": st["info"],
                            "a_bytes": np.stack((st["part"], st["phase"], st["radius"]), 1)}, instanced=True)


def faces(q, mask, far):
    a, b = int(q[15, 0]), int(q[15, 1])
    mouth = (face["info"][:, 0] == 2) | (face["info"][:, 0] == 3)
    sa, sb = np.zeros((len(face), 3)), np.zeros((len(face), 3))
    sa[mouth], sb[mouth] = shapes[a][face["morph"][mouth]], shapes[b][face["morph"][mouth]]
    index = P.face_index(face_i, dome_far, counts, mask, far)
    return P.vao(ctx, progs[2], {"a_position": face["position"], "a_normal": face["normal"][:, :3] / 127.0,
                                 "a_shape_a": sa, "a_shape_b": sb, "a_info": face["info"],
                                 **P.targets(face)[0]}, index) if len(index) else None


def groups(q, az, el, behind=True):
    """As core `pompli::groups`."""
    squeezed, front = q[14, 3] > 0.5, True
    if behind:
        eye = P.camera(3.0, az, el, fov=FOV)[1]
        to = eye - (0.0, 0.375, 0.0)
        front = (q[1, 0] * to[0] + q[1, 1] * to[2]) / np.linalg.norm(to) > -0.75
    shown = [front, front and not squeezed, front and not squeezed and q[12, 0] <= 0.45, front and squeezed,
             q[14, 0] >= 0.05, q[14, 2] >= 0.05, q[14, 1] >= 0.05]
    return sum(int(bool(v)) << i for i, v in enumerate(shown))


def render(q, az, el, dist, fold=0.0, short=False, mask=127, strands=True):
    q = q.copy()
    share = min(max((3.2 / dist) ** 1.3, 0.12), 1.0)
    q[1, 3], q[17, 3] = share * len(st), share ** -0.5
    q[18] = (1.0, 0.0, q[18, 2], len(st))
    q[19] = (fold, mask, 0, 0)
    vp, eye = P.camera(dist, az, el, fov=FOV)
    for prog in progs:
        P.set_pose(prog, q, rig, vp, eye)
    msaa.use()
    ctx.enable(moderngl.DEPTH_TEST)
    msaa.clear(0.035, 0.04, 0.075, 1.0)
    skin_vaos[int(short)].render()
    f = faces(q, mask, short)
    if f:
        f.render()
    if strands:
        fur.render(moderngl.TRIANGLE_STRIP, vertices=5, instances=math.ceil(q[1, 3]))
    ctx.copy_framebuffer(fbo, msaa)
    return (P.neutral(np.frombuffer(tex.read(), "f4").reshape(SIZE, SIZE, 4)[:, :, :3]) * 255).round()


def diff(a, b):
    """(pixels that differ, pixels off by more than 4 levels, worst level)."""
    d = np.abs(a - b).max(-1)
    return np.array(((d > 0).sum(), (d > 4).sum(), d.max()))


def total(rows):
    r = np.array(rows)
    return f"{int(r[:, 0].sum())} pixels différents, {int(r[:, 1].sum())} à plus de 4/255, pire {int(r[:, 2].max())}/255 ({len(r)} vues)"


views = [(az, el) for az in (0, 40, 90, 135, 150, 180, 215, 270, 320) for el in (-5, 15, 50)]
props, behind = [], []
for k, q in enumerate(shots):
    for az, el in views[k % 5::5]:
        ref = render(q, az, el, 2.6)
        mine = groups(q, az, el, behind=False)
        props.append(diff(ref, render(q, az, el, 2.6, mask=mine)))
        if groups(q, az, el) != mine:
            behind.append(diff(ref, render(q, az, el, 2.6, mask=groups(q, az, el))))
# Just past the threshold, on both sides.
for q in shots:
    for az in (141, 219):
        mine = groups(q, az, 8)
        assert mine != groups(q, az, 8, behind=False)
        behind.append(diff(render(q, az, 8, 2.6), render(q, az, 8, 2.6, mask=mine)))
print("accessoires cachés non envoyés :", total(props))
print("visage vu de dos non envoyé    :", total(behind))
# Fully slid, the long and the short lists must give the same image.
print("index réduit à fond 1          :", total([diff(render(q, az, 15, 4.6, 1.0), render(q, az, 15, 4.6, 1.0, short=True))
                                                 for q in shots[::3] for az in (0, 90, 200)]))


def seen(a, b):
    """Over his pixels only: (count, off by > 4/255, by > 24/255, sum of errors)."""
    d = np.abs(a - b).max(-1)[np.abs(a - a[0, 0]).max(-1) > 0]
    return np.array((len(d), (d > 4).sum(), (d > 24).sum(), d.sum()))


def share(r):
    n, four, many, s = r
    return f">4/255 {100 * four / n:.2f} %, >24/255 {100 * many / n:.2f} %, écart moyen {s / n:.2f}/255"


for dist in (3.4, 3.9, 4.6, 6.0):
    t = min(max((dist - 2.9) / 1.5, 0.0), 1.0)
    fold = t * t * (3 - 2 * t)
    mine, yard = 0, 0
    for q in shots[::2]:
        for az in (0, 90, 200):
            ref = render(q, az, 15, dist)
            mine = mine + seen(ref, render(q, az, 15, dist, fold, short=fold >= 1))
            # Yardstick: the same full mesh, the camera one millimetre further.
            yard = yard + seen(ref, render(q, az, 15, dist + 0.001))
    print(f"niveau à {dist} m (m = {fold:.2f}) : {share(mine)}")
    print(f"   repère, caméra reculée 1 mm : {share(yard)}")
