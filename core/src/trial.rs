//! Frame measurements: live summary, 10-minute trial against the thresholds of
//! `docs/tech/perf.md`, mode comparison, and the thermal quality governor.

use std::collections::VecDeque;
use std::fmt::Write;

#[repr(C)]
#[derive(Clone, Copy, Debug)]
pub struct Sample {
    pub frame_ms: f32,
    pub gpu_ms: f32,
    pub cpu_ms: f32,
    /// 0 nominal, 1 fair, 2 serious, 3 critical.
    pub thermal: u32,
    pub triangles: u32,
}

/// Frames of the first seconds count as start-up, the rest as play.
pub const STARTUP_S: f32 = 10.0;

/// A frame and what was going on when it happened.
#[repr(C)]
#[derive(Clone, Copy, Default, Debug)]
pub struct Hitch {
    /// Seconds since the first 3D frame.
    pub at_s: f32,
    pub frame_ms: f32,
    pub gpu_ms: f32,
    pub cpu_ms: f32,
    /// Grass and plant cells generated or uploaded during that frame.
    pub built: u32,
}

impl Hitch {
    pub fn phase(&self) -> &'static str {
        if self.at_s < STARTUP_S { "démarrage" } else { "en jeu" }
    }
    pub fn describe(&self) -> String {
        format!(
            "{:.1} ms à {:.1} s ({}), GPU {:.1}, CPU sans attente {:.1}, {} cellules créées",
            self.frame_ms, self.at_s, self.phase(), self.gpu_ms, self.cpu_ms, self.built
        )
    }
}

/// Worst frame of the start-up and of the play, and a journal line for every
/// frame over the threshold of `perf.md`.
#[derive(Default)]
pub struct Hitches {
    pub startup: Hitch,
    pub play: Hitch,
    pending: Vec<String>,
    logged: u32,
    /// CPU time and cells of the frame before.
    before: (f32, u32),
}

impl Hitches {
    /// `frame_ms` is the time since the previous frame began, so it was spent
    /// by the previous one: its CPU time and cells are the ones to report.
    pub fn push(&mut self, mut h: Hitch) {
        (h.cpu_ms, h.built, self.before) = (self.before.0, self.before.1, (h.cpu_ms, h.built));
        let worst = if h.at_s < STARTUP_S { &mut self.startup } else { &mut self.play };
        if h.frame_ms > worst.frame_ms {
            *worst = h;
        }
        if h.frame_ms > 33.4 && self.logged < 500 {
            self.logged += 1;
            self.pending.push(format!("image lente : {}", h.describe()));
        }
    }
    /// Journal lines not yet written.
    pub fn drain(&mut self) -> Vec<String> {
        std::mem::take(&mut self.pending)
    }
    pub fn summary(&self) -> String {
        let line = |name: &str, h: &Hitch| {
            if h.frame_ms > 0.0 {
                format!("pire {name} : {:.1} ms à {:.1} s (CPU sans attente {:.0} ms, {} cell.)", h.frame_ms, h.at_s, h.cpu_ms, h.built)
            } else {
                format!("pire {name} : -")
            }
        };
        format!("{}\n{}", line("démarrage", &self.startup), line("en jeu", &self.play))
    }
}

/// Rolling window for the live panel.
#[derive(Default)]
pub struct Live(VecDeque<Sample>);

impl Live {
    pub fn push(&mut self, s: Sample) {
        self.0.push_back(s);
        if self.0.len() > 120 {
            self.0.pop_front();
        }
    }
    pub fn summary(&self) -> String {
        let b = Bucket::from(self.0.iter());
        format!("{:.0} i/s (pire {:.1} ms) · GPU {:.1} ms · CPU sans attente {:.1} ms · {} k triangles", b.fps(), b.worst, b.gpu(), b.cpu(), b.triangles() / 1000)
    }
}

