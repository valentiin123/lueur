#!/usr/bin/env python3
"""Offline image of the engine's Pompli: the vertex code is the Metal code of
Scene.metal turned into GLSL by text rules (so it is also type-checked), fed
with the cooked asset and the poses of `core/examples/pompli_poses.rs`.
The scene light and the tone curve are approximations: not an iPhone capture.

  xvfb-run -a python scripts/preview_pompli.py poses.bin outdir [shot,...] [--dist=2.2] [--az=20]
"""
import math
import re
import struct
import sys
from pathlib import Path

import moderngl
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
MSL = (ROOT / "engine/Shaders/Scene.metal").read_text().split("// ---------------------------------------------------------------- Pompli\n")[1]


def block(start):
    """The function starting at `start`, braces matched."""
    i = MSL.index(start)
    j = MSL.index("{", i)
    depth = 0
    for k in range(j, len(MSL)):
        depth += {"{": 1, "}": -1}.get(MSL[k], 0)
        if depth == 0:
            return MSL[i:k + 1]


def glsl(s):
    s = re.sub(r"//.*", "", s)
    s = re.sub(r"constant (\w+) &(\w+) = ", r"\1 \2 = ", s)
    s = re.sub(r"constant (\w+) [&*]", r"\1 ", s)
    s = s.replace("static ", "")
    for a, b in (("float3x3", "mat3"), ("float2", "vec2"), ("float3", "vec3"), ("float4", "vec4"),
                 ("half3", "vec3"), ("half", "float"), ("uint", "int"), ("M_PI_F", "PI"), ("atan2", "atan"), ("fract", "fract")):
        s = re.sub(rf"\b{a}\b", b, s)
    s = re.sub(r"\bsaturate\(", "sat(", s)
    s = re.sub(r"(\d)\.?h\b", r"\1.0", s)
    s = s.replace("half_", "halved")
    s = re.sub(r"const float (\w+)\[3\] = \{([^}]*)\}((?:, \w+\[3\] = \{[^}]*\})*);",
               lambda m: "".join(f"const float {n}[3] = float[3]({v});" for n, v in
                                 [(m[1], m[2])] + re.findall(r"(\w+)\[3\] = \{([^}]*)\}", m[3])), s)
    s = re.sub(r"const vec3 (\w+)\[(\d)\] = \{(.*?)\};", r"const vec3 \1[\2] = vec3[\2](\3);", s, flags=re.S)
    return s


HEAD = """#version 330
#define PI 3.14159265358979
float sat(float x) { return clamp(x, 0.0, 1.0); }
struct PompliPose { vec4 root, turn, shape, body, feet[2], arms[6], face, look, props, mouth, light, halo, extra, lod; };
struct PompliRig { vec4 eyes[8], mouth, drop, bulge, arms[8]; };
struct Uniforms { mat4 viewProjection; vec4 eye; };
uniform PompliPose p[1];
uniform PompliRig g;
uniform Uniforms u;
out vec3 v_world, v_normal, v_albedo, v_glow;
out float v_gloss;
"""
COMMON = "\n".join(glsl(block(s)) for s in ("static float3 pompli_deform", "static float3 pompli_turn", "static float3 pompli_world",
                                               "static float3x3 pompli_arm", "static float3 pompli_glow"))


def body(name, marker_from, marker_to):
    s = block(name)
    s = s[s.index(marker_from):s.index(marker_to)]
    return glsl(s).replace("p[1]", "p[0]")


def emit(world):
    return f"v_world = {world}; gl_Position = u.viewProjection * vec4(v_world, 1.0);"


