#!/usr/bin/env python3
"""Where the scene's vertices come from, and how much of them never shows.

usage: count_vertices.py <directory>   (after `cargo run --example vertices`)

The directory holds `nature.nnat`, `village.nvil` and `view*.bin`. Triangles
are sorted, in this order: out of view, seen from behind, covering no pixel
centre, hidden by opaque geometry, shown. No wind, no sway, no water.
"""
import ctypes
import json
import os
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np

WIDTH, HEIGHT = 2532, 1170
NATURE = 11  # first scanned species

C = r"""
#include <math.h>
/* t: n triangles of 3 (x, y, z) in pixels. Writes the depth buffer when
   `write`, else says for each triangle: 0 no pixel centre, 1 hidden, 2 shown. */
void raster(const float *t, int n, float *depth, int w, int h, int write, unsigned char *out) {
    for (int i = 0; i < n; i++, t += 9) {
        float x0 = t[0], y0 = t[1], z0 = t[2], x1 = t[3], y1 = t[4], z1 = t[5], x2 = t[6], y2 = t[7], z2 = t[8];
        float d = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0);
        int r = 0;
        if (d != 0) {
            float lx = fminf(x0, fminf(x1, x2)), hx = fmaxf(x0, fmaxf(x1, x2));
            float ly = fminf(y0, fminf(y1, y2)), hy = fmaxf(y0, fmaxf(y1, y2));
            int a = (int)fmaxf(ceilf(lx - 0.5f), 0), b = (int)fminf(floorf(hx - 0.5f), w - 1);
            int e = (int)fmaxf(ceilf(ly - 0.5f), 0), f = (int)fminf(floorf(hy - 0.5f), h - 1);
            for (int y = e; y <= f && (write || r < 2); y++)
                for (int x = a; x <= b; x++) {
                    float px = x + 0.5f, py = y + 0.5f;
                    float u = ((px - x0) * (y2 - y0) - (x2 - x0) * (py - y0)) / d;
                    float v = ((x1 - x0) * (py - y0) - (px - x0) * (y1 - y0)) / d;
                    if (u < 0 || v < 0 || u + v > 1) continue;
                    float z = z0 + u * (z1 - z0) + v * (z2 - z0), *o = depth + y * w + x;
                    if (write) { if (z < *o) *o = z; }
                    else if (z <= *o + 1e-6f) { r = 2; break; }
                    else r = 1;
                }
        }
        if (!write) out[i] = r;
    }
}
"""


def library(directory):
    (directory / "raster.c").write_text(C)
    subprocess.run(["cc", "-O3", "-shared", "-fPIC", "-o", directory / "raster.so", directory / "raster.c", "-lm"],
                   check=True)
    lib = ctypes.CDLL(str(directory / "raster.so"))
    lib.raster.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_int, ctypes.c_int,
                           ctypes.c_int, ctypes.c_void_p]
    return lib


def nature_meshes(path):
    raw = path.read_bytes()
    length = struct.unpack_from("<I", raw, 4)[0]
    head = json.loads(raw[8:8 + length])
    base = (8 + length + 15) // 16 * 16
    out = []
    for m in head["meshes"]:
        index = np.frombuffer(raw, "<u4" if m["wide"] else "<u2", m["count"], base + head["indices"]["offset"] + m["index"])
        n = int(index.max()) + 1
        v = np.frombuffer(raw, np.uint8, n * 28, base + head["vertices"]["offset"] + m["vertex"] * 28).reshape(n, 28)
        p = v[:, :6].copy().view("<u2") / 65535 * np.array(m["size"]) + np.array(m["low"])
        out.append((p.astype(np.float32), index.astype(np.int64).reshape(-1, 3)))
    return head["kits"], out


def village_meshes(path):
    raw = path.read_bytes()
    count = struct.unpack_from("<I", raw, 8)[0]
    table = {raw[at:at + 4]: struct.unpack_from("<3I", raw, at + 4) for at in range(12, 12 + count * 16, 16)}
    out = []
    for i in range(table[b"MESH"][2]):
        r = struct.unpack_from("<6I6f", raw, table[b"MESH"][0] + i * 48)
        first, n, at, indices, size = r[:5]
        v = np.frombuffer(raw, np.uint8, n * 28, table[b"VERT"][0] + first * 28).reshape(n, 28)
        low, high = np.array(r[6:9]), np.array(r[9:12])
        p = v[:, :6].copy().view("<u2") / 65535 * (high - low) + low
        index = np.frombuffer(raw, "<u2" if size == 2 else "<u4", indices, table[b"INDX"][0] + at)
        out.append((p.astype(np.float32), index.astype(np.int64).reshape(-1, 3)))
    return out


