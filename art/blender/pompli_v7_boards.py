"""Boards and deliverables of Pompli v7 (PIL only).

    python3 pompli_v7_boards.py RENDER_DIR OUT_DIR
"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

src, out = sys.argv[1], sys.argv[2]
img = os.path.join(out, "images")
os.makedirs(img, exist_ok=True)
NAMES = {1: ("douce", "lumière moyenne · sourire · bras moyens"),
         2: ("lanterne", "lumière forte · bouche rieuse · bras courts"),
         3: ("chaton", "lumière douce · bouche de chat · bras longs")}
VIEWS = ("face", "profil", "trois-quarts", "dos")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
big, small = ImageFont.truetype(FONT, 34), ImageFont.truetype(FONT, 22)
BG, FG, TAG = (22, 26, 44), (240, 238, 232), (255, 190, 90)


def load(path, size):
    im = Image.open(path)
    if im.mode == "RGBA":
        white = Image.new("RGBA", im.size, (246, 244, 240, 255))
        white.alpha_composite(im)
        im = white
    return im.convert("RGB").resize((size, size), Image.LANCZOS)


def board(file, title, rows, cols, size=520):
    """rows: [(number or None, label, [paths])]."""
    head, lab = 76, 40
    b = Image.new("RGB", (len(cols) * size, head + len(rows) * (size + lab)), BG)
    d = ImageDraw.Draw(b)
    d.text((20, 18), title, font=big, fill=FG)
    for r, (num, label, paths) in enumerate(rows):
        y = head + r * (size + lab)
        x = 16
        if num:
            d.ellipse((x, y + 2, x + 36, y + 38), fill=TAG)
            d.text((x + 8, y + 4), str(num), font=small, fill=BG)
            x += 50
        d.text((x, y + 7), label, font=small, fill=FG)
        for c, p in enumerate(paths):
            if os.path.exists(p):
                b.paste(load(p, size), (c * size, y + lab))
                if r == 0:
                    d.text((c * size + 12, y + lab + 8), cols[c], font=small, fill=(40, 30, 60))
    b.save(os.path.join(out, file))
    print(file, b.size)


for n, (name, _) in NAMES.items():
    for v in VIEWS:
        for env, fr in (("jour", "jour"), ("soir", "crepuscule")):
            p = os.path.join(src, f"v{n}_{v}_{env}.png")
            if os.path.exists(p):
                Image.open(p).save(os.path.join(img, f"{n}-{name}-{v}-{fr}.png"))
for env, fr, num in (("jour", "jour neutre", 1), ("soir", "crépuscule", 2)):
    board(f"planche-{num:02d}-variantes-{'jour' if env == 'jour' else 'crepuscule'}.png", f"Pompli v7 · {fr}",
          [(n, f"{name.capitalize()} : {txt}", [os.path.join(src, f"v{n}_{v}_{env}.png") for v in VIEWS])
           for n, (name, txt) in NAMES.items()], VIEWS)
board("planche-03-forme-nue.png", "Forme nue : argile et silhouette, sans puis avec bras",
      [(None, lab, [os.path.join(src, f"{k}_{v}_{s}-bras.png") for v in vs])
       for lab, k, s, vs in (("argile avec bras", "argile", "avec", ("face", "profil", "trois-quarts", "dos")),
                             ("silhouette sans bras", "silhouette", "sans", ("face", "profil", "dos")),
                             ("silhouette avec bras", "silhouette", "avec", ("face", "profil", "dos")))],
      VIEWS, 360)
board("planche-04-silhouettes-poil.png", "Silhouettes avec le poil : sans bras, puis avec",
      [(n, name.capitalize(), [os.path.join(src, f"v{n}_alpha_{s}-bras.png") for s in ("sans", "avec")])
       for n, (name, _) in NAMES.items()], ("sans bras", "avec bras"), 420)
board("planche-05-bouches.png", "Trois styles de bouche",
      [(None, "1 sourire · 2 rieuse · 3 chaton",
        [os.path.join(src, f"bouche_{k}.png") for k in ("sourire", "rieuse", "chaton")])],
      ("1", "2", "3"), 500)
with open(os.path.join(src, "groom.json")) as fh, open(os.path.join(out, "reglages.json"), "w") as g:
    json.dump(json.load(fh), g, indent=1)