SKIN = HEAD + """in vec3 a_position, a_normal, a_to, a_to_normal; in vec4 a_color, a_info, a_to_color, a_to_info;
""" + COMMON + """
void main() {
    vec3 x = mix(a_position, a_to, p[0].lod.x), n = mix(a_normal, a_to_normal, p[0].lod.x);
    ivec4 info = ivec4(a_info);
    vec4 c = mix(a_color, a_to_color, p[0].lod.x) / 255.0;
    float shadow = mix(a_info.y, a_to_info.y, p[0].lod.x) / 255.0;
""" + body("vertex PompliOut pompli_skin_vertex", "vec3 at, before" if False else "float3 at, before", "float3 world =") + """
""" + emit("pompli_world(at, p[0])") + """
""" + body("vertex PompliOut pompli_skin_vertex", "float3 albedo =", "o.normal =") + """
    v_normal = pompli_turn(turned, p[0]); v_albedo = albedo; v_gloss = 0.0;
    v_glow = albedo * pompli_glow(at, turned, v_world, p[0], g, u) * gain;
}"""

# The coat and the wisps share `pompli_strand` (§10); older shaders only have the vertex.
CLOUD = "static PompliOut pompli_strand(" in MSL
strand = block("static PompliOut pompli_strand(" if CLOUD else "vertex PompliOut pompli_strand_vertex")
STRAND = HEAD + """in vec3 a_root, a_mid, a_tip; in vec2 a_normal; in vec4 a_bytes, a_color, a_info;   // bytes: part, phase, radius
uniform bool wisp; out vec4 v_fibre;
""" + COMMON + """
void main() {
    int id = gl_VertexID, iid = gl_InstanceID;
    vec3 root = a_root * (0.6 / 32767.0), mid = a_mid * (0.15 / 32767.0), tip = a_tip * (0.15 / 32767.0);
    vec2 oct = a_normal / 127.0;
    vec3 n = vec3(oct, 1.0 - abs(oct.x) - abs(oct.y));
    if (n.z < 0.0) { n.xy = (1.0 - abs(n.yx)) * (step(0.0, n.xy) * 2.0 - 1.0); }
    n = normalize(n);
    float at_u = id < 2 ? 0.0 : (id < 4 ? 0.5 : 1.0);
    vec3 base, before;
""" + glsl(strand[strand.index("if (in.part == 0)"):strand.index("before = pompli_world(before + along")]).replace(
    "in.part", "int(a_bytes.x)").replace("p[1]", "p[0]").replace("uint arm", "int arm").replace("float(in.phase)", "a_bytes.y").replace("int(in.phase) & 7u) == 0u", "int(a_bytes.y) & 7) == 0") + """
""" + glsl(strand[strand.index("float count ="):strand.index("before += offset;")]).replace("float(in.radius)", "a_bytes.z").replace("(in.part == 0 ?", "(int(a_bytes.x) == 0 ?").replace(
    "float(iid)", "float(iid)").replace("in.part", "int(a_bytes.x)").replace("id & 1", "(id & 1) != 0") + """
""" + emit("world") + """
    if (kept <= 0.0) gl_Position = vec4(0, 0, -2, 1);
    vec4 c = a_color / 255.0;
    ivec4 info = ivec4(a_info);
""" + glsl(strand[strand.index("float dark ="):strand.index("o.glow =")]).replace("o.normal =", "v_normal =").replace(
    "o.albedo =", "v_albedo =").replace("half3(", "vec3(").replace("o.glow", "v_glow") + """
    v_gloss = 0.0;
""" + ("    v_glow = shine;" if "shine" in strand else
       "    v_glow = vec3(albedo * pompli_glow(base + along, n, v_world, p[0], g, u) * gain);") + (
    "\n    v_fibre = vec4(lateral, at_u, contour, a_bytes.y);" if CLOUD else "") + "\n}"

