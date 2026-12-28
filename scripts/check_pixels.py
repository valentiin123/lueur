#!/usr/bin/env python3
"""Two cooks (village .nvil or nature .nnat), compared as pictures, mesh by mesh.

usage: check_pixels.py <before> <after> [--drop-one]

Each mesh of each file is rasterized from 8 sides (depth test, draw order of the
file, nearest tie won by the first and by the last drawn), still and with a
wind-like shift taken from `extra`. Every pixel holds depth and the whole vertex
record interpolated: the two files must give the same bytes. Also checks that the
PART runs hold the same visible triangles, and, for nature, that everything but
the geometry is unchanged. --drop-one removes one triangle from `after`: the
check must then fail (proof that it can see). Needs moderngl (xvfb-run)."""
import json
import struct
import sys

import moderngl
import numpy as np

from check_slim import REC as VILLAGE, read, seen
from pack_assets import unpack
from village_parts import MESH, PART

# Both cooks use the same 28 byte record.
SIZE = 512
VIEWS = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1), (0.4, 0.8, 0.45), (-0.6, 0.5, -0.62)]


def village(path):
    s = read(path)
    meshes, parts = [], {}
    for raw in (s.get(b"PART", b"")[k:k + PART.size] for k in range(0, len(s.get(b"PART", b"")), PART.size)):
        m, first, count, *box = PART.unpack(raw)
        parts.setdefault(m, []).append((first // 3, count // 3, tuple(box)))
    for i in range(len(s[b"MESH"]) // MESH.size):
        first, n, at, count, size, material, *box = MESH.unpack_from(s[b"MESH"], i * MESH.size)
        v = np.frombuffer(s[b"VERT"], VILLAGE, n, first * 28)
        idx = np.frombuffer(s[b"INDX"], "<u2" if size == 2 else "<u4", count, at).reshape(-1, 3)
        meshes.append((v, idx, np.float32(box[3:]) - np.float32(box[:3])))
    return meshes, parts, None


def nature(path):
    data = unpack(open(path, "rb").read())
    length = struct.unpack_from("<I", data, 4)[0]
    head = json.loads(data[8:8 + length])
    blob = data[(8 + length + 15) // 16 * 16:]
    at_v, at_i = head["vertices"]["offset"], head["indices"]["offset"]
    meshes = []
    for m in head["meshes"]:
        idx = np.frombuffer(blob, "<u4" if m["wide"] else "<u2", m["count"], at_i + m["index"]).reshape(-1, 3)
        v = np.frombuffer(blob, VILLAGE, int(idx.max()) + 1, at_v + m["vertex"] * 28)
        meshes.append((v, idx, np.float32(m["size"])))
    rest = {k: v for k, v in head.items() if k not in ("vertices", "indices", "meshes")}
    rest["meshes"] = [{k: v for k, v in m.items() if k not in ("vertex", "index", "count", "wide")} for m in head["meshes"]]
    rest["textures bytes"] = bytes(blob[:at_v])
    return meshes, {}, rest


def check_parts(a, b):
    """Same visible triangles under each part box, and no triangle outside a part."""
    (old, old_parts, _), (new, new_parts, _) = a, b
    total = 0
    for m, runs in old_parts.items():
        want = [(box, seen(old[m][0], old[m][1][f:f + n])) for f, n, box in runs]
        have = [(box, seen(new[m][0], new[m][1][f:f + n])) for f, n, box in new_parts.get(m, [])]
        assert [w for w in want if w[1]] == [h for h in have if h[1]], f"parts of mesh {m}"
        at = 0
        for f, n, _ in new_parts.get(m, []):
            assert f == at, f"gap in the parts of mesh {m}"
            at += n
        assert at == len(new[m][1]), f"triangles of mesh {m} outside its parts"
        total += len(have)
    assert set(new_parts) <= set(old_parts)
    return total


def renderer():
    ctx = moderngl.create_standalone_context(require=330)
    prog = ctx.program(vertex_shader="""#version 330
        in uvec4 pos; in uvec3 more; in uvec4 color; in uvec4 extra;
        uniform mat3 view; uniform vec3 size; uniform float wind;
        out vec4 a; out vec4 b; out vec3 c;
        void main() {
            vec3 p = (vec3(pos.xyz) / 65535.0 - 0.5) * size;
            p += wind * float(extra.y) / 255.0 * sin(p.yzx * 7.0 + 1.0);
            gl_Position = vec4(view * p, 1.0);
            a = vec4(color) / 255.0; b = vec4(extra) / 255.0;
            c = vec3(uintBitsToFloat(0x3f000000u | (more.x >> 9)), float(more.y % 65521u), float(more.z % 65521u));
        }""", fragment_shader="""#version 330
        in vec4 a; in vec4 b; in vec3 c;
        layout(location = 0) out vec4 f0; layout(location = 1) out vec4 f1; layout(location = 2) out vec4 f2;
        void main() { f0 = a; f1 = b; f2 = vec4(c, gl_FragCoord.z); }""")
    targets = [ctx.renderbuffer((SIZE, SIZE), 4, dtype="f4") for _ in range(3)]
    fbo = ctx.framebuffer(targets, ctx.depth_renderbuffer((SIZE, SIZE)))
    fbo.use()
    ctx.enable(moderngl.DEPTH_TEST)

    def draw(mesh):
        v, idx, size = mesh
        size = np.maximum(size, 1e-4)
        vbo, ibo = ctx.buffer(v.tobytes()), ctx.buffer(idx.astype("<u4").tobytes())
        vao = ctx.vertex_array(prog, [(vbo, "4u2 3u4 4u1 4u1", "pos", "more", "color", "extra")], ibo, index_element_size=4)
        radius = float(np.linalg.norm(size)) * 0.5
        prog["size"].value = tuple(map(float, size))
        for k, direction in enumerate(VIEWS):
            z = np.float64(direction) / np.linalg.norm(direction)
            x = np.cross([0.3, 1.0, 0.2] if abs(z[1]) < 0.9 else [0.0, 0.0, 1.0], z)
            x /= np.linalg.norm(x)
            basis = np.stack([x, np.cross(z, x), z])
            # Each view is framed on the mesh seen from there, so thin things get pixels.
            half = np.maximum((np.abs(basis) @ size) * 0.5 * 1.03, radius * 0.02)
            view = basis / np.float64([half[0], half[1], radius * 1.5])[:, None]
            prog["view"].write(view.T.astype("f4").tobytes())
            for wind, func in ((0.0, "<"), (0.0, "<="), (0.03 * radius, "<")):
                prog["wind"].value = wind
                ctx.depth_func = func
                fbo.clear(depth=1.0)
                vao.render()
                yield k, wind, func, b"".join(fbo.read(components=4, attachment=i, dtype="f4") for i in range(3))
        vao.release(), vbo.release(), ibo.release()

    return draw


def main():
    load = nature if sys.argv[1].endswith(".nnat") else village
    a, b = load(sys.argv[1]), load(sys.argv[2])
    assert len(a[0]) == len(b[0]), "mesh count"
    if a[2] is not None:
        assert a[2] == b[2], "something else than geometry changed"
    parts = check_parts(a, b)
    if "--drop-one" in sys.argv:
        m = max(range(len(b[0])), key=lambda i: len(b[0][i][1]) < 200 and len(b[0][i][1]))
        v, idx, size = b[0][m]
        b[0][m] = (v, idx[1:], size)
        print(f"control: one triangle of mesh {m} removed")
    draw = renderer()
    images = covered = 0
    bad = []
    for m, (x, y) in enumerate(zip(a[0], b[0])):
        assert np.array_equal(x[2], y[2]), f"box of mesh {m}"
        # Both renders of one view are compared as they come.
        first = list(draw(x))
        for (k, wind, func, p), (*_, q) in zip(first, draw(y)):
            images += 1
            alpha = np.frombuffer(p, "f4")[-SIZE * SIZE * 4:].reshape(-1, 4)[:, 3]
            covered += int((alpha > 0).sum())
            if p != q:
                bad.append((m, k, wind > 0, func, int((np.frombuffer(p, "u4") != np.frombuffer(q, "u4")).sum())))
        if m % 50 == 0:
            print(f"  mesh {m}/{len(a[0])}", file=sys.stderr, flush=True)
    before, after = (sum(len(m[1]) for m in side[0]) for side in (a, b))
    print(f"{len(a[0])} meshes, {parts} parts, triangles {before} -> {after}, {images} image pairs, {covered} covered pixels")
    print(f"different image pairs: {len(bad)}", bad[:5])
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
