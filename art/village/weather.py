"""Weather on the outside of the houses, in the vertex colour (free per frame):
soil splashed at the foot, runs under the sills, moss on the shaded walls and a
mortar bed where stone or brick meets the render. Only the near level is
painted; the far levels take their colours from it (lodcolour.py)."""
import random

import numpy as np
from scipy.spatial import cKDTree

import flora
from mesh import BRICK, GLASS, PLANK, PLASTER, RUBBLE, STONE, linear
from realism import _noise

EDGE, FINE = 0.36, 0.13  # longest edge of a wall triangle, away from and next to a joint


def split(part, stones):
    attrs, idx = [np.asarray(a) for a in part[:6]], part[6]
    for _ in range(9):
        p = attrs[0]
        e = np.stack([np.linalg.norm(p[idx[:, (k + 1) % 3]] - p[idx[:, k]], axis=1) for k in range(3)], 1)
        limit = np.full(len(idx), EDGE)
        if stones is not None:
            near = stones.query(p[idx].mean(axis=1), distance_upper_bound=0.4)[0]
            limit[near < np.maximum(e.max(1) * 0.45, 0.07)] = FINE
        long = e.max(1) > limit
        if not long.any():
            break
        k = e[long].argmax(1)
        tri, rows = idx[long], np.arange(long.sum())
        a, b, c = tri[rows, k], tri[rows, (k + 1) % 3], tri[rows, (k + 2) % 3]
        pairs, inverse = np.unique(np.sort(np.stack([a, b], 1), 1), axis=0, return_inverse=True)
        m = len(p) + inverse.reshape(-1)
        attrs = [np.concatenate([x, (x[pairs[:, 0]] + x[pairs[:, 1]]) / 2]) for x in attrs]
        idx = np.concatenate([idx[~long], np.stack([a, m, c], 1), np.stack([m, b, c], 1)])
    return attrs, idx


def windows(mesh):
    """(centre, outward normal, half width, sill height) of every pane."""
    out = []
    for part in mesh.parts:
        if int(part[5][0, 0]) == GLASS and len(part[0]) >= 4:
            p, n = part[0], part[1].mean(axis=0)
            lo, hi = p.min(0), p.max(0)
            out.append(((lo + hi) / 2, n, max(hi[0] - lo[0], hi[2] - lo[2]) / 2, lo[1]))
    return out


def skirt(piece):
    """Pebbles and tufts where a wall meets the ground, so that no house looks
    set down on it."""
    rng = random.Random(len(piece.o.parts))
    base = []
    for part in piece.o.parts:
        if int(part[5][0, 0]) not in (PLASTER, RUBBLE, STONE, BRICK):
            continue
        p, n = part[0], part[1]
        for a, b, c in part[6]:
            if abs(n[a][1]) > 0.3:
                continue
            for i, j in ((a, b), (b, c), (c, a)):
                if abs(p[i][1]) < 0.03 and abs(p[j][1]) < 0.03:
                    base.append((p[i], p[j], n[a]))
    for a, b, n in base:
        length = np.linalg.norm(b - a)
        for _ in range(int(length * 4 + rng.random())):
            q = a + (b - a) * rng.random() + n * rng.uniform(0.0, 0.07)
            q[1] = 0.004
            if rng.random() < 0.72:
                r = rng.uniform(0.008, 0.028)
                piece.o.ball(q, (r, r * 0.55, r * rng.uniform(0.7, 1.3)), STONE,
                             linear(rng.choice(["#8d857a", "#a89d8c", "#6f6a62"])), 2, 5)
            else:
                flora.blades(piece.f, rng, q, 7, rng.uniform(0.07, 0.13), 0.05)


def apply(piece):
    mesh = piece.o
    stones = [part[0][part[6]] for part in mesh.parts if int(part[5][0, 0]) in (STONE, BRICK, RUBBLE)
              and int(part[5][0, 0]) != PLASTER and np.ptp(part[0], axis=0).max() < 0.7]
    if stones:  # corners and edge middles of every small stone or brick
        t = np.concatenate(stones)
        stones = cKDTree(np.concatenate([t.reshape(-1, 3), (t + np.roll(t, 1, axis=1)).reshape(-1, 3) / 2,
                                         t.mean(axis=1)]))
    else:
        stones = None
    skirt(piece)
    panes = windows(mesh)
    for i, part in enumerate(mesh.parts):
        layer = int(part[5][0, 0])
        if layer not in (PLASTER, STONE, RUBBLE, BRICK, PLANK):
            continue
        if layer == PLASTER:
            (p, n, t, uv, c, uv2), idx = split(part, stones)
        else:  # stones, bricks and boards are already small
            p, n, t, uv, c, uv2, idx = part
        rgb = c[:, :3].copy()
        upright = np.abs(n[:, 1]) < 0.7
        h = p[:, 1]
        splash = np.clip(1 - h / (0.22 + 0.3 * _noise(p, 0.19, 11)), 0, 1) * upright
        splash *= 0.55 + 0.7 * _noise(p, 0.045, 12)
        rgb *= 1 - np.clip(splash, 0, 1)[:, None] * [0.34, 0.42, 0.52]
        shade = (n[:, 2] < -0.6) | (n[:, 0] < -0.7)
        moss = shade * np.clip((_noise(p, 0.13, 13) - 0.48) * 4, 0, 1) * np.clip(1 - h / 0.65, 0, 1)
        rgb *= 1 - moss[:, None] * [0.42, 0.2, 0.55]
        if layer == PLASTER:
            for centre, normal, half, sill in panes:
                side = np.array([normal[2], 0.0, -normal[0]])
                d = p - centre
                along, depth, drop = d @ side, d @ normal, sill - 0.06 - h
                on = (n @ normal > 0.8) & (np.abs(depth) < 0.4) & (drop > 0) & (drop < 0.8) & (np.abs(along) < half + 0.14)
                if not on.any():
                    continue
                ends = np.exp(-((np.abs(along) - half - 0.05) / 0.06) ** 2)  # water leaves a sill by its ends
                run = np.clip((_noise(p * [1, 0.08, 1], 0.035, 14) - 0.45) * 3, 0, 1) * 0.6 + ends * 0.7
                run *= np.clip(1 - drop / 0.8, 0, 1) * on
                rgb *= 1 - np.clip(run, 0, 1)[:, None] * [0.2, 0.23, 0.27]
            if stones is not None:
                d = stones.query(p, distance_upper_bound=0.3)[0]
                reach = 0.03 + 0.09 * _noise(p, 0.07, 15)  # a ragged edge, not a halo
                bed = (d < reach) * upright
                grain = 0.55 + 0.22 * _noise(p, 0.02, 16)
                lum = rgb @ [0.3, 0.59, 0.11]
                rgb = np.where(bed[:, None], (lum * grain)[:, None] * [1.08, 1.0, 0.86], rgb)
        c = c.copy()
        c[:, :3] = np.clip(rgb, 0, 1)
        mesh.parts[i] = (p, n, t, uv, c, uv2, idx)
