#!/usr/bin/env python3
"""Six houses grew (interiors): what is frozen in planting.json follows its wall.

    python scripts/refreeze_planting.py            # write planting.json
    python scripts/refreeze_planting.py --prove    # against BASE: nothing else moves

The map, per volume and per ground axis, in the frame the house had: outside a
wall an element keeps its distance to it; along a wall it keeps its place in
proportion. Model, turn and scale never change. Nothing is drawn, nothing is
removed: what cannot follow is listed."""
import array
import collections
import io
import json
import math
import pathlib
import pickle
import subprocess
import sys
import tarfile
import tempfile
import types

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = "93275f6"    # the village before the six houses grew
GROUND_KINDS = ("planting", "ground")

# run inside an art/village directory: what stands where, pickled to argv[1]
DUMP = r'''
import contextlib, hashlib, io, pickle, sys, types
sys.path.insert(0, ".")
import numpy as np
import build, houses, interiors
from jobs import parallel

def tris(piece):
    out = []
    for mesh in (piece.o, piece.f):
        for part in mesh.parts:
            idx = part[6].reshape(-1, 3)
            p, c = np.round(part[0][idx], 3) + 0.0, np.round(part[4][idx], 3) + 0.0
            out += [a.tobytes() + b.tobytes() for a, b in zip(p.astype("f4"), c.astype("f4"))]
    return out

specs = {n: repr([(v["w"], v["d"], v.get("at"), v.get("ground"), v.get("upper")) for v in s["volumes"]])
         for n, s in build.SPECS.items()}
facades = {}
enter = [n for n in build.SPECS if n in interiors.NAMES]
for name, (chosen, done, said) in zip(enter, parallel(build._furnish, enter)):
    build.SPECS[name].update(chosen)
    build.FURNISHED[name] = done
    facades[name] = [sorted(tris(level)) for level in done["levels"]]
for name, spec in build.SPECS.items():
    if name not in facades:
        facades[name] = [sorted(tris(houses.build(spec, lod))) for lod in (0, 1)]
digest = {n: [hashlib.sha256(b"".join(t)).hexdigest() for t in levels] for n, levels in facades.items()}
for done in build.FURNISHED.values():      # tools are new objects, compared apart
    for room in done["rooms"]:
        room.tools = []
with contextlib.redirect_stdout(io.StringIO()):
    scatter = build.scatter()
ground = {lod: [t for piece in build.ground(lod).values() for t in tris(piece)] for lod in (0, 1)}
pickle.dump({"places": build.PLACES, "facades": digest, "scatter": scatter,
             "ground": ground, "foot": {n: houses.footprints(s) for n, s in build.SPECS.items()}},
            open(sys.argv[1], "wb"))
'''


def dump(village, out):
    subprocess.run([sys.executable, "-c", DUMP, str(out)], cwd=village, check=True, stdout=sys.stderr)
    return pickle.loads(out.read_bytes())    # written just above by our own code, in a private directory


def base_tree(tmp):
    data = subprocess.run(["git", "archive", BASE, "art/village"], cwd=ROOT, check=True, capture_output=True).stdout
    tarfile.open(fileobj=io.BytesIO(data)).extractall(tmp, filter="data")
    return pathlib.Path(tmp) / "art" / "village"


def key(place):
    return (place[0], *(round(float(v), 3) for v in place[1:]))


def local(place, x, z):
    _, px, _, pz, yaw = place
    c, s = math.cos(yaw), math.sin(yaw)
    return c * (x - px) - s * (z - pz), s * (x - px) + c * (z - pz)


def world(place, u, v):
    _, px, _, pz, yaw = place
    c, s = math.cos(yaw), math.sin(yaw)
    return px + c * u + s * v, pz - s * u + c * v


def depth(rect, u, v):
    """How far inside the rectangle (negative: outside)."""
    return min(u - rect[0], rect[1] - u, v - rect[2], rect[3] - v)


def along(t, a, b, c, d):
    """[a, b] -> [c, d]: beyond an end, the distance to it is kept."""
    return t + c - a if t < a else t + d - b if t > b else c + (t - a) / (b - a) * (d - c)


class Grown:
    def __init__(self, old_place, new_place, old_foot, new_foot):
        self.old, self.new = old_place, new_place
        shift = local(old_place, new_place[1], new_place[3])
        self.rects = []
        for (x, z, w, d, _), (nx, nz, nw, nd, _) in zip(old_foot, new_foot):
            nx, nz = nx + shift[0], nz + shift[1]
            self.rects.append(([x - w / 2, x + w / 2, z - d / 2, z + d / 2],
                               [nx - nw / 2, nx + nw / 2, nz - nd / 2, nz + nd / 2]))

    def deepest(self, x, z, which):
        u, v = local(self.old, x, z)
        return max(depth(r[which], u, v) for r in self.rects)

    def follow(self, x, z):
        u, v = local(self.old, x, z)
        a, b = max(self.rects, key=lambda r: depth(r[0], u, v))
        return world(self.old, along(u, a[0], a[1], b[0], b[1]), along(v, a[2], a[3], b[2], b[3]))


