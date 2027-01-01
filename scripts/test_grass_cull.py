#!/usr/bin/env python3
"""No blade left out by `blade_out` (Scene.metal) could have shown a pixel.

usage: test_grass_cull.py <directory>   (after `cargo run --example vertices`)

A mirror of the shader's test and blade shape: change both together. Blades are
those of the views; wind lean, height and widening direction are drawn at random,
beyond what the game reaches.
"""
import struct
import sys
from pathlib import Path

import numpy as np

from count_vertices import records


def planes(matrix):  # rows of the column-major matrix: its columns once reshaped
    t = matrix.T
    return np.array([t[3] + t[0], t[3] - t[0], t[3] + t[1], t[3] - t[1], t[2], t[3] - t[2]])


def beyond(p, q):
    """Signed values of `q` planes at points `p` (..., 3)."""
    return p @ q[:, :3].T + q[:, 3]


def run(typical):
    rng = np.random.default_rng(1)
    blades = culled = wrong = vertices_all = vertices_out = 0
    for view in sorted(Path(sys.argv[1]).glob("view*.bin")):
        for tag, segments, _, c, data in records(view):
            if tag == 1:
                q = planes(np.frombuffer(data, "<f4").reshape(4, 4).astype(float))
            elif tag == 4:
                eye = np.frombuffer(data, "<f4")[:3].astype(float)
            elif tag == 12 and data:
                raw = np.frombuffer(data, np.uint8).reshape(-1, 20)
                root = raw[:, :12].copy().view("<f4").astype(float)
                shape, kind, n = raw[:, 12:16] / 255.0, raw[:, 15] & 7, len(raw)
                width = struct.unpack("<f", struct.pack("<I", c))[0]
                if typical:   # bends and heights of an ordinary breeze, for the share
                    angle, bend = rng.uniform(0, 2 * np.pi, n), rng.uniform(0.2, 0.8, n)
                    height = shape[:, 1] * 1.2
                    lean = np.stack([np.cos(angle), np.sin(angle)], 1) * bend[:, None]
                else:
                    height = shape[:, 1] * 1.2 * rng.uniform(0, 1.7, n)
                    lean = rng.uniform(-1.5, 1.5, (n, 2))
                length = np.linalg.norm(lean, axis=1)

                def point(along, up):
                    return root + np.stack([lean[:, 0] * height * along, up, lean[:, 1] * height * along], 1)

                knee = point(0.12, height * 0.66)
                tip = point(0.75, height * np.maximum(0.25, 1 - 0.34 * length * length))
                turn = rng.uniform(0, 2 * np.pi, n)
                ahead = np.stack([np.cos(turn), np.zeros(n), np.sin(turn)], 1)
                blown = np.stack([lean[:, 0], np.zeros(n), lean[:, 1]], 1)
                for k, shapes in ((3, ((0, .10, .72), (.40, .30, .42))), (4, ((.35, .04, .20), (.85, .07, .10))),
                                  (5, ((.40, 0, .70), (.95, 0, .30)))):
                    for target, (a, b, up) in zip((knee, tip), shapes):
                        m = kind == k
                        target[m] = root[m] + height[m, None] * (ahead[m] * a + blown[m] * b + np.array([0, up, 0]))
                hull = np.stack([root, knee, tip], 1)
                farthest = np.linalg.norm(hull - eye, axis=2).max(1)
                radius = np.maximum(0.02 * width, farthest * 0.00055) * 1.01 + 0.01
                limit = -radius[:, None] * np.linalg.norm(q[:, :3], axis=1)
                out = (beyond(hull, q) < limit[:, None, :]).all(1).any(1)
                # Every vertex the shader emits, for the blades left out.
                vertices = []
                for i in range(segments * 2 + 1):
                    t = min((i // 2) / segments, 1.0) if i < segments * 2 else 1.0
                    side = 0.0 if i >= segments * 2 else (1.0 if i & 1 else -1.0)
                    a, b = root + (knee - root) * t, knee + (tip - knee) * t
                    p = a + (b - a) * t
                    fold = root + (knee - root) * (t / 0.6) if t < 0.6 else knee + (tip - knee) * ((t - 0.6) / 0.4)
                    p = np.where((kind == 3)[:, None], fold, p)
                    half = 0.0068 + shape[:, 2] * 0.0048
                    profile = np.full(n, 1 - t * t * 0.82)
                    stalk, leaf = kind == 1, kind == 2
                    half[stalk] = 0.0026
                    profile[stalk] = 1 + 2.6 * np.sin((t - 0.66) / 0.34 * 2.6) if t > 0.66 else 1.0
                    half[leaf] = 0.012 + shape[leaf, 2] * 0.008
                    profile[leaf] = np.sin(0.35 + t * 2.6)
                    rosette = kind == 5
                    half[rosette] = 0.009 + shape[rosette, 2] * 0.005
                    profile[rosette] = np.sin(0.3 + t * 2.7)
                    half = np.maximum(half * width * profile, np.linalg.norm(eye - p, axis=1) * 0.00055)
                    across = rng.normal(size=(n, 3))
                    across /= np.linalg.norm(across, axis=1)[:, None]
                    vertices.append(p + across * (side * half)[:, None])
                # Invisible for sure: all its vertices beyond one same plane.
                hidden = (beyond(np.stack(vertices, 1), q) < 0).all(1).any(1)
                blades += n
                weight = segments * 2 + 1
                vertices_all += n * weight
                vertices_out += out.sum() * weight
                culled += out.sum()
                wrong += (out & ~hidden).sum()
    print(f"{'typical' if typical else 'extreme'}: {blades} blades, {culled} left out, "
          f"{100 * vertices_out / max(vertices_all, 1):.1f} % of grass vertices, {wrong} of them could show")
    assert blades and culled and not wrong


def main():
    run(False)
    run(True)


if __name__ == "__main__":
    main()
