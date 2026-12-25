#!/usr/bin/env python3
"""Builds art/nature/out/ from the downloaded sources (see README.md).

    python3 art/nature/fetch_assets.py && xvfb-run -a python3 art/nature/build.py [asset ...]

Needs numpy, scipy, Pillow, moderngl, glcontext and a C++ compiler.
"""

import json
import pathlib
import shutil
import sys
import zipfile

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.cluster.vq import kmeans2
from scipy.spatial import cKDTree

from bake import Baker, dilate, impostor
from catalogue import ATLASES, MATERIALS, MODELS
from meshlib import Part, components, load_gltf, simplify, thin, write_glb

Image.MAX_IMAGE_PIXELS = None
HERE = pathlib.Path(__file__).resolve().parent
CACHE, OUT = HERE / ".cache", HERE / "out"
UP = np.array([0.0, 1.0, 0.0])

# Triangles per level, nearest first.
BUDGET = {"bush": (3200, 800), "grass": (600, 200), "plant": (1500, 300), "moss": (900, 200),
          "rock": (3500, 800, 160), "pebble": (220, 48), "wood": (4000, 900, 180), "litter": (300, 60),
          "tree": (12000, 3200)}
OVERRIDE = {"boulder_01": (5000, 1200, 240), "pine_roots": (6000, 1400, 190),
            "dry_branches_medium_01": (2600, 700, 150)}
VARIANTS = {"grass": 6, "plant": 5, "moss": 4, "rock": 7, "bush": 4, "tree": 3, "wood": 3, "litter": 4,
            "pebble": 2}
TEXTURE = {"moss_01": 512, "dandelion_01": 512, "celandine_01": 512, "shrub_sorrel_01": 512,
           "rock_09": 512, "stone_01": 512, "bark_debris_01": 512, "dry_branches_medium_01": 512}
# Distance in metres where the next level (or the impostor) takes over, and where
# the instance may go. null = never removed (impostor or ground texture takes it).
DISTANCE = {"tree": ([18, 55], None), "bush": ([10, 30], None), "grass": ([9], 40), "plant": ([10], 45),
            "moss": ([5], 16), "rock": ([15, 45], 260), "pebble": ([7], 30), "wood": ([14, 40], 180),
            "litter": ([8], 28)}
SCALE = {"pine_sapling_small": [1.5, 3.5], "fir_sapling_medium": [0.8, 1.5], "tree_small_02": [0.9, 1.35],
         "shrub_01": [1.0, 2.5], "shrub_04": [1.5, 3.5], "rock_09": [0.4, 1.2], "stone_01": [0.3, 1.0]}
CLUMPS = {"tree_small_02": (1500, 200), "fir_sapling_medium": (1500, 260), "pine_sapling_small": (700, 130),
          "shrub_01": (350, 70)}
# Sources whose single mesh is a row of separate plants.
ROWS = {"shrub_01"}
# Variants that come out invisible once decimated (checked on the preview sheet).
DROP = {"dandelion_01_0"}


def layer_entry(arrays, array, name, albedo, normal, orm):
    """Registers one material in a texture array, writes its PNGs, returns the layer."""
    layers = arrays.setdefault(array, [])
    for i, entry in enumerate(layers):
        if entry["name"] == name:
            return i
    folder = OUT / "textures" / array
    folder.mkdir(parents=True, exist_ok=True)
    size = int(array.rsplit("_", 1)[1])
    files = {}
    for key, image in (("albedo", albedo), ("normal", normal), ("orm", orm)):
        if image.size != (size, size):
            image = image.resize((size, size), Image.LANCZOS)
        image.save(folder / f"{name}_{key}.png", compress_level=4)
        files[key] = f"textures/{array}/{name}_{key}.png"
    layers.append({"name": name, **files})
    return len(layers) - 1


def brighten(rgba):
    gain = np.array([GAIN ** (1 / 2.2)] * 3 + [1.0])
    return Image.fromarray(np.clip(np.asarray(rgba) * gain, 0, 255).astype(np.uint8), "RGBA")


