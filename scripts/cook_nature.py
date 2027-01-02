#!/usr/bin/env python3
"""Cooks the photoscanned kit of `art/nature/out/` into one file for the engine.

usage: cook_nature.py <nature out directory> <result.nnat> [--fast]

Layout (little endian): "NNAT", u32 JSON length, JSON, padding to 16, blob.
Offsets in the JSON are relative to the blob. Textures are stored as written
by `cook_village.texture` (6 u32, then every mip of every layer), vertices in
the 28-byte village layout. Readers: `engine/.../Nature.swift`.
"""
import json
import math
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from cook_village import VERTEX, astcenc, read_glb, slim, texture, unit_bytes
from pack_assets import pack_file

ARRAYS = ["opaque_1024", "opaque_512", "cutout_1024", "cutout_512"]
MAPS = {"albedo": (6, True), "normal": (5, False), "orm": (6, False)}
IMPOSTOR = 1024
# Classes of `core/src/world/nature.rs`.
BROAD, CONIFER, SMALL_TREE, SHRUB, ROCK, TUFT, PLANT, MOSS, PEBBLE, LOG, TWIGS, LITTER, SEEDLING = (
    0, 1, 2, 3, 5, 6, 7, 8, 9, 10, 11, 12, 13)


def class_of(name, category):
    """What the engine does with a kit; None drops it."""
    if name.startswith("shrub_01"):   # changes look from one level to the next
        return None
    if category == "tree":
        return {"broadleaf": BROAD, "fir": CONIFER, "tree": SMALL_TREE, "pine": SEEDLING}[name.split("_")[0]]
    if category == "bush":
        return SHRUB if name.startswith("shrub_02") else SEEDLING
    if category == "wood":
        return TWIGS if name.startswith(("dry_", "pine_")) else LOG
    return {"grass": TUFT, "plant": PLANT, "moss": MOSS, "rock": ROCK, "pebble": PEBBLE, "litter": LITTER}[category]


def closed(position, tris):
    """Whether every edge is matched by its reverse, vertices welded by place:
    only then is the nearest face from any side a front face."""
    _, weld = np.unique(np.round(position * 2000).astype(np.int64), axis=0, return_inverse=True)
    t = weld.ravel()[tris.reshape(-1, 3)]
    t = t[(t[:, 0] != t[:, 1]) & (t[:, 1] != t[:, 2]) & (t[:, 0] != t[:, 2])]
    edges = np.concatenate([t[:, [0, 1]], t[:, [1, 2]], t[:, [2, 0]]])
    n = int(t.max(initial=0)) + 1
    there, count = np.unique(edges[:, 0] * n + edges[:, 1], return_counts=True)
    back, again = np.unique(edges[:, 1] * n + edges[:, 0], return_counts=True)
    a, b, c = (position[tris.reshape(-1, 3)[:, k]] for k in range(3))
    outward = np.einsum("ij,ij->", a, np.cross(b, c)) > 0
    return bool(np.array_equal(there, back) and np.array_equal(count, again) and outward)


def reach(name, points, height):
    """Farthest the geometry goes from its origin, horizontally. `radius` is half
    the width of the box, short for a model centred on its foot."""
    out = math.ceil(float(np.hypot(points[:, 0], points[:, 2]).max()) * 1000) / 1000
    # The sphere the core culls and cuts with (`sphere`, core/src/planner.rs).
    far = float(np.linalg.norm(points - [0, height / 2, 0], axis=1).max())
    assert far <= math.hypot(height / 2, out) * 1.1, f"{name}: a vertex outside its sphere"
    return out