def nearest_free(build, x, z, margin):
    """The closest point (1 cm steps, 1 m at most) where `build.scatter` keeps a plant."""
    for step in range(1, 101):
        for a in range(72):
            px = x + step / 100 * math.cos(a * math.tau / 72)
            pz = z + step / 100 * math.sin(a * math.tau / 72)
            px, pz = round(px, 3), round(pz, 3)
            if not build.indoors(px, pz, margin) and not build.inside_house(px, pz, 0.04):
                return px, pz, step / 100
    return None


def refreeze(before, after):
    """(new planting, {old item: new item} per model, what cannot follow)."""
    sys.path.insert(0, str(ROOT / "art" / "village"))
    import build
    planting = json.loads(subprocess.run(["git", "show", f"{BASE}:art/village/planting.json"], cwd=ROOT,
                                         check=True, capture_output=True, text=True).stdout)
    grown = [Grown(o, n, before["foot"][o[0]], after["foot"][n[0]]) for o, n in zip(before["places"], after["places"])
             if key(o) != key(n) or before["foot"][o[0]] != after["foot"][n[0]]]
    by_key = {key(g.old): g for g in grown}
    moved, stuck = [], []

    def carry(g, item, owner):
        model, x, y, z, turn, scale = item
        nx, nz = g.follow(x, z)
        # on the ground it stays on the ground, above it keeps its height
        ground = abs(y - float(build.height(x, z))) < 0.01
        ny = float(build.height(nx, nz)) if ground else y
        new = [model, round(nx, 3) + 0.0, round(ny, 3) + 0.0, round(nz, 3) + 0.0, turn, scale]
        why = []
        # build.scatter drops a plant this close inside a house one can enter
        margin = 0.3 * scale + (0.4 if model.startswith("bush") else 0.0)
        plant = model.split("_")[0] in ("tuft", "flowers", "fern", "leaves", "shroom", "bush", "pebbles")
        if plant and build.indoors(new[1], new[3], margin):
            spot = nearest_free(build, new[1], new[3], margin)
            if spot is None:
                why.append("le mur voisin le recouvre : ne serait plus dessiné")
            else:
                px, pz, by = spot
                new[1], new[3] = round(px, 3), round(pz, 3)
                new[2] = round(float(build.height(px, pz)), 3) + 0.0 if ground else new[2]
                nx, nz = new[1], new[3]
                why.append(f"serré entre deux maisons agrandies : écarté de {by:.2f} m de sa place relative")
        if max(h.deepest(nx, nz, 1) for h in grown) > max(h.deepest(x, z, 0) for h in grown) + 0.005 and \
                max(h.deepest(nx, nz, 1) for h in grown) > -0.02:
            why.append("dans un mur agrandi")
        if float(build.stream_distance(nx, nz)) < 0.1 <= float(build.stream_distance(x, z)):
            why.append("dans l'eau")
        if why:
            stuck.append((owner, item, new, why))
        if new != item:
            moved.append((owner, item, new))
        return new

    for h in planting["houses"]:
        g = by_key.get(key(h["house"]))
        if g:
            h["items"] = [carry(g, item, g.old[0]) for item in h["items"]]
            h["house"] = [g.new[0], *(round(float(v), 3) for v in g.new[1:])]
    # frozen ground spots a grown wall would now cover go with that wall
    for model, spots in planting["ground"].items():
        for i, (x, y, z, turn, scale) in enumerate(spots):
            for g in grown:
                # the margin of build.indoors and of the walls themselves
                margin = max(0.04, 0.3 * scale + (0.4 if model.startswith("bush") else 0.0) - 0.2)
                if g.deepest(x, z, 1) > -margin >= g.deepest(x, z, 0):
                    spots[i] = carry(g, [model, x, y, z, turn, scale], "sol près de " + g.old[0])[1:]
                    break
    return planting, grown, moved, stuck


def text(planting):
    """planting.json laid out as it was: one element per line."""
    row = lambda v: json.dumps(v, separators=(",", ":"))
    block = lambda rows: ",\n".join(map(row, rows))
    houses_ = ",\n".join('{"house":%s,"items":[\n%s]}' % (row(h["house"]), block(h["items"])) for h in planting["houses"])
    ground = ",\n".join('%s:[\n%s]' % (json.dumps(k), block(v)) for k, v in planting["ground"].items())
    return '{"houses":[\n%s\n],\n"ground":{\n%s\n}}\n' % (houses_, ground)