face = block("vertex PompliOut pompli_face_vertex")
FACE = HEAD + """in vec3 a_position, a_normal, a_to, a_to_normal, a_shape_a, a_shape_b; in vec4 a_info;
""" + COMMON + """
void main() {
    vec3 x = mix(a_position, a_to, p[0].lod.x), n = mix(a_normal, a_to_normal, p[0].lod.x);
    int kind = int(a_info.x), index = int(a_info.y);
    vec3 at[2], normal = n;
    bool shown = true;
""" + glsl(face[face.index("for (int f = 0"):face.index("float3 world =")]).replace("p[f]", "p[0]").replace(
    "int a = int(q.mouth.x) * shape_size + in.morph, b = int(q.mouth.y) * shape_size + in.morph;", "").replace(
    "mix(float3(shapes[a]), float3(shapes[b]), q.mouth.z)".replace("float3", "vec3"), "mix(a_shape_a, a_shape_b, q.mouth.z)") + """
""" + emit("pompli_world(at[0], p[0])") + """
    if (!shown) gl_Position = vec4(0, 0, -2, 1);
""" + glsl(face[face.index("const float3 albedos"):face.index("o.albedo =")]) + """
    v_albedo = albedos[kind]; v_glow = emits[kind]; v_normal = pompli_turn(normal, p[0]);
    v_gloss = (kind == 0 || kind == 4 || kind == 5) ? 1.0 : 0.0;
}"""

# The engine's light (sun, open-sky ambient, part of the albedo) and tone curve,
# without shadows, fog or MetalFX. "crepuscule" is made up: the game has one sun.
NEW = "premultiplied" in MSL
LIGHTS = {"jour": (1.0, 1.0), "crepuscule": (0.22, 0.45)}
IVORY = glsl(block("static float3 pompli_ivory")) if "pompli_ivory" in MSL else (
    "vec3 pompli_ivory(vec3 l, vec3 a, float s) { return l; }")
PART = float(re.search(r"float3 half_ = albedo \* ([0-9.]+);", MSL)[1])
HALO = np.array([float(v) for v in re.search(r"return float4\(float3\(([^)]*)\) \* a, a\)", MSL)[1].split(",")]
                if NEW else (0, 0, 0))
day_halo = re.search(r"o\.color = float4\(mix\(([0-9.]+),", MSL)
STRENGTH = float(day_halo[1]) if day_halo else 0.75
PIXEL = """#version 330
in vec3 v_world, v_normal, v_albedo, v_glow;
in float v_gloss;
struct Uniforms { mat4 viewProjection; vec4 eye; };
uniform Uniforms u;
uniform float sun_share = 1.0, sky_share = 1.0;
out vec4 color;
""" + IVORY + """
void main() {
    vec3 n = normalize(v_normal), sun = normalize(vec3(-0.74, 0.15, 0.40));
    float wrap = clamp((dot(n, sun) + 0.12) / 1.12, 0.0, 1.0);
    vec3 ambient = vec3(0.23, 0.32, 0.66) * (0.62 + 0.55 * n.y) * 0.8 + vec3(0.106, 0.103, 0.07) * (1.0 - 0.35 * n.y) * 1.15 + 0.03;
    vec3 base = v_albedo * PART_;
    vec3 c = pompli_ivory(base * (vec3(2.90, 1.80, 1.08) * wrap * sun_share + ambient * sky_share), base * sky_share,
                          clamp(dot(n, sun), 0.0, 1.0) * sun_share) + v_glow;
    if (v_gloss > 0.0) {
        vec3 view = normalize(u.eye.xyz - v_world);
        c += vec3(0.25, 0.3, 0.45) * sky_share * (0.03 + 0.8 * pow(1.0 - clamp(dot(n, view), 0.0, 1.0), 5.0));
    }
    color = vec4(c, 1.0);
}""".replace("PART_", str(PART))


def wisp_pixel():
    """`pompli_wisp_fragment` on top of the preview's light."""
    f = block("fragment float4 pompli_wisp_fragment")
    alpha = glsl(f[f.index("float lateral ="):f.index("PompliOut o;")]).replace("in.fibre", "v_fibre").replace("p->extra.x", "1.0")
    through = re.search(r"\+ float3\(([^)]*)\) \* \(([0-9.]+) \* contour", f)
    return PIXEL.replace("out vec4 color;", "in vec4 v_fibre;\nout vec4 color;").replace(
        "color = vec4(c, 1.0);", alpha + f"c += vec3({through[1]}) * ({through[2]} * contour * along);\n"
        "    color = vec4(c * a, a);")


