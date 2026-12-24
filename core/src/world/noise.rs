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

/// Four noises at once: `noise(x[k], y[k], seed[k])`, bit for bit.
///
/// NEON on ARM (the phone): the same multiplications and additions as
/// `noise`, never fused, so the world does not move by one bit. O(1), about
/// the cost of one and a half scalar call.
#[cfg(target_arch = "aarch64")]
#[inline]
pub fn noise4(x: [f32; 4], y: [f32; 4], seed: [u32; 4]) -> [f32; 4] {
    use std::arch::aarch64::*;
    const D: f32 = std::f32::consts::FRAC_1_SQRT_2;
    const GX: [f32; 8] = [1.0, -1.0, 0.0, 0.0, D, -D, D, -D];
    const GY: [f32; 8] = [0.0, 0.0, 1.0, -1.0, D, D, -D, -D];
    // NEON is part of every aarch64 target; the loads and the store are on
    // arrays of the exact size.
    unsafe {
        let (x, y) = (vld1q_f32(x.as_ptr()), vld1q_f32(y.as_ptr()));
        let (ix, iy) = (vrndmq_f32(x), vrndmq_f32(y));
        let (fx, fy) = (vsubq_f32(x, ix), vsubq_f32(y, iy));
        // Saturating, like `as i32`.
        let (ix, iy) = (vreinterpretq_u32_s32(vcvtq_s32_f32(ix)), vreinterpretq_u32_s32(vcvtq_s32_f32(iy)));
        let one = vdupq_n_u32(1);
        let hx0 = vmulq_u32(ix, vdupq_n_u32(0x8da6_b343));
        let hx1 = vaddq_u32(hx0, vdupq_n_u32(0x8da6_b343));
        let hy0 = vaddq_u32(
            vmulq_u32(iy, vdupq_n_u32(0xd816_3841)),
            vmulq_u32(vld1q_u32(seed.as_ptr()), vdupq_n_u32(0xcb1a_b31f)),
        );
        let hy1 = vaddq_u32(vmulq_u32(vaddq_u32(iy, one), vdupq_n_u32(0xd816_3841)), vmulq_u32(vld1q_u32(seed.as_ptr()), vdupq_n_u32(0xcb1a_b31f)));
        let tx = vreinterpretq_u8_f32(vld1q_f32(GX.as_ptr()));
        let tx = uint8x16x2_t(tx, vreinterpretq_u8_f32(vld1q_f32(GX.as_ptr().add(4))));
        let ty = vreinterpretq_u8_f32(vld1q_f32(GY.as_ptr()));
        let ty = uint8x16x2_t(ty, vreinterpretq_u8_f32(vld1q_f32(GY.as_ptr().add(4))));
        let grad = |h: uint32x4_t, dx: float32x4_t, dy: float32x4_t| {
            let mut h = veorq_u32(h, vshrq_n_u32(h, 15));
            h = vmulq_u32(h, vdupq_n_u32(0x2c1b_3c6d));
            h = veorq_u32(h, vshrq_n_u32(h, 12));
            h = vmulq_u32(h, vdupq_n_u32(0x297a_2d39));
            h = veorq_u32(h, vshrq_n_u32(h, 15));
            // Byte indices of the f32 number `h & 7` of each table.
            let at = vreinterpretq_u8_u32(vmlaq_u32(
                vdupq_n_u32(0x0302_0100),
                vandq_u32(h, vdupq_n_u32(7)),
                vdupq_n_u32(0x0404_0404),
            ));
            let gx = vreinterpretq_f32_u8(vqtbl2q_u8(tx, at));
            let gy = vreinterpretq_f32_u8(vqtbl2q_u8(ty, at));
            vaddq_f32(vmulq_f32(gx, dx), vmulq_f32(gy, dy))
        };
        let fade = |t: float32x4_t| {
            let inner = vaddq_f32(vmulq_f32(t, vsubq_f32(vmulq_n_f32(t, 6.0), vdupq_n_f32(15.0))), vdupq_n_f32(10.0));
            vmulq_f32(vmulq_f32(vmulq_f32(t, t), t), inner)
        };
        let (u, v) = (fade(fx), fade(fy));
        let (gx0, gy0) = (vsubq_f32(fx, vdupq_n_f32(0.0)), vsubq_f32(fy, vdupq_n_f32(0.0)));
        let (gx1, gy1) = (vsubq_f32(fx, vdupq_n_f32(1.0)), vsubq_f32(fy, vdupq_n_f32(1.0)));
        let g00 = grad(vaddq_u32(hx0, hy0), gx0, gy0);
        let g10 = grad(vaddq_u32(hx1, hy0), gx1, gy0);
        let g01 = grad(vaddq_u32(hx0, hy1), gx0, gy1);
        let g11 = grad(vaddq_u32(hx1, hy1), gx1, gy1);
        let a = vaddq_f32(g00, vmulq_f32(u, vsubq_f32(g10, g00)));
        let b = vaddq_f32(g01, vmulq_f32(u, vsubq_f32(g11, g01)));
        let r = vmulq_n_f32(vaddq_f32(a, vmulq_f32(v, vsubq_f32(b, a))), 1.41);
        let mut out = [0.0; 4];
        vst1q_f32(out.as_mut_ptr(), r);
        out
    }
}