#[derive(Clone, Copy, Default, Debug)]
pub struct Bucket {
    frames: u32,
    slow: u32,
    total_ms: f64,
    worst: f32,
    gpu_ms: f64,
    cpu_ms: f64,
    thermal: u32,
    triangles: u64,
    /// Above this a frame missed its refresh.
    limit_ms: f32,
}

impl Bucket {
    fn from<'a>(samples: impl Iterator<Item = &'a Sample>) -> Self {
        let mut b = Self::default();
        samples.for_each(|s| b.push(*s));
        b
    }
    fn push(&mut self, s: Sample) {
        self.frames += 1;
        self.slow += u32::from(s.frame_ms > self.limit_ms.max(20.0));
        self.total_ms += s.frame_ms as f64;
        self.worst = self.worst.max(s.frame_ms);
        self.gpu_ms += s.gpu_ms as f64;
        self.cpu_ms += s.cpu_ms as f64;
        self.thermal = self.thermal.max(s.thermal);
        self.triangles += s.triangles as u64;
    }
    fn fps(&self) -> f32 {
        if self.total_ms > 0.0 { (self.frames as f64 * 1000.0 / self.total_ms) as f32 } else { 0.0 }
    }
    fn slow_percent(&self) -> f32 {
        self.slow as f32 * 100.0 / self.frames.max(1) as f32
    }
    fn gpu(&self) -> f32 {
        (self.gpu_ms / self.frames.max(1) as f64) as f32
    }
    fn cpu(&self) -> f32 {
        (self.cpu_ms / self.frames.max(1) as f64) as f32
    }
    fn triangles(&self) -> u32 {
        (self.triangles / self.frames.max(1) as u64) as u32
    }
    fn row(&self) -> String {
        format!(
            "{:5.1} {:5.1} {:6.1} {:5.1} {:4.1} {:>5} {}",
            self.fps(),
            self.slow_percent(),
            self.worst,
            self.gpu(),
            self.cpu(),
            self.triangles() / 1000,
            thermal_name(self.thermal)
        )
    }
}

const HEADER: &str = "  i/s  >20%   pire   GPU  CPU k.tri chaleur";

pub fn thermal_name(t: u32) -> &'static str {
    ["nominal", "modéré", "élevé", "critique"][t.min(3) as usize]
}

#[derive(Clone, Copy, PartialEq, Eq, Debug, PartialOrd, Ord)]
pub enum Verdict {
    Pass,
    Grey,
    Fail,
}

impl Verdict {
    pub fn label(self) -> &'static str {
        match self {
            Self::Pass => "RÉUSSITE",
            Self::Grey => "ZONE GRISE",
            Self::Fail => "ÉCHEC",
        }
    }
}

fn grade(pass: bool, fail: bool) -> Verdict {
    if fail { Verdict::Fail } else if pass { Verdict::Pass } else { Verdict::Grey }
}

/// A run split into equal slices after a warm-up that does not count.
pub struct Run {
    pub labels: Vec<String>,
    pub slice_s: f32,
    /// Warm-up at the start of each slice (comparison) or only once (trial).
    pub warmup_s: f32,
    pub warmup_every_slice: bool,
    /// Comparison: the variants run forth then back (a b c c b a), so a steady
    /// warming weighs the same on each. One bucket per variant.
    mirrored: bool,
    /// Thermal state of the first frame and hottest one, warm-ups included.
    pub heat: Option<(u32, u32)>,
    buckets: Vec<Bucket>,
    elapsed: f32,
    fps: u32,
}

impl Run {
    /// Judges the run against the thresholds of 30 or 60 frames a second.
    pub fn at(mut self, fps: u32) -> Self {
        self.fps = fps;
        if fps <= 30 {
            self.buckets.iter_mut().for_each(|b| b.limit_ms = 40.0);
        }
        self
    }

    /// Cadence held by a comparison: sets what counts as a slow frame.
    pub fn hold(&mut self, fps: u32) {
        self.fps = fps;
        let limit = if fps <= 30 { 40.0 } else { 0.0 };
        self.buckets.iter_mut().for_each(|b| b.limit_ms = limit);
    }

