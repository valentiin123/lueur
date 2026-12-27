//! The nine villagers: Pomplis of other colours walking the baked routines.
//! One mesh and one coat in memory (the hero's, `pompli.npom`); each villager is
//! only a `PompliPose` with its own colour, size and level of detail. No
//! allocation per frame. Algorithm and cost: `docs/tech/village-pomplis-moteur.md`.

use crate::character::{Anim, HERO_RADIUS, seen};
use crate::pompli::{self, Gesture, HALF, Input, Pompli, SCALE, Script, Uniform};
use crate::residents::Walker;
use crate::routines::ROUTINES;

/// One row of the village: who, what colour, how big, how fast, what at work.
pub struct Villager {
    /// Name of its routine (`routines.rs`).
    pub routine: &'static str,
    pub name: &'static str,
    pub job: &'static str,
    /// Linear multiplier of the white coat; the hero is (1, 1, 1).
    pub coat: [f32; 3],
    /// Model metres to world metres (the hero: 1.5).
    pub scale: f32,
    /// Walking speed, m/s.
    pub speed: f32,
    pub work: Gesture,
}

/// The hero's white, linear (`village-pomplis.json`, `blanc_heros`).
const WHITE: [f32; 3] = [0.905, 0.892, 0.882];

/// What the shaders multiply the white coat by to reach a linear albedo.
const fn coat(albedo: [f32; 3]) -> [f32; 3] {
    [albedo[0] / WHITE[0], albedo[1] / WHITE[1], albedo[2] / WHITE[2]]
}

/// Names, jobs and colours: `docs/design/village-pomplis.json`, checked against
/// it by `tests/villagers.rs`.
pub const VILLAGERS: [Villager; 9] = [
    Villager { routine: "pli", name: "Timbrelin", job: "facteur", coat: coat([0.9131, 0.162, 0.1274]), scale: 1.12, speed: 0.80, work: Gesture::Deliver },
    Villager { routine: "brioche", name: "Mielle", job: "boulangère", coat: coat([0.956, 0.4621, 0.1878]), scale: 1.2, speed: 0.46, work: Gesture::Knead },
    Villager { routine: "mousse", name: "Ramille", job: "jardinier", coat: coat([0.2747, 0.6376, 0.1714]), scale: 1.22, speed: 0.40, work: Gesture::Water },
    Villager { routine: "farine", name: "Épautin", job: "meunier", coat: coat([0.9047, 0.6584, 0.0844]), scale: 1.25, speed: 0.46, work: Gesture::Carry },
    Villager { routine: "sillage", name: "Ondelin", job: "pêcheur", coat: coat([0.2016, 0.3467, 0.8714]), scale: 1.18, speed: 0.60, work: Gesture::Fish },
    Villager { routine: "clapotis", name: "Bulline", job: "lavandière", coat: coat([0.9301, 0.2961, 0.5647]), scale: 1.14, speed: 0.51, work: Gesture::Wash },
    Villager { routine: "falot", name: "Veillou", job: "allumeur de lampadaires", coat: coat([0.5029, 0.2874, 0.855]), scale: 1.16, speed: 0.55, work: Gesture::Light },
    Villager { routine: "brosse", name: "Houpin", job: "balayeur", coat: coat([0.3916, 0.1746, 0.1022]), scale: 1.1, speed: 0.45, work: Gesture::Sweep },
    Villager { routine: "tictac", name: "Tinteline", job: "horlogère", coat: coat([0.0762, 0.6105, 0.5271]), scale: 1.12, speed: 0.42, work: Gesture::Wind },
];

pub const COUNT: usize = VILLAGERS.len();

/// Full coat at this distance or nearer, then `(NEAR / d)^FALL` of it.
const NEAR: f32 = 1.8;
const FALL: f32 = 1.6;
/// The thinnest coat.
const THINNEST: f32 = 0.04;
/// Coats of all nine together, in full coats: beyond, all thin alike.
pub const BUDGET: f32 = 0.7;

/// Share of the coat a villager asks for at `distance`: continuous.
pub fn wanted(distance: f32) -> f32 {
    (NEAR / distance.max(0.1)).powf(FALL).clamp(THINNEST, 1.0)
}

/// Shares granted. Counted over all nine, seen or not, so that turning the
/// camera changes nothing and nothing jumps.
pub fn shares(distances: &[f32; COUNT]) -> [f32; COUNT] {
    let asked = distances.map(wanted);
    let k = (BUDGET / asked.iter().sum::<f32>()).min(1.0);
    asked.map(|a| a * k)
}

struct Folk {
    villager: &'static Villager,
    walker: Walker,
    pompli: Pompli,
    at: [f32; 3],
}

pub struct Crowd {
    folk: [Folk; COUNT],
    /// Village origin, where the routines' coordinates start.
    origin: [f32; 2],
}

