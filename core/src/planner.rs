//! Decides what one frame submits: terrain nodes, grass cells and their blade
//! counts, plant instances per species and level of detail, within a triangle
//! budget. No GPU here, so the budgets are tested on Linux.

use std::collections::HashMap;

use crate::math::{Frustum, V3};
use crate::village;
use crate::world::flora;
use crate::world::meadow::{self, CELL, GRASS_RADIUS, Node, Prop, PROP_CELL, SPECIES};
use crate::world::terrain::World;

/// Triangles per frame of the three tiers, shadow passes included.
pub const TIERS: [u32; 3] = [500_000, 1_000_000, 1_500_000];
/// Triangles of one terrain node, skirts included.
pub const NODE_TRIANGLES: u32 = 32 * 32 * 2 + 4 * 32 * 2;

#[repr(C)]
#[derive(Clone, Copy, Debug)]
pub struct GrassDraw {
    pub cx: i32,
    pub cz: i32,
    /// Sowing level wanted for this cell.
    pub level: u32,
    /// Blades to draw.
    pub count: u32,
    /// Segments per blade: 2n - 1 triangles.
    pub segments: u32,
    /// Widening that compensates thinning.
    pub width: f32,
}

#[repr(C)]
#[derive(Clone, Copy, Debug)]
pub struct PropDraw {
    pub species: u32,
    pub lod: u32,
    /// Range in the frame's instance array.
    pub first: u32,
    pub count: u32,
}

#[derive(Default)]
pub struct Plan {
    /// Where the walker stands (x, z): doors open for it.
    pub hero: [f32; 2],
    pub nodes: Vec<Node>,
    pub grass: Vec<GrassDraw>,
    pub instances: Vec<Prop>,
    pub props: Vec<PropDraw>,
    /// Casters of the near shadow cascade.
    pub near_shadow: Vec<PropDraw>,
    /// Casters of the far shadow cascade.
    pub far_shadow: Vec<PropDraw>,
    pub village: village::Visible,
    pub triangles: u32,
    pub shadow_triangles: u32,
}

fn mix(hash: &mut u64, value: u32) {
    *hash = (*hash ^ u64::from(value)).wrapping_mul(0x100_0000_01b3);
}

impl Plan {
    /// Fingerprint of everything one shadow cascade draws. Same value, same
    /// picture: shadows have no animation and the sun does not move.
    pub fn shadow_key(&self, matrix: &[f32; 16], far: bool) -> u64 {
        let mut h = 0xcbf2_9ce4_8422_2325;
        matrix.iter().for_each(|v| mix(&mut h, v.to_bits()));
        for n in self.nodes.iter().filter(|n| far || n.quads & NODE_NEAR != 0) {
            [n.x, n.z, n.size].iter().for_each(|v| mix(&mut h, v.to_bits()));
        }
        let props = |first: u32, count: u32, instances: &[Prop], h: &mut u64| {
            for p in &instances[first as usize..(first + count) as usize] {
                p.rows.iter().flatten().for_each(|v| mix(h, v.to_bits()));
            }
        };
        for d in if far { &self.far_shadow } else { &self.near_shadow } {
            [d.species, d.lod, d.count].iter().for_each(|&v| mix(&mut h, v));
            props(d.first, d.count, &self.instances, &mut h);
        }
        for d in if far { &self.village.far_shadow } else { &self.village.shadow } {
            [d.mesh, d.flags, d.count].iter().for_each(|&v| mix(&mut h, v));
            props(d.first, d.count, &self.village.instances, &mut h);
        }
        h
    }
}

/// Bits of `Node::quads` in a plan: in view, and caster of the near cascade.
/// A node with neither only casts in the far cascade.
pub const NODE_SEEN: u32 = 1;
pub const NODE_NEAR: u32 = 2;

/// Distances (tier factor 1) where the last trees and the last small plants
/// have thinned out. The cells are loaded a little further.
pub const TREE_END: f32 = 820.0;
pub const SMALL_END: f32 = 92.0;

/// Grass triangles kept whatever the rest costs: the meadow must not thin out
/// because trees and houses are no longer cut by distance.
const GRASS_FLOOR: [u32; 3] = [60_000, 230_000, 340_000];

/// Prop cells built per frame and per layer once the surroundings are loaded.
const CELLS_PER_FRAME: usize = 2;

