"""Engine independent preview of the village: reads out/placement.json and the
glTF files, applies the LOD, culling and distance rules written in them, renders
stills with OpenGL and counts triangles and draw calls.

    xvfb-run -a python3 art/village/render.py OUTDIR [--views=a,b] [--stats]

Needs moderngl (desktop GL 3.3), numpy, Pillow. It is a reference for the look
and for the culling rules, not the game renderer. Not modelled: occlusion.
"""

import json
import math
import pathlib
import struct
import sys

import moderngl
import numpy as np
from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "out"
W, H, SHADOW = 1688, 780, 2048
TIER = "full"

# name: camera, target, hour ("day", "dusk", "night")
VIEWS = {
    "ruelle": ((0.15, 1.55, 20.6), (-0.2, 1.35, 10.0), "day"),
    "maison": ((0.9, 1.35, 17.2), (-2.4, 1.45, 14.0), "day"),
    "pont": ((4.3, 2.3, 11.7), (-0.6, 0.45, 8.9), "day"),
    "place": ((1.2, 3.3, 3.4), (-1.4, 0.9, -7.0), "day"),
    "marche": ((1.6, 1.8, 0.2), (7.0, 0.9, -2.4), "day"),
    "terrasse": ((-4.2, 3.0, -9.9), (3.0, 1.9, -12.2), "day"),
    "soir": ((0.5, 1.8, 6.2), (-0.8, 1.7, -4.0), "dusk"),
    "soir_ruelle": ((0.15, 1.55, 20.6), (-0.2, 1.35, 10.0), "dusk"),
    "soir_maison": ((0.9, 1.35, 17.2), (-2.4, 1.45, 14.0), "dusk"),
    "soir_pont": ((4.3, 2.3, 11.7), (-0.6, 0.45, 8.9), "dusk"),
    "soir_marche": ((1.6, 1.8, 0.2), (7.0, 0.9, -2.4), "dusk"),
    "nuit": ((0.15, 1.6, 18.6), (-0.2, 1.5, 9.0), "night"),
    "ensemble": ((24.0, 19.0, 36.0), (-1.0, 0.0, -1.0), "day"),
    # hero height: the camera a player actually has
    "heros": ((-0.7, 0.62, 15.7), (-2.6, 0.55, 14.0), "day"),
    "sol": ((0.9, 0.75, 7.0), (-0.4, 0.05, 5.0), "day"),
    "berge": ((-3.2, 0.9, 6.9), (-7.0, 0.0, 9.6), "day"),
    "horizon": ((-2.0, 6.5, 24.0), (-14.0, 2.0, -20.0), "day"),
    "champs": ((10.0, 2.2, 22.0), (40.0, 2.0, 40.0), "day"),
}
# inside the houses, in their own frame: house, camera, target, hour
INSIDE = {
    "boulangerie": ("h_bakery", (-0.3, 1.35, 1.08), (0.15, 0.45, -0.9), "day"),
    "boulangerie_four": ("h_bakery", (0.45, 1.05, 0.95), (-0.95, 0.55, -0.9), "dusk"),
    "auberge": ("h_inn", (0.95, 1.3, 1.15), (-1.2, 0.35, -0.8), "day"),
    "auberge_bar": ("h_inn", (-0.55, 1.3, 0.75), (2.3, 0.45, -0.55), "dusk"),
    "moulin": ("h_mill", (0.75, 1.5, 1.15), (-0.35, 0.6, -0.6), "day"),
    **{name: (module, None, None, "day") for name, module in (
        ("potion", "h_potion"), ("the", "h_tea"), ("fleurs", "h_flower"), ("atelier", "h_flower:1"),
        ("cordonnier", "h_narrow"), ("livres", "h_narrow:1"), ("foyer", "h_thatch_a"), ("potier", "h_thatch_a:1"),
        ("tisserand", "h_thatch_b"), ("menuisier", "h_thatch_b:1"), ("horloger", "h_tall"), ("dortoir", "h_long"),
        ("cuisine", "h_ell"), ("berger", "h_stone"))},
    "seuil": ("h_bakery", (1.2, 1.05, 3.0), (0.75, 0.55, 0.0), "day"),
    "grange": ("h_barn", None, None, "day"),
    "tour": ("h_tower", None, None, "day"),
    # upstairs, from a front corner of the storey
    "etage_auberge": ("h_inn", (1.5, 2.85, 1.2), (-1.0, 1.9, -0.8), "dusk"),
    "etage_fleurs": ("h_flower", (1.15, 2.6, 1.0), (-0.6, 1.7, -0.6), "day"),
}
# sun direction, sun colour, sky light, ground bounce, sky top, horizon, night amount
HOURS = {
    "day": ((0.55, 0.62, 0.45), (2.1, 1.75, 1.3), (0.34, 0.44, 0.66), (0.26, 0.21, 0.17),
            (0.16, 0.36, 0.72), (0.72, 0.68, 0.62), 0.0),
    # a quarter of an hour after sunset: cool sky light, a low rose glow, lamps lit
    "dusk": ((0.85, 0.14, 0.3), (0.75, 0.34, 0.2), (0.17, 0.23, 0.46), (0.1, 0.085, 0.1),
             (0.035, 0.075, 0.22), (0.62, 0.33, 0.27), 0.82),
    "night": ((-0.4, 0.7, 0.35), (0.16, 0.26, 0.55), (0.04, 0.075, 0.2), (0.02, 0.025, 0.06),
              (0.004, 0.006, 0.025), (0.04, 0.04, 0.1), 1.0),
}

