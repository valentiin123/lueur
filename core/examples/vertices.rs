//! Dumps what a few views hand to the GPU, for `scripts/count_vertices.py`.
//!
//! `cargo run --release --example vertices -- <dir>` (same inputs as `bench`)
//! writes `<dir>/view<n>.bin`: tagged records `u32 tag, a, b, c, u32 length`.

use std::io::Write;

use lueur_core::game::{Game, Input};
use lueur_core::village;
use lueur_core::world::nature::Kit;
use lueur_core::world::{flora, meadow};

const VIEWS: [(&str, [f32; 4]); 8] = [
    ("depart", [-12.0, 40.0, 0.0, -0.1]),
    ("village", [-12.0, 30.0, 0.0, -0.1]),
    ("village est", [-12.0, 30.0, 1.6, -0.1]),
    ("village sud", [-12.0, 30.0, 3.14, -0.1]),
    ("place", [-12.0, 10.0, 0.8, -0.2]),
    ("loin", [60.0, 60.0, 2.4, -0.1]),
    ("foret", [-60.0, -90.0, 1.0, 0.0]),
    ("foret ouest", [-60.0, -90.0, -1.6, 0.0]),
];

fn bytes<T>(v: &[T]) -> &[u8] {
    unsafe { std::slice::from_raw_parts(v.as_ptr().cast(), std::mem::size_of_val(v)) }
}

fn put(out: &mut Vec<u8>, head: [u32; 4], data: &[u8]) {
    out.extend_from_slice(bytes(&head));
    out.extend_from_slice(&(data.len() as u32).to_le_bytes());
    out.extend_from_slice(data);
}

fn read_kits(dir: &str) -> Vec<Kit> {
    let text = std::fs::read_to_string(format!("{dir}/kits.txt")).expect("kits.txt");
    text.lines()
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
        .collect()
}

fn main() {
    let dir = std::env::args().nth(1).expect("directory");
    assert!(village::install(&std::fs::read(format!("{dir}/village.nvil")).expect("village.nvil")));
    let kits = read_kits(&dir);
    let input = Input { dt: 1.0 / 60.0, width: 2532, height: 1170, temporal_supported: 1, touched: 1, ..Default::default() };
    for (n, (name, at)) in VIEWS.iter().enumerate() {
        let mut g = Game::new("");
        g.set_kits(&kits);
        g.place(at[0], at[1], at[2], at[3]);
        let mut state = g.frame(&input);
        // The planner learns node boxes and settles its levels over a few frames.
        for _ in 0..90 {
            for node in &g.plan.nodes {
                std::hint::black_box(meadow::node_mesh(&g.world, node.x, node.z, node.size));
            }
            state = g.frame(&input);
        }
        let p = &g.plan;
        let mut out = Vec::new();
        put(&mut out, [0, 0, 0, 0], name.as_bytes());
        put(&mut out, [1, 0, 0, 0], bytes(&state.uniforms.current));
        put(&mut out, [2, 0, 0, 0], bytes(&state.uniforms.shadow_near));
        put(&mut out, [3, 0, 0, 0], bytes(&state.uniforms.shadow_far));
        put(&mut out, [4, 0, 0, 0], bytes(&state.uniforms.eye));
        for node in &p.nodes {
            let (mesh, ..) = meadow::node_mesh(&g.world, node.x, node.z, node.size);
            let at: Vec<f32> = mesh.iter().flat_map(|v| v.position).collect();
            put(&mut out, [10, node.quads, 0, 0], bytes(&at));
        }
        put(&mut out, [11, 0, 0, 0], bytes(&meadow::node_indices()));
        for d in &p.grass {
            let blades = meadow::blades(&g.world, d.cx, d.cz, d.level);
            let count = (d.count as usize).min(blades.len());
            put(&mut out, [12, d.segments, d.level, d.width.to_bits()], bytes(&blades[..count]));
        }
        for (pass, draws) in [(20, &p.props), (21, &p.near_shadow), (22, &p.far_shadow)] {
            for d in draws.iter() {
                let items = &p.instances[d.first as usize..(d.first + d.count) as usize];
                put(&mut out, [pass, d.species, d.lod, 0], bytes(items));
            }
        }
        let v = &p.village;
        for (pass, draws) in [(30, &v.draws), (31, &v.shadow), (32, &v.far_shadow)] {
            for d in draws.iter() {
                let items = &v.instances[d.first as usize..(d.first + d.count) as usize];
                // The run of indices of the mesh, for the record that follows.
                put(&mut out, [33, d.index_first, d.index_count, 0], &[]);
                put(&mut out, [pass, d.mesh, d.flags, 0], bytes(items));
            }
        }
        // Procedural plants, every species and level.
        for species in 0..11 {
            for lod in 0..flora::LODS {
                let m = flora::mesh(species, lod);
                let at: Vec<f32> = m.vertices.iter().flat_map(|v| v.position).collect();
                put(&mut out, [40, species, lod, 0], bytes(&at));
                put(&mut out, [41, species, lod, 0], bytes(&m.indices));
            }
        }
        std::fs::File::create(format!("{dir}/view{n}.bin")).unwrap().write_all(&out).unwrap();
        println!("{name}: {} triangles, {} shadow", p.triangles, p.shadow_triangles);
    }
}
