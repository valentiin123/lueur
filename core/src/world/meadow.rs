//! World data for the Metal engine: grass blades per cell, terrain node
//! selection and prop placement. Pure and deterministic, so any thread may
//! call it and a cell that is dropped comes back identical.

use std::collections::HashMap;
use std::sync::{LazyLock, Mutex};

use super::noise::{hash2, noise, noise4, smoothstep};
use super::scatter::{self, Kind, STRIDE};
use super::terrain::{GREAT_TREE, World};

/// Side of a grass cell, metres.
pub const CELL: f32 = 8.0;
/// Densest sowing, blades per square metre (level 0 cells).
pub const MAX_DENSITY: f32 = 190.0;
/// Grass stops here, metres from the player.
pub const GRASS_RADIUS: f32 = 88.0;

/// One blade, 20 bytes, read as is by the vertex shader.
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Blade {
    pub position: [f32; 3],
    /// yaw, height, width, then the kind in the low 3 bits (0 blade, 1 seed
    /// stalk, 2 broad leaf, 3 broken blade, 4 lying straw, 5 low rosette) and
    /// the curve of the clump in the 5 others.
    pub shape: [u8; 4],
    /// dryness, forest shade, tint, sway phase.
    pub tone: [u8; 4],
}

/// How many blades a cell holds, by sowing level (0 near, 2 far).
pub fn capacity(level: u32) -> u32 {
    let full = (CELL * CELL * MAX_DENSITY) as u32;
    match level {
        0 => full,
        1 => full / 2,
        _ => full / 5,
    }
}

/// Sowing level wanted for a cell whose centre is `distance` metres away.
pub fn level_for(distance: f32) -> u32 {
    if distance < 26.0 {
        0
    } else if distance < 48.0 {
        1
    } else {
        2
    }
}

#[inline]
fn byte(v: f32) -> u8 {
    (v.clamp(0.0, 1.0) * 255.0) as u8
}

/// Side of a tuft, metres.
const TUFT: f32 = 0.42;

/// Side of the lattice the clumps are scattered on, metres.
const CLUMP: f32 = 1.9;

/// What the blades of one clump share.
#[derive(Clone, Copy)]
struct Clump {
    at: (f32, f32),
    tall: f32,
    tone: f32,
    dry: f32,
    yaw: f32,
    curve: u8,
}

/// The clumps that can reach a grass cell: one jittered point per lattice
/// square (Voronoi), in world coordinates so that they cross cell borders.
struct Clumps {
    first: (i32, i32),
    all: [Clump; Self::SIDE * Self::SIDE],
}

impl Clumps {
    const SIDE: usize = (CELL / CLUMP) as usize + 6;

    fn new(x0: f32, z0: f32, seed: u32) -> Self {
        let first = ((x0 / CLUMP).floor() as i32 - 2, (z0 / CLUMP).floor() as i32 - 2);
        let all = std::array::from_fn(|k| {
            let (i, j) = (first.0 + (k % Self::SIDE) as i32, first.1 + (k / Self::SIDE) as i32);
            let (a, b) = (hash2(i, j, seed ^ 39), hash2(i, j, seed ^ 40));
            let unit = |h: u32, shift: u32| (h >> shift & 255) as f32 / 255.0;
            Clump {
                at: ((i as f32 + unit(a, 0)) * CLUMP, (j as f32 + unit(a, 8)) * CLUMP),
                tall: 0.72 + 0.56 * unit(a, 16),
                tone: (unit(a, 24) - 0.5) * 0.5,
                dry: (unit(b, 0) - 0.5) * 0.3,
                yaw: unit(b, 8),
                curve: (b >> 16 & 31) as u8,
            }
        });
        Self { first, all }
    }

    /// Index of the clump whose point is nearest to (`x`, `z`), among the 9 around.
    fn nearest(&self, x: f32, z: f32) -> u8 {
        let i = ((x / CLUMP).floor() as i32 - self.first.0) as usize;
        let j = ((z / CLUMP).floor() as i32 - self.first.1) as usize;
        let mut best = (f32::MAX, 0);
        for row in j - 1..=j + 1 {
            for k in row * Self::SIDE + i - 1..=row * Self::SIDE + i + 1 {
                let c = &self.all[k];
                let d = (c.at.0 - x).powi(2) + (c.at.1 - z).powi(2);
                if d < best.0 {
                    best = (d, k as u8);
                }
            }
        }
        best.1
    }
}

