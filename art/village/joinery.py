"""The inside of the walls, which is not the facade: panelling, tiles or stone at
hand height, paint or paper above, joinery round every opening, and on the free
stretches what the household works with.

A wall is drawn in its own frame: x along it, y up, +Z into the room.
No new texture: only other layers of the same sheets. Nothing here blocks feet:
the deepest piece stands 0.12 m off the wall, the hero's body stops 0.2 m off it."""

import math

import numpy as np

import kit
from kit import Piece
from mesh import CLAY, FLAG, FLAT, GLOW, LINEN, METAL, PLANK, STONE, THATCH, linear, rot_x, rot_y, rot_z

DEEP = 0.12

# household: (lining, its colour, finish of the wall above, its colour, pattern colour, what hangs)
STYLES = {
    "baker": ("tiles", "#e9dfc8", CLAY, "#d9a866", "#8a4f34", ("pans", "boards", "shelf", "herbs", "sieve")),
    "inn": ("panels", "#7a4e32", LINEN, "#a8624a", "#e3bc74", ("mugs", "plates", "keys", "coats", "shelf")),
    "miller": ("boards", "#8a6c4c", CLAY, "#cfc2a4", "#6b4a36", ("sieve", "sacks", "tools", "rope", "shelf")),
    "potion": ("panels", "#4f6a50", LINEN, "#687a8c", "#d8c890", ("herbs", "shelf", "chart", "scrolls", "herbs")),
    "tea": ("boards", "#8fb6a8", LINEN, "#e4d2b0", "#b9766a", ("cups", "plates", "shelf", "wreath", "cups")),
    "florist": ("boards", "#8ea06c", CLAY, "#eadfbc", "#6f8a50", ("wreath", "herbs", "shelf", "herbs", "rope")),
    "painter": ("boards", "#a98a66", CLAY, "#a9bccb", "#4f6a86", ("palette", "canvases", "shelf", "canvases")),
    "cobbler": ("boards", "#6e4a34", CLAY, "#c9a57c", "#7a4a34", ("lasts", "hides", "tools", "shelf", "rope")),
    "reader": ("panels", "#6a4430", LINEN, "#5f7458", "#d6b46c", ("scrolls", "chart", "shelf", "wreath")),
    "granny": ("boards", "#9a7454", LINEN, "#d8b8a0", "#8f4f5a", ("hoops", "plates", "coats", "shelf", "herbs")),
    "potter": ("stone", "#a89a86", CLAY, "#c98f6a", "#6f4636", ("plates", "shelf", "tools", "plates")),
    "weaver": ("boards", "#8a6a50", LINEN, "#a892b0", "#ecd9a8", ("skeins", "hoops", "shelf", "skeins")),
    "joiner": ("boards", "#b98a5c", CLAY, "#d8c8a4", "#8a6246", ("saws", "tools", "rope", "shelf", "saws")),
    "clock": ("panels", "#5c3c2c", LINEN, "#56648a", "#d9b25a", ("pendulum", "chart", "tools", "pendulum", "shelf")),
    "nanny": ("boards", "#8faac0", CLAY, "#f0dca0", "#c8705a", ("drawings", "coats", "shelf", "drawings", "hoops")),
    "cook": ("tiles", "#d8e0d8", CLAY, "#d8a080", "#8a4f3a", ("pans", "plates", "shelf", "herbs", "boards")),
    "shepherd": ("stone", "#8e857a", CLAY, "#bfa880", "#6b5238", ("crook", "bells", "coats", "rope", "shelf")),
}
NAMED = {"h_bakery": "baker", "h_inn": "inn", "h_mill": "miller"}


def household(name, k):
    import homes

    return NAMED.get(name) or homes.HOMES[name][k][1]


def wall_finish(who):
    """Layer and colour of the wall itself."""
    return STYLES[who][2], linear(STYLES[who][3])


def _quad(q, x0, x1, y0, y1, z, layer, colour):
    q.o.quad((x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z), layer, colour, uv_off=(x0 / 1.6, -y0 / 1.6))


def _box(q, size, at, layer=PLANK, colour=kit.BEAM, bevel=0.006, rot=0.0):
    q.o.box(size, at, layer, linear(colour) if isinstance(colour, str) else colour, bevel, rot=rot, skip=("-z",))


def spans(x0, x1, holes, y0, y1, margin=0.035):
    """What is left of [x0, x1] between the openings met by heights y0 to y1."""
    out, a = [], x0
    for lo, hi in sorted((cx - w / 2 - margin, cx + w / 2 + margin)
                         for cx, y, w, h in holes if y - margin < y1 and y + h + margin > y0):
        if lo - a > 0.02:
            out.append((a, min(lo, x1)))
        a = max(a, hi)
    if x1 - a > 0.02:
        out.append((a, x1))
    return [(a, b) for a, b in out if b - a > 0.02]


