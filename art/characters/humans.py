#!/usr/bin/env python3
"""Villagers: MakeHuman CC0 base mesh, morphs, rig, skins and clothes, animated by CMU motion capture.

    python3 art/characters/fetch.py && python3 art/characters/humans.py   -> build/villager_*.glb

No Blender and no MakeHuman code: the .obj, .target, .mhclo and .bvh files are read directly.
"""
import gzip
import io
import json
import os
import sys
import zipfile

import numpy as np
from PIL import Image, ImageFilter
from scipy.spatial import cKDTree

import gltf
from common import BUILD, CACHE, mat_q, qbetween, qmat, unit
from fetch import fetch

FPS = 30
MH = os.path.join(CACHE, "mh")

# (x0, y0, x1, y1, source dx, source dy) in the 2048 px diffuse
ERASE = {"female_casualsuit02_diffuse.png": ((1450, 315, 1790, 635, -1000, 20),),
         "male_casualsuit04_diffuse.png": ((1005, 200, 1285, 480, -760, 0),)}

VILLAGERS = {
    "awa": dict(sex="female", age="young", race="african", weight=-0.1, height=0.15,
                skin="young_african_female", eyes="brown", hair="braid01", clothes=("female_casualsuit02", "shoes03")),
    "marcel": dict(sex="male", age="old", race="caucasian", weight=0.45, height=-0.1,
                   skin="old_caucasian_male", eyes="grey", hair="short02", grey=True,
                   clothes=("male_worksuit01", "shoes01")),
    "kenji": dict(sex="male", age="young", race="asian", weight=-0.2, height=0.05,
                  skin="young_asian_male", eyes="brownlight", hair="short02", clothes=("male_casualsuit04", "shoes03")),
    "odette": dict(sex="female", age="old", race="caucasian", weight=0.25, height=-0.3,
                   skin="old_caucasian_female", eyes="blue", hair="ponytail01", grey=True,
                   clothes=("female_elegantsuit01", "shoes01")),
}


# sources ----------------------------------------------------------------------
def read_obj(text):
    v, vt, faces, group = [], [], [], ""
    for line in text.splitlines():
        p = line.split()
        if not p:
            continue
        if p[0] == "v":
            v.append([float(x) for x in p[1:4]])
        elif p[0] == "vt":
            vt.append([float(p[1]), float(p[2])])
        elif p[0] == "g":
            group = p[1]
        elif p[0] == "f":
            c = [tuple(int(x) - 1 if x else 0 for x in (s.split("/") + ["1"])[:2]) for s in p[1:]]
            faces.append((group, c))
    return np.array(v), np.array(vt or [[0, 0]]), faces


def target(name):
    with gzip.open(os.path.join(MH, "targets", name + ".target.gz"), "rt") as fh:
        rows = [line.split() for line in fh if line.strip() and line[0] != "#"]
    a = np.array(rows, float).reshape(-1, 4)     # the average/average targets are empty
    return a[:, 0].astype(int), a[:, 1:4]


def morph(base, spec):
    v = base.copy()

    def add(name, k):
        i, d = target(name)
        v[i] += d * k

    g, a = spec["sex"], spec["age"]
    add(f"{spec['race']}-{g}-{a}", 1.0)
    w, h = spec["weight"], spec["height"]
    add(f"universal-{g}-{a}-averagemuscle-averageweight", 1 - abs(w))
    add(f"universal-{g}-{a}-averagemuscle-{'maxweight' if w > 0 else 'minweight'}", abs(w))
    add(f"{g}-{a}-averagemuscle-averageweight-{'maxheight' if h > 0 else 'minheight'}", abs(h))
    return v


class Assets:
    def __init__(self):
        self.zip = zipfile.ZipFile(os.path.join(MH, "assets.zip"))
        self.names = self.zip.namelist()

    def find(self, folder, suffix):
        hits = [n for n in self.names if n.startswith(folder + "/") and n.endswith(suffix)]
        if not hits:
            raise SystemExit(f"missing {folder}/*{suffix}")
        return hits[0]

    def text(self, name):
        return self.zip.read(name).decode("utf-8", "replace")

    def texture(self, name, size=1024, alpha=False, grey=False):
        im = Image.open(io.BytesIO(self.zip.read(name))).convert("RGBA")
        for x0, y0, x1, y1, dx, dy in ERASE.get(os.path.basename(name), ()):   # printed MakeHuman emblems
            patch = im.crop((x0 + dx, y0 + dy, x1 + dx, y1 + dy))
            mask = Image.new("L", patch.size, 0)
            mask.paste(255, (16, 16, patch.width - 16, patch.height - 16))
            im.paste(patch, (x0, y0), mask.filter(ImageFilter.GaussianBlur(7)))
        im.thumbnail((size, size), Image.LANCZOS)
        if grey:
            a = np.asarray(im).astype(float)
            lum = a[..., :3] @ (0.3, 0.6, 0.1)
            a[..., :3] = np.clip(105 + lum * 0.95, 0, 255)[..., None]
            im = Image.fromarray(a.astype("uint8"), "RGBA")
        out = io.BytesIO()
        if alpha:
            im.save(out, "PNG", optimize=True)
        else:
            im.convert("RGB").save(out, "JPEG", quality=88)
        return out.getvalue()


