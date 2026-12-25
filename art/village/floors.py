"""Levels, stairs and camera volumes of the buildings one can enter
(docs/design/civilisation.md, 3.7), and the walk that proves them.

    python3 art/village/floors.py            # self test, then out/placement.json

Every rectangle is [cx, cz, hx, hz, yaw] in world metres, as in `collision`."""
import json
import math
import pathlib
import sys

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

RULES = {"version": 1, "hero_radius": 0.2, "hero_height": 0.9, "step_max": 0.08,
         "stair_min_width": 0.6, "stair_max_slope_deg": 40.0, "rail_height": 0.55}
CELL = 0.05
SILL = 0.3  # half depth of the floor that carries the hero through the doorway


def ground_level(entry):
    """Level 0 of an `interiors` entry, from its room, door and collision."""
    cx, _, cz = entry["room"]["center"]
    w, h, d = entry["room"]["size"]
    yaw, y, door = entry["room"]["yaw"], entry["floor_height"], entry["portals"][0]
    sill = [door["center"][0], door["center"][2], round(door["width"] / 2, 3), SILL, door["yaw"]]
    return {"index": 0, "floor_height": y, "ceiling_height": round(y + h, 3),
            "floors": [[cx, cz, round(w / 2, 3), round(d / 2, 3), yaw], sill], "holes": [],
            "walls": entry["collision"]["boxes_x_z_hx_hz_yaw"], "rails": [],
            "rooms": [{"name": "main", "volume": [cx, round(y + h / 2, 3), cz, round(w / 2, 3), round(h / 2, 3),
                                                  round(d / 2, 3), yaw]}]}


def _local(gx, gz, rect):
    c, s = math.cos(rect[4]), math.sin(rect[4])
    dx, dz = gx - rect[0], gz - rect[1]
    return c * dx - s * dz, s * dx + c * dz


def _inside(gx, gz, rect, grow=0.0):
    lx, lz = _local(gx, gz, rect)
    return (np.abs(lx) <= rect[2] + grow) & (np.abs(lz) <= rect[3] + grow)


def _near(gx, gz, rect, radius):
    lx, lz = _local(gx, gz, rect)
    return np.hypot(np.maximum(np.abs(lx) - rect[2], 0), np.maximum(np.abs(lz) - rect[3], 0)) < radius


def walk(entry, outside_boxes=(), circles=()):
    """Faults of one building: rooms of any level one cannot walk to from the
    street (the walk has no one way step, so what is reached can be left), and
    stairs that are too steep or too narrow."""
    levels, stairs = entry["levels"], entry.get("stairs", [])
    radius, faults = RULES["hero_radius"], []
    base = levels[0]["floor_height"]
    door = entry["portals"][0]
    nx, nz = math.sin(door["yaw"]), math.cos(door["yaw"])
    start = (door["center"][0] + nx * 0.75, door["center"][2] + nz * 0.75)
    every = [r for level in levels for r in level["floors"]]
    reach = max(math.hypot(r[0] - start[0], r[1] - start[1]) + math.hypot(r[2], r[3]) for r in every) + 1.0
    axis = np.arange(-reach, reach, CELL)
    gx, gz = np.meshgrid(start[0] + axis, start[1] + axis)

    # One height sheet per surface: the street, each level, each flight, each landing.
    sheets = []
    room_rect = levels[0]["floors"][0]
    sheets.append(np.where(_inside(gx, gz, room_rect), np.nan, door["center"][1] - door["height"] / 2))
    for level in levels:
        on = np.zeros(gx.shape, bool)
        for r in level["floors"]:
            on |= _inside(gx, gz, r)
        for r in level["holes"]:
            on &= ~_inside(gx, gz, r)
        sheets.append(np.where(on, level["floor_height"], np.nan))
    for k, stair in enumerate(stairs):
        for flight in stair["flights"]:
            (ax, ay, az), (bx, by, bz), width = flight["a"], flight["b"], flight["width"]
            run = math.hypot(bx - ax, bz - az)
            if width < RULES["stair_min_width"] - 1e-6:
                faults.append("stair %d: width %.2f m" % (k, width))
            slope = math.degrees(math.atan2(abs(by - ay), run))
            if slope > RULES["stair_max_slope_deg"]:
                faults.append("stair %d: slope %.0f deg" % (k, slope))
            ux, uz = (bx - ax) / run, (bz - az) / run
            along = (gx - ax) * ux + (gz - az) * uz
            across = np.abs((gx - ax) * -uz + (gz - az) * ux)
            on = (along >= 0) & (along <= run) & (across <= width / 2 - radius + CELL)
            sheets.append(np.where(on, ay + (by - ay) * along / run, np.nan))
        for landing in stair.get("landings", []):
            sheets.append(np.where(_inside(gx, gz, landing["rect"]), landing["height"], np.nan))

    free = []
    for i, h in enumerate(sheets):
        ok = ~np.isnan(h)
        for level in levels:  # walls and rails stop whoever stands within their storey
            band = (h >= level["floor_height"] - 0.06) & (h < level["ceiling_height"] - 0.06)
            for r in level["walls"] + level["rails"]:
                ok &= ~(band & _near(gx, gz, r, radius))
        if h.shape and np.nanmin(np.where(np.isnan(h), np.inf, h)) < base + 0.3:
            low = h < base + 0.3
            for r in outside_boxes:
                ok &= ~(low & _near(gx, gz, r, radius))
            for cx, cz, cr in circles:
                ok &= ~(low & (np.hypot(gx - cx, gz - cz) < cr + radius))
        for j, other in enumerate(sheets):  # headroom: nothing walkable just above the head
            if j != i:
                gap = other - h
                ok &= ~((gap > RULES["step_max"]) & (gap < RULES["hero_height"]))
        free.append(ok)

    n = gx.size
    ids = np.arange(n).reshape(gx.shape)
    rows, cols = [], []
    for i in range(len(sheets)):
        for j in range(len(sheets)):
            for di, dj in ((0, 1), (1, 0), (0, 0)):
                if (di, dj) == (0, 0) and j <= i:
                    continue
                cut = (slice(0, gx.shape[0] - di), slice(0, gx.shape[1] - dj))
                moved = (slice(di, None), slice(dj, None))
                pairs = [(cut, moved)] + ([(moved, cut)] if i != j and (di, dj) != (0, 0) else [])
                for a, b in pairs:
                    join = free[i][a] & free[j][b] & (np.abs(sheets[i][a] - sheets[j][b]) <= RULES["step_max"])
                    rows.append(ids[a][join] + i * n)
                    cols.append(ids[b][join] + j * n)
    rows, cols = np.concatenate(rows), np.concatenate(cols)
    graph = coo_matrix((np.ones(len(rows), np.int8), (rows, cols)), shape=(n * len(sheets),) * 2)
    _, label = connected_components(graph, directed=False)
    label = label.reshape(len(sheets), *gx.shape)
    first = int(np.argmin((gx - start[0]) ** 2 + (gz - start[1]) ** 2))
    if not free[0].flat[first]:
        return faults + ["street in front of the door is blocked"]
    home = label[0].flat[first]
    for k, level in enumerate(levels):
        sheet = k + 1
        for room in level["rooms"]:
            v = room["volume"]
            got = free[sheet] & (label[sheet] == home) & _inside(gx, gz, [v[0], v[2], v[3], v[5], v[6]])
            if got.sum() * CELL * CELL < 0.25:
                faults.append("level %d, room %s: not reached" % (level["index"], room["name"]))
    return faults


