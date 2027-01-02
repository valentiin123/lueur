//! Replays the walking test without a GPU: at each step the frame planned with
//! the levels of the last place is set against the frame planned with its own,
//! and every item whose drawing differs is listed with the screen it covers.
//!   cargo run --release --example walk_probe -- village.nvil kits.txt [x z steps]
use lueur_core::{game::Input, village, world::meadow::Prop, world::nature::Kit};
use noolume_core_ffi::*;
use std::collections::BTreeMap;

const W: f32 = 422.0;
const H: f32 = 195.0;

/// Key: list, what it is, where it stands. Value: how it is drawn, sphere radius.
type Items = BTreeMap<(&'static str, u32, [i32; 3]), (Vec<(u32, u32)>, f32)>;

fn key(p: &Prop) -> [i32; 3] {
    [0, 1, 2].map(|i| (p.rows[i][3] * 100.0).round() as i32)
}

unsafe fn items(f: &Frame) -> Items {
    let mut out = Items::new();
    unsafe {
        let props = std::slice::from_raw_parts(f.instances, f.instance_count as usize);
        for d in std::slice::from_raw_parts(f.props, f.prop_count as usize) {
            for p in &props[d.first as usize..(d.first + d.count) as usize] {
                let e = out.entry(("plant", p.info[0] as u32, key(p))).or_default();
                e.0.push((d.lod, p.info[2].to_bits()));
                e.1 = (p.rows[0][0].powi(2) + p.rows[1][0].powi(2) + p.rows[2][0].powi(2)).sqrt();
            }
        }
        let inst = std::slice::from_raw_parts(f.village_instances, f.village_instance_count as usize);
        for d in std::slice::from_raw_parts(f.village, f.village_count as usize) {
            for p in &inst[d.first as usize..(d.first + d.count) as usize] {
                let e = out.entry(("village", d.flags & !4, key(p))).or_default();
                e.0.push((d.mesh, if d.flags & 4 == 0 { 1f32.to_bits() } else { p.info[1].to_bits() }));
                e.1 = d.index_count as f32 / 3.0;
            }
        }
        for (name, list, n) in [("vshadow", f.village_shadow, f.village_shadow_count), ("vfar", f.village_far, f.village_far_count)] {
            for d in std::slice::from_raw_parts(list, n as usize) {
                for p in &inst[d.first as usize..(d.first + d.count) as usize] {
                    let e = out.entry((name, d.flags & !4, key(p))).or_default();
                    e.0.push((d.mesh, if d.flags & 4 == 0 { 1f32.to_bits() } else { p.info[1].to_bits() }));
                }
            }
        }
        for (name, list, n) in [("pshadow", f.near_shadow, f.near_shadow_count), ("pfar", f.far_shadow, f.far_shadow_count)] {
            for d in std::slice::from_raw_parts(list, n as usize) {
                for p in &props[d.first as usize..(d.first + d.count) as usize] {
                    let e = out.entry((name, p.info[0] as u32, key(p))).or_default();
                    e.0.push((d.lod & 3, if d.lod & 4 == 0 { 1f32.to_bits() } else { p.info[2].to_bits() }));
                }
            }
        }
        for g in std::slice::from_raw_parts(f.grass, f.grass_count as usize) {
            let e = out.entry(("grass", 0, [g.cx, 0, g.cz])).or_default();
            e.0.push((g.count, g.segments * 1000 + g.level));
            e.1 = g.width;
        }
        for n in std::slice::from_raw_parts(f.nodes, f.node_count as usize) {
            let k = [n.x as i32, n.size as i32, n.z as i32];
            out.entry(("ground", 0, k)).or_default().0.push((0, 0));
        }
    }
    for v in out.values_mut() {
        v.0.sort_unstable();
    }
    out
}

fn main() {
    let a: Vec<String> = std::env::args().collect();
    let data = std::fs::read(&a[1]).expect("village");
    assert!(village::install(&data), "village");
    let kits: Vec<Kit> = std::fs::read_to_string(&a[2]).expect("kits").lines().map(|l| {
        let v: Vec<f32> = l.split_whitespace().map(|s| s.parse().unwrap()).collect();
        let u = |i: usize| v[i] as u32;
        Kit { class: u(0), meshes: u(1), impostor: u(2), triangles: [u(3), u(4), u(5)], vertices: [u(6), u(7), u(8)], distances: [v[9], v[10]], far: v[11], height: v[12], radius: v[13], reach: v.get(14).copied().unwrap_or(v[13] * 2.0 * std::f32::consts::SQRT_2), low: std::array::from_fn(|k| v.get(15 + k).copied().unwrap_or(-3.0 * v[13] - v[12])), high: std::array::from_fn(|k| v.get(18 + k).copied().unwrap_or(3.0 * v[13] + v[12])) }
    }).collect();
    let num = |i: usize, d: f32| a.get(i).map_or(d, |s| s.parse().unwrap());
    let (x, z, steps) = (num(3, -11.8), num(4, 66.0), num(5, 48.0) as u32);
    let verbose = a.get(6).map(|s| s.parse::<u32>().unwrap());
    unsafe {
        let h = noolume_new(noolume_settings_template());
        noolume_set_kits(h, kits.as_ptr(), kits.len() as u32);
        noolume_set_nature(h, 1);
        let input = Input { dt: 0.016, width: W as u32, height: H as u32, temporal_supported: 0, ..Default::default() };
        let still = |n: u32| {
            noolume_place(h, x, z - n as f32 * 0.25, 0.0, -0.08);
            noolume_frame(h, &input);
            noolume_place(h, x, z - n as f32 * 0.25, 0.0, -0.08);
            noolume_frame(h, &input)
        };
        let mut cost = [0u64; 5];
        for n in 0..steps {
            noolume_hold_detail(h, false);
            still(n);
            noolume_hold_detail(h, true);
            let held = items(&still(n + 1));
            noolume_hold_detail(h, false);
            let f = still(n + 1);
            let fresh = items(&f);
            for (c, v) in cost.iter_mut().zip([f.triangles, f.shadow_triangles, f.village_count, f.village_shadow_count + f.village_far_count, f.prop_count]) {
                *c += u64::from(v);
            }
            let m = f.uniforms.view_projection;
            // (changed items, screen share of their spheres) by list and kind.
            let mut sum: BTreeMap<(&str, u32), (u32, f32)> = BTreeMap::new();
            let mut list = Vec::new();
            let grass = |m: &Items| m.iter().filter(|e| e.0.0 == "grass").map(|(k, v)| (k.2, v.0[0].0)).collect::<BTreeMap<_, _>>();
            let (gp, gq) = (grass(&held), grass(&fresh));
            let mut blades = (0u32, 0u32);
            for (k, c) in &gq {
                blades.0 += c.abs_diff(*gp.get(k).unwrap_or(&0));
                blades.1 += c;
            }
            let mut keys: Vec<_> = held.keys().chain(fresh.keys()).collect();
            keys.sort_unstable();
            keys.dedup();
            for k in keys {
                let (p, q) = (held.get(k), fresh.get(k));
                if p.map(|v| &v.0) == q.map(|v| &v.0) || k.0 == "grass" {
                    continue;
                }
                // Share of the item's pixels that change mesh in this step.
                let mut cover: BTreeMap<u32, f32> = BTreeMap::new();
                for (sign, v) in [(-1.0, p), (1.0, q)] {
                    for &(lod, bits) in v.map_or(&[][..], |v| &v.0) {
                        let f = f32::from_bits(bits);
                        *cover.entry(if k.0 == "plant" { lod & 3 } else { lod }).or_default() += sign * if k.0 == "ground" { 1.0 } else if f >= 0.0 { f.min(1.0) } else { 1.0 + f };
                    }
                }
                let moved = cover.values().map(|c| c.abs()).fold(0.0, f32::max);
                if moved < 0.3 {
                    continue;
                }
                let at = k.2.map(|c| c as f32 / 100.0);
                let mut area = 0.0;
                if k.0 == "plant" {
                    let kit = (k.1 as usize).checked_sub(11).and_then(|i| kits.get(i));
                    let scale = q.or(p).unwrap().1;
                    let (hh, r): (f32, f32) = kit.map_or((1.0, 1.0), |k| (k.height * scale, k.radius * scale));
                    let c = [at[0], at[1] + hh * 0.5, at[2], 1.0];
                    let row = |i: usize| (0..4).map(|j| m[j * 4 + i] * c[j]).sum::<f32>();
                    let (cx, cy, cw) = (row(0), row(1), row(3));
                    if cw > 0.5 && (cx / cw).abs() < 1.2 && (cy / cw).abs() < 1.2 {
                        let px = m[5].abs() * H * 0.5 / cw;
                        area = (2.0 * r * px).min(W) * (hh * px).min(H) / (W * H);
                    }
                }
                let s = sum.entry((k.0, k.1)).or_default();
                s.0 += u32::from(moved > 0.5);
                s.1 += area * moved;
                list.push((area * moved + moved * 1e-6, *k, p.map(|v| v.0.clone()), q.map(|v| v.0.clone())));
            }
            let text: Vec<String> = sum.iter().map(|((l, s), (c, a))| format!("{l}{s}:{c}/{:.1}%", a * 100.0)).collect();
            println!("step {n}: blades {:.2}% nearmap {} farmap {} | {}", blades.0 as f32 / blades.1 as f32 * 100.0, f.update_near_shadow, f.update_far_shadow, text.join(" "));
            if verbose == Some(n) {
                list.sort_by(|a, b| b.0.total_cmp(&a.0));
                let show = |v: &Option<Vec<(u32, u32)>>| v.as_ref().map(|v| v.iter().map(|(l, s)| format!("{l}/{:.3}", f32::from_bits(*s))).collect::<Vec<_>>().join(","));
                for (area, k, p, q) in list.iter().filter(|e| e.1.0 != "ground").take(14) {
                    println!("  {:.2}% {} {} {:?} {:?} -> {:?}", area * 100.0, k.0, k.1, k.2, show(p), show(q));
                }
            }
        }
        let c = cost.map(|c| c / u64::from(steps));
        println!("mean: triangles {} shadow {} village draws {} village shadow draws {} plant draws {}", c[0], c[1], c[2], c[3], c[4]);
        noolume_free(h);
    }
}
