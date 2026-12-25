"""The same mean colour at every level of detail.

`match` repaints a far level from its near level: each far vertex takes the mean
tint and baked occlusion of the near surface of the same material around it,
then each material is scaled so that its area weighted mean is the near one.
`mean` measures a built mesh the way check.py compares levels."""
import json
import struct

import numpy as np
from scipy.spatial import cKDTree

SAMPLE = 0.004  # m2 of surface per sample


def samples(parts, key):
    """Points spread over the triangles: {key(part): (position, normal, rgba, area each)}."""
    bag = {}
    rng = np.random.default_rng(1)
    for part in parts:
        p, n, c, idx = part[0], part[1], part[4], part[6]
        v = p[idx]
        area = np.linalg.norm(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]), axis=1) / 2
        count = np.clip(np.ceil(area / SAMPLE).astype(int), 1, 400)
        tri = np.repeat(np.arange(len(idx)), count)
        r, s = np.sqrt(rng.random(len(tri))), rng.random(len(tri))
        w = np.stack([1 - r, r * (1 - s), r * s], 1)[:, :, None]
        bag.setdefault(key(part), []).append(((v[tri] * w).sum(1), (n[idx][tri] * w).sum(1),
                                             (c[idx][tri] * w).sum(1), area[tri] / count[tri]))
    return {k: [np.concatenate(x) for x in zip(*rows)] for k, rows in bag.items()}


def shade(part, occlusion, foliage):
    """The part with its occlusion written in the colour alpha."""
    p, n, t, uv, c, uv2, idx = part
    c = np.clip(c, 0, 1)  # what the export keeps
    if foliage:
        c[:, 3] = occlusion.ao(p, np.tile([0.0, 1.0, 0.0], (len(p), 1))) * 0.6 + 0.4
    else:
        c[:, 3] = occlusion.ao(p, n)
    return p, n, t, uv, c, uv2, idx


def match(near, far, foliage):
    """`near` and `far`: Mesh objects whose parts already carry their occlusion."""
    if not near.parts or not far.parts:
        return
    key = (lambda part: 0) if foliage else (lambda part: int(part[5][0, 0]))
    source = samples(near.parts, key)
    done = []
    for part in far.parts:
        p, n, t, uv, c, uv2, idx = part
        c = c.copy()
        if key(part) in source:
            q, qn, qc, _ = source[key(part)]
            tree = cKDTree(np.concatenate([q, qn * 0.25], 1))  # a face does not take the other side's colour
            _, k = tree.query(np.concatenate([p, n * 0.25], 1), k=min(48, len(q)), workers=-1)
            c = qc[k.reshape(len(p), -1)].mean(axis=1)
        done.append((p, n, t, uv, c, uv2, idx))
    # per material, then nothing is left but rounding
    got = samples(done, key)
    for k, (q, qn, qc, w) in got.items():
        if k not in source:
            continue
        want = (source[k][2] * source[k][3][:, None]).sum(0) / source[k][3].sum()
        have = (qc * w[:, None]).sum(0) / w.sum()
        gain = np.clip(want / np.maximum(have, 1e-5), 0.6, 1.6)
        for part in done:
            if key(part) == k:
                part[4][:] = np.clip(part[4] * gain, 0, 1)
    far.parts = done


def seen(parts, foliage, layers):
    """(sum of colour x area, area) of built parts, with the formula of `mean`."""
    total, area = np.zeros(3), 0.0
    for part in parts:
        p, c, uv2, idx = part[0], np.clip(part[4], 0, 1), part[5], part[6]  # as exported
        v = p[idx]
        a = np.linalg.norm(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]), axis=1) / 2
        rgb, ao = c[idx][:, :, :3].mean(1), c[idx][:, :, 3].mean(1)
        if foliage:
            rgb = rgb * ao[:, None]
        else:
            layer = np.rint(uv2[idx[:, 0], 0]).astype(int)
            lit = layer >= 100
            shaded = np.minimum(layers[np.where(lit, 0, layer)] * rgb * 1.9, 0.92) * (ao * ao * 0.55 + ao * 0.45)[:, None]
            rgb = np.where(lit[:, None], rgb, shaded)
        total += (rgb * a[:, None]).sum(0)
        area += a.sum()
    return total, area


