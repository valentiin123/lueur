"""Run by build.py on what it has written: leaf cards that no twig, leaf or
wall holds (check.py's own test) are taken out of their mesh."""
import json

import numpy as np

import check
import coplanar
from mesh import rot_y, write_glb
from support import pieces

OUT = check.OUT


def main():
    path = OUT / "placement.json"
    place = json.loads(path.read_text())
    seen = dict(place, instances={k: v for k, v in place["instances"].items() if k not in check.AIRBORNE})
    loose = {}
    for f in check.floating(seen)[0]:
        if f["leaf"]:
            loose.setdefault(f["module"], []).append(f)
    gone = 0
    for name, items in loose.items():
        entry = place["kit"].get(name) or place["sectors"].get(name)
        if not entry or "foliage" not in entry["lods"][0]:
            continue
        info = entry["lods"][0]["foliage"]
        baked = coplanar.read(OUT / info["file"])
        p, idx = baked[0], np.asarray(baked[6], np.int64)
        comp = pieces(p[idx])
        lo, hi = np.full((comp.max() + 1, 3), 1e9), np.full((comp.max() + 1, 3), -1e9)
        np.minimum.at(lo, np.repeat(comp, 3), p[idx].reshape(-1, 3))
        np.maximum.at(hi, np.repeat(comp, 3), p[idx].reshape(-1, 3))
        local, drop = (lo + hi) / 2, set()
        for f in items:
            spots = [i for i in place["instances"].get(name, []) if np.abs(np.subtract(i[:3], f["at"])).max() < 0.02]
            x, y, z, yaw, s = spots[0] if spots else (0, 0, 0, 0, 1)
            world = (local * s) @ rot_y(yaw).T + [x, y, z]
            d = np.abs(world - f["centre"]).max(1)
            if d.min() < 0.06:
                drop.add(int(d.argmin()))
        keep = ~np.isin(comp, list(drop))
        used, remap = np.unique(idx[keep], return_inverse=True)
        parts = [a[used] for a in baked[:6]]
        parts[2] = parts[2][:, :3]
        faces = remap.reshape(-1, 3).astype(np.asarray(baked[6]).dtype)
        write_glb(OUT / info["file"], (*parts, faces))
        info["triangles"], info["vertices"] = len(faces), len(used)
        gone += len(drop)
    path.write_text(json.dumps(place, separators=(",", ":")))
    print("unfloat: %d loose leaf pieces removed" % gone)


if __name__ == "__main__":
    main()
