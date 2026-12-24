//! Deterministic 2D gradient noise: same world on every device.

#[inline]
pub fn hash2(x: i32, y: i32, seed: u32) -> u32 {
    let mut h = (x as u32)
        .wrapping_mul(0x8da6_b343)
        .wrapping_add((y as u32).wrapping_mul(0xd816_3841))
        .wrapping_add(seed.wrapping_mul(0xcb1a_b31f));
    h ^= h >> 15;
    h = h.wrapping_mul(0x2c1b_3c6d);
    h ^= h >> 12;
    h = h.wrapping_mul(0x297a_2d39);
    h ^ (h >> 15)
}

/// Gradient noise in roughly -1..=1.
pub fn noise(x: f32, y: f32, seed: u32) -> f32 {
    let (ix, iy) = (x.floor(), y.floor());
    let (fx, fy) = (x - ix, y - iy);
    let (ix, iy) = (ix as i32, iy as i32);
    let grad = |dx: i32, dy: i32| -> f32 {
        const D: f32 = std::f32::consts::FRAC_1_SQRT_2;
        const G: [(f32, f32); 8] = [
            (1.0, 0.0),
            (-1.0, 0.0),
            (0.0, 1.0),
            (0.0, -1.0),
            (D, D),
            (-D, D),
            (D, -D),
            (-D, -D),
        ];
        let g = G[(hash2(ix + dx, iy + dy, seed) & 7) as usize];
        g.0 * (fx - dx as f32) + g.1 * (fy - dy as f32)
    };
    let fade = |t: f32| t * t * t * (t * (t * 6.0 - 15.0) + 10.0);
    let (u, v) = (fade(fx), fade(fy));
    let a = grad(0, 0) + u * (grad(1, 0) - grad(0, 0));
    let b = grad(0, 1) + u * (grad(1, 1) - grad(0, 1));
    (a + v * (b - a)) * 1.41
}

pub fn fbm(x: f32, y: f32, octaves: u32, seed: u32) -> f32 {
    let (mut sum, mut amp, mut fx, mut fy, mut norm) = (0.0, 0.5, x, y, 0.0);
    for i in 0..octaves {
        sum += amp * noise(fx, fy, seed.wrapping_add(i * 101));
        norm += amp;
        amp *= 0.5;
        // Rotated between octaves to hide the lattice.
        (fx, fy) = (fx * 1.6 - fy * 1.2, fx * 1.2 + fy * 1.6);
    }
    sum / norm
}

/// Sharp crests, 0..=1.
pub fn ridged(x: f32, y: f32, octaves: u32, seed: u32) -> f32 {
    let (mut sum, mut amp, mut fx, mut fy, mut norm, mut prev) = (0.0, 0.5, x, y, 0.0, 1.0);
    for i in 0..octaves {
        let mut n = 1.0 - noise(fx, fy, seed.wrapping_add(i * 57)).abs().min(1.0);
        n *= n;
        sum += amp * n * prev;
        norm += amp;
        prev = n;
        amp *= 0.5;
        (fx, fy) = (fx * 1.7 - fy * 1.1, fx * 1.1 + fy * 1.7);
    }
    sum / norm
}

/// Tileable RGBA noise (`size`² texels) for the shaders: broad, medium and
/// fine value noise, then white noise.
pub fn texture(size: usize, seed: u32) -> Vec<u8> {
    let mut out = Vec::with_capacity(size * size * 4);
    let value = |x: usize, y: usize, cells: usize, seed: u32| {
        let (fx, fy) = (x as f32 * cells as f32 / size as f32, y as f32 * cells as f32 / size as f32);
        let (ix, iy) = (fx as usize, fy as usize);
        let fade = |t: f32| t * t * (3.0 - 2.0 * t);
        let (tx, ty) = (fade(fx.fract()), fade(fy.fract()));
        let at = |i: usize, j: usize| (hash2((i % cells) as i32, (j % cells) as i32, seed) >> 24) as f32;
        lerp(lerp(at(ix, iy), at(ix + 1, iy), tx), lerp(at(ix, iy + 1), at(ix + 1, iy + 1), tx), ty)
    };
    for y in 0..size {
        for x in 0..size {
            for (c, cells) in [(0, 8), (1, 24), (2, 64)] {
                let v = value(x, y, cells, seed + c) * 0.65 + value(x, y, cells * 2, seed + c + 9) * 0.35;
                out.push(v as u8);
            }
            out.push((hash2(x as i32, y as i32, seed + 7) >> 24) as u8);
        }
    }
    out
}

#[inline]
pub fn smoothstep(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

#[inline]
pub fn lerp(a: f32, b: f32, t: f32) -> f32 {
    a + (b - a) * t
}
