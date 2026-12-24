"""Pompli: four silhouette studies (white furball), front and profile.

    blender -b --factory-startup --python-exit-code 1 -P pompli_silhouettes.py -- \
        --out DIR --noise fur_noise.png [--only 1,3] [--pct 100]

Fur is shell layers (8), alpha-cut by the game's noise texture, one sun + ambient:
close to what the phone can draw, no strand hair. Axes: Z up, faces -Y.
"""
import argparse
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--noise", required=True)
ap.add_argument("--only", default="1,2,3,4")
ap.add_argument("--pct", type=int, default=100)
args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
os.makedirs(args.out, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
LAYERS = 8


def lin(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return np.array([x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c])


FUR, ROOT, TEAL, FOOT, EYE, BLUSH = (lin(h) for h in ("FBFAF7", "B4B1D0", "6FD3CF", "D9C3D3", "171326", "F2B8C4"))


def ramp(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def link(name, verts, faces):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


def sphere(centre, radii, sub=5, shape=None):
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
    ob = bpy.data.objects.new("s", me)
    scene.collection.objects.link(ob)
    return ob


def chain(points, radii):
    """Overlapping spheres along a curve: a soft tapered plume."""
    out = []
    p = [np.array(q, float) for q in points]
    for i in range(24):
        t = i / 23
        a = p[0] * (1 - t) ** 2 + p[1] * 2 * t * (1 - t) + p[2] * t * t
        r = np.interp(t, np.linspace(0, 1, len(radii)), radii)
        out.append(sphere(a, (r, r, r), 3))
    return out


def foot_parts(feet):
    return [sphere(c, r, 4) for c, r in feet]


def fuse(parts):
    for o in scene.objects:
        o.select_set(o in parts)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    ob = parts[0]
    for kind, kw in (("REMESH", dict(mode="VOXEL", voxel_size=0.005)), ("SMOOTH", dict(factor=0.6, iterations=14))):
        m = ob.modifiers.new(kind, kind)
        for k, v in kw.items():
            setattr(m, k, v)
        bpy.ops.object.modifier_apply(modifier=m.name)
    ob.data.shade_smooth()
    return ob


# ------------------------------------------------------------------ materials
SUN = Vector((0.40, -0.70, 0.60)).normalized()
noise = bpy.data.images.load(os.path.abspath(args.noise))
noise.colorspace_settings.name = "Non-Color"


def material(name, fur=False, flat=None, gloss=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    L = nt.links.new

    def node(kind, **kw):
        n = nt.nodes.new(kind)
        for k, v in kw.items():
            setattr(n, k, v)
        return n

    def math_(op, a, b):
        n = node("ShaderNodeMath", operation=op)
        for i, v in enumerate((a, b)):
            if isinstance(v, bpy.types.NodeSocket):
                L(v, n.inputs[i])
            else:
                n.inputs[i].default_value = v
        return n.outputs[0]

    def vec(op, a, b):
        n = node("ShaderNodeVectorMath", operation=op)
        for i, v in enumerate((a, b)):
            if isinstance(v, bpy.types.NodeSocket):
                L(v, n.inputs[i])
            else:
                n.inputs[i].default_value = v
        return n.outputs["Value" if op == "DOT_PRODUCT" else "Vector"]

    def mix(f, a, b):
        n = node("ShaderNodeMix", data_type="RGBA")
        for sock, v in ((n.inputs[0], f), (n.inputs[6], a), (n.inputs[7], b)):
            if isinstance(v, bpy.types.NodeSocket):
                L(v, sock)
            else:
                sock.default_value = v
        return n.outputs[2]

    out = node("ShaderNodeOutputMaterial")
    em = node("ShaderNodeEmission")
    if flat is not None:
        em.inputs["Color"].default_value = (*flat, 1)
        L(em.outputs[0], out.inputs[0])
        return m
    att = node("ShaderNodeAttribute", attribute_name="Col")
    geo = node("ShaderNodeNewGeometry")
    albedo = att.outputs["Color"]
    alpha = None
    if fur:
        lay = node("ShaderNodeAttribute", attribute_name="layer").outputs["Fac"]
        tc = node("ShaderNodeTexCoord")
        tex = node("ShaderNodeTexImage", image=noise, projection="BOX", projection_blend=0.0)
        L(vec("MULTIPLY", tc.outputs["Object"], (4.5, 4.5, 4.5)), tex.inputs["Vector"])
        sep = node("ShaderNodeSeparateColor")
        L(tex.outputs["Color"], sep.inputs[0])
        alpha = math_("GREATER_THAN", math_("SUBTRACT", sep.outputs[0], math_("MULTIPLY", lay, 0.72)), 0.0)
        shade = mix(lay, (*ROOT, 1), (*FUR, 1))
        # attribute colour is relative to white fur, so accents keep the root->tip gradient
        albedo = vec("MULTIPLY", shade, vec("DIVIDE", albedo, tuple(FUR)))
    nrm = geo.outputs["Normal"]
    wrap = math_("MAXIMUM", math_("MULTIPLY", math_("ADD", vec("DOT_PRODUCT", nrm, tuple(SUN)), 1.0), 0.5), 0.0)
    sun = vec("MULTIPLY", tuple(lin("FFE6BF") * 0.72), mix(wrap, (0, 0, 0, 1), (1, 1, 1, 1)))
    sz = node("ShaderNodeSeparateXYZ")
    L(nrm, sz.inputs[0])
    amb = mix(math_("ADD", math_("MULTIPLY", sz.outputs[2], 0.5), 0.5), (*(lin("8886B4") * 0.55), 1), (*(lin("CFE0F0") * 0.62), 1))
    col = vec("MULTIPLY", albedo, vec("ADD", sun, amb))
    if gloss:
        hv = vec("NORMALIZE", vec("ADD", geo.outputs["Incoming"], tuple(SUN)), (0, 0, 0))
        spec = math_("MULTIPLY", math_("POWER", math_("MAXIMUM", vec("DOT_PRODUCT", nrm, hv), 0.0), 80.0), gloss)
        col = vec("ADD", col, mix(spec, (0, 0, 0, 1), (1, 1, 1, 1)))
    L(col, em.inputs["Color"])
    shader = em.outputs[0]
    if alpha is not None:
        tr = node("ShaderNodeBsdfTransparent")
        ms = node("ShaderNodeMixShader")
        L(alpha, ms.inputs[0])
        L(tr.outputs[0], ms.inputs[1])
        L(shader, ms.inputs[2])
        shader = ms.outputs[0]
    L(shader, out.inputs[0])
    return m


M_SKIN, M_FUR = material("skin"), material("fur", fur=True)
M_EYE, M_GLINT = material("eye", gloss=0.12), material("glint", flat=(1, 1, 1))


def paint(ob, cols):
    a = ob.data.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    a.data.foreach_set("color", np.c_[cols, np.ones(len(cols))].astype(np.float32).ravel())


# ------------------------------------------------------------------ the four studies
def galet():
    """1: long low pebble, flat underside, nothing sticking out."""
    def f(c):
        x, y, z = c
        k = 1 + 0.07 * (-y)                       # a little fuller at the front
        zz = (z if z > 0 else -(abs(z) ** 0.55) * 0.62) * (1 + 0.10 * (-y))
        t = max(y, 0) ** 3
        return np.array((x * k * (1 - 0.45 * t), y * (1 + 0.10 * t), zz * (1 - 0.25 * t) + 0.45 * t))
    return dict(parts=[sphere((0, 0, 0.125), (0.165, 0.250, 0.165), 6, f)], eyes=(0.058, 0.168), teal=None,
                feet=[], length=0.030, plume=(0, 0.25, 0.14))


def goutte():
    """2: upright drop, heavy round bottom, two tiny feet, one curled wisp on top."""
    def f(c):
        x, y, z = c
        k = 1 - 0.30 * max(z, 0) ** 1.6 + 0.05 * max(-z, 0)
        u = max(z, 0)
        return np.array((x * k + 0.55 * u ** 5, y * k + 0.10 * u ** 3, z + 0.34 * u ** 7 - 0.16 * u ** 14))
    parts = [sphere((0, 0, 0.215), (0.180, 0.170, 0.205), 6, f)]
    return dict(parts=parts, eyes=(0.056, 0.245), teal=(0.099, 0.017, 0.467),
                feet=[((s * 0.074, -0.122, 0.026), (0.040, 0.058, 0.030)) for s in (-1, 1)], length=0.024)


def cloche():
    """3: tall soft dune, wide flat base (bottom NOT round), no feet, small puff behind."""
    def f(c):
        x, y, z = c
        if z < 0:
            k = (1 - abs(z) ** 4) ** 0.25 / max(math.sqrt(1 - z * z), 1e-3)
            k = min(k, 2.5)
            return np.array((x * k, y * k, z * 0.42))
        k = 1 - 0.20 * z ** 1.5
        return np.array((x * k, y * k + 0.14 * z ** 3, z * 1.30))
    parts = [sphere((0, 0, 0.100), (0.172, 0.165, 0.235), 6, f)]
    return dict(parts=parts, eyes=(0.052, 0.215), teal=None, teal_low=None,
                feet=[], length=0.034)


def graine():
    """4: tilted elongated seed, round bottom, small feet, soft plume streaming back."""
    tilt = math.radians(-30)
    R = np.array(((1, 0, 0), (0, math.cos(tilt), -math.sin(tilt)), (0, math.sin(tilt), math.cos(tilt))))

    def f(c):
        p = c * np.array((0.150, 0.150, 0.215))
        u = max(c[2], 0)
        p[:2] *= 1 - 0.10 * u ** 2
        p = R @ p
        t = max(c[1] * 0.6 + c[2] * 0.8, 0) ** 6            # upper back
        return p + np.array((0, 0.135 * t, 0.030 * t))
    parts = [sphere((0, 0, 0.240), (1, 1, 1), 6, f)]
    return dict(parts=parts, eyes=(0.052, 0.285), teal=None, tip_back=True,
                feet=[((s * 0.072, -0.075, 0.028), (0.038, 0.072, 0.032)) for s in (-1, 1)], length=0.022)


def build(spec):
    body = fuse(spec["parts"] + foot_parts(spec["feet"]))
    me = body.data
    P = np.array([v.co for v in me.vertices])
    N = np.array([v.normal for v in me.vertices])
    if spec.get("teal") is None and spec.get("tip_back"):
        spec["teal"] = P[np.argmax(P[:, 1] + 0.6 * P[:, 2])]
    bvh = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
    ex, ez = spec["eyes"]
    eyes = []
    for s in (-1, 1):
        hit, n, _, _ = bvh.ray_cast(Vector((s * ex, -1, ez)), Vector((0, 1, 0)))
        look = (n * 0.4 + Vector((0, -1, 0)) * 0.6).normalized()
        eyes.append((hit, look))
    L = np.full(len(P), spec["length"])
    # longer at the back and bottom edge, shorter on the face
    L *= 1 + 0.45 * ramp(-0.02, 0.15, P[:, 1]) - 0.40 * ramp(-0.04, -0.14, P[:, 1]) * ramp(0.06, 0.16, P[:, 2])
    col = np.tile(FUR, (len(P), 1))
    for hit, _ in eyes:
        d = np.linalg.norm((P - np.array(hit)) * (1, 0.5, 1), axis=1)
        L *= 0.06 + 0.94 * ramp(0.022, 0.060, d)
    for s in (-1, 1):
        d = np.linalg.norm((P - np.array(eyes[(s + 1) // 2][0]) - (s * 0.032, 0, -0.033)) * (1, 0.5, 1.5), axis=1)
        col += (BLUSH - col) * (0.55 * (1 - ramp(0.008, 0.034, d)))[:, None]
    for key, mirror, radius in (("teal", False, 0.085), ("teal_low", True, 0.085)):
        if spec.get(key) is not None:
            Q = P.copy()
            if mirror:
                Q[:, 0] = np.abs(Q[:, 0])
            w = 1 - ramp(radius * 0.45, radius, np.linalg.norm(Q - spec[key], axis=1))
            col += (TEAL - col) * w[:, None]
    L *= 0.35 + 0.65 * ramp(0.0, 0.05, P[:, 2])
    for c, r in spec["feet"]:
        d = np.linalg.norm((P - c) / r, axis=1)
        k = 1 - ramp(1.0, 1.5, d)
        L *= 1 - 0.65 * k
        col += (FOOT - col) * (0.55 * k * (1 - ramp(0.010, 0.040, P[:, 2])))[:, None]
    me.materials.append(M_SKIN)
    paint(body, col * ((0.80 + 0.20 * ramp(0.0, 0.16, P[:, 2]))[:, None]))
    base = col * ((0.80 + 0.20 * ramp(0.0, 0.16, P[:, 2]))[:, None])
    # shells: one mesh, all layers
    faces = [list(p.vertices) for p in me.polygons]
    nv = len(P)
    droop = np.array((0.0, 0.004, -0.006))
    verts, allf, layer, cols = [], [], [], []
    for k in range(LAYERS):
        u = (k + 1) / LAYERS
        verts.extend(P + N * (L * u)[:, None] + droop * (u * u) * (L / spec["length"])[:, None])
        allf.extend([i + k * nv for i in f] for f in faces)
        layer.extend([u] * nv)
        cols.extend(base)
    fur = link("fur", [Vector(v) for v in verts], allf)
    fur.data.attributes.new("layer", "FLOAT", "POINT").data.foreach_set("value", np.array(layer, np.float32))
    paint(fur, np.array(cols))
    fur.data.materials.append(M_FUR)
    objs = [body, fur]
    for hit, look in eyes:
        q = Vector((0, -1, 0)).rotation_difference(look)
        c = hit - look * 0.001
        e = sphere((0, 0, 0), (1, 1, 1), 4)
        for v in e.data.vertices:
            v.co = q @ Vector((v.co.x * 0.0185, v.co.y * 0.011, v.co.z * 0.023)) + c
        e.data.shade_smooth()
        paint(e, np.tile(EYE, (len(e.data.vertices), 1)))
        e.data.materials.append(M_EYE)
        objs.append(e)
        for dx, dz, r in ((0.0058, 0.0080, 0.0058), (-0.0052, -0.0075, 0.0026)):
            g = sphere(c + q @ Vector((dx, -0.0105, dz)), (r, r * 0.4, r), 3)
            g.data.materials.append(M_GLINT)
            objs.append(g)
    return objs


# ------------------------------------------------------------------ stage
world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (*lin("7FA9CF"), 1)
cam_data = bpy.data.cameras.new("cam")
cam_data.type, cam_data.ortho_scale = "ORTHO", 0.80
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam
ground = link("ground", [(-3, -3, 0), (3, -3, 0), (3, 3, 0), (-3, 3, 0)], [[0, 1, 2, 3]])
ground.data.materials.append(material("ground", flat=lin("7E9C66")))
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
prefs.compute_device_type = "OPTIX"
prefs.get_devices()
for d in prefs.devices:
    d.use = d.type == "OPTIX"
assert any(d.use for d in prefs.devices), "no GPU"
print("DEVICES", [(d.name, d.type, d.use) for d in prefs.devices])
scene.cycles.device = "GPU"
scene.cycles.samples = 24
scene.cycles.use_denoising = False
scene.cycles.use_adaptive_sampling = False
scene.cycles.transparent_max_bounces = 64
scene.view_settings.view_transform = "Standard"
scene.render.resolution_x = scene.render.resolution_y = 1200
scene.render.resolution_percentage = args.pct

for idx, fn in enumerate((galet, goutte, cloche, graine), 1):
    if str(idx) not in args.only.split(","):
        continue
    objs = build(fn())
    # soft contact shadow
    ys = [v.co.y for v in objs[0].data.vertices]
    sh = []
    for i in range(9):
        k, w = 1.05 - 0.065 * i, ((i + 1) / 9) ** 1.3
        mid, half = (max(ys) + min(ys)) / 2, (max(ys) - min(ys)) / 2
        o = sphere((0, mid, 0.0004 + i * 0.0002), (0.20 * k, half * k, 0.0001), 5)
        o.data.materials.append(material(f"sh{idx}{i}", flat=lin("7E9C66") * (1 - w) + lin("4F6650") * w))
        sh.append(o)
    for view, az in (("front", 0), ("side", 90)):
        a, el = math.radians(az), math.radians(5)
        d = Vector((math.sin(a) * math.cos(el), -math.cos(a) * math.cos(el), math.sin(el)))
        target = Vector((0, 0.04 if az else 0, 0.245))
        cam.location = target + d * 3
        cam.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
        scene.render.filepath = os.path.join(args.out, f"s{idx}_{view}.png")
        bpy.ops.render.render(write_still=True)
        print("RENDERED", idx, view, flush=True)
    for o in objs + sh:
        bpy.data.objects.remove(o)

if args.only == "1,2,3,4":
    print("DONE")
