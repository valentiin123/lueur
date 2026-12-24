"""Pompli v4: a standing, wide, one-piece little fellow on two paws, with long groomed locks.

    blender -b --factory-startup --python-exit-code 1 -P pompli_v4.py -- \
        --out DIR [--mode concept|phone] [--only 1,2] [--views face,profil,trois-quarts,dos]
        [--pct 100] [--samples 80]

concept : hair curves (Cycles).
phone   : what the iPhone could draw: low-poly body + alpha cards, one set per lock, lying
          along the same groom. Simulated in Blender, nothing measured on a device.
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
ap.add_argument("--only", default="1,2,3,4,5,6")
ap.add_argument("--views", default="face,profil,trois-quarts,dos")
ap.add_argument("--pct", type=int, default=100)
ap.add_argument("--samples", type=int, default=80)
args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
os.makedirs(args.out, exist_ok=True)

K = 10  # points per strand


def lin(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return np.array([x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c])


WHITE = np.array((0.93, 0.925, 0.915))
PINK = lin("F291AE")
PAW = lin("DCC3D0")


def ramp(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


# =============================================================== variants
def V(name, note, **kw):
    d = dict(
        name=name, note=note,
        rx=0.170, ry=0.152, rz=0.162, pear=0.10,        # one-piece body
        leg=0.134, legx=0.080, legr=0.046, foot=(0.054, 0.070, 0.034),
        eye=(0.052, 0.62, 0.0182, 0.0236),             # x, height in body (0..1), half w, half h
        face=(0.098, 0.074),                           # half size of the short-fur face window
        flow="down", fur=0.102, top=0.85, skirt=1.0, hem=0.106,
        spacing=0.022, tight=0.89, lift=0.34, gravity=0.16, vol=0.016, flick=0.12, wave=0.09, sweep=1.0, tier=0.078, quiff=0.0,
    )
    d.update(kw)
    return d


VARIANTS = [
    V("Petit bonhomme", "la référence : large, debout, mèches qui tombent"),
    V("Costaud", "plus large et plus bas, pattes écartées",
      rx=0.206, ry=0.162, rz=0.146, pear=0.14, leg=0.128, legx=0.102, legr=0.050, foot=(0.062, 0.074, 0.034),
      eye=(0.058, 0.63, 0.0175, 0.0225), face=(0.108, 0.070), fur=0.108, spacing=0.024, flick=0.06),
    V("Grand gaillard", "plus haut, pattes mieux dégagées, poil vers l'arrière",
      rx=0.180, ry=0.150, rz=0.186, pear=0.08, leg=0.150, legx=0.068, legr=0.040, foot=(0.050, 0.070, 0.032),
      eye=(0.049, 0.66, 0.0165, 0.0215), face=(0.090, 0.072), flow="back", fur=0.094, hem=0.128,
      gravity=0.12, lift=0.30),
    V("Grand manteau", "poil très long et lisse, les deux pattes dépassent",
      rx=0.172, ry=0.154, rz=0.166, leg=0.140, legx=0.086, foot=(0.058, 0.082, 0.035),
      fur=0.132, top=0.70, hem=0.120, tight=0.90, spacing=0.024, lift=0.30, gravity=0.24, vol=0.014, sweep=0.8,
      flick=0.22, wave=0.10, face=(0.096, 0.078)),
    V("Grosses mèches", "mèches épaisses bien séparées, pointes retroussées",
      rx=0.176, ry=0.156, rz=0.160, leg=0.122, legx=0.082, legr=0.047, foot=(0.056, 0.070, 0.035),
      quiff=0.090, fur=0.112, spacing=0.034, tight=0.85, lift=0.36, vol=0.020, flick=0.05, wave=0.03, hem=0.098,
      eye=(0.053, 0.62, 0.0180, 0.0232)),
    V("Corolle", "coiffé en collerette autour du visage, très volumineux",
      rx=0.172, ry=0.154, rz=0.160, pear=0.12, leg=0.125, legx=0.082, legr=0.047,
      flow="radial", sweep=0.0, fur=0.120, top=1.0, spacing=0.027, lift=0.36, gravity=0.16, vol=0.017, flick=0.04,
      wave=0.05, hem=0.108, eye=(0.053, 0.60, 0.0175, 0.0225), face=(0.104, 0.080)),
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
    zc = s["leg"] + s["rz"] * 0.80

    def shape(c):
        x, y, z = c
        k = 1 + s["pear"] * (-z) - 0.04 * z
        if z < 0:
            z *= 0.90
        return np.array((x * k, y * k, z))

    obs = [ico((0, 0, zc), (s["rx"], s["ry"], s["rz"]), 6, shape)]
    fx, fy, fz = s["foot"]
    fz_face = zc - s["rz"] + 2 * s["rz"] * s["eye"][1] - 0.022
    obs.append(ico((0, -s["ry"] * 0.68, fz_face), (s["face"][0] * 0.95, s["ry"] * 0.37, s["face"][1] * 1.02), 5))
    for side in (-1, 1):
        x = side * s["legx"]
        for i in range(6):                                   # short thick leg
            u = i / 5
            r = s["legr"] * (1.0 + 0.30 * u * u)
            obs.append(ico((x * (1 - 0.10 * u), -0.004, fz + u * (s["leg"] + 0.015 - fz)), (r, r, r), 4))
        obs.append(ico((x * 1.04, -0.030, fz * 0.90), (fx, fy, fz), 5))
        for dx, sc in ((-0.56, 0.90), (0.0, 1.0), (0.56, 0.90)):  # three toes, fused
            obs.append(ico((x * 1.04 + dx * fx, -0.030 - fy * 0.80, fz * 0.62),
                           (fx * 0.31 * sc, fx * 0.36 * sc, fz * 0.60 * sc), 4))
    for o in scene.objects:
        o.select_set(o in obs)
    bpy.context.view_layer.objects.active = obs[0]
    bpy.ops.object.join()
    ob = obs[0]
    for kind, kw in (("REMESH", dict(mode="VOXEL", voxel_size=0.0038)), ("SMOOTH", dict(factor=0.6, iterations=9))):
        m = ob.modifiers.new(kind, kind)
        for key, val in kw.items():
            setattr(m, key, val)
        bpy.ops.object.modifier_apply(modifier=m.name)
    # flat soles on the ground
    co = np.array([v.co for v in ob.data.vertices])
    co[:, 2] = np.maximum(co[:, 2], 0.003)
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
    mix.inputs[0].default_value = 0.26
    L(h.outputs[0], mix.inputs[1])
    L(d.outputs[0], mix.inputs[2])
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    L(mix.outputs[0], o.inputs[0])
    return m


M_HAIR = hair_material()
M_SKIN = principled("skin", (0.82, 0.79, 0.78), 0.9)
M_EYE = principled("eye", lin("120F1E"), 0.06, coat=0.6)
M_EYE.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0.25
M_GLINT = emission("glint", (1, 1, 1), 1.5)


# =============================================================== groom
def guides(bvh, root, nrm, comb, length, lift, gravity, vol, flick, wave, rng):
    """One curve per lock: leaves the skin, follows the comb and gravity, never enters the body."""
    n = len(root)
    G = np.empty((n, K, 3))
    for i in range(n):
        nn = Vector(nrm[i])
        c = Vector(comb[i])
        d = (nn * lift[i] + c * (1 - lift[i])).normalized()
        p = Vector(root[i])
        G[i, 0] = p
        seg = length[i] / (K - 1)
        v = vol * rng.uniform(0.6, 1.4)
        for k in range(1, K):
            t = k / (K - 1)
            d = (d + c * 0.14 + Vector((0, 0, -gravity * (0.4 + t)))).normalized()
            q = p + d * seg
            loc, sn, _, _ = bvh.find_nearest(q)
            want = 0.003 + v * math.sin(min(t * 1.25, 1.0) * math.pi / 2)
            h = (q - loc).dot(sn)
            if h < want:
                q = q + sn * (want - h)
            d = (q - p).normalized()
            p = p + d * seg
            p.z = max(p.z, 0.004)
            G[i, k] = p
    t = np.linspace(0, 1, K)[None, :, None]
    G += nrm[:, None, :] * (flick * length)[:, None, None] * t ** 3
    G -= nrm[:, None, :] * (0.10 * length)[:, None, None] * ramp(0.55, 1.0, t) ** 2
    side = unit(np.cross(comb, nrm))
    phase = rng.random(n)[:, None] * 2 * math.pi
    G += side[:, None, :] * ((wave * length)[:, None] * np.sin(phase + t[..., 0] * 5.5) * t[..., 0])[:, :, None]
    return G


def along(G, owner, frac):
    """Resample guide `owner` from its root up to `frac` of its length."""
    u = np.linspace(0, 1, K)[None, :] * frac[:, None] * (K - 1)
    i = np.clip(u.astype(int), 0, K - 2)
    w = (u - i)[:, :, None]
    o = owner[:, None]
    return G[o, i] * (1 - w) + G[o, i + 1] * w


def taper(n, rng, r0):
    t = np.linspace(0, 1, K)[None, :]
    return (r0 * (0.75 + 0.5 * rng.random(n)))[:, None] * (1 - 0.92 * t ** 1.5)


def build(idx, s):
    rng = np.random.default_rng(400 + idx)
    body, zc = body_mesh(s)
    bvh = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())

    # ---------------- eyes
    ex, ev, ew, eh = s["eye"]
    ez = zc - s["rz"] + 2 * s["rz"] * ev
    eyes = []
    for side in (-1, 1):
        hit, n, _, _ = bvh.ray_cast(Vector((side * ex, -1, ez)), Vector((0, 1, 0)))
        look = (Vector(n) * 0.55 + Vector((0, -1, 0)) * 0.45).normalized()
        a = Vector((0, 0, 1)).cross(look).normalized()
        if a.x < 0:
            a.negate()
        up = look.cross(a).normalized()
        if up.z < 0:
            up.negate()
        eyes.append((np.array(hit), np.array(look), np.array(a), np.array(up)))
    face_c = np.array((0.0, eyes[0][0][1], ez - 0.012))

    def cheek_tint(root, C):
        for (hit, _, _, _), side in zip(eyes, (-1, 1)):
            c = hit + np.array((side * (ew + 0.011), 0.004, -eh - 0.007))
            d = np.linalg.norm((root - c) * (1, 0.45, 1.4), axis=1)
            C += (PINK - C) * (0.85 * (1 - ramp(0.004, 0.038, d)))[:, None, None]
        paw = (1 - ramp(0.030, 0.075, root[:, 2]))
        C += (PAW - C) * (0.75 * paw)[:, None, None]
        return C

    def comb_of(root, nrm):
        rel = root - face_c
        away = unit(rel * np.array((1.0, 0.45, 1.0)))
        if s["flow"] == "back":
            c = np.array((0, 1.0, -0.55)) + away * 0.55
        elif s["flow"] == "radial":
            c = away * 1.0 + np.array((0, 0.35, -0.55))
        else:
            c = away * 0.50 + np.array((0, 0.22, -1.0))
        topw = ramp(face_c[2] + 0.045, zc + 0.85 * s["rz"], root[:, 2])[:, None]
        sweep = np.array((1.0, 0.15, -0.35)) * s["sweep"]
        c = c * (1 - topw) + sweep * topw
        if s["flow"] == "radial":
            hang = (ramp(0.0, 0.08, root[:, 1]) * (1 - ramp(zc - 0.02, zc + 0.08, root[:, 2])))[:, None]
            c = c * (1 - hang) + np.array((0, 0.05, -1.0)) * hang
        c = c - nrm * (c * nrm).sum(1)[:, None]
        # at a comb pole the tangent vanishes: fall back to "away from the face"
        weak = np.linalg.norm(c, axis=1) < 0.25
        alt = away - nrm * (away * nrm).sum(1)[:, None]
        c[weak] += alt[weak]
        return unit(c)

    def face_weight(root, nrm):
        """1 in the middle of the face window, 0 outside."""
        fx, fz = s["face"]
        d = np.sqrt((root[:, 0] / fx) ** 2 + ((root[:, 2] - face_c[2]) / fz) ** 2)
        return (1 - ramp(0.68, 1.55, d)) * (1 - ramp(-0.35, 0.05, nrm[:, 1]))

    def lengths(root, nrm):
        L = np.full(len(root), s["fur"])
        top = ramp(zc + 0.35 * s["rz"], zc + 0.95 * s["rz"], root[:, 2])
        L *= 1 + (s["top"] - 1) * top
        low = 1 - ramp(zc - 0.75 * s["rz"], zc - 0.15 * s["rz"], root[:, 2])
        L *= 1 + (s["skirt"] - 1) * low
        f = face_weight(root, nrm)
        L = L * (1 - f) + 0.014 * f
        for hit, _, a, up in eyes:
            d = root - hit
            r = np.sqrt((d @ a / ew) ** 2 + (d @ up / eh) ** 2)
            near = (1 - ramp(1.2, 2.6, r)) * (np.linalg.norm(d, axis=1) < 0.09)
            L = L * (1 - near) + 0.009 * near
        return L

    hem = s["hem"]
    legtop = s["leg"] + 0.012

    # ---------------- locks on the body
    S, N = sample(body, 150000, rng)
    on_body = S[:, 2] > legtop
    S, N = S[on_body], N[on_body]
    pool, pn = sample(body, 60000, rng)
    pool, pn = pool[pool[:, 2] > legtop], pn[pool[:, 2] > legtop]
    li = poisson(pool, s["spacing"], rng)
    lroot, lnrm = pool[li], pn[li]
    nl = len(lroot)
    comb = comb_of(lroot, lnrm)
    f = face_weight(lroot, lnrm)
    az_ = np.arctan2(lroot[:, 0], -lroot[:, 1])
    band = ((lroot[:, 2] + 0.013 * np.abs(np.sin(az_ * 5.0))) / s["tier"]) % 1.0
    cut = 0.52 + 0.88 * band
    cut = np.where(f > 0.3, 1.0, cut)
    L = lengths(lroot, lnrm) * cut * rng.uniform(0.93, 1.07, nl)
    lift = s["lift"] * (1 - 0.6 * f) * np.where(band > 0.62, 1.55, 0.85)
    G = guides(bvh, lroot, lnrm, comb, L, lift, s["gravity"], s["vol"], 0.0, 0.0, rng)
    # trim what would hide the two legs
    front_hem = hem + 0.0 * L
    below = G[:, :, 2] < front_hem[:, None]
    first = np.where(below.any(1), below.argmax(1), K)
    keep_frac = np.clip((first - 0.5) / (K - 1), 0.18, 1.0)
    L = L * keep_frac
    G = guides(bvh, lroot, lnrm, comb, L, lift, s["gravity"], s["vol"] * 1.0,
               s["flick"] * (1 - f), s["wave"] * (1 - f), rng)

    # a single side-swept quiff, the one focal point of the cut
    if s["quiff"]:
        nq = 34
        base = np.array([(-0.070 + 0.095 * rng.random(), -s["ry"] * rng.uniform(0.12, 0.62), 0) for _ in range(nq)])
        qr, qn = [], []
        for b_ in base:
            hit, n_, _, _ = bvh.ray_cast(Vector((b_[0], b_[1], 1.0)), Vector((0, 0, -1)))
            qr.append(np.array(hit)); qn.append(np.array(n_))
        qr, qn = np.array(qr), np.array(qn)
        u_ = np.linspace(0, 1, K)[None, :, None]
        ln_ = s["quiff"] * rng.uniform(0.45, 1.15, nq)
        p0 = qr[:, None, :]
        p1 = qr + np.array((-0.015, -0.36, 0.72)) * ln_[:, None]
        p2 = qr + (np.array((0.85, -0.36, 0.30)) + rng.normal(0, 0.16, (nq, 3))) * ln_[:, None]
        QG = (p0 * (1 - u_) ** 2 + p1[:, None, :] * 2 * u_ * (1 - u_) + p2[:, None, :] * u_ ** 2)
        G = np.concatenate((G, QG)); lroot = np.concatenate((lroot, qr)); lnrm = np.concatenate((lnrm, qn))
        f = np.concatenate((f, np.zeros(nq))); L = np.concatenate((L, ln_)); nl += nq
        extra = qr
    owner = nearest_index(lroot[:nl - (34 if s["quiff"] else 0)], S)
    if s["quiff"]:
        take = rng.random(len(S)) < 0.09
        d_, _ = np.array([np.min(np.linalg.norm(extra - q, axis=1)) for q in S]), None
        inq = d_ < 0.015
        owner[inq] = nl - 34 + nearest_index(extra, S[inq])
    # locks stop around the face; a smooth velvet takes over (no lumpy micro-tufts)
    soft = rng.random(len(S)) > face_weight(S, N) * 1.15
    S, N, owner = S[soft], N[soft], owner[soft]
    ns = len(S)
    frac = np.clip(rng.normal(0.93, 0.10, ns), 0.55, 1.08).clip(0.55, 1.0)
    P = along(G, owner, frac)
    t = np.linspace(0, 1, K)[None, :, None]
    off = S - lroot[owner]
    tight = np.clip(s["tight"] * rng.uniform(0.82, 1.12, nl), 0, 0.96)[owner]
    # a face stays velvety: less clumping there
    tight = tight * (1 - 0.6 * f[owner])
    if s["quiff"]:
        tight = np.where(owner >= nl - 34, tight * 0.82, tight)
    spread = 1 - tight[:, None, None] * ramp(0.0, 0.85, t)
    P += off[:, None, :] * spread
    P += rng.normal(0, 0.0011, (ns, 1, 3)) * t * (1 + 0 * t)
    # second, finer level of clumping inside each lock
    sub = S[rng.choice(ns, ns // 55, replace=False)]
    so = nearest_index(sub, S)
    tip = np.zeros((len(sub), 3))
    np.add.at(tip, so, P[:, -1])
    tip /= np.maximum(np.bincount(so, minlength=len(sub)), 1)[:, None]
    P += (tip[so] - P[:, -1])[:, None, :] * 0.55 * t ** 2
    fly = rng.random(ns) < 0.018
    P[fly] += rng.normal(0, 0.006, (fly.sum(), 1, 3)) * t ** 2
    P[:, :, 2] = np.maximum(P[:, :, 2], 0.0025)
    r0 = 0.00024

    strandsP, strandsC, strandsR = [P], [], [taper(ns, rng, r0)]
    strandsC.append(cheek_tint(S, np.tile(WHITE, (ns, K, 1))))

    # ---------------- short coat: under the locks, on the legs and paws
    def short(n, mask_fn, length, lift_, spacing, clumping, r):
        R_, Nn = sample(body, n, rng)
        m = mask_fn(R_)
        R_, Nn = R_[m], Nn[m]
        m = len(R_)
        c = comb_of(R_, Nn)
        leg = R_[:, 2] <= legtop
        c[leg] = unit(np.array((0, -0.45, -1.0)) - Nn[leg] * (Nn[leg] @ np.array((0, -0.45, -1.0)))[:, None])
        fw = face_weight(R_, Nn)[:, None]
        dn = np.array((0, -0.2, -1.0))
        c = unit(c * (1 - fw) + unit(dn - Nn * (Nn @ dn)[:, None]) * fw)
        ln = length * rng.uniform(0.7, 1.25, m)
        for hit, _, a, up in eyes:
            d = R_ - hit
            rr = np.sqrt((d @ a / ew) ** 2 + (d @ up / eh) ** 2)
            ln *= np.where(np.linalg.norm(d, axis=1) < 0.08, 0.35 + 0.65 * ramp(1.1, 2.0, rr), 1.0)
        d0 = unit(Nn * lift_ + c * (1 - lift_) + rng.normal(0, 0.18, (m, 3)))
        t_ = np.linspace(0, 1, K)[None, :]
        P_ = R_[:, None, :] + d0[:, None, :] * (ln[:, None] * t_)[:, :, None]
        P_ += c[:, None, :] * (ln[:, None] * 0.35 * t_ ** 2)[:, :, None]
        seeds = R_[rng.choice(m, max(m // spacing, 1), replace=False)]
        own = nearest_index(seeds, R_)
        # pull tips of neighbours together
        tip = np.zeros((len(seeds), 3))
        np.add.at(tip, own, P_[:, -1])
        cnt = np.bincount(own, minlength=len(seeds))[:, None]
        tip = tip / np.maximum(cnt, 1)
        cl = clumping * (1 - face_weight(R_, Nn))
        P_ += (tip[own] - P_[:, -1])[:, None, :] * cl[:, None, None] * (t_ ** 1.5)[:, :, None]
        P_[:, :, 2] = np.maximum(P_[:, :, 2], 0.0015)
        strandsP.append(P_)
        strandsC.append(cheek_tint(R_, np.tile(WHITE, (m, K, 1))))
        strandsR.append(taper(m, rng, r))

    def ring(r):
        fx, fz = s["face"]
        d = np.sqrt((r[:, 0] / fx) ** 2 + ((r[:, 2] - face_c[2]) / fz) ** 2)
        return (d > 0.95) & (d < 1.75) & (r[:, 2] > legtop)

    short(70000, ring, 0.048, 0.40, 55, 0.55, 0.00019)
    short(90000, lambda r: r[:, 2] > legtop, 0.018, 0.30, 14, 0.50, 0.00019)
    short(70000, lambda r: r[:, 2] <= legtop + 0.012, 0.015, 0.25, 110, 0.60, 0.00019)
    short(16000, lambda r: (r[:, 2] > 0.052) & (r[:, 2] <= legtop + 0.025), 0.052, 0.30, 150, 0.86, 0.00021)

    P = np.concatenate(strandsP)
    C = np.concatenate(strandsC)
    R = np.concatenate(strandsR)

    def clear_of_eyes(P_, margin):
        ok = np.ones(len(P_), bool)
        for hit, look, ax, up in eyes:
            d = P_ - hit
            u, v, w = d @ ax, d @ up, d @ look
            front = ((u / (ew * margin)) ** 2 + (v / (eh * margin)) ** 2 < 1) & (w > -0.012) & (w < 0.09)
            side = 1.0 if hit[0] > 0 else -1.0
            lat = (((d[..., 1] / (ew * margin * 1.15)) ** 2 + (d[..., 2] / (eh * margin)) ** 2 < 1)
                   & (d[..., 0] * side > -0.004) & (d[..., 0] * side < 0.09))
            ok &= ~(front | lat).any(1)
        return ok

    ok = clear_of_eyes(P, 1.12)
    P, C, R = P[ok], C[ok], R[ok]

    # ---------------- eye meshes: small black ovals with two glints
    eye_objs = []
    for hit, look, a, up in eyes:
        c = hit - look * (ew * 0.14)
        M = np.stack((a, look, up), 1)
        ob = ico((0, 0, 0), (1, 1, 1), 5, mat=M_EYE)
        v = np.array([v_.co for v_ in ob.data.vertices]) * np.array((ew, ew * 0.78, eh))
        ob.data.vertices.foreach_set("co", (v @ M.T + c).astype(np.float32).ravel())
        ob.data.update()
        eye_objs.append(ob)
        for du, dv, r in ((0.30, 0.38, 0.27), (-0.32, -0.40, 0.11)):
            ny = math.sqrt(1 - du * du - dv * dv)
            p = c + a * du * ew + up * dv * eh + look * (ny * ew * 0.78 + 0.0003)
            g = ico((0, 0, 0), (1, 1, 1), 3, mat=M_GLINT)
            gv = np.array([v_.co for v_ in g.data.vertices]) * np.array((r * ew, r * ew * 0.25, r * ew * 1.1))
            g.data.vertices.foreach_set("co", (gv @ M.T + p).astype(np.float32).ravel())
            g.data.update()
            eye_objs.append(g)
    body.data.materials.append(M_SKIN)
    return dict(body=body, eyes=eye_objs, P=P, C=C, R=R, spec=s, legtop=legtop, rng=rng,
                lroot=lroot, lnrm=lnrm, G=G, L=L, face=f, fw=face_weight, tint=cheek_tint, clear=clear_of_eyes,
                comb=comb_of, zc=zc)


def hair_object(P, C, R):
    crv = bpy.data.hair_curves.new("fur")
    n = len(P)
    crv.add_curves([K] * n)
    crv.attributes["position"].data.foreach_set("vector", P.astype(np.float32).ravel())
    a = crv.attributes.get("radius") or crv.attributes.new("radius", "FLOAT", "POINT")
    a.data.foreach_set("value", R.astype(np.float32).ravel())
    c = crv.attributes.new("col", "FLOAT_COLOR", "POINT")
    c.data.foreach_set("color", np.concatenate((C, np.ones((n, K, 1))), 2).astype(np.float32).ravel())
    crv.materials.append(M_HAIR)
    ob = bpy.data.objects.new("fur", crv)
    scene.collection.objects.link(ob)
    return ob


# =============================================================== phone preview
ATLAS = 4


def lock_atlas():
    """4 painted locks side by side. R = coverage, G = brightness of the hair drawn there."""
    rng = np.random.default_rng(5)
    w, h = 128, 512
    cover = np.zeros((h, w * ATLAS), np.float32)
    shade = np.full((h, w * ATLAS), 0.93, np.float32)
    v = np.linspace(0, 1, h)[:, None]
    x = np.arange(w)[None, :]
    for tile in range(ATLAS):
        cv = cover[:, tile * w:(tile + 1) * w]
        sh = shade[:, tile * w:(tile + 1) * w]
        bend = rng.uniform(-9, 9)
        # solid core: wide at the root, one soft point
        half = 40 * np.clip(1 - v ** 1.7, 0, 1) + 0.5
        cv[:] = (np.abs(x - (w / 2 + bend * v ** 2)) < half * (v < 0.70)).astype(np.float32)
        for i in range(38):
            x0 = rng.uniform(10, w - 10)
            x1 = w / 2 + bend + rng.normal(0, 14)
            end = rng.uniform(0.70, 1.0)
            c = x0 + (x1 - x0) * v ** 1.6 + 2.0 * np.sin(v * rng.uniform(3, 7) + rng.uniform(0, 6))
            wid = 4.2 * np.clip(1 - v / end, 0, 1) ** 0.55
            m = (np.abs(x - c) < wid) & (v <= end)
            cv[m] = 1
            sh[m] = rng.uniform(0.80, 1.08)
    for _ in range(3):
        cover = (cover * 2 + np.roll(cover, 2, 1) + np.roll(cover, -2, 1) + np.roll(cover, 3, 0) + np.roll(cover, -3, 0)) / 6
    cover *= (1 - 0.55 * ramp(0.62, 1.0, v)).astype(np.float32)
    im = bpy.data.images.new("locks", w * ATLAS, h, alpha=False, float_buffer=True)
    im.colorspace_settings.name = "Non-Color"
    im.pixels.foreach_set(np.dstack((cover, shade, cover * 0, np.ones_like(cover))).astype(np.float32).ravel())
    im.pack()
    return im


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
    ao = node("ShaderNodeAttribute", attribute_name="ao").outputs["Fac"]
    sun = node("ShaderNodeCombineXYZ", name="sun")
    wrap = op("ADD", op("MULTIPLY", op("DOT_PRODUCT", nrm, sun.outputs[0], True), 0.5), 0.5)
    z = node("ShaderNodeSeparateXYZ")
    L(nrm, z.inputs[0])
    up = op("ADD", op("MULTIPLY", z.outputs[2], 0.5), 0.5)
    light = op("ADD", op("MULTIPLY", wrap, 0.40), op("MULTIPLY", up, 0.24))
    light = op("MULTIPLY", op("ADD", light, 0.36), ao)
    tint = node("ShaderNodeMix", data_type="RGBA")
    tint.inputs[6].default_value = (0.70, 0.72, 0.92, 1)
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
        light = op("MULTIPLY", light, op("ADD", op("MULTIPLY", nz.outputs["Fac"], 0.08), 0.96))
    if card:
        uv = node("ShaderNodeAttribute", attribute_name="uvc")
        tex = node("ShaderNodeTexImage", image=image, interpolation="Linear", extension="EXTEND")
        L(uv.outputs["Vector"], tex.inputs["Vector"])
        sep = node("ShaderNodeSeparateColor")
        L(tex.outputs["Color"], sep.inputs[0])
        alpha = op("MINIMUM", op("MAXIMUM", op("MULTIPLY", op("SUBTRACT", sep.outputs[0], 0.12), 1.5), 0.0), 1.0)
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


def cards(model, G, root, nrm, width, per, seg_idx, name, spread, lift, rng):
    """`per` flat strips for every guide, lying on the coat (side = tangent x normal)."""
    zc = model["zc"]
    base = np.tile(G[:, seg_idx], (per, 1, 1))
    n = len(G)
    m = len(base)
    k = len(seg_idx)
    sn = np.tile(nrm, (per, 1))
    rt = np.tile(root, (per, 1))
    tan = unit(base[:, -1] - base[:, 0])
    side = unit(np.cross(tan, sn))
    layer = np.repeat(np.arange(per), n)
    shift = (layer - (per - 1) / 2)[:, None] * spread + rng.normal(0, spread * 0.3, (m, 1))
    t = np.linspace(0, 1, k)[None, :]
    base = base + side[:, None, :] * (shift * (1 - 0.6 * t))[:, :, None]
    base += sn[:, None, :] * ((layer % 2)[:, None] * lift * t + rng.uniform(0, lift * 0.5, (m, 1)) * t)[:, :, None]
    wd = width * rng.uniform(0.8, 1.25, (m, 1)) * (1 - 0.15 * t)
    verts = np.stack((base - side[:, None, :] * wd[:, :, None], base + side[:, None, :] * wd[:, :, None]), 2)
    verts[..., 2] = np.maximum(verts[..., 2], 0.001)
    ok = model["clear"](verts.reshape(m, -1, 3), 1.30)
    verts, rt, sn = verts[ok], rt[ok], sn[ok]
    m = len(verts)
    cen = np.array((0.0, 0.0, zc))
    pts = verts.reshape(-1, 3)
    # smooth "fluffy ball" normals: no card-to-card flicker in the shading
    normals = unit(unit(np.repeat(sn, k * 2, axis=0)) * 0.55 + unit(pts - cen) * 0.45)
    col = WHITE + (model["tint"](rt, np.tile(WHITE, (m, K, 1)))[:, 0] - WHITE) * 0.45
    col = np.repeat(col, k * 2, axis=0)
    ao = np.tile(np.repeat(0.80 + 0.27 * np.linspace(0, 1, k) ** 0.7, 2), m)
    ao *= np.repeat(rng.uniform(0.94, 1.04, m), k * 2)
    tile = rng.integers(0, ATLAS, m)
    uv = np.zeros((m, k, 2, 3))
    uv[..., 0, 0] = (tile / ATLAS + 0.004)[:, None]
    uv[..., 1, 0] = ((tile + 1) / ATLAS - 0.004)[:, None]
    uv[..., 1] = np.linspace(0, 1, k)[None, :, None]
    faces = []
    for i in range(m):
        for j in range(k - 1):
            a = i * k * 2 + j * 2
            faces.append([a, a + 1, a + 3, a + 2])
    ob = phone_mesh(name, pts, faces, MOBILE["card"], col, normals, ao, uv.reshape(-1, 3))
    return ob, 2 * len(faces)


def phone(model):
    if not MOBILE:
        img = lock_atlas()
        MOBILE["skin"] = phone_material("m_skin", False)
        MOBILE["card"] = phone_material("m_card", True, img)
    rng = np.random.default_rng(9)
    s = model["spec"]
    body = model["body"]
    dup = body.copy()
    dup.data = body.data.copy()
    scene.collection.objects.link(dup)
    m = dup.modifiers.new("d", "DECIMATE")
    body.data.calc_loop_triangles()
    m.ratio = 7000 / len(body.data.loop_triangles)
    bpy.context.view_layer.objects.active = dup
    bpy.ops.object.modifier_apply(modifier="d")
    Q, N, T = tris_of(dup)
    bpy.data.objects.remove(dup)
    col = WHITE + (model["tint"](Q, np.tile(WHITE, (len(Q), K, 1)))[:, 0] - WHITE) * np.where(Q[:, 2:3] < 0.08, 0.3, 1.0)
    skin = phone_mesh("skin", Q, T.tolist(), MOBILE["skin"], col, N, np.full(len(Q), 0.93))
    objs, ntri = [skin], len(T)

    sp = s["spacing"]
    ob, n = cards(model, model["G"], model["lroot"], model["lnrm"], sp * 0.48, 3, [0, 2, 4, 6, 7, 9],
                  "locks", sp * 0.34, 0.004, rng)
    objs.append(ob)
    ntri += n
    # short cards: face velvet, legs and paws, gaps under the locks
    for name, spacing, length, width, sel in (
            ("under", 0.012, 0.026, 0.0070, lambda r: r[:, 2] > model["legtop"]),
            ("ring", 0.0090, 0.022, 0.0062, lambda r: (r[:, 2] > model["legtop"]) & (model["fw"](r, np.tile((0.0, -1.0, 0.0), (len(r), 1))) > 0.12)
             & (model["fw"](r, np.tile((0.0, -1.0, 0.0), (len(r), 1))) < 0.75)),
            ("toes", 0.0105, 0.017, 0.0068, lambda r: r[:, 2] <= 0.058),
            ("paws", 0.011, 0.032, 0.0075, lambda r: (r[:, 2] > 0.055) & (r[:, 2] <= model["legtop"] + 0.01))):
        pool, pn = sample(body, 40000, rng)
        keep = sel(pool) & (True if name in ("ring", "toes") else model["fw"](pool, pn) < 0.30)
        pool, pn = pool[keep], pn[keep]
        i = poisson(pool, spacing, rng)
        r, nr = pool[i], pn[i]
        c = model["comb"](r, nr)
        low = r[:, 2] <= model["legtop"]
        down = np.array((0, -0.45, -1.0))
        c[low] = unit(down - nr[low] * (nr[low] @ down)[:, None])
        d = unit(c * 0.9 + nr * 0.28)
        t = np.linspace(0, 1, K)[None, :, None]
        G = r[:, None, :] - c[:, None, :] * length * 0.3 + d[:, None, :] * (length * t) + nr[:, None, :] * 0.0025
        ob, n = cards(model, G, r, nr, width, 1, [0, 4, 9], name, width * 0.4, 0.001, rng)
        objs.append(ob)
        ntri += n
    print("PHONE_TRIS", idx_now[0], ntri, flush=True)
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

    gm = principled("ground", lin("668756"), 1.0)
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
    for name, energy, color, angle in (("key", 2.5, (1.0, 0.91, 0.79), 22), ("fill", 0.55, (0.74, 0.82, 1.0), 60),
                                       ("rim", 2.6, (0.86, 0.90, 1.0), 10)):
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
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = d.type == "OPTIX"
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
    scene.view_settings.exposure = -0.26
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
            objs = [hair_object(model["P"], model["C"], model["R"])]
        # same framing for all, so widths and heights compare honestly
        for view in args.views.split(","):
            path = os.path.join(args.out, f"{'m' if phone_mode else 'c'}{idx:02d}_{view}.png")
            if os.path.exists(path):
                continue
            aim(cam, suns, AZ[view], 0.70, (0, 0.0, 0.245))
            render(path)
        clear(objs + [model["body"]] + model["eyes"])
    with open(os.path.join(args.out, "variants.tsv"), "w") as fh:
        for i, v in enumerate(VARIANTS, 1):
            fh.write(f"{i}\t{v['name']}\t{v['note']}\n")
    print("DONE", flush=True)


main()
