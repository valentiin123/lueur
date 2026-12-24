"""The people of the village, the Mimos, and their animals.

A Mimo is a small pear shaped being with long leaf shaped ears, a sprig growing
on its head, a knitted scarf and stubby feet. Never white (white belongs to the
hero) and never a toy: no seams, no buttons. Built standing on y = 0, facing +Z.
They are static poses for the engine to move (bob, turn, walk the paths)."""

import math
import random

import numpy as np

import flora
import kit
from kit import Piece
from mesh import FLAT, LINEN, METAL, PLANK, STONE, linear, rot_x, rot_y, rot_z

EYE = "#211a30"


def _ear(p, at, side, colour, droop):
    """A long soft ear, a flattened tube with a rosy inside."""
    at = np.asarray(at, float)
    pts = [at, at + [side * 0.05, 0.07, -0.01], at + [side * (0.11 + droop * 0.03), 0.11 - droop * 0.05, -0.03],
           at + [side * (0.17 + droop * 0.03), 0.1 - droop * 0.13, -0.04]]
    p.o.tube(pts, [0.03, 0.045, 0.034, 0.004], FLAT, colour, 7)
    inner = [q + [0, 0, 0.028] for q in pts[:3]]
    p.o.tube(inner, [0.008, 0.022, 0.006], FLAT, linear("#eea3a8"), 5)


