"""glTF reading and writing, and simplification through meshoptimizer (MIT, built
from the pinned source archive into art/nature/tools/)."""

import ctypes
import json
import pathlib
import struct
import subprocess
import tarfile

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

HERE = pathlib.Path(__file__).resolve().parent
TOOLS = HERE / "tools"


class Part:
    """Indexed triangles of one material."""

    def __init__(self, p, n, uv, idx, material=None):
        self.p, self.n, self.uv, self.idx, self.material = p, n, uv, idx.reshape(-1, 3), material

    def compact(self):
        used, inverse = np.unique(self.idx, return_inverse=True)
        return Part(self.p[used], self.n[used], self.uv[used], inverse.reshape(-1, 3), self.material)

    def areas(self):
        a, b, c = (self.p[self.idx[:, k]] for k in range(3))
        return np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2


def load_gltf(path):
    """[(variant name, [Part])]: one entry per mesh node, node transform applied.
    `material` is (name, {"color","normal","orm": file})."""
    d = json.loads(path.read_text())
    blobs = [(path.parent / b["uri"]).read_bytes() for b in d["buffers"]]

    def accessor(i):
        a = d["accessors"][i]
        v = d["bufferViews"][a["bufferView"]]
        kind = {5126: "<f4", 5123: "<u2", 5125: "<u4", 5121: "u1"}[a["componentType"]]
        width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        size = np.dtype(kind).itemsize * width
        stride = v.get("byteStride", size)
        start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        raw = np.frombuffer(blobs[v["buffer"]], np.uint8, stride * (a["count"] - 1) + size, start)
        rows = np.lib.stride_tricks.as_strided(raw, (a["count"], size), (stride, 1))
        return np.ascontiguousarray(rows).view(kind).reshape(a["count"], width)

    def image(info):
        if not info:
            return None
        return path.parent / d["images"][d["textures"][info["index"]]["source"]]["uri"]

    materials = []
    for m in d["materials"]:
        pbr = m.get("pbrMetallicRoughness", {})
        materials.append((m["name"], {"color": image(pbr.get("baseColorTexture")), "normal": image(m.get("normalTexture")),
                                      "orm": image(pbr.get("metallicRoughnessTexture"))}))
    out = []
    for node in d["nodes"]:
        if "mesh" not in node:
            continue
        x, y, z, w = node.get("rotation", (0, 0, 0, 1))
        rot = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        scale = np.array(node.get("scale", (1, 1, 1)), float)
        move = np.array(node.get("translation", (0, 0, 0)), float)
        parts = []
        for prim in d["meshes"][node["mesh"]]["primitives"]:
            at = prim["attributes"]
            p = (accessor(at["POSITION"]) * scale) @ rot.T + move
            n = accessor(at["NORMAL"]) @ rot.T
            parts.append(Part(p.astype(np.float32), n.astype(np.float32), accessor(at["TEXCOORD_0"]).astype(np.float32),
                              accessor(prim["indices"]).astype(np.int64), materials[prim["material"]]))
        out.append((node.get("name", d["meshes"][node["mesh"]].get("name")), parts))
    return out


_lib = None


def meshopt():
    global _lib
    if _lib:
        return _lib
    so = TOOLS / "libmeshopt.so"
    if not so.exists():
        TOOLS.mkdir(exist_ok=True)
        with tarfile.open(HERE / ".cache" / "meshoptimizer.tar.gz") as t:
            t.extractall(TOOLS, filter="data")
        sources = sorted(str(p) for p in TOOLS.glob("meshoptimizer-*/src/*.cpp"))
        subprocess.run(["c++", "-O2", "-shared", "-fPIC", "-o", str(so), *sources], check=True)
    _lib = ctypes.CDLL(str(so))
    size, ptr = ctypes.c_size_t, ctypes.c_void_p
    _lib.meshopt_simplifyWithAttributes.restype = size
    _lib.meshopt_simplifyWithAttributes.argtypes = [ptr, ptr, size, ptr, size, size, ptr, size, ptr, size, ptr,
                                                    size, ctypes.c_float, ctypes.c_uint, ptr]
    _lib.meshopt_simplifySloppy.restype = size
    _lib.meshopt_simplifySloppy.argtypes = [ptr, ptr, size, ptr, size, size, size, ctypes.c_float, ptr]
    _lib.meshopt_optimizeVertexCache.argtypes = [ptr, ptr, size, size]
    return _lib


