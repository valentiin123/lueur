"""Boards of Pompli v9, v8 beside v9 (PIL only).   python3 pompli_v9_boards.py RENDER_DIR V8_IMAGES_DIR OUT_DIR"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

src, old, out = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(os.path.join(out, "images"), exist_ok=True)
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
big, small = ImageFont.truetype(FONT, 34), ImageFont.truetype(FONT, 22)
BG, FG, HI = (22, 26, 44), (240, 238, 232), (255, 190, 90)


def board(file, title, cells, cols, size, split=False):
    """cells: [(caption, path)], filled row by row."""
    head = 76
    rows = (len(cells) + cols - 1) // cols
    b = Image.new("RGB", (cols * size, head + rows * size), BG)
    d = ImageDraw.Draw(b)
    d.text((20, 18), title, font=big, fill=FG)
    for i, (cap, p) in enumerate(cells):
        x, y = (i % cols) * size, head + (i // cols) * size
        b.paste(Image.open(p).convert("RGB").resize((size, size), Image.LANCZOS), (x, y))
        d.text((x + 12, y + 8), cap, font=small, fill=HI, stroke_width=2, stroke_fill=(0, 0, 0))
    if split:
        d.line([(b.width // 2, head), (b.width // 2, b.height)], fill=FG, width=4)
    b.save(os.path.join(out, file))
    print(file, b.size)


for env, fr, num in (("jour", "jour", 1), ("soir", "crepuscule", 2)):
    cells = []
    for v in ("face", "profil", "trois-quarts", "dos"):
        a, n = os.path.join(old, f"v2-{v}-{fr}.png"), os.path.join(src, f"v2_{v}_{env}.png")
        cells += [(f"v8 · {v}", a), (f"v9 · {v}", n)]
        Image.open(n).save(os.path.join(out, "images", f"v9-{v}-{fr}.png"))
    board(f"planche-{num:02d}-{fr}.png", f"Pompli v8 / v9 · {'jour' if env == 'jour' else 'crépuscule'}", cells, 4, 600, True)
REACT = dict(joie="joie", rire="rire", surprise="surprise", triste="tristesse", sommeil="sommeil",
             effort="effort", peur="peur", curiosite="curiosité", fierte="fierté", gene="gêne")
board("planche-04-reactions.png", "Pompli v9 · réactions (crépuscule)",
      [(n, os.path.join(src, f"reaction_{k}.png")) for k, n in REACT.items()], 5, 480)
