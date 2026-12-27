#!/usr/bin/env python3
"""Cooks the characters' glTF (art/characters/build) into characters.nchr.

    python3 scripts/cook_characters.py [glb folder] [output]

Needs numpy, Pillow and astcenc (see cook_village.py). The format is read by
core/src/character.rs; bone and clip names are kept, the game finds clips by name.
"""
import io
import json
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from cook_village import astcenc, texture
from pack_assets import pack_file

ROOT = Path(__file__).resolve().parent.parent
# name, files by level of detail, role (0 hero, 1 inhabitant, 2 animal). Inhabitant names are the
# routines' (core/src/routines.rs).
RESIDENTS = ["brioche", "sillage", "falot", "mousse", "pli", "brosse", "clapotis", "farine", "tictac"]
MODELS = [("hero", ["hero", "hero_lod1"], 0)] \
    + [(n, [f"res_{n}"] + [f"res_{n}_lod{k}" for k in range(1, 6)], 1) for n in RESIDENTS] \
    + [(n, [f"animal_{n}", f"animal_{n}_lod1"], 2) for n in ("cat", "dog", "duck", "rabbit", "deer")]
UNLIT, MASKED, FUR = 1, 2, 4
# Pompli (pompli.npom) is drawn in the hero's place: the stand-in keeps its bones and
# clips (gait, footfalls) but neither mesh nor texture, which nothing would draw.
POMPLI = ROOT / "game/assets/hero/pompli.npom"
FPS = 30


def read(path):
    data = path.read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20 + size])
    blob = data[28 + size:]

    def accessor(i):
        a = doc["accessors"][i]
        view = doc["bufferViews"][a["bufferView"]]
        assert "byteStride" not in view and "sparse" not in a
        kind = {5126: "<f4", 5123: "<u2", 5125: "<u4", 5121: "u1"}[a["componentType"]]
        width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}[a["type"]]
        at = view.get("byteOffset", 0) + a.get("byteOffset", 0)
        v = np.frombuffer(blob, kind, a["count"] * width, at).reshape(a["count"], width)
        if a.get("normalized"):
            v = v.astype(np.float32) / np.iinfo(v.dtype).max
        return v

    return doc, blob, accessor


def skeleton(doc, accessor):
    """Bones in skin order (parents first): name, parent, global bind, local rest."""
    nodes, joints = doc["nodes"], doc["skins"][0]["joints"]
    index = {node: i for i, node in enumerate(joints)}
    parent = [-1] * len(joints)
    for node, i in index.items():
        for child in nodes[node].get("children", []):
            if child in index:
                parent[index[child]] = i
    inverse = accessor(doc["skins"][0]["inverseBindMatrices"])
    bones = []
    for i, node in enumerate(joints):
        assert parent[i] < i, "bones must come parents first"
        assert np.allclose(nodes[node].get("rotation", [0, 0, 0, 1]), [0, 0, 0, 1]), "rest rotation"
        m = inverse[i].reshape(4, 4).T
        assert np.allclose(m[:3, :3], np.eye(3), atol=1e-5), "bind matrix must be a translation"
        bones.append((nodes[node]["name"], parent[i], -m[:3, 3], np.array(nodes[node].get("translation", [0, 0, 0]))))
    return bones, index


def clips(doc, accessor, bones, index):
    """Every clip resampled at FPS: rotations (frames, bones, 4) and the
    translations of the bones that move."""
    rest = np.array([b[3] for b in bones])
    out = []
    for animation in doc["animations"]:
        samplers = animation["samplers"]
        duration = max(float(accessor(s["input"])[-1, 0]) for s in samplers)
        # The keys of the files when they share them (about FPS), else FPS.
        counts = {len(accessor(s["input"])) for s in samplers} - {1, 2}
        frames = counts.pop() if len(counts) == 1 else int(np.ceil(duration * FPS - 1e-3)) + 1
        times = np.linspace(0, duration, frames)
        rotation = np.tile([0.0, 0, 0, 1], (frames, len(bones), 1))
        translation = np.tile(rest, (frames, 1, 1))
        for channel in animation["channels"]:
            bone = index.get(channel["target"]["node"])
            path = channel["target"]["path"]
            if bone is None or path == "scale":
                continue
            s = samplers[channel["sampler"]]
            assert s.get("interpolation", "LINEAR") == "LINEAR"
            t = accessor(s["input"])[:, 0]
            v = np.array(accessor(s["output"]), np.float64)
            if path == "rotation":
                for k in range(1, len(v)):
                    if np.dot(v[k], v[k - 1]) < 0:
                        v[k] = -v[k]
            sampled = np.stack([np.interp(times, t, v[:, c]) for c in range(v.shape[1])], 1)
            if path == "rotation":
                rotation[:, bone] = sampled / np.linalg.norm(sampled, axis=1, keepdims=True)
            else:
                translation[:, bone] = sampled
        moving = [i for i in range(len(bones)) if np.abs(translation[:, i] - rest[i]).max() > 1e-4]
        out.append((animation["name"], duration, rotation, moving, translation[:, moving]))
    return out


