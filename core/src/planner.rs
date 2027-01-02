//! Decides what one frame submits: terrain nodes, grass cells and their blade
//! counts, plant instances per species and level of detail, within a triangle
//! budget. No GPU here, so the budgets are tested on Linux.

use std::collections::HashMap;
use std::hash::{BuildHasherDefault, Hasher};

use crate::math::{CUT, Frustum, IN, OUT, V3};
use crate::village;
use crate::world::flora;
use crate::world::nature::{self, Kit};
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
    /// Distance the engine fades the blades out towards.
    pub grass_reach: f32,
    pub instances: Vec<Prop>,
    pub props: Vec<PropDraw>,
    /// Casters of the near shadow cascade.
    pub near_shadow: Vec<PropDraw>,
    /// Casters of the far shadow cascade.
    pub far_shadow: Vec<PropDraw>,
    pub village: village::Visible,
    pub triangles: u32,
    pub shadow_triangles: u32,
    /// Which build of the planner the plant lists come from.
    stamp: u64,
    /// Nodes of the quadtree before culling, kept for its capacity.
    quadtree: Vec<Node>,
    /// Vertices of the plants and grass in view: what the scanned nature
    /// changes (terrain and village are the same with or without it).
    pub green_vertices: u32,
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
                mix(h, p.info[2].to_bits()); // the dither of a hand-over
            }
        };
        for d in if far { &self.far_shadow } else { &self.near_shadow } {
            [d.species, d.lod, d.count].iter().for_each(|&v| mix(&mut h, v));
            props(d.first, d.count, &self.instances, &mut h);
        }
        for d in if far { &self.village.far_shadow } else { &self.village.shadow } {
            [d.mesh, d.flags, d.count, d.index_first, d.index_count].iter().for_each(|&v| mix(&mut h, v));
            props(d.first, d.count, &self.village.instances, &mut h);
        }
        h
    }
}

/// Bits of `Node::quads` in a plan: in view, caster of the near cascade, caster
/// of the far one. A node can be listed with none: seen by its tall sphere only.
pub const NODE_SEEN: u32 = 1;
pub const NODE_NEAR: u32 = 2;
pub const NODE_FAR: u32 = 4;

/// Distances (tier factor 1) where the last trees and the last small plants
/// have thinned out. The cells are loaded a little further.
pub const TREE_END: f32 = 820.0;
pub const SMALL_END: f32 = 92.0;

/// Grass triangles kept whatever the rest costs: the meadow must not thin out
/// because trees and houses are no longer cut by distance.
const GRASS_FLOOR: [u32; 3] = [60_000, 230_000, 340_000];

/// Most that `Planner::scenery` moves in a frame: about two seconds from one
/// end to the other at 60 frames a second.
const SCENERY_STEP: [f32; 3] = [0.004, 0.002, 1.0 / 64.0];
/// Metres a frame the reach of the grass moves after a change of tier.
const REACH_STEP: f32 = 0.2;

/// Prop cells built per frame and per layer once the surroundings are loaded.
const CELLS_PER_FRAME: usize = 2;

/// Multiply-rotate hash for small integer keys: the maps are looked up about a
/// thousand times a frame and hold nothing an attacker chooses.
#[derive(Default)]
struct Fx(u64);

impl Hasher for Fx {
    fn write(&mut self, bytes: &[u8]) {
        bytes.iter().for_each(|&b| self.write_u32(b.into()));
    }
    #[inline]
    fn write_u32(&mut self, v: u32) {
        self.0 = (self.0.rotate_left(5) ^ u64::from(v)).wrapping_mul(0x517c_c1b7_2722_0a95);
    }
    #[inline]
    fn write_i32(&mut self, v: i32) {
        self.write_u32(v as u32);
    }
    #[inline]
    fn finish(&self) -> u64 {
        self.0
    }
}

type Map<K, V> = HashMap<K, V, BuildHasherDefault<Fx>>;

pub mod ground;
mod prefetch;

/// What culling a plant needs, computed once when its cell is made: all that
/// depends on neither the camera nor the tier. A plant that draws nothing is
/// left without its `Prop` being read.
#[derive(Clone, Copy)]
struct Plant {
    /// `x` and `z` are those of the instance.
    centre: V3,
    radius: f32,
    size: f32,
    species: u16,
    /// The plant it is for shadows: itself, or the one a scanned kit
    /// replaces. `NONE` for the details.
    old: u8,
    /// Lowest tier that keeps it (flowers are thinned), and `ROCK`, `UNCAST`.
    flags: u8,
}

const NONE: u8 = u8::MAX;
const TIER: u8 = 3;
const ROCK: u8 = 4;
/// Flowers, reeds and pebbles cast no shadow.
const UNCAST: u8 = 8;

fn plant(species: &[SpeciesInfo], p: &Prop) -> Plant {
    let (centre, radius, size) = sphere(species, p);
    let s = p.info[0] as u32;
    let old = if s < SPECIES { Some(s) } else { (p.info[3] >= 1.0).then(|| p.info[3] as u32 - 1) };
    let mut flags = 0;
    // Low tiers keep a share of the flowers, so that grass still has
    // triangles left.
    if (5..=8).contains(&s) {
        flags = [0.2, 0.8, 1.0].iter().filter(|&&share| p.info[1] >= share).count() as u8;
    }
    if old == Some(meadow::ROCK) {
        flags |= ROCK;
    }
    if old.is_some_and(|o| (5..=8).contains(&o) || o == 10 || (o == 4 && size < 0.4)) {
        flags |= UNCAST;
    }
    Plant { centre, radius, size, species: s as u16, old: old.map_or(NONE, |o| o as u8), flags }
}

/// The sight line cut and the opened room, prepared once per frame: `cut_line`
/// and `cut_room` of `Scene.metal`, rounded outwards. All zero: nothing cut.
#[derive(Clone, Copy, Default)]
struct Cut {
    line: bool,
    eye: V3,
    axis: V3,
    stop: f32,
    room: bool,
    at: [f32; 4],
    half: [f32; 2],
    low: f32,
    ceiling: f32,
    around: f32,
    open: [bool; 4],
    lid: bool,
}

impl Cut {
    fn new(eye: V3, cut: [f32; 4], room: &[[f32; 4]; 4]) -> Self {
        let mut out = Self::default();
        if cut[3] > 0.0 {
            let to: V3 = std::array::from_fn(|k| cut[k] - eye[k]);
            let far = to.iter().map(|v| v * v).sum::<f32>().sqrt().max(1e-4);
            (out.line, out.eye, out.axis, out.stop) = (true, eye, to.map(|v| v / far), (far - 0.35).max(0.0));
        }
        let [at, strength, half, limits] = *room;
        if half[2] > 0.0 {
            (out.room, out.at, out.half) = (true, at, [half[0], half[1]]);
            (out.low, out.ceiling, out.around) = (limits[0], limits[1], limits[3]);
            (out.open, out.lid) = (strength.map(|v| v > 0.0), limits[2] > 0.0);
        }
        out
    }

    /// What the plant lists depend on: where is cut, not how strongly.
    fn key(&self) -> [u32; 14] {
        let flags = self.open.iter().chain([&self.lid, &self.line, &self.room]).fold(0, |a, &b| a << 1 | u32::from(b));
        let mut out = [flags; 14];
        let values = self.axis.iter().chain([&self.stop]).chain(&self.at).chain(&self.half).chain([&self.low, &self.ceiling, &self.around]);
        for (to, from) in out.iter_mut().zip(values) {
            *to = from.to_bits();
        }
        out
    }

    /// Whether the shader can discard a pixel of this sphere, widened for the
    /// wind. A sphere that holds others says true whenever one of them does.
    #[inline]
    fn reaches(&self, c: V3, r: f32) -> bool {
        if !(self.line || self.room) {
            return false;
        }
        let r = r * 1.1 + 0.4;
        if self.line {
            let from: V3 = std::array::from_fn(|k| c[k] - self.eye[k]);
            let along = (from[0] * self.axis[0] + from[1] * self.axis[1] + from[2] * self.axis[2]).clamp(0.0, self.stop);
            let off: V3 = std::array::from_fn(|k| from[k] - self.axis[k] * along);
            if off[0] * off[0] + off[1] * off[1] + off[2] * off[2] < (0.75 + r) * (0.75 + r) {
                return true;
            }
        }
        if !self.room || c[1] + r < self.low {
            return false;
        }
        let d = [c[0] - self.at[0], c[2] - self.at[1]];
        if d[0] * d[0] + d[1] * d[1] >= (self.around + r) * (self.around + r) {
            return false;
        }
        let q = [self.at[2] * d[0] - self.at[3] * d[1], self.at[3] * d[0] + self.at[2] * d[1]];
        (self.lid && c[1] + r > self.ceiling - 0.3)
            || (self.open[0] && q[0] + r > self.half[0] - 0.3)
            || (self.open[1] && r - q[0] > self.half[0] - 0.3)
            || (self.open[2] && q[1] + r > self.half[1] - 0.3)
            || (self.open[3] && r - q[1] > self.half[1] - 0.3)
    }
}

/// What a species asks of this frame, computed once instead of per plant.
#[derive(Clone, Copy)]
struct Rule {
    limits: ([f32; 4], usize),
    /// Where the last level starts to thin, as a share of its end.
    soft: f32,
    /// Scanned kits: level cast in the near cascade, `Some(None)` when none.
    near_kit: Option<Option<u32>>,
    /// Distance from which the species draws no level.
    reach: f32,
}

/// What every cell of a frame is culled against.
struct Cull<'a> {
    rules: &'a [Rule],
    volumes: [&'a Frustum; 4],
    eye: V3,
    k: f32,
    /// Share of pixels of a plant by the lowest tier that keeps it.
    bloom: [f32; 4],
    update_far: bool,
}

/// What culling counts, over all cells.
#[derive(Default)]
struct Sums {
    near_triangles: u32,
    /// Triangles of the casters of the far cascade alone.
    far_only: u32,
    /// What the scanned kit adds in view over the plants it replaces.
    added_vertices: f32,
    added_triangles: f32,
}

/// Everything the plant lists depend on. Same key, same lists.
#[derive(Clone, Copy, PartialEq)]
struct ViewKey {
    bits: [u32; 54],
    cut: [u32; 14],
    epoch: u64,
}

/// The lists of the last plan, kept while nothing they depend on changes: a
/// walker standing still costs no plant culling at all. O(1) on a hit (plus the
/// copy of the far casters, one frame in six).
#[derive(Default)]
struct Memo {
    view: Option<ViewKey>,
    stamp: u64,
    /// Instances of the view and of the near cascade, first in the plan.
    near_end: usize,
    triangles: u32,
    near_triangles: u32,
    scanned: u32,
    /// Plant vertices in view, and what the scanned kit adds to them.
    green: u32,
    added_vertices: f32,
    added_triangles: f32,
    /// Light box of the far casters below.
    far: Option<[u32; 16]>,
    far_instances: Vec<Prop>,
    far_draws: Vec<PropDraw>,
}

/// Cell keys of one layer, valid while the camera and the loaded set are.
#[derive(Default)]
struct Around {
    at: Option<([u32; 3], u64)>,
    keys: Vec<(i32, i32)>,
}

type Cells = Vec<((i32, i32), Vec<Prop>)>;

/// Layers of prop cells: trees and rocks, small plants, scanned details.
const DETAIL_LAYER: u32 = 2;
/// Scanned nature triangles in view above which its distances shorten, and
/// below which they grow back. The kit was budgeted for 450 000.
const NATURE_HIGH: u32 = 420_000;
const NATURE_LOW: u32 = 340_000;
/// Metres a wind of strength 1 may carry a scanned leaf out of its box.
const SWAY: f32 = 0.2;

fn cell_size(layer: u32) -> f32 {
    if layer == DETAIL_LAYER { nature::DETAIL_CELL } else { PROP_CELL[layer as usize] }
}

/// The plants of one square of ground and a sphere that holds all of theirs:
/// a square outside the view and both light boxes is skipped whole.
struct Cell {
    props: Vec<Prop>,
    /// Same order as `props`.
    plants: Vec<Plant>,
    used: u64,
    centre: V3,
    radius: f32,
}

/// The plants of one cell. Depends on its arguments and the installed village
/// only: the same on every thread.
#[allow(clippy::too_many_arguments)]
fn props(world: &World, species: &[SpeciesInfo], kits: &[Kit], pools: &[Vec<u32>; nature::CLASSES], scanned: bool, layer: u32, i: i32, j: i32) -> Vec<Prop> {
    if layer == DETAIL_LAYER {
        return nature::details(world, kits, pools, SPECIES, i, j, |x, z| spot(world, x, z));
    }
    let mut props = meadow::props(world, layer, i, j);
    if scanned {
        for p in &mut props {
            let old = p.info[0] as u32;
            if let Some(kit) = nature::substitute(pools, old, p.rows[0][3], p.rows[2][3]) {
                let new = SPECIES + kit;
                *p = scaled(*p, fit(species, old, new));
                // Kept for the far shadow, drawn with the cheap old mesh.
                (p.info[0], p.info[3]) = (new as f32, (old + 1) as f32);
            }
        }
    }
    props
}

