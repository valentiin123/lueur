//! Cells made ahead on one thread (docs/tech/optim-cellules.md). The frame
//! decides when a cell enters, as before; this only has it ready. The frame
//! never waits for the thread: locks are tried, and a cell that is not there is
//! made in the frame, identical.

use std::sync::{Arc, Condvar, Mutex, MutexGuard};
use std::thread::JoinHandle;

use super::ground::{self, Store};
use super::*;

/// (layer, i, j)
type Key = (u32, i32, i32);

/// How far past the loading radius cells are made, by layer, metres.
const MARGIN: [f32; 3] = [24.0, 12.0, 8.0];
/// Cells waiting to be taken, at most. The ring holds about 110.
const HELD: usize = 512;

/// Everything a cell is made from.
struct Recipe {
    world: World,
    species: Vec<SpeciesInfo>,
    kits: Vec<Kit>,
    pools: [Vec<u32>; nature::CLASSES],
    scanned: bool,
    village: bool,
}

impl Recipe {
    fn cell(&self, (layer, i, j): Key) -> Cell {
        let props = props(&self.world, &self.species, &self.kits, &self.pools, self.scanned, layer, i, j);
        bounded(&self.species, props, 0)
    }
}

#[derive(Default)]
struct State {
    recipe: Option<Arc<Recipe>>,
    /// Asked for, the nearest last.
    queue: Vec<(f32, Key)>,
    making: Option<Key>,
    ready: Map<Key, Cell>,
    /// Ground nodes asked for, the nearest last, and the one being made.
    nodes: Vec<(f32, [f32; 3])>,
    making_node: Option<ground::Key>,
    /// A cell and a node in turn.
    node_turn: bool,
    store: Store,
    quit: bool,
}

type Shared = Arc<(Mutex<State>, Condvar)>;

/// QOS_CLASS_UTILITY: a new POSIX thread is not told what it is for. This one
/// works ahead of need, so it may run on the efficiency cores and leave the
/// performance ones to the frame. A blocking lock of the frame on a mutex this
/// thread holds is left to the system to boost (pthread mutex).
#[cfg(target_vendor = "apple")]
const QOS_UTILITY: u32 = 0x11;

fn lower_priority() {
    #[cfg(target_vendor = "apple")]
    {
        unsafe extern "C" {
            fn pthread_set_qos_class_self_np(class: u32, relative: i32) -> i32;
        }
        // SAFETY: changes the calling thread only; a refusal leaves it as it was.
        unsafe { pthread_set_qos_class_self_np(QOS_UTILITY, 0) };
    }
}

fn work(shared: Shared) {
    lower_priority();
    let (state, wake) = &*shared;
    let Ok(mut s) = state.lock() else { return };
    loop {
        if s.quit {
            return;
        }
        let Some(recipe) = s.recipe.clone().filter(|_| !s.queue.is_empty() || !s.nodes.is_empty()) else {
            let Ok(woken) = wake.wait(s) else { return };
            s = woken;
            continue;
        };
        s.node_turn = !s.node_turn;
        if !s.nodes.is_empty() && (s.node_turn || s.queue.is_empty()) {
            let Some((_, [x, z, size])) = s.nodes.pop() else { continue };
            s.making_node = Some(ground::key(x, z, size));
            let store = s.store.clone();
            drop(s);
            let (vertices, low, high) = meadow::node_vertices(&recipe.world, x, z, size);
            if let Ok(mut ready) = store.0.write()
                && ready.of == (recipe.world.seed, recipe.village)
                && ready.nodes.len() < ground::HELD
            {
                let seen = ready.listing;
                ready.nodes.insert(ground::key(x, z, size), ground::Made { vertices, low, high, seen });
            }
            let Ok(locked) = state.lock() else { return };
            s = locked;
            s.making_node = None;
            continue;
        }
        let Some((_, key)) = s.queue.pop() else { continue };
        s.making = Some(key);
        drop(s);
        let cell = recipe.cell(key);
        let Ok(locked) = state.lock() else { return };
        s = locked;
        s.making = None;
        // A cell of an older recipe is thrown away.
        if s.recipe.as_ref().is_some_and(|r| Arc::ptr_eq(r, &recipe)) && s.ready.len() < HELD {
            s.ready.insert(key, cell);
        } else {
            // Freed without the lock: the frame may be waiting for it.
            drop(s);
            drop((cell, recipe));
            let Ok(locked) = state.lock() else { return };
            s = locked;
        }
    }
}

