//! A village of Pomplis: which ones are sent, and at what level. The hero is not
//! concerned. O(n) a frame, no allocation. `docs/tech/pompli-foule.md`.

use crate::character::seen;
use crate::pompli::{Uniform, fold};

/// Every strand up to here, metres.
pub const NEAR: f32 = 3.2;
/// Beyond, the share of strands falls as `(NEAR / distance) ^ FALL`, down to `FLOOR`.
pub const FALL: f32 = 1.6;
pub const FLOOR: f32 = 0.06;
/// Each strand left is `share ^ -COVER` wider (the hero: 0.5, which thins the coat).
pub const COVER: f32 = 0.8;
/// Over these distances the strands flatten to one triangle each.
pub const FLAT: (f32, f32) = (12.0, 16.0);
/// Most strands for the whole crowd (the hero apart).
pub const BUDGET: f32 = 80_000.0;
/// Sphere around the body, halo and pool of light: middle height and radius.
const MIDDLE: f32 = 0.36;
const RADIUS: f32 = 1.2;

/// Share of the strands wanted at `distance` metres: continuous.
pub fn share(distance: f32) -> f32 {
    (NEAR / distance.max(0.1)).powf(FALL).clamp(FLOOR, 1.0)
}

/// How far the strands are flattened at `distance` metres, 0 to 1.
pub fn flat(distance: f32) -> f32 {
    let t = ((distance - FLAT.0) / (FLAT.1 - FLAT.0)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}

fn distance(u: &Uniform, eye: [f32; 3]) -> f32 {
    (0..3).map(|c| (eye[c] - u.root[c]).powi(2)).sum::<f32>().sqrt()
}

/// `members`: this frame's and the previous pose of every Pompli of the village,
/// as `Pompli::update` left them. Writes those to draw, with their level, at the
/// front of `out` and returns how many.
pub fn prepare(
    view_projection: &[f32; 16],
    eye: [f32; 3],
    strands: u32,
    members: &[[Uniform; 2]],
    out: &mut [[Uniform; 2]],
) -> usize {
    // Over everyone, seen or not: turning the camera changes nobody's coat.
    let wanted: f32 = members.iter().map(|m| share(distance(&m[0], eye))).sum::<f32>() * strands as f32;
    let cap = (BUDGET / wanted.max(1.0)).min(1.0);
    let mut drawn = 0;
    for member in members {
        let u = &member[0];
        let middle = [u.root[0], u.root[1] + MIDDLE, u.root[2]];
        if drawn == out.len() || u.extra[0] <= 0.0 || !seen(view_projection, middle, RADIUS) {
            continue;
        }
        let d = distance(u, eye);
        let s = (share(d) * cap).max(FLOOR);
        let mut next = *member;
        next[0].turn[3] = s * strands as f32;
        next[0].halo[3] = s.powf(-COVER);
        next[0].lod[0] = fold(d);
        next[0].lod[2] = flat(d);
        out[drawn] = next;
        drawn += 1;
    }
    drawn
}
