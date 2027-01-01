//! Procedural meshes of the plants and stones: trees with real leaves, so that
//! no cut-out texture is needed. Deterministic. Counter-clockwise winding is
//! not guaranteed: foliage is drawn without face culling.

use super::noise::{hash2, noise};

/// 32 bytes, read as is by the vertex shader.
#[repr(C)]
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Vertex {
    pub position: [f32; 3],
    pub normal: [f32; 3],
    /// sRGB colour, alpha unused.
    pub color: [u8; 4],
    /// wind weight, translucency, ambient occlusion, unused.
    pub extra: [u8; 4],
}

#[derive(Default)]
pub struct Mesh {
    pub vertices: Vec<Vertex>,
    pub indices: Vec<u32>,
    /// Triangles as modelled, before those without area are left out: what the
    /// budgets count, so that they choose the same distances.
    pub modelled: u32,
}

struct Rng(u32);

impl Rng {
    fn next(&mut self) -> f32 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 17;
        self.0 ^= self.0 << 5;
        (self.0 >> 8) as f32 / 16_777_216.0
    }
    fn signed(&mut self) -> f32 {
        self.next() * 2.0 - 1.0
    }
    fn direction(&mut self) -> V {
        loop {
            let v = [self.signed(), self.signed(), self.signed()];
            let l = dot(v, v);
            if l > 0.05 && l <= 1.0 {
                return scale(v, 1.0 / l.sqrt());
            }
        }
    }
}

type V = [f32; 3];