/// Blades of cell (`cx`, `cz`). The order is a low-discrepancy sequence: any
/// prefix covers the cell evenly, so the renderer thins grass by drawing
/// fewer of them, and a near cell starts with exactly the far one.
pub fn blades(world: &World, cx: i32, cz: i32, level: u32) -> Vec<Blade> {
    blades_from(world, cx, cz, level, 0)
}

/// The blades of `blades(level)` from candidate `from` on. With `from` the
/// capacity of a coarser level, that level followed by this result is the whole
/// sowing: a skipped candidate only advances the generator (two xorshifts).
pub fn blades_from(world: &World, cx: i32, cz: i32, level: u32, from: u32) -> Vec<Blade> {
    let count = capacity(level);
    let (x0, z0) = (cx as f32 * CELL, cz as f32 * CELL);
    const N: usize = 9; // height lattice, one point per metre
    let mut lattice = [0.0_f32; N * N];
    let step = CELL / (N - 1) as f32;
    for (k, h) in lattice.iter_mut().enumerate() {
        *h = world.height(x0 + (k % N) as f32 * step, z0 + (k / N) as f32 * step);
    }
    let village = crate::village::site().filter(|v| v.outside(x0 + CELL * 0.5, z0 + CELL * 0.5) < CELL);
    if lattice.iter().all(|&h| h < 0.1) || lattice.iter().all(|&h| h > 125.0) {
        return Vec::new();
    }
    let mid = world.cover(x0 + CELL * 0.5, z0 + CELL * 0.5, lattice[N * N / 2]);
    // Dryness as the ground has it, from the corners: continuous across cells.
    let corner = [0, 1, 2, 3].map(|k| {
        let (i, j) = (k % 2, k / 2);
        let h = lattice[j * (N - 1) * N + i * (N - 1)];
        world.cover(x0 + i as f32 * CELL, z0 + j as f32 * CELL, h).dry
    });
    let clumps = Clumps::new(x0, z0, world.seed);
    // A whole tuft belongs to one clump: searched once, at its first blade.
    const TUFTS: usize = (CELL / TUFT) as usize + 2;
    let first_tuft = ((x0 / TUFT).floor(), (z0 / TUFT).floor());
    let mut clump_of = [u8::MAX; TUFTS * TUFTS];
    let seed = hash2(cx, cz, world.seed ^ 0x6a09_e667);
    let start = (seed & 0xffff) as f64 / 65536.0;
    let mut out = Vec::with_capacity(count.saturating_sub(from) as usize);
    let mut rng = seed | 1;
    let mut next = move || {
        rng ^= rng << 13;
        rng ^= rng >> 17;
        rng ^= rng << 5;
        rng
    };
    for i in 0..count {
        let r = next();
        let s = next();
        if i < from {
            continue;
        }
        // R2 sequence plus a little jitter.
        let u = (start + i as f64 * 0.754_877_666_246_692_8).fract() as f32;
        let v = (start + i as f64 * 0.569_840_290_998_053_3).fract() as f32;
        let jitter = |b: u32| ((b & 255) as f32 / 255.0 - 0.5) * 0.09;
        let lx = (u * CELL + jitter(r)).clamp(0.0, CELL - 0.001);
        let lz = (v * CELL + jitter(r >> 8)).clamp(0.0, CELL - 0.001);
        // Tufts: blades gather around jittered centres and lean outwards.
        let (tx0, tz0) = (((x0 + lx) / TUFT).floor(), ((z0 + lz) / TUFT).floor());
        let h2 = hash2(tx0 as i32, tz0 as i32, world.seed ^ 35);
        let centre_x = (tx0 + 0.2 + 0.6 * (h2 & 255) as f32 / 255.0) * TUFT - x0;
        let centre_z = (tz0 + 0.2 + 0.6 * (h2 >> 8 & 255) as f32 / 255.0) * TUFT - z0;
        let pull = 0.45 * (h2 >> 16 & 255) as f32 / 255.0;
        let lx = (lx + (centre_x - lx) * pull).clamp(0.0, CELL - 0.001);
        let lz = (lz + (centre_z - lz) * pull).clamp(0.0, CELL - 0.001);
        let outward = (lz - centre_z).atan2(lx - centre_x) / std::f32::consts::TAU;
        let yaw = (outward + ((s >> 24) as f32 / 255.0 - 0.5) * 0.45).rem_euclid(1.0);
        let tuft_tall = 0.8 + (h2 >> 24) as f32 / 255.0 * 0.45;
        let (fx, fz) = (lx / step, lz / step);
        let (ix, iz) = (fx as usize, fz as usize);
        let (ix, iz) = (ix.min(N - 2), iz.min(N - 2));
        let (tx, tz) = (fx - ix as f32, fz - iz as f32);
        let at = |i: usize, j: usize| lattice[j * N + i];
        let (h00, h10, h01, h11) = (at(ix, iz), at(ix + 1, iz), at(ix, iz + 1), at(ix + 1, iz + 1));
        let h = (h00 * (1.0 - tx) + h10 * tx) * (1.0 - tz) + (h01 * (1.0 - tx) + h11 * tx) * tz;
        // Some stretches of bank are green down to the water, others are bare.
        let lush = noise((x0 + lx) / 5.5, (z0 + lz) / 5.5, world.seed ^ 36) > 0.05;
        if !(if lush { 0.07 } else { 0.34 }..=118.0).contains(&h) {
            continue;
        }
        let slope = (h10 - h00).abs().max((h01 - h00).abs()) / step;
        if slope > 0.9 {
            continue;
        }
        let (x, z) = (x0 + lx, z0 + lz);
        if village.is_some_and(|v| v.bare(x, z)) {
            continue;
        }
        // Inside the village, grass grows from the ground it brought with it.
        let h = village.and_then(|v| v.surface(x, z)).unwrap_or(h);
        // The four noises of one blade at once (SIMD).
        let [patch, tuft, dryness, stalk_zone] = noise4(
            [x / 4.3, x / 0.9, x / 13.0, x / 9.0],
            [z / 4.3, z / 0.9, z / 13.0, z / 9.0],
            [world.seed ^ 31, world.seed ^ 33, world.seed ^ 32, world.seed ^ 34],
        );
        if mid.forest * 0.45 > (r >> 16 & 255) as f32 / 255.0 {
            continue;
        }
        let slot = &mut clump_of[(tz0 - first_tuft.1) as usize * TUFTS + (tx0 - first_tuft.0) as usize];
        if *slot == u8::MAX {
            *slot = clumps.nearest((tx0 + 0.5) * TUFT, (tz0 + 0.5) * TUFT);
        }
        let clump = clumps.all[usize::from(*slot)];
        let (u, v) = (lx / CELL, lz / CELL);
        let ground = (corner[0] * (1.0 - u) + corner[1] * u) * (1.0 - v) + (corner[2] * (1.0 - u) + corner[3] * u) * v;
        let dry = (ground * 0.8 + dryness * 0.3 + clump.dry).clamp(0.0, 1.0);
        // A third of the way round to the direction of the clump.
        let turn = clump.yaw - yaw + 1.5;
        let yaw = yaw + (turn - turn.floor() - 0.5) * 0.35;
        let yaw = yaw - yaw.floor();
        let shore = if lush { 0.75 + 0.6 * (1.0 - smoothstep(0.1, 0.9, h)) } else { smoothstep(0.3, 1.0, h) };
        let high = 1.0 - smoothstep(85.0, 118.0, h) * 0.6;
        // Height in units of 1 m: mostly 0.2 to 0.6, clumped.
        let tall = (0.30 + patch * 0.17 + tuft * 0.11 + (s & 255) as f32 / 255.0 * 0.17).max(0.07) * shore * high * tuft_tall;
        // Inside the village the lawn is kept short.
        let inner = village.map_or(0.0, |v| smoothstep(0.0, 9.0, v.depth(x, z) + noise(x / 6.0, z / 6.0, world.seed ^ 38) * 5.0));
        let tall = tall * (1.0 - 0.5 * inner) * clump.tall;
        let pick = (s >> 8 & 1023) as f32 / 1023.0;
        let kind = if pick < 0.035 && stalk_zone > 0.05 {
            1
        } else if pick > 0.91 {
            2
        } else if pick > 0.85 && inner <= 0.3 {
            3
        } else if pick > 0.82 && inner <= 0.3 {
            4
        } else if pick > 0.79 {
            5
        } else {
            0
        };
        let kind = if kind == 2 && inner > 0.3 { 0 } else { kind };
        let tall = match kind {
            1 => tall * 1.55 + 0.12,
            2 => tall * 0.55,
            5 => tall * 0.45,
            _ => tall,
        };
        out.push(Blade {
            position: [x, h - 0.02, z],
            shape: [byte(yaw), byte(tall / 1.2), (s >> 18) as u8, kind | clump.curve << 3],
            tone: [byte(dry), byte(mid.forest), byte(patch * 0.35 + 0.5 + tuft * 0.25 + clump.tone), (r >> 24) as u8],
        });
    }
    out
}