COMMON = """
uniform sampler2D lamp_map; uniform sampler2D noise_tex; uniform float night;
float lamp_at(vec3 p) {
    vec2 b = textureLod(lamp_map, p.xz / 64.0 + 0.5, 0.0).rg;
    return mix(b.r, b.g, clamp((p.y - 0.6) / 1.7, 0.0, 1.0)) * (1.0 - smoothstep(3.6, 5.2, p.y));
}
"""
LIGHT = """
uniform vec3 sun_dir, sun_col, sky_col, ground_col, fog_col, eye;
uniform mat4 light_mvp; uniform sampler2DShadow shadow_map;
float shadow(vec3 p) {
    vec4 q = light_mvp * vec4(p, 1.0);
    vec3 s = q.xyz / q.w * 0.5 + 0.5;
    if (s.x < 0.0 || s.x > 1.0 || s.y < 0.0 || s.y > 1.0 || s.z > 1.0) return 1.0;
    float sum = 0.0;
    for (int i = -2; i <= 2; i++) for (int j = -2; j <= 2; j++)
        sum += texture(shadow_map, vec3(s.xy + vec2(i, j) / 2048.0, s.z - 0.0006));
    return sum / 25.0;
}
vec3 fog(vec3 c, vec3 p) { return mix(c, fog_col, 1.0 - exp(-max(distance(p, eye) - 16.0, 0.0) * 0.0042)); }
vec3 ambient(vec3 n) { return mix(ground_col, sky_col, n.y * 0.5 + 0.5); }
"""
MESH_VS = """#version 330
in vec3 in_pos; in vec3 in_nrm; in vec4 in_tan; in vec2 in_uv; in vec2 in_uv2; in vec4 in_col;
in vec4 i0, i1, i2;
uniform mat4 mvp; uniform float foliage_mode;
out vec3 world, nrm, tan_; out vec2 uv, uv2; out vec4 col;
void main() {
    mat4 m = transpose(mat4(i0, i1, i2, vec4(0, 0, 0, 1)));
    world = (m * vec4(in_pos, 1.0)).xyz;
    nrm = mat3(m) * in_nrm; tan_ = mat3(m) * in_tan.xyz;
    uv = in_uv; uv2 = in_uv2; col = in_col;
    gl_Position = mvp * vec4(world, 1.0);
}
"""
OPAQUE_FS = "#version 330\n" + COMMON + LIGHT + """
uniform sampler2DArray albedo_tex; uniform sampler2DArray normal_tex; uniform sampler2DArray orm_tex;
uniform float indoor;
in vec3 world, nrm, tan_; in vec2 uv, uv2; in vec4 col; out vec4 frag;
void main() {
    float layer = floor(uv2.x + 0.5);
    vec3 n = normalize(nrm), v = normalize(eye - world);
    vec3 c;
    if (layer > 101.5) {            // the room behind a window
        float warm = smoothstep(0.25, 0.45, col.r);
        c = col.rgb * (0.5 * ambient(n) + warm * mix(0.25, 1.35, night) + (1.0 - warm) * 0.16);
    } else if (layer > 100.5) {     // window panes
        float warm = smoothstep(0.08, 0.2, dot(col.rgb, vec3(0.33)));
        vec3 r = reflect(-v, n);
        vec3 glass = mix(vec3(0.05, 0.08, 0.12), sky_col * 1.3, clamp(r.y * 1.6 + 0.3, 0.0, 1.0));
        c = mix(glass, col.rgb * 0.25, warm * 0.3) + col.rgb * warm * mix(0.06, 1.5, night);
        c += pow(max(dot(r, sun_dir), 0.0), 60.0) * sun_col * shadow(world + n * 0.03);
    } else if (layer > 50.0) {      // lanterns, jars
        c = col.rgb * (0.45 * ambient(n) + 0.25 + 1.5 * night);
    } else {
        vec3 tex = texture(albedo_tex, vec3(uv, layer)).rgb;
        vec3 base = min(tex * col.rgb * 1.9, vec3(0.92));
        if (layer < 0.5) {          // weathered lime wash, damp foot
            float patches = texture(noise_tex, vec2(world.x + world.z, world.y) * 0.23).r;
            base *= 0.74 + 0.5 * patches;
            base *= mix(vec3(0.72, 0.7, 0.6), vec3(1.0), smoothstep(0.3, 1.2, world.y + patches * 0.5 - 0.25));
        }
        vec3 t = normalize(tan_ - n * dot(n, tan_) + 1e-5), b = cross(n, t);
        vec3 nm = texture(normal_tex, vec3(uv, layer)).rgb * 2.0 - 1.0;
        vec3 bump = normalize(t * nm.x - b * nm.y + n * max(nm.z, 0.2));
        vec3 orm = texture(orm_tex, vec3(uv, layer)).rgb;
        float rough = clamp(orm.g, 0.25, 1.0), metal = orm.b * 0.7;
        float ao = (col.a * col.a * 0.55 + col.a * 0.45) * mix(1.0, orm.r, 0.85);
        float nl = max(dot(bump, sun_dir), 0.0);
        float lit = step(-0.1, dot(n, sun_dir)) * shadow(world + n * 0.03);
        float sun = (nl * 0.9 + 0.1) * lit;
        c = base * (1.0 - metal) * (sun_col * sun * mix(1.0, ao, 0.35) + mix(ambient(bump) * 1.15, vec3(0.36, 0.3, 0.25), indoor) * ao);
        c += base * vec3(1.0, 0.66, 0.38) * uv2.y * mix(0.35, 1.0, ao) * 1.5 * indoor;
        // GGX sun highlight and a rough reflection of the sky
        vec3 h = normalize(v + sun_dir);
        float a2 = pow(rough, 4.0), nh = max(dot(bump, h), 0.0), nv = max(dot(bump, v), 0.05);
        float d = a2 / pow(nh * nh * (a2 - 1.0) + 1.0, 2.0);
        float k = (rough + 1.0) * (rough + 1.0) / 8.0;
        float g = 1.0 / ((nv * (1.0 - k) + k) * (nl * (1.0 - k) + k));
        vec3 f0 = mix(vec3(0.04), base, metal);
        vec3 f = f0 + (1.0 - f0) * pow(1.0 - max(dot(v, h), 0.0), 5.0);
        c += sun_col * f * min(d * g * 0.25 * nl, 6.0) * lit;
        vec3 fr = f0 + (max(vec3(1.0 - rough), f0) - f0) * pow(1.0 - nv, 5.0);
        c += fr * ambient(reflect(-v, bump)) * ao * (1.0 - rough * 0.6) * 1.4;
        c += base * vec3(1.0, 0.6, 0.3) * lamp_at(world) * night * 2.1 * mix(0.3, 1.0, ao) * (1.0 - indoor);
    }
    if (layer > 100.5) {            // old glass is never even: layer 12 grain, by world position
        float g = texture(albedo_tex, vec3((world.x + world.z) / 0.7, world.y / 0.7, 12.0)).r;
        c *= clamp(1.0 + (g / 0.49 - 1.0) * 1.3, 0.75, 1.25);
    }
    frag = vec4(fog(c, world), 1.0);
}
"""
FOLIAGE_FS = "#version 330\n" + COMMON + LIGHT + """
uniform sampler2D atlas; uniform float indoor;
in vec3 world, nrm, tan_; in vec2 uv, uv2; in vec4 col; out vec4 frag;
void main() {
    vec4 tex = texture(atlas, uv);
    float a = (tex.a - 0.45) / max(fwidth(tex.a), 1e-4) + 0.5;
    if (a < 0.05) discard;
    vec3 base = tex.rgb * col.rgb, n = normalize(nrm);
    float sun = (max(dot(n, sun_dir), 0.0) * 0.6 + 0.35) * mix(0.25, 1.0, shadow(world + sun_dir * 0.12));
    vec3 c = base * (sun_col * sun + ambient(n) * (0.35 + 0.65 * col.a) * 1.25);
    c += base * mix(vec3(1.0, 0.56, 0.24) * lamp_at(world) * night * 2.2, vec3(1.0, 0.66, 0.38) * uv2.y * 1.5, indoor);
    frag = vec4(fog(c, world), clamp(a, 0.0, 1.0));
}
"""
WATER_FS = "#version 330\n" + COMMON + LIGHT + """
in vec3 world, nrm, tan_; in vec2 uv, uv2; in vec4 col; out vec4 frag;
uniform vec3 horizon_col;
void main() {
    float a = texture(noise_tex, world.xz * 0.23).r, b = texture(noise_tex, world.xz * 0.61 + 0.3).r;
    vec3 n = normalize(vec3((a - 0.5) * 0.5, 1.0, (b - 0.5) * 0.5)), v = normalize(eye - world);
    float fres = pow(1.0 - max(dot(n, v), 0.0), 3.0);
    float edge = smoothstep(0.5, 0.95, abs(uv.y - 0.5) * 2.0);
    vec3 c = mix(vec3(0.015, 0.13, 0.17), vec3(0.08, 0.19, 0.13), edge);
    c *= (sky_col + sun_col * 0.25 * shadow(world)) * 1.4;
    c = mix(c, horizon_col * 0.8, fres * 0.75);
    c += smoothstep(0.66, 0.75, a * 0.5 + b * 0.5) * 0.18 * (sky_col + sun_col * 0.2);
    c += vec3(1.0, 0.55, 0.2) * lamp_at(world) * night * smoothstep(0.42, 0.7, b);
    frag = vec4(fog(c, world), 1.0);
}
"""
DEPTH_FS = """#version 330
uniform sampler2D atlas; uniform float cutout;
in vec2 uv;
void main() { if (cutout > 0.5 && texture(atlas, uv).a < 0.45) discard; }
"""
SKY_VS = """#version 330
in vec2 in_pos; out vec2 p;
void main() { p = in_pos; gl_Position = vec4(in_pos, 0.9999, 1.0); }
"""
SKY_FS = """#version 330
uniform mat4 inv; uniform vec3 eye, top, horizon, sun_dir; uniform float night; uniform sampler2D noise_tex;
in vec2 p; out vec4 frag;
void main() {
    vec4 q = inv * vec4(p, 1.0, 1.0);
    vec3 d = normalize(q.xyz / q.w - eye);
    vec3 c = mix(horizon, top, pow(clamp(d.y, 0.0, 1.0), 0.55));
    vec2 cp = d.xz / (d.y + 0.18);
    float cl = texture(noise_tex, cp * 0.11).r * 0.65 + texture(noise_tex, cp * 0.31).r * 0.35;
    c = mix(c, mix(vec3(1.0, 0.93, 0.85), horizon * 1.3, 0.3) * mix(1.0, 0.08, night),
            smoothstep(0.52, 0.72, cl) * smoothstep(0.0, 0.2, d.y));
    c += step(0.9985, fract(sin(dot(floor(d.xz / (d.y + 0.4) * 260.0), vec2(12.9, 78.2))) * 43758.5)) * night * 0.6;
    frag = vec4(c, 1.0);
}
"""
SPRITE_VS = """#version 330
in vec2 in_pos; in vec3 i_pos; in vec2 i_par;
uniform mat4 mvp; uniform vec3 right, up, toward;
out vec2 p; out float a;
void main() {
    p = in_pos; a = i_par.y;
    vec3 w = i_pos + (right * in_pos.x + up * in_pos.y) * i_par.x + toward * 0.2;
    gl_Position = mvp * vec4(w, 1.0);
}
"""
SPRITE_FS = """#version 330
uniform vec3 tint;
in vec2 p; in float a; out vec4 frag;
void main() { float f = max(0.0, 1.0 - length(p)); frag = vec4(tint, f * f * a); }
"""
POST_FS = """#version 330
uniform sampler2D scene; in vec2 p; out vec4 frag;
vec3 aces(vec3 x) { return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0); }
void main() {
    vec3 c = aces(texture(scene, p * 0.5 + 0.5).rgb * 0.6);
    c = pow(c, vec3(1.0 / 2.2));
    c = mix(vec3(dot(c, vec3(0.3, 0.59, 0.11))), c, 1.08);
    frag = vec4(c * (1.0 - 0.16 * pow(length(p) * 0.72, 3.0)), 1.0);
}
"""


