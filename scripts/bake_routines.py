#!/usr/bin/env python3
"""Routes of the inhabitants, computed once on the built village and written to core/src/routines.rs.

    python3 scripts/bake_routines.py [art/village/out] [--check] [--map out.png]

Obstacles are the village's own collision shapes and every mesh triangle between 0.10 and 1.25 m
above the ground, plus the water. Each route is found (A*) around them and around the whole route of
every inhabitant already placed, so two of them can never meet: nothing is avoided at run time.
"""
import ast
import heapq
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np
from scipy import ndimage

ROOT = Path(__file__).resolve().parent.parent
CELL = 0.1
X0, X1, Z0, Z1 = -24.0, 18.0, -18.0, 26.0
NX, NZ = round((X1 - X0) / CELL), round((Z1 - Z0) / CELL)
SOFT = ("tuft", "flowers", "fern", "leaves", "pebbles", "shroom", "snail", "duck", "lily", "reeds", "mimo", "backs_")

# Stream of art/village/build.py, evaluated from its own source.
_tree = ast.parse((ROOT / "art/village/build.py").read_text())
_ns = {"np": np, "SPRING": -74.0}
exec(compile(ast.Module([n for n in _tree.body if isinstance(n, ast.FunctionDef)
                         and n.name in ("smooth", "stream_z", "stream_w")], []), "build.py", "exec"), _ns)


def bank(x, side, gap=0.42):
    """A point on the bank: side -1 north (towards -z), +1 south."""
    return (x, float(_ns["stream_z"](x) + side * (_ns["stream_w"](x) + gap)))


# Villagers: radius = half width of the Pompli, arms out (core HALF[0] * scale / 1.5): routes stay the
# sum of two radii apart. Walls keep the narrower WALL: by them he draws in his arms (core `Room`).
# name, radius, stops: (stand, look at, clip, seconds). Pets come first: they do not move.
# Order then matters: the postman crosses the most and is routed before the others.
ROUTINES = [
    ("cat", 0.22, [((-1.2, 20.6), (0.0, 18.0), "idle", 14), (None, None, "sit", 11)]),
    ("dog", 0.32, [((7.4, -8.0), (4.0, -6.0), "idle", 12), (None, None, "sit", 17)]),
    ("duck", 0.18, [(bank(-2.6, 1), (-2.6, 9.4), "idle", 9), (None, None, "peck", 1.6)]),
    ("pli", 0.33, [((1.35, 17.9), (1.9, 17.9), "work", 6), ((1.7, 14.4), (3.6, 14.4), "tend", 4),
                   ((4.8, 3.4), (5.4, 3.4), "work", 6), ((1.9, 5.3), (3.5, 5.2), "tend", 4)]),
    ("brioche", 0.35, [((-1.6, 14.6), (-3.7, 14.0), "work", 12), ((-1.7, 11.9), (-2.6, 11.7), "tend", 8)]),
    ("mousse", 0.35, [((7.6, 15.6), (7.6, 17.0), "work", 9), ((9.8, 15.6), (9.8, 17.0), "tend", 8),
                      ((6.6, 15.6), (6.9, 17.4), "work", 6)]),
    ("farine", 0.36, [((-11.5, 13.9), (-13.2, 12.7), "work", 9), ((-10.2, 12.2), (-10.9, 12.2), "tend", 8),
                      ((-8.0, 14.6), (-8.0, 16.0), "work", 6)]),
    ("sillage", 0.34, [(bank(-5.8, -1), (-5.8, 9.5), "work", 15), (None, None, "tend", 4),
                       (bank(-8.4, -1), (-8.4, 9.5), "work", 12), (None, None, "tend", 4)]),
    ("clapotis", 0.33, [(bank(-8.2, 1), (-8.2, 9.3), "work", 12), (bank(-10.6, 1), (-10.6, 9.3), "tend", 8)]),
    ("falot", 0.34, [((-10.2, 0.25), (-10.8, 0.25), "work", 6), ((-5.35, -3.7), (-5.9, -3.7), "work", 6),
                     ((-1.3, 3.2), (-1.85, 3.2), "tend", 4), ((-5.35, -3.0), (-5.9, -3.7), "work", 3)]),
    ("brosse", 0.32, [((0.4, 0.4), (-2.6, -2.6), "work", 9), ((2.2, -2.6), (4.0, -2.6), "work", 6),
                      ((0.6, -5.2), (-2.6, -2.6), "tend", 8)]),
    ("tictac", 0.33, [((2.4, -11.6), (2.4, -13.4), "work", 12), ((3.6, -10.6), (4.2, -10.8), "tend", 8),
                      ((0.2, -11.2), (-2.4, -13.4), "work", 6)]),
]

