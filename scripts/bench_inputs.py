#!/usr/bin/env python3
"""Inputs of `cargo run --release --example bench`.

usage: bench_inputs.py <nature.nnat> <directory>   (writes <directory>/kits.txt)

Put the cooked `village.nvil` in the same directory.
"""
import json
import struct
import sys
from pathlib import Path

data = Path(sys.argv[1]).read_bytes()
length = struct.unpack_from("<I", data, 4)[0]
header = json.loads(data[8:8 + length])
with open(Path(sys.argv[2]) / "kits.txt", "w") as out:
    for k in header["kits"]:
        triangles = ([level["triangles"] for level in k["lods"]] + [0, 0, 0])[:3]
        near = k["distances"]
        row = [k.get("class", k.get("category")), len(k["lods"]), int("impostor" in k), *triangles,
               near[0], near[min(1, len(near) - 1)], k["far"], k["height"], k["radius"]]
        out.write(" ".join(map(str, row)) + "\n")