def read_glb(path):
    data = path.read_bytes()
    n = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20:20 + n])
    blob = data[28 + n:]

    def get(i):
        acc = doc["accessors"][i]
        view = doc["bufferViews"][acc["bufferView"]]
        dtype = {5126: "<f4", 5123: "<u2", 5125: "<u4"}[acc["componentType"]]
        width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[acc["type"]]
        a = np.frombuffer(blob, dtype, acc["count"] * width, view["byteOffset"]).reshape(-1, width)
        return a.astype("f4") / 65535 if acc.get("normalized") else a

    prim = doc["meshes"][0]["primitives"][0]
    att = prim["attributes"]
    keys = ["POSITION", "NORMAL", "TANGENT", "TEXCOORD_0", "TEXCOORD_1", "COLOR_0"]
    vertices = np.concatenate([get(att[k]) for k in keys], axis=1).astype("f4")
    return vertices, get(prim["indices"]).astype("u4").ravel()


def look_at(eye, target):
    f = np.asarray(target, float) - eye
    f /= np.linalg.norm(f)
    r = np.cross(f, [0, 1, 0])
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    m = np.eye(4)
    m[0, :3], m[1, :3], m[2, :3] = r, u, -f
    m[:3, 3] = -m[:3, :3] @ eye
    return m, r, u, f


