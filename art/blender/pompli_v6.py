"""Pompli v6: one continuous body (see pompli_v6_shape), airy luminous coat in every direction, wind.

    blender -b --factory-startup --python-exit-code 1 -P pompli_v6.py -- --out DIR --mode MODE [options]
mode: clay | concept | phone | breeze | hop
Axes: Z up, the hero faces -Y, ground at z = 0, metres.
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
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pompli_v6_shape as shape  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True)
ap.add_argument("--mode", default="concept")
ap.add_argument("--only", default="2")
ap.add_argument("--views", default="face,profil,trois-quarts,dos")
ap.add_argument("--res", type=int, default=1000)
ap.add_argument("--samples", type=int, default=64)
ap.add_argument("--tag", default="")
ap.add_argument("--set", default="", help="groom overrides, key=value,key=value")
args = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
os.makedirs(args.out, exist_ok=True)

K = 7          # points per strand
FPS = 24

# ------------------------------------------------------------------ groom settings
G = dict(
    fur=0.064,        # length of the long hairs
    under=0.28,       # length of the undercoat, fraction of fur
    n_long=13000, n_under=80000,
    r_long=0.00038, r_under=0.00024,
    spacing=0.027,   # distance between lock roots
    tight=0.80,       # how much a lock gathers at its tip (0 = loose hairs)
    wild=0.66,        # random direction per lock: "a bit in every direction"
    stand=0.53,       # pull away from the skin
    comb=0.56,        # gentle common flow, so it is not a hedgehog
    fray=0.18,        # random direction per hair
    bend=0.52,        # soft curve of each hair
    face=0.56,        # length on the face, fraction of fur
    eye_len=0.38,     # length next to the eyes
    glow=0.115,       # self light: shadows stay white
    lvar=0.14,
    exposure=-0.41,
    rim=3.0,          # back light through the tips
)
for kv in filter(None, args.set.split(",")):
    k, v = kv.split("=")
    G[k] = type(G[k])(float(v))


def lin(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return np.array([x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c])


WHITE = np.array((0.97, 0.965, 0.955))
PINK = lin("FF93B4")


def ramp(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def link(name, data):
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    return ob


def mesh_object(name, verts, faces, mat=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(np.asarray(verts).tolist(), [], faces if isinstance(faces, list) else faces.tolist())
    if smooth:
        me.shade_smooth()
    if mat:
        me.materials.append(mat)
    return link(name, me)


def ellipsoid(centre, axes, radii, mat, lat=16, lon=24):
    """axes: 3x3, columns = local x, y, z."""
    th = np.linspace(0, math.pi, lat + 1)[1:-1]
    ph = np.arange(lon) / lon * 2 * math.pi
    T, F = np.meshgrid(th, ph, indexing="ij")
    v = np.stack((np.sin(T) * np.cos(F), np.sin(T) * np.sin(F), np.cos(T)), -1).reshape(-1, 3)
    v = np.concatenate((v, [(0, 0, 1), (0, 0, -1)]))
    n = len(th)
    faces = []
    for i in range(n - 1):
        for j in range(lon):
            a, b = i * lon + j, i * lon + (j + 1) % lon
            faces.append([a, a + lon, b + lon, b])
    top, bot = n * lon, n * lon + 1
    for j in range(lon):
        faces.append([top, j, (j + 1) % lon])
        faces.append([bot, (n - 1) * lon + (j + 1) % lon, (n - 1) * lon + j])
    return mesh_object("e", (v * np.array(radii)) @ axes.T + centre, faces, mat)


# ------------------------------------------------------------------ materials
def principled(name, color, rough=0.5, coat=0.0, spec=0.5, emit=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Coat Roughness"].default_value = 0.03
    b.inputs["Specular IOR Level"].default_value = spec
    if emit:
        b.inputs["Emission Color"].default_value = (*color, 1)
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

    def mix(a, b, f):
        n = nt.nodes.new("ShaderNodeMixShader")
        n.inputs[0].default_value = f
        L(a, n.inputs[1])
        L(b, n.inputs[2])
        return n.outputs[0]

    d = nt.nodes.new("ShaderNodeBsdfDiffuse")
    L(att.outputs["Color"], d.inputs["Color"])
    t = nt.nodes.new("ShaderNodeBsdfTranslucent")
    L(att.outputs["Color"], t.inputs["Color"])
    body = mix(mix(h.outputs[0], d.outputs[0], 0.34), t.outputs[0], 0.14)
    e = nt.nodes.new("ShaderNodeEmission")
    e.inputs["Color"].default_value = (1.0, 0.975, 0.955, 1)
    mul = nt.nodes.new("ShaderNodeVectorMath")
    mul.operation = "MULTIPLY"
    L(att.outputs["Color"], mul.inputs[0])
    mul.inputs[1].default_value = (1.0, 0.99, 0.975)
    L(mul.outputs[0], e.inputs["Color"])
    boost = nt.nodes.new("ShaderNodeMath")
    boost.operation = "MULTIPLY"
    boost.inputs[1].default_value = G["glow"]
    L(att.outputs[3], boost.inputs[0])      # alpha of "col": how much light the point keeps (tips more)
    L(boost.outputs[0], e.inputs["Strength"])
    add = nt.nodes.new("ShaderNodeAddShader")
    L(body, add.inputs[0])
    L(e.outputs[0], add.inputs[1])
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    L(add.outputs[0], o.inputs[0])
    return m


M_HAIR = hair_material()
M_SKIN = principled("skin", (0.90, 0.89, 0.875), 0.95, spec=0.0, emit=0.10)
M_CLAY = principled("clay", lin("C9B9AC"), 0.8, spec=0.2)
M_EYE = principled("eye", lin("140F1C"), 0.07, coat=0.5, spec=0.25)
M_GLINT = emission("glint", (1, 1, 1), 1.6)


# ------------------------------------------------------------------ character
def body_of(s):
    V, Q = shape.surface_nets(s, 0.0036)
    for _ in range(3):                       # light relaxation of the grid facets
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


class Hero:
    def __init__(self, s):
        self.s = s
        self.V, self.Q = body_of(s)
        bvh = BVHTree.FromPolygons(self.V.tolist(), self.Q.tolist())
        self.eyes = []
        for side in (-1, 1):
            hit = np.array(bvh.ray_cast(Vector((side * s["eyex"], -1, s["eyez"])), Vector((0, 1, 0)))[0])
            n = shape.normal(hit[None], s)[0]
            look = unit(n * 0.45 + np.array((0, -0.55, 0)))
            a = unit(np.cross((0, 0, 1), look))
            a = a if a[0] > 0 else -a
            up = unit(np.cross(look, a))
            up = up if up[2] > 0 else -up
            self.eyes.append((hit, look, a, up))

    # fields evaluated on root points ---------------------------------
    def face(self, S, N):
        s = self.s
        d = np.hypot(S[:, 0] / 0.135, (S[:, 2] - s["eyez"] + 0.012) / 0.088)
        return (1 - ramp(0.45, 1.55, d)) * (1 - ramp(-0.55, 0.0, N[:, 1]))

    def eye_radius(self, S):
        """Distance to the nearest eye in eye radii."""
        s = self.s
        out = np.full(len(S), 99.0)
        for hit, look, a, up in self.eyes:
            d = S - hit
            r = np.hypot(d @ a / s["eyew"], d @ up / s["eyeh"])
            r[np.linalg.norm(d, axis=1) > 0.085] = 99
            out = np.minimum(out, r)
        return out

    def lengths(self, S, N):
        fur = G["fur"]
        s_top = self.s["top"]
        L = fur * (1 - (1 - G["face"]) * self.face(S, N))
        e = 1 - ramp(1.1, 3.2, self.eye_radius(S))
        L = L * (1 - e) + G["eye_len"] * fur * e
        L *= 1 - 0.34 * ramp(0.35, 0.95, -N[:, 2]) - 0.0 * S[:, 2]          # underside
        inner = (1 - ramp(0.02, 0.085, np.abs(S[:, 0]))) * (1 - ramp(0.07, 0.13, S[:, 2]))
        L *= 1 - 0.16 * ramp(s_top - 0.08, s_top, S[:, 2])            # calm crown: no tuft
        L *= 1 - 0.40 * inner                                                # keep the arch readable
        return L * (0.38 + 0.62 * ramp(0.004, 0.09, S[:, 2]))               # progressive towards the ground

    def direction(self, S, N, rnd):
        """Growth direction: off the skin + one soft flow for the whole body (legs included) + wild."""
        s = self.s
        face_c = np.array((0.0, self.eyes[0][0][1], s["eyez"] - 0.012))
        away = unit((S - face_c) * np.array((1.0, 0.5, 1.0)))
        flow = away * 0.6 + np.array((0.0, 0.1, -0.55))
        flow = flow + np.array((0.0, 0.75, -0.2)) * ramp(s["top"] - 0.09, s["top"], S[:, 2])[:, None]   # no tuft on top
        x, y, z = S.T
        swirl = np.stack((np.sin(41 * y + 23 * z + 1.3) + np.sin(29 * z - 37 * x),
                          np.sin(33 * z + 31 * x + 4.0) + np.sin(27 * x - 43 * z + 2),
                          np.sin(39 * x + 25 * y + 2.2) + np.sin(35 * y - 31 * x)), 1) * 0.5
        d = N * G["stand"] + flow * G["comb"] + swirl * 0.22 + rnd * G["wild"]
        for hit, look, a, up in self.eyes:                      # the coat opens around each eye
            v = S - hit
            r = np.hypot(v @ a / s["eyew"], v @ up / s["eyeh"])
            w = ((1 - ramp(1.0, 2.4, r)) * (np.linalg.norm(v, axis=1) < 0.085))[:, None]
            d = d * (1 - w) + (unit(v - look * (v @ look)[:, None]) + N * 0.25) * w
        d = unit(d)
        dn = (d * N).sum(1)
        d += N * np.maximum(0.28 - dn, 0)[:, None]              # never lies flat, never enters
        return unit(d)

    def fur(self, rng):
        s = self.s
        pool = sample(self.V, self.Q, 90000, rng)
        lroot = pool[poisson(pool, G["spacing"], rng)]
        lN = shape.normal(lroot, s)
        lrnd = unit(rng.normal(0, 1, (len(lroot), 3)))
        ldir = self.direction(lroot, lN, lrnd)
        lbend = unit(rng.normal(0, 1, (len(lroot), 3)) + np.array((0, 0, -0.5)))
        lscale = rng.uniform(1 - G["lvar"], 1 + G["lvar"], len(lroot))
        t = np.linspace(0, 1, K)[None, :, None]
        parts = []
        for long_, n, rad in ((True, G["n_long"], G["r_long"]), (False, G["n_under"], G["r_under"])):
            S = sample(self.V, self.Q, n, rng)
            S = S[S[:, 2] > 0.004]
            n = len(S)
            N = shape.normal(S, s)
            o = nearest_index(lroot, S)
            L = self.lengths(S, N) * np.clip(rng.normal(1, 0.12, n), 0.68, 1.3)
            if long_:
                L *= lscale[o]
                d = unit(ldir[o] + rng.normal(0, G["fray"], (n, 3)))
                b = unit(lbend[o] + rng.normal(0, 0.5, (n, 3))) * G["bend"]
            else:
                L *= G["under"]
                d = unit(self.direction(S, N, lrnd[o] * 0.5) + rng.normal(0, 0.16, (n, 3)))    # calm: locks stand out
                b = unit(rng.normal(0, 1, (n, 3))) * G["bend"]
            b = b - d * (b * d).sum(1)[:, None]
            P = S[:, None, :] + (d[:, None, :] * t + b[:, None, :] * t ** 2) * L[:, None, None]
            if long_:                                                # loose gathering towards the lock tip
                tip = lroot + (ldir + lbend * G["bend"]) * (self.lengths(lroot, lN) * lscale)[:, None]
                free = rng.random(n) < 0.10
                pull = G["tight"] * (1 - 0.6 * self.face(S, N)) * (self.eye_radius(S) > 2.6) * rng.uniform(0.6, 1.15, n)
                pull = np.where(free, 0.0, np.minimum(pull, 0.96))
                P[free] = S[free, None, :] + (P[free] - S[free, None, :]) * 1.02
                P += (tip[o] - P[:, -1])[:, None, :] * (pull[:, None, None] * t ** 1.5)
            P[:, :, 2] = np.maximum(P[:, :, 2], 0.0012)
            u_ = np.linspace(0, 1, K)[None, :, None]
            root_c = np.array((0.80, 0.755, 0.735)) if long_ else np.array((0.90, 0.87, 0.855))
            C = root_c + (WHITE - root_c) * ramp(0.0, 0.75, u_) * np.ones((n, 1, 1))
            C = C * np.where(rng.random((n, 1, 1)) < 0.5, 1.0, 0.965)
            for (hit, _, a, _), side in zip(self.eyes, (-1, 1)):     # discreet cheeks, dyed into the coat
                c = hit + np.array((side * (s["eyew"] + 0.013), -0.002, -s["eyeh"] - 0.008))
                dist = np.linalg.norm((S - c) * (1, 0.55, 1.35), axis=1)
                C += (PINK - C) * (0.55 * (1 - ramp(0.010, 0.030, dist)))[:, None, None]
            lift = (0.2 + 2.0 * ramp(0.30, 1.0, u_) if long_ else 0.55 + 0.2 * u_) * np.ones((n, 1, 1))
            C = np.concatenate((C, lift), 2)
            R = (rad * rng.uniform(0.75, 1.25, n))[:, None] * (1 - 0.9 * np.linspace(0, 1, K)[None, :] ** 1.4)
            ok = np.ones(n, bool)
            for hit, look, a, up in self.eyes:                       # nothing across the eye itself
                v = P - hit
                u, w, f = v @ a / s["eyew"], v @ up / s["eyeh"], v @ look
                ok &= ~((u * u + w * w < 0.52) & (f > -0.006) & (f < 0.09)).any(1)
                side = 1.0 if hit[0] > 0 else -1.0                   # seen from the side: no mesh of hairs over the eye
                ok &= ~((((v[..., 1] - 0.003) / s["eyew"]) ** 2 + (v[..., 2] / s["eyeh"]) ** 2 < 0.55)
                        & (v[..., 0] * side > 0.004) & (v[..., 0] * side < 0.08)).any(1)
            parts.append((P[ok], C[ok], R[ok], o[ok], long_))
        P = np.concatenate([p[0] for p in parts])
        C = np.concatenate([p[1] for p in parts])
        R = np.concatenate([p[2] for p in parts])
        phase = rng.uniform(0, 2 * math.pi, len(lroot))
        ph = np.concatenate([phase[p[3]] for p in parts]) + rng.normal(0, 0.45, len(P))
        return P, C, R, ph

    def eye_objects(self):
        s, obs = self.s, []
        for hit, look, a, up in self.eyes:
            ew, eh, ed = s["eyew"], s["eyeh"], s["eyew"] * 0.72
            c = hit + look * (0.0070 - ed)                   # nestled: only a shallow dome comes out
            M = np.stack((a, look, up), 1)
            obs.append(ellipsoid(c, M, (ew, ed, eh), M_EYE, 24, 32))
            for du, dv, r in ((0.30, 0.36, 0.27), (-0.34, -0.40, 0.12)):
                ny = math.sqrt(1 - du * du - dv * dv)
                pos = c + a * du * ew + up * dv * eh + look * (ny * ed + 0.0001)
                obs.append(ellipsoid(pos, M, (r * ew, r * ew * 0.22, r * ew * 1.08), M_GLINT, 6, 12))
        for o in obs:
            o.visible_shadow = o.visible_diffuse = False
        return obs


def hair_object(P, C, R):
    crv = bpy.data.hair_curves.new("fur")
    crv.add_curves([K] * len(P))
    crv.attributes["position"].data.foreach_set("vector", P.astype(np.float32).ravel())
    a = crv.attributes.get("radius") or crv.attributes.new("radius", "FLOAT", "POINT")
    a.data.foreach_set("value", R.astype(np.float32).ravel())
    c = crv.attributes.new("col", "FLOAT_COLOR", "POINT")
    c.data.foreach_set("color", C.astype(np.float32).ravel())
    crv.materials.append(M_HAIR)
    return link("fur", crv)


# ------------------------------------------------------------------ phone preview: real triangle ribbons
def phone_material():
    """Unlit: wrap light + light through the tips, both from per-vertex data. No textures."""
    m = bpy.data.materials.new("ribbon")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    att = nt.nodes.new("ShaderNodeAttribute")
    att.attribute_name = "col"
    e = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(att.outputs["Color"], e.inputs["Color"])
    e.inputs["Strength"].default_value = 2 ** -G["exposure"]     # engine writes these colours as they are
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(e.outputs[0], o.inputs[0])
    return m


def vertex_light(N, V, sun, back, t):
    """What the engine's vertex shader would compute. N: root normal, V: to camera, t: 0 root .. 1 tip."""
    wrap = np.clip((N @ sun + 0.6) / 1.6, 0, 1)
    sky = 0.5 + 0.5 * N[:, 2]
    edge = (1 - np.clip((N * V).sum(1), 0, 1)) ** 2
    through = edge * np.clip(0.55 + 0.45 * (N @ back), 0, 1)
    light = (0.54 + 0.24 * wrap + 0.11 * sky) * (0.86 + 0.14 * t) + through * 0.34 * t
    tint = np.array((0.955, 0.955, 0.975)) + np.array((0.045, 0.040, 0.015)) * wrap[:, None]
    return np.clip(light[:, None] * tint, 0, 1.0)


