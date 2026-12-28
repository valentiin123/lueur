"""The nine village Pomplis: the validated v10 model, recoloured from docs/design/village-pomplis.json.

    blender -b --factory-startup --python-exit-code 1 -P village_pomplis.py -- DATA.json OUT [res] [samples] [ids]
Writes OUT/<id>_<env>.png (env: soir, jour); id "pompli" is the white hero, for comparison.
"""
import json
import math
import os
import sys

import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
data_path, OUT = argv[0], argv[1]
RES = argv[2] if len(argv) > 2 else "700"
SAMPLES = argv[3] if len(argv) > 3 else "48"
ONLY = argv[4].split(",") if len(argv) > 4 else None

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.argv = ["blender", "--", "--out", OUT, "--res", RES, "--samples", SAMPLES]
import bpy  # noqa: E402
import pompli_v10 as P  # noqa: E402

sh, S, lin, unit = P.sh, P.S, P.lin, P.unit
DATA = json.load(open(data_path))
TOP = S["top"]


# ------------------------------------------------------------------ accessories (simple meshes, over the coat)
def mat(name, hexa, rough=0.65, metal=0.0):
    m = P.principled(name, tuple(lin(hexa)), rough, spec=0.3, emit=0.22)
    m.node_tree.nodes["Principled BSDF"].inputs["Metallic"].default_value = metal
    return m


def done(m):
    o = bpy.context.object
    o.data.materials.append(m)
    for p in o.data.polygons:
        p.use_smooth = True
    return o


def ball(c, r, m, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=32, ring_count=16, location=c, rotation=rot)
    bpy.context.object.scale = r if hasattr(r, "__len__") else (r, r, r)
    return done(m)


def box(c, half, m, rot=(0, 0, 0), bevel=0.008):
    bpy.ops.mesh.primitive_cube_add(size=2, location=c, rotation=rot)
    o = bpy.context.object
    o.scale = half
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    b = o.modifiers.new("b", "BEVEL")
    b.width, b.segments = bevel, 3
    return done(m)


