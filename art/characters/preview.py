#!/usr/bin/env python3
"""Twilight preview of the built GLB files: our own loader, CPU skinning, OpenGL raster (no engine).

    xvfb-run -a python preview.py OUT.png hero.glb:idle:0:0 [more.glb:clip:time:yaw] ...
    xvfb-run -a python preview.py --sheet OUT.png hero.glb::30     (every clip, camera azimuth 30)
"""
import io
import os
import sys

import moderngl
import numpy as np
from PIL import Image, ImageDraw

import gltf
from common import BUILD, qmat

VS = """#version 330
uniform mat4 vp; in vec3 pos; in vec3 nor; in vec3 col; in vec2 uv;
out vec3 P; out vec3 N; out vec3 C; out vec2 U;
void main(){ P=pos; N=nor; C=col; U=uv; gl_Position=vp*vec4(pos,1.0); }"""
FS = """#version 330
uniform vec3 eye; uniform vec3 base; uniform float rough; uniform int mode; uniform sampler2D tex;
uniform int textured; uniform int cut; uniform vec4 blobs[24]; uniform int nblobs; uniform float scale;
in vec3 P; in vec3 N; in vec3 C; in vec2 U; out vec4 o;
vec3 lin(vec3 c){ return pow(c, vec3(2.2)); }
vec3 tone(vec3 c){ c = c*(1.0+c/6.0)/(1.0+c); return pow(clamp(c,0.0,1.0), vec3(1.0/2.2)); }
void main(){
  vec3 key = normalize(vec3(-0.55,0.55,0.62)), back = normalize(vec3(0.75,0.35,-0.55));
  vec3 kc = vec3(1.55,1.08,0.70), bc = vec3(0.45,0.55,1.05), sky = vec3(0.30,0.38,0.62), gnd = vec3(0.20,0.15,0.13);
  if(mode==1){                                         // ground with soft contact shadows
    float s=1.0; for(int i=0;i<nblobs;i++){ vec2 d=(P.xz-blobs[i].xz)/blobs[i].w; s*=1.0-0.62*exp(-dot(d,d)*1.6); }
    float g = fract(sin(dot(floor(P.xz/scale*90.0),vec2(12.9,78.2)))*43758.5);
    vec3 c = vec3(0.075,0.065,0.062)*(0.85+0.3*g)*(sky*1.6+kc*0.55)*s;
    float far = smoothstep(2.0,7.0,length(P.xz)/scale);
    o=vec4(mix(tone(c), vec3(0.40,0.36,0.48), far),1.0); return; }
  vec3 alb = base*C;
  if(textured==1){ vec4 t=texture(tex,U); if(cut==1 && t.a<0.5) discard; alb*=lin(t.rgb); }
  if(mode==2){ o=vec4(tone(alb*1.5),1.0); return; }   // unlit: its own colour, as in the engine
  vec3 n=normalize(N), v=normalize(eye-P); if(dot(n,v)<0.0 && mode!=3) n=-n;
  float wrap = mode==3 ? 0.65 : 0.12;
  float k = clamp((dot(n,key)+wrap)/(1.0+wrap),0.0,1.0);
  vec3 light = kc*k + mix(gnd,sky,0.5+0.5*n.y)*(mode==3?1.25:1.0);
  float edge = pow(1.0-abs(dot(n,v)),2.0);
  light += bc*edge*clamp(dot(n,back)+0.6,0.0,1.0)*(mode==3 ? 0.9*(0.3+U.x) : 0.7);
  if(mode==3) light = light*(0.80+0.20*U.x) + vec3(0.07);
  vec3 h=normalize(key+v);
  float spec = mode==3 ? 0.0 : pow(max(dot(n,h),0.0), mix(160.0,8.0,rough))*(1.0-rough)*1.2;
  o=vec4(tone(alb*light + kc*spec*k),1.0);
}"""


