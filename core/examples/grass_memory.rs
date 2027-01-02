//! Bytes held by the grass of the engine, over one long walk: the model of
//! `GrassCache` (Caches.swift) and of the per-slot state buffers, before and
//! after the levels of a cell share one buffer (`share`, as in Swift). Checks
//! that every entry reads the same bytes, by fingerprint.
//!
//! `cargo run --release --example grass_memory -- <dir>` (`<dir>` as `bench`).

use std::collections::{HashMap, HashSet};
use std::rc::Rc;

use lueur_core::game::{Game, Input};
use lueur_core::village;
use lueur_core::world::meadow::{self, Blade};
use lueur_core::world::nature::Kit;

/// `makeBuffer` takes whole pages (16 KB on iPhone).
fn pages(blades: usize) -> usize {
    (blades * size_of::<Blade>()).div_ceil(16384) * 16384
}

fn kits(dir: &str) -> Vec<Kit> {
    let Ok(text) = std::fs::read_to_string(format!("{dir}/kits.txt")) else { return Vec::new() };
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

type Key = (i32, i32, u32);

/// One Metal buffer: the level whose blades it holds.
type Holds = Rc<Key>;

fn fingerprint(mut h: u64, blades: &[Blade]) -> u64 {
    for b in blades {
        let words = b.position.map(f32::to_bits).into_iter().chain([u32::from_le_bytes(b.shape), u32::from_le_bytes(b.tone)]);
        for w in words {
            h = (h ^ u64::from(w)).wrapping_mul(0x100_0000_01b3);
        }
    }
    h
}

/// `GrassCache.share`: the levels of one cell read one buffer, exactly as long
/// as the largest of them. Returns the buffers made (copies).
fn share(cache: &mut HashMap<Key, (u32, Holds)>, made: &HashMap<Key, Vec<Blade>>, x: i32, z: i32) -> u32 {
    let len = |k: &Key| made[k].len();
    let Some(top) = (0..3).map(|l| (x, z, l)).filter(|k| cache.contains_key(k)).max_by_key(len) else { return 0 };
    let mut buffer = cache[&top].1.clone();
    let mut copies = 0;
    if len(&buffer) > len(&top) && made[&*buffer].starts_with(&made[&top]) {
        buffer = Rc::new(top);
        copies = 1;
    }
    for level in 0..3 {
        if let Some(entry) = cache.get_mut(&(x, z, level)) {
            if made[&*buffer].starts_with(&made[&(x, z, level)]) {
                entry.1 = buffer.clone();
            }
        }
    }
    copies
}

fn main() {
    let dir = std::env::args().nth(1).unwrap_or_default();
    let installed = std::fs::read(format!("{dir}/village.nvil")).is_ok_and(|d| village::install(&d));
    let kits = kits(&dir);
    println!("village {installed}, kits {}", kits.len());
    let mut g = Game::new("");
    g.set_kits(&kits);

    let mut made: HashMap<Key, Vec<Blade>> = HashMap::new();
    let mut cache: HashMap<Key, (u32, Holds)> = HashMap::new(); // last frame used, buffer
    let mut pending: Vec<Key> = Vec::new();
    let mut frame = 0_u32;
    let (mut peak_old, mut peak_new, mut peak_cells, mut peak_blades) = (0, 0, 0, 0);
    let (mut sum_old, mut sum_new) = (0_u64, 0_u64);
    let mut peak_copies = 0;
    let (mut before, mut after) = (0xcbf2_9ce4_8422_2325_u64, 0xcbf2_9ce4_8422_2325_u64);
    // One session: village, then out and far, fast, then back.
    let legs: [([f32; 3], u32, f32); 6] =
        [([-12.0, 45.0, 0.0], 3600, 0.004), ([60.0, 60.0, 2.4], 3600, 0.001), ([60.0, 60.0, 0.8], 3600, 0.003),
         ([-12.0, 45.0, 3.1], 3600, 0.012), ([60.0, 60.0, 2.4], 3600, 0.0), ([-12.0, 45.0, 0.0], 3600, 0.02)];
    for (at, frames, turn) in legs {
        g.place(at[0], at[1], at[2], -0.1);
        for n in 0..frames {
            frame += 1;
            let input = Input {
                dt: 1.0 / 60.0,
                width: 2532,
                height: 1170,
                temporal_supported: 1,
                spatial_supported: 1,
                touched: 1,
                stick: [0.0, 1.0],
                look: [if n % 600 < 200 { turn } else { 0.0 }, 0.0],
                ..Default::default()
            };
            g.frame(&input);
            // Cells asked last frame arrive (all of them on the first).
            for k in &g.plan.grass {
                let key = (k.cx, k.cz, k.level);
                if let Some((used, _)) = cache.get_mut(&key) {
                    *used = frame;
                } else if !pending.contains(&key) && (frame == 1 || pending.len() < 8) {
                    pending.push(key);
                }
            }
            for key in pending.drain(..) {
                let blades = made.entry(key).or_insert_with(|| meadow::blades(&g.world, key.0, key.1, key.2));
                g.planner.record_sown(key.0, key.1, key.2, blades.len() as u32);
                cache.insert(key, (frame, Rc::new(key)));
                share(&mut cache, &made, key.0, key.1);
            }
            if frame % 240 == 0 && cache.len() > 600 {
                cache.retain(|_, (used, _)| frame - *used < 240);
                let mut copies = 0;
                let keys: Vec<Key> = cache.keys().copied().collect();
                for k in keys {
                    copies += share(&mut cache, &made, k.0, k.1);
                }
                peak_copies = peak_copies.max(copies);
            }
            let drawn: usize = g.plan.grass.iter().filter(|d| d.segments > 0).map(|d| d.count as usize).sum();
            peak_blades = peak_blades.max(drawn);
            if frame % 30 == 0 {
                let (mut old, mut new) = (0, 0);
                let mut seen = HashSet::new();
                for (key, (_, buffer)) in &cache {
                    let own = &made[key];
                    old += pages(own.len());
                    if seen.insert(Rc::as_ptr(buffer)) {
                        new += pages(made[&**buffer].len());
                    }
                    before = fingerprint(before, own);
                    after = fingerprint(after, &made[&**buffer][..own.len()]);
                }
                (peak_old, peak_new, peak_cells) = (peak_old.max(old), peak_new.max(new), peak_cells.max(cache.len()));
                sum_old += old as u64;
                sum_new += new as u64;
            }
        }
    }
    let samples = u64::from(frame / 30);
    let mb = |b: u64| b as f64 / 1e6;
    println!("cache: peak {peak_cells} entries; mean {:.1} -> {:.1} MB; peak {:.1} -> {:.1} MB",
             mb(sum_old / samples), mb(sum_new / samples), mb(peak_old as u64), mb(peak_new as u64));
    assert_eq!(before, after);
    println!("fingerprints own {before:016x}, shared {after:016x}; copies in one purge at most {peak_copies}");
    println!("blades drawn, peak {peak_blades}: states {:.1} MB, lists {:.1} MB (3 slots, 5/4 margin)",
             mb((peak_blades * 56 * 5 / 4 * 3) as u64), mb((peak_blades * 5 * 3) as u64));
}