class Phone:
    BODY_TRIS = 5000
    RIBBONS = 23400     # 3 triangles each (two segments)

    def __init__(self, hero, rng):
        self.hero = hero
        s = hero.s
        dup = mesh_object("lod", hero.V, hero.Q)
        m = dup.modifiers.new("d", "DECIMATE")
        m.ratio = self.BODY_TRIS / (2 * len(hero.Q))
        dg = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(dup.evaluated_get(dg))
        bpy.data.objects.remove(dup)
        me.calc_loop_triangles()
        self.bv = np.array([v.co for v in me.vertices])
        self.bt = [list(t.vertices) for t in me.loop_triangles]
        S = sample(hero.V, hero.Q, 140000, rng)
        S = S[S[:, 2] > 0.008]
        # even roots: poisson, then keep the budget
        idx = poisson(S, 0.0035, rng)
        idx = idx[:int(self.RIBBONS * 1.04)]
        S = S[idx]
        saved = dict(G)
        G.update(n_long=len(S), n_under=0)
        pool = sample(hero.V, hero.Q, 90000, rng)
        lroot = pool[poisson(pool, G["spacing"], rng)]
        lN = shape.normal(lroot, s)
        ld = hero.direction(lroot, lN, unit(rng.normal(0, 1, (len(lroot), 3))))
        G.update(saved)
        n = len(S)
        N = shape.normal(S, s)
        o = nearest_index(lroot, S)
        L = hero.lengths(S, N) * np.clip(rng.normal(1, 0.16, n), 0.6, 1.3)
        d = unit(ld[o] + rng.normal(0, 0.30, (n, 3)))
        b = unit(rng.normal(0, 1, (n, 3)) + np.array((0, 0, -0.5))) * G["bend"]
        t = np.array((0.0, 0.52, 1.0))[None, :, None]
        P = S[:, None, :] + (d[:, None, :] * t + b[:, None, :] * t ** 2) * L[:, None, None]
        tip = lroot + ld * (hero.lengths(lroot, lN))[:, None]
        pull = 0.55 * (1 - 0.6 * hero.face(S, N)) * (hero.eye_radius(S) > 2.6) * rng.uniform(0.4, 1.0, n)
        P += (tip[o] - P[:, -1])[:, None, :] * (pull[:, None, None] * t ** 1.5)
        P[:, :, 2] = np.maximum(P[:, :, 2], 0.0012)
        ok = np.ones(n, bool)
        mid = np.concatenate((P, (P[:, :-1] + P[:, 1:]) / 2), 1)
        for hit, look, a, up in hero.eyes:
            v = mid - hit
            u, w, f = v @ a / s["eyew"], v @ up / s["eyeh"], v @ look
            ok &= ~((u * u + w * w < 0.92) & (f > -0.006) & (f < 0.09)).any(1)
        P, S, N = P[ok][:self.RIBBONS], S[ok][:self.RIBBONS], N[ok][:self.RIBBONS]
        col = np.tile(WHITE, (len(S), 1))
        for (hit, _, a, _), side in zip(hero.eyes, (-1, 1)):
            c = hit + np.array((side * (s["eyew"] + 0.013), -0.002, -s["eyeh"] - 0.008))
            dist = np.linalg.norm((S - c) * (1, 0.55, 1.35), axis=1)
            col += (PINK - col) * (0.38 * (1 - ramp(0.006, 0.034, dist)))[:, None]
        self.P, self.N, self.col = P, N, col
        self.tone = rng.uniform(0.95, 1.05, len(P))
        self.mat = phone_material()
        self.tris = len(self.bt) + 3 * len(P)

    def build(self, camdir, sun, back):
        P, N = self.P, self.N
        n = len(P)
        V = np.array(camdir)
        tan = unit(np.gradient(P, axis=1))
        side = unit(np.cross(tan, np.broadcast_to(V, P.shape)))
        width = np.array((0.00072, 0.00050, 0.0))[None, :, None]
        verts = np.concatenate(((P[:, :2] - side[:, :2] * width[:, :2]), (P[:, :2] + side[:, :2] * width[:, :2]),
                                P[:, 2:]), 1)                       # 0,1 left  2,3 right  4 tip
        col = np.stack([vertex_light(N, np.broadcast_to(V, N.shape), sun, back, tt) * self.col * self.tone[:, None]
                        for tt in (0.0, 0.52, 1.0)], 1)
        vcol = np.concatenate((col[:, :2], col[:, :2], col[:, 2:]), 1)
        base = np.arange(n)[:, None, None] * 5
        faces = (base + np.array(((0, 2, 3), (0, 3, 1), (1, 3, 4)))[None]).reshape(-1, 3)
        fur = mesh_object("ribbons", verts.reshape(-1, 3), faces, self.mat, smooth=False)
        a = fur.data.attributes.new("col", "FLOAT_COLOR", "POINT")
        a.data.foreach_set("color", np.c_[vcol.reshape(-1, 3), np.ones(n * 5)].astype(np.float32).ravel())
        skin = mesh_object("skin", self.bv, self.bt, self.mat)
        bn = shape.normal(self.bv, self.hero.s)
        sc = vertex_light(bn, np.broadcast_to(V, bn.shape), sun, back, 0.25) * WHITE
        a = skin.data.attributes.new("col", "FLOAT_COLOR", "POINT")
        a.data.foreach_set("color", np.c_[sc, np.ones(len(sc))].astype(np.float32).ravel())
        fur.visible_shadow = False      # the skin keeps a soft contact shadow on the ground
        return [fur, skin]


