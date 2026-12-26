//! Characters: the cooked library (scripts/cook_characters.py), skeletal poses
//! and the cast standing in the world. Clip keys are evenly spaced.
//!
//! Every buffer is sized when the cast is built: `Cast::update` allocates
//! nothing. A palette matrix is 3 rows of 4 floats and already places the
//! character in the world, so the vertex shader needs no model matrix.

use std::sync::{Arc, OnceLock};

use crate::world::noise::smoothstep;
use crate::math::V3;

pub const MAX_BONES: usize = 32;
pub const ANIMS: usize = 8;
/// Seconds to go from one clip to another.
const FADE: f32 = 0.15;
/// The stand-in hero is 0.43 m in its file, asked bigger on 24/12.
pub const HERO_SCALE: f32 = 1.6;
/// Half width and half depth of the hero as drawn, arms included.
pub const BODY_HALF: [f32; 2] = [0.41, 0.35];
/// The far level takes over between these distances, pixel by pixel.
const LOD_NEAR: f32 = 2.75;
const LOD_FAR: f32 = 3.75;
const GREET: f32 = 2.5;
const LEAVE: f32 = 3.0;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Anim {
    Idle,
    Walk,
    Run,
    Jump,
    Sit,
    Talk,
    Wave,
    Peck,
}

/// Clip names, in the order of `Anim`. Stable: the game finds clips by name.
const NAMES: [&str; ANIMS] = ["idle", "walk", "run", "jump", "sit", "talk", "wave", "peck"];
const ONCE: [Anim; 3] = [Anim::Jump, Anim::Sit, Anim::Wave];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Role {
    Hero,
    Villager,
    Animal,
}

pub struct Bone {
    pub name: String,
    parent: i32,
    bind: V3,
    rest: V3,
}

pub struct Clip {
    pub name: String,
    duration: f32,
    frames: usize,
    moving: Vec<u8>,
    /// Frames × bones.
    rotations: Vec<[i16; 4]>,
    /// Frames × moving bones.
    translations: Vec<V3>,
}

impl Clip {
    pub fn duration(&self) -> f32 {
        self.duration
    }
}

/// One draw call of a level of detail; offsets are bytes in the geometry.
#[derive(Clone, Copy, Debug)]
pub struct Part {
    pub vertex_offset: u32,
    pub index_offset: u32,
    pub index_count: u32,
    /// -1: vertex colours only.
    pub texture: i32,
    pub flags: u32,
    pub roughness: f32,
}

pub struct Model {
    pub name: String,
    pub role: Role,
    pub height: f32,
    pub walk_speed: f32,
    pub run_speed: f32,
    pub low: V3,
    pub size: V3,
    pub bones: Vec<Bone>,
    pub clips: Vec<Clip>,
    anims: [Option<usize>; ANIMS],
    pub lods: Vec<Vec<Part>>,
}

impl Model {
    pub fn clip(&self, anim: Anim) -> Option<&Clip> {
        self.anims[anim as usize].map(|i| &self.clips[i])
    }
}

pub struct Library {
    pub models: Vec<Model>,
    /// Byte offsets in the file of each texture (header of `astcArray`).
    pub textures: Vec<u32>,
    pub geometry: (u32, u32),
}

struct Reader<'a> {
    data: &'a [u8],
    at: usize,
}

impl<'a> Reader<'a> {
    fn take(&mut self, n: usize) -> Option<&'a [u8]> {
        let out = self.data.get(self.at..self.at.checked_add(n)?)?;
        self.at += n;
        Some(out)
    }
    fn u32(&mut self) -> Option<u32> {
        Some(u32::from_le_bytes(self.take(4)?.try_into().ok()?))
    }
    fn count(&mut self, limit: u32) -> Option<usize> {
        self.u32().filter(|&n| n <= limit).map(|n| n as usize)
    }
    fn f32(&mut self) -> Option<f32> {
        self.u32().map(f32::from_bits)
    }
    fn v3(&mut self) -> Option<V3> {
        Some([self.f32()?, self.f32()?, self.f32()?])
    }
    fn name(&mut self, n: usize) -> Option<String> {
        let raw = self.take(n)?;
        let end = raw.iter().position(|&b| b == 0).unwrap_or(n);
        String::from_utf8(raw[..end].to_vec()).ok()
    }
}

impl Library {
    pub fn parse(data: &[u8]) -> Option<Self> {
        Self::parse_head(data, data.len())
    }

    /// The same from the first bytes of a file of `length` bytes: the header
    /// and the models, before the geometry. The engine decodes the geometry and
    /// the textures straight to the GPU.
    pub fn parse_head(data: &[u8], length: usize) -> Option<Self> {
        let mut r = Reader { data, at: 0 };
        if r.take(4)? != b"NCHR" || r.u32()? != 1 {
            return None;
        }
        let model_count = r.count(64)?;
        let texture_count = r.count(256)?;
        let geometry = (r.u32()?, r.u32()?);
        if (geometry.0 as usize).checked_add(geometry.1 as usize)? > length {
            return None;
        }
        let textures = (0..texture_count).map(|_| r.u32()).collect::<Option<Vec<_>>>()?;
        let models = (0..model_count).map(|_| Self::model(&mut r, texture_count, geometry.1)).collect::<Option<Vec<_>>>()?;
        Some(Self { models, textures, geometry })
    }