def scene(vp, eye, size, q, light, backdrop=None):
    """Sky, ground and the quads of `pompli_quad_vertex`, behind the hero."""
    day = light == "jour"
    inv = np.linalg.inv(vp)
    x = (np.arange(size) + 0.5) / size * 2 - 1
    xx, yy = np.meshgrid(x, -x)
    far = np.stack((xx, yy, 0 * xx + 0.5, 0 * xx + 1), -1) @ inv.T
    ray = far[..., :3] / far[..., 3:] - eye
    ray /= np.linalg.norm(ray, axis=-1, keepdims=True)
    sky = np.array((0.42, 0.58, 0.85) if day else (0.035, 0.045, 0.10))
    horizon = np.array((0.80, 0.78, 0.72) if day else (0.16, 0.09, 0.09))
    img = sky + (horizon - sky) * np.clip(1 - ray[..., 1:2] * 5, 0, 1)
    scale = q[0, 3]

    def on_plane(point, normal):
        d = ray @ normal
        t = ((point - eye) @ normal) / np.where(np.abs(d) < 1e-6, 1e-6, d)
        return t, eye + ray * t[..., None]

    floor, at = on_plane(np.zeros(3), np.array((0.0, 1.0, 0.0)))
    ground = floor > 0
    img[ground] = (0.16, 0.19, 0.08) if day else (0.025, 0.03, 0.022)
    if backdrop:                 # the reference's own studio backdrop, row by row (through the tone curve)
        ref = np.asarray(Image.open(backdrop).convert("RGB").resize((size, size)), "f8")[:, 2:14].mean(1) / 255
        ref = np.stack([np.convolve(np.pad(c, 12, "edge"), np.ones(25) / 25, "valid") for c in ref.T], 1)   # no bands
        img = np.repeat((((ref + 0.055) / 1.055) ** 2.4 + 0.04)[:, None, :] / 1.15, size, 1)
    lum = q[16, 3]
    warm = np.array((1.0, 0.62, 0.32))

    def disc(centre, radius):
        return np.where(ground, np.linalg.norm(at[..., [0, 2]] - centre, axis=-1) / radius, 9.0)

    def shade(centre, radius, alpha):
        r = np.clip((disc(centre, radius) - 0.25) / 0.75, 0, 1)
        return 1 - alpha * (1 - r * r * (3 - 2 * r))[..., None]

    def gauss(r, width):
        return (np.exp(-(r * width) ** 2) * np.clip(4 * (1 - r), 0, 1))[..., None]

    img = img + gauss(disc(np.zeros(2), 0.60 * scale), 2.2) * warm * 0.10 * lum
    img *= shade(np.zeros(2), 0.30 * scale, 0.44 if NEW else 0.55)
    if NEW:
        for i in range(2):
            foot, turn = q[4 + i, :3], q[1]
            model = np.array((0.085 * (2 * i - 1) + foot[0], foot[1]))
            place = scale * np.array((turn[1] * model[0] - turn[0] * model[1], -turn[0] * model[0] - turn[1] * model[1]))
            lift = min(max(foot[2] / 0.08, 0.0), 1.0)
            img *= shade(place, 0.11 * scale * (1 + 0.3 * lift), 0.55 * (1 - 0.7 * lift))
    middle = np.array((0.0, 0.25 * scale, 0.0))
    away = (middle - eye) / np.linalg.norm(middle - eye)
    right = np.cross((0, 1, 0), away); right /= np.linalg.norm(right)
    up = np.cross(away, right)
    centre = middle + away * 0.25 * scale
    t, hit = on_plane(centre, away)
    r = np.hypot((hit - centre) @ right, (hit - centre) @ up) / (0.55 * scale)
    g = gauss(r, 2.5 if NEW else 0.55 / 0.245) * ((~ground) | (t < floor))[..., None]
    if NEW:                      # premultiplied "over", as `pompli_light_fragment`
        up_ = np.clip(hit[..., 1:2] / 0.30, 0, 1)
        a = np.clip(g * STRENGTH * min(lum, 1.1), 0, 0.8) * up_ * up_ * (3 - 2 * up_)
        return img * (1 - a) + HALO / 1.15 * a      # written after exposure
    return img + g * warm * 0.22 * lum


