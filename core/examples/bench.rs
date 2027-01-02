//! Reproducible CPU bench of the core: thread CPU time (so a loaded machine
//! does not count), allocations, and a fingerprint of everything handed to the
//! GPU, to prove that an optimisation changes nothing.
//!
//! `cargo run --release --example bench -- <dir> [reps]` where `<dir>` holds
//! `village.nvil` and `kits.txt` (`scripts/bench_inputs.py`). Both are
//! optional: without them the bare procedural world is measured.

use std::alloc::{GlobalAlloc, Layout, System};
use std::hint::black_box;
use std::sync::atomic::{AtomicU64, Ordering};

use lueur_core::game::{Game, Input};
use lueur_core::planner::ground;
use lueur_core::village;
use lueur_core::world::nature::{self, Kit};
use lueur_core::world::{meadow, terrain::World};

struct Counting;
static ALLOCS: AtomicU64 = AtomicU64::new(0);
static BYTES: AtomicU64 = AtomicU64::new(0);

unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 {
        ALLOCS.fetch_add(1, Ordering::Relaxed);
        BYTES.fetch_add(l.size() as u64, Ordering::Relaxed);
        unsafe { System.alloc(l) }
    }
    unsafe fn dealloc(&self, p: *mut u8, l: Layout) {
        unsafe { System.dealloc(p, l) }
    }
    unsafe fn realloc(&self, p: *mut u8, l: Layout, n: usize) -> *mut u8 {
        ALLOCS.fetch_add(1, Ordering::Relaxed);
        BYTES.fetch_add(n as u64, Ordering::Relaxed);
        unsafe { System.realloc(p, l, n) }
    }
}

#[global_allocator]
static GLOBAL: Counting = Counting;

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

/// FNV-1a over the raw bytes of `#[repr(C)]` values without padding.
fn hash<T>(h: &mut u64, values: &[T]) {
    let bytes = unsafe { std::slice::from_raw_parts(values.as_ptr().cast::<u8>(), std::mem::size_of_val(values)) };
    for &b in bytes {
        *h = (*h ^ u64::from(b)).wrapping_mul(0x100_0000_01b3);
    }
    *h = (*h ^ values.len() as u64).wrapping_mul(0x100_0000_01b3);
}

