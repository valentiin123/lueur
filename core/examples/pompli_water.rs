//! `WaterFx` of a bath, for `scripts/preview_pompli.py --water=FILE`:
//! out of the water since 0.5 s, 25 s, 60 s and 100 s, 132 floats each.
use lueur_core::pompli::HEIGHT;
use lueur_core::water::{Actor, Water};

fn main() {
    let path = std::env::args().nth(1).expect("output file");
    let mut water = Water::new(HEIGHT);
    water.set_lamps(&[[0.9, 1.2, 0.8, 1.0]]);
    let actor = |y: f32| Actor { at: [0.0, y, 0.0], yaw: 0.0, speed: 0.0, water: -0.01 };
    let mut run = |seconds: f32, y: f32, water: &mut Water| (0..(seconds * 60.0) as u32).for_each(|_| water.step(1.0 / 60.0, actor(y)));
    run(3.0, -0.6, &mut water);
    let mut out = Vec::new();
    for seconds in [0.5, 24.5, 35.0, 40.0] {
        run(seconds, 0.0, &mut water);
        let fx = water.fx();
        let floats = [fx.body, fx.state]
            .into_iter()
            .chain(fx.wet)
            .chain(fx.film)
            .chain(fx.ripples)
            .chain(fx.lamps)
            .chain([fx.flow])
            .flatten();
        out.extend(floats.flat_map(f32::to_le_bytes));
    }
    std::fs::write(path, out).expect("write");
}
