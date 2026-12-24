#!/usr/bin/env python3
"""Assemble the v3 boards from the renders.  compose.py CONCEPT_DIR PREVIEW_DIR OUT_DIR"""
import os, sys, unicodedata, re
from PIL import Image, ImageDraw, ImageFont
con, pre, out = sys.argv[1:4]
F = "/usr/share/fonts/truetype/dejavu/"
def font(n, b=False): return ImageFont.truetype(F + ("DejaVuSans-Bold.ttf" if b else "DejaVuSans.ttf"), n)
BG, INK, SUB, BADGE = (28, 30, 44), (248, 247, 252), (182, 184, 208), (245, 185, 66)
VIEWS = [("face", "face"), ("profil", "profil"), ("trois-quarts", "3/4"), ("dos", "dos")]
FAV = [int(x) for x in os.environ.get("FAV", "8,11,5").split(",")]
rows = [l.rstrip("\n").split("\t") for l in open(os.path.join(con, "variants.tsv"), encoding="utf-8")]
def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")
def tag(im, text, preview=False):
    d = ImageDraw.Draw(im); f = font(max(18, im.width // 38), True)
    w = d.textlength(text, font=f); h = f.size
    y = im.height - h - 26
    d.rounded_rectangle((14, y, 34 + w, y + h + 14), 10, fill=(196, 92, 40) if preview else (52, 56, 96))
    d.text((24, y + 5), text, font=f, fill=INK)
    return im
def load(i, view, preview=False):
    path = os.path.join(pre if preview else con, f"{'m' if preview else 'c'}{i:02d}_{view}.png")
    return Image.open(path).convert("RGB")
def title(canvas, num, name, note):
    d = ImageDraw.Draw(canvas)
    d.rounded_rectangle((24, 22, 150, 118), 18, fill=BADGE)
    d.text((87, 70), str(num), font=font(62, True), fill=BG, anchor="mm")
    d.text((180, 28), name, font=font(48, True), fill=INK)
    d.text((180, 88), note, font=font(27), fill=SUB)
os.makedirs(os.path.join(out, "images"), exist_ok=True)
for num, name, note in rows:
    i = int(num)
    board = Image.new("RGB", (2400, 140 + 2000), BG)
    title(board, i, name, note)
    for k, (v, lab) in enumerate(VIEWS):
        im = tag(load(i, v), f"concept · {lab}")
        im.save(os.path.join(out, "images", f"{i:02d}-{slug(name)}-{v}-concept.png"), optimize=True)
        board.paste(im, ((k % 2) * 1200, 140 + (k // 2) * 1000))
    board.save(os.path.join(out, f"planche-{i:02d}-{slug(name)}.png"), optimize=True)
def overview(view, fname, heading):
    W, H, cols = 600, 500, 4
    nr = (len(rows) + cols - 1) // cols
    board = Image.new("RGB", (W * cols, 110 + nr * (H + 62)), BG)
    d = ImageDraw.Draw(board)
    d.text((24, 26), heading, font=font(46, True), fill=INK)
    for k, (num, name, note) in enumerate(rows):
        x, y = (k % cols) * W, 110 + (k // cols) * (H + 62)
        board.paste(load(int(num), view).resize((W, H), Image.LANCZOS), (x, y))
        d.rounded_rectangle((x + 10, y + H + 8, x + 72, y + H + 54), 10, fill=BADGE)
        d.text((x + 41, y + H + 31), num, font=font(30, True), fill=BG, anchor="mm")
        d.text((x + 84, y + H + 14), name, font=font(28, True), fill=INK)
    board.save(os.path.join(out, fname), optimize=True)
overview("trois-quarts", "planche-00a-toutes-3-4.png", "Pompli v3 · les 14 versions · concept · 3/4")
overview("face", "planche-00b-toutes-face.png", "Pompli v3 · les 14 versions · concept · face")
overview("profil", "planche-00c-toutes-profil.png", "Pompli v3 · les 14 versions · concept · profil")
overview("dos", "planche-00d-toutes-dos.png", "Pompli v3 · les 14 versions · concept · dos")
have = [i for i in FAV if all(os.path.exists(os.path.join(pre, f"m{i:02d}_{v}.png")) for v, _ in VIEWS)]
if have:
    board = Image.new("RGB", (2400, 140 + len(have) * 1150), BG)
    d = ImageDraw.Draw(board)
    d.text((24, 26), "Trois favoris : concept à gauche, aperçu temps réel à droite", font=font(46, True), fill=INK)
    d.text((24, 88), "Aperçu simulé dans Blender (coques + cartes, ombrage simplifié) : non mesuré sur iPhone 13.", font=font(27), fill=SUB)
    for r, i in enumerate(have):
        num, name, note = rows[i - 1]
        y = 140 + r * 1150
        d.text((24, y + 30), f"{num} · {name}", font=font(48, True), fill=BADGE)
        board.paste(tag(load(i, "trois-quarts"), "concept"), (0, y + 110))
        board.paste(tag(load(i, "trois-quarts", True), "aperçu temps réel", True), (1200, y + 110))
        for v, lab in VIEWS:
            tag(load(i, v, True), f"aperçu temps réel · {lab}", True).save(
                os.path.join(out, "images", f"{i:02d}-{slug(name)}-{v}-apercu-temps-reel.png"), optimize=True)
    board.save(os.path.join(out, "planche-90-favoris-concept-vs-temps-reel.png"), optimize=True)
print("ok", len(rows), have)
