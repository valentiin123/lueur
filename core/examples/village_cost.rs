// Probe: what the village of Pomplis costs from a few viewpoints.
//   cargo run --release --example village_cost [-- poses.bin]
use std::time::Instant;

use lueur_core::math::{look_at, mul, perspective_reversed};
use lueur_core::pompli::Uniform;
use lueur_core::villagers::{Around, COUNT, Crowd};

struct Flat;
impl Around for Flat {
    fn ground(&self, _: f32, _: f32) -> f32 {
        0.0
    }
    fn indoors(&self, _: f32, _: f32) -> f32 {
        0.0
    }
    fn fit(&self, _: [f32; 4], _: [f32; 2]) -> [f32; 3] {
        [0.0, 0.0, 1.0]
    }
}

fn main() {
    let mut args = std::env::args().skip(1);
    let npom = include_bytes!("../../game/assets/hero/pompli.npom");
    let word = |i: usize| u32::from_le_bytes(npom[4 * i..4 * i + 4].try_into().unwrap());
    // Header of `cook_pompli.py`: see Pompli.swift.
    let (skin, strands, far, dome_far) = (word(3), word(4), word(9), word(10));
    let groups: [u32; 7] = std::array::from_fn(|i| word(11 + i));
    // Where the camera stands and looks, from the village origin.
    let views: [(&str, [f32; 3], [f32; 3]); 6] = [
        ("depart", [0.0, 2.2, -9.0], [0.0, 0.5, 2.0]),
        ("place", [0.0, 2.2, 4.0], [0.0, 0.5, -4.0]),
        ("ruelle", [0.5, 2.2, 7.0], [-2.0, 0.5, 14.0]),
        ("rive", [-4.0, 2.2, 5.0], [-10.0, 0.5, 11.0]),
        ("de haut", [0.0, 14.0, -20.0], [-2.0, 0.0, 6.0]),
        ("de pres", [-3.6, 1.0, 14.2], [-1.3, 0.3, 14.6]),
    ];
    println!("view | seen, strands, strand and accessory vertices, triangles, draws");
    for (name, eye, to) in views {
        let view = mul(&perspective_reversed(0.9, 2.16, 0.1, 500.0), &look_at(eye, to));
        let mut crowd = Crowd::new([0.0, 0.0]);
        let mut out = [[Uniform::default(); 2]; COUNT];
        let n = crowd.update(1.0 / 60.0, eye, &view, strands, &Flat, &mut out);
        let (mut tris, mut draws, mut fur, mut corners) = (0, 0, 0, 0);
        for [u, _] in &out[..n] {
            let folded = u.lod[0] >= 1.0;
            let mask = u.lod[1] as u32;
            let (mut face, mut runs, mut open) = (0, 0, false);
            for (g, &len) in groups.iter().enumerate() {
                let on = mask >> g & 1 == 1;
                if on && g == 1 && folded {
                    (face, runs, open) = (face + dome_far, runs + 1, false);
                } else if on {
                    (face, runs, open) = (face + len, runs + u32::from(!open), true);
                } else {
                    open = false;
                }
            }
            // Flattened strands (`lod.z` 1): three corners, one triangle.
            let (kept, per) = (u.turn[3].ceil() as u32, if u.lod[2] >= 1.0 { 3 } else { 5 });
            (fur, corners) = (fur + kept, corners + per * kept);
            tris += (if folded { far } else { skin } + face) / 3 + (per - 2) * kept;
            // Skin, face runs, coat, shadow, halo and pool.
            draws += 4 + runs;
            // What he wears: one more draw, not indexed.
            let (_, list, parts) = lueur_core::accessories::build();
            let [first, worn] = parts[u.lod[3] as usize - 1];
            // Vertices shaded: the distinct ones.
            let mut own = list[first as usize..(first + worn) as usize].to_vec();
            own.sort_unstable();
            own.dedup();
            (tris, draws, corners) = (tris + worn / 3, draws + 1, corners + own.len() as u32);
        }
        println!("{name} | {n}, {fur}, {corners}, {tris}, {draws}");
    }

    // CPU of a frame, everyone in view.
    let mut crowd = Crowd::new([0.0, 0.0]);
    let mut out = [[Uniform::default(); 2]; COUNT];
    let mut all = [0.0; 16];
    all[15] = 1.0;
    let frames = 20_000;
    let start = Instant::now();
    for _ in 0..frames {
        crowd.update(1.0 / 60.0, [0.0, 2.0, 30.0], &all, strands, &Flat, &mut out);
        std::hint::black_box(&out);
    }
    println!("Crowd::update {:.1} us per frame", start.elapsed().as_secs_f64() * 1e6 / f64::from(frames));

    // Argument: one pose of each villager at work, for `preview_pompli.py`.
    let Some(path) = args.next() else { return };
    let mut crowd = Crowd::new([0.0, 0.0]);
    let (mut since, mut shot) = ([0u32; COUNT], [None; COUNT]);
    for _ in 0..36_000 {
        crowd.update(1.0 / 60.0, [0.0, 2.0, 30.0], &all, strands, &Flat, &mut out);
        for (i, (v, _, p)) in crowd.positions().enumerate() {
            since[i] = if p.script.is_some_and(|s| s.busy == Some(v.work)) { since[i] + 1 } else { 0 };
            if since[i] == 100 + 7 * i as u32 && shot[i].is_none() {
                shot[i] = Some((v.routine, p.uniform));
            }
        }
    }
    let mut bytes = Vec::new();
    for (name, mut u) in shot.into_iter().flatten() {
        // At the origin, facing the camera of the preview.
        (u.root[0], u.root[1], u.root[2], u.turn[0], u.turn[1]) = (0.0, 0.0, 0.0, 0.0, 1.0);
        let mut label = [0u8; 16];
        label[..name.len()].copy_from_slice(name.as_bytes());
        bytes.extend_from_slice(&label);
        bytes.extend_from_slice(unsafe { std::slice::from_raw_parts((&u as *const Uniform).cast::<u8>(), size_of::<Uniform>()) });
    }
    std::fs::write(&path, bytes).expect("poses");
    // Their accessories: nine `[first, count]`, then the triangles expanded through the indices.
    let (vertices, list, ranges) = lueur_core::accessories::build();
    let mut acc: Vec<u8> = ranges.iter().flatten().flat_map(|x| x.to_le_bytes()).collect();
    for &i in &list {
        let v = &vertices[i as usize];
        acc.extend(v.position.iter().flat_map(|x| x.to_le_bytes()));
        acc.extend(v.normal.map(|x| x as u8));
        acc.extend(v.color);
    }
    std::fs::write(path + ".acc", acc).expect("accessories");
}
