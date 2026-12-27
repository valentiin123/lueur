//! The west wood, first zone of the map (`docs/design/carte.md`): where it
//! grows, what it leaves open, and the trunks one walks round.
//!
//! Cost: `shape` is a box test outside the wood (O(1)), a few products and one
//! noise inside; it runs when a cell or a terrain node is built, never per
//! frame. The trunks are gathered once (about 250), then a query reads 9 squares.

use std::sync::OnceLock;

use super::noise::{noise, smoothstep};
use super::scatter::{self, Kind, STRIDE};
use super::terrain::World;

/// Centre and half axes of the wood.
pub const CENTRE: (f32, f32) = (-92.0, 4.0);
pub const HALF: (f32, f32) = (48.0, 52.0);
/// Glades: x, z, radius. No tree grows there.
pub const GLADES: [(f32, f32, f32); 2] = [(-90.0, -2.0, 11.0), (-68.0, 30.0, 8.0)];
/// From the village path to the future passage, west then north-west.
pub const TRAIL: [(f32, f32); 6] =
    [(-38.0, 16.0), (-52.0, 17.0), (-66.0, 8.0), (-84.0, 0.0), (-104.0, -12.0), (-122.0, -28.0)];
/// Half width kept free of trunks: two riders pass each other (map plan).
const TRAIL_HALF: f32 = 3.0;
/// Forest cover in the thick of the wood.
const THICK: f32 = 0.55;

fn inside_box(x: f32, z: f32) -> bool {
    (x - CENTRE.0).abs() < HALF.0 * 1.2 && (z - CENTRE.1).abs() < HALF.1 * 1.2
}

/// 1 in the wood, 0 outside, with a ragged edge a dozen metres wide.
pub fn weight(x: f32, z: f32) -> f32 {
    if !inside_box(x, z) {
        return 0.0;
    }
    let r = ((x - CENTRE.0) / HALF.0).hypot((z - CENTRE.1) / HALF.1) + noise(x / 13.0, z / 13.0, 401) * 0.14;
    smoothstep(1.08, 0.82, r)
}

fn trail_distance(x: f32, z: f32) -> f32 {
    TRAIL.windows(2).fold(f32::MAX, |best, pair| {
        let ((ax, az), (bx, bz)) = (pair[0], pair[1]);
        let (ex, ez) = (bx - ax, bz - az);
        let t = (((x - ax) * ex + (z - az) * ez) / (ex * ex + ez * ez)).clamp(0.0, 1.0);
        best.min((x - ax - ex * t).hypot(z - az - ez * t))
    })
}

/// Trail and glades: 0 where no tree may stand, 1 away from them.
pub fn open(x: f32, z: f32) -> f32 {
    if !inside_box(x, z) {
        return 1.0;
    }
    GLADES.iter().fold(smoothstep(TRAIL_HALF, TRAIL_HALF + 3.0, trail_distance(x, z)), |o, &(gx, gz, r)| {
        o.min(smoothstep(r, r + 5.0, (x - gx).hypot(z - gz)))
    })
}

/// Forest cover once the wood is planted over the `natural` one.
pub fn shape(x: f32, z: f32, natural: f32) -> f32 {
    let w = weight(x, z);
    if w <= 0.0 {
        return natural;
    }
    natural + (THICK * open(x, z) - natural) * w
}

/// Side of a square of the trunk grid: more than a trunk and a walker.
const SQUARE: f32 = 4.0;
/// Trunk radius of a tree of scale 1.
const TRUNK: f32 = 0.3;

pub struct Trunks {
    low: (f32, f32),
    wide: usize,
    squares: Vec<Vec<[f32; 3]>>,
}

