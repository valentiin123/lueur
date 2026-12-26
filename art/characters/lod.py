"""Levels of detail derived from the near mesh: every level keeps a subset of its vertices, so colours,
normals and bone weights are the very same, only fewer points are computed.

Error budget: half a pixel of the game's picture (1170 lines, 52 degree vertical field) at the distance
where the level comes in. Fur is left alone: the engine thins the near coat by itself.
"""
import ctypes
import os
import sys

import meshoptimizer
import numpy as np
from scipy.spatial import ConvexHull

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "village"))
import hidden                                                  # noqa: E402  (art/village)

# 2 mm a pixel on a creature of 1 m, under the half pixel of the nearest level culled (2.2 m).
hidden.SIZE = 512

HALF_PIXEL_AT_1M = np.tan(np.radians(26.0)) / 1170          # metres
# Where each level comes in, metres (the others: `RESIDENT_LEVELS` in core/src/character.rs). The first is the
# near mesh, made for 1 m: the closest one looks at an inhabitant.
DISTANCES = (1.0, 2.2, 3.5, 6.0, 10.0, 18.0)
# What `seen_levels` looks from: poses per clip, views (from -55 degrees up to the sky) per pose.
POSES, VIEWS = 4, 64


def bone_of(w):
    """The single bone of a rigid solid, or None."""
    bone = int(w[0].argmax())
    return bone if (w[:, bone] > 0.999).all() else None


def solid(v, f):
    """Half-spaces of a closed convex piece, or None."""
    _, back = np.unique(np.round(v, 5), axis=0, return_inverse=True)
    w = back.ravel()[f]
    w = w[(w[:, 0] != w[:, 1]) & (w[:, 1] != w[:, 2]) & (w[:, 2] != w[:, 0])]
    edges = np.sort(np.concatenate((w[:, [0, 1]], w[:, [1, 2]], w[:, [2, 0]])), axis=1)
    if len(w) < 4 or (np.unique(edges, axis=0, return_counts=True)[1] != 2).any():
        return None
    try:
        planes = ConvexHull(v).equations
    except Exception:           # flat
        return None
    on_hull = (v @ planes[:, :3].T + planes[:, 3]).max(1) > -2e-4
    return planes if on_hull.all() else None


def drop_enclosed(parts):
    """Removes the triangles that lie wholly inside a convex solid of the same bone: whatever the pose
    and the view, the solid is in front of them. `parts`: (v, f, w, ...) tuples; returns the same."""
    solids = [(i, bone_of(p[2]), solid(np.asarray(p[0], float), np.asarray(p[1]))) for i, p in enumerate(parts)]
    out = []
    for i, p in enumerate(parts):
        v, f, w = np.asarray(p[0], float), np.asarray(p[1]), p[2]
        hidden = np.zeros(len(f), bool)
        for j, bone, planes in solids:
            if j == i or bone is None or planes is None:
                continue
            inside = ((v @ planes[:, :3].T + planes[:, 3]).max(1) < -5e-4) & (w[:, bone] > 0.999)
            hidden |= inside[f].all(1)
        out.append((p[0], f[~hidden], *p[2:]))
    return out


