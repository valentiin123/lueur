#!/usr/bin/env python3
"""Compresses the texture arrays and impostors of out/ to ASTC with full mip
chains, using the encoder and the block layout of scripts/cook_village.py.

    python3 art/nature/cook_astc.py [--fast]

out/astc/<array>_<map>.astc: header <6I (width, height, layers, mips, block,
srgb), then every mip of layer 0, then of layer 1, ... Impostors: one file each.
"""

import json
import pathlib
import sys

from PIL import Image

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent / "scripts"))
from cook_village import astcenc, texture  # noqa: E402

OUT = HERE / "out"
MAPS = {"albedo": (6, True), "normal": (5, False), "orm": (6, False)}


def main():
    catalog = json.loads((OUT / "catalog.json").read_text())
    tool, preset = astcenc(), "-fastest" if "--fast" in sys.argv else "-medium"
    folder = OUT / "astc"
    folder.mkdir(exist_ok=True)

    def write(name, files, kind, coverage):
        block, srgb = MAPS[kind]
        images = [Image.open(OUT / f) for f in files]
        (folder / f"{name}.astc").write_bytes(texture(tool, images, block, srgb, preset, coverage))

    for array, layers in catalog["arrays"].items():
        for kind in MAPS:
            write(f"{array}_{kind}", [x[kind] for x in layers], kind, kind == "albedo" and array.startswith("cutout"))
    for name, entry in catalog["kit"].items():
        if "impostor" in entry:
            for kind in ("albedo", "normal"):
                write(f"impostor_{name}_{kind}", [entry["impostor"][kind]], kind, kind == "albedo")
    print(f"{sum(f.stat().st_size for f in folder.iterdir()) / 1e6:.1f} MB of ASTC in {folder}")


if __name__ == "__main__":
    main()