impl Trunks {
    fn new(world: &World) -> Self {
        let low = (CENTRE.0 - HALF.0 * 1.2, CENTRE.1 - HALF.1 * 1.2);
        let wide = (HALF.0 * 2.4 / SQUARE).ceil() as usize + 1;
        let deep = (HALF.1 * 2.4 / SQUARE).ceil() as usize + 1;
        let mut squares = vec![Vec::new(); wide * deep];
        let cell = super::meadow::PROP_CELL[0];
        let village = crate::village::site();
        for j in (low.1 / cell).floor() as i32..=((low.1 + HALF.1 * 2.4) / cell).floor() as i32 {
            for i in (low.0 / cell).floor() as i32..=((low.0 + HALF.0 * 2.4) / cell).floor() as i32 {
                let (x0, z0) = (i as f32 * cell, j as f32 * cell);
                for species in scatter::build(world, Kind::Trees, x0, z0, cell) {
                    for p in species.chunks_exact(STRIDE) {
                        let (x, z) = (x0 + p[3], z0 + p[11]);
                        // Same rule as `meadow::props`: none through the village.
                        if weight(x, z) <= 0.0 || village.is_some_and(|v| v.outside(x, z) <= 2.5) {
                            continue;
                        }
                        let (a, b) = (((x - low.0) / SQUARE) as usize, ((z - low.1) / SQUARE) as usize);
                        if a < wide && b < deep {
                            squares[b * wide + a].push([x, z, TRUNK * p[0].hypot(p[8])]);
                        }
                    }
                }
            }
        }
        Self { low, wide, squares }
    }

    /// Trunks of the 3 x 3 squares around (x, z).
    pub fn near(&self, x: f32, z: f32) -> impl Iterator<Item = [f32; 3]> + '_ {
        let (a, b) = (((x - self.low.0) / SQUARE).floor() as i64, ((z - self.low.1) / SQUARE).floor() as i64);
        (b - 1..=b + 1)
            .flat_map(move |j| (a - 1..=a + 1).map(move |i| (i, j)))
            .filter(|&(i, j)| i >= 0 && j >= 0 && (i as usize) < self.wide)
            .filter_map(|(i, j)| self.squares.get(j as usize * self.wide + i as usize))
            .flatten()
            .copied()
    }

    pub fn all(&self) -> impl Iterator<Item = [f32; 3]> + '_ {
        self.squares.iter().flatten().copied()
    }

    /// (x, z) pushed out of every trunk a body of `radius` overlaps.
    pub fn push(&self, mut x: f32, mut z: f32, radius: f32) -> (f32, f32) {
        if !inside_box(x, z) {
            return (x, z);
        }
        for [cx, cz, r] in self.near(x, z) {
            let (dx, dz) = (x - cx, z - cz);
            let (d, r) = (dx.hypot(dz), r + radius);
            if d < r && d > 1e-4 {
                (x, z) = (cx + dx / d * r, cz + dz / d * r);
            }
        }
        (x, z)
    }
}

/// The trunks of the game's world, gathered on the first call.
pub fn trunks(world: &World) -> &'static Trunks {
    static TRUNKS: OnceLock<Trunks> = OnceLock::new();
    TRUNKS.get_or_init(|| Trunks::new(world))
}

#[cfg(test)]
mod tests {
    use super::*;

    const W: World = World { seed: crate::game::SEED };

    #[test]
    fn the_wood_is_dense_dry_and_open_on_its_trail_and_glades() {
        let (mut wet, mut all) = (0, 0);
        for i in -48..=48 {
            for j in -52..=52 {
                let (x, z) = (CENTRE.0 + i as f32, CENTRE.1 + j as f32);
                if weight(x, z) > 0.99 {
                    all += 1;
                    wet += u32::from(W.height(x, z) < 0.9);
                }
            }
        }
        assert!(wet * 20 < all, "{wet} wet of {all}");
        for (x, z) in TRAIL.into_iter().skip(1).chain(GLADES.map(|g| (g.0, g.1))) {
            assert_eq!(open(x, z), 0.0);
        }
        let trees: Vec<_> = trunks(&W).all().collect();
        assert!((120..=320).contains(&trees.len()), "{}", trees.len());
        assert!(trees.iter().all(|&[x, z, _]| trail_distance(x, z) > TRAIL_HALF), "tree on the trail");
    }

    #[test]
    fn the_edge_is_progressive_and_the_village_side_untouched() {
        for i in 0..2000 {
            let x = -170.0 + i as f32 * 0.1;
            assert!((weight(x, 4.0) - weight(x + 0.1, 4.0)).abs() < 0.08, "{x}");
        }
        assert_eq!(shape(0.0, 0.0, 0.25), 0.25);
        assert_eq!(weight(-12.0, 28.0), 0.0);
    }

    #[test]
    fn a_walker_is_pushed_out_of_a_trunk() {
        let t = trunks(&W);
        let [x, z, r] = t.all().next().unwrap();
        let (px, pz) = t.push(x + 0.05, z, 0.3);
        assert!((px - x).hypot(pz - z) >= r + 0.3 - 1e-3);
    }
}
