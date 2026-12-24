"""Composes the village from the kit and writes meshes, light map and layout.

    python3 art/village/build.py        (needs numpy and Pillow)

Output goes to art/village/out/ (not versioned): glTF modules with their levels
of detail and placement.json. Village space: +Z is south (the way in), the
square is around (0, -2), the terrace is north.
"""

import json
import math
import pathlib
import random
import shutil
import time

import numpy as np
from PIL import Image

import kit
from kit import Piece
from mesh import (COBBLE, FLAG, FLAT, PLANK, RUBBLE, SOIL, STONE, Mesh, Occlusion, bake, linear, rot_x, rot_y,
                  write_glb)

OUT = pathlib.Path(__file__).resolve().parent / "out"
HALF = 24.0
SECTOR = 16.0
TERRACE_H = 1.2
TERRACE = (-10.6, 10.6, -17.0, -9.4)  # x0, x1, z0, z1
STAIRS = (-1.2, 1.2, -9.4, -7.2)
STREAM = (8.2, 10.7)
TREE = (-2.6, -2.6)
BRIDGE_X = 1.25
BRIDGE_Z = (7.0, 11.9)
BRIDGE_H = 0.82

HOUSES = {
    "h_bakery": dict(seed=11, w=3.2, wall="#f6e2bd", roof="#cc6b4c", shutters="#4f8f86", shop="bread",
                     awn=("#e8705f", "#fbf0dc"), vine_side=-1),
    "h_potion": dict(seed=27, w=2.8, wall="#cfe3cf", roof="#6c7fa6", shutters="#c9704c", shop="moon", vine_side=1,
                     door_x=-0.65),
    "h_tea": dict(seed=35, w=3.0, wall="#f4cfc6", roof="#a65d6e", shutters="#5d86a8", shop="cup",
                  awn=("#5fb3a8", "#fbf0dc"), dormer=True),
    "h_flower": dict(seed=48, w=2.6, wall="#f7e8a8", roof="#8a6a9c", shutters="#6f9a58", vine_side=1,
                     doorc="#4f7d8c"),
    "h_tall": dict(seed=52, w=3.4, d=2.8, wall="#c6dcea", roof="#c2754a", shutters="#e0a043", dormer=True,
                   vine_side=-1, doorc="#8f4f5a"),
    "h_cottage": dict(seed=63, w=2.6, floors=1, wall="#f8ead8", roof="#5f9088", shutters="#d9776a",
                      timber=False, vine_side=-1, dormer=False, rise=1.75),
}

# name, x, y, z, yaw
S, E, W, N = 0.0, math.pi / 2, -math.pi / 2, math.pi  # way the front looks
PLACES = [
    ("h_bakery", -3.35, 0, 14.0, E), ("h_potion", 3.35, 0, 14.6, W), ("h_tea", -3.4, 0, 5.4, E),
    ("h_flower", 3.25, 0, 5.6, W), ("h_cottage", -3.6, 0, 18.2, E), ("h_tea", 9.3, 0, -5.4, W),
    ("h_cottage", 9.0, 0, -0.9, W), ("h_bakery", 8.2, 0, 3.6, W - 0.35), ("h_tall", -8.3, 0, 2.6, N),
    ("h_potion", -12.6, 0, 2.5, N), ("h_flower", -8.0, 0, -5.9, S), ("h_cottage", -12.0, 0, -5.6, S + 0.15),
    ("h_potion", -6.7, TERRACE_H, -13.0, S + 0.12), ("h_tall", -1.7, TERRACE_H, -14.6, S),
    ("h_flower", 6.4, TERRACE_H, -12.8, S - 0.14), ("h_cottage", -14.6, 0, -1.9, E),
]


def house_size(name):
    h = HOUSES[name]
    floors = h.get("floors", 2)
    w, d = h.get("w", 3.0), h.get("d", 2.6)
    return w, d, 1.55 + (1.32 if floors > 1 else 0), 0.16 if floors > 1 else 0.0


def paved(x, z):
    """Inside the lanes and squares?"""
    if abs(x) < 1.55 and 2.0 < z < 22.0:
        return True
    if (x / 6.6) ** 2 + ((z + 2.0) / 5.9) ** 2 < 1.0:
        return True
    if -17.5 < x < -4.0 and -3.6 < z < 0.4:
        return True
    if -1.3 < x < 1.3 and -7.6 < z < -2:
        return True
    if 3.0 < x < 7.4 and -6.5 < z < 3.0:
        return True
    return False


def terrace_paved(x, z):
    return TERRACE[0] + 0.3 < x < TERRACE[1] - 0.3 and -12.3 < z < TERRACE[3] - 0.25


def bridge_height(z):
    t = (z - BRIDGE_Z[0]) / (BRIDGE_Z[1] - BRIDGE_Z[0])
    return BRIDGE_H * math.sin(math.pi * min(max(t, 0.0), 1.0)) + 0.03


def noise(x, z):
    return math.sin(x * 1.7 + math.sin(z * 0.9) * 2) * math.sin(z * 2.1 + x * 0.6)


# ---- ground -----------------------------------------------------------------

def cobble(m, x, y, z, rx, rz, turn, colour, h=0.032):
    """One rounded paving stone: a low six sided dome."""
    pts, nrm = [(x, y + h, z)], [(0, 1, 0)]
    for scale, up, lean in ((0.72, 1.0, 0.35), (1.0, 0.1, 1.3)):
        for i in range(5):
            a = turn + i * math.tau / 5
            pts.append((x + math.cos(a) * rx * scale, y + h * up, z + math.sin(a) * rz * scale))
            nrm.append((math.cos(a) * lean, 1, math.sin(a) * lean))
    idx = []
    for i in range(5):
        j = (i + 1) % 5
        idx += [(0, 1 + i, 1 + j), (1 + i, 6 + i, 6 + j), (1 + i, 6 + j, 1 + j)]
    uv = [(p[0] / 1.7, p[2] / 1.7) for p in pts]
    shade = np.outer([1.08] + [1.0] * 5 + [0.55] * 5, colour)
    m.add(pts, nrm, (1, 0, 0), uv, shade, STONE, idx)