def source_images(asset, part):
    """(RGBA colour, normal, orm, cutout) of one glTF material."""
    name, files = part.material
    colour = Image.open(files["color"]).convert("RGB")
    alpha = None
    for path in sorted((CACHE / asset / "alpha").glob("*")):
        key = path.stem.lower()
        if key == "alpha" or name.lower().endswith(key.replace("_alpha", "")):
            alpha = Image.open(path)
    rgba = colour.convert("RGBA")
    if alpha is not None:
        if alpha.mode in ("I", "I;16"):
            alpha = alpha.point(lambda v: v / 256, "L")
        rgba.putalpha(alpha.convert("L").resize(rgba.size))
    normal = Image.open(files["normal"]).convert("RGB") if files["normal"] else Image.new("RGB", rgba.size, (128, 128, 255))
    orm = Image.open(files["orm"]).convert("RGB") if files["orm"] else Image.new("RGB", rgba.size, (255, 220, 0))
    if alpha is not None:
        rgba = dilate(np.asarray(rgba, np.float32), np.asarray(rgba)[..., 3] > 110, 8) if rgba.width <= 1024 else rgba
    return rgba, normal, orm, alpha is not None


def place(variants):
    """Each variant: foot at y = 0, centred on what touches the ground."""
    for _, parts in variants:
        all_p = np.concatenate([part.p for part in parts])
        low, high = all_p[:, 1].min(), all_p[:, 1].max()
        foot = all_p[all_p[:, 1] <= low + (high - low) * 0.06]
        move = np.array([(foot[:, 0].min() + foot[:, 0].max()) / 2, low, (foot[:, 2].min() + foot[:, 2].max()) / 2])
        for part in parts:
            part.p = (part.p - move).astype(np.float32)


def shade(p, height, sway, foliage):
    """Vertex colour (white tint, occlusion near the ground) and wind weight."""
    t = np.clip(p[:, 1] / max(height * (0.55 if foliage else 0.35), 1e-3), 0, 1)
    colour = np.ones((len(p), 4))
    colour[:, 3] = (0.35 if foliage else 0.55) + (0.65 if foliage else 0.45) * t * t * (3 - 2 * t)
    return colour, sway * np.clip(p[:, 1] / max(height, 1e-3), 0, 1) ** 1.6


# Linear gain given back to tinted leaf textures: the mean colour stays that of
# the scan, which the impostors are baked from.
GAIN = 1.12


def variety(p, size, dry):
    """Leaf tint (rgb multipliers <= 1) as a smooth function of the place, so that
    a leaf keeps its colour from one level of detail to the next: darker, yellow
    and dry patches about `size` metres wide."""
    q = p / size
    a = np.sin(q @ [1.7, 0.9, 1.1]) + np.sin(q @ [-0.8, 1.3, 1.9] + 2.0)
    b = np.sin(q @ [1.2, -1.6, 0.7] + 4.0) + np.sin(q @ [0.6, 1.0, -1.8] + 1.0)
    out = np.ones((len(p), 3)) * (0.91 + 0.09 * np.clip(a, -1, 1))[:, None]
    for tint, weight in (((1.0, 0.9, 0.55), np.clip(b - 0.7, 0, 1)), ((0.88, 0.66, 0.42), np.clip(-b - 1.3, 0, 1) * dry)):
        out += (np.array(tint) - out) * weight[:, None]
    return out


def emit(name, level, pieces, out_parts):
    """pieces: {"o"|"f": [(p, n, uv, layer, colour, sway, idx)]} -> glb files."""
    for kind, label in (("o", "opaque"), ("f", "foliage")):
        chunk = pieces.get(kind)
        if not chunk:
            continue
        offset, idx = 0, []
        for c in chunk:
            idx.append(c[6] + offset)
            offset += len(c[0])
        p, n, uv = (np.concatenate([c[k] for c in chunk]) for k in range(3))
        # Village convention: opaque UV2 = (layer, lamp), foliage UV2 = (sway, layer).
        uv2 = np.concatenate([np.stack([np.full(len(c[0]), c[3]), np.zeros(len(c[0]))] if kind == "o"
                                       else [c[5], np.full(len(c[0]), c[3])], 1) for c in chunk])
        colour = np.concatenate([c[4] for c in chunk])
        path = OUT / "mesh" / f"{name}_lod{level}_{kind}.glb"
        idx = np.concatenate(idx)
        write_glb(path, p, n, uv, uv2, colour, idx)
        out_parts[label] = {"file": f"mesh/{path.name}", "triangles": len(idx), "vertices": len(p),
                            "min": np.round(p.min(0), 3).tolist(), "max": np.round(p.max(0), 3).tolist()}