def fit(assets, path, body):
    """MakeClothes fitting: each vertex follows three base vertices plus a scaled offset."""
    refs, bary, off, scale, deleted, mode = [], [], [], np.ones(3), set(), None
    obj = None
    for line in assets.text(path).splitlines():
        p = line.split()
        if not p or p[0].startswith("#"):
            continue
        if p[0] == "obj_file":
            obj = os.path.dirname(path) + "/" + p[1]
        elif p[0] in ("x_scale", "y_scale", "z_scale"):
            i = "xyz".index(p[0][0])
            scale[i] = abs(body[int(p[1]), i] - body[int(p[2]), i]) / float(p[3])
        elif p[0] == "verts":
            mode = "verts"
        elif p[0] == "delete_verts":
            mode = "delete"
        elif mode == "verts" and p[0].isdigit():
            if len(p) == 1:
                refs.append([int(p[0])] * 3)
                bary.append([1, 0, 0])
                off.append([0, 0, 0])
            else:
                refs.append([int(x) for x in p[:3]])
                bary.append([float(x) for x in p[3:6]])
                off.append([float(x) for x in p[6:9]])
        elif mode == "delete":
            i = 0
            while i < len(p) and p[i].isdigit():
                if i + 2 < len(p) and p[i + 1] == "-":
                    deleted.update(range(int(p[i]), int(p[i + 2]) + 1))
                    i += 3
                else:
                    deleted.add(int(p[i]))
                    i += 1
    refs, bary = np.array(refs), np.array(bary, float)
    v = (body[refs] * bary[..., None]).sum(1) + np.array(off) * scale
    _, vt, faces = read_obj(assets.text(obj))
    return v, vt, faces, refs, bary, deleted


def primitive(v, vt, faces, weights):
    """Split vertices on UV seams, triangulate, keep normals smooth across the seams."""
    index, pairs, tris = {}, [], []
    for _, c in faces:
        ids = []
        for key in c:
            if key not in index:
                index[key] = len(pairs)
                pairs.append(key)
            ids.append(index[key])
        for i in range(1, len(ids) - 1):
            tris.append((ids[0], ids[i], ids[i + 1]))
    pairs, tris = np.array(pairs), np.array(tris)
    normals = gltf.vertex_normals(v, pairs[:, 0][tris])[pairs[:, 0]]
    uv = vt[pairs[:, 1]].copy()
    uv[:, 1] = 1 - uv[:, 1]
    return dict(v=v[pairs[:, 0]], f=tris, uv=uv, normal=normals, w=weights[pairs[:, 0]])


# rig --------------------------------------------------------------------------
def load_rig(groups, body):
    rig = json.load(open(os.path.join(MH, "rig.cmu_mb.json")))
    rig = rig.get("bones", rig)
    names = []
    while len(names) < len(rig):
        names += [n for n, b in rig.items() if n not in names and (not b.get("parent") or b["parent"] in names)]
    parents = [names.index(rig[n]["parent"]) if rig[n].get("parent") else -1 for n in names]

    def point(spec):
        how = spec.get("strategy")
        if how == "CUBE":
            return body[groups[spec["cube_name"]]].mean(0)
        if how == "VERTEX":
            return body[spec["vertex_index"]]
        if how == "MEAN":
            return body[spec["vertex_indices"]].mean(0)
        raise SystemExit(f"unknown joint strategy {how}")

    heads = np.array([point(rig[n]["head"]) for n in names])
    w = np.zeros((len(body), len(names)))
    for bone, pairs in json.load(open(os.path.join(MH, "weights.cmu_mb.json")))["weights"].items():
        for i, k in pairs:
            w[i, names.index(bone)] = k
    have = np.where(w.sum(1) > 0.01)[0]
    lack = np.where(w.sum(1) <= 0.01)[0]
    w[lack] = w[have[cKDTree(body[have]).query(body[lack])[1]]]
    return names, parents, heads, w / w.sum(1, keepdims=True)