type Cells = Vec<((i32, i32), Vec<Prop>)>;

/// The plants of one square of ground and a sphere that holds all of theirs:
/// a square outside the view and both light boxes is skipped whole.
struct Cell {
    props: Vec<Prop>,
    used: u64,
    centre: V3,
    radius: f32,
}

fn generate(world: &World, layer: u32, keys: &[(f32, i32, i32)]) -> Cells {
    let one = |&(_, i, j): &(f32, i32, i32)| ((i, j), meadow::props(world, layer, i, j));
    let threads = std::thread::available_parallelism().map_or(2, |n| n.get()).min(6);
    if keys.len() <= CELLS_PER_FRAME || threads < 2 {
        return keys.iter().map(one).collect();
    }
    std::thread::scope(|scope| {
        let parts: Vec<_> = (0..threads)
            .map(|t| scope.spawn(move || keys.iter().skip(t).step_by(threads).map(one).collect::<Cells>()))
            .collect();
        parts.into_iter().flat_map(|p| p.join().unwrap_or_default()).collect()
    })
}

struct SpeciesInfo {
    triangles: [u32; 4],
    height: f32,
    radius: f32,
}

pub struct Planner {
    species: Vec<SpeciesInfo>,
    cells: HashMap<(u32, i32, i32), Cell>,
    /// Instance lists by (species, lod), kept from one frame to the next.
    lists: [Vec<Vec<Prop>>; 3],
    /// Triangles of the far casters when they were last listed.
    far_triangles: u32,
    #[cfg(test)]
    every_cell: bool,
    /// Blades actually sown in cells generated so far.
    sown: HashMap<(i32, i32, u32), u32>,
    frame: u64,
    /// Sober village (setting, or a warm device).
    pub lean: bool,
    /// Load everything missing in the next plan.
    complete: bool,
    share: f32,
    share_tier: usize,
    fresh_share: bool,
    /// Prop cells built by the last plan.
    pub built: u32,
}

/// Blades per square metre wanted at `distance` before the budget applies.
fn density(distance: f32) -> f32 {
    meadow::MAX_DENSITY * (13.0 / distance.max(13.0)).powf(1.25)
}

impl Default for Planner {
    fn default() -> Self {
        Self::new()
    }
}

impl Planner {
    pub fn new() -> Self {
        let species = (0..SPECIES)
            .map(|s| {
                let mut info = SpeciesInfo { triangles: [0; 4], height: 0.0, radius: 0.0 };
                for lod in 0..flora::LODS {
                    let m = flora::mesh(s, lod);
                    info.triangles[lod as usize] = m.indices.len() as u32 / 3;
                    for v in &m.vertices {
                        info.height = info.height.max(v.position[1]);
                        info.radius = info.radius.max(v.position[0].hypot(v.position[2]));
                    }
                }
                info
            })
            .collect();
        Self { species, lists: Default::default(), far_triangles: 0,
            #[cfg(test)]
            every_cell: false,
            cells: HashMap::new(), sown: HashMap::new(), frame: 0, complete: true, share: 1.0, share_tier: 0, fresh_share: true, built: 0, lean: false }
    }

    /// The next plan loads everything around the camera (teleport, tests).
    pub fn reload(&mut self) {
        self.complete = true;
        self.fresh_share = true;
    }

    pub fn record_sown(&mut self, cx: i32, cz: i32, level: u32, count: u32) {
        self.sown.insert((cx, cz, level), count);
    }

    /// Levels of detail of a plant at `d` metres with the share of pixels of
    /// each (the dither value of the shader: positive keeps the low part,
    /// negative the rest). Two levels share the pixels around a limit, and the
    /// last one thins out before the cells end. `k` scales with the tier.
    fn levels(species: u32, d: f32, k: f32) -> [Option<(u32, f32)>; 2] {
        let limits: &[f32] = match species {
            0..=2 => &[24.0, 60.0, 150.0, TREE_END],
            3 => &[65.0, 130.0, 300.0, TREE_END],
            4 => &[30.0, 140.0, TREE_END],
            5..=8 => &[SMALL_END * 0.7],
            9 => &[26.0, SMALL_END],
            _ => &[SMALL_END * 0.7],
        };
        for (i, &limit) in limits.iter().enumerate() {
            let at = limit * k;
            let last = i + 1 == limits.len();
            // Narrow bands: standing inside one leaves a dither on screen.
            let (from, to) = if last { (at * 0.85, at) } else { (at * 0.95, at * 1.05) };
            if d < from {
                return [Some((i as u32, 1.0)), None];
            }
            if d < to {
                let keep = (1.0 - (d - from) / (to - from)).clamp(0.01, 0.99);
                return [Some((i as u32, keep)), (!last).then_some((i as u32 + 1, -keep))];
            }
        }
        [None, None]
    }