#[cfg(not(target_arch = "aarch64"))]
#[inline]
pub fn noise4(x: [f32; 4], y: [f32; 4], seed: [u32; 4]) -> [f32; 4] {
    std::array::from_fn(|k| noise(x[k], y[k], seed[k]))
}

/// Noises gathered first, evaluated four at a time: `N` must hold every lane
/// pushed. Lets a function made of many independent noises run them in SIMD.
pub struct Batch<const N: usize> {
    x: [f32; N],
    y: [f32; N],
    seed: [u32; N],
    value: [f32; N],
    len: usize,
}

impl<const N: usize> Batch<N> {
    #[inline]
    pub fn new() -> Self {
        Self { x: [0.0; N], y: [0.0; N], seed: [0; N], value: [0.0; N], len: 0 }
    }

    /// One noise; returns where `run` leaves it.
    #[inline]
    pub fn noise(&mut self, x: f32, y: f32, seed: u32) -> usize {
        let at = self.len;
        (self.x[at], self.y[at], self.seed[at]) = (x, y, seed);
        self.len += 1;
        at
    }

    /// The octaves of `fbm(x, y, OCT, seed)`; read them with `fbm`.
    #[inline]
    pub fn octaves<const OCT: usize>(&mut self, x: f32, y: f32, seed: u32) -> usize {
        let at = self.len;
        let (mut fx, mut fy) = (x, y);
        for i in 0..OCT {
            self.noise(fx, fy, seed.wrapping_add(i as u32 * 101));
            (fx, fy) = (fx * 1.6 - fy * 1.2, fx * 1.2 + fy * 1.6);
        }
        at
    }

    #[inline]
    pub fn run(&mut self) {
        for from in (0..self.len).step_by(4) {
            let four = |v: &[f32; N]| std::array::from_fn(|k| v[from + k]);
            let out = noise4(four(&self.x), four(&self.y), std::array::from_fn(|k| self.seed[from + k]));
            self.value[from..from + 4].copy_from_slice(&out);
        }
    }

    #[inline]
    pub fn value(&self, at: usize) -> f32 {
        self.value[at]
    }

    #[inline]
    pub fn fbm<const OCT: usize>(&self, at: usize) -> f32 {
        let (mut sum, mut amp, mut norm) = (0.0, 0.5, 0.0);
        for i in 0..OCT {
            sum += amp * self.value[at + i];
            norm += amp;
            amp *= 0.5;
        }
        sum / norm
    }
}

impl<const N: usize> Default for Batch<N> {
    fn default() -> Self {
        Self::new()
    }
}

/// Sharp crests, 0..=1.
pub fn ridged(x: f32, y: f32, octaves: u32, seed: u32) -> f32 {
    let (mut sum, mut amp, mut fx, mut fy, mut norm, mut prev) = (0.0, 0.5, x, y, 0.0, 1.0);
    let mut i = 0;
    while i < octaves {
        // Four octaves at a time; only their combination is sequential.
        let (mut xs, mut ys) = ([0.0; 4], [0.0; 4]);
        for k in 0..4 {
            (xs[k], ys[k]) = (fx, fy);
            (fx, fy) = (fx * 1.7 - fy * 1.1, fx * 1.1 + fy * 1.7);
        }
        let values = noise4(xs, ys, std::array::from_fn(|k| seed.wrapping_add((i + k as u32) * 57)));
        for &value in values.iter().take((octaves - i) as usize) {
            let mut n = 1.0 - value.abs().min(1.0);
            n *= n;
            sum += amp * n * prev;
            norm += amp;
            prev = n;
            amp *= 0.5;
        }
        i += 4;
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

#[cfg(test)]
mod simd_tests {
    use super::*;

    #[test]
    fn four_noises_are_the_scalar_ones_bit_for_bit() {
        for k in 0..50_000u32 {
            let at = |l: u32| hash2(k as i32, l as i32, 3);
            let coord = |l: u32| (at(l) as i32 as f32) * [1e-9, 1e-7, 3e-6, 2e-3][(k % 4) as usize];
            let x: [f32; 4] = std::array::from_fn(|i| coord(i as u32));
            let y: [f32; 4] = std::array::from_fn(|i| coord(4 + i as u32));
            let seed: [u32; 4] = std::array::from_fn(|i| at(8 + i as u32));
            let four = noise4(x, y, seed);
            for i in 0..4 {
                assert_eq!(four[i].to_bits(), noise(x[i], y[i], seed[i]).to_bits(), "{x:?} {y:?} {seed:?}");
            }
        }
    }
}
