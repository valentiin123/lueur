#!/usr/bin/env python3
"""Share of a creature's pixels that change between two of its meshes, as the game sees it: 1170 lines,
52 degree vertical field, fur thinned like `fur_indices` in core/src/character.rs.

    xvfb-run -a python3 art/characters/lod_diff.py A_DIR[:level] B_DIR[:level] distance [distance ...]

`level` is the file `res_<name>_lod<level>.glb` (0: the near mesh). The switch from level k-1 to k is
measured at `lod.DISTANCES[k]`.

A pixel counts when one channel differs by more than 16/255. Each pixel is the mean of 2x2 samples
(stand-in for the engine's temporal antialiasing). Views: 5 around, rest of `idle` and one `walk` pose.
"""
import os
import sys

import moderngl
import numpy as np

from preview import Model, Stage

NAMES = ("brioche", "sillage", "falot", "mousse", "pli", "brosse", "clapotis", "farine", "tictac")
LINES, FOV, SS = 1170, 52.0, 2
VIEWS = [(az, clip, t) for az in (0, 50, 140, 220, 310) for clip, t in (("idle", 0.0), ("walk", 0.27))]


def fur_faces(f, distance):
    """The strands (3 triangles each) still drawn at `distance`; all levels keep the same prefix."""
    strands = len(f) // 9
    gone = min(max((distance - 3.0) / 4.0, 0.0), 1.0)
    return f[: max(int(strands * (1 - 0.75 * gone)), strands // 4) * 9]


def shot(stage, model, fur, distance, az, clip, time, centre, size):
    ctx, p = stage.ctx, stage.prog
    a = np.radians(az)
    d = np.array((np.sin(a), 0.12, np.cos(a)))
    d /= np.linalg.norm(d)
    eye = centre + d * distance
    right = np.cross(-d, (0, 1, 0))
    right /= np.linalg.norm(right)
    view = np.eye(4)
    view[0, :3], view[1, :3], view[2, :3] = right, np.cross(right, -d), d
    view[:3, 3] = -view[:3, :3] @ eye
    t = np.tan(np.radians(FOV) / 2) * size / LINES
    near, far = distance * 0.5, distance * 2
    proj = np.array(((1 / t, 0, 0, 0), (0, 1 / t, 0, 0),
                     (0, 0, (far + near) / (near - far), 2 * far * near / (near - far)), (0, 0, -1, 0)))
    fbo = ctx.framebuffer([ctx.renderbuffer((size * SS, size * SS), 4)], ctx.depth_renderbuffer((size * SS, size * SS)))
    fbo.use()
    ctx.enable(moderngl.DEPTH_TEST)
    fbo.clear(0.35, 0.40, 0.45, 0)
    p["vp"].write((proj @ view).T.astype("f4").tobytes())
    p["eye"].value, p["scale"].value, p["textured"].value = tuple(eye), 1.0, 0
    parts = list(model.skinned(clip, time))
    if fur is not model:            # as the engine: one coat, that of the near level, for every level
        parts = [x for x in parts if x[0]["name"] != "fur"] + [x for x in fur.skinned(clip, time) if x[0]["name"] == "fur"]
    for pr, v, n in parts:
        mat = pr["mat"]["pbrMetallicRoughness"]
        p["base"].value, p["rough"].value = tuple(mat["baseColorFactor"][:3]), mat["roughnessFactor"]
        p["mode"].value = 2 if pr["name"].startswith("glint") else 3 if pr["name"] == "fur" else 0
        f = fur_faces(pr["f"], distance) if pr["name"] == "fur" else pr["f"]
        stage.draw(v, n, pr["col"], pr["uv"], f)
    img = np.frombuffer(fbo.read(components=4), "u1").reshape(size, SS, size, SS, 4).astype(np.float32)
    fbo.release()
    return img.mean((1, 3))


def load(spec, name):
    folder, _, level = spec.partition(":")
    level = int(level or 0)
    path = lambda k: os.path.join(folder, f"res_{name}{f'_lod{k}' if k else ''}.glb")
    model = Model(path(level))
    has_fur = any(p["name"] == "fur" for p in model.prims)
    return model, model if has_fur or not level else Model(path(0))


def main():
    a_spec, b_spec, distances = sys.argv[1], sys.argv[2], [float(x) for x in sys.argv[3:]]
    stage = Stage()
    print("m      " + " ".join(f"{n[:7]:>7}" for n in NAMES) + "  (% mean / worst view)")
    for distance in distances:
        row = []
        for name in NAMES:
            a, b = load(a_spec, name), load(b_spec, name)
            v = np.concatenate([p["v"] for p in a[0].prims])
            centre = (v.min(0) + v.max(0)) / 2
            span = np.linalg.norm(np.ptp(v, axis=0)) * 1.15
            size = int(span / (2 * distance * np.tan(np.radians(FOV) / 2) / LINES)) // 2 * 2 + 8
            shares = []
            for view in VIEWS:
                x, y = (shot(stage, m, fur, distance, *view, centre, size) for m, fur in (a, b))
                mask = (x[..., 3] > 0) | (y[..., 3] > 0)
                shares.append((np.abs(x[..., :3] - y[..., :3]).max(-1)[mask] > 16).mean() * 100)
            row.append(f"{np.mean(shares):3.0f}/{max(shares):<3.0f}" if np.mean(shares) >= 9.5
                       else f"{np.mean(shares):3.1f}/{max(shares):<3.1f}")
        print(f"{distance:<6g} " + " ".join(f"{x:>7}" for x in row), flush=True)


if __name__ == "__main__":
    main()
