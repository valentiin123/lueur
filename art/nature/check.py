#!/usr/bin/env python3
"""Checks out/ and prints the budgets of the pack. Exit status 1 on any failure."""

import json
import pathlib
import sys

import numpy as np

from catalogue import MATERIALS
from render import OUT, read_glb

# Largest triangle count accepted per category and level.
LIMITS = {"tree": (14000, 3600), "bush": (3500, 900), "grass": (650, 220), "plant": (1600, 380), "moss": (1000, 240),
          "rock": (5100, 1300, 260), "pebble": (240, 60), "wood": (6100, 1500, 320), "litter": (420, 70)}
TEXTURE_BUDGET_MB, MESH_BUDGET_MB = 150, 30


def astc_mb(size, block, layers=1):
    total, s = 0, size
    while s >= 4:
        total += ((s + block - 1) // block) ** 2 * 16
        s //= 2
    return total * layers / 1e6


def main():
    catalog = json.loads((OUT / "catalog.json").read_text())
    errors, meshes, vertex_bytes, index_bytes, per_category = [], 0, 0, 0, {}
    for name, entry in catalog["kit"].items():
        limits = LIMITS[entry["category"]]
        for level, lod in enumerate(entry["lods"]):
            count = sum(p["triangles"] for p in lod.values())
            if count > limits[level] or count == 0:
                errors.append(f"{name} L{level}: {count} triangles (limit {limits[level]})")
            row = per_category.setdefault(entry["category"], [0] * 3)
            row[level] = max(row[level], count)
            for label, part in lod.items():
                v, i = read_glb(OUT / part["file"])
                meshes += 1
                vertex_bytes += 28 * len(v)
                index_bytes += len(i) * (2 if len(v) < 65536 else 4)
                if not np.isfinite(v).all() or i.max() >= len(v):
                    errors.append(f"{part['file']}: bad data")
                layer = v[:, 12 if label == "opaque" else 13]
                if layer.min() < 0 or layer.max() >= len(catalog["arrays"][part["array"]]):
                    errors.append(f"{part['file']}: texture layer out of range")
    textures = 0.0
    for array, layers in catalog["arrays"].items():
        size = int(array.rsplit("_", 1)[1])
        mb = 2 * astc_mb(size, 6, len(layers)) + astc_mb(size, 5, len(layers))
        textures += mb
        print(f"{array:13} {len(layers):2} layers  {mb:6.1f} MB")
        for entry in layers:
            errors += [f"missing {entry[k]}" for k in ("albedo", "normal", "orm") if not (OUT / entry[k]).exists()]
    impostors = [e["impostor"] for e in catalog["kit"].values() if "impostor" in e]
    mb = sum(astc_mb(i["cell"] * i["frames"], 6) + astc_mb(i["cell"] * i["frames"], 5) for i in impostors)
    textures += mb
    print(f"impostors     {len(impostors):2} atlases {mb:6.1f} MB")
    missing = set(MATERIALS) - {x["name"] for x in catalog["arrays"].get("ground_1024", [])}
    errors += [f"ground material missing: {m}" for m in missing]
    geometry = (vertex_bytes + index_bytes) / 1e6
    print(f"textures ASTC with mips {textures:.1f} MB (budget {TEXTURE_BUDGET_MB})")
    print(f"geometry, 28 B vertices {geometry:.1f} MB in {meshes} meshes (budget {MESH_BUDGET_MB})")
    print("largest triangle count per level:", per_category)
    if textures > TEXTURE_BUDGET_MB:
        errors.append("texture budget exceeded")
    if geometry > MESH_BUDGET_MB:
        errors.append("mesh budget exceeded")
    print(f"{len(catalog['kit'])} kit entries, {len(errors)} errors")
    print("\n".join(errors[:20]))
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