def make_impostor(baker, name, draws, points, cell, flip=1.0):
    low, high = points.min(0), points.max(0)
    centre = (low + high) / 2
    radius = float(np.linalg.norm(points - centre, axis=1).max())
    albedo, normal = impostor(baker, draws, centre, radius, 8, cell, flip)
    folder = OUT / "textures" / f"impostor_{cell * 8}"
    folder.mkdir(parents=True, exist_ok=True)
    albedo.save(folder / f"{name}_albedo.png")
    normal.save(folder / f"{name}_normal.png")
    return {"albedo": f"textures/{folder.name}/{name}_albedo.png", "normal": f"textures/{folder.name}/{name}_normal.png",
            "frames": 8, "cell": cell, "centre": np.round(centre, 3).tolist(), "radius": round(radius, 3),
            "mapping": "hemi-octahedron"}


# ---- solid props and small plants ---------------------------------------

def build_props(asset, category, variants, arrays, kit, baker):
    size = TEXTURE.get(asset, 1024)
    images, layer_of, cut = {}, {}, {}
    for _, parts in variants:
        for part in parts:
            key = part.material[0]
            if key not in images:
                rgba, normal, orm, cutout = source_images(asset, part)
                images[key] = (rgba, cutout)
                cut[key] = cutout
                array = f"{'cutout' if cutout else 'opaque'}_{size}"
                if cutout:
                    rgba = brighten(rgba)
                layer_of[key] = (layer_entry(arrays, array, key, rgba if cutout else rgba.convert("RGB"), normal, orm),
                                 array)
    variants = sorted(variants, key=lambda v: -sum(len(p.idx) for p in v[1]))
    variants = variants[:VARIANTS[category]]
    budgets = OVERRIDE.get(asset, BUDGET[category])
    sway = {"grass": 1.0, "plant": 0.7, "bush": 0.6, "moss": 0.05}.get(category, 0.0)
    for v, (_, parts) in enumerate(variants):
        name = f"{asset}_{v}"
        if name in DROP:
            kit.pop(name, None)
            continue
        points = np.concatenate([p.p for p in parts])
        height = float(points[:, 1].max())
        total = sum(len(p.idx) for p in parts)
        lods = []
        for level, budget in enumerate(budgets):
            pieces, out_parts = {}, {}
            for part in parts:
                key = part.material[0]
                target = max(8, int(budget * len(part.idx) / total))
                if cut[key]:
                    low = thin(part, target, seed=v + 1, grow=1.5 + (0.25 if category == "grass" else 0.7) * level)
                else:
                    low = simplify(part, target, sloppy=level > 0 or len(part.idx) > budget * 6)
                if not len(low.idx):
                    continue
                colour, wind = shade(low.p, height, sway, cut[key])
                if cut[key]:
                    # Pale at the tip, deeper at the heart; no leaf lit from below.
                    rise = np.clip(low.p[:, 1] / max(height, 1e-3), 0, 1)
                    colour[:, :3] = variety(low.p, max(height, 0.1) * 0.22, 1.0 if category == "grass" else 0.5)
                    colour[:, :3] *= (0.78 + 0.22 * rise)[:, None] ** 0.5
                    n = np.where(low.n[:, 1:2] < 0, -low.n, low.n) + UP * 0.5
                    low.n = (n / np.linalg.norm(n, axis=1, keepdims=True)).astype(np.float32)
                pieces.setdefault("f" if cut[key] else "o", []).append(
                    (low.p, low.n, low.uv, layer_of[key][0], colour, wind, low.idx))
            emit(name, level, pieces, out_parts)
            for label, info in out_parts.items():
                info["array"] = next(layer_of[p.material[0]][1] for p in parts
                                     if cut[p.material[0]] == (label == "foliage"))
            lods.append(out_parts)
        entry = entry_for(asset, category, lods, points)
        if category == "bush":
            entry["impostor"] = make_impostor(baker, name, baker.upload(parts, images), points, 64)
        kit[name] = entry


