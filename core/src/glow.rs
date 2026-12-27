//! The evening's glows: the first slice of play (docs/design/tranche-jeu.md).
//! Pompli gathers up to three drifting lights and gives them to the village's
//! dim lanterns. Fixed arrays, `O(glows + lanterns)` a frame, no allocation.
//! Every change of place or brightness is eased: nothing pops.

use std::f32::consts::TAU;

use crate::game::HERO_HEIGHT;
use crate::village::{ORIGIN, Site};

pub const LANTERNS: usize = 8;
pub const GLOWS: usize = 24;
pub const SPRITES: usize = GLOWS + LANTERNS;
/// Glows Pompli carries at once, and glows a lantern takes.
const FULL: u32 = 3;

pub const PICKED: u32 = 1;
pub const GIVEN: u32 = 2;
pub const LIT: u32 = 4;
pub const ALL_LIT: u32 = 8;

/// Metres from the village origin, on the inhabitants' routes (clear of walls).
const LANTERN_AT: [[f32; 2]; LANTERNS] = [
    [0.70, 10.44], [6.55, 15.55], [6.55, 7.75], [-9.47, 13.36],
    [-8.55, 7.25], [-1.71, 1.58], [-10.25, 0.25], [1.84, -11.11],
];
/// The first three teach the three kinds, up the lane from the way in.
const GLOW_AT: [[f32; 2]; GLOWS] = [
    [1.10, 16.65], [1.02, 15.02], [-1.21, 13.85], [-2.65, 11.05], [2.52, 7.72], [1.75, 5.45],
    [5.89, 3.51], [9.75, 15.55], [-8.05, 14.55], [-11.34, 15.02], [-9.69, 15.10], [-10.65, 10.75],
    [-8.25, 10.35], [-6.95, 6.76], [-5.35, -3.05], [-4.39, -1.18], [0.35, 0.35], [2.15, -2.65],
    [0.55, -5.05], [7.35, -8.05], [0.15, -11.25], [3.35, -10.35], [-1.31, 12.14], [6.61, 5.89],
];
/// Centre of the last dance.
const SQUARE: [f32; 2] = [0.0, -3.0];

const HEIGHTS: [f32; 3] = [0.5, 1.6, 0.6];
const COLOURS: [[f32; 3]; 3] = [[2.6, 1.8, 0.6], [1.4, 2.0, 2.8], [2.8, 1.2, 1.3]];
const LANTERN_COLOUR: [f32; 3] = [2.4, 1.35, 0.45];
const LANTERN_HEIGHT: f32 = 2.3;

const REACH: f32 = 0.6;
const GIVE_REACH: f32 = 2.0;
const GIVE_EVERY: f32 = 0.35;
/// A shy glow draws back from a hero faster than this, comes to one slower than that.
const RUSHING: f32 = 1.5;
const STILL: f32 = 0.3;
/// Fastest a free glow drifts, m/s.
const DRIFT: f32 = 4.0;
const CALL_RANGE: f32 = 12.0;
/// Height between the hero's feet and a shy glow's ground that it still crosses.
const LEVEL_WITH: f32 = 0.6;
/// Screen points around a shy glow that count as touching it.
const TOUCH: f32 = 44.0;

/// Nothing solid on the straight way from `a` to `b` for someone on `ground`.
/// `free` widens every obstacle by the hero's radius, so 0.25 m steps miss none.
pub fn open_way(site: &Site, a: [f32; 3], b: [f32; 3], ground: f32) -> bool {
    let steps = (flat(a, b) / 0.25).ceil().max(1.0) as u32;
    (1..=steps).all(|i| {
        let t = i as f32 / steps as f32;
        site.free(a[0] + (b[0] - a[0]) * t, a[2] + (b[2] - a[2]) * t, ground)
    })
}

#[repr(C)]
#[derive(Clone, Copy, Debug, Default)]
pub struct Sprite {
    /// Position and radius.
    pub at: [f32; 4],
    /// Linear colour and strength.
    pub colour: [f32; 4],
}

#[derive(Clone, Copy, PartialEq, Debug)]
enum State {
    Free,
    Held,
    Given(u8),
}

#[derive(Clone, Copy)]
struct Glow {
    state: State,
    home: [f32; 3],
    at: [f32; 3],
    light: f32,
    called: bool,
}

#[derive(Clone, Copy)]
struct Lantern {
    at: [f32; 3],
    count: u32,
    level: f32,
}

pub struct Glows {
    glows: [Glow; GLOWS],
    lanterns: [Lantern; LANTERNS],
    time: f32,
    wait: f32,
    /// Where the carried glows go on the first frame after a restore.
    place_held: bool,
    sprites: [Sprite; SPRITES],
}

/// Share of a gap closed in `dt` at `rate` per second.
fn ease(rate: f32, dt: f32) -> f32 {
    1.0 - (-rate * dt).exp()
}

fn flat(a: [f32; 3], b: [f32; 3]) -> f32 {
    (a[0] - b[0]).hypot(a[2] - b[2])
}

