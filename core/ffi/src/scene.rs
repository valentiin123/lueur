//! The test scene: the start meadow from `lueur-core`, a few trees, a lake
//! surface and a plain white stand-in where the hero will be.

use lueur_core::world::noise::{hash2, lerp};
use lueur_core::world::terrain::{WATER_LEVEL, World};

fn unit(i: i32, j: i32, seed: u32) -> f32 {
    (hash2(i, j, seed) >> 8) as f32 / 16_777_216.0
}

/// Half width of the square of land, in metres.
pub const HALF: f32 = 110.0;

#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Vertex {
    pub position: [f32; 3],
    pub normal: [f32; 3],
    pub color: [f32; 3],
}

#[derive(Default)]
pub struct Mesh {
    pub vertices: Vec<Vertex>,
    pub indices: Vec<u32>,
}

impl Mesh {
    fn grid(&mut self, columns: u32, rows: u32, mut at: impl FnMut(f32, f32) -> Vertex) {
        let base = self.vertices.len() as u32;
        for r in 0..=rows {
            for c in 0..=columns {
                self.vertices
                    .push(at(c as f32 / columns as f32, r as f32 / rows as f32));
            }
        }
        let row = columns + 1;
        for r in 0..rows {
            for c in 0..columns {
                let a = base + r * row + c;
                self.indices
                    .extend_from_slice(&[a, a + row, a + 1, a + 1, a + row, a + row + 1]);
            }
        }
    }

    fn ellipsoid(&mut self, center: [f32; 3], radius: [f32; 3], color: [f32; 3]) {
        self.grid(32, 20, |u, v| {
            let (a, b) = (u * std::f32::consts::TAU, v * std::f32::consts::PI);
            let d = [b.sin() * a.cos(), b.cos(), b.sin() * a.sin()];
            let n = [d[0] / radius[0], d[1] / radius[1], d[2] / radius[2]];
            let l = (n[0] * n[0] + n[1] * n[1] + n[2] * n[2]).sqrt();
            Vertex {
                position: std::array::from_fn(|i| center[i] + d[i] * radius[i]),
                normal: std::array::from_fn(|i| n[i] / l),
                color,
            }
        });
    }

    fn cone(&mut self, base: [f32; 3], radius: f32, height: f32, color: [f32; 3]) {
        self.grid(10, 1, |u, v| {
            let a = u * std::f32::consts::TAU;
            let r = radius * (1.0 - v);
            let l = (height * height + radius * radius).sqrt();
            Vertex {
                position: [
                    base[0] + r * a.cos(),
                    base[1] + v * height,
                    base[2] + r * a.sin(),
                ],
                normal: [a.cos() * height / l, radius / l, a.sin() * height / l],
                color,
            }
        });
    }
}

fn mix(a: [f32; 3], b: [f32; 3], t: f32) -> [f32; 3] {
    std::array::from_fn(|i| lerp(a[i], b[i], t))
}

pub fn build(seed: u32, resolution: u32) -> Mesh {
    let world = World { seed };
    let n = resolution.clamp(8, 1024);
    let mut mesh = Mesh::default();

    mesh.grid(n, n, |u, v| {
        let (x, z) = ((u * 2.0 - 1.0) * HALF, (v * 2.0 - 1.0) * HALF);
        let h = world.height(x, z);
        let cover = world.cover(x, z, h);
        let mut color = mix([0.16, 0.36, 0.07], [0.45, 0.40, 0.12], cover.dry);
        color = mix(color, [0.07, 0.20, 0.06], cover.forest);
        color = mix(color, [0.66, 0.54, 0.34], cover.sand);
        color = mix(color, [0.90, 0.92, 0.95], cover.snow);
        Vertex {
            position: [x, h, z],
            normal: world.normal(x, z, HALF / n as f32),
            color,
        }
    });

    // Water surface, hidden under the land wherever the land is above it.
    mesh.grid(1, 1, |u, v| Vertex {
        position: [(u * 2.0 - 1.0) * HALF, WATER_LEVEL, (v * 2.0 - 1.0) * HALF],
        normal: [0.0, 1.0, 0.0],
        color: [0.03, 0.16, 0.28],
    });

    // Trees on a jittered lattice, where the core says there is forest.
    let cell = 7.0;
    let cells = (HALF / cell) as i32;
    for i in -cells..cells {
        for j in -cells..cells {
            let x = (i as f32 + unit(i, j, seed ^ 31)) * cell;
            let z = (j as f32 + unit(i, j, seed ^ 32)) * cell;
            let h = world.height(x, z);
            let forest = world.cover(x, z, h).forest;
            if h < 0.9 || x.hypot(z) < 14.0 || forest < unit(i, j, seed ^ 33) * 0.9 + 0.08 {
                continue;
            }
            let size = 0.7 + unit(i, j, seed ^ 34) * 0.8;
            mesh.cone(
                [x, h + 0.6 * size, z],
                1.7 * size,
                5.0 * size,
                [0.04, 0.17, 0.09],
            );
            mesh.cone([x, h - 0.2, z], 0.28 * size, 2.0 * size, [0.18, 0.09, 0.04]);
        }
    }

    // Stand-in for the hero: the silhouette is not approved yet.
    let ground = world.height(0.0, 0.0);
    mesh.ellipsoid(
        [0.0, ground + 0.95, 0.0],
        [0.85, 1.0, 0.85],
        [0.88, 0.87, 0.84],
    );
    for side in [-1.0f32, 1.0] {
        mesh.ellipsoid(
            [side * 0.28, ground + 1.25, 0.77],
            [0.09, 0.12, 0.08],
            [0.01, 0.01, 0.015],
        );
    }
    mesh
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn scene_is_deterministic_and_valid() {
        let (a, b) = (build(7, 64), build(7, 64));
        assert!(a.vertices == b.vertices && a.indices == b.indices);
        assert!(a.indices.len().is_multiple_of(3));
        assert!(a.indices.iter().all(|&i| (i as usize) < a.vertices.len()));
        for v in &a.vertices {
            assert!(
                v.position
                    .iter()
                    .chain(&v.normal)
                    .chain(&v.color)
                    .all(|f| f.is_finite())
            );
            let n = v.normal.iter().map(|c| c * c).sum::<f32>();
            assert!((n - 1.0).abs() < 1e-3, "{n}");
        }
    }

    #[test]
    fn has_trees_beyond_land_water_and_hero() {
        let base = 65 * 65 + 4 + 3 * 33 * 21;
        assert!(build(7, 64).vertices.len() > base);
    }

    #[test]
    fn vertex_layout_matches_the_shader() {
        assert_eq!(std::mem::size_of::<Vertex>(), 36);
    }
}