/// One terrain square: corner, side in metres, quads per side.
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Node {
    pub x: f32,
    pub z: f32,
    pub size: f32,
    pub quads: u32,
}

const ROOT: f32 = 1024.0;
const LEAF: f32 = 32.0;

fn split(node: (f32, f32, f32), px: f32, pz: f32, out: &mut Vec<Node>) {
    let (x, z, size) = node;
    let dx = (x - px).max(px - (x + size)).max(0.0);
    let dz = (z - pz).max(pz - (z + size)).max(0.0);
    if size > LEAF && dx.hypot(dz) < size * 0.9 {
        let h = size * 0.5;
        for (i, j) in [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (1.0, 1.0)] {
            split((x + i * h, z + j * h, h), px, pz, out);
        }
    } else {
        out.push(Node {
            x,
            z,
            size,
            quads: 32,
        });
    }
}

/// Every leaf the quadtree can hold for a player within `reach` metres of
/// (`px`, `pz`): a superset, whatever the way taken.
pub(crate) fn terrain_nodes_near(px: f32, pz: f32, reach: f32, f: &mut impl FnMut(f32, f32, f32)) {
    // The 4 x 4 roots are centred on the nearest root corner.
    let first = |p: f32| (p / ROOT + 0.5).floor() as i32 - 2;
    for j in first(pz - reach)..first(pz + reach) + 4 {
        for i in first(px - reach)..first(px + reach) + 4 {
            walk((i as f32 * ROOT, j as f32 * ROOT, ROOT), px, pz, reach, f);
        }
    }
}