def balance(near, far, layers):
    """The last step, on whole pieces: materials do not cover the same share of
    a far level as of a near one, so its tints are scaled until the two means meet."""
    def mean_of(piece):
        a, b = seen(piece.o.parts, False, layers), seen(piece.f.parts, True, layers)
        return (a[0] + b[0]) / max(a[1] + b[1], 1e-9)

    want = mean_of(near)
    for _ in range(14):
        gain = np.clip(want / np.maximum(mean_of(far), 1e-5), 0.5, 2.0)
        if np.abs(gain - 1).max() < 0.005:
            break
        for mesh in (far.o, far.f):
            parts = []
            for part in mesh.parts:
                c = part[4].copy()
                c[:, :3] = np.clip(c[:, :3] * gain, 0, 1)
                parts.append(part[:4] + (c,) + part[5:])
            mesh.parts = parts


def read(path):
    data = path.read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20 + size])
    blob = data[28 + size:]
    prim = doc["meshes"][0]["primitives"][0]

    def get(i):
        a = doc["accessors"][i]
        view = doc["bufferViews"][a["bufferView"]]
        kind = {5126: "<f4", 5125: "<u4", 5123: "<u2"}[a["componentType"]]
        width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        out = np.frombuffer(blob, kind, a["count"] * width, view.get("byteOffset", 0) + a.get("byteOffset", 0))
        out = out.reshape(-1, width)
        return out / 65535.0 if a.get("normalized") else out

    at = prim["attributes"]
    return (get(at["POSITION"]), get(at["TEXCOORD_1"]), get(at["COLOR_0"]),
            get(prim["indices"]).reshape(-1, 3))


def rebalance(out, lods, layers):
    """Scales the vertex colours of the written far level until its mean is the
    near one's again."""
    if len(lods) < 2 or not lods[0] or not lods[1]:
        return
    want = mean(out, lods[0], layers)[0]
    for _ in range(3):
        ratio = np.clip(want / np.maximum(mean(out, lods[1], layers)[0], 1e-4), 0.8, 1.25)
        if np.abs(ratio - 1).max() < 0.02:
            return
        for info in lods[1].values():
            scale(out / info["file"], ratio)


def scale(path, ratio):
    data = bytearray(path.read_bytes())
    size = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20 + size])
    a = doc["accessors"][doc["meshes"][0]["primitives"][0]["attributes"]["COLOR_0"]]
    view = doc["bufferViews"][a["bufferView"]]
    colour = np.frombuffer(data, "<u2", a["count"] * 4, 28 + size + view.get("byteOffset", 0) + a.get("byteOffset", 0))
    colour = colour.reshape(-1, 4)
    colour[:, :3] = np.clip(colour[:, :3] * ratio + 0.5, 0, 65535)
    path.write_bytes(data)


def layer_colours(albedo):
    """Linear mean of each of the 16 layers of textures/albedo.png."""
    from PIL import Image
    a = np.asarray(Image.open(albedo).convert("RGB").resize((512, 512), Image.BOX), float) / 255
    a = np.where(a > 0.04045, ((a + 0.055) / 1.055) ** 2.4, a / 12.92)
    return np.array([a[j * 128:(j + 1) * 128, i * 128:(i + 1) * 128].mean((0, 1)) for j in range(4) for i in range(4)])


def mean(out, parts, layers):
    """(area weighted mean linear colour as the reference shader sees it, area)
    of one level, `parts` being its placement.json entry."""
    total, area = np.zeros(3), 0.0
    for kind, info in parts.items():
        p, uv2, c, idx = read(out / info["file"])
        v = p[idx]
        a = np.linalg.norm(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]), axis=1) / 2
        rgb, ao = c[idx][:, :, :3].mean(1), c[idx][:, :, 3].mean(1)
        if kind == "opaque":
            layer = np.rint(uv2[idx[:, 0], 0]).astype(int)
            lit = layer >= 100  # glass, lanterns and rooms: the tint is the colour
            tex = layers[np.where(lit, 0, layer)]
            rgb = np.where(lit[:, None], rgb, np.minimum(tex * rgb * 1.9, 0.92) * (ao * ao * 0.55 + ao * 0.45)[:, None])
        else:
            rgb = rgb * ao[:, None]
        total += (rgb * a[:, None]).sum(0)
        area += a.sum()
    return total / max(area, 1e-9), area
