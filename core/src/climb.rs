//! The trees a walker can climb: the only things that can be held, so no wall
//! ever is. Algorithm and cost: `docs/tech/grimpe.md`.

use std::cell::Cell;

use crate::math::V3;
use crate::village;
use crate::world::meadow::PROP_CELL;
use crate::world::solids::{self, Solid};
use crate::world::terrain::World;

/// How far beyond its collision circle a trunk is still caught.
pub const CATCH: f32 = 0.25;
/// The body kept out of a trunk (`solids`).
const BODY: f32 = 0.36;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Tree {
    /// Foot of the trunk and where it forks, world.
    pub foot: V3,
    pub fork: V3,
    /// Of the bark, at the foot and at the fork.
    pub radius: [f32; 2],
    /// Distance from the axis at which the walker is clear of the trunk.
    pub clear: f32,
    /// End of the limb to walk out on, if any bears.
    pub limb: Option<V3>,
}

impl Tree {
    /// Share of the way from the foot to the fork at height `y`.
    fn up(&self, y: f32) -> f32 {
        ((y - self.foot[1]) / (self.fork[1] - self.foot[1]).max(0.1)).clamp(0.0, 1.0)
    }

    /// Axis (x, z) and radius of the trunk at height `y`.
    pub fn at(&self, y: f32) -> ([f32; 2], f32) {
        let t = self.up(y);
        let mix = |a: f32, b: f32| a + (b - a) * t;
        ([mix(self.foot[0], self.fork[0]), mix(self.foot[2], self.fork[2])], mix(self.radius[0], self.radius[1]))
    }
}

/// The limb the most towards `side` (unit, level) and the least steep.
fn choose(fork: V3, ends: impl Iterator<Item = V3>, side: [f32; 2]) -> Option<V3> {
    let score = |e: &V3| {
        let d: V3 = std::array::from_fn(|c| e[c] - fork[c]);
        let level = d[0].hypot(d[2]).max(1e-3);
        (d[0] * side[0] + d[2] * side[1]) / level - d[1].abs() / level
    };
    ends.filter(|e| (e[0] - fork[0]).hypot(e[2] - fork[2]) > 0.4 && e[1] - fork[1] < 2.0 * (e[0] - fork[0]).hypot(e[2] - fork[2]))
        .max_by(|a, b| score(a).total_cmp(&score(b)))
}

/// A tree of the scatter, in the measures of its procedural mesh (`flora.rs`).
fn scattered(t: &solids::Tree, side: [f32; 2]) -> Tree {
    let [sx, sy] = t.scale;
    // Bark radius at the foot and at the fork, and fork height, per unit.
    let (low, high, rise) = match t.species {
        1 => (0.26, 0.17, 4.0),
        2 => (0.17, 0.105, 0.48 * 8.0),
        3 => (1.25, 0.775, 0.48 * 21.0),
        _ => (0.3, 0.186, 0.48 * 7.5),
    };
    let first = t.limbs().next().map(|l| l.0);
    let fork = first.unwrap_or([t.base[0], t.base[1] + rise * sy, t.base[2]]);
    let clear = if t.species == 3 { 1.55 } else { [0.36, 0.5, 0.28][t.species as usize] * sx } + BODY + 0.05;
    Tree { foot: t.base, fork, radius: [low * sx, high * sx], clear, limb: choose(fork, t.limbs().map(|l| l.1), side) }
}

thread_local! {
    /// The last scattered trunk looked up: sowing its square again allocates.
    static LAST: Cell<Option<(u32, [f32; 2], solids::Tree)>> = const { Cell::new(None) };
}

/// The scattered tree standing at (x, z), from the same square as its circle
/// (`solids::gather`): a smaller square would sow other trees.
fn sown(world: &World, x: f32, z: f32) -> Option<solids::Tree> {
    if let Some((seed, at, tree)) = LAST.get() {
        if seed == world.seed && at == [x, z] {
            return Some(tree);
        }
    }
    let size = PROP_CELL[0];
    let (x0, z0) = ((x / size).floor() * size, (z / size).floor() * size);
    let tree = solids::trees(world, x0, z0, size).into_iter().find(|t| (t.base[0] - x).hypot(t.base[2] - z) < 0.05)?;
    LAST.set(Some((world.seed, [x, z], tree)));
    Some(tree)
}

fn level(x: f32, z: f32) -> [f32; 2] {
    let d = x.hypot(z).max(1e-4);
    [x / d, z / d]
}

/// The tree within catching distance of (x, z), its limb taken towards the
/// walker. Allocates only when a scattered trunk is at hand.
pub fn find(world: &World, x: f32, z: f32) -> Option<Tree> {
    if let Some(v) = village::site() {
        for c in v.climbs() {
            let away = (x - c.foot[0]).hypot(z - c.foot[2]);
            if away < c.clear + CATCH {
                let side = level(x - c.foot[0], z - c.foot[2]);
                return Some(Tree { foot: c.foot, fork: c.fork, radius: c.radius, clear: c.clear, limb: choose(c.fork, c.limbs.into_iter(), side) });
            }
        }
    }
    let mut hit = None;
    solids::near(world, x, z, |s| {
        if let Solid::Trunk { x: tx, z: tz, radius } = *s {
            if (x - tx).hypot(z - tz) < radius + BODY + CATCH {
                hit = Some([tx, tz]);
            }
        }
    });
    let [tx, tz] = hit?;
    let tree = sown(world, tx, tz)?;
    Some(scattered(&tree, level(x - tx, z - tz)))
}
