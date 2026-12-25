"""What the inhabitants wear and hold: clothes cut from the body itself, hands with fingers, things.

Clothes are offset copies of the body surface with the body's own skin weights, so the body can
never come through them whatever the pose. Hands are built around the handle they hold, and follow
the same bone as the thing held.
"""
import fast_simplification
import numpy as np
from scipy.spatial import cKDTree

import gltf
from common import ellipsoid, lin, mesh_sdf, qmat, ramp, unit

TAU = 2 * np.pi


def v3(*a):
    return np.array(a, float)


def mix(a, b, t):
    return a + (b - a) * np.asarray(t)[..., None]


def occlusion(b, p, n):
    """How open the sky is above each surface point, from the body's own distance field."""
    occ = 0
    for d in (0.012, 0.030, 0.065):
        occ = occ + np.clip(1 - b.sdf(p + n * d) / d, 0, 1)
    return (1 - 0.17 * occ) * (0.80 + 0.20 * ramp(0.0, 0.14, p[:, 1]))


def grain(p, k=1.0):
    """Small deterministic unevenness of colour: nothing real is one flat tone."""
    x, y, z = (p * k).T
    return 1 + 0.07 * np.sin(x * 310 + 3 * np.sin(y * 170)) * np.sin(z * 290 + 1) \
        + 0.06 * np.sin(x * 83 + z * 51) * np.sin(y * 97 + 2)