def mimo(seed, colour, pose="stand", hat=None, scarf="#e8705f", apron=None, sprig="leaf", lod=0):
    rng = random.Random(seed)
    p = Piece()
    c = linear(colour)
    sit = -0.07 if pose == "sit" else 0.0
    lean = 0.09 if pose == "garden" else 0.0
    s9 = 11 if lod == 0 else 6
    # Body: one smooth pear, darker underneath, paler tummy.
    p.o.lathe([(0.001, 0.045 + sit), (0.11, 0.06 + sit), (0.175, 0.13 + sit), (0.182, 0.2 + sit), (0.15, 0.3 + sit),
               (0.118, 0.36 + sit)], (0, 0, 0), FLAT, c, 16 if lod == 0 else 7)
    head = np.array([0, 0.46 + sit, lean])
    p.o.ball(head, (0.158, 0.142, 0.142), FLAT, c * 1.04, 8 if lod == 0 else 4, 14 if lod == 0 else 7)
    if lod == 0:
        p.o.ball((0, 0.19 + sit, 0.085), (0.11, 0.11, 0.1), FLAT, np.minimum(c * 1.22, 0.85), 6, 10)
        for s in (-1, 1):
            eye = head + [s * 0.058, 0.004, 0.132]
            if pose == "sit":  # eyes closed, content
                p.o.tube([eye + [-0.02, 0, 0], eye + [0, -0.012, 0.006], eye + [0.02, 0, 0]], 0.005, FLAT, linear(EYE), 4)
            else:
                p.o.ball(eye, (0.019, 0.026, 0.012), FLAT, linear(EYE), 5, 8)
                p.o.ball(eye + [0.006, 0.009, 0.011], 0.0065, FLAT, linear("#ffffff"), 3, 5)
            p.o.ball(head + [s * 0.093, -0.036, 0.11], (0.028, 0.017, 0.012), FLAT, linear("#f08f8f"), 4, 7)
        p.o.tube([head + [-0.016, -0.036, 0.141], head + [-0.007, -0.048, 0.142], head + [0, -0.038, 0.142],
                  head + [0.007, -0.048, 0.142], head + [0.016, -0.036, 0.141]], 0.0037, FLAT, linear("#6b3b52"), 3)
    for s in (-1, 1):
        _ear(p, head + [s * 0.11, 0.07, -0.01], s, c * 0.95, rng.uniform(0.2, 1.0))
        foot = (s * 0.085, 0.032, 0.14 if pose == "sit" else 0.06)
        p.o.ball(foot, (0.058, 0.036, 0.082), FLAT, c * 0.72, 5, 9)
    # Arms, according to the pose.
    hands = {"stand": ((-0.2, 0.19, 0.05), (0.2, 0.19, 0.05)), "wave": ((-0.2, 0.19, 0.05), (0.27, 0.5, 0.05)),
             "carry": ((-0.08, 0.23, 0.22), (0.08, 0.23, 0.22)), "sit": ((-0.09, 0.15, 0.18), (0.09, 0.15, 0.18)),
             "garden": ((-0.07, 0.1, 0.27), (0.12, 0.14, 0.26))}[pose]
    for s, hand in zip((-1, 1), hands):
        shoulder = np.array([s * 0.13, 0.29 + sit, 0.02])
        hand = np.array(hand, float) + [0, sit, 0]
        p.o.tube([shoulder, (shoulder + hand) / 2 + [s * 0.04, 0, 0.01], hand], [0.045, 0.036, 0.032], FLAT, c * 0.93, 7)
        p.o.ball(hand, 0.038, FLAT, c, 4, 7)
    # Scarf with a loose end.
    sc = linear(scarf)
    p.o.lathe([(0.118, 0.325), (0.152, 0.352), (0.142, 0.385), (0.112, 0.395)], (0, sit, lean * 0.4), LINEN, sc, s9)
    p.o.tube([(0.07, 0.36 + sit, 0.12), (0.1, 0.29 + sit, 0.165), (0.11, 0.2 + sit, 0.182)], [0.028, 0.032, 0.025],
             LINEN, sc * 0.9, 5)
    if apron:
        p.o.lathe([(0.19, 0.11), (0.192, 0.2), (0.16, 0.29)], (0, sit, 0.004), LINEN, linear(apron), s9)
    if hat == "straw":
        p.o.lathe([(0.21, 0.565), (0.205, 0.578), (0.105, 0.592), (0.095, 0.66), (0.06, 0.685), (0.001, 0.69)],
                  (0, sit, lean), LINEN, linear("#e8c46a"), 12 if lod == 0 else 7)
        p.o.lathe([(0.108, 0.6), (0.102, 0.628)], (0, sit, lean), FLAT, linear("#8f6a9c"), 12 if lod == 0 else 7)
    elif hat == "cap":  # mushroom cap worn as a hat
        p.o.lathe([(0.185, 0.575), (0.165, 0.63), (0.11, 0.675), (0.001, 0.695)], (0, sit, lean), FLAT,
                  linear("#d9654f"), 12 if lod == 0 else 7)
        for k in range(5 if lod == 0 else 0):
            a = k * math.tau / 5
            p.o.ball((math.cos(a) * 0.12, 0.652 + sit, math.sin(a) * 0.12 + lean), (0.022, 0.012, 0.022), FLAT,
                     linear("#fbeed8"), 3, 6)
    top = head + [0, 0.135 if not hat else 0.23, 0]
    if not hat:
        p.o.tube([head + [0, 0.13, 0], top + [0.015, 0.05, 0]], 0.007, FLAT, linear("#6a8f45"), 4)
        if sprig == "leaf":
            for dx, dy, r, turn in ((0.048, 0.062, 0.055, 0.45), (-0.034, 0.072, 0.043, -0.8)):
                p.o.ball(top + [dx + 0.012, dy, 0], (r, r * 0.16, r * 0.55), FLAT, linear("#8fbf55"), 3, 8)
        else:
            petal = linear(sprig)
            for k in range(6):
                a = k * math.tau / 6
                p.o.ball(top + [0.015 + math.cos(a) * 0.03, 0.06, math.sin(a) * 0.03], (0.024, 0.009, 0.024), FLAT, petal, 3, 6)
            p.o.ball(top + [0.015, 0.068, 0], 0.016, FLAT, linear("#ffd05a"), 3, 6)
    if pose == "carry":
        p.o.lathe([(0.001, 0.16), (0.085, 0.165), (0.115, 0.26), (0.1, 0.262), (0.08, 0.19)], (0, 0, 0.25), LINEN,
                  linear("#b98a55"), 10)
        for k in range(5):
            p.o.ball((rng.uniform(-0.06, 0.06), 0.262, 0.25 + rng.uniform(-0.05, 0.05)), 0.036, FLAT,
                     linear(rng.choice(["#e2574c", "#f2a93b", "#d49a52"])), 4, 7)
    if pose == "garden":  # watering can in the low hand
        at = np.array([0.14, 0.09, 0.31])
        p.o.lathe([(0.001, 0), (0.07, 0), (0.07, 0.11), (0.03, 0.12)], at - [0, 0.04, 0], PLANK, linear("#7fa9c0"), 10)
        p.o.tube([at + [0.06, 0.0, 0], at + [0.17, 0.08, 0.04]], [0.018, 0.012], PLANK, linear("#7fa9c0"), 5)
    return p