/// Sphere of one plant, and its scale.
fn sphere(species: &[SpeciesInfo], p: &Prop) -> (V3, f32, f32) {
    let info = &species[p.info[0] as usize];
    let size = (p.rows[0][0].powi(2) + p.rows[1][0].powi(2) + p.rows[2][0].powi(2)).sqrt();
    let centre = [p.rows[0][3], p.rows[1][3] + info.height * size * 0.5, p.rows[2][3]];
    (centre, (info.height * 0.5).hypot(info.reach) * size * 1.1, size)
}

fn bounded(species: &[SpeciesInfo], props: Vec<Prop>, used: u64) -> Cell {
    let (mut low, mut high) = ([f32::MAX; 3], [f32::MIN; 3]);
    let plants: Vec<Plant> = props.iter().map(|p| plant(species, p)).collect();
    for &Plant { centre: c, radius: r, .. } in &plants {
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
    Cell { props, plants, used, centre, radius }
}

fn generate(keys: &[(f32, i32, i32)], one: impl Fn(i32, i32) -> Vec<Prop> + Sync) -> Cells {
    let one = |&(_, i, j): &(f32, i32, i32)| ((i, j), one(i, j));
    let threads = std::thread::available_parallelism().map_or(2, |n| n.get()).min(6);
    if keys.len() <= CELLS_PER_FRAME || threads < 2 {
        return keys.iter().map(one).collect();
    }
    std::thread::scope(|scope| {
        let parts: Vec<_> = (0..threads)
            .map(|t| {
                let one = &one;
                scope.spawn(move || keys.iter().skip(t).step_by(threads).map(one).collect::<Cells>())
            })
            .collect();
        parts.into_iter().flat_map(|p| p.join().unwrap_or_default()).collect()
    })
}

/// Size of the scanned kit over the size of the plant it replaces.
fn fit(species: &[SpeciesInfo], old: u32, new: u32) -> f32 {
    let (a, b) = (&species[old as usize], &species[new as usize]);
    if old == meadow::ROCK { a.radius / b.radius.max(0.01) } else { a.height / b.height.max(0.01) }
}

/// Whether the ground of a node, its skirt and the water over it can show.
fn in_view(frustum: &Frustum, eye: V3, node: Node, low: f32, high: f32) -> bool {
    let (mut bottom, mut top) = (low - (node.size * 0.03).max(0.5), high);
    // The water pass draws the same node flat at height 0.
    if low < 0.05 {
        (bottom, top) = (bottom.min(0.0), top.max(0.0));
    }
    // Margin for the sub-pixel jitter of the camera, which grows with distance.
    let reach = (node.x - eye[0]).abs().max((node.z - eye[2]).abs()) + node.size;
    let pad = 0.25 + reach * 0.004;
    frustum.boxed([node.x - pad, bottom - pad, node.z - pad], [node.x + node.size + pad, top + pad, node.z + node.size + pad])
}

/// The box of a node, skirt included, against a shadow cascade: ground does
/// not move and the light is not jittered.
fn in_shadow(cascade: &Frustum, node: Node, low: f32, high: f32) -> bool {
    let (bottom, pad) = (low - (node.size * 0.03).max(0.5), 0.25);
    cascade.boxed([node.x - pad, bottom - pad, node.z - pad], [node.x + node.size + pad, high + pad, node.z + node.size + pad])
}

/// Rounding of the transforms, for the box of a shadow caster.
const CASTER_PAD: f32 = 0.02;

/// Whether the box of a mesh, turned with `p`, meets a shadow cascade. Plant
/// shadows do not sway: outside, the GPU clips every one of its triangles.
fn caster_meets(cascade: &Frustum, p: &Prop, [low, high]: [V3; 2]) -> bool {
    let centre: V3 = std::array::from_fn(|a| (low[a] + high[a]) * 0.5);
    let half: V3 = std::array::from_fn(|a| (high[a] - low[a]) * 0.5);
    cascade.turned(&p.rows, centre, half, CASTER_PAD)
}

fn scaled(mut p: Prop, factor: f32) -> Prop {
    for row in &mut p.rows {
        row[..3].iter_mut().for_each(|v| *v *= factor);
    }
    p
}

/// Sets the share of pixels of an instance. Small scanned things (`shrinks`)
/// leave the view by shrinking into the ground over their last band instead:
/// a dither there reads as something loading.
fn leaving(p: Prop, share: f32, shrinks: bool) -> Prop {
    let mut out = if shrinks && share > 0.0 && share < 1.0 { scaled(p, share) } else { p };
    out.info[2] = if shrinks && share > 0.0 { 1.0 } else { share };
    out
}

/// What may grow at (x, z) for the scanned details.
fn spot(world: &World, x: f32, z: f32) -> Option<nature::Spot> {
    let village = village::site();
    let natural = world.height(x, z);
    let on_path = crate::contact::on_path(x, z);
    let inside = village.filter(|v| v.outside(x, z) <= 0.0);
    if inside.is_some_and(|v| v.bare(x, z) && !on_path) {
        return None;
    }
    let height = inside.and_then(|v| v.surface(x, z)).unwrap_or(natural);
    if !(0.12..=110.0).contains(&height) {
        return None;
    }
    if inside.is_none() {
        let slope = (world.height(x + 1.0, z) - natural).abs().max((world.height(x, z + 1.0) - natural).abs());
        if slope > 0.9 {
            return None;
        }
    }
    let forest = world.cover(x, z, natural).forest;
    Some(nature::Spot { height, forest, village: inside.is_some(), path: on_path })
}

#[derive(Clone)]
struct SpeciesInfo {
    triangles: [u32; 4],
    vertices: [u32; 4],
    height: f32,
    radius: f32,
    /// Horizontal reach of the geometry from its origin, which the sphere
    /// holds. Scanned kits declare a `radius` that is only half their width.
    reach: f32,
    /// Box of the mesh of each level; of all its mesh levels for a scanned kit.
    boxes: [[V3; 2]; 4],
}

pub struct Planner {
    /// Distance factors of the plants and of the village, and the tier the
    /// flowers stand at: each moving towards the chosen tier.
    scenery: [f32; 3],
    /// Cells were left for a later frame.
    short: bool,
    /// Tests: see `plan`.
    pub hold: bool,
    /// Strength of the wind the shaders bend the leaves with (settings).
    pub wind: f32,
    held: Option<V3>,
    /// What the view and the room cut this frame.
    cutting: Cut,
    /// The procedural species first, then one entry per scanned kit.
    species: Vec<SpeciesInfo>,
    kits: Vec<Kit>,
    pools: [Vec<u32>; nature::CLASSES],
    /// Draw the scanned nature instead of the procedural plants.
    nature: bool,
    /// Shortens the scanned distances when their triangles exceed the budget.
    nature_k: f32,
    /// Scanned triangles in view in the last plan.
    pub nature_triangles: u32,
    cells: Map<(u32, i32, i32), Cell>,
    /// Counts the changes of `cells`, `species` and `nature`.
    epoch: u64,
    around: [Around; 3],
    rules: Vec<Rule>,
    memo: Memo,
    /// Ground height under terrain nodes and grass cells, which do not move.
    heights: Map<(u32, u32), f32>,
    heights_seed: u32,
    /// Grass cells in view and behind, kept for their capacity.
    wanted: Vec<(f32, i32, i32, u32, f32, f32, u32)>,
    behind: Vec<(f32, GrassDraw)>,
    /// Instance lists by (species, lod), kept from one frame to the next.
    lists: [Vec<Vec<Prop>>; 3],
    /// Triangles of the far casters when they were last listed.
    far_triangles: u32,
    #[cfg(test)]
    every_cell: bool,
    /// Lists the casters their box puts outside the near cascade, as before.
    #[cfg(test)]
    every_caster: bool,
    /// Blades actually sown in cells generated so far.
    sown: Map<(i32, i32, u32), u32>,
    frame: u64,
    /// Sober village (setting, or a warm device).
    pub lean: bool,
    /// Load everything missing in the next plan.
    complete: bool,
    share: f32,
    share_tier: usize,
    /// Where the blades have faded out, moving towards the tier's.
    grass_reach: f32,
    fresh_share: bool,
    /// The fresh share was planned before every cell in view had been sown.
    provisional_share: bool,
    /// Prop cells built by the last plan.
    pub built: u32,
    /// Makes the cells around the loaded ones on its own thread.
    ahead: prefetch::Ahead,
    /// Cells the frame had to make itself while moving, since the start.
    pub late: u32,
}

/// Blades per square metre wanted at `distance` before the budget applies.
fn density(distance: f32) -> f32 {
    meadow::MAX_DENSITY * (13.0 / distance.max(13.0)).powf(1.25)
}

/// Cells at the edge of the view count in part and are drawn whole: this keeps
/// the number of blades what it was (measured on three walks of the village).
const PARTLY_SEEN: f32 = 1.272;

/// Segments of a blade as the budget counts them: `segments` without its
/// steps, each one spread over 8 m around the distance where it happens.
fn budget_segments(nearest: f32) -> f32 {
    3.0 - ((nearest - 12.0) / 8.0).clamp(0.0, 1.0) - ((nearest - 32.0) / 8.0).clamp(0.0, 1.0)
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
                let mut info = SpeciesInfo { triangles: [0; 4], vertices: [0; 4], height: 0.0, radius: 0.0, reach: 0.0, boxes: [[[0.0; 3]; 2]; 4] };
                for lod in 0..flora::LODS {
                    let m = flora::mesh(s, lod);
                    info.triangles[lod as usize] = m.modelled;
                    info.vertices[lod as usize] = m.vertices.len() as u32;
                    let ends = &mut info.boxes[lod as usize];
                    *ends = [[f32::MAX; 3], [f32::MIN; 3]];
                    for v in &m.vertices {
                        for k in 0..3 {
                            ends[0][k] = ends[0][k].min(v.position[k]);
                            ends[1][k] = ends[1][k].max(v.position[k]);
                        }
                        info.height = info.height.max(v.position[1]);
                        info.radius = info.radius.max(v.position[0].hypot(v.position[2]));
                        info.reach = info.radius;
                    }
                }
                info
            })
            .collect();
        Self { hold: false, held: None, cutting: Cut::default(), species, kits: Vec::new(), pools: Default::default(), nature: false, nature_k: 1.0, nature_triangles: 0,
            lists: Default::default(), far_triangles: 0,
            #[cfg(test)]
            every_cell: false,
            #[cfg(test)]
            every_caster: false,
            wind: 1.0, cells: Map::default(), sown: Map::default(), epoch: 0, around: Default::default(), rules: Vec::new(), memo: Memo::default(), heights: Map::default(), heights_seed: 0, wanted: Vec::new(), behind: Vec::new(), frame: 0, complete: true, share: 1.0, share_tier: 0, grass_reach: 0.0, fresh_share: true, provisional_share: false, built: 0, lean: false, ahead: Default::default(), late: 0, scenery: [0.0; 3], short: false }
    }

    /// Registers the scanned kits and draws them from the next plan on.
    pub fn set_kits(&mut self, kits: &[Kit]) {
        self.species.truncate(SPECIES as usize);
        for k in kits {
            let mut triangles = [2; 4];
            for (lod, t) in k.triangles.iter().enumerate().take(k.meshes as usize) {
                triangles[lod] = *t;
            }
            // An impostor is one quad.
            let mut vertices = [4; 4];
            for (lod, v) in k.vertices.iter().enumerate().take(k.meshes as usize) {
                vertices[lod] = *v;
            }
            self.species.push(SpeciesInfo { triangles, vertices, height: k.height, radius: k.radius, reach: k.reach, boxes: [[k.low, k.high]; 4] });
        }
        self.kits = kits.to_vec();
        self.pools = nature::pools(kits);
        self.set_nature(!kits.is_empty());
        self.cells.clear();
        self.ahead.forget();
        self.epoch += 1;
    }

    /// Scanned or procedural nature (to compare them on the device).
    pub fn set_nature(&mut self, on: bool) {
        let on = on && !self.kits.is_empty();
        if on != self.nature {
            self.nature = on;
            self.cells.clear();
            self.ahead.forget();
            self.epoch += 1;
            self.reload();
        }
    }

    pub fn nature(&self) -> bool {
        self.nature
    }

    /// The next plan loads everything around the camera (teleport, tests).
    pub fn reload(&mut self) {
        self.complete = true;
        self.fresh_share = true;
        self.ahead.jump();
    }

    /// A comparison moves the camera as it changes tier: nothing of the old
    /// picture is left, so the grass starts over at its new values.
    pub fn cut_to(&mut self, tier: u32) {
        self.fresh_share |= self.share_tier != tier.min(2) as usize;
    }

    pub fn record_sown(&mut self, cx: i32, cz: i32, level: u32, count: u32) {
        self.sown.insert((cx, cz, level), count);
    }

    /// Distances where each level of a species ends, the last being where it
    /// is gone. `k` scales with the tier, `scan` with the nature budget.
    fn limits(&self, species: u32, k: f32, scan: f32) -> ([f32; 4], usize) {
        let flora: &[f32] = match species {
            0..=2 => &[24.0, 60.0, 150.0, TREE_END],
            3 => &[65.0, 130.0, 300.0, TREE_END],
            4 => &[30.0, 140.0, TREE_END],
            5..=8 => &[SMALL_END * 0.7],
            9 => &[26.0, SMALL_END],
            10 => &[SMALL_END * 0.7],
            _ => &[],
        };
        let mut out = [0.0; 4];
        if species < SPECIES {
            for (o, l) in out.iter_mut().zip(flora) {
                *o = l * k;
            }
            return (out, flora.len());
        }
        let kit = &self.kits[(species - SPECIES) as usize];
        let detail = kit.class >= nature::TUFT;
        let end = if detail {
            let far = if kit.far > 0.0 { kit.far.min(nature::DETAIL_RADIUS - 4.0) } else { nature::DETAIL_RADIUS - 4.0 };
            far * scan
        } else if kit.class == nature::SHRUB {
            SMALL_END
        } else {
            TREE_END
        };
        // Past 220 m a scanned rock is a few pixels: the procedural one, five
        // times lighter, takes over.
        if kit.class == nature::ROCK {
            return ([kit.distances[0] * scan * k, kit.distances[1] * scan * k, 220.0 * k, end * k], 4);
        }
        let levels = (kit.meshes + kit.impostor).clamp(1, 4) as usize;
        for i in 0..levels - 1 {
            out[i] = (kit.distances[i.min(1)] * scan).min(end * 0.9) * k;
        }
        out[levels - 1] = end * k;
        (out, levels)
    }

    /// Levels of detail at `d` metres with the share of pixels of each (the
    /// dither value of the shader: positive keeps the low part, negative the
    /// rest). Two levels share the pixels around a limit, and the last one
    /// thins out before it ends.
    fn levels(limits: ([f32; 4], usize), d: f32, soft: f32) -> [Option<(u32, f32)>; 2] {
        for (i, &at) in limits.0[..limits.1].iter().enumerate() {
            let last = i + 1 == limits.1;
            // Wide bands: the hand-over follows the distance, so that a step
            // of the camera only moves a few pixels from one level to the next.
            let (from, to) = if last { (at * soft, at) } else { (at * 0.9, at * 1.1) };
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

    /// Where `levels` stops giving anything: the widest end of a band.
    fn reach((limits, count): ([f32; 4], usize)) -> f32 {
        limits[..count].iter().enumerate().fold(0.0, |far, (i, &at)| far.max(if i + 1 == count { at } else { at * 1.1 }))
    }

    fn cells(&mut self, world: &World, layer: u32, x: f32, z: f32, radius: f32) {
        let at = ([x.to_bits(), z.to_bits(), radius.to_bits()], self.epoch);
        let around = &mut self.around[layer as usize];
        if around.at == Some(at) {
            return;
        }
        let mut keys = std::mem::take(&mut around.keys);
        keys.clear();
        let size = cell_size(layer);
        let n = (radius / size).ceil() as i32;
        let (cx, cz) = ((x / size).floor() as i32, (z / size).floor() as i32);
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
            self.short |= missing.len() > CELLS_PER_FRAME;
            missing.truncate(CELLS_PER_FRAME);
        }
        let (species, kits, pools, scanned) = (&self.species[..], &self.kits[..], &self.pools, self.nature);
        let one = |i, j| props(world, species, kits, pools, scanned, layer, i, j);
        let complete = missing.is_empty();
        if self.complete {
            // Start and teleport: all of it now, shared between threads.
            for (key, props) in generate(&missing, one) {
                keys.push(key);
                let cell = bounded(&self.species, props, self.frame);
                self.cells.insert((layer, key.0, key.1), cell);
                self.epoch += 1;
            }
        } else {
            // Moving: the cell the thread made ahead, else the same one made
            // here. Same cells, same frame, same order either way.
            for &(_, i, j) in &missing {
                keys.push((i, j));
                let cell = match self.ahead.take(world.seed, (layer, i, j)) {
                    Some(mut cell) => {
                        cell.used = self.frame;
                        cell
                    }
                    None => {
                        self.late += 1;
                        bounded(&self.species, one(i, j), self.frame)
                    }
                };
                self.cells.insert((layer, i, j), cell);
                self.epoch += 1;
            }
        }
        // The list is kept only once nothing is missing from it.
        self.around[layer as usize] = Around { at: complete.then_some(at), keys };
    }

    /// Culls every loaded plant into the lists of the view and of both
    /// cascades. O(cells) to sort them into outside, inside and cut, then one
    /// sphere test per plant and per volume that cuts its cell; per-species
    /// distances are computed once per frame. No allocation once warm.
    fn plants(&mut self, plan: &mut Plan, bloom: f32, k: f32, eye: V3, volumes: [&Frustum; 4], update_far: bool) {
        let [frustum, near_box, far_box, inner_box] = volumes;
        plan.instances.clear();
        plan.props.clear();
        plan.near_shadow.clear();
        plan.far_shadow.clear();
        let buckets = self.species.len() * flora::LODS as usize;
        let scan = self.nature_k;
        let mut rules = std::mem::take(&mut self.rules);
        rules.clear();
        rules.extend((0..self.species.len() as u32).map(|s| {
            let kit = (s >= SPECIES).then(|| &self.kits[(s - SPECIES) as usize]);
            let limits = self.limits(s, k, scan);
            Rule {
                limits,
                reach: Self::reach(limits),
                // Scanned details leave over a wider band.
                soft: if kit.is_some_and(|k| k.class >= nature::TUFT) { 0.7 } else { 0.85 },
                // Scanned casters of the near cascade: their second level.
                near_kit: kit.map(|k| match k.class {
                    nature::BROAD | nature::CONIFER | nature::SMALL_TREE | nature::SHRUB | nature::ROCK | nature::LOG =>
                        Some(k.meshes.saturating_sub(1).min(1)),
                    _ => None,
                }),
            }
        }));
        let (mut triangles, mut scanned) = (0, 0);
        let [mut main, mut near, mut far] = std::mem::take(&mut self.lists);
        // In view, scanned meshes mid hand-over are kept apart from the whole
        // ones, which are then drawn without any test per pixel: two lists a
        // bucket, and in view two more for what the cut may reach. Each list is resized once to its own length, so that it keeps
        // its memory from one frame to the next.
        // The near shadow too: its hand-overs are dithered.
        main.resize_with(buckets * 4, Vec::new);
        near.resize_with(buckets * 2, Vec::new);
        far.resize_with(buckets, Vec::new);
        let mut sums = Sums::default();
        let bloom = [1.0, bloom, bloom - 1.0, bloom - 2.0].map(|b| b.clamp(0.0, 1.0));
        let frame = Cull { rules: &rules, volumes, eye, k, bloom, update_far };
        let mut green = 0;
        for (layer, around) in self.around.iter().enumerate() {
            for &(i, j) in &around.keys {
                let cell = &self.cells[&(layer as u32, i, j)];
                self.cull_cell(cell, &frame, &mut main, &mut near, &mut far, &mut sums);
            }
        }
        let Sums { near_triangles, far_only, added_vertices, added_triangles } = sums;
        for (pass, (list, out)) in [(&mut main, &mut plan.props), (&mut near, &mut plan.near_shadow), (&mut far, &mut plan.far_shadow)]
            .into_iter()
            .enumerate()
        {
            if pass == 2 {
                self.memo.near_end = plan.instances.len();
            }
            for (slot, items) in list.iter_mut().enumerate() {
                if items.is_empty() {
                    continue;
                }
                let cut = pass == 0 && slot >= buckets * 2;
                let slot = if cut { slot - buckets * 2 } else { slot };
                let (bucket, faded) = if pass < 2 { (slot / 2, slot & 1) } else { (slot, 0) };
                let (species, lod) = (bucket as u32 / flora::LODS, bucket as u32 % flora::LODS);
                if pass == 0 {
                    let drawn = self.species[species as usize].triangles[lod as usize] * items.len() as u32;
                    triangles += drawn;
                    green += self.species[species as usize].vertices[lod as usize] * items.len() as u32;
                    scanned += if species >= SPECIES { drawn } else { 0 };
                }
                // Bit 2 of the level: instances that need the dither. In view,
                // procedural plants are asked one by one: a far rock can land in
                // the whole list while fading. The far shadow never carries it.
                let faded = if species >= SPECIES || pass != 0 { faded != 0 } else { items.iter().any(|p| p.info[2] < 1.0) };
                // Bit 3: the cut may reach these instances.
                let lod = lod | u32::from(faded) << 2 | u32::from(cut) << 3;
                out.push(PropDraw { species, lod, first: plan.instances.len() as u32, count: items.len() as u32 });
                plan.instances.append(items);
            }
        }
        // The far cascade is redrawn one frame in six.
        if update_far {
            self.far_triangles = far_only / 6;
        }
        (self.memo.triangles, self.memo.near_triangles, self.memo.scanned) = (triangles, near_triangles, scanned);
        (self.memo.green, self.memo.added_vertices, self.memo.added_triangles) = (green, added_vertices, added_triangles);
        self.lists = [main, near, far];
        self.rules = rules;
    }

    /// The plants of one cell, into the lists. Kept out of `plants`: folded
    /// into it, the loop per plant runs short of registers.
    #[inline(never)]
    fn cull_cell(&self, cell: &Cell, frame: &Cull, main: &mut [Vec<Prop>], near: &mut [Vec<Prop>], far: &mut [Vec<Prop>], sums: &mut Sums) {
        let &Cull { rules, volumes, eye, k, bloom, update_far } = frame;
        let [frustum, near_box, far_box, inner_box] = volumes;
        let class = |v: &Frustum| v.classify(cell.centre, cell.radius);
        let view = class(frustum);
        let near_class = class(near_box);
        let far_class = if update_far { class(far_box) } else { OUT };
        let out = view == OUT && near_class == OUT && far_class == OUT;
        let inner_class = if out { OUT } else { class(inner_box) };
        #[cfg(test)]
        let (out, view, near_class, far_class, inner_class) = if self.every_cell {
            (false, CUT, CUT, CUT, CUT)
        } else {
            (out, view, near_class, far_class, inner_class)
        };
        if out {
            return;
        }
        // No shadow box reaches this cell: nothing in it casts, this frame.
        let shadowless = near_class == OUT && inner_class == OUT && far_class == OUT;
        let meets = |class: u8, v: &Frustum, p: &Plant| class == IN || (class == CUT && v.sphere(p.centre, p.radius));
        // Most cells are far from what is cut: none of their plants is asked.
        let cuttable = self.cutting.reaches(cell.centre, cell.radius);
        for (index, plant) in cell.plants.iter().enumerate() {
            let presence = bloom[(plant.flags & TIER) as usize];
            if presence == 0.0 {
                continue;
            }
            let s = u32::from(plant.species);
            let rule = &rules[s as usize];
            let old = (plant.old != NONE).then(|| u32::from(plant.old));
            // No shadow at all: none reaches the cell, no caster mesh
            // of its own, or a kind that casts none.
            let uncast = shadowless || plant.flags & UNCAST != 0 || (old.is_none() && rule.near_kit == Some(None));
            // Neither seen nor casting.
            if uncast && view == OUT {
                continue;
            }
            let (radius, size) = (plant.radius, plant.size);
            // `hypot`, without its library call.
            let (dx, dz) = (f64::from(plant.centre[0] - eye[0]), f64::from(plant.centre[2] - eye[2]));
            let d = (dx * dx + dz * dz).sqrt() as f32;
            // Too far to draw a level and nothing to cast.
            if uncast && d >= rule.reach && old.is_none_or(|o| d >= rules[o as usize].reach) {
                continue;
            }
            let p = &cell.props[index];
            let info = &self.species[s as usize];
            let slot = |s: u32, lod: u32| (s * flora::LODS + lod) as usize;
            let kit = s >= SPECIES;
            let rock = plant.flags & ROCK != 0;
            // A stone under a pixel and a half across cannot be seen:
            // it thins out there instead of costing triangles.
            let tiny = info.radius * size * 750.0;
            let speck = rock && d > tiny;
            let seen_at = if speck { d.max(TREE_END * k * (0.85 + (d - tiny) / tiny * 0.75)) } else { d };
            debug_assert!(radius >= 0.0);
            if meets(view, frustum, plant) {
                // The second half of `main`: drawn with discard.
                let side = if cuttable && self.cutting.reaches(plant.centre, radius) { main.len() / 2 } else { 0 };
                // The sphere of a long or flat model is mostly empty: where the
                // view only cuts its cell, its meshes are asked with their box.
                let meshes = if kit && view != IN {
                    let ends = info.boxes[0];
                    if frustum.oriented(&p.rows, ends[0], ends[1], SWAY * self.wind.max(0.25)) { 0 } else { self.kits[(s - SPECIES) as usize].meshes }
                } else {
                    0
                };
                if kit {
                    // The plant that stood there, at the same distance.
                    if let Some(old) = old {
                        for (lod, _) in Self::levels(rules[old as usize].limits, seen_at, 0.85).into_iter().flatten() {
                            sums.added_vertices -= self.species[old as usize].vertices[lod as usize] as f32;
                            sums.added_triangles -= self.species[old as usize].triangles[lod as usize] as f32;
                        }
                    }
                }
                for (lod, share) in Self::levels(rule.limits, seen_at, rule.soft).into_iter().flatten() {
                    if kit {
                        let (drawn_as, level) = match old.filter(|_| rock && lod == 3) {
                            Some(old) => (old, 2),
                            None => (s, lod),
                        };
                        sums.added_vertices += self.species[drawn_as as usize].vertices[level as usize] as f32;
                        sums.added_triangles += self.species[drawn_as as usize].triangles[level as usize] as f32;
                    }
                    // Outside its box: not a mesh. Impostors and the old rock
                    // stand-in reach further and keep the sphere.
                    if lod < meshes {
                        continue;
                    }
                    let share = share * presence;
                    let mut drawn = leaving(*p, share, rule.soft < 0.8 && lod as usize + 1 == rule.limits.1);
                    match old.filter(|_| rock && kit && lod == 3) {
                        Some(old) => {
                            let mut far = scaled(drawn, 1.0 / fit(&self.species, old, s));
                            far.info[0] = old as f32;
                            main[side + slot(old, 2) * 2].push(far);
                        }
                        None => main[side + slot(s, lod) * 2 + usize::from(share != 1.0)].push(drawn),
                    }
                }
            }
            if uncast {
                continue;
            }
            // Both cascades hold every caster of their box, seen or
            // not: the shader blends one into the other.
            let low = old == Some(4) || old == Some(9);
            let close = if low || d <= 45.0 * k { 1 } else { 2 };
            // Past 14 m a scanned plant casts with the mesh it replaces:
            // shadows must not cost more vertices than without the kit.
            // Both cast from 12.6 to 15.4 m, on complementary patterns
            // of the shadow map: the shape changes a few texels at a time.
            let gone = match old {
                Some(_) if kit => ((d - 14.0 * k * 0.9) / (14.0 * k * 0.2)).clamp(0.0, 1.0),
                _ => 0.0,
            };
            // The mesh of the plant itself, then its stand-in.
            let casts = [
                (gone < 1.0).then(|| (s, rule.near_kit.flatten().unwrap_or(close), None, 1.0 - gone)),
                old.filter(|_| gone > 0.0).map(|o| (o, close, Some(o), if gone < 1.0 { -(1.0 - gone) } else { 1.0 })),
            ];
            let inner = meets(inner_class, inner_box, plant);
            for (near_species, near_lod, stand_in, share) in casts.into_iter().flatten() {
            if inner {
                sums.near_triangles += self.species[near_species as usize].triangles[near_lod as usize];
            }
            if meets(near_class, near_box, plant) {
                // What is drawn: a stand-in has the size of the plant it
                // replaces back, and its box is tested at that size.
                let mut caster = match stand_in {
                    Some(o) => {
                        let mut c = scaled(*p, 1.0 / fit(&self.species, o, s));
                        c.info[0] = o as f32;
                        c
                    }
                    None => *p,
                };
                caster.info[2] = share;
                // Out of the list, not out of the budget: a plant whose
                // sphere reaches the map and whose box does not.
                let outside = near_class != IN && near_species < SPECIES && {
                    let ends = self.species[near_species as usize].boxes[near_lod as usize];
                    !caster_meets(near_box, &caster, ends)
                };
                #[cfg(test)]
                let outside = outside && !self.every_caster;
                if !outside {
                    near[slot(near_species, near_lod) * 2 + usize::from(share != 1.0)].push(caster);
                }
            }
            }
            let Some(old) = old else { continue };
            if !update_far {
                continue;
            }
            if inner || (!(speck && d > tiny * 1.2) && meets(far_class, far_box, plant)) {
                let lod = if inner { close } else if old == 4 { 2 } else if low { 1 } else { 3 };
                let cast = if kit {
                    let mut c = scaled(*p, 1.0 / fit(&self.species, old, s));
                    c.info[0] = old as f32;
                    c
                } else {
                    *p
                };
                if !inner {
                    sums.far_only += self.species[old as usize].triangles[lod as usize];
                }
                far[slot(old, lod)].push(cast);
            }
        }
    }

    /// Fills `plan` for a camera at `eye` with the given view-projection and
    /// the two shadow boxes (centre, half width).
    #[allow(clippy::too_many_arguments)]
    pub fn plan(&mut self, world: &World, plan: &mut Plan, tier: u32, eye: V3, view_projection: &[f32; 16], near_light: &[f32; 16], far_light: &[f32; 16], inner: &[f32; 16], update_far: bool) {
        self.frame += 1;
        // The shader cuts from the eye of the picture, held levels or not.
        self.cutting = Cut::new(eye, plan.village.cut, &plan.village.opened);
        // Tests only: levels chosen from a held eye while the camera moves on,
        // so that two pictures differ by the levels alone.
        let eye = match self.held {
            Some(held) if self.hold => held,
            _ => eye,
        };
        self.held = Some(eye);
        let tier = tier.min(2) as usize;
        // Plants and village glide to the tier, so that nothing steps.
        let target = [[0.54, 0.85, 1.0][tier], [0.75, 0.9, 1.0][tier], tier as f32];
        // The plant reach waits while more cells are due than a frame builds:
        // a cell that came late would show its plants already in place.
        let hold = std::mem::take(&mut self.short);
        for (n, ((now, to), step)) in self.scenery.iter_mut().zip(target).zip(SCENERY_STEP).enumerate() {
            let step = if self.fresh_share { f32::MAX } else if n == 0 && hold && to > *now { 0.0 } else { step };
            *now += (to - *now).clamp(-step, step);
        }
        let [k, town, bloom] = self.scenery;
        let frustum = Frustum::new(view_projection);
        let (near_box, far_box) = (Frustum::new(near_light), Frustum::new(far_light));
        // `near_light` is the kept map, wider than what shows. `inner` is what
        // shows: it alone decides the triangle budget and what the far map
        // takes at the near level of detail, whatever the kept map holds.
        let inner_box = Frustum::new(inner);
        plan.nodes.clear();
        plan.grass.clear();
        plan.triangles = 0;
        plan.shadow_triangles = 0;
        if self.heights_seed != world.seed || self.heights.len() > 8000 {
            self.heights.clear();
            self.heights_seed = world.seed;
        }
        let heights = &mut self.heights;
        let mut height = |x: f32, z: f32| *heights.entry((x.to_bits(), z.to_bits())).or_insert_with(|| world.height(x, z));

        let mut node_near_triangles = 0;
        // Submitted by the looser tests, not drawn by the exact ones. The grass
        // budget still counts them, so that the meadow does not change.
        let mut culled = 0;
        plan.quadtree.clear();
        meadow::terrain_nodes_into(eye[0], eye[2], &mut plan.quadtree);
        for &node in &plan.quadtree {
            let mut node = node;
            let half = node.size * 0.5;
            let centre = [node.x + half, 30.0, node.z + half];
            // Heights span roughly -5..400 m.
            let seen = frustum.sphere(centre, half * 1.42 + if node.size > 200.0 { 380.0 } else { 60.0 });
            // Casting is judged around the ground itself, not the tall box above.
            let ground = height(node.x + half, node.z + half);
            let inside = |b: &Frustum| {
                let slack = if node.size > 200.0 { 380.0 } else { 8.0 + node.size * 0.12 };
                b.sphere([node.x + half, ground, node.z + half], half * 1.42 + slack)
            };
            // Once its mesh exists, the real box tells whether it shows at all,
            // and whether it reaches the near shadow map.
            let near = inside(&near_box);
            let far = inside(&far_box);
            let bounds = if seen || near || far { meadow::node_bounds(world, &node) } else { None };
            let shows = seen && bounds.is_none_or(|(low, high)| in_view(&frustum, eye, node, low, high));
            culled += if seen && !shows { NODE_TRIANGLES } else { 0 };
            let casts = near && bounds.is_none_or(|(low, high)| in_shadow(&near_box, node, low, high));
            // Same test for the far map: outside its box, the GPU would clip
            // every triangle of the node after shading its vertices.
            let casts_far = far && bounds.is_none_or(|(low, high)| in_shadow(&far_box, node, low, high));
            let flags = u32::from(shows) * NODE_SEEN + u32::from(casts) * NODE_NEAR + u32::from(casts_far) * NODE_FAR;
            if seen || far {
                node.quads = flags;
                plan.nodes.push(node);
                plan.triangles += if seen { NODE_TRIANGLES } else { 0 };
                node_near_triangles += if inside(&inner_box) { NODE_TRIANGLES } else { 0 };
            }
        }

        // Plants: visible instances and shadow casters, bucketed by (species, lod).
        let before = self.cells.len();
        self.cells(world, 0, eye[0], eye[2], (TREE_END + 30.0) * k);
        self.cells(world, 1, eye[0], eye[2], (SMALL_END + 8.0) * k);
        if self.nature {
            self.cells(world, DETAIL_LAYER, eye[0], eye[2], nature::DETAIL_RADIUS * k);
        } else {
            self.around[DETAIL_LAYER as usize] = Around::default();
        }
        self.built = (self.cells.len().saturating_sub(before)) as u32;
        let fresh = self.complete;
        self.complete = false;
        // Not on the frame that loads everything: the start stays as quick.
        if !fresh {
            self.prefetch(world, eye, k);
        }
        // Every frame, the loading one too: what the engine has is noted.
        self.prefetch_ground(world, eye, &plan.nodes);

        let mut bits = [0; 54];
        for (to, from) in bits.iter_mut().zip(eye.iter().chain(view_projection).chain(near_light).chain(inner)) {
            *to = from.to_bits();
        }
        (bits[51], bits[52], bits[53]) = (k.to_bits(), self.nature_k.to_bits(), bloom.to_bits());
        let key = ViewKey { bits, cut: self.cutting.key(), epoch: self.epoch };
        let far_key = far_light.map(f32::to_bits);
        let same = self.memo.view == Some(key) && plan.stamp == self.memo.stamp;
        #[cfg(test)]
        let same = same && !self.every_cell;
        if same && (!update_far || self.memo.far == Some(far_key)) {
            plan.instances.truncate(self.memo.near_end);
            plan.far_shadow.clear();
            if update_far {
                let first = plan.instances.len() as u32;
                plan.far_shadow.extend(self.memo.far_draws.iter().map(|d| PropDraw { first: first + d.first, ..*d }));
                plan.instances.extend_from_slice(&self.memo.far_instances);
            }
        } else {
            self.plants(plan, bloom, k, eye, [&frustum, &near_box, &far_box, &inner_box], update_far);
            // The far casters stay good while the view does not move.
            if !same {
                self.memo.far = None;
            }
            // Cells just made are listed last on the frame that makes them:
            // the lists are kept only once the order has settled.
            let settled = self.around[..if self.nature { 3 } else { 2 }].iter().all(|a| a.at.is_some());
            self.memo.view = settled.then_some(key);
            self.memo.stamp += 1;
            plan.stamp = self.memo.stamp;
            if update_far {
                self.memo.far = Some(far_key);
                let first = self.memo.near_end as u32;
                self.memo.far_draws.clear();
                self.memo.far_draws.extend(plan.far_shadow.iter().map(|d| PropDraw { first: d.first - first, ..*d }));
                self.memo.far_instances.clear();
                self.memo.far_instances.extend_from_slice(&plan.instances[self.memo.near_end..]);
            }
        }
        plan.triangles += self.memo.triangles;
        let near_triangles = node_near_triangles + self.memo.near_triangles;
        let scanned = self.memo.scanned;
        let (added_vertices, added_triangles) = (self.memo.added_vertices, self.memo.added_triangles);
        plan.green_vertices = self.memo.green;
        // The scanned distances move slowly, so that no level changes at once;
        // a fresh load jumps straight to about the right value.
        self.nature_triangles = scanned;
        self.nature_k = if fresh && scanned > NATURE_HIGH {
            (self.nature_k * (NATURE_HIGH as f32 / scanned as f32).sqrt()).max(0.6)
        } else if scanned > NATURE_HIGH {
            (self.nature_k - 0.002).max(0.6)
        } else if scanned < NATURE_LOW {
            (self.nature_k + 0.001).min(1.0)
        } else {
            self.nature_k
        };
        // The far cascade is redrawn one frame in six.
        // Counted every frame: the grass budget must not move with the cascade.
        plan.shadow_triangles += near_triangles + self.far_triangles;

        if let Some(site) = village::site() {
            site.visible(eye, view_projection, [near_light, far_light], inner, plan.hero, town, self.lean, &mut plan.village);
            plan.triangles += plan.village.triangles + plan.village.culled;
            culled += plan.village.culled;
            plan.shadow_triangles += plan.village.shadow_triangles;
        }

        // Grass takes what is left of the budget.
        // The blades shrink towards the reach: moved at once, it would change
        // the height of every far blade.
        let target = GRASS_RADIUS * [0.75, 0.9, 1.0][tier];
        let step = if self.fresh_share { f32::MAX } else { REACH_STEP };
        self.grass_reach += (target - self.grass_reach).clamp(-step, step);
        let reach = self.grass_reach;
        plan.grass_reach = reach;
        let n = (reach / CELL).ceil() as i32;
        let (cx, cz) = ((eye[0] / CELL).floor() as i32, (eye[2] / CELL).floor() as i32);
        let mut wanted = std::mem::take(&mut self.wanted);
        let mut around = std::mem::take(&mut self.behind);
        wanted.clear();
        around.clear();
        let mut cost = 0.0f32;
        let heights = &mut self.heights;
        let mut cost_vertices = 0.0f32;
        for j in cz - n..=cz + n {
            for i in cx - n..=cx + n {
                let (mx, mz) = ((i as f32 + 0.5) * CELL - eye[0], (j as f32 + 0.5) * CELL - eye[2]);
                let d = mx.hypot(mz);
                if d > reach {
                    continue;
                }
                let (gx, gz) = ((i as f32 + 0.5) * CELL, (j as f32 + 0.5) * CELL);
                let ground = *heights.entry((gx.to_bits(), gz.to_bits())).or_insert_with(|| world.height(gx, gz));
                let (centre, radius) = ([(i as f32 + 0.5) * CELL, ground + 0.4, (j as f32 + 0.5) * CELL], CELL * 0.75 + 2.5);
                let seen = frustum.sphere(centre, radius);
                let nearest = (d - CELL * 0.5).max(0.0);
                let level = meadow::level_for(nearest);
                let full = meadow::capacity(level);
                let blades = (density(nearest) * CELL * CELL).min(full as f32);
                let sown = self.sown.get(&(i, j, level)).map_or(1.0, |&c| c as f32 / full as f32);
                let segments = if nearest < 16.0 { 3 } else if nearest < 36.0 { 2 } else { 1 };
                // Cells behind the camera are sown ahead of time, so that
                // turning never shows a bare one.
                if !seen {
                    around.push((d, GrassDraw { cx: i, cz: j, level, count: 0, segments: 0, width: 1.0 }));
                    continue;
                }
                // The budget moves with the camera, never in steps: a jump of
                // the share would add or remove blades all over the picture.
                let counted = blades * sown * frustum.coverage(centre, radius) * PARTLY_SEEN;
                let shape = budget_segments(nearest);
                cost += counted * (2.0 * shape - 1.0);
                cost_vertices += counted * (2.0 * shape + 1.0);
                wanted.push((d, i, j, level, blades, sown, segments));
            }
        }
        // The share grass would have without the scanned kit, then the kit's
        // extra vertices are taken out of it: it replaces, it does not add.
        let without = (plan.triangles as f32 - added_triangles).max(0.0) as u32;
        let spare = TIERS[tier].saturating_sub(without + plan.shadow_triangles).max(GRASS_FLOOR[tier]) as f32;
        // Never a bare meadow: a floor of grass even when the rest fills the tier.
        let fits = (spare / cost.max(1.0)).clamp(0.035, 1.0);
        let fits = (fits - added_vertices.max(0.0) / cost_vertices.max(1.0)).max(0.035);
        // The share moves slowly: blades must not come and go as the view turns.
        // A change of tier is not a fresh start: the share creeps there too.
        let changed = std::mem::replace(&mut self.share_tier, tier) != tier;
        // A fresh share counts an unsown cell as full. When the very next plan
        // knows every cell in view, take its share at once: creeping there would
        // keep changing the picture of a still camera for seconds.
        let measured = wanted.iter().all(|&(_, i, j, level, ..)| self.sown.contains_key(&(i, j, level)));
        let settle = std::mem::take(&mut self.provisional_share) && measured && !changed;
        self.provisional_share = self.fresh_share && !measured;
        let fresh = self.fresh_share || settle;
        self.share = if fresh { fits } else { self.share + (fits - self.share).clamp(-0.004, 0.004) };
        self.fresh_share = false;
        let share = self.share;
        // Near cells first, so that the depth test rejects the far ones.
        // In place, without allocating; ties keep the order of the loop above.
        wanted.sort_unstable_by(|a, b| a.0.total_cmp(&b.0).then((a.2, a.1).cmp(&(b.2, b.1))));
        for &(_, i, j, level, blades, sown, segments) in &wanted {
            let count = (blades * share) as u32;
            let real = (count as f32 * sown) as u32;
            if real == 0 {
                continue;
            }
            plan.green_vertices += real * (2 * segments + 1);
            let width = (meadow::MAX_DENSITY * CELL * CELL / count.max(1) as f32).sqrt().min(4.0);
            plan.grass.push(GrassDraw { cx: i, cz: j, level, count, segments, width });
            plan.triangles += real * (2 * segments - 1);
        }
        around.sort_unstable_by(|a, b| a.0.total_cmp(&b.0).then((a.1.cz, a.1.cx).cmp(&(b.1.cz, b.1.cx))));
        plan.grass.extend(around.iter().map(|a| a.1));
        (self.wanted, self.behind) = (wanted, around);

        plan.triangles -= culled;

        if self.frame % 600 == 0 {
            let limit = self.frame - 600;
            // Cells listed from the cache have not been stamped since.
            for (layer, around) in self.around.iter().enumerate() {
                for &(i, j) in &around.keys {
                    if let Some(cell) = self.cells.get_mut(&(layer as u32, i, j)) {
                        cell.used = self.frame;
                    }
                }
            }
            let held = self.cells.len();
            self.cells.retain(|_, v| v.used >= limit);
            self.epoch += u64::from(self.cells.len() != held);
            if self.sown.len() > 4000 {
                self.sown.clear();
            }
        }
    }
}

