"""Boards of Pompli v8 (PIL only).   python3 pompli_v9_boards.py RENDER_DIR OUT_DIR"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

src, out = sys.argv[1], sys.argv[2]
os.makedirs(os.path.join(out, "images"), exist_ok=True)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
big, small = ImageFont.truetype(FONT, 34), ImageFont.truetype(FONT, 22)
BG, FG = (22, 26, 44), (240, 238, 232)
VIEWS = ("face", "profil", "trois-quarts", "dos")
NAMES = {1: "1 · bras pilule aplatie", 2: "2 · bras pilule plus ronde"}
REACT = dict(joie="joie", rire="rire", surprise="surprise", triste="tristesse", sommeil="sommeil",
             effort="effort", peur="peur", curiosite="curiosité", fierte="fierté", gene="gêne")


def load(p, size):
    im = Image.open(p)
    if im.mode == "RGBA":
        bg = Image.new("RGBA", im.size, (246, 244, 240, 255))
        bg.alpha_composite(im)
        im = bg
    return im.convert("RGB").resize((size, size), Image.LANCZOS)


def board(file, title, rows, size=500):
    """rows: [(label, [(caption, path)])]."""
    head, lab = 76, 40
    cols = max(len(r[1]) for r in rows)
    b = Image.new("RGB", (cols * size, head + len(rows) * (size + lab)), BG)
    d = ImageDraw.Draw(b)
    d.text((20, 18), title, font=big, fill=FG)
    for r, (label, cells) in enumerate(rows):
        y = head + r * (size + lab)
        d.text((16, y + 7), label, font=small, fill=FG)
        for c, (cap, p) in enumerate(cells):
            if os.path.exists(p):
                b.paste(load(p, size), (c * size, y + lab))
                d.text((c * size + 12, y + lab + 8), cap, font=small, fill=(255, 190, 90))
    b.save(os.path.join(out, file))
    print(file, b.size)


def j(n):
    return os.path.join(src, n)


for env, fr, num in (("jour", "jour", 1), ("soir", "crépuscule", 2)):
    board(f"planche-{num:02d}-{'jour' if env == 'jour' else 'crepuscule'}.png", f"Pompli v8 · {fr}",
          [(NAMES[n], [(v, j(f"v{n}_{v}_{env}.png")) for v in VIEWS]) for n in NAMES])
    for n in NAMES:
        for v in VIEWS:
            p = j(f"v{n}_{v}_{env}.png")
            if os.path.exists(p):
                Image.open(p).save(os.path.join(out, "images", f"v{n}-{v}-{'jour' if env == 'jour' else 'crepuscule'}.png"))
board("planche-03-forme-nue.png", "Forme nue (argile et silhouette)",
      [(lab, [(v, j(f"{k}_{v}_{s}-bras.png")) for v in vs])
       for lab, k, s, vs in (("argile avec bras", "argile", "avec", VIEWS[:3]),
                             ("argile sans bras", "argile", "sans", VIEWS[:3]),
                             ("silhouette avec bras", "silhouette", "avec", ("face", "profil", "dos")))], 420)
keys = list(REACT)
board("planche-04-reactions.png", "Réactions (crépuscule)",
      [("", [(REACT[k], j(f"reaction_{k}.png")) for k in keys[i:i + 5]]) for i in (0, 5)], 480)
board("planche-90-apercu-iphone.png", "Aperçu « iPhone » (sous 80 000 triangles) · en bas : référence",
      [("aperçu temps réel simulé", [(f"{v} {e}", j(f"v1_{v}_{e}_iphone.png")) for e in ("jour", "soir") for v in ("face", "trois-quarts")]),
       ("référence Blender", [(f"{v} {e}", j(f"v1_{v}_{e}.png")) for e in ("jour", "soir") for v in ("face", "trois-quarts")])], 480)
for f in ("groom.json", "iphone_triangles.json"):
    if os.path.exists(j(f)):
        with open(j(f)) as a, open(os.path.join(out, f), "w") as b_:
            json.dump(json.load(a), b_, indent=1)
