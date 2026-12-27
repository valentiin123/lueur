//! Counted cost of a village of Pomplis and the CPU time of a frame for them.
//! `cargo run --release --example pompli_crowd`
use lueur_core::math::{look_at, mul, perspective_reversed};
use lueur_core::pompli::{Input, Pompli, Uniform};
use lueur_core::pompli_crowd::prepare;
use std::time::Instant;

fn main() {
    let data = std::fs::read(concat!(env!("CARGO_MANIFEST_DIR"), "/../game/assets/hero/pompli.npom")).unwrap();
    let word = |i: usize| u32::from_le_bytes(data[4 * i..4 * i + 4].try_into().unwrap());
    // Header: cook_pompli.py. Faces: mouth, eyes, glints (front, at rest).
    let (skin, strands, skin_far, dome_far) = (word(3) / 3, word(4), word(9) / 3, word(10) / 3);
    let (mouth, eyes, glints) = (word(11) / 3, word(12) / 3, word(13) / 3);
    let view = look_at([0.0, 1.2, 0.0], [0.0, 1.2, -10.0]);
    let vp = mul(&perspective_reversed(0.9076, 2.16, 0.17, 200.0), &view);
    let eye = [0.0, 1.2, 0.0];
    for (name, ranks) in [
        ("9, village", &[(2, 4.6), (3, 7.0), (4, 12.0)][..]),
        ("9, tous à 3 m", &[(9, 3.0)]),
        ("20, village", &[(3, 4.6), (5, 7.0), (6, 11.0), (6, 18.0)]),
        ("20, tous à 3 m", &[(20, 3.0)]),
    ] {
        let spots: Vec<[f32; 2]> = ranks
            .iter()
            .flat_map(|&(n, d): &(usize, f32)| (0..n).map(move |i| [(i as f32 - (n - 1) as f32 * 0.5) * 0.18, -d]))
            .collect();
        let mut herd: Vec<Pompli> = spots.iter().map(|_| Pompli::default()).collect();
        let mut members = vec![[Uniform::default(); 2]; spots.len()];
        let mut out = members.clone();
        let (frames, mut drawn) = (600, 0);
        let start = Instant::now();
        for _ in 0..frames {
            for ((p, s), m) in herd.iter_mut().zip(&spots).zip(&mut members) {
                let input = Input { at: [s[0], 0.0, s[1]], view_yaw: 0.0, airborne: false, ground: 0.0, pushing: false, indoor: 0.0, room: [0.0, 0.0, 1.0] };
                p.update(1.0 / 60.0, &input, eye, strands);
                *m = [p.uniform, p.previous];
            }
            drawn = prepare(&vp, eye, strands, &members, &mut out);
        }
        let us = start.elapsed().as_secs_f64() * 1e6 / f64::from(frames);
        let (mut full, mut lod, mut kept_all, mut vertices) = (0u64, 0u64, 0u64, 0u64);
        for m in &out[..drawn] {
            let u = m[0];
            let kept = u.turn[3].ceil() as u64;
            let (per, corners) = if u.lod[2] >= 1.0 { (1, 3) } else { (3, 5) };
            let far = u.lod[0] >= 1.0;
            let body = if far { skin_far + dome_far } else { skin + eyes } + mouth + glints;
            full += u64::from(skin + eyes + mouth + glints + 3 * strands);
            lod += u64::from(body) + per * kept;
            kept_all += kept;
            vertices += corners * kept;
        }
        println!("{name} : {drawn} tirés ; {full} -> {lod} triangles ; {kept_all} mèches, {vertices} sommets de mèches ; CPU {us:.0} µs");
    }
}
