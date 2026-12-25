// Probe: do the places of the cast stand on free ground of a cooked village?
//   cargo run --release --example places -- village.nvil
use lueur_core::{character::PLACES, village};

fn main() {
    let path = std::env::args().nth(1).expect("village.nvil");
    assert!(village::install(&std::fs::read(path).expect("read")), "village");
    let site = village::site().expect("site");
    for (name, [x, z], _) in PLACES {
        let (wx, wz) = (village::ORIGIN.0 + x, village::ORIGIN.1 + z);
        let free = site.resolve(wx, wz).map(|(a, b)| (a - village::ORIGIN.0, b - village::ORIGIN.1));
        println!("{name:8} [{x}, {z}] -> {free:?} y {:?} indoors {}", site.surface(wx, wz), site.indoors(wx, wz));
    }
}
