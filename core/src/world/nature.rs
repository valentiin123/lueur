//! The photoscanned kit on the core side: what each kit is, which one stands in
//! for a procedural plant, and the small details scattered near the walker.
//!
//! Cost: a substitution is done once when a cell is generated (O(plants)); the
//! details are one jittered grid of 64 candidates per 8 m square, built once and
//! cached like every other cell. Nothing here runs per frame.

use super::noise::hash2;
use super::terrain::World;
use super::meadow::Prop;

/// Classes a kit can have (`Nature.swift` derives them from the kit names).
pub const BROAD: u32 = 0;
pub const CONIFER: u32 = 1;
pub const SMALL_TREE: u32 = 2;
pub const SHRUB: u32 = 3;
/// Unused: meadow flowers keep their procedural meshes.
pub const FLOWERS: u32 = 4;
pub const ROCK: u32 = 5;
pub const TUFT: u32 = 6;
pub const PLANT: u32 = 7;
pub const MOSS: u32 = 8;
pub const PEBBLE: u32 = 9;
pub const LOG: u32 = 10;
pub const TWIGS: u32 = 11;
pub const LITTER: u32 = 12;
pub const SEEDLING: u32 = 13;
pub const CLASSES: usize = 14;

#[repr(C)]
#[derive(Clone, Copy, Debug)]
pub struct Kit {
    pub class: u32,
    /// Mesh levels of detail (2 or 3).
    pub meshes: u32,
    pub impostor: u32,
    pub triangles: [u32; 3],
    pub vertices: [u32; 3],
    /// Distances where the next level takes over.
    pub distances: [f32; 2],
    /// Distance where the kit is gone, 0 for the plants it replaces.
    pub far: f32,
    pub height: f32,
    pub radius: f32,
    /// Farthest the geometry goes from its origin, horizontally (cook).
    pub reach: f32,
    /// Box of the geometry of its mesh levels, from its origin (cook).
    pub low: [f32; 3],
    pub high: [f32; 3],
}

/// Side of a detail cell and how far they are loaded.
pub const DETAIL_CELL: f32 = 8.0;
pub const DETAIL_RADIUS: f32 = 48.0;

pub fn pools(kits: &[Kit]) -> [Vec<u32>; CLASSES] {
    let mut out: [Vec<u32>; CLASSES] = Default::default();
    for (i, k) in kits.iter().enumerate() {
        out[(k.class as usize).min(CLASSES - 1)].push(i as u32);
    }
    out
}

/// A number in 0..1 that stays with the place.
fn roll(x: f32, z: f32, salt: u32) -> f32 {
    (hash2((x * 16.0).floor() as i32, (z * 16.0).floor() as i32, salt) & 0xffff) as f32 / 65536.0
}

fn pick(pool: &[u32], x: f32, z: f32) -> Option<u32> {
    (!pool.is_empty()).then(|| pool[(roll(x, z, 911) * pool.len() as f32) as usize % pool.len()])
}

/// The kit that stands in for a procedural plant of `species` at (x, z).
pub fn substitute(pools: &[Vec<u32>; CLASSES], species: u32, x: f32, z: f32) -> Option<u32> {
    let class = match species {
        0 => BROAD,
        1 => CONIFER,
        2 => SMALL_TREE,
        4 => ROCK,
        9 => SHRUB,
        // The great tree, the reeds and the meadow flowers keep their own
        // meshes (the scanned flowers are too heavy for thousands of them;
        // they grow among the details).
        _ => return None,
    };
    pick(&pools[class as usize], x, z)
}

/// What the ground is like where a detail may grow.
#[derive(Clone, Copy)]
pub struct Spot {
    pub height: f32,
    pub forest: f32,
    pub village: bool,
    pub path: bool,
}