def moss_patches(variants):
    """A single scanned tuft is a few centimetres: patches gather many of them."""
    tufts = [parts for _, parts in variants]
    width = float(np.median([np.ptp(np.concatenate([p.p for p in t])[:, 0]) for t in tufts]))
    out = []
    for v in range(4):
        rng = np.random.default_rng(40 + v)
        placed = []
        for _ in range(70):
            r, a = width * 4.5 * rng.random() ** 0.6, rng.uniform(0, 6.283)
            yaw, scale = rng.uniform(0, 6.283), rng.uniform(0.7, 1.35)
            c, s = np.cos(yaw), np.sin(yaw)
            turn = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], np.float32)
            for part in tufts[rng.integers(len(tufts))]:
                p = (part.p * scale * (1, 0.65, 1)) @ turn.T + (r * np.cos(a), 0, r * np.sin(a))
                placed.append(Part(p.astype(np.float32), part.n @ turn.T, part.uv, part.idx, part.material))
        offsets = np.cumsum([0] + [len(p.p) for p in placed])
        merged = Part(*(np.concatenate([getattr(p, k) for p in placed]) for k in ("p", "n", "uv")),
                      np.concatenate([p.idx + o for p, o in zip(placed, offsets)]), placed[0].material)
        out.append((f"patch{v}", [merged]))
    return out


def split_row(variants, gap=0.06):
    """Cuts a row of plants at the empty stretches along x."""
    (name, parts), = variants
    xs = np.sort(np.concatenate([p.p[p.idx].mean(1)[:, 0] for p in parts]))
    cuts = [-np.inf, *((xs[:-1] + xs[1:]) / 2)[np.diff(xs) > gap], np.inf]
    out = []
    for low, high in zip(cuts[:-1], cuts[1:]):
        chunk = []
        for p in parts:
            x = p.p[p.idx].mean(1)[:, 0]
            inside = (x > low) & (x <= high)
            if inside.sum() > 2000:
                chunk.append(Part(p.p, p.n, p.uv, p.idx[inside], p.material).compact())
        if chunk:
            out.append((f"{name}_{len(out)}", chunk))
    return sorted(out, key=lambda v: -sum(len(p.idx) for p in v[1]))


def entry_for(asset, category, lods, points):
    distances, far = DISTANCE[category]
    size = points.max(0) - points.min(0)
    return {"category": category, "source": asset, "lods": lods,
            "lod_distance": distances[0] if distances else None, "lod_distances": distances,
            "max_distance": far, "cast_shadow": category not in ("grass", "moss", "pebble", "litter"),
            "height": round(float(points[:, 1].max()), 3),
            "radius": round(float(max(size[0], size[2]) / 2), 3), "scale_range": SCALE.get(asset, [0.8, 1.2])}


# ---- trees and dense bushes: wood simplified, leaves turned into clump cards

def frame_of(points, outward):
    """Principal axes of a clump: right, up (away from the trunk), depth."""
    c = points.mean(0)
    _, vectors = np.linalg.eigh(np.cov((points - c).T))
    e1, e2 = vectors[:, 2], vectors[:, 1]
    if np.dot(e2, outward) + 0.3 * e2[1] < np.dot(-e2, outward) - 0.3 * e2[1]:
        e2 = -e2
    e3 = np.cross(e1, e2)
    half = [np.percentile(np.abs((points - c) @ e), 96) + 0.005 for e in (e1, e2, e3)]
    return c, e1, e2, e3, half


