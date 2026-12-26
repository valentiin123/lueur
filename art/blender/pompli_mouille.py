"""Reference renders of a soaked, then drying, Pompli (v10 shape and colours, unchanged when dry).

blender -b -P pompli_mouille.py -- OUT [--times 0,25,60,sec] [--views face,trois-quarts] [--res 1100] [--samples 96]

Wet fur is rebuilt from the dry strands: every strand keeps its root, strands of one lock converge to a
common curved tip (locks themselves lean together), lie along gravity, and are pushed back out of the skin.
"""
import argparse
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--times", default="0,25,60,sec")
ap.add_argument("--views", default="face,trois-quarts")
ap.add_argument("--env", default="soir")
ap.add_argument("--res", type=int, default=1100)
ap.add_argument("--samples", type=int, default=96)
A = ap.parse_args(sys.argv[sys.argv.index("--") + 1:])
# pompli_v10 parses the command line at import time
sys.argv = ["blender", "--", "--out", A.out, "--res", str(A.res), "--samples", str(A.samples)]
import pompli_v10 as P9  # noqa: E402

H = 0.482
DOWN = np.array((0.0, 0.0, -1.0))


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def wetness(X, time):
    """1 soaked, 0 dry. The top and the face dry first, the belly and the feet last, in soft patches."""
    if time <= 0:
        return np.ones(len(X))
    x, y, z = X[:, 0], X[:, 1], X[:, 2]
    patch = np.sin(31 * x + 17 * z + 1.3) * np.sin(27 * y - 23 * z + 0.4) + 0.5 * np.sin(61 * x - 47 * y + 53 * z)
    end = 28 + 58 * np.clip(1 - z / H, 0, 1) + 16 * patch
    return smooth(0, 40, end - time)


