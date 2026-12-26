#!/usr/bin/env python3
"""Trials of docs/tech/pompli-moteur.md §11 on top of the GLSL preview, one at a time. Not the Metal.

  xvfb-run -a python scripts/try_fur.py poses.bin outdir backdrop.png [variant,...] [--az=0]
"""
import math
import sys
from pathlib import Path

import moderngl
import numpy as np
from PIL import Image

import preview_pompli as P

SIZE, MAP, HALF, DEEP = 1000, 384, 0.42, 1.4        # image, shadow map, half box and depth range (m)
SUN = np.array((-0.74, 0.15, 0.40)) / np.linalg.norm((-0.74, 0.15, 0.40))
#           shadow, through, vertices, copies, width
VARIANTS = {"base": (0, 0, 5, 1, 1.0), "ombre": (1, 0, 5, 1, 1.0), "transmise": (0, 1, 5, 1, 1.0),
            "lisses": (0, 0, 9, 1, 1.0), "fines": (0, 0, 5, 3, 0.45), "fines-lisses": (0, 0, 9, 3, 0.45),
            "tout": (1, 1, 9, 3, 0.45), "ombre-transmise": (1, 1, 5, 1, 1.0)}


def sub(s, old, new):
    assert old in s, old
    return s.replace(old, new, 1)


DECL = """uniform mat4 light_vp; uniform sampler2D light_map; uniform float shadow_on, through_on;
out float v_sun; out float v_thick;
void lit(vec3 w) {
    vec4 q = light_vp * vec4(w, 1.0);
    vec3 s = q.xyz * 0.5 + 0.5;
    float t = 0.0, th = 0.0;
    for (int k = 0; k < 4; k++) {
        vec2 o = vec2((k & 1) != 0 ? 1.0 : -1.0, (k & 2) != 0 ? 1.0 : -1.0) * 0.004 / (2.0 * HALF_);
        float d = max(s.z - textureLod(light_map, s.xy + o, 0.0).r, 0.0) * DEEP_;
        d = max(d - 0.003, 0.0);
        t += exp(-SIGMA_ * d); th += exp(-35.0 * d);
    }
    v_sun = mix(1.0, t * 0.25, shadow_on); v_thick = th * 0.25;
}
""".replace("HALF_", str(HALF)).replace("DEEP_", str(DEEP))


def shaders(nv, width, sigma, gain, show):
    strand = sub(P.STRAND, "void main() {", DECL.replace("SIGMA_", str(sigma)) + "void main() {")
    seg = (nv - 1) // 2
    strand = sub(strand, "float at_u = id < 2 ? 0.0 : (id < 4 ? 0.5 : 1.0);", f"float at_u = float(id / 2) / {seg}.0;")
    strand = sub(strand, "id == 4 ?", f"id == {nv - 1} ?")
    strand = sub(strand, "float radius = ", f"float radius = {width} * ")
    # Light through the coat (track 2): thin where the sun map says little lies in front.
    end = strand.rindex("}")
    strand = strand[:end] + """    lit(v_world);
    vec3 view = normalize(u.eye.xyz - v_world);
    float edge_ = 1.0 - abs(dot(v_normal, view));
    float ahead = pow(max(-dot(view, SUN_), 0.0), 4.0);
    v_glow += through_on * v_albedo * vec3(2.90, 1.80, 1.08) * v_thick * (0.35 + 0.65 * ahead) * (0.10 + 0.55 * edge_) * at_u * GAIN_;
}""".replace("GAIN_", str(gain)).replace("SUN_", "vec3(%f, %f, %f)" % tuple(SUN))
    skin = sub(P.SKIN, "void main() {", DECL.replace("SIGMA_", str(sigma)) + "void main() {")
    skin = skin[:skin.rindex("}")] + "    lit(v_world);\n}"
    face = sub(P.FACE, "void main() {", "out float v_sun;\nvoid main() {\n    v_sun = 1.0;")

    def pixel(s):
        s = sub(s, "in float v_gloss;", "in float v_gloss;\nin float v_sun;")
        s = sub(s, "vec3 ambient =", "wrap *= v_sun;\n    vec3 ambient =")
        return s.replace("color = vec4(c, 1.0);", "color = vec4(vec3(v_sun), 1.0);") if show else s
    return skin, strand, face, pixel(P.PIXEL), pixel(P.wisp_pixel())


def thicken(strands, copies):
    """`copies` x denser coat: jittered twins (stands in for a denser cook)."""
    if copies == 1:
        return strands
    rng = np.random.default_rng(7)
    out = np.concatenate([strands] * copies)
    n = len(strands)
    for name, amount, unit in (("root", 0.0030, 0.6), ("mid", 0.0015, 0.15), ("tip", 0.0040, 0.15)):
        j = rng.normal(0, amount, (len(out) - n, 3))
        v = out[name][n:].astype("f8") + j * 32767.0 / unit
        out[name][n:] = np.clip(v, -32767, 32767)
    out["phase"][n:] = rng.integers(0, 256, len(out) - n)
    # Interleaved, so that the prefix (LOD, wisps) stays spread over him.
    return out[np.arange(len(out)).reshape(copies, n).T.ravel()]