def paving(p, rng, inside, box, y_of, lod):
    x0, x1, z0, z1 = box
    step = 0.29
    base_step = 0.45
    # Mortar bed under the stones, also what is seen from afar.
    z = z0
    while z < z1:
        x = x0
        while x < x1:
            c = [(x, z + base_step), (x + base_step, z + base_step), (x + base_step, z), (x, z)]
            if inside(x + base_step / 2, z + base_step / 2):
                v = [(cx, y_of(cx, cz) + 0.012, cz) for cx, cz in c]
                shade = linear("#77674f" if lod == 0 else "#ab977b") * (1 + 0.1 * noise(x, z))
                p.o.quad(*v, SOIL if lod == 0 else COBBLE, shade, normal=(0, 1, 0),
                         uv=(x / 1.7, z / 1.7, (x + base_step) / 1.7, (z + base_step) / 1.7))
            x += base_step
        z += base_step
    if lod:
        return
    # Earth and moss spill over the rim of the paving.
    z = z0
    while z < z1:
        x = x0
        while x < x1:
            px, pz = x + rng.uniform(-0.12, 0.12), z + rng.uniform(-0.12, 0.12)
            around = [inside(px + dx, pz + dz) for dx, dz in ((0.28, 0), (-0.28, 0), (0, 0.28), (0, -0.28))]
            if any(around) and not all(around):
                col = linear(rng.choice(["#a89a72", "#8f9c62", "#b3a07c", "#7f9a55"]))
                r, turn = rng.uniform(0.17, 0.34), rng.uniform(0, 1)
                pts = [(px, y_of(px, pz) + 0.022 + rng.uniform(0, 0.006), pz)]
                for i in range(7):
                    a = turn + i * math.tau / 7
                    q = r * rng.uniform(0.6, 1.25)
                    pts.append((px + math.cos(a) * q, y_of(px, pz) + 0.004, pz + math.sin(a) * q))
                p.o.add(pts, (0, 1, 0), (1, 0, 0), [(v[0] / 2.2, v[2] / 2.2) for v in pts], col, SOIL,
                        [(0, 1 + i, 1 + (i + 1) % 7) for i in range(7)])
            x += 0.33
        z += 0.33
    z, row = z0, 0
    while z < z1:
        x = x0 + (row % 2) * step * 0.5
        while x < x1:
            jx, jz = x + rng.uniform(-0.03, 0.03), z + rng.uniform(-0.03, 0.03)
            edge = not (inside(jx + 0.22, jz) and inside(jx - 0.22, jz) and inside(jx, jz + 0.22)
                        and inside(jx, jz - 0.22))
            ring = math.dist((jx, jz), TREE)
            if inside(jx, jz) and not (edge and rng.random() < 0.3) and not ring < 2.75:
                col = linear(rng.choice(["#cbb797", "#b9a58d", "#d6c2a0", "#a89c97", "#c4a488"]))
                if edge and rng.random() < 0.25:
                    col = col * 0.45 + linear("#8fae55") * 0.55
                worn = max(0.0, 1.0 - abs(jx + 0.25 * math.sin(jz * 0.7)) / 0.6)
                col = col * (1.0 + 0.13 * noise(jx * 0.45, jz * 0.45) + 0.16 * worn)
                big = 1.0 + 0.22 * noise(jx * 1.9, jz * 1.3)
                cobble(p.o, jx, y_of(jx, jz) + 0.008, jz, rng.uniform(0.125, 0.165) * big,
                       rng.uniform(0.11, 0.14) * big, rng.uniform(0, 1.0), col * rng.uniform(0.9, 1.08),
                       rng.uniform(0.024, 0.04) * (1.0 - 0.45 * worn))
            x += step * 1.08
        z += step * 0.92
        row += 1
    # Rings of set stones around the square's tree.
    if y_of(*TREE) == 0.0 and inside(*TREE):
        for k, r in enumerate((0.95, 1.28, 1.62, 1.95, 2.3, 2.62)):
            n = int(math.tau * r / (0.34 if k != 5 else 0.24))
            for i in range(n):
                a = i * math.tau / n + k * 0.2
                x, z = TREE[0] + math.cos(a) * r, TREE[1] + math.sin(a) * r
                if not inside(x, z):
                    continue
                col = linear("#b59a8c" if k in (2, 5) else rng.choice(["#dfd0b6", "#d2c2aa", "#e8dac0"]))
                p.o.box((math.tau * r / n - 0.03, 0.05, 0.29 if k != 5 else 0.2), (x, 0.012, z), STONE,
                        col * rng.uniform(0.9, 1.08), 0.016, rot=-a + math.pi / 2, skip=("-y",))


