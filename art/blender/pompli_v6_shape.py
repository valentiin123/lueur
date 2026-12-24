"""Pompli v6 shape: ONE signed distance field (body and legs are the same surface), meshed by surface nets.

Numpy only, so proportions can be explored without Blender:
    python3 pompli_v6_shape.py OUT_DIR          # silhouettes + clay of every proportion, with numbers
Axes: Z up, the hero faces -Y, ground at z = 0, metres.
"""
import os
import sys

import numpy as np


def P(name, **kw):
    d = dict(name=name,
             rx=0.200, ry=0.172, top=0.400, zc=0.196,      # one egg that reaches the ground
             nlow=2.7, depthlow=2.6, pear=0.08,            # how full the lower half stays
             notchw=0.038, notchh=0.066, blend=0.030,      # the soft arch that separates the two supports
             splay=0.0,                                    # supports flare a little outwards
             eyex=0.064, eyez=0.205, eyew=0.0165, eyeh=0.0200)
    d.update(kw)
    return d


PROPS = [
    P("A oeuf", rx=0.190, top=0.410, zc=0.200),
    P("B large", rx=0.218, top=0.386, zc=0.188, notchw=0.046, eyex=0.072, eyez=0.198),
    P("C boule", rx=0.205, ry=0.188, top=0.400, zc=0.198, nlow=2.4, notchw=0.036, notchh=0.062),
    P("D poire", rx=0.206, pear=0.18, zc=0.190, eyez=0.200),
    P("E appuis longs", notchh=0.092, notchw=0.040, eyez=0.222, zc=0.205, splay=0.004),
    P("F bebe", rx=0.212, ry=0.185, top=0.392, zc=0.186, nlow=3.0, pear=0.14, notchw=0.034, notchh=0.056,
      eyez=0.186, eyex=0.070),
    P("G guimauve", rx=0.194, top=0.415, zc=0.204, nlow=3.2, pear=0.04, notchw=0.040, notchh=0.070),
    P("H bonhomme", rx=0.208, top=0.398, zc=0.196, nlow=2.9, pear=0.12, notchw=0.042, notchh=0.078),
]

# the three kept, arch opened so that it survives the fur
KEPT = [
    P("1 Bonhomme", rx=0.206, ry=0.176, top=0.406, zc=0.194, nlow=2.8, pear=0.11, notchw=0.060, notchh=0.080,
      blend=0.048, eyex=0.066, eyez=0.200),
    P("2 Bebe", rx=0.214, ry=0.186, top=0.398, zc=0.186, nlow=2.9, pear=0.15, notchw=0.060, notchh=0.074,
      blend=0.044, eyex=0.064, eyez=0.188, eyew=0.0172, eyeh=0.0206),
    P("3 Boule", rx=0.202, ry=0.188, top=0.410, zc=0.200, nlow=2.5, pear=0.07, notchw=0.060, notchh=0.078,
      blend=0.046, eyex=0.062, eyez=0.205),
]


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def sdf(p, s):
    """One super-egg down to the ground, minus a soft arch: the outer flank runs unbroken to the sole."""
    x, y, z = p[..., 0], p[..., 1], p[..., 2]
    low = z < s["zc"]
    rz = np.where(low, s["zc"] + 0.006, s["top"] - s["zc"])
    t = np.clip((z - s["zc"]) / rz, -1, 1)
    k = 1 - s["pear"] * t
    k = k + s["splay"] / s["rx"] * np.clip(1 - z / 0.09, 0, 1) ** 2
    q = np.hypot(x / (s["rx"] * k), y / (s["ry"] * k))
    n = 2 + (s["nlow"] - 2) * np.clip((s["zc"] - z) / (0.6 * rz), 0, 1)   # no curvature kink at the equator
    f = (q ** n + np.abs((z - s["zc"]) / rz) ** n) ** (1 / n) - 1
    d = f * np.minimum(rz, s["ry"])
    # arch between the supports: an ellipse in the front plane, a little deeper front and back than in the middle
    nh, nw = s["notchh"], s["notchw"]
    nh = nh * (1 - 0.22 * np.clip(np.abs(y) / s["ry"], 0, 1) ** 2)
    e = (np.abs(x / nw) ** 2.4 + (np.maximum(z + 0.004, 0) / (nh + 0.004)) ** 2.4) ** (1 / 2.4)
    notch = (e - 1) * nw
    d = -smin(-d, notch, s["blend"])
    return -smin(-d, z - 0.001, 0.024)         # soft soles on the ground


