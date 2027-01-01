//! Turning the camera indoors, on the cooked village (`NOOLUME_VILLAGE`): in
//! every room, a whole turn of the thumb. The view must stay on the asked
//! side, away from the walker, with them and the floor of the room in sight.
//! Sight is the distance field, less what the shader cuts.

use super::*;
use crate::math::V3;
use crate::player::Player;
use crate::world::terrain::World;

fn sub(a: V3, b: V3) -> V3 {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
fn dot(a: V3, b: V3) -> f32 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
fn len(a: V3) -> f32 {
    dot(a, a).sqrt()
}

/// Whether nothing drawn stands from `eye` to `to`, stopping `short` of it.
fn sees(site: &Site, p: &Player, eye: V3, to: V3, short: f32) -> bool {
    let line = sub(to, eye);
    let far = len(line);
    let mut d = 0.15;
    while d < far - short {
        let at: V3 = std::array::from_fn(|k| eye[k] + line[k] / far * d);
        if site.clearance(at).is_some_and(|f| f < 0.03) && cover(p, eye, at) < 0.5 {
            return false;
        }
        d += 0.05;
    }
    true
}

/// `cut_away` of `Scene.metal`, without the dither.
fn cover(p: &Player, eye: V3, at: V3) -> f32 {
    line_cover(p, eye, at).max(p.room_cover(at))
}

fn line_cover(p: &Player, eye: V3, at: V3) -> f32 {
    let Some((focus, open)) = p.cut() else { return 0.0 };
    let step = |a: f32, b: f32, x: f32| smoothstep(a, b, x);
    let from = sub(at, eye);
    let to = sub(focus, eye);
    let far = len(to).max(1e-4);
    let along = dot(from, to) / far;
    let mut cover = 1.0 - step(0.4, 0.6, len(from));
    if along > 0.0 {
        let line = 1.0 - step(0.45, 0.75, (dot(from, from) - along * along).max(0.0).sqrt());
        cover = cover.max(line * (1.0 - step(far - 0.6, far - 0.35, along)));
    }
    cover * open
}

#[derive(Default, Debug)]
struct Seen {
    views: usize,
    /// The eye not on the side the thumb asked for, by more than 20 degrees.
    off_side: usize,
    /// Eye under 2.5 m from the walker's head.
    close: usize,
    walker_hidden: usize,
    /// The head, and 0.3 m above the feet.
    head_hidden: usize,
    low_hidden: usize,
    floor: usize,
    floor_seen: usize,
    /// Largest step of the eye about the head in one frame, m.
    jump: f32,
    /// The same, walking in through a door.
    door_jump: f32,
    arm: f32,
}

#[test]
fn the_camera_turns_all_around_indoors() {
    let Ok(path) = std::env::var("NOOLUME_VILLAGE") else { return };
    if std::env::var_os("VIEW_ALONE").is_none() {
        let name = "village::indoor_view::the_camera_turns_all_around_indoors";
        let status = std::process::Command::new(std::env::current_exe().unwrap())
            .args([name, "--exact", "--nocapture"]).env("VIEW_ALONE", "1").status().unwrap();
        assert!(status.success(), "failed in its own process");
        return;
    }
    assert!(install(&std::fs::read(path).unwrap()));
    let site = site().unwrap();
    let w = World { seed: 7 };
    let mut seen = Seen::default();
    let mut places = 0;
    for room in &site.rooms {
        let b = &room.inside;
        for (a, c) in [(0.0, 0.0), (0.6, 0.6), (-0.6, 0.6), (0.6, -0.6), (-0.6, -0.6)] {
            let q = [b.half[0] * a, b.half[1] * c];
            let (x, z) = (b.x + b.cos * q[0] + b.sin * q[1], b.z - b.sin * q[0] + b.cos * q[1]);
            let mut p = Player::new(&w);
            p.place(&w, x, z, 0.0, -0.14);
            if room.depth_in(p.x, p.z) < 0.5 {
                continue;
            }
            places += 1;
            let mut last: Option<V3> = None;
            for f in 0..156 {
                // Settle, then one whole turn at 3 rad/s.
                let look = if f < 30 { 0.0 } else { 0.05 };
                p.step(&w, 1.0 / 60.0, [0.0; 2], [look, 0.0], 4.2);
                let feet = p.feet();
                let head = [feet[0], feet[1] + 0.75, feet[2]];
                let view = p.view(&w);
                let offset = sub(view.eye, head);
                if let Some(was) = last.replace(offset) {
                    if f > 30 {
                        seen.jump = seen.jump.max(len(sub(offset, was)));
                    }
                }
                if f < 30 || f % 5 != 0 {
                    continue;
                }
                seen.views += 1;
                seen.arm += len(offset);
                let ahead = crate::player::forward(p.yaw);
                let flat = offset[0].hypot(offset[2]).max(1e-4);
                let turn = -(offset[0] * ahead[0] + offset[2] * ahead[1]) / flat;
                seen.off_side += usize::from(flat < 0.3 || turn < 20f32.to_radians().cos());
                seen.close += usize::from(len(offset) < 2.5);
                seen.walker_hidden += usize::from(!sees(site, &p, view.eye, [feet[0], feet[1] + 0.6, feet[2]], 0.5));
                seen.head_hidden += usize::from(!sees(site, &p, view.eye, [feet[0], feet[1] + 0.75, feet[2]], 0.5));
                seen.low_hidden += usize::from(!sees(site, &p, view.eye, [feet[0], feet[1] + 0.3, feet[2]], 0.5));
                // The floor of the room, on a screen of 844 by 390 points.
                let dir = sub(view.target, view.eye);
                let dir: V3 = std::array::from_fn(|k| dir[k] / len(dir));
                let right = [-dir[2] / dir[0].hypot(dir[2]), 0.0, dir[0] / dir[0].hypot(dir[2])];
                let up = [right[1] * dir[2] - right[2] * dir[1], right[2] * dir[0] - right[0] * dir[2], right[0] * dir[1] - right[1] * dir[0]];
                let tan = (26f32.to_radians()).tan();
                for i in -2..=2 {
                    for j in -2..=2 {
                        let q = [b.half[0] * 0.35 * i as f32, b.half[1] * 0.35 * j as f32];
                        let at = [b.x + b.cos * q[0] + b.sin * q[1], feet[1] + 0.15, b.z - b.sin * q[0] + b.cos * q[1]];
                        // Under furniture there is no floor to see.
                        if site.clearance(at).is_some_and(|f| f < 0.05) {
                            continue;
                        }
                        let v = sub(at, view.eye);
                        let z = dot(v, dir);
                        seen.floor += 1;
                        let framed = z > 0.15 && dot(v, up).abs() < z * tan && dot(v, right).abs() < z * tan * 844.0 / 390.0;
                        seen.floor_seen += usize::from(framed && sees(site, &p, view.eye, at, 0.2));
                    }
                }
            }
        }
    }
    for room in &site.rooms {
        let [dx, dz] = [room.inside.x - room.door_at[0], room.inside.z - room.door_at[1]];
        let far = dx.hypot(dz);
        let mut p = Player::new(&w);
        p.place(&w, room.door_at[0] - dx / far * 1.5, room.door_at[1] - dz / far * 1.5, dx.atan2(-dz), -0.14);
        let mut last: Option<V3> = None;
        // In, a stop, and back out.
        for f in 0..200 {
            let ahead = if f < 60 { 1.0 } else if f < 120 { 0.0 } else { -1.0 };
            p.step(&w, 1.0 / 60.0, [0.0, ahead], [0.0; 2], 2.5);
            let feet = p.feet();
            let offset = sub(p.view(&w).eye, [feet[0], feet[1] + 0.75, feet[2]]);
            if let Some(was) = last.replace(offset) {
                seen.door_jump = seen.door_jump.max(len(sub(offset, was)));
            }
        }
    }
    seen.arm /= seen.views.max(1) as f32;
    let share = seen.floor_seen as f32 / seen.floor.max(1) as f32;
    let hidden = seen.walker_hidden as f32 / seen.views.max(1) as f32;
    println!("VIEW rooms {} places {places} {seen:?} floor {:.1}% hidden {:.1}%", site.rooms.len(), share * 100.0, hidden * 100.0);
    assert!(places >= 30);
    assert_eq!((seen.off_side, seen.close), (0, 0), "of {} views", seen.views);
    assert!(hidden < 0.02, "walker hidden in {:.1}% of views", hidden * 100.0);
    assert!((seen.head_hidden as f32) < 0.02 * seen.views.max(1) as f32, "walker's head hidden in {} of {} views", seen.head_hidden, seen.views);
    // The legs behind furniture just in front of them, which the cut keeps:
    // reached on the cooked village of 01/01/2027, 133 views of 2470. No more.
    assert!(seen.low_hidden <= 133, "walker's legs hidden in {} of {} views", seen.low_hidden, seen.views);
    // `main` sees 7 %: its eye stays 2 m away, inside the room.
    assert!(share > 0.7, "only {:.1}% of the floor seen", share * 100.0);
    assert!(seen.jump < 0.3 && seen.door_jump < 0.3, "eye jumps {} m, {} m at a door", seen.jump, seen.door_jump);
}