def ground(lod):
    rng = random.Random(5)
    p = Piece()
    flat = lambda x, z: 0.0
    lane = lambda x, z: paved(x, z) and not (STREAM[0] - 0.2 < z < STREAM[1] + 0.2)
    paving(p, rng, lane, (-18, 8, -8.2, 22), flat, lod)
    # Kerb stones along the way in.
    for s in (-1, 1):
        z = 2.4
        while z < 21.6:
            w = rng.uniform(0.3, 0.55) if lod == 0 else 2.2
            if not (STREAM[0] - 0.5 < z + w / 2 < STREAM[1] + 0.5) and (lod or rng.random() < 0.86):
                p.o.box((0.15, 0.1, w - 0.03), (s * 1.62 + rng.uniform(-0.03, 0.03), 0.02, z + w / 2), STONE,
                        linear(rng.choice(["#d5c8b0", "#bdb09f", "#c9bca2"])), 0.03 if lod == 0 else 0,
                        rot=rng.uniform(-0.07, 0.07))
            z += w
    paving(p, rng, terrace_paved, (TERRACE[0], TERRACE[1], -12.6, TERRACE[3]), lambda x, z: TERRACE_H, lod)

    # Terrace: retaining wall of real stones, coping, grass-earth top.
    x0, x1, z0, z1 = TERRACE
    seg = 1.0
    top = TERRACE_H - 0.005
    for xa in np.arange(x0, x1 - 0.01, 1.06):
        xb = min(x1, xa + 1.06)
        for za, zb in ((z0, -12.3), (-12.3, z1)):
            if za == z0 or not (terrace_paved((xa + xb) / 2, -11)):
                p.o.quad((xa, top, zb), (xb, top, zb), (xb, top, za), (xa, top, za), SOIL,
                         linear("#a5b878"), normal=(0, 1, 0))
    walls = [((x0, 0, z1), (STAIRS[0], 0, z1)), ((STAIRS[1], 0, z1), (x1, 0, z1)), ((x1, 0, z1), (x1, 0, z0)),
             ((x0, 0, z0), (x0, 0, z1))]
    for a, b in walls:
        kit.stone_course(p, rng, a, b, TERRACE_H - 0.08, 4, 0.2, lod,
                         ["#cfc2ab", "#bcae9d", "#dbcfb8", "#aca39b", "#c8b09a"])
        a, b = np.array(a, float), np.array(b, float)
        d = b - a
        length = np.linalg.norm(d)
        u = d / length
        yaw = math.atan2(-u[2], u[0])
        n = max(1, int(length / (0.6 if lod == 0 else 4)))
        for i in range(n):
            c = a + u * (i + 0.5) * length / n + [0, TERRACE_H - 0.02, 0]
            p.o.box((length / n - 0.015, 0.11, 0.34), c, STONE, linear("#e6dac4") * rng.uniform(0.9, 1.05),
                    0.03 if lod == 0 else 0, rot=yaw)
    # Stairs, one stone per tread, with cheek walls and a wooden rail.
    steps = 9
    run = (STAIRS[3] - STAIRS[2]) / steps
    for i in range(steps):
        h = TERRACE_H * (i + 1) / steps
        z = STAIRS[3] - (i + 0.5) * run
        for k in range(3 if lod == 0 else 1):
            w = (STAIRS[1] - STAIRS[0]) / (3 if lod == 0 else 1)
            p.o.box((w - 0.012, 0.09, run + 0.05), (STAIRS[0] + w * (k + 0.5), h - 0.045, z + 0.01), STONE,
                    linear(rng.choice(["#e0d3bc", "#cbbda9", "#d6c6b0"])), 0.025 if lod == 0 else 0)
        p.o.box((STAIRS[1] - STAIRS[0], h - 0.08, run), (0, (h - 0.08) / 2, z - 0.03), RUBBLE, linear("#cdbfa8"),
                skip=("-y", "+y"))
    for s in (-1, 1):
        x = s * (STAIRS[1] + 0.14)
        for i in range(5 if lod == 0 else 2):
            t = (i + 0.5) / (5 if lod == 0 else 2)
            h = TERRACE_H * t + 0.22
            z = STAIRS[3] - (STAIRS[3] - STAIRS[2]) * t
            p.o.box((0.26, h, (STAIRS[3] - STAIRS[2]) / (5 if lod == 0 else 2) - 0.02), (x, h / 2, z), STONE,
                    linear("#c9bba5") * rng.uniform(0.9, 1.1), 0.035 if lod == 0 else 0)
        if lod == 0:
            a, b = (x, 0.62, STAIRS[3] - 0.2), (x, TERRACE_H + 0.62, STAIRS[2] + 0.2)
            p.o.tube([a, b], 0.03, PLANK, linear(kit.WOOD), 6)
            for t in (0.0, 0.5, 1.0):
                c = np.array(a) * (1 - t) + np.array(b) * t
                p.o.tube([c - [0, 0.4, 0], c], 0.028, PLANK, linear(kit.BEAM), 6)
    # Terrace balustrade: posts and two rails.
    for a, b in (((x0 + 0.2, z1 - 0.12), (STAIRS[0] - 0.4, z1 - 0.12)), ((STAIRS[1] + 0.4, z1 - 0.12),
                                                                         (x1 - 0.2, z1 - 0.12))):
        n = int((b[0] - a[0]) / (0.42 if lod == 0 else 1.6))
        for i in range(n + 1):
            x = a[0] + (b[0] - a[0]) * i / n
            if lod == 0:
                p.o.lathe([(0.035, 0), (0.05, 0.08), (0.025, 0.16), (0.045, 0.26), (0.025, 0.34), (0.035, 0.4)],
                          (x, TERRACE_H + 0.03, a[1]), STONE, linear("#eadfca"), 6)
            else:
                p.o.box((0.08, 0.4, 0.08), (x, TERRACE_H + 0.23, a[1]), STONE, linear("#eadfca"))
        p.o.box((b[0] - a[0] + 0.1, 0.07, 0.14), ((a[0] + b[0]) / 2, TERRACE_H + 0.46, a[1]), STONE,
                linear("#e0d2bb"), 0.02 if lod == 0 else 0)

    # Stream banks: stones along both edges, interrupted by the bridge.
    for z, flip in ((STREAM[0], False), (STREAM[1], True)):
        for xa, xb in ((-19.0, -BRIDGE_X - 0.1), (BRIDGE_X + 0.1, 17.0)):
            x = xa
            while x < xb - 0.1:
                w = min(rng.uniform(0.3, 0.55) if lod == 0 else 2.0, xb - x)
                h = rng.uniform(0.15, 0.22)
                p.o.box((w - 0.02, h, 0.3), (x + w / 2, h / 2 - 0.02, z + rng.uniform(-0.04, 0.04)), STONE,
                        linear(rng.choice(["#c4b9a6", "#ada49c", "#d2c6b0", "#9fa885"])),
                        0.05 if lod == 0 else 0, rot=rng.uniform(-0.08, 0.08))
                x += w
    # Arched bridge.
    n = 14 if lod == 0 else 7
    zs = np.linspace(*BRIDGE_Z, n + 1)
    for za, zb in zip(zs, zs[1:]):
        ya, yb = bridge_height(za), bridge_height(zb)
        p.o.quad((-BRIDGE_X, yb, zb), (BRIDGE_X, yb, zb), (BRIDGE_X, ya, za), (-BRIDGE_X, ya, za), COBBLE,
                 linear("#dccdb4"))
        for s in (-1, 1):
            x = s * (BRIDGE_X + 0.1)
            ang = math.atan2(yb - ya, zb - za)
            length = math.hypot(yb - ya, zb - za)
            mid = (x, (ya + yb) / 2, (za + zb) / 2)
            # Arch ring under the deck, side wall, then the parapet.
            p.o.box((0.26, 0.15, length - 0.012), (mid[0], mid[1] - 0.08, mid[2]), STONE,
                    linear(rng.choice(["#d5c7ae", "#c0b29e"])), 0.03 if lod == 0 else 0, rot=rot_x(-ang))
            p.o.box((0.18, 0.24, length - 0.015), (mid[0], mid[1] + 0.14, mid[2]), STONE,
                    linear(rng.choice(["#cfc0a8", "#b8ab9a", "#dccfb6"])), 0.03 if lod == 0 else 0, rot=rot_x(-ang))
            p.o.box((0.27, 0.06, length + 0.01), (mid[0], mid[1] + 0.29, mid[2]), STONE, linear("#e8dcc4"),
                    0.018 if lod == 0 else 0, rot=rot_x(-ang))
    for s in (-1, 1):
        for z in BRIDGE_Z:
            x = s * (BRIDGE_X + 0.1)
            p.o.box((0.34, 0.66, 0.34), (x, 0.3, z), STONE, linear("#d9ccb4"), 0.04 if lod == 0 else 0)
            p.o.lathe([(0.2, 0), (0.12, 0.08), (0.05, 0.1), (0.1, 0.19), (0.07, 0.26), (0.0, 0.3)], (x, 0.62, z),
                      STONE, linear("#e8dcc4"), 8)
    # Stepping stones in the grass, towards the gardens.
    for path in ([(-4, 19.5), (-8, 17), (-11, 13)], [(3.5, 11.8), (6.5, 13.5), (8.5, 17)],
                 [(7.2, 6.4), (11, 7.4), (14, 6)], [(-6, 1.2), (-6.5, 6.8)]):
        for a, b in zip(path, path[1:]):
            for i in range(int(math.dist(a, b) / 0.45)):
                t = i * 0.45 / math.dist(a, b)
                x, z = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                if not (STREAM[0] - 0.3 < z < STREAM[1] + 0.3):
                    cobble(p.o, x + rng.uniform(-0.1, 0.1), 0.0, z + rng.uniform(-0.1, 0.1), rng.uniform(0.17, 0.24),
                           rng.uniform(0.15, 0.2), rng.uniform(0, 1), linear("#cfc3ae") * rng.uniform(0.85, 1.05), 0.05)
    return p


