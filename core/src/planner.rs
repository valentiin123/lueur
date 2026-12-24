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

/// Prop cells built per frame and per layer once the surroundings are loaded.
const CELLS_PER_FRAME: usize = 2;

type Cells = Vec<((i32, i32), Vec<Prop>)>;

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
    cells: HashMap<(u32, i32, i32), (Vec<Prop>, u64)>,
    /// Blades actually sown in cells generated so far.
    sown: HashMap<(i32, i32, u32), u32>,
    frame: u64,
    /// Sober village (setting, or a warm device).
    pub lean: bool,
    /// Load everything missing in the next plan.
    complete: bool,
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
        Self { species, cells: HashMap::new(), sown: HashMap::new(), frame: 0, complete: true, built: 0, lean: false }
    }

    /// The next plan loads everything around the camera (teleport, tests).
    pub fn reload(&mut self) {
        self.complete = true;
    }

    pub fn record_sown(&mut self, cx: i32, cz: i32, level: u32, count: u32) {
        self.sown.insert((cx, cz, level), count);
    }

    /// Level of detail of a plant at `d` metres, or `None` when not drawn.
    /// `k` scales the distances with the tier.
    fn lod(species: u32, d: f32, k: f32) -> Option<u32> {
        let limits: &[f32] = match species {
            0 | 2 => &[24.0, 60.0, 150.0, 650.0],
            1 => &[24.0, 60.0, 150.0, 650.0],
            3 => &[65.0, 130.0, 300.0, 900.0],
            4 => &[30.0, 260.0],
            5..=8 => &[34.0],
            9 => &[26.0, 90.0],
            _ => &[70.0],
        };
        limits.iter().position(|&l| d < l * k).map(|i| i as u32)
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
                            cell.1 = self.frame;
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
            self.cells.insert((layer, key.0, key.1), (props, self.frame));
        }
        keys
    }

    /// Fills `plan` for a camera at `eye` with the given view-projection and
    /// the two shadow boxes (centre, half width).
    #[allow(clippy::too_many_arguments)]
    pub fn plan(&mut self, world: &World, plan: &mut Plan, tier: u32, eye: V3, view_projection: &[f32; 16], near_box: (V3, f32), far_box: (V3, f32)) {
        self.frame += 1;
        let tier = tier.min(2) as usize;
        let k = [0.54, 0.85, 1.0][tier];
        let frustum = Frustum::new(view_projection);
        plan.nodes.clear();
        plan.grass.clear();
        plan.instances.clear();
        plan.props.clear();
        plan.near_shadow.clear();
        plan.far_shadow.clear();
        plan.triangles = 0;
        plan.shadow_triangles = 0;

        for node in meadow::terrain_nodes(eye[0], eye[2]) {
            let half = node.size * 0.5;
            let centre = [node.x + half, 30.0, node.z + half];
            // Heights span roughly -5..400 m.
            if frustum.sphere(centre, half * 1.42 + if node.size > 200.0 { 380.0 } else { 60.0 }) {
                plan.nodes.push(node);
                plan.triangles += NODE_TRIANGLES;
                if (node.x + half - near_box.0[0]).abs() < half + near_box.1 && (node.z + half - near_box.0[2]).abs() < half + near_box.1 {
                    plan.shadow_triangles += NODE_TRIANGLES;
                }
            }
        }

        // Plants: visible instances and shadow casters, bucketed by (species, lod).
        let before = self.cells.len();
        let trees = self.cells(world, 0, eye[0], eye[2], 640.0 * k);
        let small = self.cells(world, 1, eye[0], eye[2], 70.0 * k);
        self.built = (self.cells.len() - before) as u32;
        self.complete = false;
        let buckets = SPECIES as usize * flora::LODS as usize;
        let mut main: Vec<Vec<Prop>> = vec![Vec::new(); buckets];
        let mut near: Vec<Vec<Prop>> = vec![Vec::new(); buckets];
        let mut far: Vec<Vec<Prop>> = vec![Vec::new(); buckets];
        for (layer, keys) in [(0u32, &trees), (1, &small)] {
            for &(i, j) in keys {
                for p in &self.cells[&(layer, i, j)].0 {
                    let s = p.info[0] as u32;
                    // Low tiers keep a share of the flowers, so that grass
                    // still has triangles left.
                    if (5..=8).contains(&s) && p.info[1] >= [0.2, 0.8, 1.0][tier] {
                        continue;
                    }
                    let info = &self.species[s as usize];
                    let pos = [p.rows[0][3], p.rows[1][3], p.rows[2][3]];
                    let size = (p.rows[0][0].powi(2) + p.rows[1][0].powi(2) + p.rows[2][0].powi(2)).sqrt();
                    let d = (pos[0] - eye[0]).hypot(pos[2] - eye[2]);
                    let slot = |lod: u32| (s * flora::LODS + lod) as usize;
                    let centre = [pos[0], pos[1] + info.height * size * 0.5, pos[2]];
                    let radius = (info.height * 0.5).hypot(info.radius) * size * 1.1;
                    if let Some(lod) = Self::lod(s, d, k)
                        && frustum.sphere(centre, radius)
                    {
                        main[slot(lod)].push(*p);
                    }
                    // Flowers, reeds and pebbles cast no shadow.
                    if (5..=8).contains(&s) || s == 10 || (s == 4 && size < 0.4) {
                        continue;
                    }
                    let inside = |b: (V3, f32)| (pos[0] - b.0[0]).abs() < b.1 + radius && (pos[2] - b.0[2]).abs() < b.1 + radius;
                    if inside(near_box) {
                        near[slot(if s == 4 || s == 9 { 1 } else { 1 + u32::from(d > 45.0 * k) })].push(*p);
                    } else if s <= 3 && inside(far_box) {
                        far[slot(3)].push(*p);
                    }
                }
            }
        }
        for (pass, (list, out)) in [(main, &mut plan.props), (near, &mut plan.near_shadow), (far, &mut plan.far_shadow)]
            .into_iter()
            .enumerate()
        {
            let total = if pass == 0 { &mut plan.triangles } else { &mut plan.shadow_triangles };
            for (slot, items) in list.into_iter().enumerate() {
                if items.is_empty() {
                    continue;
                }
                let (species, lod) = (slot as u32 / flora::LODS, slot as u32 % flora::LODS);
                *total += self.species[species as usize].triangles[lod as usize] * items.len() as u32;
                out.push(PropDraw { species, lod, first: plan.instances.len() as u32, count: items.len() as u32 });
                plan.instances.extend(items);
            }
        }

        if let Some(site) = village::site() {
            site.visible(eye, view_projection, [0.75, 0.9, 1.0][tier], self.lean, &mut plan.village);
            plan.triangles += plan.village.triangles;
            plan.shadow_triangles += plan.village.shadow_triangles;
        }

        // Grass takes what is left of the budget.
        let reach = GRASS_RADIUS * [0.75, 0.9, 1.0][tier];
        let n = (reach / CELL).ceil() as i32;
        let (cx, cz) = ((eye[0] / CELL).floor() as i32, (eye[2] / CELL).floor() as i32);
        let mut wanted = Vec::new();
        let mut cost = 0.0f32;
        for j in cz - n..=cz + n {
            for i in cx - n..=cx + n {
                let (mx, mz) = ((i as f32 + 0.5) * CELL - eye[0], (j as f32 + 0.5) * CELL - eye[2]);
                let d = mx.hypot(mz);
                if d > reach {
                    continue;
                }
                let ground = world.height((i as f32 + 0.5) * CELL, (j as f32 + 0.5) * CELL);
                if !frustum.sphere([(i as f32 + 0.5) * CELL, ground + 0.4, (j as f32 + 0.5) * CELL], CELL * 0.75 + 1.0) {
                    continue;
                }
                let nearest = (d - CELL * 0.5).max(0.0);
                let level = meadow::level_for(nearest);
                let full = meadow::capacity(level);
                let blades = (density(nearest) * CELL * CELL).min(full as f32);
                let sown = self.sown.get(&(i, j, level)).map_or(1.0, |&c| c as f32 / full as f32);
                let segments = if nearest < 9.0 { 3 } else if nearest < 30.0 { 2 } else { 1 };
                cost += blades * sown * (2 * segments - 1) as f32;
                wanted.push((d, i, j, level, blades, sown, segments));
            }
        }
        let spare = TIERS[tier].saturating_sub(plan.triangles + plan.shadow_triangles) as f32;
        // Never a bare meadow: a floor of grass even when the rest fills the tier.
        let share = (spare / cost.max(1.0)).clamp(0.035, 1.0);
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

        if self.frame % 600 == 0 {
            let limit = self.frame - 600;
            self.cells.retain(|_, v| v.1 >= limit);
            if self.sown.len() > 4000 {
                self.sown.clear();
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::math::{look_at, mul, perspective_reversed};

    const W: World = World { seed: 7 };

    fn plan(planner: &mut Planner, tier: u32, yaw: f32) -> Plan {
        let ground = W.height(0.0, 0.0);
        let eye = [-yaw.sin() * 5.0, ground + 2.2, yaw.cos() * 5.0];
        let vp = mul(&perspective_reversed(0.9, 2.16, 0.2, 5000.0), &look_at(eye, [0.0, ground + 1.2, 0.0]));
        let mut out = Plan::default();
        planner.plan(&W, &mut out, tier, eye, &vp, ([0.0, ground, 0.0], 30.0), ([0.0, ground, 0.0], 180.0));
        out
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
                assert!(total < TIERS[tier as usize] * 115 / 100, "{total}");
                if yaw == 0.0 {
                    assert!(total > TIERS[tier as usize] * 80 / 100, "{total}");
                }
            }
        }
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