WALL = {"pli": 0.22, "brioche": 0.26, "mousse": 0.28, "farine": 0.28, "sillage": 0.24, "clapotis": 0.26,
        "falot": 0.24, "brosse": 0.24, "tictac": 0.24}


def read_glb(path):
    raw = path.read_bytes()
    size = struct.unpack_from("<I", raw, 12)[0]
    doc, blob = json.loads(raw[20:20 + size]), raw[28 + size:]

    def acc(i):
        a = doc["accessors"][i]
        v = doc["bufferViews"][a["bufferView"]]
        kind = {5126: "<f4", 5123: "<u2", 5125: "<u4", 5121: "u1"}[a["componentType"]]
        width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        at = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        step = v.get("byteStride", 0)
        item = np.dtype(kind).itemsize * width
        if step and step != item:
            rows = np.frombuffer(blob, "u1", step * (a["count"] - 1) + item, at)
            return np.stack([rows[k * step:k * step + item] for k in range(a["count"])]).view(kind)
        return np.frombuffer(blob, kind, a["count"] * width, at).reshape(a["count"], width)

    for mesh in doc["meshes"]:
        for p in mesh["primitives"]:
            yield np.asarray(acc(p["attributes"]["POSITION"]), float), acc(p["indices"]).reshape(-1, 3).astype(int)


def surface_points(v, f):
    """Points at most 7 cm apart over the triangles."""
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    longest = np.max([np.linalg.norm(b - a, axis=1), np.linalg.norm(c - a, axis=1), np.linalg.norm(c - b, axis=1)], axis=0)
    steps = np.clip(np.ceil(longest / 0.07).astype(int), 1, 200)
    out = [v]
    for n in np.unique(steps):
        s = steps == n
        i, j = np.triu_indices(n + 1)
        u, w = i / n, (j - i) / n
        out.append((a[s, None] * (1 - u - w)[:, None] + b[s, None] * u[:, None] + c[s, None] * w[:, None]).reshape(-1, 3))
    return np.concatenate(out)