def perspective(fov, aspect, near=0.15, far=900.0):
    t = 1 / math.tan(math.radians(fov) / 2)
    return np.array([[t / aspect, 0, 0, 0], [0, t, 0, 0],
                     [0, 0, (far + near) / (near - far), 2 * far * near / (near - far)], [0, 0, -1, 0]])


def rows(inst):
    x, y, z, yaw, s = inst
    c, q = math.cos(yaw) * s, math.sin(yaw) * s
    return [c, 0, q, x, 0, s, 0, y, -q, 0, c, z]


IDENTITY = [0, 0, 0, 0, 1.0]  # x, y, z, yaw, scale


def in_view(vp, centre, radius):
    """A sphere against the six planes of the view: a room is only drawn when
    one of its openings can be on screen (civilisation.md 3.4)."""
    for i in range(3):
        for sign in (1, -1):
            plane = vp[3] + sign * vp[i]
            if plane[:3] @ centre + plane[3] < -radius * np.linalg.norm(plane[:3]):
                return False
    return True


class Scene:
    def __init__(self):
        self.place = json.loads((OUT / "placement.json").read_text())
        self.ctx = ctx = moderngl.create_standalone_context(require=330)
        tex = OUT / "textures"
        self.arrays = [self.texture_array(tex / "albedo.png", True), self.texture_array(tex / "normal.png", False),
                       self.texture_array(tex / "orm.png", False)]
        self.atlas = self.texture(tex / "foliage.png", "RGBA", srgb=True)
        self.atlas.repeat_x = self.atlas.repeat_y = False
        self.lamps = self.texture(tex / "lightmap.png", "RGB", mips=False)
        self.lamps.repeat_x = self.lamps.repeat_y = False
        rng = np.random.default_rng(3)
        noise = np.zeros((256, 256))
        for size, amp in ((8, 0.55), (16, 0.25), (32, 0.13), (64, 0.07)):
            small = Image.fromarray((rng.random((size, size)) * 255).astype(np.uint8))
            wrapped = Image.new("L", (size * 3, size * 3))
            for i in range(9):
                wrapped.paste(small, ((i % 3) * size, (i // 3) * size))
            big = wrapped.resize((768, 768), Image.BICUBIC).crop((256, 256, 512, 512))
            noise += np.asarray(big, float) / 255 * amp
        self.noise = ctx.texture((256, 256), 1, (np.clip((noise - 0.5) * 1.6 + 0.5, 0, 1) * 255).astype("u1").tobytes())
        self.noise.build_mipmaps()

        def program(fs, vs=MESH_VS):
            return ctx.program(vertex_shader=vs, fragment_shader=fs)

        self.programs = {"opaque": program(OPAQUE_FS), "foliage": program(FOLIAGE_FS), "water": program(WATER_FS),
                         "depth": program(DEPTH_FS)}
        self.sky = program(SKY_FS, SKY_VS)
        self.sprite = program(SPRITE_FS, SPRITE_VS)
        self.post = program(POST_FS, SKY_VS)
        self.quad = ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], "f4").tobytes())
        self.meshes = {}
        self.shadow_tex = ctx.depth_texture((SHADOW, SHADOW))
        self.shadow_tex.compare_func = "<="
        self.shadow_tex.repeat_x = self.shadow_tex.repeat_y = False
        self.shadow_fbo = ctx.framebuffer(depth_attachment=self.shadow_tex)
        self.msaa = ctx.framebuffer(ctx.renderbuffer((W, H), 4, samples=4, dtype="f2"),
                                    ctx.depth_renderbuffer((W, H), samples=4))
        self.resolved = ctx.texture((W, H), 4, dtype="f2")
        self.resolve_fbo = ctx.framebuffer(self.resolved)
        self.final = ctx.simple_framebuffer((W, H))

    def texture(self, path, mode, srgb=False, mips=True):
        image = Image.open(path).convert(mode)
        t = self.ctx.texture(image.size, len(mode), image.tobytes(),
                             internal_format=0x8C43 if srgb else None)
        if mips:
            t.build_mipmaps()
            t.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
            t.anisotropy = 8.0
        return t

    def texture_array(self, path, srgb):
        image = Image.open(path).convert("RGB")
        side = image.width // 4
        data = b"".join(image.crop((i % 4 * side, i // 4 * side, (i % 4 + 1) * side, (i // 4 + 1) * side)).tobytes()
                        for i in range(16))
        t = self.ctx.texture_array((side, side, 16), 3, data)
        if srgb:  # moderngl has no sRGB array format: convert to linear here
            a = np.frombuffer(data, "u1") / 255.0
            lin = np.where(a < 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
            t = self.ctx.texture_array((side, side, 16), 3, lin.astype("f2").tobytes(), dtype="f2")
        t.build_mipmaps()
        t.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
        t.anisotropy = 8.0
        return t

    def mesh(self, info):
        name = info["file"]
        if name not in self.meshes:
            v, i = read_glb(OUT / name)
            self.meshes[name] = (self.ctx.buffer(v.tobytes()), self.ctx.buffer(i.tobytes()), len(i) // 3)
        return self.meshes[name]

    # ---- the engine side rules ---------------------------------------------

    def draw_list(self, eye, view_proj, optimised=True):
        """[(kind, mesh info, [instances])] for the camera and for the sun."""
        P = self.place
        planes = [view_proj[3] + s * view_proj[i] for i in range(3) for s in (1, -1)]

        def seen(lo, hi):
            return all(sum(p[k] * (hi[k] if p[k] > 0 else lo[k]) for k in range(3)) + p[3] >= 0 for p in planes)

        def bounds(info, inst):
            x, y, z, yaw, s = inst
            c, q = math.cos(yaw), math.sin(yaw)
            pts = [(x + (c * px + q * pz) * s, z + (-q * px + c * pz) * s)
                   for px in (info["min"][0], info["max"][0]) for pz in (info["min"][2], info["max"][2])]
            return ((min(a for a, _ in pts), y + info["min"][1] * s, min(b for _, b in pts)),
                    (max(a for a, _ in pts), y + info["max"][1] * s, max(b for _, b in pts)))

        main, shadow = [], []
        tier = P["tiers"][TIER]

        def box_distance(lo, hi):
            return math.dist(eye, [min(max(e, a), b) for e, a, b in zip(eye, lo, hi)])

        def add(lods, instances, lod_distance, max_distance, casts):
            casts = casts and not optimised  # shadows come from the clusters only
            groups = {}
            for inst in instances:
                first = next(iter(lods[0].values()))
                lo, hi = bounds(first, inst)
                d = box_distance(lo, hi)
                if not optimised:
                    for kind, info in lods[0].items():
                        groups.setdefault((0, kind, False), []).append(inst)
                    continue
                if max_distance and d > max_distance * tier["sight_scale"]:
                    continue
                level = 0 if len(lods) == 1 or not lod_distance or d < lod_distance * tier["lod_scale"] else 1
                if seen(lo, hi):
                    for kind in lods[level]:
                        groups.setdefault((level, kind, False), []).append(inst)
                if casts and d < P["shadow_distance"]:
                    far_level = len(lods) - 1
                    for kind in lods[far_level]:
                        groups.setdefault((far_level, kind, True), []).append(inst)
            for (level, kind, is_shadow), list_ in groups.items():
                (shadow if is_shadow else main).append((kind, lods[level][kind], list_))
                if not optimised and casts:
                    shadow.append((kind, lods[level][kind], list_))

        # Rooms: only from inside, or close to their door (which then opens).
        hidden, opened = set(), {}
        for room in P.get("interiors", []):
            cx, cy, cz = room["room"]["center"]
            c, q = math.cos(room["room"]["yaw"]), math.sin(room["room"]["yaw"])
            dx, dz = eye[0] - cx, eye[2] - cz
            w, h, d = room["room"]["size"]
            within = abs(c * dx - q * dz) < w / 2 and abs(q * dx + c * dz) < d / 2 and abs(eye[1] - cy) < h + 1.6  # upstairs included
            near = any(math.dist(eye, o["center"]) < room["draw_distance"]  # seen through: from its outer side only
                       and (eye[0] - o["center"][0]) * math.sin(o["yaw"]) + (eye[2] - o["center"][2]) * math.cos(o["yaw"]) > -0.2
                       and in_view(view_proj, o["center"], max(o["width"], o["height"]))
                       for o in room["portals"])
            if not optimised or not (within or near):
                continue
            hidden.add((room["backs"]["module"], room["backs"]["instance"]))
            if within or math.dist(eye, room["portals"][0]["center"]) < 3.5:
                opened[(room["door"]["module"], room["door"]["instance"])] = room["door"]["open_angle"]
            for kind, info in room["mesh"].items():
                main.append((kind, info, [room["transform"] + [1.0]], 1.0))

        # A far cluster replaces all its members with one mesh per kind.
        merged = {}
        for cluster in P["clusters"] if optimised else []:
            parts = list(cluster["mesh"].values())
            lo = [min(p["min"][k] for p in parts) for k in range(3)]
            hi = [max(p["max"][k] for p in parts) for k in range(3)]
            d = box_distance(lo, hi)
            if d < P["shadow_distance"] and "shadow" in cluster:
                # leaf cards inside it keep their alpha test
                shadow.append(("opaque", cluster["shadow"], [IDENTITY]))
            if d < P["cluster_distance"]:
                continue
            for module, indices in cluster["members"].items():
                merged.setdefault(module, set()).update(indices)
            for kind, info in cluster["mesh"].items():
                if seen(lo, hi):
                    main.append((kind, info, [IDENTITY]))
        # Only the closest buildings get their detailed level in the lean tier.
        allowed = None
        if tier["max_detailed_houses"] is not None:
            near = sorted((math.dist((eye[0], eye[2]), (v[0], v[2])), name, i) for name, l in P["instances"].items()
                          if name.startswith("h_") for i, v in enumerate(l))
            allowed = {(name, i) for _, name, i in near[:tier["max_detailed_houses"]]}
        for name, module in P["kit"].items():
            skip = merged.get(name, ())
            instances = [[x, y, z, yaw + opened.get((name, i), 0.0), s]
                         for i, (x, y, z, yaw, s) in enumerate(P["instances"].get(name, []))
                         if i not in skip and (name, i) not in hidden]
            if allowed is not None and name.startswith("h_"):
                for i, v in enumerate(P["instances"][name]):
                    if i not in skip:
                        lods = module["lods"] if (name, i) in allowed else module["lods"][1:]
                        add(lods, [v], module["lod_distance"], module["max_distance"], module["cast_shadow"])
                continue
            add(module["lods"], instances, module["lod_distance"], module["max_distance"], module["cast_shadow"])
        for name, sector in P["sectors"].items():
            add(sector["lods"], [IDENTITY], sector["lod_distance"], sector["max_distance"], False)
        add([{"water": P["water"]}], [IDENTITY], None, None, False)
        return main, shadow

    def draw(self, program, buffers, instances):
        vbo, ibo, tris = buffers
        inst = self.ctx.buffer(np.array([rows(i) for i in instances], "f4").tobytes())
        names = ["in_pos", "in_nrm", "in_tan", "in_uv", "in_uv2", "in_col"]
        sizes = [3, 3, 4, 2, 2, 4]
        used = [(n, s) for n, s in zip(names, sizes) if n in program]
        fmt = " ".join(f"{s}f" if n in program else f"{s * 4}x" for n, s in zip(names, sizes))
        vao = self.ctx.vertex_array(program, [(vbo, fmt, *[n for n, _ in used]), (inst, "4f 4f 4f/i", "i0", "i1", "i2")],
                                    ibo)
        vao.render(instances=len(instances))
        vao.release()
        inst.release()
        return tris * len(instances)

    def render(self, name, optimised=True, save=None):
        ctx = self.ctx
        fov = 52
        if name in INSIDE:  # camera and target given in the frame of a house
            house, a, b, hour = INSIDE[name]
            house, _, k = house.partition(":")
            x, y, z, yaw, _ = self.place["instances"][house][int(k or 0)]
            if a is None:  # from the front corner of the room, looking across it
                label_ = house + ("_" + k if k else "")
                w, h, d = next(r for r in self.place["interiors"] if r["name"] == label_)["room"]["size"]
                a, b = (w / 2 - 0.16, 1.32, d / 2 - 0.14), (-w * 0.2, 0.3, -d * 0.3)
            c, q = math.cos(yaw), math.sin(yaw)
            eye_t, target = [(x + c * p[0] + q * p[2], y + p[1], z - q * p[0] + c * p[2]) for p in (a, b)]
            fov = 74 if INSIDE[name][1] is None else 62
        else:
            eye_t, target, hour = VIEWS[name]
        eye = np.array(eye_t, float)
        sun_dir, sun_col, sky_col, ground_col, top, horizon, night = HOURS[hour]
        sun = np.array(sun_dir) / np.linalg.norm(sun_dir)
        view, right, up, forward = look_at(eye, target)
        vp = perspective(fov, W / H, 0.06) @ view
        main, shadow = self.draw_list(eye_t, vp, optimised)
        # Sun map centred a little ahead of the camera.
        centre = eye + forward * 12
        centre[1] = 0
        lv = look_at(centre + sun * 60, centre)[0]
        half = 20.0 if name not in ("ensemble", "loin", "horizon") else 40.0
        light = np.array([[1 / half, 0, 0, 0], [0, 1 / half, 0, 0], [0, 0, -2 / 130, -1], [0, 0, 0, 1]]) @ lv
        mat = lambda m: m.T.astype("f4").tobytes()

        counts = {"tris": 0, "draws": 0, "shadow_tris": 0, "shadow_draws": 0}
        self.shadow_fbo.use()
        ctx.clear(depth=1.0)
        ctx.enable(moderngl.DEPTH_TEST)
        ctx.disable(moderngl.CULL_FACE | moderngl.BLEND)
        depth = self.programs["depth"]
        depth["mvp"].write(mat(light))
        self.atlas.use(2)
        depth["atlas"] = 2
        for kind, info, instances in shadow:
            depth["cutout"] = 1.0 if kind == "foliage" else 0.0
            counts["shadow_tris"] += self.draw(depth, self.mesh(info), instances)
            counts["shadow_draws"] += 1

        self.msaa.use()
        ctx.clear(depth=1.0)
        self.noise.use(4)
        ctx.disable(moderngl.DEPTH_TEST)
        sky = self.sky
        sky["inv"].write(mat(np.linalg.inv(vp)))
        sky["eye"], sky["top"], sky["horizon"] = tuple(eye), top, horizon
        sky["night"], sky["noise_tex"] = night, 4
        if "sun_dir" in sky:
            sky["sun_dir"] = tuple(sun)
        ctx.vertex_array(sky, self.quad, "in_pos").render(moderngl.TRIANGLE_STRIP)
        ctx.enable(moderngl.DEPTH_TEST)

        units = {"albedo_tex": 0, "normal_tex": 1, "atlas": 2, "lamp_map": 3, "noise_tex": 4, "shadow_map": 5, "orm_tex": 6}
        for unit, t in enumerate([self.arrays[0], self.arrays[1], self.atlas, self.lamps, self.noise, self.shadow_tex]):
            t.use(unit)
        self.arrays[2].use(6)
        values = {"mvp": mat(vp), "light_mvp": mat(light), "sun_dir": tuple(sun), "sun_col": sun_col,
                  "sky_col": sky_col, "ground_col": ground_col, "fog_col": horizon, "horizon_col": horizon,
                  "eye": tuple(eye), "night": night}
        for key in ("opaque", "foliage", "water"):
            program = self.programs[key]
            for k, v in {**values, **units}.items():
                if k in program:
                    if isinstance(v, bytes):
                        program[k].write(v)
                    else:
                        program[k] = v
        for kind, info, instances, *inside in sorted(main, key=lambda m: m[0] == "foliage"):
            if "indoor" in self.programs[kind]:
                self.programs[kind]["indoor"] = inside[0] if inside else 0.0
            if kind == "foliage":
                ctx.enable_direct(0x809E)  # alpha to coverage
            counts["tris"] += self.draw(self.programs[kind], self.mesh(info), instances)
            counts["draws"] += 1
            if kind == "foliage":
                ctx.disable_direct(0x809E)

        if save:
            self.effects(vp, right, up, forward, eye, night, optimised)
            ctx.copy_framebuffer(self.resolve_fbo, self.msaa)
            self.final.use()
            ctx.disable(moderngl.DEPTH_TEST | moderngl.BLEND)
            self.resolved.use(0)
            self.post["scene"] = 0
            ctx.vertex_array(self.post, self.quad, "in_pos").render(moderngl.TRIANGLE_STRIP)
            Image.frombytes("RGB", (W, H), self.final.read()).transpose(Image.FLIP_TOP_BOTTOM).save(save)
        return counts

    def effects(self, vp, right, up, forward, eye, night, optimised):
        """Chimney smoke and lantern halos: two instanced draws."""
        ctx = self.ctx
        ctx.enable(moderngl.BLEND)
        self.msaa.depth_mask = False
        sprite = self.sprite
        sprite["mvp"].write(vp.T.astype("f4").tobytes())
        sprite["right"], sprite["up"], sprite["toward"] = tuple(right), tuple(up), tuple(-forward)
        puffs = []
        for i, (x, y, z) in enumerate(self.place["smoke"]):
            for k in range(9):
                t = (k + (i * 0.37) % 1) / 9
                puffs.append([x + 0.9 * t * t + math.sin(t * 9 + i) * 0.07, y + 1.6 * t, z + 0.5 * t * t,
                              0.13 + t * 0.34, (1 - t) * 0.55])
        glows = [[x, y, z, s * 0.9, 0.55 * night] for x, y, z, s in self.place["halos"]] if night > 0 else []
        for data, tint, additive in ((puffs, (0.75 - 0.6 * night, 0.72 - 0.57 * night, 0.72 - 0.5 * night), False),
                                     (glows, (1.0, 0.45, 0.12), True)):
            if not data:
                continue
            ctx.blend_func = (moderngl.SRC_ALPHA, moderngl.ONE if additive else moderngl.ONE_MINUS_SRC_ALPHA)
            sprite["tint"] = tint
            inst = ctx.buffer(np.array(data, "f4").tobytes())
            vao = ctx.vertex_array(sprite, [(self.quad, "2f", "in_pos"), (inst, "3f 2f/i", "i_pos", "i_par")])
            vao.render(moderngl.TRIANGLE_STRIP, instances=len(data))
        self.msaa.depth_mask = True
        ctx.disable(moderngl.BLEND)


def main():
    global TIER
    for arg in sys.argv[2:]:
        if arg.startswith("--tier="):
            TIER = arg.split("=")[1]
    out = pathlib.Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    views = list(VIEWS) + list(INSIDE)
    for arg in sys.argv[2:]:
        if arg.startswith("--views="):
            views = arg.split("=")[1].split(",")
    scene = Scene()
    for name in views:
        c = scene.render(name, save=out / f"{name}.png")
        print("SHOT %-9s total tris=%d draws=%d (shadow tris=%d draws=%d)" % (
            name, c["tris"] + c["shadow_tris"], c["draws"] + c["shadow_draws"], c["shadow_tris"], c["shadow_draws"]))
        if "--stats" in sys.argv:
            c = scene.render(name, optimised=False)
            print("WITHOUT %-9s total tris=%d draws=%d" % (
                name, c["tris"] + c["shadow_tris"], c["draws"] + c["shadow_draws"]))


if __name__ == "__main__":
    main()