# ---- props ------------------------------------------------------------------

def modules():
    """name -> (builder(lod) -> Piece, has a far level, casts shadows, sight)"""
    def single(f):
        def build(lod):
            p = Piece()
            f(p, lod)
            return p
        return build

    def pots(seed):
        def f(p, lod):
            rng = random.Random(seed)
            for k in range(3):
                kit.pot(p, rng, (rng.uniform(-0.28, 0.28), 0, rng.uniform(-0.1, 0.1) + k * 0.06),
                        rng.uniform(0.75, 1.35), lod)
        return single(f)

    def tuft(seed):
        def f(p, lod):
            rng = random.Random(seed)
            for k in range(5):
                a = rng.uniform(0, math.tau)
                kit.card(p.f, (math.cos(a) * 0.1, -0.02, math.sin(a) * 0.1), rng.uniform(0.22, 0.34),
                         rng.uniform(0.14, 0.26), rng.uniform(0, math.tau), rng.uniform(-0.35, 0.35), kit.BLADES,
                         kit.tint("#b6cc9c", rng, 0.15), 0.6)
            for _ in range(2 if seed % 2 else 0):
                kit.flower_clump(p, rng, (rng.uniform(-0.15, 0.15), 0.06, rng.uniform(-0.15, 0.15)), 0.15, lod=1)
        return single(f)

    def shroom(p, lod):
        rng = random.Random(9)
        for x, z, s in ((0, 0, 1.3), (0.17, 0.06, 0.8), (-0.1, 0.14, 0.6)):
            kit.mushroom(p, rng, (x, 0, z), s, lod)

    def fence(p, lod):
        rng = random.Random(4)
        kit.fence(p, rng, (-0.75, 0, 0), (0.75, 0, 0), lod)
        if lod == 0:
            for _ in range(3):
                kit.flower_clump(p, rng, (rng.uniform(-0.6, 0.6), 0.02, rng.uniform(0.05, 0.14)), 0.24, lod=1)

    out = {}
    for name, spec in HOUSES.items():
        out[name] = (lambda lod, s=spec: kit.house(lod=lod, **s), True, True, 0)
    for name, seed, colours, kind in (("stall_fruit", 2, ("#e8705f", "#fbf0dc"), "fruit"),
                                      ("stall_veg", 6, ("#7ba85a", "#f4e6b8"), "veg"),
                                      ("stall_potion", 8, ("#8a78b8", "#f0dff0"), "potion")):
        out[name] = (lambda lod, a=(seed, colours, kind): kit.stall(*a, lod=lod), True, True, 40)
    out["tower"] = (lambda lod: kit.tower(6, lod), True, True, 0)
    out["lamp"] = (lambda lod: kit.lamp_post(random.Random(3), lod), True, False, 40)
    out["well"] = (lambda lod: kit.well(5, lod=lod), True, True, 40)
    out["bench"] = (single(lambda p, lod: kit.bench(p, random.Random(1), (0, 0, 0), 0, lod)), True, False, 30)
    out["tea"] = (single(lambda p, lod: kit.tea_table(p, random.Random(2), (0, 0, 0), lod)), True, False, 30)
    out["clutter_a"] = (single(lambda p, lod: kit.clutter(p, random.Random(21), (0, 0, 0), 0, lod)), True, False, 34)
    out["clutter_b"] = (single(lambda p, lod: kit.clutter(p, random.Random(37), (0, 0, 0), 0, lod)), True, False, 34)
    out["pots_a"] = (pots(1), False, False, 22)
    out["pots_b"] = (pots(7), False, False, 22)
    out["tuft_a"] = (tuft(1), False, False, 18)
    out["tuft_b"] = (tuft(2), False, False, 18)
    out["shroom"] = (single(shroom), False, False, 18)
    out["fence"] = (single(fence), True, False, 36)
    out["bush_a"] = (single(lambda p, lod: kit.bush(p, random.Random(12), (0, 0, 0), 0.75, lod)), True, False, 0)
    out["bush_b"] = (single(lambda p, lod: kit.bush(p, random.Random(13), (0, 0, 0), 0.65, lod, True)), True, False, 0)
    out["tree_square"] = (single(lambda p, lod: kit.tree(p, random.Random(31), (0, 0, 0), 4.6, 2.3, lod, "#dbe8a8",
                                                         True, True)), True, True, 0)
    out["tree_blossom"] = (single(lambda p, lod: kit.tree(p, random.Random(32), (0, 0, 0), 3.4, 1.35, lod, "#f6c9d4",
                                                          True)), True, True, 0)
    out["tree_green"] = (single(lambda p, lod: kit.tree(p, random.Random(33), (0, 0, 0), 3.9, 1.6, lod)), True, True, 0)
    return out