fn read_kits(dir: &str) -> Vec<Kit> {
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

fn input() -> Input {
    Input { dt: 1.0 / 60.0, width: 2532, height: 1170, temporal_supported: 1, spatial_supported: 1, touched: 1, ..Default::default() }
}

fn frame(g: &mut Game, i: &Input, h: &mut u64) {
    let s = g.frame(i);
    let p = &g.plan;
    hash(h, std::slice::from_ref(&s.uniforms));
    hash(h, &[s.tier, s.fps, u32::from(s.update_far_shadow), u32::from(s.update_near_shadow), p.triangles, p.shadow_triangles, g.planner.built]);
    hash(h, &p.nodes);
    hash(h, &p.grass);
    hash(h, &[p.green_vertices]);
    hash(h, &p.instances);
    hash(h, &p.props);
    hash(h, &p.near_shadow);
    hash(h, &p.far_shadow);
    let v = &p.village;
    hash(h, &v.draws);
    hash(h, &v.shadow);
    hash(h, &v.far_shadow);
    hash(h, &v.instances);
}

/// Stick and look of frame `n` of a scenario.
type Script = fn(u32) -> ([f32; 2], f32);

const SCENES: [(&str, [f32; 4], u32, Script); 5] = [
    ("still, start", [-12.0, 40.0, 0.0, -0.1], 600, |_| ([0.0, 0.0], 0.0)),
    ("turn, village", [-12.0, 30.0, 0.0, -0.1], 600, |_| ([0.0, 0.0], 0.012)),
    ("walk, village", [-12.0, 45.0, 0.0, -0.1], 1200, |n| ([0.0, 1.0], if n % 240 < 90 { 0.012 } else { 0.0 })),
    ("walk, far", [60.0, 60.0, 2.4, -0.1], 1800, |n| ([0.0, 1.0], if n % 600 < 60 { 0.01 } else { 0.0 })),
    ("still, forest", [-60.0, -90.0, 1.0, 0.0], 600, |_| ([0.0, 0.0], 0.0)),
];

/// Name, start, metres a second, frames, script.
const MOVING: [(&str, [f32; 4], f32, u32, Script); 6] = [
    ("teleport", [60.0, 60.0, 2.4, -0.1], 9.0, 900, |_| ([0.0, 1.0], 0.0)),
    ("walk, village", [-12.0, 45.0, 0.0, -0.1], 4.2, 1200, |n| ([0.0, 1.0], if n % 240 < 90 { 0.012 } else { 0.0 })),
    ("walk, far", [60.0, 60.0, 2.4, -0.1], 4.2, 1800, |n| ([0.0, 1.0], if n % 600 < 60 { 0.01 } else { 0.0 })),
    ("run, far", [60.0, 60.0, 2.4, -0.1], 9.0, 1800, |n| ([0.0, 1.0], if n % 600 < 60 { 0.01 } else { 0.0 })),
    ("fastest, far", [60.0, 60.0, 2.4, -0.1], 20.0, 1200, |_| ([0.0, 1.0], 0.0)),
    // Runs, turns back on itself in a quarter of a second, runs again.
    ("run, about turns", [60.0, 60.0, 2.4, -0.1], 9.0, 1200, |n| ([0.0, 1.0], if n % 200 < 15 { std::f32::consts::PI / 15.0 } else { 0.0 })),
];
const PAUSE_MS: u64 = 2;

/// What an optimisation of the view must leave alone: grass, plants and every
/// shadow caster.
fn hash_kept(h: &mut u64, p: &lueur_core::planner::Plan) {
    hash(h, &p.grass);
    hash(h, &p.instances);
    hash(h, &p.props);
    hash(h, &p.near_shadow);
    hash(h, &p.far_shadow);
    for d in p.village.shadow.iter().chain(&p.village.far_shadow) {
        hash(h, &[d.mesh, d.flags, d.count]);
        hash(h, &p.village.instances[d.first as usize..(d.first + d.count) as usize]);
    }
}

/// Only what the GPU reads of a plan: every list drawn this frame, draw by
/// draw (the far cascade only when it is redrawn).
fn hash_read(h: &mut u64, s: &lueur_core::game::Settled, p: &lueur_core::planner::Plan) {
    hash(h, std::slice::from_ref(&s.uniforms));
    hash(h, &[s.tier, u32::from(s.update_far_shadow), u32::from(s.update_near_shadow), p.triangles, p.shadow_triangles, p.green_vertices]);
    hash(h, &p.nodes);
    hash(h, &p.grass);
    hash(h, &p.instances);
    hash(h, &p.props);
    hash(h, &p.near_shadow);
    hash(h, &p.far_shadow);
    let v = &p.village;
    let far: &[_] = if s.update_far_shadow { &v.far_shadow } else { &[] };
    for list in [&v.draws[..], &v.shadow[..], far] {
        hash(h, &[list.len() as u32]);
        for d in list {
            hash(h, &[d.mesh, d.flags, d.index_first, d.index_count, d.count]);
            hash(h, &v.instances[d.first as usize..(d.first + d.count) as usize]);
        }
    }
}

/// The engine meshes the nodes of a plan; the core learns their boxes from it.
fn build_nodes(g: &Game, built: &mut std::collections::HashSet<[u32; 3]>) {
    for n in &g.plan.nodes {
        if built.insert([n.x.to_bits(), n.z.to_bits(), n.size.to_bits()]) {
            let blank = meadow::Ground { position: [0.0; 3], normal: [0; 4], cover: [0; 4], coarse_height: 0.0, coarse_normal: [0; 4], coarse_cover: [0; 4] };
            let mut out = vec![blank; meadow::NODE_VERTICES];
            // As the engine: ready or made now.
            unsafe { ground::node_into(&g.world, n.x, n.z, n.size, out.as_mut_ptr()) };
            black_box(&out);
        }
    }
}

/// The node cache of the engine: meshes what a plan lacks, forgets after 600
/// frames unused. Returns how many nodes were made and their CPU seconds.
#[derive(Default)]
struct Engine {
    nodes: std::collections::HashMap<[u32; 3], u32>,
    frame: u32,
    out: Vec<meadow::Ground>,
}

impl Engine {
    fn update(&mut self, g: &Game) -> (u32, f64) {
        self.frame += 1;
        let (mut made, mut spent) = (0, 0.0);
        for n in &g.plan.nodes {
            let key = [n.x.to_bits(), n.z.to_bits(), n.size.to_bits()];
            if self.nodes.insert(key, self.frame).is_none() {
                let t = cpu();
                // `BEFORE=1`: meshed in the frame, as before the thread made them.
                if std::env::var_os("BEFORE").is_some() {
                    black_box(meadow::node_mesh(&g.world, n.x, n.z, n.size));
                } else {
                    unsafe { ground::node_into(&g.world, n.x, n.z, n.size, self.out.as_mut_ptr()) };
                }
                black_box(&self.out);
                spent += cpu() - t;
                made += 1;
            }
        }
        if self.frame % 300 == 0 {
            self.nodes.retain(|_, used| self.frame - *used < 600);
        }
        (made, spent)
    }
}

/// Where the teleport scenario lands, every 150 frames.
const JUMPS: [[f32; 2]; 6] = [[-200.0, 150.0], [500.0, -420.0], [-900.0, -700.0], [-12.0, 45.0], [1400.0, 900.0], [60.0, 60.0]];

fn main() {
    let mut args = std::env::args().skip(1);
    let dir = args.next().unwrap_or_default();
    let reps: usize = args.next().and_then(|v| v.parse().ok()).unwrap_or(3);
    let t = cpu();
    let village = std::fs::read(format!("{dir}/village.nvil")).ok();
    if let Some(data) = &village {
        let start = cpu();
        assert!(village::install(data));
        println!("village parse: {:.1} ms CPU", (cpu() - start) * 1e3);
    }
    let kits = read_kits(&dir);
    println!("village: {}, kits: {} (setup {:.0} ms)", village.is_some(), kits.len(), (cpu() - t) * 1e3);

    // `ONLY=scenes` or `ONLY=moving` runs one part, `SCENE=<name>` one scene.
    let only = std::env::var("ONLY").unwrap_or_default();
    let scene = std::env::var("SCENE").unwrap_or_default();
    let wanted = |part: &str, name: &str| (only.is_empty() || only == part) && (scene.is_empty() || scene == name);

    // Frames.
    for (name, at, frames, script) in SCENES.into_iter().filter(|s| wanted("scenes", s.0)) {
        let mut best = f64::MAX;
        let (mut allocs, mut bytes, mut mean, mut h, mut kept) = (0, 0, [0u64; 5], 0, 0);
        for rep in 0..reps {
            let mut g = Game::new("");
            g.set_kits(&kits);
            g.place(at[0], at[1], at[2], at[3]);
            h = 0xcbf2_9ce4_8422_2325;
            kept = h;
            let mut built = std::collections::HashSet::new();
            let mut read = h;
            // Loading and the first fades are not the steady state.
            for _ in 0..60 {
                frame(&mut g, &input(), &mut h);
                build_nodes(&g, &mut built);
                hash_kept(&mut kept, &g.plan);
            }
            let (mut total, mut worst) = (0.0, 0.0f64);
            let (mut a, mut b) = (0, 0);
            mean = [0; 5];
            for n in 0..frames {
                let (stick, look) = script(n);
                let i = Input { stick, look: [look, 0.0], ..input() };
                let (a0, b0) = (ALLOCS.load(Ordering::Relaxed), BYTES.load(Ordering::Relaxed));
                let t = cpu();
                let s = g.frame(&i);
                let d = cpu() - t;
                black_box(s.render_width);
                a += ALLOCS.load(Ordering::Relaxed) - a0;
                b += BYTES.load(Ordering::Relaxed) - b0;
                total += d;
                worst = worst.max(d);
                build_nodes(&g, &mut built);
                if rep == 0 {
                    hash_read(&mut read, &s, &g.plan);
                }
                if rep == 0 && n % 7 == 0 {
                    hash_kept(&mut kept, &g.plan);
                }
                let p = &g.plan;
                mean[3] += p.nodes.iter().filter(|n| n.quads & 1 != 0).count() as u64;
                mean[4] += u64::from(p.village.triangles);
                hash(&mut h, std::slice::from_ref(&s.uniforms));
                hash(&mut h, &[p.triangles, p.shadow_triangles, p.green_vertices, u32::from(s.update_far_shadow), u32::from(s.update_near_shadow)]);
                // Hashing everything costs more than a frame: once in the
                // first repetition of one frame in seven.
                if rep == 0 && n % 7 == 0 {
                    let mut full = h;
                    hash(&mut full, &p.nodes);
                    hash(&mut full, &p.grass);
                    hash(&mut full, &p.instances);
                    hash(&mut full, &p.props);
                    hash(&mut full, &p.near_shadow);
                    hash(&mut full, &p.far_shadow);
                    let v = &p.village;
                    hash(&mut full, &v.draws);
                    hash(&mut full, &v.shadow);
                    hash(&mut full, &v.far_shadow);
                    hash(&mut full, &v.instances);
                    println!("  # {name} {n} {full:016x}");
                }
                mean[0] += p.instances.len() as u64;
                mean[1] += p.village.instances.len() as u64;
                mean[2] += u64::from(p.triangles);
            }
            if rep == 0 {
                println!("  = {name} kept {kept:016x}");
                println!("  = {name} read {read:016x}");
            }
            best = best.min(total / f64::from(frames));
            (allocs, bytes) = (a / u64::from(frames), b / u64::from(frames));
            if rep + 1 == reps {
                println!(
                    "{name}: {:.0} us/frame (worst {:.1} ms), {allocs} allocs, {} KiB/frame; {} plants, {} village, {} k tri; key {h:016x}",
                    best * 1e6,
                    worst * 1e3,
                    bytes / 1024,
                    mean[0] / u64::from(frames),
                    mean[1] / u64::from(frames),
                    mean[2] / u64::from(frames) / 1000,
                );
                println!("  drawn: {} nodes, {} k village triangles", mean[3] / u64::from(frames), mean[4] / u64::from(frames) / 1000);
            }
        }
    }

    // The worst frames when moving: each frame keeps its best time over the
    // repetitions, so that a busy machine does not make the tail.
    for (name, at, speed, frames, script) in MOVING.into_iter().filter(|s| wanted("moving", s.0)) {
        let mut times = vec![f64::MAX; frames as usize];
        let mut built_at = vec![0; frames as usize];
        let mut ground = vec![f64::MAX; frames as usize];
        let mut made = vec![0; frames as usize];
        let mut late = 0;
        for _ in 0..reps {
            let mut g = Game::new(&format!("move_speed = {speed}"));
            g.set_kits(&kits);
            g.place(at[0], at[1], at[2], at[3]);
            let mut engine = Engine::default();
            let blank = meadow::Ground { position: [0.0; 3], normal: [0; 4], cover: [0; 4], coarse_height: 0.0, coarse_normal: [0; 4], coarse_cover: [0; 4] };
            engine.out = vec![blank; meadow::NODE_VERTICES];
            for _ in 0..60 {
                g.frame(&input());
                engine.update(&g);
            }
            for n in 0..frames {
                let (stick, look) = script(n);
                if name == "teleport" && n % 150 == 149 {
                    let to = JUMPS[(n / 150) as usize % JUMPS.len()];
                    g.place(to[0], to[1], at[2], at[3]);
                }
                let k = n as usize;
                let t = cpu();
                black_box(g.frame(&Input { stick, look: [look, 0.0], ..input() }).render_width);
                times[k] = times[k].min(cpu() - t);
                built_at[k] = g.planner.built;
                let (count, spent) = engine.update(&g);
                (made[k], ground[k]) = (count, ground[k].min(spent));
                // Frames are 16.7 ms apart on the device: leave the other
                // threads the same time.
                std::thread::sleep(std::time::Duration::from_millis(PAUSE_MS));
            }
            late = late.max(g.planner.late);
        }
        let both: Vec<f64> = times.iter().zip(&ground).map(|(a, b)| a + b).collect();
        let pct = |v: &[f64], p: f64| {
            let mut s = v.to_vec();
            s.sort_by(f64::total_cmp);
            s[((s.len() - 1) as f64 * p) as usize] * 1e3
        };
        println!(
            "ground {name}: {} nodes in {} frames (most {}), p99 {:.2} ms, worst {:.2}; core+ground p99 {:.2}, worst {:.2}",
            made.iter().sum::<u32>(), made.iter().filter(|&&m| m > 0).count(), made.iter().max().unwrap(),
            pct(&ground, 0.99), pct(&ground, 1.0), pct(&both, 0.99), pct(&both, 1.0),
        );
        println!("late {name}: {late}");
        let mean = times.iter().sum::<f64>() / f64::from(frames);
        let making: Vec<f64> = times.iter().zip(&built_at).filter(|(_, b)| **b > 0).map(|(t, _)| *t).collect();
        let mut sorted = times.clone();
        sorted.sort_by(f64::total_cmp);
        let q = |p: f64| sorted[((sorted.len() - 1) as f64 * p) as usize] * 1e3;
        println!(
            "moving {name}: mean {:.2} ms, p99 {:.2}, p99.9 {:.2}, worst {:.2}; {} frames with new cells (mean {:.2} ms)",
            mean * 1e3, q(0.99), q(0.999), q(1.0), making.len(),
            making.iter().sum::<f64>() / making.len().max(1) as f64 * 1e3,
        );
    }

    if !only.is_empty() {
        return;
    }
    // Generation, as done when walking.
    let w = World { seed: 7 };
    let time = |name: &str, n: u32, f: &mut dyn FnMut(u32, &mut u64)| {
        let (mut best, mut h, mut a) = (f64::MAX, 0, 0);
        for _ in 0..reps {
            h = 0xcbf2_9ce4_8422_2325;
            let mut total = 0.0;
            a = ALLOCS.load(Ordering::Relaxed);
            for k in 0..n {
                let t = cpu();
                f(k, &mut h);
                total += cpu() - t;
            }
            a = (ALLOCS.load(Ordering::Relaxed) - a) / u64::from(n);
            best = best.min(total / f64::from(n));
        }
        println!("{name}: {:.1} us, {a} allocs; key {h:016x}", best * 1e6);
    };
    let at = |k: u32| ((k % 7) as i32 - 3, (k / 7) as i32 - 3);
    for level in 0..3 {
        time(&format!("grass cell L{level}"), 49, &mut |k, h| {
            let (x, z) = at(k);
            let v = meadow::blades(&w, x * 3, z * 3, level);
            hash(h, &v);
        });
    }
    time("terrain node", 49, &mut |k, h| {
        let (x, z) = at(k);
        let size = [32.0, 64.0, 128.0][(k % 3) as usize];
        let (v, low, high) = meadow::node_mesh(&w, x as f32 * size, z as f32 * size, size);
        hash(h, &v);
        hash(h, &[low, high]);
    });
    for layer in 0..2 {
        time(&format!("prop cell layer {layer}"), 49, &mut |k, h| {
            let (x, z) = at(k);
            let v = meadow::props(&w, layer, x, z);
            hash(h, &v);
        });
    }
    if !kits.is_empty() {
        let pools = nature::pools(&kits);
        time("detail cell (no village test)", 49, &mut |k, h| {
            let (x, z) = at(k);
            let v = nature::details(&w, &kits, &pools, meadow::SPECIES, x * 4, z * 4, |x, z| {
                let height = w.height(x, z);
                Some(nature::Spot { height, forest: w.cover(x, z, height).forest, village: false, path: false })
            });
            hash(h, &v);
        });
    }
    time("terrain noise texture 256", 1, &mut |_, h| hash(h, &lueur_core::world::noise::texture(256, 7)));
    time("contact map", 4, &mut |k, h| {
        let mut out = vec![0; 256 * 256 * 4];
        lueur_core::contact::draw(&w, k as f32 * 8.0 - 20.0, 20.0, 32.0, 256, &mut out);
        hash(h, &out);
    });
    time("all plant meshes", 1, &mut |_, h| {
        for s in 0..meadow::SPECIES {
            for l in 0..lueur_core::world::flora::LODS {
                let m = lueur_core::world::flora::mesh(s, l);
                hash(h, &m.vertices);
                hash(h, &m.indices);
            }
        }
    });
    time("height x 10000", 4, &mut |k, h| {
        let mut sum = 0.0f32;
        for n in 0..10_000 {
            let (x, z) = ((n % 100) as f32 * 3.7 - 180.0, (n / 100) as f32 * 4.3 - 210.0 + k as f32);
            sum += black_box(w.height(x, z));
        }
        hash(h, &[sum]);
    });
    time("first load (all threads, this thread only)", 1, &mut |_, h| {
        let mut g = Game::new("");
        g.set_kits(&kits);
        frame(&mut g, &input(), h);
    });
    for threads_wall in 0..1 {
        let t = std::time::Instant::now();
        let mut g = Game::new("");
        g.set_kits(&kits);
        g.frame(&input());
        println!("first load, wall {threads_wall}: {:.0} ms", t.elapsed().as_secs_f64() * 1e3);
    }
}