def lining(q, rng, who, half, holes, foot=0.085, high=0.52):
    kind, colour = STYLES[who][:2]
    col = linear(colour)
    if kind == "boards":  # tongue and groove, a shadow gap between two boards
        for a, b in spans(-half, half, holes, foot, high):
            n = max(1, round((b - a) / 0.11))
            w = (b - a) / n
            for i in range(n):
                _quad(q, a + i * w + 0.004, a + (i + 1) * w - 0.004, foot, high, 0.012, PLANK, col * rng.uniform(0.86, 1.12))
            _quad(q, a, b, foot, high, 0.006, PLANK, col * 0.45)
    elif kind == "panels":
        # short of the corners, where the rails of two walls would share a plane
        for a, b in spans(-half + 0.019, half - 0.019, holes, foot, high):
            _quad(q, a, b, foot, high, 0.008, PLANK, col * 0.8)
            n = max(1, round((b - a) / 0.42))
            w = (b - a) / n
            for y in (foot + 0.026, high - 0.04):  # its top clear of the skirting's
                _box(q, (b - a, 0.04, 0.012), ((a + b) / 2, y, 0.012), colour=col)
            for i in range(n + 1):
                x = min(max(a + i * w, a + 0.022), b - 0.022)
                _box(q, (0.04, high - foot - 0.1, 0.012), (x, (foot + high) / 2 - 0.01, 0.012), colour=col)
            for i in range(n):
                if w > 0.14:
                    _box(q, (w - 0.11, high - foot - 0.16, 0.012), (a + (i + 0.5) * w, (foot + high) / 2 - 0.01, 0.012),
                         colour=col * rng.uniform(1.0, 1.18), bevel=0.008)
    elif kind == "tiles":
        top = high + 0.1
        second = linear("#5d86a8" if who == "baker" else "#5f9a80")
        for a, b in spans(-half, half, holes, foot, top):
            n = max(1, round((b - a) / 0.11))
            w = (b - a) / n
            rows = 5
            h = (top - foot) / rows
            _quad(q, a, b, foot, top, 0.004, CLAY, linear("#8a7a68"))
            for j in range(rows):
                for i in range(n):
                    c = second if j == rows - 1 else col * rng.uniform(0.9, 1.06)
                    x, y = a + i * w, foot + j * h
                    _quad(q, x + 0.004, x + w - 0.004, y + 0.004, y + h - 0.004, 0.009, FLAT, c)
                    if j == 2 and i % 3 == 1:  # a painted motif
                        cx, cy = x + w / 2, y + h / 2
                        q.o.quad((cx - 0.028, cy, 0.0115), (cx, cy - 0.028, 0.0115), (cx + 0.028, cy, 0.0115),
                                 (cx, cy + 0.028, 0.0115), FLAT, second)
            _box(q, (b - a, 0.028, 0.022), ((a + b) / 2, top + 0.014, 0.011), colour="#7d5640")
    else:  # a dressed stone base
        for a, b in spans(-half, half, holes, foot, high):
            _quad(q, a, b, foot, high, 0.004, CLAY, col * 0.55)
            for j, (y, h) in enumerate(((foot, 0.15), (foot + 0.15, 0.145), (foot + 0.295, high - foot - 0.295))):
                x = a
                while x < b - 0.03:
                    w = min(b - x, rng.uniform(0.16, 0.34))
                    _box(q, (w - 0.012, h - 0.012, 0.03), (x + w / 2, y + h / 2, 0.012), STONE, col * rng.uniform(0.8, 1.15),
                         0.012)
                    x += w
            _box(q, (b - a, 0.026, 0.05), ((a + b) / 2, high + 0.013, 0.025), colour="#7d5640")


def paint(q, who, half, top, holes, start=0.66):
    """Stripes, sprigs or a stencilled frieze: the pattern of the wall above."""
    _, _, layer, _, motif, _ = STYLES[who]
    col = linear(motif)

    def diamond(x, y, r):
        q.o.quad((x - r * 0.7, y, 0.003), (x, y - r, 0.003), (x + r * 0.7, y, 0.003), (x, y + r, 0.003), FLAT, col)

    end = top - 0.17
    if end - start < 0.15:
        return
    if layer == LINEN and who not in ("granny", "weaver", "potion"):  # striped paper
        n = int(2 * half / 0.15)
        for i in range(1, n):
            x = -half + i * 2 * half / n
            for a, b in spans(x - 0.006, x + 0.006, holes, start, end, 0.075):
                _quad(q, a, b, start, end, 0.003, LINEN, col)
    elif layer == LINEN:  # sprigs
        for j in range(int((end - start) / 0.17) + 1):
            y = start + 0.05 + j * 0.17
            x = -half + 0.1 + (j % 2) * 0.09
            while x < half - 0.08 and y < end:
                if spans(x - 0.02, x + 0.02, holes, y - 0.03, y + 0.03, 0.09):
                    diamond(x, y, 0.018)
                x += 0.18
    # the frieze under the cornice, in every house
    for a, b in spans(-half, half, holes, end, top - 0.1, 0.075):
        _quad(q, a, b, end + 0.01, end + 0.022, 0.003, FLAT, col)
        x = a + 0.05
        while x < b - 0.04:
            diamond(x, end + 0.055, 0.022)
            x += 0.09