# ------------------------------------------------------------------ stage
def sky_world():
    """The camera sees a soft sky; the fur is lit by a neutral white one (no blue, green or grey cast)."""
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
    mr.inputs[1].default_value, mr.inputs[2].default_value = 0.0, 0.10
    L(sep.outputs[2], mr.inputs[0])
    cr = nt.nodes.new("ShaderNodeValToRGB")
    el = cr.color_ramp.elements
    el[0].position, el[0].color = 0.0, (*lin("7C8BA8"), 1)
    el[1].position, el[1].color = 1.0, (*lin("5F83AE"), 1)
    L(mr.outputs[0], cr.inputs[0])
    seen = nt.nodes.new("ShaderNodeBackground")
    L(cr.outputs[0], seen.inputs["Color"])
    seen.inputs["Strength"].default_value = 2 ** -G["exposure"]
    amb = nt.nodes.new("ShaderNodeBackground")
    amb.inputs["Color"].default_value = (0.96, 0.95, 0.95, 1)
    amb.inputs["Strength"].default_value = 0.66
    lp = nt.nodes.new("ShaderNodeLightPath")
    ms = nt.nodes.new("ShaderNodeMixShader")
    L(lp.outputs["Is Camera Ray"], ms.inputs[0])
    L(amb.outputs[0], ms.inputs[1])
    L(seen.outputs[0], ms.inputs[2])
    out = nt.nodes.new("ShaderNodeOutputWorld")
    L(ms.outputs[0], out.inputs[0])