def neutral(c):
    """Khronos PBR neutral, then sRGB."""
    x = c.min(-1, keepdims=True)
    c = c - np.where(x < 0.08, x - 6.25 * x * x, 0.04)
    peak = c.max(-1, keepdims=True)
    d = 0.24
    new = 1 - d * d / (peak + d - 0.76)
    mixed = c * new / np.maximum(peak, 1e-6)
    g = 1 - 1 / (0.15 * (peak - new) + 1)
    c = np.where(peak < 0.76, c, mixed * (1 - g) + new * g)
    c = np.clip(c, 0, 1)
    return np.where(c < 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055)


def load():
    data = (ROOT / "game/assets/hero/pompli.npom").read_bytes()
    words = struct.unpack_from("<4s17I", data)
    _, version, skin, skin_i, strands, face_n, face_i, shape, meta, skin_far, dome_far = words[:11]
    assert version == 2
    end = 72 + 4 * meta
    rig = np.frombuffer(data, "<f4", meta, 72)

    def part(dtype, count):
        nonlocal end
        start = (end + 15) // 16 * 16
        end = start + np.dtype(dtype).itemsize * count
        return np.frombuffer(data, dtype, count, start)

    skin_t = [("position", "<f4", 3), ("normal", "i1", 4), ("color", "u1", 4), ("info", "u1", 4)]
    strand_t = [("root", "<i2", 3), ("part", "<u2"), ("mid", "<i2", 3), ("tip", "<i2", 3), ("normal", "i1", 2),
                ("phase", "u1"), ("radius", "u1"), ("color", "u1", 4), ("info", "u1", 4)]
    face_t = [("position", "<f4", 3), ("normal", "i1", 4), ("info", "u1", 4), ("morph", "<u4")]
    out = (rig, part(skin_t, skin), part("<u2", skin_i), part(strand_t, strands), part(face_t, face_n),
           part("<u2", face_i), part("<f4", 13 * shape * 3).reshape(13, shape, 3))
    return out + (part("<u2", skin_far), part("<u2", dome_far), words[11:])


def targets(v):
    """Attributes of the vertex each one folds onto."""
    t = v["info"][:, 2].astype(int) | v["info"][:, 3].astype(int) << 8
    return {"a_to": v["position"][t], "a_to_normal": v["normal"][t, :3] / 127.0}, t


def skin_vao(ctx, prog, skin, index):
    to, t = targets(skin)
    return vao(ctx, prog, {"a_position": skin["position"], "a_normal": skin["normal"][:, :3] / 127.0,
                           "a_color": skin["color"], "a_info": skin["info"], "a_to_color": skin["color"][t],
                           "a_to_info": skin["info"][t], **to}, index)


def face_index(face_i, dome_far, counts, mask, far):
    """What the engine sends of the face (Pompli.swift)."""
    out, first = [face_i[:0]], 0
    for group, length in enumerate(counts):
        if mask >> group & 1:
            out.append(dome_far if group == 1 and far else face_i[first:first + length])
        first += length
    return np.concatenate(out)