# name: (seed, colour, pose, hat, scarf, apron, sprig)
MIMOS = {
    "mimo_baker": (1, "#f0b183", "carry", None, "#e8705f", "#fbf0dc", "#ffd45e"),
    "mimo_gardener": (2, "#a9cf8f", "garden", "straw", "#d9776a", None, "leaf"),
    "mimo_wave": (3, "#c3aee6", "wave", None, "#f2c14e", None, "#ff9d7c"),
    "mimo_sit": (4, "#f2d37e", "sit", None, "#7f9ed0", None, "leaf"),
    "mimo_cap": (5, "#eda0a8", "stand", "cap", "#6f9a58", None, "leaf"),
    "mimo_seller": (6, "#9fbfe3", "stand", "straw", "#e8705f", "#e8c9a0", "leaf"),
    "mimo_child": (7, "#f6c39c", "wave", None, "#a87cc4", None, "#f29ab5"),
}


def duck(p, rng, colour="#f4c95d", swimming=True):
    c = linear(colour)
    y = 0.0 if swimming else 0.06
    p.o.ball((0, y + 0.045, 0), (0.085, 0.065, 0.125), FLAT, c, 7, 11)
    p.o.tube([(0, y + 0.07, -0.09), (0, y + 0.115, -0.155)], [0.04, 0.004], FLAT, c * 0.9, 6)
    p.o.ball((0, y + 0.145, 0.085), 0.056, FLAT, c * 1.08, 7, 10)
    p.o.ball((0, y + 0.133, 0.145), (0.028, 0.012, 0.035), FLAT, linear("#ee8a3c"), 4, 7)
    for s in (-1, 1):
        p.o.ball((s * 0.03, y + 0.16, 0.128), 0.0085, FLAT, linear(EYE), 3, 5)
        p.o.ball((s * 0.074, y + 0.065, -0.01), (0.022, 0.035, 0.075), FLAT, c * 0.86, 5, 8)
        if not swimming:
            p.o.tube([(s * 0.03, 0.07, 0), (s * 0.03, 0.008, 0.01)], 0.009, FLAT, linear("#ee8a3c"), 4)


def hen(p, rng, colour="#c98557"):
    c = linear(colour)
    p.o.ball((0, 0.125, -0.01), (0.09, 0.09, 0.115), FLAT, c, 7, 11)
    p.o.ball((0, 0.225, 0.08), 0.052, FLAT, c * 1.1, 7, 10)
    p.o.lathe([(0.016, 0), (0.0, 0.04)], (0, 0.225, 0.135), FLAT, linear("#f2b33c"), 6, rot=rot_x(math.pi / 2))
    for k in range(3):
        p.o.ball((0, 0.278 - abs(k - 1) * 0.008, 0.06 + k * 0.022), 0.015, FLAT, linear("#e2574c"), 3, 6)
    p.o.tube([(0, 0.15, -0.09), (0, 0.24, -0.16)], [0.055, 0.008], FLAT, c * 0.75, 6)
    for s in (-1, 1):
        p.o.ball((s * 0.027, 0.238, 0.122), 0.0075, FLAT, linear(EYE), 3, 5)
        p.o.tube([(s * 0.035, 0.06, 0), (s * 0.035, 0.0, 0.01)], 0.008, FLAT, linear("#f2b33c"), 4)


def sheep(p, rng, lod=0):
    wool = linear("#e9dcc4")  # cream, well under the hero's white
    for k in range(22 if lod == 0 else 1):
        a, u = rng.uniform(0, math.tau), rng.uniform(-1, 1)
        q = np.array([math.cos(a) * 0.17 * math.sqrt(1 - u * u), 0.33 + u * 0.13, math.sin(a) * 0.25 * math.sqrt(1 - u * u)])
        p.o.ball(q, 0.105, FLAT, wool * rng.uniform(0.92, 1.06), 4, 7)
    if lod:
        p.o.ball((0, 0.33, 0), (0.23, 0.19, 0.31), FLAT, wool, 3, 6)
    face = linear("#6d5663")
    p.o.ball((0, 0.4, 0.32), (0.09, 0.1, 0.095), FLAT, face, 6, 9)
    p.o.ball((0, 0.49, 0.29), 0.075, FLAT, wool, 4, 7)
    for s in (-1, 1):
        p.o.ball((s * 0.11, 0.42, 0.29), (0.055, 0.022, 0.03), FLAT, face, 4, 6)
        p.o.ball((s * 0.034, 0.42, 0.408), 0.011, FLAT, linear("#f6e7cf"), 3, 5)
        p.o.ball((s * 0.034, 0.42, 0.417), 0.0065, FLAT, linear(EYE), 3, 5)
        for z in (-0.13, 0.13):
            p.o.tube([(s * 0.1, 0.22, z), (s * 0.1, 0.0, z)], 0.028, FLAT, face, 5)


