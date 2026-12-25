"""Pompli v8: wide flat soles, flattened pill arms, ball of light high in the body, graded coat, reactions.

    blender -b --factory-startup --python-exit-code 1 -P pompli_v9.py -- --out DIR --mode MODE [options]
mode: clay (bare shape and silhouettes) | still | react | mouths | phone | anim
"""
import argparse
import json
import math
import os
import sys
import time

import bpy
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pompli_v10_anim as anim  # noqa: E402
import pompli_v9_shape as sh  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--mode", default="still")
ap.add_argument("--variants", default="2")
ap.add_argument("--views", default="face,profil,trois-quarts,dos")
ap.add_argument("--envs", default="jour,soir")
ap.add_argument("--clips", default="")
ap.add_argument("--res", type=int, default=1000)
ap.add_argument("--samples", type=int, default=64)
ap.add_argument("--tag", default="")
ap.add_argument("--set", default="")
ap.add_argument("--every", type=int, default=1)      # test runs: render one frame in N
args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
os.makedirs(args.out, exist_ok=True)
S = sh.BODY
K = 7
FPS = anim.FPS

G = dict(
    fur=0.050, under=0.34, n_long=15000, n_under=80000, r_long=0.00040, r_under=0.00026,
    spacing=0.026, tight=0.54,
    stand=0.375, comb=0.86, wild=0.16, swirl=0.07, fray=0.13, bend=0.38,
    face=0.70, eye_len=0.54, mouth_len=0.88,
    exposure=0.0, dusk_exposure=0.0, dusk_gain=1.08,
    glow=1.13, glow_floor=0.13, glow_core=0.44, glow_fall=0.20, glow_rim=0.70, sig_core=0.170, sig_fall=0.27, face_dim=0.30, arm_gain=1.45, low_boost=0.0,
    tall=1.45, heart=0.22, sig_heart=0.150,
    arm_fur=0.032, len_var=0.23, hue_var=0.045, patch=0.20, grad_low=0.69, grad_high=0.975,
)
for kv in filter(None, args.set.split(",")):
    k, v = kv.split("=")
    G[k] = type(G[k])(float(v))

# two variants, ONE difference: the cross-section of the arm (half thickness towards body / away, x radius)
VARIANTS = {2: dict(mouth="sourire", arms="longs", flat=(1.00, 1.00))}   # v9: the round arm only