class Village:
    def __init__(self, folder):
        d = json.loads((folder / "placement.json").read_text())
        col = d["collision"]
        self.h = np.array(col["ground_height"]["rows_z_then_x"])
        self.origin, self.step = col["ground_height"]["origin"], col["ground_height"]["cell"]
        self.terrace, self.bridge = col["terrace"], col["bridge"]
        zz, xx = np.mgrid[0:NZ, 0:NX]
        self.x, self.z = X0 + (xx + 0.5) * CELL, Z0 + (zz + 0.5) * CELL
        solid = np.zeros((NZ, NX), bool)
        for x, z, r in col["circles_xz_r"]:
            solid |= np.hypot(self.x - x, self.z - z) <= r
        for x, z, hx, hz, yaw in col["boxes_x_z_hx_hz_yaw"]:
            s, c = math.sin(yaw), math.cos(yaw)
            dx, dz = self.x - x, self.z - z
            solid |= (np.abs(c * dx - s * dz) <= hx) & (np.abs(s * dx + c * dz) <= hz)
        cache = {}

        def stamp(points, paving=False):
            x, y, z = points.T
            up = y - self.ground(x, z)
            k = (up > 0.10) & (up < 1.25) & (x > X0) & (x < X1) & (z > Z0) & (z < Z1)
            if paving:          # the lips at both ends of the deck are walked over
                (z0, z1), half = self.bridge["z"], self.bridge["half_width"]
                k &= ~((np.abs(x) < half - 0.2) & (z > z0 - 0.6) & (z < z1 + 0.4))
            solid[((z[k] - Z0) / CELL).astype(int), ((x[k] - X0) / CELL).astype(int)] = True

        for name, places in d["instances"].items():
            if name.startswith(SOFT):
                continue
            files = [folder / "mesh" / f"{name}_lod0_o.glb"]
            if name.startswith("bush"):
                files.append(folder / "mesh" / f"{name}_lod0_f.glb")
            for path in files:
                if not path.exists():
                    continue
                if path not in cache:
                    cache[path] = [np.unique(np.round(surface_points(v, f) / 0.04).astype(int), axis=0) * 0.04
                                   for v, f in read_glb(path)]
                for x, y, z, yaw, scale in places:
                    s, c = math.sin(yaw), math.cos(yaw)
                    for p in cache[path]:
                        stamp(p * scale @ np.array(((c, 0, -s), (0, 1, 0), (s, 0, c))) + (x, y, z))
        for path in sorted((folder / "mesh").glob("ground_*_lod0_o.glb")):
            for v, f in read_glb(path):
                near = (v[:, 0] > X0) & (v[:, 0] < X1) & (v[:, 2] > Z0) & (v[:, 2] < Z1)
                f = f[near[f].any(1)]
                if len(f):
                    stamp(surface_points(v, f), paving=True)
        # water, except over the bridge
        half, (z0, z1) = self.bridge["half_width"], self.bridge["z"]
        water = np.abs(self.z - _ns["stream_z"](self.x)) < _ns["stream_w"](self.x) + 0.05
        over = (np.abs(self.x) < half - 0.1) & (self.z > z0) & (self.z < z1)
        # steep ground (the terrace wall), except on the stairs
        gz, gx = np.gradient(self.ground(self.x, self.z), CELL)
        sx0, sx1, sz0, sz1 = self.terrace["stairs_x0_x1_z0_z1"]
        stairs = (self.x > sx0) & (self.x < sx1) & (self.z > sz0 - 0.2) & (self.z < sz1 + 0.2)
        solid |= (water & ~over) | ((np.hypot(gx, gz) > 0.55) & ~stairs & ~over)
        self.solid = solid
        self.room = ndimage.distance_transform_edt(~solid) * CELL     # metres to the nearest obstacle

    def ground(self, x, z):
        fx = np.clip((x - self.origin[0]) / self.step, 0, self.h.shape[1] - 1.001)
        fz = np.clip((z - self.origin[1]) / self.step, 0, self.h.shape[0] - 1.001)
        i, j = fx.astype(int), fz.astype(int)
        u, w = fx - i, fz - j
        h = self.h
        y = (h[j, i] * (1 - u) + h[j, i + 1] * u) * (1 - w) + (h[j + 1, i] * (1 - u) + h[j + 1, i + 1] * u) * w
        # terrace, stairs and bridge as the game walks on them (Site::surface)
        x0, x1, z0, z1 = self.terrace["rect_x0_x1_z0_z1"]
        sx0, sx1, sz0, sz1 = self.terrace["stairs_x0_x1_z0_z1"]
        height = self.terrace["height"]
        y = np.where((x >= x0) & (x < x1) & (z >= z0) & (z < z1), np.maximum(y, height), y)
        y = np.where((x >= sx0) & (x < sx1) & (z >= sz0) & (z < sz1), np.maximum(y, height * (sz1 - z) / (sz1 - sz0)), y)
        b0, b1 = self.bridge["z"]
        deck = self.bridge["height"] * np.sin(np.pi * np.clip((z - b0) / (b1 - b0), 0, 1))
        return np.where((np.abs(x) < self.bridge["half_width"]) & (z >= b0) & (z < b1), np.maximum(y, deck), y)


