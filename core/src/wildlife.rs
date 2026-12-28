//! The wild animals of the west wood: they graze, stroll round their spot, look
//! up when the walker comes near and run off when it comes nearer, inside the
//! wood only. They exist from the start at fixed spots and are never spawned or
//! removed: far away they are only not drawn (`visibility`, a dithered fade).
//!
//! Cost: O(1) an animal a frame (about ten trunks and six noise reads at most),
//! 8 animals, no allocation. Posing is paid for those in view only.

use std::f32::consts::{PI, TAU};

use crate::character::Anim;
use crate::residents::{angle, turn};
use crate::world::forest::{self, Trunks};
use crate::world::noise::smoothstep;

pub struct Species {
    /// Name of the cooked model.
    pub name: &'static str,
    /// m/s, m/s, and how fast either is reached (m/s²).
    pub walk: f32,
    pub run: f32,
    pub acceleration: f32,
    /// Radians a second.
    pub turn: f32,
    /// The walker is noticed, fled from, and forgotten beyond these (m).
    pub notice: f32,
    pub flee: f32,
    pub calm: f32,
    /// Metres strolled round the home spot.
    pub roam: f32,
    pub radius: f32,
    /// Drawn whole up to `fade[0]` metres from the eye, gone at `fade[1]`.
    pub fade: [f32; 2],
}

pub const RABBIT: Species = Species { name: "rabbit", walk: 0.6, run: 4.6, acceleration: 14.0, turn: 9.0,
    notice: 9.0, flee: 5.0, calm: 12.0, roam: 6.0, radius: 0.18, fade: [36.0, 46.0] };
pub const DEER: Species = Species { name: "deer", walk: 0.8, run: 6.2, acceleration: 8.0, turn: 4.0,
    notice: 18.0, flee: 11.0, calm: 24.0, roam: 12.0, radius: 0.35, fade: [60.0, 75.0] };

/// Species and home: rabbits at the glades, roe deer deeper in.
pub const HOMES: [(&Species, f32, f32); 8] = [
    (&RABBIT, -66.0, 31.0), (&RABBIT, -71.0, 27.0), (&RABBIT, -86.0, 3.0), (&RABBIT, -95.0, -5.0), (&RABBIT, -88.0, -8.0),
    (&DEER, -94.0, -1.0), (&DEER, -108.0, 22.0), (&DEER, -90.0, -30.0),
];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum State {
    Graze,
    Stroll,
    Watch,
    Flee,
}

#[derive(Clone, Copy)]
pub struct Beast {
    pub species: &'static Species,
    pub home: [f32; 2],
    pub at: [f32; 2],
    pub yaw: f32,
    pub speed: f32,
    pub state: State,
    timer: f32,
    goal: [f32; 2],
    rng: u32,
}

/// Whether an animal may stand there: in the wood, off the water and trunks.
fn good(x: f32, z: f32, radius: f32, trunks: &Trunks, ground: &dyn Fn(f32, f32) -> f32) -> bool {
    forest::weight(x, z) > 0.45
        && ground(x, z) > 0.5
        && trunks.near(x, z).all(|[cx, cz, r]| (x - cx).hypot(z - cz) >= r + radius)
}

impl Beast {
    pub fn new(species: &'static Species, x: f32, z: f32, seed: u32) -> Self {
        let mut b = Self { species, home: [x, z], at: [x, z], yaw: 0.0, speed: 0.0, state: State::Graze,
            timer: 0.0, goal: [x, z], rng: seed.wrapping_mul(0x9e37_79b9) | 1 };
        b.yaw = b.random() * TAU;
        b.timer = 1.0 + b.random() * 5.0;
        b
    }

    fn random(&mut self) -> f32 {
        self.rng ^= self.rng << 13;
        self.rng ^= self.rng >> 17;
        self.rng ^= self.rng << 5;
        (self.rng >> 8) as f32 / 16_777_216.0
    }

