//! Estimate of the Metal memory the engine asks for, on the machine that runs it.
//! `gpu_inventory decode <dir>`: decodes the packs of an IPA in place (`*.raw`).
//! `gpu_inventory run <dir>`: plant buffers, then a walk with the cache rules of `Caches.swift`.
//! Buffers are counted in 16 KB pages, as `currentAllocatedSize` does at least.

use std::collections::HashMap;

use lueur_core::game::{Game, Input};
use lueur_core::world::meadow::{self, Blade};
use lueur_core::world::{flora, nature::Kit};
use lueur_core::{pack, village};

fn pages(bytes: usize) -> usize {
    bytes.div_ceil(16384) * 16384
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let dir = &args[1];
    if args[0] == "decode" {
        for name in ["nature.nnat", "village.nvil", "characters.nchr"] {
            let data = std::fs::read(format!("{dir}/{name}")).unwrap();
            let raw = pack::load(&data).expect(name);
            std::fs::write(format!("{dir}/{name}.raw"), &raw[..]).unwrap();
            if name == "characters.nchr" {
                let cast = lueur_core::character::Library::parse(&raw).expect("cast");
                let offsets: Vec<String> = cast.textures.iter().map(u32::to_string).collect();
                println!("cast_geometry {}\ncast_textures {}", cast.geometry.1, offsets.join(" "));
            }
        }
        return;
    }
    let mut plants = 0;
    for species in 0..11 {
        for level in 0..4 {
            let mesh = flora::mesh(species, level);
            let n = mesh.vertices.len();
            plants += pages(n * size_of::<flora::Vertex>());
            plants += pages(mesh.indices.len() * if n < 65536 { 2 } else { 4 });
        }
    }
    println!("plants {plants}");
    println!("node {}", pages(meadow::NODE_VERTICES * size_of::<meadow::Ground>()));

    assert!(village::install(&std::fs::read(format!("{dir}/village.nvil.raw")).unwrap()));
    let kits: Vec<Kit> = std::fs::read_to_string(format!("{dir}/kits.txt"))
        .unwrap()
        .lines()
        .map(|l| {
            let v: Vec<f32> = l.split_whitespace().map(|x| x.parse().unwrap()).collect();
            Kit {
                class: v[0] as u32,
                meshes: v[1] as u32,
                impostor: v[2] as u32,
                triangles: [v[3] as u32, v[4] as u32, v[5] as u32],
                distances: [v[6], v[7]],
                far: v[8],
                height: v[9],
                radius: v[10],
                reach: v.get(14).copied().unwrap_or(v[10] * 2.0 * std::f32::consts::SQRT_2),
                low: [v[15], v[16], v[17]],
                high: [v[18], v[19], v[20]],
                vertices: [v[11] as u32, v[12] as u32, v[13] as u32],
            }
        })
        .collect();
    let mut game = Game::new("");
    game.set_kits(&kits);
    // Last frame used and bytes; grass also keeps its blade count.
    let mut nodes: HashMap<[u32; 3], u32> = HashMap::new();
    let mut grass: HashMap<(i32, i32, u32), (u32, usize)> = HashMap::new();
    let (mut frame, mut peak_nodes, mut peak_grass, mut peak_blades) = (0_u32, 0, 0, 0);
    let (mut props, mut village_props) = (0, 0);
    let legs: [([f32; 3], u32, f32); 6] = [
        ([-12.0, 45.0, 0.0], 3600, 0.004),
        ([60.0, 60.0, 2.4], 3600, 0.001),
        ([60.0, 60.0, 0.8], 3600, 0.003),
        ([-12.0, 45.0, 3.1], 3600, 0.012),
        ([60.0, 60.0, 2.4], 3600, 0.0),
        ([-12.0, 45.0, 0.0], 3600, 0.02),
    ];
    for (at, frames, turn) in legs {
        game.place(at[0], at[1], at[2], -0.1);
        for n in 0..frames {
            frame += 1;
            let look = if n % 600 < 200 { turn } else { 0.0 };
            game.frame(&Input {
                dt: 1.0 / 60.0,
                width: 2532,
                height: 1170,
                temporal_supported: 1,
                spatial_supported: 1,
                touched: 1,
                stick: [0.0, 1.0],
                look: [look, 0.0],
                ..Default::default()
            });
            for node in &game.plan.nodes {
                nodes.insert([node.x, node.z, node.size].map(f32::to_bits), frame);
            }
            let mut sown = 0;
            for k in &game.plan.grass {
                let key = (k.cx, k.cz, k.level);
                if let Some(cell) = grass.get_mut(&key) {
                    cell.0 = frame;
                } else if frame == 1 || sown < 8 {
                    sown += 1;
                    let count = meadow::blades(&game.world, key.0, key.1, key.2).len();
                    game.planner.record_sown(key.0, key.1, key.2, count as u32);
                    grass.insert(key, (frame, count));
                }
            }
            if frame % 300 == 0 {
                nodes.retain(|_, used| frame - *used < 600);
            }
            if frame % 240 == 0 && grass.len() > 600 {
                grass.retain(|_, cell| frame - cell.0 < 240);
            }
            // One buffer per cell, as long as its largest level.
            let mut cells: HashMap<(i32, i32), usize> = HashMap::new();
            for (key, (_, count)) in &grass {
                let c = cells.entry((key.0, key.1)).or_default();
                *c = (*c).max(*count);
            }
            peak_nodes = peak_nodes.max(nodes.len());
            peak_grass = peak_grass.max(cells.values().map(|c| pages(c * size_of::<Blade>())).sum());
            let drawn: usize = game.plan.grass.iter().filter(|d| d.segments > 0).map(|d| d.count as usize).sum();
            peak_blades = peak_blades.max(drawn);
            props = props.max(game.plan.instances.len());
            village_props = village_props.max(game.plan.village.instances.len());
        }
    }
    println!("peak_nodes {peak_nodes}\npeak_grass {peak_grass}\npeak_blades {peak_blades}");
    println!("peak_props {props}\npeak_village_props {village_props}");
}
