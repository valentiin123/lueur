"""Pompli v5: compact mascot, one short luminous white coat everywhere (face, around the eyes, legs),
two wide furry supports with no foot shape.

    blender -b --factory-startup --python-exit-code 1 -P pompli_v5.py -- \\
        --out DIR [--mode concept|phone] [--only 1,2] [--views face,profil,trois-quarts,dos] [--pct 100]

concept : hair curves (Cycles).
phone   : what the iPhone could draw: low-poly body + small alpha cards of fine hairs following the
          same groom. Simulated in Blender (ideal blending), nothing measured on a device.
Axes: Z up, the hero faces -Y, ground at z = 0, metres.
"""
import argparse
import math
import os
import sys
import time

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--mode", default="concept")
ap.add_argument("--only", default="1,2,3,4")
ap.add_argument("--views", default="face,profil,trois-quarts,dos")
ap.add_argument("--pct", type=int, default=100)
ap.add_argument("--samples", type=int, default=80)
args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
os.makedirs(args.out, exist_ok=True)

K = 8  # points per strand


def lin(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return np.array([x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c])


WHITE = np.array((0.95, 0.95, 0.95))
PINK = lin("FF9DBB")


def ramp(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


# =============================================================== variants
def V(name, note, **kw):
    d = dict(name=name, note=note,
             rx=0.192, ry=0.165, rz=0.156, pear=0.11, zc=0.224,
             legx=0.101, legr=0.065,
             eye=(0.055, 0.58, 0.0208, 0.0262),      # x, height in body (0..1), half width, half height
             fur=0.034, spacing=0.015, tight=0.42, mouth=False)
    d.update(kw)
    return d


VARIANTS = [
    V("Duvet", "poil très court, appuis moyens, yeux moyens", fur=0.022, spacing=0.011),
    V("Pelote", "poil plus gonflé, mèches douces", fur=0.033, spacing=0.017, legr=0.068, legx=0.104,
      eye=(0.057, 0.58, 0.0218, 0.0272)),
    V("Gros appuis", "appuis très larges, petits yeux écartés", legr=0.079, legx=0.110, rx=0.198, fur=0.026,
      eye=(0.062, 0.58, 0.0195, 0.0245)),
    V("Grands yeux", "grands yeux rapprochés, petit sourire", legr=0.072, legx=0.107, fur=0.026,
      eye=(0.050, 0.575, 0.0252, 0.0318), mouth=True),
]

# =============================================================== scene helpers
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def mesh_object(name, verts, faces, mat=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], [], faces)
    if smooth:
        me.shade_smooth()
    if mat:
        me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


def ico(centre, radii, sub=5, shape=None, mat=None):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1)
    for v in bm.verts:
        co = np.array(v.co)
        if shape:
            co = shape(co)
        v.co = Vector(co * np.array(radii) + np.array(centre))
    me = bpy.data.meshes.new("s")
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    if mat:
        me.materials.append(mat)
    ob = bpy.data.objects.new("s", me)
    scene.collection.objects.link(ob)
    return ob


def body_mesh(s):
    zc = s["zc"]

    def shape(c):
        x, y, z = c
        k = 1 + s["pear"] * (-z) - 0.04 * z
        if z < 0:
            z *= 0.90
        return np.array((x * k, y * k, z))

    obs = [ico((0, 0, zc), (s["rx"], s["ry"], s["rz"]), 6, shape)]
    r = s["legr"]
    for side in (-1, 1):                    # one wide stub per side: leg and foot are one volume
        for i in range(8):
            u = i / 7
            z = r * 0.78 + u * (zc - s["rz"] * 0.45 - r * 0.78)
            rr = r * (1.0 + 0.10 * (1 - u) ** 2)
            obs.append(ico((side * s["legx"] * (1 - 0.12 * u), 0.0, z), (rr, rr * 1.04, rr), 4))
    for o in scene.objects:
        o.select_set(o in obs)
    bpy.context.view_layer.objects.active = obs[0]
    bpy.ops.object.join()
    ob = obs[0]
    for kind, kw in (("REMESH", dict(mode="VOXEL", voxel_size=0.0038)), ("SMOOTH", dict(factor=0.6, iterations=14))):
        m = ob.modifiers.new(kind, kind)
        for key, val in kw.items():
            setattr(m, key, val)
        bpy.ops.object.modifier_apply(modifier=m.name)
    co = np.array([v.co for v in ob.data.vertices])
    co[:, 2] = np.maximum(co[:, 2], 0.004)
    ob.data.vertices.foreach_set("co", co.astype(np.float32).ravel())
    ob.data.update()
    ob.data.shade_smooth()
    return ob, zc


