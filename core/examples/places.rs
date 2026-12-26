// Probe: do the routes of the inhabitants stay clear of the game's own collision?
//   cargo run --release --example places -- village.nvil
use lueur_core::{routines::ROUTINES, village};

fn main() {
    let path = std::env::args().nth(1).expect("village.nvil");
    assert!(village::install(&std::fs::read(path).expect("read")), "village");
    let site = village::site().expect("site");
    for r in &ROUTINES {
        let (mut at, mut worst, mut wet, mut bad) = (r.start, 0.0f32, 0, r.start);
        for &to in r.stops.iter().flat_map(|s| s.path).chain([&r.start]) {
            let steps = ((to[0] - at[0]).hypot(to[1] - at[1]) / 0.05).ceil().max(1.0) as usize;
            for k in 0..=steps {
                let t = k as f32 / steps as f32;
                let p = [at[0] + (to[0] - at[0]) * t, at[1] + (to[1] - at[1]) * t];
                let (x, z) = (village::ORIGIN.0 + p[0], village::ORIGIN.1 + p[1]);
                match site.surface(x, z) {
                    Some(feet) => {
                        let (a, b) = site.nearest_free(x, z, feet);
                        if (a - x).hypot(b - z) > worst {
                            (worst, bad) = ((a - x).hypot(b - z), p);
                        }
                    }
                    None => wet += 1,
                }
            }
            at = to;
        }
        println!("{:8} radius {:.2}: pushed at most {worst:.2} m (at {bad:?}), {wet} points in water", r.name, r.radius);
    }
}
