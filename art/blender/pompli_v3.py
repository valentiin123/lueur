"""Pompli v3: fourteen detailed variants of the hero with strand fur (Cycles).

    blender -b --factory-startup --python-exit-code 1 -P pompli_v3.py -- \
        --out DIR [--mode stills|preview|video] [--only 1,5] [--views face,profil,trois-quarts,dos]
        [--pct 100] [--samples 96]

stills  : concept renders (hair curves, Principled Hair).
preview : what a phone could draw (shell layers + alpha cards, unlit-style shader).
          Simulated in Blender, not measured on an iPhone.
video   : concept | preview side by side, fur driven by damped springs (wind + body motion).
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
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--mode", default="stills")
ap.add_argument("--only", default="")
ap.add_argument("--views", default="face,profil,trois-quarts,dos")
ap.add_argument("--pct", type=int, default=100)
ap.add_argument("--samples", type=int, default=96)
ap.add_argument("--frames", type=int, default=96)
args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
os.makedirs(args.out, exist_ok=True)

K = 9            # points per strand
FPS = 24


def lin(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return np.array([x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c])


WHITE = np.array((0.93, 0.925, 0.915))
TEAL, LILAC, GOLD, ROSE, MINT, SKY = (lin(h) for h in ("4FCFC8", "A99BE8", "F5B942", "F08FA8", "8FE0B4", "86BDF2"))
PINK = lin("F4AFC0")


def ramp(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def bezier(pts, t):
    p = [np.array(q, float) for q in pts]
    while len(p) > 1:
        p = [p[i] * (1 - t[:, None]) + p[i + 1] * t[:, None] for i in range(len(p) - 1)]
    return p[0]


# =============================================================== variants
def galet(c):
    """Valentin's #1: long low pebble, fuller front, softly rising back."""
    x, y, z = c
    k = 1 + 0.07 * (-y)
    zz = (z if z > 0 else -(abs(z) ** 0.7) * 0.85) * (1 + 0.08 * (-y))
    t = max(y, 0) ** 3
    return np.array((x * k * (1 - 0.30 * t), y * (1 + 0.08 * t), zz * (1 - 0.18 * t) + 0.28 * t))


def cushion(c):
    """Base: wide soft cushion, flat underside."""
    x, y, z = c
    if z < 0:
        r = math.sqrt(max(1 - z * z, 1e-4))
        k = min((1 - abs(z) ** 4) ** 0.25 / r, 1.8)
        return np.array((x * k, y * k, z * 0.75))
    return np.array((x, y, z))


E = lambda c, r, f=None: (c, r, f)          # body part: centre, radii, shaping
TOP = E((0, -0.005, 0.228), (0.142, 0.200, 0.128), galet)
BASE = E((0, 0.012, 0.098), (0.196, 0.250, 0.108), cushion)


def paws(y_front, y_back, x=0.105, r=(0.040, 0.052, 0.032), z=0.028):
    return [((s * x, y, z), r) for s in (-1, 1) for y in (y_front, y_back)]


def V(name, note, parts, eyes, **kw):
    d = dict(name=name, note=note, parts=parts, eyes=eyes, feet=[], legs=[], locks=[], poms=[],
             spots=[], fur=0.052, skirt=1.0, fringe=0.0, lid=0.0, iris="31507A", blush=0.55, curl=0.0)
    d.update(kw)
    return d


def EY(x, z, w=0.022, h=0.028):
    return (x, z, w, h)


def lock(pts, width, n, col=None, frm=0.45, fuzz=0.14):
    return dict(pts=pts, width=width, n=n, col=col, frm=frm, fuzz=fuzz)


VARIANTS = [
    V("Galet sur socle", "le 1 posé sur une base plus large", [BASE, TOP], EY(0.056, 0.236),
      spots=[((0, 0.25, 0.27), 0.085, TEAL)]),
    V("Galet, grande jupe", "base très large, poil long jusqu'au sol",
      [E((0, 0.015, 0.075), (0.214, 0.252, 0.092), cushion), E((0, -0.005, 0.222), (0.140, 0.195, 0.140), galet)],
      EY(0.055, 0.234), fur=0.058, skirt=1.45, spots=[((0, 0.27, 0.06), 0.14, LILAC)],
      locks=[lock([(0, -0.09, 0.33), (0.0, -0.13, 0.40), (0.055, -0.14, 0.375)], 0.022, 1100, LILAC, 0.4)], iris="4A3C86"),
    V("Deux galets", "taille marquée, dessus reculé sur un gros socle",
      [E((0, -0.005, 0.112), (0.182, 0.225, 0.118), cushion), E((0, 0.035, 0.285), (0.128, 0.175, 0.105), galet)],
      EY(0.052, 0.292, 0.021, 0.027), fur=0.042, skirt=0.8,
      spots=[((0, 0.22, 0.34), 0.08, GOLD)], iris="7A4E1E",
      locks=[lock([(0.0, -0.06, 0.37), (-0.01, -0.03, 0.51), (0.035, 0.07, 0.50), (0.05, 0.10, 0.45)], 0.034, 2600, GOLD, 0.3)]),
    V("Galet comète", "base allongée, queue qui remonte",
      [E((0, 0.035, 0.092), (0.180, 0.265, 0.100), cushion), E((0, -0.035, 0.222), (0.140, 0.180, 0.125), galet)],
      EY(0.055, 0.232),
      locks=[lock([(0, 0.20, 0.12), (0.01, 0.37, 0.13), (0.07, 0.34, 0.36), (0.16, 0.27, 0.38)], 0.056, 5200, TEAL, 0.62, fuzz=0.34)],
      iris="1F6A6C"),
    V("Quatre petites pattes", "pattes à demi cachées sous le poil",
      [E((0, 0.012, 0.192), (0.162, 0.232, 0.150), galet)], EY(0.058, 0.212, 0.023, 0.030),
      legs=paws(-0.115, 0.125, 0.092, (0.041, 0.048, 0.085), 0.080), feet=paws(-0.138, 0.110, 0.094),
      spots=[((0, 0.25, 0.26), 0.09, TEAL)], skirt=1.5),
    V("Deux petons", "compact, deux pieds ronds devant",
      [E((0, 0.015, 0.168), (0.168, 0.178, 0.150), cushion), E((0, -0.01, 0.268), (0.122, 0.145, 0.095), galet)],
      EY(0.056, 0.236, 0.025, 0.032), skirt=1.5, feet=[((s * 0.080, -0.150, 0.033), (0.048, 0.068, 0.036)) for s in (-1, 1)]
           + [((s * 0.105, 0.085, 0.030), (0.048, 0.062, 0.034)) for s in (-1, 1)],
      legs=[((s * 0.078, -0.095, 0.060), (0.042, 0.052, 0.055)) for s in (-1, 1)]
           + [((s * 0.092, 0.065, 0.060), (0.046, 0.055, 0.055)) for s in (-1, 1)],
      spots=[], iris="7C2F52",
      locks=[lock([(0.01, -0.02, 0.34), (-0.015, -0.045, 0.46), (0.06, -0.055, 0.455)], 0.028, 1500, ROSE, 0.35)]),
    V("Socle + petites pattes", "les deux idées ensemble",
      [E((0, 0.012, 0.118), (0.182, 0.238, 0.095), cushion), E((0, -0.005, 0.234), (0.138, 0.195, 0.120), galet)],
      EY(0.056, 0.242), feet=paws(-0.185, 0.165, 0.118, (0.040, 0.056, 0.030)),
      legs=paws(-0.145, 0.135, 0.108, (0.036, 0.042, 0.055), 0.058), fur=0.050, skirt=1.35,
      spots=[((0, 0.25, 0.20), 0.10, SKY)], iris="2D5A9C"),
    V("Houppette", "grande mèche enroulée turquoise", [BASE, TOP], EY(0.058, 0.232, 0.024, 0.031),
      locks=[lock([(0, -0.09, 0.32), (0, -0.13, 0.50), (0, 0.06, 0.55), (0, 0.07, 0.43)], 0.046, 4200, TEAL, 0.5, fuzz=0.3)]),
    V("Fanions", "deux longues mèches qui traînent sur les côtés", [BASE, TOP], EY(0.056, 0.234),
      locks=[lock([(s * 0.105, 0.00, 0.30), (s * 0.245, 0.05, 0.33), (s * 0.255, 0.16, 0.14),
                   (s * 0.285, 0.26, 0.085)], 0.056, 5600, LILAC, 0.5, fuzz=0.32) for s in (-1, 1)],
      spots=[((0, 0.24, 0.26), 0.08, LILAC)], iris="4A3C86"),
    V("Plumeau", "panache doré dressé derrière", 
      [E((0, 0.00, 0.095), (0.198, 0.232, 0.105), cushion), E((0, -0.02, 0.222), (0.145, 0.185, 0.130), galet)],
      EY(0.057, 0.232, 0.023, 0.029),
      locks=[lock([(0, 0.17, 0.22), (dx * 0.6, 0.30, 0.34), (dx, 0.27 + abs(dx), 0.50 - abs(dx) * 0.8)],
                  0.046, 2600, GOLD, 0.4, fuzz=0.3) for dx in (-0.075, 0.0, 0.075)],
      spots=[], iris="7A4E1E"),
    V("Brins-lucioles", "deux brins fins à pompon lumineux", [BASE, TOP], EY(0.058, 0.232, 0.025, 0.032),
      poms=[dict(pts=[(s * 0.045, -0.07, 0.33), (s * 0.05, -0.12, 0.47), (s * 0.135, -0.04, 0.475)],
                 r=0.022, col=TEAL) for s in (-1, 1)], spots=[((0, 0.25, 0.27), 0.08, TEAL)], iris="1F6A6C"),
    V("Frange", "grosse frange qui ombre le haut des yeux",
      [E((0, 0.012, 0.095), (0.205, 0.245, 0.106), cushion), E((0, -0.01, 0.228), (0.150, 0.195, 0.135), galet)],
      EY(0.060, 0.212, 0.025, 0.032), fringe=1.0, lid=0.0, curl=0.35, fur=0.060,
      spots=[((0, -0.12, 0.355), 0.115, MINT), ((0, 0.25, 0.24), 0.10, MINT)], iris="2F6E4E"),
    V("Bébé", "rond et court, grands yeux bas, joues roses",
      [E((0, 0.01, 0.092), (0.188, 0.200, 0.100), cushion), E((0, -0.012, 0.215), (0.156, 0.160, 0.142), galet)],
      EY(0.068, 0.200, 0.031, 0.039), blush=0.95, fur=0.047, iris="5A3A78",
      locks=[lock([(0, -0.03, 0.34), (0.00, -0.055, 0.425), (0.035, -0.065, 0.42)], 0.015, 650, ROSE)]),
    V("Nuage", "très long poil bouclé, petons à peine visibles",
      [E((0, 0.015, 0.125), (0.170, 0.215, 0.100), cushion), E((0, -0.005, 0.240), (0.130, 0.180, 0.118), galet)],
      EY(0.052, 0.240, 0.022, 0.028), fur=0.082, skirt=1.0, curl=0.85, lid=0.0,
      feet=paws(-0.155, 0.140, 0.100, (0.038, 0.050, 0.030)),
      legs=paws(-0.120, 0.120, 0.095, (0.034, 0.038, 0.055), 0.058),
      spots=[((0, 0.26, 0.20), 0.16, MINT), ((0, 0.0, 0.38), 0.09, SKY)], iris="2D5A9C"),
]