def clusters(centres, count, seed):
    rng = np.random.default_rng(seed)
    sample = centres[rng.choice(len(centres), min(len(centres), 40000), replace=False)]
    means, _ = kmeans2(sample, count, iter=10, minit="points", seed=seed)
    _, label = cKDTree(means).query(centres)
    order = np.argsort(label, kind="stable")
    cuts = np.searchsorted(label[order], np.arange(count + 1))
    return [order[a:b] for a, b in zip(cuts[:-1], cuts[1:]) if b - a >= 3]


def clump_cards(baker, leaves, images, levels, seed):
    """Atlas of 16 clumps rendered from the real leaves (8 per level) and, per
    level, the frame of every clump: (atlas albedo, atlas normal, frames)."""
    p, uv, n, idx = leaves.p, leaves.uv, leaves.n, leaves.idx
    centres = p[idx].mean(1)
    atlas, atlas_n = Image.new("RGBA", (1024, 1024)), Image.new("RGB", (1024, 1024), (128, 128, 255))
    result = []
    axis = np.array([0.0, 0.0, 0.0])
    for level, count in enumerate(levels):
        groups = clusters(centres, count, seed + level)
        frames = []
        for g in groups:
            points = p[idx[g]].reshape(-1, 3)
            out = points.mean(0) - axis
            out[1] = 0
            frames.append(frame_of(points, out / max(np.linalg.norm(out), 1e-6)))
        big = np.argsort([-len(g) for g in groups])[len(groups) // 20:]
        picks = big[np.linspace(0, len(groups) // 2, 8).astype(int)]
        for t, k in enumerate(picks):
            c, e1, e2, _, half = frames[k]
            sub = Part(p, n, uv, idx[groups[k]], leaves.material).compact()
            albedo, normal = baker.render(baker.upload([sub], images), c, e1, e2, half[0], half[1], (256, 256))
            at = (t % 4 * 256, (t // 4 + 2 * level) * 256)
            a = np.asarray(albedo).copy()
            a[:3, :, 3] = a[-3:, :, 3] = a[:, :3, 3] = a[:, -3:, 3] = 0
            atlas.paste(Image.fromarray(a), at)
            atlas_n.paste(normal, at)
        result.append(frames)
    return atlas, atlas_n, result


def cards_mesh(frames, level, crown, height, layer, grow, seed, wood):
    """Two crossed quads per clump. A clump farther from the wood than its own
    size is drawn back to it: nothing hangs in the air."""
    rng = np.random.default_rng(seed)
    centre, extent = crown
    pos, nor, tex, col, wind, idx = [], [], [], [], [], []
    tree = cKDTree(np.concatenate([w.p for w in wood])) if wood else None
    for c, e1, e2, e3, half in frames:
        if tree:
            d, i = tree.query(c)
            reach = 1.6 * max(half[0], half[1])
            if d > reach:
                c = tree.data[i] + (c - tree.data[i]) * reach / d
        hue = variety(c[None], max(float(extent.max()) * 0.2, 0.05), 0.4)[0]
        for card, (a, b, ha, hb) in enumerate(((e1, e2, half[0], half[1]),
                                               (e3, e2, max(half[2], half[0] * 0.7), half[1]))):
            t = int(rng.integers(8))
            u0, v0 = t % 4 / 4, (t // 4 + 2 * level) / 4
            base = len(pos)
            for sa, sb in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                q = c + a * sa * ha * grow + b * sb * hb * grow
                pos.append(q)
                out = (q - centre) / extent
                depth = min(1.0, float(np.linalg.norm(out)))
                bent = out / max(np.linalg.norm(out), 1e-6) + UP * 0.45
                nor.append(bent)
                tex.append((u0 + (sa + 1) / 8, v0 + (1 - sb) / 8))
                col.append((*hue, 0.35 + 0.65 * depth ** 1.5))
                wind.append(0.25 + 0.75 * np.clip(q[1] / height, 0, 1))
            idx += [(base, base + 1, base + 2), (base, base + 2, base + 3)]
    return (np.array(pos, np.float32), np.array(nor, np.float32), np.array(tex, np.float32), layer,
            np.array(col), np.array(wind), np.array(idx))


def wood_mesh(parts, budget, layer_of, height):
    """Largest limbs first: twigs that no budget can afford are dropped."""
    total = sum(p.areas().sum() for p in parts)
    out = []
    for part in parts:
        target = max(60, int(budget * part.areas().sum() / total))
        label = components(part)
        area = np.bincount(label, part.areas())
        order = np.argsort(-area)
        count = np.bincount(label)[order]
        keep = order[:max(1, int(np.searchsorted(np.cumsum(count), target * 12)))]
        sub = Part(part.p, part.n, part.uv, part.idx[np.isin(label, keep)], part.material).compact()
        low = simplify(sub, target)
        colour, wind = shade(low.p, height, 0.25, False)
        out.append((low.p, low.n, low.uv, layer_of[part.material[0]][0], colour, wind, low.idx))
    return out


def build_tree(asset, category, variants, arrays, kit, baker):
    variants = variants[:VARIANTS["tree"]]
    images, layer_of, leaf_names = {}, {}, set()
    for _, parts in variants:
        for part in parts:
            key = part.material[0]
            if key in images:
                continue
            rgba, normal, orm, cutout = source_images(asset, part)
            images[key] = (rgba, cutout)
            if cutout:
                leaf_names.add(key)
            else:
                layer_of[key] = (layer_entry(arrays, "opaque_1024", key, rgba.convert("RGB"), normal, orm),
                                 "opaque_1024")
    levels = CLUMPS[asset]
    budgets = BUDGET[category]
    card_layer = None
    for v, (_, parts) in enumerate(variants):
        name = f"{asset}_{v}"
        leaves = [p for p in parts if p.material[0] in leaf_names]
        wood = [p for p in parts if p.material[0] not in leaf_names]
        leaf = max(leaves, key=lambda p: len(p.idx))
        points = np.concatenate([p.p for p in parts])
        height = float(points[:, 1].max())
        lp = leaf.p[leaf.idx.reshape(-1)]
        crown = ((lp.min(0) + lp.max(0)) / 2, (lp.max(0) - lp.min(0)) / 2 + 1e-3)
        atlas, atlas_n, frames = clump_cards(baker, leaf, images, levels, 10 + v)
        card_key = f"{asset}_{v}_cards"
        card_layer = layer_entry(arrays, "cutout_1024", card_key, brighten(atlas), atlas_n,
                                 Image.new("RGB", (1024, 1024), (255, 190, 0)))
        lods = []
        for level in range(2):
            pieces, out_parts = {}, {}
            used = len(frames[level]) * 4
            pieces["f"] = [cards_mesh(frames[level], level, crown, height, card_layer, 1.12 + 0.08 * level, v, wood if asset == "tree_small_02" else [])]
            if wood:
                pieces["o"] = wood_mesh(wood, max(budgets[level] - used, 600), layer_of, height)
            emit(name, level, pieces, out_parts)
            out_parts["foliage"]["array"] = "cutout_1024"
            if "opaque" in out_parts:
                out_parts["opaque"]["array"] = "opaque_1024"
            lods.append(out_parts)
        entry = entry_for(asset, category, lods, points)
        entry["impostor"] = make_impostor(baker, name, baker.upload(parts, images), points,
                                          128 if category == "tree" else 64)
        kit[name] = entry
        if asset == "tree_small_02":
            build_broadleaf(baker, arrays, kit, wood, frames, crown, height, atlas, atlas_n, card_layer, layer_of,
                            card_key)


def build_broadleaf(baker, arrays, kit, wood, frames, crown, height, atlas, atlas_n, layer, layer_of, card_key):
    """A large countryside broadleaf derived from the small tree: trunk scaled
    up, crown filled with three turned copies of the clumps."""
    k = 2.1
    rng = np.random.default_rng(5)
    big_wood = [Part((p.p * k).astype(np.float32), p.n, p.uv, p.idx, p.material) for p in wood]
    centre, extent = crown[0] * k, crown[1] * k * np.array([1.2, 1.05, 1.2])
    lods, clouds = [], []
    for level in range(2):
        turned = []
        for turn, lift, spread in ((0.0, 0.0, 1.0), (2.2, -0.35, 1.12), (4.3, 0.25, 0.85)):
            c, s = np.cos(turn), np.sin(turn)
            r = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
            for fc, e1, e2, e3, half in frames[level][:: 1 if level else 2]:
                q = centre + r @ ((fc * k - centre) * np.array([spread, 1, spread])) + rng.normal(0, 0.12, 3)
                q[1] += lift
                turned.append((q, r @ e1, r @ e2, r @ e3, [h * (1.55 if level else 2.0) for h in half]))
        cards = cards_mesh(turned, level, (centre, extent), height * k, layer, 1.05, 7, big_wood)
        pieces = {"f": [cards], "o": wood_mesh(big_wood, 4500 if not level else 800, layer_of, height * k)}
        out_parts = {}
        emit("broadleaf_large_0", level, pieces, out_parts)
        out_parts["foliage"]["array"], out_parts["opaque"]["array"] = "cutout_1024", "opaque_1024"
        lods.append(out_parts)
        clouds.append((cards, pieces["o"]))
    cards = clouds[0][0]
    points = np.concatenate([cards[0]] + [p.p for p in big_wood])
    images = {card_key: (atlas, True)}
    parts = [Part(cards[0], cards[1], cards[2], cards[6], (card_key, None))]
    for chunk, part in zip(clouds[0][1], big_wood):
        key = part.material[0]
        images[key] = (Image.open(OUT / "textures" / "opaque_1024" / f"{key}_albedo.png").convert("RGBA"), False)
        parts.append(Part(chunk[0], chunk[1], chunk[2], chunk[6], (key, None)))
    entry = entry_for("tree_small_02", "tree", lods, points)
    entry["scale_range"] = [0.85, 1.3]
    entry["derived"] = True
    entry["impostor"] = make_impostor(baker, "broadleaf_large_0", baker.upload(parts, images), points, 128, flip=0.0)
    kit["broadleaf_large_0"] = entry


# ---- fallen leaves ------------------------------------------------------

def leaf_sprites(atlas):
    """[(colour RGBA, normal)] cut out of an ambientCG leaf atlas."""
    with zipfile.ZipFile(CACHE / f"{atlas}.zip") as z:
        def read(kind, mode):
            return Image.open(z.open(f"{atlas}_1K-JPG_{kind}.jpg")).convert(mode)
        colour, alpha, normal = read("Color", "RGB"), read("Opacity", "L"), read("NormalGL", "RGB")
    mask = np.asarray(alpha) > 128
    label, _ = ndimage.label(mask)
    out = []
    for i, box in enumerate(ndimage.find_objects(label)):
        area = int((label[box] == i + 1).sum())
        if area < mask.size * 0.004:
            continue
        rect = (box[1].start, box[0].start, box[1].stop, box[0].stop)
        rgba = colour.crop(rect).convert("RGBA")
        rgba.putalpha(Image.fromarray(((label[box] == i + 1) * np.asarray(alpha)[box]).astype(np.uint8)))
        out.append((area, rgba, normal.crop(rect)))
    return [(c, n) for _, c, n in sorted(out, key=lambda s: -s[0])[:4]]


def build_leaf_litter(arrays, kit):
    atlas, atlas_n = Image.new("RGBA", (1024, 1024)), Image.new("RGB", (1024, 1024), (128, 128, 255))
    cells = []
    for a in ATLASES:
        for colour, normal in leaf_sprites(a):
            k = len(cells)
            scale = 240 / max(colour.size)
            size = (max(1, int(colour.width * scale)), max(1, int(colour.height * scale)))
            at = (k % 4 * 256 + 8, k // 4 * 256 + 8)
            atlas.paste(colour.resize(size, Image.LANCZOS), at)
            atlas_n.paste(normal.resize(size, Image.LANCZOS), at)
            cells.append((at[0] / 1024, at[1] / 1024, size[0] / 1024, size[1] / 1024))
    a = np.asarray(atlas, np.float32)
    atlas = dilate(a, a[..., 3] > 110)
    layer = layer_entry(arrays, "cutout_1024", "fallen_leaves", atlas, atlas_n,
                        Image.new("RGB", (1024, 1024), (255, 215, 0)))
    for v in range(4):
        lods = []
        for level, (count, grow, grid) in enumerate(((100, 1.0, 2), (30, 1.7, 1))):
            rng = np.random.default_rng(100 + v)
            pos, tex, idx = [], [], []
            for _ in range(count):
                u0, v0, du, dv = cells[rng.integers(len(cells))]
                length = rng.uniform(0.05, 0.11) * grow
                wide = length * du / max(du, dv)
                long = length * dv / max(du, dv)
                r, turn = 0.75 * rng.random() ** 0.7, rng.uniform(0, 6.283)
                cx, cz = r * np.cos(turn), r * np.sin(turn)
                yaw, curl, lift = rng.uniform(0, 6.283), rng.uniform(0.05, 0.3), rng.uniform(0.004, 0.022)
                c, s = np.cos(yaw), np.sin(yaw)
                base = len(pos)
                for j in range(2):
                    for i in range(grid + 1):
                        x, z = (i / grid - 0.5) * wide, (j - 0.5) * long
                        y = lift + curl * wide * abs(i / grid - 0.5) if grid > 1 else lift
                        pos.append((cx + c * x + s * z, y, cz - s * x + c * z))
                        tex.append((u0 + du * i / grid, v0 + dv * j))
                for i in range(grid):
                    a0, a1 = base + i, base + grid + 1 + i
                    idx += [(a0, a1, a1 + 1), (a0, a1 + 1, a0 + 1)]
            p = np.array(pos, np.float32)
            colour = np.ones((len(p), 4))
            colour[:, 3] = 0.85
            pieces = {"f": [(p, np.tile(UP, (len(p), 1)), np.array(tex, np.float32), layer, colour,
                             np.zeros(len(p)), np.array(idx))]}
            out_parts = {}
            emit(f"fallen_leaves_{v}", level, pieces, out_parts)
            out_parts["foliage"]["array"] = "cutout_1024"
            lods.append(out_parts)
        entry = entry_for("fallen_leaves", "litter", lods, p)
        entry["source"] = "+".join(ATLASES)
        kit[f"fallen_leaves_{v}"] = entry


def build_ground(arrays):
    """Tileable ground and bark materials. ORM blue channel = height."""
    for name in MATERIALS:
        folder = CACHE / name
        orm = Image.open(folder / "arm.jpg").convert("RGB")
        if (folder / "disp.jpg").exists():
            height = Image.open(folder / "disp.jpg").convert("L").resize(orm.size)
            orm = Image.merge("RGB", (*orm.split()[:2], height))
        layer_entry(arrays, "ground_1024", name, Image.open(folder / "diff.jpg").convert("RGB"),
                    Image.open(folder / "nor.jpg").convert("RGB"), orm)


def main():
    only = set(sys.argv[1:])
    catalog = OUT / "catalog.json"
    if only and catalog.exists():  # partial rebuild, for development
        data = json.loads(catalog.read_text())
        arrays, kit = data["arrays"], data["kit"]
    else:
        shutil.rmtree(OUT, ignore_errors=True)
        arrays, kit = {}, {}
    (OUT / "mesh").mkdir(parents=True, exist_ok=True)
    baker = Baker()
    for asset, category in MODELS.items():
        if only and asset not in only:
            continue
        variants = load_gltf(CACHE / asset / "model.gltf")
        if asset in ROWS:
            variants = split_row(variants)
        place(variants)
        if category == "moss":
            variants = moss_patches(variants)
        baker.textures.clear()
        if asset in CLUMPS:
            build_tree(asset, category, variants, arrays, kit, baker)
        else:
            build_props(asset, category, variants, arrays, kit, baker)
        print(asset, flush=True)
    if not only or "litter" in only:
        build_leaf_litter(arrays, kit)
    if not only or "ground" in only:
        build_ground(arrays)
    catalog.write_text(json.dumps({"format": "noolume-nature", "version": 1, "units": "metres",
                                   "lod_hysteresis": 1.5, "fade_seconds": 0.3, "arrays": arrays, "kit": kit},
                                  indent=1))
    print(len(kit), "kit entries")


if __name__ == "__main__":
    main()
