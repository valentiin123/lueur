import numpy as np

import flat_uv

quad = np.array([0, 1, 2, 0, 2, 3])
position = np.array([[0, 0, 0], [3.2, 0, 0], [3.2, 1.6, 0], [0, 1.6, 0]], float)
normal = np.tile([0.0, 0, 1], (4, 1))
tangent = np.tile([0.0, 0, 1, 1], (4, 1))
zero = np.zeros((4, 2))
plaster = np.zeros(4, int)

# A plaster wall without uv gets one repeat per 1.6 m, tangent along u.
uv, t = flat_uv.planar(position, zero, normal, tangent, plaster, quad)
assert np.allclose(np.ptp(uv, axis=0), [2, 1]) and np.allclose(t[:, :3], [1, 0, 0])
# Mapped walls, the plain layer and the rooms behind windows are left alone.
assert flat_uv.planar(position, uv, normal, tangent, plaster, quad)[0] is uv
for layer in (flat_uv.FLAT, flat_uv.INTERIOR):
    assert flat_uv.planar(position, zero, normal, tangent, np.full(4, layer), quad)[0] is zero
# A far window goes from metres to 0..1; a near room keeps no uv.
metres = np.array([[2, 0.6], [2.5, 0.6], [2.5, 0], [2, 0]], float)
room = np.full(4, flat_uv.INTERIOR)
got = flat_uv.windows(metres, room, quad)
assert np.allclose(got.min(0), 0) and np.allclose(got.max(0), 1)
assert flat_uv.windows(zero, room, quad) is zero
# A petal (one texel of the cut-out atlas, layer byte 0) keeps it in foliage.
petal = np.tile([0.375, 0.625], (4, 1))
got, t = flat_uv.cooked(position, petal, normal, tangent, plaster, quad, False)
assert np.allclose(got, petal) and t is tangent
assert np.ptp(flat_uv.cooked(position, petal, normal, tangent, plaster, quad, True)[0], axis=0).min() > 0.5
print("ok")
