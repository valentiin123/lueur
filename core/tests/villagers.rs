//! The nine Pomplis of the village. One test only for the allocation counter.

use std::alloc::{GlobalAlloc, Layout, System};
use std::sync::atomic::{AtomicUsize, Ordering};

use lueur_core::math::{look_at, mul, perspective_reversed};
use lueur_core::pompli::Uniform;
use lueur_core::routines::ROUTINES;
use lueur_core::villagers::{Around, BUDGET, COUNT, Crowd, VILLAGERS, shares};

struct Counting;
static ALLOCATIONS: AtomicUsize = AtomicUsize::new(0);
thread_local!(static COUNTED: std::cell::Cell<bool> = const { std::cell::Cell::new(false) });

unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 {
        if COUNTED.get() {
            ALLOCATIONS.fetch_add(1, Ordering::Relaxed);
        }
        unsafe { System.alloc(l) }
    }
    unsafe fn dealloc(&self, p: *mut u8, l: Layout) {
        unsafe { System.dealloc(p, l) }
    }
}

#[global_allocator]
static GLOBAL: Counting = Counting;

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

/// A matrix that sees everything.
const ALL: [f32; 16] = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0];

#[test]
fn every_villager_has_his_routine_name_and_colour() {
    for (i, a) in VILLAGERS.iter().enumerate() {
        assert!(ROUTINES.iter().any(|r| r.name == a.routine), "{}", a.name);
        assert!(a.coat != [1.0; 3], "{}: white is the hero's", a.name);
        for b in &VILLAGERS[i + 1..] {
            assert!(a.routine != b.routine && a.name != b.name);
            let apart: f32 = (0..3).map(|c| (a.coat[c] - b.coat[c]).abs()).sum();
            assert!(apart > 0.25, "{} and {} look alike", a.name, b.name);
        }
    }
}

#[test]
fn the_table_is_the_design_file() {
    let json = include_str!("../../docs/design/village-pomplis.json");
    // One block per inhabitant, each with its `"id"`.
    let blocks: Vec<&str> = json.split("\"id\"").skip(1).collect();
    assert_eq!(blocks.len(), COUNT);
    for v in &VILLAGERS {
        let b = blocks.iter().find(|b| b.contains(&format!("\"routine\": \"{}\"", v.routine))).expect(v.name);
        assert!(b.contains(&format!("\"nom\": \"{}\"", v.name)), "{}", v.name);
        assert!(b.contains(&format!("\"metier\": \"{}\"", v.job)), "{}", v.name);
        let list = b.split("\"albedo_lineaire\": [").nth(1).unwrap().split(']').next().unwrap();
        for ((c, x), white) in v.coat.iter().zip(list.split(',')).zip([0.905, 0.892, 0.882]) {
            let x: f32 = x.trim().parse().unwrap();
            assert!((c * white - x).abs() < 1e-4, "{}: {c} {x}", v.name);
        }
    }
}

#[test]
fn coats_thin_without_a_jump_and_within_the_budget() {
    let mut d = [3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0, 15.0, 20.0];
    let mut last = shares(&d);
    for n in 0..4000 {
        d[0] = 0.5 + n as f32 * 0.005;
        let now = shares(&d);
        assert!(now.iter().sum::<f32>() <= BUDGET + 1e-4);
        if n > 0 {
            assert!(now.iter().zip(last).all(|(a, b)| (a - b).abs() < 0.02), "{n}: {now:?} {last:?}");
        }
        last = now;
    }
}

#[test]
fn ten_minutes_of_village_life() {
    let mut crowd = Crowd::new([0.0, 0.0]);
    let mut out = [[Uniform::default(); 2]; COUNT];
    let eye = [0.0, 3.0, 8.0];
    let dt = 1.0 / 60.0;
    let mut soles: [[Option<[f32; 3]>; 2]; COUNT] = Default::default();
    let (mut planted, mut slid, mut walked) = (0u32, 0u32, [0.0f32; COUNT]);
    let mut at = [[0.0f32; 3]; COUNT];
    COUNTED.set(true);
    for frame in 0..36_000 {
        assert_eq!(crowd.update(dt, eye, &ALL, 22_024, &Flat, &mut out), COUNT);
        for (i, (v, place, p)) in crowd.positions().enumerate() {
            if frame > 0 {
                let step = (place[0] - at[i][0]).hypot(place[2] - at[i][2]);
                assert!(step <= v.speed * dt + 1e-3, "{} jumped {step}", v.name);
                walked[i] += step;
            }
            at[i] = place;
            assert_eq!(p.uniform.root[3], v.scale);
            assert_eq!(p.uniform.coat[..3], v.coat);
            for foot in 0..2 {
                let now = p.bearing(foot).then(|| p.sole(foot));
                if let (Some(a), Some(b)) = (soles[i][foot], now) {
                    planted += 1;
                    slid += u32::from((a[0] - b[0]).hypot(a[2] - b[2]) > 0.002);
                }
                soles[i][foot] = now;
            }
        }
    }
    COUNTED.set(false);
    assert_eq!(ALLOCATIONS.load(Ordering::Relaxed), 0);
    println!("bearing frames {planted}, slid {slid}, walked {walked:?}");
    assert!(walked.iter().all(|&w| w > 5.0), "{walked:?}");
    // A bearing foot stays put (tight turns clamp its reach now and then).
    assert!(planted > 10_000 && slid * 50 < planted, "{slid} of {planted}");

    // Out of view: nothing to draw, and they go on with their day.
    let behind = mul(&perspective_reversed(1.0, 2.0, 0.1, 500.0), &look_at([500.0, 2.0, 0.0], [600.0, 2.0, 0.0]));
    assert_eq!(crowd.update(dt, [500.0, 2.0, 0.0], &behind, 22_024, &Flat, &mut out), 0);

    // Walking into one moves the hero aside.
    let (v, place, _) = crowd.positions().next().unwrap();
    let (x, z) = crowd.push(place[0] + 0.05, place[1], place[2]);
    assert!((x - place[0]).hypot(z - place[2]) > 0.3, "{}", v.name);
}