/// Towards `to`, eased and never faster than `most` m/s.
fn drift(at: &mut [f32; 3], to: [f32; 3], rate: f32, most: f32, dt: f32) {
    let step: [f32; 3] = std::array::from_fn(|k| (to[k] - at[k]) * ease(rate, dt));
    let long = (step[0] * step[0] + step[1] * step[1] + step[2] * step[2]).sqrt();
    let cut = if long > most * dt { most * dt / long } else { 1.0 };
    for k in 0..3 {
        at[k] += step[k] * cut;
    }
}

impl Glows {
    /// `ground` gives the height of the walkable ground at world (x, z).
    pub fn new(ground: impl Fn(f32, f32) -> f32) -> Self {
        let place = |p: [f32; 2], up: f32| {
            let (x, z) = (p[0] + ORIGIN.0, p[1] + ORIGIN.1);
            [x, ground(x, z) + up, z]
        };
        let glows = std::array::from_fn(|i| {
            let at = place(GLOW_AT[i], HEIGHTS[i % 3]);
            Glow { state: State::Free, home: at, at, light: 0.0, called: false }
        });
        let lanterns = std::array::from_fn(|i| Lantern { at: place(LANTERN_AT[i], LANTERN_HEIGHT), count: 0, level: 0.0 });
        Self { glows, lanterns, time: 0.0, wait: 0.0, place_held: false, sprites: [Sprite::default(); SPRITES] }
    }

    /// Given glows (bits 0..24), carried ones (24..48), two bits per lantern (48..64).
    pub fn save(&self) -> u64 {
        let mut s = 0;
        for (i, g) in self.glows.iter().enumerate() {
            match g.state {
                State::Given(_) => s |= 1 << i,
                State::Held => s |= 1 << (i + GLOWS),
                State::Free => {}
            }
        }
        for (i, l) in self.lanterns.iter().enumerate() {
            s |= u64::from(l.count) << (48 + 2 * i);
        }
        s
    }

    /// An inconsistent value is ignored.
    pub fn restore(&mut self, saved: u64) {
        let mask = (1u64 << GLOWS) - 1;
        let (given, held) = (saved & mask, (saved >> GLOWS) & mask);
        let counts: [u32; LANTERNS] = std::array::from_fn(|i| (saved >> (48 + 2 * i)) as u32 & 3);
        if given & held != 0 || held.count_ones() > FULL || given.count_ones() != counts.iter().sum::<u32>() {
            return;
        }
        let mut lantern = 0;
        let mut taken = 0;
        for (i, g) in self.glows.iter_mut().enumerate() {
            g.called = false;
            g.light = 0.0;
            g.at = g.home;
            g.state = if held & (1 << i) != 0 {
                State::Held
            } else if given & (1 << i) != 0 {
                while taken == counts[lantern] {
                    (lantern, taken) = (lantern + 1, 0);
                }
                taken += 1;
                g.at = self.lanterns[lantern].at;
                State::Given(lantern as u8)
            } else {
                State::Free
            };
        }
        for (l, count) in self.lanterns.iter_mut().zip(counts) {
            (l.count, l.level) = (count, 0.0);
        }
        self.place_held = true;
    }

    fn held(&self) -> u32 {
        self.glows.iter().filter(|g| g.state == State::Held).count() as u32
    }

    fn all_lit(&self) -> bool {
        self.lanterns.iter().all(|l| l.count == FULL)
    }

    /// A touch on the screen: calls the nearest shy glow under the finger.
    /// `view_projection` is column-major, `tap` and `screen` are in points.
    pub fn touch(&mut self, tap: [f32; 2], screen: [f32; 2], view_projection: &[f32; 16], feet: [f32; 3]) -> bool {
        let m = view_projection;
        let mut best = (TOUCH, None);
        for (i, g) in self.glows.iter().enumerate() {
            if i % 3 != 2 || g.state != State::Free || flat(g.at, feet) > CALL_RANGE {
                continue;
            }
            let clip: [f32; 4] = std::array::from_fn(|r| m[r] * g.at[0] + m[4 + r] * g.at[1] + m[8 + r] * g.at[2] + m[12 + r]);
            if clip[3] <= 0.0 {
                continue;
            }
            let x = (0.5 + 0.5 * clip[0] / clip[3]) * screen[0];
            let y = (0.5 - 0.5 * clip[1] / clip[3]) * screen[1];
            let d = (x - tap[0]).hypot(y - tap[1]);
            if d < best.0 {
                best = (d, Some(i));
            }
        }
        best.1.map(|i| self.glows[i].called = true).is_some()
    }