def cornice(q, who, half, top):
    col = linear(STYLES[who][1]) * 0.7 if STYLES[who][0] == "panels" else linear(kit.BEAM)
    _box(q, (2 * half, 0.075, 0.035), (0, top - 0.04, 0.017), colour=col, bevel=0.012)
    _box(q, (2 * half, 0.022, 0.05), (0, top - 0.088, 0.025), colour=col * 1.25)


def window(q, hole):
    """Sill, apron and architrave."""
    cx, y, w, h = hole
    wood = linear("#c9a57c")
    y1 = y + h
    _box(q, (w + 0.14, 0.03, 0.09), (cx, y - 0.015, 0.045), colour=wood)
    _box(q, (w + 0.08, 0.05, 0.018), (cx, y - 0.055, 0.009), colour=wood * 0.75)
    for s in (-1, 1):
        _box(q, (0.042, h, 0.024), (cx + s * (w / 2 + 0.021), y + h / 2, 0.012), colour=wood)
    _box(q, (w + 0.13, 0.055, 0.032), (cx, y1 + 0.028, 0.016), colour=wood)


def curtains(q, rng, hole):
    cx, y, w, h = hole
    y1 = y + h
    cloth = linear(rng.choice(["#c8574a", "#e8cfa0", "#6f9a58", "#5d86a8", "#d9a860"]))
    rod = y1 + 0.09
    q.o.tube([(cx - w / 2 - 0.15, rod, 0.05), (cx + w / 2 + 0.15, rod, 0.05)], 0.008, PLANK, linear(kit.BEAM), 6)
    for s in (-1, 1):
        _box(q, (0.018, 0.018, 0.05), (cx + s * (w / 2 + 0.14), rod, 0.025))
        low = max(y - 0.04, 0.6)
        folds = 5
        x_out, x_in = cx + s * (w / 2 + 0.135), cx + s * (w / 2 - 0.015)
        for i in range(folds):  # gathered at the side, drawn in by a tie
            pts = []
            for level, pinch in ((low, 0.85), (low + (rod - low) * 0.38, 0.45), (rod, 1.0)):
                pts.append([(x_out + (x_in - x_out) * (i + e) / folds * pinch, level, 0.042 + 0.018 * ((i + e) % 2))
                            for e in (0, 1)])
            for (a, b), (c, d) in zip(pts, pts[1:]):
                face = (a, b, d, c) if b[0] > a[0] else (b, a, c, d)
                q.o.quad(*face, LINEN, cloth * (1.0 if i % 2 else 0.82))


# ---- what hangs on the free stretches -------------------------------------
# f(q, rng): centred on x = 0, y = 0 is its middle, its back on z = 0.
# Every part reaches its bracket or the wall.

def _rail(q, w, y, colour=kit.BEAM):
    _box(q, (w, 0.035, 0.028), (0, y, 0.014), colour=colour)


def _peg(q, x, y, z=0.06):
    q.o.tube([(x, y, 0.02), (x, y + 0.008, z)], 0.006, PLANK, linear(kit.WOOD), 5)


def _rod(q, a, b, r=0.005, layer=METAL, colour=kit.IRON, seg=5):
    q.o.tube([a, b], r, layer, linear(colour) if isinstance(colour, str) else colour, seg)


def _ring(q, x, y, z, r, thick, layer, colour, n=14):
    q.o.tube([(x + math.cos(a) * r, y + math.sin(a) * r, z) for a in np.linspace(0, math.tau, n)], thick, layer,
             linear(colour), 5)


def _plate(q, x, y, r, colour, layer=CLAY, z=0.012):
    q.o.lathe([(0.001, 0), (r, 0.004), (r * 0.95, 0.016), (r * 0.65, 0.01), (0.001, 0.01)], (x, y, z - 0.008), layer,
              linear(colour), 16, rot=rot_x(math.pi / 2))


def pans(q, rng):
    _rail(q, 0.56, 0.14)
    for k, r in enumerate((0.085, 0.065, 0.05)):
        x = (-0.18, 0.03, 0.2)[k]
        _peg(q, x, 0.14, 0.045)
        _rod(q, (x, 0.14, 0.04), (x, 0.14 - 0.1, 0.035), 0.008, colour="#c07a4a")
        _plate(q, x, 0.04 - r, r, "#c07a4a", METAL, 0.035)


def boards(q, rng):
    _rail(q, 0.46, 0.17)
    for x, w, h in ((-0.14, 0.13, 0.2), (0.03, 0.1, 0.26), (0.17, 0.09, 0.17)):
        _peg(q, x, 0.17, 0.04)
        _rod(q, (x, 0.175, 0.035), (x, 0.11, 0.025), 0.004, THATCH, "#b09060")
        _box(q, (w, h, 0.02), (x, 0.11 - h / 2, 0.025), colour=kit.tint("#d3a676", rng, 0.1), bevel=0.008)


def shelf(q, rng):
    _box(q, (0.52, 0.026, 0.11), (0, -0.07, 0.055), colour=kit.WOOD)
    for s in (-1, 1):
        _box(q, (0.025, 0.09, 0.08), (s * 0.2, -0.125, 0.04))
    x = -0.21
    while x < 0.2:
        c = linear(rng.choice(["#c9704c", "#8fb0c0", "#e3cfae", "#9cbb5e", "#b9a2ec", "#d9a860"]))
        r, h = rng.uniform(0.022, 0.038), rng.uniform(0.06, 0.14)
        q.o.lathe([(0.001, 0), (r * 0.7, 0), (r, h * 0.45), (r * 0.5, h * 0.8), (r * 0.65, h), (0.001, h)],
                  (x, -0.058, 0.058), CLAY, c, 10)
        x += r + rng.uniform(0.045, 0.07)