def pick_locks(R, spacing, rng):
    """Variable-radius dart throwing over the roots; returns indices of the lock centres."""
    cell, grid, out = 0.03, {}, []
    for i in rng.permutation(len(R)):
        p = R[i]
        k = tuple((p // cell).astype(int))
        s2 = spacing[i] ** 2
        near = (j for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1)
                for j in grid.get((k[0] + dx, k[1] + dy, k[2] + dz), ()))
        if all(((R[j] - p) ** 2).sum() > s2 for j in near):
            grid.setdefault(k, []).append(i)
            out.append(i)
    return np.array(out)


def nearest(centres, Q):
    from mathutils.kdtree import KDTree
    kd = KDTree(len(centres))
    for i, c in enumerate(centres):
        kd.insert(c, i)
    kd.balance()
    return np.array([kd.find(q)[1] for q in Q])


def surface(bvh, X):
    loc, nor = np.empty_like(X), np.empty_like(X)
    for i, p in enumerate(X):
        l, n, _, _ = bvh.find_nearest(Vector(p))
        loc[i], nor[i] = l, n
    return loc, nor


def mesh_bvh(ob):
    return BVHTree.FromPolygons([v.co.copy() for v in ob.data.vertices], [list(p.vertices) for p in ob.data.polygons])


def read_hair(ob):
    crv = ob.data
    n = len(crv.points)
    P = np.empty(n * 3, np.float32)
    crv.attributes["position"].data.foreach_get("vector", P)
    R = np.empty(n, np.float32)
    crv.attributes["radius"].data.foreach_get("value", R)
    C = np.empty(n * 4, np.float32)
    crv.attributes["col"].data.foreach_get("color", C)
    K = P9.K
    return P.reshape(-1, K, 3).astype(float), R.reshape(-1, K).astype(float), C.reshape(-1, K, 4).astype(float)


def N_face(X):
    return (np.abs(X[:, 0]) < 0.11) & (X[:, 1] < -0.09) & (np.abs(X[:, 2] - 0.265) < 0.12)


def wet_tint(C, w, deep):
    """White wet fur goes a little darker and cooler, never brown; `deep` (0..1) is the groove of a lock."""
    k = np.array((0.93, 0.922, 0.915)) * (1 - 0.34 * deep[..., None]) + 0 * deep[..., None]
    out = C.copy()
    out[..., :3] *= 1 + w[..., None] * (k - 1)
    return out


def wet_hair(ob, bvh, time, rng, arm=False):
    P, R, C = read_hair(ob)
    n, K = P.shape[:2]
    root = P[:, 0]
    t = np.linspace(0, 1, K)
    face = np.zeros(n) if arm else (smooth(0.14, 0.06, np.abs(root[:, 0])) * smooth(-0.07, -0.12, root[:, 1])
                                    * smooth(0.14, 0.10, np.abs(root[:, 2] - 0.265)))
    spacing = 0.024 if arm else 0.019 + 0.008 * smooth(0.30, 0.08, root[:, 2])
    ripple = np.sin(47 * root[:, 0] + 29 * root[:, 2] + 2.0) * np.sin(41 * root[:, 1] - 53 * root[:, 2])
    spacing = np.broadcast_to(spacing, (n,)) * (1 - 0.6 * face) * np.exp(0.45 * ripple)
    idx = pick_locks(root, spacing, rng)
    lr = root[idx]
    squash = np.array((1.0, 1.0, 0.42))                        # tall narrow cells: ropes, not stars
    o = nearest(lr * squash, (root + rng.normal(0, 0.0012, root.shape)) * squash)
    m = len(idx)
    cnt = np.maximum(np.bincount(o, minlength=m), 1)
    mean = lambda v: np.stack([np.bincount(o, v[:, i], m) / cnt for i in range(v.shape[1])], 1)  # noqa: E731
    reach = np.linalg.norm(P[:, -1] - root, axis=1)
    L = mean(reach[:, None])[:, 0]
    L = np.clip(L, 0.006, None) * np.clip(rng.lognormal(0, 0.34, m), 0.55, 1.9) * np.where(N_face(lr), 1.0, 1.75)
    L *= 0.4 + 0.6 * smooth(0.02, 0.13, lr[:, 2])                  # no splayed fringe on the ground
    _, N = surface(bvh, lr)
    dry = unit(mean(P[:, -1] - root))
    flow = dry * 0.18 + DOWN * 1.0 + rng.normal(0, 0.13, (m, 3))
    flow -= N * (flow * N).sum(1)[:, None]
    flow = unit(flow)
    hang = smooth(0.05, -0.55, N[:, 2])[:, None]                 # underside: the lock falls straight down
    flow = unit(flow * (1 - hang) + DOWN * hang)
    side = unit(np.cross(N, flow))
    lift = np.clip(rng.normal(0.16, 0.06, m), 0.05, 0.30)[:, None]
    wave = rng.normal(0, 0.13, m)[:, None]
    tt = t[None, :, None]
    spine = (lr[:, None] + L[:, None, None] * (flow[:, None] * tt
             + N[:, None] * (lift[:, None] * np.sin(tt * 2.2))
             + side[:, None] * (wave[:, None] * np.sin(tt * 4.6))
             + DOWN[None, None] * (0.30 * tt ** 3)))
    # neighbouring locks lean their tips together: bigger points
    big = pick_locks(lr, np.full(m, 0.055), rng)
    bo = nearest(lr[big], lr)
    pull = np.where(rng.random(m) < 0.7, 0.55, 0.0)[:, None]
    gap = spine[big][bo][:, -1] - spine[:, -1]
    gap -= flow * (gap * flow).sum(1)[:, None]                  # sideways only: locks never cross
    spine += (gap * pull)[:, None] * tt ** 2.0

    off = root - lr[o]
    along = (off * flow[o]).sum(1)[:, None]
    across = off - along * flow[o]
    # slicked strands run parallel on the skin and only their ends gather into the lock's point
    li = (L[o] * rng.uniform(0.72, 1.0, n))[:, None, None]
    lay = root[:, None] + flow[o][:, None] * li * tt + N[o][:, None] * (0.008 * np.sin(tt * 1.9))
    gather = (t[None, :] ** 0.9 * rng.uniform(0.9, 1.0, n)[:, None])[..., None]
    Q = lay * (1 - gather) + spine[o] * gather
    theta = np.zeros((n, 1))
    # second level of clumping: a few thin ropes inside each lock draw its striations
    key = o * 6 + rng.integers(0, 6, n)
    kc = np.maximum(np.bincount(key, minlength=m * 6), 1)
    sub = np.stack([np.bincount(key, Q.reshape(n, -1)[:, j], m * 6) / kc for j in range(K * 3)], 1)[key].reshape(n, K, 3)
    Q += (sub - Q) * (0.55 * smooth(0.0, 0.5, t))[None, :, None]
    # a thin body inside the outer half of each lock, so that the point reads as one wet mass
    rc_max = np.clip(0.17 * np.bincount(o, spacing, m) / cnt, 0.0009, 0.0024) * np.clip(rng.normal(1, 0.18, m), 0.6, 1.4)
    core_r = np.sin(math.pi * t) * t ** 0.5
    Q += rng.normal(0, 0.0004, (n, 1, 3)) * tt
    short = np.clip(reach / np.maximum(L[o], 1e-6), 0.3, 1.0)
    stray = rng.random(n) < 0.012                                # a few hairs escape their lock
    # short under-fur only goes part of the way up its lock
    s = t[None, :] * (0.78 + 0.22 * smooth(0.25, 0.8, short))[:, None]
    i0 = np.clip((s * (K - 1)).astype(int), 0, K - 2)
    f = (s * (K - 1) - i0)[..., None]
    rows = np.arange(n)[:, None]
    Q = Q[rows, i0] * (1 - f) + Q[rows, i0 + 1] * f
    Q[:, 0] = root

    wl = wetness(lr, time)
    w = wl[o]
    shape = smooth(0.0, 0.75, w) * np.where(stray, 0.3, 1.0) * (1 - 0.5 * face) * (0.7 if arm else 1.0)
    out = P + (Q - P) * shape[:, None, None]
    # drying fur stays a little tousled
    half = np.clip(4 * w * (1 - w), 0, 1)
    out += (rng.normal(0, 0.0035, (m, 3))[o][:, None] * half[:, None, None]) * tt ** 1.5
    loc, nor = surface(bvh, out.reshape(-1, 3))
    flat = out.reshape(-1, 3)
    h = ((flat - loc) * nor).sum(1)
    need = np.tile(0.0006 + 0.0022 * t, n) * np.repeat((w > 0.02), K)
    cap = np.tile(0.0055 + 0.012 * t ** 3, n) + 0.02 * np.repeat(1 - smooth(0.2, 0.9, w), K)
    over = np.where((w.repeat(K) > 0.02), np.maximum(h - cap, 0), 0)
    flat -= nor * over[:, None]
    flat += nor * np.where(w.repeat(K) > 0.02, np.maximum(need - h, 0), 0)[:, None]
    out = flat.reshape(n, K, 3)
    out[:, :, 2] = np.maximum(out[:, :, 2], 0.001)

    if not arm:
        flat = out.reshape(-1, 3)
        _, nor = surface(bvh, flat)
        flat -= nor * slim(flat, np.repeat(w, K))[:, None]
        out = flat.reshape(n, K, 3)
    rad = R * (1 + w[:, None] * (0.05 - 0.55 * t[None, :] ** 2))
    groove = np.clip(np.linalg.norm(across, axis=1) / (0.55 * spacing), 0, 1)
    deep = smooth(0.45, 1.0, groove)[:, None] * (1.25 - t[None, :]) + rng.normal(0, 0.10, m)[o][:, None] + rng.normal(0, 0.22, n)[:, None] - 0.30 * np.maximum(np.sin(theta), 0)
    col = wet_tint(C, np.repeat(w[:, None], K, 1), np.clip(deep, -0.25, 1))

    if False:  # solid lock bodies read as flakes, kept off
        add_core(bvh, spine, rc_max[:, None] * core_r[None, :], o, C, wl, cnt)
    crv = ob.data
    crv.attributes["position"].data.foreach_set("vector", out.astype(np.float32).ravel())
    crv.attributes["radius"].data.foreach_set("value", rad.astype(np.float32).ravel())
    crv.attributes["col"].data.foreach_set("color", col.astype(np.float32).ravel())
    a = crv.attributes.new("wet", "FLOAT", "POINT")
    a.data.foreach_set("value", np.repeat(w, K).astype(np.float32))
    crv.update_tag()
    # lock tips, for the drops
    tips = np.zeros((m, 3))
    for k in range(3):
        tips[:, k] = np.bincount(o, out[:, -1, k], m) / cnt
    return tips, wl


def add_core(bvh, spine, radius, o, C, w, cnt):
    """The body of each lock, under its strands; it thins and vanishes as the lock dries."""
    m, K = spine.shape[:2]
    t = np.linspace(0, 1, K)
    grow = smooth(0.15, 0.9, w)[:, None]
    flat = spine.reshape(-1, 3).copy()
    loc, nor = surface(bvh, flat)
    h = ((flat - loc) * nor).sum(1)
    need = (radius * 0.6).ravel()
    flat += nor * np.maximum(need - h, 0)[:, None]
    flat[:, 2] = np.maximum(flat[:, 2], 0.001)
    mean = np.stack([np.stack([np.bincount(o, C[:, k, c], m) / cnt for c in range(4)], 1) for k in range(K)], 1)
    col = wet_tint(mean, np.repeat(w[:, None], K, 1), np.repeat((0.22 * (1 - t))[None, :], m, 0))
    keep = w > 0.15
    if not keep.any():
        return
    ob = P9.hair_object("core", flat.reshape(m, K, 3)[keep], col[keep].astype(np.float32), (radius * grow)[keep])
    a = ob.data.attributes.new("wet", "FLOAT", "POINT")
    a.data.foreach_set("value", np.repeat(w[keep], K).astype(np.float32))


def slim(X, w):
    """Inward shift (metres) of the soaked body; none on the face, so eyes and mouth keep their place."""
    face = smooth(0.15, 0.09, np.abs(X[:, 0])) * smooth(-0.06, -0.11, X[:, 1]) * smooth(0.14, 0.09, np.abs(X[:, 2] - 0.265))
    return 0.011 * w * (1 - face) * smooth(0.02, 0.10, X[:, 2])


def wet_skin(ob, time):
    me = ob.data
    X = np.array([v.co for v in me.vertices])
    w = wetness(X, time)
    nrm = np.array([v.normal for v in me.vertices])
    me.vertices.foreach_set("co", (X - nrm * slim(X, w)[:, None]).astype(np.float32).ravel())
    att = me.attributes["col"]
    C = np.empty(len(att.data) * 4, np.float32)
    att.data.foreach_get("color", C)
    C = C.reshape(-1, 4)
    C[:, :3] *= 1 + w[:, None] * (np.array((0.77, 0.78, 0.81)) - 1)     # pinkish skin under the parted fur
    att.data.foreach_set("color", C.astype(np.float32).ravel())
    a = me.attributes.new("wet", "FLOAT", "POINT")
    a.data.foreach_set("value", w.astype(np.float32))
    me.update()


def wet_material(m):
    """Same material, driven by the `wet` attribute: sharper long highlight, water film, weaker inner glow."""
    nt = m.node_tree
    L = nt.links.new
    att = nt.nodes.new("ShaderNodeAttribute")
    att.attribute_name = "wet"

    def lerp(a, b):
        n = nt.nodes.new("ShaderNodeMapRange")
        n.inputs["To Min"].default_value = a
        n.inputs["To Max"].default_value = b
        L(att.outputs["Fac"], n.inputs["Value"])
        return n.outputs[0]

    for node in list(nt.nodes):
        if node.type == "BSDF_HAIR_PRINCIPLED":
            L(lerp(0.36, 0.17), node.inputs["Roughness"])
            L(lerp(0.65, 0.35), node.inputs["Radial Roughness"])
            L(lerp(0.0, 0.08), node.inputs["Coat"])
            out = node.outputs[0]
            for link in list(out.links):
                if link.to_node.type == "MIX_SHADER":
                    L(lerp(0.36, 0.05), link.to_node.inputs[0])
        if node.type == "EMISSION":
            src = node.inputs["Strength"].links[0].from_socket
            k = nt.nodes.new("ShaderNodeMath")
            k.operation = "MULTIPLY"
            L(src, k.inputs[0])
            L(lerp(1.0, 0.96), k.inputs[1])
            L(k.outputs[0], node.inputs["Strength"])


def water_material():
    """Mostly see-through with a Fresnel reflection: reads as water over white fur, not as a grey pellet."""
    m = bpy.data.materials.new("water")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    new, L = nt.nodes.new, nt.links.new
    tr, gl, mix, out = (new(k) for k in ("ShaderNodeBsdfTransparent", "ShaderNodeBsdfGlossy",
                                        "ShaderNodeMixShader", "ShaderNodeOutputMaterial"))
    tr.inputs["Color"].default_value = (0.90, 0.95, 1.0, 1)
    gl.inputs["Roughness"].default_value = 0.03
    lw = new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.35
    f = new("ShaderNodeMapRange")
    f.inputs["To Min"].default_value = 0.03
    f.inputs["To Max"].default_value = 0.85
    L(lw.outputs["Facing"], f.inputs["Value"])
    L(f.outputs[0], mix.inputs[0])
    L(tr.outputs[0], mix.inputs[1])
    L(gl.outputs[0], mix.inputs[2])
    L(mix.outputs[0], out.inputs[0])
    return m


def drop_mesh(mat):
    """Teardrop of unit radius: round belly, pointed neck upwards."""
    V, F = P9.uv_sphere(12, 16)
    V = np.array(V, float)
    up = np.clip(V[:, 2], 0, 1)
    V[:, :2] *= (1 - 0.75 * up ** 1.5)[:, None]
    V[:, 2] += 0.9 * up ** 2
    me = bpy.data.meshes.new("drop")
    me.from_pydata(V.tolist(), [], [list(f) for f in F])
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(mat)
    return me


def put_drop(me, p, r):
    ob = bpy.data.objects.new("drop", me)
    ob.location = p
    ob.scale = (r, r, r)
    bpy.context.scene.collection.objects.link(ob)
    # the catch light that makes a bead read as water (upper left, towards the camera)
    g = bpy.data.objects.new("glint", GLINT[0])
    g.location = Vector(p) + Vector((-0.38, -0.86, 0.34)) * r
    g.scale = (r * 0.12,) * 3
    bpy.context.scene.collection.objects.link(g)


GLINT = []


def add_water(body_bvh, tips, w, time, mat, rng):
    me = drop_mesh(mat)
    if not GLINT or GLINT[0].users == 0:
        GLINT[:] = [drop_mesh(P9.M_GLINT)]
    amount = {0: 1.0, 25: 0.38, 60: 0.07}.get(int(time), 0.0)
    # beads hang from the lowest lock tips and the silhouette
    _, N = surface(body_bvh, tips)
    score = w * (smooth(0.2, -0.6, N[:, 2]) + 0.6 * smooth(0.45, 0.95, np.abs(N[:, 0])) + 0.12)
    n = int(30 * amount)
    if n and score.sum() > 0:
        for i in rng.choice(len(tips), min(n, (score > 0).sum()), replace=False, p=score / score.sum()):
            r = float(np.clip(rng.lognormal(math.log(0.0029), 0.35), 0.0018, 0.0062))
            put_drop(me, tips[i] + np.array((0, 0, -r * 0.9)) + N[i] * r * 0.4, r)
    # runnels: chains of small beads sliding down the coat, a fat head at the bottom
    for k, (x, z, length) in enumerate(((-0.075, 0.405, 0.10), (0.118, 0.345, 0.15), (-0.150, 0.250, 0.12),
                                         (0.045, 0.150, 0.07), (-0.045, 0.130, 0.05))):
        if amount < 0.2 or k >= int(round(5 * min(0.7, amount * 1.6))):
            break
        hit = body_bvh.ray_cast(Vector((x, -1, z)), Vector((0, 1, 0)))
        if hit[0] is None:
            continue
        p = np.array(hit[0])
        steps = int(length / 0.004)
        path, rad = [], []
        for s in range(steps):
            loc, nor, _, _ = body_bvh.find_nearest(Vector(p))
            N1, p = np.array(nor), np.array(loc)
            g = unit(DOWN - N1 * N1.dot(DOWN))
            p = p + g * 0.004 + unit(np.cross(N1, g)) * rng.normal(0, 0.0014)
            u = (s + 1) / steps
            path.append(p + N1 * 0.0095)
            rad.append(0.0005 + 0.0024 * u ** 1.6)
        cu = bpy.data.curves.new("runnel", "CURVE")
        cu.dimensions, cu.bevel_depth, cu.bevel_resolution = "3D", 1.0, 4
        sp = cu.splines.new("POLY")
        sp.points.add(len(path) - 1)
        for pt, q, r in zip(sp.points, path, rad):
            pt.co = (*q, 1)
            pt.radius = float(r)
        cu.materials.append(mat)
        bpy.context.scene.collection.objects.link(bpy.data.objects.new("runnel", cu))
        put_drop(me, path[-1], 0.0055)
    # a few drops in the air under the arms and belly
    for _ in range(int(0 * amount)):
        x = float(rng.choice((-1, 1)) * rng.uniform(0.17, 0.27))
        put_drop(me, (x, float(rng.uniform(-0.12, 0.02)), float(rng.uniform(0.03, 0.13))), float(rng.uniform(0.0025, 0.0042)))


def puddle(time, rng):
    k = {0: 1.0, 25: 0.85, 60: 0.6}.get(int(time))
    if not k:
        return
    n = 96
    a = np.linspace(0, 2 * math.pi, n, endpoint=False)
    r = 1 + 0.13 * np.sin(3 * a + 1) + 0.08 * np.sin(7 * a + 2) + 0.04 * np.sin(13 * a)
    V = [(float(0.235 * k * q * math.cos(x)), float(0.175 * k * q * math.sin(x)), 0.0008) for x, q in zip(a, r)]
    m = water_material()
    mix = next(n for n in m.node_tree.nodes if n.type == 'MAP_RANGE')
    mix.inputs['To Min'].default_value, mix.inputs['To Max'].default_value = 0.0, 0.18
    me = bpy.data.meshes.new("puddle")
    me.from_pydata(V, [], [list(range(n))])
    me.materials.append(m)
    bpy.context.scene.collection.objects.link(bpy.data.objects.new("puddle", me))


def main():
    cam, suns, ground = P9.stage()
    P9.setup_render(A.samples, True)
    wet_material(P9.M_HAIR)
    wet_material(P9.M_SKIN)
    water = water_material()
    keep = set(bpy.data.objects)
    for name in A.times.split(","):
        time = None if name == "sec" else float(name)
        # wet states use more, finer strands; the dry state keeps the validated v10 coat
        P9.G["n_long"], P9.G["n_under"] = (15000, 80000) if time is None else (26000, 150000)
        P9.G["r_long"], P9.G["r_under"] = (0.00040, 0.00026) if time is None else (0.00028, 0.00020)
        bpy.context.scene.cycles_curves.shape = "RIBBONS" if time is None else "THICK"
        hero = P9.Pompli(2)
        P9.set_env(A.env, suns, ground)
        hero.pose({}, env_gain=1.0 if A.env == "jour" else P9.G["dusk_gain"])
        bpy.context.view_layer.update()
        if time is not None:
            rng = np.random.default_rng(11)
            body_bvh = mesh_bvh(hero.body)
            tips, w = wet_hair(hero.hair, body_bvh, time, rng)
            wet_skin(hero.body, time)
            for a in hero.arms:
                skin = next(v for v in a.values() if isinstance(v, bpy.types.Object) and v.type == "MESH")
                t2, w2 = wet_hair(a["hair"], mesh_bvh(skin), time, rng, arm=True)
                wet_skin(skin, time)
                tips, w = np.concatenate((tips, t2)), np.concatenate((w, w2))
            k = float(np.mean(w))
            for x, z, e in ((-0.75, 0.62, 10.0), (0.85, 0.40, 8.0), (0.1, 1.0, 1.5)):
                li = bpy.data.lights.new("streak", "AREA")
                li.energy, li.size, li.color = e * k * 0.6, 0.07, (1.0, 0.97, 0.94)
                lo = bpy.data.objects.new("streak", li)
                lo.location = (x, -0.55, z)
                lo.rotation_euler = (Vector((0, 0, 0.26)) - lo.location).to_track_quat("-Z", "Y").to_euler()
                lo.visible_diffuse = z > 0.9
                bpy.context.scene.collection.objects.link(lo)
            add_water(body_bvh, tips, w, time, water, rng)
            puddle(time, rng)
        for v in A.views.split(","):
            P9.aim(cam, suns, A.env, P9.AZ[v])
            P9.render(os.path.join(A.out, f"{name}_{v}.png"))
            print("RENDERED", name, v, flush=True)
        hero.remove()
        for o in set(bpy.data.objects) - keep:
            bpy.data.objects.remove(o)


main()
