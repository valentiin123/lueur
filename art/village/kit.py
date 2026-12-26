"""The village kit: every module is built in its own frame and stamped by the layout.

A front faces +Z, the ground is y = 0. `lod` 0 is the close version, 1 the far one.
"""

import math
import random

import numpy as np

import flora
from mesh import (BARK, BRICK, CLAY, COBBLE, FLAT, GLASS, GLOW, LINEN, METAL, MOSS, PLANK, PLASTER, RUBBLE, SOIL, STONE,
                  Mesh, linear, norm, rot_x, rot_y, rot_z)

IRON = "#3a3440"
WOOD = "#b98a62"
BEAM = "#7d5640"
TRIM = "#f2e8d6"
STONES = ["#d9cdb8", "#c9bca9", "#e3d8c4", "#bfb4a8"]
FRUITS = ["#e2574c", "#f2a93b", "#8cbf4a", "#f4d35e", "#a8577e"]
FLOWERS = [4, 5, 6, 7]  # atlas cells: pink, white, yellow, lilac

# Foliage atlas cells (4 x 4).
IVY, LEAVES, BUSH, BLADES = 0, 1, 2, 3
FERN, LILY, VINE, CLOTH, SHIRT, PANTS, SOCK, REEDS = 8, 9, 10, 11, 12, 13, 14, 15


def cell(i):
    x, y = i % 4, i // 4
    m = 0.004
    return (x / 4 + m, y / 4 + m, (x + 1) / 4 - m, (y + 1) / 4 - m)


class Piece:
    def __init__(self):
        self.o = Mesh()
        self.f = Mesh()
        self.lamps = []   # (position, radius, power)
        self.glows = []   # (position, size)
        self.smoke = []   # position

    def stamp(self, other, pos=(0, 0, 0), yaw=0.0, scale=1.0):
        self.o.stamp(other.o, pos, yaw, scale)
        self.f.stamp(other.f, pos, yaw, scale)
        r, p = rot_y(yaw), np.asarray(pos, float)
        self.lamps += [(r @ (np.asarray(q) * scale) + p, rad, pw) for q, rad, pw in other.lamps]
        self.glows += [(r @ (np.asarray(q) * scale) + p, s) for q, s in other.glows]
        self.smoke += [r @ (np.asarray(q) * scale) + p for q in other.smoke]


def tint(colour, rng, amount=0.08):
    return linear(colour) * (1.0 + rng.uniform(-amount, amount))


# ---- foliage ----------------------------------------------------------------

def card(m, at, w, h, yaw, tilt, index, colour, sway=0.0, normal=None, roll=0.0):
    """A leaf card standing on `at` (its bottom middle)."""
    r = rot_y(yaw) @ rot_x(tilt) @ rot_z(roll)
    at = np.asarray(at, float)
    a, b = r @ [-w / 2, 0, 0], r @ [w / 2, 0, 0]
    c, d = r @ [w / 2, h, 0], r @ [-w / 2, h, 0]
    m.quad(at + a, at + b, at + c, at + d, FLAT, colour, sway=(sway * 0.15, sway), uv=cell(index),
           normal=norm(r @ [0, 0.35, 1.0]) if normal is None else normal)


def flower_clump(p, rng, at, size, kinds=FLOWERS, lod=0):
    colour = flora.PETALS[rng.choice(kinds) % len(flora.PETALS)]
    if lod:
        flora.blob(p.f, rng, np.asarray(at, float) + [0, size * 0.3, 0], (size * 0.3,) * 3, 7, size * 0.3,
                   [colour, "#7ea653"], 0.2, False)
    else:
        flora.flower_patch(p.f, rng, at, size * 0.36, 5, size * 0.55, colour)


def ivy(p, rng, at, yaw, width, height, lod=0, bloom=None):
    flora.ivy(p, rng, at, yaw, width, height, lod, bloom)


def vine(p, rng, at, yaw, length, lod=0):
    flora.hanging(p.f, rng, at, length, 2)


def bush(p, rng, at, size, lod=0, blossom=False):
    at = np.asarray(at, float)
    centre = at + [0, size * 0.34, 0]
    flora.blob(p.f, rng, centre, (size * 0.55, size * 0.45, size * 0.55), int(size * size * (300 if lod == 0 else 45)) + 8,
               min(0.12, size * 0.3) * (1 if lod == 0 else 2.4))
    if blossom and lod == 0:
        col = rng.choice(flora.PETALS)
        for _ in range(int(size * 24)):
            d = norm(np.array([rng.gauss(0, 1), abs(rng.gauss(0, 1)), rng.gauss(0, 1)]))
            flora.flower(p.f, rng, centre + d * [size * 0.55, size * 0.45, size * 0.55], 0.035, col, stem=False)


# ---- lights -----------------------------------------------------------------

def paper_lantern(p, at, colour, size=0.1, light=True, lod=0):
    at = np.asarray(at, float)
    p.o.ball(at, (size, size * 1.15, size), GLOW, linear(colour), 6 if lod == 0 else 3, 10 if lod == 0 else 5)
    if lod == 0:
        for dy in (-1.15, 1.15):
            p.o.lathe([(size * 0.45, -0.015), (size * 0.45, 0.015)], at + [0, dy * size, 0], METAL, linear(IRON), 8)
    p.glows.append((at, size * 4.0))
    if light:
        p.lamps.append((at, 2.2, 0.55))


def lantern(p, at, lod=0, light=True):
    """Iron and glass lantern hanging from its top at `at`."""
    at = np.asarray(at, float)
    hang, p = p, Piece()  # built full size at the origin, then scaled down
    c = np.array([0.0, -0.2, 0])
    p.o.box((0.13, 0.17, 0.13), c, GLOW, linear("#ffd08a"), 0.015)
    p.o.lathe([(0.02, 0.19), (0.05, 0.14), (0.13, 0.095), (0.115, 0.085)], c, METAL, linear(IRON), 4 if lod else 8,
              rot=math.pi / 4)
    p.o.lathe([(0.1, -0.085), (0.075, -0.125), (0.0, -0.15)], c, METAL, linear(IRON), 4 if lod else 8, rot=math.pi / 4)
    if lod == 0:
        for sx in (-1, 1):
            for sz in (-1, 1):
                p.o.box((0.018, 0.19, 0.018), c + [sx * 0.068, 0, sz * 0.068], METAL, linear(IRON))
    hang.stamp(p, at, 0.0, 0.8)
    hang.glows.append((at + c * 0.8, 0.65))
    if light:
        hang.lamps.append((at + c * 0.8, 3.4, 1.15))