/// Where the ring was last listed from.
#[derive(Clone, Copy)]
struct Listed {
    x: f32,
    z: f32,
    k: u32,
    seed: u32,
    village: bool,
}

/// Where the ground nodes were last listed from.
#[derive(Clone, Copy)]
struct Ground {
    x: f32,
    z: f32,
    of: (u32, bool),
    frame: u64,
}

pub(super) struct Ahead {
    shared: Shared,
    pub(super) store: Store,
    /// Frame each node was last in the plan: the engine has it.
    pub(super) had: Map<ground::Key, u64>,
    ground: Option<Ground>,
    thread: Option<JoinHandle<()>>,
    listed: Option<Listed>,
    /// Share of `MARGIN` used. Below one only in tests.
    pub(super) margin: f32,
    /// No thread: the frame makes every cell, as before (reference of tests).
    #[cfg(test)]
    off: bool,
}

impl Default for Ahead {
    fn default() -> Self {
        let store = Store::default();
        let shared: Shared = Arc::new((Mutex::new(State { store: store.clone(), ..Default::default() }), Condvar::new()));
        Self { shared, store, had: Map::default(), ground: None, thread: None, listed: None, margin: 1.0, #[cfg(test)] off: false }
    }
}

impl Ahead {
    fn try_lock(&self) -> Option<MutexGuard<'_, State>> {
        self.shared.0.try_lock().ok()
    }

    /// The cell, if the thread has it for this world. Never waits. A cell the
    /// frame is about to make itself is no longer asked for.
    pub(super) fn take(&self, seed: u32, key: Key) -> Option<Cell> {
        let mut s = self.try_lock()?;
        if s.recipe.as_ref().is_none_or(|r| r.world.seed != seed) {
            return None;
        }
        let cell = s.ready.remove(&key);
        if cell.is_none() {
            s.queue.retain(|&(_, k)| k != key);
        }
        cell
    }

    /// The camera jumps: what was asked for around the old place is dropped,
    /// so that the thread leaves the cores to the full load. Never waits.
    pub(super) fn jump(&mut self) {
        self.listed = None;
        self.ground = None;
        if let Some(mut s) = self.try_lock() {
            s.queue.clear();
            s.nodes.clear();
        }
    }

    /// Drops all that was made: what cells are made from has changed. Waits
    /// for the lock, which the thread never holds while it computes.
    pub(super) fn forget(&mut self) {
        self.listed = None;
        if let Ok(mut s) = self.shared.0.lock() {
            s.recipe = None;
            s.queue.clear();
            s.nodes.clear();
            s.ready.clear();
        }
        self.ground = None;
    }
}

impl Drop for Ahead {
    fn drop(&mut self) {
        if let Ok(mut s) = self.shared.0.lock() {
            s.quit = true;
        }
        self.shared.1.notify_all();
        if let Some(thread) = self.thread.take() {
            let _ = thread.join();
        }
    }
}

