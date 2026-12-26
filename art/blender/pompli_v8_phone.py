"""'iPhone' preview of Pompli v8: real triangles under 80 000 (arms included), colours computed per vertex
exactly as an engine vertex shader could (wrap light + inner light), no path tracing, no hair shading."""
import json
import math

import bpy
import numpy as np

RIBBONS, ARM_RIBBONS, BODY_TRIS = 21000, 1200, 5000


def run(m, cam, suns, ground):
    sh, S, unit, ramp = m.sh, m.S, m.unit, m.ramp
    var = int(m.args.variants.split(",")[0])
    hero = m.Pompli(var, fur=False)
    rng = np.random.default_rng(900)
    G = m.G

    mat = bpy.data.materials.new("vertex")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    att = nt.nodes.new("ShaderNodeAttribute")
    att.attribute_name = "col"
    e = nt.nodes.new("ShaderNodeEmission")
    nt.links.new(att.outputs["Color"], e.inputs["Color"])
    o = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(e.outputs[0], o.inputs[0])

    # body ribbons: roots by poisson disc, three points each
    pts = m.sample(hero.V, hero.Q, 160000, rng)
    pts = pts[pts[:, 2] > 0.008]
    R0 = pts[m.poisson(pts, 0.0036, rng)][:int(RIBBONS * 1.08)]
    pool = m.sample(hero.V, hero.Q, 90000, rng)
    lroot = pool[m.poisson(pool, G["spacing"], rng)]
    ldir = m.direction(lroot, sh.normal(lroot, S), unit(rng.normal(0, 1, (len(lroot), 3))))
    n = len(R0)
    N = sh.normal(R0, S)
    o_ = m.nearest_index(lroot, R0)
    L = m.lengths(R0, N) * np.clip(rng.normal(1, 0.14, n), 0.65, 1.3)
    d = unit(ldir[o_] + rng.normal(0, 0.24, (n, 3)))
    b = unit(rng.normal(0, 0.6, (n, 3)) - N) * G["bend"]
    t = np.array((0.0, 0.52, 1.0))[None, :, None]
    P = R0[:, None, :] + (d[:, None, :] * t + b[:, None, :] * t ** 2) * L[:, None, None]
    P[:, :, 2] = np.maximum(P[:, :, 2], 0.0012)
    fine = np.concatenate((P, (P[:, :-1] + P[:, 1:]) / 2), 1)
    ok = ~m.covers_feature(fine)
    P, N, R0 = P[ok][:RIBBONS], N[ok][:RIBBONS], R0[ok][:RIBBONS]
    alb = m.gradient(R0[:, 2]) * m.clump_hue(o_[ok][:RIBBONS], len(lroot), rng)
    alb += (m.PINK - alb) * (0.55 * m.blush(R0))[:, None]
    alb *= (m.eye_shade(R0) * (1 - 0.30 * hero.arm_shade(R0)) * rng.uniform(0.95, 1.04, len(R0)))[:, None]

    # body and arm skins, low poly
    dup = m.mesh_object("lod", hero.V, hero.Q)
    mod = dup.modifiers.new("d", "DECIMATE")
    mod.ratio = BODY_TRIS / (2 * len(hero.Q))
    me = bpy.data.meshes.new_from_object(dup.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(dup)
    me.calc_loop_triangles()
    bv = np.array([v.co for v in me.vertices])
    bt = [list(x.vertices) for x in me.loop_triangles]
    q = m.anim.full({}, hero.v["mouth"])
    arms = []
    for a in hero.arms:
        M, origin = m.anim.arm_matrix(a, q, q["arm_l" if a["side"] < 0 else "arm_r"])
        AV, AF = sh.arm_mesh(hero.length, a["side"], hero.v["flat"], 10)
        r0, an, u = sh.arm_sample(hero.length, a["side"], ARM_RIBBONS, rng, hero.v["flat"])
        ad = unit(np.array((0, 0, 0.82)) + an * 0.5 + rng.normal(0, 0.22, (ARM_RIBBONS, 3)))
        al = G["arm_fur"] * rng.uniform(0.8, 1.2, ARM_RIBBONS)
        AP = r0[:, None, :] + ad[:, None, :] * t * al[:, None, None]
        arms.append(dict(V=AV @ M.T + origin, N=None, F=AF, P=AP @ M.T + origin, PN=an @ M.T, M=M, AV=AV))
    for ob in hero.objects():          # replace the high-resolution parts
        if ob.name.split(".")[0] in ("body", "arm"):
            ob.hide_render = True

    # eyes and mouth at engine resolution
    eyes_tris = 0
    for eye in hero.eyes:
        for k, (ob, local) in enumerate(eye["obs"]):
            sv, sf = m.uv_sphere(9, 12) if k == 0 else m.uv_sphere(4, 8)
            if k == 0:
                loc = sv * (eye["ew"], eye["ew"] * 0.86, eye["eh"])
            else:
                lo, hi = local.min(0), local.max(0)
                loc = sv * (hi - lo) / 2 + (hi + lo) / 2
            low = m.mesh_object("lowEye", loc @ eye["M"].T + eye["c"], sf, ob.data.materials[0])
            low.visible_shadow = low.visible_diffuse = False
            ob.hide_render = True
            eyes_tris += sum(len(f) - 2 for f in sf)
    mouth_tris = 4 * (sh.MX - 1) * (sh.MZ - 1)

    body_tris = len(bt)
    arm_skin = sum(sum(len(f) - 2 for f in a["F"]) for a in arms)
    fur_tris = 3 * (len(P) + 2 * ARM_RIBBONS)
    total = body_tris + arm_skin + fur_tris + eyes_tris + mouth_tris
    counts = dict(body=body_tris, arm_skin=arm_skin, ribbons=len(P), arm_ribbons=2 * ARM_RIBBONS, fur=fur_tris,
                  eyes=eyes_tris, mouth=mouth_tris, total=total)
    print("PHONE", counts, flush=True)
    assert total < 80000, total
    with open(m.os.path.join(m.args.out, "iphone_triangles.json"), "w") as fh:
        json.dump(counts, fh)

    def shade(X, Nn, albedo, tip, campos, env, sun, back):
        """Per vertex, linear colour. tip: 0 root .. 1 tip."""
        V = unit(campos - X)
        wrap = np.clip((Nn @ sun + 0.6) / 1.6, 0, 1)[:, None]
        sky = (0.5 + 0.5 * Nn[:, 2])[:, None]
        edge = ((1 - np.clip((Nn * V).sum(1), 0, 1)) ** 2 * np.clip(0.55 + 0.45 * (Nn @ back), 0, 1))[:, None]
        if env == "jour":
            light = (np.array((0.25, 0.25, 0.26)) + wrap * (0.30, 0.29, 0.28) + sky * 0.08 + edge * tip * 0.35)
        else:
            light = (np.array((0.030, 0.040, 0.072)) + wrap * (0.075, 0.042, 0.026) + sky * (0.008, 0.012, 0.03)
                     + edge * tip * np.array((0.07, 0.09, 0.16)))
        c = sh.LIGHT_CENTRE
        rel = X - c
        along = (rel * V).sum(1)
        core = np.exp(-(np.maximum((rel * rel).sum(1) - along * along, 0) ** 0.5 / G["sig_core"]) ** 4.0)
        fall = np.exp(-(rel * rel).sum(1) / G["sig_fall"] ** 2)
        I = G["glow"] * (1.0 if env == "jour" else G["dusk_gain"])
        E = I * (G["glow_floor"] + G["glow_core"] * core + G["glow_fall"] * fall) * (0.80 + 0.55 * tip)
        tint = np.array(m.EDGE) + (np.array(m.WARM) - np.array(m.EDGE)) * core[:, None]
        rim = (1 - np.abs((Nn * V).sum(1))) ** 2.2 * np.exp(-((rel * rel).sum(1) / 0.25 ** 2) ** 2)
        E = E + I * G["glow_rim"] * rim * (0.80 + 0.55 * tip)
        k_ = np.minimum(2 * rim, 1)[:, None]
        tint = tint * (1 - k_) + np.array((1.0, 0.66, 0.34)) * k_
        heart = 0.8 * np.exp(-np.maximum((rel * rel).sum(1) - along * along, 0) / 0.055 ** 2)[:, None]
        tint = tint * (1 - heart) + np.array((1.0, 0.90, 0.66)) * heart
        root = 0.82 + 0.18 * min(1.0, tip * 1.5)
        return np.clip(albedo * root * (light + E[:, None] * tint), 0, 1.4)

    def paint(name, verts, faces, col, smooth):
        ob = m.mesh_object(name, verts, faces, mat, smooth=smooth, col=col)
        ob.visible_shadow = name != "pfur"
        return ob

    def ribbons(P3, Nn, albedo, campos, env, sun, back):
        k = len(P3)
        tan = unit(np.gradient(P3, axis=1))
        side = unit(np.cross(tan, campos - P3))
        width = np.array((0.00078, 0.00054))[None, :, None]
        verts = np.concatenate((P3[:, :2] - side[:, :2] * width, P3[:, :2] + side[:, :2] * width, P3[:, 2:]), 1)
        cols = [shade(P3[:, i], Nn, albedo, tt, campos, env, sun, back) for i, tt in enumerate((0.0, 0.52, 1.0))]
        vcol = np.stack((cols[0], cols[1], cols[0], cols[1], cols[2]), 1)
        base = np.arange(k)[:, None, None] * 5
        faces = (base + np.array(((0, 2, 3), (0, 3, 1), (1, 3, 4)))[None]).reshape(-1, 3)
        return paint("pfur", verts.reshape(-1, 3), faces, vcol.reshape(-1, 3), False)

    for env in m.args.envs.split(","):
        m.set_env(env, suns, ground)
        hero.pose({}, env_gain=1.0 if env == "jour" else G["dusk_gain"])
        for v in m.args.views.split(","):
            az = m.AZ[v]
            m.aim(cam, suns, env, az)
            campos = np.array(cam.location)
            sun = np.array(m.cam_dir(az - 50, 40))
            back = np.array(m.cam_dir(az + 150, 32))
            objs = [ribbons(P, N, alb, campos, env, sun, back)]
            bn = sh.normal(bv, S)
            sc = m.gradient(bv[:, 2]) * 0.96 * (1 - 0.3 * hero.arm_shade(bv))[:, None] * m.eye_shade(bv)[:, None]
            sc += (m.PINK - sc) * (0.5 * m.blush(bv))[:, None]
            objs.append(paint("pbody", bv, bt, shade(bv, bn, sc, 0.3, campos, env, sun, back), True))
            for a in arms:
                an_ = a["AV"].copy()
                cap = hero.length - sh.ARM["r"]
                an_[:, 2] = np.where(an_[:, 2] > cap, an_[:, 2] - cap, 0)
                an_ = unit(an_) @ a["M"].T
                objs.append(paint("parm", a["V"], a["F"],
                                  shade(a["V"], an_, np.tile(m.WHITE * 0.90, (len(a["V"]), 1)), 0.3, campos, env,
                                        sun, back), True))
                objs.append(ribbons(a["P"], a["PN"], np.tile(m.WHITE * 0.92, (ARM_RIBBONS, 1)), campos, env, sun, back))
            m.render(m.os.path.join(m.args.out, f"v{var}_{v}_{env}_iphone.png"))
            m.clear_objects(objs)