def primitives(doc, accessor, images):
    """Primitives merged by what the draw needs: (texture, flags, roughness)."""
    groups = {}
    for node in doc["nodes"]:
        if "mesh" not in node:
            continue
        for p in doc["meshes"][node["mesh"]]["primitives"]:
            material = doc["materials"][p["material"]]
            pbr = material.get("pbrMetallicRoughness", {})
            a = {k: np.asarray(accessor(v)) for k, v in p["attributes"].items()}
            count = len(a["POSITION"])
            image = -1
            if "baseColorTexture" in pbr:
                image = doc["textures"][pbr["baseColorTexture"]["index"]]["source"] + images
            flags = (MASKED if material.get("alphaMode") == "MASK" else 0)
            flags |= UNLIT if node.get("name") == "glints" else 0
            flags |= FUR if image < 0 and material.get("name", "").startswith("fur") else 0
            color = np.ones((count, 4))
            if "COLOR_0" in a:
                color[:, :a["COLOR_0"].shape[1]] = a["COLOR_0"]
            color *= pbr.get("baseColorFactor", [1, 1, 1, 1])
            key = (image, flags, float(pbr.get("roughnessFactor", 1.0)))
            part = {
                "position": a["POSITION"], "normal": a["NORMAL"], "joints": a["JOINTS_0"],
                "weights": a["WEIGHTS_0"], "color": color,
                "uv": a.get("TEXCOORD_0", np.zeros((count, 2))),
                "indices": np.asarray(accessor(p["indices"])).reshape(-1).astype(np.int64),
            }
            groups.setdefault(key, []).append(part)
    out = []
    for key, parts in groups.items():
        base = np.cumsum([0] + [len(p["position"]) for p in parts])
        merged = {k: np.concatenate([p[k] for p in parts]) for k in parts[0] if k != "indices"}
        merged["indices"] = np.concatenate([p["indices"] + b for p, b in zip(parts, base)])
        out.append((key, merged))
    return out


def chunks(part, limit=65535, prefix=False):
    """Cuts a part so that 16-bit indices are enough, keeping triangle order. `prefix` keeps the unused
    vertices below the last used one: a level of detail then starts with the very bytes of the near
    level's vertices and is stored in them."""
    if prefix and len(part["indices"]) and (end := part["indices"].max() + 1) <= limit:
        yield {k: v if k == "indices" else v[:end] for k, v in part.items()}
        return
    triangles = part["indices"].reshape(-1, 3)
    start = 0
    while start < len(triangles):
        end = len(triangles)
        while len(used := np.unique(triangles[start:end])) > limit:
            end = start + (end - start) * 9 // 10
        out = {k: v[used] for k, v in part.items() if k != "indices"}
        out["indices"] = np.searchsorted(used, triangles[start:end]).reshape(-1)
        yield out
        start = end


def vertices(part, low, size):
    n = part["normal"] / np.maximum(np.linalg.norm(part["normal"], axis=1, keepdims=True), 1e-9)
    o = n / np.abs(n).sum(1, keepdims=True)
    folded = (1 - np.abs(o[:, 1::-1])) * np.where(o[:, :2] >= 0, 1, -1)
    octahedron = np.where(o[:, 2:3] >= 0, o[:, :2], folded)
    weights = np.round(part["weights"] / part["weights"].sum(1, keepdims=True) * 255).astype(np.int64)
    weights[np.arange(len(weights)), weights.argmax(1)] += 255 - weights.sum(1)
    uv = part["uv"]
    assert uv.min() > -1e-3 and uv.max() < 1 + 1e-3, f"uv out of range {uv.min()} {uv.max()}"
    color = np.clip(part["color"], 0, 1)
    color = np.concatenate([np.sqrt(color[:, :3]), color[:, 3:]], 1)  # squared in the shader
    out = np.zeros(len(n), [("p", "<u2", 3), ("n", "i1", 2), ("j", "u1", 4), ("w", "u1", 4),
                            ("c", "u1", 4), ("uv", "<u2", 2)])
    assert out.itemsize == 24
    out["p"] = np.round((part["position"] - low) / size * 65535)
    out["n"] = np.round(octahedron * 127)
    out["j"] = part["joints"]
    out["w"] = weights
    out["c"] = np.round(color * 255)
    out["uv"] = np.round(np.clip(uv, 0, 1) * 65535)
    return out.tobytes()