def snail(p, rng):
    skin = linear("#d9c39a")
    p.o.tube([(0, 0.012, -0.07), (0, 0.018, 0.04), (0, 0.055, 0.075)], [0.008, 0.02, 0.016], FLAT, skin, 7)
    for k, r in enumerate((0.05, 0.036, 0.022)):
        p.o.ball((0, 0.055 + k * 0.012, -0.012 - k * 0.006), (r * 0.62 + k * 0.01, r, r), FLAT,
                 linear(["#c9784f", "#e2a367", "#c9784f"][k]), 6, 10)
    for s in (-1, 1):
        p.o.tube([(s * 0.008, 0.06, 0.075), (s * 0.02, 0.095, 0.09)], 0.0035, FLAT, skin, 4)
        p.o.ball((s * 0.02, 0.098, 0.092), 0.007, FLAT, linear(EYE), 3, 5)


def butterflies(p, rng, at, n=4, spread=1.2):
    for _ in range(n):
        q = np.asarray(at, float) + [rng.uniform(-spread, spread), rng.uniform(0.4, 1.3), rng.uniform(-spread, spread)]
        col = linear(rng.choice(["#ffb14e", "#c9b0f5", "#ff8fa8", "#ffe27a"]))
        a = rng.uniform(0, math.tau)
        for s in (-1, 1):
            d = rot_y(a) @ [s, 0.55, 0]
            for dz, size in ((0.018, 0.065), (-0.025, 0.045)):
                flora.leaves(p.f, [q], [d + rot_y(a) @ [0, 0, dz * 20]], [[0, 1, 0]], [size], [size * 0.85], [col], 0.5, 0.05)


# ---- traces of life ----------------------------------------------------------

def wheelbarrow(p, rng, lod=0):
    wood = linear("#c08d63")
    p.o.box((0.46, 0.04, 0.6), (0, 0.27, 0), PLANK, wood, 0.01)
    for s in (-1, 1):
        p.o.box((0.035, 0.17, 0.62), (s * 0.25, 0.36, 0), PLANK, wood * 1.1, 0.012, rot=rot_z(-s * 0.18))
        p.o.tube([(s * 0.17, 0.27, 0.34), (s * 0.2, 0.34, -0.62)], 0.022, PLANK, wood * 0.8, 5)
        p.o.box((0.035, 0.27, 0.035), (s * 0.18, 0.135, -0.24), PLANK, wood * 0.7)
    p.o.box((0.46, 0.17, 0.035), (0, 0.36, 0.31), PLANK, wood, 0.012)
    p.o.lathe([(0.001, -0.03), (0.13, -0.03), (0.14, 0), (0.13, 0.03), (0.001, 0.03)], (0, 0.14, 0.38), PLANK,
              wood * 0.6, 14, rot=rot_z(math.pi / 2))
    p.o.ball((0, 0.33, 0), (0.2, 0.09, 0.26), FLAT, linear("#6e5340"), 4, 9)
    for k in range(7):
        flora.flower_patch(p.f, rng, (rng.uniform(-0.14, 0.14), 0.37, rng.uniform(-0.2, 0.2)), 0.05, 2, 0.08)


def woodpile(p, rng, lod=0):
    for row in range(4):
        for i in range(7 - row):
            x = -0.42 + row * 0.07 + i * 0.14 + rng.uniform(-0.01, 0.01)
            z = rng.uniform(-0.02, 0.02)
            r = 0.066
            p.o.tube([(x, r + row * 0.115, z - 0.2), (x, r + row * 0.115, z + 0.2)], r, 10, linear("#a9876c"), 8)
            p.o.lathe([(0.001, 0), (r * 0.95, 0.002)], (x, r + row * 0.115, z + 0.2), PLANK, linear("#e8c192"), 8,
                      rot=rot_x(math.pi / 2))


