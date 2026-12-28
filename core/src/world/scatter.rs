//! Placement of grass, flowers, trees, rocks and undergrowth. Deterministic per
//! cell, so a cell that is unloaded comes back identical.

use super::noise::{hash2, noise, smoothstep};
use super::terrain::{GREAT_TREE, World};

/// Floats per instance in a MultiMesh buffer: 3×4 transform, colour, custom.
pub const STRIDE: usize = 20;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    GrassNear,
    GrassFar,
    Flowers,
    Trees,
    Rocks,
    Undergrowth,
}

impl Kind {
    pub fn from_index(i: i64) -> Option<Self> {
        Some(match i {
            0 => Self::GrassNear,
            1 => Self::GrassFar,
            2 => Self::Flowers,
            3 => Self::Trees,
            4 => Self::Rocks,
            5 => Self::Undergrowth,
            _ => return None,
        })
    }

    fn layout(self) -> (f32, usize) {
        // (grid spacing in metres, number of species)
        match self {
            Self::GrassNear => (0.4, 1),
            Self::GrassFar => (0.9, 1),
            Self::Flowers => (0.82, 4),
            Self::Trees => (4.6, 3),
            Self::Rocks => (5.5, 4),
            Self::Undergrowth => (1.7, 3),
        }
    }
}

struct Rng(u32);

impl Rng {
    fn next(&mut self) -> f32 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 17;
        self.0 ^= self.0 << 5;
        (self.0 >> 8) as f32 / 16_777_216.0
    }
}

/// Appends one instance: yaw, scale and a tilt towards `up`.
fn push(out: &mut Vec<f32>, pos: [f32; 3], up: [f32; 3], yaw: f32, scale: [f32; 3], color: [f32; 4], custom: [f32; 4]) {
    let (s, c) = yaw.sin_cos();
    let y = {
        let l = (up[0] * up[0] + up[1] * up[1] + up[2] * up[2]).sqrt();
        [up[0] / l, up[1] / l, up[2] / l]
    };
    let dot = c * y[0] - s * y[2];
    let mut x = [c - y[0] * dot, -y[1] * dot, -s - y[2] * dot];
    let l = (x[0] * x[0] + x[1] * x[1] + x[2] * x[2]).sqrt();
    x = [x[0] / l, x[1] / l, x[2] / l];
    let z = [
        x[1] * y[2] - x[2] * y[1],
        x[2] * y[0] - x[0] * y[2],
        x[0] * y[1] - x[1] * y[0],
    ];
    for r in 0..3 {
        out.extend([x[r] * scale[0], y[r] * scale[1], z[r] * scale[2], pos[r]]);
    }
    out.extend(color);
    out.extend(custom);
}