# motion -----------------------------------------------------------------------
class BVH:
    def __init__(self, path):
        lines = open(path).read().split("MOTION")
        self.names, self.parent, self.offset, self.channels = [], [], [], []
        stack, end = [], False
        for line in lines[0].splitlines():
            p = line.split()
            if not p:
                continue
            if p[0] in ("ROOT", "JOINT"):
                self.parent.append(stack[-1] if stack else -1)
                self.names.append(p[1])
                self.offset.append(None)
                self.channels.append([])
                cur = len(self.names) - 1
            elif p[0] == "End":
                end = True
            elif p[0] == "{":
                if not end:
                    stack.append(cur)
            elif p[0] == "}":
                if end:
                    end = False
                else:
                    stack.pop()
            elif p[0] == "OFFSET" and not end:
                self.offset[stack[-1]] = [float(x) for x in p[1:]]
            elif p[0] == "CHANNELS":
                self.channels[stack[-1]] = p[2:]
        self.offset = np.array(self.offset)
        body = lines[1].strip().splitlines()
        self.dt = float(body[1].split()[-1])
        data = np.array([row.split() for row in body[3:] if row.strip()], float)   # [2]: skip the T-pose
        data = data[::max(1, int(round(1 / FPS / self.dt)))]
        n, col = len(data), 0
        self.rot = np.zeros((n, len(self.names), 3, 3))
        self.pos = np.zeros((n, 3))
        for j, chans in enumerate(self.channels):
            m = np.tile(np.eye(3), (n, 1, 1))
            for c in chans:
                x = data[:, col]
                col += 1
                if c.endswith("position"):
                    if j == 0:
                        self.pos[:, "XYZ".index(c[0])] = x
                    continue
                i = "XYZ".index(c[0])
                a, b = (i + 1) % 3, (i + 2) % 3
                r = np.tile(np.eye(3), (n, 1, 1))
                cs, sn = np.cos(np.radians(x)), np.sin(np.radians(x))
                r[:, a, a], r[:, b, b], r[:, a, b], r[:, b, a] = cs, cs, -sn, sn
                m = m @ r
            p = self.parent[j]
            self.rot[:, j] = self.rot[:, p] @ m if p >= 0 else m          # world rotations
        self.rest = np.zeros((len(self.names), 3))
        for j in range(1, len(self.names)):
            self.rest[j] = self.rest[self.parent[j]] + self.offset[j]


ALIGN = {"UpLeg": "Leg", "Leg": "Foot", "Arm": "ForeArm", "ForeArm": "Hand"}


def retarget(bvh, names, parents, heads):
    """World rotations for our bones (N,B,3,3) and hips positions, scaled to our leg length."""
    n = len(bvh.rot)
    world = np.tile(np.eye(3), (n, len(names), 1, 1))
    align = [np.eye(3)] * len(names)
    for b, name in enumerate(names):
        for side in ("Left", "Right"):
            for limb, child in ALIGN.items():
                if name == side + limb:
                    j, c = bvh.names.index(name), bvh.names.index(side + child)
                    align[b] = qmat(qbetween(heads[names.index(side + child)] - heads[b], bvh.rest[c] - bvh.rest[j]))
            if name in (side + "Hand", side + "FingerBase", side + "HandFinger1", side[0] + "Thumb"):
                align[b] = align[names.index(side + "ForeArm")]
    for b, name in enumerate(names):
        other = name.replace("HandFinger1", "HandIndex1")
        if other in bvh.names:
            world[:, b] = bvh.rot[:, bvh.names.index(other)] @ align[b]
        elif parents[b] >= 0:
            world[:, b] = world[:, parents[b]]
    leg = lambda h, ix: np.linalg.norm(h[ix("LeftUpLeg")] - h[ix("LeftLeg")]) + \
        np.linalg.norm(h[ix("LeftLeg")] - h[ix("LeftFoot")])
    scale = leg(heads, names.index) / leg(bvh.rest, bvh.names.index)
    return world, bvh.pos * scale


def find_cycle(world, pos, lo, hi):
    """Best pair of frames one gait period apart (pose and velocity match)."""
    f = np.concatenate((world.reshape(len(world), -1), pos[:, 1:2] * 8), 1)
    vel = np.gradient(f, axis=0)
    best = None
    for p in range(int(lo * FPS), int(hi * FPS) + 1):
        for i in range(2, len(f) - p - 2):
            d = np.linalg.norm(f[i] - f[i + p]) + 2 * np.linalg.norm(vel[i] - vel[i + p])
            if best is None or d < best[0]:
                best = (d, i, p)
    return best[1], best[1] + best[2]