#[cfg(test)]
pub(super) mod tests {
    /// The grass budget must not step when a cell changes shape.
    #[test]
    fn blade_segments_are_counted_without_a_step() {
        use super::budget_segments as s;
        assert_eq!((s(0.0), s(26.0), s(60.0)), (3.0, 2.0, 1.0));
        for n in 0..600 {
            let d = n as f32 * 0.1;
            assert!((s(d + 0.1) - s(d)).abs() < 0.02, "{d}");
        }
    }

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

    /// `cut_line` and `cut_room` of `Scene.metal`, as written there.
    fn cover(w: V3, eye: V3, cut: [f32; 4], room: &[[f32; 4]; 4]) -> f32 {
        let step = |a: f32, b: f32, x: f32| {
            let t = ((x - a) / (b - a)).clamp(0.0, 1.0);
            t * t * (3.0 - 2.0 * t)
        };
        let len = |v: V3| v.iter().map(|x| x * x).sum::<f32>().sqrt();
        let mut line = 0.0;
        if cut[3] > 0.0 {
            let from: V3 = std::array::from_fn(|k| w[k] - eye[k]);
            let to: V3 = std::array::from_fn(|k| cut[k] - eye[k]);
            let far = len(to);
            let axis: V3 = std::array::from_fn(|k| to[k] / far.max(1e-4));
            let along: f32 = (0..3).map(|k| from[k] * axis[k]).sum();
            let mut c = 1.0 - step(0.4, 0.6, len(from));
            if along > 0.0 {
                let off = 1.0 - step(0.45, 0.75, len(std::array::from_fn(|k| from[k] - axis[k] * along)));
                c = c.max(off * (1.0 - step(far - 0.6, far - 0.35, along)));
            }
            line = c * cut[3];
        }
        let [at, s, half, lim] = *room;
        if half[2] <= 0.0 || w[1] < lim[0] {
            return line;
        }
        let d = [w[0] - at[0], w[2] - at[1]];
        let near = 1.0 - step(lim[3] - 1.0, lim[3], d[0].hypot(d[1]));
        let q = [at[2] * d[0] - at[3] * d[1], at[3] * d[0] + at[2] * d[1]];
        let sides = [(q[0], half[0]), (-q[0], half[0]), (q[1], half[1]), (-q[1], half[1])];
        let mut side = step(lim[1] - 0.3, lim[1] - 0.15, w[1]) * lim[2];
        for i in 0..4 {
            side = side.max(step(sides[i].1 - 0.3, sides[i].1 - 0.12, sides[i].0) * s[i]);
        }
        line.max(near * side)
    }