def under(grown, tri):
    """Is this ground triangle (9 floats first) under or against a grown wall (40 cm)?"""
    p = array.array("f", tri[:36])
    x, z = sum(p[0::3]) / 3, sum(p[2::3]) / 3
    return any(g.deepest(x, z, 1) > -0.4 for g in grown)


def prove(before, after, planting, grown, moved):
    """Faults: anything that differs from BASE and is not explained by a grown wall."""
    faults = []
    big = {g.old[0] for g in grown}
    for name, sha in before["facades"].items():
        if name not in big and after["facades"][name] != sha:
            faults.append("façade changée : " + name)
    print("façades identiques à la base :", sorted(n for n, s in before["facades"].items() if after["facades"][n] == s))
    for lod in (0, 1):
        a, b = collections.Counter(before["ground"][lod]), collections.Counter(after["ground"][lod])
        gone, come = sum((a - b).values()), sum((b - a).values())
        print(f"sol lod{lod} : {sum(a.values())} triangles, {gone} partis, {come} nouveaux")
        away = [t for t in (a - b) if not under(grown, t)]
        if come or away:
            faults.append(f"sol lod{lod} : {come} nouveaux, {len(away)} partis loin des murs agrandis")
    old_of = {(n[0], *n[1:]): (o[0], *o[1:]) for _, o, n in moved}
    doors = {"door_" + g.old[0] for g in grown} | {"backs_" + g.old[0] for g in grown} | big
    houses_moved = collections.Counter((g.old[0], key(g.old)[1], key(g.old)[3]) for g in grown)
    same = changed = 0
    for model in sorted(set(before["scatter"]) | set(after["scatter"])):
        if model.startswith("tool_"):
            continue
        a = collections.Counter(tuple(r) for r in before["scatter"].get(model, []))
        b = collections.Counter(tuple(old_of.get((model, *r), (model, *r))[1:]) for r in after["scatter"].get(model, []))
        same += sum((a & b).values())
        gone, come = a - b, b - a
        if model in doors:      # the grown houses, their doors and fake rooms: as many, elsewhere
            changed += sum(gone.values())
            if sum(gone.values()) != sum(come.values()):
                faults.append(f"{model} : nombre changé")
        elif gone or come:
            faults.append(f"{model} : partis {list(gone)[:4]} nouveaux {list(come)[:4]}")
    print(f"instances : {same} identiques ou suivant leur mur, {changed} maisons/portes déplacées, "
          f"{sum(houses_moved.values())} maisons agrandies")
    # the whole file: only elements of the grown houses and listed ground spots differ
    base = json.loads(subprocess.run(["git", "show", f"{BASE}:art/village/planting.json"], cwd=ROOT, check=True,
                                     capture_output=True, text=True).stdout)
    for h, n in zip(base["houses"], planting["houses"]):
        if h["house"][0] not in big and h != n:
            faults.append("planting.json : maison changée " + h["house"][0])
        if [(i[0], i[4], i[5]) for i in h["items"]] != [(i[0], i[4], i[5]) for i in n["items"]]:
            faults.append("planting.json : objet, variante ou taille changés " + h["house"][0])
    if {k: len(v) for k, v in base["ground"].items()} != {k: len(v) for k, v in planting["ground"].items()}:
        faults.append("planting.json : nombre d'éléments au sol changé")
    return faults


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        village = base_tree(tmp)
        cache = ROOT / "art" / "village" / ".cache"
        if cache.exists():
            (village / ".cache").symlink_to(cache)
        before = dump(village, tmp / "before.pkl")
        # places and sizes do not depend on planting.json: a first dump gives them
        after = dump(ROOT / "art" / "village", tmp / "after.pkl")
        planting, grown, moved, stuck = refreeze(before, after)
        target = ROOT / "art" / "village" / "planting.json"
        if "--prove" not in sys.argv:
            target.write_text(text(planting))
            print("planting.json écrit :", len(moved), "éléments déplacés,", len(stuck), "à voir ; prouver avec --prove")
            return 0
        if target.read_text() != text(planting):
            print("ÉCHEC planting.json n'est pas celui que la règle donne")
            return 1
        ground = collections.Counter(o for o, _, _ in moved)
        print("éléments qui suivent leur mur :", len(moved), dict(ground))
        print("éléments qui ne peuvent pas suivre (gardés, à voir) :", len(stuck))
        for owner, item, new, why in stuck:
            print("  ", owner, item, "->", new[1:4], ", ".join(why))
        faults = prove(before, after, planting, grown, moved)
        for f in faults:
            print("ÉCHEC", f[:300])
        print("preuve :", "ÉCHEC" if faults else "ok")
        return 1 if faults else 0


if __name__ == "__main__":
    sys.exit(main())