def picnic(p, rng, lod=0):
    for i in range(6):
        for j in range(5):
            col = linear("#e8766a" if (i + j) % 2 else "#f4e3c4")
            x, z = -0.6 + i * 0.2, -0.5 + j * 0.2
            p.o.quad((x, 0.022, z + 0.2), (x + 0.2, 0.022, z + 0.2), (x + 0.2, 0.022, z), (x, 0.022, z), LINEN, col,
                     normal=(0, 1, 0))
    p.o.lathe([(0.001, 0.025), (0.13, 0.03), (0.16, 0.16), (0.14, 0.16)], (-0.25, 0, -0.1), LINEN, linear("#b98a55"), 12)
    p.o.tube([(-0.39, 0.16, -0.1), (-0.25, 0.32, -0.1), (-0.11, 0.16, -0.1)], 0.012, PLANK, linear("#9c7456"), 5)
    for k in range(4):
        p.o.ball((-0.25 + rng.uniform(-0.07, 0.07), 0.16, -0.1 + rng.uniform(-0.07, 0.07)), 0.045, FLAT,
                 linear(rng.choice(["#e2574c", "#d49a52", "#8cbf4a"])), 4, 8)
    p.o.ball((0.2, 0.07, 0.12), (0.1, 0.055, 0.065), FLAT, linear("#d49a52"), 5, 9)
    for x, z in ((0.05, -0.22), (0.35, -0.05)):
        p.o.lathe([(0.001, 0.025), (0.035, 0.03), (0.048, 0.11), (0.038, 0.11)], (x, 0, z), FLAT, linear("#8fc1c4"), 9)


def beehive(p, rng, lod=0):
    for x in (-0.1, 0.1):
        p.o.box((0.05, 0.25, 0.05), (x, 0.125, 0), PLANK, linear("#8d684c"))
    p.o.box((0.38, 0.04, 0.34), (0, 0.27, 0), PLANK, linear("#a9815f"), 0.01)
    p.o.lathe([(0.17, 0.29), (0.19, 0.35), (0.16, 0.37), (0.18, 0.43), (0.15, 0.45), (0.165, 0.51), (0.12, 0.54),
               (0.125, 0.58), (0.06, 0.65), (0.001, 0.66)], (0, 0, 0), LINEN, linear("#e0ae55"), 14 if lod == 0 else 7)
    p.o.ball((0, 0.33, 0.175), (0.035, 0.028, 0.012), FLAT, linear("#4b3326"), 4, 8)
    for _ in range(0):
        q = np.array([rng.uniform(-0.35, 0.35), rng.uniform(0.3, 0.8), rng.uniform(-0.1, 0.4)])
        p.o.ball(q, (0.014, 0.012, 0.018), FLAT, linear("#f4c02c"), 3, 5)


def mailbox(p, rng, lod=0):
    """Cast iron pillar box of the early 1900s: moulded foot, slot under a hood, domed cap."""
    red, iron = linear("#9c2f28"), linear("#2a2a2c")
    n = 18 if lod == 0 else 6
    p.o.lathe([(0.13, 0), (0.13, 0.05), (0.11, 0.065), (0.1, 0.09)], (0, 0, 0), METAL, iron, n)
    p.o.lathe([(0.1, 0.09), (0.1, 0.72), (0.115, 0.735), (0.115, 0.76), (0.095, 0.775)], (0, 0, 0), METAL, red, n)
    p.o.lathe([(0.125, 0.775), (0.11, 0.81), (0.07, 0.845), (0.025, 0.86), (0.001, 0.862)], (0, 0, 0), METAL, red, n)
    if lod == 0:
        p.o.ball((0, 0.875, 0), 0.022, METAL, red, 6, 10)
        p.o.box((0.12, 0.016, 0.02), (0, 0.66, 0.098), METAL, iron, 0.004)
        p.o.box((0.15, 0.022, 0.04), (0, 0.688, 0.103), METAL, red, 0.008)
        p.o.box((0.11, 0.07, 0.008), (0, 0.55, 0.099), FLAT, linear("#efe6d0"), 0.003)
        for y in (0.17, 0.46):  # door hinges
            p.o.box((0.012, 0.05, 0.012), (-0.07, y, 0.074), METAL, iron, 0.003)


