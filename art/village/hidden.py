"""Triangles no eye can reach. Each mesh is drawn with one colour per triangle
from many places a camera can be; what never owns a pixel, and shares no corner
with a small visible neighbourhood, is dropped. Nothing about the triangles that
stay changes."""
import math

import moderngl
import numpy as np

SIZE = 768
_state = []
required = False  # set by a build that has OpenGL: losing it must not go unnoticed


def _context():
    if _state == [None]:
        raise RuntimeError("no context")
    if not _state:
        ctx = moderngl.create_standalone_context(require=330)
        prog = ctx.program(
            vertex_shader="#version 330\nuniform mat4 mvp; in vec3 p; flat out int id;"
                          "void main(){ id = gl_VertexID / 3 + 1; gl_Position = mvp * vec4(p, 1.0); }",
            fragment_shader="#version 330\nflat in int id; out vec4 o;"
                            "void main(){ o = vec4(id & 255, (id >> 8) & 255, (id >> 16) & 255, 255) / 255.0; }")
        fbo = ctx.simple_framebuffer((SIZE, SIZE), components=4)
        _state.extend((ctx, prog, fbo))
    return _state


def _look(eye, forward):
    f = forward / np.linalg.norm(forward)
    up = np.array([0.0, 1, 0]) if abs(f[1]) < 0.99 else np.array([1.0, 0, 0])
    r = np.cross(f, up)
    r /= np.linalg.norm(r)
    m = np.identity(4)
    m[0, :3], m[1, :3], m[2, :3] = r, np.cross(r, f), -f
    m[:3, 3] = -m[:3, :3] @ eye
    return m


def outside(p, count=260, lowest=-55.0):
    """Parallel views from the sky and from below: an eye at 1.5 m looks up at
    eaves, garlands and soffits."""
    centre, radius = (p.max(0) + p.min(0)) / 2, np.linalg.norm(p.max(0) - p.min(0)) / 2 + 0.05
    low = math.sin(math.radians(lowest))
    for i in range(count):
        y = low + (1 - low) * (i + 0.5) / count
        a = i * math.pi * (3 - math.sqrt(5))
        d = np.array([math.cos(a) * math.sqrt(1 - y * y), y, math.sin(a) * math.sqrt(1 - y * y)])
        proj = np.diag([1 / radius, 1 / radius, -1 / (2 * radius), 1.0])
        proj[2, 3] = -1.0
        yield proj @ _look(centre + d * 2 * radius, -d)


def inside(points, near=0.02, far=30.0):
    """Six square views from each point."""
    proj = np.array([[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, -(far + near) / (far - near), -2 * far * near / (far - near)],
                     [0, 0, -1, 0]], float)
    for eye in points:
        for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
            yield proj @ _look(np.asarray(eye, float), np.array(d, float))


def seen(p, idx, views):
    ctx, prog, fbo = _context()
    tri = idx.reshape(-1, 3)
    soup = np.ascontiguousarray(p[tri].reshape(-1, 3), np.float32)
    vbo = ctx.buffer(soup.tobytes())
    vao = ctx.vertex_array(prog, [(vbo, "3f", "p")])
    hit = np.zeros(len(tri) + 1, bool)
    fbo.use()
    ctx.enable(moderngl.DEPTH_TEST)
    ctx.disable(moderngl.CULL_FACE | moderngl.BLEND)
    for m in views:
        prog["mvp"].write(m.T.astype("f4").tobytes())
        ctx.clear(0, 0, 0, 0, depth=1.0)
        vao.render()
        px = np.frombuffer(fbo.read(components=4), "<u4")
        # one mark per run of equal pixels: twenty times fewer writes, same set
        hit[px[0] & 0xFFFFFF] = True
        hit[px[1:][px[1:] != px[:-1]] & 0xFFFFFF] = True
    vao.release()
    vbo.release()
    return hit[1:]


def blind():
    """True once this process has failed to make an OpenGL context."""
    return None in _state


def strip(baked, views):
    """The mesh without what none of `views` sees. Kept whole where no OpenGL
    context can be made (a build machine without a screen)."""
    try:
        _context()
    except Exception as error:
        if required:
            raise
        if not _state:
            print("hidden: no OpenGL context, nothing removed (%s)" % error)
            _state.append(None)
        return baked
    p, idx = baked[0], np.asarray(baked[6])
    tri = idx.reshape(-1, 3)
    vis = seen(p, tri, views)
    # a sliver can fall between pixels: keep the small ones that touch a visible triangle
    _, corner = np.unique(np.round(p, 4), axis=0, return_inverse=True)
    corner = corner.reshape(-1)[tri]
    touched = np.zeros(corner.max() + 1, bool)
    touched[corner[vis]] = True
    a, b, c = p[tri[:, 0]], p[tri[:, 1]], p[tri[:, 2]]
    height = np.linalg.norm(np.cross(b - a, c - a), axis=1) / np.maximum(
        np.max([np.linalg.norm(b - a, axis=1), np.linalg.norm(c - b, axis=1), np.linalg.norm(a - c, axis=1)], axis=0), 1e-9)
    keep = vis | ((height < 0.006) & touched[corner].any(axis=1))
    kept = tri[keep]
    used, remap = np.unique(kept, return_inverse=True)
    return tuple(x[used] for x in baked[:6]) + (remap.astype(idx.dtype).reshape((-1,) + idx.shape[1:]),)
