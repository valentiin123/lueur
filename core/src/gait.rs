//! Where the hero's two feet are, driven by the distance covered.
//!
//! A planted foot keeps one world position until its stance ends; the other
//! swings, in hip-relative coordinates, to where it will land. The cycle
//! advances with the metres actually walked (a wall stops it), and at speed the
//! stance gets shorter rather than sliding. O(1) per frame, no allocation.
//!
//! Set aside: clip playback rate (slid: the game moves at 4.2 m/s, the clips
//! at 1.2 at most), longer clips (legs are 13 cm long).

use crate::math::V3;

/// Metres a planted foot can trail the body, for a hero of scale 1.
const TRAVEL: f32 = 0.12;
/// Cycles per second never exceeded while moving.
const CADENCE: f32 = 3.5;
const DUTY: f32 = 0.6;

#[derive(Default)]
pub struct Gait {
    pub phase: f32,
    pub foot: [V3; 2],
    pub planted: [bool; 2],
    /// Offset from home where each swing started.
    from: [V3; 2],
    swing: [bool; 2],
    ready: bool,
}

impl Gait {
    /// Forgets the plants (teleport, jump).
    pub fn reset(&mut self) {
        self.ready = false;
    }

    /// `home`: where the ankles rest under the hips now; `moved`: metres since
    /// the last frame; `size`: scale of the hero.
    pub fn step(&mut self, dt: f32, home: [V3; 2], moved: V3, size: f32) -> [V3; 2] {
        if !self.ready {
            *self = Gait { foot: home, planted: [true; 2], ready: true, ..Gait::default() };
            return home;
        }
        let travel = TRAVEL * size;
        let dist = moved[0].hypot(moved[2]);
        let speed = if dt > 0.0 { dist / dt } else { 0.0 };
        let moving = speed > 0.05;
        let length = (travel / DUTY).max(speed / CADENCE);
        let duty = (travel / length).min(DUTY);
        if moving {
            self.phase = (self.phase + dist / length).fract();
        } else if !(self.planted[0] && self.planted[1]) {
            self.phase = (self.phase + dt * 2.0).fract();
        }
        // Forward and slope of this frame.
        let (dir, slope) = if moving { ([moved[0] / dist, moved[2] / dist], (moved[1] / dist).clamp(-1.0, 1.0)) } else { ([0.0; 2], 0.0) };
        let ahead = |a: f32| [dir[0] * a, slope * a, dir[1] * a];
        for i in 0..2 {
            let p = (self.phase + 0.5 * i as f32).fract();
            let off: V3 = std::array::from_fn(|c| self.foot[i][c] - home[i][c]);
            let reached = off[0].hypot(off[2]) <= travel;
            if p < duty {
                if self.swing[i] {
                    // Touchdown, half the travel ahead of the hip.
                    let at = ahead(if moving { travel * 0.5 } else { 0.0 });
                    self.foot[i] = std::array::from_fn(|c| home[i][c] + at[c]);
                    (self.swing[i], self.planted[i]) = (false, true);
                } else if self.planted[i] && !reached {
                    // Turned or pushed out of reach: lift, land next cycle.
                    self.planted[i] = false;
                }
            } else {
                if !self.swing[i] {
                    (self.swing[i], self.planted[i], self.from[i]) = (true, false, off);
                }
            }
            if !self.planted[i] {
                let s = if p < duty { 1.0 } else { (p - duty) / (1.0 - duty) };
                let e = s * s * (3.0 - 2.0 * s);
                let to = ahead(if moving { travel * 0.5 } else { 0.0 });
                let lift = (std::f32::consts::PI * s).sin() * 0.05 * size;
                let want: V3 = std::array::from_fn(|c| {
                    home[i][c] + self.from[i][c] + (to[c] - self.from[i][c]) * e + if c == 1 { lift } else { 0.0 }
                });
                if p < duty {
                    // Released in mid stance: comes back without a jump.
                    let k = 1.0 - (-dt * 20.0).exp();
                    self.foot[i] = std::array::from_fn(|c| self.foot[i][c] + (home[i][c] - self.foot[i][c]) * k);
                    let near = (self.foot[i][0] - home[i][0]).hypot(self.foot[i][2] - home[i][2]) < 0.02 * size;
                    self.planted[i] = near && !moving;
                } else {
                    self.foot[i] = want;
                }
            }
        }
        self.foot
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Speed, turn and slope over time: start, walk, run, turn, climb, wall.
    fn path(t: f32) -> (f32, f32, f32) {
        match t {
            t if t < 1.0 => (0.0, 0.0, 0.0),
            t if t < 3.0 => (0.4, 0.0, 0.0),
            t if t < 6.0 => (4.2, 0.0, 0.0),
            t if t < 9.0 => (4.2, 3.0, 0.0),
            t if t < 11.0 => (2.0, 0.0, 0.4),
            _ => (0.0, 0.0, 0.0),
        }
    }

    #[test]
    fn a_planted_foot_does_not_move() {
        for fps in [30.0f32, 60.0] {
            let (dt, size) = (1.0 / fps, 1.6);
            let (mut g, mut at, mut yaw) = (Gait::default(), [0.0f32; 3], 0.0f32);
            let (mut landings, mut last) = ([0; 2], None::<([V3; 2], [bool; 2])>);
            for n in 0..(13.0 * fps) as usize {
                let (speed, turn, slope) = path(n as f32 * dt);
                yaw += turn * dt;
                let moved = [yaw.sin() * speed * dt, slope * speed * dt, yaw.cos() * speed * dt];
                at = std::array::from_fn(|c| at[c] + moved[c]);
                let home = [-1.0f32, 1.0].map(|s| [at[0] + yaw.cos() * 0.147 * s, at[1] + 0.07, at[2] - yaw.sin() * 0.147 * s]);
                let feet = g.step(dt, home, moved, size);
                for i in 0..2 {
                    let off = (feet[i][0] - home[i][0]).hypot(feet[i][2] - home[i][2]);
                    assert!(off < 0.45, "leg stretched {off} at {n}");
                    if let Some((before, planted)) = last {
                        if planted[i] && g.planted[i] {
                            // 1 mm: nothing the eye can see; 0.14 slid several cm a frame.
                            let slip = (0..3).map(|c| (feet[i][c] - before[i][c]).powi(2)).sum::<f32>().sqrt();
                            assert!(slip < 0.001, "foot {i} slid {slip} m at {n}");
                        }
                        landings[i] += usize::from(!planted[i] && g.planted[i]);
                    }
                }
                last = Some((feet, g.planted));
            }
            assert!(landings[0] > 15 && landings[1] > 15, "{landings:?}");
            assert_eq!(g.planted, [true; 2]);
        }
    }
}