def chalk(p, rng, lod=0):  # not placed: read as a debug marker
    """A child's chalk drawing left on the paving: a sun and a hopscotch."""
    def line(pts, col):
        p.o.tube([(x, 0.047, z) for x, z in pts], 0.008, FLAT, linear(col), 3)
    a = np.linspace(0, math.tau, 13)
    line([(math.cos(t) * 0.14 - 0.45, math.sin(t) * 0.14) for t in a], "#ffe27a")
    for t in a[::2]:
        line([(math.cos(t) * 0.18 - 0.45, math.sin(t) * 0.18), (math.cos(t) * 0.27 - 0.45, math.sin(t) * 0.27)], "#ffb17a")
    for k, (x, z) in enumerate(((0.2, 0.3), (0.2, 0.06), (0.08, -0.18), (0.32, -0.18), (0.2, -0.42))):
        line([(x - 0.11, z - 0.11), (x + 0.11, z - 0.11), (x + 0.11, z + 0.11), (x - 0.11, z + 0.11), (x - 0.11, z - 0.11)],
             ["#f4a6c0", "#bfe0f0", "#d8f0b8"][k % 3])


def open_book(p, rng, lod=0):
    p.o.box((0.16, 0.014, 0.22), (-0.082, 0.0, 0), FLAT, linear("#f2e3c6"), rot=rot_z(-0.12))
    p.o.box((0.16, 0.014, 0.22), (0.082, 0.0, 0), FLAT, linear("#ead9b8"), rot=rot_z(0.12))


def scarecrow(p, rng, lod=0):
    wood = linear("#8d684c")
    p.o.tube([(0, 0, 0), (0, 1.05, 0)], 0.035, PLANK, wood, 6)
    p.o.tube([(-0.42, 0.82, 0), (0.42, 0.82, 0)], 0.025, PLANK, wood, 6)
    p.o.lathe([(0.2, 0.45), (0.13, 0.86), (0.05, 0.9)], (0, 0, 0), LINEN, linear("#d9776a"), 10)
    p.o.ball((0, 1.06, 0), 0.13, LINEN, linear("#e8cf9a"), 6, 10)
    p.o.lathe([(0.24, 1.13), (0.11, 1.16), (0.07, 1.27), (0.001, 1.29)], (0, 0, 0), LINEN, linear("#b98a55"), 12)
    for s in (-1, 1):
        p.o.ball((s * 0.045, 1.07, 0.122), 0.014, FLAT, linear(EYE), 3, 5)
        flora.blades(p.f, rng, (s * 0.43, 0.8, 0), 8, 0.09, 0.02, ["#e3c265"], 0.2, 0.01)
    p.o.tube([(-0.04, 1.02, 0.12), (0, 1.0, 0.13), (0.04, 1.02, 0.12)], 0.006, FLAT, linear(EYE), 3)


# ---- corners that tell a story ------------------------------------------------

def basket(p, rng, at, r, fill, n=9):
    at = np.asarray(at, float)
    wick = linear("#b98a55")
    p.o.lathe([(0.001, 0), (r * 0.72, 0.005), (r, r * 0.95), (r * 0.9, r * 0.95), (r * 0.66, 0.03)], at, LINEN, wick, 14)
    for y in (0.22, 0.5, 0.78, 0.98):
        k = 0.72 + 0.28 * y
        p.o.lathe([(r * k + 0.004, y * r * 0.95 - 0.008), (r * k + 0.012, y * r * 0.95), (r * k + 0.004, y * r * 0.95 + 0.008)],
                  at, PLANK, wick * 0.8, 14)
    for _ in range(n):
        a, d = rng.uniform(0, math.tau), math.sqrt(rng.random()) * r * 0.66
        p.o.ball(at + [math.cos(a) * d, r * 0.9 + rng.uniform(-0.01, 0.035), math.sin(a) * d], r * 0.27, FLAT,
                 linear(rng.choice(fill)), 4, 7)