def seen_levels(levels, models):
    """The levels (1..) without the triangles no view ever shows, in any pose of any clip. Fur does not hide
    (it thins with distance), so the body stays whole under it. `models`: `preview.Model` of each level."""
    hidden.required = True
    keys = []                                                   # one set of shown triangles for all levels
    shown = set()
    for k, (parts, model) in enumerate(zip(levels, models)):
        if k == 0:
            keys.append(None)
            continue
        body = [p for p in parts if p["name"] != "fur"]
        base = np.cumsum([0] + [len(p["v"]) for p in body])
        f = np.concatenate([p["f"] + o for p, o in zip(body, base)])
        hit = np.zeros(len(f), bool)
        for clip in model.clips:
            for time in np.arange(POSES) / POSES * model.duration(clip):
                v = np.concatenate([v for p, v, _ in model.skinned(clip, time) if p["name"] != "fur"])
                hit |= hidden.seen(v, f, hidden.outside(v, VIEWS))
        # a sliver can fall between pixels: keep the thin ones that touch a shown triangle
        v = np.concatenate([p["v"] for p in body])
        a, b, c = (v[f[:, i]] for i in range(3))
        longest = np.max([np.linalg.norm(x, axis=1) for x in (b - a, c - b, a - c)], axis=0)
        height = np.linalg.norm(np.cross(b - a, c - a), axis=1) / np.maximum(longest, 1e-9)
        _, corner = np.unique(np.round(v, 4), axis=0, return_inverse=True)
        corner = corner.ravel()[f]
        touched = np.zeros(corner.max() + 1, bool)
        touched[corner[hit]] = True
        hit |= (height < HALF_PIXEL_AT_1M * DISTANCES[k]) & touched[corner].any(1)
        ids = [(p["name"], tuple(sorted(t))) for p in body for t in p["f"].tolist()]
        keys.append(ids)
        shown.update(i for i, h in zip(ids, hit) if h)
    out = [levels[0]]
    for parts, ids in zip(levels[1:], keys[1:]):
        keep = iter([i in shown for i in ids])
        culled = [p if p["name"] == "fur" else dict(p, f=p["f"][[next(keep) for _ in p["f"]]]) for p in parts]
        out.append([p for p in culled if len(p["f"])])
    return out


def simplify(p, f, error):
    """Faces of prim `p` within `error` metres, colours, normals and weights counted in the error."""
    # A difference of 1 costs this many metres: colour (as displayed), normal, bone weight.
    attributes = np.hstack((np.sqrt(p["color"]) * 1.5, p["normal"] * 0.03, p["w"] * 0.02)).astype(np.float32)
    out = np.empty(f.size, np.uint32)
    n = meshoptimizer.simplify_with_attributes(
        out, f.astype(np.uint32).ravel(), np.ascontiguousarray(p["v"], np.float32), np.ascontiguousarray(attributes),
        np.ones(attributes.shape[1], np.float32), target_index_count=0, target_error=ctypes.c_float(error),
        options=meshoptimizer.SIMPLIFY_ERROR_ABSOLUTE)
    return out[:n].reshape(-1, 3).astype(np.int64)


def levels(prims):
    """One list of prims per distance of `DISTANCES`. The vertices of each level are the first ones of
    the level before (the cooker then stores them once)."""
    out = [[] for _ in DISTANCES]
    for p in prims:
        if p["name"] == "fur":
            out[0].append(p)
            continue
        # exact copies (poles of the ellipsoids) become one vertex, or nothing could collapse there
        data = np.hstack((p["v"], p["color"], p["normal"], p["w"], p["uv"])).astype(np.float32)
        _, first, back = np.unique(data, axis=0, return_index=True, return_inverse=True)
        faces = [first[back.ravel()][p["f"]]]
        for distance in DISTANCES:
            faces.append(simplify(p, faces[-1], HALF_PIXEL_AT_1M * distance))
        faces = faces[1:]
        coarsest = np.full(len(p["v"]), -1)
        for k, f in enumerate(faces):
            coarsest[f] = k
        order = np.argsort(-coarsest, kind="stable")
        order = order[coarsest[order] >= 0]
        new = np.zeros(len(p["v"]), np.int64)
        new[order] = np.arange(len(order))
        for k, f in enumerate(faces):
            if not len(f):
                continue
            used = order[: int((coarsest >= k).sum())]
            g = new[f]
            cache = np.empty(g.size, np.uint32)         # same triangles, fewer vertices shaded twice
            meshoptimizer.optimize_vertex_cache(cache, g.astype(np.uint32).ravel(), g.size, len(used))
            out[k].append(dict(p, f=cache.reshape(-1, 3).astype(np.int64),
                               **{key: p[key][used] for key in ("v", "w", "color", "uv", "normal")}))
    return out
