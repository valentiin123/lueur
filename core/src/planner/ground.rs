//! Ground nodes made ahead on the cells thread (docs/tech/optim-sol.md). The
//! engine asks for the same nodes at the same frames as before; this only has
//! them ready. Nobody but the thread ever waits for a lock.

use std::sync::{Arc, RwLock};

use super::Map;
use crate::village;
use crate::world::meadow::{self, Ground};
use crate::world::terrain::World;

/// How far the eye may go before a node it was not asked for can be needed.
pub(super) const REACH: f32 = 24.0;
/// Metres and frames between two listings.
pub(super) const STEP: f32 = 4.0;
pub(super) const EVERY: u64 = 60;
/// Frames after which a node the engine had is made again: it keeps it 600.
pub(super) const STALE: u64 = 300;
/// Listings a node no longer asked for is kept, so that going to and fro does
/// not make it again.
pub(super) const KEPT: u64 = 8;
/// Nodes listed at most.
pub(super) const HELD: usize = 1024;

/// Corner and side, as bits.
pub(super) type Key = [u32; 3];

pub(super) fn key(x: f32, z: f32, size: f32) -> Key {
    [x.to_bits(), z.to_bits(), size.to_bits()]
}

pub(super) struct Made {
    pub vertices: Vec<Ground>,
    pub low: f32,
    pub high: f32,
    /// Listing that last could need it.
    pub seen: u64,
}

#[derive(Default)]
pub(super) struct Ready {
    /// Listings so far.
    pub listing: u64,
    /// Seed and village the nodes were made with.
    pub of: (u32, bool),
    pub nodes: Map<Key, Made>,
}

/// The nodes made ahead by one planner.
#[derive(Clone, Default)]
pub struct Store(pub(super) Arc<RwLock<Ready>>);

/// The store of the planner that last started its thread: `noolume_node` is
/// only given a seed.
static CURRENT: RwLock<Option<Store>> = RwLock::new(None);

impl Store {
    /// Copies the node into `out` if it is ready and returns its lowest
    /// ground. Never waits.
    ///
    /// # Safety
    /// `out` has room for `NODE_VERTICES`.
    pub unsafe fn take(&self, world: &World, x: f32, z: f32, size: f32, out: *mut Ground) -> Option<f32> {
        let ready = self.0.try_read().ok()?;
        if ready.of != (world.seed, village::site().is_some()) {
            return None;
        }
        let made = ready.nodes.get(&key(x, z, size))?;
        unsafe { std::ptr::copy_nonoverlapping(made.vertices.as_ptr(), out, made.vertices.len()) };
        meadow::publish_bounds(world, x, z, size, made.low, made.high);
        Some(made.low)
    }

    pub(super) fn make_current(&self) {
        if let Ok(mut current) = CURRENT.write() {
            *current = Some(self.clone());
        }
    }
}

/// The node into `out`, ready or made now; returns its lowest ground.
///
/// # Safety
/// `out` has room for `NODE_VERTICES`.
pub unsafe fn node_into(world: &World, x: f32, z: f32, size: f32, out: *mut Ground) -> f32 {
    let current = CURRENT.try_read().ok();
    if let Some(store) = current.as_deref().and_then(Option::as_ref)
        && let Some(low) = unsafe { store.take(world, x, z, size, out) }
    {
        return low;
    }
    let (v, low, _) = meadow::node_mesh(world, x, z, size);
    unsafe { std::ptr::copy_nonoverlapping(v.as_ptr(), out, v.len()) };
    low
}

#[cfg(test)]
mod tests {
    use std::collections::HashMap;

    use super::*;
    use crate::math::{look_at, mul, orthographic, perspective_reversed};
    use crate::planner::{Plan, Planner};
    use crate::world::meadow::NODE_VERTICES;

    const W: World = World { seed: 7 };

    fn step(p: &mut Planner, plan: &mut Plan, x: f32, z: f32, yaw: f32) {
        let ground = W.height(x, z);
        let eye = [x - yaw.sin() * 5.0, ground + 2.2, z + yaw.cos() * 5.0];
        let vp = mul(&perspective_reversed(0.9, 2.16, 0.2, 5000.0), &look_at(eye, [x, ground + 1.2, z]));
        let light = mul(&orthographic(240.0, 1.0, 900.0), &look_at([x + 200.0, 300.0, z + 100.0], [x, 0.0, z]));
        p.plan(&W, plan, 1, eye, &vp, &light, &light, &light, false);
    }

