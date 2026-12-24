#!/usr/bin/env python3
"""Assemble the v5 boards.  pompli_v5_boards.py CONCEPT_DIR PHONE_DIR OUT_DIR [BEST=1,2]"""
import os
import re
import sys
import unicodedata

from PIL import Image, ImageDraw, ImageFont

con, pho, out = sys.argv[1:4]
F = "/usr/share/fonts/truetype/dejavu/"
BG, INK, SUB, BADGE = (28, 30, 44), (248, 247, 252), (182, 184, 208), (245, 185, 66)
VIEWS = [("face", "face"), ("profil", "profil"), ("trois-quarts", "3/4"), ("dos", "dos")]
PHONE = [int(x) for x in (sys.argv[4] if len(sys.argv) > 4 else "1,2").split(",")]


def font(n, bold=False):
    return ImageFont.truetype(F + ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"), n)


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def load(i, view, phone=False, label=""):
    path = os.path.join(pho if phone else con, f"{'m' if phone else 'c'}{i:02d}_{view}.png")
    im = Image.open(path).convert("RGB")
    text = ("aperçu iPhone (simulé)" if phone else "concept") + (f" · {label}" if label else "")
    d, f = ImageDraw.Draw(im), font(28, True)
    y = im.height - 70
    d.rounded_rectangle((14, y, 36 + d.textlength(text, font=f), y + 46), 10,
                        fill=(196, 92, 40) if phone else (52, 56, 96))
    d.text((25, y + 7), text, font=f, fill=INK)
    return im


def badge(d, x, y, n, size):
    d.rounded_rectangle((x, y, x + size * 1.3, y + size), size // 5, fill=BADGE)
    d.text((x + size * 0.65, y + size / 2), str(n), font=font(int(size * 0.65), True), fill=BG, anchor="mm")


rows = [line.rstrip("\n").split("\t") for line in open(os.path.join(con, "variants.tsv"), encoding="utf-8")]
os.makedirs(os.path.join(out, "images"), exist_ok=True)
S = load(1, "face").width

for num, name, note in rows:
    i = int(num)
    board = Image.new("RGB", (2 * S, 140 + 2 * S), BG)
    d = ImageDraw.Draw(board)
    badge(d, 24, 22, i, 96)
    d.text((180, 28), name, font=font(48, True), fill=INK)
    d.text((180, 88), note, font=font(27), fill=SUB)
    for k, (view, label) in enumerate(VIEWS):
        im = load(i, view, label=label)
        im.save(os.path.join(out, "images", f"{i:02d}-{slug(name)}-{view}-concept.png"), optimize=True)
        board.paste(im, ((k % 2) * S, 140 + (k // 2) * S))
    board.save(os.path.join(out, f"planche-{i:02d}-{slug(name)}.png"), optimize=True)

# numbered overview: the four views of the four, same camera
W = 560
board = Image.new("RGB", (4 * W, 110 + len(rows) * (W + 74)), BG)
d = ImageDraw.Draw(board)
d.text((24, 26), "Pompli v5 · quatre variantes · concept", font=font(46, True), fill=INK)
for k, (num, name, note) in enumerate(rows):
    y = 110 + k * (W + 74)
    badge(d, 14, y + 6, num, 58)
    d.text((106, y + 16), f"{name} : {note}", font=font(32, True), fill=INK)
    for j, (view, _) in enumerate(VIEWS):
        src = os.path.join(con, f"c{int(num):02d}_{view}.png")
        board.paste(Image.open(src).convert("RGB").resize((W, W), Image.LANCZOS), (j * W, y + 74))
board.save(os.path.join(out, "planche-00-les-quatre.png"), optimize=True)

board = Image.new("RGB", (4 * S, 150 + len(PHONE) * (2 * S + 80)), BG)
d = ImageDraw.Draw(board)
d.text((24, 26), "Concept (en haut) et aperçu iPhone (en bas)", font=font(56, True), fill=INK)
d.text((24, 100), "Aperçu simulé dans Blender avec des mèches en cartes : rien n'est mesuré sur un iPhone.",
       font=font(32), fill=SUB)
for r, i in enumerate(PHONE):
    y = 150 + r * (2 * S + 80)
    d.text((24, y + 14), f"{i} · {rows[i - 1][1]}", font=font(48, True), fill=BADGE)
    for k, (view, label) in enumerate(VIEWS):
        board.paste(load(i, view, label=label), (k * S, y + 80))
        im = load(i, view, True, label)
        im.save(os.path.join(out, "images", f"{i:02d}-{slug(rows[i - 1][1])}-{view}-apercu-iphone.png"), optimize=True)
        board.paste(im, (k * S, y + 80 + S))
board.save(os.path.join(out, "planche-90-apercu-iphone.png"), optimize=True)
print("ok", len(rows))