def weld(part):
    key = np.round(np.concatenate([part.p * 2e4, part.n * 60, part.uv * 4096], 1)).astype(np.int64)
    _, first, inverse = np.unique(key, axis=0, return_index=True, return_inverse=True)
    idx = inverse.reshape(-1)[part.idx]
    idx = idx[(idx[:, 0] != idx[:, 1]) & (idx[:, 1] != idx[:, 2]) & (idx[:, 0] != idx[:, 2])]
    return Part(part.p[first], part.n[first], part.uv[first], idx, part.material)


def simplify(part, triangles, sloppy=True):
    """At most about `triangles` triangles: attribute aware first, then, if seams
    block it and `sloppy` is allowed, the topology free simplifier."""
    part = weld(part)
    if len(part.idx) <= triangles:
        return part.compact()
    lib = meshopt()
    idx = np.ascontiguousarray(part.idx.reshape(-1), np.uint32)
    p = np.ascontiguousarray(part.p, np.float32)
    att = np.ascontiguousarray(np.concatenate([part.n, part.uv], 1), np.float32)
    weights = np.array([0.4, 0.4, 0.4, 0.6, 0.6], np.float32)
    out = np.zeros_like(idx)
    error = ctypes.c_float()
    ptr = lambda a: a.ctypes.data_as(ctypes.c_void_p)
    n = lib.meshopt_simplifyWithAttributes(ptr(out), ptr(idx), len(idx), ptr(p), len(p), 12, ptr(att), 20,
                                           ptr(weights), 5, None, triangles * 3, 1.0, 0, ctypes.byref(error))
    result = out[:n].copy()
    if sloppy and n > triangles * 3 * 1.65:
        out2 = np.zeros_like(idx)
        low, high = triangles * 3, n
        n2 = lib.meshopt_simplifySloppy(ptr(out2), ptr(result), len(result), ptr(p), len(p), 12, low, 1.0,
                                        ctypes.byref(error))
        if n2:
            result = out2[:n2].copy()
    cache = np.zeros_like(result)
    lib.meshopt_optimizeVertexCache(ptr(cache), ptr(result), len(result), len(p))
    return Part(part.p, part.n, part.uv, cache.astype(np.int64).reshape(-1, 3), part.material).compact()


def components(part):
    """Label of the connected piece of every triangle (vertices welded by position)."""
    _, inverse = np.unique(np.round(part.p * 1e4).astype(np.int64), axis=0, return_inverse=True)
    idx = inverse.reshape(-1)[part.idx]
    rows = np.concatenate([idx[:, 0], idx[:, 1]])
    cols = np.concatenate([idx[:, 1], idx[:, 2]])
    size = int(inverse.max()) + 1
    _, label = connected_components(coo_matrix((np.ones(len(rows)), (rows, cols)), (size, size)), directed=False)
    return label[idx[:, 0]]


def thin(part, triangles, seed=1, grow=1.7):
    """Foliage made of many small pieces: keeps a random share of the pieces,
    widens them to hold the covered area, then simplifies what is left."""
    if len(part.idx) <= triangles:
        return part.compact()
    label = components(part)
    pieces, label = np.unique(label, return_inverse=True)
    count = np.bincount(label)
    # Keep enough pieces for their simplified form to fit the budget.
    keep_share = min(1.0, max(triangles * 4.0 / len(part.idx), min(1.0, triangles / (len(pieces) * 3.0))))
    kept = np.random.default_rng(seed).random(len(pieces)) < keep_share
    kept[np.argmax(np.bincount(label, part.areas()))] = True
    mask = kept[label]
    area = part.areas()
    widen = min(grow, float(np.sqrt(area.sum() / max(area[mask].sum(), 1e-12))))
    p = part.p.copy()
    corner = part.idx[mask].reshape(-1)
    owner = np.repeat(label[mask], 3)
    centre = np.zeros((len(pieces), 3))
    np.add.at(centre, owner, part.p[corner])
    centre /= np.maximum(np.bincount(owner, minlength=len(pieces)), 1)[:, None]
    scale = np.array([widen, 1.0 + (widen - 1) * 0.3, widen])
    p[corner] = centre[owner] + (part.p[corner] - centre[owner]) * scale
    return simplify(Part(p, part.n, part.uv, part.idx[mask], part.material).compact(), triangles)