def setup_stage():
    sky_world()
    gm = principled("ground", lin("6F8056"), 1.0, spec=0.0)
    ground = mesh_object("ground", [(-60, -60, 0), (60, -60, 0), (60, 60, 0), (-60, 60, 0)], [[0, 1, 2, 3]], gm, False)
    nt = gm.node_tree
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    ln = nt.nodes.new("ShaderNodeVectorMath")
    ln.operation = "LENGTH"
    nt.links.new(geo.outputs["Position"], ln.inputs[0])
    far = nt.nodes.new("ShaderNodeMapRange")
    far.inputs[1].default_value, far.inputs[2].default_value = 0.6, 7.0
    nt.links.new(ln.outputs["Value"], far.inputs[0])
    haze = nt.nodes.new("ShaderNodeEmission")
    haze.inputs["Color"].default_value = (*lin("7C8BA8"), 1)
    haze.inputs["Strength"].default_value = 2 ** -G["exposure"]
    ms = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(far.outputs[0], ms.inputs[0])
    nt.links.new(nt.nodes["Principled BSDF"].outputs[0], ms.inputs[1])
    nt.links.new(haze.outputs[0], ms.inputs[2])
    nt.links.new(ms.outputs[0], nt.nodes["Material Output"].inputs[0])
    ground.visible_diffuse = ground.visible_glossy = ground.visible_transmission = False   # no green bounce
    suns = []
    for name, energy, color, angle in (("key", 1.65, (1.0, 0.955, 0.90), 14), ("fill", 0.42, (1.0, 0.97, 0.96), 60),
                                       ("rim", G["rim"], (1.0, 0.965, 0.92), 8)):
        d = bpy.data.lights.new(name, "SUN")
        d.energy, d.color, d.angle = energy, color, math.radians(angle)
        d.use_shadow = name != "fill"
        suns.append(link(name, d))
    cam = link("cam", bpy.data.cameras.new("cam"))
    cam.data.lens, cam.data.sensor_width, cam.data.sensor_fit = 135, 36, "HORIZONTAL"
    scene.camera = cam
    return cam, suns


