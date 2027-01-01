//! Holding a tree: caught in a jump, up and down the trunk, round it, out on a
//! limb, and away. The same finger as the jump; walls are never held
//! (`climb.rs`). `docs/tech/grimpe.md`.

use std::f32::consts::{PI, TAU};

use super::{JUMP, Player, forward, support};
use crate::climb::{self, Tree};
use crate::math::V3;
use crate::pompli::Hold;
use crate::village;
use crate::world::noise::smoothstep;
use crate::world::solids;
use crate::world::terrain::{WATER_LEVEL, World};

/// m/s up and down the trunk, radians a second round it, m/s along a limb.
const UP: f32 = 0.7;
const DOWN: f32 = 1.2;
const ROUND: f32 = 1.6;
const ALONG: f32 = 0.8;
/// Gap between the bark and his axis.
const GAP: f32 = 0.25;
/// Height climbed in one cycle of the hands, and the highest hold over the feet.
pub const CYCLE: f32 = 0.28;
const GRIP_UP: f32 = 0.44;
/// How far aside of his middle the hands hold, round the bark: out of his
/// silhouette, where the arms are seen.
const WIDE: f32 = 0.23;
/// Seconds to reach the bark, and to pass between trunk and limb.
const CATCH: f32 = 0.12;
const PASS: f32 = 0.45;
/// Where a limb is walked, as shares of its length.
const LIMB: (f32, f32) = (0.22, 0.85);

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Place {
    Trunk,
    /// From the trunk onto the limb (`up`) or back.
    Pass { up: bool, t: f32 },
    Limb,
}

#[derive(Clone, Copy, Debug)]
pub struct Grip {
    pub tree: Tree,
    pub place: Place,
    /// Seconds since the catch, and where the feet were then.
    age: f32,
    from: V3,
    /// Height of the feet on the trunk, and the side he is on.
    height: f32,
    angle: f32,
    along: f32,
    /// Seconds still on the limb, and pushing past the top.
    still: f32,
    over: f32,
    /// The stick must be let go before it moves him again.
    latch: bool,
    /// Moving on the limb: distance walked.
    walked: f32,
    heading: f32,
}

impl Grip {
    /// Highest the feet go on the trunk.
    fn top(&self) -> f32 {
        (self.tree.fork[1] - 0.35).max(self.tree.foot[1] + 0.3)
    }

    /// Feet on the trunk at `height` and `angle`.
    fn on_trunk(&self, height: f32, angle: f32) -> V3 {
        let ([x, z], radius) = self.tree.at(height);
        let (sin, cos) = angle.sin_cos();
        [x + sin * (radius + GAP), height, z + cos * (radius + GAP)]
    }

    fn on_limb(&self, along: f32) -> V3 {
        let (a, b) = (self.tree.fork, self.tree.limb.unwrap_or(self.tree.fork));
        std::array::from_fn(|c| a[c] + (b[c] - a[c]) * along + if c == 1 { 0.06 } else { 0.0 })
    }

    /// Furthest walked out: a steep limb is not followed far up.
    fn end(&self) -> f32 {
        let rise = self.tree.limb.map_or(0.0, |b| (b[1] - self.tree.fork[1]).abs());
        LIMB.1.min(LIMB.0 + 0.7 / rise.max(0.1))
    }

    /// World point held by hand `i` (0 left), feet at `feet`.
    pub fn hand(&self, i: usize, feet: V3) -> V3 {
        let side = if i == 0 { -1.0 } else { 1.0 };
        // A hold stays put while its hand bears (70 % of the cycle), then the
        // hand goes up to the next one; the other hand is half a cycle apart.
        let u = (feet[1] - self.tree.foot[1]) / CYCLE + 0.5 * i as f32;
        let (n, f) = (u.floor(), u - u.floor());
        let reach = smoothstep(0.7, 1.0, f);
        let y = self.tree.foot[1] + (n + reach - 0.5 * i as f32) * CYCLE + GRIP_UP;
        let ([x, z], radius) = self.tree.at(y);
        // Round the bark from the side he is on.
        let (dx, dz) = (feet[0] - x, feet[2] - z);
        let angle = dx.atan2(dz) - side * (WIDE / radius).min(0.87).asin();
        // Off the bark while it moves.
        let out = radius + 0.05 * (PI * reach).sin();
        let (dx, dz) = (angle.sin(), angle.cos());
        [x + dx * out, y, z + dz * out]
    }
}