def write_glb(path, p, n, uv, uv2, colour, idx):
    """Same attributes as art/village: POSITION, NORMAL, TANGENT, TEXCOORD_0,
    TEXCOORD_1, COLOR_0 (normalised u16), u32 indices."""
    idx = idx.reshape(-1, 3)
    n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-9)
    # Tangents from the uv gradient, orthogonalised; w is the handedness.
    e1, e2 = p[idx[:, 1]] - p[idx[:, 0]], p[idx[:, 2]] - p[idx[:, 0]]
    d1, d2 = uv[idx[:, 1]] - uv[idx[:, 0]], uv[idx[:, 2]] - uv[idx[:, 0]]
    det = d1[:, 0] * d2[:, 1] - d2[:, 0] * d1[:, 1]
    inv = np.where(np.abs(det) > 1e-12, 1 / np.where(det == 0, 1, det), 0)[:, None]
    t = (e1 * d2[:, 1:2] - e2 * d1[:, 1:2]) * inv
    b = (e2 * d1[:, 0:1] - e1 * d2[:, 0:1]) * inv
    tan, bit = np.zeros_like(p), np.zeros_like(p)
    for k in range(3):
        np.add.at(tan, idx[:, k], t)
        np.add.at(bit, idx[:, k], b)
    tan -= n * np.sum(tan * n, axis=1, keepdims=True)
    length = np.linalg.norm(tan, axis=1, keepdims=True)
    helper = np.where(np.abs(n[:, :1]) < 0.9, [1.0, 0, 0], [0, 0, 1.0])
    tan = np.where(length > 1e-9, tan / np.maximum(length, 1e-9), np.cross(helper, n))
    hand = np.where(np.sum(np.cross(n, tan) * bit, axis=1) < 0, -1.0, 1.0)
    tangent = np.concatenate([tan, hand[:, None]], 1)
    blob, views, accessors, prim = bytearray(), [], [], {}

    def put(data, ctype, kind, target, normalized=False):
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": data.nbytes, "target": target})
        accessors.append({"bufferView": len(views) - 1, "componentType": ctype, "count": len(data), "type": kind})
        if normalized:
            accessors[-1]["normalized"] = True
        blob.extend(data.tobytes())
        blob.extend(b"\0" * (-len(blob) % 4))
        return len(accessors) - 1

    for name, data, kind in (("POSITION", p, "VEC3"), ("NORMAL", n, "VEC3"), ("TANGENT", tangent, "VEC4"),
                             ("TEXCOORD_0", uv, "VEC2"), ("TEXCOORD_1", uv2, "VEC2")):
        prim[name] = put(np.ascontiguousarray(data, "<f4"), 5126, kind, 34962)
    accessors[prim["POSITION"]].update(min=p.min(0).tolist(), max=p.max(0).tolist())
    prim["COLOR_0"] = put((np.clip(colour, 0, 1) * 65535 + 0.5).astype("<u2"), 5123, "VEC4", 34962, True)
    indices = put(np.ascontiguousarray(idx.reshape(-1), "<u4"), 5125, "SCALAR", 34963)
    doc = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": [0]}],
           "nodes": [{"mesh": 0, "name": path.stem}],
           "meshes": [{"primitives": [{"attributes": prim, "indices": indices}]}],
           "buffers": [{"byteLength": len(blob)}], "bufferViews": views, "accessors": accessors}
    text = json.dumps(doc, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    with open(path, "wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(blob)))
        f.write(struct.pack("<I4s", len(text), b"JSON") + text)
        f.write(struct.pack("<I4s", len(blob), b"BIN\0") + blob)