def direction(az, el):
    a, e = math.radians(az), math.radians(el)
    return Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))


def aim(cam, suns, az, width=0.60, z=0.208, el=7):
    d = direction(az, el)
    cam.location = Vector((0, 0, z)) + d * (width / 36 * 135)
    cam.rotation_euler = d.to_track_quat("Z", "Y").to_euler()
    for o, (da, e) in zip(suns, ((-50, 40), (55, 12), (150, 34))):
        o.rotation_euler = direction(az + da, e).to_track_quat("Z", "Y").to_euler()


def setup_render(samples, denoise):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "CUDA"      # OptiX fails to initialise in the Modal container
    prefs.get_devices()
    for d in prefs.devices:
        d.use = d.type == "CUDA"
    assert any(d.use for d in prefs.devices), "no GPU"
    c = scene.cycles
    c.device = "GPU"
    c.samples = samples
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.012
    c.use_denoising = denoise
    c.denoiser = "OPENIMAGEDENOISE"
    c.denoising_use_gpu = True
    c.max_bounces = 16
    c.diffuse_bounces = 6
    c.glossy_bounces = 8
    c.transmission_bounces = 16
    c.transparent_max_bounces = 64
    scene.cycles_curves.shape = "RIBBONS"
    scene.cycles_curves.subdivisions = 2
    scene.render.use_persistent_data = True
    scene.view_settings.view_transform = "Standard"
    scene.view_settings.exposure = G["exposure"]
    scene.render.resolution_x = scene.render.resolution_y = args.res
    scene.render.image_settings.file_format = "PNG"