def records(path):
    data, at = path.read_bytes(), 0
    while at < len(data):
        tag, a, b, c, n = struct.unpack_from("<5I", data, at)
        yield tag, a, b, c, data[at + 20:at + 20 + n]
        at += 20 + n


def clip(world, matrix):
    return world @ matrix[:3, :] + matrix[3, :]


def outside(c, tri):
    x, y, z, w = c[:, 0], c[:, 1], c[:, 2], c[:, 3]
    out = np.zeros(len(tri), bool)
    for side in (x < -w, x > w, y < -w, y > w, z < 0, z > w):
        out |= side[tri].all(1)
    return out


def cut(mesh, run):
    """The vertices and triangles a draw of a run of indices really uses."""
    p, tri = mesh
    if run is None or (run[0] == 0 and run[1] == 3 * len(tri)):
        return p, tri
    used, local = np.unique(tri[run[0] // 3:(run[0] + run[1]) // 3], return_inverse=True)
    return p[used], local.reshape(-1, 3)


def main():
    directory = Path(sys.argv[1])
    lib = library(directory)
    kits, nature = nature_meshes(directory / "nature.nnat")
    village = village_meshes(directory / "village.nvil")
    total = {}
    for view in sorted(directory.glob("view*.bin")):
        name, matrices, plants, scene, shadow, grass, nodes = "", {}, {}, [], [], [], []
        node_index = None
        run = None   # (first index, indices) of the next village draw
        for tag, a, b, c, data in records(view):
            floats = lambda: np.frombuffer(data, "<f4")
            if tag == 0:
                name = data.decode()
            elif tag in (1, 2, 3):
                matrices[tag] = floats().reshape(4, 4).astype(np.float32)  # column-major: row vectors
            elif tag == 10:
                nodes.append((a, floats().reshape(-1, 3)))
            elif tag == 11:
                node_index = np.frombuffer(data, "<u2").astype(np.int64).reshape(-1, 3)
            elif tag == 12:
                grass.append((a, b, np.frombuffer(data, np.uint8).reshape(-1, 20)[:, :12].copy().view("<f4")))
            elif tag == 40:
                plants[(a, b)] = [floats().reshape(-1, 3), None]
            elif tag == 41:
                plants[(a, b)][1] = np.frombuffer(data, "<u4").astype(np.int64).reshape(-1, 3)
            elif tag == 33:
                run = (a, b)
            elif tag >= 20:
                (scene if tag in (20, 30) else shadow).append((tag, a, b, floats().reshape(-1, 16), run if tag >= 30 else None))

        # [submitted triangles, vertices, out, behind, no pixel, hidden]
        stats = {}

        def row(family):
            return stats.setdefault(family, np.zeros(6))

        def meshes(tag, a, b):
            """(family, mesh, occluder, culled by the hardware state) of a draw."""
            if tag >= 30:
                if b & 3 == 2:
                    return []
                return [("village feuillage" if b & 3 == 1 else "village", village[a], b & 3 == 0 and not b & 4)]
            if a < NATURE:
                return [("plantes", plants[(a, b & 3)], False)]
            kit, level = kits[a - NATURE], b & 3
            if level >= len(kit["lods"]):
                return [("imposteurs", None, False)]
            out = []
            for part, family in (("opaque", "nature pleine"), ("foliage", "nature feuillage")):
                i = kit["lods"][level][part]
                if i >= 0:
                    out.append((family, nature[i], part == "opaque" and not b & 4))
            return out

        def instances(items):
            for p in items:
                yield p[:12].reshape(3, 4)

        # Scene: transform once, occluders first, then ask every triangle.
        batch = []
        for tag, a, b, items, run in scene:
            for family, mesh, occluder in meshes(tag, a, b):
                if mesh is None:
                    row(family)[:2] += (2 * len(items), 4 * len(items))
                    continue
                p, tri = cut(mesh, run)
                for m in instances(items):
                    batch.append((family, clip(p @ m[:, :3].T + m[:, 3], matrices[1]), tri, occluder, len(p)))
        for flags, p in nodes:
            if flags & 1:
                batch.append(("sol", clip(p, matrices[1]), node_index, True, len(p)))
        depth = np.ones((HEIGHT, WIDTH), np.float32)
        kept = []
        for family, c, tri, occluder, count in batch:
            r = row(family)
            r[0] += len(tri)
            r[1] += count
            out = outside(c, tri)
            r[2] += out.sum()
            w = c[:, 3]
            front = (w > 0.05)[tri].all(1)
            ndc = c[:, :3] / np.where(w > 0.05, w, 1)[:, None]
            screen = np.empty_like(ndc)
            screen[:, 0] = (ndc[:, 0] + 1) * WIDTH / 2
            screen[:, 1] = (1 - ndc[:, 1]) * HEIGHT / 2
            screen[:, 2] = ndc[:, 2]
            t = screen[tri]
            # y is down here: a front face (counter-clockwise, y up) is negative.
            area = ((t[:, 1, 0] - t[:, 0, 0]) * (t[:, 2, 1] - t[:, 0, 1])
                    - (t[:, 2, 0] - t[:, 0, 0]) * (t[:, 1, 1] - t[:, 0, 1]))
            back = ~out & front & (area > 0)
            r[3] += back.sum()
            test = np.ascontiguousarray(t[~out & front & ~back], np.float32)
            kept.append((family, test))
            if occluder and len(test):
                lib.raster(test.ctypes.data, len(test), depth.ctypes.data, WIDTH, HEIGHT, 1, None)
        for family, test in kept:
            if len(test):
                answer = np.zeros(len(test), np.uint8)
                lib.raster(test.ctypes.data, len(test), depth.ctypes.data, WIDTH, HEIGHT, 0, answer.ctypes.data)
                row(family)[4:] += ((answer == 0).sum(), (answer == 1).sum())

        # Grass: a blade is out when its foot and a point 1 m above are.
        for segments, _, foot in grass:
            r = row("herbe")
            n, per = len(foot), 2 * segments - 1
            r[:2] += (n * per, n * (2 * segments + 1))
            ends = np.concatenate([foot, foot + np.float32([0, 1, 0])])
            line = np.stack([np.arange(n), np.arange(n) + n, np.arange(n) + n], 1)
            r[2] += outside(clip(ends, matrices[1]), line).sum() * per

        # Shadows: only what falls outside the box of the light.
        for tag, a, b, items, run in shadow:
            matrix = matrices[2 if tag in (21, 31) else 3]
            prefix = "ombre proche " if tag in (21, 31) else "ombre lointaine "
            for family, mesh, _ in meshes(tag, a, b):
                if mesh is None:
                    continue
                p, tri = cut(mesh, run)
                for m in instances(items):
                    r = row(prefix + family)
                    r[:3] += (len(tri), len(p), outside(clip(p @ m[:, :3].T + m[:, 3], matrix), tri).sum())
        for flags, p in nodes:
            for bit, matrix, prefix in ((2, 2, "ombre proche "), (0, 3, "ombre lointaine ")):
                if not bit or flags & bit:
                    r = row(prefix + "sol")
                    r[:3] += (len(node_index), len(p), outside(clip(p, matrices[matrix]), node_index).sum())

        print(f"# {name}")
        for family, r in stats.items():
            total.setdefault(family, np.zeros(6))
            total[family] += r
    views = len(list(directory.glob("view*.bin")))
    print(f"mean of {views} views: ktri, kvert, then % of triangles out/behind/no pixel/hidden/shown")
    for family, r in sorted(total.items(), key=lambda x: -x[1][1]):
        share = 100 * r[2:] / max(r[0], 1)
        shown = "" if family.startswith(("ombre", "herbe", "imp")) else f" shown {100 - share.sum():3.0f}"
        print(f"{family:34s}{r[0] / views / 1e3:7.0f}{r[1] / views / 1e3:7.0f}  out {share[0]:3.0f} "
              f"behind {share[1]:3.0f} nopix {share[2]:3.0f} hidden {share[3]:3.0f}{shown}")
    scene_rows = [r for f, r in total.items() if not f.startswith("ombre")]
    r = sum(scene_rows)
    print("scene: %.0f ktri, %.0f kvert; out %.0f behind %.0f nopix %.0f hidden %.0f" %
          (r[0] / views / 1e3, r[1] / views / 1e3, *(100 * r[2:] / r[0])))


if __name__ == "__main__":
    main()