fn walk(node: (f32, f32, f32), px: f32, pz: f32, reach: f32, f: &mut impl FnMut(f32, f32, f32)) {
    let (x, z, size) = node;
    let dx = (x - px).max(px - (x + size)).max(0.0);
    let dz = (z - pz).max(pz - (z + size)).max(0.0);
    let d = dx.hypot(dz);
    if size <= LEAF || d + reach >= size * 0.9 {
        f(x, z, size);
    }
    if size > LEAF && d - reach < size * 0.9 {
        let h = size * 0.5;
        for (i, j) in [(0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (1.0, 1.0)] {
            walk((x + i * h, z + j * h, h), px, pz, reach, f);
        }
    }
}

/// Quadtree covering about 3 km around the player: 1 m quads underfoot,
/// coarser with distance.
pub fn terrain_nodes(px: f32, pz: f32) -> Vec<Node> {
    let mut out = Vec::new();
    terrain_nodes_into(px, pz, &mut out);
    out
}

/// `terrain_nodes` into a list kept from one frame to the next.
pub fn terrain_nodes_into(px: f32, pz: f32, out: &mut Vec<Node>) {
    let (cx, cz) = ((px / ROOT).floor() as i32, (pz / ROOT).floor() as i32);
    for j in -2..=1 {
        for i in -2..=1 {
            // Centre the 4 x 4 roots on the nearest root corner.
            let ox = if px / ROOT - cx as f32 > 0.5 { 1 } else { 0 };
            let oz = if pz / ROOT - cz as f32 > 0.5 { 1 } else { 0 };
            split(((cx + i + ox) as f32 * ROOT, (cz + j + oz) as f32 * ROOT, ROOT), px, pz, out);
        }
    }
}

/// Terrain vertex, 32 bytes, read as is by the vertex shader.
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Ground {
    pub position: [f32; 3],
    /// Normal, signed normalised.
    pub normal: [i8; 4],
    /// forest, dry, sand, snow.
    pub cover: [u8; 4],
    /// The same three on the grid twice as coarse: the vertex shader goes
    /// there before the parent node takes over.
    pub coarse_height: f32,
    pub coarse_normal: [i8; 4],
    pub coarse_cover: [u8; 4],
}

pub const NODE_QUADS: usize = 32;
const SIDE: usize = NODE_QUADS + 1;
/// Width, in quads, of the bands the grid is drawn in.
const BAND: usize = 6;
/// Grid plus four skirt edges.
pub const NODE_VERTICES: usize = SIDE * SIDE + 4 * SIDE;

/// Indices shared by every node.
pub fn node_indices() -> Vec<u16> {
    let mut out = Vec::new();
    // Narrow bands, not whole rows: the row above is still in the GPU's vertex
    // reuse cache, so most vertices are shaded once instead of twice.
    for x in (0..NODE_QUADS).step_by(BAND) {
        for j in 0..NODE_QUADS {
            for i in x..(x + BAND).min(NODE_QUADS) {
                let a = (j * SIDE + i) as u16;
                let b = a + SIDE as u16;
                out.extend([a, b, a + 1, a + 1, b, b + 1]);
            }
        }
    }
    for edge in 0..4 {
        let base = (SIDE * SIDE + edge * SIDE) as u16;
        for k in 0..NODE_QUADS {
            let (a, b) = (edge_vertex(edge, k) as u16, edge_vertex(edge, k + 1) as u16);
            let (c, d) = (base + k as u16, base + k as u16 + 1);
            out.extend([a, b, c, b, d, c]);
        }
    }
    out
}

/// Height above the water plane (y = 0) past which the ground surely hides it.
const DRY: f32 = 0.05;

/// The quads of the grid where the water plane can show, in the order and with
/// the corners of `node_indices`. A quad is left out when its four corners stand
/// above the water at both ends of the morph: the ground drawn there is then
/// between any eye above it and the water. Returns the number of indices; `None`
/// if `out` is too short.
pub fn water_indices(grid: &[u16], mesh: &[Ground], out: &mut [u16]) -> Option<usize> {
    let mut n = 0;
    for quad in grid[..NODE_QUADS * NODE_QUADS * 6].chunks_exact(6) {
        let wet = quad.iter().any(|&v| {
            let g = &mesh[usize::from(v)];
            g.position[1].min(g.coarse_height) <= DRY
        });
        if wet {
            out.get_mut(n..n + 6)?.copy_from_slice(quad);
            n += 6;
        }
    }
    Some(n)
}

fn edge_vertex(edge: usize, k: usize) -> usize {
    match edge {
        0 => k,
        1 => NODE_QUADS * SIDE + k,
        2 => k * SIDE,
        _ => k * SIDE + NODE_QUADS,
    }
}

/// Lowest and highest ground of every node meshed so far, by corner, side and
/// seed: the planner drops from the view the nodes whose real box is outside.
static NODE_BOUNDS: LazyLock<Mutex<HashMap<[u32; 4], (f32, f32)>>> = LazyLock::new(Default::default);

fn bounds_key(world: &World, x0: f32, z0: f32, size: f32) -> [u32; 4] {
    [x0.to_bits(), z0.to_bits(), size.to_bits(), world.seed]
}

/// Lowest and highest ground of a node, once `node_mesh` has built it.
pub fn node_bounds(world: &World, node: &Node) -> Option<(f32, f32)> {
    NODE_BOUNDS.lock().ok()?.get(&bounds_key(world, node.x, node.z, node.size)).copied()
}

/// The engine has this node: its box may now drop it from the view.
pub(crate) fn publish_bounds(world: &World, x0: f32, z0: f32, size: f32, low: f32, high: f32) {
    if let Ok(mut all) = NODE_BOUNDS.lock() {
        all.insert(bounds_key(world, x0, z0, size), (low, high));
    }
}

/// Vertices of one node in world coordinates, and its lowest and highest ground.
pub fn node_mesh(world: &World, x0: f32, z0: f32, size: f32) -> (Vec<Ground>, f32, f32) {
    let (out, low, high) = node_vertices(world, x0, z0, size);
    publish_bounds(world, x0, z0, size, low, high);
    (out, low, high)
}

/// As `node_mesh`, without telling the planner: for meshes made ahead.
pub(crate) fn node_vertices(world: &World, x0: f32, z0: f32, size: f32) -> (Vec<Ground>, f32, f32) {
    let step = size / NODE_QUADS as f32;
    // Two samples around the node, for the normals of the coarse grid.
    let m = SIDE + 4;
    let mut heights = vec![0.0_f32; m * m];
    for (k, h) in heights.iter_mut().enumerate() {
        *h = world.height(x0 + ((k % m) as f32 - 2.0) * step, z0 + ((k / m) as f32 - 2.0) * step);
    }
    let at = |i: usize, j: usize| heights[j * m + i];
    let unit = |n: [f32; 3]| {
        let l = (n[0] * n[0] + n[1] * n[1] + n[2] * n[2]).sqrt();
        n.map(|v| v / l)
    };
    let normal = |i: usize, j: usize, d: usize| {
        let (i, j) = (i + 2, j + 2);
        unit([at(i - d, j) - at(i + d, j), 2.0 * d as f32 * step, at(i, j - d) - at(i, j + d)])
    };
    let packed = |n: [f32; 3], w: i8| [(n[0] * 127.0) as i8, (n[1] * 127.0) as i8, (n[2] * 127.0) as i8, w];
    // `normal[3]`: the node side is 32 m << level (the vertex shader morphs by it).
    let level = (size / LEAF).log2().round() as i8;
    let (mut low, mut high) = (f32::MAX, f32::MIN);
    let mut out = Vec::with_capacity(NODE_VERTICES);
    for j in 0..SIDE {
        for i in 0..SIDE {
            let h = at(i + 2, j + 2);
            (low, high) = (low.min(h), high.max(h));
            let (x, z) = (x0 + i as f32 * step, z0 + j as f32 * step);
            let c = world.cover(x, z, h);
            let cover = [byte(c.forest), byte(c.dry), byte(c.sand), byte(c.snow)];
            out.push(Ground {
                position: [x, h, z],
                normal: packed(normal(i, j, 1), level),
                cover,
                coarse_height: h,
                coarse_normal: [0; 4],
                coarse_cover: cover,
            });
        }
    }
    // Where each vertex stands on the parent's triangles (same diagonal).
    for j in 0..SIDE {
        for i in 0..SIDE {
            let (a, b) = match (i % 2, j % 2) {
                (0, 0) => ((i, j), (i, j)),
                (1, 0) => ((i - 1, j), (i + 1, j)),
                (0, _) => ((i, j - 1), (i, j + 1)),
                _ => ((i - 1, j + 1), (i + 1, j - 1)),
            };
            let (na, nb) = (normal(a.0, a.1, 2), normal(b.0, b.1, 2));
            let (va, vb) = (out[a.1 * SIDE + a.0], out[b.1 * SIDE + b.0]);
            let v = &mut out[j * SIDE + i];
            v.coarse_height = (va.position[1] + vb.position[1]) * 0.5;
            v.coarse_normal = packed(unit(std::array::from_fn(|c| na[c] + nb[c])), 0);
            v.coarse_cover = std::array::from_fn(|c| ((u16::from(va.cover[c]) + u16::from(vb.cover[c])) / 2) as u8);
        }
    }
    let depth = (size * 0.03).max(0.5);
    for edge in 0..4 {
        for k in 0..SIDE {
            let mut v = out[edge_vertex(edge, k)];
            v.position[1] -= depth;
            v.coarse_height -= depth;
            out.push(v);
        }
    }
    (out, low, high)
}

/// Prop families placed by `scatter`.
pub const TREE_SPECIES: u32 = 3;
pub const GREAT: u32 = 3;
pub const ROCK: u32 = 4;
pub const FLOWER: u32 = 5; // 5..=8
pub const BUSH: u32 = 9;
pub const REED: u32 = 10;
pub const SPECIES: u32 = 11;

/// One placed object: a 3 x 4 row-major transform and its species.
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Prop {
    pub rows: [[f32; 4]; 3],
    /// species, random 0..1, forest shade, unused.
    pub info: [f32; 4],
}

fn convert(buffer: &[f32], species: u32, x0: f32, z0: f32, out: &mut Vec<Prop>) {
    for p in buffer.chunks_exact(STRIDE) {
        let mut rows = [[0.0; 4]; 3];
        for (r, row) in rows.iter_mut().enumerate() {
            row.copy_from_slice(&p[r * 4..r * 4 + 4]);
        }
        rows[0][3] += x0;
        rows[2][3] += z0;
        out.push(Prop {
            rows,
            info: [species as f32, p[16], p[13], 0.0],
        });
    }
}

/// Side of a prop cell of one layer: 0 trees and rocks, 1 small plants.
pub const PROP_CELL: [f32; 2] = [64.0, 16.0];

/// Props of one cell. Layer 0: trees, rocks, the great tree. Layer 1:
/// flowers, bushes, reeds.
pub fn props(world: &World, layer: u32, cx: i32, cz: i32) -> Vec<Prop> {
    let size = PROP_CELL[(layer as usize).min(1)];
    let (x0, z0) = (cx as f32 * size, cz as f32 * size);
    let mut out = Vec::new();
    if layer == 0 {
        for (s, b) in scatter::build(world, Kind::Trees, x0, z0, size).iter().enumerate() {
            convert(b, s as u32, x0, z0, &mut out);
        }
        for b in scatter::build(world, Kind::Rocks, x0, z0, size).iter() {
            convert(b, ROCK, x0, z0, &mut out);
        }
        let (gx, gz) = GREAT_TREE;
        if (x0..x0 + size).contains(&gx) && (z0..z0 + size).contains(&gz) {
            let y = world.height(gx, gz) - 0.3;
            out.push(Prop {
                rows: [[1.0, 0.0, 0.0, gx], [0.0, 1.0, 0.0, y], [0.0, 0.0, 1.0, gz]],
                info: [GREAT as f32, 0.5, 0.0, 0.0],
            });
        }
    } else {
        for (s, b) in scatter::build(world, Kind::Flowers, x0, z0, size).iter().enumerate() {
            convert(b, FLOWER + s as u32, x0, z0, &mut out);
        }
        for (s, b) in scatter::build(world, Kind::Undergrowth, x0, z0, size).iter().enumerate() {
            convert(b, if s == 2 { REED } else { BUSH }, x0, z0, &mut out);
        }
    }
    // Nothing scattered by the world grows through the village.
    if let Some(v) = crate::village::site() {
        // Wild flowers still come up wherever the village left soil.
        out.retain(|p| {
            let (x, z) = (p.rows[0][3], p.rows[2][3]);
            let flower = (FLOWER as f32..BUSH as f32).contains(&p.info[0]);
            (v.outside(x, z) > 2.5 || (flower && !v.bare(x, z))) && !(flower && crate::contact::on_path(x, z))
        });
        for p in &mut out {
            if let Some(y) = v.surface(p.rows[0][3], p.rows[2][3]) {
                p.rows[1][3] = y - 0.02;
            }
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    const W: World = World { seed: 7 };

    #[test]
    fn blades_are_deterministic_dense_and_dry() {
        let a = blades(&W, 0, 0, 0);
        assert_eq!(a, blades(&W, 0, 0, 0));
        assert!(a.len() > capacity(0) as usize * 9 / 10, "{}", a.len());
        for b in &a {
            assert!((0.0..CELL).contains(&b.position[0]) && b.position[1] > 0.2);
        }
        assert_eq!(std::mem::size_of::<Blade>(), 20);
    }

    #[test]
    fn a_far_cell_is_the_start_of_the_near_one() {
        let (near, far) = (blades(&W, -2, 1, 0), blades(&W, -2, 1, 2));
        assert!(!far.is_empty() && far.len() < near.len() / 4);
        assert_eq!(near[..far.len()], far[..]);
    }

    /// The engine lets the levels of a cell read one buffer.
    #[test]
    fn every_coarser_level_is_the_start_of_every_finer_one() {
        for (x, z) in [(0, 0), (-2, 1), (7, 7), (-5, 3), (12, -9), (3, -5)] {
            let levels = [0, 1, 2].map(|l| blades(&W, x, z, l));
            assert!(levels[0].starts_with(&levels[1]), "{x} {z}");
            assert!(levels[1].starts_with(&levels[2]), "{x} {z}");
        }
    }

    #[test]
    fn a_completed_coarser_level_is_the_whole_sowing() {
        for (x, z) in [(0, 0), (-2, 1), (7, 7), (-5, 3), (12, -9), (3, -5)] {
            for (have, want) in [(2, 1), (2, 0), (1, 0)] {
                let mut made = blades(&W, x, z, have);
                made.extend(blades_from(&W, x, z, want, capacity(have)));
                assert_eq!(made, blades(&W, x, z, want), "{x} {z} {have}->{want}");
            }
        }
    }

    #[test]
    fn a_prefix_covers_the_whole_cell() {
        let a = blades(&W, 0, 0, 0);
        let mut bins = [0u32; 16];
        for b in a.iter().take(640) {
            bins[(b.position[2] / 2.0) as usize * 4 + (b.position[0] / 2.0) as usize] += 1;
        }
        assert!(bins.iter().all(|&n| (25..=55).contains(&n)), "{bins:?}");
    }

    #[test]
    fn clumps_share_their_curve_and_new_shapes_stay_few() {
        let a = blades(&W, 0, 0, 0);
        let mut by_curve = [0u32; 32];
        let mut kinds = [0usize; 8];
        for b in &a {
            by_curve[usize::from(b.shape[3] >> 3)] += 1;
            kinds[usize::from(b.shape[3] & 7)] += 1;
        }
        // A clump holds hundreds of blades; a cell meets a few tens of clumps.
        assert!(by_curve.iter().filter(|&&n| n > 0).count() > 6, "{by_curve:?}");
        let new = kinds[3] + kinds[4] + kinds[5];
        assert!(kinds[6] + kinds[7] == 0 && new > a.len() / 20 && new < a.len() * 15 / 100, "{kinds:?}");
    }

    #[test]
    fn nothing_grows_in_the_lake() {
        assert!(blades(&W, 3, -6, 0).is_empty());
    }

    #[test]
    fn terrain_nodes_tile_the_square_without_overlap() {
        for (px, pz) in [(0.0, 0.0), (700.0, -900.0), (-20.0, 40.0)] {
            let nodes = terrain_nodes(px, pz);
            let area: f32 = nodes.iter().map(|n| n.size * n.size).sum();
            assert_eq!(area, 16.0 * ROOT * ROOT);
            let under = nodes
                .iter()
                .find(|n| (n.x..n.x + n.size).contains(&px) && (n.z..n.z + n.size).contains(&pz))
                .unwrap();
            assert_eq!(under.size, LEAF);
            assert!(nodes.len() < 220, "{}", nodes.len());
        }
    }

    #[test]
    fn node_meshes_join_and_indices_fit() {
        let (a, low, high) = node_mesh(&W, 0.0, 0.0, 32.0);
        let (b, ..) = node_mesh(&W, 32.0, 0.0, 32.0);
        assert_eq!(a.len(), NODE_VERTICES);
        assert!(low < high);
        assert_eq!(std::mem::size_of::<Ground>(), 32);
        for j in 0..SIDE {
            assert_eq!(a[j * SIDE + NODE_QUADS], b[j * SIDE]);
        }
        let i = node_indices();
        assert_eq!(i.len() as u32 / 3, crate::planner::NODE_TRIANGLES);
        assert!(i.iter().all(|&v| (v as usize) < NODE_VERTICES));
    }

    #[test]
    fn water_keeps_every_quad_that_reaches_it_in_order() {
        let grid = node_indices();
        let mut out = vec![0; NODE_QUADS * NODE_QUADS * 6];
        let (mut dry, mut wet) = (0, 0);
        for j in -4..4 {
            for i in -4..4 {
                let (mesh, ..) = node_vertices(&W, i as f32 * 32.0, j as f32 * 32.0, 32.0);
                let n = water_indices(&grid, &mesh, &mut out).unwrap();
                let mut kept = out[..n].chunks(6).peekable();
                for quad in grid[..out.len()].chunks(6) {
                    if kept.peek() == Some(&quad) {
                        kept.next();
                        wet += 1;
                        continue;
                    }
                    dry += 1;
                    for &v in quad {
                        let g = &mesh[usize::from(v)];
                        assert!(g.position[1] > 0.0 && g.coarse_height > 0.0);
                    }
                }
                assert!(kept.next().is_none());
                if n > 0 {
                    assert!(water_indices(&grid, &mesh, &mut out[..n - 6]).is_none());
                }
            }
        }
        assert!(dry > 0 && wet > 0, "{dry} {wet}");
    }

    #[test]
    fn node_grid_is_the_row_major_one_in_another_order() {
        let drawn = node_indices();
        let grid = NODE_QUADS * NODE_QUADS * 6;
        let triangles = |i: &[u16]| {
            let mut t: Vec<[u16; 3]> = i.chunks(3).map(|t| [t[0], t[1], t[2]]).collect();
            t.sort();
            t
        };
        let rows: Vec<u16> = (0..NODE_QUADS * NODE_QUADS)
            .flat_map(|q| {
                let a = (q / NODE_QUADS * SIDE + q % NODE_QUADS) as u16;
                let b = a + SIDE as u16;
                [a, b, a + 1, a + 1, b, b + 1]
            })
            .collect();
        assert_eq!(triangles(&drawn[..grid]), triangles(&rows));
        // Shaded vertices with a 16-entry first-in first-out reuse cache.
        let mut cache = std::collections::VecDeque::new();
        let mut shaded = 0;
        for &v in &drawn[..grid] {
            if !cache.contains(&v) {
                shaded += 1;
                cache.push_back(v);
                if cache.len() > 16 {
                    cache.pop_front();
                }
            }
        }
        assert!(shaded < SIDE * SIDE * 6 / 5, "{shaded}");
    }

    #[test]
    fn start_has_the_great_tree_flowers_and_forest() {
        let mut all = Vec::new();
        for j in -3..3 {
            for i in -3..3 {
                all.extend(props(&W, 0, i, j));
            }
        }
        assert_eq!(all.iter().filter(|p| p.info[0] == GREAT as f32).count(), 1);
        assert!(all.iter().filter(|p| p.info[0] < 3.0).count() > 30);
        let flowers: usize = (-4..4)
            .flat_map(|i| (-4..4).map(move |j| (i, j)))
            .map(|(i, j)| props(&W, 1, i, j).len())
            .sum();
        assert!(flowers > 100, "{flowers}");
    }
}
