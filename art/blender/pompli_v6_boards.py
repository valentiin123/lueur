#!/usr/bin/env python3
"""Assemble the v6 boards.  pompli_v6_boards.py RENDER_DIR OUT_DIR
RENDER_DIR holds v{1,2,3}_{view}.png, v{1,2,3}_{view}_argile.png, v2_{view}_iphone.png, v2_iphone.json."""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

src, out = sys.argv[1:3]
F = "/usr/share/fonts/truetype/dejavu/"
BG, INK, SUB, BADGE = (28, 30, 44), (248, 247, 252), (182, 184, 208), (245, 185, 66)
VIEWS = [("face", "face"), ("profil", "profil"), ("trois-quarts", "3/4"), ("dos", "dos")]
NAMES = {2: ("bebe", "Bébé (recommandée)"), 1: ("bonhomme", "Bonhomme : un peu plus haut"),
         3: ("boule", "Boule : la plus ronde")}
W = 560


def font(n, bold=False):
    return ImageFont.truetype(F + ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"), n)


def load(name):
    return Image.open(os.path.join(src, name)).convert("RGB")


def badge(d, x, y, n):
    d.rounded_rectangle((x, y, x + 74, y + 58), 12, fill=BADGE)
    d.text((x + 37, y + 29), str(n), font=font(38, True), fill=BG, anchor="mm")


def board(title, rows, path):
    """rows: (number, label, [file names])"""
    im = Image.new("RGB", (4 * W, 90 + len(rows) * (W + 74)), BG)
    d = ImageDraw.Draw(im)
    d.text((24, 20), title, font=font(42, True), fill=INK)
    for r, (num, label, files) in enumerate(rows):
        y = 90 + r * (W + 74)
        badge(d, 14, y + 6, num)
        d.text((106, y + 16), label, font=font(30, True), fill=INK)
        for j, f in enumerate(files):
            im.paste(load(f).resize((W, W), Image.LANCZOS), (j * W, y + 74))
            d.text((j * W + 14, y + 80), VIEWS[j][1], font=font(24, True), fill=INK)
    im.save(os.path.join(out, path))


os.makedirs(os.path.join(out, "images"), exist_ok=True)
for i, (slug, _) in NAMES.items():
    for view, _ in VIEWS:
        load(f"v{i}_{view}.png").save(os.path.join(out, "images", f"{i}-{slug}-{view}.png"))
board("Pompli v6 · trois variantes",
      [(n, NAMES[i][1], [f"v{i}_{v}.png" for v, _ in VIEWS]) for n, i in enumerate((2, 1, 3), 1)],
      "planche-00-les-trois.png")
board("Pompli v6 · sans fourrure : une seule surface",
      [(n, NAMES[i][1], [f"v{i}_{v}_argile.png" for v, _ in VIEWS]) for n, i in enumerate((2, 1, 3), 1)],
      "planche-01-argile.png")
stats = json.load(open(os.path.join(src, "v2_iphone.json")))
total = stats["body"] + stats["fur"]
board("Concept et aperçu iPhone simulé (rien n'est mesuré sur un appareil)",
      [(1, "concept", [f"v2_{v}.png" for v, _ in VIEWS]),
       (2, f"rubans : {stats['ribbons']} mèches, {total} triangles (corps compris, yeux à part)",
        [f"v2_{v}_iphone.png" for v, _ in VIEWS])], "planche-90-apercu-iphone.png")
for view, _ in VIEWS:
    load(f"v2_{view}_iphone.png").save(os.path.join(out, "images", f"2-bebe-{view}-apercu-iphone.png"))
print("ok", stats, total)