def herbs(q, rng):
    _rail(q, 0.46, 0.16)
    for k in range(4):
        x = -0.17 + k * 0.115
        _rod(q, (x, 0.16, 0.035), (x, 0.08, 0.04), 0.003, THATCH, "#b09060")
        green = linear(rng.choice(["#7d9a55", "#9a8a50", "#6f8a60", "#8a6a80"]))
        for i in range(9):
            end = (x + rng.uniform(-0.05, 0.05), rng.uniform(-0.14, -0.06), 0.04 + rng.uniform(-0.02, 0.03))
            _rod(q, (x, 0.085, 0.04), end, 0.003, FLAT, "#8a7a48", 4)
            q.o.ball(end, (0.017, 0.028, 0.012), FLAT, green * rng.uniform(0.85, 1.15), 3, 6)


def plates(q, rng):
    for y in (0.09, -0.08):
        _box(q, (0.5, 0.022, 0.05), (0, y - 0.072, 0.025), colour=kit.WOOD)
        for k in range(3):
            _plate(q, -0.16 + k * 0.16, y, 0.068, rng.choice(["#e3cfae", "#8fb0c0", "#c9704c", "#f4ecd8"]))
    for s in (-1, 1):
        _box(q, (0.025, 0.34, 0.03), (s * 0.25, 0.0, 0.015))


def _mug_row(q, rng, colours, r):
    for y in (0.08, -0.09):
        _rail(q, 0.46, y + 0.045)
        for k in range(4):
            x = -0.17 + k * 0.115
            _peg(q, x, y + 0.045, 0.045)
            c = rng.choice(colours)
            q.o.lathe([(0.001, -0.075), (r * 0.8, -0.075), (r, -0.01), (r * 0.82, -0.01), (0.001, -0.06)], (x, y + 0.02, 0.05),
                      CLAY, linear(c), 10)
            _ring(q, x, y + 0.033, 0.045, 0.018, 0.005, CLAY, c, 9)


def mugs(q, rng):
    _mug_row(q, rng, ["#a8774f", "#8a5a3c", "#aab4bc", "#c89a6c"], 0.034)


def cups(q, rng):
    _mug_row(q, rng, ["#f4ecd8", "#8fc1c4", "#e9a79a", "#f2d58a"], 0.028)


def keys(q, rng):
    _box(q, (0.34, 0.2, 0.022), (0, 0.02, 0.011), colour="#8a5f3c", bevel=0.01)
    for j in range(2):
        for i in range(4):
            x, y = -0.12 + i * 0.08, 0.08 - j * 0.085
            _peg(q, x, y, 0.035)
            _ring(q, x, y - 0.018, 0.032, 0.014, 0.004, METAL, "#d9b25a", 9)
            _rod(q, (x, y - 0.03, 0.032), (x, y - 0.065, 0.032), 0.004, colour="#d9b25a")


def coats(q, rng):
    _rail(q, 0.46, 0.2)
    for x in (-0.15, 0.01, 0.17):
        _peg(q, x, 0.2)
    c = linear(rng.choice(["#8f4f5a", "#5d6f86", "#6f8a50", "#a8774f"]))
    q.o.lathe([(0.012, 0.2), (0.075, 0.12), (0.062, -0.06), (0.1, -0.25), (0.001, -0.25)], (-0.15, 0, 0.055), LINEN, c, 14)
    q.o.lathe([(0.085, 0), (0.052, 0.008), (0.045, 0.05), (0.001, 0.06)], (0.17, 0.17, 0.03), THATCH, linear("#d9a860"), 16,
              rot=rot_x(math.pi / 2 - 0.3))
    s = linear(rng.choice(["#c8574a", "#e0a043", "#5fb3a8"]))
    q.o.tube([(0.01, 0.2, 0.05), (-0.015, 0.09, 0.045), (-0.01, -0.09, 0.04)], 0.014, LINEN, s, 7)
    q.o.tube([(0.01, 0.2, 0.05), (0.035, 0.1, 0.045), (0.03, -0.03, 0.04)], 0.014, LINEN, s, 7)


def sieve(q, rng):
    for x, r in ((-0.11, 0.11), (0.13, 0.085)):
        _peg(q, x, 0.14, 0.05)
        _ring(q, x, 0.14 - r, 0.035, r, 0.017, PLANK, "#c89a6c", 18)
        for k in range(-3, 4):
            d = k * r / 4
            e = math.sqrt(r * r - d * d)
            _rod(q, (x + d, 0.14 - r - e, 0.035), (x + d, 0.14 - r + e, 0.035), 0.0022, THATCH, "#b09a6a", 4)
            _rod(q, (x - e, 0.14 - r + d, 0.035), (x + e, 0.14 - r + d, 0.035), 0.0022, THATCH, "#b09a6a", 4)