def vao(ctx, prog, arrays, index=None, instanced=False):
    content = []
    for name, a in arrays.items():
        a = np.ascontiguousarray(a, "f4")
        a = a.reshape(len(a), -1)
        if name in prog:
            content.append((ctx.buffer(a.tobytes()), f"{a.shape[1]}f" + ("/i" if instanced else ""), name))
    ib = None if index is None else ctx.buffer(index.astype("u4").tobytes())
    return ctx.vertex_array(prog, content, index_buffer=ib, index_element_size=4)


def put(prog, name, value):
    if name in prog:
        prog[name].write(np.ascontiguousarray(value, "f4").tobytes())


def set_pose(prog, q, rig, vp, eye):
    names = ["root", "turn", "shape", "body", "feet", "arms", "face", "look", "props", "mouth", "light", "halo", "extra", "lod"]
    sizes = [1, 1, 1, 1, 2, 6, 1, 1, 1, 1, 1, 1, 1, 1]
    at = 0
    for n, s in zip(names, sizes):
        put(prog, f"p[0].{n}", q[at:at + s])
        at += s
    at = 0
    for n, s in zip(["eyes", "mouth", "drop", "bulge", "arms"], [8, 1, 1, 1, 8]):
        put(prog, f"g.{n}", rig.reshape(-1, 4)[at:at + s])
        at += s
    put(prog, "u.viewProjection", vp.T)
    put(prog, "u.eye", np.r_[eye, 0])