def render(path):
    t = time.time()
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("RENDERED", os.path.basename(path), round(time.time() - t, 1), "s", flush=True)


# ------------------------------------------------------------------ wind and hop
WIND = unit(np.array((1.0, 0.25, 0.08)))


def blow(P, ph, t, period, strength):
    """Travelling gusts. Roots fixed, tips move most, each hair keeps its length, loops exactly."""
    root = P[:, 0]
    w = 2 * math.pi / period
    k = root @ np.array((26.0, 9.0, 11.0))
    gust = 0.55 + 0.45 * np.sin(w * t - k * 0.55)
    flut = np.sin(3 * w * t - k + ph * 0.35)
    fine = np.sin(5 * w * t + ph)
    L = np.linalg.norm(np.diff(P, axis=1), axis=2).sum(1)
    off = (WIND * (strength * (gust * 0.55 + 0.45 * gust * flut))[:, None]
           + np.array((0, 0, 1.0)) * (0.10 * strength * fine)[:, None]
           + np.array((0, 1.0, 0)) * (0.08 * strength * fine)[:, None]) * L[:, None]
    u = np.linspace(0, 1, K)[None, :, None]
    return relength(P + off[:, None, :] * u ** 1.7, P)


def relength(Q, P):
    """Put every segment back to its rest length: hairs swing, they never stretch."""
    seg = np.linalg.norm(np.diff(P, axis=1), axis=2)[:, :, None]
    out = Q.copy()
    for k in range(1, K):
        out[:, k] = out[:, k - 1] + unit(Q[:, k] - out[:, k - 1]) * seg[:, k - 1]
    out[:, :, 2] = np.maximum(out[:, :, 2], 0.0012)
    return out