    /// One frame; returns the events that happened. `open(from, to, ground)`
    /// tells whether nothing solid stands on the straight way at that height.
    pub fn update(&mut self, dt: f32, feet: [f32; 3], speed: f32, open: impl Fn([f32; 3], [f32; 3], f32) -> bool) -> u32 {
        self.time = (self.time + dt) % 3600.0;
        self.wait = (self.wait - dt).max(0.0);
        let mut events = 0;
        let mut held = self.held();

        let near = (0..LANTERNS).find(|&i| {
            let l = &self.lanterns[i];
            l.count < FULL && flat(l.at, feet) < GIVE_REACH && (l.at[1] - LANTERN_HEIGHT - feet[1]).abs() < 1.5
        });
        if let Some(n) = near
            && self.wait == 0.0
            && let Some(g) = self.glows.iter_mut().find(|g| g.state == State::Held)
        {
            g.state = State::Given(n as u8);
            self.lanterns[n].count += 1;
            self.wait = GIVE_EVERY;
            held -= 1;
            events |= GIVEN;
            if self.lanterns[n].count == FULL {
                events |= LIT;
                if self.all_lit() {
                    events |= ALL_LIT;
                }
            }
        }

        let done = self.all_lit();
        let place_held = std::mem::take(&mut self.place_held);
        let time = self.time;
        let mut slot = 0;
        for (i, g) in self.glows.iter_mut().enumerate() {
            let phase = time * 2.0 + i as f32;
            match g.state {
                State::Free => {
                    let away = flat(g.at, feet);
                    let body = g.at[1] > feet[1] - 0.45 && g.at[1] < feet[1] + HERO_HEIGHT + 0.45;
                    if held < FULL && away < REACH && body {
                        g.state = State::Held;
                        g.called = false;
                        held += 1;
                        events |= PICKED;
                    } else {
                        g.called &= held < FULL && away < CALL_RANGE + 2.0;
                        let mut to = [g.home[0], g.home[1] + 0.06 * phase.sin(), g.home[2]];
                        let mut rate = 2.0;
                        let ground = g.home[1] - HEIGHTS[2];
                        let mut leaves = false;
                        // A hero on another floor is out of its way.
                        if i % 3 == 2 && held < FULL && (feet[1] - ground).abs() < LEVEL_WITH {
                            if g.called || (speed < STILL && away < 4.0) {
                                to = [feet[0], feet[1] + 0.6, feet[2]];
                                leaves = true;
                            } else if speed > RUSHING && away < 2.5 {
                                let d = flat(g.home, feet).max(0.1);
                                to[0] += (g.home[0] - feet[0]) / d;
                                to[2] += (g.home[2] - feet[2]) / d;
                                rate = 6.0;
                                leaves = true;
                            }
                        }
                        let mut at = g.at;
                        drift(&mut at, to, rate, DRIFT, dt);
                        // Never through a wall. Home stays in straight sight of
                        // every place it goes to, so the way back is always open.
                        if !leaves || (open(g.at, at, ground) && open(g.home, at, ground)) {
                            g.at = at;
                        }
                    }
                    g.light += (1.0 - g.light) * ease(3.0, dt);
                }
                State::Held => {
                    let a = time * 1.5 + slot as f32 * TAU / FULL as f32;
                    let to = [feet[0] + 0.55 * a.cos(), feet[1] + 0.8 + 0.08 * phase.sin(), feet[2] + 0.55 * a.sin()];
                    slot += 1;
                    if place_held {
                        g.at = to;
                    }
                    drift(&mut g.at, to, 8.0, 14.0, dt);
                    g.light += (1.0 - g.light) * ease(3.0, dt);
                }
                State::Given(n) => {
                    let (to, light) = if done {
                        let a = time * 0.25 + i as f32 * TAU / GLOWS as f32;
                        let r = 3.0 + (i % 3) as f32;
                        let y = self.lanterns[5].at[1] + 1.0 + (i % 4) as f32 * 0.7 + 0.2 * phase.sin();
                        ([SQUARE[0] + ORIGIN.0 + r * a.cos(), y, SQUARE[1] + ORIGIN.1 + r * a.sin()], 1.0)
                    } else {
                        let to = self.lanterns[n as usize].at;
                        let left = flat(g.at, to).hypot(g.at[1] - to[1]);
                        (to, ((left - 0.15) / 0.8).clamp(0.0, 1.0))
                    };
                    drift(&mut g.at, to, 3.0, 6.0, dt);
                    g.light += (light - g.light) * ease(3.0, dt);
                }
            }
            let c = COLOURS[i % 3];
            let pulse = 1.0 + 0.12 * phase.sin();
            self.sprites[i] = Sprite { at: [g.at[0], g.at[1], g.at[2], 0.22 * pulse], colour: [c[0], c[1], c[2], g.light] };
        }
        for (i, l) in self.lanterns.iter_mut().enumerate() {
            // An ember before the first glow, so it can be found.
            let to = 0.18 + 0.82 * l.count as f32 / FULL as f32;
            l.level += (to - l.level) * ease(1.5, dt);
            let c = LANTERN_COLOUR;
            self.sprites[GLOWS + i] =
                Sprite { at: [l.at[0], l.at[1], l.at[2], 0.25 + 0.75 * l.level], colour: [c[0], c[1], c[2], l.level] };
        }
        events
    }

    /// Share of the glows the lanterns have been given, 0 to 1.
    pub fn evening(&self) -> f32 {
        self.lanterns.iter().map(|l| l.count).sum::<u32>() as f32 / (LANTERNS as u32 * FULL) as f32
    }

    pub fn sprites(&self) -> &[Sprite; SPRITES] {
        &self.sprites
    }
}

#[cfg(test)]
mod tests;