def calmest(world, seconds, names, gesture=0.0):
    """Upright, quiet window whose first and last poses match."""
    n = int(seconds * FPS)
    f = world.reshape(len(world), -1)
    up = np.array((0, 1.0, 0))
    lean = sum(1 - (world[:, names.index(b)] @ up)[:, 1] for b in ("Hips", "Spine1", "Head"))
    fwd = np.stack([world[:, names.index(b)] @ np.array((0, 0, 1.0)) for b in ("Hips", "Head")], 1)
    turn = 1 - (unit(fwd[:, 0]) * unit(fwd[:, 1])).sum(1)
    feet = sum(1 - (world[:, names.index(b)] @ up)[:, 1] for b in ("LeftUpLeg", "RightUpLeg", "LeftLeg", "RightLeg"))
    speed = np.r_[0, np.linalg.norm(np.diff(f, axis=0), axis=1)]

    at = [world[:, names.index(b)] @ up for b in ("LeftForeArm", "RightForeArm", "LeftArm", "RightArm")]
    hands = np.r_[0, sum(np.linalg.norm(np.diff(a, axis=0), axis=1) for a in at)]

    def score(i):
        k = slice(i, i + n)
        return np.linalg.norm(f[i] - f[i + n]) + 12 * lean[k].mean() + 6 * turn[k].mean() + 8 * feet[k].mean() \
            + 3 * speed[k].mean() \
            - gesture * hands[k].mean()

    i = min(range(5, len(f) - n - 1, 3), key=score)
    return i, i + n


