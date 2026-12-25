//! The camera of `main` (1036594), kept word for word so that the robot can
//! run it beside the current one, on the same village and the same places.

use super::{ROOM_BOOM, Site, World};
use crate::math::V3;
use crate::world::noise::{lerp, smoothstep};

const OUT_BOOM: f32 = 5.2;

impl Site {
    pub fn main_camera(&self, x: f32, ground: f32, z: f32, dir: V3) -> (f32, f32) {
        let room = self.room_at(x, z);
        let inside = room.as_ref().map_or(0.0, |r| r.1);
        let lift = lerp(1.25, 0.95, inside);
        let longest = lerp(OUT_BOOM, ROOM_BOOM, inside);
        let target = [x, ground + lift, z];
        // `kept`: the camera must also stay within the room itself.
        let solid = |p: V3, kept: bool| match room {
            // Inside: the room's own walls, floor and ceiling.
            Some((r, _)) => {
                let q = r.inside.local(p[0], p[2]);
                let over = q[0].abs() < r.inside.half[0] && q[1].abs() < r.inside.half[1];
                r.walls.iter().any(|b| {
                    let q = b.local(p[0], p[2]);
                    p[1] < b.height[1] + 0.6 && q[0].abs() < b.half[0] + 0.12 && q[1].abs() < b.half[1] + 0.12
                }) || over && p[1] > r.inside.height[1] - 0.1
                    || kept && (q[0].abs() > r.inside.half[0] - 0.06 || q[1].abs() > r.inside.half[1] - 0.06)
            }
            None => self.inside_building(p),
        };
        // Marching the arm: at most 52 steps against a dozen boxes, twice indoors.
        let free = |kept: bool| {
            let mut d = 0.05;
            while d < longest {
                if solid([target[0] - dir[0] * d, target[1] - dir[1] * d, target[2] - dir[2] * d], kept) {
                    return (d - if inside > 0.0 { 0.1 } else { 0.35 }).max(0.05 + 0.85 * (1.0 - inside));
                }
                d += 0.1;
            }
            longest
        };
        // Through the doorway the camera follows the walker; once well in, it
        // stays in the room, so that the door frame never fills the picture.
        let in_room = room.map_or(0.0, |(r, _)| {
            let p = r.inside.local(x, z);
            smoothstep(0.3, 0.9, (r.inside.half[0] - p[0].abs()).min(r.inside.half[1] - p[1].abs()))
        });
        let open = free(false);
        let arm = if in_room > 0.0 { lerp(open, free(true).max(0.45), in_room) } else { open };
        (lift, arm)
    }
}

/// The state `main` kept from frame to frame: smoothed height and arm.
pub struct MainCamera {
    height: f32,
    arm: f32,
}

fn direction(yaw: f32, pitch: f32) -> V3 {
    [yaw.sin() * pitch.cos(), pitch.sin(), -yaw.cos() * pitch.cos()]
}

impl MainCamera {
    pub fn new(site: &Site, x: f32, feet: f32, z: f32, yaw: f32, pitch: f32) -> Self {
        Self { height: feet, arm: site.main_camera(x, feet, z, direction(yaw, pitch)).1 }
    }

    /// One frame for a walker at `(x, feet, z)`; returns the eye.
    #[allow(clippy::too_many_arguments)]
    pub fn step(&mut self, site: &Site, world: &World, dt: f32, x: f32, feet: f32, z: f32, yaw: f32, pitch: f32) -> V3 {
        let dir = direction(yaw, pitch);
        self.height += (feet - self.height) * (1.0 - (-dt * 8.0).exp());
        let (lift, longest) = site.main_camera(x, self.height, z, dir);
        self.arm = if longest < self.arm { longest } else { self.arm + (longest - self.arm) * (1.0 - (-dt * 4.0).exp()) };
        let arm = longest.min(self.arm);
        let mut eye = [x - dir[0] * arm, self.height + lift - dir[1] * arm, z - dir[2] * arm];
        let ground = site.surface(eye[0], eye[2]).unwrap_or_else(|| world.height(eye[0], eye[2]));
        eye[1] = eye[1].max(ground.max(0.0) + 0.75 - 0.3 * site.indoors(x, z));
        eye
    }
}
