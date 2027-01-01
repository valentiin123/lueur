//! What stops the walker in the open: every tree and boulder the world scatters,
//! the great tree, and what the village built beyond its square.
//!
//! Cost (docs/tech/collisions.md): one cell of 64 m is gathered when the walker
//! first comes near it and the last `KEPT` stay; a query reads at most four of
//! them and rejects each shape on one axis. Nothing is allocated in between.

use std::cell::RefCell;
use std::rc::Rc;

use super::flora;
use super::meadow::PROP_CELL;
use super::scatter::{self, Kind, STRIDE};
use super::terrain::{GREAT_TREE, World};

/// Rise walked onto without jumping (`village::walk::STEP`).
const STEP: f32 = crate::village::walk::STEP;
/// The body kept out of a trunk, and out of the flank of a rock.
const BODY: f32 = 0.36;
const FOOT: f32 = 0.25;
/// No shape reaches further than this from its centre.
const REACH: f32 = 6.0;
const KEPT: usize = 9;
/// Trunk radius at the height of the body, per unit of scale, by tree species
/// (broadleaf, conifer with its low branches, birch).
const TRUNK: [f32; 3] = [0.36, 0.5, 0.28];
const GREAT_TRUNK: f32 = 1.55;

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Solid {
    /// An upright that cannot be jumped over.
    Trunk { x: f32, z: f32, radius: f32 },
    /// A dome: walked onto where low, a wall where its flank is above a step.
    Rock { x: f32, z: f32, radius: f32, middle: f32, rise: f32 },
}

impl Solid {
    pub fn centre(&self) -> [f32; 2] {
        match *self {
            Self::Trunk { x, z, .. } | Self::Rock { x, z, .. } => [x, z],
        }
    }

    /// The height this puts under a body at (x, z): infinite in a trunk.
    pub fn top(&self, x: f32, z: f32) -> Option<f32> {
        let (radius, room) = match *self {
            Self::Trunk { radius, .. } => (radius, BODY),
            Self::Rock { radius, .. } => (radius, FOOT),
        };
        let [cx, cz] = self.centre();
        let (dx, dz, reach) = (x - cx, z - cz, radius + room);
        if dx.abs() >= reach || dz.abs() >= reach {
            return None;
        }
        let d = dx.hypot(dz);
        match *self {
            Self::Trunk { .. } => (d < reach).then_some(f32::INFINITY),
            Self::Rock { middle, rise, .. } => {
                let d = (d - room).max(0.0) / radius;
                (d < 1.0).then(|| middle + rise * (1.0 - d * d).sqrt())
            }
        }
    }
}

/// A tree as climbing will need it: where it stands and how it was turned.
#[derive(Clone, Copy, Debug)]
pub struct Tree {
    /// 0 broadleaf, 1 conifer, 2 birch, 3 the great tree.
    pub species: u32,
    /// Foot of the trunk in the world.
    pub base: [f32; 3],
    pub yaw: f32,
    /// Across and up.
    pub scale: [f32; 2],
    pub radius: f32,
}

impl Tree {
    /// Limbs that can bear a walker, from the fork out, in the world: start,
    /// end, radius. Those of the procedural mesh; none for a conifer.
    pub fn limbs(&self) -> impl Iterator<Item = ([f32; 3], [f32; 3], f32)> + '_ {
        let (sin, cos) = self.yaw.sin_cos();
        let place = move |p: [f32; 3]| {
            let (x, z) = (p[0] * self.scale[0], p[2] * self.scale[0]);
            [self.base[0] + cos * x + sin * z, self.base[1] + p[1] * self.scale[1], self.base[2] - sin * x + cos * z]
        };
        flora::limbs(self.species).into_iter().map(move |(a, b, r)| (place(a), place(b), r * self.scale[0]))
    }
}

fn length(p: &[f32], k: usize) -> f32 {
    (p[k] * p[k] + p[k + 4] * p[k + 4] + p[k + 8] * p[k + 8]).sqrt()
}

/// The scattered trees of one square, the great tree included.
pub fn trees(world: &World, x0: f32, z0: f32, size: f32) -> Vec<Tree> {
    let mut out = Vec::new();
    for (species, buffer) in scatter::build(world, Kind::Trees, x0, z0, size).iter().enumerate() {
        for p in buffer.chunks_exact(STRIDE) {
            let scale = [length(p, 0), length(p, 1)];
            let base = [x0 + p[3], p[7], z0 + p[11]];
            let yaw = (-p[8]).atan2(p[0]);
            out.push(Tree { species: species as u32, base, yaw, scale, radius: TRUNK[species.min(2)] * scale[0] });
        }
    }
    let (x, z) = GREAT_TREE;
    if (x0..x0 + size).contains(&x) && (z0..z0 + size).contains(&z) {
        out.push(Tree { species: 3, base: [x, world.height(x, z) - 0.3, z], yaw: 0.0, scale: [1.0; 2], radius: GREAT_TRUNK });
    }
    out
}

