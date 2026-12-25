//! Walking costs no allocation on the frame's thread while no cell enters,
//! though the ring of cells to make ahead is listed again and again.

use std::alloc::{GlobalAlloc, Layout, System};
use std::cell::Cell;

use lueur_core::math::{look_at, mul, orthographic, perspective_reversed};
use lueur_core::planner::{Plan, Planner};
use lueur_core::world::terrain::World;

thread_local!(static ALLOCS: Cell<u64> = const { Cell::new(0) });

struct Counting;

unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, l: Layout) -> *mut u8 {
        let _ = ALLOCS.try_with(|a| a.set(a.get() + 1));
        unsafe { System.alloc(l) }
    }
    unsafe fn dealloc(&self, p: *mut u8, l: Layout) {
        unsafe { System.dealloc(p, l) }
    }
}

#[global_allocator]
static COUNTING: Counting = Counting;

#[test]
fn listing_the_ring_allocates_nothing() {
    let w = World { seed: 7 };
    let mut planner = Planner::new();
    let mut plan = Plan::default();
    let (mut quiet, mut allocs) = (0, 0);
    // There and back twice: the lists of the frame reach their size first.
    for n in 0..2400u32 {
        let step = if n / 600 % 2 == 0 { n % 600 } else { 600 - n % 600 };
        let (x, z) = (60.0 + step as f32 * 0.1, 60.0);
        let eye = [x - 5.0, 12.0, z];
        let vp = mul(&perspective_reversed(0.9, 2.16, 0.2, 5000.0), &look_at(eye, [x, 11.0, z]));
        let light = mul(&orthographic(240.0, 1.0, 900.0), &look_at([x + 200.0, 300.0, z + 100.0], [x, 0.0, z]));
        let before = ALLOCS.get();
        planner.plan(&w, &mut plan, 1, eye, &vp, &light, &light, &light, false);
        if n >= 1200 && planner.built == 0 {
            quiet += 1;
            allocs += ALLOCS.get() - before;
        }
        planner.settle();
    }
    assert!(quiet > 600);
    assert_eq!(allocs, 0, "over {quiet} frames");
}
