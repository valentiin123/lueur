"""Tiling detail textures of the load scene. Run once: python3 make_textures.py"""
import pathlib
import numpy as np
from PIL import Image

OUT = pathlib.Path(__file__).parent / "textures"
rng = np.random.default_rng(7)

def noise(size, low, high):
    """Seamless band-pass noise in [0, 1]."""
    f = np.fft.fftfreq(size) * size
    r = np.hypot(*np.meshgrid(f, f))
    spec = np.fft.fft2(rng.standard_normal((size, size))) * ((r > low) & (r < high)) / np.maximum(r, 1)
    a = np.fft.ifft2(spec).real
    return (a - a.min()) / (a.max() - a.min())

def normal(height, strength):
    dx = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * strength
    dy = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * strength
    n = np.dstack((-dx, dy, np.ones_like(dx)))
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    return (n * 127.5 + 127.5).astype(np.uint8)

def save(name, a):
    Image.fromarray(a).save(OUT / name, optimize=True)

h = 0.6 * noise(1024, 3, 40) + 0.4 * noise(1024, 40, 200)
save("detail_albedo.png", np.dstack([(170 + 85 * h).astype(np.uint8)] * 3))
save("detail_normal.png", normal(h, 6.0))
save("water_normal.png", normal(noise(512, 3, 30), 5.0))
# Fur: 64 x 64 strands, each a soft cone of random height (read as alpha per shell).
y, x = np.mgrid[0:256, 0:256]
cone = np.clip(1.35 - np.hypot((x % 4) - 1.5, (y % 4) - 1.5) * 0.45, 0.0, 1.0)
heights = np.kron(rng.uniform(0.35, 1.0, (64, 64)), np.ones((4, 4)))
save("fur_noise.png", (cone * heights * 255).astype(np.uint8))