/// The shapes of one square of the world.
fn gather(world: &World, i: i32, j: i32) -> Vec<Solid> {
    let size = PROP_CELL[0];
    let (x0, z0) = (i as f32 * size, j as f32 * size);
    let village = crate::village::site();
    // Same rule as `meadow::props`: nothing scattered grows through the village.
    let open = |x: f32, z: f32| village.is_none_or(|v| v.outside(x, z) > 2.5);
    let mut out: Vec<Solid> = trees(world, x0, z0, size)
        .into_iter()
        .filter(|t| open(t.base[0], t.base[2]))
        .map(|t| Solid::Trunk { x: t.base[0], z: t.base[2], radius: t.radius })
        .collect();
    // Species 3, the pebbles, are lower than a step.
    for buffer in scatter::build(world, Kind::Rocks, x0, z0, size).iter().take(3) {
        for p in buffer.chunks_exact(STRIDE) {
            let (x, z, across, up) = (x0 + p[3], z0 + p[11], length(p, 0), length(p, 1));
            let solid = Solid::Rock { x, z, radius: 0.95 * across, middle: p[7] + 0.35 * up, rise: 0.72 * up };
            // The smallest stay under a step above their own ground.
            if open(x, z) && 0.89 * up > STEP * 0.5 {
                out.push(solid);
            }
        }
    }
    if let Some(v) = village {
        out.extend(v.far_solids().iter().filter(|c| (x0..x0 + size).contains(&c[0]) && (z0..z0 + size).contains(&c[1])).map(|&[x, z, radius]| Solid::Trunk { x, z, radius }));
    }
    out
}

type Cached = ((u32, i32, i32), Rc<Vec<Solid>>);

thread_local! {
    static CELLS: RefCell<Vec<Cached>> = const { RefCell::new(Vec::new()) };
}

fn cell(world: &World, i: i32, j: i32) -> Rc<Vec<Solid>> {
    let key = (world.seed, i, j);
    CELLS.with_borrow_mut(|cells| {
        // The most recently read is kept last.
        if let Some(k) = cells.iter().rposition(|c| c.0 == key) {
            cells[k..].rotate_left(1);
        } else {
            if cells.len() == KEPT {
                cells.remove(0);
            }
            cells.push((key, Rc::new(gather(world, i, j))));
        }
        cells[cells.len() - 1].1.clone()
    })
}

/// Calls `each` on every shape that may reach (x, z).
pub fn near(world: &World, x: f32, z: f32, mut each: impl FnMut(&Solid)) {
    let size = PROP_CELL[0];
    let range = |v: f32| ((v - REACH) / size).floor() as i32..=((v + REACH) / size).floor() as i32;
    for j in range(z) {
        for i in range(x) {
            cell(world, i, j).iter().for_each(&mut each);
        }
    }
}

/// Highest rock a walker with its feet at `feet` stands on at (x, z).
pub fn support(world: &World, x: f32, z: f32, feet: f32) -> f32 {
    let mut out = f32::NEG_INFINITY;
    near(world, x, z, |s| {
        if let Some(top) = s.top(x, z).filter(|&t| t <= feet + STEP) {
            out = out.max(top);
        }
    });
    out
}

/// Whether the walker may be at (x, z) with its feet at `feet`.
pub fn free(world: &World, x: f32, z: f32, feet: f32) -> bool {
    let mut open = true;
    near(world, x, z, |s| open &= s.top(x, z).is_none_or(|t| t <= feet + STEP));
    open
}

/// Where a move from `from` towards `to` ends: there if it is free, else turned
/// along what is in the way, else nowhere. A free place is only ever left for a
/// free one, so the walker is never inside a shape nor shut in by two.
pub fn slide(world: &World, from: (f32, f32), to: (f32, f32), feet: f32) -> (f32, f32) {
    // Already inside (put there by something else): any way is a way out.
    if free(world, to.0, to.1, feet) || !free(world, from.0, from.1, feet) {
        return to;
    }
    let (dx, dz) = (to.0 - from.0, to.1 - from.1);
    for angle in [0.52_f32, -0.52, 1.05, -1.05, 1.4, -1.4] {
        let (sin, cos) = angle.sin_cos();
        let (x, z) = (from.0 + (dx * cos - dz * sin) * cos, from.1 + (dx * sin + dz * cos) * cos);
        if free(world, x, z, feet) {
            return (x, z);
        }
    }
    from
}

/// The free place nearest to (x, z), for a walker put down by hand.
pub fn nearest_free(world: &World, x: f32, z: f32, feet: f32) -> (f32, f32) {
    if free(world, x, z, feet) {
        return (x, z);
    }
    for ring in 1..40 {
        for k in 0..16 {
            let (sin, cos) = (k as f32 * std::f32::consts::TAU / 16.0).sin_cos();
            let (px, pz) = (x + cos * ring as f32 * 0.2, z + sin * ring as f32 * 0.2);
            if free(world, px, pz, feet) {
                return (px, pz);
            }
        }
    }
    (x, z)
}
