//! What the ground remembers around the player, seen from above: soft contact
//! occlusion under trees, stones and buildings (red) and the trodden paths that
//! leave the village (green). Pure, so any thread may draw it.

use crate::village;
use crate::world::meadow::{self, PROP_CELL, Prop};
use crate::world::noise::{noise, smoothstep};
use crate::world::terrain::World;

/// Paths from the village into the meadow, world coordinates.
const PATHS: [&[(f32, f32)]; 4] = [
    &[(-12.0, 50.0), (-10.0, 60.0), (-2.0, 68.0), (10.0, 74.0), (22.0, 86.0)],
    &[(-2.0, 22.0), (5.0, 15.0), (9.0, 5.0), (7.0, -6.0), (-1.0, -14.0)],
    &[(-28.0, 27.0), (-38.0, 16.0), (-36.0, 0.0), (-28.0, -16.0), (-25.0, -36.0)],
    &crate::world::forest::TRAIL,
];

/// Whether a point is on one of the trodden paths.
pub fn on_path(x: f32, z: f32) -> bool {
    PATHS.iter().any(|path| {
        path.windows(2).any(|pair| {
            let ((ax, az), (bx, bz)) = (pair[0], pair[1]);
            let (ex, ez) = (bx - ax, bz - az);
            let t = (((x - ax) * ex + (z - az) * ez) / (ex * ex + ez * ez)).clamp(0.0, 1.0);
            (x - ax - ex * t).hypot(z - az - ez * t) < 1.1
        })
    })
}

struct Map<'a> {
    x0: f32,
    z0: f32,
    cell: f32,
    n: usize,
    out: &'a mut [u8],
}

impl Map<'_> {
    /// Raises `channel` of every texel within `reach` of (x, z) to `value(dx, dz)`.
    fn splat(&mut self, x: f32, z: f32, reach: f32, channel: usize, value: impl Fn(f32, f32) -> f32) {
        let index = |v: f32| (v / self.cell).floor().clamp(0.0, self.n as f32) as usize;
        for j in index(z - reach - self.z0)..index(z + reach - self.z0 + self.cell) {
            for i in index(x - reach - self.x0)..index(x + reach - self.x0 + self.cell) {
                let (wx, wz) = (self.x0 + (i as f32 + 0.5) * self.cell, self.z0 + (j as f32 + 0.5) * self.cell);
                let v = (value(wx - x, wz - z).clamp(0.0, 1.0) * 255.0) as u8;
                let at = (j * self.n + i) * 2 + channel;
                self.out[at] = self.out[at].max(v);
            }
        }
    }

    fn disc(&mut self, x: f32, z: f32, radius: f32, strength: f32) {
        self.splat(x, z, radius, 0, |dx, dz| strength * (1.0 - smoothstep(0.25, 1.0, dx.hypot(dz) / radius)));
    }
}

fn prop(map: &mut Map, p: &Prop) {
    let (x, z) = (p.rows[0][3], p.rows[2][3]);
    let size = (p.rows[0][0].powi(2) + p.rows[1][0].powi(2) + p.rows[2][0].powi(2)).sqrt();
    match p.info[0] as u32 {
        meadow::GREAT => {
            map.disc(x, z, 11.0, 0.45);
            map.disc(x, z, 4.0, 0.8);
        }
        s if s < meadow::TREE_SPECIES => {
            map.disc(x, z, 3.2 * size, 0.42);
            map.disc(x, z, 1.1 * size, 0.75);
        }
        meadow::ROCK => map.disc(x, z, 1.7 * size, 0.72),
        meadow::BUSH => map.disc(x, z, 1.1 * size, 0.62),
        meadow::REED => map.disc(x, z, 0.5 * size, 0.4),
        _ => map.disc(x, z, 0.22, 0.3),
    }
}

/// `n` x `n` texels of two bytes covering the square of side `size` at (x0, z0).
pub fn draw(world: &World, x0: f32, z0: f32, size: f32, n: usize, out: &mut [u8]) {
    assert!(out.len() >= n * n * 2);
    out.fill(0);
    let mut map = Map { x0, z0, cell: size / n as f32, n, out };
    for (layer, &cell) in PROP_CELL.iter().enumerate() {
        let first = |v: f32| ((v - 6.0) / cell).floor() as i32;
        let last = |v: f32| ((v + size + 6.0) / cell).floor() as i32;
        for j in first(z0)..=last(z0) {
            for i in first(x0)..=last(x0) {
                for p in &meadow::props(world, layer as u32, i, j) {
                    prop(&mut map, p);
                }
            }
        }
    }
    let Some(site) = village::site() else { return };
    site.footprints(|x, z, reach, inside| {
        // Small things and people also get a dense core right under them.
        let core = if reach < 0.6 { 1.0 } else { 0.0 };
        map.splat(x, z, reach + 0.9, 0, |dx, dz| {
            let d = inside(x + dx, z + dz);
            (0.72 * (1.0 - smoothstep(0.0, 0.9, d))).max(core * (1.0 - smoothstep(0.08, 0.48, d)))
        });
    });
    for path in PATHS {
        for pair in path.windows(2) {
            let ((ax, az), (bx, bz)) = (pair[0], pair[1]);
            let (mx, mz) = ((ax + bx) * 0.5, (az + bz) * 0.5);
            let (ex, ez) = (bx - ax, bz - az);
            let reach = ex.hypot(ez) * 0.5 + 2.0;
            map.splat(mx, mz, reach, 1, |dx, dz| {
                let (px, pz) = (mx + dx - ax, mz + dz - az);
                let t = ((px * ex + pz * ez) / (ex * ex + ez * ez)).clamp(0.0, 1.0);
                // A wandering, uneven edge.
                let wobble = noise((mx + dx) / 2.3, (mz + dz) / 2.3, 91) * 0.45;
                1.0 - smoothstep(0.45, 1.35, (px - ex * t).hypot(pz - ez * t) + wobble)
            });
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn trees_darken_the_ground_under_them() {
        let w = World { seed: 7 };
        let mut out = vec![0u8; 256 * 256 * 2];
        draw(&w, -56.0, -78.0, 64.0, 256, &mut out);
        let at = |x: f32, z: f32| out[(((z + 78.0) * 4.0) as usize * 256 + ((x + 56.0) * 4.0) as usize) * 2];
        assert!(at(-24.0, -46.0) > 180, "{}", at(-24.0, -46.0));
    }
}
