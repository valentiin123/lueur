#!/usr/bin/env python3
"""Lists the kits of a cooked nature file, as the app describes them to the core.

usage: kits_txt.py <nature.nnat> > kits.txt
"""
import json
import struct
import sys

with open(sys.argv[1], "rb") as cooked:
    magic, length = struct.unpack("<4sI", cooked.read(8))
    assert magic == b"NNAT", "not a nature file"
    header = json.loads(cooked.read(length))

for kit in header["kits"]:
    lods, distances = kit["lods"], kit["distances"]
    parts = [header["meshes"][i] for lod in lods for i in (lod["opaque"], lod["foliage"]) if i >= 0]
    three = lambda key: ([lod[key] for lod in lods] + [0, 0, 0])[:3]
    low = [min((p["low"][a] for p in parts), default=0) for a in range(3)]
    high = [max((p["low"][a] + p["size"][a] for p in parts), default=0) for a in range(3)]
    print(kit["class"], len(lods), int(kit.get("impostor") is not None), *three("triangles"),
          distances[0], distances[min(1, len(distances) - 1)], kit["far"], kit["height"],
          kit["radius"], *three("vertices"), kit["reach"], *low, *high)