    fn model(r: &mut Reader, textures: usize, geometry: u32) -> Option<Model> {
        let name = r.name(16)?;
        let role = match r.u32()? {
            0 => Role::Hero,
            1 => Role::Villager,
            _ => Role::Animal,
        };
        let (height, walk_speed, run_speed) = (r.f32()?, r.f32()?, r.f32()?);
        let (low, size) = (r.v3()?, r.v3()?);
        let bone_count = r.count(MAX_BONES as u32)?;
        let mut bones = Vec::with_capacity(bone_count);
        for i in 0..bone_count {
            let name = r.name(32)?;
            let parent = r.u32()? as i32;
            if parent >= i as i32 {
                return None;
            }
            bones.push(Bone { name, parent, bind: r.v3()?, rest: r.v3()? });
        }
        let clip_count = r.count(32)?;
        let mut clips = Vec::with_capacity(clip_count);
        for _ in 0..clip_count {
            let name = r.name(16)?;
            let frames = r.count(10_000).filter(|&f| f > 0)?;
            let moving_count = r.count(bone_count as u32)?;
            let duration = r.f32().filter(|&d| d > 0.0)?;
            let moving = r.take(moving_count.div_ceil(4) * 4)?[..moving_count].to_vec();
            if moving.iter().any(|&b| b as usize >= bone_count) {
                return None;
            }
            let rotations = r
                .take(frames * bone_count * 8)?
                .chunks_exact(8)
                .map(|c| std::array::from_fn(|k| i16::from_le_bytes([c[2 * k], c[2 * k + 1]])))
                .collect();
            let translations = (0..frames * moving_count).map(|_| r.v3()).collect::<Option<Vec<_>>>()?;
            clips.push(Clip { name, duration, frames, moving, rotations, translations });
        }
        let lod_count = r.count(4).filter(|&n| n > 0)?;
        let mut lods = Vec::with_capacity(lod_count);
        for _ in 0..lod_count {
            let part_count = r.count(64)?;
            let mut parts = Vec::with_capacity(part_count);
            for _ in 0..part_count {
                let p = Part {
                    vertex_offset: r.u32()?,
                    index_offset: r.u32()?,
                    index_count: r.u32()?,
                    texture: r.u32()? as i32,
                    flags: r.u32()?,
                    roughness: r.f32()?,
                };
                let end = u64::from(p.index_offset) + u64::from(p.index_count) * 2;
                if p.vertex_offset >= geometry || end > u64::from(geometry) || p.texture >= textures as i32 {
                    return None;
                }
                parts.push(p);
            }
            lods.push(parts);
        }
        let anims = std::array::from_fn(|a| clips.iter().position(|c: &Clip| c.name == NAMES[a]));
        Some(Model { name, role, height, walk_speed, run_speed, low, size, bones, clips, anims, lods })
    }
}

static LIBRARY: OnceLock<Arc<Library>> = OnceLock::new();

/// Makes the cooked characters available to the game.
pub fn install(head: &[u8], length: usize) -> bool {
    match Library::parse_head(head, length) {
        Some(l) => {
            let _ = LIBRARY.set(Arc::new(l));
            true
        }
        None => false,
    }
}

pub fn library() -> Option<Arc<Library>> {
    LIBRARY.get().cloned()
}

/// The give of the hero's body: one damped spring on its height (Pompli v10:
/// 4.3 Hz, damping 0.62, 45 % of the drawn squash, 0.88 to 1.09). It gathers as
/// the jump leaves, stretches with the speed and settles on landing. The jump
/// itself is never delayed.
#[derive(Clone, Copy, Debug)]
pub struct Squash {
    pub height: f32,
    speed: f32,
    airborne: bool,
    /// Seconds left of the push off or of the landing, and its target.
    hold: f32,
    to: f32,
    fall: f32,
}

impl Default for Squash {
    fn default() -> Self {
        Self { height: 1.0, speed: 0.0, airborne: false, hold: 0.0, to: 1.0, fall: 0.0 }
    }
}

impl Squash {
    /// `rise`: vertical speed of the body, m/s.
    pub fn step(&mut self, dt: f32, airborne: bool, rise: f32) {
        if airborne && !self.airborne && rise > 2.0 {
            (self.hold, self.to) = (0.05, 0.885);
        } else if !airborne && self.airborne {
            let hit = (self.fall / 6.0).clamp(0.0, 1.0);
            (self.hold, self.to) = (0.07, 1.0 - 0.1 * hit);
        }
        self.airborne = airborne;
        self.fall = if airborne { (-rise).max(0.0) } else { 0.0 };
        let fly = if airborne { 1.0 + (rise.abs() / 7.0).min(1.0) * 0.086 } else { 1.0 };
        let omega = std::f32::consts::TAU * 4.3;
        let parts = (dt * 240.0).ceil().clamp(1.0, 60.0);
        let h = dt / parts;
        for _ in 0..parts as u32 {
            let target = if self.hold > 0.0 { self.to } else { fly };
            self.hold -= h;
            self.speed += (omega * omega * (target - self.height) - 2.0 * 0.62 * omega * self.speed) * h;
            self.height = (self.height + self.speed * h).clamp(0.88, 1.09);
        }
    }