    fn cells(&mut self, world: &World, layer: u32, x: f32, z: f32, radius: f32) -> Vec<(i32, i32)> {
        let size = PROP_CELL[layer as usize];
        let n = (radius / size).ceil() as i32;
        let (cx, cz) = ((x / size).floor() as i32, (z / size).floor() as i32);
        let mut keys = Vec::new();
        let mut missing = Vec::new();
        for j in cz - n..=cz + n {
            for i in cx - n..=cx + n {
                let (mx, mz) = ((i as f32 + 0.5) * size - x, (j as f32 + 0.5) * size - z);
                if mx.hypot(mz) < radius + size * 0.71 {
                    match self.cells.get_mut(&(layer, i, j)) {
                        Some(cell) => {
                            cell.used = self.frame;
                            keys.push((i, j));
                        }
                        None => missing.push((mx.hypot(mz), i, j)),
                    }
                }
            }
        }
        // Nearest first. A full load (start, teleport) is shared between
        // threads; while walking only a few cells are built per frame.
        missing.sort_by(|a, b| a.0.total_cmp(&b.0));
        if !self.complete {
            missing.truncate(CELLS_PER_FRAME);
        }
        for (key, props) in generate(world, layer, &missing) {
            keys.push(key);
            let cell = self.bounded(props);
            self.cells.insert((layer, key.0, key.1), cell);
        }
        keys
    }

    /// Sphere of one plant, and its scale.
    fn sphere(&self, p: &Prop) -> (V3, f32, f32) {
        let info = &self.species[p.info[0] as usize];
        let size = (p.rows[0][0].powi(2) + p.rows[1][0].powi(2) + p.rows[2][0].powi(2)).sqrt();
        let centre = [p.rows[0][3], p.rows[1][3] + info.height * size * 0.5, p.rows[2][3]];
        (centre, (info.height * 0.5).hypot(info.radius) * size * 1.1, size)
    }

    fn bounded(&self, props: Vec<Prop>) -> Cell {
        let (mut low, mut high) = ([f32::MAX; 3], [f32::MIN; 3]);
        for p in &props {
            let (c, r, _) = self.sphere(p);
            for k in 0..3 {
                (low[k], high[k]) = (low[k].min(c[k] - r), high[k].max(c[k] + r));
            }
        }
        let (centre, radius) = if props.is_empty() {
            ([0.0; 3], 0.0)
        } else {
            let half: V3 = std::array::from_fn(|k| (high[k] - low[k]) * 0.5);
            (std::array::from_fn(|k| low[k] + half[k]), half.iter().map(|h| h * h).sum::<f32>().sqrt() + 0.01)
        };
        Cell { props, used: self.frame, centre, radius }
    }

