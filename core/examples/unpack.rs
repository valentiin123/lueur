//! Time to decode packed cooked files, and the decoded bytes on disk.
//!
//! `cargo run --release --example unpack -- <packed>... ` writes `<packed>.raw`.

fn main() {
    for path in std::env::args().skip(1) {
        let data = std::fs::read(&path).unwrap();
        let mut best = f64::MAX;
        let mut out = Vec::new();
        for _ in 0..5 {
            let start = std::time::Instant::now();
            out = lueur_core::pack::load(&data).expect("damaged file").into_owned();
            best = best.min(start.elapsed().as_secs_f64() * 1000.0);
        }
        println!("{path}: {} -> {} bytes, best of 5 {best:.0} ms", data.len(), out.len());
        std::fs::write(format!("{path}.raw"), out).unwrap();
    }
}