impl Planner {
    /// Asks the thread for the cells just past the loading radius. O(1) until
    /// the camera has moved a quarter of the smallest margin; then one pass
    /// over the squares around it. No allocation but on the first call and
    /// when the recipe changes.
    pub(super) fn prefetch(&mut self, world: &World, eye: V3, k: f32) {
        #[cfg(test)]
        if self.ahead.off {
            return;
        }
        let now = Listed { x: eye[0], z: eye[2], k: k.to_bits(), seed: world.seed, village: village::site().is_some() };
        let layers = if self.nature { 3 } else { 2 };
        let step = MARGIN[layers - 1] * 0.25 * self.ahead.margin;
        let same_recipe = |l: &Listed| l.seed == now.seed && l.village == now.village;
        if self.ahead.listed.is_some_and(|l| same_recipe(&l) && l.k == now.k && (l.x - now.x).hypot(l.z - now.z) <= step) {
            return;
        }
        self.start();
        // Busy: listed at the next frame.
        let Ok(mut guard) = self.ahead.shared.0.try_lock() else { return };
        let s = &mut *guard;
        // Another world: what was made of the old one goes, without waiting.
        if s.recipe.as_ref().is_none_or(|r| r.world.seed != now.seed || r.village != now.village) {
            s.ready.clear();
            s.recipe = Some(Arc::new(Recipe {
                village: now.village,
                world: *world,
                species: self.species.clone(),
                kits: self.kits.clone(),
                pools: self.pools.clone(),
                scanned: self.nature,
            }));
        }
        let radius = [(TREE_END + 30.0) * k, (SMALL_END + 8.0) * k, nature::DETAIL_RADIUS * k];
        let margin = MARGIN.map(|m| m * self.ahead.margin);
        // Squared distance of a cell to the camera, over that of its ring.
        let reach = |(layer, i, j): Key, extra: f32| {
            let size = cell_size(layer);
            let (x, z) = ((i as f32 + 0.5) * size - now.x, (j as f32 + 0.5) * size - now.z);
            let r = radius[layer as usize] + size * 0.71 + extra;
            (x * x + z * z) / (r * r)
        };
        // What was left well behind goes, and what the frame made itself while
        // the thread was making it too.
        let loaded = &self.cells;
        s.ready.retain(|&key, _| (key.0 as usize) < layers && reach(key, 2.0 * margin[key.0 as usize]) < 1.0 && !loaded.contains_key(&key));
        s.queue.clear();
        for layer in 0..layers as u32 {
            let (size, extra) = (cell_size(layer), margin[layer as usize]);
            let n = ((radius[layer as usize] + extra) / size).ceil() as i32 + 1;
            let (cx, cz) = ((now.x / size).floor() as i32, (now.z / size).floor() as i32);
            for j in cz - n..=cz + n {
                for i in cx - n..=cx + n {
                    let key = (layer, i, j);
                    if reach(key, extra) < 1.0
                        && s.queue.len() < HELD
                        && s.making != Some(key)
                        && !self.cells.contains_key(&key)
                        && !s.ready.contains_key(&key)
                    {
                        let (x, z) = ((i as f32 + 0.5) * size - now.x, (j as f32 + 0.5) * size - now.z);
                        s.queue.push((x * x + z * z, key));
                    }
                }
            }
        }
        // In place: a stable sort would allocate.
        s.queue.sort_unstable_by(|a, b| b.0.total_cmp(&a.0).then_with(|| b.1.cmp(&a.1)));
        self.ahead.listed = Some(now);
        let asked = !s.queue.is_empty();
        // Woken once the lock is free, so that it does not block on it at once.
        drop(guard);
        if asked {
            self.ahead.shared.1.notify_one();
        }
    }

    /// The thread and the room it needs, once.
    fn start(&mut self) {
        if self.ahead.thread.is_some() {
            return;
        }
        if let Ok(mut s) = self.ahead.shared.0.lock() {
            s.queue.reserve(HELD);
            s.ready.reserve(HELD * 2);
            s.nodes.reserve(ground::HELD);
        }
        if let Ok(mut ready) = self.ahead.store.0.write() {
            ready.nodes.reserve(ground::HELD * 2);
        }
        self.ahead.store.make_current();
        self.ahead.had.reserve(8192);
        let shared = self.ahead.shared.clone();
        // Without the thread all is made in its frame.
        self.ahead.thread = std::thread::Builder::new().name("cells".into()).spawn(move || work(shared)).ok();
    }