    /// Squashes the matrices of every bone but the feet round `at`, keeping
    /// about the same volume. The feet stay where the gait put them.
    fn apply(&self, model: &Model, at: V3, out: &mut [f32]) {
        let tall = self.height;
        if (tall - 1.0).abs() < 1e-3 {
            return;
        }
        let wide = tall.sqrt().recip();
        for (b, bone) in model.bones.iter().enumerate() {
            if bone.name.starts_with("foot.") {
                continue;
            }
            for (r, (row, k)) in out[b * 12..b * 12 + 12].chunks_exact_mut(4).zip([wide, tall, wide]).enumerate() {
                row[..3].iter_mut().for_each(|v| *v *= k);
                row[3] = at[r] + (row[3] - at[r]) * k;
            }
        }
    }
}

/// Which clips play, how much and where they are.
#[derive(Clone, Copy)]
pub struct Animator {
    weight: [f32; ANIMS],
    time: [f32; ANIMS],
    /// Shared by walk and run, so that the feet agree while they fade.
    stride: f32,
    /// World positions of the two ankles, when the gait holds them.
    pub feet: Option<[V3; 2]>,
}

impl Animator {
    pub fn new(anim: Anim) -> Self {
        let mut weight = [0.0; ANIMS];
        weight[anim as usize] = 1.0;
        Self { weight, time: [0.0; ANIMS], stride: 0.0, feet: None }
    }

    pub fn weight(&self, anim: Anim) -> f32 {
        self.weight[anim as usize]
    }

    /// `rate`: playback speed of each clip. A missing clip falls back to idle.
    pub fn advance(&mut self, model: &Model, target: Anim, dt: f32, rate: &[f32; ANIMS]) {
        let target = if model.clip(target).is_some() { target as usize } else { Anim::Idle as usize };
        if self.weight[target] == 0.0 {
            self.time[target] = 0.0;
        }
        let step = dt / FADE;
        for (a, w) in self.weight.iter_mut().enumerate() {
            *w = if a == target { (*w + step).min(1.0) } else { (*w - step).max(0.0) };
        }
        let (walk, run) = (Anim::Walk as usize, Anim::Run as usize);
        let (mut cycles, mut total) = (0.0, 0.0);
        for a in [walk, run] {
            if let Some(i) = model.anims[a] {
                cycles += self.weight[a] * rate[a] / model.clips[i].duration();
                total += self.weight[a];
            }
        }
        if total > 0.0 {
            self.stride = (self.stride + dt * cycles / total).fract();
        }
        for a in 0..ANIMS {
            let Some(i) = model.anims[a] else { continue };
            let length = model.clips[i].duration();
            if a == walk || a == run {
                self.time[a] = self.stride * length;
            } else if self.weight[a] > 0.0 {
                let t = self.time[a] + dt * rate[a];
                self.time[a] = if ONCE.iter().any(|&o| o as usize == a) { t.min(length) } else { t % length };
            }
        }
    }

    /// Puts walk and run at `phase` of their cycle.
    fn sync(&mut self, model: &Model, phase: f32) {
        self.stride = phase;
        for a in [Anim::Walk as usize, Anim::Run as usize] {
            if let Some(i) = model.anims[a] {
                self.time[a] = phase * model.clips[i].duration();
            }
        }
    }