/// What the village answers: ground height, share of indoors, and `Site::fit`
/// of a half width and depth at `[x, z, feet, heading]`.
pub trait Around {
    fn ground(&self, x: f32, z: f32) -> f32;
    fn indoors(&self, x: f32, z: f32) -> f32;
    fn fit(&self, at: [f32; 4], half: [f32; 2]) -> [f32; 3];
}

impl Crowd {
    pub fn new(origin: [f32; 2]) -> Self {
        let folk = std::array::from_fn(|i| {
            let villager = &VILLAGERS[i];
            let routine = ROUTINES.iter().find(|r| r.name == villager.routine).expect("routine");
            let mut pompli = Pompli::villager(villager.scale, villager.coat, i as u32);
            let walker = Walker::new(routine);
            pompli.script = Some(Script { heading: walker.yaw, busy: None });
            Folk { villager, walker, pompli, at: [0.0; 3] }
        });
        Self { folk, origin }
    }

    /// Where the hero at `(x, z)`, feet at `y`, ends up once it no longer
    /// overlaps a villager: they do not make way, it is gently pushed.
    pub fn push(&self, mut x: f32, y: f32, mut z: f32) -> (f32, f32) {
        for f in &self.folk {
            let (dx, dz) = (x - f.at[0], z - f.at[2]);
            let (d, r) = (dx.hypot(dz), f.walker.routine.radius + HERO_RADIUS);
            if d < r && d > 1e-4 && (y - f.at[1]).abs() < 1.0 {
                (x, z) = (f.at[0] + dx / d * r, f.at[2] + dz / d * r);
            }
        }
        (x, z)
    }

    /// Moves everyone by `dt`, then writes this frame's and the previous pose of
    /// each villager in view, nearest first. Returns how many.
    pub fn update(
        &mut self,
        dt: f32,
        eye: [f32; 3],
        view_projection: &[f32; 16],
        strands: u32,
        around: &impl Around,
        out: &mut [[Uniform; 2]; COUNT],
    ) -> usize {
        let dt = dt.clamp(0.0, 0.1);
        let mut distances = [0.0; COUNT];
        for (f, d) in self.folk.iter_mut().zip(&mut distances) {
            // The routines run for everyone, seen or not.
            let (clip, _) = f.walker.advance(f.villager.speed, dt);
            let (x, z) = (self.origin[0] + f.walker.at[0], self.origin[1] + f.walker.at[1]);
            f.at = [x, around.ground(x, z), z];
            let busy = match clip {
                Anim::Work => Some(f.villager.work),
                Anim::Tend => Some(Gesture::Look),
                _ => None,
            };
            f.pompli.script = Some(Script { heading: f.walker.yaw, busy });
            *d = (0..3).map(|k| (f.at[k] - eye[k]).powi(2)).sum::<f32>().sqrt();
        }
        let shares = shares(&distances);
        let mut seen_by: [(f32, usize); COUNT] = [(0.0, 0); COUNT];
        let mut n = 0;
        for (i, f) in self.folk.iter_mut().enumerate() {
            let scale = f.villager.scale;
            // Him and the pool of light round his feet.
            let centre = [f.at[0], f.at[1] + 0.25 * scale, f.at[2]];
            if !seen(view_projection, centre, 0.65 * scale) {
                f.pompli.forget();
                continue;
            }
            let [x, y, z] = f.at;
            let half = HALF.map(|h| h * scale / SCALE);
            let room = f.pompli.around.around([x, z, y, f.walker.yaw], |at| around.fit(at, half));
            let input = Input {
                at: f.at,
                view_yaw: 0.0,
                airborne: false,
                ground: y,
                pushing: false,
                indoor: around.indoors(x, z),
                room,
            };
            f.pompli.update(dt, &input, eye, strands);
            // Its own level of detail, instead of the hero's. A smaller figure
            // folds onto the far skin sooner.
            let (count, widen) = (shares[i] * strands as f32, shares[i].sqrt().recip());
            let fold = pompli::fold(distances[i] * SCALE / scale);
            for u in [&mut f.pompli.uniform, &mut f.pompli.previous] {
                (u.turn[3], u.halo[3], u.lod[0]) = (count, widen, fold);
            }
            // Nearest first: the depth test then spares the pixels behind.
            let mut k = n;
            while k > 0 && seen_by[k - 1].0 > distances[i] {
                seen_by[k] = seen_by[k - 1];
                k -= 1;
            }
            seen_by[k] = (distances[i], i);
            n += 1;
        }
        for (slot, &(_, i)) in out.iter_mut().zip(&seen_by[..n]) {
            *slot = [self.folk[i].pompli.uniform, self.folk[i].pompli.previous];
        }
        n
    }

    /// Who is where, for tests and probes.
    pub fn positions(&self) -> impl Iterator<Item = (&'static Villager, [f32; 3], &Pompli)> {
        self.folk.iter().map(|f| (f.villager, f.at, &f.pompli))
    }
}