def scatter():
    """Instances of every module: name -> [x, y, z, yaw, scale]."""
    rng = random.Random(77)
    out = {}

    def put(name, x, z, yaw=0.0, scale=1.0, y=0.0):
        out.setdefault(name, []).append([round(float(v), 3) for v in (x, y, z, yaw, scale)])

    for name, x, y, z, yaw in PLACES:
        put(name, x, z, yaw, 1.0, y)
    put("stall_fruit", 5.6, -4.4, W)
    put("stall_veg", 6.0, -1.3, W + 0.15)
    put("stall_potion", 4.9, 1.9, W - 0.45)
    put("well", -4.4, 0.9)
    put("tower", 1.9, -13.2, -0.08, 1.18, TERRACE_H)
    put("tree_square", *TREE)
    for a in (0.35, 1.75, 3.3, 4.6):
        put("bench", TREE[0] + math.sin(a) * 1.55, TREE[1] + math.cos(a) * 1.55, a)
    put("tea", -3.2, -10.9, y=TERRACE_H)
    put("tea", 3.4, -11.1, y=TERRACE_H)
    put("bench", 8.6, -11.0, W, y=TERRACE_H)

    # Lamps, arm towards the lane.
    for x, z, yaw, y in ((-1.6, 16.2, 0.0, 0), (1.5, 12.3, N, 0), (-1.55, 6.4, 0.0, 0), (1.6, 2.9, N, 0),
                         (-5.6, -3.5, W, 0), (4.0, -6.4, N, 0), (-10.4, 0.2, E, 0), (-1.55, -7.3, 0.0, 0),
                         (-5.0, -9.9, 0.0, TERRACE_H), (5.0, -9.9, N, TERRACE_H)):
        put("lamp", x, z, yaw, 1.0, y)

    # Everyday things against the walls, placed in each house frame.
    for i, (name, x, y, z, yaw) in enumerate(PLACES):
        w, d, _, _ = house_size(name)
        r = rot_y(yaw)
        side = 1 if i % 2 else -1
        q = r @ [side * (w / 2 + 0.34), 0, d / 2 - rng.uniform(0.5, 1.0)]
        put("clutter_a" if i % 3 else "clutter_b", x + q[0], z + q[2], yaw + side * math.pi / 2, 0.9, y)
        for s in (-1, 1):
            q = r @ [s * (w / 2 - 0.15), 0, d / 2 + 0.32]
            if rng.random() < 0.6:
                put(rng.choice(["pots_a", "pots_b"]), x + q[0], z + q[2], yaw, rng.uniform(0.8, 1.05), y)
        for _ in range(6):  # grass and flowers creeping along the walls
            side_x = rng.choice([-1, 1])
            q = r @ [side_x * (w / 2 + rng.uniform(0.1, 0.25)), 0, rng.uniform(-d / 2, d / 2)]
            put(rng.choice(["tuft_a", "tuft_b", "tuft_b"]), x + q[0], z + q[2], rng.uniform(0, 6.3),
                rng.uniform(0.8, 1.6), y)
        q = r @ [-side * (w / 2 + 0.45), 0, -d / 2 + 0.3]
        put("bush_b" if i % 3 == 0 else "bush_a", x + q[0], z + q[2], rng.uniform(0, 6.3), rng.uniform(0.8, 1.25), y)

    # Trees around and between the houses.
    for name, x, z, s, y in (("tree_blossom", -7.4, 13.8, 1.1, 0), ("tree_green", -7.6, 7.0, 1.0, 0),
                             ("tree_blossom", 7.3, 12.6, 0.95, 0), ("tree_green", 6.8, 18.6, 1.15, 0),
                             ("tree_green", 13.4, -9.0, 1.2, 0), ("tree_blossom", 13.2, 1.8, 1.1, 0),
                             ("tree_green", -16.8, 4.4, 1.25, 0), ("tree_blossom", -15.5, -8.4, 1.0, 0),
                             ("tree_green", -9.4, -15.4, 0.95, TERRACE_H), ("tree_blossom", 4.2, -16.0, 0.9, TERRACE_H),
                             ("tree_green", 9.6, -15.6, 1.0, TERRACE_H),
                             ("tree_green", -14.0, 15.0, 1.1, 0),
                             ("tree_green", 13.8, 14.0, 1.0, 0), ("tree_blossom", -3.6, -15.8, 0.75, TERRACE_H)):
        put(name, x, z, rng.uniform(0, 6.3), s, y)

    def free(x, z, margin=0.0):
        for name, px, _, pz, yaw in PLACES:
            w, d, _, _ = house_size(name)
            q = rot_y(-yaw) @ [x - px, 0, z - pz]
            if abs(q[0]) < w / 2 + margin and abs(q[2]) < d / 2 + margin:
                return False
        if STREAM[0] - margin * 0.5 < z < STREAM[1] + margin * 0.5:
            return False
        if TERRACE[0] - 0.3 < x < TERRACE[1] + 0.3 and TERRACE[2] < z < STAIRS[3]:
            return False
        return True

    # Nature takes back the edges: paving borders, banks, wall feet.
    placed = 0
    while placed < 520:
        x, z = rng.uniform(-18, 16), rng.uniform(-9, 21)
        if paved(x, z):
            continue
        near = any(paved(x + dx, z + dz) for dx, dz in ((0.5, 0), (-0.5, 0), (0, 0.5), (0, -0.5)))
        if (near or rng.random() < 0.18) and free(x, z, 0.1):
            put(rng.choice(["tuft_a", "tuft_b"]), x, z, rng.uniform(0, 6.3), rng.uniform(0.7, 1.5 if near else 2.0))
            placed += 1
    for x in np.arange(-18, 16.5, 0.55):
        for z in (STREAM[0] - 0.28, STREAM[1] + 0.28):
            if abs(x) > 1.8 and rng.random() < 0.6:
                put(rng.choice(["tuft_a", "tuft_b"]), x + rng.uniform(-0.2, 0.2), z, rng.uniform(0, 6.3),
                    rng.uniform(1.0, 1.8))
    for _ in range(46):
        x, z = rng.uniform(-18, 16), rng.uniform(-8, 21)
        if not paved(x, z) and free(x, z, 0.5):
            put(rng.choice(["bush_a", "bush_b"]), x, z, rng.uniform(0, 6.3), rng.uniform(0.6, 1.2))
    for x, z in ((-5.9, 4.6), (-1.9, 11.3), (2.0, 7.5), (-13.6, 0.9), (5.3, 11.0), (-6.4, -3.9), (11.4, -7.5),
                 (-1.9, 19.8), (2.2, 17.0)):
        put("shroom", x, z, rng.uniform(0, 6.3), rng.uniform(0.8, 1.3))
    put("shroom", TREE[0] + 0.85, TREE[1] + 0.6, 0.0, 1.2)
    for _ in range(40):  # moss tufts on the terrace and between the square stones
        a = rng.uniform(0, math.tau)
        put("tuft_a", TREE[0] + math.cos(a) * rng.uniform(0.45, 1.0), TREE[1] + math.sin(a) * rng.uniform(0.45, 1.0),
            rng.uniform(0, 6.3), rng.uniform(0.7, 1.2))
        put("tuft_b", rng.uniform(-10, 10), rng.choice([-9.55, -12.4]) + rng.uniform(-0.2, 0.1), rng.uniform(0, 6.3),
            rng.uniform(0.7, 1.3), TERRACE_H)

    # Gardens: fences along the lanes and the gardens.
    def line(a, b):
        n = int(round(math.dist(a, b) / 1.5))
        yaw = math.atan2(-(b[1] - a[1]), b[0] - a[0])
        for i in range(n):
            t = (i + 0.5) / n
            put("fence", a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, yaw, math.dist(a, b) / n / 1.5)

    line((1.9, 7.8), (6.4, 7.8))
    line((-6.4, 7.8), (-1.9, 7.8))
    line((1.9, 11.0), (6.0, 11.0))
    line((-9.0, 11.2), (-5.4, 11.2))
    line((1.9, 17.0), (1.9, 21.5))
    line((5.4, 16.6), (5.4, 11.4))
    line((-17.0, -3.9), (-14.4, -3.9))
    return out


