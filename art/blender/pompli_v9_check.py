"""v8 / v9 checks without rendering (numpy + PIL): front and profile silhouettes, widths, rebound.
    python3 pompli_v9_check.py OUT_DIR
"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import pompli_v6_shape as v6
import pompli_v8_shape as s8
import pompli_v8_anim as a8
import pompli_v9_shape as s9
import pompli_v9_anim as a9
import pompli_v7_anim as a7

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
f1, f2 = ImageFont.truetype(FONT, 30), ImageFont.truetype(FONT, 21)


def mesh(sh):
    v6.sdf = sh.sdf
    return sh.surface_nets(sh.BODY, 0.0038)


M = {"v8": mesh(s8), "v9": mesh(s9)}
S, PX = 900, 1500.0      # image size, pixels per metre


def mask(V, Q, axis):
    im = Image.new("L", (S * 2, S * 2), 0)
    d = ImageDraw.Draw(im)
    U = np.stack((S / 2 + V[:, axis] * PX, S - 80 - V[:, 2] * PX), 1) * 2
    for q in Q:
        d.polygon([tuple(U[i]) for i in q], fill=255)
    return np.array(im.resize((S, S), Image.LANCZOS)) > 127


board = Image.new("RGB", (2 * S, S + 70), (246, 244, 240))
d = ImageDraw.Draw(board)
stats = {}
for c, (axis, name) in enumerate(((0, "face"), (1, "profil"))):
    A, B = mask(*M["v8"], axis), mask(*M["v9"], axis)
    rgb = np.full((S, S, 3), (246, 244, 240), np.uint8)
    rgb[A & B] = (120, 125, 140)
    rgb[A & ~B] = (225, 70, 60)
    rgb[B & ~A] = (40, 110, 230)
    board.paste(Image.fromarray(rgb), (c * S, 70))
    stats[name] = dict(v8_px=int(A.sum()), v9_px=int(B.sum()), differ_px=int((A ^ B).sum()))
    d.text((c * S + 20, 80), f"{name} : {stats[name]['differ_px']} pixels différents", font=f2, fill=(20, 20, 20))
d.text((20, 18), "Pompli · forme sans poil (contrôle) · gris = commun, rouge = v8 seul, bleu = v9 seul", font=f1, fill=(20, 20, 20))
board.save(os.path.join(out, "planche-05-forme-sans-poil-controle.png"))
rows = []
for z in (0.008, 0.02, 0.04, 0.07, 0.10, 0.14, 0.18, 0.22, 0.27, 0.32, 0.37, 0.42, 0.46):
    r = [round(z * 1000)]
    for axis in (1, 0):
        for k in ("v8", "v9"):
            V = M[k][0]
            s = V[np.abs(V[:, 2] - z) < 0.003][:, axis]
            r.append(round(float(s.max() - s.min()) * 1000, 1))
    rows.append(r)
stats["widths_mm_z_depth8_depth9_width8_width9"] = rows


def bounce(a, clip):
    fn = a.CLIPS[clip]["pose"]
    T = a.CLIPS[clip]["seconds"]
    t = np.arange(0, T, 1 / 240)
    q = [fn(x) for x in t]
    sq = np.array([x.get("sq", 1.0) for x in q])
    r = dict(sq_min=round(float(sq.min()), 3), sq_max=round(float(sq.max()), 3),
             arm_out_max=round(float(max(x["arm_l"][0] for x in q)), 1),
             tips_mm=round(float(max(abs(x.get("hair_lag", 0)) for x in q)) * 1000, 1))
    if clip in ("saut", "elastique"):
        t0 = {"saut": 1.55, "elastique": 1.62}[clip]
        u = sq[t >= t0] - 1
        big = np.nonzero(np.abs(u) > 0.015)[0]
        r.update(rebond_apres=round(float(u.max()), 3), calme_s=round(float(big[-1] / 240) if len(big) else 0.0, 2))
    return r


stats["rebound"] = {c: {n: bounce(a, c) for n, a in (("v7", a7), ("v8", a8), ("v9", a9)) if c in a.CLIPS}
                    for c in ("saut", "elastique", "course", "joie")}
stats["elastic"] = dict(v8=a8.ELASTIC, v9=a9.ELASTIC)
stats["volume_error_pct"] = max(abs(a9.volume_ratio(s) / a9.volume_ratio(1.0) - 1) * 100 for s in (0.72, 0.85, 1.22))
with open(os.path.join(out, "controle.json"), "w") as fh:
    json.dump(stats, fh)
print(stats["face"], stats["profil"])
for r in rows:
    print(r)
for c, v in stats["rebound"].items():
    print(c, v)
print("vol", stats["volume_error_pct"])
