"""Run by build.py on what it has written: leaf cards and room crumbs that no twig,
leaf or wall holds (check.py's own test) are taken out of their mesh."""
import json

import numpy as np

import check
import coplanar
from mesh import rot_y, write_glb
from support import pieces

OUT = check.OUT


def sweep(place):
    """One pass: leaf cards anywhere, and crumbs (under 20 cm) in a room, that
    nothing holds. Returns how many pieces went."""
    seen = dict(place, instances={k: v for k, v in place["instances"].items() if k not in check.AIRBORNE})
    loose = {}
    for f in check.floating(seen)[0]:
        kind = "foliage" if f["leaf"] else "opaque"
        if f["leaf"] or (f["module"].startswith("in_") and max(f["size"]) < 0.2):
            loose.setdefault((f["module"], kind), []).append(f)
    rooms = {"in_" + r["name"]: r for r in place.get("interiors", [])}
    gone = 0
    for (name, kind), items in loose.items():
        room = rooms.get(name)
        if room:
            info = room["mesh"].get(kind)
            spots = [room["transform"] + [1.0]]
        else:
            entry = place["kit"].get(name) or place["sectors"].get(name)
            info = entry and entry["lods"][0].get(kind)
            spots = place["instances"].get(name) or [(0, 0, 0, 0, 1)]
        if not info:
            continue
        baked = coplanar.read(OUT / info["file"])
        p, idx = baked[0], np.asarray(baked[6], np.int64)
        comp = pieces(p[idx])
        lo, hi = np.full((comp.max() + 1, 3), 1e9), np.full((comp.max() + 1, 3), -1e9)
        np.minimum.at(lo, np.repeat(comp, 3), p[idx].reshape(-1, 3))
        np.maximum.at(hi, np.repeat(comp, 3), p[idx].reshape(-1, 3))
        local, drop = (lo + hi) / 2, set()
        for f in items:
            x, y, z, yaw, s = min(spots, key=lambda i: np.abs(np.subtract(i[:3], f["at"])).max())
            d = np.abs((local * s) @ rot_y(yaw).T + [x, y, z] - f["centre"]).max(1)
            if d.min() < 0.06:
                drop.add(int(d.argmin()))
        if not drop:
            continue
        keep = ~np.isin(comp, list(drop))
        used, remap = np.unique(idx[keep], return_inverse=True)
        parts = [a[used] for a in baked[:6]]
        parts[2] = parts[2][:, :3]
        faces = remap.reshape(-1, 3).astype(np.asarray(baked[6]).dtype)
        write_glb(OUT / info["file"], (*parts, faces))
        info["triangles"], info["vertices"] = len(faces), len(used)
        gone += len(drop)
    return gone


def main():
    path = OUT / "placement.json"
    place = json.loads(path.read_text())
    total = 0
    for _ in range(3):  # what hung from a removed piece is loose in turn
        gone = sweep(place)
        total += gone
        if not gone:
            break
    path.write_text(json.dumps(place, separators=(",", ":")))
    print("unfloat: %d loose pieces removed" % total)


if __name__ == "__main__":
    main()
