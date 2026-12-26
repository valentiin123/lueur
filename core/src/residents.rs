//! The inhabitants' routines: walk a baked path, turn to the work, do it, go
//! on. Nothing here knows where the player is. Paths come from
//! `scripts/bake_routines.py`: they keep clear of walls, things and each other's
//! whole route, so nothing is searched or avoided while the game runs. O(1) a
//! frame for each walker, no allocation.
//!
//! Coordinates are (x, z) from the village origin; a heading of 0 looks to +Z.

use std::f32::consts::{PI, TAU};

use crate::character::Anim;

/// Radians a second.
const TURN: f32 = 6.0;
/// No step forward while the heading is further than this from the path.
const FACING: f32 = 1.0;
/// Cadence of the small steps that turn a character on the spot.
const STEPPING: f32 = 0.5;

pub struct Stop {
    /// Points to walk from the stop before, ending on this one (empty: stay).
    pub path: &'static [[f32; 2]],
    pub yaw: f32,
    pub clip: Anim,
    pub seconds: f32,
}

pub struct Routine {
    /// Name of the cooked model.
    pub name: &'static str,
    /// Room taken around the route.
    pub radius: f32,
    /// Where the last stop is: the loop starts from there.
    pub start: [f32; 2],
    pub stops: &'static [Stop],
}

/// Signed angle from `from` to `to`, the short way.
pub fn angle(from: f32, to: f32) -> f32 {
    (to - from + PI).rem_euclid(TAU) - PI
}

pub fn turn(from: f32, to: f32, most: f32) -> f32 {
    (from + angle(from, to).clamp(-most, most)).rem_euclid(TAU)
}

#[derive(Clone, Copy)]
pub struct Walker {
    pub routine: &'static Routine,
    pub stop: usize,
    point: usize,
    timer: f32,
    pub at: [f32; 2],
    pub yaw: f32,
}

impl Walker {
    pub fn new(routine: &'static Routine) -> Self {
        let yaw = routine.stops.last().map_or(0.0, |s| s.yaw).rem_euclid(TAU);
        Self { routine, stop: 0, point: 0, timer: 0.0, at: routine.start, yaw }
    }

    /// Moves on by `dt` at `speed` m/s. Returns the clip to show and, for the
    /// walk, its cadence: the ground really covered over `speed`, so feet do not
    /// slide.
    pub fn advance(&mut self, speed: f32, dt: f32) -> (Anim, f32) {
        let stop = &self.routine.stops[self.stop];
        if self.point < stop.path.len() && speed > 0.0 {
            let next = stop.path[self.point];
            let (dx, dz) = (next[0] - self.at[0], next[1] - self.at[1]);
            let heading = if dx == 0.0 && dz == 0.0 { self.yaw } else { dx.atan2(dz) };
            let facing = angle(self.yaw, heading).abs() < FACING;
            self.yaw = turn(self.yaw, heading, TURN * dt);
            if !facing {
                return (Anim::Walk, STEPPING);
            }
            let whole = speed * dt;
            let mut left = whole;
            while self.point < stop.path.len() {
                let next = stop.path[self.point];
                let (dx, dz) = (next[0] - self.at[0], next[1] - self.at[1]);
                let d = dx.hypot(dz);
                if d > left {
                    self.at = [self.at[0] + dx / d * left, self.at[1] + dz / d * left];
                    left = 0.0;
                    break;
                }
                self.at = next;
                self.point += 1;
                left -= d;
            }
            return (Anim::Walk, if whole > 0.0 { (whole - left) / whole } else { 0.0 });
        }
        if angle(self.yaw, stop.yaw).abs() > 0.01 {
            self.yaw = turn(self.yaw, stop.yaw, TURN * dt);
            return (Anim::Walk, STEPPING);
        }
        let clip = stop.clip;
        self.timer += dt;
        if self.timer >= stop.seconds {
            (self.stop, self.point, self.timer) = ((self.stop + 1) % self.routine.stops.len(), 0, 0.0);
        }
        (clip, 1.0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::routines::ROUTINES;

    fn segments(r: &Routine) -> Vec<([f32; 2], [f32; 2])> {
        let mut at = r.start;
        let mut out = vec![(at, at)];
        for p in r.stops.iter().flat_map(|s| s.path) {
            out.push((at, *p));
            at = *p;
        }
        assert!((at[0] - r.start[0]).hypot(at[1] - r.start[1]) < 0.02, "{}: the loop does not close", r.name);
        out
    }

    fn distance(p: [f32; 2], (a, b): ([f32; 2], [f32; 2])) -> f32 {
        let (ex, ez) = (b[0] - a[0], b[1] - a[1]);
        let t = (((p[0] - a[0]) * ex + (p[1] - a[1]) * ez) / (ex * ex + ez * ez).max(1e-9)).clamp(0.0, 1.0);
        (p[0] - a[0] - ex * t).hypot(p[1] - a[1] - ez * t)
    }

    /// Two inhabitants can never meet, whatever their timing: their whole
    /// routes stay further apart than their two radii.
    #[test]
    fn routes_never_come_close() {
        assert!(ROUTINES.len() >= 12);
        for (i, a) in ROUTINES.iter().enumerate() {
            for b in &ROUTINES[i + 1..] {
                let (sa, sb) = (segments(a), segments(b));
                let ends = |x: &[([f32; 2], [f32; 2])], y: &[([f32; 2], [f32; 2])]| {
                    x.iter().flat_map(|s| [s.0, s.1]).flat_map(|p| y.iter().map(move |&s| distance(p, s))).fold(f32::MAX, f32::min)
                };
                let near = ends(&sa, &sb).min(ends(&sb, &sa));
                assert!(near >= a.radius + b.radius, "{} and {}: {near}", a.name, b.name);
            }
        }
    }

    /// Every routine runs for ten minutes without a jump, each stop is reached,
    /// and the cadence always matches the ground covered.
    #[test]
    fn walkers_loop_without_jumps() {
        let dt = 1.0 / 60.0;
        for r in &ROUTINES {
            let mut w = Walker::new(r);
            let mut done = vec![0u32; r.stops.len()];
            for _ in 0..36_000 {
                let (before, stop) = (w.at, w.stop);
                let (clip, rate) = w.advance(0.5, dt);
                let moved = (w.at[0] - before[0]).hypot(w.at[1] - before[1]);
                assert!(moved <= 0.5 * dt + 1e-4, "{}: jumped {moved}", r.name);
                // A bend cuts the chord, never more.
                if moved > 0.0 && clip == Anim::Walk {
                    assert!(moved <= rate * 0.5 * dt + 1e-4 && moved >= rate * 0.5 * dt * 0.6, "{}: {moved} {rate}", r.name);
                }
                if w.stop != stop {
                    done[stop] += 1;
                }
            }
            assert!(done.iter().all(|&n| n > 0), "{}: {done:?}", r.name);
        }
    }
}
