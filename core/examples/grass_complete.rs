//! Grass sowing: a whole level against the completion of a coarser one
//! (`meadow::blades_from`), byte for byte and in thread CPU time.
//!
//! `cargo run --release --example grass_complete -- <dir> [reps]`, `<dir>`
//! holding `village.nvil`.

use lueur_core::village;
use lueur_core::world::meadow::{self, Blade, CELL};
use lueur_core::world::terrain::World;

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

fn bytes(v: &[Blade]) -> &[u8] {
    unsafe { std::slice::from_raw_parts(v.as_ptr().cast(), std::mem::size_of_val(v)) }
}

fn main() {
    let mut args = std::env::args().skip(1);
    let dir = args.next().unwrap_or_default();
    let reps: usize = args.next().and_then(|v| v.parse().ok()).unwrap_or(5);
    if let Ok(data) = std::fs::read(format!("{dir}/village.nvil")) {
        assert!(village::install(&data));
    }
    let w = World { seed: 7 };
    // A square of open ground and river banks, and one over the village.
    let (vx, vz) = ((village::ORIGIN.0 / CELL) as i32, (village::ORIGIN.1 / CELL) as i32);
    let cells: Vec<(i32, i32)> = [(0, 0), (vx, vz)]
        .iter()
        .flat_map(|&(x, z)| (0..49).map(move |k| (x + (k % 7 - 3) * 3, z + (k / 7 - 3) * 3)))
        .collect();
    for (have, want) in [(2, 1), (2, 0), (1, 0)] {
        let (mut whole, mut rest) = (f64::MAX, f64::MAX);
        for _ in 0..reps {
            let (mut a, mut b) = (0.0, 0.0);
            for &(x, z) in &cells {
                let mut made = meadow::blades(&w, x, z, have);
                let t = cpu();
                let full = meadow::blades(&w, x, z, want);
                let t1 = cpu();
                let added = meadow::blades_from(&w, x, z, want, meadow::capacity(have));
                let t2 = cpu();
                (a, b) = (a + t1 - t, b + t2 - t1);
                made.extend(added);
                assert!(bytes(&made) == bytes(&full), "cell {x} {z}, {have} -> {want}");
            }
            (whole, rest) = (whole.min(a), rest.min(b));
        }
        let n = cells.len() as f64;
        println!("L{have} -> L{want}: whole {:.0} us, completion {:.0} us a cell; {} cells identical", whole / n * 1e6, rest / n * 1e6, cells.len());
    }
}