def cone(c, r1, r2, depth, m, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_cone_add(vertices=48, radius1=r1, radius2=r2, depth=depth, location=c, rotation=rot)
    return done(m)


def torus(c, R, r, m, rot=(0, 0, 0)):
    bpy.ops.mesh.primitive_torus_add(major_radius=R, minor_radius=r, major_segments=64, minor_segments=16,
                                     location=c, rotation=rot)
    return done(m)


def tube(points, r, m, closed=False):
    cu = bpy.data.curves.new("tube", "CURVE")
    cu.dimensions, cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = "3D", r, 4, True
    sp = cu.splines.new("POLY")
    sp.points.add(len(points) - 1)
    for i, p in enumerate(points):
        sp.points[i].co = (*p, 1)
    sp.use_cyclic_u = closed
    cu.materials.append(m)
    return P.link("tube", cu)


def loft(points, radii, m, steps=10, sides=40):
    """One smooth tapered cloth tube through the points (Catmull-Rom), tip closed."""
    pts, rad = np.array(points, float), np.array(radii, float)
    ext = np.vstack((2 * pts[0] - pts[1], pts, 2 * pts[-1] - pts[-2]))
    C, R = [], []
    for i in range(len(pts) - 1):
        p0, p1, p2, p3 = ext[i:i + 4]
        for t in np.linspace(0, 1, steps, endpoint=False):
            C.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
            R.append(rad[i] * (1 - t) + rad[i + 1] * t)
    C.append(pts[-1])
    R.append(rad[-1])
    V, F = [], []
    for i, (c, r) in enumerate(zip(C, R)):
        d = unit(C[min(i + 1, len(C) - 1)] - C[max(i - 1, 0)])
        a = unit(np.cross((0, 1, 0), d))
        b = np.cross(d, a)
        V += [c + r * (a * math.cos(q) + b * math.sin(q)) for q in np.linspace(0, 2 * math.pi, sides, endpoint=False)]
    for i in range(len(C) - 1):
        for j in range(sides):
            k, n = i * sides + j, i * sides + (j + 1) % sides
            F.append([k, n, n + sides, k + sides])
    F.append([len(V) - sides + j for j in range(sides)])
    return P.mesh_object("loft", np.array(V), F, m)


def merge(before, voxel=0.006):
    """Join the parts made since `before` that share a cloth material into one smooth mesh."""
    obs = [o for o in bpy.context.scene.collection.objects if o not in before and o.type == "MESH"]
    bpy.ops.object.select_all(action="DESELECT")
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    bpy.ops.object.join()
    m = obs[0].modifiers.new("r", "REMESH")
    m.mode, m.voxel_size, m.use_smooth_shade = "VOXEL", voxel, True


def skin(angle, z, out):
    """Point `out` metres outside the skin, at height z; angle 0 = front, +90 deg = +x side."""
    d = np.array((math.sin(angle), -math.cos(angle), 0.0))
    hit = sh.march((d * 0.45 + (0, 0, z))[None], -d, S, 200)[1][0]
    return hit + d * out


def acc_mielle():
    w = mat("toque", "FFFDF6", 0.8)
    w.node_tree.nodes["Principled BSDF"].inputs["Emission Strength"].default_value = 0.55
    x, t, z = -0.035, 0.16, TOP - 0.028
    before = set(bpy.context.scene.collection.objects)
    cone((x, -0.01, z + 0.030), 0.082, 0.086, 0.070, w, (0, -t, 0))
    for dx, dy, dz, r in ((0, 0, 0.085, 0.062), (-0.062, 0, 0.072, 0.048), (0.052, 0, 0.078, 0.048),
                          (0, -0.048, 0.072, 0.046), (0, 0.05, 0.072, 0.046)):
        ball((x - 0.011 + dx, -0.01 + dy, z + dz), r, w)


    merge(before)


def acc_ondelin():
    n, band = mat("bob", "2F4C86", 0.85), mat("ruban", "E9D9A6")
    ball((0, 0.005, TOP + 0.002), (0.128, 0.122, 0.085), n)
    cone((0, 0.005, TOP - 0.006), 0.185, 0.118, 0.040, n)
    torus((0, 0.005, TOP + 0.022), 0.122, 0.009, band)


def acc_veillou():
    n, p = mat("bonnet", "4A4394", 0.85), mat("pompon", "FFD97A")
    torus((0, 0, TOP - 0.020), 0.105, 0.022, p)
    loft([(0, 0, TOP - 0.024), (0.008, 0, TOP + 0.040), (0.055, 0, TOP + 0.092), (0.125, -0.005, TOP + 0.085),
          (0.180, -0.01, TOP + 0.015)], (0.105, 0.076, 0.046, 0.028, 0.016), n)
    ball((0.184, -0.012, TOP - 0.004), 0.032, p)


def acc_ramille():
    stem, leaf = mat("tige", "5C8F3C"), mat("feuille", "4FAE45", 0.55)
    loft([(0, 0, TOP - 0.015), (-0.006, 0, TOP + 0.050), (0.005, 0, TOP + 0.108)], (0.012, 0.009, 0.007), stem)
    ball((0.005, 0, TOP + 0.108), 0.012, stem)
    for side, L, rise in ((-1, 0.062, 0.020), (1, 0.072, 0.030)):
        c = np.array((0.005 + side * L * 0.95, 0.0, TOP + 0.108 + rise))
        tilt = -side * math.atan2(rise, L)
        ball(c, (L, 0.034, 0.014), leaf, (0, tilt, 0))
        u = np.array((math.cos(tilt), 0.0, -math.sin(tilt))) * L
        tube([c - u * 0.95 + (0, -0.034, 0), c + (0, -0.036, 0), c + u * 0.85 + (0, -0.028, 0)], 0.0022, stem)


def acc_timbrelin():
    leather, paper, seal = mat("cuir", "7A4A2A", 0.55), mat("lettre", "FFF6DE"), mat("cachet", "B8283C", 0.4)
    ang = np.linspace(-1.25, 0.66, 48)                  # from under one arm down to the bag, front only
    tube([skin(a, 0.228 - 0.098 * (a + 1.25) / 1.91, 0.040 - 0.026 * max(0.0, -a - 0.8) / 0.45) for a in ang], 0.010, leather)
    rz = math.radians(46)
    c = skin(rz, 0.100, 0.062)
    box(c, (0.064, 0.030, 0.052), leather, (0, 0, rz), 0.014)
    f = np.array((math.sin(rz), -math.cos(rz), 0.0))
    u = np.array((math.cos(rz), math.sin(rz), 0.0))
    lc = c + (0, 0, 0.064)
    box(lc, (0.046, 0.005, 0.032), paper, (0, 0, rz), 0.003)
    front = lc + f * 0.008
    tube([front - u * 0.042 + (0, 0, 0.028), front + (0, 0, 0.004), front + u * 0.042 + (0, 0, 0.028)], 0.0022, leather)
    ball(front + (0, 0, 0.004), 0.008, seal)
    box(c + f * 0.033 + (0, 0, 0.018), (0.066, 0.006, 0.030), leather, (0, 0, rz), 0.008)
    ball(c + f * 0.042 + (0, 0, 0.002), 0.010, mat("boucle", "E3B04B", 0.3, 1.0))


def acc_houpin():
    red, cream = mat("foulard", "B93B46", 0.85), mat("carreau", "F3E3C3", 0.85)
    ang = np.linspace(-1.05, 1.05, 49)                  # across the front only: the arms stay free
    for row, z in enumerate((0.168, 0.146)):
        ring = [skin(a, z + 0.028 * (abs(a) / 1.05) ** 2, 0.036 - 0.022 * (abs(a) / 1.05) ** 4) for a in ang]
        for i in range(0, 48, 4):
            tube(ring[i:i + 5], 0.014, red if (i // 4 + row) % 2 == 0 else cream)
    k = skin(0.0, 0.147, 0.054)
    ball(k, (0.034, 0.024, 0.026), red)
    for side in (-1, 1):
        loft([k, k + (side * 0.030, -0.008, -0.034), k + (side * 0.050, -0.004, -0.072)], (0.017, 0.024, 0.004), red)


def acc_bulline():
    wood, iron = mat("bois", "E2AE68", 0.55), mat("ressort", "C9D4E0", 0.3, 0.8)
    soap = mat("bulle", "DDF4FF", 0.05)
    b = soap.node_tree.nodes["Principled BSDF"]
    b.inputs["Alpha"].default_value = 0.28
    rim = mat("reflet", "BFEFFF", 0.1)
    mid = np.array((0.108, -0.045, TOP + 0.042))
    lean = 0.42
    ax = np.array((math.sin(lean), 0.0, math.cos(lean)))
    across = np.array((math.cos(lean), 0.0, -math.sin(lean)))
    for side in (-1, 1):                                  # two jaws, narrow waist, round notch at the spring
        loft([mid - ax * 0.085 + across * side * 0.008, mid + across * side * 0.020, mid + ax * 0.040 + across * side * 0.016,
              mid + ax * 0.105 + across * side * 0.036], (0.010, 0.016, 0.012, 0.014), wood, sides=16)
    for k in range(3):
        torus(mid + ax * (0.008 * (k - 1)), 0.033, 0.0042, iron, (0, lean, 0))
    for p, r in (((-0.175, -0.10, TOP + 0.015), 0.030), ((-0.222, -0.08, TOP + 0.082), 0.018)):
        ball(p, r, soap)
        torus(p, r, 0.0016, rim, (math.pi / 2, 0, 0))
        ball(np.array(p) + (-r * 0.4, -r * 0.9, r * 0.4), r * 0.16, rim)


def acc_epautin():
    straw, grain = mat("paille", "C79A3A"), mat("grain", "E8B54A", 0.55)
    a, b = np.array((-0.085, -0.035, TOP - 0.03)), np.array((-0.205, -0.045, TOP + 0.115))
    tube([a, (a + b) / 2 + (-0.012, 0, 0.012), b], 0.007, straw)
    d = unit(b - a)
    side = unit(np.cross(d, (0, 1, 0)))
    tilt = math.atan2(d[0], d[2])
    for i in range(5):
        for s_ in (-1, 1):
            p = b - d * (0.020 * i) + side * s_ * 0.017
            ball(p, (0.013, 0.013, 0.025), grain, (0, tilt + s_ * 0.5, 0))
    ball(b + d * 0.026, (0.012, 0.012, 0.028), grain, (0, tilt, 0))
    for i in range(4):
        for s_ in (-1, 0, 1):
            p = b - d * (0.020 * i - 0.01) + side * s_ * 0.024
            tube([p, p + unit(d + side * s_ * 0.35) * 0.075], 0.0016, grain)


def acc_tinteline():
    gold = mat("laiton", "E3B04B", 0.25, 1.0)
    pts = []
    for hit, look, a, up, ew, eh in P.FEAT[:2]:
        c = hit + look * 0.046
        R = 0.046
        tube([c + a * (R * math.cos(t)) + up * (R * math.sin(t))
              for t in np.linspace(0, 2 * math.pi, 48, endpoint=False)], 0.0055, gold, True)
        pts.append((c, a))
    (c0, a0), (c1, a1) = sorted(pts, key=lambda v: v[0][0])
    tube([c0 + a0 * 0.046, (c0 + c1) / 2 + (0, -0.008, 0.012), c1 - a1 * 0.046], 0.005, gold)


# ------------------------------------------------------------------ recolour and render
def mult_of(h):
    return np.array(h["albedo_lineaire"]) / np.array(DATA["blanc_heros"])


def col_of(data):
    a = data.attributes["col"]
    c = np.empty(len(a.data) * 4, np.float32)
    a.data.foreach_get("color", c)
    return c.reshape(-1, 4)


def main():
    cam, suns, ground = P.stage()
    P.G["dusk_exposure"] = 0.35
    P.setup_render(int(SAMPLES), True)
    hero = P.Pompli(2)
    base = dict(col=hero.col.copy(), hair=hero.hair_col.copy(), glow=P.G["glow"], pink=P.PINK.copy(),
                arms=[(col_of(a["skin"].data), col_of(a["hair"].data)) for a in hero.arms])
    ident = dict(id="pompli", albedo_lineaire=DATA["blanc_heros"])
    for h in [ident] + DATA["habitants"]:
        if ONLY and h["id"] not in ONLY:
            continue
        white = h["id"] == "pompli"
        k = mult_of(h)
        hero.col = base["col"] * k
        hero.hair_col = base["hair"].copy()
        hero.hair_col[..., :3] *= k
        hero.blush_now = None                              # pose() then rewrites body and fur colours
        P.PINK = base["pink"]
        for a, (cs, ch) in zip(hero.arms, base["arms"]):
            for d, c0 in ((a["skin"].data, cs), (a["hair"].data, ch)):
                c = c0.copy()
                c[:, :3] *= k
                d.attributes["col"].data.foreach_set("color", c.ravel())
                d.update_tag()
        P.G["glow"] = base["glow"] * (1.0 if white else DATA["lueur"]["intensite_relative_au_heros"])
        before = set(bpy.context.scene.collection.objects)
        if not white:
            globals()["acc_" + h["id"]]()
        for env in ("soir", "jour"):
            P.set_env(env, suns, ground)
            pool = bpy.data.materials["ground"].node_tree.nodes["pool"].inputs[1]
            pool.default_value *= P.G["glow"] / base["glow"]
            hero.pose({}, env_gain=1.0 if env == "jour" else P.G["dusk_gain"])
            if not white:                                  # neutral warm-white light: keeps the hue
                n = P.GLOW.nodes
                n["tint"].inputs[6].default_value = (1.0, 0.95, 0.92, 1)
                n["tint"].inputs[7].default_value = (1.0, 0.93, 0.85, 1)
                for node in n:
                    if node.type == "MIX" and node.name != "tint":
                        node.inputs[7].default_value = (1.0, 0.93, 0.85, 1)
                for tree in (bpy.context.scene.world.node_tree, bpy.data.materials["ground"].node_tree):
                    tree.nodes["halo"].inputs[1].default_value *= 0.5
            P.aim(cam, suns, env, 14, width=0.80, z=0.305, el=7)
            path = os.path.join(OUT, f"{h['id']}_{env}.png")
            if white:
                P.render(path)
            else:                                          # same soft bleed, weaker and untinted by the orange
                bpy.context.scene.render.filepath = path
                bpy.ops.render.render(write_still=True)
                print("RENDERED", os.path.basename(path), flush=True)
        for o in set(bpy.context.scene.collection.objects) - before:
            bpy.data.objects.remove(o)
    print("DONE", flush=True)


main()