def cell(p):
    return (int((p[1] - Z0) / CELL), int((p[0] - X0) / CELL))


def point(c):
    return (X0 + (c[1] + 0.5) * CELL, Z0 + (c[0] + 0.5) * CELL)


def astar(free, cost, start, goal):
    start, goal = cell(start), cell(goal)
    best, came, queue = {start: 0.0}, {}, [(0.0, start)]
    moves = [(a, b, math.hypot(a, b)) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b]
    while queue:
        _, at = heapq.heappop(queue)
        if at == goal:
            path = [at]
            while at in came:
                at = came[at]
                path.append(at)
            return [point(c) for c in path[::-1]]
        for a, b, d in moves:
            n = (at[0] + a, at[1] + b)
            if not (0 <= n[0] < NZ and 0 <= n[1] < NX) or not free[n]:
                continue
            g = best[at] + d * cost[n]
            if g < best.get(n, 1e18):
                best[n], came[n] = g, at
                heapq.heappush(queue, (g + math.hypot(n[0] - goal[0], n[1] - goal[1]), n))
    return None


def clear(free, a, b):
    n = max(int(math.dist(a, b) / 0.04), 1)
    return all(free[cell((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n))] for k in range(n + 1))


def smooth_path(free, path):
    short, i = [path[0]], 0
    while i < len(path) - 1:
        j = len(path) - 1
        while j > i + 1 and not clear(free, path[i], path[j]):
            j -= 1
        short.append(path[j])
        i = j
    for _ in range(2):                                      # round the corners where it stays free
        out = [short[0]]
        for a, b, c in zip(short, short[1:], short[2:]):
            back = tuple(b[k] + (a[k] - b[k]) * min(0.25, 0.4 / max(math.dist(a, b), 1e-6)) for k in (0, 1))
            ahead = tuple(b[k] + (c[k] - b[k]) * min(0.25, 0.4 / max(math.dist(b, c), 1e-6)) for k in (0, 1))
            out += [back, ahead] if clear(free, back, ahead) else [b]
        short = out + [short[-1]]
    return short


def disc_mask(village, pts, reach):
    mask = np.ones((NZ, NX), bool)
    for p in pts:
        mask[cell(p)] = False
    return ndimage.distance_transform_edt(mask) * CELL < reach


def along(path):
    for a, b in zip(path, path[1:]):
        n = max(int(math.dist(a, b) / 0.05), 1)
        for k in range(n + 1):
            yield (a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n)


def bake(village):
    taken, out, errors = [], [], []                         # taken: (radius, points)
    pending = {name: [s[0] for s in stops if s[0]] for name, _, stops in ROUTINES}
    radii = {name: r for name, r, _ in ROUTINES}
    for name, radius, stops in ROUTINES:
        blocked = np.zeros((NZ, NX), bool)
        for other_radius, pts in taken:
            blocked |= disc_mask(village, pts, radius + other_radius + 0.08)
        for other, pts in pending.items():                  # leave the others their places
            if other != name and not any(o == other for o, *_ in out):
                blocked |= disc_mask(village, pts, radius + radii[other] + 0.08)
        wall = WALL.get(name, radius)
        free = (village.room >= wall) & ~blocked
        cost = 1.0 + 3.0 * np.clip((wall + 0.3 - village.room) / 0.3, 0, 1)
        places = []
        for stand, look, clip, seconds in stops:
            if stand is None:
                places.append((places[-1][0], places[-1][1], clip, seconds))
                continue
            dist = np.where(free, np.hypot(village.x - stand[0], village.z - stand[1]), 1e9)
            k = np.unravel_index(dist.argmin(), dist.shape)
            if dist[k] > 1.2:
                errors.append(f"{name}: no room near {stand}")
            at = point(k)
            places.append((at, math.atan2(look[0] - at[0], look[1] - at[1]), clip, seconds))
        legs, walked = [], [places[0][0]]
        for i, (at, yaw, clip, seconds) in enumerate(places):
            before = places[i - 1][0]
            if math.dist(before, at) < 0.05:
                legs.append([])
                continue
            raw = astar(free, cost, before, at)
            if raw is None:
                errors.append(f"{name}: no way from {np.round(before, 1)} to {np.round(at, 1)}")
                legs.append([])
                continue
            raw[0], raw[-1] = before, at
            path = smooth_path(free, raw)
            walked += list(along(path))
            legs.append(path)
        taken.append((radius, walked))
        out.append((name, radius, [(leg, yaw, clip, seconds) for leg, (at, yaw, clip, seconds) in zip(legs, places)],
                    places))
    return out, errors