def lin(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return np.array([x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c])


WHITE = np.array((0.905, 0.892, 0.882))
PINK = lin("FF86AA")
WARM = (1.0, 0.68, 0.32)          # light at the heart
EDGE = (1.0, 0.80, 0.62)          # v9: warm to the ends too (v8 cool edge made the middle read as a patch)


def ramp(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


unit = sh.unit

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def link(name, data):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    return ob


def mesh_object(name, verts, faces, mat=None, smooth=True, col=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(np.asarray(verts).tolist(), [], faces if isinstance(faces, list) else faces.tolist())
    if smooth:
        me.shade_smooth()
    if mat:
        me.materials.append(mat)
    if col is not None:
        a = me.attributes.new("col", "FLOAT_COLOR", "POINT")
        a.data.foreach_set("color", np.c_[col, np.ones((len(col), 4 - col.shape[1]))].astype(np.float32).ravel())
    return link(name, me)


def set_co(ob, V):
    ob.data.vertices.foreach_set("co", np.asarray(V, np.float32).ravel())
    ob.data.update()


# ------------------------------------------------------------------ inner light (same formula in the engine)
def glow_group():
    """E = I * (floor + core*exp(-(b/sc)^2) + fall*exp(-(d/sf)^2)).
    b: distance from the light centre to the view ray (a soft ball seen through the body), d: distance to it."""
    g = bpy.data.node_groups.new("glow", "ShaderNodeTree")
    g.interface.new_socket("Color", in_out="OUTPUT", socket_type="NodeSocketColor")
    g.interface.new_socket("Strength", in_out="OUTPUT", socket_type="NodeSocketFloat")
    N, L = g.nodes, g.links.new

    def val(name, v):
        n = N.new("ShaderNodeValue")
        n.name = name
        n.outputs[0].default_value = v
        return n.outputs[0]

    def m(op, a, b=None):
        n = N.new("ShaderNodeMath")
        n.operation = op
        for i, x in enumerate((a, b)):
            if x is None:
                continue
            if isinstance(x, (int, float)):
                n.inputs[i].default_value = x
            else:
                L(x, n.inputs[i])
        return n.outputs[0]

    def vm(op, a, b=None, scale=None):
        n = N.new("ShaderNodeVectorMath")
        n.operation = op
        L(a, n.inputs[0])
        if b is not None:
            L(b, n.inputs[1])
        if scale is not None:
            L(scale, n.inputs[3])
        return n.outputs["Value"] if op in ("DOT_PRODUCT", "LENGTH") else n.outputs[0]

    geo = N.new("ShaderNodeNewGeometry")
    c = N.new("ShaderNodeCombineXYZ")
    c.name = "centre"
    for i, x in enumerate(sh.LIGHT_CENTRE):
        c.inputs[i].default_value = x
    rel = vm("SUBTRACT", geo.outputs["Position"], c.outputs[0])
    v = geo.outputs["Incoming"]
    perp = vm("SUBTRACT", rel, vm("SCALE", v, scale=vm("DOT_PRODUCT", rel, v)))

    def gauss(length, sigma, power=2.0):
        q = m("DIVIDE", length, sigma)
        return m("POWER", math.e, m("MULTIPLY", m("POWER", q, power), -1.0))

    sq_ = N.new("ShaderNodeCombineXYZ")
    for i, x in enumerate((1.0, 1.0, 1.0 / G["tall"])):
        sq_.inputs[i].default_value = x
    rel_e = vm("MULTIPLY", rel, sq_.outputs[0])
    v_e = vm("NORMALIZE", vm("MULTIPLY", v, sq_.outputs[0]))
    perp = vm("SUBTRACT", rel_e, vm("SCALE", v_e, scale=vm("DOT_PRODUCT", rel_e, v_e)))
    core = gauss(vm("LENGTH", perp), val("sig_core", G["sig_core"]), 2.0)
    fall = gauss(vm("LENGTH", rel), val("sig_fall", G["sig_fall"]))
    e = m("ADD", val("floor", G["glow_floor"]), m("MULTIPLY", core, val("k_core", G["glow_core"])))
    e = m("ADD", e, m("MULTIPLY", fall, val("k_fall", G["glow_fall"])))
    # light coming through: the outline glows where it is close to the ball (surface normal carried per vertex)
    na = N.new("ShaderNodeAttribute")
    na.attribute_name = "nrm"
    edge = m("SUBTRACT", 1.0, m("ABSOLUTE", vm("DOT_PRODUCT", na.outputs["Vector"], v)))
    rim = m("MULTIPLY", m("POWER", edge, 2.2), gauss(vm("LENGTH", rel), val("sig_rim", 0.25), 4.0))
    e = m("ADD", e, m("MULTIPLY", rim, val("k_rim", G["glow_rim"])))
    # v9: the darker low coat gets a little more light, so the glow reads even from top to bottom
    sep = N.new("ShaderNodeSeparateXYZ")
    L(rel, sep.inputs[0])
    k_z = m("MINIMUM", m("MAXIMUM", m("SUBTRACT", 1.0, m("MULTIPLY", sep.outputs[2], G["low_boost"] / 0.2)), 0.72), 1.0 + G["low_boost"])
    e = m("MULTIPLY", e, k_z)
    out = N.new("NodeGroupOutput")
    L(m("MULTIPLY", e, val("I", 0.6)), out.inputs["Strength"])
    mix = N.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    mix.name = "tint"
    L(core, mix.inputs[0])
    mix.inputs[6].default_value = (*EDGE, 1)
    mix.inputs[7].default_value = (*WARM, 1)
    mix2 = N.new("ShaderNodeMix")
    mix2.data_type = "RGBA"
    L(m("MINIMUM", m("MULTIPLY", rim, 2.0), 1.0), mix2.inputs[0])
    L(mix.outputs[2], mix2.inputs[6])
    mix2.inputs[7].default_value = (1.0, 0.66, 0.34, 1)
    heart = gauss(vm("LENGTH", perp), val("sig_heart", G["sig_heart"]))
    mix3 = N.new("ShaderNodeMix")
    mix3.data_type = "RGBA"
    L(m("MULTIPLY", heart, G["heart"]), mix3.inputs[0])
    L(mix2.outputs[2], mix3.inputs[6])
    mix3.inputs[7].default_value = (1.0, 0.90, 0.66, 1)
    L(mix3.outputs[2], out.inputs["Color"])
    return g


GLOW = glow_group()


def set_light(I, dz=0.0, sigma=1.0, warm=WARM, lift=(0.0, 0.0, 0.0)):
    n = GLOW.nodes
    n["I"].outputs[0].default_value = I
    c = sh.LIGHT_CENTRE + np.array(lift) + (0, 0, dz)
    for i in range(3):
        n["centre"].inputs[i].default_value = c[i]
    n["sig_core"].outputs[0].default_value = G["sig_core"] * sigma
    n["sig_fall"].outputs[0].default_value = G["sig_fall"] * sigma
    n["tint"].inputs[7].default_value = (*warm, 1)


def body_material(name, hair):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    L = nt.links.new
    att = nt.nodes.new("ShaderNodeAttribute")
    att.attribute_name = "col"
    col = att.outputs["Color"]

    def bsdf(kind, **kw):
        n = nt.nodes.new(kind)
        L(col, n.inputs["Color"])
        return n

    def mix(a, b, f):
        n = nt.nodes.new("ShaderNodeMixShader")
        n.inputs[0].default_value = f
        L(a, n.inputs[1])
        L(b, n.inputs[2])
        return n.outputs[0]

    d = bsdf("ShaderNodeBsdfDiffuse")
    if hair:
        h = nt.nodes.new("ShaderNodeBsdfHairPrincipled")
        h.model = "CHIANG"
        h.parametrization = "COLOR"
        L(col, h.inputs["Color"])
        h.inputs["Roughness"].default_value = 0.36
        h.inputs["Radial Roughness"].default_value = 0.65
        h.inputs["Coat"].default_value = 0.0
        body = mix(mix(h.outputs[0], d.outputs[0], 0.36), bsdf("ShaderNodeBsdfTranslucent").outputs[0], 0.12)
    else:
        body = d.outputs[0]
    gl = nt.nodes.new("ShaderNodeGroup")
    gl.node_tree = GLOW
    tint = nt.nodes.new("ShaderNodeVectorMath")
    tint.operation = "MULTIPLY"
    L(col, tint.inputs[0])
    L(gl.outputs["Color"], tint.inputs[1])
    e = nt.nodes.new("ShaderNodeEmission")
    L(tint.outputs[0], e.inputs["Color"])
    k = nt.nodes.new("ShaderNodeMath")
    k.operation = "MULTIPLY"
    L(gl.outputs["Strength"], k.inputs[0])
    L(att.outputs[3], k.inputs[1])            # alpha: tips keep a little more light than roots
    lp = nt.nodes.new("ShaderNodeLightPath")  # camera only: the engine computes it per vertex, without bounces
    k2 = nt.nodes.new("ShaderNodeMath")
    k2.operation = "MULTIPLY"
    L(k.outputs[0], k2.inputs[0])
    L(lp.outputs["Is Camera Ray"], k2.inputs[1])
    L(k2.outputs[0], e.inputs["Strength"])
    add = nt.nodes.new("ShaderNodeAddShader")
    L(body, add.inputs[0])
    L(e.outputs[0], add.inputs[1])
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    L(add.outputs[0], o.inputs[0])
    return m


def principled(name, color, rough=0.5, coat=0.0, spec=0.5, emit=0.0, emit_color=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = 0.03
    b.inputs["Specular IOR Level"].default_value = spec
    if emit:
        b.inputs["Emission Color"].default_value = (*(emit_color if emit_color is not None else color), 1)
        b.inputs["Emission Strength"].default_value = emit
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


M_HAIR = body_material("hair", True)
M_SKIN = body_material("skin", False)
M_CLAY = principled("clay", lin("C9B9AC"), 0.8, spec=0.2)
M_EYE = principled("eye", lin("0C0812"), 0.07, coat=0.35, spec=0.18)
M_GLINT = emission("glint", (1, 1, 1), 1.5)
M_LIP = principled("lip", lin("3A0F1E"), 0.5, spec=0.15)
M_TONGUE = principled("tongue", lin("F0708C"), 0.5, spec=0.2, emit=0.22)
M_BLACK = emission("black", (0, 0, 0), 1.0)


# ------------------------------------------------------------------ character
def body_mesh():
    V, Q = sh.surface_nets(S, 0.0038)
    for _ in range(3):
        acc, cnt = np.zeros_like(V), np.zeros(len(V))
        for i in range(4):
            np.add.at(acc, Q[:, i], V[Q[:, (i + 1) % 4]] + V[Q[:, i - 1]])
            np.add.at(cnt, Q[:, i], 2)
        V = V + 0.5 * (acc / cnt[:, None] - V)
    V[:, 2] = np.maximum(V[:, 2], 0.0015)
    return V, Q


def sample(V, Q, n, rng):
    T = np.concatenate((Q[:, (0, 1, 2)], Q[:, (0, 2, 3)]))
    a = np.linalg.norm(np.cross(V[T[:, 1]] - V[T[:, 0]], V[T[:, 2]] - V[T[:, 0]]), axis=1)
    pick = T[rng.choice(len(T), n, p=a / a.sum())]
    r1, r2 = np.sqrt(rng.random(n)), rng.random(n)
    w = np.stack((1 - r1, r1 * (1 - r2), r1 * r2), 1)[:, :, None]
    return (V[pick] * w).sum(1)


def poisson(root, spacing, rng):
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


def features():
    """Eyes and mouth: centre, look, right, up, half width, half height (hair must not cross them)."""
    out = []
    for side in (-1, 1):
        o = np.array([(side * S["eyex"], -0.45, S["eyez"])])
        hit = sh.march(o, np.array((0.0, 1.0, 0.0)), S, 200)[1][0]
        n = sh.normal(hit[None], S)[0]
        look = unit(n * 0.45 + np.array((0, -0.55, 0)))
        a = unit(np.cross((0, 0, 1), look))
        a = a if a[0] > 0 else -a
        up = unit(np.cross(look, a))
        out.append((hit, look, a, up if up[2] > 0 else -up, S["eyew"], S["eyeh"]))
    c = sh.on_face(np.array([(0.0, -0.0048)]), 0.0)[0]
    n = sh.normal(c[None], S)[0]
    up = unit(np.array((0, 0, 1.0)) - n * n[2])
    out.append((c, n, np.array((1.0, 0, 0)), up, 0.0265, 0.0185))
    return out


FEAT = features()


def radius_to(P, f):
    c, look, a, up, w, h = f
    v = P - c
    r = np.hypot(v @ a / w, v @ up / h)
    r[np.linalg.norm(v, axis=1) > 0.09] = 99
    return r


def face_weight(P, N):
    d = np.hypot(P[:, 0] / 0.135, (P[:, 2] - S["eyez"] + 0.022) / 0.095)
    return (1 - ramp(0.45, 1.55, d)) * (1 - ramp(-0.55, 0.0, N[:, 1]))


def lengths(P, N):
    fur = G["fur"]
    L = fur * (1 - (1 - G["face"]) * face_weight(P, N))
    for i, f in enumerate(FEAT):
        e = 1 - ramp(1.05, 2.8 if i < 2 else 2.1, radius_to(P, f))
        L = L * (1 - e) + np.minimum(L, G["eye_len" if i < 2 else "mouth_len"] * fur) * e
    L *= 1 - 0.30 * ramp(0.35, 0.95, -N[:, 2])
    L *= 1 - 0.14 * ramp(S["top"] - 0.09, S["top"], P[:, 2])
    inner = (1 - ramp(0.02, 0.085, np.abs(P[:, 0]))) * (1 - ramp(0.075, 0.14, P[:, 2]))
    L *= 1 - 0.40 * inner                                        # the arch between the legs stays readable
    for side in (-1, 1):                                         # a shallow parting so each resting arm reads
        a, d = sh.shoulder(side), sh.rest_axis(side)
        u = np.clip((P - a) @ d, 0.050, 0.11)
        L *= 1 - 0.28 * (1 - ramp(0.022, 0.058, np.linalg.norm(P - (a + d * u[:, None]), axis=1)))
    x, y, z = P.T
    patch = np.sin(47 * x + 31 * z + 1.7) * np.sin(43 * y - 29 * z + 0.4) + 0.6 * np.sin(71 * z + 59 * x - 37 * y)
    L *= 1 + G["patch"] * patch * (1 - face_weight(P, N))
    return L * (0.12 + 0.88 * ramp(0.004, 0.065, P[:, 2]))


def direction(P, N, rnd):
    """Brushed along the skin: down and away from the face, with one gentle turn around the body."""
    face_c = np.array((0.0, FEAT[0][0][1], S["eyez"] - 0.018))
    away = unit((P - face_c) * np.array((1.0, 0.45, 1.0)))
    r = np.maximum(np.hypot(P[:, 0], P[:, 1]), 1e-6)
    turn = np.stack((-P[:, 1] / r, P[:, 0] / r, 0 * r), 1)
    fw = face_weight(P, N)[:, None]
    flow = away * (0.45 + 0.75 * fw) + np.array((0.0, 0.05, -0.85)) * (1 - 0.6 * fw) + turn * 0.62 * (1 - fw)
    t = unit(flow - N * (flow * N).sum(1)[:, None])
    x, y, z = P.T
    swirl = np.stack((np.sin(41 * y + 23 * z + 1.3) + np.sin(29 * z - 37 * x),
                      np.sin(33 * z + 31 * x + 4.0) + np.sin(27 * x - 43 * z + 2),
                      np.sin(39 * x + 25 * y + 2.2) + np.sin(35 * y - 31 * x)), 1) * 0.5
    d = t * G["comb"] + N * G["stand"] + swirl * G["swirl"] + rnd * G["wild"]
    for i, f in enumerate(FEAT):
        c, look = f[0], f[1]
        v = P - c
        w = (1 - ramp(1.0, 2.3 if i < 2 else 1.6, radius_to(P, f)))[:, None]     # the coat opens around eyes and mouth
        d = d * (1 - w) + (unit(v - look * (v @ look)[:, None]) * 0.9 + N * 0.3) * w
    d = unit(d)
    dn = (d * N).sum(1)
    d += N * np.maximum(0.09 - dn, 0)[:, None]
    return unit(d)


def covers_feature(P):
    """True for strands that would pass in front of an eye or the mouth, from the front or three quarters."""
    bad = np.zeros(len(P), bool)
    dirs = [np.array((math.sin(a), -math.cos(a), 0.0)) for a in (0.0, 0.6, -0.6)]
    for i, (c, look, a, up, w, h) in enumerate(FEAT):
        v = P - c
        near = np.linalg.norm(v, axis=2) < 0.095
        for d in dirs + [look]:
            if i < 2 and d[0] * c[0] < -1e-3 and abs(d[0]) > 0.3:
                continue                                          # that eye is turned away in this view
            right = unit(np.cross((0, 0, 1.0), d))
            upd = np.cross(d, right)
            u, q = v @ right / (w * 1.06), v @ upd / (h * 1.06)
            bad |= ((u * u + q * q < 1.0) & (v @ d > -0.003) & near).any(1)
        if i < 2:
            side = 1.0 if c[0] > 0 else -1.0
            bad |= ((((v[..., 1] - 0.003) / w) ** 2 + (v[..., 2] / h) ** 2 < 0.55)
                    & (v[..., 0] * side > 0.004) & (v[..., 0] * side < 0.08)).any(1)
    return bad


def blush(P):
    """0..1 cheek dye, computed on |x|: both cheeks are identical."""
    c = FEAT[1][0] + np.array((S["eyew"] + 0.014, 0.0, -S["eyeh"] - 0.006))
    q = P.copy()
    q[:, 0] = np.abs(q[:, 0])
    dist = np.linalg.norm((q - c) * (1, 0.45, 1.4), axis=1)
    return 1 - ramp(0.008, 0.029, dist)


def eye_shade(P):
    """Soft socket shade: the eyes sit in the coat rather than on it."""
    out = np.ones(len(P))
    for i, f in enumerate(FEAT):
        out *= 1 - (0.22 if i < 2 else 0.03) * (1 - ramp(1.0, 1.75 if i < 2 else 1.3, radius_to(P, f)))
    return out


def gradient(z):
    """Vertical shade of the coat (multiplier on WHITE): a little darker and warmer low, whiter high."""
    k = ramp(0.04, 0.42, z)[:, None]
    low = G["grad_low"] * np.array((1.02, 0.985, 0.975))
    return low + (G["grad_high"] * np.array((1.0, 1.0, 1.005)) - low) * k


def clump_hue(o, n_clumps, rng):
    """Per clump tint: cream, cool white or rosy beige."""
    tones = np.array(((1.0, 0.975, 0.93), (0.965, 0.985, 1.02), (1.01, 0.95, 0.945), (1.0, 1.0, 1.0)))
    t = tones[rng.integers(0, 4, n_clumps)]
    t = 1 + (t - 1) * (G["hue_var"] / 0.035) + rng.normal(0, G["hue_var"], (n_clumps, 1))
    return t[o]


def tint_blush(C, weight, amount):
    out = C.copy()
    out[:, :, :3] += (PINK - out[:, :, :3]) * np.clip(0.62 * amount * weight, 0, 0.9)[:, None, None]
    return out


def strand_colour(n, long_, rng):
    u = np.linspace(0, 1, K)[None, :, None]
    root_c = np.array((0.79, 0.75, 0.735)) if long_ else np.array((0.91, 0.885, 0.875))
    C = root_c + (WHITE - root_c) * ramp(0.0, 0.75, u) * np.ones((n, 1, 1))
    C = C * np.where(rng.random((n, 1, 1)) < 0.5, 1.0, 0.965)
    glow_keep = (0.80 + 0.55 * u) * np.ones((n, 1, 1))
    return np.concatenate((C, glow_keep), 2)


def radii(n, r, rng):
    return (r * rng.uniform(0.75, 1.25, n))[:, None] * (1 - 0.9 * np.linspace(0, 1, K)[None, :] ** 1.4)


def body_fur(V, Q, rng):
    pool = sample(V, Q, 90000, rng)
    lroot = pool[poisson(pool, G["spacing"], rng)]
    lN = sh.normal(lroot, S)
    lrnd = unit(rng.normal(0, 1, (len(lroot), 3)))
    ldir = direction(lroot, lN, lrnd)
    lbend = unit(rng.normal(0, 1, (len(lroot), 3)) * 0.7 - lN * 0.8)
    lscale = np.clip(rng.normal(1.0, G["len_var"], len(lroot)), 0.62, 1.45)
    hue_seed = int(rng.integers(1 << 30))
    t = np.linspace(0, 1, K)[None, :, None]
    out = []
    for long_, n, rad in ((True, G["n_long"], G["r_long"]), (False, G["n_under"], G["r_under"])):
        R0 = sample(V, Q, n, rng)
        R0 = R0[R0[:, 2] > 0.004]
        n = len(R0)
        N = sh.normal(R0, S)
        o = nearest_index(lroot, R0)
        L = lengths(R0, N) * np.clip(rng.normal(1, 0.16, n), 0.6, 1.4)
        if long_:
            L *= lscale[o]
            d = unit(ldir[o] + rng.normal(0, G["fray"], (n, 3)))
            b = unit(lbend[o] + rng.normal(0, 0.45, (n, 3))) * G["bend"]
        else:
            L *= G["under"]
            d = unit(direction(R0, N, lrnd[o] * 0.25) + rng.normal(0, 0.08, (n, 3)))
            b = unit(rng.normal(0, 0.5, (n, 3)) - N) * G["bend"]
        b = b - d * (b * d).sum(1)[:, None]
        P = R0[:, None, :] + (d[:, None, :] * t + b[:, None, :] * t ** 2) * L[:, None, None]
        if long_:
            tipN = lroot + (ldir + lbend * G["bend"]) * (lengths(lroot, lN) * lscale)[:, None]
            tipN += lN * np.maximum(0.006 - ((tipN - lroot) * lN).sum(1), 0)[:, None]
            pull = G["tight"] * (1 - 0.6 * face_weight(R0, N)) * rng.uniform(0.6, 1.15, n)
            for f in FEAT:
                pull = pull * (radius_to(R0, f) > 2.4)
            pull = np.where(rng.random(n) < 0.08, 0.0, np.minimum(pull, 0.92))
            P += (tipN[o] - P[:, -1])[:, None, :] * (pull[:, None, None] * t ** 1.5)
        P[:, :, 2] = np.maximum(P[:, :, 2], 0.0012)
        C = strand_colour(n, long_, rng)
        C[:, :, :3] *= (gradient(R0[:, 2]) / WHITE * clump_hue(o, len(lroot), np.random.default_rng(hue_seed)))[:, None, :]
        C[:, :, :3] *= eye_shade(R0)[:, None, None]
        ok = ~covers_feature(P)
        out.append((P[ok], C[ok], radii(n, rad, rng)[ok], blush(R0)[ok]))
    # velvet around eyes and mouth, so no shaved patch shows (preview only: a fuzz term in the engine)
    R0 = sample(V, Q, 260000, rng)
    R0 = R0[face_weight(R0, sh.normal(R0, S)) > 0.25]
    near = np.minimum.reduce([radius_to(R0, f) for f in FEAT])
    R0 = R0[(near > 1.12) & (near < 3.2)][:14000]
    n = len(R0)
    N = sh.normal(R0, S)
    d = unit(direction(R0, N, np.zeros((n, 3))) + N * 0.25 + rng.normal(0, 0.25, (n, 3)))
    t_ = np.linspace(0, 1, K)[None, :, None]
    P = R0[:, None, :] + d[:, None, :] * t_ * rng.uniform(0.004, 0.009, n)[:, None, None]
    C = strand_colour(n, False, rng)
    C[:, :, :3] *= (gradient(R0[:, 2]) / WHITE)[:, None, :]
    C[:, :, :3] *= eye_shade(R0)[:, None, None]
    ok = ~covers_feature(P)
    out.append((P[ok], C[ok], radii(n, 0.00022, rng)[ok], blush(R0)[ok]))
    P, C, R, B = (np.concatenate([p[i] for p in out]) for i in range(4))
    # the face is exactly mirrored: eyes, cheeks and mouth are framed the same way on both sides
    root = P[:, 0]
    fz = np.hypot(root[:, 0] / 0.12, (root[:, 2] - S["eyez"] + 0.025) / 0.085)
    zone = (fz < 1) & (root[:, 1] < -0.08) & (np.abs(root[:, 0]) > 0.024)
    right = zone & (root[:, 0] > 0)
    keep = ~(zone & (root[:, 0] <= 0))
    P = np.concatenate((P[keep], P[right] * (-1, 1, 1)))
    C = np.concatenate((C[keep], C[right]))
    R = np.concatenate((R[keep], R[right]))
    B = np.concatenate((B[keep], B[right]))
    C[:, :, 3] *= face_dim(P[:, 0])[:, None]
    return P, C, R, B


def face_dim(X):
    """v9: the short fur of the face shows more of its light; take that back so no patch reads there."""
    return 1 - G["face_dim"] * face_weight(X, sh.normal(X, S))


def arm_fur(length, side, flat, rng, M, origin):
    """v9: the body's own coat (same radii, clumps, colour and vertical shade), lying along the arm with no
    spiral comb (the spiral drew rings when the arm was seen end on). M, origin: the arm at rest."""
    t = np.linspace(0, 1, K)[None, :, None]
    cR, cN, _ = sh.arm_sample(length, side, 2500, rng, flat)
    keep = poisson(cR, 0.017, rng)
    cR, cN = cR[keep], cN[keep]
    cdir = unit(np.array((0, 0, 0.85)) + cN * 0.55 + rng.normal(0, 0.45, (len(cR), 3)))
    seed = int(rng.integers(1 << 30))
    out = []
    for long_, n, rad in ((True, 1500, G["r_long"]), (False, 6000, G["r_under"])):
        R0, N, u = sh.arm_sample(length, side, n, rng, flat)
        o = nearest_index(cR, R0)
        d = unit((cdir[o] if long_ else np.array((0, 0, 0.7)) + N * 0.6) + rng.normal(0, G["fray"] + 0.08, (n, 3)))
        L = G["arm_fur"] * np.clip(rng.normal(1, 0.20, n), 0.6, 1.4) * (1 if long_ else 0.40)
        L *= 1.12 - 0.42 * ramp(0.2, 0.95, u)
        b = unit(rng.normal(0, 1, (n, 3)) - N)
        b = unit(b - d * (b * d).sum(1)[:, None]) * G["bend"]
        P = R0[:, None, :] + (d[:, None, :] * t + b[:, None, :] * t ** 2) * L[:, None, None]
        if long_:
            tip = cR[o] + cdir[o] * G["arm_fur"] * 0.95
            P += (tip - P[:, -1])[:, None, :] * (G["tight"] * rng.uniform(0.3, 0.8, n))[:, None, None] * t ** 1.5
        C = strand_colour(n, long_, rng)
        z = (R0 @ M.T + origin)[:, 2]
        C[:, :, :3] *= (gradient(z) / WHITE * clump_hue(o, len(cR), np.random.default_rng(seed)))[:, None, :]
        C[:, :, 3] *= G["arm_gain"]
        out.append((P, C, radii(n, rad, rng)))
    return tuple(np.concatenate([p[i] for p in out]) for i in range(3))


def hair_object(name, P, C, R):
    crv = bpy.data.hair_curves.new(name)
    crv.add_curves([K] * len(P))
    crv.attributes["position"].data.foreach_set("vector", P.astype(np.float32).ravel())
    a = crv.attributes.get("radius") or crv.attributes.new("radius", "FLOAT", "POINT")
    a.data.foreach_set("value", R.astype(np.float32).ravel())
    c = crv.attributes.new("col", "FLOAT_COLOR", "POINT")
    c.data.foreach_set("color", C.astype(np.float32).ravel())
    crv.materials.append(M_HAIR)
    return link(name, crv)


def set_normals(ob, N):
    d = ob.data
    a = d.attributes.get("nrm") or d.attributes.new("nrm", "FLOAT_VECTOR", "POINT")
    a.data.foreach_set("vector", np.asarray(N, np.float32).ravel())


def set_hair(ob, P):
    ob.data.attributes["position"].data.foreach_set("vector", P.astype(np.float32).ravel())
    ob.data.update_tag()


def uv_sphere(lat, lon):
    th = np.linspace(0, math.pi, lat + 1)[1:-1]
    ph = np.arange(lon) / lon * 2 * math.pi
    T, F = np.meshgrid(th, ph, indexing="ij")
    v = np.stack((np.sin(T) * np.cos(F), np.sin(T) * np.sin(F), np.cos(T)), -1).reshape(-1, 3)
    v = np.concatenate((v, [(0, 0, 1), (0, 0, -1)]))
    n, faces = len(th), []
    for i in range(n - 1):
        for j in range(lon):
            a, b = i * lon + j, i * lon + (j + 1) % lon
            faces.append([a, a + lon, b + lon, b])
    for j in range(lon):
        faces.append([n * lon, j, (j + 1) % lon])
        faces.append([n * lon + 1, (n - 1) * lon + (j + 1) % lon, (n - 1) * lon + j])
    return v, faces


class Pompli:
    """Everything built once at rest; pose() moves it (bones and shape keys of the engine, see anim)."""

    def __init__(self, variant, fur=True, arms=True, clay=False, rng=None):
        self.v = VARIANTS[variant]
        rng = rng or np.random.default_rng(700)
        self.V, self.Q = body_mesh()
        self.length = sh.LENGTHS[self.v["arms"]]
        col = gradient(self.V[:, 2]) * 0.945
        col *= eye_shade(self.V)[:, None]
        if arms:
            col *= (1 - 0.26 * self.arm_shade(self.V))[:, None]
        self.col, self.bl, self.blush_now = col, blush(self.V), None
        self.body = mesh_object("body", self.V, self.Q, M_CLAY if clay else M_SKIN, col=col)
        self.hair = self.P = None
        if fur:
            self.P, C, R, self.hair_bl = body_fur(self.V, self.Q, rng)
            if arms:
                C[:, :, :3] *= (1 - 0.24 * self.arm_shade(self.P[:, 0]))[:, None, None]
            self.hair_col = C.astype(np.float32)
            self.hair = hair_object("fur", self.P, C, R)
            set_normals(self.hair, np.repeat(sh.normal(self.P[:, 0], S)[:, None, :], K, 1))
            self.lag = rng.uniform(0, 2 * math.pi, len(self.P))
        self.arms = []
        if arms:
            for side in (-1, 1):
                V, F = sh.arm_mesh(self.length, side, self.v["flat"])
                a = dict(side=side, V=V, shoulder=sh.shoulder(side))
                M0 = sh.frame(sh.rest_axis(side))
                col = gradient((V @ M0.T + a["shoulder"])[:, 2]) * 0.945
                a["skin"] = mesh_object("arm", V, F, M_CLAY if clay else M_SKIN, col=col)
                a["skin"].data.attributes["col"].data.foreach_set(
                    "color", np.c_[col, np.full(len(col), G["arm_gain"])].astype(np.float32).ravel())
                if fur:
                    a["P"], C, R = arm_fur(self.length, side, self.v["flat"], rng, M0, a["shoulder"])
                    a["hair"] = hair_object("armfur", a["P"], C, R)
                    a["N"] = unit(a["P"] - np.stack((0 * a["P"][..., 0], 0 * a["P"][..., 0],
                                                     np.clip(a["P"][..., 2], 0.01, self.length - 0.03)), -1))
                    set_normals(a["hair"], a["N"])
                self.arms.append(a)
        # eyes: each a dome with two glints, in its own (right, look, up) frame
        sv, sf = uv_sphere(24, 32)
        gv, gf = uv_sphere(6, 12)
        self.eyes = []
        for hit, look, a, up, ew, eh in FEAT[:2]:
            ed = ew * 0.86
            c = hit + look * (0.0068 - ed)
            parts = [(sv * (ew, ed, eh), M_EYE, sf)]
            for du, dv, r in ((0.30, 0.36, 0.29), (-0.34, -0.40, 0.13)):
                ny = math.sqrt(1 - du * du - dv * dv)
                parts.append((gv * (r * ew, r * ew * 0.22, r * ew * 1.08) + (du * ew, ny * ed + 0.0001, dv * eh),
                              M_GLINT, gf))
            M = np.stack((a, look, up), 1)
            obs = []
            for local, mat, faces in parts:
                o = mesh_object("eye", local @ M.T + c, faces, mat)
                o.visible_shadow = o.visible_diffuse = False
                obs.append((o, local))
            self.eyes.append(dict(c=c, M=M, obs=obs, ew=ew, eh=eh))
        F = sh.mouth_faces()
        flat = np.zeros((sh.MX * sh.MZ, 2))
        self.lips = mesh_object("lips", sh.on_face(flat, 0.0), F, M_LIP)
        self.tongue = mesh_object("tongue", sh.on_face(flat, 0.0), F, M_TONGUE)
        # sweat drop (effort): one small billboard-sized mesh in the engine
        dv, df = uv_sphere(12, 16)
        k_ = np.clip(dv[:, 2], 0, 1)
        dv = dv * np.stack((1 - 0.75 * k_ ** 1.5, 1 - 0.75 * k_ ** 1.5, 1 + 0.9 * k_), 1) * 0.0125
        o = np.array([(0.118, -0.45, 0.385)])
        hit = sh.march(o, np.array((0.0, 1.0, 0.0)), S, 200)[1][0]
        self.drop_at = hit + sh.normal(hit[None], S)[0] * 0.062
        self.drop = mesh_object("drop", dv + self.drop_at, df, principled("drop", lin("8FD4FF"), 0.06, coat=1.0, emit=0.12))
        self.drop_v = dv
        self.drop2 = mesh_object("drop2", dv * 0.7 + self.drop_at, df, bpy.data.materials["drop"])
        self.drop3 = mesh_object("drop3", dv * 0.6 + self.drop_at, df, bpy.data.materials["drop"])
        gv3, gf3 = uv_sphere(6, 10)
        self.glint_v = gv3 * 0.0028
        self.drop_glints = [mesh_object("dglint", self.glint_v, gf3, M_GLINT) for _ in range(3)]
        ang = np.arange(8) * math.pi / 4
        rr = np.where(np.arange(8) % 2 == 0, 1.0, 0.22)
        self.spark_v = np.stack((rr * np.sin(ang), 0 * ang, rr * np.cos(ang)), 1)
        ms = emission("spark", (1.0, 0.82, 0.40), 1.6)
        self.sparks = [mesh_object("spark", self.spark_v * 0.02, [list(range(8))], ms, smooth=False) for _ in range(3)]
        # sleeping "Z": three flat letters that rise (engine: three sprites)
        zv = np.array([(-1, 0, 1), (1, 0, 1), (1, 0, .62), (-.35, 0, -.62), (1, 0, -.62), (1, 0, -1), (-1, 0, -1),
                       (-1, 0, -.62), (.35, 0, .62), (-1, 0, .62)], float)
        self.z_v = zv
        mz = emission("zzz", (1.0, 0.93, 0.80), 1.1)
        self.zs = [mesh_object("zzz", zv * 0.02, [list(range(10))], mz, smooth=False) for _ in range(3)]
        # squeezed "> <" eyes (effort): a second eye mesh, shown instead of the domes
        self.chevrons = []
        cv, cf = uv_sphere(8, 12)
        for e in self.eyes:
            side = 1.0 if e["c"][0] > 0 else -1.0
            apex = np.array((-side * 0.85 * e["ew"], e["ew"] * 0.86, 0.0))
            verts, faces = [], []
            for up in (1, -1):
                end = np.array((side * 0.95 * e["ew"], e["ew"] * 0.80, up * 0.62 * e["eh"]))
                d = end - apex
                n = np.linalg.norm(d)
                M_ = sh.frame(d / n)
                faces += [[i + len(verts) for i in f] for f in cf]
                verts += list((cv * (0.0042, 0.0042, n / 2 + 0.003)) @ M_.T + (apex + end) / 2)
            loc = np.array(verts)
            o = mesh_object("chevron", loc @ e["M"].T + e["c"], faces, M_EYE)
            o.visible_shadow = o.visible_diffuse = False
            self.chevrons.append((o, loc))
        self.cache = {}
        set_normals(self.body, sh.normal(self.V, S))
        for a in self.arms:
            a["Ns"] = unit(a["V"] - np.stack((0 * a["V"][:, 0], 0 * a["V"][:, 0],
                                              np.clip(a["V"][:, 2], 0.01, self.length - 0.03)), 1))
            set_normals(a["skin"], a["Ns"])
        self.pose({})

    def arm_shade(self, X):
        """0..1: soft contact shade on the flank under each resting arm (baked per vertex in the engine)."""
        out = np.zeros(len(X))
        for side in (-1, 1):
            a, d = sh.shoulder(side), sh.rest_axis(side)
            u = np.clip((X - a) @ d, 0.045, self.length)
            dist = np.linalg.norm(X - (a + d * u[:, None]), axis=1)
            out = np.maximum(out, 1 - ramp(0.022, 0.066, dist))
        return out

    def mouth(self, weights, size=1.0):
        lips = tongue = 0
        for kind, w in weights.items():
            if kind not in self.cache:
                self.cache[kind] = sh.mouth_flat(kind)
            a, b = self.cache[kind]
            lips, tongue = lips + a * w, tongue + b * w
        return sh.on_face(lips * 1.40 * size, 0.0058), sh.on_face(tongue * 1.40 * size, 0.0064)

    def pose(self, p, t=0.0, env_gain=1.0):
        q = anim.full(p, self.v["mouth"])
        P = anim.deform
        set_co(self.body, P(self.V, q))
        if self.hair is not None:
            base = P(self.P, q)
            Q = base.copy()
            u = np.linspace(0, 1, K)[None, :, None]
            length = np.linalg.norm(np.diff(self.P, axis=1), axis=2).sum(1)
            off = np.zeros((len(Q), 3))
            off[:, 2] = np.clip(q["hair_lag"] * (1 + 0.25 * np.sin(self.lag)), -0.5 * length, 0.5 * length)
            off[:, 0] = 0.15 * off[:, 2] * np.sin(self.lag) - q["hair_side"] * length
            off[:, 1] = -q["hair_back"] * length
            if q["wind"]:
                k = base[:, 0] @ np.array((26.0, 9.0, 11.0))
                gust = 0.55 + 0.45 * np.sin(2 * math.pi * t / 2.0 - k * 0.55)
                off += np.array((1.0, 0.25, 0.08)) * (q["wind"] * gust * length)[:, None]
                off[:, 2] += 0.3 * q["wind"] * np.sin(2 * math.pi * 5 * t / 2.0 + self.lag) * length
            Q += off[:, None, :] * u ** 1.6
            seg = np.linalg.norm(np.diff(base, axis=1), axis=2)
            for k_ in range(1, K):
                Q[:, k_] = Q[:, k_ - 1] + unit(Q[:, k_] - Q[:, k_ - 1]) * seg[:, k_ - 1:k_]
            Q[:, :, 2] = np.maximum(Q[:, :, 2], 0.0012)
            set_hair(self.hair, Q)
        for a in self.arms:
            key = "arm_l" if a["side"] < 0 else "arm_r"
            M, origin = anim.arm_matrix(a, q, q[key])
            # melt on the unsquashed body, then carry the result with the arm
            rest_o = a["shoulder"]
            axis = M[:, 2]
            def arm_world(X):
                return sh.melt(X @ M.T + rest_o, rest_o, axis) - rest_o + origin
            set_co(a["skin"], arm_world(a["V"]))
            set_normals(a["skin"], a["Ns"] @ M.T)
            if "hair" in a:
                set_normals(a["hair"], a["N"] @ M.T)
            if "hair" in a:
                W = arm_world(a["P"][:, 0])
                set_hair(a["hair"], (a["P"] - a["P"][:, :1]) @ M.T + W[:, None, :])
        for e in self.eyes:
            side = 1.0 if e["c"][0] > 0 else -1.0
            c = P((e["c"] + e["M"][:, 0] * q["gaze"][0] + e["M"][:, 2] * q["gaze"][1])[None], q)[0]
            for o, local in e["obs"]:
                L = local.copy()
                glint = o.data.materials[0] is M_GLINT
                if glint:
                    L *= 1.0
                u_ = np.clip(local[:, 0] / e["ew"], -1, 1)
                L[:, 2] = local[:, 2] * (1 - 0.86 * q["blink"]) + q["lid_curve"] * e["eh"] * (0.55 - u_ ** 2) * q["blink"]
                L[:, 2] -= q["lid_tilt"] * side * local[:, 0]                 # > 0: inner corners up
                L *= q["eye_size"] * (1 + side * q["eye_asym"])
                set_co(o, L @ e["M"].T + c)
                o.hide_render = bool(glint and q["blink"] > 0.45)
        if q["blush"] != self.blush_now:
            self.blush_now = q["blush"]
            c = self.col + (PINK - self.col) * np.clip(0.55 * q["blush"] * self.bl, 0, 0.9)[:, None]
            self.body.data.attributes["col"].data.foreach_set("color", np.c_[c, face_dim(self.V)].astype(np.float32).ravel())
            if self.hair is not None:
                C = tint_blush(self.hair_col, self.hair_bl, q["blush"])
                self.hair.data.attributes["col"].data.foreach_set("color", C.astype(np.float32).ravel())
                self.hair.data.update_tag()
        temple = P(self.drop_at[None], q)[0]
        # three drops fanned out from the temple: round end leading, point towards the head
        for k, (ob, off, size, ang) in enumerate(((self.drop, 0.0, 1.15, 48), (self.drop2, 0.5, 0.85, 20), (self.drop3, 0.27, 0.7, 72))):
            ph = (t * 1.6 + off) % 1.0
            ob.hide_render = q["sweat"] < 0.05
            d = np.array((math.cos(math.radians(ang)), 0.0, math.sin(math.radians(ang))))
            fly = d * (0.045 + 0.075 * ph) + np.array((0.012, -0.02, 0.0))
            tilt = math.atan2(-d[0], -d[2])
            c, s_ = math.cos(tilt), math.sin(tilt)
            R = np.array(((c, 0, s_), (0, 1, 0), (-s_, 0, c)))
            k_ = q["sweat"] * size * min(1.0, 0.45 + 3 * ph) * (1 - 0.5 * max(ph - 0.7, 0) / 0.3)
            set_co(ob, (self.drop_v * (1, 1, 1.25) * k_) @ R.T + temple + fly)
            g = self.drop_glints[k]
            g.hide_render = ob.hide_render
            set_co(g, self.glint_v * k_ + temple + fly + np.array((-0.004, -0.0125, 0.004)) * k_)
        for i, ob in enumerate(self.sparks):                   # pride: three twinkling stars
            ob.hide_render = q["spark"] < 0.05
            tw = 0.65 + 0.35 * math.sin(2 * math.pi * (1.6 * t + i / 3.0))
            at = np.array(((-0.235, -0.10, 0.43), (0.245, -0.10, 0.47), (0.205, -0.12, 0.30))[i])
            set_co(ob, self.spark_v * (0.040, 0.030, 0.022)[i] * tw * q["spark"] + at)
        for i, ob in enumerate(self.zs):
            ph = (t / 3.0 + i / 3.0) % 1.0
            ob.hide_render = q["zzz"] < 0.05
            size = (0.012 + 0.024 * ph) * q["zzz"]
            at = np.array((0.15 + 0.09 * ph + 0.012 * math.sin(6 * ph), -0.10, 0.40 + 0.17 * ph))
            set_co(ob, self.z_v * size + at)
        squeeze = q["chevron"] > 0.5
        for e, (o, loc) in zip(self.eyes, self.chevrons):
            o.hide_render = not squeeze
            set_co(o, loc @ e["M"].T + P(e["c"][None], q)[0])
            for eye_ob, _ in e["obs"]:
                eye_ob.hide_render = eye_ob.hide_render or squeeze
        lips, tongue = self.mouth(q["mouth"], q["mouth_size"])
        set_co(self.lips, P(lips, q))
        set_co(self.tongue, P(tongue, q))
        centre = P(sh.LIGHT_CENTRE[None], q)[0]
        set_light(G["glow"] * q["light"] * env_gain, dz=q["light_dz"], sigma=q["light_size"],
                  warm=q["light_tint"], lift=centre - sh.LIGHT_CENTRE)
        set_halo(q["light"] * G["glow"] / 0.6)
        for nt in (scene.world.node_tree, bpy.data.materials["ground"].node_tree):   # halo follows the body
            for i in range(3):
                nt.nodes["halo_centre"].inputs[i].default_value = centre[i] + (q["light_dz"] if i == 2 else 0)
        lift = min(1.0, q["hop"] / 0.09)                       # contact shade fades when he leaves the ground
        nodes = bpy.data.materials["ground"].node_tree.nodes
        nodes["occ"].inputs[4].default_value = 0.12 + 0.45 * lift
        nodes["tight"].inputs[3].default_value = 0.18 + 0.50 * lift

    def objects(self):
        obs = [self.body, self.lips, self.tongue, self.drop, self.drop2, self.drop3] + self.zs + self.drop_glints + self.sparks + [o for o, _ in self.chevrons] + [o for e in self.eyes for o, _ in e["obs"]]
        for a in self.arms:
            obs += [a["skin"]] + ([a["hair"]] if "hair" in a else [])
        return obs + ([self.hair] if self.hair else [])

    def remove(self):
        for o in self.objects():
            data = o.data
            bpy.data.objects.remove(o)
            (bpy.data.meshes if isinstance(data, bpy.types.Mesh) else bpy.data.hair_curves).remove(data)


# ------------------------------------------------------------------ stage: neutral day and dusk
def halo_nodes(nt, point, direction):
    """Additive warm halo around the character on sky and ground only (engine: one additive quad behind it).
    strength = H * exp(-(b/0.27)^2), b: distance from the light centre to the view ray through `point`."""
    L = nt.links.new

    def vm(op, a, b=None, scale=None):
        n = nt.nodes.new("ShaderNodeVectorMath")
        n.operation = op
        L(a, n.inputs[0])
        if b is not None:
            L(b, n.inputs[1])
        if scale is not None:
            L(scale, n.inputs[3])
        return n.outputs["Value"] if op in ("DOT_PRODUCT", "LENGTH") else n.outputs[0]

    def m(op, a, b):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        for i, x in enumerate((a, b)):
            if isinstance(x, (int, float)):
                n.inputs[i].default_value = x
            else:
                L(x, n.inputs[i])
        return n.outputs[0]

    c = nt.nodes.new("ShaderNodeCombineXYZ")
    c.name = "halo_centre"
    rel = vm("SUBTRACT", point, c.outputs[0])
    b = vm("LENGTH", vm("SUBTRACT", rel, vm("SCALE", direction, scale=vm("DOT_PRODUCT", rel, direction))))
    q = m("DIVIDE", b, 0.205)
    g = m("POWER", math.e, m("MULTIPLY", m("MULTIPLY", q, q), -1.0))
    s = m("MULTIPLY", g, 0.0)
    s.node.name = "halo"
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (1.0, 0.58, 0.24, 1)
    L(s, e.inputs["Strength"])
    return e.outputs[0]


def add_to_output(nt, shader):
    out = next(n for n in nt.nodes if n.type.startswith("OUTPUT"))
    a = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(out.inputs[0].links[0].from_socket, a.inputs[0])
    nt.links.new(shader, a.inputs[1])
    nt.links.new(a.outputs[0], out.inputs[0])


def stage():
    w = bpy.data.worlds.new("w")
    scene.world = w
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    L = nt.links.new
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    L(tc.outputs["Generated"], sep.inputs[0])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs[1].default_value, mr.inputs[2].default_value = -0.008, 0.45
    L(sep.outputs[2], mr.inputs[0])
    ramp_ = nt.nodes.new("ShaderNodeValToRGB")
    ramp_.name = "sky"
    ramp_.color_ramp.elements.new(0.22)
    L(mr.outputs[0], ramp_.inputs[0])
    seen = nt.nodes.new("ShaderNodeBackground")
    L(ramp_.outputs[0], seen.inputs["Color"])
    amb = nt.nodes.new("ShaderNodeBackground")
    amb.name = "amb"
    lp = nt.nodes.new("ShaderNodeLightPath")
    ms = nt.nodes.new("ShaderNodeMixShader")
    L(lp.outputs["Is Camera Ray"], ms.inputs[0])
    L(amb.outputs[0], ms.inputs[1])
    L(seen.outputs[0], ms.inputs[2])
    out = nt.nodes.new("ShaderNodeOutputWorld")
    L(ms.outputs[0], out.inputs[0])
    cam_pos = nt.nodes.new("ShaderNodeCombineXYZ")
    cam_pos.name = "cam_pos"
    add_to_output(nt, halo_nodes(nt, cam_pos.outputs[0], tc.outputs["Generated"]))
    gm = principled("ground", (0.2, 0.2, 0.2), 1.0, spec=0.0)
    ground = mesh_object("ground", [(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], [[0, 1, 2, 3]], gm, False)
    nt = gm.node_tree
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    ln = nt.nodes.new("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    nt.links.new(geo.outputs["Position"], ln.inputs[0])
    far = nt.nodes.new("ShaderNodeMapRange")
    far.inputs[1].default_value, far.inputs[2].default_value = 0.8, 7.0
    # pool of light on the ground (engine: one blob decal): strength follows the character
    xy = nt.nodes.new("ShaderNodeVectorMath")
    xy.operation = "LENGTH"
    nt.links.new(geo.outputs["Position"], xy.inputs[0])
    q = nt.nodes.new("ShaderNodeMath")
    q.operation = "MULTIPLY"
    nt.links.new(xy.outputs["Value"], q.inputs[0])
    nt.links.new(xy.outputs["Value"], q.inputs[1])
    g_ = nt.nodes.new("ShaderNodeMath")
    g_.operation = "POWER"
    g_.inputs[0].default_value = math.exp(-1 / 0.30 ** 2)
    nt.links.new(q.outputs[0], g_.inputs[1])
    pool = nt.nodes.new("ShaderNodeMath")
    pool.operation = "MULTIPLY"
    pool.name = "pool"
    nt.links.new(g_.outputs[0], pool.inputs[0])
    pool2 = nt.nodes.new("ShaderNodeMath")
    pool2.operation = "MULTIPLY"
    b_ = nt.nodes["Principled BSDF"]
    sq_ = nt.nodes.new("ShaderNodeMath")
    sq_.operation = "POWER"
    sq_.inputs[0].default_value = math.exp(-1 / 0.19 ** 2)
    nt.links.new(q.outputs[0], sq_.inputs[1])
    occ = nt.nodes.new("ShaderNodeMapRange")
    occ.name = "occ"
    occ.inputs[3].default_value, occ.inputs[4].default_value = 1.0, 0.12
    nt.links.new(sq_.outputs[0], occ.inputs[0])
    dim = nt.nodes.new("ShaderNodeVectorMath")
    dim.operation = "SCALE"
    dim.name = "base"
    ab = nt.nodes.new("ShaderNodeVectorMath")          # tight contact shade under each foot
    ab.operation = "ABSOLUTE"
    nt.links.new(geo.outputs["Position"], ab.inputs[0])
    ft = nt.nodes.new("ShaderNodeVectorMath")
    ft.operation = "DISTANCE"
    nt.links.new(ab.outputs[0], ft.inputs[0])
    ft.inputs[1].default_value = (0.105, 0.0, 0.0)
    tight = nt.nodes.new("ShaderNodeMapRange")
    tight.name = "tight"
    tight.interpolation_type = "SMOOTHSTEP"
    tight.inputs[1].default_value, tight.inputs[2].default_value = 0.07, 0.17
    tight.inputs[3].default_value = 0.18
    nt.links.new(ft.outputs["Value"], tight.inputs[0])
    both = nt.nodes.new("ShaderNodeMath")
    both.operation = "MULTIPLY"
    nt.links.new(occ.outputs[0], both.inputs[0])
    nt.links.new(tight.outputs[0], both.inputs[1])
    nt.links.new(both.outputs[0], dim.inputs[3])
    nt.links.new(dim.outputs[0], b_.inputs["Base Color"])
    b_.inputs["Emission Color"].default_value = (1.0, 0.72, 0.46, 1)
    nt.links.new(pool.outputs[0], pool2.inputs[0])
    nt.links.new(both.outputs[0], pool2.inputs[1])
    nt.links.new(pool2.outputs[0], b_.inputs["Emission Strength"])
    nt.links.new(ln.outputs["Value"], far.inputs[0])
    haze = nt.nodes.new("ShaderNodeEmission")
    haze.name = "haze"
    ms = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(far.outputs[0], ms.inputs[0])
    nt.links.new(nt.nodes["Principled BSDF"].outputs[0], ms.inputs[1])
    nt.links.new(haze.outputs[0], ms.inputs[2])
    nt.links.new(ms.outputs[0], nt.nodes["Material Output"].inputs[0])
    ground.visible_diffuse = ground.visible_glossy = ground.visible_transmission = False
    geo2 = nt.nodes.new("ShaderNodeNewGeometry")
    em = halo_nodes(nt, geo2.outputs["Position"], geo2.outputs["Incoming"])
    add_to_output(nt, em)
    fade = nt.nodes.new("ShaderNodeMapRange")          # full halo at the horizon (no step), little at the feet
    fade.inputs[3].default_value = 0.12
    nt.links.new(far.outputs[0], fade.inputs[0])
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    st = em.node.inputs["Strength"]
    nt.links.new(st.links[0].from_socket, mul.inputs[0])
    nt.links.new(fade.outputs[0], mul.inputs[1])
    nt.links.new(mul.outputs[0], st)
    suns = []
    for name in ("key", "fill", "rim"):
        d = bpy.data.lights.new(name, "SUN")
        d.use_shadow = name != "fill"
        suns.append(link(name, d))
    cam = link("cam", bpy.data.cameras.new("cam"))
    cam.data.lens, cam.data.sensor_width, cam.data.sensor_fit = 135, 36, "HORIZONTAL"
    scene.camera = cam
    return cam, suns, ground


ENVS = {
    "jour": dict(sky=("AAB0B7", "9FA7B0", "808C9C"), amb=((0.95, 0.95, 0.97), 0.27), ground="77756F",
                 suns=((0.40, (1.0, 0.965, 0.93), 30, -62, 46), (0.12, (0.95, 0.96, 1.0), 60, 55, 12),
                       (0.9, (1.0, 0.97, 0.94), 12, 150, 34))),
    "soir": dict(sky=("5E4660", "34365E", "121A38"), amb=((0.36, 0.45, 0.78), 0.10), ground="26302E",
                 suns=((0.09, (1.0, 0.56, 0.34), 10, -62, 14), (0.03, (0.45, 0.55, 1.0), 60, 55, 30),
                       (0.22, (0.52, 0.62, 1.0), 8, 148, 28))),
}


HALO = dict(jour=0.13, soir=0.66)
ENV = ["jour"]


def set_halo(k):
    for nt in (scene.world.node_tree, bpy.data.materials["ground"].node_tree):
        nt.nodes["halo"].inputs[1].default_value = HALO[ENV[0]] * k 


def set_env(name, suns, ground):
    ENV[0] = name
    e = ENVS[name]
    nt = scene.world.node_tree
    els = nt.nodes["sky"].color_ramp.elements
    for el, h in zip(els, e["sky"]):
        el.color = (*lin(h), 1)
    nt.nodes["amb"].inputs["Color"].default_value = (*e["amb"][0], 1)
    nt.nodes["amb"].inputs["Strength"].default_value = e["amb"][1]
    mt = ground.data.materials[0].node_tree
    mt.nodes["base"].inputs[0].default_value = tuple(lin(e["ground"]))
    mt.nodes["haze"].inputs["Color"].default_value = (*lin(e["sky"][0]), 1)
    mt.nodes["pool"].inputs[1].default_value = 0.03 if name == "jour" else 0.36
    for o, (energy, color, angle, _, _) in zip(suns, e["suns"]):
        o.data.energy, o.data.color, o.data.angle = energy, color, math.radians(angle)
    scene.view_settings.exposure = G["exposure"] if name == "jour" else G["dusk_exposure"]


def cam_dir(az, el):
    a, e = math.radians(az), math.radians(el)
    return Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))


def aim(cam, suns, env, az, width=0.70, z=0.248, el=7):
    d = cam_dir(az, el)
    cam.location = Vector((0, 0, z)) + d * (width / 36 * 135)
    cam.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    for nt in (scene.world.node_tree, bpy.data.materials["ground"].node_tree):
        for i in range(3):
            nt.nodes["halo_centre"].inputs[i].default_value = sh.LIGHT_CENTRE[i]
    for i in range(3):
        scene.world.node_tree.nodes["cam_pos"].inputs[i].default_value = cam.location[i]
    for o, (_, _, _, da, e) in zip(suns, ENVS[env]["suns"]):
        o.rotation_euler = cam_dir(az + da, e).to_track_quat("Z", "Y").to_euler()


def setup_render(samples, denoise):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "CUDA"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = d.type == "CUDA"
    assert any(d.use for d in prefs.devices), "no GPU"
    c = scene.cycles
    c.device = "GPU"
    c.samples = samples
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.015
    c.use_denoising = denoise
    c.denoiser = "OPENIMAGEDENOISE"
    c.denoising_use_gpu = True
    c.max_bounces = 12
    c.diffuse_bounces = 5
    c.glossy_bounces = 6
    c.transmission_bounces = 12
    c.transparent_max_bounces = 48
    scene.cycles_curves.shape = "RIBBONS"
    scene.cycles_curves.subdivisions = 2
    scene.render.use_persistent_data = True
    scene.view_settings.view_transform = "Standard"
    scene.render.resolution_x = scene.render.resolution_y = args.res
    scene.render.image_settings.file_format = "PNG"


def blur(a, r):
    for _ in range(3):                                      # three box passes: close to a gaussian
        for ax in (0, 1):
            pad = [(r + 1, r) if i == ax else (0, 0) for i in range(3)]
            c = np.cumsum(np.pad(a, pad, mode="edge"), axis=ax, dtype=np.float64)
            n = a.shape[ax]
            a = (np.take(c, range(2 * r + 1, 2 * r + 1 + n), ax) - np.take(c, range(n), ax)) / (2 * r + 1)
    return a


def bloom(path, strength=1.0, threshold=0.34):
    """Soft bleed of the bright coat past its outline (engine: quarter-resolution blur, added with screen)."""
    img = bpy.data.images.load(path)
    w, h = img.size
    px = np.empty(w * h * 4, np.float32)
    img.pixels.foreach_get(px)
    px = px.reshape(h, w, 4)
    c = px[:, :, :3].astype(np.float64)
    lin_ = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    hi = np.maximum(lin_ - threshold, 0)
    glow = blur(hi, max(2, w // 80)) * 0.45 + blur(hi, max(4, w // 22)) * 0.75
    glow = np.clip(glow * strength * np.array((1.0, 0.80, 0.56)), 0, 1)
    glow *= ramp(0.025, 0.16, lin_ @ np.array((0.2126, 0.7152, 0.0722)))[:, :, None]   # eyes and mouth stay deep
    out = 1 - (1 - lin_) * (1 - glow * (1 - 0.6 * lin_))
    px[:, :, :3] = np.where(out <= 0.0031308, out * 12.92, 1.055 * np.maximum(out, 0) ** (1 / 2.4) - 0.055)
    img.pixels.foreach_set(px.ravel())
    img.filepath_raw = path
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)


def render(path):
    t = time.time()
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    if ENV[0] == "soir":
        bloom(path)
    else:
        bloom(path, 0.9, 0.46)
    print("RENDERED", os.path.basename(path), round(time.time() - t, 1), "s", flush=True)


AZ = {"face": 0, "trois-quarts": 34, "profil": 90, "dos": 180}


def clear_objects(obs):
    for o in obs:
        data = o.data
        bpy.data.objects.remove(o)
        bpy.data.meshes.remove(data)


def main():
    cam, suns, ground = stage()
    setup_render(args.samples, args.mode in ("anim", "clay"))
    views, envs = args.views.split(","), args.envs.split(",")
    out = lambda name: os.path.join(args.out, args.tag + name + ".png")  # noqa: E731
    if args.mode == "clay":
        set_env("jour", suns, ground)
        for arms in (True, False):
            hero = Pompli(1, fur=False, arms=arms, clay=True)
            suf = "avec-bras" if arms else "sans-bras"
            for v in views:
                aim(cam, suns, "jour", AZ[v])
                render(out(f"argile_{v}_{suf}"))
            for o in hero.objects():          # silhouette: all black on transparent film
                o.data.materials.clear()
                o.data.materials.append(M_BLACK)
            ground.hide_render = True
            scene.render.film_transparent = True
            for v in ("face", "profil", "dos"):
                aim(cam, suns, "jour", AZ[v])
                render(out(f"silhouette_{v}_{suf}"))
            ground.hide_render = False
            scene.render.film_transparent = False
            hero.remove()
    elif args.mode in ("still", "coat-silhouette"):
        for i in [int(x) for x in args.variants.split(",")]:
            t0 = time.time()
            if args.mode == "coat-silhouette":
                ground.hide_render = scene.render.film_transparent = True
                for arms in (True, False):
                    hero = Pompli(i, arms=arms)
                    set_env("jour", suns, ground)
                    aim(cam, suns, "jour", 0)
                    render(out(f"v{i}_alpha_{'avec' if arms else 'sans'}-bras"))
                    hero.remove()
                continue
            hero = Pompli(i)
            print("BUILT", i, "strands", len(hero.P), round(time.time() - t0, 1), "s", flush=True)
            for env in envs:
                set_env(env, suns, ground)
                hero.pose({}, env_gain=1.0 if env == "jour" else G["dusk_gain"])
                for v in views:
                    aim(cam, suns, env, AZ[v])
                    render(out(f"v{i}_{v}_{env}"))
            hero.remove()
    elif args.mode == "react":
        hero = Pompli(int(args.variants))
        set_env(envs[0], suns, ground)
        for name in (args.clips.split(",") if args.clips else anim.REACTIONS):
            clip = anim.CLIPS[name]
            hero.pose(clip["pose"](clip["key"]), clip["key"], env_gain=1.0 if envs[0] == "jour" else G["dusk_gain"])
            aim(cam, suns, envs[0], 16, width=0.74, z=0.262, el=7)
            render(out(f"reaction_{name}"))
    elif args.mode == "mouths":
        hero = Pompli(int(args.variants))
        set_env("jour", suns, ground)
        for kind in (args.clips.split(",") if args.clips else sh.MOUTHS):
            hero.pose(dict(mouth={kind: 1.0}))
            aim(cam, suns, "jour", 0, width=0.20, z=S["eyez"] - 0.022, el=4)
            render(out(f"bouche_{kind}"))
    elif args.mode == "anim":
        hero = Pompli(int(args.variants))
        for name in (args.clips.split(",") if args.clips else list(anim.CLIPS)):
            clip = anim.CLIPS[name]
            env = clip.get("env", "soir")
            set_env(env, suns, ground)
            d = os.path.join(args.out, "frames", name)
            os.makedirs(d, exist_ok=True)
            frames = int(round(clip["seconds"] * FPS))
            step = clip.get("step", 2)
            aim(cam, suns, env, clip.get("az", 24), clip.get("width", 0.82), clip.get("z", 0.27), 8)
            for f in range(0, frames, step * args.every):
                hero.pose(clip["pose"](f / FPS), f / FPS, env_gain=1.0 if env == "jour" else G["dusk_gain"])
                render(os.path.join(d, f"{f // step:04d}.png"))
    elif args.mode == "phone":
        import pompli_v9_phone
        pompli_v9_phone.run(sys.modules[__name__], cam, suns, ground)
    with open(out("groom").replace(".png", ".json"), "w") as fh:
        json.dump(dict(G, variants=VARIANTS, arm=sh.ARM, body=S), fh)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