def camera(dist, az, el, height=0.36, fov=None):
    target = np.array((0.0, height, 0.0))
    a, e = math.radians(az), math.radians(el)
    eye = target + dist * np.array((math.sin(a) * math.cos(e), math.sin(e), math.cos(a) * math.cos(e)))
    f = (target - eye) / np.linalg.norm(target - eye)
    r = np.cross(f, (0, 1, 0)); r /= np.linalg.norm(r)
    up = np.cross(r, f)
    view = np.eye(4); view[:3, :3] = np.stack((r, up, -f)); view[:3, 3] = -view[:3, :3] @ eye
    t = math.tan((fov or math.radians(2 * math.degrees(math.atan(0.55 / dist)))) / 2)
    proj = np.array(((1 / t, 0, 0, 0), (0, 1 / t, 0, 0), (0, 0, -1.002, -0.1), (0, 0, -1, 0)))
    return proj @ view, eye


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    opt = dict(a[2:].split("=") for a in sys.argv[1:] if a.startswith("--"))
    size, dist, az = int(opt.get("size", 700)), float(opt.get("dist", 2.6)), float(opt.get("az", 18))
    light, stats = opt.get("light", "jour"), {}
    poses = Path(args[0]).read_bytes()
    shots = {poses[i:i + 16].rstrip(b"\0").decode(): np.frombuffer(poses, "<f4", 80, i + 16).copy()
             for i in range(0, len(poses), 336)}
    out = Path(args[1]); out.mkdir(parents=True, exist_ok=True)
    rig, skin, skin_i, strands, face, face_i, shapes, skin_far, dome_far, counts = load()
    ctx = moderngl.create_standalone_context(require=330)
    progs = [ctx.program(vertex_shader=s, fragment_shader=PIXEL) for s in (SKIN, STRAND, FACE)]
    target = ctx.texture((size, size), 4, dtype="f4")
    msaa = ctx.framebuffer([ctx.renderbuffer((size, size), 4, samples=4, dtype="f4")], ctx.depth_renderbuffer((size, size), samples=4))
    fbo = ctx.framebuffer([target])
    cloud, fragments = None, {}
    if CLOUD:
        cloud = ctx.program(vertex_shader=STRAND, fragment_shader=wisp_pixel())
        cloud["wisp"].value = True
        progs = progs + [cloud]
    for name in (args[2].split(",") if len(args) > 2 else shots):
        q = shots[name].reshape(20, 4)
        vp, eye = camera(dist, az, float(opt.get("el", 8)), fov=math.radians(float(opt["fov"])) if "fov" in opt else None)
        # core `level`: what the game draws at this distance.
        count = int(opt.get("strands", len(strands) * min(max((3.2 / dist) ** 1.3, 0.12), 1.0)))
        q[1, 3] = count
        q[17, 3] = 1.0
        q[18] = (1.0, 0.0, q[18, 2], len(strands))
        if count < len(strands):
            q[17, 3] = math.sqrt(len(strands) / count)
        msaa.use()
        ctx.enable(moderngl.DEPTH_TEST)
        msaa.clear(0.0, 0.0, 0.0, 0.0)
        for prog in progs:
            set_pose(prog, q, rig, vp, eye)
            for k, v in zip(("sun_share", "sky_share"), LIGHTS[light]):
                if k in prog:
                    prog[k].value = v
        # The pose was taken at the camera of the example: level of this camera, as core `fold`.
        far = min(max((float(np.linalg.norm(eye)) - 2.9) / 1.5, 0.0), 1.0)
        q[19] = (far * far * (3 - 2 * far), 127, 0, 0)
        for prog in progs:
            set_pose(prog, q, rig, vp, eye)
        skin_vao(ctx, progs[0], skin, skin_far if q[19, 0] >= 1 else skin_i).render()
        a, b = int(q[15, 0]), int(q[15, 1])
        kind = face["info"][:, 0]
        mouth = (kind == 2) | (kind == 3)
        sa, sb = np.zeros((len(face), 3)), np.zeros((len(face), 3))
        sa[mouth], sb[mouth] = shapes[a][face["morph"][mouth]], shapes[b][face["morph"][mouth]]
        f = vao(ctx, progs[2], {"a_position": face["position"], "a_normal": face["normal"][:, :3] / 127.0,
                                  "a_shape_a": sa, "a_shape_b": sb, "a_info": face["info"], **targets(face)[0]}, face_i)
        f.render()
        h = vao(ctx, progs[1], {"a_root": strands["root"], "a_mid": strands["mid"], "a_tip": strands["tip"],
                                  "a_normal": strands["normal"], "a_color": strands["color"], "a_info": strands["info"],
                                  "a_bytes": np.stack((strands["part"], strands["phase"], strands["radius"]), 1)},
                instanced=True)
        h.render(moderngl.TRIANGLE_STRIP, vertices=5, instances=count)
        if CLOUD:                    # `drawWisps`: half the prefix, blended, depth not written
            wisps = vao(ctx, cloud, {"a_root": strands["root"], "a_mid": strands["mid"], "a_tip": strands["tip"],
                        "a_normal": strands["normal"], "a_color": strands["color"], "a_info": strands["info"],
                        "a_bytes": np.stack((strands["part"], strands["phase"], strands["radius"]), 1)},
                        instanced=True)
            ctx.enable(moderngl.BLEND)
            ctx.blend_func = moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA
            msaa.depth_mask = False
            query = ctx.query(samples=True)
            with query:
                wisps.render(moderngl.TRIANGLE_STRIP, vertices=5, instances=(count + 1) // 2)
            fragments[name] = query.samples // 4
            msaa.depth_mask = True
            ctx.disable(moderngl.BLEND)
        ctx.copy_framebuffer(fbo, msaa)
        raw = np.frombuffer(target.read(), "f4").reshape(size, size, 4)[::-1]
        cover = raw[..., 3:]
        img = raw[..., :3] + scene(vp, eye, size, q, light, opt.get("fond")) * (1 - cover)
        Image.fromarray((cover[..., 0] * 255).astype(np.uint8)).save(out / f"{name}-a.png")
        stats[name] = float(cover.sum())
        Image.fromarray((neutral(img * 1.15) * 255).astype(np.uint8)).save(out / f"{name}.png")
        print(f"{name} {stats[name]:.0f}px" + (f" +{fragments[name]}frag" if CLOUD else ""), end=" ")


if __name__ == "__main__":
    main()
