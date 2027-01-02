"""Checks of the furnished rooms, without building the village.

    python3 art/village/test_interiors.py [house ...]

Each room takes the first stair that fits (build.py walks them all and keeps the
best): what is checked here holds for any stair, what finds no place may differ."""
import contextlib
import io
import pickle
import sys

import numpy as np

import build
import homes
import houses
import interiors
import upstairs

RADIUS, CELL = 0.23, 0.05      # the hero's collision indoors, grid step
HERO_W = 0.82


def furnish(name, k):
    spec = build.SPECS[name]
    x, z, w, d, _ = houses.footprints(spec)[0]
    hx, hz = w / 2 - interiors.WALL, d / 2 - interiors.WALL
    spec.pop("flight", None), spec.pop("stair", None)
    door = houses.build(spec, 0).door
    if name in upstairs.PLANS:
        top = spec["volumes"][0].get("ground", houses.GROUND) + 0.03
        for wide in upstairs.WIDTHS[-1:] if name in upstairs.NARROW else upstairs.WIDTHS:
            upstairs.widen(wide)
            got = next(iter(upstairs.candidates(name, door, hx, hz, top)), None)
            if got:
                break
        spec["flight"], spec["stair"] = got, got["taken"]
    with contextlib.redirect_stdout(io.StringIO()) as said:
        room = interiors.build(name, spec, houses.build(spec, 0), k)
    room.flight = spec.get("flight")
    pickle.dumps(room)      # build.py furnishes in worker processes
    return room, [line for line in said.getvalue().splitlines() if "no room" in line]


def reachable(room, points):
    """Which of `points` (x, z) the hero's disc reaches from the door."""
    xs = np.arange(-room.hx + RADIUS, room.hx - RADIUS + 1e-6, CELL)
    zs = np.arange(-room.hz + RADIUS, room.hz - RADIUS + 1e-6, CELL)
    free = np.ones((len(xs), len(zs)), bool)
    for bx, bz, ex, ez in room.blocks:
        dx = np.maximum(np.abs(xs - bx) - ex, 0)[:, None]
        dz = np.maximum(np.abs(zs - bz) - ez, 0)[None, :]
        free &= dx * dx + dz * dz >= RADIUS * RADIUS - 1e-9
    def cell(x, z):
        gx, gz = np.meshgrid(xs, zs, indexing="ij")
        far = np.where(free, np.hypot(gx - x, gz - z), np.inf)
        i = np.unravel_index(far.argmin(), far.shape)
        return i, far[i]
    start, _ = cell(room.door[0], room.door[1])
    seen, todo = np.zeros_like(free), [start]
    seen[start] = True
    while todo:
        i, j = todo.pop()
        for a, b in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
            if 0 <= a < len(xs) and 0 <= b < len(zs) and free[a, b] and not seen[a, b]:
                seen[a, b] = True
                todo.append((a, b))
    out = []
    for x, z in points:
        gx, gz = np.meshgrid(xs, zs, indexing="ij")
        out.append(bool(seen.any()) and float(np.hypot(gx - x, gz - z)[seen].min()) < 0.25)
    return out


def headroom(room, got):
    """Vertices standing in the hero's way above the flights, clear of the wall
    finish (3 cm) and of the steps and rails (the middle of the width)."""
    count = 0
    for a, b in got["flights"]:
        a, b = np.array(a, float), np.array(b, float)
        d = b - a
        run = float(np.hypot(d[0], d[2]))
        along = np.array([d[0], d[2]]) / run
        for part in room.p.o.parts + room.p.f.parts:
            rel = part[0][:, [0, 2]] - a[[0, 2]]
            u, s = rel @ along, rel @ np.array([-along[1], along[0]])
            y = part[0][:, 1] - (a[1] + d[1] * np.clip(u / run, 0, 1))
            count += int(((u > 0.15) & (u < run - 0.15) & (np.abs(s) < got["width"] / 2 - 0.08) & (y > 0.25)
                          & (y < 0.8) & (part[0][:, 1] < room.height - 0.2)).sum())
    return count


def overlap(a, b):
    return a[0] < b[1] - 0.01 and a[1] > b[0] + 0.01 and a[2] < b[3] - 0.01 and a[3] > b[2] + 0.01


def check(name, k):
    room, said = furnish(name, k)
    faults, flight = [], room.flight
    ground = [a for a in room.anchors if not a.get("level")]
    for a in room.anchors:
        x0, x1, z0, z1 = a["footprint"]
        if a["kind"] == "bed" and min(x1 - x0, z1 - z0) <= HERO_W:
            faults.append("bed narrower than the hero")
        if a["kind"] == "table" and max(x1 - x0, z1 - z0) < 0.85:
            faults.append("table edge under 0.85 m")
        level = a.get("level", 0)
        for b in room.anchors:
            if b.get("level", 0) == level and overlap(a["way"], b["footprint"]):
                faults.append("furniture on the way to a " + a["kind"])
    for a, ok in zip(ground, reachable(room, [(a["approach"][0], a["approach"][2]) for a in ground])):
        if not ok:
            faults.append("%s not reached from the door" % a["kind"])
    listed = [q[0] for q in homes.HOMES.get(name, [([], [], [])] * 2)[k][2]] if name not in interiors.BUILDERS else []
    if name in upstairs.PLANS and name != "h_barn":
        listed += [q[0] for q in upstairs.upstairs_list(name, k)[2]]
    want = sum(f.__qualname__.split(".")[0] == "bed" for f in listed)
    got = sum(a["kind"] == "bed" for a in room.anchors)
    if got < want:
        faults.append("%d of %d beds placed" % (got, want))
    for gone in room.missed + ((room.upper or {}).get("missed") or []):
        faults.append("no room for " + gone)
    tris = sum(len(p[-1].reshape(-1, 3)) for m in (room.p.o, room.p.f) for p in m.parts)
    if name == "h_inn":   # behind the bar: between the counter and the casks
        off = room.off
        if not reachable(room, [(room.hx - 0.88 + off[0], -0.3 + off[2])])[0]:
            faults.append("no way behind the bar")
    if flight:
        over = headroom(room, flight)
        if over:
            faults.append("%d vertices of decor over a flight" % over)
    print(name, k, "beds", sum(a["kind"] == "bed" for a in room.anchors), "tables",
          sum(a["kind"] == "table" for a in room.anchors), "tools", len(room.tools), "tris", tris,
          "missed", room.missed, "up", (room.upper or {}).get("missed"), "FAULTS" if faults else "ok", faults, flush=True)
    return faults, tris


def main(only):
    seen, bad, total = {}, 0, 0
    for name, *_ in build.PLACES:
        if name not in interiors.NAMES:
            continue
        k = seen[name] = seen.get(name, -1) + 1
        if not only or name in only:
            faults, tris = check(name, k)
            bad, total = bad + len(faults), total + tris
    print("triangles", total, "faults", bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