def lamp_post(rng, lod=0, height=1.9):
    """Cast iron street lamp of the early 1900s: moulded base, fluted foot,
    tapered column, ladder bar and a four paned lantern."""
    p = Piece()
    iron = linear("#2f3a38")
    n = 16 if lod == 0 else 5
    p.o.lathe([(0.15, 0), (0.15, 0.05), (0.125, 0.065), (0.11, 0.09), (0.095, 0.1), (0.09, 0.3), (0.105, 0.32),
               (0.105, 0.345), (0.07, 0.37), (0.052, 0.45), (0.045, 0.5)], (0, 0, 0), METAL, iron, n)
    p.o.lathe([(0.045, 0.5), (0.03, height - 0.16), (0.048, height - 0.14), (0.048, height - 0.11),
               (0.028, height - 0.08), (0.028, height), (0.065, height + 0.03), (0.075, height + 0.05)],
              (0, 0, 0), METAL, iron, n)
    y = height + 0.05
    if lod == 0:
        for k in range(8):  # flutes on the foot
            c, s = math.cos(k * math.tau / 8), math.sin(k * math.tau / 8)
            p.o.tube([(c * 0.092, 0.11, s * 0.092), (c * 0.088, 0.29, s * 0.088)], 0.012, METAL, iron, 6)
        p.o.tube([(-0.22, height - 0.125, 0), (0.22, height - 0.125, 0)], 0.012, METAL, iron, 8)
        for side in (-1, 1):
            p.o.ball((side * 0.23, height - 0.125, 0), 0.022, METAL, iron, 5, 10)
            curl = [(side * 0.03, height - 0.3, 0), (side * 0.1, height - 0.27, 0), (side * 0.17, height - 0.19, 0),
                    (side * 0.19, height - 0.13, 0)]
            p.o.tube(curl, 0.007, METAL, iron, 6)
    lo, hi, tall = 0.075, 0.13, 0.25  # half widths and height of the glass
    low = [np.array([sx * lo, y, sz * lo]) for sx, sz in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
    up = [np.array([sx * hi, y + tall, sz * hi]) for sx, sz in ((-1, 1), (1, 1), (1, -1), (-1, -1))]
    for k in range(4):
        j = (k + 1) % 4
        p.o.quad(low[k], low[j], up[j], up[k], GLOW, linear("#ffc979"))
        p.o.tube([low[k], up[k]], 0.009, METAL, iron, 6 if lod == 0 else 3)
        p.o.tube([up[k], up[j]], 0.011, METAL, iron, 6 if lod == 0 else 3)
        if lod == 0:
            p.o.tube([low[k], low[j]], 0.01, METAL, iron, 6)
    top = y + tall
    p.o.lathe([(0.001, 0), (0.2, 0.005), (0.195, 0.025), (0.14, 0.05), (0.085, 0.095), (0.05, 0.11), (0.05, 0.13),
               (0.001, 0.145)], (0, top, 0), METAL, iron, 4 if lod else 8, rot=math.pi / 4)
    if lod == 0:
        p.o.ball((0, top + 0.17, 0), 0.026, METAL, iron, 6, 12)
        p.o.lathe([(0.009, 0), (0.001, 0.06)], (0, top + 0.19, 0), METAL, iron, 8)
    heart = np.array([0, y + tall / 2, 0])
    p.glows.append((heart, 0.8))
    p.lamps.append((heart, 3.8, 1.2))
    return p


# ---- roofs ------------------------------------------------------------------

def slope(p, rng, origin, along, up, colour, lod=0, moss=0.12):
    """One roof plane from the eave edge `origin`: `along` the ridge, `up` to it."""
    origin, along, up = (np.asarray(v, float) for v in (origin, along, up))
    length, rise = np.linalg.norm(along), np.linalg.norm(up)
    u, v = along / length, up / rise
    n = norm(np.cross(u, v))
    if n[1] < 0:
        origin, u, n = origin + along, -u, -n
    # Underside: boards seen from the street.
    o2 = origin - n * 0.07
    p.o.quad(o2 + u * length, o2, o2 + v * rise, o2 + u * length + v * rise, PLANK, linear("#9c7456"),
             0.6 if lod == 0 else 0, normal=-n)
    if lod:
        o1 = origin - n * 0.01
        p.o.quad(o1, o1 + u * length, o1 + u * length + v * rise, o1 + v * rise, CLAY, linear(colour) * 0.92,
                 0.9, normal=n)
        return
    rows = max(2, int(round(rise / 0.17)))
    cols = max(2, int(round(length / 0.19)))
    rh, tw = rise / rows, length / cols
    base = linear(colour)
    nrs = np.random.default_rng(rng.randrange(1 << 30))
    pts, nrm, uvs, cols_, idx = [], [], [], [], []
    green = linear("#7d9a48")
    pads = []
    for r in range(rows):
        off = (r % 2) * 0.5
        for c in range(cols + (r % 2)):
            a = max(0.0, (c - off) * tw) + 0.004
            b = min(length, (c - off + 1) * tw) - 0.004
            if b - a < 0.03:
                continue
            shade = base * (1.0 + nrs.uniform(-0.16, 0.14))
            # Moss creeps up from the eave in soft patches, denser low down.
            px, py = (a + b) / 2 + moss * 31, r * rh + moss * 17
            wet = (math.sin(px * 2.3 + math.sin(py * 3.1)) * math.sin(py * 2.7 + px * 0.8) * 0.5 + 0.5)
            amount = max(0.0, min(1.0, (wet - 0.62 + moss) * 2.4)) * max(0.0, 1.0 - r / (rows * 0.75))
            shade = shade * (1 - amount * 0.7) + green * nrs.uniform(0.85, 1.15) * amount * 0.7
            if amount > 0.55 and nrs.random() < 0.13:
                pads.append(((a + b) / 2, r * rh))
            s0 = r * rh + nrs.uniform(-0.012, 0.012)
            s1 = min(rise, s0 + rh * 1.18)
            mid = (a + b) / 2
            k = len(pts)
            quad = [(a, s1, 0.006, -0.5), (b, s1, 0.006, 0.5), (a, s0, 0.038, -0.6), (mid, s0 - 0.042, 0.05, 0.0),
                    (b, s0, 0.038, 0.6), (mid, s0 - 0.03, 0.008, 0.0)]
            for i, (x, s, h, side) in enumerate(quad):
                pts.append(origin + u * x + v * s + n * h)
                nrm.append(n + u * side * 0.55 if i < 5 else -v + n * 0.2)
                uvs.append(((x + nrs.uniform(0, 1) * 0) / 0.9, s / 0.9))
                cols_.append(shade * (1.08 if 2 <= i < 5 else (0.72 if i >= 5 else 0.86)))
            idx += [(k, k + 1, k + 4), (k, k + 4, k + 3), (k, k + 3, k + 2),
                    (k + 2, k + 3, k + 5), (k + 3, k + 4, k + 5)]
    for x, t in pads[::3]:
        flora.blades(p.f, rng, origin + u * x + v * t + n * 0.03, 7, 0.045, 0.06, ["#8a9f4c", "#a3ad5a"], 0.1, 0.014)
    part = Mesh()
    part.add(pts, nrm, u, uvs, (1, 1, 1), CLAY, idx)
    q = part.parts[0]
    q[4][:, :3] = np.array(cols_)
    p.o.parts.append(q)


def gable_roof(p, rng, width, depth, eave, rise, colour, lod=0, over=0.28, moss=0.12, finial=True):
    """Ridge along Z: the gables look to the front and the back."""
    half = width / 2 + over
    zf, zb = depth / 2 + over * 0.9, -depth / 2 - over * 0.9
    y0 = eave - over * rise / (width / 2)
    ridge = eave + rise
    slope(p, rng, (half, y0, zf), (0, 0, zb - zf), (-half, ridge - y0, 0), colour, lod, moss)
    slope(p, rng, (-half, y0, zb), (0, 0, zf - zb), (half, ridge - y0, 0), colour, lod, moss)
    cap = linear(colour) * 0.82
    n = max(2, int((zf - zb) / 0.24))
    if lod == 0:
        for i in range(n):
            z = zb + (i + 0.5) * (zf - zb) / n
            p.o.lathe([(0.085, -0.125), (0.07, 0.125)], (0, ridge + 0.015, z), CLAY,
                      cap * rng.uniform(0.85, 1.15), 8, rot=rot_x(math.pi / 2))
    else:
        p.o.box((0.14, 0.09, zf - zb), (0, ridge + 0.01, (zf + zb) / 2), CLAY, cap)
    # Bargeboards on both gables, rafter ends under the eaves.
    ang = math.atan2(ridge - y0, half)
    length = math.hypot(half, ridge - y0)
    for z in (zf - 0.03, zb + 0.03):
        for s in (-1, 1):
            p.o.box((length, 0.11, 0.06), (s * half / 2, (y0 + ridge) / 2 - 0.035, z), PLANK, linear(TRIM) * 0.9,
                    0.012 if lod == 0 else 0, rot=rot_z(-s * ang))
    if lod == 0:
        for s in (-1, 1):
            for i in range(int(depth / 0.34) + 1):
                z = -depth / 2 + 0.06 + i * (depth - 0.12) / int(depth / 0.34)
                p.o.box((0.3, 0.07, 0.07), (s * (width / 2 + 0.12), y0 + 0.14 * rise / (width / 2) - 0.02, z), PLANK,
                        linear(BEAM), 0.01, rot=rot_z(-s * ang))
        if finial:
            for z in (zf - 0.03, zb + 0.03):
                p.o.lathe([(0.035, 0), (0.03, 0.14), (0.065, 0.19), (0.03, 0.25), (0.0, 0.36)],
                          (0, ridge - 0.02, z), METAL, linear("#c9a45a"), 8)


def chimney(p, rng, at, height, lod=0):
    at = np.asarray(at, float)
    p.o.box((0.36, height, 0.36), at + [0, height / 2, 0], BRICK, linear("#e7b39a"), 0.015 if lod == 0 else 0)
    p.o.box((0.46, 0.09, 0.46), at + [0, height + 0.04, 0], STONE, linear("#d9cdb8"), 0.02 if lod == 0 else 0)
    for dx in (-0.09, 0.09) if lod == 0 else ():
        p.o.lathe([(0.075, 0), (0.055, 0.2), (0.07, 0.2), (0.07, 0.24), (0.04, 0.24)], at + [dx, height + 0.08, 0],
                  CLAY, linear("#b5654a"), 8)
    p.smoke.append(at + [0, height + 0.38, 0])


# ---- openings ---------------------------------------------------------------

def arch_points(w, spring, n):
    return [(math.cos(math.pi * (1 - i / n)) * w / 2, spring + math.sin(math.pi * i / n) * w / 2) for i in range(n + 1)]


def window(p, rng, at, w=0.56, h=0.66, shutters=None, box=False, arched=False, lit=None, lod=0):
    """Framed window; `at` is the middle of its sill on the wall plane z = at.z."""
    x, y, z = at
    if lit is None:
        lit = rng.random() < 0.7
    glass = linear("#ffc873") if lit else linear("#3d3140")
    frame = tint(TRIM, rng, 0.05)
    top = h - w / 2 if arched else h
    p.o.quad((x - w / 2, y, z + 0.025), (x + w / 2, y, z + 0.025), (x + w / 2, y + top, z + 0.025),
             (x - w / 2, y + top, z + 0.025), GLASS, glass, 0.3 if lod == 0 else 0)
    if arched:
        pts = arch_points(w, y + top, 8 if lod == 0 else 4)
        for a, b in zip(pts, pts[1:]):
            p.o.tri((x, y + top, z + 0.025), (x + b[0], b[1], z + 0.025), (x + a[0], a[1], z + 0.025), GLASS, glass)
    if lod == 0:  # tied back curtains behind the mullions
        cloth = tint(rng.choice(["#f4eee0", "#e9a79a", "#bcd8c4", "#f2d58a"]), rng)
        for s in (-1, 1):
            cx = x + s * w / 2
            zc = z + 0.031
            a, b, c = (cx, y + top, zc), (cx - s * w * 0.42, y + top, zc), (cx, y + top * 0.35, zc)
            p.o.tri(a, b, c, LINEN, cloth) if s > 0 else p.o.tri(a, c, b, LINEN, cloth)
            p.o.tri(c, (cx - s * w * 0.13, y, zc), (cx, y, zc), LINEN, cloth * 0.9)
    if lod:
        p.o.box((w + 0.14, 0.07, 0.1), (x, y - 0.03, z + 0.05), PLANK, frame)
        p.o.box((w + 0.12, 0.07, 0.08), (x, y + h + 0.02, z + 0.04), PLANK, frame)
    else:
        for s in (-1, 1):
            p.o.box((0.065, top + 0.04, 0.09), (x + s * (w / 2 + 0.02), y + top / 2, z + 0.045), PLANK, frame, 0.012)
        p.o.box((0.028, h - 0.02, 0.035), (x, y + h / 2, z + 0.045), PLANK, frame, 0.006)
        p.o.box((w, 0.028, 0.035), (x, y + h * 0.55, z + 0.045), PLANK, frame, 0.006)
        p.o.box((w + 0.2, 0.06, 0.17), (x, y - 0.035, z + 0.085), STONE, linear("#e3d8c4"), 0.018)
        for s in (-1, 1):
            p.o.box((0.06, 0.07, 0.09), (x + s * w * 0.4, y - 0.09, z + 0.045), STONE, linear("#d9cdb8"), 0.015)
        if arched:
            pts = arch_points(w + 0.08, y + top, 9)
            for a, b in zip(pts, pts[1:]):
                mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                p.o.box((math.dist(a, b) + 0.012, 0.075, 0.1), (x + mx, my, z + 0.05), PLANK, frame, 0.012,
                        rot=rot_z(math.atan2(b[1] - a[1], b[0] - a[0])))
        else:
            # Moulded lintel: two stepped courses.
            p.o.box((w + 0.16, 0.07, 0.11), (x, y + h + 0.035, z + 0.055), PLANK, frame, 0.012)
            p.o.box((w + 0.24, 0.035, 0.14), (x, y + h + 0.088, z + 0.07), PLANK, frame * 0.9, 0.01)
    if shutters:
        col = linear(shutters)
        sw = w / 2 + 0.01
        for s in (-1, 1):
            cx = x + s * (w / 2 + 0.07 + sw / 2)
            open_yaw = -s * rng.uniform(0.05, 0.22)
            if lod:
                p.o.box((sw, top, 0.04), (cx, y + top / 2, z + 0.04), PLANK, col, rot=open_yaw)
                continue
            r = rot_y(open_yaw)
            c = np.array([cx, y + top / 2, z + 0.06])
            for k in range(3):
                p.o.box((sw / 3 - 0.008, top, 0.032), c + r @ [(k - 1) * sw / 3, 0, 0], PLANK,
                        col * rng.uniform(0.9, 1.1), 0.008, rot=r)
            for dy in (-top * 0.3, top * 0.3):
                p.o.box((sw - 0.02, 0.055, 0.02), c + r @ [0, dy, 0.025], PLANK, col * 0.75, 0.006, rot=r)
                p.o.box((0.07, 0.018, 0.012), c + r @ [-s * (sw / 2 - 0.03), dy, 0.04], METAL, linear(IRON), rot=r)
    if box:
        p.o.box((w + 0.12, 0.13, 0.16), (x, y - 0.15, z + 0.15), PLANK, linear("#a8734f"), 0.015 if lod == 0 else 0)
        for i in range(5 if lod == 0 else 2):
            fx = x - w / 2 + 0.05 + i * (w - 0.1) / (4 if lod == 0 else 1)
            flower_clump(p, rng, (fx, y - 0.11, z + 0.17 + rng.uniform(-0.04, 0.04)), 0.21, lod=lod)
        if lod == 0:
            for i in range(3):
                vine(p, rng, (x + rng.uniform(-w / 2, w / 2), y - 0.14, z + 0.24), 0.0, rng.uniform(0.2, 0.4))
    if lit:
        p.lamps.append((np.array([x, y + h / 2, z + 0.35]), 1.7, 0.45))


HERO_W = 0.82  # Pompli
DOOR_W = 0.92  # clear width of the doors that are walked through


def door(p, rng, x, z, colour, w=DOOR_W, h=1.18, lod=0, step=True, leaf=None):
    """Arched plank door with a stone surround, standing on y = 0."""
    frame, p = p, leaf or p
    col = linear(colour)
    spring = h - w / 2
    pts = arch_points(w, spring, 10 if lod == 0 else 4)
    for a, b in zip(pts, pts[1:]):
        p.o.tri((x, spring, z + 0.02), (x + b[0], b[1], z + 0.02), (x + a[0], a[1], z + 0.02), PLANK, col)
    boards = 5 if lod == 0 else 1
    for i in range(boards):
        cx = -w / 2 + (i + 0.5) * w / boards
        p.o.box((w / boards - (0.012 if lod == 0 else 0), spring, 0.045), (x + cx, spring / 2, z + 0.022), PLANK,
                col * rng.uniform(0.88, 1.12), 0.01 if lod == 0 else 0, skip=("-z",))
    leaf_, p = p, frame
    stones = 11 if lod == 0 else 5
    ring = arch_points(w + 0.2, spring, stones)
    for a, b in zip(ring, ring[1:]):
        p.o.box((math.dist(a, b) - 0.012, 0.17, 0.15), (x + (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, z + 0.06), STONE,
                tint(rng.choice(STONES), rng), 0.02 if lod == 0 else 0, rot=rot_z(math.atan2(b[1] - a[1], b[0] - a[0])))
    jambs = 4 if lod == 0 else 1
    for s in (-1, 1):
        for i in range(jambs):
            jh = spring / jambs
            p.o.box((0.17 + (i % 2) * 0.04, jh - 0.012, 0.15), (x + s * (w / 2 + 0.1), jh * (i + 0.5), z + 0.06), STONE,
                    tint(rng.choice(STONES), rng), 0.02 if lod == 0 else 0)
    p = leaf_
    if lod == 0:
        for dy in (0.22, spring - 0.08):
            p.o.box((w * 0.72, 0.045, 0.015), (x - w * 0.12, dy, z + 0.055), METAL, linear(IRON), 0.006)
        p.o.ball((x + w * 0.3, 0.56, z + 0.08), 0.022, METAL, linear("#d9ae55"), 4, 7)
        p.o.ball((x, spring + 0.1, z + 0.035), (0.09, 0.09, 0.02), GLOW, linear("#ffc873"), 4, 10)
        p.o.tube([(x + math.cos(a) * 0.095, spring + 0.1 + math.sin(a) * 0.095, z + 0.05)
                  for a in np.linspace(0, math.tau, 13)], 0.014, METAL, linear(IRON), 4)
        p.o.box((0.014, 0.18, 0.012), (x, spring + 0.1, z + 0.056), METAL, linear(IRON))
        p.o.box((0.18, 0.014, 0.012), (x, spring + 0.1, z + 0.056), METAL, linear(IRON))
    p = frame
    if step:
        p.o.box((w + 0.45, 0.09, 0.42), (x, 0.035, z + 0.2), STONE, linear("#d9cdb8"), 0.025 if lod == 0 else 0)


def round_window(p, rng, at, r=0.22, lod=0):
    x, y, z = at
    n = 12 if lod == 0 else 6
    pts = [(math.cos(i * math.tau / n) * r, math.sin(i * math.tau / n) * r) for i in range(n + 1)]
    for a, b in zip(pts, pts[1:]):
        p.o.tri((x, y, z + 0.02), (x + a[0], y + a[1], z + 0.02), (x + b[0], y + b[1], z + 0.02), GLOW,
                linear("#ffc873"))
        if lod == 0:
            p.o.box((math.dist(a, b) + 0.03, 0.075, 0.09), (x + (a[0] + b[0]) / 2, y + (a[1] + b[1]) / 2, z + 0.045),
                    PLANK, linear(TRIM), 0.012, rot=rot_z(math.atan2(b[1] - a[1], b[0] - a[0])))
    p.o.box((0.026, r * 2, 0.03), (x, y, z + 0.035), PLANK, linear(TRIM))
    p.o.box((r * 2, 0.026, 0.03), (x, y, z + 0.035), PLANK, linear(TRIM))


# ---- signs, awnings ---------------------------------------------------------

def sign(p, rng, at, kind, lod=0):
    """Hanging shop sign on an iron bracket sticking out of a wall (+Z)."""
    x, y, z = at
    iron = linear(IRON)
    p.o.tube([(x, y, z), (x, y + 0.02, z + 0.3), (x, y, z + 0.56)], 0.016, METAL, iron, 5)
    if lod == 0:
        curl = [(x, y - 0.3 + 0.0, z + 0.01), (x, y - 0.17, z + 0.2), (x, y - 0.02, z + 0.3), (x, y - 0.06, z + 0.37),
                (x, y - 0.11, z + 0.33)]
        p.o.tube(curl, 0.01, METAL, iron, 4)
        for dz in (0.2, 0.48):
            p.o.tube([(x, y, z + dz), (x, y - 0.1, z + dz)], 0.006, METAL, iron, 3)
    # an enamelled shade on a goose neck lights the board
    neck = [(x, y + 0.02, z + 0.02), (x, y + 0.14, z + 0.12), (x, y + 0.17, z + 0.26), (x, y + 0.11, z + 0.34)]
    p.o.tube(neck, 0.009, METAL, iron, 6 if lod == 0 else 3)
    p.o.lathe([(0.075, 0.0), (0.055, 0.03), (0.018, 0.05), (0.001, 0.055)], (x, y + 0.065, z + 0.34), METAL,
              linear("#2f4a42"), 14 if lod == 0 else 4)
    p.o.ball((x, y + 0.068, z + 0.34), (0.022, 0.018, 0.022), GLOW, linear("#ffd9a0"), 4, 8 if lod == 0 else 4)
    p.glows.append((np.array([x, y + 0.06, z + 0.34]), 0.3))
    p.lamps.append((np.array([x, y + 0.02, z + 0.36]), 1.3, 0.5))
    c = np.array([x, y - 0.27, z + 0.34])
    p.o.box((0.055, 0.34, 0.42), c, PLANK, linear("#e2b987"), 0.025 if lod == 0 else 0)
    if lod:
        return
    for s in (-1, 1):
        f = c + [s * 0.035, 0, 0]
        if kind == "bread":
            p.o.ball(f, (0.02, 0.075, 0.14), FLAT, linear("#c5823f"))
            for k in (-1, 0, 1):
                p.o.ball(f + [s * 0.012, 0.02, k * 0.06], (0.012, 0.04, 0.012), FLAT, linear("#f0c27a"))
        elif kind == "fish":
            p.o.ball(f + [0, 0, 0.02], (0.02, 0.075, 0.12), FLAT, linear("#4f9fb0"))
            p.o.ball(f + [0, 0, -0.12], (0.014, 0.07, 0.045), FLAT, linear("#3f8292"))
            p.o.ball(f + [s * 0.018, 0.015, 0.08], (0.008, 0.013, 0.013), FLAT, linear("#20202c"))
        elif kind == "cup":
            p.o.box((0.02, 0.1, 0.13), f + [0, -0.03, 0], FLAT, linear("#c8574a"), 0.008)
            p.o.tube([f + [0, 0.0, 0.065], f + [0, -0.02, 0.11], f + [0, -0.06, 0.065]], 0.01, FLAT, linear("#c8574a"), 4)
            for k in (-0.03, 0.03):
                p.o.tube([f + [0, 0.04, k], f + [0, 0.08, k + 0.02], f + [0, 0.12, k]], 0.007, FLAT, linear("#f4eee0"), 4)
        elif kind == "flower":
            for k in range(6):
                a = k * math.tau / 6
                p.o.ball(f + [0, math.sin(a) * 0.07, math.cos(a) * 0.07], (0.015, 0.045, 0.045), FLAT, linear("#e87ba0"))
            p.o.ball(f + [s * 0.012, 0, 0], (0.015, 0.04, 0.04), FLAT, linear("#f4c542"))
        else:  # moon
            arc = [f + [0, math.sin(a) * 0.1, math.cos(a) * 0.1] for a in np.linspace(0.7, 5.4, 10)]
            p.o.tube(arc, [0.006, 0.018, 0.026, 0.03, 0.032, 0.032, 0.03, 0.026, 0.018, 0.006], FLAT,
                     linear("#f4c542"), 5)


def awning(p, rng, at, width, depth, colours, lod=0):
    """Striped cloth canopy; `at` is the middle of its top edge."""
    x, y, z = at
    n = max(3, int(width / 0.24))
    w = width / n
    low = y - depth * 0.42
    for i in range(n):
        col = linear(colours[i % 2])
        a, b = x - width / 2 + i * w, x - width / 2 + (i + 1) * w
        mid = z + depth * 0.55
        my = y - depth * 0.15
        p.f.quad((a, my, mid), (b, my, mid), (b, y, z), (a, y, z), FLAT, col, uv=cell(CLOTH))
        p.f.quad((a, low, z + depth), (b, low, z + depth), (b, my, mid), (a, my, mid), FLAT, col, uv=cell(CLOTH),
                 sway=(0.04, 0.0))
        # Scalloped valance.
        cx = (a + b) / 2
        arc = [(a, low - 0.07), (a + w * 0.22, low - 0.125), (cx, low - 0.145), (b - w * 0.22, low - 0.125),
               (b, low - 0.07)]
        pts = [(a, low)] + arc + [(b, low)]
        for q, r in zip(pts[1:], pts[2:]):
            v = np.array([(pts[0][0], pts[0][1], z + depth), (q[0], q[1], z + depth), (r[0], r[1], z + depth)])
            u = cell(CLOTH)
            p.f.add(v, (0, 0.3, 1), (1, 0, 0), [((u[0] + u[2]) / 2, (u[1] + u[3]) / 2)] * 3, col, FLAT,
                    [(0, 1, 2)], 0.03)
    if lod == 0:
        for s in (-1, 1):
            p.o.tube([(x + s * width / 2, y - 0.5, z), (x + s * width / 2, low, z + depth)], 0.014, METAL,
                     linear(IRON), 4)
        p.o.tube([(x - width / 2, low, z + depth), (x + width / 2, low, z + depth)], 0.018, PLANK, linear(WOOD), 5)


# ---- walls ------------------------------------------------------------------

def stone_course(p, rng, a, b, height, rows, depth=0.14, lod=0, colours=STONES):
    """Individual stones in running bond along the ground line a-b (outward = left
    of a to b seen from above, i.e. +Z for a left to right line)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = b - a
    length = np.linalg.norm(d)
    u = d / length
    yaw = math.atan2(-u[2], u[0])
    rh = height / rows
    if lod:
        mid = (a + b) / 2 + [0, height / 2, 0]
        p.o.box((length, height, depth * 0.8), mid, RUBBLE, linear("#d6cab6"), rot=yaw, seg=1.0, skip=("-y", "-z"))
        return
    for r in range(rows):
        x = -rng.uniform(0.0, 0.2) if r % 2 else 0.0
        while x < length - 0.04:
            w = rng.uniform(0.24, 0.46)
            lo, hi = max(0.0, x), min(length, x + w)
            x += w
            if hi - lo < 0.07:
                continue
            dep = depth * rng.uniform(0.8, 1.15)
            c = a + u * (lo + hi) / 2 + [0, rh * (r + 0.5), 0]
            p.o.box((hi - lo - 0.016, rh - 0.014, dep), c, STONE, tint(rng.choice(colours), rng), 0.028, rot=yaw,
                    skip=("-z",))


# ---- objects ----------------------------------------------------------------

def pot(p, rng, at, s=1.0, lod=0, bloom=True):
    at = np.asarray(at, float)
    col = tint(rng.choice(["#c9704c", "#d68a5c", "#8fa9b8", "#e3cfae"]), rng)
    p.o.lathe([(0.001, 0), (0.085 * s, 0), (0.125 * s, 0.19 * s), (0.14 * s, 0.19 * s), (0.14 * s, 0.225 * s),
               (0.11 * s, 0.225 * s), (0.1 * s, 0.2 * s), (0.0, 0.2 * s)], at, CLAY, col, 10 if lod == 0 else 5)
    top = at + [0, 0.19 * s, 0]
    if bloom and rng.random() < 0.7:
        flower_clump(p, rng, top, 0.3 * s, lod=lod)
    else:
        bush(p, rng, top, 0.3 * s, lod)


def barrel(p, rng, at, s=1.0, lod=0):
    at = np.asarray(at, float)
    sides = 12 if lod == 0 else 6
    prof = [(0.19, 0), (0.235, 0.15), (0.245, 0.27), (0.235, 0.39), (0.19, 0.54)]
    p.o.lathe([(r * s, y * s) for r, y in prof], at, PLANK, tint("#c89466", rng), sides)
    p.o.lathe([(0.19 * s, 0.515 * s), (0.001, 0.515 * s)], at, PLANK, tint("#d7a87a", rng), sides)
    if lod == 0:
        for y, r in ((0.07, 0.217), (0.19, 0.245), (0.45, 0.228)):
            p.o.lathe([(r * s, (y - 0.018) * s), ((r + 0.008) * s, y * s), (r * s, (y + 0.018) * s)], at, METAL,
                      linear(IRON), sides)


def crate(p, rng, at, size=0.34, yaw=0.0, fill=None, lod=0):
    at = np.asarray(at, float)
    r = rot_y(yaw)
    h = size * 0.62
    col = tint("#d3a676", rng)
    if fill is None:
        p.o.box((size, h, size), at + [0, h / 2, 0], PLANK, col, 0.012 if lod == 0 else 0, rot=r)
    else:
        for sx, sz, dx, dz in ((0, 1, size, 0.035), (0, -1, size, 0.035), (1, 0, 0.035, size), (-1, 0, 0.035, size)):
            p.o.box((dx, h, dz), at + r @ [sx * size / 2, h / 2, sz * size / 2], PLANK, col,
                    0.008 if lod == 0 else 0, rot=r)
        n = 3 if lod == 0 else 2
        for i in range(n):
            for j in range(n):
                q = at + r @ [(i - (n - 1) / 2) * size / n * 0.9, h - 0.02 + rng.uniform(-0.015, 0.02),
                              (j - (n - 1) / 2) * size / n * 0.9]
                p.o.ball(q, size / n * 0.52, FLAT, tint(fill, rng, 0.14), 4 if lod == 0 else 2, 7 if lod == 0 else 4)
    if lod == 0:
        for sx in (-1, 1):
            for sz in (-1, 1):
                p.o.box((0.045, h + 0.012, 0.045), at + r @ [sx * size / 2, h / 2, sz * size / 2], PLANK, col * 0.72,
                        0.008, rot=r)


def sack(p, rng, at, lod=0):
    at = np.asarray(at, float)
    col = tint("#e0c99c", rng)
    p.o.ball(at + [0, 0.17, 0], (0.17, 0.2, 0.15), LINEN, col, 6 if lod == 0 else 3, 10 if lod == 0 else 5)
    p.o.lathe([(0.09, 0.32), (0.04, 0.37), (0.075, 0.44), (0.0, 0.42)], at, LINEN, col, 8)
    if lod == 0:
        p.o.lathe([(0.045, 0.355), (0.05, 0.385)], at, FLAT, linear("#a5533f"), 8)


def goods(p, rng, kind, at, width):
    """Small things on a counter."""
    x, y, z = at
    n = max(3, int(width / 0.19))
    for i in range(n):
        q = np.array([x - width / 2 + (i + 0.5) * width / n, y, z + rng.uniform(-0.04, 0.05)])
        if kind == "bread":
            shape = i % 3
            radii = [(0.085, 0.052, 0.06), (0.042, 0.035, 0.12), (0.07, 0.065, 0.07)][shape]
            p.o.ball(q + [0, radii[1] * 0.9, 0], radii, FLAT, tint(["#c98a42", "#d9a256", "#b87838"][shape], rng), 7, 12)
            for k in (-1, 0, 1):
                off = [k * 0.038, 0, 0] if shape != 1 else [0, 0, k * 0.055]
                top = q + off + [0, radii[1] * (1.93 if k == 0 else 1.8), 0]
                p.o.box((0.013, 0.008, 0.055) if shape != 1 else (0.05, 0.008, 0.013), top, FLAT, linear("#f4d49a"),
                        rot=0.5)
        elif kind == "fish":
            p.o.ball(q + [0, 0.025, 0], (0.04, 0.025, 0.11), FLAT, tint("#86b8c4", rng), 4, 8)
        elif kind == "flower":
            pot(p, rng, q, 0.55)
        elif kind == "cup":
            p.o.lathe([(0.001, 0), (0.035, 0), (0.048, 0.085), (0.04, 0.085), (0.03, 0.02)], q, CLAY,
                      tint(rng.choice(["#f1ece2", "#8fc1c4", "#e89a8a"]), rng), 10)
        else:  # jars with glowing potions
            col = rng.choice(["#8fd6c9", "#f4a6c0", "#ffd27a", "#b9a0e8"])
            p.o.lathe([(0.001, 0), (0.055, 0.01), (0.062, 0.07), (0.028, 0.115), (0.028, 0.15)], q, GLOW,
                      linear(col) * 0.6, 9)
            p.o.ball(q + [0, 0.165, 0], 0.028, PLANK, linear(WOOD), 3, 6)


def produce(p, rng, what, q, s=1.0):
    """One fruit or vegetable resting on `q`, with its stalk or leaves."""
    q = np.asarray(q, float)
    a = rng.uniform(0, math.tau)
    d = np.array([math.cos(a), 0.0, math.sin(a)])
    stalk_ = linear("#6b5a3c")
    if what in ("apple", "tomato", "plum"):
        r = {"apple": 0.043, "tomato": 0.038, "plum": 0.03}[what] * s
        col = rng.choice({"apple": ["#e2574c", "#c9423c", "#e8a23c", "#b8cc4a"], "tomato": ["#e8483a", "#f06a3a"],
                          "plum": ["#7a4a8a", "#5f4a86"]}[what])
        p.o.ball(q + [0, r * 0.9, 0], (r, r * 0.92, r), FLAT, tint(col, rng, 0.1), 4, 7)
        p.o.tube([q + [0, r * 1.7, 0], q + d * 0.012 + [0, r * 2.25, 0]], 0.0045, FLAT, stalk_, 3)
    elif what == "pear":
        p.o.lathe([(0.001, 0), (0.036, 0.012), (0.041, 0.035), (0.022, 0.068), (0.016, 0.085), (0.001, 0.092)], q, FLAT,
                  tint("#c9cc4f", rng, 0.12), 7)
        p.o.tube([q + [0, 0.088, 0], q + d * 0.014 + [0, 0.112, 0]], 0.0045, FLAT, stalk_, 3)
    elif what == "carrot":
        tip, head = q + d * 0.085 + [0, 0.018, 0], q - d * 0.06 + [0, 0.028, 0]
        p.o.tube([head, (head + tip) / 2, tip], [0.027, 0.018, 0.003], FLAT, tint("#e8833a", rng, 0.1), 6)
        for k in (-1, 0, 1):
            e = head - d * 0.075 + np.array([-d[2], 0, d[0]]) * k * 0.028 + [0, 0.028, 0]
            p.o.tube([head, e], [0.007, 0.002], FLAT, linear("#6f9d4c"), 3)
    elif what == "leek":
        b = q + [0, 0.02, 0]
        p.o.tube([b - d * 0.11, b + d * 0.02], 0.019, FLAT, linear("#e9ecd0"), 6)
        p.o.tube([b + d * 0.02, b + d * 0.14 + [0, 0.03, 0]], [0.019, 0.006], FLAT, linear("#5f8a44"), 5)
    elif what == "cabbage":
        r = 0.062 * s
        p.o.ball(q + [0, r * 0.85, 0], (r, r * 0.88, r), FLAT, tint("#a9cf8a", rng), 5, 9)
        for k in range(5):
            b = a + k * math.tau / 5
            p.o.ball(q + [math.cos(b) * r * 0.72, r * 0.6, math.sin(b) * r * 0.72], (r * 0.55, r * 0.62, r * 0.55),
                     FLAT, tint("#7fae62", rng), 3, 6)
    elif what in ("pumpkin", "melon"):
        r = (0.085 if what == "pumpkin" else 0.072) * s
        ribs = 8
        for k in range(ribs):
            b = k * math.tau / ribs
            col = ("#e88a2e", "#f0a040") if what == "pumpkin" else ("#8fae4a", "#d9d070")
            p.o.ball(q + [math.cos(b) * r * 0.3, r * 0.72, math.sin(b) * r * 0.3], (r * 0.7, r * 0.72, r * 0.7), FLAT,
                     linear(col[k % 2]), 4, 6)
        p.o.tube([q + [0, r * 1.35, 0], q + d * 0.015 + [0, r * 1.75, 0]], [0.012, 0.007], FLAT, stalk_, 4)
    elif what == "grapes":
        col = rng.choice(["#6d4a8c", "#a9c25a"])
        for k in range(16):
            row = k // 5
            off = d * (row * 0.026 - 0.04) + np.array([-d[2], 0, d[0]]) * ((k % 5) - 2) * 0.021 * (1 - row * 0.22)
            p.o.ball(q + off + [0, 0.018 + (0.016 if k % 2 else 0), 0], 0.017, FLAT, tint(col, rng, 0.15), 3, 5)
        p.o.tube([q - d * 0.045 + [0, 0.02, 0], q - d * 0.085 + [0, 0.05, 0]], 0.004, FLAT, stalk_, 3)


def tray(p, rng, at, w, depth, what, lod=0):
    """A shallow crate of one kind of produce, heaped."""
    x, y, z = at
    col = tint("#c89a6c", rng)
    for dx, dz, sx, sz in ((0, 1, w, 0.025), (0, -1, w, 0.025), (1, 0, 0.025, depth), (-1, 0, 0.025, depth)):
        p.o.box((sx, 0.075, sz), (x + dx * w / 2, y + 0.037, z + dz * depth / 2), PLANK, col, 0.006 if lod == 0 else 0)
    if lod:
        c = {"apple": "#d9533f", "pear": "#c9cc4f", "grapes": "#7a5a8c", "carrot": "#e8833a", "cabbage": "#8fbf6a",
             "pumpkin": "#e8902e", "tomato": "#e8483a", "leek": "#9cbb7e", "plum": "#6f4a86", "melon": "#a9be55"}[what]
        p.o.ball((x, y + 0.05, z), (w * 0.45, 0.07, depth * 0.45), FLAT, linear(c), 2, 6)
        return
    p.o.box((w, 0.02, depth), (x, y + 0.012, z), PLANK, col * 0.7)
    big = {"cabbage": 0.125, "pumpkin": 0.15, "melon": 0.14, "grapes": 0.13, "carrot": 0.085, "leek": 0.09}.get(what, 0.083)
    for level in range(2):
        nx = max(1, int((w - 0.05) / big) - level)
        nz = max(1, int((depth - 0.05) / big) - level)
        for i in range(nx):
            for k in range(nz):
                q = (x + (i - (nx - 1) / 2) * (w - 0.06) / max(nx, 1) + rng.uniform(-0.012, 0.012),
                     y + 0.022 + level * big * 0.55,
                     z + (k - (nz - 1) / 2) * (depth - 0.06) / max(nz, 1) + rng.uniform(-0.012, 0.012))
                produce(p, rng, what, q, rng.uniform(0.9, 1.08))


def vial(p, rng, at, shape, lod=0):
    """A corked glass bottle: coloured liquor under a clear shoulder."""
    at = np.asarray(at, float)
    col = linear(rng.choice(["#8fd6c9", "#f4a6c0", "#ffd27a", "#b9a0e8", "#9fdc8a", "#8fc4f0"]))
    r, h = [(0.058, 0.13), (0.036, 0.19), (0.072, 0.11), (0.044, 0.15)][shape]
    sides = 9 if lod == 0 else 5
    p.o.lathe([(0.001, 0), (r * 0.85, 0.006), (r, h * 0.3), (r * 0.93, h * 0.52)], at, GLOW, col * 0.55, sides)
    p.o.lathe([(r * 0.93, h * 0.52), (r * 0.3, h * 0.76), (r * 0.27, h), (r * 0.36, h * 1.03)], at, GLASS,
              np.minimum(col * 0.5 + 0.25, 1.0), sides)
    p.o.lathe([(r * 0.3, h), (r * 0.34, h + 0.032), (0.001, h + 0.036)], at, PLANK, linear("#a9825c"), 6)
    if lod == 0:
        p.o.tube([at + [r * 0.28, h * 0.8, 0], at + [r * 0.7, h * 0.55, r * 0.5]], 0.003, FLAT, linear("#8a7358"), 3)
        p.o.box((0.034, 0.024, 0.004), at + [r * 0.72, h * 0.5, r * 0.56], LINEN, linear("#f1e2c0"))


def open_sack(p, rng, at, what, lod=0):
    """Burlap bag standing open, its rim rolled down, heaped with goods."""
    at = np.asarray(at, float)
    col = tint("#b89a68", rng)
    p.o.lathe([(0.001, 0), (0.13, 0.012), (0.165, 0.08), (0.15, 0.19), (0.125, 0.25), (0.14, 0.27)], at, LINEN, col,
              11 if lod == 0 else 6)
    p.o.lathe([(0.14, 0.27), (0.158, 0.285), (0.143, 0.303), (0.122, 0.29), (0.11, 0.25)], at, LINEN, col * 1.18,
              11 if lod == 0 else 6)
    fill = {"potato": "#c29a62", "onion": "#d9a050", "flour": "#efe6d0", "nut": "#8d5f3c"}[what]
    p.o.lathe([(0.122, 0.255), (0.07, 0.29), (0.001, 0.3)], at, FLAT, linear(fill), 9)
    if lod == 0 and what != "flour":
        for _ in range(11):
            a, r = rng.uniform(0, math.tau), math.sqrt(rng.random()) * 0.095
            p.o.ball(at + [math.cos(a) * r, 0.295 - r * 0.25, math.sin(a) * r], (0.034, 0.027, 0.03), FLAT,
                     tint(fill, rng, 0.18), 3, 6)


def bunch(p, rng, top, kind):
    """Onions, garlic or herbs hanging by their string from `top`."""
    top = np.asarray(top, float)
    p.o.tube([top + [0, 0.03, 0], top - [0, 0.2, 0]], 0.005, FLAT, linear("#8a7358"), 3)
    for k in range(7):
        q = top + [rng.uniform(-0.03, 0.03), -0.07 - k * 0.024, rng.uniform(-0.025, 0.025)]
        if kind == "herbs":
            p.o.tube([top - [0, 0.04, 0], q - [0, 0.07, 0]], [0.004, 0.017], FLAT,
                     linear(rng.choice(["#7d9a58", "#a08fc0", "#9aa860"])), 7)
        else:
            p.o.ball(q, (0.028, 0.032, 0.028), FLAT, linear("#d9a050" if kind == "onion" else "#eee3d0"), 5, 9)


def stall_sign(p, rng, kind):
    """A painted board on two cords under the awning rod, with its emblem."""
    c = np.array([0.56, 1.46, 0.57])
    for dx in (-0.14, 0.14):
        p.o.tube([(c[0] + dx, 1.68, 0.55), (c[0] + dx, c[1] + 0.07, c[2])], 0.005, FLAT, linear("#8a7358"), 3)
    p.o.box((0.38, 0.17, 0.035), c, PLANK, linear("#e2b987"), 0.02)
    f = c + [0, 0, 0.028]
    if kind == "fruit":
        for dx, col in ((-0.07, "#d9453c"), (0.07, "#e8a23c")):
            p.o.ball(f + [dx, -0.008, 0], (0.045, 0.043, 0.012), FLAT, linear(col), 4, 9)
        p.o.ball(f + [0.01, 0.042, 0], (0.035, 0.014, 0.008), FLAT, linear("#6f9d4c"), 3, 6)
    elif kind == "veg":
        p.o.tube([f + [-0.11, -0.02, 0], f + [0.06, 0.012, 0]], [0.004, 0.034], FLAT, linear("#e8833a"), 6)
        for dy in (-0.01, 0.025, 0.055):
            p.o.tube([f + [0.06, 0.012, 0], f + [0.13, dy, 0]], [0.012, 0.003], FLAT, linear("#5f8a44"), 3)
    else:
        p.o.ball(f + [0, -0.018, 0], (0.05, 0.048, 0.012), FLAT, linear("#8a78b8"), 4, 9)
        p.o.box((0.028, 0.045, 0.014), f + [0, 0.04, 0], FLAT, linear("#8fd6c9"), 0.005)


def stall(seed, colours, kind, lod=0):
    rng = random.Random(seed)
    p = Piece()
    wood = linear(WOOD)
    for sx in (-0.85, 0.85):
        for sz, h in ((-0.45, 2.04), (0.42, 1.72)):
            p.o.tube([(sx, 0, sz), (sx, h, sz)], 0.04, PLANK, wood, 7 if lod == 0 else 4)
    p.o.box((1.82, 0.09, 0.78), (0, 0.6, 0.1), PLANK, wood * 1.15, 0.018 if lod == 0 else 0)
    for i in range(9 if lod == 0 else 1):
        n = 9 if lod == 0 else 1
        p.o.box((1.7 / n - 0.014, 0.52, 0.04), (-0.85 + (i + 0.5) * 1.7 / n, 0.29, 0.44), PLANK,
                wood * rng.uniform(0.8, 1.05), 0.008 if lod == 0 else 0)
    q = Piece()
    awning(q, rng, (0, 2.12, -0.5), 2.0, 1.05, colours, lod)
    p.stamp(q)
    for sx in (-0.85, 0.85):
        p.o.tube([(sx, 1.69, 0.42), (sx * 1.14, 1.68, 0.55)], 0.022, PLANK, wood, 4)
    top = 0.645
    if kind == "potion":
        for i in range(9 if lod == 0 else 5):
            x = -0.8 + i * (0.2 if lod == 0 else 0.4)
            vial(p, rng, (x, top, 0.3 + rng.uniform(-0.04, 0.05)), rng.randrange(4), lod)
        p.o.box((1.1, 0.12, 0.2), (-0.25, top + 0.06, 0.02), PLANK, wood * 0.9, 0.012 if lod == 0 else 0)
        for i in range(6 if lod == 0 else 3):
            vial(p, rng, (-0.72 + i * (0.19 if lod == 0 else 0.38), top + 0.12, 0.02), rng.randrange(4), lod)
        tray(p, rng, (0.62, top, 0.03), 0.42, 0.34, "plum", lod)
        heap = [("nut", "#8d5f3c"), ("flour", "#efe6d0")]
    else:
        kinds = ["apple", "pear", "grapes"] if kind == "fruit" else ["carrot", "cabbage", "tomato"]
        for i, what in enumerate(kinds):
            tray(p, rng, (-0.59 + i * 0.59, top, 0.2), 0.54, 0.48, what, lod)
        heap = [("nut", ""), ("potato", "")] if kind == "fruit" else [("potato", ""), ("onion", "")]
    # spare stock: around the stall, never in a tidy row
    open_sack(p, rng, (1.12, 0, 0.44), heap[0][0], lod)
    open_sack(p, rng, (-1.2, 0, -0.12), heap[1][0], lod)
    barrel(p, rng, (1.17, 0, -0.12), 0.95, lod)
    crate(p, rng, (-1.15, 0, 0.36), 0.4, 0.45, None, lod)
    tray(p, rng, (-1.17, 0.25, 0.36), 0.34, 0.3, {"fruit": "melon", "veg": "pumpkin", "potion": "grapes"}[kind], lod)
    if kind == "potion":
        for i in range(3):
            vial(p, rng, (1.1 + 0.07 * i, 0.515, -0.18 + 0.08 * (i % 2)), rng.randrange(4), lod)
    else:
        big = "pumpkin" if kind == "veg" else "melon"
        produce(p, rng, big, (-0.62, 0, 0.62), 1.2)
        produce(p, rng, big, (-0.43, 0, 0.66), 0.85)
    stall_sign(p, rng, kind)
    if lod == 0:
        for k, x in enumerate((-0.62, -0.46, -0.28)):
            bunch(p, rng, (x - 0.14, 1.66, 0.54), {"fruit": "garlic", "veg": "onion", "potion": "herbs"}[kind])
        for dx, dz in ((-0.3, 0.74), (0.14, 0.66), (0.24, 0.8), (0.82, 0.78)):  # fallen off the counter
            produce(p, rng, {"fruit": "apple", "veg": "tomato", "potion": "plum"}[kind], (dx, 0, dz))
        # balance with its two pans, a price slate, coins
        p.o.tube([(0.86, top, -0.1), (0.86, top + 0.2, -0.1)], 0.012, METAL, linear("#c9a45a"), 6)
        p.o.tube([(0.73, top + 0.2, -0.1), (0.99, top + 0.19, -0.1)], 0.008, METAL, linear("#c9a45a"), 4)
        for x, yy in ((0.73, 0.13), (0.99, 0.12)):
            p.o.tube([(x, top + 0.2, -0.1), (x, top + yy, -0.1)], 0.003, METAL, linear(IRON), 3)
            p.o.lathe([(0.001, 0), (0.06, 0.005), (0.07, 0.022)], (x, top + yy - 0.004, -0.1), METAL, linear("#c9a45a"), 10)
        p.o.box((0.16, 0.11, 0.015), (-0.86, top + 0.056, 0.45), PLANK, linear("#453b4a"), 0.004, rot=0.15)
        for k in range(3):
            p.o.box((0.09 - k * 0.015, 0.007, 0.003), (-0.86, top + 0.082 - k * 0.024, 0.461), FLAT, linear("#f1ece2"),
                    rot=0.15)
        for k in range(5):
            p.o.lathe([(0.001, 0.0), (0.017, 0.002), (0.001, 0.006)], (0.3 + k * 0.024, top + 0.001 * k, 0.46), METAL,
                      linear("#e8c068"), 7)
    lantern(p, (0.87, 1.66, 0.55), lod)
    return p


def bench(p, rng, at, yaw, lod=0):
    """Public garden bench: painted slats on two cast iron ends."""
    r, at = rot_y(yaw), np.asarray(at, float)
    wood, iron = linear("#4d6b55"), linear("#2f3a38")
    slats = [(0.39, z, 0.0) for z in (-0.105, -0.035, 0.035, 0.105)]
    slats += [(0.5, -0.175, -0.16), (0.575, -0.19, -0.2), (0.65, -0.207, -0.24)]
    if lod:
        slats = [(0.39, 0.0, 0.0), (0.575, -0.19, -0.2)]
    for k, (y, z, tilt) in enumerate(slats):
        deep = (0.06 if y < 0.45 else 0.022) if lod == 0 else (0.28 if y < 0.45 else 0.03)
        high = (0.022 if y < 0.45 else 0.06) if lod == 0 else (0.03 if y < 0.45 else 0.21)
        p.o.box((1.2, high, deep), at + r @ [0, y, z], PLANK, wood * rng.uniform(0.88, 1.08),
                0.008 if lod == 0 else 0, rot=r @ rot_x(tilt))
    for s in (-1, 1):
        def path(points, radius, sides=8):
            p.o.tube([at + r @ [s * 0.52, y, z] for z, y in points], radius, METAL, iron, sides if lod == 0 else 3)
        path([(0.15, 0.0), (0.11, 0.14), (0.12, 0.3), (0.13, 0.37)], 0.018)
        path([(-0.2, 0.0), (-0.14, 0.18), (-0.15, 0.37), (-0.2, 0.52), (-0.235, 0.69)], 0.018)
        if lod == 0:
            path([(-0.15, 0.37), (0.13, 0.37)], 0.015)
            path([(0.13, 0.37), (0.14, 0.49), (0.06, 0.53), (-0.08, 0.51), (-0.19, 0.52)], 0.016)
            path([(0.11, 0.14), (0.03, 0.2), (-0.07, 0.2), (-0.14, 0.14)], 0.008, 6)
            for z in (0.15, -0.2):
                p.o.ball(at + r @ [s * 0.52, 0.012, z], (0.032, 0.014, 0.032), METAL, iron, 4, 10)


def tea_table(p, rng, at, lod=0):
    at = np.asarray(at, float)
    p.o.lathe([(0.16, 0), (0.03, 0.04), (0.03, 0.4), (0.34, 0.42), (0.34, 0.455), (0.001, 0.455)], at, PLANK,
              linear("#c89a70"), 14 if lod == 0 else 7)
    p.o.ball(at + [0.05, 0.53, 0], (0.085, 0.07, 0.085), CLAY, linear("#7fb7b0"), 6, 10)
    p.o.tube([at + [0.12, 0.52, 0], at + [0.18, 0.54, 0], at + [0.2, 0.6, 0]], [0.022, 0.016, 0.01], CLAY,
             linear("#7fb7b0"), 5)
    p.o.ball(at + [0.05, 0.61, 0], 0.022, CLAY, linear("#e8c068"), 3, 6)
    for dx, dz in ((-0.17, 0.08), (-0.06, -0.19)):
        p.o.lathe([(0.001, 0), (0.028, 0), (0.042, 0.06), (0.034, 0.06), (0.025, 0.015)], at + [dx, 0.457, dz], CLAY,
                  linear("#f1ece2"), 8)
    for a in (0.6, 2.9, 4.7):
        q = at + [math.cos(a) * 0.55, 0, math.sin(a) * 0.55]
        p.o.lathe([(0.1, 0), (0.08, 0.2), (0.15, 0.22), (0.15, 0.26), (0.001, 0.27)], q, PLANK, linear("#b07f58"),
                  10 if lod == 0 else 6)


def clutter(p, rng, at, yaw, lod=0):
    """A corner of everyday things."""
    r, at = rot_y(yaw), np.asarray(at, float)
    barrel(p, rng, at + r @ [-0.3, 0, 0], rng.uniform(0.9, 1.1), lod)
    crate(p, rng, at + r @ [0.22, 0, -0.03], 0.36, yaw + rng.uniform(-0.3, 0.3), None, lod)
    crate(p, rng, at + r @ [0.22, 0.225, -0.03], 0.28, yaw + rng.uniform(-0.5, 0.5), rng.choice(FRUITS), lod)
    pot(p, rng, at + r @ [0.05, 0, 0.32], 0.9, lod)
    if rng.random() < 0.6:
        sack(p, rng, at + r @ [0.56, 0, 0.12], lod)
    if lod == 0:  # broom leaning
        a, b = at + r @ [-0.68, 0.02, 0.12], at + r @ [-0.62, 1.05, -0.1]
        p.o.tube([a + (b - a) * 0.2, b], 0.016, PLANK, linear(WOOD), 5)
        p.o.tube([a, a + (b - a) * 0.25], [0.09, 0.025], LINEN, linear("#e3b95e"), 9)


def rope(p, a, b, sag, radius=0.009, n=12, colour="#8a7358"):
    a, b = np.asarray(a, float), np.asarray(b, float)
    pts = [a + (b - a) * t - [0, sag * 4 * t * (1 - t), 0] for t in np.linspace(0, 1, n)]
    p.o.tube(pts, radius, FLAT, linear(colour), 3)
    return lambda t: a + (b - a) * t - [0, sag * 4 * t * (1 - t), 0]


def laundry(p, rng, a, b, lod=0):
    at = rope(p, a, b, 0.18)
    d = np.asarray(b, float) - np.asarray(a, float)
    yaw = math.atan2(-d[2], d[0])
    n = int(np.linalg.norm(d) / 0.5)
    for i in range(1, n):
        q = at(i / n)
        kind = rng.choice([SHIRT, SHIRT, PANTS, SOCK, CLOTH])
        s = {SHIRT: 0.46, PANTS: 0.44, SOCK: 0.22, CLOTH: 0.48}[kind]
        col = linear(rng.choice(["#f4eee0", "#e58a7a", "#7fb0d0", "#f2cc6a", "#a8cf9a", "#c9a8dc"]))
        r = rot_y(yaw)
        w = r @ [s / 2, 0, 0]
        low = q - [0, s if kind != CLOTH else 0.34, 0]
        p.f.quad(low - w, low + w, q + w, q - w, FLAT, col, seg=0.25, uv=cell(kind), sway=(0.22, 0.0))
        for s2 in (-0.6, 0.6):
            p.o.box((0.022, 0.06, 0.03), q + w * s2, PLANK, linear(WOOD), rot=yaw)


def bunting(p, rng, a, b, lod=0):
    at = rope(p, a, b, 0.25)
    d = np.asarray(b, float) - np.asarray(a, float)
    u = d / np.linalg.norm(d)
    n = int(np.linalg.norm(d) / 0.27)
    cols = ["#e8705f", "#f4c653", "#5fb3a8", "#f1ece2", "#c98bc0"]
    uv = cell(CLOTH)
    mid = [((uv[0] + uv[2]) / 2, (uv[1] + uv[3]) / 2)] * 3
    for i in range(n):
        q0, q1 = at((i + 0.12) / n), at((i + 0.88) / n)
        tip = (q0 + q1) / 2 - [0, 0.21, 0]
        p.f.add([q0, q1, tip], np.cross(u, [0, 1, 0]), u, mid, linear(cols[i % 5]), FLAT, [(0, 1, 2)], 0.05)


def lantern_string(p, rng, a, b, lod=0):
    at = rope(p, a, b, 0.32, 0.008)
    n = max(3, int(np.linalg.norm(np.asarray(b) - a) / 0.7))
    for i in range(1, n):
        q = at(i / n)
        paper_lantern(p, q - [0, 0.14, 0], ["#ffd98a", "#ffab80", "#ffc0d2", "#bfe8d8"][i % 4], 0.085,
                      light=i % 2 == 1, lod=lod)


def fence(p, rng, a, b, lod=0):
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = b - a
    length = np.linalg.norm(d)
    u = d / length
    yaw = math.atan2(-u[2], u[0])
    n = max(1, int(length / (0.15 if lod == 0 else 0.3)))
    col = linear("#efe2c8")
    for i in range(n + 1):
        q = a + u * length * i / n
        h = 0.46 + rng.uniform(-0.025, 0.025)
        shade = col * rng.uniform(0.85, 1.05)
        p.o.box((0.065, h, 0.028), q + [0, h / 2, 0], PLANK, shade, 0.01 if lod == 0 else 0, rot=yaw)
        if lod == 0:  # pointed head
            side = u * 0.0325
            face = np.array([-u[2], 0.0, u[0]]) * 0.012
            for f in (face, -face):
                p.o.tri(q - side + f + [0, h, 0], q + side + f + [0, h, 0], q + [0, h + 0.05, 0], PLANK, shade)
    for y in (0.14, 0.33):
        p.o.box((length, 0.04, 0.025), (a + b) / 2 + [0, y, 0] - np.cross(u, [0, 1, 0]) * 0.025, PLANK, col * 0.75,
                rot=yaw)


def well(seed, roof="#4f8f8a", lod=0):
    rng = random.Random(seed)
    p = Piece()
    for row in range(3 if lod == 0 else 1):
        n = 14 if lod == 0 else 8
        rh = 0.17 if lod == 0 else 0.5
        for i in range(n):
            a = (i + 0.5 * (row % 2)) * math.tau / n
            p.o.box((0.56 * math.tau / n * rng.uniform(0.93, 1.04), rh - 0.012, 0.18), (math.sin(a) * 0.56, rh * (row + 0.5), math.cos(a) * 0.56),
                    STONE, tint(rng.choice(STONES), rng), 0.035 if lod == 0 else 0, rot=a)
    p.o.lathe([(0.65, 0.52), (0.685, 0.545), (0.67, 0.575), (0.63, 0.585), (0.49, 0.585), (0.465, 0.565),
               (0.46, 0.53)], (0, 0, 0), STONE, linear("#cabfae"), 28 if lod == 0 else 8)
    p.o.lathe([(0.46, 0.53), (0.46, 0.22)], (0, 0, 0), STONE, linear("#4a463f"), 28 if lod == 0 else 8)
    p.o.lathe([(0.46, 0.34), (0.001, 0.34)], (0, 0, 0), GLASS, linear("#15232a"), 28 if lod == 0 else 8)
    for s in (-1, 1):
        p.o.box((0.1, 1.2, 0.1), (s * 0.6, 1.1, 0), PLANK, linear(BEAM), 0.02 if lod == 0 else 0)
    p.o.tube([(-0.62, 1.38, 0), (0.62, 1.38, 0)], 0.035, PLANK, linear(WOOD), 7)
    p.o.tube([(0.12, 1.38, 0), (0.12, 0.85, 0)], 0.007, FLAT, linear("#8a7358"), 3)
    p.o.lathe([(0.001, 0), (0.09, 0), (0.115, 0.17), (0.1, 0.17), (0.085, 0.03)], (0.12, 0.68, 0), PLANK,
              linear("#b98a62"), 10)
    for s in (-1, 1):
        p.o.box((0.1, 0.34, 0.1), (s * 0.6, 1.8, 0), PLANK, linear(BEAM))
        p.o.box((0.09, 0.08, 1.2), (s * 0.6, 1.7, 0), PLANK, linear(BEAM))
    p.o.tube([(0.03, 0.84, 0), (0.12, 0.93, 0), (0.21, 0.84, 0)], 0.008, METAL, linear(IRON), 4)
    if lod == 0:  # winding handle
        p.o.tube([(0.62, 1.38, 0), (0.7, 1.38, 0), (0.7, 1.22, 0), (0.8, 1.22, 0)], 0.012, METAL, linear(IRON), 8)
        p.o.tube([(0.74, 1.22, 0), (0.83, 1.22, 0)], 0.022, PLANK, linear(WOOD), 10)
    q = Piece()
    gable_roof(q, rng, 1.35, 0.8, 1.68, 0.48, roof, lod, over=0.16)
    p.stamp(q, (0, 0, 0), math.pi / 2)
    lantern(p, (-0.35, 1.34, 0.05), lod)
    return p


def bird(p, rng, at, yaw, colour="#8fb6d6"):
    r, at = rot_y(yaw), np.asarray(at, float)
    c = linear(colour)
    p.o.ball(at + [0, 0.07, 0], (0.07, 0.07, 0.075), FLAT, c, 5, 8)
    p.o.ball(at + r @ [0, 0.13, 0.05], 0.05, FLAT, c * 1.15, 5, 8)
    p.o.ball(at + r @ [0, 0.125, 0.1], (0.013, 0.012, 0.028), FLAT, linear("#f2a93b"), 3, 6)
    p.o.ball(at + r @ [0, 0.09, -0.09], (0.028, 0.012, 0.06), FLAT, c * 0.7, 3, 6)
    for s in (-1, 1):
        p.o.ball(at + r @ [s * 0.03, 0.145, 0.085], 0.009, FLAT, linear("#171326"), 3, 5)


def mushroom(p, rng, at, s, lod=0):
    at = np.asarray(at, float)
    p.o.lathe([(0.035 * s, 0), (0.022 * s, 0.09 * s)], at, FLAT, linear("#f1e6d2"), 7)
    p.o.lathe([(0.1 * s, 0.085 * s), (0.078 * s, 0.135 * s), (0.04 * s, 0.165 * s), (0.001, 0.175 * s)], at, FLAT,
              linear(rng.choice(["#e2574c", "#e8833a", "#b86f9e"])), 9)
    p.o.lathe([(0.001, 0.09 * s), (0.1 * s, 0.085 * s)], at, FLAT, linear("#e8d8bc"), 9)
    if lod == 0:
        for k in range(4):
            a = k * 1.7
            p.o.ball(at + [math.cos(a) * 0.055 * s, 0.145 * s, math.sin(a) * 0.055 * s],
                     (0.015 * s, 0.008 * s, 0.015 * s), FLAT, linear("#fff6e4"), 2, 5)


def cat(p, rng, at, yaw, colour):
    """A loaf shaped cat, tail curled round, eyes shut."""
    r, at = rot_y(yaw), np.asarray(at, float)
    c = linear(colour)
    for dz in (-0.06, 0.05):  # haunches and chest
        p.o.ball(at + r @ [0, 0.085 if dz < 0 else 0.09, dz], (0.115, 0.095 if dz < 0 else 0.085, 0.11), FLAT, c, 7, 11)
    head = at + r @ [0, 0.16, 0.15]
    p.o.ball(head, (0.085, 0.072, 0.07), FLAT, c * 1.06, 7, 11)
    for s in (-1, 1):
        p.o.lathe([(0.03, 0), (0.0, 0.055)], head + r @ [s * 0.048, 0.05, 0], FLAT, c * 0.9, 6)
        p.o.box((0.028, 0.006, 0.006), head + r @ [s * 0.03, 0.008, 0.069], FLAT, linear("#3a2a36"), rot=yaw)
    p.o.ball(head + r @ [0, -0.02, 0.07], (0.011, 0.008, 0.008), FLAT, linear("#e89aa6"), 3, 6)
    tail = [at + r @ v for v in ([0, 0.05, -0.16], [0.13, 0.035, -0.12], [0.16, 0.03, 0.04], [0.09, 0.03, 0.16])]
    p.o.tube(tail, [0.033, 0.03, 0.027, 0.018], FLAT, c * 0.85, 7)


def tower(seed, lod=0):
    """The village landmark: a slim bell turret with a lit clock and a tall cone roof."""
    rng = random.Random(seed)
    p = Piece()
    sides = 16 if lod == 0 else 8
    p.o.lathe([(1.02, 0), (0.94, 0.5), (0.86, 0.55)], (0, 0, 0), RUBBLE, linear("#d6cab6"), sides)
    p.o.lathe([(0.86, 0.5), (0.78, 4.3)], (0, 0, 0), PLASTER, linear("#f7ead2"), sides)
    for y, rad in ((0.55, 0.9), (2.5, 0.86), (4.3, 0.92)):
        p.o.lathe([(rad - 0.08, y - 0.09), (rad, y - 0.03), (rad, y + 0.05), (rad - 0.08, y + 0.1)], (0, 0, 0),
                  PLANK, linear(BEAM), sides)
    door(p, rng, 0, 0.9, "#4f7d8c", 0.66, 1.15, lod)
    q = Piece()
    round_window(q, rng, (0, 0, 0), 0.42, lod)
    p.stamp(q, (0, 3.45, 0.81))
    for a, b in (((0, 3.45), (0, 3.73)), ((0, 3.45), (0.2, 3.45))):  # clock hands
        p.o.tube([(a[0], a[1], 0.87), (b[0], b[1], 0.87)], 0.022, METAL, linear(IRON), 5)
    for yaw in (-1.1, 1.1, math.pi):
        q = Piece()
        window(q, rng, (0, 1.6, 0.83), 0.4, 0.62, None, box=lod == 0, arched=True, lit=True, lod=lod)
        p.stamp(q, (0, 0, 0), yaw)
    # Open belfry and bell.
    for k in range(8):
        a = (k + 0.5) * math.tau / 8
        p.o.box((0.12, 1.12, 0.12), (math.sin(a) * 0.74, 4.84, math.cos(a) * 0.74), PLANK, linear(BEAM),
                0.02 if lod == 0 else 0, rot=a)
    p.o.lathe([(0.3, 4.65), (0.24, 4.72), (0.17, 4.95), (0.1, 5.05), (0.0, 5.08)], (0, 0, 0), METAL,
              linear("#d9ae55"), sides)
    for yaw in (math.pi / 8, -math.pi / 8):  # yoke carrying the bell and the lamp below it
        p.o.box((1.44, 0.08, 0.08), (0, 5.12, 0), PLANK, linear(BEAM), rot=yaw)
    p.o.tube([(0, 5.14, 0), (0, 4.6, 0)], 0.018, METAL, linear(IRON), 4)
    paper_lantern(p, (0, 4.55, 0), "#ffd98a", 0.16, lod=lod)
    p.o.lathe([(1.22, 5.3), (0.86, 5.62), (0.5, 6.4), (0.2, 7.35), (0.0, 7.75)], (0, 0, 0), CLAY,
              linear("#3f7f96"), sides)
    p.o.lathe([(0.68, 5.37), (1.22, 5.3)], (0, 0, 0), PLANK, linear("#9c7456"), sides)
    p.o.lathe([(0.04, 7.7), (0.1, 7.85), (0.03, 7.98), (0.0, 8.25)], (0, 0, 0), METAL, linear("#e8c068"), 8)
    if lod == 0:
        ivy(p, rng, (-0.5, 0.0, 0.83), -0.45, 0.8, 2.6)
    return p
