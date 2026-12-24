"""One close-up board per module: front and back three-quarter views of the
near level, on a plain floor, with the reference renderer.

    xvfb-run -a python3 art/village/board.py OUTDIR [module ...] [--lod=1] [--hour=day|dusk]

Build first. Also prints the triangle count of each module."""
import json
import math
import pathlib
import sys

import numpy as np
from PIL import Image, ImageDraw

import render
from mesh import SOIL, Mesh, linear, write_glb, bake


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = dict(a[2:].split("=") for a in sys.argv[1:] if a.startswith("--"))
    out, names = pathlib.Path(args[0]), args[1:]
    out.mkdir(parents=True, exist_ok=True)
    lod, hour = int(flags.get("lod", 0)), flags.get("hour", "day")
    scene = render.Scene()
    kit = scene.place["kit"]
    floor = Mesh()
    floor.quad((-30, -0.002, 30), (30, -0.002, 30), (30, -0.002, -30), (-30, -0.002, -30), SOIL, linear("#8d8478"))
    write_glb(render.OUT / "mesh" / "board_floor.glb", bake(floor, None, ()))
    scene.place["smoke"], scene.place["halos"] = [], []
    for name in names or sorted(kit):
        lods = kit[name]["lods"]
        parts = lods[min(lod, len(lods) - 1)]
        lo = np.min([p["min"] for p in parts.values()], axis=0)
        hi = np.max([p["max"] for p in parts.values()], axis=0)
        centre, radius = (lo + hi) / 2, float(np.linalg.norm(hi - lo)) / 2
        lift = max(0.0, -float(lo[1]))  # hanging or sunk pieces stay above the floor
        centre = centre + [0, lift, 0]
        items = [(kind, info, [[0, lift, 0, 0, 1.0]]) for kind, info in parts.items()]
        base = [("opaque", {"file": "mesh/board_floor.glb"}, [render.IDENTITY])]
        scene.draw_list = lambda *_a, i=items: (base + i, i)
        sheet = Image.new("RGB", (1400, 760))
        for k, yaw in enumerate((0.6, 0.6 + math.pi)):
            d = radius / math.sin(math.radians(52 / 2)) * 0.86
            eye = centre + d * np.array([math.sin(yaw) * 0.93, 0.36, math.cos(yaw) * 0.93])
            eye[1] = max(eye[1], 0.35)
            render.VIEWS["board"] = (tuple(eye), tuple(centre), hour)
            scene.render("board", save=out / "_tmp.png")
            im = Image.open(out / "_tmp.png")
            # the frame is wide: keep the middle
            w = int(im.height * 700 / 760)
            im = im.crop(((im.width - w) // 2, 0, (im.width + w) // 2, im.height)).resize((700, 760), Image.LANCZOS)
            sheet.paste(im, (700 * k, 0))
        tris = sum(p["triangles"] for p in parts.values())
        ImageDraw.Draw(sheet).text((8, 8), "%s  LOD%d  %d tris" % (name, lod, tris), fill=(255, 255, 255))
        sheet.save(out / f"{name}.jpg", quality=90)
        print(name, tris, np.round(hi - lo, 2).tolist())
    (out / "_tmp.png").unlink(missing_ok=True)


if __name__ == "__main__":
    main()
