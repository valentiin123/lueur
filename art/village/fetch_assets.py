#!/usr/bin/env python3
"""Fetches the CC0 textures of the village, then builds its textures and meshes.

    python3 art/village/fetch_assets.py          (Python 3, numpy, Pillow)
    python3 art/village/fetch_assets.py --update (rewrites the checksum lock)

Everything lands in art/village/out/ (not versioned). Downloads are kept in
art/village/.cache/ and checked against the SHA-256 in assets.lock.json.
Licences: CC0 1.0, https://polyhaven.com/license and
https://docs.ambientcg.com/license/
"""

import hashlib
import json
import math
import pathlib
import random
import subprocess
import sys
import urllib.request
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "out" / "textures"
CACHE = HERE / ".cache"
LOCK = HERE / "assets.lock.json"

# Order = layer in the texture array (see mesh.py). None = plain white.
LAYERS = [
    "painted_plaster_wall", "sandstone_cracks", "cobblestone_floor_08", "clay_plaster",
    "weathered_brown_planks", "red_brick_03", "rough_linen", "rusty_metal_02",
    "brown_mud_leaves_01", "stone_tiles_02", "bark_brown_02", "stone_wall", None,
]
# Layers 13 to 15 are painted by script: meadow grass, thatch, moss.
ATLASES = ["LeafSet014", "LeafSet023", "LeafSet024"]
TILE = 512


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": "noolume-assets/1.0"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=180) as r:
                return r.read()
        except OSError:
            if attempt == 3:
                raise


def source_list():
    files = {}
    for asset in LAYERS:
        if asset is None:
            continue
        data = json.loads(fetch(f"https://api.polyhaven.com/files/{asset}"))
        for key in ("Diffuse", "nor_gl", "arm"):  # arm: occlusion, roughness, metal
            entry = data.get(key) or data["diff" if key == "Diffuse" else key]
            files[f"{asset}/{key}.jpg"] = entry["1k"]["jpg"]["url"]
    for asset in ATLASES:
        files[f"{asset}.zip"] = f"https://ambientcg.com/get?file={asset}_1K-JPG.zip"
    return files


def download(update):
    lock = {} if update else json.loads(LOCK.read_text())
    wanted = source_list() if update else {name: e["url"] for name, e in lock.items()}
    result = {}
    for name, url in wanted.items():
        path = CACHE / name
        expected = None if update else lock[name]["sha256"]
        data = path.read_bytes() if path.exists() else None
        if data is None or (expected and hashlib.sha256(data).hexdigest() != expected):
            path.parent.mkdir(parents=True, exist_ok=True)
            data = fetch(url)
            path.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        if expected and digest != expected:
            raise SystemExit(f"checksum mismatch for {name}: {digest} != {expected}")
        result[name] = {"url": url, "sha256": digest, "bytes": len(data)}
    if update:
        LOCK.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")


