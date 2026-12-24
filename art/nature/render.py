#!/usr/bin/env python3
"""OpenGL preview of the pack (llvmpipe): looks and triangle counts, never timings.

    xvfb-run -a python3 art/nature/render.py FOLDER [sheet lods forest meadow ground far]
"""

import json
import pathlib
import struct
import sys

import moderngl
import numpy as np
from PIL import Image, ImageDraw

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "out"
SUN = np.array([0.55, 0.62, 0.35])
SUN = SUN / np.linalg.norm(SUN)

VS = """#version 330
in vec3 p; in vec3 n; in vec4 t; in vec2 uv; in vec2 uv2; in vec4 col;
in vec4 inst; in float size;
uniform mat4 vp;
out vec3 w, v_n; out vec4 v_t, v_c; out vec2 v_uv;
void main(){
    float c = cos(inst.w), s = sin(inst.w);
    mat3 r = mat3(c, 0, -s, 0, 1, 0, s, 0, c);
    w = r * (p * size) + inst.xyz; v_n = r * n; v_t = vec4(r * t.xyz, t.w); v_uv = uv; v_c = col;
    gl_Position = vp * vec4(w, 1);
}
"""
LIGHT = """
uniform vec3 sun, eye; uniform sampler2DShadow shadow; uniform mat4 light_vp; uniform float fog;
float lit(vec3 w, vec3 n){
    vec4 q = light_vp * vec4(w + n * 0.03, 1); vec3 s = q.xyz / q.w * 0.5 + 0.5;
    if (s.x < 0.0 || s.x > 1.0 || s.y < 0.0 || s.y > 1.0) return 1.0;
    float a = 0.0;
    for (int i = -1; i <= 1; i++) for (int j = -1; j <= 1; j++)
        a += texture(shadow, vec3(s.xy + vec2(i, j) / 3072.0, s.z - 0.0012));
    return a / 9.0;
}
vec3 shade(vec3 albedo, vec3 n, vec3 w, float ao, float rough, float leaf){
    vec3 v = normalize(eye - w);
    float sh = lit(w, leaf > 0.5 ? sun * 2.0 : n);
    float d = mix(max(dot(n, sun), 0.0), clamp(dot(n, sun) * 0.6 + 0.4, 0.0, 1.0), leaf);
    vec3 sky = mix(vec3(0.16, 0.13, 0.09), vec3(0.42, 0.55, 0.75), n.y * 0.5 + 0.5);
    vec3 c = albedo * (vec3(4.3, 3.8, 3.1) * d * sh * mix(1.0, ao, 0.5) + sky * ao * 1.25);
    c += leaf * albedo * vec3(1.6, 1.8, 0.6) * pow(max(dot(-v, sun), 0.0), 3.0) * sh * ao;
    vec3 h = normalize(v + sun);
    c += vec3(0.12, 0.11, 0.1) * pow(max(dot(n, h), 0.0), mix(80.0, 6.0, rough)) * (1.0 - rough) * sh;
    float f = 1.0 - exp(-length(eye - w) * fog);
    return mix(c, vec3(0.42, 0.53, 0.72), f);
}
vec4 finish(vec3 c){
    c *= 0.66;
    c = clamp((c * (2.51 * c + 0.03)) / (c * (2.43 * c + 0.59) + 0.14), 0.0, 1.0);
    return vec4(pow(c, vec3(1.0 / 2.2)), 1);
}
"""
FS = """#version 330
in vec3 w, v_n; in vec4 v_t, v_c; in vec2 v_uv;
uniform sampler2D albedo_map, normal_map, orm_map; uniform float cutout;
out vec4 o;
""" + LIGHT + """
void main(){
    vec4 a = texture(albedo_map, v_uv);
    if (cutout > 0.5) {
        vec2 px = v_uv * vec2(textureSize(albedo_map, 0));
        float level = max(0.0, 0.5 * log2(max(dot(dFdx(px), dFdx(px)), dot(dFdy(px), dFdy(px)))));
        if (a.a * (1.0 + 0.3 * level) < 0.45) discard;
    }
    vec3 n = normalize(v_n), t = normalize(v_t.xyz - n * dot(n, v_t.xyz));
    vec3 m = texture(normal_map, v_uv).xyz * 2.0 - 1.0;
    n = normalize(t * m.x + cross(n, t) * v_t.w * m.y + n * m.z);
    if (cutout < 0.5 && !gl_FrontFacing) n = -n;
    vec3 orm = texture(orm_map, v_uv).xyz;
    o = finish(shade(pow(a.rgb, vec3(2.2)), n, w, v_c.a * mix(1.0, orm.r, 0.8), orm.g, cutout));
}
"""
DEPTH_FS = """#version 330
in vec2 v_uv; uniform sampler2D albedo_map; uniform float cutout;
void main(){ if (cutout > 0.5 && texture(albedo_map, v_uv).a < 0.4) discard; }
"""
GROUND_VS = """#version 330
in vec3 p; uniform mat4 vp; out vec3 w;
void main(){ w = p; gl_Position = vp * vec4(p, 1); }
"""
GROUND_FS = """#version 330
in vec3 w;
uniform sampler2D a0, n0, r0, a1, n1, r1, a2, n2, r2; uniform float path_on;
out vec4 o;
""" + LIGHT + """
float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + 1.0), f.x), f.y); }
void main(){
    vec2 uv = w.xz / 2.0;
    vec3 c0 = texture(a0, uv).rgb, c1 = texture(a1, uv * 0.93).rgb, c2 = texture(a2, uv).rgb;
    float h0 = texture(r0, uv).b, h1 = texture(r1, uv * 0.93).b, h2 = texture(r2, uv).b;
    float grass = clamp((noise(w.xz * 0.23) * 0.7 + noise(w.xz * 0.9) * 0.3 - 0.45) * 4.0 + (h1 - h0), 0.0, 1.0);
    float track = path_on * (1.0 - smoothstep(0.55, 1.25, abs(w.x - sin(w.z * 0.17) * 1.6) + (noise(w.xz * 2.5) - 0.5) * 0.7 + (h0 - h2) * 0.3));
    vec3 c = mix(mix(c0, c1, grass), c2, track);
    vec3 m = mix(mix(texture(n0, uv).xyz, texture(n1, uv * 0.93).xyz, grass), texture(n2, uv).xyz, track) * 2.0 - 1.0;
    vec3 orm = mix(mix(texture(r0, uv).xyz, texture(r1, uv * 0.93).xyz, grass), texture(r2, uv).xyz, track);
    vec3 n = normalize(vec3(m.x, m.z, -m.y));
    vec3 albedo = pow(c, vec3(2.2)) * (0.75 + 0.5 * noise(w.xz * 0.11));
    o = finish(shade(albedo, n, w, orm.r, orm.g, 0.0));
}
"""
FAR_VS = """#version 330
in vec2 corner; in vec4 inst; in float size;
uniform mat4 vp; uniform vec3 eye, centre; uniform float radius;
out vec3 w; out vec2 v_uv; flat out float yaw;
vec3 turn(vec3 v, float a){ return vec3(cos(a) * v.x + sin(a) * v.z, v.y, -sin(a) * v.x + cos(a) * v.z); }
void main(){
    vec3 c = inst.xyz + turn(centre * size, inst.w);
    vec3 d = turn(normalize(eye - c), -inst.w); d.y = max(d.y, 0.0); d = normalize(d);
    vec2 oct = d.xz / (abs(d.x) + abs(d.y) + abs(d.z));
    vec2 frame = floor((vec2(oct.x + oct.y, oct.x - oct.y) * 0.5 + 0.5) * 7.0 + 0.5);
    vec2 e = frame / 7.0 * 2.0 - 1.0; vec2 xz = vec2(e.x + e.y, e.x - e.y) * 0.5;
    vec3 fd = normalize(vec3(xz.x, 1.0 - abs(xz.x) - abs(xz.y), xz.y));
    vec3 right = cross(vec3(0, 1, 0), fd); right = length(right) < 1e-4 ? vec3(1, 0, 0) : normalize(right);
    vec3 up = cross(fd, right);
    w = c + turn(right * corner.x + up * corner.y, inst.w) * radius * size;
    v_uv = (frame + vec2(corner.x, -corner.y) * 0.5 + 0.5) / 8.0; yaw = inst.w;
    gl_Position = vp * vec4(w, 1);
}
"""
FAR_FS = """#version 330
in vec3 w; in vec2 v_uv; flat in float yaw;
uniform sampler2D albedo_map, normal_map; out vec4 o;
""" + LIGHT + """
void main(){
    vec4 a = textureLod(albedo_map, v_uv, 0.0);
    if (a.a < 0.4) discard;
    vec3 n = normalize(textureLod(normal_map, v_uv, 0.0).xyz * 2.0 - 1.0);
    n = normalize(vec3(cos(yaw) * n.x + sin(yaw) * n.z, n.y + 0.35, -sin(yaw) * n.x + cos(yaw) * n.z));
    o = finish(shade(pow(a.rgb, vec3(2.2)), n, w, 0.75, 0.9, 1.0));
}
"""