    /// Fills `plan` for a camera at `eye` with the given view-projection and
    /// the two shadow boxes (centre, half width).
    #[allow(clippy::too_many_arguments)]
    pub fn plan(&mut self, world: &World, plan: &mut Plan, tier: u32, eye: V3, view_projection: &[f32; 16], near_light: &[f32; 16], far_light: &[f32; 16], inner: &[f32; 16], update_far: bool) {
        self.frame += 1;
        let tier = tier.min(2) as usize;
        let k = [0.54, 0.85, 1.0][tier];
        let frustum = Frustum::new(view_projection);
        let (near_box, far_box) = (Frustum::new(near_light), Frustum::new(far_light));
        // `near_light` is the kept map, wider than what shows. `inner` is what
        // shows: it alone decides the triangle budget and what the far map
        // takes at the near level of detail, whatever the kept map holds.
        let inner_box = Frustum::new(inner);
        let mut near_triangles = 0;
        plan.nodes.clear();
        plan.grass.clear();
        plan.instances.clear();
        plan.props.clear();
        plan.near_shadow.clear();
        plan.far_shadow.clear();
        plan.triangles = 0;
        plan.shadow_triangles = 0;

        for mut node in meadow::terrain_nodes(eye[0], eye[2]) {
            let half = node.size * 0.5;
            let centre = [node.x + half, 30.0, node.z + half];
            // Heights span roughly -5..400 m.
            let seen = frustum.sphere(centre, half * 1.42 + if node.size > 200.0 { 380.0 } else { 60.0 });
            // Casting is judged around the ground itself, not the tall box above.
            let ground = world.height(node.x + half, node.z + half);
            let inside = |b: &Frustum| {
                let slack = if node.size > 200.0 { 380.0 } else { 8.0 + node.size * 0.12 };
                b.sphere([node.x + half, ground, node.z + half], half * 1.42 + slack)
            };
            let flags = u32::from(seen) * NODE_SEEN + u32::from(inside(&near_box)) * NODE_NEAR;
            if seen || inside(&far_box) {
                node.quads = flags;
                plan.nodes.push(node);
                plan.triangles += if seen { NODE_TRIANGLES } else { 0 };
                near_triangles += if inside(&inner_box) { NODE_TRIANGLES } else { 0 };
            }
        }

        // Plants: visible instances and shadow casters, bucketed by (species, lod).
        let before = self.cells.len();
        let trees = self.cells(world, 0, eye[0], eye[2], (TREE_END + 30.0) * k);
        let small = self.cells(world, 1, eye[0], eye[2], (SMALL_END + 8.0) * k);
        self.built = (self.cells.len() - before) as u32;
        self.complete = false;
        let buckets = SPECIES as usize * flora::LODS as usize;
        let [mut main, mut near, mut far] = std::mem::take(&mut self.lists);
        for list in [&mut main, &mut near, &mut far] {
            list.resize_with(buckets, Vec::new);
        }
        let mut far_only = 0;
        for (layer, keys) in [(0u32, &trees), (1, &small)] {
            for &(i, j) in keys {
                let cell = &self.cells[&(layer, i, j)];
                let out = !frustum.sphere(cell.centre, cell.radius)
                    && !near_box.sphere(cell.centre, cell.radius)
                    && !(update_far && far_box.sphere(cell.centre, cell.radius));
                #[cfg(test)]
                let out = out && !self.every_cell;
                if out {
                    continue;
                }
                for p in &cell.props {
                    let s = p.info[0] as u32;
                    // Low tiers keep a share of the flowers, so that grass
                    // still has triangles left.
                    if (5..=8).contains(&s) && p.info[1] >= [0.2, 0.8, 1.0][tier] {
                        continue;
                    }
                    let info = &self.species[s as usize];
                    let pos = [p.rows[0][3], p.rows[1][3], p.rows[2][3]];
                    let (centre, radius, size) = self.sphere(p);
                    let d = (pos[0] - eye[0]).hypot(pos[2] - eye[2]);
                    let slot = |lod: u32| (s * flora::LODS + lod) as usize;
                    // A stone under a pixel and a half across cannot be seen:
                    // it thins out there instead of costing triangles.
                    let tiny = info.radius * size * 750.0;
                    let speck = s == meadow::ROCK && d > tiny;
                    let seen_at = if speck { d.max(TREE_END * k * (0.85 + (d - tiny) / tiny * 0.75)) } else { d };
                    if frustum.sphere(centre, radius) {
                        for (lod, share) in Self::levels(s, seen_at, k).into_iter().flatten() {
                            let mut drawn = *p;
                            drawn.info[2] = share;
                            main[slot(lod)].push(drawn);
                        }
                    }
                    // Flowers, reeds and pebbles cast no shadow.
                    if (5..=8).contains(&s) || s == 10 || (s == 4 && size < 0.4) {
                        continue;
                    }
                    // Both cascades hold every caster of their box, seen or
                    // not: the shader blends one into the other.
                    let low = s == 4 || s == 9;
                    let close = if low || d <= 45.0 * k { 1 } else { 2 };
                    if near_box.sphere(centre, radius) {
                        near[slot(close)].push(*p);
                    }
                    if inner_box.sphere(centre, radius) {
                        near_triangles += info.triangles[close as usize];
                        if update_far {
                            far[slot(close)].push(*p);
                        }
                    } else if update_far && !(speck && d > tiny * 1.2) && far_box.sphere(centre, radius) {
                        let lod = if s == 4 { 2 } else if low { 1 } else { 3 };
                        far_only += info.triangles[lod as usize];
                        far[slot(lod)].push(*p);
                    }
                }
            }
        }
        for (pass, (list, out)) in [(&mut main, &mut plan.props), (&mut near, &mut plan.near_shadow), (&mut far, &mut plan.far_shadow)]
            .into_iter()
            .enumerate()
        {
            for (slot, items) in list.iter_mut().enumerate() {
                if items.is_empty() {
                    continue;
                }
                let (species, lod) = (slot as u32 / flora::LODS, slot as u32 % flora::LODS);
                if pass == 0 {
                    plan.triangles += self.species[species as usize].triangles[lod as usize] * items.len() as u32;
                }
                out.push(PropDraw { species, lod, first: plan.instances.len() as u32, count: items.len() as u32 });
                plan.instances.append(items);
            }
        }
        // The far cascade is redrawn one frame in six.
        if update_far {
            self.far_triangles = far_only / 6;
        }
        // Counted every frame: the grass budget must not move with the cascade.
        plan.shadow_triangles += near_triangles + self.far_triangles;
        self.lists = [main, near, far];

        if let Some(site) = village::site() {
            site.visible(eye, view_projection, [near_light, far_light], inner, plan.hero, [0.75, 0.9, 1.0][tier], self.lean, &mut plan.village);
            plan.triangles += plan.village.triangles;
            plan.shadow_triangles += plan.village.shadow_triangles;
        }

        // Grass takes what is left of the budget.
        let reach = GRASS_RADIUS * [0.75, 0.9, 1.0][tier];
        let n = (reach / CELL).ceil() as i32;
        let (cx, cz) = ((eye[0] / CELL).floor() as i32, (eye[2] / CELL).floor() as i32);
        let mut wanted = Vec::new();
        let mut cost = 0.0f32;
        let mut around = Vec::new();
        for j in cz - n..=cz + n {
            for i in cx - n..=cx + n {
                let (mx, mz) = ((i as f32 + 0.5) * CELL - eye[0], (j as f32 + 0.5) * CELL - eye[2]);
                let d = mx.hypot(mz);
                if d > reach {
                    continue;
                }
                let ground = world.height((i as f32 + 0.5) * CELL, (j as f32 + 0.5) * CELL);
                let seen = frustum.sphere([(i as f32 + 0.5) * CELL, ground + 0.4, (j as f32 + 0.5) * CELL], CELL * 0.75 + 2.5);
                let nearest = (d - CELL * 0.5).max(0.0);
                let level = meadow::level_for(nearest);
                let full = meadow::capacity(level);
                let blades = (density(nearest) * CELL * CELL).min(full as f32);
                let sown = self.sown.get(&(i, j, level)).map_or(1.0, |&c| c as f32 / full as f32);
                let segments = if nearest < 9.0 { 3 } else if nearest < 30.0 { 2 } else { 1 };
                // Cells behind the camera are sown ahead of time, so that
                // turning never shows a bare one.
                if !seen {
                    around.push((d, GrassDraw { cx: i, cz: j, level, count: 0, segments: 0, width: 1.0 }));
                    continue;
                }
                cost += blades * sown * (2 * segments - 1) as f32;
                wanted.push((d, i, j, level, blades, sown, segments));
            }
        }
        let spare = TIERS[tier].saturating_sub(plan.triangles + plan.shadow_triangles).max(GRASS_FLOOR[tier]) as f32;
        // Never a bare meadow: a floor of grass even when the rest fills the tier.
        let fits = (spare / cost.max(1.0)).clamp(0.035, 1.0);
        // The share moves slowly: blades must not come and go as the view turns.
        self.fresh_share |= self.share_tier != tier;
        self.share_tier = tier;
        self.share = if self.fresh_share { fits } else { self.share + (fits - self.share).clamp(-0.004, 0.004) };
        self.fresh_share = false;
        let share = self.share;
        // Near cells first, so that the depth test rejects the far ones.
        wanted.sort_by(|a, b| a.0.total_cmp(&b.0));
        for (_, i, j, level, blades, sown, segments) in wanted {
            let count = (blades * share) as u32;
            let real = (count as f32 * sown) as u32;
            if real == 0 {
                continue;
            }
            let width = (meadow::MAX_DENSITY * CELL * CELL / count.max(1) as f32).sqrt().min(4.0);
            plan.grass.push(GrassDraw { cx: i, cz: j, level, count, segments, width });
            plan.triangles += real * (2 * segments - 1);
        }
        around.sort_by(|a, b| a.0.total_cmp(&b.0));
        plan.grass.extend(around.into_iter().map(|a| a.1));

        if self.frame % 600 == 0 {
            let limit = self.frame - 600;
            self.cells.retain(|_, v| v.used >= limit);
            if self.sown.len() > 4000 {
                self.sown.clear();
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::math::{look_at, mul, orthographic, perspective_reversed};

    const W: World = World { seed: 7 };

    fn plan(planner: &mut Planner, tier: u32, yaw: f32) -> Plan {
        let ground = W.height(0.0, 0.0);
        let eye = [-yaw.sin() * 5.0, ground + 2.2, yaw.cos() * 5.0];
        let vp = mul(&perspective_reversed(0.9, 2.16, 0.2, 5000.0), &look_at(eye, [0.0, ground + 1.2, 0.0]));
        let mut out = Plan::default();
        let light = |half: f32| {
            let sun = crate::game::sun();
            let at = [sun[0] * 400.0, ground + sun[1] * 400.0, sun[2] * 400.0];
            mul(&orthographic(half, 1.0, 900.0), &look_at(at, [0.0, ground, 0.0]))
        };
        planner.plan(&W, &mut out, tier, eye, &vp, &light(30.0), &light(180.0), &light(30.0), true);
        out
    }

    #[test]
    fn skipping_whole_cells_drops_no_plant() {
        let (mut fast, mut slow) = (Planner::new(), Planner::new());
        slow.every_cell = true;
        for step in 0..12 {
            let yaw = step as f32 * 0.55;
            let (a, b) = (plan(&mut fast, 2, yaw), plan(&mut slow, 2, yaw));
            let flat = |p: &Plan| p.instances.iter().map(|i| (i.rows, i.info)).collect::<Vec<_>>();
            assert_eq!(flat(&a), flat(&b), "yaw {yaw}");
            assert_eq!(a.shadow_triangles, b.shadow_triangles);
        }
    }

    #[test]
    fn tiers_are_met_in_every_direction() {
        let mut p = Planner::new();
        // Real sowing counts, as the renderer reports them.
        for g in plan(&mut p, 2, 0.0).grass {
            let n = meadow::blades(&W, g.cx, g.cz, g.level).len() as u32;
            p.record_sown(g.cx, g.cz, g.level, n);
        }
        for tier in 0..3 {
            for yaw in [0.0f32, 1.6, 3.1, 4.7] {
                let out = plan(&mut p, tier, yaw);
                let total = out.triangles + out.shadow_triangles;
                let props: u32 = out.props.iter().map(|d| d.count).sum();
                println!(
                    "tier {tier} yaw {yaw}: main {} shadow {} nodes {} grass {} props {props} draws {}",
                    out.triangles,
                    out.shadow_triangles,
                    out.nodes.len(),
                    out.grass.len(),
                    out.nodes.len() + out.grass.len() + out.props.len() + out.near_shadow.len() + out.far_shadow.len(),
                );
                // Nothing is cut by distance any more: the plants and the
                // village keep their cost, grass takes what is left.
                // The lowest tier is a choice in the panel only.
                let slack = if tier == 0 { 155 } else { 135 };
                assert!(total < TIERS[tier as usize] * slack / 100, "{total}");
                if yaw == 0.0 {
                    assert!(total > TIERS[tier as usize] * 80 / 100, "{total}");
                }
            }
        }
    }

    /// Turns and walks: every plant with a point on screen is submitted, and
    /// every caster with a point in the near shadow box casts.
    #[test]
    fn turning_and_walking_never_drop_a_visible_plant() {
        let k = 0.85;
        let mut planner = Planner::new();
        let mut out = Plan::default();
        let mut cells: HashMap<(u32, i32, i32), Vec<Prop>> = HashMap::new();
        let points: Vec<Vec<V3>> = (0..SPECIES)
            .map(|s| {
                let m = flora::mesh(s, 0);
                m.vertices.iter().step_by((m.vertices.len() / 24).max(1)).map(|v| v.position).collect()
            })
            .collect();
        let visible = |m: &[f32; 16], p: V3| {
            let c = crate::math::apply(m, p);
            c[3] > 0.0 && c[0].abs() <= c[3] && c[1].abs() <= c[3] && c[2] >= 0.0 && c[2] <= c[3]
        };
        let (mut x, mut z, mut checked) = (0.0_f32, 0.0_f32, 0usize);
        for frame in 0..48 {
            let yaw = frame as f32 * 0.21;
            x += yaw.sin() * 0.6;
            z -= yaw.cos() * 0.6;
            let ground = W.height(x, z);
            let eye = [x - yaw.sin() * 5.0, ground + 2.2, z + yaw.cos() * 5.0];
            let vp = mul(&perspective_reversed(0.9, 2.16, 0.2, 5000.0), &look_at(eye, [x, ground + 1.2, z]));
            let sun = crate::game::sun();
            let at = [x + sun[0] * 400.0, ground + sun[1] * 400.0, z + sun[2] * 400.0];
            let near = mul(&orthographic(22.0, 1.0, 900.0), &look_at(at, [x, ground, z]));
            let far = mul(&orthographic(240.0, 1.0, 900.0), &look_at(at, [x, ground, z]));
            planner.plan(&W, &mut out, 1, eye, &vp, &near, &far, &near, true);
            if frame == 0 {
                continue;
            }
            let drawn = |list: &[PropDraw]| {
                list.iter()
                    .flat_map(|d| &out.instances[d.first as usize..(d.first + d.count) as usize])
                    .map(|p| (p.rows[0][3].to_bits(), p.rows[2][3].to_bits()))
                    .collect::<std::collections::HashSet<_>>()
            };
            let (main, cast) = (drawn(&out.props), drawn(&out.near_shadow));
            for (layer, radius) in [(0u32, TREE_END * k * 0.9), (1, SMALL_END * k * 0.6)] {
                let size = PROP_CELL[layer as usize];
                let n = (radius / size).ceil() as i32;
                let (cx, cz) = ((eye[0] / size).floor() as i32, (eye[2] / size).floor() as i32);
                for j in cz - n..=cz + n {
                    for i in cx - n..=cx + n {
                        for p in cells.entry((layer, i, j)).or_insert_with(|| meadow::props(&W, layer, i, j)) {
                            let s = p.info[0] as u32;
                            let d = (p.rows[0][3] - eye[0]).hypot(p.rows[2][3] - eye[2]);
                            // Plants at the very end of their range are thinned out.
                            // Lower tiers also sow fewer flowers, wherever they are.
                            let size = (p.rows[0][0].powi(2) + p.rows[1][0].powi(2) + p.rows[2][0].powi(2)).sqrt();
                            let speck = s == meadow::ROCK && d > planner.species[s as usize].radius * size * 750.0;
                            if d > radius || speck || ((5..=8).contains(&s) && p.info[1] >= 0.8) {
                                continue;
                            }
                            let world = |v: &V3| -> V3 {
                                std::array::from_fn(|r| p.rows[r][0] * v[0] + p.rows[r][1] * v[1] + p.rows[r][2] * v[2] + p.rows[r][3])
                            };
                            let key = (p.rows[0][3].to_bits(), p.rows[2][3].to_bits());
                            if points[s as usize].iter().any(|v| visible(&vp, world(v))) {
                                checked += 1;
                                assert!(main.contains(&key), "frame {frame}: species {s} at {d:.0} m is on screen and not drawn");
                            }
                            let casts = !((5..=8).contains(&s) || s == 10 || s == 4);
                            if casts && points[s as usize].iter().any(|v| visible(&near, world(v))) {
                                assert!(cast.contains(&key), "frame {frame}: species {s} at {d:.0} m casts no shadow");
                            }
                        }
                    }
                }
            }
        }
        assert!(checked > 10_000, "{checked}");
    }

    #[test]
    fn instance_ranges_are_consistent() {
        let out = plan(&mut Planner::new(), 1, 0.0);
        let total: u32 = out.props.iter().chain(&out.near_shadow).chain(&out.far_shadow).map(|d| d.count).sum();
        assert_eq!(total as usize, out.instances.len());
        assert!(out.props.iter().any(|d| d.species == meadow::GREAT));
        assert!(!out.near_shadow.is_empty() && !out.grass.is_empty());
    }
}
