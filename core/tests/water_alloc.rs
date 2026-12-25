//! `Water::step` allocates nothing, whatever happens to the character.

use std::alloc::{GlobalAlloc, Layout, System};
use std::cell::Cell;

use lueur_core::water::{Actor, Water};

struct Counting;

// Per thread: the test harness allocates on its own threads meanwhile.
thread_local!(static COUNT: Cell<usize> = const { Cell::new(0) });

unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        COUNT.set(COUNT.get() + 1);
        unsafe { System.alloc(layout) }
    }
    unsafe fn dealloc(&self, ptr: *mut u8, layout: Layout) {
        unsafe { System.dealloc(ptr, layout) }
    }
}

#[global_allocator]
static ALLOCATOR: Counting = Counting;

#[test]
fn no_allocation_per_frame() {
    let mut water = Water::new(0.9);
    water.set_lamps(&[[1.0, 2.0, 0.0, 1.0]; 40]);
    let before = COUNT.get();
    for i in 0..6000 {
        // In and out of the water, running.
        let y = if (i / 300) % 2 == 0 { -0.4 } else { 0.2 };
        let at = [i as f32 * 0.05, y, 0.0];
        water.step(1.0 / 60.0, Actor { at, yaw: 1.0, speed: 3.0, water: 0.0 });
        std::hint::black_box((water.fx(), water.prints().len(), water.drops().len()));
    }
    assert_eq!(COUNT.get(), before);
}