def sacks(q, rng):
    _rail(q, 0.46, 0.18)
    for x in (-0.13, 0.11):
        _peg(q, x, 0.18, 0.045)
        q.o.box((0.17, 0.27, 0.035), (x, 0.03, 0.04), LINEN, kit.tint("#cdb88c", rng), 0.016)
        _ring(q, x, 0.03, 0.06, 0.035, 0.005, LINEN, "#8f4f5a", 10)


def tools(q, rng):
    _rail(q, 0.56, 0.14)
    for k in range(5):
        x = -0.22 + k * 0.11
        _peg(q, x, 0.14, 0.04)
        _rod(q, (x, 0.15, 0.035), (x, -0.06 - 0.03 * (k % 3), 0.03), 0.009, PLANK, "#a8774f", 6)
        y = -0.07 - 0.03 * (k % 3)
        if k % 3 == 0:
            _box(q, (0.08, 0.035, 0.028), (x, y, 0.03), METAL, "#8d8f96")
        elif k % 3 == 1:
            _ring(q, x, y - 0.015, 0.03, 0.025, 0.007, METAL, "#8d8f96", 10)
        else:
            _box(q, (0.04, 0.085, 0.01), (x, y - 0.025, 0.03), METAL, "#aab4bc", 0.003)


def saws(q, rng):
    _rail(q, 0.56, 0.15)
    for x, y in ((-0.14, 0.05), (0.12, -0.02)):
        _peg(q, x, 0.15, 0.04)
        _rod(q, (x, 0.155, 0.035), (x, y + 0.04, 0.03), 0.004, THATCH, "#b09060")
        _ring(q, x, y + 0.01, 0.028, 0.032, 0.012, PLANK, "#8a5a3c", 10)
        for i in range(6):
            _box(q, (0.052 - i * 0.004, 0.032, 0.006), (x, y - 0.035 - i * 0.031, 0.028), METAL, "#aab4bc", 0.002)
            q.o.tri((x + 0.026 - i * 0.002, y - 0.05 - i * 0.031, 0.031), (x + 0.04 - i * 0.002, y - 0.043 - i * 0.031, 0.031),
                    (x + 0.026 - i * 0.002, y - 0.032 - i * 0.031, 0.031), METAL, linear("#aab4bc"))


def rope(q, rng):
    _peg(q, 0, 0.14, 0.06)
    for k in range(4):
        _ring(q, k * 0.004 - 0.006, 0.02 - k * 0.004, 0.03 + k * 0.007, 0.11 - k * 0.006, 0.011, THATCH, "#b09560", 18)


def chart(q, rng):
    _box(q, (0.42, 0.32, 0.014), (0, 0, 0.007), LINEN, "#d9c9a0", 0.004)
    for y in (0.17, -0.17):
        q.o.tube([(-0.23, y, 0.02), (0.23, y, 0.02)], 0.017, PLANK, linear("#7d5640"), 8)
    ink = linear("#3f4f7a")
    pts = [(rng.uniform(-0.16, 0.16), rng.uniform(-0.11, 0.11)) for _ in range(9)]
    for a, b in zip(pts, pts[1:]):
        _rod(q, (*a, 0.015), (*b, 0.015), 0.0022, FLAT, ink, 4)
    for x, y in pts:
        q.o.ball((x, y, 0.016), (0.011, 0.011, 0.005), FLAT, linear("#c8574a"), 3, 8)


def scrolls(q, rng):
    for y in (0.07, -0.09):
        _box(q, (0.46, 0.022, 0.1), (0, y - 0.035, 0.05), colour=kit.WOOD)
        for k in range(6):
            x = -0.18 + k * 0.072 + rng.uniform(-0.008, 0.008)
            q.o.lathe([(0.001, 0), (0.022, 0), (0.022, 0.085), (0.001, 0.085)], (x, y - 0.003, 0.012), LINEN,
                      kit.tint("#e3d3ac", rng, 0.08), 9, rot=rot_x(math.pi / 2))
            _ring(q, x, y - 0.003, 0.07, 0.0225, 0.004, LINEN, rng.choice(["#8f4f5a", "#4f5a8f"]), 9)
    for s in (-1, 1):
        _box(q, (0.022, 0.3, 0.06), (s * 0.23, -0.04, 0.03))


def wreath(q, rng):
    _peg(q, 0, 0.14, 0.035)
    _ring(q, 0, 0, 0.022, 0.125, 0.018, THATCH, "#8a7a48", 20)
    for i in range(34):
        a = i * math.tau / 34
        r = 0.125 + rng.uniform(-0.022, 0.022)
        petal = i % 4 == 0
        c = rng.choice(["#e9a79a", "#f2d58a", "#b9a2ec", "#f4ecd8"] if petal else ["#6f9a58", "#8aa060", "#5f8050"])
        q.o.ball((math.cos(a) * r, math.sin(a) * r, 0.038), (0.022, 0.022, 0.012) if petal else (0.028, 0.016, 0.01), FLAT,
                 linear(c), 3, 7)