    /// Every instance with a vertex the shader would discard is in a cut list;
    /// prints what stays on each pipeline.
    #[test]
    fn nothing_the_cut_reaches_is_drawn_solid() {
        let ground = W.height(0.0, 0.0);
        let mut planner = Planner::new();
        planner.set_kits(&kits());
        let projection = perspective_reversed(0.9, 2.16, 0.2, 5000.0);
        let light = |half| mul(&orthographic(half, 1.0, 900.0), &look_at([-300.0, 200.0, 40.0], [0.0; 3]));
        let mut total = [[0u64; 2]; 4];
        let mut reached = 0;
        for n in 0..12u32 {
            let yaw = n as f32 * 0.52;
            let (s, c) = yaw.sin_cos();
            let eye = [-s * 5.0, ground + 2.4, c * 5.0];
            let walker = [0.0, ground + 1.0, 0.0];
            // A room alone, the view alone, both.
            let mut out = Plan::default();
            if n % 3 != 1 {
                out.village.opened = [[0.0, 0.0, c, s], [0.0, 0.0, 1.0, 1.0], [2.0, 2.5, 1.0, 0.0], [ground + 0.1, ground + 2.6, 1.0, 8.0]];
            }
            if n % 3 != 0 {
                out.village.cut = [walker[0], walker[1], walker[2], 1.0];
            }
            let (cut, room) = (out.village.cut, out.village.opened);
            // Standing still, before it opens: the lists held must not survive.
            let mut closed = Plan::default();
            planner.plan(&W, &mut closed, 2, eye, &mul(&projection, &look_at(eye, walker)), &light(30.0), &light(180.0), &light(30.0), true);
            (out.stamp, out.instances, out.props) = (closed.stamp, closed.instances, closed.props);
            planner.plan(&W, &mut out, 2, eye, &mul(&projection, &look_at(eye, walker)), &light(30.0), &light(180.0), &light(30.0), true);
            for d in &out.props {
                if d.lod & 4 != 0 {
                    continue;
                }
                let info = &planner.species[d.species as usize];
                let level = (d.lod & 3) as usize;
                let kind = usize::from(d.species >= SPECIES);
                // Procedural plants without holes: the ones `plantSolid` takes.
                if d.species < SPECIES && crate::world::flora::mesh(d.species, d.lod & 3).vertices.iter().all(|v| v.extra[3] == 0) {
                    let side = usize::from(d.lod & 8 != 0);
                    total[3][side] += u64::from(info.triangles[level]) * u64::from(d.count);
                }
                total[kind][usize::from(d.lod & 8 != 0)] += u64::from(d.count);
                total[2][usize::from(d.lod & 8 != 0)] += u64::from(info.triangles[level]) * u64::from(d.count);
                for p in &out.instances[d.first as usize..(d.first + d.count) as usize] {
                    // The corners of the mesh box: stronger than its vertices.
                    let mut ends = info.boxes[level];
                    if d.species >= SPECIES {
                        ends = [[-info.reach, -0.2, -info.reach], [info.reach, info.height, info.reach]];
                    }
                    let hit = (0..125).any(|i| {
                        let at: V3 = std::array::from_fn(|k| {
                            let t = (i / 5usize.pow(k as u32) % 5) as f32 / 4.0;
                            ends[0][k] + (ends[1][k] - ends[0][k]) * t
                        });
                        let w: V3 = std::array::from_fn(|k| p.rows[k][3] + (0..3).map(|j| p.rows[k][j] * at[j]).sum::<f32>());
                        cover(w, eye, cut, &room) > 0.0
                    });
                    reached += u32::from(hit);
                    assert!(!hit || d.lod & 8 != 0, "view {n}: species {} at {:?} is cut but drawn solid", d.species, [p.rows[0][3], p.rows[2][3]]);
                }
            }
        }
        assert!(reached > 0, "no instance was ever in the way");
        println!("[solid, cut] plants {:?} scanned {:?} triangles {:?}, plants without holes {:?}", total[0], total[1], total[2], total[3]);
    }

