//! Poses of Pompli for the preview (`scripts/preview_pompli.py`): for each shot,
//! the 76 floats the shaders read, after running the game's own animation.
use lueur_core::pompli::{Input, Pompli, Reaction, Uniform};
use std::io::Write;

const DT: f32 = 1.0 / 60.0;

fn main() {
    let path = std::env::args().nth(1).expect("output file");
    let mut out = std::fs::File::create(path).unwrap();
    if std::env::args().nth(2).as_deref() == Some("film") {
        return film(&mut out);
    }
    if std::env::args().nth(2).as_deref() == Some("climb") {
        return climbing(&mut out);
    }
    let mut shot = |name: &str, speed: f32, react: Option<Reaction>, seconds: f32, jump: bool| {
        let mut p = Pompli::default();
        let (mut z, mut y, mut rise) = (0.0f32, 0.0f32, 0.0f32);
        let mut input = Input { at: [0.0; 3], view_yaw: std::f32::consts::PI, airborne: false, ground: 0.0, pushing: false, indoor: 0.0, bump: false, resident: None, room: [0.0, 0.0, 1.0] };
        for _ in 0..60 {
            z += speed * DT;
            input.at = [0.0, 0.0, z];
            p.update(DT, &input, [0.0, 0.6, z + 2.0], 24_000);
        }
        if let Some(r) = react {
            p.react(r);
        }
        input.pushing = react == Some(Reaction::Effort);
        if jump {
            rise = 6.9;
        }
        for _ in 0..(seconds / DT).round() as usize {
            z += speed * DT;
            if jump {
                rise -= 21.5 * DT;
                y = (y + rise * DT).max(0.0);
            }
            input.airborne = y > 0.0;
            input.at = [0.0, y, z];
            p.update(DT, &input, [0.0, 0.6, z + 2.0], 24_000);
        }
        let mut u: Uniform = p.uniform;
        (u.root[1], u.root[2]) = (0.0, 0.0);
        u.turn[3] = 1e9;
        let bytes = unsafe { std::slice::from_raw_parts((&u as *const Uniform).cast::<u8>(), size_of::<Uniform>()) };
        let mut label = [0u8; 16];
        label[..name.len()].copy_from_slice(name.as_bytes());
        out.write_all(&label).unwrap();
        out.write_all(bytes).unwrap();
    };
    shot("attente", 0.0, None, 0.5, false);
    shot("marche", 1.5, None, 0.2, false);
    shot("course", 4.2, None, 0.13, false);
    shot("saut", 0.0, None, 0.28, true);
    shot("reception", 0.0, None, 0.70, true);
    for (name, r, t) in [
        ("joie", Reaction::Joy, 0.9), ("rire", Reaction::Laugh, 0.9), ("surprise", Reaction::Surprise, 0.8),
        ("triste", Reaction::Sad, 1.8), ("sommeil", Reaction::Sleep, 2.2), ("effort", Reaction::Effort, 0.9),
        ("peur", Reaction::Fear, 0.9), ("curiosite", Reaction::Curious, 1.0), ("fierte", Reaction::Proud, 1.2),
        ("gene", Reaction::Shy, 1.2),
    ] {
        shot(name, 0.0, Some(r), t, false);
    }
}

/// Every other frame of standing, walking, running, sprinting and stopping, on
/// the spot: `f0000`.. at 30 per second.
fn film(out: &mut std::fs::File) {
    let mut p = Pompli::default();
    let mut z = 0.0f32;
    let mut frame = 0;
    for (speed, seconds) in [(0.0, 0.4), (1.5, 1.6), (4.2, 1.8), (6.72, 1.8), (0.0, 1.2f32)] {
        for i in 0..(seconds / DT).round() as usize {
            z += speed * DT;
            let input = Input { at: [0.0, 0.0, z], view_yaw: std::f32::consts::PI, airborne: false, ground: 0.0, pushing: false, indoor: 0.0, bump: false, resident: None, room: [0.0, 0.0, 1.0] };
            p.update(DT, &input, [0.0, 0.6, z + 2.0], 24_000);
            if i % 2 == 0 {
                let mut u: Uniform = p.uniform;
                (u.root[1], u.root[2]) = (0.0, 0.0);
                u.turn[3] = 1e9;
                let bytes = unsafe { std::slice::from_raw_parts((&u as *const Uniform).cast::<u8>(), size_of::<Uniform>()) };
                let mut label = [0u8; 16];
                let name = format!("f{frame:04}");
                label[..name.len()].copy_from_slice(name.as_bytes());
                out.write_all(&label).unwrap();
                out.write_all(bytes).unwrap();
                frame += 1;
            }
        }
    }
}

fn record(out: &mut std::fs::File, name: &str, bytes: &[u8]) {
    let mut label = [0u8; 16];
    label[..name.len()].copy_from_slice(name.as_bytes());
    out.write_all(&label).unwrap();
    out.write_all(bytes).unwrap();
}