    /// Ten one-minute slices after 10 s.
    pub fn trial() -> Self {
        Self::new((1..=10).map(|m| format!("min {m:<2}")).collect(), 60.0, 10.0, false)
    }
    /// Two slices per label (forth and back), each with its own warm-up: 30 s
    /// measured per label, as before.
    pub fn comparison(labels: &[&str]) -> Self {
        let mut run = Self::new(labels.iter().map(|l| l.to_string()).collect(), 15.0, 8.0, true);
        run.mirrored = true;
        run
    }
    fn new(labels: Vec<String>, slice_s: f32, warmup_s: f32, warmup_every_slice: bool) -> Self {
        let buckets = vec![Bucket::default(); labels.len()];
        Self { labels, slice_s, warmup_s, warmup_every_slice, mirrored: false, heat: None, buckets, elapsed: 0.0, fps: 60 }
    }

    /// Slice being run and seconds spent in it, warm-up included.
    pub fn position(&self) -> (usize, f32) {
        if self.warmup_every_slice {
            let len = self.slice_s + self.warmup_s;
            let i = (self.elapsed / len) as usize;
            (i, self.elapsed - i as f32 * len)
        } else if self.elapsed < self.warmup_s {
            (0, self.elapsed)
        } else {
            let i = ((self.elapsed - self.warmup_s) / self.slice_s) as usize;
            (i, self.elapsed - self.warmup_s - i as f32 * self.slice_s)
        }
    }

    /// Label run during a time slice.
    pub fn variant(&self, slice: usize) -> usize {
        let n = self.labels.len();
        if self.mirrored && slice >= n { (2 * n).saturating_sub(slice + 1) } else { slice.min(n - 1) }
    }

    pub fn duration(&self) -> f32 {
        let n = self.labels.len() as f32 * if self.mirrored { 2.0 } else { 1.0 };
        if self.warmup_every_slice { n * (self.slice_s + self.warmup_s) } else { self.warmup_s + n * self.slice_s }
    }

    pub fn elapsed(&self) -> f32 {
        self.elapsed
    }

    pub fn done(&self) -> bool {
        self.elapsed >= self.duration()
    }

    pub fn push(&mut self, s: Sample) {
        if self.done() {
            return;
        }
        let (i, t) = self.position();
        let warm = if self.warmup_every_slice { t < self.warmup_s } else { self.elapsed < self.warmup_s };
        self.elapsed += s.frame_ms / 1000.0;
        let (first, max) = self.heat.unwrap_or((s.thermal, s.thermal));
        self.heat = Some((first, max.max(s.thermal)));
        let variant = self.variant(i);
        if !warm {
            self.buckets[variant].push(s);
        }
    }

    pub fn verdict(&self) -> Verdict {
        let used: Vec<&Bucket> = self.buckets.iter().filter(|b| b.frames > 0).collect();
        if used.is_empty() {
            return Verdict::Grey;
        }
        let worst = |f: &dyn Fn(&Bucket) -> Verdict| used.iter().map(|b| f(b)).max().unwrap_or(Verdict::Grey);
        let drift = used[used.len() - 1].fps() - used[0].fps();
        // fps, slow frame, GPU, CPU and drift limits (docs/tech/perf.md).
        let l: [f32; 10] = if self.fps <= 30 {
            [29.5, 28.5, 66.7, 100.0, 22.0, 26.0, 10.0, 20.0, -0.5, -1.5]
        } else {
            [59.0, 57.0, 33.4, 100.0, 10.0, 14.0, 6.0, 12.0, -1.0, -3.0]
        };
        [
            worst(&|b| grade(b.fps() >= l[0], b.fps() < l[1])),
            worst(&|b| grade(b.slow_percent() <= 1.0, b.slow_percent() > 5.0)),
            worst(&|b| grade(b.worst <= l[2], b.worst > l[3])),
            worst(&|b| grade(b.gpu() <= l[4], b.gpu() > l[5])),
            worst(&|b| grade(b.cpu() <= l[6], b.cpu() > l[7])),
            worst(&|b| grade(b.thermal <= 1, b.thermal >= 2)),
            grade(drift >= l[8], drift < l[9]),
        ]
        .into_iter()
        .max()
        .unwrap_or(Verdict::Grey)
    }

