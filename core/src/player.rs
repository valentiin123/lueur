//! The point the camera follows, moved by the fingers or by the trial path.

use crate::math::{V3, add, scale};
use crate::village;
use crate::world::terrain::{WATER_LEVEL, World};

/// Lowest ground the player walks on: it wades half a metre deep, no more.
pub const WADE: f32 = -0.5;

#[derive(Clone, Copy, Debug)]
pub struct Player {
    pub x: f32,
    pub z: f32,
    pub yaw: f32,
    pub pitch: f32,
    velocity: [f32; 2],
    height: f32,
    /// The ground itself: `height` follows it smoothly for the camera.
    floor: f32,
    /// Length of the camera arm: cut at once by a wall, let out slowly.
    arm: f32,
}

#[derive(Clone, Copy, Debug)]
pub struct View {
    pub eye: V3,
    pub target: V3,
}

pub fn forward(yaw: f32) -> [f32; 2] {
    [yaw.sin(), -yaw.cos()]
}

impl Player {
    pub fn new(world: &World) -> Self {
        // With a village, the walk starts at its way in, looking up the lane.
        let (x, z, yaw, pitch) = if village::site().is_some() {
            (village::ORIGIN.0 + 0.2, village::ORIGIN.1 + 21.0, 0.0, -0.08)
        } else {
            (0.0, 0.0, -0.06, -0.11)
        };
        Self { x, z, yaw, pitch, velocity: [0.0; 2], height: ground(world, x, z), floor: ground(world, x, z), arm: 5.2 }
    }

    /// Height of the feet (`feet()` has another meaning on each branch in flight).
    pub fn foot_height(&self) -> f32 {
        self.height
    }

    /// No jump on this branch: fix/camera-collisions makes it `!self.grounded`.
    pub fn airborne(&self) -> bool {
        false
    }

    /// `stick`: right and forward, each -1..1. `look`: yaw and pitch radians.
    pub fn step(&mut self, world: &World, dt: f32, stick: [f32; 2], look: [f32; 2], speed: f32) {
        self.yaw = (self.yaw + look[0]).rem_euclid(std::f32::consts::TAU);
        self.pitch = (self.pitch + look[1]).clamp(-0.75, 0.3);
        let l = stick[0].hypot(stick[1]).max(1.0);
        let f = forward(self.yaw);
        let r = [-f[1], f[0]];
        let want = [
            (r[0] * stick[0] + f[0] * stick[1]) / l * speed,
            (r[1] * stick[0] + f[1] * stick[1]) / l * speed,
        ];
        // Water holds the legs back.
        let deep = (WATER_LEVEL - self.floor).clamp(0.0, -WADE) / -WADE;
        let want = want.map(|w| w * (1.0 - 0.45 * deep));
        let k = 1.0 - (-dt * 9.0).exp();
        for (v, w) in self.velocity.iter_mut().zip(want) {
            *v += (w - *v) * k;
        }
        let (nx, nz) = (self.x + self.velocity[0] * dt, self.z + self.velocity[1] * dt);
        // Walls push back; the stream is crossed on the bridge only.
        let (nx, nz) = match village::site() {
            Some(v) => v.resolve(nx, nz).unwrap_or((self.x, self.z)),
            None => (nx, nz),
        };
        // Slide along the shore.
        if world.height(nx, nz) >= WADE {
            (self.x, self.z) = (nx, nz);
        } else if world.height(nx, self.z) >= WADE {
            self.x = nx;
        } else if world.height(self.x, nz) >= WADE {
            self.z = nz;
        }
        let ground = ground(world, self.x, self.z);
        self.floor = ground;
        self.height += (ground - self.height) * (1.0 - (-dt * 8.0).exp());
        let longest = self.clear().1;
        self.arm = if longest < self.arm { longest } else { self.arm + (longest - self.arm) * (1.0 - (-dt * 4.0).exp()) };
    }

    /// World position of the feet.
    pub fn feet(&self) -> V3 {
        [self.x, self.floor, self.z]
    }

    /// Horizontal speed, m/s.
    pub fn speed(&self) -> f32 {
        self.velocity[0].hypot(self.velocity[1])
    }

    /// Jumps to a place (trial path).
    pub fn place(&mut self, world: &World, x: f32, z: f32, yaw: f32, pitch: f32) {
        (self.x, self.z, self.yaw, self.pitch) = (x, z, yaw, pitch);
        self.velocity = [0.0; 2];
        self.height = ground(world, x, z);
        self.floor = self.height;
        self.arm = self.clear().1;
    }

    fn direction(&self) -> V3 {
        let f = forward(self.yaw);
        [f[0] * self.pitch.cos(), self.pitch.sin(), f[1] * self.pitch.cos()]
    }

    /// Eye height above the feet and the longest free camera arm.
    fn clear(&self) -> (f32, f32) {
        village::site().map_or((1.25, 5.2), |v| v.camera(self.x, self.height, self.z, self.direction()))
    }