def surface_nets(s, h=0.0042):
    """Watertight quad mesh of the field: (verts, quads). One connected surface, no seam possible."""
    lo = np.array((-0.30, -0.26, -0.012))
    hi = np.array((0.30, 0.26, s["top"] + 0.03))
    ax = [np.arange(lo[i], hi[i] + h, h) for i in range(3)]
    g = np.stack(np.meshgrid(*ax, indexing="ij"), -1)
    F = sdf(g, s)
    ins = F < 0
    shp = np.array(F.shape) - 1
    acc, cnt = np.zeros((*shp, 3)), np.zeros(shp)
    quads_ij = []
    for axis in range(3):
        a = [slice(None)] * 3
        b = [slice(None)] * 3
        a[axis], b[axis] = slice(0, -1), slice(1, None)
        cross = ins[tuple(a)] != ins[tuple(b)]
        idx = np.argwhere(cross)
        f0, f1 = F[tuple(a)][cross], F[tuple(b)][cross]
        pt = g[tuple(a)][cross].copy()
        pt[:, axis] += h * f0 / (f0 - f1)
        u, v = [(1, 2), (2, 0), (0, 1)][axis]
        cells = []
        for du, dv in ((1, 1), (0, 1), (0, 0), (1, 0)):
            c = idx.copy()
            c[:, u] -= du
            c[:, v] -= dv
            np.add.at(acc, tuple(c.T), pt)
            np.add.at(cnt, tuple(c.T), 1)
            cells.append(c)
        q = np.stack(cells, 1)
        flip = ~ins[tuple(a)][cross]
        q[flip] = q[flip][:, ::-1]
        quads_ij.append(q)
    used = cnt > 0
    index = -np.ones(shp, int)
    index[used] = np.arange(used.sum())
    verts = acc[used] / cnt[used][:, None]
    q = np.concatenate(quads_ij)
    quads = index[q[..., 0], q[..., 1], q[..., 2]]
    return verts, quads


def normal(p, s, e=0.0015):
    n = np.stack([sdf(p + np.eye(3)[i] * e, s) - sdf(p - np.eye(3)[i] * e, s) for i in range(3)], -1)
    return n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-9)


def march(o, d, s, steps=90):
    """o: (N,3), d: (3,). Returns hit mask and points."""
    t = np.zeros(len(o))
    live = np.arange(len(o))
    hit = np.zeros(len(o), bool)
    for _ in range(steps):
        v = sdf(o[live] + d * t[live, None], s)
        done = v < 0.0004
        hit[live[done]] = True
        live, v = live[~done], v[~done]
        t[live] += np.maximum(v * 0.8, 0.0002)
        live = live[t[live] < 1.4]
        if not len(live):
            break
    return hit, o + d * t[:, None]


