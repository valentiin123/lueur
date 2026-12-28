#!/usr/bin/env python3
"""Cooks the villagers' accessories from the validated boards into
core/src/accessories_data.rs (run again after a change; --check compares).

The geometry and placements are the functions `skin` and `acc_*` of
art/blender/village_pomplis.py, run as they are (numpy only, no Blender): only the primitives
they call are built here, with fewer segments, within the budget of each villager.

The output is Rust source, as `bake_routines.py` writes `routines.rs`: per villager `[first index,
count]`, the vertices (position, normal, square root of the linear colour, own light), the indices.
"""
import ast, math, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
ART = ROOT / "art/blender"
OUT = ROOT / "core/src/accessories_data.rs"
sys.path.insert(0, str(ART))
import pompli_v9_shape as sh  # noqa: E402

# Order of `VILLAGERS` (core villagers.rs), with the triangle and vertex budget of each.
ORDER = [("timbrelin", 850, 398), ("mielle", 442, 200), ("ramille", 250, 114), ("epautin", 854, 396), ("ondelin", 212, 105),
         ("bulline", 986, 490), ("veillou", 360, 182), ("houpin", 524, 456), ("tinteline", 720, 375)]
SKIPPED = {"bulle", "reflet"}   # translucent soap bubbles: the engine pass is opaque
TAU = 2 * math.pi
# Fitting to the game's body, the only changes to the boards.
LIFT = {"bulline": 0.028}       # the peg's waist and spring above the fur, not in it
EYE_GAP = 0.036                 # glasses from the eye (boards: 0.046, a visible gap in profile)


def functions(path, names):
    tree = ast.parse(path.read_text())
    body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    return compile(ast.Module(body, []), str(path), "exec")


def unit(v):
    v = np.asarray(v, float)
    return v / max(float(np.linalg.norm(v)), 1e-12)


def lin(h):
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return np.array([x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c])


def euler(r):
    (a, b, c), (ca, cb, cc) = np.sin(r), np.cos(r)
    x = np.array(((1, 0, 0), (0, ca, -a), (0, a, ca)))
    y = np.array(((cb, 0, b), (0, 1, 0), (-b, 0, cb)))
    z = np.array(((cc, -c, 0), (c, cc, 0), (0, 0, 1)))
    return z @ y @ x