def main():
    source, result = Path(sys.argv[1]), Path(sys.argv[2])
    catalog = json.loads((source / "catalog.json").read_text())
    tool, preset = astcenc(), "-fastest" if "--fast" in sys.argv else "-medium"
    blob = bytearray()

    def put(data):
        blob.extend(b"\0" * (-len(blob) % 16))
        offset = len(blob)
        blob.extend(data)
        return {"offset": offset, "size": len(data)}

    textures = {}

    def cook(name, images, kind, coverage=False):
        block, srgb = MAPS[kind]
        textures[name] = put(texture(tool, images, block, srgb, preset, coverage))
        print(name, len(images), "layers", textures[name]["size"] // 1024, "KiB", flush=True)

    arrays = dict(catalog["arrays"])
    for array, layers in arrays.items():
        side = 512 if array.endswith("_512") else 1024
        for kind in MAPS:
            images = [Image.open(source / x[kind]).convert("RGBA").resize((side, side)) for x in layers]
            cook(f"{array}_{kind}", images, kind, kind == "albedo" and array.startswith("cutout"))

    vertices, indices, meshes, reaches = [], bytearray(), [], []
    total = 0

    def mesh(info, foliage):
        nonlocal total
        g = read_glb(source / info["file"])
        position, uv, uv2 = g["POSITION"], g["TEXCOORD_0"], g["TEXCOORD_1"]
        n = len(position)
        v = np.zeros(n, VERTEX)
        low, high = position.min(0), position.max(0)
        reaches.append(position)
        v["position"][:, :3] = np.round((position - low) / np.maximum(high - low, 1e-6) * 65535)
        v["uv"] = uv - np.floor(uv.min(0))
        v["normal"], v["tangent"] = unit_bytes(g["NORMAL"], 3), unit_bytes(g["TANGENT"], 4)
        c = g["COLOR_0"] / 65535.0
        v["color"][:, :3] = np.round(np.sqrt(c[:, :3]) * 255)
        v["color"][:, 3] = np.round(c[:, 3] * 255)
        # Layer of the texture array, then how much the wind moves the vertex.
        v["extra"][:, 0] = np.round(uv2[:, 1] if foliage else uv2[:, 0])
        if foliage:
            v["extra"][:, 1] = np.clip(np.round(uv2[:, 0] * 255), 0, 255)
        is_closed = closed(position, g["indices"])
        _, v, tris = slim(v, g["indices"])
        n = len(v)
        wide = n > 0xFFFF
        indices.extend(b"\0" * (-len(indices) % 4))
        meshes.append({"vertex": total, "index": len(indices), "count": len(tris), "wide": wide, "closed": is_closed,
                       "low": [float(x) for x in low], "size": [float(x) for x in high - low],
                       "array": ARRAYS.index(info["array"])})
        indices.extend(tris.astype("<u4" if wide else "<u2").tobytes())
        vertices.append(v.tobytes())
        total += n
        return len(meshes) - 1

    kits, impostors = [], []
    for name, entry in catalog["kit"].items():
        role = class_of(name, entry["category"])
        if role is None:
            continue
        lods = []
        for level in entry["lods"]:
            parts = {key: mesh(level[key], key == "foliage") if key in level else -1
                     for key in ("opaque", "foliage")}
            parts["triangles"] = sum(level[k]["triangles"] for k in ("opaque", "foliage") if k in level)
            parts["vertices"] = sum(level[k]["vertices"] for k in ("opaque", "foliage") if k in level)
            lods.append(parts)
        points = np.concatenate([reaches[p[k]] for p in lods for k in ("opaque", "foliage") if p[k] >= 0])
        kit = {"name": name, "class": role, "lods": lods, "reach": reach(name, points, entry["height"]),
               "distances": entry["lod_distances"], "far": entry["max_distance"] or 0,
               "height": entry["height"], "radius": entry["radius"], "shadow": entry["cast_shadow"]}
        if "impostor" in entry:
            i = entry["impostor"]
            kit["impostor"] = {"layer": len(impostors), "centre": i["centre"], "radius": i["radius"]}
            impostors.append(i)
        kits.append(kit)
    for kind in ("albedo", "normal"):
        images = [Image.open(source / i[kind]).convert("RGBA").resize((IMPOSTOR, IMPOSTOR)) for i in impostors]
        cook(f"impostor_{kind}", images, kind, kind == "albedo")

    header = json.dumps({
        "textures": textures, "meshes": meshes, "kits": kits,
        "vertices": put(b"".join(vertices)), "indices": put(bytes(indices)),
        "ground": [x["name"] for x in catalog["arrays"]["ground_1024"]],
    }).encode()
    start = 8 + len(header)
    result.write_bytes(struct.pack("<4sI", b"NNAT", len(header)) + header + b"\0" * (-start % 16) + blob)
    print(f"{result}: {result.stat().st_size / 1e6:.1f} MB, {len(kits)} kits, {len(meshes)} meshes, "
          f"{len(impostors)} impostors")
    pack_file(result)


if __name__ == "__main__":
    main()
