#!/usr/bin/env python3
"""Compares the game's skinning of the cooked characters with the glTF's own.

    python3 scripts/check_characters.py [glb folder] [characters.nchr]

Positions are read back from the cooked vertices, posed by core (example
`pose`) and compared with a reference computed here from the glTF alone.
"""
import struct
import subprocess
import sys
from pathlib import Path

import numpy as np

from cook_characters import MODELS, ROOT, primitives, read, skeleton, vertices


def matrix(q):
    x, y, z, w = q / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def reference(doc, accessor, clip, time):
    """Skin matrices from the node tree, the way any glTF viewer does."""
    nodes = [dict(n) for n in doc["nodes"]]
    animation = next(a for a in doc["animations"] if a["name"] == clip)
    for channel in animation["channels"]:
        s = animation["samplers"][channel["sampler"]]
        t, v = accessor(s["input"])[:, 0], np.array(accessor(s["output"]), float)
        if clip not in ("jump", "sit"):  # looped by the engine (`ONCE` in character.rs)
            time %= t[-1]
        k = min(max(np.searchsorted(t, time, "right") - 1, 0), len(t) - 2)
        f = np.clip((time - t[k]) / (t[k + 1] - t[k]), 0, 1)
        b = v[k + 1] if v.shape[1] != 4 or np.dot(v[k], v[k + 1]) >= 0 else -v[k + 1]
        nodes[channel["target"]["node"]][channel["target"]["path"]] = v[k] + (b - v[k]) * f
    above = {c: i for i, n in enumerate(nodes) for c in n.get("children", [])}

    def world(i):
        m = np.eye(4)
        m[:3, :3] = matrix(np.array(nodes[i].get("rotation", [0, 0, 0, 1]), float))
        m[:3, 3] = nodes[i].get("translation", [0, 0, 0])
        return world(above[i]) @ m if i in above else m

    skin = doc["skins"][0]
    inverse = accessor(skin["inverseBindMatrices"])
    return np.array([world(j) @ inverse[i].reshape(4, 4).T for i, j in enumerate(skin["joints"])])


def main():
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "art/characters/build"
    cooked = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "app/Generated/characters.nchr"
    worst_all = 0.0
    for name, files, _ in MODELS:
        doc, _, accessor = read(source / f"{files[0]}.glb")
        bones, _ = skeleton(doc, accessor)
        parts = [p for _, p in primitives(doc, accessor, 0)]
        low_high = []
        for f in files:
            d, _, acc = read(source / f"{f}.glb")
            low_high += [p["position"] for _, p in primitives(d, acc, 0)]
        points = np.concatenate(low_high)
        low, size = points.min(0), np.ptp(points, axis=0)
        v = np.frombuffer(b"".join(vertices(p, low, size) for p in parts),
                          [("p", "<u2", 3), ("n", "i1", 2), ("j", "u1", 4), ("w", "u1", 4), ("c", "u1", 4), ("uv", "<u2", 2)])
        cooked_p = low + v["p"] / 65535 * size
        source_p = np.concatenate([p["position"] for p in parts])
        joints = np.concatenate([p["joints"] for p in parts])
        weights = np.concatenate([p["weights"] for p in parts])
        worst = 0.0
        for animation in doc["animations"]:
            clip = animation["name"]
            for time in (0.0, 0.21, 0.4):
                out = subprocess.run(["cargo", "run", "-q", "--release", "--example", "pose", "--", str(cooked), name, clip,
                                      str(time)], cwd=ROOT / "core", check=True, capture_output=True, text=True).stdout
                ours = np.array(out.split(), float).reshape(len(bones), 3, 4)
                theirs = reference(doc, accessor, clip, time)
                if clip == "jump":  # the game drives the height of the root
                    theirs[:, 1, 3] -= theirs[0, 1, 3]
                    theirs[:, 0, 3] -= theirs[0, 0, 3]
                    theirs[:, 2, 3] -= theirs[0, 2, 3]
                a = np.einsum("nk,nkij,nj->ni", v["w"] / 255, ours[v["j"]], np.c_[cooked_p, np.ones(len(v))])
                b = np.einsum("nk,nkij,nj->ni", weights, theirs[joints][:, :, :3], np.c_[source_p, np.ones(len(v))])
                error = np.linalg.norm(a - b, axis=1).max()
                if error > 0.002:
                    print(f"  {name} {clip} t={time}: {error * 1000:.2f} mm")
                worst = max(worst, error)
        print(f"{name}: {len(v)} vertices, worst {worst * 1000:.2f} mm")
        worst_all = max(worst_all, worst)
    assert worst_all < 0.02, "skinning differs from the glTF"


if __name__ == "__main__":
    main()
