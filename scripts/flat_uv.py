"""Texture coordinates the village art leaves out, filled at cook time (no
cost at run time). Tested by `python3 scripts/test_flat_uv.py`."""
import numpy as np

# Metres covered by one repeat of each textured layer (`art/village/mesh.py`).
REPEAT = [1.6, 1.4, 1.7, 0.9, 1.1, 1.0, 0.6, 0.8, 2.2, 2.0, 0.9, 1.7, 1.0, 2.6, 0.8, 0.7]
FLAT, INTERIOR = 12, 102


def planar(position, uv, normal, tangent, layer, indices):
    """A textured triangle whose three corners share one uv shows a single
    texel: a plain surface, of another tint than the textured level it stands
    for. Such vertices are mapped flat along the main axis of their normal."""
    tri = np.asarray(indices).reshape(-1, 3)
    same = (np.ptp(uv[tri], axis=1) < 1e-6).all(1)
    target = np.zeros(len(uv), bool)
    target[tri[same].ravel()] = True
    target[tri[~same].ravel()] = False
    target &= (layer < len(REPEAT)) & (layer != FLAT)
    if not target.any():
        return uv, tangent
    uv, tangent = np.array(uv, float), np.array(tangent, float)
    n = np.abs(normal[target])
    axis = np.where(n[:, 1] >= np.maximum(n[:, 0], n[:, 2]), 1, np.where(n[:, 0] > n[:, 2], 0, 2))
    p = position[target]
    u = np.where(axis == 0, p[:, 2], p[:, 0])
    v = np.where(axis == 1, p[:, 2], -p[:, 1])
    uv[target] = np.stack([u, v], 1) / np.asarray(REPEAT)[layer[target]][:, None]
    t = np.zeros((len(p), 3))
    t[:, 0], t[:, 2] = axis != 0, axis == 0
    tangent[target, :3] = t
    return uv, tangent


def cooked(position, uv, normal, tangent, layer, indices, opaque):
    """uv and tangent to store. Only opaque meshes are touched: in foliage and
    water the first `extra` byte is no layer, and the single texel uv of a petal
    points into a cut-out atlas."""
    if opaque:
        uv, tangent = planar(position, uv, normal, tangent, layer, indices)
    # Whole repeats carry no information: removing them keeps half floats sharp.
    uv = uv - np.floor(uv.min(0))
    return (windows(uv, layer, indices) if opaque else uv), tangent


def windows(uv, layer, indices):
    """Far windows are one quad with uv in metres: brought to 0..1, so that the
    shader can draw the room behind it. Near rooms have no uv and keep none."""
    tri = np.asarray(indices).reshape(-1, 3)
    pane = tri[(layer[tri] == INTERIOR).all(1)]
    pane = pane[(np.ptp(uv[pane], axis=1) > 1e-6).any(1)]
    if not len(pane):
        return uv
    group = {}

    def root(i):
        while group.setdefault(i, i) != i:
            group[i] = group[group[i]]
            i = group[i]
        return i

    for a, b, c in pane.tolist():
        group[root(b)] = root(a)
        group[root(c)] = root(a)
    parts = {}
    for i in list(group):
        parts.setdefault(root(i), []).append(i)
    uv = np.array(uv, float)
    for members in parts.values():
        low, high = uv[members].min(0), uv[members].max(0)
        uv[members] = (uv[members] - low) / np.maximum(high - low, 1e-6)
    return uv
