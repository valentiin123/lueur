#!/usr/bin/env python3
"""Water must not move, thin or tint a strand: every pixel's rest-independent
world position and albedo, dry against wet, bit for bit (engine vertex code
turned into GLSL by `preview_pompli.py`; not the compiled Metal).

  xvfb-run -a python scripts/check_pompli_wet.py poses.bin water.bin
"""
import sys
from pathlib import Path

import moderngl
import numpy as np

import preview_pompli as P

PIXEL = """#version 330
in vec3 v_world, v_albedo, v_normal;
layout(location = 0) out vec4 where; layout(location = 1) out vec4 what;
void main() { where = vec4(v_world, 1.0); what = vec4(v_albedo + 0.0 * v_normal, 1.0); }"""

poses = Path(sys.argv[1]).read_bytes()
shots = [np.frombuffer(poses, "<f4", 80, i + 16).reshape(20, 4).copy() for i in range(0, len(poses), 336)
         if poses[i:i + 16].rstrip(b"\0").decode() in ("attente", "course", "saut", "joie", "effort")]
states = [s for s in P.water_states(sys.argv[2]) if s[0] in ("half_in", "half_out", "full_out", "full_30s")]
rig, skin, skin_i, strands, *_ = P.load()
ctx = moderngl.create_standalone_context(require=330)
progs = [ctx.program(vertex_shader=s, fragment_shader=PIXEL) for s in (P.SKIN, P.STRAND)]
size = 700
targets = [ctx.texture((size, size), 4, dtype="f4") for _ in range(2)]
fbo = ctx.framebuffer(targets, ctx.depth_renderbuffer((size, size)))
skin_vao = P.skin_vao(ctx, progs[0], skin, skin_i)
hair = P.vao(ctx, progs[1], {"a_root": strands["root"], "a_mid": strands["mid"], "a_tip": strands["tip"],
             "a_normal": strands["normal"], "a_color": strands["color"], "a_info": strands["info"],
             "a_bytes": np.stack((strands["part"], strands["phase"], strands["radius"]), 1)}, instanced=True)


def draw(q, az, water):
    vp, eye = P.camera(2.2, az, 8)
    fbo.use()
    ctx.enable(moderngl.DEPTH_TEST)
    fbo.clear(0.0, 0.0, 0.0, 0.0)
    for prog in progs:
        P.set_pose(prog, q, rig, vp, eye)
        P.set_water(prog, water)
    skin_vao.render()
    hair.render(moderngl.TRIANGLE_STRIP, vertices=5, instances=len(strands))
    return [t.read() for t in targets]


dry = np.zeros(164, "f4")
compared = 0
for q in shots:
    q[1, 3], q[17, 3] = len(strands), 1.0
    q[18] = (1.0, 0.0, q[18, 2], len(strands))
    q[19] = (0.0, 127, 0, 0)
    for az in (0, 90, 200):
        reference = draw(q, az, dry)
        assert np.frombuffer(reference[0], "f4").any(), "nothing drawn"
        for name, water in states:
            assert draw(q, az, water) == reference, f"{name}: shape or colour of the coat changed (az {az})"
            compared += 1
print(f"{compared} wet renders identical to dry (positions and albedo, {len(shots)} poses, 3 views)")