class Kit:
    """Collects primitives; `bone` names the single bone a solid follows."""

    def __init__(self, b, lod):
        self.b, self.lod, self.parts = b, lod, {}
        self.body = None            # (v, f, n) of the body at this level
        self.covers = []            # signed masks of the clothes, > 0 inside
        self.whole = set()          # flat cloth, never simplified: its stripes are its colours
        self.head = None            # (centre, radius)

    def add(self, v, f, colour, bone=None, weights=None, group="skin", uv=None, normal=None):
        if weights is None:
            weights = np.zeros((len(v), len(self.b.names)))
            weights[:, self.b.names.index(bone)] = 1
        col = np.broadcast_to(colour, (len(v), 3))
        uv = np.zeros((len(v), 2)) if uv is None else uv
        normal = gltf.vertex_normals(np.asarray(v, float), f) if normal is None else normal
        self.parts.setdefault(group, []).append((v, f, weights, col, uv, normal))

    def ball(self, c, radii, colour, bone, group="skin", axes=None, seg=(8, 12)):
        lat, lon = seg
        size = max(radii)                                  # a pea needs fewer points than a belly
        if size < 0.012:
            lat, lon = min(lat, 4), min(lon, 6)
        elif size < 0.028:
            lat, lon = min(lat, 6), min(lon, 9)
        v, f = ellipsoid(v3(*c), radii, axes, lat, lon)
        col = np.asarray(colour) * (grain(v)[:, None] if group == "skin" else 1)
        self.add(v, f, col, bone, group=group)

    def tube(self, pts, radii, colour, bone, group="skin", n=None, cap=False, weights=None):
        n = n or 7
        if self.lod:
            n = max(3, n * 2 // 3)
        pts = np.array(pts, float)
        d = unit(np.gradient(pts, axis=0))
        ref = np.where(np.abs(d[:, 1:2]) > 0.9, v3(1, 0, 0), v3(0, 1, 0))
        u = unit(np.cross(d, ref))
        for i in range(1, len(u)):          # no half turn between neighbouring rings
            u[i] = unit(u[i - 1] - d[i] * (u[i - 1] * d[i]).sum())
        w = np.cross(d, u)
        a = np.linspace(0, TAU, n, endpoint=False)
        r = np.broadcast_to(radii, (len(pts),))
        ring = pts[:, None] + r[:, None, None] * (np.cos(a)[None, :, None] * u[:, None] + np.sin(a)[None, :, None] * w[:, None])
        f = []
        for i in range(len(pts) - 1):
            for j in range(n):
                p, q = i * n + j, i * n + (j + 1) % n
                f += [(p, q, p + n), (q, q + n, p + n)]
        v = ring.reshape(-1, 3)
        if cap:
            m = len(pts) - 1
            for i, c, flip in ((0, len(v), True), (m * n, len(v) + 1, False)):
                for j in range(n):
                    tri = (i + j, i + (j + 1) % n, c)
                    f.append(tri[::-1] if not flip else tri)
            v = np.vstack((v, pts[0], pts[-1]))
        if weights is None:
            self.add(v, np.array(f), np.asarray(colour) * grain(v)[:, None], bone, group=group)
        else:
            self.add(v, np.array(f), np.asarray(colour) * grain(v)[:, None], weights=weights(v), group=group)

    def box(self, c, half, colour, bone, q=None, round_=0.25):
        """A soft-edged box: an ellipsoid pushed towards its bounding box."""
        v, f = ellipsoid(v3(0, 0, 0), (1, 1, 1), None, *((8, 12) if not self.lod else (5, 8)))
        v = np.sign(v) * np.abs(v) ** round_ * v3(*half)
        if q is not None:
            v = v @ qmat(q).T
        v = v + v3(*c)
        self.add(v, f, np.asarray(colour) * grain(v)[:, None], bone)

    def sheet(self, grid, colour, bone=None, weights=None, group="skin"):
        """grid: (rows, cols, 3) surface; both faces are drawn."""
        rows, cols = grid.shape[:2]
        f = []
        for i in range(rows - 1):
            for j in range(cols - 1):
                p = i * cols + j
                f += [(p, p + 1, p + cols), (p + 1, p + cols + 1, p + cols)]
        v, f = grid.reshape(-1, 3), np.array(f)
        n = gltf.vertex_normals(np.asarray(v, float), f)
        col = np.broadcast_to(colour, v.shape) * grain(v)[:, None]
        self.add(v, f, col, bone, weights, group, normal=n)
        self.add(v - n * 0.0015, f[:, ::-1], col * 0.8, bone, weights, group, normal=-n)
        self.whole.update(id(x[0]) for x in self.parts[group][-2:])

    # clothes ----------------------------------------------------------------
    def torso_share(self, p, soft, sleeves=False):
        w = self.b.weights(p, soft)
        names = [i for i, x in enumerate(self.b.names) if not (x.startswith("hand") or x.startswith("arm_l")
                 or (x.startswith("arm_u") and not sleeves) or x.startswith("ear") or x.startswith("foot"))]
        return w[:, names].sum(1)

    def garment(self, inside, colour, gap=0.007, hem=None, soft=0.012, sleeves=False, fold=0.0022):
        """Cloth cut from the body: `inside(p)` is a signed length, positive where there is cloth."""
        v, f, n, vw = self.body
        if self.head is not None:                          # cloth stops under the chin, never on the face
            inside = lambda p, cloth=inside, at=self.head[0], far=self.head[1] * 1.10: \
                np.minimum(cloth(p), np.linalg.norm(p - at, axis=1) - far)
        g = np.minimum(inside(v), (self.torso_share(v, soft, sleeves) - 0.55) * 0.08)
        pos, nrm, cut, faces = list(v), list(n), {}, []

        def edge(i, j):
            key = (min(i, j), max(i, j))
            if key not in cut:
                i, j = key
                t = g[i] / (g[i] - g[j])
                cut[key] = len(pos)
                pos.append(v[i] + (v[j] - v[i]) * t)
                nrm.append(unit(n[i] + (n[j] - n[i]) * t))
            return cut[key]

        for tri in f:
            keep = g[tri] > 0
            if keep.all():
                faces.append(tuple(tri))
            elif keep.any():
                poly = []
                for a in range(3):
                    i, j = tri[a], tri[(a + 1) % 3]
                    if g[i] > 0:
                        poly.append(i)
                    if (g[i] > 0) != (g[j] > 0):
                        poly.append(edge(i, j))
                faces += [(poly[0], poly[k], poly[k + 1]) for k in range(1, len(poly) - 1)]
        if not faces:
            return
        used, faces = np.unique(np.array(faces), return_inverse=True)
        faces = faces.reshape(-1, 3)
        base, nr = np.array(pos)[used], np.array(nrm)[used]
        x, y, z = base.T
        wrinkle = fold * (np.sin(x * 140 + 2 * np.sin(y * 60)) * np.sin(z * 120 + y * 45))
        out = base + nr * (gap + (0.002 if self.lod else 0) + wrinkle)[:, None]
        weights = vw[cKDTree(v).query(base)[1]]                 # the cloth moves like the skin under it
        col = colour(base) if callable(colour) else np.broadcast_to(colour, base.shape)
        ao = occlusion(self.b, out, nr)
        self.add(out, faces, col * (ao * grain(base, 1.7) * (1 + wrinkle * 60))[:, None], weights=weights, normal=nr)
        self.covers.append(inside)
        # the hem: a thin rolled edge where the cloth stops
        e = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
        e, count = np.unique(e, axis=0, return_counts=True)
        rim = e[(count == 1) & (np.linalg.norm(out[e[:, 0]] - out[e[:, 1]], axis=1) > 0.002)]
        if len(rim) and not self.lod:
            a, c = out[rim[:, 0]], out[rim[:, 1]]
            d = unit(c - a)
            s = unit(np.cross(d, nr[rim[:, 0]]))
            rr = 0.0028
            ring = np.stack((nr[rim[:, 0]] * rr, s * rr, -s * rr), 1)
            vv = np.concatenate((a[:, None] + ring, c[:, None] + ring), 1)
            tri = np.array([(0, 1, 3), (1, 4, 3), (2, 0, 5), (0, 3, 5)])      # the face against the cloth is never seen
            ff = (np.arange(len(rim))[:, None, None] * 6 + tri[None]).reshape(-1, 3)
            hc = np.asarray(hem if hem is not None else np.mean(col, axis=0) * 0.6)
            wa, wc = (np.repeat(weights[rim[:, i]][:, None], 3, 1) for i in (0, 1))
            self.add(vv.reshape(-1, 3), ff, hc, weights=np.concatenate((wa, wc), 1).reshape(-1, len(self.b.names)))

    def drop_hidden(self, soft):
        """Removes the skin that lies well inside the clothes: it is never seen."""
        v, f, w, color, uv, normal = self.parts["skin"][0]          # the body, added first
        deep = np.zeros(len(v), bool)
        share = self.torso_share(v, soft) > 0.8
        for inside in self.covers:
            deep |= (inside(v) > 0.014) & share
        used, f = np.unique(f[~deep[f].all(1)], return_inverse=True)
        self.parts["skin"][0] = (v[used], f.reshape(-1, 3), w[used], color[used], uv[used], normal[used])

    def surface(self, y, a, gap=0.012):
        """Point of the trunk at height y, seen from the body axis in direction a (0 = front)."""
        every = self.b.shapes
        trunk = [self.b.names.index(n) for n in ("hips", "chest")]
        self.b.shapes = [s for s in every if s[0] in trunk]
        d = v3(np.sin(a), 0, np.cos(a))
        t = np.linspace(0.36, 0.0, 240)
        k = np.argmax(self.b.sdf(v3(0, y, 0) + t[:, None] * d) < 0)
        self.b.shapes = every
        return v3(0, y, 0) + d * ((t[k] if k else 0.05) + gap)

    def prims(self):
        mats = {"skin": dict(rough=0.85), "fur": dict(rough=0.8, double=True), "eyes": dict(rough=0.08),
                "glints": dict(color=(1, 1, 1), rough=0.2)}
        out = []
        for name, parts in self.parts.items():
            if self.lod and name != "fur":
                parts = [p if id(p[0]) in self.whole else coarse(p) for p in parts]
            off = np.cumsum([0] + [len(p[0]) for p in parts[:-1]])
            v, w, color, uv, normal = (np.concatenate([p[i] for p in parts]) for i in (0, 2, 3, 4, 5))
            f = np.concatenate([p[1] + o for p, o in zip(parts, off)])
            if name == "fur":
                # Strands in a fixed random order: the engine draws a longer or shorter prefix with
                # distance, and the far level is the first quarter of the very same strands.
                order = np.random.default_rng(3).permutation(len(v) // 5)
                if self.lod:
                    order = order[: len(order) // 4]
                pick = (order[:, None] * 5 + np.arange(5)).ravel()
                v, w, color, uv, normal = (x[pick] for x in (v, w, color, uv, normal))
                f = (np.arange(len(order))[:, None, None] * 5 + np.array(((0, 1, 3), (0, 3, 2), (2, 3, 4)))[None]).reshape(-1, 3)
            out.append(dict(name=name, v=v, f=f, w=w, color=np.clip(color, 0, 1), uv=uv, normal=normal, material=mats[name]))
        return out


def coarse(part, keep=0.42):
    """Fewer triangles; weights, colours and normals taken from the nearest point of the original."""
    v, f, w, color, uv, normal = part
    if len(f) <= 24:
        return part
    v, f = np.asarray(v, float), np.asarray(f, int)
    # weld first: hems, tubes and caps repeat their points and could not be collapsed
    u, first, back = np.unique(np.round(v, 5), axis=0, return_index=True, return_inverse=True)
    welded = back.ravel()[f]
    nv, nf = fast_simplification.simplify(u.astype(np.float32), welded.astype(np.int32), 1 - max(keep, 16 / len(f)))
    if len(nf) < 4:
        return part
    near = first[cKDTree(u).query(nv)[1]]
    return np.asarray(nv, float), np.asarray(nf, int), w[near], color[near], uv[near], normal[near]


ARM = ("arm_u", "arm_l", "hand")


def skin(b, lo, hi, step, tris, soft):
    """The body in separate pieces, trunk and each arm, so that no web of skin stretches from the flank
    to a lifted hand. Returns (v, f, n, w) of the trunk and of the whole."""
    every = b.shapes
    arm = lambda s, side: b.names[s[0]].startswith(ARM) and b.names[s[0]].endswith(side)
    pieces = []
    for side, share in ((None, 0.86), (".L", 0.07), (".R", 0.07)):
        b.shapes = [s for s in every if (not b.names[s[0]].startswith(ARM) if side is None else arm(s, side))]
        a = np.array([q for s in b.shapes for q in (s[1], s[2])])
        pad = max(max(s[3], s[4]) for s in b.shapes) + 0.012
        v, f = mesh_sdf(b.sdf, a.min(0) - pad, a.max(0) + pad, step, int(tris * share))
        w = b.weights(v, soft)
        if side:                                     # the root of the arm stays on the chest
            shoulder = b.heads[b.names.index("arm_u" + side)]
            stay = np.clip(1 - np.linalg.norm(v - shoulder, axis=1) / 0.04, 0, 1) * 0.6
            w *= (1 - stay)[:, None]
            w[:, b.names.index("chest")] += stay
        pieces.append((v, f, gltf.vertex_normals(v, f), w))
    b.shapes = every
    off = np.cumsum([0] + [len(x[0]) for x in pieces[:-1]])
    whole = tuple(np.concatenate([x[i] + (o if i == 1 else 0) for x, o in zip(pieces, off)]) for i in range(4))
    return pieces[0], whole


# hands ----------------------------------------------------------------------
def grip_offset(h):
    """From the wrist to the middle of what the hand holds."""
    return v3(0, -0.8 * h, 0.5 * h)


def hand(k, S, wrist, h, style, mode, handle, colour, claw=None):
    """Three fingers and a thumb. mode "grip": closed round a handle along +Y through the grip point;
    "open": relaxed; "hold": spread under or against a load on the body's side of the hand."""
    side = 1 if S == "L" else -1
    bone = "hand." + S
    g = wrist + grip_offset(h)
    colour = np.asarray(colour)
    pad = np.clip(colour * 1.18, 0, 1)
    fr = h * {"paw": 0.23, "frog": 0.17, "wing": 0.20, "moth": 0.14, "claw": 0.27}[style]
    nseg = 7 if not k.lod else 4

    def finger(pts, r0, r1):
        k.tube(pts, np.linspace(r0, r1, len(pts)), colour, bone, n=6)
        tip = pts[-1]
        if style == "frog":
            k.ball(tip, (r1 * 1.7,) * 3, pad, bone, seg=(5, 8))
        else:
            k.ball(tip, (r1 * 1.02,) * 3, colour if style == "wing" else pad, bone, seg=(4, 6))
        if claw is not None:
            d = unit(pts[-1] - pts[-2])
            k.tube([tip + d * r1 * 0.5, tip + d * (r1 + h * 0.28) - v3(0, h * 0.05, 0)], (r1 * 0.55, 0.0006), claw, bone, n=4)

    if mode == "grip":
        rh = handle
        palm = g + v3(side * (rh + 0.30 * h), 0, -0.20 * h)
        k.ball(palm, (0.34 * h, 0.66 * h, 0.52 * h), colour, bone)
        k.tube([wrist + v3(0, 0.2 * h, 0), (wrist + palm) / 2, palm], (0.55 * h, 0.52 * h, 0.42 * h), colour, bone)
        base = np.arctan2(side * 1.0, -0.4)                  # angle of the palm round the handle
        for i, dy in enumerate((0.44, 0.0, -0.44)):
            a = base - side * np.linspace(0.15, 3.9 - 0.2 * i, nseg)
            R = rh + fr * (1.05 + 0.5 * np.linspace(1, 0, nseg) ** 2)
            finger(g + np.stack((R * np.sin(a), np.full(nseg, dy * h), R * np.cos(a)), 1), fr * 1.12, fr * 0.80)
        a = base + side * np.linspace(0.2, 1.9, nseg)
        R = rh + fr * 1.1
        finger(g + np.stack((R * np.sin(a), np.linspace(0.3, 0.66, nseg) * h, R * np.cos(a)), 1), fr * 1.25, fr * 0.85)
    else:
        palm = wrist + v3(0, -0.45 * h, 0.12 * h)
        k.ball(palm, (0.55 * h, 0.60 * h, 0.40 * h), colour, bone)
        t = np.linspace(0, 1, nseg)[:, None]
        curl = 0.55 if mode == "open" else 0.15
        for i in (-1, 0, 1):
            a = palm + v3(i * 0.33 * h, -0.30 * h, 0)
            finger(a + t * v3(i * 0.20 * h, -0.85 * h, 0.15 * h) + t ** 2 * v3(0, 0.25 * h * curl, curl * h), fr * 1.1, fr * 0.8)
        a = palm + v3(-side * 0.42 * h, 0, 0.1 * h)
        finger(a + t * v3(-side * 0.45 * h, -0.35 * h, 0.35 * h), fr * 1.2, fr * 0.85)
    return g


def leaf(k, base, direction, length, width, colour, bone):
    d = unit(v3(*direction))
    s = unit(np.cross(d, v3(0, 1, 0)) + v3(1e-6, 0, 0))
    up = np.cross(s, d)
    t = np.linspace(0, 1, 5)
    grid = np.array([[base + d * length * x + s * width * np.sin(np.pi * min(x * 0.9 + 0.05, 1)) * u
                      + up * length * (0.25 * x * (1 - x) + 0.10 * abs(u)) for u in (-1, 0, 1)] for x in t])
    col = np.array([[np.asarray(colour) * (1.35 if u == 0 else 1.0) for u in (-1, 0, 1)] for x in t])
    k.sheet(grid, col.reshape(-1, 3), bone)
