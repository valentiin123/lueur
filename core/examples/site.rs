//! Cost and output of `Site::visible` on a fixed walk through the cooked village.
//! `cargo run --release --example site -- <village.nvil> [reps]`: the hash
//! covers every draw, instance and count, so two builds can be compared.
use std::time::Instant;

use lueur_core::math::{look_at, mul, orthographic, perspective_reversed};
use lueur_core::village::{self, Draw, Visible, LEVEL, ORIGIN};

fn main() {
    let mut args = std::env::args().skip(1);
    let path = args.next().expect("village.nvil");
    let reps: usize = args.next().and_then(|v| v.parse().ok()).unwrap_or(5);
    assert!(village::install(&std::fs::read(path).unwrap()));
    let site = village::site().unwrap();
    const FRAMES: usize = 3000;
    let (mut best, mut hash) = (f64::MAX, 0);
    for _ in 0..reps {
        let mut out = Visible::default();
        let mut spent = 0.0;
        let mut h = 0xcbf2_9ce4_8422_2325u64;
        let mut totals = [0u64; 5];
        for n in 0..FRAMES {
            let t = n as f32 / FRAMES as f32;
            let (around, radius) = (t * 19.0, 6.0 + 60.0 * (0.5 - 0.5 * (t * 12.6).cos()));
            let hero = [ORIGIN.0 + radius * around.cos(), ORIGIN.1 + radius * around.sin()];
            let yaw = t * 71.0;
            let eye = [hero[0] - yaw.sin() * 5.0, LEVEL + 2.2, hero[1] + yaw.cos() * 5.0];
            let at = [hero[0], LEVEL + 1.0, hero[1]];
            let view = mul(&perspective_reversed(1.0, 2.16, 0.15, 6000.0), &look_at(eye, at));
            let sun = look_at([at[0] - 120.0, at[1] + 140.0, at[2] + 40.0], at);
            let near = mul(&orthographic(24.0, 1.0, 500.0), &sun);
            let far = mul(&orthographic(150.0, 1.0, 500.0), &sun);
            out.step = if n == 0 { 1.0 } else { 0.05 };
            let start = Instant::now();
            site.visible(eye, &view, [&near, &far], &near, hero, 1.0, false, &mut out);
            spent += start.elapsed().as_secs_f64();
            let mut add = |v: u32| h = (h ^ u64::from(v)).wrapping_mul(0x100_0000_01b3);
            for (which, list) in [&out.draws, &out.shadow, &out.far_shadow].into_iter().enumerate() {
                add(list.len() as u32);
                totals[which] += list.len() as u64;
                for &Draw { mesh, flags, first, count, index_first, index_count } in list {
                    [mesh, flags, first, count, index_first, index_count].into_iter().for_each(&mut add);
                }
            }
            for p in &out.instances {
                p.rows.iter().flatten().chain(&p.info).for_each(|v| add(v.to_bits()));
            }
            [out.triangles, out.shadow_triangles, out.culled].into_iter().for_each(&mut add);
            totals[3] += out.instances.len() as u64;
            totals[4] += u64::from(out.triangles);
        }
        best = best.min(spent / FRAMES as f64 * 1e6);
        assert!(hash == 0 || hash == h, "the output changes from run to run");
        hash = h;
        let mean = totals.map(|v| v / FRAMES as u64);
        println!("draws {} / {} / {}, instances {}, triangles {}", mean[0], mean[1], mean[2], mean[3], mean[4]);
    }
    println!("visible: {best:.1} us a frame (best of {reps}), output {hash:016x}");
}
