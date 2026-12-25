"""Surfaces lying in the same plane, facing the same way and looking different:
at equal depth the draw order decides what shows. `clip` cuts away, from the
larger triangle, what a smaller one covers; `pairs` is what check.py counts.
Nothing moves: the pieces left keep the plane and the attributes they had."""
import json
import struct

import numpy as np

PLANE = 0.0002      # metres: closer than this, the depth buffer cannot choose
EDGE = 1e-4         # overlap thinner than this is a shared edge
SPECK = 2e-6        # square metres: smaller overlaps cover no pixel


def _candidates(c):
    """Index pairs of triangles (n, 3, 3) in one plane, same facing, overlapping."""
    normal = np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0])
    length = np.linalg.norm(normal, axis=1)
    flat = np.flatnonzero(length > 1e-7)
    normal[flat] /= length[flat, None]
    none = np.empty((0, 2), np.int64)
    if len(flat) < 2:
        return none
    low, high = c.min(1) - PLANE, c.max(1) + PLANE
    size = max(float(np.median((high - low)[flat].max(1))), 0.05)
    first = np.floor(low[flat] / size).astype(np.int64)
    span = np.floor(high[flat] / size).astype(np.int64) - first + 1
    count = span.prod(1)
    tri = np.repeat(np.arange(len(flat)), count)
    k = np.arange(count.sum()) - np.repeat(np.cumsum(count) - count, count)
    cell = np.empty((len(k), 3), np.int64)
    for axis in (2, 1, 0):
        cell[:, axis] = first[tri, axis] + k % span[tri, axis]
        k = k // span[tri, axis]
    order = np.lexsort(cell.T)
    cell, tri = cell[order], tri[order]
    # bit a: this is the triangle's first cell along axis a
    lead = ((cell == first[tri]) @ np.array([1, 2, 4])).astype(np.uint8)
    tri = flat[tri]
    starts = np.flatnonzero(np.r_[True, np.any(cell[1:] != cell[:-1], axis=1), True])
    found, batch, held = [none], [], 0

    def test():
        i, j = np.concatenate(batch, axis=1)
        keep = np.all((low[i] <= high[j]) & (low[j] <= high[i]), axis=1)
        keep &= np.einsum("ij,ij->i", normal[i], normal[j]) > 0.999
        i, j = i[keep], j[keep]
        near = np.abs(np.einsum("ikj,ij->ik", c[j] - c[i, :1], normal[i])).max(1) <= PLANE
        i, j = i[near], j[near]
        for of_second in (False, True):  # separating axes in the plane
            for e in range(3):
                t = j if of_second else i
                side = np.cross(normal[t], c[t, (e + 1) % 3] - c[t, e])
                side /= np.maximum(np.linalg.norm(side, axis=1), 1e-12)[:, None]
                a = np.einsum("ikj,ij->ik", c[i] - c[t, e][:, None], side)
                b = np.einsum("ikj,ij->ik", c[j] - c[t, e][:, None], side)
                cross = (a.max(1) > b.min(1) + EDGE) & (b.max(1) > a.min(1) + EDGE)
                i, j = i[cross], j[cross]
        found.append(np.stack([i, j], 1))

    sizes = np.diff(starts)
    for n in np.unique(sizes[sizes > 1]).tolist():
        x, y = np.triu_indices(n, 1)
        cells = starts[:-1][sizes == n]
        step = max(1, 1_000_000 // len(x))
        for at in range(0, len(cells), step):
            base = cells[at:at + step, None]
            a, b = (base + x).ravel(), (base + y).ravel()
            once = (lead[a] | lead[b]) == 7  # a pair is tested in its first shared cell only
            batch.append(np.stack([tri[a[once]], tri[b[once]]]))
            held += batch[-1].shape[1]
            if held > 1_000_000:
                test()
                batch, held = [], 0
    if batch:
        test()
    out = np.concatenate(found)
    return np.unique(np.sort(out, axis=1), axis=0) if len(out) else none


def _split(poly, origin, side):
    """A convex polygon cut by a line: (part behind `side`, part ahead)."""
    d = (poly - origin) @ side
    inner, outer = [], []
    for k in range(len(poly)):
        a, b, da, db = poly[k], poly[(k + 1) % len(poly)], d[k], d[(k + 1) % len(poly)]
        if da <= EDGE:
            inner.append(a)
        if da >= -EDGE:
            outer.append(a)
        if (da < -EDGE and db > EDGE) or (da > EDGE and db < -EDGE):
            p = a + (b - a) * (da / (da - db))
            inner.append(p)
            outer.append(p)
    return np.array(inner), np.array(outer)


def _area(poly):
    if len(poly) < 3:
        return 0.0
    return np.linalg.norm(np.cross(poly[1:-1] - poly[0], poly[2:] - poly[0]).sum(0)) / 2


def _subtract(polys, w):
    """Convex polygons minus the triangle w (same plane)."""
    n = np.cross(w[1] - w[0], w[2] - w[0])
    n /= np.linalg.norm(n)
    out = []
    for poly in polys:
        rest, pieces = poly, []
        for e in range(3):
            side = np.cross(w[(e + 1) % 3] - w[e], n)  # outwards
            side /= np.linalg.norm(side)
            rest, beyond = _split(rest, w[e], side)
            if _area(beyond) > 1e-7:
                pieces.append(beyond)
            if _area(rest) <= 1e-7:
                break
        else:
            out += pieces
            continue
        out.append(poly)  # they only touch: leave it whole
    return out


def _weights(tri, p):
    a, b, c = tri
    n = np.cross(b - a, c - a)
    d = n @ n
    v = np.cross(p - a, c - a) @ n / d
    w = np.cross(b - a, p - a) @ n / d
    return np.stack([1 - v - w, v, w], 1)


def _differ(data, c, i, j):
    """Do the two triangles look different where they overlap?"""
    poly = c[j]
    n = np.cross(c[i, 1] - c[i, 0], c[i, 2] - c[i, 0])
    for e in range(3):
        side = np.cross(c[i, (e + 1) % 3] - c[i, e], n)
        poly, _ = _split(poly, c[i, e], side / np.linalg.norm(side))
        if len(poly) < 3:
            return False
    if _area(poly) < SPECK:
        return False
    at = poly.mean(0)[None]
    for values, tolerance in data:
        a, b = _weights(c[i], at) @ values[i], _weights(c[j], at) @ values[j]
        if np.abs(a - b).max() > tolerance:
            return True
    return False


def pairs(baked):
    """(i, j) of the triangles that fight; `baked` is (p, n, t, uv, c, uv2, idx)."""
    p, n, _, uv, col, uv2, idx = baked
    tri = np.asarray(idx).reshape(-1, 3).astype(np.int64)
    c = np.asarray(p, float)[tri]
    found = _candidates(c)
    data = [(np.asarray(n, float)[tri], 0.05), (np.asarray(col, float)[tri][..., :3], 0.012),
            (np.asarray(uv, float)[tri], 0.004), (np.asarray(uv2, float)[tri], 0.05)]
    # at once: where one triangle's attributes, carried over its plane to the other's
    # corners, are the other's own, the two look alike wherever they overlap
    i, j = found[:, 0], found[:, 1]
    a, b, d = c[i, 0], c[i, 1] - c[i, 0], c[i, 2] - c[i, 0]
    normal = np.cross(b, d)
    area = np.maximum(np.einsum("ij,ij->i", normal, normal), 1e-18)[:, None]
    v = np.einsum("ikj,ij->ik", np.cross(c[j] - a[:, None], d[:, None]), normal) / area
    w = np.einsum("ikj,ij->ik", np.cross(b[:, None], c[j] - a[:, None]), normal) / area
    weights = np.stack([1 - v - w, v, w], 2)
    alike = np.ones(len(found), bool)
    for values, tolerance in data:
        alike &= np.abs(weights @ values[i] - values[j]).max((1, 2)) <= tolerance
    keep = [k for k in np.flatnonzero(~alike) if _differ(data, c, *found[k])]
    return found[keep]


def clip(baked, rounds=3):
    """The mesh without its fights: the smaller triangle stays whole."""
    for _ in range(rounds):
        fights = pairs(baked)
        if not len(fights):
            break
        tri = np.asarray(baked[6]).reshape(-1, 3).astype(np.int64)
        c = np.asarray(baked[0], float)[tri]
        area = np.linalg.norm(np.cross(c[:, 1] - c[:, 0], c[:, 2] - c[:, 0]), axis=1)
        rank = np.empty(len(tri), np.int64)
        rank[np.lexsort((np.arange(len(tri)), np.round(area, 7)))] = np.arange(len(tri))
        over = {}
        for i, j in fights:
            winner, loser = (i, j) if rank[i] < rank[j] else (j, i)
            over.setdefault(int(loser), []).append(int(winner))
        extra = [[] for _ in range(6)]
        faces, count = [], len(baked[0])
        for t, winners in over.items():
            polys = [c[t]]
            for w in winners:
                polys = _subtract(polys, c[w])
            for poly in polys:
                weights = _weights(c[t], poly)
                for k in range(6):
                    extra[k].append(weights @ np.asarray(baked[k], float)[tri[t]])
                faces += [(count, count + m, count + m + 1) for m in range(1, len(poly) - 1)]
                count += len(poly)
        keep = np.ones(len(tri), bool)
        keep[list(over)] = False
        out = [np.concatenate([baked[k], np.concatenate(extra[k]).astype(baked[k].dtype)]) if extra[k] else baked[k]
               for k in range(6)]
        for k in (1, 2):  # interpolated directions back to unit length
            out[k] = out[k] / np.maximum(np.linalg.norm(out[k], axis=1), 1e-9)[:, None].astype(out[k].dtype)
        idx = np.concatenate([tri[keep], np.array(faces, np.int64).reshape(-1, 3)])
        used, remap = np.unique(idx, return_inverse=True)
        shape = (-1,) + np.asarray(baked[6]).shape[1:]
        baked = tuple(x[used] for x in out) + (remap.astype(np.asarray(baked[6]).dtype).reshape(shape),)
    return baked


def lift(baked, step=0.0004, rounds=6):
    """For leaf cards, whose cut-out texture forbids clipping: the later card of
    a fight moves 0.4 mm along its own normal."""
    for _ in range(rounds):
        fights = pairs(baked)
        if not len(fights):
            break
        p = np.array(baked[0])
        tri = np.asarray(baked[6]).reshape(-1, 3).astype(np.int64)
        card = np.arange(len(p))
        for _ in range(8):  # connected corners share the smallest index
            low = card[tri].min(1)
            np.minimum.at(card, tri.reshape(-1), np.repeat(low, 3))
            card = card[card]
        moved = set()
        for i, j in fights:
            a, b = card[tri[i, 0]], card[tri[j, 0]]
            t = max(i, j)
            if a == b:  # within one card: that triangle alone
                own = tri[t]
            elif int(card[tri[t, 0]]) in moved:
                continue
            else:
                own = np.flatnonzero(card == card[tri[t, 0]])
                moved.add(int(card[tri[t, 0]]))
            n = np.cross(p[tri[t, 1]] - p[tri[t, 0]], p[tri[t, 2]] - p[tri[t, 0]])
            # its own depth for each, so that two moved cards do not meet again
            p[own] += (step * (1 + 0.6 * (t % 5)) * n / np.linalg.norm(n)).astype(p.dtype)
        baked = (p,) + tuple(baked[1:])
    return baked


def read(path):
    """A written .glb as (p, n, t, uv, colour, uv2, idx)."""
    data = path.read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20:20 + size])
    blob = data[28 + size:]
    prim = doc["meshes"][0]["primitives"][0]

    def get(i):
        a = doc["accessors"][i]
        kind = {5126: "<f4", 5125: "<u4", 5123: "<u2"}[a["componentType"]]
        width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        at = doc["bufferViews"][a["bufferView"]].get("byteOffset", 0) + a.get("byteOffset", 0)
        out = np.frombuffer(blob, kind, a["count"] * width, at).reshape(-1, width)
        return out / 65535.0 if a.get("normalized") else out

    at = prim["attributes"]
    return tuple(get(at[k]) for k in ("POSITION", "NORMAL", "TANGENT", "TEXCOORD_0", "COLOR_0", "TEXCOORD_1")) + (
        get(prim["indices"]).reshape(-1, 3),)
