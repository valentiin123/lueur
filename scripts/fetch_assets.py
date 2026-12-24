#!/usr/bin/env python3
"""Download the CC0 world assets into game/assets/world/ (not versioned).

Every download is checked against the SHA-256 in scripts/assets.lock.json.
`--update` rebuilds the lock from the sources after the list below changes.
Needs Python 3 and Pillow. See docs/tech/assets.md.
"""

import hashlib
import json
import math
import pathlib
import random
import sys
import urllib.request
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "game" / "assets" / "world"
LOCK = ROOT / "scripts" / "assets.lock.json"
CACHE = ROOT / "build" / "asset-cache"

# Poly Haven ground and bark textures: id -> local name.
TEXTURES = {
    "sparse_grass": "meadow",
    "brown_mud_leaves_01": "forest",
    "rock_face_03": "rock",
    "coast_sand_01": "sand",
    "snow_02": "snow",
    "bark_brown_02": "bark_oak",
    "pine_bark": "bark_pine",
}
# Poly Haven models (glTF, 1k textures).
MODELS = ["rock_09", "rock_07", "namaqualand_boulder_03", "fern_02"]
# ambientCG leaf atlases.
ATLASES = ["LeafSet014", "LeafSet024", "LeafSet019", "LeafSet023"]


def request(url):
    return urllib.request.Request(url, headers={"User-Agent": "noolume-assets/1.0"})


def get_json(url):
    with urllib.request.urlopen(request(url), timeout=60) as r:
        return json.load(r)


def source_list():
    """(url, cache name) pairs, resolved from the providers' APIs."""
    files = []
    for asset in TEXTURES:
        data = get_json(f"https://api.polyhaven.com/files/{asset}")
        for key in ("Diffuse", "nor_gl"):
            url = data[key]["1k"]["jpg"]["url"]
            files.append((url, f"tex/{asset}/{key}.jpg"))
    for asset in MODELS:
        g = get_json(f"https://api.polyhaven.com/files/{asset}")["gltf"]["1k"]["gltf"]
        files.append((g["url"], f"models/{asset}/{asset}.gltf"))
        for name, info in g["include"].items():
            files.append((info["url"], f"models/{asset}/{name}"))
    fern = get_json("https://api.polyhaven.com/files/fern_02")
    for key in ("Diffuse", "Alpha"):
        files.append((fern[key]["1k"]["jpg"]["url"], f"fern/{key}.jpg"))
    for asset in ATLASES:
        files.append((f"https://ambientcg.com/get?file={asset}_1K-JPG.zip", f"atlas/{asset}.zip"))
    return files


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def download(url, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(path.suffix + ".part")
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request(url), timeout=180) as r, open(part, "wb") as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk)
            part.replace(path)
            return
        except OSError:
            if attempt == 3:
                raise


def leaf_sprites(atlas):
    """Cut the single leaves out of an ambientCG atlas, stem down."""
    from PIL import Image

    with zipfile.ZipFile(CACHE / "atlas" / f"{atlas}.zip") as z:
        color = Image.open(z.open(f"{atlas}_1K-JPG_Color.jpg")).convert("RGB")
        alpha = Image.open(z.open(f"{atlas}_1K-JPG_Opacity.jpg")).convert("L")
    rgba = color.convert("RGBA")
    rgba.putalpha(alpha)
    small = alpha.resize((256, 256))
    px = small.load()
    seen = set()
    boxes = []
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
                for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
                    if 0 <= nx < 256 and 0 <= ny < 256 and (nx, ny) not in seen and px[nx, ny] >= 128:
                        seen.add((nx, ny))
                        stack.append((nx, ny))
            if count > 250:
                boxes.append(box)
    scale = rgba.width / 256
    sprites = []
    for b in boxes:
        sprite = rgba.crop((int(b[0] * scale), int(b[1] * scale), int((b[2] + 1) * scale), int((b[3] + 1) * scale)))
        if sprite.width > sprite.height * 1.15:
            sprite = sprite.rotate(90, expand=True)
        sprites.append(sprite)
    return sprites