    /// Real farthest points of every scanned kit (`scripts/nature_extremes.py`):
    /// name, height, radius, reach, points.
    fn extremes() -> Vec<(&'static str, Kit, Vec<V3>)> {
        include_str!("../tests/data/nature_extremes.txt").lines().map(|line| {
            let mut words = line.split(' ');
            let name = words.next().unwrap();
            let [height, radius, reach]: [f32; 3] = std::array::from_fn(|_| words.next().unwrap().parse().unwrap());
            let points = words.map(|p| {
                let mut v = p.split(',').map(|x| x.parse().unwrap());
                std::array::from_fn(|_| v.next().unwrap())
            }).collect();
            let points: Vec<V3> = points;
            // The extremes along both axes and up and down are among the points.
            let low = std::array::from_fn(|k| points.iter().fold(f32::MAX, |m, p| m.min(p[k])));
            let high = std::array::from_fn(|k| points.iter().fold(f32::MIN, |m, p| m.max(p[k])));
            (name, Kit { height, radius, reach, low, high, ..kits()[0] }, points)
        }).collect()
    }

    /// The sphere of a kit placed at the origin, at scale 1.
    fn sphere_of(kit: Kit) -> (V3, f32) {
        let mut planner = Planner::new();
        planner.set_kits(&[kit]);
        let mut rows = [[0.0; 4]; 3];
        (rows[0][0], rows[1][1], rows[2][2]) = (1.0, 1.0, 1.0);
        let (centre, radius, _) = sphere(&planner.species, &Prop { rows, info: [SPECIES as f32, 0.0, 0.0, 0.0] });
        (centre, radius)
    }