def palette(q, rng):
    _peg(q, 0, 0.11, 0.035)
    q.o.lathe([(0.001, 0), (0.12, 0), (0.12, 0.016), (0.001, 0.016)], (0, 0, 0.012), PLANK, linear("#d3a676"), 20,
              rot=rot_x(math.pi / 2))
    for k, c in enumerate(("#c8473c", "#e0a043", "#f2d58a", "#6f9a58", "#5d86a8", "#8f6a9c", "#f4ecd8")):
        a = k * 0.75 + 0.4
        q.o.ball((math.cos(a) * 0.078, math.sin(a) * 0.078, 0.03), (0.02, 0.018, 0.007), FLAT, linear(c), 3, 8)
    for x in (0.15, 0.18):
        _peg(q, x, 0.08, 0.04)
        _rod(q, (x, 0.09, 0.032), (x + 0.01, -0.1, 0.028), 0.005, PLANK, "#8a5a3c")
        q.o.ball((x + 0.011, -0.115, 0.028), (0.008, 0.02, 0.008), FLAT, linear(rng.choice(["#c8473c", "#5d86a8"])), 3, 6)


def canvases(q, rng):
    for x, y, w, h in ((-0.12, 0.05, 0.2, 0.26), (0.12, -0.04, 0.17, 0.15), (0.11, 0.13, 0.13, 0.11)):
        _box(q, (w + 0.02, h + 0.02, 0.018), (x, y, 0.009), colour="#d3a676")
        _quad(q, x - w / 2, x + w / 2, y - h / 2, y + h / 2, 0.021, LINEN, linear("#e8e0cc"))
        for _ in range(4):
            q.o.ball((x + rng.uniform(-0.3, 0.3) * w, y + rng.uniform(-0.3, 0.3) * h, 0.022), (w * 0.2, h * 0.13, 0.004),
                     FLAT, linear(rng.choice(["#c8574a", "#5d86a8", "#6f9a58", "#e0a043"])), 3, 9)


def lasts(q, rng):
    for y in (0.08, -0.09):
        _box(q, (0.48, 0.022, 0.1), (0, y - 0.04, 0.05), colour=kit.WOOD)
        for k in range(4):
            x = -0.17 + k * 0.115
            c = kit.tint("#c89a6c", rng, 0.15)
            q.o.ball((x, y - 0.008, 0.062), (0.032, 0.022, 0.045), PLANK, c, 5, 9)
            q.o.lathe([(0.001, 0), (0.022, 0), (0.018, 0.05), (0.001, 0.055)], (x, y - 0.012, 0.037), PLANK, c, 9)
    for s in (-1, 1):
        _box(q, (0.022, 0.3, 0.05), (s * 0.24, -0.04, 0.025))


def hides(q, rng):
    _rail(q, 0.5, 0.18)
    for x, c in ((-0.13, "#a86a44"), (0.11, "#8a5a3c")):
        _peg(q, x, 0.18, 0.04)
        out = [(x - 0.04, 0.18), (x - 0.11, 0.1), (x - 0.07, -0.02), (x - 0.1, -0.17), (x, -0.13), (x + 0.1, -0.19),
               (x + 0.065, -0.01), (x + 0.11, 0.09), (x + 0.04, 0.18)]
        col = kit.tint(c, rng)
        for a, b in zip(out, out[1:] + out[:1]):
            q.o.tri((x, 0.02, 0.042), (*a, 0.03), (*b, 0.03), LINEN, col)


def hoops(q, rng):
    for x, y, r in ((-0.12, 0.03, 0.095), (0.11, -0.05, 0.075), (0.1, 0.12, 0.055)):
        _peg(q, x, y + r, 0.03)
        _plate(q, x, y, r * 0.96, "#f4ecd8", LINEN, 0.016)
        _ring(q, x, y, 0.028, r, 0.009, PLANK, "#c89a6c", 18)
        c = rng.choice(["#c8574a", "#5d86a8", "#8f6a9c"])
        for k in range(6):
            a = k * math.tau / 6
            q.o.ball((x + math.cos(a) * r * 0.35, y + math.sin(a) * r * 0.35, 0.026), (r * 0.18, r * 0.18, 0.004), FLAT,
                     linear(c), 3, 7)
        q.o.ball((x, y, 0.027), (r * 0.15, r * 0.15, 0.005), FLAT, linear("#f2d58a"), 3, 7)


def skeins(q, rng):
    _rail(q, 0.54, 0.18)
    for k in range(5):
        x = -0.2 + k * 0.1
        c = rng.choice(["#c8574a", "#5d86a8", "#6f9a58", "#e0a043", "#8f6a9c", "#e8cfa0"])
        _peg(q, x, 0.18, 0.045)
        for i in range(3):
            dx = (i - 1) * 0.014
            q.o.tube([(x, 0.185, 0.04), (x + dx - 0.022, 0.06, 0.042), (x + dx, -0.09 - 0.012 * i, 0.04),
                      (x + dx + 0.022, 0.06, 0.038), (x, 0.185, 0.04)], 0.01, LINEN, linear(c), 6)


