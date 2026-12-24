"""Orthographic bakes on the GPU (llvmpipe on the VPS): leaf clump cards and
hemi-octahedral impostors. Colour and alpha, plus a normal map."""

import moderngl
import numpy as np
from PIL import Image

VERTEX = """#version 330
in vec3 p; in vec3 n; in vec2 uv;
uniform mat4 view;
out vec3 v_n, v_p; out vec2 v_uv;
void main(){ v_p = p; v_n = n; v_uv = uv; gl_Position = view * vec4(p, 1.0); }
"""
FRAGMENT = """#version 330
in vec3 v_n, v_p; in vec2 v_uv;
uniform vec3 crown; uniform float bend, flip;
uniform sampler2D color; uniform mat3 basis; uniform int pass_id; uniform float cutout;
out vec4 o;
void main(){
    vec4 c = texture(color, v_uv);
    vec2 px = v_uv * vec2(textureSize(color, 0));
    float level = max(0.0, 0.5 * log2(max(dot(dFdx(px), dFdx(px)), dot(dFdy(px), dFdy(px)))));
    if (cutout > 0.5 && c.a * (1.0 + 0.3 * level) < 0.45) discard;
    vec3 n = normalize(v_n);
    if (!gl_FrontFacing && cutout * flip > 0.5) n = -n;
    if (cutout > 0.5 && bend > 0.0) n = normalize(mix(n, normalize(v_p - crown + vec3(0.0, 0.3, 0.0)), bend));
    n = basis * n;
    o = pass_id == 0 ? vec4(c.rgb, 1.0) : vec4(n * 0.5 + 0.5, 1.0);
}
"""


class Baker:
    def __init__(self):
        self.ctx = moderngl.create_standalone_context(require=330)
        self.prog = self.ctx.program(vertex_shader=VERTEX, fragment_shader=FRAGMENT)
        self.textures = {}

    def texture(self, image, key):
        if key not in self.textures:
            t = self.ctx.texture(image.size, 4, image.convert("RGBA").tobytes())
            t.build_mipmaps()
            t.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
            self.textures[key] = t
        return self.textures[key]

    def upload(self, parts, images):
        """[(vao, texture, cutout)] for parts whose material name is a key of `images`."""
        out = []
        for part in parts:
            image, cutout = images[part.material[0]]
            data = np.concatenate([part.p, part.n, part.uv], 1).astype("f4")
            vbo = self.ctx.buffer(data.tobytes())
            ibo = self.ctx.buffer(part.idx.astype("u4").tobytes())
            vao = self.ctx.vertex_array(self.prog, [(vbo, "3f 3f 2f", "p", "n", "uv")], ibo)
            out.append((vao, self.texture(image, part.material[0]), cutout))
        return out

    def render(self, draws, centre, right, up, half_w, half_h, size, object_normals=False, ss=2, bend=0.0, flip=1.0):
        """(albedo RGBA, normal RGB) seen along -(right x up)."""
        back = np.cross(right, up)
        rows = np.stack([right / half_w, up / half_h, -back / 50.0])
        view = np.eye(4)
        view[:3, :3] = rows
        view[:3, 3] = -rows @ centre
        big = (size[0] * ss, size[1] * ss)
        fbo = self.ctx.framebuffer([self.ctx.texture(big, 4)], self.ctx.depth_renderbuffer(big))
        fbo.use()
        self.ctx.enable_only(moderngl.DEPTH_TEST)
        self.prog["view"].write(view.T.astype("f4").tobytes())
        basis = np.eye(3) if object_normals else np.stack([right, up, back])
        self.prog["basis"].write(basis.T.astype("f4").tobytes())
        for name, value in (("crown", tuple(centre)), ("bend", bend), ("flip", flip)):
            if name in self.prog:
                self.prog[name] = value
        images = []
        for pass_id in (0, 1):
            fbo.clear(0, 0, 0, 0)
            self.prog["pass_id"] = pass_id
            for vao, texture, cutout in draws:
                texture.use(0)
                self.prog["cutout"] = 1.0 if cutout else 0.0
                vao.render()
            data = np.frombuffer(fbo.read(components=4), np.uint8).reshape(big[1], big[0], 4)[::-1]
            images.append(data.astype(np.float32))
        fbo.release()
        # Coverage weighted downsample, so transparent texels do not darken the edges.
        blocks = lambda a: a.reshape(size[1], ss, size[0], ss, -1).sum((1, 3))
        alpha = blocks(images[0][..., 3:] / 255)
        colour = blocks(images[0][..., :3] * images[0][..., 3:] / 255) / np.maximum(alpha, 1e-6)
        normal = blocks(images[1][..., :3] * images[1][..., 3:] / 255) / np.maximum(alpha, 1e-6)
        rgba = np.concatenate([colour, alpha / (ss * ss) * 255], 2)
        solid = alpha[..., 0] > 0
        normal[~solid] = (128, 128, 255)
        return dilate(rgba, solid), Image.fromarray(np.clip(normal, 0, 255).astype(np.uint8), "RGB")