def make_clip(world, pos, span, names, parents, heads, soles, locomotion=False):
    i, j = span
    w, p = world[i:j + 1].copy(), pos[i:j + 1].copy()
    hips = names.index("Hips")
    if locomotion:
        d = p[-1] - p[0]
        yaw = np.arctan2(d[0], d[2])
        speed = float(np.hypot(d[0], d[2]) / ((j - i) / FPS))
    else:
        fwd = w[:, hips] @ np.array((0, 0, 1.0))
        yaw = np.arctan2(fwd[:, 0].mean(), fwd[:, 2].mean())
        speed = 0.0
    r = np.array(((np.cos(yaw), 0, -np.sin(yaw)), (0, 1, 0), (np.sin(yaw), 0, np.cos(yaw))))
    w, p = r @ w, p @ r.T
    p -= np.linspace(0, 1, len(p))[:, None] * (p[-1] - p[0]) * np.array((1, 0, 1))     # in place
    p[:, [0, 2]] -= p[:, [0, 2]].mean(0)
    q = mat_q(w)                                                    # world quaternions
    for k in range(1, len(q)):
        q[k] *= np.where((q[k] * q[k - 1]).sum(-1, keepdims=True) < 0, -1, 1)
    blend = min(int(0.25 * FPS), len(q) // 4)
    dq = q[0] * np.where((q[0] * q[-1]).sum(-1, keepdims=True) < 0, -1, 1) - q[-1]     # close the loop
    k = np.linspace(0, 1, blend)[:, None, None] ** 2
    q[-blend:] = unit(q[-blend:] + k * dq)
    p[-blend:] += k[:, 0] * (p[0] - p[-1])
    w = qmat(q)
    local = np.where(np.array(parents)[None, :, None, None] >= 0,
                     np.swapaxes(w[:, np.maximum(parents, 0)], -1, -2) @ w, w)
    lq = mat_q(local)
    for k in range(1, len(lq)):
        lq[k] *= np.where((lq[k] * lq[k - 1]).sum(-1, keepdims=True) < 0, -1, 1)
    # put the lowest sole on the ground over the whole clip
    at = np.zeros((len(w), len(names), 3))
    for b, par in enumerate(parents):
        at[:, b] = p if par < 0 else at[:, par] + np.einsum("nij,j->ni", w[:, par], heads[b] - heads[par])
    low = np.min([(at[:, b, None] + np.einsum("nij,vj->nvi", w[:, b], v - heads[b]))[..., 1].min(1)
                  for b, v in soles], axis=0)
    p[:, 1] -= np.percentile(low, 15 if locomotion else 50)
    return {"t": np.arange(len(q)) / FPS, "rot": lq, "pos": {hips: p}}, speed


def motions():
    return {k: BVH(os.path.join(CACHE, "mocap", f + ".bvh"))
            for k, f in (("walk", "08_11"), ("run", "09_01"), ("idle", "137_28"), ("talk", "18_08"),
                         ("wave", "111_37"))}


def build(name, spec, assets, base, vt, faces, bvhs):
    body = morph(base, spec)
    groups = {}
    for g, c in faces:
        groups.setdefault(g, set()).update(i for i, _ in c)
    groups = {g: sorted(s) for g, s in groups.items()}
    ground = body[groups["body"], 1].min()
    body = (body - (0, ground, 0)) * 0.1                                    # decimetres -> metres
    names, parents, heads, weights = load_rig(groups, body)

    prims, deleted = [], set()

    def add(kind, mhclo, texture, material, lift=0.0):
        v, uvt, f, refs, bary, gone = fit(assets, mhclo, body / 0.1)
        v = v * 0.1
        wv = (weights[refs] * bary[..., None]).sum(1)
        wv = np.clip(wv, 0, None)
        pr = primitive(v, uvt, f, wv / np.maximum(wv.sum(1, keepdims=True), 1e-9))
        key = f"{name}_{kind}"
        pr.update(name=key, material=dict(material, image=key, images={key: texture}))
        prims.append(pr)
        deleted.update(gone)

    for item in spec["clothes"]:
        folder = "clothes/" + item
        add(item, assets.find(folder, ".mhclo"), assets.texture(assets.find(folder, "diffuse.png"), alpha=False),
            dict(rough=0.8, double=True))
    folder = "hair/" + spec["hair"]
    add("hair", assets.find(folder, ".mhclo"),
        assets.texture(assets.find(folder, "diffuse.png"), alpha=True, grey=spec.get("grey", False)),
        dict(rough=0.6, double=True, alpha=True))
    for kind, folder in (("eyebrows", "eyebrows/eyebrow001"), ("eyelashes", "eyelashes/eyelashes01")):
        add(kind, assets.find(folder, ".mhclo"),
            assets.texture(assets.find(folder, ".png"), 512, alpha=True, grey=spec.get("grey", False)),
            dict(rough=0.8, double=True, alpha=True))
    add("eyes", assets.find("eyes/low-poly", ".mhclo"),
        assets.texture(f"eyes/materials/{spec['eyes']}_eye.png", 256, alpha=True), dict(rough=0.15, alpha=True))

    skin_faces = [(g, c) for g, c in faces if g == "body" and not all(i in deleted for i, _ in c)]
    pr = primitive(body, vt, skin_faces, weights)
    key = name + "_skin"
    pr.update(name=key, material=dict(rough=0.78, image=key, images={key: assets.texture(
        assets.find("skins/" + spec["skin"], ".png"))}))
    prims.insert(0, pr)

    # sole points, per foot bone, to keep the clips on the ground
    every = np.concatenate([p["v"] for p in prims])
    wall = np.concatenate([p["w"] for p in prims])
    soles = []
    for bone in ("LeftFoot", "LeftToeBase", "RightFoot", "RightToeBase"):
        b = names.index(bone)
        pts = every[(wall.argmax(1) == b) & (every[:, 1] < 0.05)]
        if len(pts):
            soles.append((b, pts[::max(1, len(pts) // 40)]))

    clips, speeds = {}, {}
    for clip, bvh in bvhs.items():
        world, pos = retarget(bvh, names, parents, heads)
        if clip in ("walk", "run"):
            span = find_cycle(world, pos, *((0.95, 1.6) if clip == "walk" else (0.55, 0.9)))
        elif clip == "wave":
            span = (0, len(world) - 1)
        else:
            span = calmest(world, 4.0 if clip == "idle" else 6.0, names, 60.0 if clip == "talk" else 0.0)
        clips[clip], speed = make_clip(world, pos, span, names, parents, heads, soles, clip in ("walk", "run"))
        if speed:
            speeds[clip + "_speed_mps"] = round(speed, 2)

    path = os.path.join(BUILD, f"villager_{name}.glb")
    tris = gltf.write(path, names, parents, heads, prims, clips,
                      {"role": "villager", "height_m": round(float(every[:, 1].max()), 2), **speeds})
    durations = {c: round(float(v["t"][-1]), 2) for c, v in clips.items()}
    print(name, tris, "triangles", os.path.getsize(path) // 1024, "KiB", round(float(every[:, 1].max()), 2), "m",
          len(names), "bones", speeds, durations)


def main():
    fetch()
    os.makedirs(BUILD, exist_ok=True)
    assets = Assets()
    base, vt, faces = read_obj(open(os.path.join(MH, "base.obj")).read())
    bvhs = motions()
    for name, spec in VILLAGERS.items():
        if len(sys.argv) < 2 or name in sys.argv[1:]:
            build(name, spec, assets, base, vt, faces, bvhs)


if __name__ == "__main__":
    main()