fn turn_to(from: f32, to: f32, most: f32) -> f32 {
    from + ((to - from + PI).rem_euclid(TAU) - PI).clamp(-most, most)
}

impl Player {
    /// The tree being held, if any.
    pub fn grip(&self) -> Option<&Grip> {
        self.grip.as_ref()
    }

    /// In a jump, pushing towards a trunk within reach: he holds on.
    pub(super) fn catch(&mut self, world: &World, stick: [f32; 2]) {
        let push = stick[0].hypot(stick[1]);
        if self.grounded || self.regrab > 0.0 || push < 0.5 {
            return;
        }
        let Some(tree) = climb::find(world, self.x, self.z) else { return };
        let ([x, z], _) = tree.at(self.height);
        let (f, dx, dz) = (forward(self.heading), x - self.x, z - self.z);
        let want = [-f[1] * stick[0] + f[0] * stick[1], f[0] * stick[0] + f[1] * stick[1]];
        let facing = (want[0] * dx + want[1] * dz) / (push * dx.hypot(dz).max(1e-4));
        let above = self.height - tree.foot[1];
        let mut grip = Grip {
            tree,
            place: Place::Trunk,
            age: 0.0,
            from: self.feet(),
            height: self.height,
            angle: (-dx).atan2(-dz),
            along: LIMB.0,
            still: 0.0,
            over: 0.0,
            latch: false,
            walked: 0.0,
            heading: dx.atan2(dz),
        };
        if facing < 0.7 || above < 0.15 || self.height > grip.top() + 0.3 {
            return;
        }
        grip.height = grip.height.min(grip.top());
        (self.grip, self.velocity, self.rise, self.grounded, self.way_out, self.leaving) = (Some(grip), [0.0; 2], 0.0, true, None, None);
    }