    /// Moves by `dt` with the walker at `hero`. Returns the clip and its rate.
    pub fn advance(&mut self, dt: f32, hero: [f32; 2], trunks: &Trunks, ground: &dyn Fn(f32, f32) -> f32) -> (Anim, f32) {
        let s = self.species;
        let (dx, dz) = (self.at[0] - hero[0], self.at[1] - hero[1]);
        let d = dx.hypot(dz);
        self.timer -= dt;
        self.state = match self.state {
            _ if d < s.flee => State::Flee,
            State::Flee if d < s.calm => State::Flee,
            State::Graze | State::Stroll if d < s.notice => State::Watch,
            State::Watch | State::Flee if d >= if self.state == State::Flee { s.calm } else { s.notice + 1.0 } => {
                self.timer = 2.0 + self.random() * 3.0;
                State::Graze
            }
            State::Graze if self.timer <= 0.0 => {
                let (a, r) = (self.random() * TAU, s.roam * self.random().sqrt());
                self.goal = [self.home[0] + a.sin() * r, self.home[1] + a.cos() * r];
                self.timer = 12.0;
                State::Stroll
            }
            State::Stroll if self.timer <= 0.0 || (self.goal[0] - self.at[0]).hypot(self.goal[1] - self.at[1]) < 0.4 => {
                self.timer = 4.0 + self.random() * 7.0;
                State::Graze
            }
            state => state,
        };
        let (want, pace) = match self.state {
            State::Graze => (None, 0.0),
            State::Watch => (Some((-dx).atan2(-dz)), 0.0),
            State::Stroll => (Some((self.goal[0] - self.at[0]).atan2(self.goal[1] - self.at[1])), s.walk),
            State::Flee => (Some(dx.atan2(dz)), s.run),
        };
        let mut pace = pace;
        if let Some(mut heading) = want {
            if pace > 0.0 {
                // The first free way, straight then turned either side, looking
                // as far ahead as it takes to turn.
                let ahead = 0.4 + self.speed * 0.3;
                let free = [0.0, 0.5, -0.5, 1.0, -1.0, 1.6, -1.6, 2.3, -2.3, PI].into_iter().find(|o| {
                    let (sin, cos) = (heading + o).sin_cos();
                    good(self.at[0] + sin * ahead, self.at[1] + cos * ahead, s.radius, trunks, ground)
                });
                match free {
                    Some(o) => heading += o,
                    None => pace = 0.0,
                }
            }
            self.yaw = turn(self.yaw, heading, s.turn * dt);
            // No full speed while facing elsewhere.
            pace *= angle(self.yaw, heading).cos().max(0.15);
        }
        let most = s.acceleration * dt;
        self.speed += (pace - self.speed).clamp(-most, most);
        if self.speed > 0.0 {
            let (sin, cos) = self.yaw.sin_cos();
            let (x, z) = (self.at[0] + sin * self.speed * dt, self.at[1] + cos * self.speed * dt);
            let (x, z) = trunks.push(x, z, s.radius);
            if forest::weight(x, z) > 0.4 && ground(x, z) > 0.45 {
                self.at = [x, z];
            } else {
                self.speed = 0.0;
            }
        }
        // Cadence follows the speed, so that the feet do not slide.
        if self.speed > s.walk * 1.6 {
            (Anim::Run, (self.speed / s.run).clamp(0.5, 1.3))
        } else if self.speed > 0.05 {
            (Anim::Walk, (self.speed / s.walk).clamp(0.4, 1.6))
        } else if self.state == State::Graze {
            (Anim::Peck, 1.0)
        } else {
            (Anim::Idle, 1.0)
        }
    }

    /// Share drawn `distance` metres from the eye: 1 near, 0 far, no step.
    pub fn visibility(&self, distance: f32) -> f32 {
        smoothstep(self.species.fade[1], self.species.fade[0], distance)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::world::terrain::World;

    const W: World = World { seed: crate::game::SEED };

    fn all() -> Vec<Beast> {
        HOMES.iter().enumerate().map(|(i, &(s, x, z))| Beast::new(s, x, z, i as u32 + 1)).collect()
    }

    /// Ten minutes with a walker going up and down the wood: nobody jumps,
    /// leaves the wood or walks into a trunk, and every state happens.
    #[test]
    fn animals_live_in_the_wood_without_a_jump() {
        let (trunks, ground) = (forest::trunks(&W), |x: f32, z: f32| W.height(x, z));
        let mut beasts = all();
        for b in &beasts {
            assert!(good(b.at[0], b.at[1], 0.0, trunks, &ground) || forest::weight(b.at[0], b.at[1]) > 0.45, "{:?}", b.home);
        }
        let (dt, mut seen, mut strayed) = (1.0 / 60.0, [0u32; 4], 0.0f32);
        for n in 0..36_000 {
            let t = n as f32 * dt;
            let hero = [-90.0 + (t * 0.09).sin() * 55.0, (t * 0.053).sin() * 40.0];
            for b in &mut beasts {
                let (before, speed) = (b.at, b.speed);
                b.advance(dt, hero, trunks, &ground);
                seen[b.state as usize] += 1;
                // A trunk push adds at most its own correction.
                assert!((b.at[0] - before[0]).hypot(b.at[1] - before[1]) <= b.species.run * dt + 0.25, "{}", b.species.name);
                assert!((b.speed - speed).abs() <= b.species.acceleration * dt + 1e-4 || b.speed == 0.0);
                assert!(forest::weight(b.at[0], b.at[1]) > 0.4);
                strayed = strayed.max((b.at[0] - b.home[0]).hypot(b.at[1] - b.home[1]));
            }
        }
        assert!(seen.iter().all(|&n| n > 0), "{seen:?}");
        println!("WILD states {seen:?} strayed {strayed:.0} m");
    }

    #[test]
    fn a_rabbit_runs_away_and_settles_again() {
        let (trunks, ground) = (forest::trunks(&W), |x: f32, z: f32| W.height(x, z));
        let mut b = Beast::new(&RABBIT, -90.0, -2.0, 3);
        let hero = [-87.0, -2.0];
        for _ in 0..120 {
            b.advance(1.0 / 60.0, hero, trunks, &ground);
        }
        assert!((b.at[0] - hero[0]).hypot(b.at[1] - hero[1]) > 7.0, "{:?}", b.at);
        for _ in 0..1200 {
            b.advance(1.0 / 60.0, [0.0, 0.0], trunks, &ground);
        }
        assert!(matches!(b.state, State::Graze | State::Stroll));
    }

    #[test]
    fn they_fade_without_a_step() {
        for b in all() {
            let mut last = b.visibility(0.0);
            assert_eq!(last, 1.0);
            for i in 1..1000 {
                let v = b.visibility(i as f32 * 0.1);
                assert!(v <= last && last - v < 0.02);
                last = v;
            }
            assert_eq!(last, 0.0);
        }
    }
}