def pendulum(q, rng):
    wood = rng.choice(["#6b4a36", "#8a5f3c"])
    _box(q, (0.2, 0.22, 0.07), (0, 0.08, 0.035), colour=wood, bevel=0.014)
    for s in (-1, 1):
        _box(q, (0.15, 0.04, 0.08), (s * 0.055, 0.21, 0.04), colour="#8a5f3c", rot=rot_z(-s * 0.55))
    q.o.lathe([(0.001, 0), (0.068, 0), (0.064, 0.008), (0.001, 0.008)], (0, 0.085, 0.07), FLAT, linear("#f4ecd8"), 20,
              rot=rot_x(math.pi / 2))
    for i in range(12):
        a = i * math.tau / 12
        q.o.ball((math.cos(a) * 0.053, 0.085 + math.sin(a) * 0.053, 0.079), 0.004, FLAT, linear("#3a2c28"), 3, 5)
    for a, n in ((1.9, 0.035), (0.3, 0.05)):
        _rod(q, (0, 0.085, 0.082), (math.cos(a) * n, 0.085 + math.sin(a) * n, 0.082), 0.0035, FLAT, "#3a2c28", 4)
    _rod(q, (0, -0.02, 0.035), (0.02, -0.17, 0.035), 0.004, colour="#d9b25a")
    _plate(q, 0.022, -0.19, 0.028, "#d9b25a", METAL, 0.035)
    for x in (-0.06, -0.03):
        _rod(q, (x, -0.02, 0.035), (x, -0.13, 0.035), 0.0025, colour="#8d8f96", seg=4)
        q.o.ball((x, -0.145, 0.035), (0.012, 0.025, 0.012), METAL, linear("#d9b25a"), 4, 7)


def drawings(q, rng):
    for x, y in ((-0.13, 0.07), (0.11, 0.04), (-0.02, -0.11)):
        _box(q, (0.17, 0.13, 0.006), (x, y, 0.004), LINEN, "#f4ecd8", 0.0015)
        q.o.ball((x, y + 0.062, 0.009), 0.008, METAL, linear("#c8574a"), 3, 6)
        c = linear(rng.choice(["#c8574a", "#5d86a8", "#6f9a58"]))
        for a, b in (((-0.05, -0.04), (-0.05, 0.01)), ((-0.05, 0.01), (-0.02, 0.035)), ((-0.02, 0.035), (0.01, 0.01)),
                     ((0.01, 0.01), (0.01, -0.04)), ((-0.07, -0.04), (0.06, -0.04))):
            _rod(q, (x + a[0], y + a[1], 0.008), (x + b[0], y + b[1], 0.008), 0.003, FLAT, c, 4)
        q.o.ball((x + 0.045, y + 0.025, 0.008), (0.018, 0.018, 0.003), FLAT, linear("#f2c33e"), 3, 9)


def crook(q, rng):
    for y in (0.14, -0.14):
        _peg(q, -0.08, y, 0.05)
    q.o.tube([(-0.09, -0.28, 0.04), (-0.08, 0.2, 0.04), (-0.06, 0.26, 0.04), (-0.02, 0.27, 0.04), (0.005, 0.23, 0.04),
              (-0.005, 0.2, 0.04)], 0.014, PLANK, linear("#8a5f3c"), 8)
    _peg(q, 0.11, 0.1, 0.045)
    for s in (-1, 1):
        _rod(q, (0.11, 0.11, 0.035), (0.11 + s * 0.045, -0.02, 0.03), 0.008, colour="#6b6470")
        _ring(q, 0.11 + s * 0.055, -0.045, 0.03, 0.025, 0.007, METAL, "#6b6470", 10)


def bells(q, rng):
    _rail(q, 0.42, 0.12)
    for k, s in enumerate((1.0, 0.8, 0.65)):
        x = -0.13 + k * 0.13
        _peg(q, x, 0.12, 0.05)
        _rod(q, (x, 0.125, 0.045), (x, 0.06, 0.045), 0.008, LINEN, "#8a5a3c")
        q.o.lathe([(0.001, 0.065), (0.035 * s, 0.05), (0.04 * s, 0.01), (0.055 * s, -0.035), (0.045 * s, -0.035),
                   (0.001, 0.02)], (x, 0.0, 0.055), METAL, linear("#c9a45a"), 14)


ITEMS = {f.__name__: f for f in (pans, boards, shelf, herbs, plates, mugs, cups, keys, coats, sieve, sacks, tools, saws,
                                 rope, chart, scrolls, wreath, palette, canvases, lasts, hides, hoops, skeins, pendulum,
                                 drawings, crook, bells)}


def sconce(q, rng):
    _box(q, (0.07, 0.13, 0.016), (0, -0.01, 0.008), METAL, kit.IRON)
    q.o.tube([(0, -0.04, 0.012), (0, -0.06, 0.05), (0, -0.035, 0.075)], 0.008, METAL, linear(kit.IRON), 6)
    q.o.lathe([(0.001, -0.042), (0.035, -0.03), (0.03, -0.022), (0.001, -0.028)], (0, 0, 0.075), METAL, linear("#c9a45a"), 12)
    q.o.lathe([(0.001, -0.028), (0.012, -0.026), (0.011, 0.045), (0.001, 0.048)], (0, 0, 0.075), FLAT, linear("#f2e2c4"), 8)
    q.o.lathe([(0.001, 0.046), (0.012, 0.064), (0.001, 0.1)], (0, 0, 0.075), GLOW, linear("#ffc25a"), 7)


