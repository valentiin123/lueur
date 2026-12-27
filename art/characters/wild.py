#!/usr/bin/env python3
"""The wild animals of the west wood (docs/design/carte.md): rabbit and roe deer, built with animals.py.

    python3 art/characters/wild.py   -> build/animal_{rabbit,deer}.glb and _lod1.glb

Same skeleton and clips as the pets, plus `peck`: head down, grazing, looped.
"""
import os

import numpy as np

from animals import TAU, build, quad_clips, quadruped
from common import BUILD, keys, lin, qx, qy, ramp


def rabbit_colour(p, n, info, rng):
    x, y, z = p.T
    base = np.tile(lin("9A7C5C"), (len(p), 1)) * rng.uniform(0.85, 1.12, len(p))[:, None]
    belly = ramp(0.2, 0.8, -n[:, 1])[:, None]
    base += (lin("E6DACB") - base) * belly * 0.8
    scut = ((z < -0.12) & (y > 0.09))[:, None]                                    # the white tail
    return np.where(scut, lin("F4F0E8"), base)


def deer_colour(p, n, info, rng):
    x, y, z = p.T
    base = np.tile(lin("A0663A"), (len(p), 1)) * rng.uniform(0.9, 1.08, len(p))[:, None]
    base += (lin("D9BF98") - base) * ramp(0.2, 0.9, -n[:, 1])[:, None]
    muzzle = (1 - ramp(0.03, 0.07, np.linalg.norm(p - info["muzzle"], axis=1)))[:, None]
    base += (lin("2A1D16") - base) * muzzle
    base += (lin("5A3B26") - base) * (1 - ramp(0.10, 0.30, y))[:, None]           # dark shins
    rump = ((z < -0.36) & (y > 0.55))[:, None]
    return np.where(rump, lin("EFE6D6"), base)


def grazing(b, s, neck, head, chest):
    """`quad_clips` plus a loop with the head in the grass, nibbling."""
    out = quad_clips(b, s)
    ix = b.names.index
    t, q = keys(4.0, 30, len(b.names))
    k = ramp(0.0, 0.8, t) * (1 - ramp(3.2, 4.0, t))
    nibble = 0.07 * np.sin(TAU * t * 2.5) * k
    q[:, ix("chest")] = qx(chest * k)
    q[:, ix("neck")] = qx(neck * k)
    q[:, ix("head")] = qx(head * k + nibble)
    for side, o in (("L", 0.0), ("R", 1.7)):
        q[:, ix("ear." + side)] = qy(0.2 * np.sin(TAU * t / 2.0 + o))
    out["peck"] = {"t": t, "rot": q}
    return out


def pair(name, shape, colour, neck, head, chest, look):
    b, info = quadruped(shape)
    for lod in (0, 1):
        build(name, b, info, colour, grazing(b, shape, neck, head, chest), look, lod=lod)


def main():
    os.makedirs(BUILD, exist_ok=True)
    rabbit = dict(height=0.13, length=0.16, girth=0.070, leg=0.018, neck=(0, 0.035, 0.035), skull=0.048,
                  muzzle=0.0, nose=0.34, ear=(0.016, 0.115, -0.030), earbase=0.022,
                  tail=((0, 0.015, -0.018), (0, 0.012, -0.012), (0, 0.006, -0.006)), tailr=0.028, walk=0.6,
                  run=0.32, wag=0)
    pair("rabbit", rabbit, rabbit_colour, 0.9, -0.2, 0.25,
         dict(voxel=0.0042, skin_tris=1800, soft=0.010, strands=1400, fur=0.020, width=0.0024, stand=0.45,
              eye=0.0100, iris="140C08", nose=0.006, nosecol="8A5A58"))
    deer = dict(height=0.70, length=0.66, girth=0.165, leg=0.036, neck=(0, 0.31, 0.17), skull=0.085,
                muzzle=0.075, nose=0.34, ear=(0.075, 0.095, -0.025), earbase=0.052,
                tail=((0, -0.01, -0.035), (0, -0.02, -0.025), (0, -0.02, -0.015)), tailr=0.034, walk=1.1,
                run=0.55, wag=0)
    pair("deer", deer, deer_colour, 2.45, -0.75, 0.15,
         dict(voxel=0.011, skin_tris=3600, soft=0.024, strands=1800, fur=0.030, width=0.0060, stand=0.25,
              eye=0.0170, iris="140C08", nose=0.022, nosecol="120E0C"))


if __name__ == "__main__":
    main()