def read_glb(path):
    data = path.read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20 + size])
    blob = data[28 + size:]
    out = []
    for a in doc["accessors"]:
        view = doc["bufferViews"][a["bufferView"]]
        kind = {5126: "<f4", 5123: "<u2", 5125: "<u4"}[a["componentType"]]
        width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        out.append(np.frombuffer(blob, kind, a["count"] * width, view["byteOffset"]).reshape(a["count"], width))
    prim = doc["meshes"][0]["primitives"][0]
    at = prim["attributes"]
    arrays = [out[at[k]] for k in ("POSITION", "NORMAL", "TANGENT", "TEXCOORD_0", "TEXCOORD_1")]
    arrays.append(out[at["COLOR_0"]].astype("f4") / 65535)
    return np.concatenate(arrays, 1).astype("f4"), out[prim["indices"]].astype("u4")


def look_at(eye, target, fov, aspect):
    f = target - eye
    f = f / np.linalg.norm(f)
    r = np.cross(f, [0, 1, 0])
    r = r / np.linalg.norm(r)
    view = np.eye(4)
    view[:3, :3] = np.stack([r, np.cross(r, f), -f])
    view[:3, 3] = -view[:3, :3] @ eye
    k, near, far = 1 / np.tan(np.radians(fov) / 2), 0.05, 600.0
    proj = np.array([[k / aspect, 0, 0, 0], [0, k, 0, 0], [0, 0, (far + near) / (near - far), 2 * far * near / (near - far)],
                     [0, 0, -1, 0]])
    return proj @ view


