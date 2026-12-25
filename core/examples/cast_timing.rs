// Probe: CPU time of a frame of the cast, everyone posed.
//   cargo run --release --example cast_timing -- characters.nchr
use std::sync::Arc;
use std::time::Instant;

use lueur_core::character::{Cast, HeroState, Library};

fn main() {
    let path = std::env::args().nth(1).expect("characters.nchr");
    let library = Arc::new(Library::parse(&lueur_core::pack::load(&std::fs::read(path).expect("read")).expect("pack")).expect("library"));
    let mut place = |_: &str, [x, z]: [f32; 2]| [x, 0.0, z];
    let mut cast = Cast::new(library, Some(&mut place));
    let mut all = [0.0; 16];
    all[15] = 1.0;
    let mut hero = HeroState { at: [0.0; 3], view_yaw: 0.0, airborne: false, ground: 0.0 };
    let frames = 20_000;
    let start = Instant::now();
    for i in 0..frames {
        hero.at[2] = 10.0 + 8.0 * (i as f32 * 0.005).sin();
        cast.update(1.0 / 60.0, &hero, [0.0, 2.0, 30.0], &all, &|_, _| 0.0);
        std::hint::black_box(&cast.palette);
    }
    let each = start.elapsed().as_secs_f64() * 1e6 / f64::from(frames);
    println!("{each:.1} us per frame, {} draws, {} bytes of palette", cast.draws.len(), cast.palette.len() * 4);
}