def check(place):
    """Returns {building: faults} for every entry that has levels."""
    col, bad = place["collision"], {}
    for entry in place.get("interiors", []):
        if "levels" not in entry:
            bad[entry["name"]] = ["no levels"]
            continue
        swapped = set(entry["collision"]["replaces_boxes"])
        outside = [b for i, b in enumerate(col["boxes_x_z_hx_hz_yaw"]) if i not in swapped]
        faults = walk(entry, outside, col["circles_xz_r"])
        if faults:
            bad[entry["name"]] = faults
    return bad


def sample():
    """A two storey house 4 x 4 m with one straight flight: the reference example."""
    full = [0.0, 0.0, 2.0, 2.0, 0.0]
    walls = [[0, -2.1, 2.2, 0.1, 0], [-2.1, 0, 0.1, 2.0, 0], [2.1, 0, 0.1, 2.0, 0],
             [-1.3, 2.1, 0.9, 0.1, 0], [1.3, 2.1, 0.9, 0.1, 0]]
    well = [-1.55, -0.15, 0.45, 1.05, 0.0]  # the opening above the flight
    levels = [
        {"index": 0, "floor_height": 0.045, "ceiling_height": 1.8, "floors": [full, [0, 2.0, 0.4, SILL, 0]],
         "holes": [], "walls": walls, "rails": [], "rooms": [{"name": "main", "volume": [0, 0.92, 0, 2, 0.88, 2, 0]}]},
        {"index": 1, "floor_height": 1.8, "ceiling_height": 3.4, "floors": [full], "holes": [well], "walls": walls[:3],
         "rails": [[-1.07, -0.15, 0.03, 1.05, 0], [-1.55, 0.93, 0.45, 0.03, 0]],
         "rooms": [{"name": "loft", "volume": [0, 2.6, 0, 2, 0.8, 2, 0]}]}]
    stairs = [{"from": 0, "to": 1, "flights": [{"a": [-1.55, 0.045, 1.3], "b": [-1.55, 1.8, -1.2], "width": 0.8}]}]
    return {"name": "sample", "levels": levels, "stairs": stairs,
            "portals": [{"center": [0, 0.59, 2.0], "yaw": 0.0, "width": 0.8, "height": 1.18}]}


def self_test():
    good = sample()
    assert walk(good) == [], walk(good)
    shut = sample()
    shut["levels"][1]["holes"] = []  # no opening: the slab blocks the flight
    assert any("loft" in f for f in walk(shut)), walk(shut)
    none = sample()
    none["stairs"] = []
    assert any("loft" in f for f in walk(none))
    steep = sample()
    steep["stairs"][0]["flights"][0]["a"][2] = -0.2
    assert any("slope" in f for f in walk(steep))


def main():
    self_test()
    print("floors: self test ok")
    path = pathlib.Path(__file__).resolve().parent / "out" / "placement.json"
    place = json.loads(path.read_text())
    for entry in place["interiors"]:
        entry.setdefault("levels", [ground_level(entry)])
    bad = check(place)
    print("floors: %d buildings, %s" % (len(place["interiors"]), bad or "all levels reached"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
