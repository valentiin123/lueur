//! The evening's glows: the first slice of play (docs/design/tranche-jeu.md).
//! Pompli gathers up to three drifting lights and gives them to the village's
//! dim lanterns (docs/design/jeu-v2.md). Fixed arrays, `O(glows + lanterns)` a frame, no allocation.
//! Every change of place or brightness is eased: nothing pops.

use std::f32::consts::TAU;

use crate::game::HERO_HEIGHT;
use crate::village::{ORIGIN, Site};

pub const LANTERNS: usize = 8;
pub const GLOWS: usize = 24;
/// Glows, lanterns, a spark per glow, three places and three lights of the
/// column per lantern, the trail: 3.6 KB, under Metal's 4 KB of inline bytes.
pub const SPRITES: usize = TRAIL_AT + TRAIL;
const SPARK_AT: usize = GLOWS + LANTERNS;
const PLACE_AT: usize = SPARK_AT + GLOWS;
const COLUMN_AT: usize = PLACE_AT + LANTERNS * FULL as usize;
const TRAIL_AT: usize = COLUMN_AT + LANTERNS * FULL as usize;
const TRAIL: usize = 8;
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
/// Whose lantern each one is: the routine of an inhabitant and the colour of its
/// coat (linear albedo, docs/design/village-pomplis.json of art/village-pomplis).
const OWNERS: [(&str, [f32; 3]); LANTERNS] = [
    ("brioche", [0.956, 0.4621, 0.1878]),  // Mielle, baker
    ("mousse", [0.2747, 0.6376, 0.1714]),  // Ramille, gardener
    ("pli", [0.9131, 0.1620, 0.1274]),     // Timbrelin, postman
    ("farine", [0.9047, 0.6584, 0.0844]),  // Épautin, miller
    ("sillage", [0.2016, 0.3467, 0.8714]), // Ondelin, fisher
    ("brosse", [0.3916, 0.1780, 0.1022]),  // Houpin, sweeper
    ("falot", [0.5029, 0.2874, 0.8550]),   // Veillou, lamplighter
    ("tictac", [0.0762, 0.6105, 0.5271]),  // Tinteline, clockmaker
];
const LANTERN_HEIGHT: f32 = 2.3;

const REACH: f32 = 0.6;
const GIVE_REACH: f32 = 2.0;
const GIVE_EVERY: f32 = 0.35;
/// Seconds without a pick or a gift before the trail comes back.
const STALLED: f32 = 25.0;
/// Seconds of a new start during which the camera may turn to the goal.
const OPENING: f32 = 12.0;
/// Longest stretch of the trail, metres.
const TRAIL_REACH: f32 = 8.0;
/// Seconds of the swell of a lantern that fills.
const SWELL: f32 = 1.2;
/// Radius of the ring of places, and its height over the lantern.
const RING: f32 = 0.55;
const RING_UP: f32 = 0.45;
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
    spark: f32,
}

#[derive(Clone, Copy)]
struct Lantern {
    at: [f32; 3],
    count: u32,
    level: f32,
    /// Strength of the column of light above.
    column: f32,
    /// Seconds since it filled.
    filled: f32,
    /// Strength of each empty place.
    empty: [f32; FULL as usize],
}

pub struct Glows {
    glows: [Glow; GLOWS],
    lanterns: [Lantern; LANTERNS],
    time: f32,
    wait: f32,
    /// Where the carried glows go on the first frame after a restore.
    place_held: bool,
    /// Seconds since the last pick or gift.
    quiet: f32,
    /// Seconds since this start.
    age: f32,
    /// Where the trail leads, eased, and how strongly it shows.
    trail_to: [f32; 3],
    trail: f32,
    trail_tint: [f32; 3],
    sprites: [Sprite; SPRITES],
}

/// The light of lantern `i`: its owner's hue, at one brightness for all.
fn tint(i: usize) -> [f32; 3] {
    let c = OWNERS[i].1;
    let k = 2.4 / c[0].max(c[1]).max(c[2]);
    [c[0] * k, c[1] * k, c[2] * k]
}

/// A light of the given strength; a dark one covers no pixel.
fn shine(at: [f32; 3], radius: f32, c: [f32; 3], light: f32) -> Sprite {
    let radius = if light > 0.002 { radius } else { 0.0 };
    Sprite { at: [at[0], at[1], at[2], radius], colour: [c[0], c[1], c[2], light] }
}

