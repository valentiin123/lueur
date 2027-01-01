//! Moving through the village: `Site::visible` listing the far casters every
//! frame against only when the far map is drawn (one frame in six).
//!
//! `cargo run --release --example village_far -- <dir> [reps]`.

use lueur_core::math::{look_at, mul, orthographic, perspective_reversed};
use lueur_core::village::{self, Visible};

#[repr(C)]
struct Timespec {
    sec: i64,
    nsec: i64,
}
unsafe extern "C" {
    fn clock_gettime(id: i32, t: *mut Timespec) -> i32;
}
/// CPU seconds of this thread (Linux `CLOCK_THREAD_CPUTIME_ID`).
fn cpu() -> f64 {
    let mut t = Timespec { sec: 0, nsec: 0 };
    unsafe { clock_gettime(3, &mut t) };
    t.sec as f64 + t.nsec as f64 * 1e-9
}

fn main() {
    let mut args = std::env::args().skip(1);
    let dir = args.next().unwrap_or_default();
    let reps: usize = args.next().and_then(|v| v.parse().ok()).unwrap_or(9);
    assert!(village::install(&std::fs::read(format!("{dir}/village.nvil")).unwrap()));
    let site = village::site().unwrap();
    let mut best = [f64::MAX; 2];
    let mut listed = [0; 2];
    for _ in 0..reps {
        for (mode, skip) in [false, true].into_iter().enumerate() {
            let mut out = Visible::default();
            out.step = 1.0 / 21.0;
            let (mut total, mut instances, mut far) = (0.0, 0, [0.0; 16]);
            for n in 0..1200u32 {
                let at = n as f32 * 0.05;
                let eye = [-40.0 + at, 6.0, 40.0];
                if n % 6 == 0 {
                    far = mul(&orthographic(90.0, 1.0, 900.0), &look_at([eye[0] + 100.0, 300.0, eye[2] + 100.0], eye));
                }
                let m = mul(&perspective_reversed(1.0, 2.16, 0.15, 6000.0), &look_at(eye, [eye[0] + 5.0, 5.0, eye[2] - 3.0]));
                out.skip_far = skip && n % 6 != 0;
                let t = cpu();
                site.visible(eye, &m, [&m, &far], &m, [eye[0], eye[2]], 0.9, false, &mut out);
                total += cpu() - t;
                instances += out.instances.len();
            }
            best[mode] = best[mode].min(total / 1200.0);
            listed[mode] = instances / 1200;
        }
    }
    println!("far list every frame: {:.1} us, {} instances; only when drawn: {:.1} us, {} instances", best[0] * 1e6, listed[0], best[1] * 1e6, listed[1]);
}