class Scene:
    """The primitives of the boards. `k` scales every segment count."""

    def __init__(self, k):
        self.k, self.parts, self.merging = k, [], None

    def n(self, full, least):
        return max(least, int(round(full * self.k)))

    def add(self, v, nrm, tri, m):
        if m["name"] not in SKIPPED:
            self.parts.append((np.asarray(v, float), np.asarray(nrm, float), np.asarray(tri, int), m))

    def mat(self, name, hexa, rough=0.65, metal=0.0):
        return dict(name=name, rgb=lin(hexa), light=0.55 if name == "toque" else 0.22)

    def grid(self, v, nrm, rows, cols, m, wrap_rows=False):
        tri = []
        for i in range(rows if wrap_rows else rows - 1):
            for j in range(cols):
                a, b = i * cols + j, i * cols + (j + 1) % cols
                c, d = (i + 1) % rows * cols + j, (i + 1) % rows * cols + (j + 1) % cols
                tri += [(a, b, d), (a, d, c)]
        self.add(v, nrm, tri, m)

    def ball(self, c, r, m, rot=(0, 0, 0)):
        r = np.array(r if hasattr(r, "__len__") else (r, r, r), float)
        size = min(1.0, 0.35 + r.max() / 0.09)
        cols, rows = self.n(20 * size, 5), self.n(12 * size, 4)
        lat = np.linspace(-math.pi / 2, math.pi / 2, rows)[1:-1]
        lon = np.arange(cols) * TAU / cols
        q = np.array([(math.cos(b) * math.cos(a), math.cos(b) * math.sin(a), math.sin(b)) for b in lat for a in lon]
                     + [(0, 0, -1), (0, 0, 1)])
        M = euler(rot)
        v = (q * r) @ M.T + c
        nrm = (q / r) @ M.T
        nrm /= np.linalg.norm(nrm, axis=1)[:, None]
        tri, south, north, top = [], len(q) - 2, len(q) - 1, (len(lat) - 1) * cols
        for j in range(cols):
            k = (j + 1) % cols
            tri += [(south, k, j), (north, top + j, top + k)]
            for i in range(len(lat) - 1):
                tri += [(i * cols + j, i * cols + k, (i + 1) * cols + k), (i * cols + j, (i + 1) * cols + k, (i + 1) * cols + j)]
        self.add(v, nrm, tri, m)

    def box(self, c, half, m, rot=(0, 0, 0), bevel=0.008):
        M, v, nrm, tri = euler(rot), [], [], []
        for axis in range(3):
            for s in (-1, 1):
                base = len(v)
                for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                    q = np.zeros(3)
                    q[axis], q[(axis + 1) % 3], q[(axis + 2) % 3] = s, a * s, b
                    v.append(M @ (q * half) + c)
                    n = np.zeros(3)
                    n[axis] = s
                    nrm.append(M @ n)
                tri += [(base, base + 1, base + 2), (base, base + 2, base + 3)]
        self.add(v, nrm, tri, m)

    def cone(self, c, r1, r2, depth, m, rot=(0, 0, 0)):
        cols = self.n(28, 8)
        M, a = euler(rot), np.arange(cols) * TAU / cols
        ring = np.stack((np.cos(a), np.sin(a), np.zeros(cols)), 1)
        v = np.concatenate((ring * r1 - (0, 0, depth / 2), ring * r2 + (0, 0, depth / 2)))
        nrm = np.tile(ring + (0, 0, (r1 - r2) / depth), (2, 1))
        nrm /= np.linalg.norm(nrm, axis=1)[:, None]
        # Open: the bottom is in the head, the top under a dome.
        self.grid(v @ M.T + c, nrm @ M.T, 2, cols, m)

    def sweep(self, C, R, m, sides, closed=False):
        """A tube of radii R along C (parallel transport)."""
        C = np.asarray(C, float)
        n = len(C)
        D = [unit(C[(i + 1) % n if closed else min(i + 1, n - 1)] - C[i - 1 if closed else max(i - 1, 0)]) for i in range(n)]
        a = unit(np.cross((0, 1, 0) if abs(D[0][1]) < 0.9 else (1, 0, 0), D[0]))
        v, nrm = [], []
        for c, d, r in zip(C, D, R):
            a = unit(a - d * np.dot(a, d))
            b = np.cross(d, a)
            for q in np.arange(sides) * TAU / sides:
                o = a * math.cos(q) + b * math.sin(q)
                v.append(c + r * o)
                nrm.append(o)
        self.grid(v, nrm, n, sides, m, closed)

    def thin(self, count, full, least):
        return np.unique(np.linspace(0, count - 1, max(least, self.n(full, least))).round().astype(int))

    def tube(self, points, r, m, closed=False):
        P = np.array(points, float)
        if closed:
            i = np.arange(0, len(P), max(1, len(P) // self.n(28, 10)))
        else:
            i = self.thin(len(P), min(len(P), 24), min(len(P), 3))
        self.sweep(P[i], [r] * len(i), m, self.n(7 if r > 0.004 else 3, 3), closed)

    def torus(self, c, R, r, m, rot=(0, 0, 0)):
        M, a = euler(rot), np.linspace(0, TAU, self.n(28, 10), endpoint=False)
        ring = np.stack((np.cos(a) * R, np.sin(a) * R, 0 * a), 1) @ M.T + c
        self.sweep(ring, [r] * len(ring), m, self.n(7, 3), True)

    def loft(self, points, radii, m, steps=10, sides=40):
        pts, rad = np.array(points, float), np.array(radii, float)
        ext = np.vstack((2 * pts[0] - pts[1], pts, 2 * pts[-1] - pts[-2]))
        steps, C, R = self.n(5, 2), [], []
        for i in range(len(pts) - 1):
            p0, p1, p2, p3 = ext[i:i + 4]
            for t in np.linspace(0, 1, steps, endpoint=False):
                C.append(0.5 * (2 * p1 + (p2 - p0) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                                + (3 * p1 - p0 - 3 * p2 + p3) * t ** 3))
                R.append(rad[i] * (1 - t) + rad[i + 1] * t)
        C.append(pts[-1])
        R.append(rad[-1])
        self.sweep(C, R, m, self.n(12 if max(rad) > 0.03 else 8, 4))

    def merge(self, before, voxel=0.006):
        """The boards remesh the parts into one skin: here its outline as seen from its middle."""
        parts, self.parts = self.parts[before:], self.parts[:before]
        T = np.concatenate([v[t] for v, _, t, _ in parts])
        centre = (T.reshape(-1, 3).max(0) + T.reshape(-1, 3).min(0)) / 2
        e1, e2, s = T[:, 1] - T[:, 0], T[:, 2] - T[:, 0], centre - T[:, 0]
        cols, rows = self.n(20, 10), self.n(12, 7)
        lat = np.linspace(-math.pi / 2, math.pi / 2, rows)
        v = []
        for b in lat:
            for a in np.arange(cols) * TAU / cols:
                d = np.array((math.cos(b) * math.cos(a), math.cos(b) * math.sin(a), math.sin(b)))
                h = np.cross(d, e2)
                det = (e1 * h).sum(1)
                ok = np.abs(det) > 1e-12
                inv = 1 / np.where(ok, det, 1)
                u = (s * h).sum(1) * inv
                q = np.cross(s, e1)
                w = (q * d).sum(1) * inv
                t = (e2 * q).sum(1) * inv
                hit = ok & (u >= -1e-6) & (w >= -1e-6) & (u + w <= 1 + 1e-6) & (t > 0)
                v.append(centre + d * (t[hit].max() if hit.any() else 0.0))
        v = np.array(v)
        g = v.reshape(rows, cols, 3)
        du = np.roll(g, -1, 1) - np.roll(g, 1, 1)
        dv = g[np.minimum(np.arange(rows) + 1, rows - 1)] - g[np.maximum(np.arange(rows) - 1, 0)]
        nrm = np.cross(du, dv).reshape(-1, 3)
        length = np.linalg.norm(nrm, axis=1)[:, None]
        nrm = np.where(length > 1e-9, nrm / np.maximum(length, 1e-9), np.sign(v - centre) * (0, 0, 1))
        self.grid(v, nrm, rows, cols, parts[0][3])


class Sets:
    """Stand-in for `bpy` in `before = set(bpy.context.scene.collection.objects)`: a mark."""


def eyes():
    ns = dict(S=sh.BODY, sh=sh, np=np, unit=unit)
    exec(functions(ART / "pompli_v10.py", {"features"}), ns)
    return ns["features"]()


FEAT = eyes()


def wear(who, k):
    scene = Scene(k)
    src = (ART / "village_pomplis.py").read_text().replace("set(bpy.context.scene.collection.objects)", "len(MARK.parts)")
    tree = ast.parse(src)
    body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and (n.name == "skin" or n.name == "acc_" + who)]
    S = sh.BODY
    ns = dict(math=math, np=np, sh=sh, S=S, TOP=S["top"], unit=unit, P=type("P", (), {"FEAT": FEAT}), MARK=scene)
    for name in ("mat", "ball", "box", "cone", "torus", "tube", "loft", "merge"):
        ns[name] = getattr(scene, name)

    class Mat(dict):
        @property
        def node_tree(self):   # the boards set the toque's and bubbles' shading by node
            socket = type("In", (), {"default_value": 0})()
            node = type("Node", (), {"inputs": type("I", (), {"__getitem__": lambda s, n: socket})()})()
            return type("Tree", (), {"nodes": {"Principled BSDF": node}})()

    ns["mat"] = lambda *a, **kw: Mat(Scene.mat(scene, *a, **kw))
    exec(compile(ast.Module(body, []), "village_pomplis.py", "exec"), ns)
    skin = ns["skin"]
    if who == "timbrelin":      # the loose end of the strap goes into the fur, under the arm
        ns["skin"] = lambda a, z, out: skin(a, z, out - 0.024 * min(1.0, max(0.0, -a - 0.8) / 0.45))
    if who == "houpin":         # the scarf stops short of the arms, its ends in the fur
        ns["skin"] = lambda a, z, out: skin(0.92 * a, z, out - 0.022 * min(1.0, abs(a) / 1.05) ** 6)
    if who == "tinteline":
        ns["P"].FEAT = [(hit - look * (0.046 - EYE_GAP), look, *rest) for hit, look, *rest in FEAT]
    ns["acc_" + who]()
    return [(v + (0, 0, LIFT.get(who, 0.0)), n, t, m) for v, n, t, m in scene.parts]


def pack(parts):
    """Indexed vertices (identical 20 bytes shared) and triangles without the empty ones."""
    kind = np.dtype([("p", "<f4", 3), ("n", "i1", 4), ("c", "u1", 4)])
    seen, verts, indices = {}, [], []
    for v, nrm, tri, m in parts:
        a = np.zeros(len(v), kind)
        a["p"] = np.round(v, 5)
        a["n"][:, :3] = np.clip(np.round(nrm * 127), -127, 127)
        a["c"][:, :3] = np.round(np.sqrt(m["rgb"]) * 255)
        a["c"][:, 3] = round(m["light"] * 255)
        for t in tri:
            keys = [a[i].tobytes() for i in t]
            if len({k[:12] for k in keys}) < 3:
                continue
            for key in keys:
                if key not in seen:
                    seen[key] = len(verts)
                    verts.append(key)
                indices.append(seen[key])
    return verts, indices


def cook():
    ranges, verts, indices = [], [], []
    for who, tris, count in ORDER:
        for k in np.arange(1.0, 0.09, -0.02):
            v, i = pack(wear(who, float(k)))
            if len(i) // 3 <= tris and len(v) <= count:
                break
        else:
            raise SystemExit(f"{who}: {len(i) // 3} triangles, {len(v)} vertices over {tris}, {count}")
        print(f"{who:10} detail {k:.2f}: {len(i) // 3}/{tris} triangles, {len(v)}/{count} vertices")
        ranges += [len(indices), len(i)]
        indices += [x + len(verts) for x in i]
        verts += v
    kind = np.dtype([("p", "<f4", 3), ("n", "i1", 4), ("c", "u1", 4)])
    table = np.frombuffer(b"".join(verts), kind)
    out = ["//! Generated by scripts/cook_accessories.py from the boards: do not edit.", "",
           "use crate::accessories::{Vertex, v};", "", "#[rustfmt::skip]",
           "pub const RANGES: [[u32; 2]; 9] = [" + ", ".join(f"[{a}, {b}]" for a, b in zip(ranges[::2], ranges[1::2])) + "];",
           "", "#[rustfmt::skip]", "pub const VERTICES: &[Vertex] = &["]
    for p, n, c in table:
        out.append("    v([{}], [{}], [{}]),".format(", ".join(f"{float(x):.5f}" for x in p),
                                                  ", ".join(str(int(x)) for x in n[:3]), ", ".join(str(int(x)) for x in c)))
    out += ["];", "", "#[rustfmt::skip]", "pub const INDICES: &[u16] = &["]
    out += ["    " + " ".join(f"{x}," for x in indices[i:i + 18]) for i in range(0, len(indices), 18)]
    return "\n".join(out + ["];", ""])


if __name__ == "__main__":
    data = cook()
    if "--check" in sys.argv:
        sys.exit(0 if OUT.read_text() == data else "accessories_data.rs is not what the boards give")
    OUT.write_text(data)
    print(len(data), "characters")