def cluster(sprites, seed, needle):
    """A twig with many leaves: the card that tree crowns are made of."""
    from PIL import Image, ImageDraw, ImageEnhance

    rng = random.Random(seed)
    size = 512
    card = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(card)
    twig = (78, 58, 42, 255)
    draw.line([(256, 508), (250, 300), (262, 90)], fill=twig, width=9)
    count = 70 if needle else 120
    for i in range(count):
        t = i / count
        angle = rng.uniform(0, math.tau)
        radius = math.sqrt(rng.random())
        x = 256 + math.cos(angle) * radius * 190
        y = 235 + math.sin(angle) * radius * 195
        if i % 6 == 0:
            draw.line([(254, min(470, y + 70)), (x, y)], fill=twig, width=3)
        leaf = rng.choice(sprites)
        h = int(rng.uniform(95, 150) if needle else rng.uniform(62, 98))
        leaf = leaf.resize((max(1, int(leaf.width * h / leaf.height)), h), Image.LANCZOS)
        # Inner and early leaves are darker: cheap self shadowing.
        shade = 0.55 + 0.45 * t + rng.uniform(-0.08, 0.12)
        a = leaf.getchannel("A")
        leaf = ImageEnhance.Brightness(leaf.convert("RGB")).enhance(shade).convert("RGBA")
        leaf.putalpha(a)
        lean = math.degrees(math.atan2(x - 256, 330 - y))
        leaf = leaf.rotate(-lean + rng.uniform(-35, 35), expand=True, resample=Image.BICUBIC)
        card.alpha_composite(leaf, (int(x - leaf.width / 2), int(y - leaf.height / 2)))
    return bleed(card)


def bleed(img):
    """Spread leaf colours under transparent pixels so mipmaps keep no dark halo."""
    from PIL import Image

    out = img.copy()
    for radius in (64, 24, 8, 2):
        small = img.resize((max(1, img.width // radius), max(1, img.height // radius)), Image.BOX)
        layer = small.resize(img.size, Image.BILINEAR)
        r, g, b, a = layer.split()
        a = a.point(lambda v: 255 if v > 2 else 0)
        layer = Image.merge("RGBA", (r, g, b, a))
        if radius == 64:
            base = Image.new("RGBA", img.size, (90, 110, 50, 255))
            base.alpha_composite(layer)
            out = base
        else:
            out.alpha_composite(layer)
    out.alpha_composite(img)
    out.putalpha(img.getchannel("A"))
    return out


def build():
    from PIL import Image

    OUT.mkdir(parents=True, exist_ok=True)
    for asset, name in TEXTURES.items():
        for key, suffix in (("Diffuse", "albedo"), ("nor_gl", "normal")):
            (OUT / f"{name}_{suffix}.jpg").write_bytes((CACHE / "tex" / asset / f"{key}.jpg").read_bytes())
    for asset in MODELS:
        for src in (CACHE / "models" / asset).rglob("*"):
            if src.is_file() and src.suffix != ".part":
                dst = OUT / "models" / asset / src.relative_to(CACHE / "models" / asset)
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(src.read_bytes())
    oak = leaf_sprites("LeafSet014")
    birch = leaf_sprites("LeafSet024")
    needle = leaf_sprites("LeafSet019")
    bush = leaf_sprites("LeafSet023")
    for name, sprites, seed, is_needle in (
        ("leaves_oak", oak, 1, False),
        ("leaves_birch", birch, 2, False),
        ("leaves_pine", needle, 3, True),
        ("leaves_bush", bush, 4, False),
    ):
        if not sprites:
            raise SystemExit(f"no leaf found for {name}")
        card = cluster(sprites, seed, is_needle).resize((512, 512), Image.LANCZOS)
        card.save(OUT / f"{name}.png")
    fern = Image.open(CACHE / "fern" / "Diffuse.jpg").convert("RGBA")
    fern.putalpha(Image.open(CACHE / "fern" / "Alpha.jpg").convert("L"))
    bleed(fern).save(OUT / "fern.png")
    for image in [*OUT.rglob("*.jpg"), *OUT.rglob("*.png")]:
        import_settings(image)


def import_settings(image):
    """GPU compression and mipmaps: a headless import never detects 3D use."""
    path = image.with_name(image.name + ".import")
    if path.exists():
        return
    normal = 1 if "_normal" in image.name or "_nor_" in image.name else 2
    path.write_text(
        '[remap]\n\nimporter="texture"\ntype="CompressedTexture2D"\n\n[params]\n\n'
        f"compress/mode=2\ncompress/normal_map={normal}\nmipmaps/generate=true\ndetect_3d/compress_to=0\n"
    )


def main():
    update = "--update" in sys.argv
    lock = {} if update else json.loads(LOCK.read_text())
    if update:
        entries = source_list()
    else:
        entries = [(e["url"], name) for name, e in lock.items()]
    result = {}
    for url, name in entries:
        path = CACHE / name
        expected = None if update else lock[name]["sha256"]
        if not path.exists() or (expected and sha256(path) != expected):
            download(url, path)
        digest = sha256(path)
        if expected and digest != expected:
            raise SystemExit(f"checksum mismatch for {name}: {digest} != {expected}")
        result[name] = {"url": url, "sha256": digest, "bytes": path.stat().st_size}
    if update:
        LOCK.write_text(json.dumps(result, indent=1, sort_keys=True) + "\n")
    build()
    total = sum(e["bytes"] for e in result.values())
    print(f"{len(result)} files verified, {total / 1e6:.1f} MB, assets in {OUT}")


if __name__ == "__main__":
    main()
