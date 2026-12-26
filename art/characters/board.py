#!/usr/bin/env python3
"""Boards of the inhabitants: one image each (views, walk, both occupations, far level) and the line-up.

    xvfb-run -a python3 art/characters/board.py OUT_DIR [name ...]
"""
import os
import sys

from preview import Stage, grid, label, load
from residents import SPECS


def main():
    out, names = sys.argv[1], sys.argv[2:] or list(SPECS)
    os.makedirs(out, exist_ok=True)
    stage = Stage()
    for name in names:
        model, far = load(f"res_{name}.glb"), load(f"res_{name}_lod1.glb")
        cells = []
        for m, clip, at, az, text in (
                (model, "idle", 0.0, 0, "face"), (model, "idle", 0.0, 90, "profil"), (model, "idle", 0.0, 150, "dos"),
                (far, "idle", 0.0, 30, "lointain"), (model, "walk", 0.0, 90, "marche 0"), (model, "walk", 0.25, 90, "marche 1/4"),
                (model, "walk", 0.5, 90, "marche 1/2"), (model, "walk", 0.75, 90, "marche 3/4"), (model, "work", 0.2, 35, "work .2"),
                (model, "work", 0.5, 35, "work .5"), (model, "tend", 0.25, 35, "tend .25"), (model, "tend", 0.55, 35, "tend .55")):
            image = stage.render([dict(model=m, clip=clip, time=at * m.duration(clip))], (420, 480), az=az, fit=1.12)
            cells.append(label(image, f"{name} {text}"))
        grid(cells, 4).save(os.path.join(out, f"{name}.png"))
    if not sys.argv[2:]:
        actors, x = [], 0.0
        for name in names:
            actors.append(dict(model=load(f"res_{name}.glb"), clip="idle", pos=(x, 0, 0), yaw=12))
            x += 0.55
        stage.render(actors, (1800, 560), fov=20, fit=1.05).save(os.path.join(out, "ensemble.png"))


if __name__ == "__main__":
    main()