    /// Writes `12 × bones` floats placing the pose at `at`, turned by `yaw`
    /// (0 looks towards +Z) and scaled.
    pub fn pose(&self, model: &Model, at: V3, yaw: f32, scale: f32, out: &mut [f32]) {
        let n = model.bones.len();
        let mut q = [[0.0f32; 4]; MAX_BONES];
        let mut t = [[0.0f32; 3]; MAX_BONES];
        let mut total = 0.0;
        for a in 0..ANIMS {
            let w = self.weight[a];
            let Some(i) = model.anims[a] else { continue };
            if w <= 0.0 {
                continue;
            }
            total += w;
            let clip = &model.clips[i];
            let f = (self.time[a] / clip.duration * (clip.frames - 1) as f32).clamp(0.0, (clip.frames - 1) as f32);
            let k = f as usize;
            let (next, s) = ((k + 1).min(clip.frames - 1), f - k as f32);
            for b in 0..n {
                let (x, y) = (clip.rotations[k * n + b], clip.rotations[next * n + b]);
                let mut r: [f32; 4] = std::array::from_fn(|c| f32::from(x[c]) + (f32::from(y[c]) - f32::from(x[c])) * s);
                // Same hemisphere as what is already summed.
                if r.iter().zip(&q[b]).map(|(u, v)| u * v).sum::<f32>() < 0.0 {
                    r = r.map(|v| -v);
                }
                for c in 0..4 {
                    q[b][c] += r[c] * w;
                }
            }
            let m = clip.moving.len();
            let mut local: [V3; MAX_BONES] = [[0.0; 3]; MAX_BONES];
            for b in 0..n {
                local[b] = model.bones[b].rest;
            }
            for (j, &b) in clip.moving.iter().enumerate() {
                let (x, y) = (clip.translations[k * m + j], clip.translations[next * m + j]);
                local[b as usize] = std::array::from_fn(|c| x[c] + (y[c] - x[c]) * s);
            }
            // The game drives the height of a jump itself (bone 0 is the root).
            if a == Anim::Jump as usize {
                local[0] = model.bones[0].rest;
            }
            for b in 0..n {
                for c in 0..3 {
                    t[b][c] += local[b][c] * w;
                }
            }
        }
        let (sin, cos) = yaw.sin_cos();
        let mut world_q = [[0.0f32, 0.0, 0.0, 1.0]; MAX_BONES];
        let mut world_t = [[0.0f32; 3]; MAX_BONES];
        // The ankles in the model's frame.
        let feet = self.feet.map(|f| f.map(|w| {
            let d: V3 = std::array::from_fn(|c| (w[c] - at[c]) / scale);
            [cos * d[0] - sin * d[2], d[1], sin * d[0] + cos * d[2]]
        }));
        for (b, bone) in model.bones.iter().enumerate() {
            let length = q[b].iter().map(|v| v * v).sum::<f32>().sqrt();
            let local_q = if length > 1e-6 { q[b].map(|v| v / length) } else { [0.0, 0.0, 0.0, 1.0] };
            let local_t = if total > 0.0 { t[b].map(|v| v / total) } else { bone.rest };
            (world_q[b], world_t[b]) = if bone.parent < 0 {
                (local_q, local_t)
            } else {
                let p = bone.parent as usize;
                let r = rotate(world_q[p], local_t);
                (multiply(world_q[p], local_q), std::array::from_fn(|c| world_t[p][c] + r[c]))
            };
            if let Some(feet) = feet {
                let side = usize::from(bone.name.ends_with(".R"));
                if bone.name.starts_with("foot.") {
                    (world_q[b], world_t[b]) = ([0.0, 0.0, 0.0, 1.0], feet[side]);
                } else if bone.name.starts_with("leg.") {
                    // The leg points from its hip at its ankle.
                    if let Some(foot) = model.bones.iter().find(|f| f.parent == b as i32) {
                        world_q[b] = between(foot.rest, std::array::from_fn(|c| feet[side][c] - world_t[b][c]));
                    }
                }
            }
            let m = matrix(world_q[b]);
            let back: V3 = std::array::from_fn(|r| {
                world_t[b][r] - (m[r][0] * bone.bind[0] + m[r][1] * bone.bind[1] + m[r][2] * bone.bind[2])
            });
            let row = &mut out[b * 12..b * 12 + 12];
            for c in 0..3 {
                row[c] = (cos * m[0][c] + sin * m[2][c]) * scale;
                row[4 + c] = m[1][c] * scale;
                row[8 + c] = (cos * m[2][c] - sin * m[0][c]) * scale;
            }
            row[3] = at[0] + (cos * back[0] + sin * back[2]) * scale;
            row[7] = at[1] + back[1] * scale;
            row[11] = at[2] + (cos * back[2] - sin * back[0]) * scale;
        }
    }
}

/// (level, fade) of the two levels at `d` metres: a function of the distance
/// alone, so that it never changes at once and each actor has its own.
fn lod_levels(d: f32) -> [(usize, f32); 2] {
    let keep = ((LOD_FAR - d) / (LOD_FAR - LOD_NEAR)).clamp(0.0, 1.0);
    match keep {
        1.0 => [(0, 1.0), (0, 0.0)],
        0.0 => [(1, 1.0), (0, 0.0)],
        _ => [(0, keep), (1, -keep)],
    }
}

/// Shortest rotation that turns `a` onto `b`.
fn between(a: V3, b: V3) -> [f32; 4] {
    let dot = |x: V3, y: V3| x[0] * y[0] + x[1] * y[1] + x[2] * y[2];
    let c = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
    let q = [c[0], c[1], c[2], (dot(a, a) * dot(b, b)).sqrt() + dot(a, b)];
    let l = q.iter().map(|v| v * v).sum::<f32>().sqrt();
    if l > 1e-9 { q.map(|v| v / l) } else { [0.0, 0.0, 0.0, 1.0] }
}

fn multiply(a: [f32; 4], b: [f32; 4]) -> [f32; 4] {
    [
        a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1],
        a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0],
        a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3],
        a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2],
    ]
}