    /// Table that fits on one screenshot.
    pub fn report(&self, title: &str) -> String {
        let mut out = format!("{title}\n{:8}{HEADER}\n", "");
        for (label, b) in self.labels.iter().zip(&self.buckets) {
            if b.frames > 0 {
                let _ = writeln!(out, "{label:8}{}", b.row());
            }
        }
        out
    }

    pub fn csv(&self) -> String {
        let mut out = String::from("slice,fps,slow_percent,worst_ms,gpu_ms,cpu_nowait_ms,triangles,thermal,frames\n");
        for (label, b) in self.labels.iter().zip(&self.buckets) {
            let _ = writeln!(
                out,
                "{},{:.2},{:.2},{:.2},{:.2},{:.2},{},{},{}",
                label.trim(),
                b.fps(),
                b.slow_percent(),
                b.worst,
                b.gpu(),
                b.cpu(),
                b.triangles(),
                b.thermal,
                b.frames
            );
        }
        out
    }
}

/// Frames longer than this missed their 60 Hz refresh, seconds.
const SLOW_S: f32 = 0.020;
/// Stutter is judged over windows of this length; two bad ones in a row count.
const WINDOW_S: f32 = 10.0;

/// Why the automatic cadence is at 30 frames a second.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Cause {
    /// The device reports a serious (or critical) thermal state.
    Serious,
    /// Fair thermal state and 60 frames a second no longer held.
    Stutter,
}

/// Heat lowers the cadence only: never the resolution, the effects nor the
/// content (docs/tech/perf.md).
#[derive(Default)]
pub struct Governor {
    slowed: Option<Cause>,
    window_s: f32,
    frames: u32,
    slow: u32,
    bad_windows: u32,
    nominal_s: f32,
    cool_s: f32,
}

