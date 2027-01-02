#!/usr/bin/env python3
"""Inputs of `cargo run --release --example bench`.

usage: bench_inputs.py <nature.nnat> <directory>   (writes <directory>/kits.txt)

Put the cooked `village.nvil` in the same directory.
"""
import json
import struct
import sys
from pathlib import Path

from pack_assets import unpack

data = unpack(Path(sys.argv[1]).read_bytes())
length = struct.unpack_from("<I", data, 4)[0]
header = json.loads(data[8:8 + length])
with open(Path(sys.argv[2]) / "kits.txt", "w") as out:
    for k in header["kits"]:
        triangles = ([level["triangles"] for level in k["lods"]] + [0, 0, 0])[:3]
        near = k["distances"]
        # Kits cooked before the vertex count was written: a typical ratio.
        vertices = ([level.get("vertices", level["triangles"] * 17 // 10) for level in k["lods"]] + [0, 0, 0])[:3]
        row = [k.get("class", k.get("category")), len(k["lods"]), int("impostor" in k), *triangles,
               near[0], near[min(1, len(near) - 1)], k["far"], k["height"], k["radius"], *vertices,
               # Packs cooked before `reach`: a bound on it.
               k.get("reach", 2 * 2 ** 0.5 * k["radius"])]
        parts = [header["meshes"][level[p]] for level in k["lods"] for p in ("opaque", "foliage") if level[p] >= 0]
        row += [min(m["low"][a] for m in parts) for a in range(3)]
        row += [max(m["low"][a] + m["size"][a] for m in parts) for a in range(3)]
        out.write(" ".join(map(str, row)) + "\n")