/// Rows of the rotation matrix of a unit quaternion.
fn matrix([x, y, z, w]: [f32; 4]) -> [[f32; 3]; 3] {
    [
        [1.0 - 2.0 * (y * y + z * z), 2.0 * (x * y - z * w), 2.0 * (x * z + y * w)],
        [2.0 * (x * y + z * w), 1.0 - 2.0 * (x * x + z * z), 2.0 * (y * z - x * w)],
        [2.0 * (x * z - y * w), 2.0 * (y * z + x * w), 1.0 - 2.0 * (x * x + y * y)],
    ]
}

fn rotate(q: [f32; 4], v: V3) -> V3 {
    let m = matrix(q);
    std::array::from_fn(|r| m[r][0] * v[0] + m[r][1] * v[1] + m[r][2] * v[2])
}

/// What the engine draws: one part of one character.
#[repr(C)]
#[derive(Clone, Copy, Debug, Default)]
pub struct CastDraw {
    pub vertex_offset: u32,
    pub index_offset: u32,
    pub index_count: u32,
    pub texture: i32,
    pub flags: u32,
    /// First matrix of this and of the previous frame in the palette.
    pub palette: u32,
    pub previous: u32,
    pub roughness: f32,
    /// Box of the quantised positions (w unused).
    pub low: [f32; 4],
    pub size: [f32; 4],
    /// Dithered hand-over between levels: 1 is whole, see `faded` in the shaders.
    pub fade: f32,
    pub indoor: f32,
}

/// Where the hero is, as the game moved it.
#[derive(Clone, Copy, Debug)]
pub struct HeroState {
    pub at: V3,
    /// Heading of the camera, used until the hero has moved.
    pub view_yaw: f32,
    pub airborne: bool,
    /// Ground under the hero, for its shadow.
    pub ground: f32,
}

struct Actor {
    model: usize,
    at: V3,
    yaw: f32,
    home: f32,
    scale: f32,
    animator: Animator,
    near: bool,
    /// Seconds since the hero came close.
    since: f32,
    /// First matrix in one half of the palette.
    first: usize,
    posed: bool,
}

pub struct Cast {
    library: Arc<Library>,
    actors: Vec<Actor>,
    /// Matrices of this frame, then the same of the previous one.
    pub palette: Vec<f32>,
    matrices: usize,
    pub draws: Vec<CastDraw>,
    /// x, y, z, radius of the soft shadow under each visible character.
    pub blobs: Vec<[f32; 4]>,
    /// Set when Pompli is drawn in the stand-in's place (`pompli.rs`).
    pub hide_hero: bool,
    last: Option<V3>,
    speed: f32,
    gait: crate::gait::Gait,
    squash: Squash,
    /// Offset and width that keep the drawn hero out of what is around.
    fit: [f32; 3],
}

/// Name of the model, offset from the village origin (x, z), heading.
pub const PLACES: [(&str, [f32; 2], f32); 7] = [
    ("awa", [-1.45, 14.7], 0.6),
    ("marcel", [2.4, 2.4], -1.0),
    ("odette", [-2.05, -2.05], 0.8),
    ("kenji", [-4.6, -5.2], 1.6),
    ("cat", [1.4, 17.0], -0.5),
    ("dog", [1.8, 6.0], -1.6),
    ("duck", [-2.6, 13.0], 2.2),
];

fn turn(from: f32, to: f32, most: f32) -> f32 {
    use std::f32::consts::{PI, TAU};
    let d = (to - from + PI).rem_euclid(TAU) - PI;
    (from + d.clamp(-most, most)).rem_euclid(TAU)
}

/// Side planes of the frustum of a column-major view-projection: enough to
/// leave out what is beside or behind the eye.
fn seen(m: &[f32; 16], centre: V3, radius: f32) -> bool {
    let row = |i: usize| [m[i], m[4 + i], m[8 + i], m[12 + i]];
    let w = row(3);
    [(0, 1.0), (0, -1.0), (1, 1.0), (1, -1.0)].iter().all(|&(i, s)| {
        let r = row(i);
        let p: [f32; 4] = std::array::from_fn(|k| w[k] + s * r[k]);
        let length = (p[0] * p[0] + p[1] * p[1] + p[2] * p[2]).sqrt();
        p[0] * centre[0] + p[1] * centre[1] + p[2] * centre[2] + p[3] >= -radius * length
    })
}

impl Cast {
    /// Which of the hero's feet are on the ground.
    pub fn planted(&self) -> [bool; 2] {
        self.gait.planted
    }

