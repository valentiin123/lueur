//! Generation cost of each piece, for the frame budget. `cargo run --release --example timing`.
use std::time::Instant;

use lueur_core::game::{Game, Input};
use lueur_core::world::{meadow, terrain::World};

fn main() {
    // With NOOLUME_VILLAGE, the cooked village stands in the world.
    if let Ok(path) = std::env::var("NOOLUME_VILLAGE") {
        assert!(lueur_core::village::install(&std::fs::read(path).unwrap()));
    }
    let w = World { seed: 7 };
    let time = |name: &str, f: &dyn Fn()| {
        let t = Instant::now();
        f();
        println!("{name}: {:.2} ms", t.elapsed().as_secs_f64() * 1000.0);
    };
    time("near grass cell", &|| drop(meadow::blades(&w, 0, 0, 0)));
    time("terrain node 32 m", &|| drop(meadow::node_mesh(&w, 0.0, 0.0, 32.0)));
    time("tree cell", &|| drop(meadow::props(&w, 0, 1, 1)));
    let mut g = Game::new("");
    let input = Input { dt: 1.0 / 60.0, width: 2532, height: 1170, temporal_supported: 1, spatial_supported: 1, ..Default::default() };
    time("first frame plan", &|| {});
    let t = Instant::now();
    g.frame(&input);
    println!("first plan: {:.1} ms", t.elapsed().as_secs_f64() * 1000.0);
    let mut worst = 0.0f64;
    let mut sum = 0.0;
    for i in 0..1200 {
        let mut input = input;
        input.stick = [0.0, 1.0];
        input.look = [0.004 * f32::from(i % 300 < 100), 0.0];
        let t = Instant::now();
        g.frame(&input);
        let ms = t.elapsed().as_secs_f64() * 1000.0;
        worst = worst.max(ms);
        sum += ms;
    }
    println!("walking plan: mean {:.2} ms, worst {:.2} ms", sum / 1200.0, worst);
}