def hop_curves(frames):
    """Per frame: height of the soles, vertical squash, lag of the tips (damped spring)."""
    t = np.arange(frames) / FPS
    z = np.zeros(frames)
    sq = np.ones(frames)

    def seg(a, b):
        return (t >= a) & (t < b), np.clip((t - a) / (b - a), 0, 1)

    for a, b, v0, v1 in ((0.35, 0.72, 1.0, 0.82), (0.72, 0.86, 0.82, 1.12), (0.86, 1.56, 1.12, 1.02),
                         (1.56, 1.68, 1.02, 0.80), (1.68, 1.95, 0.80, 1.07), (1.95, 2.25, 1.07, 0.97),
                         (2.25, 2.55, 0.97, 1.0)):
        m, u = seg(a, b)
        sq[m] = v0 + (v1 - v0) * (u * u * (3 - 2 * u))[m]
    m, u = seg(0.82, 1.56)
    z[m] = (0.13 * 4 * u * (1 - u))[m]
    centre = z + 0.19 * sq
    sub = 20
    y = v = 0.0
    lag = np.zeros(frames)
    fine = np.interp(np.arange(frames * sub) / (FPS * sub), t, centre)
    vel = np.gradient(fine, 1 / (FPS * sub))
    vel = np.convolve(vel, np.ones(50) / 50, mode="same")
    acc = np.gradient(vel, 1 / (FPS * sub))
    w, zeta, dt = 2 * math.pi * 3.2, 0.22, 1 / (FPS * sub)
    for i in range(frames * sub):
        v += (-w * w * y - 2 * zeta * w * v - 2.8 * acc[i]) * dt
        y += v * dt
        if i % sub == 0:
            lag[i // sub] = y
    return z, sq, lag


def body_parts(hero, clay=False):
    obs = [mesh_object("body", hero.V, hero.Q, M_CLAY if clay else M_SKIN)]
    return obs + hero.eye_objects()


def clear(objs):
    for o in objs:
        data = o.data
        bpy.data.objects.remove(o)
        (bpy.data.meshes if isinstance(data, bpy.types.Mesh) else bpy.data.hair_curves).remove(data)


AZ = {"face": 0, "trois-quarts": 34, "profil": 90, "dos": 180}


def main():
    cam, suns = setup_stage()
    mode = args.mode
    setup_render(args.samples, mode in ("breeze", "hop", "clay"))
    views = args.views.split(",")
    for idx in [int(i) for i in args.only.split(",")]:
        s = shape.KEPT[idx - 1]
        rng = np.random.default_rng(600 + idx)
        t0 = time.time()
        hero = Hero(s)
        stem = os.path.join(args.out, f"{args.tag}v{idx}")
        if mode == "clay":
            objs = body_parts(hero, True)
            for v in views:
                aim(cam, suns, AZ[v])
                render(f"{stem}_{v}_argile.png")
            clear(objs)
        elif mode == "concept":
            P, C, R, _ = hero.fur(rng)
            print("BUILT", idx, "strands", len(P), round(time.time() - t0, 1), "s", flush=True)
            objs = body_parts(hero) + [hair_object(P, C, R)]
            for v in views:
                aim(cam, suns, AZ[v])
                render(f"{stem}_{v}.png")
            clear(objs)
        elif mode == "phone":
            ph = Phone(hero, rng)
            print(f"PHONE ribbons {len(ph.P)} body_tris {len(ph.bt)} fur_tris {3 * len(ph.P)} total {ph.tris}",
                  flush=True)
            eyes = hero.eye_objects()
            eye_tris = sum(sum(len(p.vertices) - 2 for p in o.data.polygons) for o in eyes)
            with open(stem + "_iphone.json", "w") as fh:
                json.dump(dict(ribbons=len(ph.P), body=len(ph.bt), fur=3 * len(ph.P), eyes_preview=eye_tris), fh)
            for v in views:
                aim(cam, suns, AZ[v])
                az = AZ[v]
                objs = ph.build(np.array(direction(az, 7)), np.array(direction(az - 38, 38)),
                                np.array(direction(az + 152, 32)))
                render(f"{stem}_{v}_iphone.png")
                clear(objs)
            clear(eyes)
        else:
            P, C, R, ph = hero.fur(rng)
            fur = hair_object(P, C, R)
            body = body_parts(hero)
            frames = int(round((3.0 if mode == "breeze" else 3.4) * FPS))
            aim(cam, suns, 22, 0.62 if mode == "breeze" else 0.78, 0.21 if mode == "breeze" else 0.265)
            if mode == "hop":
                zs, sqs, lags = hop_curves(frames)
            rest = [np.array([v.co for v in o.data.vertices]) for o in body]
            u = np.linspace(0, 1, K)[None, :, None]
            fdir = os.path.join(args.out, f"frames_{mode}{idx}")
            os.makedirs(fdir, exist_ok=True)
            length = np.linalg.norm(np.diff(P, axis=1), axis=2).sum(1)
            for f in range(frames):
                t = f / FPS
                if mode == "breeze":
                    Q = blow(P, ph, t, 3.0, 0.62)
                else:
                    z, sq, lag = zs[f], sqs[f], lags[f]
                    wide = 1 / math.sqrt(sq)
                    scale = np.array((wide, wide, sq))
                    Q = P * scale + np.array((0, 0, z))
                    base = Q.copy()
                    off = np.zeros((len(P), 3))
                    off[:, 2] = np.clip(lag * (1 + 0.25 * np.sin(ph)), -0.6 * length, 0.6 * length)
                    off[:, 0] = 0.15 * off[:, 2] * np.sin(ph)
                    Q = relength(blow(base, ph, t, 3.4, 0.12) + off[:, None, :] * u ** 1.6, base)
                    for o, co in zip(body, rest):
                        o.data.vertices.foreach_set("co", (co * scale + (0, 0, z)).astype(np.float32).ravel())
                        o.data.update()
                fur.data.attributes["position"].data.foreach_set("vector", Q.astype(np.float32).ravel())
                fur.data.update_tag()
                render(os.path.join(fdir, f"{f:04d}.png"))
    with open(os.path.join(args.out, f"{args.tag}groom.json"), "w") as fh:
        json.dump(G, fh)
    print("DONE", flush=True)


main()