def rust(routines):
    lines = ["//! Generated by scripts/bake_routines.py from the built village: do not edit.", "",
             "use crate::character::Anim;", "use crate::residents::{Routine, Stop};", "",
             f"pub const ROUTINES: [Routine; {len(routines)}] = ["]
    for name, radius, stops, places in routines:
        lines.append("    Routine {")
        lines.append(f'        name: "{name}",')
        lines.append(f"        radius: {radius:.2f},")
        lines.append(f"        start: [{places[-1][0][0]:.2f}, {places[-1][0][1]:.2f}],")
        lines.append("        stops: &[")
        for leg, yaw, clip, seconds in stops:
            pts = ", ".join(f"[{x:.2f}, {z:.2f}]" for x, z in leg[1:])
            lines.append(f"            Stop {{ path: &[{pts}], yaw: {yaw:.3f}, clip: Anim::{clip.title()}, "
                         f"seconds: {seconds:.1f} }},")
        lines.append("        ],")
        lines.append("    },")
    lines.append("];")
    return "\n".join(lines) + "\n"


def draw(village, routines, path):
    from PIL import Image, ImageDraw
    img = np.where(village.solid[..., None], (70, 62, 80), (214, 201, 176)).astype(np.uint8)
    img = Image.fromarray(img).resize((NX * 3, NZ * 3), Image.NEAREST)
    d = ImageDraw.Draw(img)
    colours = ["#888888", "#888888", "#888888", "#1f5fd0", "#d0342c", "#2e8b3a", "#8a4b1c", "#007a8a", "#7a2ea0",
               "#e07a00", "#c2185b", "#000000"]
    at = lambda p: ((p[0] - X0) / CELL * 3, (p[1] - Z0) / CELL * 3)
    for (name, radius, stops, places), colour in zip(routines, colours):
        for leg, *_ in stops:
            if leg:
                d.line([at(p) for p in leg], fill=colour, width=4)
        for p, *_ in places:
            x, y = at(p)
            d.ellipse((x - 7, y - 7, x + 7, y + 7), fill=colour)
        d.text(at((places[0][0][0] + 0.3, places[0][0][1] - 0.2)), name, fill=colour, font_size=22, stroke_width=3,
               stroke_fill="white")
    img.save(path)


def main():
    args = sys.argv[1:]
    check = "--check" in args
    chart = args[args.index("--map") + 1] if "--map" in args else None
    rest = [a for i, a in enumerate(args) if not a.startswith("--") and (i == 0 or args[i - 1] != "--map")]
    village = Village(Path(rest[0]) if rest else ROOT / "art/village/out")
    routines, errors = bake(village)
    for e in errors:
        print("FAIL", e)
    if chart:
        draw(village, routines, chart)
    for name, radius, stops, _ in routines:
        length = sum(math.dist(a, b) for leg, *_ in stops for a, b in zip(leg, leg[1:]))
        print(f"{name}: {len(stops)} stops, {length:.1f} m")
    if errors:
        sys.exit(1)
    target = ROOT / "core/src/routines.rs"
    text = rust(routines)
    if check:
        assert target.read_text() == text, "routines.rs does not match this village: run the bake again"
        print("routines up to date")
    else:
        target.write_text(text)
        print("written", target)


if __name__ == "__main__":
    main()