    /// A sight line passing 0.4 m beyond `tip`, seen from the origin.
    fn cut_by(tip: V3) -> (V3, [f32; 4]) {
        let flat = tip[0].hypot(tip[2]).max(1e-4);
        let (x, z) = if flat > 1e-3 { (tip[0] / flat, tip[2] / flat) } else { (1.0, 0.0) };
        let at = [tip[0] + 0.4 * x, tip[1], tip[2] + 0.4 * z];
        ([at[0] - 3.0 * z, at[1], at[2] + 3.0 * x], [at[0] + 3.0 * z, at[1], at[2] - 3.0 * x, 1.0])
    }

    /// `dead_tree_trunk_02_0` goes 3.63 m from its foot, not its radius of 2.03:
    /// its end was drawn solid over the walker and culled while on screen.
    #[test]
    fn a_long_trunk_is_cut_and_stays_on_screen() {
        let (_, kit, points) = extremes().into_iter().find(|k| k.0 == "dead_tree_trunk_02_0").unwrap();
        let tip = points[0];
        let (centre, radius) = sphere_of(kit);
        let (eye, cut) = cut_by(tip);
        assert!(cover(tip, eye, cut, &[[0.0; 4]; 4]) > 0.0, "the line does not reach the end");
        assert!(Cut::new(eye, cut, &[[0.0; 4]; 4]).reaches(centre, radius), "the end of the trunk is drawn solid");
        // A narrow view of the end alone, along the ground, across the trunk.
        let flat = tip[0].hypot(tip[2]);
        let from = [tip[0] - 5.0 * tip[2] / flat, tip[1], tip[2] + 5.0 * tip[0] / flat];
        let view = Frustum::new(&mul(&orthographic(0.5, 0.1, 20.0), &look_at(from, tip)));
        assert!(view.sphere(centre, radius), "the end of the trunk is culled on screen");
    }

    /// A scanned vertex in view is never dropped by the box, whatever the turn
    /// of the model; beside a long trunk, the box drops what its sphere keeps.
    #[test]
    fn the_box_of_a_kit_holds_what_it_draws() {
        let placed = |yaw: f32| {
            let (s, c) = yaw.sin_cos();
            [[1.2 * c, 0.0, 1.2 * s, 7.0], [0.0, 1.2, 0.0, 1.0], [-1.2 * s, 0.0, 1.2 * c, -3.0]]
        };
        // A view 2 cm wide looking down `axis` at `at`.
        let view = |at: V3, axis: V3| {
            let from = std::array::from_fn(|k| at[k] - 5.0 * axis[k]);
            Frustum::new(&mul(&orthographic(0.01, 0.1, 20.0), &look_at(from, at)))
        };
        let all = extremes();
        for (name, kit, points) in &all {
            for n in 0..8 {
                let rows = placed(n as f32 * 0.8);
                for v in points {
                    let at: V3 = std::array::from_fn(|k| (0..3).map(|j| rows[k][j] * v[j]).sum::<f32>() + rows[k][3]);
                    for axis in [[1.0, 0.0, 0.0], [0.0, 0.0, 1.0], [0.6, -0.8, 0.0]] {
                        assert!(view(at, axis).oriented(&rows, kit.low, kit.high, SWAY), "{name}: {v:?} in view, dropped");
                    }
                }
            }
        }
        let (_, trunk, _) = all.into_iter().find(|k| k.0 == "dead_tree_trunk_02_0").unwrap();
        let rows = placed(0.0);
        let (centre, radius) = sphere_of(trunk);
        let beside = [7.0 + centre[0], 1.0 + 1.2 * trunk.high[1] + SWAY + 0.3, -3.0];
        let narrow = view(beside, [1.0, 0.0, 0.0]);
        assert!(narrow.sphere([7.0, 1.0 + 1.2 * centre[1], -3.0], 1.2 * radius));
        assert!(!narrow.oriented(&rows, trunk.low, trunk.high, SWAY));
    }

    #[test]
    fn a_strong_wind_does_not_lose_a_leaf_at_the_edge() {
        // The farthest `sway` in Scene.metal moves a leaf, per unit of wind.
        const LEAF: f32 = 0.171;
        let ground = W.height(0.0, 0.0);
        let mut planner = Planner::new();
        planner.set_kits(&kits());
        planner.wind = 3.0;
        // Boxes nothing leaves: what the spheres alone keep.
        let mut spheres = Planner::new();
        spheres.set_kits(&kits().iter().map(|k| Kit { low: [-1e6; 3], high: [1e6; 3], ..*k }).collect::<Vec<_>>());
        let projection = perspective_reversed(0.9, 2.16, 0.2, 5000.0);
        let light = |half| mul(&orthographic(half, 1.0, 900.0), &look_at([-300.0, 200.0, 40.0], [0.0; 3]));
        for n in 0..48u32 {
            let (s, c) = (n as f32 * 0.131).sin_cos();
            let eye = [-s * 5.0, ground + 2.4, c * 5.0];
            let vp = mul(&projection, &look_at(eye, [0.0, ground + 1.0, 0.0]));
            let (mut out, mut all) = (Plan::default(), Plan::default());
            for (planner, out) in [(&mut planner, &mut out), (&mut spheres, &mut all)] {
                planner.nature_k = 1.0;
                planner.plan(&W, out, 2, eye, &vp, &light(30.0), &light(180.0), &light(30.0), true);
            }
            let frustum = Frustum::new(&vp);
            for d in all.props.iter().filter(|d| d.species >= SPECIES) {
                let kit = planner.kits[(d.species - SPECIES) as usize];
                if d.lod & 3 >= kit.meshes {
                    continue;
                }
                for p in &all.instances[d.first as usize..(d.first + d.count) as usize] {
                    if frustum.oriented(&p.rows, kit.low, kit.high, LEAF * 3.0) {
                        let drawn = out.props.iter().filter(|o| o.species == d.species).any(|o| {
                            out.instances[o.first as usize..(o.first + o.count) as usize].iter().any(|q| q.rows == p.rows)
                        });
                        assert!(drawn, "view {n}: species {} lost in the wind", d.species);
                    }
                }
            }
        }
    }

    #[test]
    fn no_scanned_mesh_is_drawn_with_its_box_out_of_view() {
        let ground = W.height(0.0, 0.0);
        let mut planner = Planner::new();
        planner.set_kits(&kits());
        let projection = perspective_reversed(0.9, 2.16, 0.2, 5000.0);
        let light = |half| mul(&orthographic(half, 1.0, 900.0), &look_at([-300.0, 200.0, 40.0], [0.0; 3]));
        let mut seen = 0;
        for n in 0..12u32 {
            let (s, c) = (n as f32 * 0.52).sin_cos();
            let eye = [-s * 5.0, ground + 2.4, c * 5.0];
            let vp = mul(&projection, &look_at(eye, [0.0, ground + 1.0, 0.0]));
            let mut out = Plan::default();
            planner.plan(&W, &mut out, 2, eye, &vp, &light(30.0), &light(180.0), &light(30.0), true);
            let frustum = Frustum::new(&vp);
            for d in out.props.iter().filter(|d| d.species >= SPECIES) {
                let kit = planner.kits[(d.species - SPECIES) as usize];
                if d.lod & 3 >= kit.meshes {
                    continue;
                }
                for p in &out.instances[d.first as usize..(d.first + d.count) as usize] {
                    assert!(frustum.oriented(&p.rows, kit.low, kit.high, SWAY), "view {n}: species {}", d.species);
                    seen += 1;
                }
            }
        }
        assert!(seen > 0);
    }

    #[test]
    fn every_kit_and_plant_fits_the_sphere_it_is_tested_with() {
        let inside = |v: V3, c: V3, r: f32| (0..3).map(|k| (v[k] - c[k]).powi(2)).sum::<f32>() <= r * r;
        let all = extremes();
        assert!(all.len() >= 80, "{} kits", all.len());
        for (name, kit, points) in all {
            let (centre, radius) = sphere_of(kit);
            for v in points {
                assert!(inside(v, centre, radius), "{name}: {v:?} outside {radius}");
                let (eye, cut) = cut_by(v);
                assert!(Cut::new(eye, cut, &[[0.0; 4]; 4]).reaches(centre, radius), "{name}: {v:?} drawn solid");
            }
        }
        let planner = Planner::new();
        for s in 0..SPECIES {
            let info = &planner.species[s as usize];
            let centre = [0.0, info.height * 0.5, 0.0];
            let radius = (info.height * 0.5).hypot(info.reach) * 1.1;
            for lod in 0..crate::world::flora::LODS {
                for v in &crate::world::flora::mesh(s, lod).vertices {
                    assert!(inside(v.position, centre, radius), "species {s} level {lod}: {:?}", v.position);
                }
            }
        }
    }

    /// The engine sows what it is handed; the next plan knows.
    fn sow(p: &mut Planner, out: &Plan) {
        for g in out.grass.iter().filter(|g| g.segments > 0) {
            p.record_sown(g.cx, g.cz, g.level, meadow::capacity(g.level));
        }
    }

    /// A change of tier moves the grass share a little each frame, standing or
    /// walking, then leaves exactly the picture of a start at that tier.
    #[test]
    fn a_change_of_tier_never_steps_the_grass() {
        let mut stepped = 0.0f32;
        for (from, to) in [(0, 1), (1, 0), (1, 2), (2, 1), (0, 2), (2, 0)] {
            for step in [0.0, 0.01] {
                let mut p = Planner::new();
                let mut yaw = 0.0;
                for _ in 0..10 {
                    let out = plan(&mut p, from, yaw);
                    sow(&mut p, &out);
                }
                let (start, mut last, mut worst, mut frames) = (p.share, p.share, 0.0f32, 0);
                let (mut high, mut low) = (0, u32::MAX);
                let before = plan(&mut p, from, yaw);
                let mut reach = before.grass_reach;
                for n in 1..=280 {
                    yaw += step;
                    let out = plan(&mut p, to, yaw);
                    sow(&mut p, &out);
                    assert!((out.grass_reach - reach).abs() <= REACH_STEP + 1e-4, "{from}->{to}: reach {reach} -> {}", out.grass_reach);
                    reach = out.grass_reach;
                    if n == 1 && step == 0.0 {
                        let count = |o: &Plan| (o.instances.len(), o.village.triangles, o.shadow_triangles);
                        println!("{from}->{to} first frame (plants, village, shadow): {:?} -> {:?}", count(&before), count(&out));
                    }
                    if (p.share - last).abs() > 1e-6 {
                        frames = n;
                    }
                    worst = worst.max((p.share - last).abs());
                    last = p.share;
                    if n <= 140 {
                        (high, low) = (high.max(out.triangles), low.min(out.triangles));
                    }
                }
                println!("{from}->{to} step {step}: share {start:.3} -> {last:.3}, worst {worst:.4}, last move {frames}, triangles {low}..{high}");
                assert_eq!(reach, GRASS_RADIUS * [0.75, 0.9, 1.0][to as usize]);
                stepped = stepped.max(worst);
                if worst > 0.004 + 1e-6 {
                    continue;
                }
                let settled = plan(&mut p, to, yaw);
                let mut fresh = Planner::new();
                for _ in 0..3 {
                    let out = plan(&mut fresh, to, yaw);
                    sow(&mut fresh, &out);
                }
                if step == 0.0 {
                    assert_eq!(format!("{:?}", settled.grass), format!("{:?}", plan(&mut fresh, to, yaw).grass), "{from}->{to}");
                    assert_eq!(format!("{:?}", settled.grass), format!("{:?}", plan(&mut p, to, yaw).grass), "{from}->{to}");
                }
            }
        }
        assert!(stepped <= 0.004 + 1e-6, "share stepped by {stepped}");
    }

    #[test]
    fn lists_kept_while_standing_are_the_recomputed_ones() {
        let (mut kept, mut redone) = (Planner::new(), Planner::new());
        kept.set_kits(&kits());
        redone.set_kits(&kits());
        redone.every_cell = true;
        let (mut a, mut b) = (Plan::default(), Plan::default());
        let projection = perspective_reversed(1.0, 2.16, 0.15, 6000.0);
        let light = |half| mul(&orthographic(half, 1.0, 900.0), &look_at([-300.0, 200.0, 40.0], [0.0; 3]));
        for n in 0..90u32 {
            // Stand, move the far light, turn, stand again.
            let yaw = if (30..33).contains(&n) { n as f32 * 0.1 } else { 0.0 };
            let vp = mul(&projection, &look_at([0.0, 8.0, 0.0], [yaw.sin() * 10.0, 6.0, -yaw.cos() * 10.0]));
            let (near, far) = (light(55.0), light(if n < 60 { 340.0 } else { 350.0 }));
            for (planner, plan) in [(&mut kept, &mut a), (&mut redone, &mut b)] {
                planner.plan(&W, plan, 1, [0.0, 8.0, 0.0], &vp, &near, &far, &near, n % 6 == 0 || n == 61);
            }
            assert_eq!(format!("{:?}{:?}{:?}{:?}{:?}", a.instances, a.props, a.near_shadow, a.far_shadow, a.grass),
                format!("{:?}{:?}{:?}{:?}{:?}", b.instances, b.props, b.near_shadow, b.far_shadow, b.grass), "frame {n}");
            // Not `triangles`: tests running aside mesh nodes, which changes
            // what is left out of the view between the two planners.
            assert_eq!(a.shadow_triangles, b.shadow_triangles, "frame {n}");
        }
    }