impl Governor {
    /// `interval` is the time since the previous frame; `at_60` tells whether
    /// that frame was aiming at 60 a second.
    pub fn update(&mut self, thermal: u32, interval: f32, at_60: bool) -> Option<Cause> {
        if thermal >= 2 {
            *self = Self { slowed: Some(Cause::Serious), ..Self::default() };
        } else if self.slowed.is_some() {
            // Back to 60 after a minute nominal, or three minutes below serious.
            self.nominal_s = if thermal == 0 { self.nominal_s + interval } else { 0.0 };
            self.cool_s += interval;
            if self.nominal_s >= 60.0 || self.cool_s >= 180.0 {
                *self = Self::default();
            }
        } else if thermal == 1 && at_60 && interval > 0.0 {
            self.window_s += interval;
            self.frames += 1;
            self.slow += u32::from(interval > SLOW_S);
            if self.window_s >= WINDOW_S {
                self.bad_windows = if self.slow * 20 > self.frames { self.bad_windows + 1 } else { 0 };
                (self.window_s, self.frames, self.slow) = (0.0, 0, 0);
                if self.bad_windows >= 2 {
                    self.slowed = Some(Cause::Stutter);
                }
            }
        } else if thermal == 0 {
            *self = Self::default();
        }
        self.slowed
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sample(frame_ms: f32, gpu_ms: f32, thermal: u32) -> Sample {
        Sample { frame_ms, gpu_ms, cpu_ms: 2.0, thermal, triangles: 1_000_000 }
    }

    fn run(mut r: Run, s: Sample) -> Run {
        while !r.done() {
            r.push(s);
        }
        r
    }

    #[test]
    fn verdicts_follow_the_thresholds() {
        let r = run(Run::trial(), sample(16.667, 8.0, 0));
        assert_eq!(r.verdict(), Verdict::Pass);
        assert!((r.elapsed() - 610.0).abs() < 0.1);
        assert_eq!(r.report("t").lines().count(), 12);
        assert_eq!(run(Run::trial(), sample(16.667, 12.0, 0)).verdict(), Verdict::Grey);
        assert_eq!(run(Run::trial(), sample(16.667, 8.0, 2)).verdict(), Verdict::Fail);
        assert_eq!(run(Run::trial(), sample(33.3, 8.0, 0)).verdict(), Verdict::Fail);
    }

    #[test]
    fn one_hitch_over_100_ms_fails() {
        let mut r = Run::trial();
        while r.elapsed() < 100.0 {
            r.push(sample(16.667, 8.0, 0));
        }
        r.push(sample(150.0, 8.0, 0));
        assert_eq!(run(r, sample(16.667, 8.0, 0)).verdict(), Verdict::Fail);
    }

    #[test]
    fn comparison_has_one_row_per_mode() {
        let r = run(Run::comparison(&["a", "b", "c"]), sample(16.667, 8.0, 0));
        assert_eq!(r.report("c").lines().count(), 5);
        assert!((r.duration() - 138.0).abs() < 0.1);
        assert_eq!((0..6).map(|i| r.variant(i)).collect::<Vec<_>>(), [0, 1, 2, 2, 1, 0]);
        assert!(r.csv().lines().skip(1).all(|l| l.rsplit(',').next().and_then(|n| n.parse::<u32>().ok()).is_some_and(|n| n.abs_diff(1800) <= 3)));
        assert_eq!(r.csv().lines().count(), 4);
    }

    #[test]
    fn the_worst_frame_is_dated_and_classed() {
        let mut h = Hitches::default();
        let frame = |at_s, frame_ms| Hitch { at_s, frame_ms, ..Default::default() };
        for f in [frame(0.1, 50.2), frame(3.0, 16.7), frame(42.0, 40.0), frame(60.0, 17.0)] {
            h.push(f);
        }
        assert_eq!((h.startup.frame_ms, h.startup.phase()), (50.2, "démarrage"));
        assert_eq!((h.play.at_s, h.play.phase()), (42.0, "en jeu"));
        assert_eq!(h.drain().len(), 2);
        assert!(h.drain().is_empty());
        assert!(h.summary().contains("40.0 ms à 42.0 s"));
    }

    #[test]
    fn a_long_frame_is_blamed_on_the_one_that_took_the_time() {
        let mut h = Hitches::default();
        let frame = |frame_ms, cpu_ms, built| Hitch { at_s: 20.0, frame_ms, cpu_ms, built, ..Default::default() };
        h.push(frame(16.7, 190.0, 7));
        h.push(frame(216.9, 8.0, 0));
        assert_eq!((h.play.cpu_ms, h.play.built), (190.0, 7));
    }

    #[test]
    fn cadence_drops_on_serious_heat_or_lasting_stutter_and_comes_back() {
        let run = |g: &mut Governor, thermal, interval: f32, seconds: f32| {
            let mut last = None;
            for _ in 0..(seconds / interval).round() as u32 {
                last = g.update(thermal, interval, true);
            }
            last
        };
        let mut g = Governor::default();
        // Fair and smooth, or stuttering while nominal: stays at 60.
        assert_eq!(run(&mut g, 1, 1.0 / 60.0, 300.0), None);
        assert_eq!(run(&mut g, 0, 0.025, 60.0), None);
        // A short stutter is not enough, a lasting one is.
        assert_eq!(run(&mut g, 1, 0.025, 12.0), None);
        assert_eq!(run(&mut g, 1, 0.025, 12.0), Some(Cause::Stutter));
        assert_eq!(run(&mut g, 0, 1.0 / 30.0, 50.0), Some(Cause::Stutter));
        assert_eq!(run(&mut g, 0, 1.0 / 30.0, 11.0), None);
        assert_eq!(g.update(2, 0.016, true), Some(Cause::Serious));
        assert_eq!(run(&mut g, 1, 1.0 / 30.0, 170.0), Some(Cause::Serious));
        assert_eq!(run(&mut g, 1, 1.0 / 30.0, 11.0), None);
    }
}
