"""Every brick shown in relief lies on a wall: none hangs across a window, a door
or past the end of its face. No garland pole runs through a building.
 The support check cannot see this, since a brick
over an opening still touches its neighbours and they touch the frame.

    python3 art/village/flush.py       (needs numpy; no build needed)
"""
import sys

import numpy as np

import build
import houses
from mesh import BRICK, rot_y
from support import samples

DEPTH = 0.03    # a relief brick is at most this far from the wall face
INSET = 0.9     # probes: the centre and the four corners, a little inside


def relief(part):
    """(normal, centre, two half edges) of a thin brick, else None."""
    p, layer = part[0], part[5][0, 0]
    if layer != BRICK or len(p) <= 4:
        return None
    tri = p[part[6].reshape(-1, 3)]
    cross = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    area = np.linalg.norm(cross, axis=1)
    n = cross[area.argmax()] / area.max()
    u = np.array([n[2], 0.0, -n[0]]) / np.hypot(n[0], n[2])
    v = np.cross(n, u)
    axes = np.stack([u, v, n])
    q = p @ axes.T
    lo, hi = q.min(0), q.max(0)
    size = hi - lo
    if size[2] > DEPTH or size[:2].max() > 0.2:
        return None
    half = size / 2
    return n, ((lo + hi) / 2) @ axes, u * half[0], v * half[1]


def hits(points, n, tri):
    """Which points meet a triangle within DEPTH along n, either way."""
    a, e1, e2 = tri[:, 0], tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]
    h = np.cross(n, e2)
    det = (e1 * h).sum(1)
    ok = np.abs(det) > 1e-12
    a, e1, e2, h, det = a[ok], e1[ok], e2[ok], h[ok], det[ok]
    s = points[:, None] - a
    u = (s * h).sum(2) / det
    k = np.cross(s, e1)
    w = k @ n / det
    t = (k * e2).sum(2) / det
    return ((u >= -1e-6) & (w >= -1e-6) & (u + w <= 1 + 1e-6) & (np.abs(t) <= DEPTH)).any(1)


def hanging(piece):
    """Centres of the relief bricks of `piece` with no wall behind some corner."""
    walls = [p[0][p[6].reshape(-1, 3)] for p in piece.o.parts if len(p[0]) == 4 and len(p[6].reshape(-1, 3)) == 2]
    walls = np.concatenate(walls)
    out = []
    for part in piece.o.parts:
        found = relief(part)
        if not found:
            continue
        n, c, u, v = found
        points = np.array([c] + [c + INSET * (i * u + j * v) for i in (-1, 1) for j in (-1, 1)])
        near = walls[(np.abs(walls.mean(1) - c).max(1) < 2.0)]
        if not len(near) or not hits(points, n, near).all():
            out.append([round(float(a), 2) for a in c])
    return out


CLEAR = 0.08    # between the axis of a pole and a building


def crossing(poles):
    """[(building, pole)] where a pole runs into a building below its top."""
    out = []
    for name, x, y, z, yaw in build.PLACES:
        near = [p for p in poles if np.hypot(p[0] - x, p[2] - z) < 6.0]
        if not near:
            continue
        piece = houses.build(build.SPECS[name], 0)
        tris = np.concatenate([a[0][a[6].reshape(-1, 3)] for a in piece.o.parts])
        q = samples(tris, 0.04)[0] @ rot_y(yaw).T + [x, y, z]
        for p in near:
            m = (q[:, 1] > 0.15) & (q[:, 1] < p[1] + 0.2)
            if (np.hypot(q[m, 0] - p[0], q[m, 2] - p[2]) < CLEAR).any():
                out.append((name, p))
    return out


def main():
    bad = 0
    for name, spec in houses.specs().items():
        found = hanging(houses.build(spec, 0))
        bad += len(found)
        if found:
            print("%-12s %3d bricks in the air, e.g. %s" % (name, len(found), found[0]))
    poles = build.POLES + [end for line in build.LAUNDRY for end in line]
    through = crossing(poles)
    for name, pole in through:
        print("%-12s crossed by the pole at %s" % (name, pole))
    print("flush: %d bricks in the air, %d poles through a building" % (bad, len(through)))
    return 1 if bad or through else 0


if __name__ == "__main__":
    sys.exit(main())
