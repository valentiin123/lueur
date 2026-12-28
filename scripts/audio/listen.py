#!/usr/bin/env python3
"""Listening files for Valentin, made from the game files.
`python3 scripts/audio/listen.py GAME_DIR OUT_DIR`."""
import pathlib
import subprocess
import sys

import numpy as np

from compose import N, PAD, SR, ZONES
from process import LOOP, read

game, out = map(pathlib.Path, sys.argv[1:])
out.mkdir(parents=True, exist_ok=True)


def stereo(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "2", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, "<f4").reshape(-1, 2)


def save(name, a):
    channels = 1 if a.ndim == 1 else a.shape[1]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", str(channels), "-i", "-",
                    "-b:a", "160k", str(out / f"{name}.mp3")], input=np.ascontiguousarray(a, "<f4").tobytes(), check=True)


themes = {z: stereo(game / f"mus_{z}.m4a")[PAD:PAD + N] for z in ZONES}
for i, (zone, a) in enumerate(themes.items()):
    save(f"1_theme_{i + 1}_{zone}_boucle_2_fois", np.concatenate([a, a]))
for i, name in enumerate(("wind", "stream", "fire", "crickets")):
    a = read(game / f"amb_{name}.m4a")[PAD:PAD + LOOP]
    save(f"3_ambiance_{i + 1}_{name}_boucle_2_fois", np.tile(a, 2))


def row(patterns, gap):
    parts = []
    for pattern in patterns:
        for path in sorted(game.glob(pattern)):
            parts += [read(path), np.zeros(int(gap * SR))]
    return np.concatenate(parts)


for name in ("grass", "stone", "wood", "sand", "water"):
    save(f"4_pas_{name}", row([f"step_{name}_*.m4a"], 0.3))
save("5_eau_et_portes", row(["splash_*.m4a", "door_*.m4a"], 0.8))
save("6_voix_heros", row(["vox_*.m4a"], 0.8))
save("7_animaux", row(["owl_*.m4a", "frog_*.m4a", "bird_*.m4a"], 1.0))