    /// `place` turns a wished (x, z) into where a character stands, feet height
    /// included. Without a village pass `None`: the hero is alone.
    pub fn new(library: Arc<Library>, mut place: Option<&mut dyn FnMut(&str, [f32; 2]) -> V3>) -> Self {
        let mut actors: Vec<Actor> = Vec::new();
        let mut matrices = 0;
        let mut add = |model: usize, at: V3, yaw: f32, scale: f32, actors: &mut Vec<Actor>| {
            let animator = Animator::new(Anim::Idle);
            actors.push(Actor { model, at, yaw, home: yaw, scale, animator, near: false, since: 0.0, first: matrices, posed: false });
            matrices += library.models[model].bones.len();
        };
        // The hero is the first actor.
        if let Some(i) = library.models.iter().position(|m| m.role == Role::Hero) {
            add(i, [0.0; 3], 0.0, HERO_SCALE, &mut actors);
        }
        if let Some(place) = place.as_mut() {
            for (name, offset, yaw) in PLACES {
                if let Some(i) = library.models.iter().position(|m| m.name == name) {
                    add(i, place(name, offset), yaw, 1.0, &mut actors);
                }
            }
        }
        let draws = actors.iter().map(|a| library.models[a.model].lods.iter().map(Vec::len).sum::<usize>()).sum();
        let blobs = actors.len();
        Self {
            library,
            actors,
            palette: vec![0.0; matrices * 24],
            matrices,
            draws: Vec::with_capacity(draws),
            blobs: Vec::with_capacity(blobs),
            hide_hero: false,
            last: None,
            speed: 0.0,
            gait: Default::default(),
            squash: Default::default(),
            fit: [0.0, 0.0, 1.0],
        }
    }

    pub fn library(&self) -> &Library {
        &self.library
    }

    fn drive_hero(&mut self, dt: f32, hero: &HeroState) {
        let Some(actor) = self.actors.first_mut() else { return };
        let model = &self.library.models[actor.model];
        if model.role != Role::Hero {
            return;
        }
        let from = self.last.map_or(hero.at[1], |l| l[1]);
        let moved = self.last.map_or([0.0, 0.0], |l| [hero.at[0] - l[0], hero.at[2] - l[2]]);
        // A jump of more than 2 m in a frame is a teleport, not a speed.
        let teleport = self.last.is_none() || moved[0].hypot(moved[1]) > 2.0;
        self.last = Some(hero.at);
        if teleport {
            (actor.yaw, actor.posed, self.speed) = (std::f32::consts::PI - hero.view_yaw, false, 0.0);
        } else if dt > 0.0 {
            let now = moved[0].hypot(moved[1]) / dt;
            self.speed += (now - self.speed) * (1.0 - (-dt * 12.0).exp());
            if now > 0.3 {
                let most = (720.0 - 360.0 * actor.animator.weight(Anim::Run)).to_radians() * dt;
                actor.yaw = turn(actor.yaw, moved[0].atan2(moved[1]), most);
            }
        }
        actor.at = hero.at;
        if teleport {
            self.squash = Squash::default();
        } else if dt > 0.0 {
            self.squash.step(dt, hero.airborne, (hero.at[1] - from) / dt);
        }
        // Pompli fits himself (`pompli.rs`): nothing to do for a hidden stand-in.
        if !self.hide_hero
            && let Some(site) = crate::village::site()
        {
            let ([dx, dz], wide) = site.fit(hero.at[0], hero.at[2], hero.at[1], actor.yaw, BODY_HALF);
            // Eased over a few frames; at once after a jump of place.
            let share = if teleport { 1.0 } else { 1.0 - (-dt * 25.0).exp() };
            for (now, want) in self.fit.iter_mut().zip([dx, dz, wide]) {
                *now += (want - *now) * share;
            }
        }
        let running = actor.animator.weight(Anim::Run) > 0.5;
        let target = if hero.airborne {
            Anim::Jump
        } else if self.speed < 0.15 {
            Anim::Idle
        } else if self.speed < if running { 1.8 } else { 2.2 } {
            Anim::Walk
        } else {
            Anim::Run
        };
        // Cadence follows the speed, within what still reads as steps.
        let mut rate = [1.0; ANIMS];
        let reference = |v: f32| (v * actor.scale).max(0.1);
        rate[Anim::Walk as usize] = (self.speed / reference(model.walk_speed)).clamp(0.6, 2.2);
        rate[Anim::Run as usize] = (self.speed / reference(model.run_speed)).clamp(0.8, 2.0);
        rate[Anim::Jump as usize] = 1.3;
        actor.animator.advance(model, target, dt, &rate);
        // The feet follow the ground covered; in the air the clip has them.
        if hero.airborne || teleport {
            self.gait.reset();
            actor.animator.feet = None;
        }
        if !hero.airborne {
            let (sin, cos) = actor.yaw.sin_cos();
            // Ankles of the stand-in at rest: 9.2 cm aside, 4.5 cm up.
            let home = [1.0f32, -1.0].map(|s| {
                let x = 0.092 * s * actor.scale;
                [hero.at[0] + cos * x, hero.at[1] + 0.045 * actor.scale, hero.at[2] - sin * x]
            });
            let step = if teleport { [0.0; 3] } else { [moved[0], hero.at[1] - from, moved[1]] };
            actor.animator.feet = Some(self.gait.step(dt, home, step, actor.scale));
            actor.animator.sync(model, self.gait.phase);
        }
    }