/// One buffer per species for the square cell starting at (`x0`, `z0`);
/// positions are relative to (`x0`, 0, `z0`).
pub fn build(world: &World, kind: Kind, x0: f32, z0: f32, size: f32) -> Vec<Vec<f32>> {
    let (spacing, species) = kind.layout();
    let count = (size / spacing).round().max(1.0) as i32;
    let step = size / count as f32;
    let mut out = vec![Vec::new(); species];
    let mut rng = Rng(hash2(x0 as i32, z0 as i32, world.seed ^ (kind as u32 + 1) * 7919) | 1);
    // Cheap corner check: nothing grows under deep water or on bare peaks.
    let samples: Vec<f32> = (0..9)
        .map(|k| world.height(x0 + size * (k % 3) as f32 * 0.5, z0 + size * (k / 3) as f32 * 0.5))
        .collect();
    if kind != Kind::Rocks && (samples.iter().all(|&h| h < -0.6) || samples.iter().all(|&h| h > 170.0)) {
        return out;
    }
    let fine = matches!(kind, Kind::GrassNear | Kind::GrassFar | Kind::Flowers);
    // Grass cells are small: bilinear heights from a lattice are accurate enough
    // and much cheaper than one full noise evaluation per blade clump.
    let lattice_n = (size / 1.0).ceil() as usize + 1;
    let lattice_step = size / (lattice_n - 1) as f32;
    let lattice: Vec<f32> = if fine {
        (0..lattice_n * lattice_n)
            .map(|k| world.height(x0 + (k % lattice_n) as f32 * lattice_step, z0 + (k / lattice_n) as f32 * lattice_step))
            .collect()
    } else {
        Vec::new()
    };
    let cover_mid = world.cover(x0 + size * 0.5, z0 + size * 0.5, samples[4]);

    for j in 0..count {
        for i in 0..count {
            let lx = (i as f32 + rng.next()) * step;
            let lz = (j as f32 + rng.next()) * step;
            let (x, z) = (x0 + lx, z0 + lz);
            let (roll, a, b, c) = (rng.next(), rng.next(), rng.next(), rng.next());
            let yaw = a * std::f32::consts::TAU;
            let (h, up);
            if fine {
                let fx = lx / lattice_step;
                let fz = lz / lattice_step;
                let (ix, iz) = ((fx as usize).min(lattice_n - 2), (fz as usize).min(lattice_n - 2));
                let (tx, tz) = (fx - ix as f32, fz - iz as f32);
                let at = |i: usize, j: usize| lattice[j * lattice_n + i];
                let (h00, h10, h01, h11) = (at(ix, iz), at(ix + 1, iz), at(ix, iz + 1), at(ix + 1, iz + 1));
                h = (h00 * (1.0 - tx) + h10 * tx) * (1.0 - tz) + (h01 * (1.0 - tx) + h11 * tx) * tz;
                up = [
                    (h00 - h10 + h01 - h11) * 0.5,
                    lattice_step,
                    (h00 - h01 + h10 - h11) * 0.5,
                ];
            } else {
                h = world.height(x, z);
                up = world.normal(x, z, 0.8);
            }
            let flat = up[1] / (up[0] * up[0] + up[1] * up[1] + up[2] * up[2]).sqrt();
            let cover = if fine { cover_mid } else { world.cover(x, z, h) };
            let near_tree = (x - GREAT_TREE.0).hypot(z - GREAT_TREE.1);
            match kind {
                Kind::GrassNear | Kind::GrassFar => {
                    if h < 0.28 || h > 118.0 || flat < 0.74 {
                        continue;
                    }
                    let patch = noise(x / 3.1, z / 3.1, world.seed ^ 31);
                    let dry = (cover.dry + noise(x / 11.0, z / 11.0, world.seed ^ 32) * 0.35).clamp(0.0, 1.0);
                    let thin = 1.0 - smoothstep(0.74, 0.86, flat) * 0.0 - cover.forest * 0.55;
                    if roll > thin {
                        continue;
                    }
                    let tall = (0.78 + patch * 0.55 + b * 0.45)
                        * smoothstep(0.2, 0.9, h)
                        * (1.0 - cover.forest * 0.3)
                        * smoothstep(0.7, 0.85, flat)
                        * (1.0 - smoothstep(90.0, 118.0, h) * 0.6);
                    if tall < 0.12 {
                        continue;
                    }
                    let wide = 0.85 + c * 0.4;
                    push(&mut out[0], [lx, h - 0.02, lz], up, yaw, [wide, tall, wide], [dry, cover.forest, patch * 0.5 + 0.5, 1.0], [b, c, roll, 0.0]);
                }
                Kind::Flowers => {
                    if h < 0.5 || h > 95.0 || flat < 0.85 {
                        continue;
                    }
                    // Drifts of one colour.
                    let drift = noise(x / 7.0, z / 7.0, world.seed ^ 41);
                    if drift < 0.05 || roll > (drift - 0.05) * 1.7 * (1.0 - cover.forest) {
                        continue;
                    }
                    let pick = noise(x / 23.0, z / 23.0, world.seed ^ 42);
                    let kind_i = (((pick * 1.6 + 0.5) * 4.0) as i32).clamp(0, 3) as usize;
                    let s = 0.7 + b * 0.6;
                    push(&mut out[kind_i], [lx, h - 0.02, lz], up, yaw, [s, s, s], [1.0, 1.0, 1.0, 1.0], [b, c, 0.0, 0.0]);
                }
                Kind::Trees => {
                    if h < 1.0 || h > 112.0 || flat < 0.8 || near_tree < 13.0 {
                        continue;
                    }
                    let lone = if (x * x + z * z) > 900.0 { 0.018 } else { 0.0 };
                    let open = super::forest::open(x, z);
                    if open < 0.35 || roll > (cover.forest * 0.8 + lone) * open {
                        continue;
                    }
                    let stand = noise(x / 85.0, z / 85.0, world.seed ^ 51);
                    let sp = if h > 42.0 || stand > 0.18 { 1 } else if stand < -0.24 { 2 } else { 0 };
                    let s = 0.72 + b * 0.6;
                    push(&mut out[sp], [lx, h - 0.15, lz], [0.0, 1.0, 0.0], yaw, [s, s * (0.9 + c * 0.25), s], [1.0, 1.0, 1.0, 1.0], [b, c, 0.0, 0.0]);
                }
                Kind::Rocks => {
                    // Species 0..2: boulders, mossy stones, slabs. 3: pebbles.
                    let outcrop = smoothstep(0.15, 0.55, noise(x / 47.0, z / 47.0, world.seed ^ 61));
                    let steep = smoothstep(0.93, 0.75, flat);
                    let shore = if (-0.9..0.7).contains(&h) { 0.3 } else { 0.0 };
                    let p = 0.012 + outcrop * 0.2 + steep * 0.35 + shore;
                    if near_tree > 6.0 && (x * x + z * z) > 36.0 && roll < p {
                        let sp = if shore > 0.0 || cover.forest > 0.3 { 1 } else if b < 0.55 { 0 } else { 2 };
                        let big = c * c * c;
                        let s = 0.28 + big * (1.1 + outcrop * 1.6 + steep * 1.5);
                        push(&mut out[sp], [lx, h - 0.18 * s, lz], up, yaw, [s, s * (0.8 + a * 0.4), s], [b, cover.forest, 0.0, 1.0], [b, c, 0.0, 0.0]);
                    }
                    for _ in 0..5 {
                        let (px, pz, pr) = (lx + (rng.next() - 0.5) * step, lz + (rng.next() - 0.5) * step, rng.next());
                        let ph = world.height(x0 + px, z0 + pz);
                        let wet = (-0.7..0.6).contains(&ph);
                        if pr < if wet { 0.85 } else { 0.1 } {
                            let s = 0.05 + rng.next() * rng.next() * 0.2;
                            push(&mut out[3], [px, ph, pz], [0.0, 1.0, 0.0], pr * 40.0, [s, s * 0.65, s * 1.2], [pr, 0.0, 0.0, 1.0], [pr, 0.0, 0.0, 0.0]);
                        }
                    }
                }
                Kind::Undergrowth => {
                    // Reeds in patches along every shore.
                    if (-0.55..0.3).contains(&h) {
                        let bank = noise(x / 6.0, z / 6.0, world.seed ^ 73);
                        if bank > 0.12 && roll < (bank - 0.12) * 2.4 {
                            let s = 0.7 + b * 0.7;
                            push(&mut out[2], [lx, h - 0.05, lz], [0.0, 1.0, 0.0], yaw, [s, s, s], [0.55 + c * 0.4, 0.0, 0.4, 1.0], [b, c, 0.0, 0.0]);
                        }
                        continue;
                    }
                    if h < 0.6 || h > 100.0 || flat < 0.78 {
                        continue;
                    }
                    let clump = noise(x / 5.0, z / 5.0, world.seed ^ 71);
                    let under_great = smoothstep(16.0, 5.0, near_tree) * 0.7;
                    let p = (cover.forest * 0.95 + under_great) * smoothstep(-0.1, 0.5, clump) + 0.015 * smoothstep(0.35, 0.6, clump);
                    if roll > p || near_tree < 3.5 {
                        continue;
                    }
                    let sp = if noise(x / 13.0, z / 13.0, world.seed ^ 72) > 0.0 { 0 } else { 1 };
                    let s = 0.65 + b * 0.8;
                    push(&mut out[sp], [lx, h - 0.04, lz], up, yaw, [s, s, s], [1.0, 1.0, 1.0, 1.0], [b, c, 0.0, 0.0]);
                }
            }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    const W: World = World { seed: 7 };

    #[test]
    fn cells_are_reproducible_and_well_formed() {
        for k in 0..6 {
            let kind = Kind::from_index(k).unwrap();
            let a = build(&W, kind, -64.0, -32.0, 32.0);
            assert_eq!(a, build(&W, kind, -64.0, -32.0, 32.0));
            assert!(a.iter().all(|b| b.len() % STRIDE == 0 && b.iter().all(|v| v.is_finite())));
        }
    }

    #[test]
    fn meadow_has_grass_and_grove_has_trees_but_the_lake_has_neither() {
        assert!(build(&W, Kind::GrassNear, 0.0, 0.0, 8.0)[0].len() / STRIDE > 250);
        let trees: usize = build(&W, Kind::Trees, -96.0, -64.0, 64.0).iter().map(|b| b.len() / STRIDE).sum();
        assert!(trees > 30, "{trees}");
        assert!(build(&W, Kind::GrassNear, 26.0, -52.0, 8.0)[0].is_empty());
    }
}