/// A jump onto the smallest tree with a limb near the start, up, out on the
/// limb, sat, back, round and down, through the game's own walker. One frame in
/// four (15 per second), roots from the foot of the trunk; `tree` first.
fn climbing(out: &mut std::fs::File) {
    use lueur_core::climb;
    use lueur_core::player::{Place, Player, forward};
    use lueur_core::world::solids::{self, Solid};
    use lueur_core::world::terrain::World;
    let w = World { seed: lueur_core::game::SEED };
    let mut trunks = Vec::new();
    solids::near(&w, -24.0, -46.0, |s| {
        if let Solid::Trunk { x, z, .. } = *s {
            trunks.push([x, z]);
        }
    });
    let mut trees: Vec<_> = trunks.iter().filter_map(|&[x, z]| climb::find(&w, x, z)).filter(|t| t.limb.is_some() && w.height(t.foot[0], t.foot[2]) > 0.6).collect();
    trees.sort_by(|a, b| (a.fork[1] - a.foot[1]).total_cmp(&(b.fork[1] - b.foot[1])));
    let (tree, mut p) = trees
        .into_iter()
        .find_map(|t| {
            let (x, z) = (t.foot[0], t.foot[2] + t.clear + 0.15);
            let mut p = Player::new(&w);
            p.place(&w, x, z, 0.0, -0.14);
            ((p.x - x).hypot(p.z - z) < 0.01 && (p.feet()[1] - t.foot[1]).abs() < 0.3).then_some((t, p))
        })
        .expect("a tree to climb");
    let limb = tree.limb.unwrap();
    let mut data = [0f32; 84];
    for c in 0..3 {
        data[c] = tree.fork[c] - tree.foot[c];
        data[3 + c] = limb[c] - tree.foot[c];
    }
    (data[6], data[7]) = (tree.radius[0], tree.radius[1]);
    let bytes = |d: &[f32; 84]| d.iter().flat_map(|v| v.to_le_bytes()).collect::<Vec<u8>>();
    record(out, "tree", &bytes(&data));
    let mut pompli = Pompli::default();
    let (mut frame, mut kept) = (0u32, 0);
    let mut play = |p: &mut Player, most: u32, stick: &dyn Fn(&Player) -> [f32; 2], jump: bool, stop: &dyn Fn(&Player) -> bool| {
        for i in 0..most {
            p.jump(jump && i < 15);
            p.step(&w, DT, stick(p), [0.0, 0.0], 4.2);
            pompli.hold(p.hold());
            let input = Input { at: p.feet(), view_yaw: p.yaw, airborne: p.airborne(), ground: tree.foot[1], pushing: false, indoor: 0.0, bump: false, resident: None, room: [0.0, 0.0, 1.0] };
            pompli.update(DT, &input, p.view(&w).eye, 24_000);
            if frame % 4 == 0 {
                let mut u: Uniform = pompli.uniform;
                for c in 0..3 {
                    u.root[c] -= tree.foot[c];
                }
                u.halo[2] = 0.0;
                u.turn[3] = p.yaw;
                let raw = unsafe { std::slice::from_raw_parts((&u as *const Uniform).cast::<u8>(), size_of::<Uniform>()) };
                record(out, &format!("f{kept:04}"), raw);
                kept += 1;
            }
            frame += 1;
            if stop(p) {
                break;
            }
        }
    };
    let still = |_: &Player| [0.0, 0.0];
    let never = |_: &Player| false;
    let place = |p: &Player| p.grip().map(|g| g.place);
    let towards = |p: &Player, sign: f32| {
        let (f, d) = (forward(p.yaw), [(limb[0] - tree.fork[0]) * sign, (limb[2] - tree.fork[2]) * sign]);
        let l = d[0].hypot(d[1]).max(1e-4);
        [(-f[1] * d[0] + f[0] * d[1]) / l, (f[0] * d[0] + f[1] * d[1]) / l]
    };
    play(&mut p, 30, &still, false, &never);
    play(&mut p, 20, &|_| [0.0, 1.0], true, &never);
    play(&mut p, 40, &still, false, &never);
    play(&mut p, 600, &|_| [0.0, 1.0], false, &|p| place(p) == Some(Place::Limb));
    play(&mut p, 20, &still, false, &never);
    play(&mut p, 45, &|p| towards(p, 1.0), false, &never);
    play(&mut p, 320, &still, false, &never);
    play(&mut p, 200, &|p| towards(p, -1.0), false, &|p| place(p) == Some(Place::Trunk));
    play(&mut p, 10, &still, false, &never);
    play(&mut p, 60, &|_| [1.0, 0.0], false, &never);
    play(&mut p, 400, &|_| [0.0, -1.0], false, &|p| p.grip().is_none());
    play(&mut p, 70, &still, false, &never);
    println!("CLIMB frames {kept}, fork {:.2} m, on tree at end: {}", data[1], p.grip().is_some());
}