def painted(kind):
    """A tileable height picture: short grass strokes, straw, or moss cushions."""
    import numpy as np
    from PIL import Image, ImageDraw

    rng = random.Random(kind * 31)
    image = Image.new("L", (TILE * 2, TILE * 2), 90)
    draw = ImageDraw.Draw(image)
    count, length, width = {1: (5200, (10, 34), 4), 2: (4200, (50, 130), 5), 3: (7000, (2, 7), 7)}[kind]
    for i in range(count):
        x, y = rng.uniform(0, TILE), rng.uniform(0, TILE)
        a = rng.uniform(-1.1, 1.1) if kind == 1 else rng.gauss(0, 0.13) if kind == 2 else rng.uniform(0, math.tau)
        n = rng.uniform(*length)
        dx, dy = math.sin(a) * n, math.cos(a) * n
        shade = int(rng.uniform(50, 210) * 0.5 + 100 * i / count + 30)
        for ox in (0, TILE):  # drawn four times so that the picture tiles
            for oy in (0, TILE):
                draw.line([(x + ox, y + oy), (x + ox + dx, y + oy + dy)], fill=shade, width=width)
    return np.asarray(image.crop((TILE // 2, TILE // 2, TILE * 3 // 2, TILE * 3 // 2)), float)


def single_leaf():
    """One white leaf with a midrib and side veins, stem at the bottom: the
    shape of every modelled leaf and petal, tinted by vertex colour."""
    from PIL import Image, ImageDraw

    card = Image.new("RGBA", (TILE * 2, TILE * 2))
    draw = ImageDraw.Draw(card)
    right, left = [], []
    for k in range(41):
        t = k / 40
        half = 430 * math.sin(math.pi * t ** 0.75) ** 0.8 * (1 - 0.25 * t)
        y = 1000 - 980 * t
        right.append((512 + half, y))
        left.append((512 - half, y))
    draw.polygon(right + left[::-1], fill=(232, 232, 232, 255))
    draw.polygon(right + [(512, 20), (512, 1000)], fill=(252, 252, 252, 255))
    draw.line([(512, 1022), (512, 90)], fill=(178, 178, 178, 255), width=30)
    for y in (800, 610, 430, 270):
        for s in (-1, 1):
            draw.line([(512, y), (512 + s * 270, y - 170)], fill=(198, 198, 198, 255), width=18)
    return card.resize((TILE, TILE), Image.LANCZOS)


def texture_sheets():
    """Two 4x4 sheets that the engine slices into texture arrays. Albedos are brought
    to the same mean brightness and partly greyed: vertex colours give the hue."""
    import numpy as np
    from PIL import Image

    albedo = Image.new("RGB", (TILE * 4, TILE * 4), (186, 186, 186))
    normal = Image.new("RGB", (TILE * 4, TILE * 4), (128, 128, 255))
    orm = Image.new("RGB", (TILE * 4, TILE * 4), (255, 200, 0))
    for i, asset in enumerate(LAYERS):
        if asset is None:
            continue
        at = (i % 4 * TILE, i // 4 * TILE)
        a = np.asarray(Image.open(CACHE / asset / "Diffuse.jpg").convert("RGB").resize((TILE, TILE), Image.LANCZOS),
                       float)
        lum = a @ [0.3, 0.59, 0.11]
        a = a * 0.45 + lum[:, :, None] * 0.55
        a = 186 + (a - a.reshape(-1, 3).mean(0).mean()) * (186 / max(lum.mean(), 1)) * 0.95
        albedo.paste(Image.fromarray(np.clip(a, 0, 255).astype(np.uint8)), at)
        normal.paste(Image.open(CACHE / asset / "nor_gl.jpg").convert("RGB").resize((TILE, TILE), Image.LANCZOS), at)
        orm.paste(Image.open(CACHE / asset / "arm.jpg").convert("RGB").resize((TILE, TILE), Image.LANCZOS), at)
    for i, (name, height) in enumerate((("grass", painted(1)), ("thatch", painted(2)), ("moss", painted(3))), 13):
        at = (i % 4 * TILE, i // 4 * TILE)
        a = np.clip(186 + (height - height.mean()) / max(height.std(), 1e-6) * (13 if name == "grass" else 30), 0, 255)
        albedo.paste(Image.fromarray(a.astype(np.uint8)).convert("RGB"), at)
        gy, gx = np.gradient(height / max(height.std(), 1e-6))
        n = np.dstack([-gx * 0.35, gy * 0.35, np.ones_like(gx)])
        n /= np.linalg.norm(n, axis=2, keepdims=True)
        normal.paste(Image.fromarray(((n * 0.5 + 0.5) * 255).astype(np.uint8)), at)
    for i, (height, rough) in enumerate(((painted(1), 0.86), (painted(2), 0.8), (painted(3), 0.93)), 13):
        d = (height - height.mean()) / max(height.std(), 1e-6)
        ao = np.clip(232 + d * 26, 120, 255)
        r = np.clip(rough * 255 - d * 9, 0, 255)
        orm.paste(Image.fromarray(np.dstack([ao, r, np.zeros_like(r)]).astype(np.uint8)), (i % 4 * TILE, i // 4 * TILE))
    orm.save(OUT / "orm.png")
    albedo.save(OUT / "albedo.png")
    normal.save(OUT / "normal.png")


# ---- foliage and cloth atlas ------------------------------------------------

def leaf_sprites(atlas):
    """Single leaves cut out of an ambientCG atlas, stem down."""
    from PIL import Image

    with zipfile.ZipFile(CACHE / f"{atlas}.zip") as z:
        color = Image.open(z.open(f"{atlas}_1K-JPG_Color.jpg")).convert("RGBA")
        alpha = Image.open(z.open(f"{atlas}_1K-JPG_Opacity.jpg")).convert("L")
    color.putalpha(alpha)
    px = alpha.resize((256, 256)).load()
    seen, sprites = set(), []
    scale = color.width / 256
    for y in range(256):
        for x in range(256):
            if px[x, y] < 128 or (x, y) in seen:
                continue
            stack, box, count = [(x, y)], [x, y, x, y], 0
            seen.add((x, y))
            while stack:
                cx, cy = stack.pop()
                count += 1
                box = [min(box[0], cx), min(box[1], cy), max(box[2], cx), max(box[3], cy)]
                for n in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= n[0] < 256 and 0 <= n[1] < 256 and n not in seen and px[n] >= 128:
                        seen.add(n)
                        stack.append(n)
            if count > 250:
                s = color.crop((int(box[0] * scale), int(box[1] * scale), int((box[2] + 1) * scale),
                                int((box[3] + 1) * scale)))
                sprites.append(s.rotate(90, expand=True) if s.width > s.height * 1.15 else s)
    if not sprites:
        raise SystemExit(f"no leaf found in {atlas}")
    return sprites


def paste_leaf(card, leaf, x, y, height, angle, shade):
    from PIL import Image, ImageEnhance

    leaf = leaf.resize((max(1, int(leaf.width * height / leaf.height)), int(height)), Image.LANCZOS)
    a = leaf.getchannel("A")
    leaf = ImageEnhance.Brightness(leaf.convert("RGB")).enhance(shade).convert("RGBA")
    leaf.putalpha(a)
    leaf = leaf.rotate(angle, expand=True, resample=Image.BICUBIC)
    card.alpha_composite(leaf, (int(x - leaf.width / 2), int(y - leaf.height / 2)))


def cluster(sprites, seed, count, size, radius=(195, 195), centre=(256, 256)):
    from PIL import Image, ImageDraw

    rng = random.Random(seed)
    card = Image.new("RGBA", (TILE, TILE))
    draw = ImageDraw.Draw(card)
    draw.line([(256, 510), (252, 360), (258, 220)], fill=(96, 78, 52, 255), width=10)
    for i in range(count):
        t = i / count
        a, r = rng.uniform(0, math.tau), math.sqrt(rng.random())
        x, y = centre[0] + math.cos(a) * r * radius[0], centre[1] + math.sin(a) * r * radius[1]
        lean = math.degrees(math.atan2(x - 256, 360 - y))
        paste_leaf(card, rng.choice(sprites), x, y, rng.uniform(*size), -lean + rng.uniform(-40, 40),
                   0.75 + 0.55 * t + rng.uniform(-0.08, 0.1))
    return card


def blades(seed):
    from PIL import Image, ImageDraw

    rng = random.Random(seed)
    card = Image.new("RGBA", (TILE * 2, TILE * 2))
    draw = ImageDraw.Draw(card)
    for i in range(52):
        x = rng.uniform(150, 874)
        lean = (x - 512) * rng.uniform(0.25, 0.8) + rng.uniform(-90, 90)
        h = rng.uniform(380, 980) * (1 - abs(x - 512) / 900)
        w = rng.uniform(22, 40)
        g = rng.uniform(0.7, 1.15)
        colour = (int(128 * g), int(170 * g), int(72 * g), 255)
        pts_l, pts_r = [], []
        for k in range(9):
            t = k / 8
            px, py = x + lean * t * t, 1022 - h * t
            half = w / 2 * (1 - t ** 1.5)
            pts_l.append((px - half, py))
            pts_r.append((px + half, py))
        draw.polygon(pts_l + pts_r[::-1], fill=colour)
    return card.resize((TILE, TILE), Image.LANCZOS)


def flowers(seed, petal, heart, leaf):
    from PIL import Image, ImageDraw

    rng = random.Random(seed)
    card = Image.new("RGBA", (TILE * 2, TILE * 2))
    for i in range(46):  # a low mound of leaves
        paste_leaf(card, rng.choice(leaf), rng.gauss(512, 140), rng.uniform(720, 940), rng.uniform(150, 260),
                   rng.uniform(-70, 70), rng.uniform(0.8, 1.25))
    draw = ImageDraw.Draw(card)
    heads = [(rng.uniform(200, 824), rng.uniform(220, 720)) for _ in range(11)]
    for x, y in sorted(heads, key=lambda h: h[1]):
        draw.line([(512 + (x - 512) * 0.3, 980), (x, y)], fill=(92, 130, 56, 255), width=14)
        r = rng.uniform(62, 98)
        turn = rng.uniform(0, math.tau)
        shade = rng.uniform(0.9, 1.05)
        for k in range(5):
            a = turn + k * math.tau / 5
            cx, cy = x + math.cos(a) * r * 0.55, y + math.sin(a) * r * 0.5
            tone = shade * (0.93 + 0.07 * (k % 2))
            colour = tuple(min(255, int(c * tone)) for c in petal) + (255,)
            draw.ellipse([cx - r * 0.52, cy - r * 0.47, cx + r * 0.52, cy + r * 0.47], fill=colour)
        draw.ellipse([x - r * 0.3, y - r * 0.28, x + r * 0.3, y + r * 0.28], fill=heart + (255,))
    return card.resize((TILE, TILE), Image.LANCZOS)


def hanging(sprites, seed):
    from PIL import Image, ImageDraw

    rng = random.Random(seed)
    card = Image.new("RGBA", (TILE, TILE))
    draw = ImageDraw.Draw(card)
    for strand, (x0, length) in enumerate(((140, 380), (270, 500), (390, 300))):
        pts = [(x0 + math.sin(t * 5 + strand) * 28, t * length) for t in [k / 20 for k in range(21)]]
        draw.line(pts, fill=(90, 106, 54, 255), width=6)
        for x, y in pts[1:]:
            for side in (-1, 1):
                paste_leaf(card, rng.choice(sprites), x + side * rng.uniform(10, 34), y, rng.uniform(40, 68),
                           side * rng.uniform(95, 150), rng.uniform(0.85, 1.25))
    return card


def cloth(shape):
    """Woven white cloth cut to a garment; `shape` is a list of polygons."""
    import numpy as np
    from PIL import Image, ImageDraw

    weave = Image.open(CACHE / "rough_linen" / "Diffuse.jpg").convert("L").resize((TILE, TILE))
    w = np.asarray(weave, float)
    w = np.clip(232 + (w - w.mean()) * 1.1, 0, 255)
    # Folds.
    x = np.linspace(0, 1, TILE)
    w = w * (0.93 + 0.07 * np.sin(x * 23 + np.sin(x * 7) * 2))[None, :]
    mask = Image.new("L", (TILE, TILE), 0 if shape else 255)
    draw = ImageDraw.Draw(mask)
    for polygon in shape or []:
        draw.polygon(polygon, fill=255)
    image = Image.fromarray(np.clip(w, 0, 255).astype(np.uint8)).convert("RGBA")
    image.putalpha(mask)
    return image


def bleed(img):
    """Spreads colours under transparent pixels so that mipmaps keep no halo."""
    from PIL import Image

    out = Image.new("RGBA", img.size, (120, 145, 80, 255))
    for radius in (64, 24, 8, 2):
        small = img.resize((img.width // radius, img.height // radius), Image.BOX)
        r, g, b, a = small.resize(img.size, Image.BILINEAR).split()
        out.alpha_composite(Image.merge("RGBA", (r, g, b, a.point(lambda v: 255 if v > 2 else 0))))
    out.alpha_composite(img)
    out.putalpha(img.getchannel("A"))
    return out


def foliage_atlas():
    from PIL import Image

    oak, small, birch = (leaf_sprites(a) for a in ATLASES)
    cells = {
        0: cluster(small, 1, 38, (125, 185), (170, 180)),
        1: cluster(birch, 2, 95, (80, 130)),
        2: cluster(small, 3, 130, (80, 125), (210, 180), (256, 300)),
        3: blades(4),
        4: flowers(5, (244, 140, 168), (252, 214, 92), small),
        5: flowers(6, (252, 246, 232), (245, 184, 62), small),
        6: flowers(7, (250, 208, 76), (222, 122, 52), small),
        7: flowers(8, (182, 156, 232), (250, 224, 130), small),
        8: single_leaf(),
        9: Image.new("RGBA", (TILE, TILE), (255, 255, 255, 255)),  # solid: modelled leaves and petals
        10: hanging(birch, 9),
        11: cloth(None),
        12: cloth([[(150, 8), (362, 8), (500, 130), (440, 210), (380, 165), (390, 470), (122, 470), (132, 165),
                    (72, 210), (12, 130)]]),
        13: cloth([[(120, 8), (392, 8), (420, 500), (290, 500), (256, 180), (222, 500), (92, 500)]]),
        14: cloth([[(160, 8), (330, 8), (330, 300), (440, 390), (400, 500), (300, 490), (160, 340)]]),
    }
    atlas = Image.new("RGBA", (TILE * 4, TILE * 4))
    for i, card in cells.items():
        atlas.paste(bleed(card), (i % 4 * TILE, i // 4 * TILE))
    atlas.save(OUT / "foliage.png")


def main():
    download("--update" in sys.argv)
    OUT.mkdir(parents=True, exist_ok=True)
    texture_sheets()
    foliage_atlas()
    subprocess.run([sys.executable, str(HERE / "build.py")], check=True)


if __name__ == "__main__":
    main()