def dressing():
    """Lines strung across the lanes, and birds."""
    rng = random.Random(8)
    p = Piece()
    def pole(x, y, z):
        """A wooden mast where a line has no wall to hold on to."""
        p.o.tube([(x, 0, z), (x, y + 0.14, z)], 0.045, PLANK, linear(kit.BEAM), 7)
        p.o.ball((x, y + 0.18, z), 0.065, PLANK, linear(kit.WOOD), 4, 8)

    top = (TREE[0], 3.4, TREE[1])
    kit.laundry(p, rng, (-10.3, 2.4, 1.1), (-10.4, 2.5, -4.1))
    kit.laundry(p, rng, (6.0, 1.9, 12.4), (2.9, 1.9, 12.3))
    for x, y, z in ((-10.3, 2.4, 1.1), (-10.4, 2.5, -4.1), (6.0, 1.9, 12.4), (2.9, 1.9, 12.3), (4.6, 2.9, -6.6),
                    (4.5, 3.6, 3.3), (-6.4, 3.0, -5.0)):
        pole(x, y, z)
    # Hooks on the facades for the lines that cross the lane.
    for x, y, z in ((-1.9, 3.05, 14.6), (1.9, 3.0, 14.0), (-1.9, 3.1, 5.0), (1.9, 3.1, 4.6)):
        p.o.ball((x, y, z), 0.05, PLANK, linear(kit.BEAM), 4, 8)
    kit.bunting(p, rng, (-1.9, 3.05, 14.6), (1.9, 3.0, 14.0))
    kit.lantern_string(p, rng, (-1.9, 3.1, 5.0), (1.9, 3.1, 4.6))
    kit.lantern_string(p, rng, (4.6, 2.9, -6.6), top)
    kit.lantern_string(p, rng, (-6.4, 3.0, -5.0), top)
    kit.lantern_string(p, rng, (4.5, 3.6, 3.3), top)
    # Cats asleep in the sun: the village is lived in.
    for x, y, z, a, col in ((1.35, 0.99, 11.5, 2.4, "#e89a52"), (-2.4, 0.36, -1.1, 0.7, "#8d8794"),
                            (-1.35, 0.66, 8.5, 1.5, "#f0d9b4")):
        kit.cat(p, rng, (x, y, z), a, col)
    for x, y, z, a in ((-1.35, 0.99, 7.35, 0.4), (-4.0, 0.57, 1.5, 1.0),
                       (2.6, 1.69, -9.52, 0.0), (-4.4, 1.69, -9.52, 5.6), (1.6, 0.04, -0.5, 3.6),
                       (2.0, 0.04, -0.2, 2.2)):
        kit.bird(p, rng, (x, y, z), a, rng.choice(["#8fb6d6", "#f2b8a0", "#c9b6e4"]))
    # Signpost at the way in.
    p.o.tube([(1.9, 0, 20.8), (1.9, 1.25, 20.8)], 0.05, PLANK, linear(kit.BEAM), 7)
    for y, yaw, col in ((1.12, 0.25, "#e2b987"), (0.9, -2.7, "#c9e0c4")):
        p.o.box((0.62, 0.16, 0.04), (1.9 + math.cos(yaw) * 0.25, y, 20.8 - math.sin(yaw) * 0.25), PLANK, linear(col),
                0.015, rot=yaw)
    kit.paper_lantern(p, (1.9, 1.4, 20.8), "#ffd98a", 0.11)
    return p


# ---- far block --------------------------------------------------------------