    #[test]
    fn a_node_left_out_of_the_view_cannot_show_a_pixel() {
        let mut planner = Planner::new();
        let mut culled = 0;
        for turn in 0..16 {
            let yaw = turn as f32 * 0.4;
            let eye = [6.0, 9.0, 11.0];
            let vp = mul(&perspective_reversed(1.0, 2.16, 0.15, 6000.0),
                &look_at(eye, [eye[0] + yaw.sin() * 10.0, 6.0, eye[2] - yaw.cos() * 10.0]));
            let light = mul(&orthographic(340.0, 1.0, 900.0), &look_at([-300.0, 200.0, 40.0], [0.0; 3]));
            let mut plan = Plan::default();
            planner.plan(&W, &mut plan, 1, eye, &vp, &light, &light, &light, true);
            // The engine meshes what it is given; the next plan knows the boxes.
            let meshes: Vec<_> = plan.nodes.iter().map(|n| meadow::node_mesh(&W, n.x, n.z, n.size).0).collect();
            planner.plan(&W, &mut plan, 1, eye, &vp, &light, &light, &light, true);
            for (node, mesh) in plan.nodes.iter().zip(&meshes).filter(|(n, _)| n.quads & NODE_SEEN == 0) {
                let mut points: Vec<V3> = mesh.iter().map(|v| v.position).collect();
                points.extend(mesh.iter().filter(|v| v.position[1] < 0.05).map(|v| [v.position[0], 0.0, v.position[2]]));
                let clip: Vec<_> = points.iter().map(|&p| crate::math::apply(&vp, p)).collect();
                // All beyond one side of the clip volume: nothing to rasterise.
                let beyond = |f: fn(&[f32; 4]) -> bool| clip.iter().all(f);
                assert!(beyond(|c| c[0] < -c[3]) || beyond(|c| c[0] > c[3]) || beyond(|c| c[1] < -c[3])
                    || beyond(|c| c[1] > c[3]) || beyond(|c| c[3] < 0.15), "turn {turn}, {node:?}");
                culled += 1;
            }
        }
        assert!(culled > 100, "{culled}");
    }

    #[test]
    fn a_node_left_out_of_the_near_cascade_casts_nothing_in_it() {
        let mut planner = Planner::new();
        let (mut left, mut kept, mut dropped) = (0, 0, 0);
        for turn in 0..16 {
            let yaw = turn as f32 * 0.4;
            let eye = [6.0 + turn as f32 * 7.0, 9.0, 11.0];
            let at = [eye[0] + yaw.sin() * 10.0, 6.0, eye[2] - yaw.cos() * 10.0];
            let vp = mul(&perspective_reversed(1.0, 2.16, 0.15, 6000.0), &look_at(eye, at));
            let light = mul(&orthographic(20.0, 1.0, 900.0), &look_at([at[0] - 300.0, at[1] + 200.0, at[2] + 40.0], at));
            let mut plan = Plan::default();
            // Without meshes: the sphere alone, what was drawn before.
            planner.plan(&W, &mut plan, 1, eye, &vp, &light, &light, &light, true);
            let before = plan.nodes.iter().filter(|n| n.quads & NODE_NEAR != 0).count();
            let meshes: Vec<_> = plan.nodes.iter().map(|n| meadow::node_mesh(&W, n.x, n.z, n.size).0).collect();
            planner.plan(&W, &mut plan, 1, eye, &vp, &light, &light, &light, true);
            for (node, mesh) in plan.nodes.iter().zip(&meshes) {
                if node.quads & NODE_NEAR != 0 {
                    kept += 1;
                    continue;
                }
                let clip: Vec<_> = mesh.iter().map(|v| crate::math::apply(&light, v.position)).collect();
                let beyond = |f: fn(&[f32; 4]) -> bool| clip.iter().all(f);
                assert!(beyond(|c| c[0] < -c[3]) || beyond(|c| c[0] > c[3]) || beyond(|c| c[1] < -c[3])
                    || beyond(|c| c[1] > c[3]) || beyond(|c| c[2] < 0.0) || beyond(|c| c[2] > c[3]), "turn {turn}, {node:?}");
                left += 1;
            }
            dropped += before - plan.nodes.iter().filter(|n| n.quads & NODE_NEAR != 0).count();
        }
        println!("near cascade: {kept} nodes kept, {dropped} dropped by their box");
        assert!(left > 100 && kept > 0 && dropped > 0, "{left} {kept} {dropped}");
    }

    #[test]
    fn a_node_left_out_of_the_far_cascade_casts_nothing_in_it() {
        // A world of its own: the boxes published here must not reach the tests
        // that start without any.
        let world = World { seed: 11 };
        let mut planner = Planner::new();
        let (mut kept, mut left) = (0, 0);
        for turn in 0..16 {
            let yaw = turn as f32 * 0.4;
            let eye = [6.0 + turn as f32 * 7.0, 9.0, 11.0];
            let at = [eye[0] + yaw.sin() * 10.0, 6.0, eye[2] - yaw.cos() * 10.0];
            let vp = mul(&perspective_reversed(1.0, 2.16, 0.15, 6000.0), &look_at(eye, at));
            let light = mul(&orthographic(90.0, 1.0, 900.0), &look_at([eye[0] - 300.0, eye[1] + 200.0, eye[2] + 40.0], eye));
            let mut plan = Plan::default();
            planner.plan(&world, &mut plan, 1, eye, &vp, &light, &light, &light, true);
            let meshes: Vec<_> = plan.nodes.iter().map(|n| meadow::node_mesh(&world, n.x, n.z, n.size).0).collect();
            planner.plan(&world, &mut plan, 1, eye, &vp, &light, &light, &light, true);
            assert_eq!(meshes.len(), plan.nodes.len());
            for (node, mesh) in plan.nodes.iter().zip(&meshes) {
                if node.quads & NODE_FAR != 0 {
                    kept += 1;
                    continue;
                }
                // Every vertex, at both ends of the morph, beyond one same plane.
                let clip: Vec<_> = mesh
                    .iter()
                    .flat_map(|v| [v.position[1], v.coarse_height].map(|y| crate::math::apply(&light, [v.position[0], y, v.position[2]])))
                    .collect();
                let beyond = |f: fn(&[f32; 4]) -> bool| clip.iter().all(f);
                assert!(beyond(|c| c[0] < -c[3]) || beyond(|c| c[0] > c[3]) || beyond(|c| c[1] < -c[3])
                    || beyond(|c| c[1] > c[3]) || beyond(|c| c[2] < 0.0) || beyond(|c| c[2] > c[3]), "turn {turn}, {node:?}");
                left += 1;
            }
        }
        println!("far cascade: {kept} nodes kept, {left} left out");
        assert!(kept > 0 && left > 0, "{kept} {left}");
    }