    fn drive_others(&mut self, dt: f32, hero: &HeroState) {
        for actor in &mut self.actors {
            let model = &self.library.models[actor.model];
            if model.role == Role::Hero {
                continue;
            }
            let (dx, dz) = (hero.at[0] - actor.at[0], hero.at[2] - actor.at[2]);
            let reach = if actor.near { LEAVE } else { GREET };
            let near = dx.hypot(dz) < reach && (hero.at[1] - actor.at[1]).abs() < 1.5;
            actor.since = if near && actor.near { actor.since + dt } else { 0.0 };
            actor.near = near;
            let want = if near { dx.atan2(dz) } else { actor.home };
            actor.yaw = turn(actor.yaw, want, 270f32.to_radians() * dt);
            let target = if !near {
                Anim::Idle
            } else if model.clip(Anim::Wave).is_some() {
                // Once: the clip holds nothing, idle takes over at its end.
                if model.clip(Anim::Wave).is_some_and(|c| actor.since >= c.duration() - FADE) { Anim::Idle } else { Anim::Wave }
            } else if model.clip(Anim::Sit).is_some() {
                Anim::Sit
            } else if model.clip(Anim::Peck).is_some_and(|c| actor.since < c.duration()) {
                Anim::Peck
            } else {
                Anim::Idle
            };
            actor.animator.advance(model, target, dt, &[1.0; ANIMS]);
        }
    }

    /// Moves everyone by `dt`, then poses and lists what `view_projection` sees.
    pub fn update(&mut self, dt: f32, hero: &HeroState, eye: V3, view_projection: &[f32; 16], indoors: &dyn Fn(f32, f32) -> f32) {
        self.drive_hero(dt, hero);
        self.drive_others(dt, hero);
        let half = self.matrices * 12;
        self.palette.copy_within(..half, half);
        self.draws.clear();
        self.blobs.clear();
        for actor in &mut self.actors {
            let model = &self.library.models[actor.model];
            if self.hide_hero && model.role == Role::Hero {
                continue;
            }
            let height = model.height * actor.scale;
            let centre = [actor.at[0], actor.at[1] + height * 0.5, actor.at[2]];
            if !seen(view_projection, centre, height * 0.75 + 0.3) {
                actor.posed = false;
                continue;
            }
            let range = actor.first * 12..(actor.first + model.bones.len()) * 12;
            actor.animator.pose(model, actor.at, actor.yaw, actor.scale, &mut self.palette[range.clone()]);
            if model.role == Role::Hero {
                self.squash.apply(model, actor.at, &mut self.palette[range.clone()]);
                fit_body(self.fit, actor.at, &mut self.palette[range.clone()]);
            }
            if !actor.posed {
                // No previous pose to speak of: no motion.
                self.palette.copy_within(range.clone(), half + range.start);
            }
            // Level of detail, for the models that have two.
            let mut levels = [(0, 1.0f32), (0, 0.0)];
            if model.lods.len() > 1 {
                let d = (0..3).map(|k| (centre[k] - eye[k]).powi(2)).sum::<f32>().sqrt();
                levels = lod_levels(d);
            }
            actor.posed = true;
            // Very close to the eye the hero is dithered away, gone at 0.35 m.
            let mut shown = 1.0;
            if model.role == Role::Hero {
                let d = (0..3).map(|k| (centre[k] - eye[k]).powi(2)).sum::<f32>().sqrt();
                shown = smoothstep(0.35, 0.8, d);
                if shown < 1.0 {
                    levels = [(levels[0].0, shown), (0, 0.0)];
                }
            }
            let indoor = indoors(actor.at[0], actor.at[2]);
            for (level, fade) in levels {
                if fade == 0.0 || shown == 0.0 {
                    continue;
                }
                for p in &model.lods[level] {
                    let [x, y, z] = model.low;
                    let [a, b, c] = model.size;
                    self.draws.push(CastDraw {
                        vertex_offset: p.vertex_offset,
                        index_offset: p.index_offset,
                        index_count: p.index_count,
                        texture: p.texture,
                        flags: p.flags,
                        palette: actor.first as u32,
                        previous: (actor.first + self.matrices) as u32,
                        roughness: p.roughness,
                        low: [x, y, z, 0.0],
                        size: [a, b, c, 0.0],
                        fade,
                        indoor,
                    });
                }
            }
            let (ground, radius) = match model.role {
                Role::Hero => {
                    let lift = (actor.at[1] - hero.ground).max(0.0);
                    (hero.ground, 0.16 * actor.scale / (1.0 + lift))
                }
                Role::Villager => (actor.at[1], 0.40),
                Role::Animal => (actor.at[1], model.height * 0.55),
            };
            self.blobs.push([actor.at[0], ground, actor.at[2], radius]);
        }
    }

    /// Where the others stand, for tests and probes.
    pub fn positions(&self) -> impl Iterator<Item = (&str, V3, f32)> {
        self.actors.iter().map(|a| (self.library.models[a.model].name.as_str(), a.at, a.yaw))
    }

    pub fn animator(&self, index: usize) -> &Animator {
        &self.actors[index].animator
    }
}

#[cfg(test)]
mod feet_tests {
    use super::*;