def view(s, az, size=360, clay=True, eyes=True, width=0.56):
    a = np.radians(az)
    d = np.array((-np.sin(a), np.cos(a), 0.0))
    right = np.array((np.cos(a), np.sin(a), 0.0))
    u = (np.arange(size) + 0.5) / size - 0.5
    U, V = np.meshgrid(u * width, (0.5 - (np.arange(size) + 0.5) / size) * width)
    o = right * U.reshape(-1, 1) + np.array((0, 0, 0.215)) + np.array((0, 0, 1.0)) * V.reshape(-1, 1) - d * 0.6
    hit, p = march(o, d, s)
    img = np.ones((size * size, 3)) * (0.93 if clay else 1.0)
    if not clay:
        img[hit] = 0.02
    else:
        n = normal(p[hit], s)
        sun = -d * 0.55 + right * -0.55 + np.array((0, 0, 0.63))
        sun /= np.linalg.norm(sun)
        lit = 0.30 + 0.42 * np.clip(n @ sun, 0, 1) + 0.18 * (0.5 + 0.5 * n[:, 2])
        col = lit[:, None] * np.array((0.93, 0.86, 0.80))
        if eyes:
            ph = p[hit]
            front = n[:, 1] < -0.2
            for side in (-1, 1):
                r = ((ph[:, 0] - side * s["eyex"]) / s["eyew"]) ** 2 + ((ph[:, 2] - s["eyez"]) / s["eyeh"]) ** 2
                col[(r < 1) & front] = 0.05
                g = (ph[:, 0] - side * s["eyex"] - 0.3 * s["eyew"]) ** 2 + (ph[:, 2] - s["eyez"] - 0.35 * s["eyeh"]) ** 2
                col[(g < (0.27 * s["eyew"]) ** 2) & front] = 1.0
        img[hit] = col
    return (np.clip(img, 0, 1).reshape(size, size, 3) * 255).astype(np.uint8)


def numbers(s, h=0.0025):
    """Honest shape numbers from the front outline."""
    z = np.arange(0.004, s["top"] + 0.02, h)
    x = np.arange(0.0, 0.30, 0.0012)
    X, Z = np.meshgrid(x, z)
    Y = np.linspace(-0.22, 0.22, 111)
    ins = np.zeros(X.shape, bool)
    for yy in Y:
        ins |= sdf(np.stack((X, np.full_like(X, yy), Z), -1), s) < 0
    w = np.where(ins.any(1), x[np.clip(ins.shape[1] - 1 - np.argmax(ins[:, ::-1], 1), 0, None)], 0)
    top = z[w > 0].max()
    i = int(np.argmax(w))
    keep = w[:i + 1] > 0
    zz, ww = z[:i + 1][keep], w[:i + 1][keep]
    hull = []                                  # upper concave hull of half width below the widest point
    for a in zip(zz, ww):
        while len(hull) > 1 and ((hull[-1][0] - hull[-2][0]) * (a[1] - hull[-2][1])
                                 - (hull[-1][1] - hull[-2][1]) * (a[0] - hull[-2][0])) >= 0:
            hull.pop()
        hull.append(a)
    waist = float(np.max(np.interp(zz, *zip(*hull)) - ww))
    mid = z[~ins[:, 0] & (z < s["zc"])]
    arch = float(mid.max()) if len(mid) else 0.0
    return dict(width=2 * w.max(), height=top, arch=arch, leg_share=arch / top, waist_mm=waist * 1000)


def main(out, props=PROPS, name="explo-proportions"):
    from PIL import Image, ImageDraw, ImageFont
    os.makedirs(out, exist_ok=True)
    f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 18)
    S = 360
    board = Image.new("RGB", (5 * S, len(props) * S), "white")
    d = ImageDraw.Draw(board)
    for r, s in enumerate(props):
        ims = [view(s, 0, clay=False), view(s, 90, clay=False), view(s, 0), view(s, 35), view(s, 90)]
        for c, a in enumerate(ims):
            board.paste(Image.fromarray(a), (c * S, r * S))
        n = numbers(s)
        txt = f"{s['name']}  l/h {n['width'] / n['height']:.2f}  pattes {n['leg_share'] * 100:.0f}%  taille {n['waist_mm']:.1f}mm"
        d.text((8, r * S + 4), txt, font=f, fill=(190, 40, 40))
        print(txt, flush=True)
    board.save(os.path.join(out, name + ".png"))


if __name__ == "__main__":
    if "--kept" not in sys.argv:
        main(sys.argv[1])
    main(sys.argv[1], KEPT, "explo-trois-retenues")