    /// Notes the nodes of this plan, then, when the eye has moved `STEP` or
    /// after `EVERY` frames, asks the thread for those it may need within
    /// `REACH` that the engine does not have. Never waits, never allocates but
    /// on the first call.
    pub(super) fn prefetch_ground(&mut self, world: &World, eye: V3, nodes: &[Node]) {
        #[cfg(test)]
        if self.ahead.off {
            return;
        }
        let frame = self.frame;
        let note = |had: &mut Map<ground::Key, u64>| {
            for n in nodes {
                had.insert(ground::key(n.x, n.z, n.size), frame);
            }
        };
        let of = (world.seed, village::site().is_some());
        let step = ground::STEP * self.ahead.margin;
        let listed = self.ahead.ground.is_some_and(|g| g.of == of && frame - g.frame < ground::EVERY && (g.x - eye[0]).hypot(g.z - eye[2]) <= step);
        // Started by the cells, one frame after the first.
        if listed || self.ahead.thread.is_none() {
            return note(&mut self.ahead.had);
        }
        let Ok(mut guard) = self.ahead.shared.0.try_lock() else { return note(&mut self.ahead.had) };
        let Ok(mut ready) = self.ahead.store.0.try_write() else { return note(&mut self.ahead.had) };
        // The thread makes from the recipe of the cells: wait for it.
        if guard.recipe.as_ref().is_none_or(|r| (r.world.seed, r.village) != of) {
            return note(&mut self.ahead.had);
        }
        if ready.of != of {
            ready.nodes.clear();
            ready.of = of;
        }
        let had = &mut self.ahead.had;
        had.retain(|_, seen| frame - *seen < ground::STALE);
        // What the engine took in an earlier frame goes. Before noting this
        // frame: the engine has yet to take what enters now.
        ready.nodes.retain(|k, _| !had.contains_key(k));
        note(had);
        let reach = ground::REACH * self.ahead.margin;
        let near = |x: f32, z: f32, size: f32| (x - eye[0]).max(eye[0] - x - size).max(0.0).hypot((z - eye[2]).max(eye[2] - z - size).max(0.0));
        ready.listing += 1;
        let listing = ready.listing;
        let s = &mut *guard;
        s.nodes.clear();
        meadow::terrain_nodes_near(eye[0], eye[2], reach, &mut |x, z, size| {
            let k = ground::key(x, z, size);
            if had.contains_key(&k) {
                return;
            }
            if let Some(made) = ready.nodes.get_mut(&k) {
                made.seen = listing;
            } else if s.making_node != Some(k) && s.nodes.len() < ground::HELD {
                s.nodes.push((near(x, z, size), [x, z, size]));
            }
        });
        // No longer needed for a while. Those of this frame are about to be taken.
        ready.nodes.retain(|k, made| had.get(k) == Some(&frame) || listing - made.seen < ground::KEPT);
        s.nodes.sort_unstable_by(|a, b| b.0.total_cmp(&a.0));
        self.ahead.ground = Some(Ground { x: eye[0], z: eye[2], of, frame });
        let asked = !s.nodes.is_empty();
        drop(ready);
        drop(guard);
        if asked {
            self.ahead.shared.1.notify_one();
        }
    }

    /// The ground nodes made ahead (tests and bench).
    pub fn ground_store(&self) -> Store {
        self.ahead.store.clone()
    }

    /// Waits until the thread has made all it was asked (tests and bench: the
    /// frame itself never waits).
    pub fn settle(&self) {
        while let Ok(s) = self.ahead.shared.0.lock() {
            // A thread that died will never empty the queue.
            if self.ahead.thread.as_ref().is_none_or(|t| t.is_finished()) || (s.queue.is_empty() && s.making.is_none() && s.nodes.is_empty() && s.making_node.is_none()) {
                return;
            }
            drop(s);
            std::thread::sleep(std::time::Duration::from_micros(100));
        }
    }

    /// Scales the margin of the cells made ahead (tests: 0 makes them late).
    pub fn set_ahead_margin(&mut self, share: f32) {
        self.ahead.margin = share;
    }
}

#[cfg(test)]
mod tests {
    use super::super::tests::kits;
    use super::*;
    use crate::math::{look_at, mul, orthographic, perspective_reversed};

    const W: World = World { seed: 7 };
    const TIER: u32 = 1;
    const K: f32 = 0.85;

    /// Position and heading of each frame: start, run, about turns, fastest
    /// run, teleport and run again.
    fn route() -> impl Iterator<Item = (f32, f32, f32, bool)> {
        let (mut x, mut z, mut yaw) = (60.0f32, 60.0f32, 2.4f32);
        (0..900).map(move |n| {
            let speed: f32 = if (300..600).contains(&n) { 20.0 } else { 9.0 };
            if n % 150 >= 135 {
                yaw += std::f32::consts::PI / 15.0;
            }
            if n == 600 {
                (x, z) = (-200.0, 150.0);
            }
            x += yaw.sin() * speed / 60.0;
            z -= yaw.cos() * speed / 60.0;
            (x, z, yaw, n == 600)
        })
    }