def far_block(instances):
    """The whole village as one tiny mesh, for when it is only a shape."""
    p = Piece()
    for name, x, y, z, yaw in PLACES:
        w, d, eave, jet = house_size(name)
        spec = HOUSES[name]
        uw, ud = w + 2 * jet, d + 2 * jet
        rise = spec.get("rise") or uw * 0.56
        q = Piece()
        q.o.box((w + 0.1, eave, d + 0.1), (0, eave / 2, 0), FLAT, linear(spec["wall"]), skip=("-y", "+y"))
        half, over = uw / 2 + 0.28, ud / 2 + 0.25
        low, top = eave - 0.28 * rise / (uw / 2), eave + rise
        roof = linear(spec["roof"])
        q.o.quad((half, low, over), (half, low, -over), (0, top, -over), (0, top, over), FLAT, roof)
        q.o.quad((-half, low, -over), (-half, low, over), (0, top, over), (0, top, -over), FLAT, roof * 0.9)
        for s in (1, -1):
            q.o.tri((-s * uw / 2, eave, s * ud / 2), (s * uw / 2, eave, s * ud / 2), (0, top, s * ud / 2), FLAT,
                    linear(spec["wall"]))
        q.o.quad((-0.25, 2.0, ud / 2 + 0.02), (0.25, 2.0, ud / 2 + 0.02), (0.25, 2.5, ud / 2 + 0.02),
                 (-0.25, 2.5, ud / 2 + 0.02), 100, linear("#ffc873"))
        p.stamp(q, (x, y, z), yaw)
    for name, col, r, h in (("tree_square", "#b8d48a", 2.2, 3.7), ("tree_blossom", "#eebccb", 1.3, 2.7),
                            ("tree_green", "#9cc276", 1.5, 3.1)):
        for x, y, z, yaw, s in instances.get(name, []):
            p.o.ball((x, y + h * s, z), (r * s, r * s * 0.72, r * s), FLAT, linear(col), 3, 7)
            p.o.box((0.3, h * s, 0.3), (x, y + h * s / 2, z), FLAT, linear("#8a6a58"), skip=("-y", "+y"))
    x0, x1, z0, z1 = TERRACE
    p.o.box((x1 - x0, TERRACE_H, z1 - z0), ((x0 + x1) / 2, TERRACE_H / 2, (z0 + z1) / 2), FLAT, linear("#c3b49c"),
            skip=("-y",))
    for a, b in (((-1.55, 2), (1.55, 22)), ((-17.5, -3.6), (-4, 0.4)), ((-5.5, -7), (6.8, 3))):
        p.o.quad((a[0], 0.02, b[1]), (b[0], 0.02, b[1]), (b[0], 0.02, a[1]), (a[0], 0.02, a[1]), FLAT,
                 linear("#cdbda6"))
    return p


# ---- output -----------------------------------------------------------------

def sector_of(points):
    return np.floor((points[:, [0, 2]] + HALF) / SECTOR).astype(int)


def split(mesh):
    """Cuts a unique mesh into square sectors so each one can be culled."""
    a = mesh.arrays()
    if a is None:
        return {}
    idx = a[6]
    keys = sector_of(a[0][idx].mean(axis=1))
    out = {}
    for key in sorted({tuple(int(v) for v in k) for k in keys}):
        tris = idx[np.all(keys == key, axis=1)]
        used, remap = np.unique(tris, return_inverse=True)
        m = Mesh()
        m.parts.append(tuple(a[i][used] for i in range(6)) + (remap.reshape(-1, 3),))
        out["%d_%d" % key] = m
    return out


def save(name, mesh, occlusion, foliage=False):
    b = bake(mesh, occlusion, [], foliage)
    if b is None:
        return None
    write_glb(OUT / "mesh" / f"{name}.glb", b)
    p, idx = b[0], b[6]
    return {"file": f"mesh/{name}.glb", "triangles": len(idx), "vertices": len(p),
            "min": [round(float(v), 3) for v in p.min(0)], "max": [round(float(v), 3) for v in p.max(0)]}


def emit(name, level, piece, occlusion):
    parts = {}
    for kind, mesh, label in (("o", piece.o, "opaque"), ("f", piece.f, "foliage")):
        info = save(f"{name}_lod{level}_{kind}", mesh, occlusion, kind == "f")
        if info:
            parts[label] = info
    return parts


def water():
    """The stream as strips, one per sector, v = across."""
    m = Mesh()
    z0, z1 = STREAM
    for i in range(int(2 * HALF / SECTOR)):
        x0, x1 = -HALF + i * SECTOR, -HALF + (i + 1) * SECTOR
        m.quad((x0, 0.05, z1), (x1, 0.05, z1), (x1, 0.05, z0), (x0, 0.05, z0), FLAT, linear("#3f9fa8"),
               normal=(0, 1, 0), uv=(x0 / 2, 0, x1 / 2, 1))
    return m


def light_map(lamps):
    """Lamp light seen from above, two height bands: red near the ground,
    green around the upper floors. Added to the emission at dusk."""
    n = 256
    xs = (np.arange(n) + 0.5) / n * 2 * HALF - HALF
    gx, gz = np.meshgrid(xs, xs)
    image = np.zeros((n, n, 3))
    for band, height in enumerate((0.3, 2.3)):
        for pos, radius, power in lamps:
            d2 = (gx - pos[0]) ** 2 + (gz - pos[2]) ** 2 + (height - pos[1]) ** 2 * 0.7
            image[:, :, band] += np.clip(1 - np.sqrt(d2) / (radius * 1.15), 0, 1) ** 2 * power
    image = 1 - np.exp(-image * 1.3)
    (OUT / "textures").mkdir(parents=True, exist_ok=True)
    Image.fromarray((image * 255).astype(np.uint8)).save(OUT / "textures" / "lightmap.png")


