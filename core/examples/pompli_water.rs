//! `WaterFx` states of two baths for `scripts/preview_pompli.py --water=FILE`
//! (name in 16 bytes, then 164 floats): at mid-body and fully under, then drying,
//! and 48 frames of run-off at 16 i/s.
use lueur_core::pompli::HEIGHT;
use lueur_core::water::{Actor, Water, WaterFx};

fn main() {
    let path = std::env::args().nth(1).expect("output file");
    let mut out = Vec::new();
    let mut frames = Vec::new();
    for (bath, depth) in [("half", 0.42 * HEIGHT), ("full", 1.2 * HEIGHT)] {
        let mut water = Water::new(HEIGHT);
        water.set_lamps(&[[0.9, 0.9, 0.7, 1.0]]);
        // Feet at 0: in the water when its level is above them.
        let actor = |level: f32| Actor { at: [0.0; 3], yaw: 0.0, speed: 0.0, water: level };
        let run = |water: &mut Water, seconds: f32, level: f32| {
            for _ in 0..(seconds * 60.0).round() as u32 {
                water.step(1.0 / 60.0, actor(level));
            }
        };
        run(&mut water, 0.1, -0.01);
        run(&mut water, 3.0, depth);
        // Fully under: shown once out, nothing of him would be visible inside.
        if bath == "half" {
            push(&mut out, "half_in", &water.fx());
        }
        let mut since = 0.0;
        for (name, at) in [("out", 0.6), ("5s", 5.0), ("30s", 30.0), ("60s", 60.0), ("90s", 90.0), ("150s", 150.0), ("240s", 240.0)] {
            run(&mut water, at - since, -0.01);
            since = at;
            push(&mut out, &format!("{bath}_{name}"), &water.fx());
        }
        if bath == "full" {
            let mut again = Water::new(HEIGHT);
            again.set_lamps(&[[0.9, 0.9, 0.7, 1.0]]);
            run(&mut again, 0.1, -0.01);
            run(&mut again, 3.0, depth);
            for i in 0..48 {
                run(&mut again, 1.0 / 16.0, -0.01);
                push(&mut frames, &format!("run{i:03}"), &again.fx());
            }
        }
    }
    std::fs::write(&path, out).expect("write");
    std::fs::write(format!("{path}.run"), frames).expect("write");
}

fn push(out: &mut Vec<u8>, name: &str, fx: &WaterFx) {
    let mut key = [0u8; 16];
    key[..name.len()].copy_from_slice(name.as_bytes());
    out.extend(key);
    let floats = [fx.body, fx.state].into_iter().chain(fx.wet).chain(fx.film).chain(fx.ripples).chain(fx.lamps);
    out.extend(floats.chain([fx.flow]).chain(fx.spots).flatten().flat_map(f32::to_le_bytes));
}