class Model:
    def __init__(self, path):
        doc, acc, image = gltf.read(path)
        self.doc = doc
        nodes = doc["nodes"]
        self.joints = doc["skins"][0]["joints"]
        self.parent = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}
        self.rest_t = np.array([nodes[j].get("translation", (0, 0, 0)) for j in self.joints], float)
        self.ibm = acc(doc["skins"][0]["inverseBindMatrices"]).reshape(-1, 4, 4).transpose(0, 2, 1)
        self.clips = {}
        for a in doc["animations"]:
            ch = {}
            for c in a["channels"]:
                s = a["samplers"][c["sampler"]]
                ch[(c["target"]["node"], c["target"]["path"])] = (acc(s["input"])[:, 0], acc(s["output"]))
            self.clips[a["name"]] = ch
        self.prims = []
        for m in doc["meshes"]:
            for p in m["primitives"]:
                a = p["attributes"]
                v = acc(a["POSITION"]).astype(float)
                mat = doc["materials"][p["material"]]
                tex = mat["pbrMetallicRoughness"].get("baseColorTexture")
                self.prims.append(dict(
                    name=m["name"], v=v, n=acc(a["NORMAL"]).astype(float),
                    j=acc(a["JOINTS_0"]).astype(int), w=acc(a["WEIGHTS_0"]).astype(float),
                    col=acc(a["COLOR_0"])[:, :3] if "COLOR_0" in a else np.ones((len(v), 3)),
                    uv=acc(a["TEXCOORD_0"]) if "TEXCOORD_0" in a else np.zeros((len(v), 2)),
                    f=acc(p["indices"])[:, 0].astype("i4"), mat=mat,
                    image=image(doc["textures"][tex["index"]]["source"]) if tex else None))

    def duration(self, clip):
        return max((float(t[-1]) for t, _ in self.clips[clip].values()), default=0)

    def pose(self, clip, time):
        """Skinning matrices of the bones at `time` seconds (None: rest pose)."""
        ch = self.clips.get(clip, {})

        def value(node, path, default):
            if (node, path) not in ch:
                return default
            t, val = ch[(node, path)]
            d = t[-1] or 1
            x = time % d if time > d else time
            i = int(np.clip(np.searchsorted(t, x, "right") - 1, 0, len(t) - 2))
            a = (x - t[i]) / (t[i + 1] - t[i])
            v0, v1 = val[i], val[i + 1]
            if path == "rotation" and np.dot(v0, v1) < 0:
                v1 = -v1
            r = v0 * (1 - a) + v1 * a
            return r / np.linalg.norm(r) if path == "rotation" else r

        world = {}
        for k, j in enumerate(self.joints):
            m = np.eye(4)
            m[:3, :3] = qmat(np.asarray(value(j, "rotation", (0, 0, 0, 1)), float))
            m[:3, 3] = value(j, "translation", self.rest_t[k])
            p = self.parent.get(j)
            world[j] = world[p] @ m if p in world else m
        return np.stack([world[j] @ self.ibm[k] for k, j in enumerate(self.joints)])

    def skinned(self, clip, time):
        mats = self.pose(clip, time)
        for p in self.prims:
            m = (mats[p["j"]] * p["w"][..., None, None]).sum(1)
            v = np.einsum("nij,nj->ni", m[:, :3, :3], p["v"]) + m[:, :3, 3]
            n = np.einsum("nij,nj->ni", m[:, :3, :3], p["n"])
            yield p, v, n


