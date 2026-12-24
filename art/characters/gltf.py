"""Minimal glTF 2.0 binary writer and reader: skinned meshes, vertex colours, textures, clips.

Conventions used by every file we write: metres, +Y up, characters face +Z, feet at y = 0.
Every bone rests with an identity rotation, so a bone's rest translation is its offset from its parent
and the inverse bind matrix is a pure translation.
"""
import json
import struct

import numpy as np

FLOAT, U8, U16, U32 = 5126, 5121, 5123, 5125
TYPES = {1: "SCALAR", 2: "VEC2", 3: "VEC3", 4: "VEC4", 16: "MAT4"}
WIDTH = {v: k for k, v in TYPES.items()}
DTYPE = {FLOAT: np.float32, U8: np.uint8, U16: np.uint16, U32: np.uint32}


def vertex_normals(v, f):
    n = np.zeros_like(v)
    fn = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    for i in range(3):
        np.add.at(n, f[:, i], fn)
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def top4(w):
    """Dense weights (verts x bones) -> (joints, weights) with four influences summing to one."""
    j = np.argsort(-w, axis=1)[:, :4]
    if j.shape[1] < 4:
        j = np.pad(j, ((0, 0), (0, 4 - j.shape[1])))
    v = np.take_along_axis(w, j, 1)
    v = v / np.maximum(v.sum(1, keepdims=True), 1e-9)
    j = np.where(v > 0, j, 0)
    return j.astype(np.uint16), v.astype(np.float32)