    #[test]
    fn a_plant_left_out_of_the_near_cascade_casts_nothing_in_it() {
        // With the scanned kit too: far off, its plants cast with the old mesh.
        for scanned in [false, true] {
        let (mut fast, mut slow) = (Planner::new(), Planner::new());
        slow.every_caster = true;
        if scanned {
            fast.set_kits(&kits());
            slow.set_kits(&kits());
        }
        let (mut checked, mut listed) = (0, 0);
        for turn in 0..24 {
            let yaw = turn as f32 * 0.55;
            let eye = [6.0 + turn as f32 * 9.0, 9.0, 11.0 - turn as f32 * 4.0];
            let at = [eye[0] + yaw.sin() * 10.0, 6.0, eye[2] - yaw.cos() * 10.0];
            let vp = mul(&perspective_reversed(1.0, 2.16, 0.15, 6000.0), &look_at(eye, at));
            // Low and high suns, maps of 8 to 40 m.
            let (half, up) = (8.0 + (turn % 5) as f32 * 8.0, 80.0 + (turn % 3) as f32 * 200.0);
            let light = mul(&orthographic(half, 1.0, 900.0), &look_at([at[0] - 300.0, at[1] + up, at[2] + 40.0], at));
            let (mut a, mut b) = (Plan::default(), Plan::default());
            fast.plan(&W, &mut a, 1, eye, &vp, &light, &light, &light, true);
            slow.plan(&W, &mut b, 1, eye, &vp, &light, &light, &light, true);
            // The budget is untouched (plan totals also count the village, which
            // other tests install while this one runs).
            assert_eq!((fast.memo.triangles, fast.memo.near_triangles), (slow.memo.triangles, slow.memo.near_triangles));
            for draw in &b.near_shadow {
                let kept: Vec<_> = a.near_shadow.iter().filter(|d| (d.species, d.lod) == (draw.species, draw.lod))
                    .flat_map(|d| a.instances[d.first as usize..(d.first + d.count) as usize].iter().map(|p| format!("{p:?}"))).collect();
                listed += kept.len();
                let mut kept = kept.iter().peekable();
                let mut mesh = None;
                for p in &b.instances[draw.first as usize..(draw.first + draw.count) as usize] {
                    if kept.next_if(|k| **k == format!("{p:?}")).is_some() {
                        continue;
                    }
                    assert!(draw.species < SPECIES);
                    let mesh = mesh.get_or_insert_with(|| flora::mesh(draw.species, draw.lod));
                    let clip: Vec<_> = mesh.vertices.iter().map(|v| {
                        let at = std::array::from_fn(|k| (0..3).map(|i| p.rows[k][i] * v.position[i]).sum::<f32>() + p.rows[k][3]);
                        crate::math::apply(&light, at)
                    }).collect();
                    for tri in mesh.indices.chunks(3) {
                        let beyond = |f: fn(&[f32; 4]) -> bool| tri.iter().all(|&i| f(&clip[i as usize]));
                        assert!(beyond(|c| c[0] < -c[3]) || beyond(|c| c[0] > c[3]) || beyond(|c| c[1] < -c[3])
                            || beyond(|c| c[1] > c[3]) || beyond(|c| c[2] < 0.0) || beyond(|c| c[2] > c[3]),
                            "turn {turn}, species {} level {}, {p:?}", draw.species, draw.lod);
                    }
                    checked += 1;
                }
                assert!(kept.next().is_none(), "a caster was added or moved");
            }
        }
        println!("near cascade, scanned {scanned}: {listed} plants listed, {checked} left out");
        assert!(checked > 100 && listed > 100, "{checked} {listed}");
        }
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

    /// Cells are sorted, and left without shadows, by their sphere alone.
    #[test]
    fn a_cell_sphere_holds_the_spheres_of_its_plants() {
        let mut planner = Planner::new();
        planner.set_kits(&kits());
        for step in 0..12 {
            plan(&mut planner, 2, step as f32 * 0.55);
        }
        let mut held = 0;
        for (key, cell) in &planner.cells {
            for p in &cell.plants {
                let d = (0..3).map(|k| (p.centre[k] - cell.centre[k]).powi(2)).sum::<f32>().sqrt();
                assert!(d + p.radius <= cell.radius + 0.001, "cell {key:?}: {d} + {} > {}", p.radius, cell.radius);
                held += 1;
            }
        }
        assert!(held > 1000, "{held}");
    }

    /// Small light boxes with their edges among the cells, a camera that turns
    /// by large steps, a far cascade redrawn one frame in six.
    #[test]
    fn cells_without_shadows_leave_the_lists_unchanged() {
        let (mut fast, mut slow) = (Planner::new(), Planner::new());
        fast.set_kits(&kits());
        slow.set_kits(&kits());
        slow.every_cell = true;
        let (mut a, mut b) = (Plan::default(), Plan::default());
        let projection = perspective_reversed(1.0, 2.16, 0.15, 6000.0);
        let ground = W.height(0.0, 0.0);
        let sun = crate::game::sun();
        let (mut near_listed, mut far_listed) = (0, 0);
        for n in 0..120u32 {
            let (yaw, x) = (n as f32 * 2.3, (n / 8) as f32 * 3.7);
            let eye = [x, ground + 2.2, 0.0];
            let vp = mul(&projection, &look_at(eye, [x + yaw.sin() * 10.0, ground + 1.2, -yaw.cos() * 10.0]));
            let light = |half: f32| {
                let at = [x + sun[0] * 400.0, ground + sun[1] * 400.0, sun[2] * 400.0];
                mul(&orthographic(half, 1.0, 900.0), &look_at(at, [x, ground, 0.0]))
            };
            let half = 6.0 + (n % 11) as f32 * 4.0;
            for (planner, plan) in [(&mut fast, &mut a), (&mut slow, &mut b)] {
                planner.plan(&W, plan, 2, eye, &vp, &light(half), &light(half * 4.0), &light(half * 0.5), n % 6 == 0);
            }
            assert_eq!(format!("{:?}{:?}{:?}{:?}", a.instances, a.props, a.near_shadow, a.far_shadow),
                format!("{:?}{:?}{:?}{:?}", b.instances, b.props, b.near_shadow, b.far_shadow), "frame {n}");
            assert_eq!(a.shadow_triangles, b.shadow_triangles, "frame {n}");
            near_listed += a.near_shadow.len();
            far_listed += a.far_shadow.len();
        }
        assert!(near_listed > 0 && far_listed > 0, "{near_listed} {far_listed}");
    }

    #[test]
    fn tiers_are_met_in_every_direction() {
        // The renderer meshes every node it is given, which publishes its real
        // box: measure that state, not one left behind by other tests.
        let mut scout = Planner::new();
        for tier in 0..3 {
            for yaw in [0.0f32, 1.6, 3.1, 4.7] {
                for n in plan(&mut scout, tier, yaw).nodes {
                    meadow::node_mesh(&W, n.x, n.z, n.size);
                }
            }
        }
        let mut p = Planner::new();
        // Real sowing counts, as the renderer reports them.
        for g in plan(&mut p, 2, 0.0).grass {
            let n = meadow::blades(&W, g.cx, g.cz, g.level).len() as u32;
            p.record_sown(g.cx, g.cz, g.level, n);
        }
        for tier in 0..3 {
            for yaw in [0.0f32, 1.6, 3.1, 4.7] {
                // The budget of a tier once reached, not of the way there
                // (`a_change_of_tier_never_steps_the_grass`).
                p.cut_to(tier);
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
                // Hand-over bands of 10 % each side draw both levels: about 3 % more
                // on the worst view than with 5 %.
                let slack = if tier == 0 { 155 } else { 140 };
                assert!(total < TIERS[tier as usize] * slack / 100, "{total}");
                if yaw == 0.0 {
                    assert!(total > TIERS[tier as usize] * 80 / 100, "{total}");
                }
            }
        }
    }

    /// Standing on the trail and in the glade of the west wood, every tier
    /// stays within the same slack as at the start.
    #[test]
    fn the_west_wood_stays_within_the_budget() {
        for (x, z) in [(-66.0f32, 8.0f32), (-90.0, -2.0), (-108.0, 20.0)] {
            let ground = W.height(x, z);
            let light = |half: f32| {
                let sun = crate::game::sun();
                let at = [x + sun[0] * 400.0, ground + sun[1] * 400.0, z + sun[2] * 400.0];
                mul(&orthographic(half, 1.0, 900.0), &look_at(at, [x, ground, z]))
            };
            let mut p = Planner::new();
            p.set_kits(&kits());
            for tier in 0..3u32 {
                for yaw in [0.0f32, 1.6, 3.1, 4.7] {
                    let eye = [x - yaw.sin() * 5.0, ground + 2.2, z + yaw.cos() * 5.0];
                    let vp = mul(&perspective_reversed(0.9, 2.16, 0.2, 5000.0), &look_at(eye, [x, ground + 1.2, z]));
                    let mut out = Plan::default();
                    p.cut_to(tier);
                    p.plan(&W, &mut out, tier, eye, &vp, &light(30.0), &light(180.0), &light(30.0), true);
                    let total = out.triangles + out.shadow_triangles;
                    println!("WOOD ({x},{z}) tier {tier} yaw {yaw}: {total}");
                    // Tier 0 (a panel choice) is printed only: over at these places
                    // without the wood too.
                    assert!(tier == 0 || total < TIERS[tier as usize] * 140 / 100, "{total}");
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

    /// One kit per class with the triangle counts of the real ones.
    pub(super) fn kits() -> Vec<Kit> {
        let row = |class, meshes, impostor, triangles: [u32; 3], distances: [f32; 2], far, height, radius| Kit {
            reach: radius,
            low: [-radius, 0.0, -radius],
            high: [radius, height, radius],
            class, meshes, impostor, triangles, vertices: triangles.map(|t| t * 17 / 10), distances, far, height, radius };
        use crate::world::nature::*;
        vec![
            row(BROAD, 2, 1, [13_500, 3_300, 0], [18.0, 55.0], 0.0, 10.0, 4.9),
            row(CONIFER, 2, 1, [11_000, 3_200, 0], [18.0, 55.0], 0.0, 8.0, 2.4),
            row(SMALL_TREE, 2, 1, [12_000, 3_200, 0], [18.0, 55.0], 0.0, 4.5, 2.1),
            row(SHRUB, 2, 1, [3_200, 800, 0], [10.0, 30.0], 0.0, 1.5, 0.8),
            row(FLOWERS, 2, 0, [1_500, 300, 0], [10.0, 10.0], 45.0, 0.15, 0.1),
            row(ROCK, 3, 0, [3_500, 800, 160], [15.0, 45.0], 260.0, 1.2, 1.3),
            row(TUFT, 2, 0, [600, 200, 0], [9.0, 9.0], 40.0, 0.2, 0.15),
            row(PLANT, 2, 0, [1_200, 300, 0], [10.0, 10.0], 45.0, 0.3, 0.25),
            row(MOSS, 2, 0, [900, 200, 0], [5.0, 5.0], 16.0, 0.05, 0.07),
            row(PEBBLE, 2, 0, [220, 48, 0], [7.0, 7.0], 30.0, 0.05, 0.07),
            row(LOG, 3, 0, [4_000, 900, 200], [14.0, 40.0], 180.0, 0.5, 1.2),
            row(TWIGS, 3, 0, [3_500, 900, 160], [14.0, 40.0], 180.0, 0.2, 0.6),
            row(LITTER, 2, 0, [330, 55, 0], [8.0, 8.0], 28.0, 0.05, 0.5),
            row(SEEDLING, 2, 1, [2_500, 650, 0], [10.0, 30.0], 0.0, 0.5, 0.25),
        ]
    }

    /// The solid plant pipeline relies on this bit: unset only when every
    /// instance of the draw covers all of its pixels.
    #[test]
    fn plant_draws_say_when_they_need_the_dither() {
        let mut planner = Planner::new();
        let (mut whole, mut fading) = (0, 0);
        for yaw in 0..8 {
            let out = plan(&mut planner, 2, yaw as f32 * 0.8);
            for d in out.props.iter().filter(|d| d.species < SPECIES) {
                let items = &out.instances[d.first as usize..(d.first + d.count) as usize];
                let needs = items.iter().any(|p| p.info[2] < 1.0);
                assert_eq!(d.lod & 4 != 0, needs, "species {} level {}", d.species, d.lod & 3);
                *(if needs { &mut fading } else { &mut whole }) += 1;
            }
            assert!(out.near_shadow.iter().chain(&out.far_shadow).all(|d| d.species >= SPECIES || d.lod < 4));
        }
        assert!(whole > 0 && fading > 0, "{whole} whole, {fading} fading");
    }

    /// Prints what the solid plant pipeline takes (`--ignored --nocapture`).
    #[test]
    #[ignore]
    fn count_solid_plant_draws() {
        let holes: Vec<bool> = (0..SPECIES * flora::LODS)
            .map(|i| flora::mesh(i / flora::LODS, i % flora::LODS).vertices.iter().any(|v| v.extra[3] > 127))
            .collect();
        for scanned in [false, true] {
            let mut planner = Planner::new();
            if scanned {
                planner.set_kits(&kits());
            }
            // Draws and triangles: solid, cut by a hole, cut by the dither.
            let mut sum = [[0u64; 2]; 3];
            let mut species = std::collections::BTreeMap::new();
            for yaw in 0..8 {
                let out = plan(&mut planner, 2, yaw as f32 * 0.8);
                for d in out.props.iter().filter(|d| d.species < SPECIES) {
                    let i = (d.species * flora::LODS + (d.lod & 3)) as usize;
                    let kind = if holes[i] { 1 } else if d.lod & 4 != 0 { 2 } else { 0 };
                    let triangles = u64::from(planner.species[d.species as usize].triangles[(d.lod & 3) as usize] * d.count);
                    sum[kind][0] += 1;
                    sum[kind][1] += triangles;
                    species.entry(d.species).or_insert([0u64; 3])[kind] += triangles;
                }
            }
            println!("SOLID scanned={scanned} [draws, tris] solid/holes/dither {sum:?} by species {species:?}");
        }
    }

    #[test]
    fn nothing_is_drawn_from_the_reach_on() {
        let mut planner = Planner::new();
        planner.set_kits(&kits());
        for species in 0..planner.species.len() as u32 {
            for (k, scan) in [(1.0, 1.0), (0.75, 0.6)] {
                let limits = planner.limits(species, k, scan);
                let reach = Planner::reach(limits);
                for soft in [0.7, 0.85] {
                    assert_eq!(Planner::levels(limits, reach, soft), [None, None], "species {species}");
                    assert!(reach == 0.0 || Planner::levels(limits, reach * 0.999, soft) != [None, None], "species {species}");
                }
            }
        }
    }

    #[test]
    fn small_things_shrink_away_instead_of_dithering() {
        let p = Prop { rows: [[2.0, 0.0, 0.0, 5.0], [0.0, 2.0, 0.0, 1.0], [0.0, 0.0, 2.0, 7.0]], info: [0.0; 4] };
        let gone = leaving(p, 0.25, true);
        assert_eq!((gone.rows[1], gone.info[2]), ([0.0, 0.5, 0.0, 1.0], 1.0));
        // The hand-over between two levels and the trees keep their dither.
        assert_eq!((leaving(p, -0.25, true).info[2], leaving(p, 0.25, false).info[2]), (-0.25, 0.25));
        assert_eq!(leaving(p, 0.25, false).rows, p.rows);
    }

    #[test]
    fn scanned_nature_replaces_the_plants_within_its_budget() {
        let mut planner = Planner::new();
        planner.set_kits(&kits());
        let mut out = Plan::default();
        let eye = [-12.0, 4.0, -24.0];
        let vp = crate::math::mul(
            &crate::math::perspective_reversed(1.0, 2.16, 0.15, 6000.0),
            &crate::math::look_at(eye, [-12.0, 3.0, -60.0]),
        );
        let light = |half: f32| {
            let sun = crate::game::sun();
            let at = [sun[0] * 400.0 - 12.0, sun[1] * 400.0, sun[2] * 400.0 - 24.0];
            crate::math::mul(&crate::math::orthographic(half, 1.0, 900.0), &crate::math::look_at(at, [-12.0, 0.0, -24.0]))
        };
        let near = light(30.0);
        for _ in 0..900 {
            planner.plan(&W, &mut out, 1, eye, &vp, &near, &light(180.0), &near, true);
        }
        let scanned = |d: &PropDraw| d.species >= SPECIES;
        assert!(out.props.iter().any(scanned));
        assert!(out.props.iter().any(|d| d.species >= SPECIES + nature::TUFT), "details near the walker");
        // The far cascade keeps the cheap procedural meshes.
        assert!(out.far_shadow.iter().all(|d| d.species < SPECIES));
        // Every level drawn exists for its kit (the impostor after the meshes).
        for d in out.props.iter().filter(|d| scanned(d)) {
            let kit = kits()[(d.species - SPECIES) as usize];
            assert!(kit.class != nature::ROCK || d.lod & 3 < 3, "far rocks take the light mesh");
            assert!(d.lod & 3 < kit.meshes + kit.impostor);
        }
        assert!(planner.nature_triangles <= NATURE_HIGH || planner.nature_k <= 0.6,
            "{} at {}", planner.nature_triangles, planner.nature_k);
        println!("scanned triangles {} at distance factor {}", planner.nature_triangles, planner.nature_k);
        let mut by_class = std::collections::BTreeMap::new();
        for d in out.props.iter().filter(|d| scanned(d)) {
            let class = kits()[(d.species - SPECIES) as usize].class;
            let t = by_class.entry((class, d.lod)).or_insert((0, 0));
            t.0 += d.count;
            t.1 += planner.species[d.species as usize].triangles[(d.lod & 3) as usize] * d.count;
        }
        println!("scanned by (class, lod): (instances, triangles) {by_class:?}");
        // The kit replaces vertices: never more than without it, neither in
        // view nor (within a fifth) in the shadow maps.
        let (with, cast) = (out.green_vertices, out.shadow_triangles);
        planner.set_nature(false);
        planner.plan(&W, &mut out, 1, eye, &vp, &near, &light(180.0), &near, true);
        println!("scanned green vertices: {with} with, {} without", out.green_vertices);
        assert!(with <= out.green_vertices + out.green_vertices / 33, "{with} > {}", out.green_vertices);
        println!("scanned shadow triangles: {cast} with, {} without", out.shadow_triangles);
        assert!(cast <= out.shadow_triangles * 6 / 5, "{cast} > {}", out.shadow_triangles);
        planner.plan(&W, &mut out, 1, eye, &vp, &near, &light(180.0), &near, true);
        assert!(out.props.iter().all(|d| d.species < SPECIES));
    }
}