# =============================================================== scene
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


def fused(parts, voxel=0.0045, smooth=20):
    obs = [ico(*p[:2], 6, p[2]) for p in parts]
    for o in scene.objects:
        o.select_set(o in obs)
    bpy.context.view_layer.objects.active = obs[0]
    if len(obs) > 1:
        bpy.ops.object.join()
    ob = obs[0]
    for kind, kw in (("REMESH", dict(mode="VOXEL", voxel_size=voxel)), ("SMOOTH", dict(factor=0.6, iterations=smooth))):
        m = ob.modifiers.new(kind, kind)
        for k, v in kw.items():
            setattr(m, k, v)
        bpy.ops.object.modifier_apply(modifier=m.name)
    ob.data.shade_smooth()
    return ob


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


# --------------------------------------------------------------- materials
def principled(name, color, rough=0.5, coat=0.0, emit=None, sss=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = 0.03
    if emit is not None:
        b.inputs["Emission Color"].default_value = (*emit[0], 1)
        b.inputs["Emission Strength"].default_value = emit[1]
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
    h.inputs["Roughness"].default_value = 0.34
    h.inputs["Radial Roughness"].default_value = 0.65
    h.inputs["Coat"].default_value = 0.0
    h.inputs["Random Roughness"].default_value = 0.2
    # a little diffuse keeps white fur white (pure hair scattering turns it beige-grey)
    d = nt.nodes.new("ShaderNodeBsdfDiffuse")
    L(att.outputs["Color"], d.inputs["Color"])
    mix = nt.nodes.new("ShaderNodeMixShader")
    mix.inputs[0].default_value = 0.28
    L(h.outputs[0], mix.inputs[1])
    L(d.outputs[0], mix.inputs[2])
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    L(mix.outputs[0], o.inputs[0])
    return m


M_HAIR = hair_material()
M_SKIN = principled("skin", (0.80, 0.77, 0.76), 0.85)
M_PAD = principled("pad", lin("E9A9B8"), 0.55)
M_LID = principled("lid", lin("3A2740"), 0.45)
M_GLINT = emission("glint", (1, 1, 1), 1.6)
EYE_MATS = {}


def eye_material(iris):
    """Dark glossy eye with a coloured iris that lights up in the lower half."""
    if iris not in EYE_MATS:
        m = principled("eye" + iris, (0, 0, 0), 0.04, coat=1.0)
        nt = m.node_tree
        att = nt.nodes.new("ShaderNodeAttribute")
        att.attribute_name = "Col"
        b = nt.nodes["Principled BSDF"]
        nt.links.new(att.outputs["Color"], b.inputs["Base Color"])
        nt.links.new(att.outputs["Color"], b.inputs["Emission Color"])
        b.inputs["Emission Strength"].default_value = 0.22
        b.inputs["Specular IOR Level"].default_value = 0.35
        EYE_MATS[iris] = m
    return EYE_MATS[iris]


# =============================================================== groom
class Groom:
    """Strands: P (n,K,3), col (n,K,3), radius (n,K), and group ids for clumps/springs."""

    def __init__(self):
        self.P, self.C, self.R = [], [], []

    def add(self, P, C, R):
        self.P.append(P)
        self.C.append(C)
        self.R.append(R)

    def arrays(self):
        return np.concatenate(self.P), np.concatenate(self.C), np.concatenate(self.R)


def clump(P, rng, size, amount, tight=1.6):
    """Pull strands towards a sparse set of guide strands: that makes locks."""
    n = len(P)
    ng = max(n // size, 1)
    gi = rng.choice(n, ng, replace=False)
    tree = KDTree(ng)
    for j, i in enumerate(gi):
        tree.insert(P[i, 0], j)
    tree.balance()
    owner = np.array([tree.find(p)[1] for p in P[:, 0]])
    G = P[gi][owner]
    t = np.linspace(0, 1, K)[None, :, None]
    amt = amount * (0.55 + 0.9 * rng.random(ng))[owner][:, None, None]
    P += (G - P) * np.clip(amt * t ** tight, 0, 0.93)
    return owner


def strands(root, dirn, comb, length, rng, gravity, lift, ground=0.002):
    """Integrate each strand: leaves at `lift` from the surface, bends along comb and gravity."""
    n = len(root)
    d = unit(dirn * lift[:, None] + comb * (1 - lift)[:, None])
    P = np.empty((n, K, 3))
    P[:, 0] = root
    seg = length / (K - 1)
    for i in range(1, K):
        d = unit(d + comb * 0.16 + np.array((0, 0, -1.0)) * (gravity * i / K)[:, None]
                 + rng.normal(0, 0.07, (n, 3)))
        p = P[:, i - 1] + d * seg[:, None]
        # do not dive back into the body, spread on the ground instead of crossing it
        h = ((p - root) * dirn).sum(1)
        p += dirn * np.maximum(seg * i * 0.10 - h, 0)[:, None]
        p[:, 2] = np.maximum(p[:, 2], ground)
        P[:, i] = p
    return P


def taper(n, rng, r0):
    t = np.linspace(0, 1, K)[None, :]
    return (r0 * (0.75 + 0.5 * rng.random(n)))[:, None] * (1 - 0.90 * t ** 1.4)


def build(idx, spec):
    rng = np.random.default_rng(100 + idx)
    body = fused(spec["parts"])
    bvh = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
    ex, ez, ew, eh = spec["eyes"]
    eyes = []
    for s in (-1, 1):
        hit, n, _, _ = bvh.ray_cast(Vector((s * ex, -1, ez)), Vector((0, 1, 0)))
        look = (n * 0.52 + Vector((0, -1, 0)) * 0.48).normalized()
        right = look.cross(Vector((0, 0, 1))).normalized()
        up = right.cross(look).normalized()
        eyes.append((np.array(hit), np.array(look), np.array(right), np.array(up)))

    def eye_local(P, e):
        d = P - e[0]
        return d @ e[2], d @ e[3], d @ e[1]

    # sockets: push the skin in around each eye
    me = body.data
    co = np.array([v.co for v in me.vertices])
    for e in eyes:
        u, v, w = eye_local(co, e)
        r = np.sqrt((u / (ew * 1.45)) ** 2 + (v / (eh * 1.40)) ** 2)
        k = (1 - ramp(0.55, 1.25, r)) * (np.abs(w) < 0.06)
        co -= e[1] * (k * ew * 0.55)[:, None]
    me.vertices.foreach_set("co", co.astype(np.float32).ravel())
    me.update()
    me.materials.append(M_SKIN)

    face = (eyes[0][0] + eyes[1][0]) / 2 + np.array((0, 0, -0.012))
    groom = Groom()

    def colour(P, base_mix=1.0):
        """Per point: white, accents on the outer half of the strands, blush on the cheeks."""
        n = len(P)
        C = np.tile(WHITE, (n, K, 1))
        t = np.linspace(0, 1, K)[None, :]
        tip = P[:, -1]
        for c, r, col in spec["spots"]:
            q = tip.copy()
            w = 1 - ramp(r * 0.55, r * 1.35, np.linalg.norm(q - np.array(c), axis=1) * rng.uniform(0.82, 1.22, n))
            w = w * rng.uniform(0.7, 1.0, n)
            C += (col - C) * (w[:, None] * ramp(0.05, 0.75, t) * base_mix)[:, :, None]
        for e, s in zip(eyes, (-1, 1)):
            cheek = e[0] + np.array((s * (ew + 0.014), 0.004, -eh - 0.008))
            d = np.linalg.norm((P[:, 0] - cheek) * (1, 0.45, 1.35), axis=1)
            w = min(spec["blush"] * 1.2, 1) * (1 - ramp(0.010, 0.042, d))
            C += (PINK - C) * w[:, None, None]
        return C

    # ---------------- coat
    def coat(ob, n, length, gravity, lift, r0, is_body=True):
        root, nrm = sample(ob, n, rng)
        keep = root[:, 2] > 0.008
        for e in eyes:
            u, v, w = eye_local(root, e)
            keep &= ~(((u / (ew * 1.12)) ** 2 + (v / (eh * 1.12)) ** 2 < 1) & (np.abs(w) < 0.05))
        root, nrm = root[keep], nrm[keep]
        n = len(root)
        away = unit(root - face)
        flow = unit(away * 0.8 + np.array((0, 0.55, -0.55)))
        flow = unit(flow - nrm * (flow * nrm).sum(1)[:, None])
        L = np.full(n, length) * rng.uniform(0.72, 1.18, n)
        lf = np.full(n, lift)
        g = np.full(n, gravity)
        if is_body:
            dface = np.linalg.norm((root - face) * (0.85, 0.6, 1.0), axis=1)
            front = 1 - ramp(0.05, 0.135, dface)
            L *= 1 - 0.50 * front
            lf = lf * (1 - 0.45 * front)
            back = ramp(-0.02, 0.18, root[:, 1])
            L *= 1 + 0.25 * back
            low = 1 - ramp(0.055, 0.15, root[:, 2])
            L *= 1 + low * (spec["skirt"] - 0.85)
            g = g + low * 0.22
            if spec["feet"] or spec["legs"]:
                # part the skirt around the paws so they peek out
                for c, r in spec["feet"]:
                    d = np.linalg.norm((root[:, :2] - np.array(c)[:2]) * (1, 0.7), axis=1)
                    k = (1 - ramp(0.030, 0.085, d)) * low
                    L *= 1 - 0.28 * k
            for e in eyes:
                u, v, w = eye_local(root, e)
                r = np.sqrt((u / ew) ** 2 + (v / eh) ** 2)
                near = (1 - ramp(1.1, 2.7, r)) * (np.abs(w) < 0.06)
                L *= 1 - 0.80 * near
                radial = unit(e[2] * u[:, None] + e[3] * v[:, None])
                flow = unit(flow + (radial - flow) * near[:, None])
                lf = lf * (1 - 0.55 * near)
            if spec["fringe"]:
                zt = eyes[0][0][2] + eh
                f = ramp(zt + 0.004, zt + 0.035, root[:, 2]) * (1 - ramp(zt + 0.065, zt + 0.11, root[:, 2]))
                f *= (1 - ramp(face[1] + 0.02, face[1] + 0.09, root[:, 1])) * (1 - ramp(ex + 0.03, ex + 0.08, np.abs(root[:, 0])))
                L *= 1 + 0.75 * f
                hang = unit(np.stack((root[:, 0] * 2.0, np.full(n, -0.45), np.full(n, -1.0)), 1))
                flow = unit(flow + (hang - flow) * f[:, None])
                lf = lf + (0.25 - lf) * f
        seeds = root[rng.choice(n, max(n // 420, 1), replace=False)]
        tree = KDTree(len(seeds))
        for j, p in enumerate(seeds):
            tree.insert(p, j)
        tree.balance()
        near_seed = np.array([tree.find(p)[1] for p in root])
        L = L * rng.uniform(0.74, 1.30, len(seeds))[near_seed]
        flow = unit(flow + rng.normal(0, 0.22, (len(seeds), 3))[near_seed])
        P = strands(root, nrm, flow, L, rng, g, lf)
        clump(P, rng, 420, 0.36, 1.3)
        owner = clump(P, rng, 55, 0.66)
        clump(P, rng, 9, 0.45, 1.2)
        # wavy / curly locks
        t = np.linspace(0, 1, K)[None, :]
        phase = rng.random(owner.max() + 1)[owner][:, None] * 2 * math.pi
        amp = (0.0016 + 0.0052 * spec["curl"]) * (L / 0.05)[:, None]
        a = unit(np.cross(flow, nrm))
        ang = phase + t * (5.0 + 6.0 * spec["curl"])
        P += (a[:, None, :] * (np.sin(ang) * amp * t)[:, :, None]
              + nrm[:, None, :] * ((np.cos(ang) - np.cos(phase)) * amp * t * 0.7)[:, :, None])
        # flyaway hairs
        fly = rng.random(n) < 0.05
        P[fly] += (P[fly] - P[fly, :1]) * 0.30 + rng.normal(0, 0.006, (fly.sum(), 1, 3)) * t[:, :, None]
        P[:, :, 2] = np.maximum(P[:, :, 2], 0.0015)
        # never cover the eyes (except the fringe, which only shades their top)
        ok = np.ones(n, bool)
        for e in eyes:
            u, v, w = eye_local(P, e)
            top = 0.66 if spec["fringe"] else 0.86
            inside = ((u / (ew * 1.08)) ** 2 + (v / (eh * 1.08)) ** 2 < 1) & (v / eh < top) & (w > -0.012) & (w < 0.09)
            ok &= ~inside.any(1)
        P = P[ok]
        groom.add(P, colour(P), taper(len(P), rng, r0))

    area = lambda ob: sum(p.area for p in ob.data.polygons)
    coat(body, int(area(body) * 235000), spec["fur"], 0.20, 0.55, 0.00021)
    coat(body, int(area(body) * 90000), spec["fur"] * 0.45, 0.10, 0.8, 0.00019)      # undercoat

    # ---------------- legs and paws: short dense fur, pink pads
    extra = []
    parts = [E(c, r) for c, r in spec["legs"]]
    for c, r in spec["feet"]:
        parts.append(E(c, r))
    if parts:
        for s in (-1, 1):
            for front in (True, False):
                grp = [p for p in parts if (p[0][0] > 0) == (s > 0) and (p[0][1] < 0.0) == front]
                if not grp:
                    continue
                ob = fused(grp, 0.003, 4)
                ob.data.materials.append(M_SKIN)
                extra.append(ob)
                root, nrm = sample(ob, int(area(ob) * 260000), rng)
                keep = root[:, 2] > 0.010
                root, nrm = root[keep], nrm[keep]
                n = len(root)
                flow = unit(np.tile((0.0, -0.6, -0.8), (n, 1)) - nrm * (nrm @ np.array((0, -0.6, -0.8)))[:, None])
                L = np.full(n, 0.015) * rng.uniform(0.7, 1.2, n)
                P = strands(root, nrm, flow, L, rng, np.full(n, 0.12), np.full(n, 0.45))
                clump(P, rng, 25, 0.7)
                C = colour(P, 0.0)
                groom.add(P, C, taper(n, rng, 0.00019))
        for c, r in spec["feet"]:
            # three little toe beans peeking at the front of each paw
            for dx, sc in ((-0.45, 0.8), (0.0, 1.0), (0.45, 0.8)):
                extra.append(ico((c[0] + dx * r[0], c[1] - r[1] * 0.98, c[2] - r[2] * 0.30),
                                 (r[0] * 0.20 * sc, r[0] * 0.20 * sc, r[0] * 0.23 * sc), 3, mat=M_PAD))

    # ---------------- locks: crests, side locks, plumes
    for lk in spec["locks"]:
        n = lk["n"]
        start = rng.random(n) ** 1.7 * 0.55
        stop = np.minimum(start + rng.uniform(0.28, 0.75, n), 1.0 + rng.uniform(-0.05, 0.08, n))
        t = start[:, None] + (stop - start)[:, None] * np.linspace(0, 1, K)[None, :]
        C0 = bezier(lk["pts"], t.ravel()).reshape(n, K, 3)
        tan = unit(C0[:, -1] - C0[:, 0])
        off = unit(np.cross(tan, rng.normal(0, 1, (n, 3))))
        w = lk["width"] * np.clip(np.sin(math.pi * np.clip(t * 0.86 + 0.07, 0, 1)), 0, 1) ** 0.75
        rad = rng.random(n) ** 0.6
        P = C0 + off[:, None, :] * (w * rad[:, None])[:, :, None]
        P += rng.normal(0, 0.0045, (n, 1, 3)) * np.linspace(0, 1, K)[None, :, None]
        clump(P, rng, 140, 0.55, 1.0)
        clump(P, rng, 22, 0.70, 1.0)
        fz = rng.random(n) < lk["fuzz"]
        P[fz] += rng.normal(0, 0.010, (fz.sum(), 1, 3)) * np.linspace(0, 1, K)[None, :, None]
        P[:, :, 2] = np.maximum(P[:, :, 2], 0.0015)
        C = np.tile(WHITE, (n, K, 1))
        if lk["col"] is not None:
            C += (lk["col"] - C) * ramp(lk["frm"] - 0.2, lk["frm"] + 0.2, t)[:, :, None]
        groom.add(P, C, taper(n, rng, 0.00022))
        nn = 700
        root0 = np.array(lk["pts"][0], float) + rng.normal(0, 0.014, (nn, 3))
        d0 = unit(bezier(lk["pts"], np.array([0.3]))[0] - np.array(lk["pts"][0]) + rng.normal(0, 0.05, (nn, 3)))
        P0 = strands(root0, d0, d0, rng.uniform(0.03, 0.075, nn), rng, np.full(nn, 0.10), np.full(nn, 0.8))
        clump(P0, rng, 30, 0.6)
        groom.add(P0, np.tile(WHITE, (nn, K, 1)), taper(nn, rng, 0.0002))

    # ---------------- wisps with a glowing pompom
    for pm in spec["poms"]:
        t = np.linspace(0, 1, 40)
        pts = bezier(pm["pts"], t)
        rad = np.linspace(0.0042, 0.0022, 40)
        stem = [ico(p, (r, r, r), 2) for p, r in zip(pts, rad)]
        for o in scene.objects:
            o.select_set(o in stem)
        bpy.context.view_layer.objects.active = stem[0]
        bpy.ops.object.join()
        stem[0].data.materials.clear()
        stem[0].data.materials.append(M_SKIN)
        extra.append(stem[0])
        tip = pts[-1]
        glow = principled("glow", pm["col"], 0.6, emit=(pm["col"], 1.4))
        extra.append(ico(tip, (pm["r"] * 0.62,) * 3, 4, mat=glow))
        for base, nn, ln, col in ((None, 1100, pm["r"] * 1.5, pm["col"]),):
            d = unit(rng.normal(0, 1, (nn, 3)))
            root = tip + d * pm["r"] * 0.6
            P = strands(root, d, d, np.full(nn, ln) * rng.uniform(0.6, 1.2, nn), rng, np.full(nn, 0.06),
                        np.full(nn, 1.0))
            C = np.tile(WHITE, (nn, K, 1))
            C += (col - C) * (0.85 * (1 - ramp(0.55, 1.0, np.linspace(0, 1, K))))[None, :, None]
            groom.add(P, C, taper(nn, rng, 0.00018))
        # short fluff along the stem
        nn = 700
        tt = rng.random(nn)
        root = bezier(pm["pts"], tt)
        d = unit(rng.normal(0, 1, (nn, 3)))
        P = strands(root + d * 0.003, d, unit(d + np.array((0, 0.3, 0.6))), np.full(nn, 0.012), rng,
                    np.full(nn, 0.03), np.full(nn, 0.5))
        groom.add(P, np.tile(WHITE, (nn, K, 1)), taper(nn, rng, 0.00016))

    # ---------------- eyes
    eye_objs = []
    iris = lin(spec["iris"])
    for e in eyes:
        hit, look, right, up = e
        c = hit - look * (ew * 0.70)
        M = np.stack((right, look, up), 1)
        ob = ico((0, 0, 0), (1, 1, 1), 6)
        me = ob.data
        u = np.array([v.co for v in me.vertices])
        rr = np.sqrt(u[:, 0] ** 2 + u[:, 2] ** 2)
        low = ramp(0.55, -0.75, u[:, 2])
        col = np.tile((0.004, 0.003, 0.006), (len(u), 1))
        ring = ramp(0.34, 0.55, rr) * (1 - ramp(0.78, 0.93, rr)) * (u[:, 1] > 0)
        col += (iris * 2.0 - col) * (ring * (0.12 + 0.88 * low))[:, None]
        V_ = (u * np.array((ew, ew * 0.80, eh))) @ M.T + c
        me.vertices.foreach_set("co", V_.astype(np.float32).ravel())
        a = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
        a.data.foreach_set("color", np.c_[col, np.ones(len(col))].astype(np.float32).ravel())
        me.materials.append(eye_material(spec["iris"]))
        me.update()
        eye_objs.append(ob)
        for du, dv, r in ((-0.34, 0.40, 0.23), (0.34, -0.36, 0.10)):
            ny = math.sqrt(1 - du * du - dv * dv)
            p = c + right * du * ew + up * dv * eh + look * (ny * ew * 0.80 + 0.0004)
            g = ico((0, 0, 0), (1, 1, 1), 3, mat=M_GLINT)
            gv = np.array([v.co for v in g.data.vertices]) * np.array((r * ew, r * ew * 0.22, r * ew))
            g.data.vertices.foreach_set("co", (gv @ M.T + p).astype(np.float32).ravel())
            g.data.update()
            eye_objs.append(g)
        # upper lid: one tapered dark arc with three short lashes at the outer corner
        side = 1 if hit[0] > 0 else -1
        arc = []
        for a_ in np.linspace(math.radians(18), math.radians(162), 40):
            arc.append(hit - look * ew * 0.20 + right * math.cos(a_) * ew * 1.04 + up * math.sin(a_) * eh * 1.03)
        w = ew * 0.10 * (0.15 + np.sin(np.linspace(0, math.pi, 40)) ** 0.7)
        eye_objs.append(tube(arc, w, M_LID))
        for a_, ln in ((20, 0.42), (34, 0.34)):
            ang = math.radians(a_ if side > 0 else 180 - a_)
            p0 = hit - look * ew * 0.18 + right * math.cos(ang) * ew * 1.02 + up * math.sin(ang) * eh * 1.01
            out_ = right * math.cos(ang) + up * (math.sin(ang) + 0.45)
            lash = [p0 + out_ * ew * ln * t + look * ew * 0.10 * t for t in np.linspace(0, 1, 8)]
            eye_objs.append(tube(lash, np.linspace(ew * 0.06, ew * 0.012, 8), M_LID))
        if spec["lid"]:
            lid = ico((0, 0, 0), (1, 1, 1), 5, mat=M_SKIN)
            lv = np.array([v.co for v in lid.data.vertices])
            zc = 1 - 2 * spec["lid"]
            below = lv[:, 2] < zc
            lv[below, 2] = zc
            lv = (lv * np.array((ew * 1.07, ew * 0.88, eh * 1.07))) @ M.T + c
            lid.data.vertices.foreach_set("co", lv.astype(np.float32).ravel())
            lid.data.update()
            eye_objs.append(lid)
    return dict(body=body, extra=extra, eyes=eye_objs, eyeframes=eyes, groom=groom, spec=spec,
                tris=None)


def tube(points, r, mat, closed=False, sides=8):
    pts = np.array(points)
    n = len(pts)
    verts, faces = [], []
    for i in range(n):
        t = unit(pts[(i + 1) % n if closed else min(i + 1, n - 1)] - pts[i - 1 if closed else max(i - 1, 0)])
        a = unit(np.cross(t, (0.3, 0.5, 0.81)))
        b = np.cross(t, a)
        for k in range(sides):
            an = 2 * math.pi * k / sides
            verts.append(pts[i] + (a * math.cos(an) + b * math.sin(an)) * (r[i] if np.ndim(r) else r))
    for i in range(n if closed else n - 1):
        j = (i + 1) % n
        for k in range(sides):
            faces.append([i * sides + k, j * sides + k, j * sides + (k + 1) % sides, i * sides + (k + 1) % sides])
    return mesh_object("tube", verts, faces, mat)


def hair_object(P, C, R, name="fur"):
    crv = bpy.data.hair_curves.new(name)
    n = len(P)
    crv.add_curves([K] * n)
    crv.attributes["position"].data.foreach_set("vector", P.astype(np.float32).ravel())
    a = crv.attributes.get("radius") or crv.attributes.new("radius", "FLOAT", "POINT")
    a.data.foreach_set("value", R.astype(np.float32).ravel())
    c = crv.attributes.new("col", "FLOAT_COLOR", "POINT")
    c.data.foreach_set("color", np.concatenate((C, np.ones((n, K, 1))), 2).astype(np.float32).ravel())
    crv.materials.append(M_HAIR)
    ob = bpy.data.objects.new(name, crv)
    scene.collection.objects.link(ob)
    return ob


# =============================================================== phone preview
SUN_DIR = None


def noise_image():
    rng = np.random.default_rng(3)
    n = 256
    a = rng.random((n, n)).astype(np.float32)
    im = bpy.data.images.new("noise", n, n, alpha=False, float_buffer=True)
    im.colorspace_settings.name = "Non-Color"
    im.pixels.foreach_set(np.dstack((a, a, a, np.ones_like(a))).ravel())
    im.pack()
    return im


def strand_card_image():
    """Alpha of one lock: a dozen tapered hairs, root at v=0."""
    rng = np.random.default_rng(5)
    w, h = 128, 256
    a = np.zeros((h, w), np.float32)
    v = np.linspace(0, 1, h)[:, None]
    x = np.arange(w)[None, :]
    for _ in range(26):
        x0, x1 = rng.uniform(8, w - 8), rng.normal(w / 2, 10)
        end = rng.uniform(0.55, 1.0)
        c = x0 + (x1 - x0) * v ** 1.5 + 4 * np.sin(v * rng.uniform(3, 8) + rng.uniform(0, 6))
        wid = 3.4 * np.clip(1 - v / end, 0, 1) ** 0.6 + 0.01
        a = np.maximum(a, ((np.abs(x - c) < wid) & (v <= end)).astype(np.float32))
    im = bpy.data.images.new("card", w, h, alpha=False, float_buffer=True)
    im.colorspace_settings.name = "Non-Color"
    im.pixels.foreach_set(np.dstack((a, a, a, np.ones_like(a))).astype(np.float32).ravel())
    im.pack()
    return im


def toon_material(name, kind):
    """Unlit shader with a fake wrap light: what a mobile fur shader would do."""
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

    def op(o, a, b, vector=False):
        n = node("ShaderNodeVectorMath" if vector else "ShaderNodeMath", operation=o)
        for i, v in enumerate((a, b)):
            if isinstance(v, bpy.types.NodeSocket):
                L(v, n.inputs[i])
            elif v is not None:
                n.inputs[i].default_value = v
        return n.outputs["Value"] if (not vector or o == "DOT_PRODUCT") else n.outputs["Vector"]

    col = node("ShaderNodeAttribute", attribute_name="col").outputs["Color"]
    nrm = node("ShaderNodeAttribute", attribute_name="nrm").outputs["Vector"]
    lay = node("ShaderNodeAttribute", attribute_name="layer").outputs["Fac"]
    sun = node("ShaderNodeCombineXYZ", name="sun")
    wrap = op("ADD", op("MULTIPLY", op("DOT_PRODUCT", nrm, sun.outputs[0], True), 0.5), 0.5)
    z = node("ShaderNodeSeparateXYZ")
    L(nrm, z.inputs[0])
    up = op("ADD", op("MULTIPLY", z.outputs[2], 0.5), 0.5)
    light = op("ADD", op("MULTIPLY", wrap, 0.46), op("MULTIPLY", up, 0.16))
    light = op("ADD", light, 0.36)
    light = op("MULTIPLY", light, op("ADD", op("MULTIPLY", lay, 0.36), 0.70))
    tint = node("ShaderNodeMix", data_type="RGBA")
    tint.inputs[6].default_value = (0.66, 0.66, 0.86, 1)
    tint.inputs[7].default_value = (1.03, 1.0, 0.96, 1)
    L(wrap, tint.inputs[0])
    base = op("MULTIPLY", col, tint.outputs[2], True)
    sc = node("ShaderNodeVectorMath", operation="SCALE")
    L(base, sc.inputs[0])
    L(light, sc.inputs["Scale"])
    em = node("ShaderNodeEmission")
    L(sc.outputs[0], em.inputs["Color"])
    shader = em.outputs[0]
    if kind != "skin":
        tex = node("ShaderNodeTexImage", image=noise_image() if kind == "shell" else strand_card_image(),
                   interpolation="Linear")
        if kind == "shell":
            tex.projection, tex.projection_blend = "BOX", 0.0
            tc = node("ShaderNodeAttribute", attribute_name="rest")
            L(op("MULTIPLY", tc.outputs["Vector"], (3.6, 3.6, 3.6), True), tex.inputs["Vector"])
            sep = node("ShaderNodeSeparateColor")
            L(tex.outputs["Color"], sep.inputs[0])
            alpha = op("GREATER_THAN", op("SUBTRACT", sep.outputs[0], op("MULTIPLY", lay, 0.86)), 0.06)
        else:
            uv = node("ShaderNodeAttribute", attribute_name="uvc")
            L(uv.outputs["Vector"], tex.inputs["Vector"])
            sep = node("ShaderNodeSeparateColor")
            L(tex.outputs["Color"], sep.inputs[0])
            alpha = op("GREATER_THAN", sep.outputs[0], 0.5)
        tr = node("ShaderNodeBsdfTransparent")
        ms = node("ShaderNodeMixShader")
        L(alpha, ms.inputs[0])
        L(tr.outputs[0], ms.inputs[1])
        L(shader, ms.inputs[2])
        shader = ms.outputs[0]
    out = node("ShaderNodeOutputMaterial")
    L(shader, out.inputs[0])
    return m


def attr(me, name, kind, values):
    a = me.attributes.new(name, kind, "POINT")
    a.data.foreach_set({"FLOAT": "value", "FLOAT_VECTOR": "vector", "FLOAT_COLOR": "color"}[kind],
                       np.ascontiguousarray(values, np.float32).ravel())


def toon_mesh(name, verts, faces, mat, col, nrm, layer, uv=None):
    ob = mesh_object(name, verts, faces, mat)
    me = ob.data
    attr(me, "col", "FLOAT_COLOR", np.c_[col, np.ones(len(col))])
    attr(me, "nrm", "FLOAT_VECTOR", nrm)
    attr(me, "layer", "FLOAT", layer)
    attr(me, "rest", "FLOAT_VECTOR", verts)
    if uv is not None:
        attr(me, "uvc", "FLOAT_VECTOR", uv)
    return ob


MOBILE = {}


def phone(model, rng_seed=9):
    """Shell layers on a decimated surface + alpha cards sampled from the strand groom."""
    if not MOBILE:
        for k in ("skin", "shell", "card"):
            MOBILE[k] = toon_material("m_" + k, k)
    rng = np.random.default_rng(rng_seed)
    P, C, R = model["groom"].arrays()
    spec = model["spec"]
    tree = KDTree(len(P))
    for i, p in enumerate(P[:, 0]):
        tree.insert(p, i)
    tree.balance()
    objs, ntri = [], 0
    LAYERS = 16
    for src in [model["body"]] + [o for o in model["extra"] if o.data.materials[0] == M_SKIN]:
        dup = src.copy()
        dup.data = src.data.copy()
        scene.collection.objects.link(dup)
        m = dup.modifiers.new("d", "DECIMATE")
        src.data.calc_loop_triangles()
        m.ratio = min(1.0, (3200 if src is model["body"] else 250) / max(len(src.data.loop_triangles), 1))
        bpy.context.view_layer.objects.active = dup
        bpy.ops.object.modifier_apply(modifier="d")
        Q, N, T = tris_of(dup)
        bpy.data.objects.remove(dup)
        near = np.array([tree.find(q)[1] for q in Q])
        # coat length and groom direction come from the nearest strand
        vec = P[near, -1] - P[near, 0]
        ln = np.linalg.norm(vec, axis=1)
        height = np.minimum((vec * N).sum(1).clip(0.004) + 0.36 * ln, 0.066)
        ew, eh = spec["eyes"][2:]
        for hit, look, right, up in model["eyeframes"]:
            d = Q - hit
            r = np.sqrt((d @ right / ew) ** 2 + (d @ up / eh) ** 2)
            height *= np.where(np.abs(d @ look) < 0.06, ramp(1.05, 2.0, r), 1.0)
        along = (vec - N * (vec * N).sum(1)[:, None]) * ramp(0.002, 0.02, height)[:, None]
        col = C[near, K // 2]
        verts, faces, cols, nrms, lay = [], [], [], [], []
        for k in range(LAYERS + 1):
            u = k / LAYERS
            V_ = Q + N * (height * u)[:, None] + along * (0.75 * u * u)
            V_[:, 2] = np.maximum(V_[:, 2], 0.001)
            faces.extend((T + k * len(Q)).tolist())
            verts.append(V_)
            cols.append(col)
            nrms.append(N)
            lay.append(np.full(len(Q), u))
        ob = toon_mesh("shells", np.concatenate(verts), faces, MOBILE["shell"], np.concatenate(cols),
                       np.concatenate(nrms), np.concatenate(lay))
        objs.append(ob)
        ntri += len(faces)
    # alpha cards: one strip of 4 segments per chosen lock
    ncard = min(5200, len(P))
    # spend more cards on what makes the silhouette: long strands and coloured locks
    weight = 1.0 + 9.0 * (np.abs(C[:, -3] - WHITE).max(1) > 0.15) + 3.0 * (
        np.linalg.norm(P[:, -1] - P[:, 0], axis=1) > 1.35 * spec["fur"])
    ew, eh = spec["eyes"][2:]
    for hit, look, right, up in model["eyeframes"]:
        d = P - hit
        inside = ((d @ right / (ew * 1.35)) ** 2 + (d @ up / (eh * 1.35)) ** 2 < 1) & (np.abs(d @ look) < 0.07)
        weight[inside.any(1)] = 0
    pick = rng.choice(len(P), ncard, replace=False, p=weight / weight.sum())
    seg = [0, 1, 2, 3, 4, 5, 6, 7, 8]
    G = P[pick][:, seg]
    center = np.array(model["body"].data.vertices[0].co) * 0 + np.array((0, 0.01, 0.17))
    out = unit(G[:, 0] - center)
    tan = unit(G[:, -1] - G[:, 0])
    side = unit(np.cross(tan, out))
    wid = np.array((0.0070, 0.0074, 0.0072, 0.0068, 0.0060, 0.0052, 0.0044, 0.0035, 0.0026))
    accent = np.abs(C[pick][:, -3] - WHITE).max(1) > 0.15
    wd = wid[None, :] * np.where(accent, 0.7, 1.0)[:, None]
    V_ = np.stack((G - side[:, None, :] * wd[:, :, None], G + side[:, None, :] * wd[:, :, None]), 2)
    V_[..., 2] = np.maximum(V_[..., 2], 0.001)
    u = np.zeros((ncard, len(seg), 2, 3))
    u[..., 1, 0] = 1
    u[..., 1] = np.linspace(0, 1, len(seg))[None, :, None]
    faces = []
    for i in range(ncard):
        for s in range(len(seg) - 1):
            a = i * len(seg) * 2 + s * 2
            faces.append([a, a + 1, a + 3, a + 2])
    ob = toon_mesh("cards", V_.reshape(-1, 3), faces, MOBILE["card"],
                   np.repeat(C[pick][:, seg], 2, axis=1).reshape(-1, 3),
                   np.repeat(out, len(seg) * 2, axis=0), np.tile(np.repeat(np.linspace(0.45, 1, len(seg)), 2), ncard),
                   u.reshape(-1, 3))
    objs.append(ob)
    ntri += 2 * len(faces)
    print("PHONE_TRIS", ntri, flush=True)
    return objs


def set_sun(vec):
    for k in ("skin", "shell", "card"):
        if k in MOBILE:
            n = MOBILE[k].node_tree.nodes["sun"]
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
    rng = nt.nodes.new("ShaderNodeMapRange")
    rng.inputs[1].default_value, rng.inputs[2].default_value = -0.35, 0.45
    nt.links.new(sep.outputs[2], rng.inputs[0])
    cr = nt.nodes.new("ShaderNodeValToRGB")
    el = cr.color_ramp.elements
    el[0].position, el[0].color = 0.0, (*lin("93A8B8"), 1)
    el[1].position, el[1].color = 1.0, (*lin("4E7FB8"), 1)
    m = cr.color_ramp.elements.new(0.5)
    m.color = (*lin("B4D0E6"), 1)
    nt.links.new(rng.outputs[0], cr.inputs[0])
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 0.85
    nt.links.new(cr.outputs[0], bg.inputs["Color"])
    out = nt.nodes.new("ShaderNodeOutputWorld")
    nt.links.new(bg.outputs[0], out.inputs[0])

    gm = principled("ground", lin("6F9160"), 1.0)
    gt = gm.node_tree
    b = gt.nodes["Principled BSDF"]
    geo = gt.nodes.new("ShaderNodeNewGeometry")
    ln_ = gt.nodes.new("ShaderNodeVectorMath")
    ln_.operation = "LENGTH"
    gt.links.new(geo.outputs["Position"], ln_.inputs[0])
    far = gt.nodes.new("ShaderNodeMapRange")
    far.inputs[1].default_value, far.inputs[2].default_value = 1.2, 14.0
    gt.links.new(ln_.outputs["Value"], far.inputs[0])
    noise = gt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 9.0
    gt.links.new(geo.outputs["Position"], noise.inputs["Vector"])
    patch = gt.nodes.new("ShaderNodeMix")
    patch.data_type = "RGBA"
    patch.inputs[6].default_value = (*lin("5F8452"), 1)
    patch.inputs[7].default_value = (*lin("7C9C66"), 1)
    gt.links.new(noise.outputs["Fac"], patch.inputs[0])
    gt.links.new(patch.outputs[2], b.inputs["Base Color"])
    haze = gt.nodes.new("ShaderNodeEmission")
    haze.inputs["Color"].default_value = (*lin("B4D0E6"), 1)
    haze.inputs["Strength"].default_value = 0.85
    ms = gt.nodes.new("ShaderNodeMixShader")
    gt.links.new(far.outputs[0], ms.inputs[0])
    gt.links.new(b.outputs[0], ms.inputs[1])
    gt.links.new(haze.outputs[0], ms.inputs[2])
    gt.links.new(ms.outputs[0], gt.nodes["Material Output"].inputs[0])
    ground = mesh_object("ground", [(-200, -200, 0), (200, -200, 0), (200, 200, 0), (-200, 200, 0)], [[0, 1, 2, 3]],
                         gm, smooth=False)
    suns = []
    for name, energy, color, angle in (("key", 2.6, (1.0, 0.91, 0.78), 25), ("fill", 0.55, (0.75, 0.83, 1.0), 60),
                                       ("rim", 2.4, (0.86, 0.90, 1.0), 12)):
        d = bpy.data.lights.new(name, "SUN")
        d.energy, d.color, d.angle = energy, color, math.radians(angle)
        o = bpy.data.objects.new(name, d)
        scene.collection.objects.link(o)
        suns.append(o)
    cam_data = bpy.data.cameras.new("cam")
    cam_data.lens, cam_data.sensor_width = 135, 36
    cam = bpy.data.objects.new("cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam
    return cam, suns, ground


def direction(az, el):
    a, e = math.radians(az), math.radians(el)
    return Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))


def aim(cam, suns, az, width, target, el=9):
    d = direction(az, el)
    dist = width / 36 * 135
    cam.location = Vector(target) + d * dist
    cam.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    for o, (da, e) in zip(suns, ((-38, 42), (55, 15), (155, 38))):
        v = direction(az + da, e)
        o.rotation_euler = v.to_track_quat("Z", "Y").to_euler()
    set_sun(direction(az - 38, 42))


def setup_render(w, h, samples):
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
    c.use_denoising = True
    c.denoiser = "OPENIMAGEDENOISE"
    c.denoising_use_gpu = True
    c.max_bounces = 24
    c.diffuse_bounces = 8
    c.glossy_bounces = 16
    c.transmission_bounces = 24
    c.transparent_max_bounces = 96
    scene.cycles_curves.shape = "RIBBONS"
    scene.cycles_curves.subdivisions = 2
    scene.render.use_persistent_data = True
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = -0.12
    scene.render.resolution_x, scene.render.resolution_y = w, h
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
        elif data is not None:
            bpy.data.hair_curves.remove(data)


AZ = {"face": 0, "trois-quarts": 38, "profil": 90, "dos": 180}
FRAME_W, TARGET = 0.86, (0, 0.035, 0.232)


# =============================================================== animation
def pose(t):
    """Body motion: rest in the breeze, two hops, then a quick shake. Returns (R, T, squash)."""
    z = yaw = y = 0.0
    sq = 1.0 + 0.012 * math.sin(2 * math.pi * 0.9 * t)
    for t0 in (0.85, 1.55):
        u = (t - t0) / 0.48
        if 0 <= u <= 1:
            z = 0.085 * 4 * u * (1 - u)
            sq = 1 + 0.10 * math.sin(math.pi * u)
        for edge in (t0 - 0.05, t0 + 0.52):
            sq -= 0.13 * math.exp(-((t - edge) / 0.055) ** 2)
    if t > 2.5:
        env = math.exp(-((t - 2.95) / 0.28) ** 2)
        yaw = math.radians(19) * env * math.sin(2 * math.pi * 4.2 * (t - 2.5))
    R = np.array(Matrix.Rotation(yaw, 3, "Z"))
    S = np.diag((1 / math.sqrt(sq), 1 / math.sqrt(sq), sq))
    return R @ S, np.array((0, y, z))


class Springs:
    """One damped spring per cluster of strands, driven by body acceleration and gusting wind."""

    def __init__(self, P, rng, n=900):
        gi = rng.choice(len(P), n, replace=False)
        self.anchor = P[gi, K // 2].copy()
        self.tree = KDTree(n)
        for j, p in enumerate(self.anchor):
            self.tree.insert(p, j)
        self.tree.balance()
        self.x = np.zeros((n, 3))
        self.v = np.zeros((n, 3))
        self.prev = None
        self.prev2 = None
        self.freq = 2 * math.pi * rng.uniform(2.3, 3.4, (n, 1))

    def owner(self, pts):
        return np.array([self.tree.find(p)[1] for p in pts])

    def step(self, t, R, T):
        w = self.anchor @ R.T + T
        if self.prev is None:
            self.prev = self.prev2 = w
        dt = 1 / FPS
        acc = (w - 2 * self.prev + self.prev2) / dt ** 2
        self.prev2, self.prev = self.prev, w
        gust = 0.35 + 0.65 * max(0, math.sin(2 * math.pi * 0.55 * t + 0.4)) ** 2
        ripple = np.sin(2 * math.pi * 1.9 * t - w[:, 0] * 17 - w[:, 1] * 9 + w[:, 2] * 11)
        wind = np.array((1.0, 0.25, 0.0)) * (gust * (0.75 + 0.45 * ripple))[:, None] * 12.5
        wind[:, 2] += 1.3 * gust * np.sin(2 * math.pi * 2.7 * t - w[:, 0] * 23)
        force = wind - acc * 1.2
        for _ in range(8):
            h = dt / 8
            a = force - self.freq ** 2 * self.x - 2 * 0.16 * self.freq * self.v
            self.v += a * h
            self.x += self.v * h
        m = np.linalg.norm(self.x, axis=1, keepdims=True)
        return self.x * np.minimum(1, 0.060 / np.maximum(m, 1e-9))


def bend(P, seg, offset):
    """Offset growing towards the tip, segment lengths preserved (follow the leader)."""
    t = (np.linspace(0, 1, K) ** 1.6)[None, :, None]
    Q = P + offset[:, None, :] * t
    for i in range(1, K):
        d = unit(Q[:, i] - Q[:, i - 1])
        Q[:, i] = Q[:, i - 1] + d * seg[:, i - 1, None]
        Q[:, i, 2] = np.maximum(Q[:, i, 2], 0.0015)
    return Q


def animate(idx, spec, cam, suns, ground):
    model = build(idx, spec)
    P, C, R = model["groom"].arrays()
    seg = np.linalg.norm(np.diff(P, axis=1), axis=2)
    ln = seg.sum(1)
    rng = np.random.default_rng(1)
    sp = Springs(P, rng)
    own = sp.owner(P[:, 0])
    stiff = np.clip(ln / 0.055, 0.2, 2.2)[:, None]
    hair = hair_object(P, C, R)
    mobile = phone(model)
    solid = [model["body"]] + model["extra"] + model["eyes"]
    rest = {o.name: np.array([v.co for v in o.data.vertices]) for o in solid + mobile}
    mown = {}
    for o in mobile:
        r = rest[o.name]
        layer = np.zeros(len(r), np.float32)
        o.data.attributes["layer"].data.foreach_get("value", layer)
        mown[o.name] = (sp.owner(r), (layer.astype(float) ** 1.6)[:, None])
    eyeset = {o.name for o in model["eyes"]}
    eyec = [e[0] for e in model["eyeframes"]]
    out = os.path.join(args.out, f"video{idx:02d}")
    os.makedirs(out, exist_ok=True)
    aim(cam, suns, 32, FRAME_W * 1.12, (0, 0.04, 0.285))
    for f in range(-12, args.frames):          # 12 frames of pre-roll to settle the springs
        t = f / FPS
        Rm, T = pose(max(t, 0))
        off = sp.step(t, Rm, T)
        if f < 0:
            continue
        a_path = os.path.join(out, f"c_{f:04d}.png")
        b_path = os.path.join(out, f"m_{f:04d}.png")
        if os.path.exists(a_path) and os.path.exists(b_path):
            continue
        blink = 1 - 0.93 * math.exp(-((t - 2.22) / 0.055) ** 2)
        for o in solid:
            r = rest[o.name].copy()
            if o.name in eyeset:
                for c in eyec:
                    m = np.linalg.norm(r - c, axis=1) < 0.05
                    r[m, 2] = c[2] + (r[m, 2] - c[2]) * blink
            o.data.vertices.foreach_set("co", (r @ Rm.T + T).astype(np.float32).ravel())
            o.data.update()
        Pw = P @ Rm.T + T
        Q = bend(Pw, seg, off[own] * stiff)
        hair.data.attributes["position"].data.foreach_set("vector", Q.astype(np.float32).ravel())
        hair.data.update_tag()
        for o in mobile:
            ow, lay = mown[o.name]
            V_ = rest[o.name] @ Rm.T + T + off[ow] * lay * 0.9
            V_[:, 2] = np.maximum(V_[:, 2], 0.001)
            o.data.vertices.foreach_set("co", V_.astype(np.float32).ravel())
            o.data.update()
        hair.hide_render = False
        for o in solid:
            o.hide_render = False
        for o in mobile:
            o.hide_render = True
        scene.cycles.samples, scene.cycles.use_denoising = args.samples, True
        render(a_path)
        hair.hide_render = True
        model["body"].hide_render = True
        for o in model["extra"]:
            o.hide_render = o.data.materials[0] == M_SKIN
        for o in mobile:
            o.hide_render = False
        scene.cycles.samples, scene.cycles.use_denoising = 24, False
        render(b_path)
    clear(solid + mobile + [hair])


def main():
    cam, suns, ground = setup_stage()
    only = [int(x) for x in args.only.split(",") if x] or list(range(1, len(VARIANTS) + 1))
    if args.mode == "video":
        setup_render(720, 720, args.samples)
    else:
        setup_render(1200, 1000, args.samples)
    for idx in only:
        spec = VARIANTS[idx - 1]
        t0 = time.time()
        if args.mode == "video":
            animate(idx, spec, cam, suns, ground)
            continue
        model = build(idx, spec)
        P, C, R = model["groom"].arrays()
        print("BUILT", idx, spec["name"], "strands", len(P), round(time.time() - t0, 1), "s", flush=True)
        if args.mode == "stills":
            objs = [hair_object(P, C, R)]
        else:
            objs = phone(model)
            model["body"].hide_render = True
            for o in model["extra"]:
                o.hide_render = o.data.materials[0] == M_SKIN
            scene.cycles.samples, scene.cycles.use_denoising = 32, False
        for view in args.views.split(","):
            path = os.path.join(args.out, f"{'c' if args.mode == 'stills' else 'm'}{idx:02d}_{view}.png")
            if os.path.exists(path):
                continue
            aim(cam, suns, AZ[view], FRAME_W, TARGET)
            render(path)
        clear(objs + [model["body"]] + model["extra"] + model["eyes"])
    with open(os.path.join(args.out, "variants.tsv"), "w") as fh:
        for i, v in enumerate(VARIANTS, 1):
            fh.write(f"{i}\t{v['name']}\t{v['note']}\n")
    print("DONE", flush=True)


main()