    fn step(p: &mut Planner, out: &mut Plan, (x, z, yaw, jump): (f32, f32, f32, bool)) -> V3 {
        if jump {
            p.reload();
        }
        let ground = W.height(x, z);
        let eye = [x - yaw.sin() * 5.0, ground + 2.2, z + yaw.cos() * 5.0];
        let vp = mul(&perspective_reversed(0.9, 2.16, 0.2, 5000.0), &look_at(eye, [x, ground + 1.2, z]));
        let sun = crate::game::sun();
        let at = [x + sun[0] * 400.0, ground + sun[1] * 400.0, z + sun[2] * 400.0];
        let near = mul(&orthographic(22.0, 1.0, 900.0), &look_at(at, [x, ground, z]));
        let far = mul(&orthographic(240.0, 1.0, 900.0), &look_at(at, [x, ground, z]));
        p.plan(&W, out, TIER, eye, &vp, &near, &far, &near, true);
        eye
    }

    fn planner(scanned: bool) -> Planner {
        let mut p = Planner::new();
        if scanned {
            p.set_kits(&kits());
        }
        p
    }

    fn assert_same(a: &Plan, b: &Plan, frame: usize) {
        let bytes = |v: &[Prop]| v.iter().flat_map(|p| p.rows.iter().flatten().chain(p.info.iter()).map(|f| f.to_bits())).collect::<Vec<_>>();
        let draws = |v: &[PropDraw]| v.iter().map(|d| format!("{d:?}")).collect::<Vec<_>>();
        assert_eq!(bytes(&a.instances), bytes(&b.instances), "frame {frame}");
        assert_eq!(draws(&a.props), draws(&b.props), "frame {frame}");
        assert_eq!(draws(&a.near_shadow), draws(&b.near_shadow), "frame {frame}");
        assert_eq!(draws(&a.far_shadow), draws(&b.far_shadow), "frame {frame}");
        // Not `triangles`: it drops the ground nodes whose box another test of
        // this process has taught the shared table meanwhile. The grass budget,
        // which counts them, depends on the plants.
        let grass = |p: &Plan| p.grass.iter().map(|g| (g.cx, g.cz, g.level, g.count, g.segments, g.width.to_bits())).collect::<Vec<_>>();
        assert_eq!(grass(a), grass(b), "frame {frame}");
    }

    /// Same plants to the bit, in the same order, as with no thread: with the
    /// thread free to win or lose every race, and with it given its time. The
    /// nature is switched on the way, so that work in flight goes stale.
    #[test]
    fn cells_made_ahead_are_the_ones_the_frame_made() {
        for wait in [false, true] {
            let (mut with, mut without) = (planner(true), planner(true));
            without.ahead.off = true;
            let (mut a, mut b) = (Plan::default(), Plan::default());
            for (n, at) in route().enumerate() {
                if n % 220 == 100 {
                    let on = !with.nature();
                    with.set_nature(on);
                    without.set_nature(on);
                }
                step(&mut with, &mut a, at);
                step(&mut without, &mut b, at);
                assert_same(&a, &b, n);
                if wait {
                    with.settle();
                }
            }
            if wait {
                assert!(with.late < without.late / 10, "{} late of {}", with.late, without.late);
            }
        }
    }

    /// A planner that has listed its ring and whose thread is done.
    fn settled() -> (Planner, Plan) {
        let (mut p, mut out) = (planner(true), Plan::default());
        for _ in 0..2 {
            step(&mut p, &mut out, (60.0, 60.0, 2.4, false));
        }
        p.settle();
        (p, out)
    }