class Preview:
    def __init__(self):
        self.catalog = json.loads((OUT / "catalog.json").read_text())
        self.kit = self.catalog["kit"]
        self.ctx = moderngl.create_standalone_context(require=330)
        make = self.ctx.program
        self.mesh_prog = make(vertex_shader=VS, fragment_shader=FS)
        self.depth_prog = make(vertex_shader=VS, fragment_shader=DEPTH_FS)
        self.ground_prog = make(vertex_shader=GROUND_VS, fragment_shader=GROUND_FS)
        self.far_prog = make(vertex_shader=FAR_VS, fragment_shader=FAR_FS)
        self.cache = {}
        self.shadow = self.ctx.depth_texture((3072, 3072))
        self.shadow.compare_func = "<="
        self.shadow_fbo = self.ctx.framebuffer(depth_attachment=self.shadow)

    def texture(self, file, clamp=False):
        if file not in self.cache:
            image = Image.open(OUT / file).convert("RGBA")
            t = self.ctx.texture(image.size, 4, image.tobytes())
            t.build_mipmaps()
            t.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
            t.anisotropy = 8.0
            t.repeat_x = t.repeat_y = not clamp
            self.cache[file] = t
        return self.cache[file]

    def mesh(self, file):
        if file not in self.cache:
            v, i = read_glb(OUT / file)
            self.cache[file] = (self.ctx.buffer(v.tobytes()), self.ctx.buffer(i.tobytes()), len(i) // 3, v)
        return self.cache[file]

    def draw(self, prog, groups, textured):
        for (file, array, layer_kind, layer), instances in groups.items():
            vbo, ibo, _, _ = self.mesh(file)
            entry = self.catalog["arrays"][array][layer]
            buffer = self.ctx.buffer(np.array(instances, "f4").tobytes())
            content = [(vbo, "3f 3f 4f 2f 2f 4f", "p", "n", "t", "uv", "uv2", "col"), (buffer, "4f 1f/i", "inst", "size")]
            content[1] = (buffer, "4f 1f/i", "inst", "size")
            used = [c for c in ("p", "n", "t", "uv", "uv2", "col") if c in prog]
            fmt = " ".join(f if c in prog else f"{int(f[0]) * 4}x" for c, f in
                           zip(("p", "n", "t", "uv", "uv2", "col"), ("3f", "3f", "4f", "2f", "2f", "4f")))
            vao = self.ctx.vertex_array(prog, [(vbo, fmt, *used), content[1]], ibo)
            self.texture(entry["albedo"]).use(0)
            prog["albedo_map"] = 0
            prog["cutout"] = 1.0 if layer_kind == "f" else 0.0
            if textured:
                self.texture(entry["normal"]).use(1)
                self.texture(entry["orm"]).use(2)
                prog["normal_map"], prog["orm_map"] = 1, 2
            vao.render(instances=len(instances))
            vao.release()
            buffer.release()

    def seen(self, name, x, z, scale, vp):
        """Rough frustum test of the bounding sphere, for the triangle count."""
        e = self.kit[name]
        radius = max(e["height"], e["radius"] * 2) * scale
        q = vp @ np.array([x, e["height"] * scale / 2, z, 1])
        return q[3] > -radius and abs(q[0]) < q[3] + radius * 2.2 and abs(q[1]) < q[3] + radius * 2.2

    def groups(self, instances, eye, forced=None, vp=None):
        """Instanced draws {(mesh, array, kind, layer): [...]} and impostors."""
        draws, far, triangles = {}, {}, 0
        for name, x, z, yaw, scale in instances:
            e = self.kit[name]
            distance = np.linalg.norm(np.array([x, 0, z]) - eye * [1, 0, 1])
            if e["max_distance"] and distance > e["max_distance"] and forced is None:
                continue
            level = forced if forced is not None else sum(distance > d for d in e["lod_distances"])
            record = (x, 0.0, z, yaw, scale)
            visible = vp is None or self.seen(name, x, z, scale, vp)
            if level >= len(e["lods"]):
                if "impostor" in e:
                    far.setdefault(name, []).append(record)
                    triangles += 2 * visible
                    continue
                level = len(e["lods"]) - 1
            for label, part in e["lods"][level].items():
                _, _, count, v = self.mesh(part["file"])
                # One layer per draw here; the engine indexes the array per vertex.
                column = 12 if label == "opaque" else 13
                layers = np.unique(v[:, column]).astype(int)
                if len(layers) > 1:
                    for layer in layers:
                        key = (self.split(part["file"], column, layer), part["array"], label[0], layer)
                        draws.setdefault(key, []).append(record)
                else:
                    draws.setdefault((part["file"], part["array"], label[0], layers[0]), []).append(record)
                triangles += count * visible
        return draws, far, triangles

    def split(self, file, column, layer):
        key = f"{file}#{layer}"
        if key not in self.cache:
            _, ibo, _, v = self.mesh(file)
            i = np.frombuffer(ibo.read(), "u4").reshape(-1, 3)
            i = i[v[i[:, 0], column].astype(int) == layer]
            self.cache[key] = (self.mesh(file)[0], self.ctx.buffer(i.tobytes()), len(i), v)
        return key

    def render(self, instances, eye, target, size=(1688, 780), fov=50, ground=True, forced=None, fog=0.006,
               span=28.0, path=True):
        eye, target = np.array(eye, float), np.array(target, float)
        draws, far, triangles = self.groups(instances, eye, forced,
                                            look_at(eye, target, fov, size[0] / size[1]))
        aim = target * [1, 0, 1]
        f = -SUN
        r = np.cross(f, [0, 1, 0])
        r /= np.linalg.norm(r)
        u = np.cross(r, f)
        rows = np.stack([r / span, u / span, f / 80.0])
        light = np.eye(4)
        light[:3, :3] = rows
        light[:3, 3] = -rows @ aim
        ctx = self.ctx
        self.shadow_fbo.use()
        ctx.enable_only(moderngl.DEPTH_TEST)
        self.shadow_fbo.clear(depth=1.0)
        self.depth_prog["vp"].write(light.T.astype("f4").tobytes())
        self.draw(self.depth_prog, draws, False)
        big = (size[0] * 2, size[1] * 2)
        fbo = ctx.framebuffer([ctx.texture(big, 4)], ctx.depth_renderbuffer(big))
        fbo.use()
        fbo.clear(0.62, 0.70, 0.82, 1.0, depth=1.0)
        ctx.enable_only(moderngl.DEPTH_TEST)
        vp = look_at(eye, target, fov, size[0] / size[1])
        self.shadow.use(9)
        for prog in (self.mesh_prog, self.ground_prog, self.far_prog):
            prog["vp"].write(vp.T.astype("f4").tobytes())
            prog["sun"] = tuple(SUN)
            prog["eye"] = tuple(eye)
            prog["fog"] = fog
            prog["shadow"] = 9
            prog["light_vp"].write(light.T.astype("f4").tobytes())
        if ground:
            layers = {x["name"]: x for x in self.catalog["arrays"]["ground_1024"]}
            for k, name in enumerate(("forest_leaves_02", "leafy_grass", "rocky_trail")):
                for j, (key, letter) in enumerate((("albedo", "a"), ("normal", "n"), ("orm", "r"))):
                    self.texture(layers[name][key]).use(k * 3 + j)
                    self.ground_prog[f"{letter}{k}"] = k * 3 + j
            self.ground_prog["path_on"] = 1.0 if path else 0.0
            q = np.array([[-300, 0, -300], [-300, 0, 300], [300, 0, 300], [-300, 0, -300], [300, 0, 300], [300, 0, -300]], "f4")
            ctx.vertex_array(self.ground_prog, [(ctx.buffer(q.tobytes()), "3f", "p")]).render()
        self.draw(self.mesh_prog, draws, True)
        for name, records in far.items():
            imp = self.kit[name]["impostor"]
            corner = np.array([[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]], "f4")
            vao = ctx.vertex_array(self.far_prog, [(ctx.buffer(corner.tobytes()), "2f", "corner"),
                                                   (ctx.buffer(np.array(records, "f4").tobytes()), "4f 1f/i", "inst", "size")])
            self.texture(imp["albedo"], True).use(0)
            self.texture(imp["normal"], True).use(1)
            self.far_prog["albedo_map"], self.far_prog["normal_map"] = 0, 1
            self.far_prog["centre"] = tuple(imp["centre"])
            self.far_prog["radius"] = imp["radius"]
            vao.render(instances=len(records))
        image = Image.frombytes("RGBA", big, fbo.read(components=4)).transpose(Image.FLIP_TOP_BOTTOM)
        fbo.release()
        return image.convert("RGB").resize(size, Image.LANCZOS), triangles, len(draws) + len(far)


def portrait(preview, name, level, size=360):
    e = preview.kit[name]
    reach = max(e["height"], e["radius"] * 2, 0.05)
    centre = np.array([0, e["height"] * 0.48, 0])
    eye = centre + np.array([0.3, 0.42, 1.0]) / 1.13 * reach * 2.1
    image, triangles, _ = preview.render([(name, 0, 0, 0.4, 1.0)], eye, centre, (size, size), 34, forced=level, fog=0.0,
                                         span=reach * 1.2, path=False)
    ImageDraw.Draw(image).text((6, 6), f"{name} L{level} {triangles} tris", fill=(0, 0, 0))
    return image


def sheets(preview, folder):
    firsts = {}
    for name, e in preview.kit.items():
        firsts.setdefault(e["source"], name)
    names = list(firsts.values())
    for page, start in enumerate(range(0, len(names), 16)):
        sheet = Image.new("RGB", (1440, 1440), (40, 40, 40))
        for k, name in enumerate(names[start:start + 16]):
            sheet.paste(portrait(preview, name, 0), (k % 4 * 360, k // 4 * 360))
        sheet.save(folder / f"planche-{page + 1}.jpg", quality=90)


def lods(preview, folder):
    names = ["tree_small_02_0", "broadleaf_large_0", "fir_sapling_medium_0", "pine_sapling_small_0", "shrub_01_0",
             "rock_moss_set_01_0", "tree_stump_01_0", "grass_medium_01_0"]
    sheet = Image.new("RGB", (1080, 360 * len(names)), (40, 40, 40))
    for row, name in enumerate(names):
        e = preview.kit[name]
        levels = list(range(len(e["lods"]))) + ([len(e["lods"])] if "impostor" in e else [])
        for k, level in enumerate(levels[:3]):
            sheet.paste(portrait(preview, name, level), (k * 360, row * 360))
    sheet.save(folder / "niveaux-de-detail.jpg", quality=90)


def scatter(preview, rng, sources, count, x, z, clear=1.3, scale=None):
    names = [n for n, e in preview.kit.items() if any(n.startswith(s) for s in sources)]
    out = []
    while len(out) < count:
        px, pz = rng.uniform(*x), rng.uniform(*z)
        if abs(px - np.sin(pz * 0.17) * 1.6) < clear:
            continue
        name = names[rng.integers(len(names))]
        low, high = preview.kit[name]["scale_range"]
        out.append((name, px, pz, rng.uniform(0, 6.28), scale or rng.uniform(low, high)))
    return out


def scene(preview, seed=3):
    rng = np.random.default_rng(seed)
    s = lambda *a, **k: scatter(preview, rng, *a, **k)
    near, wide = (-22, 22), (-40, 8)
    out = []
    out += s(["broadleaf"], 16, (-45, 45), (-75, -8), 4.0) + s(["tree_small"], 14, (-30, 30), (-45, -5), 3.0)
    out += s(["fir_", "pine_"], 34, (-45, 45), (-90, -15), 4.0) + s(["broadleaf", "fir_", "tree_"], 260, (-180, 180), (-260, -80), 6)
    out += s(["shrub_01", "shrub_02", "shrub_04"], 90, near, wide, 2.0)
    out += s(["grass_medium_01"], 3200, (-12, 12), (-16, 8), 0.8) + s(["grass_medium_01"], 2200, (-28, 28), (-40, -8), 0.9, scale=1.5)
    out += s(["fern_", "nettle_"], 130, near, wide, 1.5) + s(["dandelion", "celandine", "shrub_sorrel"], 170, (-10, 10), (-14, 7), 0.8)
    out += s(["moss_"], 90, (-10, 10), (-14, 7), 1.0) + s(["fallen_"], 260, (-12, 12), (-18, 8), 0.0)
    out += s(["rock_09", "stone_01"], 420, (-7, 7), (-14, 8), 0.0) + s(["bark_"], 90, (-9, 9), (-14, 8), 0.3)
    out += s(["rock_moss"], 34, near, wide, 1.6) + s(["boulder"], 3, near, (-30, -8), 3.0)
    out += s(["tree_stump"], 4, (-8, 8), (-14, 2), 1.8) + s(["dead_tree"], 4, (-10, 10), (-18, 0), 2.0)
    out += s(["dry_branches", "pine_roots"], 14, near, wide, 1.6)
    return out


VIEWS = {"forest": ((0.2, 1.65, 7.0), (-0.3, 1.25, -6.0)), "meadow": ((3.2, 1.0, 1.0), (-1.0, 0.25, -5.0)),
         "ground": ((0.6, 1.25, 2.2), (-0.1, 0.0, 0.4)), "far": ((2.0, 9.0, 22.0), (-4.0, 2.0, -50.0))}


def main():
    folder = pathlib.Path(sys.argv[1]).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    wanted = sys.argv[2:] or ["sheet", "lods", *VIEWS]
    preview = Preview()
    instances = scene(preview) if set(wanted) & set(VIEWS) else []
    for view in wanted:
        if view == "sheet":
            sheets(preview, folder)
        elif view == "lods":
            lods(preview, folder)
        else:
            image, triangles, draws = preview.render(instances, *VIEWS[view])
            image.save(folder / f"{view}.jpg", quality=92)
            print(view, f"{triangles / 1000:.0f} k triangles in view (colour pass), {draws} draws", flush=True)


if __name__ == "__main__":
    main()
