"""Pompli, the hero: model, render and export (Blender 5.x, headless).

    blender -b --factory-startup --python-exit-code 1 -P pompli.py -- \
        --out DIR [--views a,b] [--pct 100] [--samples 96] [--glb FILE] [--blend FILE]

Axes: metres, Z up, the character faces -Y, its left is +X (art direction 6.2).
The strand fur is for renders only; the game gets `pompli_fur` (shell layers).
"""
import argparse
import math
import os
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector, noise
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--views", default="three_quarter,front,side")
ap.add_argument("--pct", type=int, default=100)
ap.add_argument("--samples", type=int, default=96)
ap.add_argument("--strands", type=int, default=170000)
ap.add_argument("--glb")
ap.add_argument("--blend")
args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
os.makedirs(args.out, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
rng = np.random.default_rng(7)


def lin(hexa):
    c = [int(hexa[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return np.array([x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c])


FUR, SUN, SHADE, HOLLOW = lin("F2F3F7"), lin("FBFAF7"), lin("B9B7D6"), lin("8280AE")
PINK, TEAL, NOSE, MOUTH, EYE = lin("E89AA6"), lin("6FD3CF"), lin("3B2A45"), lin("C76B7C"), lin("171326")


# ---------------------------------------------------------------- body (SDF)
def ellipsoid(P, c, r):
    q = P - np.array(c, np.float32)
    r = np.array(r, np.float32)
    k0 = np.linalg.norm(q / r, axis=-1)
    k1 = np.linalg.norm(q / (r * r), axis=-1)
    return k0 * (k0 - 1) / np.maximum(k1, 1e-6)


def cone(P, a, b, r1, r2):
    a, b = np.array(a, np.float32), np.array(b, np.float32)
    ab = b - a
    t = np.clip((P - a) @ ab / float(ab @ ab), 0, 1)
    return np.linalg.norm(P - a - t[..., None] * ab, axis=-1) - (r1 + (r2 - r1) * t)


def smin(a, b, k):
    h = np.maximum(k - np.abs(a - b), 0) / k
    return np.minimum(a, b) - h ** 3 * k / 6


def catmull(pts, t):
    n = len(pts) - 1
    i = min(int(t * n), n - 1)
    u = t * n - i
    p0, p1 = np.array(pts[max(i - 1, 0)]), np.array(pts[i])
    p2, p3 = np.array(pts[i + 1]), np.array(pts[min(i + 2, n)])
    return 0.5 * (2 * p1 + (p2 - p0) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u
                  + (3 * p1 - p0 - 3 * p2 + p3) * u ** 3)


TAIL = [(0, 0.24, 0.34), (0, 0.38, 0.39), (0, 0.50, 0.43), (0, 0.63, 0.42), (0, 0.77, 0.37)]


def body_sdf(P):
    # trunk: deep chest, tucked waist, round haunches, arched back
    d = ellipsoid(P, (0, -0.085, 0.308), (0.130, 0.150, 0.136))
    d = smin(d, ellipsoid(P, (0, -0.075, 0.368), (0.082, 0.090, 0.068)), 0.05)      # withers
    d = smin(d, ellipsoid(P, (0, 0.050, 0.324), (0.104, 0.140, 0.106)), 0.09)
    d = smin(d, ellipsoid(P, (0, 0.180, 0.325), (0.132, 0.122, 0.128)), 0.07)
    d = smin(d, cone(P, (0, -0.13, 0.36), (0, -0.23, 0.50), 0.100, 0.088), 0.05)
    # head: wider than tall, flattened crown
    head = ellipsoid(P, (0, -0.268, 0.545), (0.164, 0.140, 0.137))
    head = np.maximum(head, P[..., 2] - 0.676)
    head = smin(head, ellipsoid(P, (0, -0.380, 0.505), (0.052, 0.072, 0.040)), 0.042)      # muzzle
    head = smin(head, cone(P, (0, -0.355, 0.565), (0, -0.425, 0.522), 0.030, 0.017), 0.030)   # bridge
    head = smin(head, ellipsoid(P, (0, -0.375, 0.470), (0.038, 0.048, 0.022)), 0.024)      # chin
    for s in (-1, 1):
        head = smin(head, ellipsoid(P, (s * 0.024, -0.431, 0.495), (0.029, 0.029, 0.023)), 0.011)
    for s in (-1, 1):
        head = smin(head, ellipsoid(P, (s * 0.080, -0.320, 0.495), (0.070, 0.062, 0.052)), 0.05)
        for a, b, r in (((0.10, -0.285, 0.525), (0.205, -0.228, 0.530), 0.030),
                        ((0.10, -0.290, 0.492), (0.224, -0.228, 0.466), 0.038),
                        ((0.08, -0.290, 0.468), (0.168, -0.240, 0.424), 0.028)):
            head = smin(head, cone(P, (s * a[0], a[1], a[2]), (s * b[0], b[1], b[2]), r, 0.003), 0.016)
    for s in (-1, 1):
        head = smin(head, cone(P, (s * 0.042, -0.392, 0.596), (s * 0.104, -0.374, 0.584), 0.010, 0.008), 0.030)  # brow
        socket = ellipsoid(P, (s * 0.073, -0.420, 0.552), (0.031, 0.028, 0.031))
        head = -smin(-head, socket, 0.016)
    d = smin(d, head, 0.030)
    # legs: readable shoulder / elbow / wrist and hip / knee / hock
    for s in (-1, 1):
        leg = cone(P, (s * 0.085, -0.115, 0.290), (s * 0.108, -0.092, 0.165), 0.064, 0.036)
        leg = smin(leg, cone(P, (s * 0.108, -0.092, 0.165), (s * 0.112, -0.135, 0.058), 0.036, 0.029), 0.015)
        leg = smin(leg, ellipsoid(P, (s * 0.106, -0.078, 0.172), (0.031, 0.040, 0.034)), 0.020)
        paw = ellipsoid(P, (s * 0.114, -0.150, 0.033), (0.052, 0.062, 0.033))
        for i in (-1, 0, 1):
            toe = (s * 0.114 + i * 0.035, -0.213 + abs(i) * 0.017, 0.024)
            paw = smin(paw, ellipsoid(P, toe, (0.0175, 0.031, 0.023)), 0.005)
        leg = smin(leg, paw, 0.028)
        d = smin(d, leg, 0.040)
        hind = cone(P, (s * 0.092, 0.175, 0.300), (s * 0.128, 0.105, 0.182), 0.086, 0.050)
        hind = smin(hind, cone(P, (s * 0.128, 0.105, 0.182), (s * 0.122, 0.225, 0.092), 0.047, 0.028), 0.022)
        hind = smin(hind, cone(P, (s * 0.122, 0.225, 0.092), (s * 0.122, 0.160, 0.040), 0.028, 0.033), 0.012)
        foot = ellipsoid(P, (s * 0.123, 0.135, 0.033), (0.057, 0.086, 0.033))
        for i in (-1, 0, 1):
            toe = (s * 0.123 + i * 0.036, 0.055 + abs(i) * 0.019, 0.023)
            foot = smin(foot, ellipsoid(P, toe, (0.018, 0.032, 0.022)), 0.005)
        hind = smin(hind, foot, 0.022)
        d = smin(d, hind, 0.038)
    # tail: flat fluffy paddle
    tail = np.full(P.shape[:-1], 1.0, np.float32)
    for t in np.linspace(0, 1, 40):
        c = catmull(TAIL, float(t))
        w = np.interp(t, [0, 0.18, 0.45, 0.70, 0.88, 1], [0.052, 0.044, 0.072, 0.096, 0.082, 0.028])
        h = np.interp(t, [0, 0.18, 0.45, 0.70, 0.88, 1], [0.052, 0.040, 0.042, 0.042, 0.030, 0.014])
        tail = np.minimum(tail, ellipsoid(P, c, (w, 0.040, h)))
    d = smin(d, tail, 0.045)
    return np.maximum(d, 0.004 - P[..., 2])          # flat soles


def surface_nets(sdf, lo, hi, h):
    axes = [np.arange(lo[i], hi[i] + h, h, dtype=np.float32) for i in range(3)]
    P = np.stack(np.meshgrid(*axes, indexing="ij"), -1)
    F = sdf(P)
    inside = F < 0
    cells = tuple(n - 1 for n in F.shape)
    acc = np.zeros(cells + (3,), np.float64)
    cnt = np.zeros(cells, np.int32)
    for ax in range(3):
        a = [slice(None)] * 3
        b = [slice(None)] * 3
        a[ax], b[ax] = slice(0, -1), slice(1, None)
        cross = inside[tuple(a)] != inside[tuple(b)]
        idx = np.argwhere(cross)
        fa, fb = F[tuple(a)][cross], F[tuple(b)][cross]
        pt = P[tuple(a)][cross].astype(np.float64)
        pt[:, ax] += h * fa / (fa - fb)
        o1, o2 = [i for i in range(3) if i != ax]
        for d1 in (0, -1):
            for d2 in (0, -1):
                c = idx.copy()
                c[:, o1] += d1
                c[:, o2] += d2
                ok = np.all((c >= 0) & (c < np.array(cells)), axis=1)
                key = tuple(c[ok].T)
                np.add.at(acc, key, pt[ok])
                np.add.at(cnt, key, 1)
    used = cnt > 0
    vid = -np.ones(cells, np.int64)
    vid[used] = np.arange(used.sum())
    verts = acc[used] / cnt[used][:, None]
    faces = []
    for ax in range(3):
        o1, o2 = (ax + 1) % 3, (ax + 2) % 3
        a = [slice(None)] * 3
        b = [slice(None)] * 3
        a[ax], b[ax] = slice(0, -1), slice(1, None)
        cross = inside[tuple(a)] != inside[tuple(b)]
        for e in np.argwhere(cross):
            if e[o1] == 0 or e[o2] == 0 or e[o1] >= cells[o1] or e[o2] >= cells[o2]:
                continue
            q = []
            for d1, d2 in ((-1, -1), (0, -1), (0, 0), (-1, 0)):
                c = e.copy()
                c[o1] += d1
                c[o2] += d2
                q.append(vid[tuple(c)])
            faces.append(q if inside[tuple(e)] else q[::-1])
    return verts.tolist(), [[int(i) for i in f] for f in faces]


def new_obj(name, verts, faces, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    if smooth:
        me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


def select_only(ob):
    for o in scene.objects:
        o.select_set(False)
    bpy.context.view_layer.objects.active = ob
    ob.select_set(True)


def apply_mod(ob, kind, **kw):
    m = ob.modifiers.new(kind, kind)
    for k, v in kw.items():
        setattr(m, k, v)
    select_only(ob)
    bpy.ops.object.modifier_apply(modifier=m.name)


def tris(ob):
    return sum(len(p.vertices) - 2 for p in ob.data.polygons)


def build_body():
    verts, faces = surface_nets(body_sdf, (-0.27, -0.47, -0.01), (0.27, 0.86, 0.72), 0.0055)
    ob = new_obj("pompli_body", verts, faces)
    apply_mod(ob, "REMESH", mode="VOXEL", voxel_size=0.006)     # watertight input for quadriflow
    apply_mod(ob, "SMOOTH", factor=0.5, iterations=4)
    # quad remesh (even loops for skinning), then keep +X and mirror: exact symmetry
    select_only(ob)
    result = bpy.ops.object.quadriflow_remesh(target_faces=5200, seed=3)
    assert "FINISHED" in result, result
    bm = bmesh.new()
    bm.from_mesh(ob.data)
    geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
    bmesh.ops.bisect_plane(bm, geom=geom, plane_co=(0, 0, 0), plane_no=(1, 0, 0),
                           clear_inner=True, dist=0.0015)
    for v in bm.verts:
        if abs(v.co.x) < 0.0015:
            v.co.x = 0
    bm.to_mesh(ob.data)
    bm.free()
    apply_mod(ob, "MIRROR", use_clip=True, merge_threshold=0.0008)
    ob.data.shade_smooth()
    return ob


# ---------------------------------------------------------------- ears
def ear(s):
    base, tip = Vector((s * 0.098, -0.235, 0.628)), Vector((s * 0.208, -0.145, 0.752))
    axis = (tip - base).normalized()
    front = Vector((s * 0.25, -1, 0.15))
    front = (front - axis * front.dot(axis)).normalized()
    side = axis.cross(front).normalized()
    nr, ns = 12, 16
    verts, cols, faces = [], [], []
    for i in range(nr):
        t = i / (nr - 1) * 0.97
        c = base.lerp(tip, t) + Vector((0, 0.022, -0.004)) * (t * t)
        w = 0.055 * (1 - t ** 1.9) * (0.82 + 0.5 * math.sin(math.pi * min(t * 1.3, 1)) * 0.5) + 0.006
        th = 0.017 * (1 - t) + 0.005
        for j in range(ns):
            a = 2 * math.pi * j / ns
            x, y = math.cos(a), math.sin(a)
            cup = 1.35 * th * max(0, 1 - x * x) if y > 0 else 0.0
            verts.append(c + side * (x * w) + front * (y * th - cup * 0.85))
            col = FUR.copy()
            if y > 0.2 and abs(x) < 0.75 and 0.12 < t < 0.78:
                col = FUR + (PINK - FUR) * max(0, 1 - abs(x) / 0.85) ** 0.4 * min(1, (0.8 - t) * 4)
            if t > 0.70:
                col = FUR + (TEAL - FUR) * min(1, (t - 0.70) / 0.12)
            cols.append(col)
    for i in range(nr - 1):
        for j in range(ns):
            a, b = i * ns + j, i * ns + (j + 1) % ns
            faces.append([a, b, b + ns, a + ns])
    end = len(verts)
    verts.append(base.lerp(tip, 1.0) + Vector((0, 0.022, -0.004)))
    cols.append(TEAL.copy())
    for j in range(ns):
        faces.append([(nr - 1) * ns + j, (nr - 1) * ns + (j + 1) % ns, end])
    faces.append(list(range(ns))[::-1])
    return new_obj("ear", verts, faces), cols


def paint(ob, cols):
    att = ob.data.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    att.data.foreach_set("color", np.array([[*c, 1] for c in cols], np.float32).ravel())
    ob.data.color_attributes.active_color = att


def body_colors(P, N):
    col = np.tile(FUR, (len(P), 1))

    def mix(mask, to):
        col[:] = col + (to - col) * np.clip(mask, 0, 1)[:, None]

    mix((-N[:, 2] - 0.25) * 1.1, SHADE)                             # belly, undersides
    mix((P[:, 2] - 0.45) * 2.0 * np.clip(N[:, 2], 0, 1), SUN)       # sunlit crown
    mix((P[:, 1] - 0.585) / 0.10, TEAL)                             # tail tip
    mix(((0.014 - P[:, 2]) / 0.008) * (N[:, 2] < -0.6), PINK)       # pads
    return col


# ---------------------------------------------------------------- materials
def material(name, color=None, rough=0.7, vertex=False, spec=0.3, emit=0.0, coat=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    if vertex:
        a = nt.nodes.new("ShaderNodeAttribute")
        a.attribute_name = "Col"
        nt.links.new(a.outputs["Color"], b.inputs["Base Color"])
    else:
        b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Specular IOR Level"].default_value = spec
    b.inputs["Coat Weight"].default_value = coat
    if emit:
        b.inputs["Emission Color"].default_value = (*color, 1)
        b.inputs["Emission Strength"].default_value = emit
    return m


# ---------------------------------------------------------------- assemble
body = build_body()
P = np.array([v.co for v in body.data.vertices])
N = np.array([v.normal for v in body.data.vertices])
paint(body, body_colors(P, N))
ears = []
for s in (-1, 1):
    ob, cols = ear(s)
    paint(ob, cols)
    ears.append(ob)
claw_base = []
for s in (-1, 1):
    for i in (-1, 0, 1):
        claw_base.append(Vector((s * 0.114 + i * 0.035, -0.232 + abs(i) * 0.017, 0.018)))
        claw_base.append(Vector((s * 0.123 + i * 0.036, 0.035 + abs(i) * 0.019, 0.017)))
for c in claw_base:
    tipc = c + Vector((0, -0.013, -0.010))
    vs = [c + Vector((0.0048 * math.cos(a), 0, 0.0055 * math.sin(a))) for a in (k * math.pi / 3 for k in range(6))]
    fs = [[k, (k + 1) % 6, 6] for k in range(6)] + [[5, 4, 3, 2, 1, 0]]
    cl = new_obj("claw", vs + [tipc], fs)
    paint(cl, [lin("6B5F85")] * 7)
    ears.append(cl)
select_only(body)
for e in ears:
    e.select_set(True)
bpy.ops.object.join()
skin = material("pompli_skin", vertex=True, rough=0.85)
body.data.materials.clear()
body.data.materials.append(skin)
for p in body.data.polygons:
    p.material_index = 0

bvh = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())


def front_hit(x, z):
    hit, normal, _, _ = bvh.ray_cast(Vector((x, -1.0, z)), Vector((0, 1, 0)))
    assert hit is not None, (x, z)
    return hit, normal


def blob(name, centre, radii, mat, normal=None, sub=3, shape=None):
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=sub, radius=1)
    q = (-Vector((0, 1, 0))).rotation_difference(normal) if normal else None
    for v in bm.verts:
        co = v.co.copy()
        if shape:
            co = shape(co)
        co = Vector((co.x * radii[0], co.y * radii[1], co.z * radii[2]))
        if q:
            co = q @ co
        v.co = co + centre
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.shade_smooth()
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    scene.collection.objects.link(ob)
    return ob


eye_mat = material("eye", vertex=True, rough=0.04, spec=0.5, coat=0.5)
iris_mat = material("iris", lin("4A3566"), rough=0.1, spec=0.5, coat=0.4)
glint_mat = material("glint", np.array([1.0, 1.0, 1.0]), emit=1.6)
nose_mat = material("nose", lin("5C4060"), rough=0.42, spec=0.45)
mouth_mat = material("mouth", lin("5A3F5C"), rough=0.6)
rim_mat = material("rim", lin("3A2D4C"), rough=0.55)
whisker_mat = material("whisker", SHADE, rough=0.5)

face_parts, eyes = [], []
EYE_X, EYE_Z = 0.069, 0.550
EW, EH = 0.0250, 0.0268
for s in (-1, 1):
    hit, n = front_hit(s * EYE_X, EYE_Z)
    look = (n * 0.35 + Vector((0, -1, 0)) * 0.65).normalized()
    c = hit + look * 0.0025
    eyes.append(c)

    def almond(co, s=s):        # outer corner lifted, inner corner slightly pointed
        u = co.x * s
        return Vector((co.x, co.y, co.z * (1 - 0.16 * co.x * co.x) + 0.17 * u))

    eye = blob("eye", c, (EW, 0.0125, EH), eye_mat, look, 4 if False else 3, almond)
    inv = (-Vector((0, 1, 0))).rotation_difference(look).inverted()
    cols = []
    for v in eye.data.vertices:
        l = inv @ (v.co - c)
        low = max(0.0, 1 - math.hypot(l.x / (EW * 0.85), (l.z + EH * 0.45) / (EH * 0.6)))
        cols.append(EYE + (lin("6A4C8C") - EYE) * min(1.0, low * 1.5))
    paint(eye, cols)
    face_parts.append(eye)
    q = (-Vector((0, 1, 0))).rotation_difference(look)

    def on_eye(dx, dz, lift=0.0004, c=c, q=q):
        k = 1 - (dx / EW) ** 2 - (dz / EH) ** 2
        return c + q @ Vector((dx, -0.0125 * math.sqrt(max(k, 0)) - lift, dz))

    face_parts.append(blob("glint", on_eye(0.0062, 0.0090), (0.0058, 0.0022, 0.0062), glint_mat, look, 2))
    face_parts.append(blob("glint_small", on_eye(-0.0060, -0.0078), (0.0026, 0.0012, 0.0026), glint_mat, look, 2))


def tri_shape(co):
    k = 1.0 + 0.45 * co.z          # wider at the top, soft point below
    return Vector((co.x * k, co.y, co.z))


hit, n = front_hit(0, 0.511)
nose_at = hit + Vector((0, -0.001, 0))
face_parts.append(blob("nose", nose_at, (0.0152, 0.0105, 0.0108), nose_mat, None, 3, tri_shape))
for s in (-1, 1):
    face_parts.append(blob("nostril", nose_at + Vector((s * 0.0072, -0.0092, -0.0006)),
                           (0.0033, 0.0022, 0.0024), rim_mat, None, 2))


def tube(name, pts, radius, mat):
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 0
    cu.resolution_u = 1
    cu.use_fill_caps = True
    sp = cu.splines.new("POLY")
    sp.points.add(len(pts) - 1)
    for i, (p, pt) in enumerate(zip(sp.points, pts)):
        p.co = (*pt, 1)
        p.radius = 0.45 + 0.55 * math.sin(math.pi * (i + 0.5) / len(pts))
    ob = bpy.data.objects.new(name, cu)
    scene.collection.objects.link(ob)
    select_only(ob)
    bpy.ops.object.convert(target="MESH")
    ob = bpy.context.view_layer.objects.active
    ob.data.materials.clear()
    ob.data.materials.append(mat)
    return ob


def on_face(x, z, lift=0.0026):
    hit, n = front_hit(x, z)
    return hit + Vector((0, -lift, 0))


# small "w" mouth, philtrum, and a few whiskers (an animal, not a toy)
for s in (-1, 1):
    pts = []
    for i in range(7):
        t = i / 6
        x = s * 0.023 * t
        z = 0.4815 - 0.0062 * math.sin(math.pi * min(t * 1.15, 1)) + 0.0040 * t * t
        pts.append(on_face(x, z, 0.0006))
    face_parts.append(tube("mouth", pts, 0.0017, mouth_mat))
    for k in range(4):
        root = on_face(s * (0.024 + 0.004 * k), 0.499 - 0.006 * k, 0.0)
        end = root + Vector((s * (0.100 - 0.012 * k), 0.028, 0.018 - 0.017 * k))
        mid = root.lerp(end, 0.5) + Vector((0, -0.016, 0.010))
        pts = [root * (1 - u) ** 2 + mid * 2 * u * (1 - u) + end * u * u for u in (0, .3, .65, 1)]
        w = tube("whisker", pts, 0.0009, whisker_mat)
        face_parts.append(w)
face_parts.append(tube("philtrum", [on_face(0, z, 0.0016) for z in (0.501, 0.491, 0.4815)], 0.0013, mouth_mat))

# upper lid: heavier above, tapering at both corners, outer corner lifted
for s, c in zip((-1, 1), eyes):
    pts = []
    for i in range(9):
        a = math.radians(-4 + 176 * i / 8)        # 0 = outer corner
        pts.append(c + Vector((s * 0.0258 * math.cos(a), -0.0078 - 0.002 * math.sin(a),
                               0.0268 * math.sin(a) + 0.0038 * math.cos(a))))
    face_parts.append(tube("lid", pts, 0.0027, rim_mat))

select_only(face_parts[0])
for o in face_parts:
    o.select_set(True)
bpy.ops.object.join()
face = bpy.context.view_layer.objects.active
face.name = face.data.name = "pompli_face"


# ---------------------------------------------------------------- fur lengths
def seg_dist(p, a, b):
    ab = b - a
    t = max(0, min(1, (p - a).dot(ab) / ab.length_squared))
    return (p - a - ab * t).length


NOSE_P = Vector((0, -0.445, 0.505))
MOUTH_P = Vector((0, -0.425, 0.478))


def smooth01(a, b, x):
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def fur_length(p, n):
    L = 0.022
    head = smooth01(0.42, 0.47, p.z) * smooth01(-0.13, -0.19, p.y)
    L += (0.018 - L) * head
    # face mask: very short around the features
    front = smooth01(-0.28, -0.35, p.y)
    L += (0.0095 - L) * front
    # cheek tufts
    cheek = smooth01(0.12, 0.19, abs(p.x)) * head * smooth01(0.56, 0.52, p.z)
    L += (0.027 - L) * cheek
    # crest
    crest = smooth01(0.055, 0.015, abs(p.x)) * smooth01(0.62, 0.67, p.z) * smooth01(-0.33, -0.28, p.y)
    L += (0.048 - L) * crest
    # chest ruff
    ruff = smooth01(0.12, 0.05, (p - Vector((0, -0.23, 0.36))).length - 0.02)
    L += (0.040 - L) * ruff
    # tail
    tail = smooth01(0.29, 0.40, p.y) * smooth01(0.22, 0.30, p.z)
    L += (0.038 - L) * tail
    # wind locks: nape mane, elbow feathering, haunch plume, tail end
    mane = smooth01(0.09, 0.02, abs(p.x)) * smooth01(-0.24, -0.18, p.y) * smooth01(0.02, -0.06, p.y) * smooth01(0.38, 0.46, p.z)
    L += (0.048 - L) * mane
    elbow = smooth01(0.075, 0.02, (p - Vector((math.copysign(0.11, p.x), -0.065, 0.185))).length)
    L += (0.045 - L) * elbow
    plume = smooth01(0.21, 0.28, p.y) * smooth01(0.13, 0.20, p.z) * smooth01(0.34, 0.28, p.y)
    L += (0.040 - L) * plume
    L += (0.052 - L) * smooth01(0.60, 0.74, p.y)
    # feet and lower legs: short
    L += (0.009 - L) * smooth01(0.15, 0.07, p.z)
    for c in eyes:
        d = math.hypot(p.x - c.x, p.z - c.z) if p.y < -0.33 else 1
        L *= smooth01(0.025, 0.048, d)
    L *= smooth01(0.020, 0.045, (p - NOSE_P).length)
    L *= smooth01(0.018, 0.040, (p - MOUTH_P).length)
    if any((p - c).length < 0.012 for c in claw_base) or (p.z < 0.014 and n.z < -0.6):
        L = 0.0
    return L


def flow(p, n):
    """Grooming direction: nose -> tail on the body, radial on the face, down the legs."""
    g = Vector((0, 1, -0.45))
    if p.y < -0.20 and p.z > 0.42:
        r = (p - NOSE_P).normalized()
        g = r + Vector((0, 0.35, -0.15))
    legs = smooth01(0.24, 0.13, p.z)
    g = g.lerp(Vector((0, 0.15, -1)), legs)
    if p.y > 0.34 and p.z > 0.25:
        g = Vector((p.x * 1.5, 1, -0.05))
    if p.z < 0.06:
        g = Vector((0, -1, -0.3))
    g -= n * g.dot(n)
    return g.normalized() if g.length > 1e-6 else Vector((0, 1, 0))


def strand_fur(count):
    me = body.data
    me.calc_loop_triangles()
    co = np.array([v.co for v in me.vertices])
    vn = np.array([v.normal for v in me.vertices])
    cols = np.empty(len(me.vertices) * 4, np.float32)
    me.color_attributes["Col"].data.foreach_get("color", cols)
    cols = cols.reshape(-1, 4)[:, :3]
    T = np.array([t.vertices for t in me.loop_triangles])
    area = np.array([t.area for t in me.loop_triangles])
    cen = co[T].mean(1)
    w = area.copy()
    w[(cen[:, 1] < -0.28) & (cen[:, 2] > 0.42)] *= 2.6      # denser short face fur
    w[cen[:, 2] < 0.10] *= 1.6
    pick = rng.choice(len(T), size=count, p=w / w.sum())
    r1, r2 = np.sqrt(rng.random(count)), rng.random(count)
    bary = np.stack([1 - r1, r1 * (1 - r2), r1 * r2], 1)
    pos = (co[T[pick]] * bary[..., None]).sum(1)
    nor = (vn[T[pick]] * bary[..., None]).sum(1)
    col = (cols[T[pick]] * bary[..., None]).sum(1)

    roots, tips_dir, lens, keep_col, normals = [], [], [], [], []
    for i in range(count):
        p, n = Vector(pos[i]), Vector(nor[i]).normalized()
        L = fur_length(p, n)
        if L < 0.0012:
            continue
        t = flow(p, n)
        lift = 0.45 if p.y > -0.30 else 0.40
        if L > 0.032:                       # long locks lie flatter and sweep with the wind
            lift = 0.22
        jitter = Vector(noise.noise_vector(p * 38)) * (0.45 - 0.30 * smooth01(0.10, 0.16, abs(p.x)) * smooth01(0.40, 0.45, p.z))
        d = (t + n * lift + jitter * 0.6).normalized()
        roots.append(p)
        tips_dir.append(d)
        normals.append(n)
        lens.append(L * (0.8 + 0.35 * rng.random()) * (1 + 0.55 * max(0, noise.noise(p * 30)) * smooth01(0.015, 0.035, L)))
        keep_col.append(col[i])
    n = len(roots)
    # locks: tips gather toward guide hairs, so the coat reads as fur, not felt
    guides = rng.choice(n, size=n // 70, replace=False)
    kd = KDTree(len(guides))
    for gi, i in enumerate(guides):
        kd.insert(roots[i], gi)
    kd.balance()
    K = 5
    pts = np.empty((n, K, 3), np.float32)
    for i in range(n):
        g = guides[kd.find(roots[i])[1]]
        gtip = roots[g] + tips_dir[g] * lens[g]
        for k in range(K):
            u = k / (K - 1)
            p = roots[i] + tips_dir[i] * (lens[i] * u) - normals[i] * (lens[i] * 0.22 * u * u)
            p = p.lerp(gtip, 0.48 * u * u * smooth01(0.008, 0.028, lens[i]))
            pts[i, k] = p
    cu = bpy.data.hair_curves.new("fur_render")
    cu.add_curves([K] * n)
    cu.attributes["position"].data.foreach_set("vector", pts.ravel())
    rad = np.tile(np.array([0.00042, 0.00038, 0.0003, 0.00019, 0.00004], np.float32), n)
    ra = cu.attributes.get("radius") or cu.attributes.new("radius", "FLOAT", "POINT")
    ra.data.foreach_set("value", rad)
    ca = cu.attributes.new("Col", "FLOAT_COLOR", "CURVE")
    ca.data.foreach_set("color", np.c_[np.array(keep_col), np.ones(n)].astype(np.float32).ravel())
    m = bpy.data.materials.new("strand")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    hb = nt.nodes.new("ShaderNodeBsdfHairPrincipled")
    hb.parametrization = "COLOR"
    hb.inputs["Roughness"].default_value = 0.38
    hb.inputs["Radial Roughness"].default_value = 0.6
    hb.inputs["Random Roughness"].default_value = 0.2
    a = nt.nodes.new("ShaderNodeAttribute")
    a.attribute_name = "Col"
    nt.links.new(a.outputs["Color"], hb.inputs["Color"])
    nt.links.new(hb.outputs[0], nt.nodes["Material Output"].inputs["Surface"])
    cu.materials.append(m)
    ob = bpy.data.objects.new("fur_render", cu)
    scene.collection.objects.link(ob)
    print("strands", n)
    return ob


# ---------------------------------------------------------------- game shells
def shell_mesh(layers=8, source_tris=4900):
    src = body.copy()
    src.data = body.data.copy()
    src.name = "fur_source"
    scene.collection.objects.link(src)
    apply_mod(src, "DECIMATE", ratio=source_tris / tris(body), use_collapse_triangulate=True)
    me = src.data
    co = [v.co.copy() for v in me.vertices]
    length = [fur_length(v.co, v.normal) for v in me.vertices]
    faces = [list(p.vertices) for p in me.polygons if max(length[i] for i in p.vertices) > 0.001]
    nv = len(co)
    verts, allf, cols = [], [], []
    for k in range(layers):
        verts += co
        allf += [[i + k * nv for i in f] for f in faces]
        cols += [((k + 1) / layers, min(1, length[i] / 0.058), 0, 1) for i in range(nv)]
    bpy.data.objects.remove(src)
    me = bpy.data.meshes.new("pompli_fur")
    me.from_pydata(verts, [], allf)
    me.shade_smooth()
    att = me.color_attributes.new("Col", "FLOAT_COLOR", "POINT")
    att.data.foreach_set("color", np.array(cols, np.float32).ravel())
    me.color_attributes.active_color = att
    me.materials.append(material("pompli_fur", FUR, rough=0.9))
    ob = bpy.data.objects.new("pompli_fur", me)
    scene.collection.objects.link(ob)
    return ob, len(faces)


# UVs, then budgets
select_only(body)
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.004)
bpy.ops.object.mode_set(mode="OBJECT")
shells, source_faces = shell_mesh()
budget = {"pompli_body": (tris(body), 12000), "pompli_fur source": (source_faces, 5000),
          "pompli_fur 8 layers": (tris(shells), 40000), "pompli_face": (tris(face), 2500)}
for k, (v, m) in budget.items():
    print(f"BUDGET {k}: {v} / {m} {'OK' if v <= m else 'OVER'}")
quads = sum(1 for p in body.data.polygons if len(p.vertices) == 4)
bm = bmesh.new()
bm.from_mesh(body.data)
print("TOPO faces", len(body.data.polygons), "quads", quads,
      "non_manifold_edges", sum(1 for e in bm.edges if not e.is_manifold))
bm.free()
bounds = np.array([v.co for v in body.data.vertices])
print("BOUNDS", bounds.min(0).round(3), bounds.max(0).round(3))

if args.glb:
    if all(v <= m for v, m in budget.values()):
        # game face: one material (one draw call), colours moved to the vertices
        game_face = face.copy()
        game_face.data = face.data.copy()
        scene.collection.objects.link(game_face)
        me = game_face.data
        old = np.empty(len(me.vertices) * 4, np.float32)
        me.color_attributes["Col"].data.foreach_get("color", old)
        old = old.reshape(-1, 4)
        for poly in me.polygons:
            m = me.materials[poly.material_index]
            if m.name != "eye":
                c = m.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value
                for i in poly.vertices:
                    old[i] = (c[0], c[1], c[2], 1)
            poly.material_index = 0
        me.color_attributes["Col"].data.foreach_set("color", old.ravel())
        me.materials.clear()
        me.materials.append(material("pompli_face", vertex=True, rough=0.25, spec=0.5))
        face.name, face.data.name = "face_render", "face_render"
        game_face.name = game_face.data.name = "pompli_face"
        for o in scene.objects:
            o.select_set(o in (body, game_face, shells))
        os.makedirs(os.path.dirname(args.glb) or ".", exist_ok=True)
        bpy.ops.export_scene.gltf(filepath=args.glb, export_format="GLB", use_selection=True,
                                  export_yup=True, export_vertex_color="ACTIVE",
                                  export_active_vertex_color_when_no_material=True)
        print("GLB", os.path.getsize(args.glb))
        bpy.data.objects.remove(game_face)
        face.name = face.data.name = "pompli_face"
    else:
        print("GLB skipped: over budget")
shells.hide_render = True
shells.hide_viewport = True

# ---------------------------------------------------------------- studio
views = args.views.split(",")
fur = strand_fur(args.strands)

world = bpy.data.worlds.new("w")
scene.world = world
world.use_nodes = True
nt = world.node_tree
bg = nt.nodes["Background"]
tc = nt.nodes.new("ShaderNodeTexCoord")
sep = nt.nodes.new("ShaderNodeSeparateXYZ")
ramp = nt.nodes.new("ShaderNodeValToRGB")
nt.links.new(tc.outputs["Generated"], sep.inputs[0])
nt.links.new(sep.outputs["Z"], ramp.inputs["Fac"])
e = ramp.color_ramp.elements
e[0].position, e[0].color = 0.0, (*lin("8A7C9E"), 1)
e[1].position, e[1].color = 0.6, (*lin("5C7FB0"), 1)
ramp.color_ramp.elements.new(0.08).color = (*lin("B79FB4"), 1)
nt.links.new(ramp.outputs[0], bg.inputs["Color"])
bg.inputs["Strength"].default_value = 0.75

ground_mat = material("ground", lin("56684E"), rough=1.0, spec=0.0)
bpy.ops.mesh.primitive_plane_add(size=60, location=(0, 0, 0.001))
ground = bpy.context.object
ground.data.materials.append(ground_mat)


def sun(name, direction, color, energy, angle):
    l = bpy.data.lights.new(name, "SUN")
    l.color, l.energy, l.angle = color, energy, math.radians(angle)
    o = bpy.data.objects.new(name, l)
    o.rotation_euler = Vector(direction).normalized().to_track_quat("Z", "Y").to_euler()
    scene.collection.objects.link(o)


sun("key", (0.55, -0.7, 0.75), lin("FFE6BF"), 2.3, 25)
sun("rim", (-0.6, 0.75, 0.45), lin("A9C4FF"), 2.2, 8)
sun("fill", (-0.8, -0.45, 0.2), lin("C9D6F2"), 0.45, 60)

cam_data = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", cam_data)
scene.collection.objects.link(cam)
scene.camera = cam

# name: azimuth (0 = in front, + toward the character's left), elevation, lens, target, distance, size
VIEWS = {
    "three_quarter": (38, 12, 110, (0, 0.10, 0.36), 3.75, (1400, 1100)),
    "front": (0, 5, 135, (0, -0.10, 0.39), 3.6, (1100, 1100)),
    "side": (90, 3, 135, (0, 0.17, 0.37), 5.3, (1500, 950)),
    "head_side": (90, 3, 135, (0, -0.29, 0.56), 2.3, (1100, 950)),
    "face": (14, 6, 135, (0, -0.33, 0.55), 2.05, (1100, 1100)),
    "game": (162, 25, 45, (0, 0.05, 0.33), 2.3, (1400, 900)),
    "silhouette": (90, 3, 135, (0, 0.17, 0.37), 5.3, (900, 570)),
    "clay": (38, 12, 110, (0, 0.10, 0.36), 3.75, (900, 710)),
}

scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
try:
    prefs.compute_device_type = "OPTIX"
    prefs.get_devices()
    for d in prefs.devices:
        d.use = d.type == "OPTIX"
    scene.cycles.device = "GPU"
    print("DEVICES", [(d.name, d.type, d.use) for d in prefs.devices])
except TypeError as err:
    raise SystemExit(f"no OptiX: {err}")
assert any(d.use for d in prefs.devices), "no GPU enabled"
scene.cycles.samples = args.samples
scene.cycles.use_denoising = True
scene.cycles.denoiser = "OPENIMAGEDENOISE"
scene.cycles.denoising_use_gpu = True
scene.cycles.max_bounces = 16
scene.cycles.transparent_max_bounces = 32
scene.cycles_curves.shape = "RIBBONS"
scene.cycles_curves.subdivisions = 3
scene.render.use_persistent_data = True
scene.view_settings.view_transform = "Standard"

black = bpy.data.materials.new("black")
black.use_nodes = True
black.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0, 0, 0, 1)
black.node_tree.nodes["Principled BSDF"].inputs["Specular IOR Level"].default_value = 0

for name in views:
    az, el, lens, target, dist, size = VIEWS[name]
    a, b = math.radians(az), math.radians(el)
    d = Vector((math.sin(a) * math.cos(b), -math.cos(a) * math.cos(b), math.sin(b)))
    cam.location = Vector(target) + d * dist
    cam.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    cam_data.lens = lens
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.resolution_percentage = args.pct
    sil, clay = name == "silhouette", name == "clay"
    fur.hide_render = clay
    ground.hide_render = sil
    bpy.context.view_layer.material_override = black if sil else None
    if clay:
        saved = body.data.materials[0]
        body.data.materials[0] = material("clay", np.array([0.45, 0.45, 0.45]), rough=0.8)
        wire = body.modifiers.new("wire", "WIREFRAME")
        wire.thickness, wire.use_replace, wire.material_offset = 0.0009, False, 1
        body.data.materials.append(material("wire", np.array([0.02, 0.02, 0.05])))
    scene.render.filepath = os.path.join(args.out, f"pompli_{name}.png")
    bpy.ops.render.render(write_still=True)
    print("RENDERED", name, flush=True)
    if clay:
        body.modifiers.remove(wire)
        body.data.materials.pop()
        body.data.materials[0] = saved

if args.blend:
    bpy.context.view_layer.material_override = None
    fur.hide_render = False
    ground.hide_render = False
    bpy.ops.wm.save_as_mainfile(filepath=args.blend, compress=True)
print("DONE")