    pub fn view(&self, world: &World) -> View {
        let dir = self.direction();
        let (lift, longest) = self.clear();
        let target = [self.x, self.height + lift, self.z];
        // The camera comes closer rather than entering a wall.
        let mut eye = add(target, scale(dir, -longest.min(self.arm)));
        let low = village::site().map_or(0.0, |v| v.indoors(self.x, self.z));
        eye[1] = eye[1].max(ground(world, eye[0], eye[2]).max(0.0) + 0.75 - 0.3 * low);
        View { eye, target: add(eye, scale(dir, 5.2)) }
    }
}

/// Height under the feet: what the village built, else the land.
fn ground(world: &World, x: f32, z: f32) -> f32 {
    village::site().and_then(|v| v.surface(x, z)).unwrap_or_else(|| world.height(x, z))
}

/// The walk through the village: lane, bridge, square, then out to the meadow.
const VILLAGE_PATH: [[f32; 2]; 10] = [
    [0.0, 21.0],
    [-0.4, 13.5],
    [-0.4, 9.4],
    [0.9, 1.0],
    [0.6, -4.8],
    [-4.8, -6.0],
    [-6.6, -3.2],
    [-5.5, 1.2],
    [0.0, 4.4],
    [0.2, 16.0],
];

/// Waypoints of the automatic walk: meadow, great tree, grove, lake shore.
const PATH: [[f32; 2]; 10] = [
    [0.0, 0.0],
    [-6.0, -22.0],
    [-18.0, -36.0],
    [-40.0, -44.0],
    [-58.0, -28.0],
    [-50.0, 2.0],
    [-26.0, 26.0],
    [6.0, 34.0],
    [26.0, 18.0],
    [18.0, 2.0],
];

/// Position and heading after `t` seconds: a closed Catmull-Rom loop walked at
/// about 2.5 m/s, with a slow look to both sides.
pub fn path(t: f32) -> ([f32; 2], f32, f32) {
    if village::site().is_some() {
        village_path(t)
    } else {
        around(&PATH, (0.0, 0.0), t)
    }
}

pub fn village_path(t: f32) -> ([f32; 2], f32, f32) {
    around(&VILLAGE_PATH, village::ORIGIN, t)
}

fn around(path: &[[f32; 2]; 10], origin: (f32, f32), t: f32) -> ([f32; 2], f32, f32) {
    const SEGMENT: f32 = 9.0;
    let at = |t: f32| {
        let u = (t / SEGMENT).rem_euclid(path.len() as f32);
        let i = u as usize;
        let f = u - i as f32;
        let p = |k: usize| path[(i + k + path.len() - 1) % path.len()];
        let (a, b, c, d) = (p(0), p(1), p(2), p(3));
        std::array::from_fn::<f32, 2, _>(|k| {
            0.5 * (2.0 * b[k]
                + (c[k] - a[k]) * f
                + (2.0 * a[k] - 5.0 * b[k] + 4.0 * c[k] - d[k]) * f * f
                + (3.0 * b[k] - a[k] - 3.0 * c[k] + d[k]) * f * f * f)
        })
    };
    let here = at(t);
    let ahead = at(t + 1.2);
    let heading = (ahead[0] - here[0]).atan2(-(ahead[1] - here[1]));
    ([here[0] + origin.0, here[1] + origin.1], heading + (t * 0.21).sin() * 0.55, -0.13 + (t * 0.13).sin() * 0.07)
}

#[cfg(test)]
mod tests {
    use super::*;

    const W: World = World { seed: 7 };

    #[test]
    fn walking_never_goes_out_of_its_depth() {
        let mut p = Player::new(&W);
        let mut state = 12345u32;
        let mut stick = [0.0, 1.0];
        for i in 0..100_000 {
            if i % 240 == 0 {
                state = state.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
                stick = [(state >> 8 & 255) as f32 / 127.5 - 1.0, (state >> 20 & 255) as f32 / 127.5 - 1.0];
            }
            p.step(&W, 1.0 / 60.0, stick, [0.0, 0.0], 4.2);
            assert!(W.height(p.x, p.z) >= WADE);
        }
    }

    #[test]
    fn walking_into_the_lake_wades() {
        let mut p = Player::new(&W);
        let (lx, lz) = crate::world::terrain::LAKE;
        let yaw = (lx - p.x).atan2(-(lz - p.z));
        p.place(&W, p.x, p.z, yaw, 0.0);
        for _ in 0..1800 {
            p.step(&W, 1.0 / 60.0, [0.0, 1.0], [0.0, 0.0], 4.2);
        }
        assert!(p.feet()[1] < -0.3, "{:?}", p.feet());
    }

    #[test]
    fn pushing_forward_moves_towards_the_heading() {
        let mut p = Player::new(&W);
        for _ in 0..60 {
            p.step(&W, 1.0 / 60.0, [0.0, 1.0], [0.0, 0.0], 4.0);
        }
        assert!(p.z < -3.0 && p.x.abs() < 1.0, "{} {}", p.x, p.z);
    }

    #[test]
    fn the_trial_path_is_dry_and_smooth() {
        let mut last = path(0.0).0;
        for i in 1..1200 {
            let p = path(i as f32 * 0.1).0;
            assert!(W.height(p[0], p[1]) > 0.35, "{p:?}");
            assert!((p[0] - last[0]).hypot(p[1] - last[1]) < 0.8);
            last = p;
        }
    }
}