/// Small things of one square of ground. `spot` returns `None` where nothing
/// may lie (water, walls, steep slopes). `first` is the species of kit 0.
pub fn details(world: &World, kits: &[Kit], pools: &[Vec<u32>; CLASSES], first: u32, cx: i32, cz: i32,
               spot: impl Fn(f32, f32) -> Option<Spot>) -> Vec<Prop> {
    let mut out = Vec::new();
    let mut rng = hash2(cx, cz, world.seed ^ 0x2545_f491) | 1;
    let mut next = move || {
        rng ^= rng << 13;
        rng ^= rng >> 17;
        rng ^= rng << 5;
        (rng >> 8) as f32 / 16_777_216.0
    };
    for j in 0..8 {
        for i in 0..8 {
            let x = (cx as f32 + (i as f32 + next()) / 8.0) * DETAIL_CELL;
            let z = (cz as f32 + (j as f32 + next()) / 8.0) * DETAIL_CELL;
            let (r, size, yaw, variant) = (next(), next(), next(), next());
            let Some(s) = spot(x, z) else { continue };
            // Cumulated chances per square metre of each family.
            let f = s.forest;
            let chances: &[(u32, f32)] = &if s.path {
                [(PEBBLE, 0.30), (LITTER, 0.05), (TUFT, 0.0), (PLANT, 0.0), (MOSS, 0.0), (TWIGS, 0.02), (SEEDLING, 0.0), (LOG, 0.0)]
            } else if s.village {
                [(PEBBLE, 0.08), (LITTER, 0.06), (TUFT, 0.32), (PLANT, 0.07), (MOSS, 0.03), (TWIGS, 0.01), (SEEDLING, 0.01), (LOG, 0.0)]
            } else {
                [(PEBBLE, 0.05), (LITTER, 0.04 + f * 0.30), (TUFT, 0.55 * (1.0 - f * 0.6)), (PLANT, 0.05 + f * 0.10),
                 (MOSS, f * 0.07), (TWIGS, 0.008 + f * 0.04), (SEEDLING, 0.01 + f * 0.04), (LOG, f * 0.006)]
            };
            let mut left = r;
            let Some(class) = chances.iter().find(|&&(_, p)| {
                let hit = left < p;
                left -= p;
                hit
            }) else { continue };
            let pool = &pools[class.0 as usize];
            if pool.is_empty() {
                continue;
            }
            let kit = pool[(variant * pool.len() as f32) as usize % pool.len()];
            let k = &kits[kit as usize];
            let scale = 0.75 + size * 0.55;
            let (sin, cos) = (yaw * std::f32::consts::TAU).sin_cos();
            // Slightly sunk, so that nothing floats on a slope.
            let y = s.height - 0.015 - k.height * scale * 0.04;
            out.push(Prop {
                rows: [[cos * scale, 0.0, sin * scale, x], [0.0, scale, 0.0, y], [-sin * scale, 0.0, cos * scale, z]],
                info: [(first + kit) as f32, roll(x, z, 77), 0.0, 0.0],
            });
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    pub fn kit(class: u32) -> Kit {
        Kit { class, meshes: 2, impostor: 0, triangles: [600, 200, 0], vertices: [1000, 340, 0], distances: [9.0, 20.0], far: 40.0, height: 0.2, radius: 0.15, reach: 0.15, low: [-0.15, 0.0, -0.15], high: [0.15, 0.2, 0.15] }
    }

    #[test]
    fn details_are_deterministic_and_keep_off_forbidden_ground() {
        let kits: Vec<Kit> = (0..CLASSES as u32).map(kit).collect();
        let p = pools(&kits);
        let w = World { seed: 7 };
        let spot = |x: f32, _: f32| (x < 4.0).then_some(Spot { height: 1.0, forest: 0.3, village: false, path: false });
        let a = details(&w, &kits, &p, 11, 0, 0, spot);
        assert_eq!(a, details(&w, &kits, &p, 11, 0, 0, spot));
        assert!(a.len() > 8 && a.len() <= 32, "{}", a.len());
        assert!(a.iter().all(|d| d.rows[0][3] < 4.0 && d.info[0] >= 11.0));
    }
}