def dilate(rgba, solid, steps=12):
    """Colour bleeds under transparent texels: no dark rim in the mipmaps."""
    rgb = rgba[..., :3] * solid[..., None]
    done = solid.astype(np.float32)
    for _ in range(steps):
        total = sum(np.roll(rgb, s, a) for s in (-1, 1) for a in (0, 1))
        weight = sum(np.roll(done, s, a) for s in (-1, 1) for a in (0, 1))
        new = (done == 0) & (weight > 0)
        rgb[new] = total[new] / weight[new, None]
        done[new] = 1
    if done.sum():
        rgb[done == 0] = rgb[done > 0].mean(0)
    out = np.concatenate([rgb, rgba[..., 3:]], 2)
    return Image.fromarray(np.clip(out + 0.5, 0, 255).astype(np.uint8), "RGBA")


def octahedral_direction(u, v):
    """Hemi-octahedron: (u, v) in [-1, 1]^2 -> unit direction with y >= 0."""
    x, z = (u + v) / 2, (u - v) / 2
    d = np.array([x, 1 - abs(x) - abs(z), z])
    return d / np.linalg.norm(d)


def keep_coverage(image):
    """Thin needles average to a low alpha: rescale it so that an alpha test at
    one half keeps the area they really cover."""
    a = np.asarray(image, np.float32).copy()
    alpha = a[..., 3] / 255
    wanted, low, high = alpha.mean(), 1.0, 8.0
    if wanted == 0:
        return image
    for _ in range(14):
        mid = (low + high) / 2
        low, high = (mid, high) if (alpha * mid > 0.5).mean() < wanted else (low, mid)
    a[..., 3] = np.clip(alpha * high, 0, 1) * 255
    return Image.fromarray((a + 0.5).astype(np.uint8), "RGBA")


def impostor(baker, draws, centre, radius, frames=8, cell=128, flip=1.0):
    albedo = Image.new("RGBA", (frames * cell, frames * cell))
    normal = Image.new("RGB", (frames * cell, frames * cell), (128, 128, 255))
    for j in range(frames):
        for i in range(frames):
            d = octahedral_direction(i / (frames - 1) * 2 - 1, j / (frames - 1) * 2 - 1)
            right = np.cross([0.0, 1.0, 0.0], d)
            if np.linalg.norm(right) < 1e-4:
                right = np.array([1.0, 0.0, 0.0])
            right = right / np.linalg.norm(right)
            a, n = baker.render(draws, centre, right, np.cross(d, right), radius, radius, (cell, cell), True, 4, 0.65,
                                flip)
            albedo.paste(keep_coverage(a), (i * cell, j * cell))
            normal.paste(n, (i * cell, j * cell))
    return albedo, normal
