"""Removes the triangles nobody can see: quadric simplification whose result
never strays more than ERROR from the modelled surface, with normals, colours,
UVs and lamp light held by the same bound (meshoptimizer)."""
import ctypes

import meshoptimizer as mo
import numpy as np

ERROR = 0.0015      # metres: under a pixel at 1 m on the phone (about 1.6 mm)
# attribute difference -> metres of error it counts for
NORMAL, COLOUR, UV, LAMP = 0.012, 0.03, 0.25, 0.02


def thin(baked, error=ERROR, colour=COLOUR):
    p, n, t, uv, c, uv2, idx = baked
    pos = np.ascontiguousarray(p, np.float32)
    att = np.ascontiguousarray(np.c_[n, c[:, :3], uv, uv2], np.float32)
    weights = np.array([NORMAL] * 3 + [colour] * 3 + [UV] * 2 + [0.0, LAMP], np.float32)[:att.shape[1]]
    index = np.ascontiguousarray(idx.reshape(-1), np.uint32)
    out = np.empty_like(index)
    count = mo.simplify_with_attributes(out, index, pos, att, weights, target_index_count=0, target_error=ctypes.c_float(error),
                                        options=mo.SIMPLIFY_ERROR_ABSOLUTE)
    used, remap = np.unique(out[:count], return_inverse=True)
    return (p[used], n[used], t[used], uv[used], c[used], uv2[used],
            remap.astype(np.asarray(idx).dtype).reshape((-1,) + np.asarray(idx).shape[1:]))