def name_bytes(name, size):
    raw = name.encode()
    assert len(raw) < size, name
    return raw.ljust(size, b"\0")


def main():
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "art/characters/build"
    target = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "app/Generated/characters.nchr"
    tool = astcenc()
    geometry = bytearray()
    textures, records, written = [], [], []

    def put(data):
        # The far level's strands are the first of the near ones: same bytes, stored once.
        for at, earlier in written:
            if earlier.startswith(data):
                return at
        written.append((len(geometry), data))
        at = len(geometry)
        geometry.extend(data)
        geometry.extend(b"\0" * (-len(geometry) % 16))
        return at

    # Inhabitants' coats are numbered alike, strand after strand: the longest goes in first, so that
    # the others are found as its first bytes and stored once.
    coats = []
    for _, files, role in MODELS:
        if role == 1:
            doc, _, accessor = read(source / f"{files[0]}.glb")
            coats += [piece["indices"].astype("<u2").tobytes() for key, merged in primitives(doc, accessor, 0)
                      if key[1] & FUR for piece in chunks(merged)]
    put(max(coats, key=len, default=b""))

    for name, files, role in MODELS:
        loaded = [read(source / f"{f}.glb") for f in files]
        doc, blob, accessor = loaded[0]
        bones, index = skeleton(doc, accessor)
        anims = clips(doc, accessor, bones, index)
        levels = []
        first_image = len(textures)
        drawn = not (role == 0 and POMPLI.exists())
        for k, (d, b, acc) in enumerate(loaded):
            assert [x[0] for x in skeleton(d, acc)[0]] == [x[0] for x in bones], "LOD skeletons differ"
            assert k == 0 or not d.get("images"), "textured LODs are not handled"
            levels.append(primitives(d, acc, first_image))
        masked = {key[0] for level in levels for key, _ in level if key[1] & MASKED}
        for i, image in enumerate(doc.get("images", []) if drawn else []):
            view = doc["bufferViews"][image["bufferView"]]
            at = view.get("byteOffset", 0)
            picture = Image.open(io.BytesIO(blob[at:at + view["byteLength"]])).convert("RGBA")
            assert picture.width == picture.height
            textures.append(texture(tool, [picture], 6, True, "-medium", first_image + i in masked))
        points = np.concatenate([p["position"] for level in levels for _, p in level])
        low = points.min(0)
        size = np.maximum(points.max(0) - low, 1e-6)
        extras = doc["asset"].get("extras", {})
        record = bytearray(name_bytes(name, 16))
        record += struct.pack("<I3f", role, extras["height_m"], extras.get("walk_speed_mps", 0.0),
                              extras.get("run_speed_mps", 0.0))
        record += struct.pack("<6f", *low, *size)
        record += struct.pack("<I", len(bones))
        for bone, parent, bind, rest in bones:
            record += name_bytes(bone, 32) + struct.pack("<i6f", parent, *bind, *rest)
        record += struct.pack("<I", len(anims))
        for clip, duration, rotation, moving, translation in anims:
            record += name_bytes(clip, 16) + struct.pack("<IIf", len(rotation), len(moving), duration)
            record += bytes(moving) + b"\0" * (-len(moving) % 4)
            record += np.round(rotation * 32767).astype("<i2").tobytes()
            record += translation.astype("<f4").tobytes()
        record += struct.pack("<I", len(levels))
        for level in levels:
            parts = []
            for (image, flags, roughness), merged in level if drawn else []:
                for piece in chunks(merged, prefix=role == 1):
                    v = put(vertices(piece, low, size))
                    i = put(piece["indices"].astype("<u2").tobytes())
                    parts.append(struct.pack("<IIIiIf", v, i, len(piece["indices"]), image, flags, roughness))
            record += struct.pack("<I", len(parts)) + b"".join(parts)
        records.append(bytes(record))
        print(name, len(bones), "bones", [a[0] for a in anims], [len(level) for level in levels], "draw groups")

    # header, texture offsets, models, geometry (16-aligned), textures
    head = 24 + 4 * len(textures) + sum(map(len, records))
    start = head + (-head % 16)
    offsets, at = [], start + len(geometry)
    for t in textures:
        offsets.append(at)
        at += len(t) + (-len(t) % 16)
    out = bytearray(b"NCHR" + struct.pack("<5I", 1, len(records), len(textures), start, len(geometry)))
    out += struct.pack(f"<{len(offsets)}I", *offsets) + b"".join(records)
    out += b"\0" * (start - len(out)) + geometry
    for t in textures:
        out += t + b"\0" * (-len(t) % 16)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(out)
    print(target, f"{len(out) / 1e6:.1f} Mo, geometry {len(geometry) / 1e6:.1f} Mo, {len(textures)} textures")
    pack_file(target)


if __name__ == "__main__":
    main()
