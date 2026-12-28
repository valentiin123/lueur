//! The data of the map plan (`scripts/map_plan.py`), one record a line.
//! Without the cooked village: the natural ground, the wood and its animals.

use lueur_core::world::{forest, terrain::World};
use lueur_core::{game::SEED, wildlife::HOMES};

fn main() {
    let world = World { seed: SEED };
    for j in 0..256 {
        for i in 0..256 {
            let (x, z) = (-139.5 + i as f32, -99.5 + j as f32);
            let h = world.height(x, z);
            println!("g {h:.2} {:.2}", world.cover(x, z, h).forest);
        }
    }
    for [x, z, r] in forest::trunks(&world).all() {
        println!("t {x:.1} {z:.1} {r:.2}");
    }
    for (species, x, z) in HOMES {
        println!("a {} {x} {z} {} {}", species.name, species.roam, species.notice);
    }
    for (x, z) in forest::TRAIL {
        println!("p {x} {z}");
    }
    for (x, z, r) in forest::GLADES {
        println!("c {x} {z} {r}");
    }
}