class Stage:
    def __init__(self):
        self.ctx = moderngl.create_standalone_context(require=330)
        self.prog = self.ctx.program(vertex_shader=VS, fragment_shader=FS)
        self.textures = {}

    def draw(self, v, n, col, uv, f):
        data = np.hstack((v, n, col, uv)).astype("f4")
        vbo, ibo = self.ctx.buffer(data.tobytes()), self.ctx.buffer(f.astype("i4").tobytes())
        vao = self.ctx.vertex_array(self.prog, [(vbo, "3f 3f 3f 2f", "pos", "nor", "col", "uv")], ibo)
        vao.render()
        for o in (vao, vbo, ibo):
            o.release()

    def render(self, actors, size=(720, 720), az=0.0, elev=8.0, fov=26.0, fit=1.12, ss=2):
        """actors: dicts {model, clip, time, pos, yaw(deg)}."""
        built, lo, hi, blobs = [], [], [], []
        for a in actors:
            yaw = np.radians(a.get("yaw", 0))
            r = np.array(((np.cos(yaw), 0, np.sin(yaw)), (0, 1, 0), (-np.sin(yaw), 0, np.cos(yaw))))
            pos = np.array(a.get("pos", (0, 0, 0)), float)
            parts = [(p, v @ r.T + pos, n @ r.T) for p, v, n in a["model"].skinned(a.get("clip"), a.get("time", 0))]
            allv = np.concatenate([v for _, v, _ in parts])
            built += parts
            lo.append(allv.min(0))
            hi.append(allv.max(0))
            c = (allv.min(0) + allv.max(0)) / 2
            ext = np.ptp(allv, axis=0)
            blobs.append((c[0], 0, c[2], max(ext[0], ext[2]) * 0.45))
        lo, hi = np.min(lo, 0), np.max(hi, 0)
        lo[1] = min(lo[1], 0)
        c = (lo + hi) / 2
        W, H = size
        t = np.tan(np.radians(fov) / 2)
        ext = hi - lo
        dist = fit * max(ext[1] / 2 / t, max(ext[0], ext[2] * 0.6) / 2 / (t * W / H)) + ext[2] / 2
        a_, e_ = np.radians(az), np.radians(elev)
        d = np.array((np.sin(a_) * np.cos(e_), np.sin(e_), np.cos(a_) * np.cos(e_)))
        eye = c + d * dist
        fwd = -d
        right = np.cross(fwd, (0, 1, 0))
        right /= np.linalg.norm(right)
        up = np.cross(right, fwd)
        view = np.eye(4)
        view[0, :3], view[1, :3], view[2, :3] = right, up, -fwd
        view[:3, 3] = -view[:3, :3] @ eye
        near, far = dist * 0.05, dist * 40
        proj = np.array(((H / W / t, 0, 0, 0), (0, 1 / t, 0, 0),
                         (0, 0, (far + near) / (near - far), 2 * far * near / (near - far)), (0, 0, -1, 0)))
        fbo = self.ctx.framebuffer([self.ctx.renderbuffer((W * ss, H * ss), 4)],
                                   self.ctx.depth_renderbuffer((W * ss, H * ss)))
        fbo.use()
        self.ctx.enable(moderngl.DEPTH_TEST)
        fbo.clear(0, 0, 0, 0)
        p = self.prog
        p["vp"].write((proj @ view).T.astype("f4").tobytes())
        p["eye"].value = tuple(eye)
        scale = max(ext[1], 0.1)
        p["scale"].value = float(scale)
        blobs = (blobs + [(0, 0, 0, 1)] * 24)[:24]
        p["blobs"].write(np.array(blobs, "f4").tobytes())
        p["nblobs"].value = len(actors)
        p["mode"].value, p["textured"].value = 1, 0
        g = 40 * scale
        quad = np.array(((-g, 0, -g), (-g, 0, g), (g, 0, g), (g, 0, -g)))
        self.draw(quad, np.tile((0, 1, 0), (4, 1)), np.ones((4, 3)), np.zeros((4, 2)),
                  np.array((0, 1, 2, 0, 2, 3)))
        for pr, v, n in built:
            mat = pr["mat"]["pbrMetallicRoughness"]
            p["base"].value = tuple(mat["baseColorFactor"][:3])
            p["rough"].value = mat["roughnessFactor"]
            p["mode"].value = 2 if pr["name"].startswith("glint") else 3 if pr["name"].startswith("fur") else 0
            p["textured"].value = int(pr["image"] is not None)
            p["cut"].value = int(pr["mat"].get("alphaMode") == "MASK")
            if pr["image"] is not None:
                key = hash(pr["image"])
                if key not in self.textures:
                    im = Image.open(io.BytesIO(pr["image"])).convert("RGBA")
                    tex = self.ctx.texture(im.size, 4, im.tobytes())     # glTF uv origin is the first row
                    tex.build_mipmaps()
                    tex.anisotropy = 8.0
                    self.textures[key] = tex
                self.textures[key].use(0)
            self.draw(v, n, pr["col"], pr["uv"], pr["f"])
        out = self.ctx.simple_framebuffer((W * ss, H * ss), 4)
        self.ctx.copy_framebuffer(out, fbo)
        img = Image.frombytes("RGBA", (W * ss, H * ss), out.read(components=4)).transpose(Image.FLIP_TOP_BOTTOM)
        ramp_ = np.linspace(0, 1, H * ss)[:, None]
        stops = np.array(((38, 46, 86), (103, 92, 138), (214, 140, 118), (102, 92, 122)), float)
        xs = (0.0, 0.36, 0.60, 1.0)
        sky = np.stack([np.interp(ramp_, xs, stops[:, i]) for i in range(3)], -1)
        bg = Image.fromarray(np.broadcast_to(sky, (H * ss, W * ss, 3)).astype("uint8"))
        bg.paste(img, (0, 0), img)
        for o in (fbo, out):
            o.release()
        return bg.resize((W, H), Image.LANCZOS)


def label(img, text):
    d = ImageDraw.Draw(img)
    d.text((10, 8), text, fill=(255, 240, 225))
    return img


def grid(images, cols):
    w, h = images[0].size
    out = Image.new("RGB", (w * cols, h * ((len(images) + cols - 1) // cols)))
    for i, im in enumerate(images):
        out.paste(im, (i % cols * w, i // cols * h))
    return out


def sheet(stage, model, az, frames=6, cell=300):
    """One row per clip, `frames` instants across it."""
    cells = []
    for clip in model.clips:
        dur = model.duration(clip)
        for i in range(frames):
            t = dur * i / frames
            im = stage.render([dict(model=model, clip=clip, time=t)], (cell, cell), az=az, fit=1.45)
            cells.append(label(im, f"{clip} {t:.2f}s"))
    return grid(cells, frames)


def load(name):
    return Model(name if os.path.exists(name) else os.path.join(BUILD, name))


if __name__ == "__main__":
    args = sys.argv[1:]
    stage = Stage()
    if args[0] == "--sheet":
        path, _, az = (args[2].split(":") + ["", "30"])[:3]
        sheet(stage, load(path), float(az or 30)).save(args[1])
    else:
        actors, x = [], 0.0
        for spec in args[1:]:
            parts = spec.split(":")
            path, clip, time, yaw = parts + ["idle", "0", "0"][len(parts) - 1:]
            actors.append(dict(model=load(path), clip=clip, time=float(time), yaw=float(yaw)))
        for i, a in enumerate(actors):
            width = np.ptp(np.concatenate([p["v"] for p in a["model"].prims]), axis=0)[0]
            a["pos"] = (x + width / 2, 0, 0)
            x += width * 1.15
        stage.render(actors, (1400 if len(actors) > 1 else 900, 900)).save(args[0])