def walls_of(hx, hz):
    """(yaw, half length, distance from the centre) of the four walls."""
    return [(yaw,) + ((hx, hz) if k % 2 == 0 else (hz, hx))
            for k, yaw in enumerate((0.0, math.pi / 2, math.pi, -math.pi / 2))]


def dress(q, rng, who, half, top, holes, door=None):
    """The fixed finish of one wall, into `q` (the wall's own frame)."""
    kind = STYLES[who][0]
    lining(q, rng, who, half, holes)
    paint(q, who, half, top, holes, 0.68 if kind == "tiles" else 0.57)
    cornice(q, who, half, top)
    for hole in holes:
        if hole != door:
            window(q, hole)


def decorate(p, rng, who, hx, hz, top, holes_by_wall, extra=(), lamps=True):
    """Hangs the household's things where neither furniture nor an opening is.
    `p` holds the furniture only; `extra` are [x0, x1, z0, z1] kept clear."""
    tris = [part[0][part[6]] for m in (p.o, p.f) for part in m.parts]
    tris = np.concatenate(tris) if tris else np.zeros((0, 3, 3))
    for x0, x1, z0, z1 in extra:  # a stair climbs along its wall
        box = np.array([[x0, 0, z0], [x1, top, z1], [x0, top, z1]], float)
        tris = np.concatenate([tris, box[None]])
    hung, lit = [0] * 4, 0
    todo = list(STYLES[who][5])
    taken = [[] for _ in range(4)]
    frames = []
    for yaw, half, out in walls_of(hx, hz):
        origin, turn = rot_y(yaw) @ [0, 0, out], rot_y(yaw + math.pi)
        local = (tris.reshape(-1, 3) - origin) @ turn  # rows: turn^-1 @ v
        local = local.reshape(-1, 3, 3)
        near = local[local[..., 2].min(1) < DEEP + 0.02]
        frames.append((origin, yaw + math.pi, half, near.min(1), near.max(1)))

    def place(i, fn, width, low, high, y):
        origin, angle, half, lo, hi = frames[i]
        span = half - width / 2 - 0.1
        if span < 0:
            return None
        for u in sorted(np.arange(-span, span + 0.001, 0.06), key=lambda v: (abs(abs(v) - span * 0.5), v)):
            a, b, c, d = u - width / 2 - 0.03, u + width / 2 + 0.03, y + low - 0.03, y + high + 0.03
            if any(a < cx + w / 2 + 0.17 and b > cx - w / 2 - 0.17 and c < hy + h + 0.15 and d > hy - 0.08
                   for cx, hy, w, h in holes_by_wall[i]):
                continue
            if any(a < t1 and b > t0 and c < t3 and d > t2 for t0, t1, t2, t3 in taken[i]):
                continue
            if ((lo[:, 0] < b) & (hi[:, 0] > a) & (lo[:, 1] < d) & (hi[:, 1] > c)).any():
                continue
            q = Piece()
            fn(q, rng)
            p.stamp(_shift(q, (float(u), y, 0.004)), tuple(origin), angle)
            taken[i].append((a, b, c, d))
            return float(u)
        return None

    for i, (origin, angle, half, lo, hi) in enumerate(frames):
        for cx, y, w, h in holes_by_wall[i]:
            a, b = cx - w / 2 - 0.16, cx + w / 2 + 0.16
            high, low = y + h + 0.11, max(y - 0.04, 0.6)
            if y < 0.1 or high > top - 0.08 or a < -half or b > half:
                continue
            beside = (((lo[:, 0] < cx - w / 2) & (hi[:, 0] > a)) | ((lo[:, 0] < b) & (hi[:, 0] > cx + w / 2))
                      ) & (lo[:, 1] < high) & (hi[:, 1] > low)
            if beside.any():
                continue
            q = Piece()
            curtains(q, rng, (cx, y, w, h))
            p.stamp(q, tuple(origin), angle)
            taken[i].append((a, b, low, high))
    # two candles first: they are the warm light of the walls
    if lamps:
        for i in (1, 3, 2, 0):
            if lit >= 2:
                break
            y = min(1.12, top - 0.35)
            u = place(i, sconce, 0.14, -0.09, 0.11, y)
            if u is not None:
                origin, angle = frames[i][:2]
                at = origin + rot_y(angle) @ [u, y + 0.1, 0.13]
                p.lamps.append((at, 1.6, 0.55))
                lit += 1
    # then the trade, two or three things per wall at two heights
    order = sorted(range(4), key=lambda i: (i == 0, i))
    n = 0
    for level in (min(0.98, top - 0.45), min(1.36, top - 0.34), 0.78):
        for i in order:
            if hung[i] >= 3 or n >= 9:
                continue
            for k in range(len(todo)):
                name = todo[(n + k) % len(todo)]
                if place(i, ITEMS[name], 0.56, -0.28, 0.28, level) is not None:
                    hung[i] += 1
                    n += 1
                    break
    return n


def _shift(piece, by):
    out = Piece()
    out.stamp(piece, by)
    return out