def light_matrix():
    f = -SUN
    r = np.cross(f, (0, 1, 0)); r /= np.linalg.norm(r)
    up = np.cross(r, f)
    eye = np.array((0.0, 0.25, 0.0)) + SUN * DEEP / 2
    view = np.eye(4); view[:3, :3] = np.stack((r, up, -f)); view[:3, 3] = -view[:3, :3] @ eye
    proj = np.diag((1 / HALF, 1 / HALF, -2 / DEEP, 1.0)); proj[2, 3] = -1
    return proj @ view, eye


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    opt = dict(a[2:].split("=") for a in sys.argv[1:] if a.startswith("--"))
    az, pose = float(opt.get("az", 0)), opt.get("pose", "attente")
    data = Path(args[0]).read_bytes()
    q = next(np.frombuffer(data, "<f4", 80, i + 16).copy() for i in range(0, len(data), 336)
             if data[i:i + 16].rstrip(b"\0").decode() == pose).reshape(20, 4)
    out = Path(args[1]); out.mkdir(parents=True, exist_ok=True)
    rig, skin, skin_i, base_strands, face, face_i, shapes, _, _, _ = P.load()
    ctx = moderngl.create_standalone_context(require=330)
    for name in args[3].split(",") if len(args) > 3 else VARIANTS:
        shadow, through, nv, copies, width = VARIANTS[name]
        strands = thicken(base_strands, copies)
        n = len(strands)
        sk, st, fa, px, wpx = shaders(nv, width, float(opt.get("sigma", 80)), float(opt.get("gain", 1)), "show" in opt)
        progs = [ctx.program(vertex_shader=s, fragment_shader=f) for s, f in ((sk, px), (st, px), (fa, px), (st, wpx))]
        progs[3]["wisp"].value = True
        vp, eye = P.camera(2.6, az, 8, fov=math.radians(22.4))
        q[1, 3], q[17, 3], q[18], q[19] = n, 1.0, (1.0, 0.0, q[18, 2], n), (0, 127, 0, 0)
        arrays = {"a_root": strands["root"], "a_mid": strands["mid"], "a_tip": strands["tip"],
                  "a_normal": strands["normal"], "a_color": strands["color"], "a_info": strands["info"],
                  "a_bytes": np.stack((strands["part"], strands["phase"], strands["radius"]), 1)}
        a, b = int(q[15, 0]), int(q[15, 1])
        mouth = np.isin(face["info"][:, 0], (2, 3))
        sa, sb = np.zeros((len(face), 3)), np.zeros((len(face), 3))
        sa[mouth], sb[mouth] = shapes[a][face["morph"][mouth]], shapes[b][face["morph"][mouth]]
        body = P.skin_vao(ctx, progs[0], skin, skin_i)
        coat = P.vao(ctx, progs[1], arrays, instanced=True)
        head = P.vao(ctx, progs[2], {"a_position": face["position"], "a_normal": face["normal"][:, :3] / 127.0,
                                     "a_shape_a": sa, "a_shape_b": sb, "a_info": face["info"], **P.targets(face)[0]}, face_i)
        wisps = P.vao(ctx, progs[3], arrays, instanced=True)
        ctx.enable(moderngl.DEPTH_TEST)

        def pose_all(vp_, eye_):
            for prog in progs:
                P.set_pose(prog, q, rig, vp_, eye_)
                for k, v in (("shadow_on", shadow), ("through_on", through)):
                    if k in prog:
                        prog[k].value = v

        lvp, leye = light_matrix()
        depth = ctx.depth_texture((MAP, MAP))
        depth.compare_func = ""
        depth.filter = moderngl.NEAREST, moderngl.NEAREST
        depth.repeat_x = depth.repeat_y = False
        if shadow or through:
            shadow_fbo = ctx.framebuffer(depth_attachment=depth)
            empty = ctx.depth_texture((MAP, MAP))           # no read of the map being written
            empty.compare_func = ""
            empty.use(0)
            shadow_fbo.use(); shadow_fbo.clear(depth=1.0)
            pose_all(lvp, leye)
            body.render()
            coat.render(moderngl.TRIANGLE_STRIP, vertices=nv, instances=n)
        depth.use(0)
        pose_all(vp, eye)
        for prog in progs:
            P.put(prog, "light_vp", lvp.T)
        target = ctx.texture((SIZE, SIZE), 4, dtype="f4")
        msaa = ctx.framebuffer([ctx.renderbuffer((SIZE, SIZE), 4, samples=4, dtype="f4")],
                               ctx.depth_renderbuffer((SIZE, SIZE), samples=4))
        fbo = ctx.framebuffer([target])
        msaa.use(); msaa.clear(0.0, 0.0, 0.0, 0.0)
        body.render()
        head.render()
        opaque, veil = ctx.query(samples=True), ctx.query(samples=True)
        with opaque:
            coat.render(moderngl.TRIANGLE_STRIP, vertices=nv, instances=n)
        ctx.enable(moderngl.BLEND)
        ctx.blend_func = moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA
        msaa.depth_mask = False
        with veil:
            wisps.render(moderngl.TRIANGLE_STRIP, vertices=nv, instances=(n // copies + 1) // 2 * copies)
        msaa.depth_mask = True
        ctx.disable(moderngl.BLEND)
        ctx.copy_framebuffer(fbo, msaa)
        raw = np.frombuffer(target.read(), "f4").reshape(SIZE, SIZE, 4)[::-1]
        cover = raw[..., 3:]
        img = raw[..., :3] + P.scene(vp, eye, SIZE, q, "jour", args[2]) * (1 - cover)
        Image.fromarray((P.neutral(img * 1.15) * 255).astype(np.uint8)).save(out / f"{name}.png")
        tris = n * (nv - 2) + (n // copies + 1) // 2 * copies * (nv - 2)
        print(f"{name}: tris_poil={tris} couverts={cover.sum():.0f} frag_opaques={opaque.samples // 4} "
              f"frag_voile={veil.samples // 4}")
        for x in (target, fbo, msaa, depth):
            x.release()


if __name__ == "__main__":
    main()