    /// The posed skeleton of the real hero, walking straight: share of the
    /// frames where one of its ankles stays where it was in the world.
    fn still_share(data: &[u8], speed: f32) -> f32 {
        let library = std::sync::Arc::new(Library::parse(data).expect("library"));
        let mut all = Cast::new(library.clone(), None);
        let model = &library.models[all.actors[0].model];
        let feet: Vec<usize> = (0..model.bones.len()).filter(|&b| model.bones[b].name.starts_with("foot.")).collect();
        assert_eq!(feet.len(), 2);
        let (dt, mut last, mut still, mut count) = (1.0 / 60.0, None::<Vec<V3>>, 0, 0);
        for n in 0..360 {
            let at = [0.0, 0.0, speed * dt * n as f32];
            let hero = HeroState { at, view_yaw: std::f32::consts::PI, airborne: false, ground: 0.0 };
            let eye = [0.0, 1.5, at[2] - 4.0];
            let view = crate::math::mul(
                &crate::math::perspective_reversed(1.2, 2.0, 0.1, 500.0),
                &crate::math::look_at(eye, [0.0, 0.5, at[2]]),
            );
            all.update(dt, &hero, eye, &view, &|_, _| 0.0);
            let ankles: Vec<V3> = feet
                .iter()
                .map(|&b| {
                    let (row, p) = (&all.palette[b * 12..b * 12 + 12], model.bones[b].bind);
                    std::array::from_fn(|r| row[r * 4] * p[0] + row[r * 4 + 1] * p[1] + row[r * 4 + 2] * p[2] + row[r * 4 + 3])
                })
                .collect();
            // The first second settles the clips.
            if let Some(before) = last.filter(|_| n > 60) {
                count += 1;
                // 1 mm a frame, on the ground (ankle 7.2 cm up at scale 1.6).
                still += u32::from((0..2).any(|i| {
                    let (a, b): (V3, V3) = (ankles[i], before[i]);
                    (a[0] - b[0]).hypot(a[2] - b[2]) < 0.001 && (a[1] - 0.072).abs() < 0.005
                }));
            }
            last = Some(ankles);
        }
        still as f32 / count as f32
    }

    #[test]
    fn the_supporting_foot_of_the_hero_does_not_slide() {
        let Ok(path) = std::env::var("NOOLUME_CHARACTERS") else { return };
        let file = std::fs::read(path).expect("read");
        let data = crate::pack::load(&file).expect("pack");
        // Walking, a foot is down nearly all the time; at the game's full
        // speed, about a third of it (bounds).
        let (walk, run) = (still_share(&data, 0.4), still_share(&data, 4.2));
        println!("FEET still share: walk {walk} run {run}");
        assert!(walk > 0.8 && run > 0.2, "walk {walk} run {run}");
    }
}

/// Narrows the posed bones round the axis at `at`, then moves them aside.
fn fit_body([dx, dz, wide]: [f32; 3], at: V3, out: &mut [f32]) {
    for bone in out.chunks_exact_mut(12) {
        for (r, offset) in [(0, dx), (2, dz)] {
            let row = &mut bone[r * 4..r * 4 + 4];
            row[..3].iter_mut().for_each(|v| *v *= wide);
            row[3] = at[r] + (row[3] - at[r]) * wide + offset;
        }
    }
}

#[cfg(test)]
mod squash_tests {
    use super::Squash;

    #[test]
    fn the_body_gathers_stretches_lands_and_settles_without_wobbling() {
        let mut s = Squash::default();
        let (dt, mut rise, mut y) = (1.0 / 60.0, 6.9f32, 0.0f32);
        let (mut low, mut high, mut landed) = (1.0f32, 1.0f32, None);
        let mut heights = Vec::new();
        for n in 0..120 {
            let airborne = landed.is_none();
            if airborne {
                rise -= 21.5 * dt;
                y += rise * dt;
                if y <= 0.0 {
                    landed = Some(n);
                }
            }
            s.step(dt, landed.is_none(), if landed.is_none() { rise } else { 0.0 });
            (low, high) = (low.min(s.height), high.max(s.height));
            heights.push(s.height);
        }
        let landed = landed.expect("lands");
        assert!(low >= 0.88 && low < 0.95 && high > 1.04 && high <= 1.09, "{low} {high}");
        assert!(heights[landed..landed + 10].iter().any(|&h| h < 0.95), "{heights:?}");
        // Back within half a percent in a third of a second, and stays.
        assert!(heights[landed + 24..].iter().all(|&h| (h - 1.0).abs() < 0.008), "{:?}", &heights[landed..]);
    }
}

#[cfg(test)]
mod level_tests {
    #[test]
    fn levels_follow_the_distance_without_a_jump() {
        // A negative fade keeps what the other level leaves.
        let far = |d: f32| {
            let share = |f: f32| if f < 0.0 { 1.0 + f } else { f };
            super::lod_levels(d).iter().filter(|l| l.0 == 1).map(|l| share(l.1)).sum::<f32>()
        };
        assert_eq!((far(2.0), far(5.0)), (0.0, 1.0));
        for n in 0..300 {
            let d = 2.0 + n as f32 * 0.01;
            assert!((far(d + 0.01) - far(d)).abs() < 0.02, "{d}");
        }
    }
}