def workshop(p, rng, lod=0):
    """A joiner's bench against a wall (the wall is at -Z)."""
    wood, iron = linear("#c08d63"), linear("#4a4450")
    for i in range(3):
        p.o.box((0.92, 0.05, 0.12), (0, 0.46, -0.11 + i * 0.125), PLANK, wood * rng.uniform(0.9, 1.1), 0.012)
    for x in (-0.4, 0.4):
        for z in (-0.13, 0.15):
            p.o.box((0.055, 0.44, 0.055), (x, 0.22, z), PLANK, wood * 0.7, 0.008)
    p.o.box((0.82, 0.035, 0.3), (0, 0.17, 0.01), PLANK, wood * 0.8, 0.008)
    for x in (-0.42, 0.42):
        p.o.box((0.045, 1.0, 0.035), (x, 0.5, -0.215), PLANK, wood * 0.65)
    p.o.box((0.9, 0.05, 0.035), (0, 0.98, -0.2), PLANK, wood * 0.75, 0.01)
    for i, x in enumerate((-0.34, -0.17, 0.0, 0.17, 0.34)):
        p.o.tube([(x, 0.97, -0.17), (x, 0.82, -0.17)], 0.014, PLANK, wood * 1.15, 6)
        if i % 3 == 0:
            p.o.box((0.11, 0.045, 0.035), (x, 0.8, -0.17), METAL, iron, 0.008)
        elif i % 3 == 1:
            p.o.box((0.05, 0.15, 0.008), (x, 0.73, -0.17), METAL, linear("#aab4bc"))
        else:
            p.o.tube([(x, 0.82, -0.17), (x, 0.69, -0.17)], 0.007, METAL, iron, 5)
    p.o.box((0.17, 0.055, 0.075), (-0.2, 0.515, 0.02), PLANK, wood * 0.65, 0.018, rot=0.4)
    p.o.box((0.3, 0.035, 0.09), (0.16, 0.5, 0.05), PLANK, linear("#e8c192"), 0.006, rot=-0.2)
    for _ in range(14):  # shavings
        q = np.array([rng.uniform(-0.45, 0.45), 0.012, rng.uniform(0.0, 0.42)])
        a = rng.uniform(0, 6)
        p.o.tube([q, q + [math.cos(a) * 0.025, 0.02, math.sin(a) * 0.025], q + [math.cos(a) * 0.05, 0, math.sin(a) * 0.05]],
                 0.006, FLAT, linear("#f0cf9a"), 3)
    basket(p, rng, (0.56, 0, 0.14), 0.13, ["#b98a62", "#d3a676"], 6)


def washing(p, rng, lod=0):
    wood = linear("#b07f58")
    p.o.lathe([(0.001, 0.02), (0.2, 0.02), (0.25, 0.25), (0.22, 0.25), (0.18, 0.06)], (0, 0, 0), PLANK, wood, 18)
    for y, r in ((0.08, 0.214), (0.2, 0.24)):
        p.o.lathe([(r, y - 0.014), (r + 0.01, y), (r, y + 0.014)], (0, 0, 0), METAL, linear("#4a4450"), 18)
    p.o.lathe([(0.001, 0.19), (0.215, 0.195)], (0, 0, 0), FLAT, linear("#bfe0ea"), 18)
    for _ in range(14):
        a, r = rng.uniform(0, math.tau), rng.uniform(0, 0.18)
        p.o.ball((math.cos(a) * r, 0.2, math.sin(a) * r), rng.uniform(0.015, 0.04), FLAT, linear("#eaf2f2"), 3, 6)
    p.o.box((0.16, 0.34, 0.025), (0.06, 0.27, -0.17), PLANK, linear("#e8c192"), 0.008, rot=rot_x(-0.35))
    for i in range(6):
        p.o.tube([(-0.0, 0.2 + i * 0.033, -0.145 - i * 0.012), (0.12, 0.2 + i * 0.033, -0.145 - i * 0.012)], 0.008, METAL,
                 linear("#aab4bc"), 4)
    basket(p, rng, (0.46, 0, 0.05), 0.15, ["#e8b0a0"], 0)
    for k, col in enumerate(("#e8766a", "#f4e3c4", "#8fb6d6", "#f2d37e")):
        p.o.box((0.2, 0.04, 0.16), (0.46 + rng.uniform(-0.02, 0.02), 0.14 + k * 0.035, 0.05), LINEN, linear(col), 0.018,
                rot=rng.uniform(-0.4, 0.4))