    fn held(p: &Planner) -> std::sync::MutexGuard<'_, State> {
        p.ahead.shared.0.lock().unwrap()
    }

    #[test]
    fn a_cell_of_another_world_is_never_taken() {
        let (mut p, mut out) = settled();
        let key = *held(&p).ready.keys().next().expect("a cell ahead");
        assert!(p.ahead.take(W.seed + 1, key).is_none());
        assert!(p.ahead.take(W.seed, key).is_some());
        // The recipe follows the world, also right after a teleport.
        p.reload();
        let other = World { seed: W.seed + 1 };
        for _ in 0..2 {
            p.plan(&other, &mut out, TIER, [60.0, 9.0, 60.0], &[0.0; 16], &[0.0; 16], &[0.0; 16], &[0.0; 16], true);
        }
        assert_eq!(held(&p).recipe.as_ref().map(|r| r.world.seed), Some(other.seed));
    }

    #[test]
    fn a_cell_the_frame_makes_is_no_longer_asked_for() {
        let (p, _) = settled();
        // Far from the ring: the thread is asleep and leaves the queue alone.
        let key = (0, 900, 900);
        held(&p).queue.push((1.0, key));
        assert!(p.ahead.take(W.seed, key).is_none());
        assert!(held(&p).queue.is_empty());
    }

    #[test]
    fn a_teleport_drops_what_was_asked_for() {
        let (mut p, _) = settled();
        held(&p).queue.push((1.0, (0, 900, 900)));
        p.reload();
        assert!(held(&p).queue.is_empty());
        assert!(p.ahead.listed.is_none());
    }

    #[test]
    fn a_cell_already_loaded_is_not_held_twice() {
        let (mut p, mut out) = settled();
        let key = *held(&p).ready.keys().next().expect("a cell ahead");
        let copy = bounded(&p.species, Vec::new(), 0);
        p.cells.insert(key, copy);
        p.ahead.listed = None;
        step(&mut p, &mut out, (60.0, 60.0, 2.4, false));
        assert!(!held(&p).ready.contains_key(&key));
    }

    #[test]
    fn settle_returns_when_the_thread_is_gone() {
        let (mut p, _) = settled();
        held(&p).quit = true;
        p.ahead.shared.1.notify_all();
        while !p.ahead.thread.as_ref().unwrap().is_finished() {
            std::thread::yield_now();
        }
        held(&p).queue.push((1.0, (0, 900, 900)));
        p.settle();
    }

    #[cfg(target_vendor = "apple")]
    #[test]
    fn the_thread_runs_below_the_frame() {
        unsafe extern "C" {
            fn qos_class_self() -> u32;
        }
        let class = std::thread::spawn(|| {
            lower_priority();
            // SAFETY: reads the class of the calling thread.
            unsafe { qos_class_self() }
        });
        assert_eq!(class.join().unwrap(), QOS_UTILITY);
    }

    /// Cells missed or not yet loaded though a plant of theirs could show.
    fn run(margin: f32) -> (u32, usize) {
        let mut p = planner(true);
        p.set_ahead_margin(margin);
        let mut out = Plan::default();
        let mut unloaded = 0;
        for at in route() {
            let eye = step(&mut p, &mut out, at);
            p.settle();
            for (layer, end) in [TREE_END * K, SMALL_END * K, (nature::DETAIL_RADIUS - 4.0) * K].into_iter().enumerate() {
                let size = cell_size(layer as u32);
                let n = (end / size).ceil() as i32;
                let (cx, cz) = ((eye[0] / size).floor() as i32, (eye[2] / size).floor() as i32);
                for j in cz - n..=cz + n {
                    for i in cx - n..=cx + n {
                        let near = |c: i32, e: f32| (c as f32 * size - e).max(e - (c + 1) as f32 * size).max(0.0);
                        if near(i, eye[0]).hypot(near(j, eye[2])) < end && !p.cells.contains_key(&(layer as u32, i, j)) {
                            unloaded += 1;
                        }
                    }
                }
            }
        }
        (p.late, unloaded)
    }

    /// From the start, running, turning back and after a teleport: every cell
    /// is made before the frame that needs it, which needs it before any of
    /// its plants can be seen. Without the margin, cells are late.
    #[test]
    fn cells_are_ready_before_they_can_be_seen() {
        assert_eq!(run(1.0), (0, 0));
        let (late, _) = run(0.0);
        assert!(late > 0, "the margin makes no difference: the test proves nothing");
    }
}