    /// One step while holding on. `stick` up and down climbs, sideways goes round.
    pub(super) fn climb(&mut self, world: &World, dt: f32, stick: [f32; 2]) {
        let Some(mut g) = self.grip else { return };
        g.age += dt;
        let push = stick[0].hypot(stick[1]);
        g.latch &= push > 0.3;
        let dead = |v: f32| if v.abs() < 0.25 || g.latch { 0.0 } else { v };
        let (side, ahead) = (dead(stick[0]), dead(stick[1]));
        self.buffer = 0.0;
        if std::mem::take(&mut self.pressed) && g.age > CATCH {
            return self.leap(g, stick);
        }
        let at = match g.place {
            Place::Trunk => {
                let speed = if ahead > 0.0 { UP } else { DOWN };
                if g.age > CATCH {
                    g.height = (g.height + ahead * speed * dt).min(g.top());
                    g.angle = (g.angle + side * ROUND * dt).rem_euclid(TAU);
                }
                // The foot of the trunk: let go.
                let ground = support(world, self.x, self.z, self.height).max(g.tree.foot[1].min(self.height));
                if g.height <= ground && ahead < 0.0 {
                    return self.let_go(world, g, ground);
                }
                g.height = g.height.max(ground);
                g.over = if ahead > 0.5 && g.height >= g.top() && g.tree.limb.is_some() { g.over + dt } else { 0.0 };
                if g.over > 0.2 {
                    (g.place, g.over) = (Place::Pass { up: true, t: 0.0 }, 0.0);
                }
                let to = g.on_trunk(g.height, g.angle);
                let k = smoothstep(0.0, CATCH, g.age);
                let ([x, z], _) = g.tree.at(g.height);
                g.heading = (x - to[0]).atan2(z - to[2]);
                std::array::from_fn(|c| g.from[c] + (to[c] - g.from[c]) * k)
            }
            Place::Pass { up, t } => {
                let t = (t + dt / PASS).min(1.0);
                let (a, b) = (g.on_trunk(g.top(), g.angle), g.on_limb(LIMB.0));
                let (a, b, k) = if up { (a, b, t) } else { (b, a, t) };
                // Up first, then across, so the fork is not passed through.
                let (rise, go) = if up { (smoothstep(0.0, 0.7, k), smoothstep(0.35, 1.0, k)) } else { (smoothstep(0.35, 1.0, k), smoothstep(0.0, 0.65, k)) };
                let hop = 0.15 * (PI * k).sin();
                let at = [a[0] + (b[0] - a[0]) * go, a[1] + (b[1] - a[1]) * rise + hop, a[2] + (b[2] - a[2]) * go];
                g.place = Place::Pass { up, t };
                if t >= 1.0 {
                    g.place = if up { Place::Limb } else { Place::Trunk };
                    (g.along, g.height, g.latch, g.still, g.age) = (LIMB.0, g.top(), true, 0.0, if up { g.age } else { CATCH });
                    g.from = at;
                }
                at
            }
            Place::Limb => {
                let (a, b) = (g.tree.fork, g.tree.limb.unwrap_or(g.tree.fork));
                let length = (b[0] - a[0]).hypot(b[2] - a[2]).max(0.1);
                // The stick read as on the ground: towards the tip or back.
                let f = forward(self.heading);
                let want = [-f[1] * side + f[0] * ahead, f[0] * side + f[1] * ahead];
                let mut go = (want[0] * (b[0] - a[0]) + want[1] * (b[2] - a[2])) / length;
                if go.abs() < 0.3 {
                    go = 0.0;
                }
                if go < 0.0 && g.along <= LIMB.0 {
                    // Back onto the trunk, on the side of the limb.
                    g.angle = (b[0] - a[0]).atan2(b[2] - a[2]);
                    g.place = Place::Pass { up: false, t: 0.0 };
                }
                let was = g.along;
                g.along = (g.along + go * ALONG * dt / length).clamp(LIMB.0, g.end());
                let moved = (g.along - was).abs() * length;
                g.walked += moved;
                g.still = if moved > 0.0 { 0.0 } else { g.still + dt };
                let heading = if moved > 0.0 {
                    ((b[0] - a[0]) * go).atan2((b[2] - a[2]) * go)
                } else if g.still > 0.8 {
                    // Sits across the limb, facing the one who looks.
                    let across = (b[0] - a[0]).atan2(b[2] - a[2]) + PI * 0.5;
                    let seen = -forward(self.yaw)[0] * across.sin() - forward(self.yaw)[1] * across.cos();
                    if seen < 0.0 { across + PI } else { across }
                } else {
                    g.heading
                };
                g.heading = turn_to(g.heading, heading, 7.0 * dt);
                g.on_limb(g.along)
            }
        };
        (self.x, self.height, self.z) = (at[0], at[1], at[2]);
        (self.velocity, self.rise, self.grounded) = ([0.0; 2], 0.0, true);
        self.grip = Some(g);
    }

    /// Off the tree in a leap: back from the trunk, or where the stick points.
    fn leap(&mut self, g: Grip, stick: [f32; 2]) {
        let ([x, z], _) = g.tree.at(self.height);
        let away = (self.x - x).hypot(self.z - z).max(1e-4);
        let mut way = [(self.x - x) / away, (self.z - z) / away];
        if g.place != Place::Trunk && stick[0].hypot(stick[1]) > 0.5 {
            let f = forward(self.heading);
            let want = [-f[1] * stick[0] + f[0] * stick[1], f[0] * stick[0] + f[1] * stick[1]];
            let long = want[0].hypot(want[1]);
            way = [want[0] / long, want[1] / long];
        }
        self.velocity = way.map(|w| w * 3.0);
        (self.rise, self.grounded, self.coyote, self.grip) = (JUMP * 0.8, false, 0.0, None);
        (self.regrab, self.leaving) = (0.35, Some(g.tree));
    }