def write(path, bones, parents, heads, prims, clips, extras=None):
    """bones: names; parents: index or -1 (parents first); heads: (B,3) world rest positions.
    prims: dicts {name, v, f, w (dense), color?, uv?, normal?, material: {color, rough, image?, alpha?, double?}}
    clips: {name: {"t": (T,), "rot": (T,B,4) xyzw local, "pos": {bone index: (T,3) local translation}}}
    """
    blob = bytearray()
    views, accessors = [], []

    def view(data, target=None):
        while len(blob) % 4:
            blob.append(0)
        d = {"buffer": 0, "byteOffset": len(blob), "byteLength": len(data)}
        if target:
            d["target"] = target
        blob.extend(data)
        views.append(d)
        return len(views) - 1

    def acc(a, ctype, target=None, minmax=False, normalized=False):
        a = np.ascontiguousarray(a, DTYPE[ctype])
        if a.ndim == 1:
            a = a[:, None]
        d = {"bufferView": view(a.tobytes(), target), "componentType": ctype, "count": len(a),
             "type": TYPES[a.shape[1]]}
        if minmax:
            d["min"], d["max"] = a.min(0).tolist(), a.max(0).tolist()
        if normalized:
            d["normalized"] = True
        accessors.append(d)
        return len(accessors) - 1

    nodes = []
    for i, name in enumerate(bones):
        p = parents[i]
        t = heads[i] - (heads[p] if p >= 0 else 0)
        nodes.append({"name": name, "translation": [float(x) for x in t]})
    for i, p in enumerate(parents):
        if p >= 0:
            nodes[p].setdefault("children", []).append(i)
    ibm = np.tile(np.eye(4), (len(bones), 1, 1))
    ibm[:, :3, 3] = -heads
    skin = {"joints": list(range(len(bones))),
            "inverseBindMatrices": acc(ibm.transpose(0, 2, 1).reshape(len(bones), 16), FLOAT)}

    materials, images, textures, seen, meshes, roots = [], [], [], {}, [], []
    for pr in prims:
        m = pr["material"]
        mat = {"name": pr["name"], "pbrMetallicRoughness": {
            "baseColorFactor": [float(c) for c in m.get("color", (1, 1, 1))] + [1.0],
            "metallicFactor": 0.0, "roughnessFactor": float(m.get("rough", 0.8))}}
        if m.get("image"):
            key = m["image"]
            if key not in seen:
                data = m["images"][key]
                images.append({"mimeType": "image/png" if data[:4] == b"\x89PNG" else "image/jpeg",
                               "bufferView": view(data)})
                textures.append({"source": len(images) - 1})
                seen[key] = len(textures) - 1
            mat["pbrMetallicRoughness"]["baseColorTexture"] = {"index": seen[key]}
        if m.get("alpha"):
            mat["alphaMode"], mat["alphaCutoff"] = "MASK", 0.5
        if m.get("double"):
            mat["doubleSided"] = True
        materials.append(mat)
        v, f = pr["v"], pr["f"]
        n = pr["normal"] if pr.get("normal") is not None else vertex_normals(v, f)
        j, w = top4(pr["w"])
        attr = {"POSITION": acc(v, FLOAT, 34962, True), "NORMAL": acc(n, FLOAT, 34962),
                "JOINTS_0": acc(j, U16, 34962), "WEIGHTS_0": acc(w, FLOAT, 34962)}
        if pr.get("color") is not None:
            attr["COLOR_0"] = acc(np.c_[np.clip(pr["color"], 0, 1), np.ones(len(v))] * 255 + 0.5, U8, 34962,
                                  normalized=True)
        if pr.get("uv") is not None:
            attr["TEXCOORD_0"] = acc(pr["uv"], FLOAT, 34962)
        wide = len(v) > 65535
        prim = {"attributes": attr, "material": len(materials) - 1,
                "indices": acc(f.ravel(), U32 if wide else U16, 34963)}
        meshes.append({"name": pr["name"], "primitives": [prim]})
        nodes.append({"name": pr["name"], "mesh": len(meshes) - 1, "skin": 0})
        roots.append(len(nodes) - 1)

    animations = []
    for name, c in clips.items():
        samplers, channels = [], []
        t = acc(c["t"], FLOAT, minmax=True)

        def channel(node, what, values):
            samplers.append({"input": t, "output": acc(values, FLOAT), "interpolation": "LINEAR"})
            channels.append({"sampler": len(samplers) - 1, "target": {"node": node, "path": what}})

        for b in range(len(bones)):
            q = c["rot"][:, b]
            if np.abs(q[:, :3]).max() > 1e-5:
                channel(b, "rotation", q)
        for b, p in c.get("pos", {}).items():
            channel(b, "translation", p)
        animations.append({"name": name, "samplers": samplers, "channels": channels})

    doc = {"asset": {"version": "2.0", "generator": "noolum art/characters", "extras": extras or {}},
           "scene": 0, "scenes": [{"nodes": [i for i, p in enumerate(parents) if p < 0] + roots}],
           "nodes": nodes, "meshes": meshes, "skins": [skin], "materials": materials,
           "animations": animations, "accessors": accessors, "bufferViews": views,
           "buffers": [{"byteLength": len(blob)}]}
    if images:
        doc["images"], doc["textures"] = images, textures
    js = json.dumps(doc, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    blob += b"\0" * (-len(blob) % 4)
    with open(path, "wb") as fh:
        fh.write(struct.pack("<4sII", b"glTF", 2, 28 + len(js) + len(blob)))
        fh.write(struct.pack("<I4s", len(js), b"JSON") + js)
        fh.write(struct.pack("<I4s", len(blob), b"BIN\0") + bytes(blob))
    return sum(len(p["f"]) for p in prims)


def read(path):
    """Returns (doc, accessor(i) -> array, image_bytes(i))."""
    raw = open(path, "rb").read()
    n = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20:20 + n])
    blob = raw[28 + n:]

    def data(view):
        v = doc["bufferViews"][view]
        return blob[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]]

    def accessor(i):
        a = doc["accessors"][i]
        arr = np.frombuffer(data(a["bufferView"]), DTYPE[a["componentType"]]).reshape(a["count"], WIDTH[a["type"]])
        return arr / 255.0 if a.get("normalized") else arr

    return doc, accessor, lambda i: data(doc["images"][i]["bufferView"])
