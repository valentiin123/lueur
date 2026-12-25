"""No building surface may look like plain plastic.

A surface is textured when its material layer varies in colour, relief and
roughness, and when its UVs really spread that layer over it.

    python3 art/village/surfaces.py [--list]   # after a build
"""
import json
import pathlib
import sys

import numpy as np
from PIL import Image

from lodcolour import read
from render import read_glb

OUT = pathlib.Path(__file__).resolve().parent / "out"
# standard deviations in 8 bit levels: albedo luminance, normal slope, roughness
MIN_ALBEDO, MIN_NORMAL, MIN_ROUGH = 9.0, 6.0, 6.0
MIN_DENSITY = 0.12  # UV units per metre, below that one texel covers a hand
MAX_SMOOTH = 0.01  # share of a mesh that may stay plain (slivers, bevel tips)


def layers():
    """[(albedo std, normal std, roughness std)] of the 16 layers."""
    sheets = [np.asarray(Image.open(OUT / "textures" / f"{n}.png").convert("RGB"), float)
              for n in ("albedo", "normal", "orm")]
    out = []
    for i in range(16):
        y, x = i // 4 * 512, i % 4 * 512
        a, n, o = (s[y:y + 512, x:x + 512] for s in sheets)
        out.append((float((a @ [0.3, 0.59, 0.11]).std()), float(np.hypot(n[..., 0].std(), n[..., 1].std())),
                    float(o[..., 1].std())))
    return out


def smooth_share(path):
    """{layer: (area without real UVs, total area)} of one opaque mesh."""
    p, uv2, _, idx = read(path)
    uv = read_glb(path)[0]
    uv = uv[:, 10:12]  # position 3, normal 3, tangent 4, then TEXCOORD_0
    v, t = p[idx], uv[idx]
    area = np.linalg.norm(np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]), axis=1) / 2
    e1, e2 = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    density = np.sqrt(np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0]) / 2 / np.maximum(area, 1e-12))
    layer = np.rint(uv2[idx[:, 0], 0]).astype(int)
    return {int(k): (float(area[(layer == k) & (density < MIN_DENSITY)].sum()), float(area[layer == k].sum()))
            for k in np.unique(layer)}


def buildings(place):
    """(name, file) of every opaque mesh that shows a building."""
    for name, item in place["kit"].items():
        if name.startswith(("h_", "door_h_")) or name in ("tower", "mill_wheel"):
            for lod, parts in enumerate(item["lods"]):
                if "opaque" in parts:
                    yield "%s_lod%d" % (name, lod), parts["opaque"]["file"]
    for room in place["interiors"]:
        yield "in_" + room["name"], room["mesh"]["opaque"]["file"]
    for name, item in place["sectors"].items():  # the hamlets
        if item["kind"] == "horizon" and "opaque" in item["lods"][0]:
            yield name, item["lods"][0]["opaque"]["file"]


def check(place, verbose=False):
    """Returns {name: fault} for plain layers and unmapped building surfaces."""
    bad, used, stats = {}, {}, layers()
    for name, file in buildings(place):
        share = smooth_share(OUT / file)
        plain = sum(a for k, (a, _) in share.items() if k < 100)
        total = sum(t for k, (_, t) in share.items() if k < 100)
        for k, (_, t) in share.items():
            used[k] = used.get(k, 0) + t
        if total and plain / total > MAX_SMOOTH:
            worst = max((k for k in share if k < 100), key=lambda k: share[k][0])
            bad[name] = "%.0f %% without UVs, mostly layer %d" % (100 * plain / total, worst)
    for k, area in sorted(used.items()):
        if k >= 100:
            continue
        a, n, r = stats[k]
        if verbose:
            print("layer %2d  %8.0f m2  albedo %5.1f  normal %5.1f  rough %5.1f" % (k, area, a, n, r))
        if a < MIN_ALBEDO or n < MIN_NORMAL or r < MIN_ROUGH:
            bad["layer %d" % k] = "albedo %.1f normal %.1f rough %.1f" % (a, n, r)
    if verbose:
        print("self lit, glass, rooms (m2):", {k: round(a) for k, a in used.items() if k >= 100})
    return bad


def main():
    bad = check(json.loads((OUT / "placement.json").read_text()), "--list" in sys.argv)
    print("surfaces: %d faults" % len(bad))
    for name, why in sorted(bad.items()):
        print("  %-22s %s" % (name, why))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