    /// At the foot: down, and out of the trunk's circle over a few frames.
    fn let_go(&mut self, world: &World, g: Grip, ground: f32) {
        (self.height, self.grip, self.regrab) = (ground, None, 0.35);
        (self.rise, self.grounded, self.velocity) = (0.0, true, [0.0; 2]);
        self.way_out = Some(self.beside(world, &g.tree));
    }

    /// The free place clear of the trunk nearest to the side he is on.
    fn beside(&self, world: &World, tree: &Tree) -> (f32, f32) {
        let ([x, z], _) = tree.at(self.height);
        let start = (self.x - x).atan2(self.z - z);
        for ring in 0..6 {
            for k in 0..16 {
                let turn = (k + 1) / 2;
                let angle = start + TAU / 16.0 * turn as f32 * if k % 2 == 0 { 1.0 } else { -1.0 };
                let far = tree.clear + 0.05 + 0.3 * ring as f32;
                let (px, pz) = (tree.foot[0] + angle.sin() * far, tree.foot[2] + angle.cos() * far);
                let open = world.height(px, pz) >= WATER_LEVEL - 0.5 && solids::free(world, px, pz, self.height) && village::site().is_none_or(|v| v.free(px, pz, self.height));
                if open {
                    return (px, pz);
                }
            }
        }
        (x + start.sin() * tree.clear, z + start.cos() * tree.clear)
    }

    /// After a leap: no steering back into the trunk, and clear of it on landing.
    pub(super) fn keep_off(&mut self, world: &World) {
        let Some(tree) = self.leaving else { return };
        let (dx, dz) = (self.x - tree.foot[0], self.z - tree.foot[2]);
        let away = dx.hypot(dz);
        if away >= tree.clear {
            self.leaving = None;
        } else if self.grounded {
            self.way_out = Some(self.beside(world, &tree));
            self.leaving = None;
        } else {
            let (ux, uz) = (dx / away.max(1e-4), dz / away.max(1e-4));
            let inward = (self.velocity[0] * ux + self.velocity[1] * uz).min(0.0);
            self.velocity = [self.velocity[0] - ux * inward, self.velocity[1] - uz * inward];
        }
    }

    /// What Pompli needs to draw the hold.
    pub fn hold(&self) -> Option<Hold> {
        let g = self.grip?;
        let mut hold = Hold { heading: g.heading, age: g.age, hands: None, feet: [[0.0; 3]; 2], roll: 0.0, climbing: false, sit: 0.0 };
        match g.place {
            Place::Trunk => {
                let feet = self.feet();
                hold.hands = Some([g.hand(0, feet), g.hand(1, feet)]);
                let phase = TAU * (feet[1] - g.tree.foot[1]) / CYCLE;
                // Feet raised and apart, each pushing as the other hand holds.
                for (i, foot) in hold.feet.iter_mut().enumerate() {
                    let step = (phase + PI * i as f32).sin();
                    *foot = [if i == 0 { -0.025 } else { 0.025 }, -0.045, 0.045 + 0.028 * step];
                }
                hold.roll = 0.07 * phase.sin();
                hold.climbing = true;
            }
            Place::Pass { t, .. } => {
                for (i, foot) in hold.feet.iter_mut().enumerate() {
                    *foot = [0.0, -0.03, 0.06 * (PI * t).sin() * (1.0 + 0.4 * i as f32)];
                }
            }
            Place::Limb => {
                hold.sit = smoothstep(0.8, 1.3, g.still);
                let step = TAU * g.walked / 0.4;
                for (i, foot) in hold.feet.iter_mut().enumerate() {
                    let swing = (TAU * 0.9 * g.still + PI * i as f32).sin();
                    let walk = (step + PI * i as f32).sin().max(0.0);
                    *foot = [0.0, -0.06 * hold.sit - 0.02 * swing * hold.sit, 0.04 * walk * (1.0 - hold.sit) + (0.02 + 0.015 * swing) * hold.sit];
                }
                hold.roll = 0.06 * step.sin() * (1.0 - hold.sit);
            }
        }
        Some(hold)
    }
}

#[cfg(test)]
#[path = "grip_tests.rs"]
mod tests;