def tris_of(ob):
    me = ob.data
    me.calc_loop_triangles()
    P = np.array([v.co for v in me.vertices])
    N = np.array([v.normal for v in me.vertices])
    T = np.array([t.vertices for t in me.loop_triangles])
    return P, N, T


def sample(ob, n, rng):
    P, N, T = tris_of(ob)
    a = np.linalg.norm(np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]]), axis=1)
    pick = T[rng.choice(len(T), n, p=a / a.sum())]
    r1, r2 = np.sqrt(rng.random(n)), rng.random(n)
    w = np.stack((1 - r1, r1 * (1 - r2), r1 * r2), 1)[:, :, None]
    return (P[pick] * w).sum(1), unit((N[pick] * w).sum(1))


def poisson(root, spacing, rng):
    """Indices of evenly spread lock roots."""
    grid, out = {}, []
    for i in rng.permutation(len(root)):
        p = root[i]
        c = tuple((p // spacing).astype(int))
        near = (j for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1)
                for j in grid.get((c[0] + dx, c[1] + dy, c[2] + dz), ()))
        if all(np.sum((root[j] - p) ** 2) > spacing * spacing for j in near):
            grid.setdefault(c, []).append(i)
            out.append(i)
    return np.array(out)


def nearest_index(points, queries):
    tree = KDTree(len(points))
    for i, p in enumerate(points):
        tree.insert(p, i)
    tree.balance()
    return np.array([tree.find(q)[1] for q in queries])


# =============================================================== materials
def principled(name, color, rough=0.5, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = 0.02
    return m


def emission(name, color, strength=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (*color, 1)
    e.inputs["Strength"].default_value = strength
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(e.outputs[0], o.inputs[0])
    return m


GLOW = 0.06


def hair_material():
    m = bpy.data.materials.new("hair")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    L = nt.links.new
    att = nt.nodes.new("ShaderNodeAttribute")
    att.attribute_name = "col"
    h = nt.nodes.new("ShaderNodeBsdfHairPrincipled")
    h.model = "CHIANG"
    h.parametrization = "COLOR"
    L(att.outputs["Color"], h.inputs["Color"])
    h.inputs["Roughness"].default_value = 0.30
    h.inputs["Radial Roughness"].default_value = 0.60
    h.inputs["Coat"].default_value = 0.0
    h.inputs["Random Roughness"].default_value = 0.2
    d = nt.nodes.new("ShaderNodeBsdfDiffuse")   # keeps white fur white
    L(att.outputs["Color"], d.inputs["Color"])
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = 0.36
    L(h.outputs[0], mix.inputs[1])
    L(d.outputs[0], mix.inputs[2])
    glow = nt.nodes.new("ShaderNodeEmission")      # a touch of self light: shadows stay white, not grey
    L(att.outputs["Color"], glow.inputs["Color"])
    gs = nt.nodes.new("ShaderNodeMath")
    gs.operation = "MULTIPLY"
    gs.inputs[1].default_value = GLOW
    L(att.outputs[3], gs.inputs[0])                # alpha of "col" carries the local boost
    L(gs.outputs[0], glow.inputs["Strength"])
    add = nt.nodes.new("ShaderNodeAddShader")
    L(mix.outputs[0], add.inputs[0])
    L(glow.outputs[0], add.inputs[1])
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    L(add.outputs[0], o.inputs[0])
    return m


M_HAIR = hair_material()
M_SKIN = principled("skin", (0.93, 0.93, 0.93), 0.9)
_b = M_SKIN.node_tree.nodes["Principled BSDF"]
_b.inputs["Emission Color"].default_value = (0.93, 0.93, 0.93, 1)
_b.inputs["Emission Strength"].default_value = 0.11
M_MOUTH = principled("mouth", lin("3A2430"), 0.5)
M_EYE = principled("eye", lin("120F1E"), 0.06, coat=0.6)
M_EYE.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.25
M_GLINT = emission("glint", (1, 1, 1), 1.5)


# =============================================================== groom
def guides(bvh, root, nrm, comb, length, rng):
    """One curve per lock: leaves the skin, follows the comb and gravity, never enters the body."""
    n = len(root)
    G = np.empty((n, K, 3))
    for i in range(n):
        nn, c = Vector(nrm[i]), Vector(comb[i])
        d = (nn * 0.55 + c * 0.45).normalized()
        p = Vector(root[i])
        G[i, 0] = p
        seg = length[i] / (K - 1)
        v = length[i] * rng.uniform(0.28, 0.55)
        for k in range(1, K):
            t = k / (K - 1)
            d = (d + c * 0.16 + Vector((0, 0, -0.06 * (0.4 + t)))).normalized()
            q = p + d * seg
            loc, sn, _, _ = bvh.find_nearest(q)
            want = 0.001 + v * math.sin(min(t * 1.25, 1.0) * math.pi / 2)
            h = (q - loc).dot(sn)
            if h < want:
                q = q + sn * (want - h)
            d = (q - p).normalized()
            p = p + d * seg
            p.z = max(p.z, 0.003)
            G[i, k] = p
    return G


def taper(n, rng, r0):
    t = np.linspace(0, 1, K)[None, :]
    return (r0 * (0.75 + 0.5 * rng.random(n)))[:, None] * (1 - 0.92 * t ** 1.5)


def build(idx, s):
    rng = np.random.default_rng(500 + idx)
    body, zc = body_mesh(s)
    bvh = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
    ex, ev, ew, eh = s["eye"]
    ez = zc - s["rz"] + 2 * s["rz"] * ev
    eyes = []
    for side in (-1, 1):
        hit, n, _, _ = bvh.ray_cast(Vector((side * ex, -1, ez)), Vector((0, 1, 0)))
        look = (Vector(n) * 0.45 + Vector((0, -1, 0)) * 0.55).normalized()
        a = Vector((0, 0, 1)).cross(look).normalized()
        if a.x < 0:
            a.negate()
        up = look.cross(a).normalized()
        if up.z < 0:
            up.negate()
        eyes.append((np.array(hit), np.array(look), np.array(a), np.array(up)))
    face_c = np.array((0.0, eyes[0][0][1], ez - 0.014))

    def face_weight(root, nrm):
        d = np.sqrt((root[:, 0] / 0.125) ** 2 + ((root[:, 2] - face_c[2]) / 0.085) ** 2)
        return (1 - ramp(0.55, 1.6, d)) * (1 - ramp(-0.45, 0.05, nrm[:, 1]))

    def eye_near(root):
        """1 at the rim of an eye, 0 two radii away."""
        w = np.zeros(len(root))
        for hit, _, a, up in eyes:
            d = root - hit
            r = np.sqrt((d @ a / ew) ** 2 + (d @ up / eh) ** 2)
            w = np.maximum(w, (1 - ramp(1.15, 2.3, r)) * (np.linalg.norm(d, axis=1) < 0.09))
        return w

    def lengths(root, nrm):
        L = np.full(len(root), s["fur"])
        L = L * (1 - 0.34 * face_weight(root, nrm))
        e = eye_near(root)
        L = L * (1 - e) + 0.013 * e
        L = L * (1 - 0.30 * ramp(0.0, 0.7, -nrm[:, 2]))     # short chin and belly: no drooping fringe
        return np.minimum(L, 0.021 + 0.62 * root[:, 2])      # tidy at the ground: no spreading sole

    def comb_of(root, nrm):
        away = unit((root - face_c) * np.array((1.0, 0.45, 1.0)))
        c = away * 0.55 + np.array((0, 0.12, -1.0))
        f = face_weight(root, nrm)[:, None]
        c = c * (1 - f) + (away * 0.40 + np.array((0, 0, -1.0))) * f
        for hit, _, a, up in eyes:                           # the coat parts around each eye
            d = root - hit
            r = np.sqrt((d @ a / ew) ** 2 + (d @ up / eh) ** 2)
            w = (0.35 * (1 - ramp(1.05, 1.8, r)) * (np.linalg.norm(d, axis=1) < 0.09))[:, None]
            c = c * (1 - w) + unit(d) * w
        legs = (1 - ramp(zc - s["rz"] * 0.95, zc - s["rz"] * 0.55, root[:, 2]))[:, None]
        c = c * (1 - legs) + np.array((0, -0.12, -1.0)) * legs
        c = c - nrm * (c * nrm).sum(1)[:, None]
        weak = np.linalg.norm(c, axis=1) < 0.25
        alt = away - nrm * (away * nrm).sum(1)[:, None]
        c[weak] += alt[weak]
        return unit(c)

    def cheek_tint(root, C):
        for (hit, _, _, _), side in zip(eyes, (-1, 1)):
            c = hit + np.array((side * (ew + 0.012), 0.004, -eh - 0.010))
            d = np.linalg.norm((root - c) * (1, 0.45, 1.45), axis=1)
            C += (PINK - C) * (0.62 * (1 - ramp(0.004, 0.030, d)))[:, None, None]
        return C

    def clear_of_eyes(P_, margin):
        ok = np.ones(len(P_), bool)
        for hit, look, ax, up in eyes:
            d = P_ - hit
            u, v, w = d @ ax, d @ up, d @ look
            front = ((u / (ew * margin)) ** 2 + (v / (eh * margin)) ** 2 < 1) & (w > -0.012) & (w < 0.10)
            side = 1.0 if hit[0] > 0 else -1.0
            lat = (((d[..., 1] / (ew * margin)) ** 2 + (d[..., 2] / (eh * margin)) ** 2 < 1)
                   & (d[..., 0] * side > 0.0) & (d[..., 0] * side < 0.09) & (d[..., 1] < -0.007))
            ok &= ~(front | lat).any(1)
        if s["mouth"]:
            hit_m = bvh.ray_cast(Vector((0, -1, ez - 0.031)), Vector((0, 1, 0)))[0]
            line = ez - 0.031 + 0.0055 * (P_[..., 0] / 0.0138) ** 2     # only what crosses the smile itself
            gap = ((np.abs(P_[..., 0]) < 0.0155) & (np.abs(P_[..., 2] - line) < 0.0035)
                   & (P_[..., 1] < hit_m.y - 0.0015))
            ok &= ~gap.any(1)
        return ok

    def roots(n):
        S, N = sample(body, n, rng)
        keep = ~((S[:, 2] < 0.012) & (N[:, 2] < -0.6))
        return S[keep], N[keep]

    pool, pn = roots(90000)
    li = poisson(pool, s["spacing"], rng)
    lroot, lnrm = pool[li], pn[li]
    Lg = lengths(lroot, lnrm) * rng.uniform(0.9, 1.15, len(lroot))
    G = guides(bvh, lroot, lnrm, comb_of(lroot, lnrm), Lg, rng)
    shape = (G - lroot[:, None, :]) / Lg[:, None, None]

    S, N = roots(360000)
    S2, N2 = roots(360000)
    rim = np.flatnonzero(eye_near(S2) > 0.3)
    S, N = np.concatenate((S, S2[rim])), np.concatenate((N, N2[rim]))
    ns = len(S)
    owner = nearest_index(lroot, S)
    ln = lengths(S, N) * np.clip(rng.normal(1.0, 0.11, ns), 0.7, 1.22)
    t = np.linspace(0, 1, K)[None, :, None]
    P = S[:, None, :] + shape[owner] * ln[:, None, None]
    P += rng.normal(0, 0.17, (ns, 1, 3)) * ln[:, None, None] * t
    f = face_weight(S, N)
    tight = s["tight"] * (1 - 0.55 * np.maximum(f, eye_near(S))) * rng.uniform(0.75, 1.15, ns)
    P += (G[owner, -1] - P[:, -1])[:, None, :] * (tight[:, None, None] * t ** 1.6)
    sub = S[rng.choice(ns, ns // 45, replace=False)]
    so = nearest_index(sub, S)
    tip = np.zeros((len(sub), 3))
    np.add.at(tip, so, P[:, -1])
    tip /= np.maximum(np.bincount(so, minlength=len(sub)), 1)[:, None]
    P += (tip[so] - P[:, -1])[:, None, :] * 0.25 * t ** 2
    P[:, :, 2] = np.maximum(P[:, :, 2], 0.0025)
    C = cheek_tint(S, np.tile(WHITE, (ns, K, 1)))
    R = taper(ns, rng, 0.00025)
    lift = 1.0 + 0.2 * (1 - ramp(0.06, 0.23, S[:, 2])) + 0.2 * eye_near(S)    # self light where fur would grey
    ok = clear_of_eyes(P, 0.90)
    P, C, R, lift = P[ok], C[ok], R[ok], lift[ok]

    eye_objs = []
    for hit, look, a, up in eyes:
        c = hit + look * 0.006
        M = np.stack((a, look, up), 1)

        def part(off, size, mat, sub_):
            ob = ico((0, 0, 0), (1, 1, 1), sub_, mat=mat)
            v = np.array([v_.co for v_ in ob.data.vertices]) * np.array(size)
            ob.data.vertices.foreach_set("co", (v @ M.T + off).astype(np.float32).ravel())
            ob.data.update()
            eye_objs.append(ob)

        part(c, (ew, ew * 0.80, eh), M_EYE, 5)
        for du, dv, r in ((0.30, 0.38, 0.29), (-0.32, -0.42, 0.13)):
            ny = math.sqrt(1 - du * du - dv * dv)
            part(c + a * du * ew + up * dv * eh + look * (ny * ew * 0.80 + 0.0003),
                 (r * ew, r * ew * 0.25, r * ew * 1.1), M_GLINT, 3)
    if s["mouth"]:                                  # tiny smile: a row of overlapping dark beads
        for u in np.linspace(-1, 1, 17):
            x, z = 0.0138 * u, ez - 0.031 + 0.0055 * u * u
            hit, n_, _, _ = bvh.ray_cast(Vector((x, -1, z)), Vector((0, 1, 0)))
            ob = ico(np.array(hit) + np.array(n_) * 0.0042, (0.0025,) * 3, 2, mat=M_MOUTH)
            eye_objs.append(ob)
    body.data.materials.clear()
    body.data.materials.append(M_SKIN)
    for o in eye_objs:                                   # no shadow socket around the eyes
        o.visible_shadow = o.visible_diffuse = False
    return dict(body=body, eyes=eye_objs, P=P, C=C, R=R, lift=lift, spec=s, lroot=lroot, G=G, Lg=Lg, shape=shape,
                lengths=lengths, eye_near=eye_near, tint=cheek_tint, clear=clear_of_eyes, roots=roots, zc=zc)


def hair_object(P, C, R, lift):
    crv = bpy.data.hair_curves.new("fur")
    n = len(P)
    crv.add_curves([K] * n)
    crv.attributes["position"].data.foreach_set("vector", P.astype(np.float32).ravel())
    a = crv.attributes.get("radius") or crv.attributes.new("radius", "FLOAT", "POINT")
    a.data.foreach_set("value", R.astype(np.float32).ravel())
    c = crv.attributes.new("col", "FLOAT_COLOR", "POINT")
    c.data.foreach_set("color", np.concatenate((C, np.tile(lift[:, None, None], (1, K, 1))), 2).astype(np.float32).ravel())
    crv.materials.append(M_HAIR)
    ob = bpy.data.objects.new("fur", crv)
    scene.collection.objects.link(ob)
    return ob


# =============================================================== phone preview
ATLAS = 8
TILE = 256


def lock_atlas():
    """8 tufts of fine separate hairs. R = coverage, G = brightness. No solid core, no single point."""
    rng = np.random.default_rng(5)
    w = h = TILE
    cover = np.zeros((h, w * ATLAS), np.float32)
    shade = np.ones((h, w * ATLAS), np.float32)
    v = np.linspace(0, 1, h)[:, None]
    x = np.arange(w)[None, :]
    for tile in range(ATLAS):
        cv = cover[:, tile * w:(tile + 1) * w]
        sh = shade[:, tile * w:(tile + 1) * w]
        lean = rng.uniform(-20, 20)
        for _ in range(150):
            x0 = rng.normal(w / 2, w * 0.19)
            x1 = w / 2 + (x0 - w / 2) * rng.uniform(0.55, 1.15) + lean + rng.normal(0, 12)
            end = rng.uniform(0.55, 1.0)
            c = x0 + (x1 - x0) * v ** 1.3 + rng.uniform(1, 5) * np.sin(v * rng.uniform(3, 8) + rng.uniform(0, 6))
            wid = 1.9 * np.clip(1 - v / end, 0, 1) ** 0.5
            a = np.clip(wid - np.abs(x - c) + 0.5, 0, 1) * (wid > 0.05)
            m = a > cv
            cv[m] = a[m]
            sh[a > 0.3] = rng.uniform(0.90, 1.06)
    edge = np.clip(np.minimum(x, w - 1 - x) / 14, 0, 1)
    cover *= np.tile(edge, (h, ATLAS)).astype(np.float32)
    cover *= (1 - 0.55 * ramp(0.45, 0.95, v)).astype(np.float32)     # feathered tips: no saw teeth
    im = bpy.data.images.new("locks", w * ATLAS, h, alpha=False, float_buffer=True)
    im.colorspace_settings.name = "Non-Color"
    im.pixels.foreach_set(np.dstack((cover, shade, cover * 0, np.ones_like(cover))).astype(np.float32).ravel())
    im.pack()
    return im


PHONE_AMBIENT = 0.66


def phone_material(name, card, image=None):
    """Unlit shader with a wrap light on smooth normals: cheap enough for a phone."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    L = nt.links.new

    def node(t, **kw):
        n = nt.nodes.new(t)
        for k, v in kw.items():
            setattr(n, k, v)
        return n

    def op(o, a, b=None, vector=False):
        n = node("ShaderNodeVectorMath" if vector else "ShaderNodeMath", operation=o)
        for i, v in enumerate((a, b)):
            if isinstance(v, bpy.types.NodeSocket):
                L(v, n.inputs[i])
            elif v is not None:
                n.inputs[i].default_value = v
        return n.outputs["Value"] if (not vector or o == "DOT_PRODUCT") else n.outputs["Vector"]

    col = node("ShaderNodeAttribute", attribute_name="col").outputs["Color"]
    nrm = node("ShaderNodeAttribute", attribute_name="nrm").outputs["Vector"]
    ao = node("ShaderNodeAttribute", attribute_name="ao").outputs[2]
    sun = node("ShaderNodeCombineXYZ", name="sun")
    wrap = op("ADD", op("MULTIPLY", op("DOT_PRODUCT", nrm, sun.outputs[0], True), 0.5), 0.5)
    z = node("ShaderNodeSeparateXYZ")
    L(nrm, z.inputs[0])
    up = op("ADD", op("MULTIPLY", z.outputs[2], 0.5), 0.5)
    light = op("ADD", op("MULTIPLY", wrap, 0.47), op("MULTIPLY", up, 0.24))
    light = op("MULTIPLY", op("ADD", light, PHONE_AMBIENT), ao)
    tint = node("ShaderNodeMix", data_type="RGBA")
    tint.inputs[6].default_value = (0.86, 0.88, 0.96, 1)
    tint.inputs[7].default_value = (1.00, 1.00, 1.00, 1)
    L(wrap, tint.inputs[0])
    base = op("MULTIPLY", col, tint.outputs[2], True)
    alpha = None
    if not card:                                   # short nap painted on the skin (one texture fetch)
        tc = node("ShaderNodeTexCoord")
        nz = node("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 1.0
        nz.inputs["Detail"].default_value = 1.0
        L(op("MULTIPLY", tc.outputs["Object"], (420.0, 420.0, 130.0), True), nz.inputs["Vector"])
        light = op("MULTIPLY", light, op("ADD", op("MULTIPLY", nz.outputs[0], 0.08), 0.96))
    if card:
        uv = node("ShaderNodeAttribute", attribute_name="uvc")
        tex = node("ShaderNodeTexImage", image=image, interpolation="Linear", extension="EXTEND")
        L(uv.outputs["Vector"], tex.inputs["Vector"])
        sep = node("ShaderNodeSeparateColor")
        L(tex.outputs["Color"], sep.inputs[0])
        alpha = op("MINIMUM", op("MAXIMUM", op("MULTIPLY", op("SUBTRACT", sep.outputs[0], 0.04), 1.15), 0.0), 1.0)
        light = op("MULTIPLY", light, sep.outputs[1])
    sc = node("ShaderNodeVectorMath", operation="SCALE")
    L(base, sc.inputs[0])
    L(light, sc.inputs["Scale"])
    em = node("ShaderNodeEmission")
    L(sc.outputs[0], em.inputs["Color"])
    shader = em.outputs[0]
    if alpha is not None:
        tr = node("ShaderNodeBsdfTransparent")
        ms = node("ShaderNodeMixShader")
        L(alpha, ms.inputs[0])
        L(tr.outputs[0], ms.inputs[1])
        L(shader, ms.inputs[2])
        shader = ms.outputs[0]
    out = node("ShaderNodeOutputMaterial")
    L(shader, out.inputs[0])
    return m


MOBILE = {}


def attr(me, name, kind, values):
    a = me.attributes.new(name, kind, "POINT")
    a.data.foreach_set({"FLOAT": "value", "FLOAT_VECTOR": "vector", "FLOAT_COLOR": "color"}[kind],
                       np.ascontiguousarray(values, np.float32).ravel())


def phone_mesh(name, verts, faces, mat, col, nrm, ao, uv=None):
    ob = mesh_object(name, verts, faces, mat)
    me = ob.data
    attr(me, "col", "FLOAT_COLOR", np.c_[col, np.ones(len(col))])
    attr(me, "nrm", "FLOAT_VECTOR", nrm)
    attr(me, "ao", "FLOAT", ao)
    if uv is not None:
        attr(me, "uvc", "FLOAT_VECTOR", uv)
    return ob


def cards(model, rng, spacing, length_k, half_width, roll, lift, name, rim=False):
    """Small flat tufts, evenly rooted on the whole body, bent along the concept groom."""
    S, N = model["roots"](400000 if rim else 160000)
    if rim:
        keep = model["eye_near"](S) > 0.3
        S, N = S[keep], N[keep]
    i = poisson(S, spacing, rng)
    S, N = S[i], N[i]
    m = len(S)
    owner = nearest_index(model["lroot"], S)
    seg = [0, 2, 4, 7]
    k = len(seg)
    ln = model["lengths"](S, N) * length_k * rng.uniform(0.85, 1.15, m)
    ln *= 0.45 + 0.55 * ramp(0.01, 0.07, S[:, 2])      # short at the soles: no comb teeth on the ground
    base = S[:, None, :] + model["shape"][owner][:, seg] * ln[:, None, None]
    tan = unit(base[:, -1] - base[:, 0])
    side = unit(np.cross(tan, N))
    out = unit(np.cross(side, tan))
    ang = rng.normal(0, roll, (m, 1))
    side = side * np.cos(ang) + out * np.sin(ang)
    t = np.linspace(0, 1, k)[None, :]
    base += N[:, None, :] * (rng.uniform(0, lift, (m, 1)) * t)[:, :, None]
    wd = np.clip(ln * half_width, 0.0026 if rim else 0.0032, 0.0105)[:, None] * np.ones((1, k))
    verts = np.stack((base - side[:, None, :] * wd[:, :, None], base + side[:, None, :] * wd[:, :, None]), 2)
    verts[..., 2] = np.maximum(verts[..., 2], 0.001)
    ok = model["clear"](verts.reshape(m, -1, 3), 1.02)
    verts, S, N = verts[ok], S[ok], N[ok]
    m = len(verts)
    pts = verts.reshape(-1, 3)
    cen = np.array((0.0, 0.0, model["zc"]))
    normals = unit(np.repeat(N, k * 2, axis=0) * 0.75 + unit(pts - cen) * 0.25)
    col = model["tint"](S, np.tile(WHITE, (m, K, 1)))[:, 0]
    col = np.repeat(col, k * 2, axis=0)
    ao = np.tile(np.repeat(0.82 + 0.26 * np.linspace(0, 1, k), 2), m) * np.repeat(rng.uniform(0.93, 1.06, m), k * 2)
    tile = rng.integers(0, ATLAS, m)
    uv = np.zeros((m, k, 2, 3))
    uv[..., 0, 0] = (tile / ATLAS + 0.002)[:, None]
    uv[..., 1, 0] = ((tile + 1) / ATLAS - 0.002)[:, None]
    uv[..., 1] = np.linspace(0, 1, k)[None, :, None]
    faces = [[a, a + 1, a + 3, a + 2] for c in range(m) for a in range(c * k * 2, c * k * 2 + (k - 1) * 2, 2)]
    ob = phone_mesh(name, pts, faces, MOBILE["card"], col, normals, ao, uv.reshape(-1, 3))
    return ob, 2 * len(faces), m


def phone(model):
    if not MOBILE:
        img = lock_atlas()
        MOBILE["skin"] = phone_material("m_skin", False)
        MOBILE["card"] = phone_material("m_card", True, img)
    rng = np.random.default_rng(9)
    body = model["body"]
    dup = body.copy()
    dup.data = body.data.copy()
    scene.collection.objects.link(dup)
    m = dup.modifiers.new("d", "DECIMATE")
    body.data.calc_loop_triangles()
    m.ratio = 6000 / len(body.data.loop_triangles)
    bpy.context.view_layer.objects.active = dup
    bpy.ops.object.modifier_apply(modifier="d")
    Q, N, T = tris_of(dup)
    bpy.data.objects.remove(dup)
    col = model["tint"](Q, np.tile(WHITE, (len(Q), K, 1)))[:, 0]
    skin = phone_mesh("skin", Q, T.tolist(), MOBILE["skin"], col, N, np.full(len(Q), 0.95))
    objs, ntri, ncards = [skin], len(T), 0
    for args_ in ((0.0078, 0.80, 0.22, 0.20, 0.002, "under"), (0.0072, 0.92, 0.19, 0.35, 0.003, "coat"), (0.0052, 0.95, 0.22, 0.30, 0.002, "rim", True)):
        ob, n, c = cards(model, rng, *args_)
        objs.append(ob)
        ntri += n
        ncards += c
    print("PHONE_TRIS", idx_now[0], ntri, "cards", ncards, flush=True)
    return objs


def set_sun(vec):
    for mat in MOBILE.values():
        n = mat.node_tree.nodes["sun"]
        for i in range(3):
            n.inputs[i].default_value = vec[i]


# =============================================================== stage
def setup_stage():
    world = bpy.data.worlds.new("w")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs[1].default_value, mr.inputs[2].default_value = -0.35, 0.45
    nt.links.new(sep.outputs[2], mr.inputs[0])
    cr = nt.nodes.new("ShaderNodeValToRGB")
    el = cr.color_ramp.elements
    el[0].position, el[0].color = 0.0, (*lin("8A9FB4"), 1)
    el[1].position, el[1].color = 1.0, (*lin("45719F"), 1)
    cr.color_ramp.elements.new(0.5).color = (*lin("9FBEDA"), 1)
    nt.links.new(mr.outputs[0], cr.inputs[0])
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.85
    nt.links.new(cr.outputs[0], bg.inputs["Color"])
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs[0], out.inputs[0])

    gm = principled("ground", lin("6E8F5C"), 1.0)
    gt = gm.node_tree
    b = gt.nodes["Principled BSDF"]
    b.inputs["Specular IOR Level"].default_value = 0.0
    geo = gt.nodes.new("ShaderNodeNewGeometry")
    ln_ = gt.nodes.new("ShaderNodeVectorMath")
    ln_.operation = "LENGTH"
    gt.links.new(geo.outputs["Position"], ln_.inputs[0])
    far = gt.nodes.new("ShaderNodeMapRange")
    far.inputs[1].default_value, far.inputs[2].default_value = 1.2, 14.0
    gt.links.new(ln_.outputs["Value"], far.inputs[0])
    haze = gt.nodes.new("ShaderNodeEmission")
    haze.inputs["Color"].default_value = (*lin("9FBEDA"), 1)
    haze.inputs["Strength"].default_value = 0.85
    ms = gt.nodes.new("ShaderNodeMixShader")
    gt.links.new(far.outputs[0], ms.inputs[0])
    gt.links.new(b.outputs[0], ms.inputs[1])
    gt.links.new(haze.outputs[0], ms.inputs[2])
    gt.links.new(ms.outputs[0], gt.nodes["Material Output"].inputs[0])
    mesh_object("ground", [(-200, -200, 0), (200, -200, 0), (200, 200, 0), (-200, 200, 0)], [[0, 1, 2, 3]],
                gm, smooth=False)
    suns = []
    for name, energy, color, angle in (("key", 1.45, (1.0, 0.97, 0.93), 26), ("fill", 0.55, (0.93, 0.95, 1.0), 60),
                                       ("rim", 1.2, (0.93, 0.95, 1.0), 10)):
        d = bpy.data.lights.new(name, "SUN")
        d.energy, d.color, d.angle = energy, color, math.radians(angle)
        d.use_shadow = name != "fill"
        o = bpy.data.objects.new(name, d)
        scene.collection.objects.link(o)
        suns.append(o)
    cam_data = bpy.data.cameras.new("cam")
    cam_data.lens, cam_data.sensor_width, cam_data.sensor_fit = 135, 36, "HORIZONTAL"
    cam = bpy.data.objects.new("cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    return cam, suns


def direction(az, el):
    a, e = math.radians(az), math.radians(el)
    return Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))


def aim(cam, suns, az, width, target, el=8):
    d = direction(az, el)
    cam.location = Vector(target) + d * (width / 36 * 135)
    cam.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    for o, (da, e) in zip(suns, ((-40, 40), (55, 15), (150, 40))):
        o.rotation_euler = direction(az + da, e).to_track_quat("Z", "Y").to_euler()
    if MOBILE:
        set_sun(direction(az - 40, 40))


def setup_render(samples, denoise):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "CUDA"      # OptiX fails to initialise in the Modal container
    prefs.get_devices()
    for d in prefs.devices:
        d.use = d.type == "CUDA"
    assert any(d.use for d in prefs.devices), "no GPU"
    print("DEVICES", [(d.name, d.type, d.use) for d in prefs.devices], flush=True)
    c = scene.cycles
    c.device = "GPU"
    c.samples = samples
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.02
    c.use_denoising = denoise
    c.denoiser = "OPENIMAGEDENOISE"
    c.denoising_use_gpu = True
    c.max_bounces = 24
    c.diffuse_bounces = 8
    c.glossy_bounces = 16
    c.transmission_bounces = 24
    c.transparent_max_bounces = 128
    scene.cycles_curves.shape = "RIBBONS"
    scene.cycles_curves.subdivisions = 2
    scene.render.use_persistent_data = True
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = -0.42
    scene.render.resolution_x = scene.render.resolution_y = 1100
    scene.render.resolution_percentage = args.pct
    scene.render.image_settings.file_format = "PNG"


def render(path):
    t = time.time()
    tmp = path[:-4] + ".tmp.png"
    scene.render.filepath = tmp
    bpy.ops.render.render(write_still=True)
    os.replace(tmp, path)
    print("RENDERED", path, round(time.time() - t, 1), "s", flush=True)


def clear(objs):
    for o in objs:
        data = o.data
        bpy.data.objects.remove(o)
        if isinstance(data, bpy.types.Mesh):
            bpy.data.meshes.remove(data)
        else:
            bpy.data.hair_curves.remove(data)


AZ = {"face": 0, "trois-quarts": 34, "profil": 90, "dos": 180}
idx_now = [0]


def main():
    cam, suns = setup_stage()
    phone_mode = args.mode == "phone"
    setup_render(32 if phone_mode else args.samples, not phone_mode)
    for idx in [int(x) for x in args.only.split(",")]:
        idx_now[0] = idx
        s = VARIANTS[idx - 1]
        t0 = time.time()
        model = build(idx, s)
        print("BUILT", idx, s["name"], "strands", len(model["P"]), "locks", len(model["lroot"]),
              round(time.time() - t0, 1), "s", flush=True)
        if phone_mode:
            objs = phone(model)
            model["body"].hide_render = True
        else:
            objs = [hair_object(model["P"], model["C"], model["R"], model["lift"])]
        # same framing for all, so widths and heights compare honestly
        for view in args.views.split(","):
            path = os.path.join(args.out, f"{'m' if phone_mode else 'c'}{idx:02d}_{view}.png")
            if os.path.exists(path):
                continue
            aim(cam, suns, AZ[view], 0.62, (0, 0.0, 0.205))
            render(path)
        clear(objs + [model["body"]] + model["eyes"])
    with open(os.path.join(args.out, "variants.tsv"), "w") as fh:
        for i, v in enumerate(VARIANTS, 1):
            fh.write(f"{i}\t{v['name']}\t{v['note']}\n")
    print("DONE", flush=True)


main()