def main():
    start = time.time()
    shutil.rmtree(OUT / "mesh", ignore_errors=True)
    (OUT / "mesh").mkdir(parents=True)
    mods = modules()
    instances = scatter()
    built = {name: [spec[0](0), spec[0](1) if spec[1] else None] for name, spec in mods.items()}

    # World space light sources, halos, chimneys.
    lamps, glows, smoke = [], [], []

    def gather(piece, x, y, z, yaw, s):
        r, pos = rot_y(yaw), np.array([x, y, z])
        for q, rad, pw in piece.lamps:
            lamps.append((r @ (np.asarray(q) * s) + pos, rad * s, pw))
        for q, size in piece.glows:
            glows.append([*(r @ (np.asarray(q) * s) + pos), size * s])
        for q in piece.smoke:
            smoke.append([*(r @ (np.asarray(q) * s) + pos)])

    for name, list_ in instances.items():
        for inst in list_:
            gather(built[name][0], *inst)
    dress = dressing()
    gather(dress, 0, 0, 0, 0, 1)
    ground_near, ground_far = ground(0), ground(1)

    scene = Mesh()
    for name, list_ in instances.items():
        if name.startswith(("tuft", "shroom")):
            continue
        for x, y, z, yaw, s in list_:
            scene.stamp((built[name][1] or built[name][0]).o, (x, y, z), yaw, s)
    occlusion = Occlusion([scene, ground_near.o], HALF + 2)

    # Kit: one mesh per module and level, in module space, instanced by the engine.
    kit_out = {}
    for name, (_, has_far, shadows, sight) in mods.items():
        entry = {"lods": [], "cast_shadow": shadows, "max_distance": sight or None,
                 "lod_distance": 10.0 if name in HOUSES or name == "tower" else 13.0 if name.startswith("tree") else 9.0}
        if name.startswith("tuft"):
            entry["max_distance"] = 22.0
        for lod, piece in enumerate(built[name]):
            if piece is not None:
                entry["lods"].append(emit(name, lod, piece, Occlusion([piece.o], 4.0, 10.0)))
        kit_out[name] = entry

    # Unique geometry (paving, walls, bridge, strung lines), cut by sector.
    sectors = {}
    for label, pieces in (("ground", (ground_near, ground_far)), ("lines", (dress, None))):
        for lod, piece in enumerate(pieces):
            if piece is None:
                continue
            parts = {kind: split(mesh) for kind, mesh in (("o", piece.o), ("f", piece.f))}
            for key in sorted(set(parts["o"]) | set(parts["f"])):
                q = Piece()
                q.o, q.f = parts["o"].get(key, Mesh()), parts["f"].get(key, Mesh())
                name = f"{label}_{key}"
                entry = sectors.setdefault(name, {"kind": label, "lods": [],
                                                  "lod_distance": 9.0 if label == "ground" else None,
                                                  "max_distance": None if label == "ground" else 38.0})
                entry["lods"].append(emit(name, lod, q, occlusion if label == "ground" else None))
    far = emit("far", 2, far_block(instances), None)["opaque"]
    wat = save("water", water(), None)

    houses = []
    for name, x, y, z, yaw in PLACES:
        w, d, eave, jet = house_size(name)
        houses.append([x, y, z, round(yaw, 4), w, d, eave])
    occluders = [{"center": [h[0], round(h[1] + (h[6] - 0.15) / 2, 3), h[2]], "yaw": h[3],
                  "size": [round(h[4] - 0.3, 3), round(h[6] - 0.15, 3), round(h[5] - 0.3, 3)]} for h in houses]

    circles = [[-4.4, 0.9, 0.72], [TREE[0], TREE[1], 0.5], [1.9, -13.6, 1.0]]
    for name, list_ in instances.items():
        if name.startswith("tree") and name != "tree_square":
            circles += [[x, z, 0.3 * s] for x, y, z, yaw, s in list_]
        if name == "lamp":
            circles += [[x, z, 0.12] for x, y, z, yaw, s in list_]
    boxes = [[x, z, w / 2 + 0.12, d / 2 + 0.12, yaw] for x, y, z, yaw, w, d, e in houses]
    for name, list_ in instances.items():
        if name.startswith("stall"):
            boxes += [[x, z, 0.95, 0.55, yaw] for x, y, z, yaw, s in list_]
        if name == "fence":
            boxes += [[x, z, 0.75 * s, 0.06, yaw] for x, y, z, yaw, s in list_]
    x0, x1, z0, z1 = TERRACE
    for a, b in ((x0, STAIRS[0] - 0.2), (STAIRS[1] + 0.2, x1)):
        boxes.append([(a + b) / 2, z1 - 0.06, (b - a) / 2, 0.14, 0.0])
    for x in (x0, x1):
        boxes.append([x, (z0 + z1) / 2, 0.14, (z1 - z0) / 2, 0.0])
    for s in (-1, 1):
        boxes.append([s * (STAIRS[1] + 0.14), (STAIRS[2] + STAIRS[3]) / 2, 0.14, (STAIRS[3] - STAIRS[2]) / 2, 0.0])
        boxes.append([s * (BRIDGE_X + 0.14), sum(BRIDGE_Z) / 2, 0.14, (BRIDGE_Z[1] - BRIDGE_Z[0]) / 2 + 0.15, 0.0])
    # Half metre grid of where no grass should grow.
    cover = []
    for zi in range(int(HALF * 4)):
        row = ""
        for xi in range(int(HALF * 4)):
            x, z = xi * 0.5 - HALF + 0.25, zi * 0.5 - HALF + 0.25
            on = paved(x, z) or terrace_paved(x, z) or (abs(x) < 18 and STREAM[0] < z < STREAM[1])
            for cx, cz, hx, hz, yaw in boxes[:len(houses)]:
                q = rot_y(-yaw) @ [x - cx, 0, z - cz]
                on = on or (abs(q[0]) < hx and abs(q[2]) < hz)
            row += "1" if on else "0"
        cover.append(row)

    r3 = lambda rows: [[round(float(v), 3) for v in row] for row in rows]
    placement = {
        "format": "noolume-village", "version": 1,
        "units": "metres, Y up, right handed, house fronts face +Z at yaw 0, yaw in radians about +Y",
        "half_extent": HALF, "sector_size": SECTOR, "far_lod_distance": 62.0, "lod_hysteresis": 1.5,
        "shadow_distance": 24.0,
        "kit": kit_out,
        "instances": {name: r3(list_) for name, list_ in instances.items()},
        "sectors": sectors, "far": far, "water": wat,
        "textures": {"albedo_array": "textures/albedo.png", "normal_array": "textures/normal.png",
                     "array_grid": [4, 4], "foliage_atlas": "textures/foliage.png", "lamp_map": "textures/lightmap.png"},
        "lights": [{"position": [round(float(v), 3) for v in q], "radius": round(float(rad), 3), "power": pw}
                   for q, rad, pw in lamps],
        "halos": r3(glows), "smoke": r3(smoke), "occluders": occluders,
        "collision": {"circles_xz_r": r3(circles), "boxes_x_z_hx_hz_yaw": r3(boxes),
                      "terrace": {"rect_x0_x1_z0_z1": TERRACE, "height": TERRACE_H, "stairs_x0_x1_z0_z1": STAIRS},
                      "bridge": {"half_width": BRIDGE_X, "z": BRIDGE_Z, "height": BRIDGE_H}},
        "no_grass_grid": {"cell": 0.5, "origin": [-HALF, -HALF], "rows_z_then_x": cover},
    }
    (OUT / "placement.json").write_text(json.dumps(placement, separators=(",", ":")))
    light_map(lamps)

    size = sum(f.stat().st_size for f in (OUT / "mesh").glob("*.glb"))
    print("village built in %.0f s: %d instances, %d lights, %.1f Mo of meshes" % (
        time.time() - start, sum(map(len, instances.values())), len(lamps), size / 1e6))


if __name__ == "__main__":
    main()