fn add(a: V, b: V) -> V {
    [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
}
fn sub(a: V, b: V) -> V {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
fn scale(a: V, s: f32) -> V {
    [a[0] * s, a[1] * s, a[2] * s]
}
fn dot(a: V, b: V) -> f32 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
fn cross(a: V, b: V) -> V {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}
fn norm(a: V) -> V {
    let l = dot(a, a).sqrt().max(1e-6);
    scale(a, 1.0 / l)
}
fn b(v: f32) -> u8 {
    (v.clamp(0.0, 1.0) * 255.0) as u8
}

impl Mesh {
    /// Leaves out the triangles with two corners that no shader can tell apart
    /// (the poles of a lump): no area, so no pixel and no shadow. O(triangles),
    /// once per mesh (docs/tech/optim-decor-026.md).
    fn drop_flat(&mut self) {
        self.modelled = self.indices.len() as u32 / 3;
        let v = &self.vertices;
        let same = |a: u32, b: u32| {
            let (a, b) = (&v[a as usize], &v[b as usize]);
            (a.position, a.normal, a.color, a.extra) == (b.position, b.normal, b.color, b.extra)
        };
        let drawn = self.indices.chunks_exact(3).filter(|t| !(same(t[0], t[1]) || same(t[1], t[2]) || same(t[0], t[2])));
        self.indices = drawn.flatten().copied().collect();
    }

    fn vertex(&mut self, position: V, normal: V, color: V, sway: f32, leaf: f32, ao: f32) -> u32 {
        self.vertices.push(Vertex {
            position,
            normal,
            color: [b(color[0]), b(color[1]), b(color[2]), 255],
            extra: [b(sway), b(leaf), b(ao), 0],
        });
        self.vertices.len() as u32 - 1
    }

    /// Tapered tube from `from` to `to`.
    fn limb(&mut self, from: V, to: V, r0: f32, r1: f32, sides: u32, color: V, sway: (f32, f32)) {
        let axis = norm(sub(to, from));
        let side = norm(cross(axis, if axis[1].abs() < 0.9 { [0.0, 1.0, 0.0] } else { [1.0, 0.0, 0.0] }));
        let other = cross(axis, side);
        let base = self.vertices.len() as u32;
        // Thick limbs get a ring per metre, so that shading does not jump where
        // two of them overlap.
        let length = dot(sub(to, from), sub(to, from)).sqrt();
        let parts = if sides >= 10 { (length.ceil() as u32).clamp(1, 10) } else { 1 };
        for k in 0..=parts {
            let t = k as f32 / parts as f32;
            let p = add(from, scale(sub(to, from), t));
            let (r, w) = (r0 + (r1 - r0) * t, sway.0 + (sway.1 - sway.0) * t);
            for s in 0..=sides {
                let a = s as f32 / sides as f32 * std::f32::consts::TAU;
                let n = add(scale(side, a.cos()), scale(other, a.sin()));
                // Bark ridges.
                let shade = 0.82 + 0.3 * noise((s % sides) as f32 * 1.7, p[1] * 0.9, 5).abs();
                self.vertex(add(p, scale(n, r)), n, scale(color, shade), w, 0.0, 0.55 + 0.4 * (p[1] / 3.0).min(1.0));
            }
        }
        for k in 0..parts {
            for s in 0..sides {
                let a = base + k * (sides + 1) + s;
                let c = a + sides + 1;
                self.indices.extend([a, a + 1, c, a + 1, c + 1, c]);
            }
        }
    }

    /// A leaf: a pointed quad of length `len` along `dir`.
    #[allow(clippy::too_many_arguments)]
    fn leaf(&mut self, at: V, dir: V, normal: V, len: f32, width: f32, color: V, sway: f32, ao: f32) {
        let side = norm(cross(dir, normal));
        let tip = add(at, scale(dir, len));
        let mid = add(at, scale(dir, len * 0.45));
        let n = norm(normal);
        let a = self.vertex(at, n, scale(color, 0.8), sway * 0.8, 1.0, ao);
        let l = self.vertex(add(mid, scale(side, width)), n, color, sway, 1.0, ao);
        let t = self.vertex(tip, n, scale(color, 1.15), sway, 1.0, ao);
        let r = self.vertex(add(mid, scale(side, -width)), n, color, sway, 1.0, ao);
        self.indices.extend([a, l, t, a, t, r]);
    }

    /// Cloud of leaves on an ellipsoid; normals point away from its centre so
    /// the crown is lit as one soft volume.
    #[allow(clippy::too_many_arguments)]
    fn crown(&mut self, rng: &mut Rng, center: V, radius: V, leaves: u32, len: f32, color: V, height: f32) {
        for _ in 0..leaves {
            let d = rng.direction();
            let depth = 0.55 + 0.45 * rng.next().sqrt();
            let p = add(center, [d[0] * radius[0] * depth, d[1] * radius[1] * depth, d[2] * radius[2] * depth]);
            let n = norm(add(d, [0.0, 0.35, 0.0]));
            let dir = norm(add(cross(n, rng.direction()), [0.0, -0.25, 0.0]));
            let leaf_n = norm(add(n, scale(rng.direction(), 0.45)));
            let tone = 0.82 + rng.next() * 0.36;
            let warm = rng.next() * 0.12;
            let c = [color[0] * tone + warm, color[1] * tone + warm * 0.5, color[2] * tone];
            let ao = (0.25 + 0.75 * depth * depth) * (0.7 + 0.3 * d[1].max(-0.5));
            self.leaf(p, dir, leaf_n, len * (0.7 + rng.next() * 0.6), len * 0.33, c, (p[1] / height).clamp(0.0, 1.0), ao);
        }
    }

    /// Low polygon lumpy ball, for stones and far crowns.
    #[allow(clippy::too_many_arguments)]
    fn lump(&mut self, center: V, radius: V, rings: u32, sectors: u32, rough: f32, color: V, leaf: f32, sway: f32, seed: u32) {
        let base = self.vertices.len() as u32;
        let at = |i: u32, j: u32| {
            let v = i as f32 / rings as f32 * std::f32::consts::PI;
            let u = (j % sectors) as f32 / sectors as f32 * std::f32::consts::TAU;
            let d = [v.sin() * u.cos(), v.cos(), v.sin() * u.sin()];
            let k = 1.0 + rough * noise(d[0] * 2.3 + d[1], d[2] * 2.3 - d[1] * 1.7, seed)
                + rough * 0.5 * noise(d[0] * 5.1 - d[2], d[1] * 5.1 + d[2], seed ^ 9);
            add(center, [d[0] * radius[0] * k, d[1] * radius[1] * k, d[2] * radius[2] * k])
        };
        for i in 0..=rings {
            for j in 0..=sectors {
                let p = at(i, j);
                let jj = j % sectors;
                let du = sub(at(i, jj + 1), at(i, jj + sectors - 1));
                let dv = sub(at((i + 1).min(rings), jj), at(i.saturating_sub(1), jj));
                let mut n = norm(cross(du, dv));
                let out = sub(p, center);
                if i == 0 || i == rings {
                    n = norm(out);
                } else if dot(n, out) < 0.0 {
                    n = scale(n, -1.0);
                }
                let tone = 0.85 + 0.3 * noise(p[0] * 3.0 + p[1], p[2] * 3.0, seed ^ 3).abs();
                let ao = 0.45 + 0.55 * (i as f32 / rings as f32 * -1.0 + 1.0).powf(0.5);
                let v = self.vertex(p, n, scale(color, tone), sway, leaf, ao);
                // Marks a leafy ball: the shader frays its outline.
                self.vertices[v as usize].extra[3] = if leaf > 0.5 { 255 } else { 0 };
            }
        }
        for i in 0..rings {
            for j in 0..sectors {
                let a = base + i * (sectors + 1) + j;
                let c = a + sectors + 1;
                self.indices.extend([a, a + 1, c, a + 1, c + 1, c]);
            }
        }
    }
}

const BARK: V = [0.33, 0.23, 0.16];

/// Height, spread, leaf colour, bark and trunk radius of a broad-leaved tree.
fn shape(species: u32) -> (f32, f32, V, V, f32) {
    match species {
        2 => (8.0, 2.0, [0.55, 0.63, 0.22], [0.78, 0.75, 0.68], 0.17),
        3 => (21.0, 8.5, [0.36, 0.52, 0.18], [0.36, 0.25, 0.18], 1.25),
        _ => (7.5, 2.8, [0.30, 0.49, 0.16], BARK, 0.3),
    }
}

/// Middle of the limb that carries the leaf cluster at `c`.
fn elbow(fork: V, c: V) -> V {
    [c[0] * 0.45 + fork[0] * 0.55, (c[1] + fork[1]) * 0.5 + 0.3, c[2] * 0.45 + fork[2] * 0.55]
}

/// Broad-leaved tree (species 0), birch (2) or the great tree (3).
fn broadleaf(species: u32, lod: u32, limbs: &mut Vec<(V, V, f32)>) -> Mesh {
    let mut m = Mesh::default();
    let mut rng = Rng(hash2(species as i32, 3, 0x51) | 1);
    let great = species == 3;
    let (height, spread, leaf_color, bark, trunk) = shape(species);
    let sides = match lod {
        0 => {
            if great {
                18
            } else {
                10
            }
        }
        1 => 6,
        _ => 4,
    };
    let fork = [rng.signed() * 0.25, height * 0.48, rng.signed() * 0.25];
    if lod < 3 {
        m.limb([0.0, 0.0, 0.0], fork, trunk, trunk * 0.62, sides, bark, (0.0, 0.08));
        // Flared foot and roots running into the ground.
        m.limb([0.0, -0.3, 0.0], [0.0, trunk * 1.6, 0.0], trunk * 1.45, trunk * 0.78, sides, bark, (0.0, 0.0));
        let roots = if great { 9 } else { 4 };
        for k in 0..roots {
            let a = k as f32 / roots as f32 * std::f32::consts::TAU + rng.signed() * 0.35;
            let reach = trunk * (2.2 + rng.next() * 1.3);
            let start = [a.cos() * trunk * 0.6, trunk * 0.9, a.sin() * trunk * 0.6];
            let knee = [a.cos() * reach * 0.6, trunk * 0.2, a.sin() * reach * 0.6];
            let end = [a.cos() * reach, -trunk * 0.35, a.sin() * reach];
            m.limb(start, knee, trunk * 0.48, trunk * 0.26, 6, bark, (0.0, 0.0));
            m.limb(knee, end, trunk * 0.26, trunk * 0.05, 5, bark, (0.0, 0.0));
        }
    } else {
        m.limb([0.0, 0.0, 0.0], fork, trunk, trunk * 0.6, 3, bark, (0.0, 0.0));
    }
    let clusters = if great { 17 } else { 7 };
    let mut centers = Vec::new();
    for k in 0..clusters {
        let a = k as f32 * 2.4 + rng.next() * 0.6;
        let r = if k == 0 { 0.0 } else { spread * (0.45 + 0.55 * rng.next()) };
        let y = if k == 0 { height * 0.93 } else { height * (0.55 + 0.33 * rng.next()) };
        centers.push([a.cos() * r, y, a.sin() * r]);
    }
    for &c in &centers {
        if lod < 2 {
            let elbow = elbow(fork, c);
            limbs.push((fork, elbow, trunk * 0.27));
            m.limb(fork, elbow, trunk * 0.42, trunk * 0.27, sides.min(8), bark, (0.08, 0.2));
            m.limb(elbow, c, trunk * 0.27, 0.03, 5, bark, (0.2, 0.5));
        }
        let rad = spread * if great { 0.42 } else { 0.56 };
        let radius = [rad, rad * 0.75, rad];
        match lod {
            0 => m.crown(&mut rng, c, radius, if great { 1500 } else { 520 }, if great { 0.42 } else { 0.24 }, leaf_color, height),
            1 => m.crown(&mut rng, c, radius, if great { 330 } else { 120 }, if great { 0.95 } else { 0.55 }, leaf_color, height),
            2 => {
                m.lump(c, scale(radius, 0.64), 4, 6, 0.22, scale(leaf_color, 0.8), 1.0, 0.6, k_seed(c));
                m.crown(&mut rng, c, radius, if great { 70 } else { 22 }, if great { 2.0 } else { 1.1 }, leaf_color, height);
            }
            _ => {}
        }
    }
    if lod >= 3 {
        let c = [0.0, height * 0.72, 0.0];
        m.lump(c, [spread * 1.15, height * 0.3, spread * 1.15], 3, 6, 0.32, scale(leaf_color, 0.95), 1.0, 0.5, 11);
    }
    m
}

fn k_seed(c: V) -> u32 {
    (c[0].abs() * 100.0 + c[2].abs() * 37.0) as u32
}

/// Conifer: whorls of drooping needle sprays.
fn conifer(lod: u32) -> Mesh {
    let mut m = Mesh::default();
    let mut rng = Rng(0x9d2c);
    let height = 10.0;
    let green = [0.16, 0.34, 0.22];
    m.limb([0.0, -0.3, 0.0], [0.0, height * 0.9, 0.0], 0.28, 0.04, if lod == 0 { 9 } else { 4 }, BARK, (0.0, 0.3));
    if lod >= 2 {
        let sides = if lod == 2 { 9 } else { 5 };
        let whorls: &[(f32, f32, f32)] = if lod == 2 {
            &[(1.4, 2.3, 3.4), (3.0, 2.0, 3.2), (4.6, 1.65, 3.0), (6.1, 1.25, 2.8), (7.5, 0.85, 2.5)]
        } else {
            &[(1.4, 2.4, 4.4), (4.0, 1.8, 4.0), (6.6, 1.1, 3.4)]
        };
        for &(y, r, h) in whorls {
            let first = m.vertices.len();
            m.limb([0.0, y, 0.0], [0.0, y + h, 0.0], r, 0.02, sides, green, (0.2, 0.6));
            for v in &mut m.vertices[first..] {
                v.extra[1] = 255;
                v.extra[3] = 255;
            }
        }
        return m;
    }
    let (tiers, sprays, needles) = if lod == 0 { (17, 9, 16) } else { (10, 6, 4) };
    for t in 0..tiers {
        let f = t as f32 / tiers as f32;
        let y = 1.3 + f * (height - 1.6);
        let r = 2.4 * (1.0 - f) + 0.35;
        for s in 0..sprays {
            let a = s as f32 / sprays as f32 * std::f32::consts::TAU + t as f32 * 0.8 + rng.signed() * 0.25;
            let out = [a.cos(), 0.0, a.sin()];
            let reach = r * (0.8 + rng.next() * 0.35);
            let root = [0.0, y + rng.signed() * 0.15, 0.0];
            let side = [-out[2], 0.0, out[0]];
            for n in 0..needles {
                let g = (n as f32 + 0.5) / needles as f32;
                let p = add(add(root, scale(out, reach * g * 0.8)), [0.0, -0.45 * g * g * reach, 0.0]);
                let sign = if n % 2 == 0 { 1.0 } else { -1.0 };
                let dir = norm(add(add(out, scale(side, sign * 0.75)), [0.0, -0.35, 0.0]));
                let len = if lod == 0 { 0.55 } else { 1.15 } * (1.15 - g * 0.5) * (0.5 + r * 0.3);
                let tone = 0.75 + rng.next() * 0.4 + g * 0.15;
                let normal = norm(add(out, [0.0, 0.9, 0.0]));
                m.leaf(p, dir, normal, len, len * 0.27, scale(green, tone), f * 0.8 + 0.1, 0.35 + 0.65 * g);
            }
        }
    }
    let tip = [0.0, height - 0.6, 0.0];
    m.crown(&mut rng, tip, [0.3, 0.9, 0.3], 40, 0.35, green, height);
    m
}

fn rock(lod: u32) -> Mesh {
    let mut m = Mesh::default();
    let (rings, sectors) = match lod {
        0 => (16, 22),
        1 => (5, 8),
        _ => (3, 5),
    };
    m.lump([0.0, 0.35, 0.0], [1.0, 0.72, 0.9], rings, sectors, 0.34, [0.55, 0.52, 0.54], 0.0, 0.0, 77);
    m
}

fn flower(kind: u32) -> Mesh {
    let mut m = Mesh::default();
    let mut rng = Rng(hash2(kind as i32, 9, 0x33) | 1);
    let petal = [[0.97, 0.95, 0.88], [1.0, 0.80, 0.16], [0.66, 0.48, 0.90], [0.96, 0.45, 0.38]][kind as usize % 4];
    let stem = [0.33, 0.50, 0.17];
    for k in 0..3 {
        let a = k as f32 * 2.2;
        let r = if k == 0 { 0.0 } else { 0.09 + rng.next() * 0.07 };
        let h = 0.36 + rng.next() * 0.2;
        let foot = [a.cos() * r * 0.3, 0.0, a.sin() * r * 0.3];
        let head = [a.cos() * r, h, a.sin() * r];
        m.limb(foot, head, 0.008, 0.005, 3, stem, (0.0, 0.8));
        let petals = if kind % 4 == 2 { 6 } else { 9 };
        for p in 0..petals {
            let t = p as f32 / petals as f32 * std::f32::consts::TAU;
            let lift = if kind % 4 == 3 { 0.75 } else { 0.18 };
            let dir = norm([t.cos(), lift, t.sin()]);
            m.leaf(head, dir, [-dir[0] * lift, 1.0, -dir[2] * lift], 0.062, 0.019, petal, 0.8, 1.0);
        }
        let heart = if kind % 4 == 1 { [0.75, 0.45, 0.05] } else { [0.98, 0.72, 0.1] };
        m.lump(add(head, [0.0, 0.006, 0.0]), [0.017, 0.012, 0.017], 3, 5, 0.0, heart, 0.0, 0.8, 1);
        m.leaf(add(foot, [0.0, 0.05, 0.0]), norm([a.sin(), 0.5, a.cos()]), [0.0, 1.0, 0.0], 0.14, 0.025, stem, 0.2, 0.7);
    }
    m
}

fn bush(lod: u32) -> Mesh {
    let mut m = Mesh::default();
    let mut rng = Rng(0x77e1);
    let color = [0.25, 0.43, 0.15];
    for k in 0..4 {
        let a = k as f32 * 1.9;
        let c = [a.cos() * 0.35 * k.min(1) as f32, 0.35 + rng.next() * 0.2, a.sin() * 0.35 * k.min(1) as f32];
        let (n, len) = if lod == 0 { (150, 0.13) } else { (22, 0.34) };
        m.crown(&mut rng, c, [0.42, 0.36, 0.42], n, len, color, 1.0);
    }
    m
}

fn reed() -> Mesh {
    let mut m = Mesh::default();
    let mut rng = Rng(0x1f3);
    for k in 0..11 {
        let a = k as f32 * 2.3;
        let r = rng.next() * 0.25;
        let foot = [a.cos() * r, 0.0, a.sin() * r];
        let lean = [a.cos() * 0.18, 1.0, a.sin() * 0.18];
        let h = 0.7 + rng.next() * 0.8;
        m.leaf(foot, norm(lean), [a.sin(), 0.2, -a.cos()], h, 0.02, [0.45, 0.52, 0.22], 0.9, 0.8);
        if k % 3 == 0 {
            let top = add(foot, scale(norm(lean), h * 0.9));
            m.limb(foot, top, 0.009, 0.007, 3, [0.5, 0.5, 0.25], (0.0, 0.9));
            m.limb(top, add(top, scale(norm(lean), 0.17)), 0.028, 0.022, 5, [0.36, 0.20, 0.09], (0.9, 1.0));
        }
    }
    m
}

/// The first half of every main limb of a broad-leaved tree, from the fork:
/// start, end, radius at the end, as in its finest mesh. Allocates.
pub fn limbs(species: u32) -> Vec<(V, V, f32)> {
    let mut out = Vec::new();
    if matches!(species, 0 | 2 | 3) {
        broadleaf(species, 1, &mut out);
    }
    out
}

/// Number of detail levels a species has a mesh for.
pub const LODS: u32 = 4;

/// Mesh of one species (see `meadow`: 0-2 trees, 3 great tree, 4 rock, 5-8
/// flowers, 9 bush, 10 reed) at one level of detail (0 finest).
pub fn mesh(species: u32, lod: u32) -> Mesh {
    let mut m = match species {
        1 => conifer(lod),
        0 | 2 | 3 => broadleaf(species, lod, &mut Vec::new()),
        4 => rock(lod.min(2)),
        5..=8 => flower(species - 5),
        9 => bush(lod.min(1)),
        _ => reed(),
    };
    m.drop_flat();
    m
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_mesh_is_valid_and_coarser_with_distance() {
        for species in 0..11 {
            let mut last = usize::MAX;
            for lod in 0..LODS {
                let m = mesh(species, lod);
                assert!(!m.indices.is_empty() && m.indices.len().is_multiple_of(3), "{species} {lod}");
                assert!(m.indices.iter().all(|&i| (i as usize) < m.vertices.len()));
                assert!(m.vertices.iter().all(|v| v.position.iter().chain(&v.normal).all(|f| f.is_finite())));
                assert!(m.indices.len() <= last);
                last = m.indices.len();
            }
        }
    }

    #[test]
    fn only_triangles_without_area_are_left_out() {
        for species in 0..11 {
            for lod in 0..LODS {
                let m = mesh(species, lod);
                assert!(m.indices.len() / 3 <= m.modelled as usize);
                for t in m.indices.chunks(3) {
                    let p = |i: usize| m.vertices[t[i] as usize].position;
                    assert!(p(0) != p(1) || m.vertices[t[0] as usize].normal != m.vertices[t[1] as usize].normal);
                }
            }
        }
    }

    #[test]
    fn triangle_budgets() {
        let t = |s, l| mesh(s, l).indices.len() / 3;
        let v: Vec<Vec<usize>> = (0..11).map(|s| (0..4).map(|l| t(s, l)).collect()).collect();
        println!("{v:?}");
        assert!(t(0, 0) < 12_000 && t(0, 1) < 2500 && t(0, 2) < 800 && t(0, 3) < 100);
        assert!(t(1, 0) < 8000 && t(1, 2) < 120);
        assert!(t(3, 0) < 70_000);
        assert!(t(5, 0) < 200);
    }
}