    fn blank() -> Vec<Ground> {
        vec![Ground { position: [0.0; 3], normal: [0; 4], cover: [0; 4], coarse_height: 0.0, coarse_normal: [0; 4], coarse_cover: [0; 4] }; NODE_VERTICES]
    }

    fn bytes(v: &[Ground]) -> &[u8] {
        unsafe { std::slice::from_raw_parts(v.as_ptr().cast(), std::mem::size_of_val(v)) }
    }

    /// Runs as the engine does (600 frames of memory): walks far, stands,
    /// turns back, runs at full speed. Counts the nodes that were not ready,
    /// after the start.
    fn run(margin: f32) -> (u32, u32) {
        let mut p = Planner::new();
        p.set_ahead_margin(margin);
        let store = p.ground_store();
        let (mut plan, mut out) = (Plan::default(), blank());
        let mut engine: HashMap<Key, u64> = HashMap::new();
        let (mut x, z) = (3000.0f32, 2000.0f32);
        let (mut late, mut taken, mut most) = (0, 0, 0);
        for frame in 1..=2400u64 {
            let speed: f32 = match frame {
                0..700 => 9.0,
                700..1500 => 0.0,
                _ => 20.0,
            };
            // Behind for eleven seconds, then ahead again.
            let yaw = if (750..1450).contains(&frame) { -1.57 } else { 1.57 };
            x += speed / 60.0;
            step(&mut p, &mut plan, x, z, yaw);
            for n in &plan.nodes {
                if engine.insert(key(n.x, n.z, n.size), frame).is_none() && frame > 3 {
                    match unsafe { store.take(&W, n.x, n.z, n.size, out.as_mut_ptr()) } {
                        Some(low) => {
                            // Checked on one in eight: making them is slow.
                            if taken % 8 == 0 {
                                let (made, l, _) = meadow::node_vertices(&W, n.x, n.z, n.size);
                                assert_eq!(bytes(&made), bytes(&out));
                                assert_eq!(l.to_bits(), low.to_bits());
                            }
                            taken += 1;
                        }
                        None => late += 1,
                    }
                }
            }
            if frame % 300 == 0 {
                engine.retain(|_, used| frame - *used < 600);
            }
            p.settle();
            most = most.max(store.0.read().unwrap().nodes.len());
        }
        println!("{taken} taken, {late} late, {most} nodes held at most");
        (late, taken)
    }

    #[test]
    fn nodes_are_ready_before_the_engine_asks_and_are_the_same() {
        let (late, taken) = run(1.0);
        assert_eq!(late, 0, "of {taken}");
        assert!(taken > 100, "{taken}");
        let (late, _) = run(0.0);
        assert!(late > 0, "the margin makes no difference: the test proves nothing");
    }

    /// The boxes cull the view: the thread must not publish them.
    #[test]
    fn a_node_made_ahead_has_no_box_until_it_is_taken() {
        let w = World { seed: 40961 };
        let mut p = Planner::new();
        let (mut plan, mut out) = (Plan::default(), blank());
        for _ in 0..4 {
            p.plan(&w, &mut plan, 1, [-5000.0, 20.0, -5000.0], &[0.0; 16], &[0.0; 16], &[0.0; 16], &[0.0; 16], false);
        }
        p.settle();
        let store = p.ground_store();
        let k = *store.0.read().unwrap().nodes.keys().next().expect("a node ahead");
        let [x, z, size] = k.map(f32::from_bits);
        let node = meadow::Node { x, z, size, quads: 32 };
        assert!(meadow::node_bounds(&w, &node).is_none());
        assert!(unsafe { store.take(&w, x, z, size, out.as_mut_ptr()) }.is_some());
        assert!(meadow::node_bounds(&w, &node).is_some());
        // Another world takes nothing.
        assert!(unsafe { store.take(&World { seed: 2 }, x, z, size, out.as_mut_ptr()) }.is_none());
    }
}