def garden_tools(p, rng, lod=0):
    wood = linear("#c9996c")
    for i, x in enumerate((-0.22, 0.0, 0.2)):
        top = np.array([x + 0.03, 0.82, -0.1])
        foot = np.array([x, 0.03, 0.1])
        p.o.tube([foot, top], 0.016, PLANK, wood, 7)
        if i == 0:  # rake
            p.o.box((0.2, 0.025, 0.03), foot + [0, 0.02, 0], PLANK, wood * 0.8, 0.006)
            for k in range(7):
                p.o.tube([foot + [-0.09 + k * 0.03, 0.02, 0.01], foot + [-0.09 + k * 0.03, -0.025, 0.025]], 0.006, PLANK,
                         wood * 0.7, 4)
        elif i == 1:  # spade
            p.o.box((0.12, 0.17, 0.018), foot + [0, 0.06, -0.01], METAL, linear("#9fb0b8"), 0.008, rot=rot_x(-0.25))
            p.o.box((0.09, 0.03, 0.03), top, PLANK, wood * 0.8, 0.01)
        else:  # broom
            p.o.tube([foot + [0, 0.17, -0.04], foot], [0.028, 0.085], LINEN, linear("#e3b95e"), 10)
    at = np.array([0.42, 0.0, 0.06])
    p.o.lathe([(0.001, 0), (0.085, 0), (0.09, 0.15), (0.075, 0.16)], at, METAL, linear("#8fb6c4"), 14)
    p.o.tube([at + [0.08, 0.04, 0], at + [0.2, 0.17, 0]], [0.022, 0.012], METAL, linear("#8fb6c4"), 6)
    p.o.tube([at + [-0.08, 0.13, 0], at + [-0.04, 0.23, 0], at + [0.05, 0.16, 0]], 0.01, METAL, linear("#8fb6c4"), 5)
    for k in range(3):
        kit.pot(p, rng, (-0.44 - (k % 2) * 0.02, k * 0.075, 0.08), 0.55, lod, bloom=False) if k == 0 else p.o.lathe(
            [(0.05, 0), (0.072, 0.1), (0.08, 0.1), (0.08, 0.12), (0.06, 0.12)], (-0.44, 0.05 + k * 0.05, 0.08), kit.CLAY,
            linear("#c9704c"), 12)


def baskets(p, rng, lod=0):
    basket(p, rng, (-0.2, 0, 0), 0.17, ["#e2574c", "#f2a93b", "#e2574c"], 14)
    basket(p, rng, (0.17, 0, 0.08), 0.14, ["#8cbf4a", "#a9cf6a"], 10)
    basket(p, rng, (0.05, 0, -0.22), 0.12, ["#a8577e", "#8a5a9c"], 9)
    kit.sack(p, rng, (-0.46, 0, -0.14), lod)
    for _ in range(3):
        p.o.ball((rng.uniform(-0.1, 0.4), 0.032, rng.uniform(0.2, 0.32)), 0.034, FLAT, linear("#e2574c"), 4, 7)


def pebbles(p, rng, lod=0):
    """Small rounded stones, fifteen triangles each."""
    for _ in range(9 if lod == 0 else 3):
        r = rng.uniform(0.016, 0.055)
        x, z, turn = rng.uniform(-0.2, 0.2), rng.uniform(-0.16, 0.16), rng.uniform(0, 6.3)
        col = linear(rng.choice(["#b9b0a4", "#a7a19e", "#cabfac", "#97a07c"]))
        pts, nrm = [(x, r * 0.75, z)], [(0, 1, 0)]
        for scale, up, lean in ((0.75, 0.55, 0.6), (1.0, -0.1, 1.5)):
            for i in range(5):
                a = turn + i * math.tau / 5
                q = r * scale * rng.uniform(0.8, 1.2)
                pts.append((x + math.cos(a) * q, r * up, z + math.sin(a) * q * 0.85))
                nrm.append((math.cos(a) * lean, 1, math.sin(a) * lean))
        idx = []
        for i in range(5):
            j = (i + 1) % 5
            idx += [(0, 1 + i, 1 + j), (1 + i, 6 + i, 6 + j), (1 + i, 6 + j, 1 + j)]
        p.o.add(pts, nrm, (1, 0, 0), [(q[0], q[2]) for q in pts], col, STONE, idx)
