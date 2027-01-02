#!/usr/bin/env python3
"""Writes the farthest points of every scanned kit, from its real meshes, for the
core tests. python3 scripts/nature_extremes.py art/nature/out core/tests/data/nature_extremes.txt"""
import json
import pathlib
import sys

import numpy as np

from cook_nature import class_of, reach, read_glb

source, result = map(pathlib.Path, sys.argv[1:])
lines = []
for name, entry in json.loads((source / "catalog.json").read_text())["kit"].items():
    if class_of(name, entry["category"]) is None:
        continue
    p = np.concatenate([read_glb(source / level[k]["file"])["POSITION"]
                        for level in entry["lods"] for k in ("opaque", "foliage") if k in level])
    height = entry["height"]
    picks = [np.linalg.norm(p - [0, height / 2, 0], axis=1).argmax(), np.hypot(p[:, 0], p[:, 2]).argmax(),
             p[:, 1].argmax(), p[:, 1].argmin()]
    picks += [(p[:, 0] * np.cos(a) + p[:, 2] * np.sin(a)).argmax() for a in np.arange(8) * np.pi / 4]
    points = " ".join(",".join(f"{x:.4f}" for x in p[i]) for i in dict.fromkeys(picks))
    lines.append(f"{name} {height} {entry['radius']} {reach(name, p, height)} {points}")
result.write_text("\n".join(lines) + "\n")
print(f"{result}: {len(lines)} kits")