/// Place `k` of the three that turn above a lantern.
fn place(lantern: [f32; 3], k: u32, time: f32) -> [f32; 3] {
    let a = time * 0.6 + k as f32 * TAU / FULL as f32;
    [lantern[0] + RING * a.cos(), lantern[1] + RING_UP, lantern[2] + RING * a.sin()]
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
            Glow { state: State::Free, home: at, at, light: 0.0, called: false, spark: 0.0 }
        });
        let lanterns = std::array::from_fn(|i| Lantern { at: place(LANTERN_AT[i], LANTERN_HEIGHT), count: 0, level: 0.0, column: 0.0, filled: SWELL, empty: [0.0; FULL as usize] });
        Self { glows, lanterns, time: 0.0, wait: 0.0, place_held: false, quiet: 0.0, age: 0.0, trail_to: [0.0; 3], trail: 0.0, trail_tint: tint(0), sprites: [Sprite::default(); SPRITES] }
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
            g.spark = 0.0;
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
            (l.count, l.level, l.column, l.filled, l.empty) = (count, 0.0, 0.0, SWELL, [0.0; FULL as usize]);
        }
        (self.quiet, self.age, self.trail) = (0.0, 0.0, 0.0);
        self.place_held = true;
    }

    fn held(&self) -> u32 {
        self.glows.iter().filter(|g| g.state == State::Held).count() as u32
    }

    fn all_lit(&self) -> bool {
        self.lanterns.iter().all(|l| l.count == FULL)
    }

    /// Until a first lantern is full, the village shows how it is done.
    pub fn teaching(&self) -> bool {
        self.lanterns.iter().all(|l| l.count < FULL)
    }

    /// The lantern to fill next: the fullest one not yet full, the nearest
    /// among equals. While teaching with nothing given, the first one.
    fn wanted(&self, feet: [f32; 3]) -> Option<usize> {
        if self.teaching() && self.lanterns.iter().all(|l| l.count == 0) {
            return Some(0);
        }
        let key = |i: &usize| (FULL - self.lanterns[*i].count, flat(self.lanterns[*i].at, feet));
        (0..LANTERNS)
            .filter(|&i| self.lanterns[i].count < FULL)
            .min_by(|a, b| key(a).partial_cmp(&key(b)).unwrap_or(std::cmp::Ordering::Equal))
    }

    /// What to do next: a glow to take with empty hands, then where to give it.
    fn goal(&self, feet: [f32; 3]) -> Option<[f32; 3]> {
        let lantern = self.wanted(feet)?;
        if self.held() > 0 {
            return Some(self.lanterns[lantern].at);
        }
        // The first three teach the three kinds, up the lane from the way in.
        let nearest = |most: usize| {
            self.glows[..most]
                .iter()
                .filter(|g| g.state == State::Free)
                .min_by(|a, b| flat(a.at, feet).total_cmp(&flat(b.at, feet)))
                .map(|g| g.at)
        };
        if self.teaching() { nearest(3).or_else(|| nearest(GLOWS)) } else { nearest(GLOWS) }
    }

    /// Lantern `i` for the staging: its owner's routine and where it is, (x, z).
    fn owned(&self, i: usize) -> (&'static str, [f32; 2]) {
        (OWNERS[i].0, [self.lanterns[i].at[0], self.lanterns[i].at[2]])
    }

    /// The lantern its owner points to during the first minute.
    pub fn shown(&self, feet: [f32; 3]) -> Option<(&'static str, [f32; 2])> {
        self.wanted(feet).filter(|_| self.teaching()).map(|i| self.owned(i))
    }

    /// The lantern that filled on the last frame.
    pub fn just_lit(&self) -> Option<(&'static str, [f32; 2])> {
        (0..LANTERNS).find(|&i| self.lanterns[i].filled == 0.0).map(|i| self.owned(i))
    }

    /// Where the camera may turn, in the first seconds of a new evening.
    pub fn glance(&self, feet: [f32; 3]) -> Option<[f32; 3]> {
        self.goal(feet).filter(|_| self.teaching() && self.age < OPENING)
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
        self.age = (self.age + dt).min(3600.0);
        self.quiet = (self.quiet + dt).min(3600.0);
        for l in &mut self.lanterns {
            l.filled = (l.filled + dt).min(SWELL);
        }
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
                self.lanterns[n].filled = 0.0;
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
        let mut ringed = [0u32; LANTERNS];
        for (i, g) in self.glows.iter_mut().enumerate() {
            let phase = time * 2.0 + i as f32;
            let mut spark = 1.0;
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
                        let mut to = [g.home[0] + 0.1 * (phase * 0.5).cos(), g.home[1] + 0.14 * phase.sin(), g.home[2] + 0.1 * (phase * 0.5).sin()];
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
                    spark = 0.0;
                    let n = n as usize;
                    let to = if done {
                        let a = time * 0.25 + i as f32 * TAU / GLOWS as f32;
                        let r = 3.0 + (i % 3) as f32;
                        let y = self.lanterns[5].at[1] + 1.0 + (i % 4) as f32 * 0.7 + 0.2 * phase.sin();
                        [SQUARE[0] + ORIGIN.0 + r * a.cos(), y, SQUARE[1] + ORIGIN.1 + r * a.sin()]
                    } else {
                        // It stays in sight, in its place above the lantern.
                        let to = place(self.lanterns[n].at, ringed[n], time);
                        ringed[n] += 1;
                        to
                    };
                    drift(&mut g.at, to, 3.0, 6.0, dt);
                    g.light += (1.0 - g.light) * ease(3.0, dt);
                }
            }
            g.spark += (spark - g.spark) * ease(3.0, dt);
            let c = COLOURS[i % 3];
            let pulse = 1.0 + 0.22 * (phase * 1.7).sin();
            self.sprites[i] = Sprite { at: [g.at[0], g.at[1], g.at[2], 0.32 * pulse], colour: [c[0], c[1], c[2], g.light] };
            let a = phase * 2.0;
            let spark = [g.at[0] + 0.3 * a.cos(), g.at[1] + 0.18 * (a * 0.7).sin(), g.at[2] + 0.3 * a.sin()];
            self.sprites[SPARK_AT + i] = shine(spark, 0.09, c, g.light * g.spark);
        }

        if events & (PICKED | GIVEN) != 0 {
            self.quiet = 0.0;
        }
        let teaching = self.teaching();
        let wanted = self.wanted(feet);
        for (i, l) in self.lanterns.iter_mut().enumerate() {
            let c = tint(i);
            // An ember before the first glow, so it can be found.
            let to = 0.18 + 0.82 * l.count as f32 / FULL as f32;
            l.level += (to - l.level) * ease(1.5, dt);
            let swell = (l.filled / SWELL * std::f32::consts::PI).sin().max(0.0);
            self.sprites[GLOWS + i] = shine(l.at, 0.25 + 0.75 * l.level + 0.9 * swell, c, l.level);
            // The column: steady once full, beating on the one being taught.
            let to = if done || l.count == FULL {
                0.8
            } else if teaching && wanted == Some(i) {
                0.45 + 0.25 * (time * 3.0).sin()
            } else {
                0.0
            };
            l.column += (to - l.column) * ease(2.0, dt);
            for k in 0..FULL as usize {
                let up = [l.at[0], l.at[1] + 1.3 + k as f32 * 0.8, l.at[2]];
                let fade = l.column * (1.0 - 0.25 * k as f32);
                self.sprites[COLUMN_AT + i * 3 + k] = shine(up, 0.5 - 0.08 * k as f32, c, fade);
                // Empty places, pale, waiting for a glow each.
                let empty = if !done && k as u32 >= l.count { 0.3 + 0.1 * (time * 2.0 + k as f32).sin() } else { 0.0 };
                l.empty[k] += (empty - l.empty[k]) * ease(3.0, dt);
                self.sprites[PLACE_AT + i * 3 + k] = shine(place(l.at, k as u32, time), 0.14, c, l.empty[k]);
            }
        }

        let goal = self.goal(feet).filter(|_| teaching || self.quiet > STALLED);
        if let Some(to) = goal {
            if self.trail < 0.01 {
                self.trail_to = to;
            }
            drift(&mut self.trail_to, to, 4.0, 12.0, dt);
        }
        self.trail += (f32::from(u8::from(goal.is_some())) - self.trail) * ease(2.0, dt);
        // In the colour of the lantern it works for, changing gently.
        if let Some(i) = wanted {
            let to = tint(i);
            for k in 0..3 {
                self.trail_tint[k] += (to[k] - self.trail_tint[k]) * ease(2.0, dt);
            }
        }
        let from = [feet[0], feet[1] + 0.5, feet[2]];
        let long = flat(self.trail_to, from).max(0.01);
        let share = (TRAIL_REACH / long).min(1.0);
        for k in 0..TRAIL {
            // Beads flowing to the goal, dark at both ends so none pops.
            let u = ((k as f32 + time * 2.0) / TRAIL as f32).fract();
            let at = std::array::from_fn(|j| from[j] + (self.trail_to[j] - from[j]) * u * share);
            let fade = self.trail * (u * std::f32::consts::PI).sin() * ((long - 0.8) / 3.0).clamp(0.0, 1.0);
            self.sprites[TRAIL_AT + k] = shine(at, 0.11, self.trail_tint, fade);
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
