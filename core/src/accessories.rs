//! What each villager wears (`village-pomplis.json`, `accessoire`): small rigid
//! meshes in the model frame (Z up, face on -Y), built once at loading. The
//! shader bends them with the body; nothing is computed per frame.

use std::f32::consts::{PI, TAU};

use crate::villagers::COUNT;

/// 20 bytes, `PompliAccessory` of Scene.metal. Colour: square root of the linear
/// albedo (as the strands), alpha the gloss.
#[repr(C)]
#[derive(Clone, Copy)]
pub struct Vertex {
    pub position: [f32; 3],
    pub normal: [i8; 4],
    pub color: [u8; 4],
}

type V = [f32; 3];

fn add(a: V, b: V) -> V {
    [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
}
fn sub(a: V, b: V) -> V {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
fn mul(a: V, k: f32) -> V {
    [a[0] * k, a[1] * k, a[2] * k]
}
fn unit(a: V) -> V {
    mul(a, (a[0] * a[0] + a[1] * a[1] + a[2] * a[2]).sqrt().max(1e-9).recip())
}
/// Two unit vectors square to `d` and to each other.
fn frame(d: V) -> (V, V) {
    let h = if d[2].abs() < 0.9 { [0.0, 0.0, 1.0] } else { [1.0, 0.0, 0.0] };
    let u = unit([h[1] * d[2] - h[2] * d[1], h[2] * d[0] - h[0] * d[2], h[0] * d[1] - h[1] * d[0]]);
    (u, [d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0]])
}

struct Mesh(Vec<Vertex>);

impl Mesh {
    fn vertex(&mut self, p: V, n: V, srgb: u32) {
        let n = unit(n).map(|x| (x * 127.0) as i8);
        // sRGB to the square root of linear: close to `c^1.1`.
        let c = [16, 8, 0].map(|s| ((((srgb >> s) & 255) as f32 / 255.0).powf(1.1) * 255.0).round() as u8);
        self.0.push(Vertex { position: p, normal: [n[0], n[1], n[2], 0], color: [c[0], c[1], c[2], 0] });
    }

    /// A grid of `nu` by `nv` quads of the surface `at(u, v) -> (point, normal)`.
    fn grid(&mut self, nu: usize, nv: usize, srgb: impl Fn(usize, usize) -> u32, at: impl Fn(f32, f32) -> (V, V)) {
        for j in 0..nv {
            for i in 0..nu {
                for (a, b) in [(0, 0), (1, 0), (1, 1), (0, 0), (1, 1), (0, 1)] {
                    let (p, n) = at((i + a) as f32 / nu as f32, (j + b) as f32 / nv as f32);
                    self.vertex(p, n, srgb(i, j));
                }
            }
        }
    }

    /// Ellipsoid of half axes `r`, its third one along `axis`.
    fn ball(&mut self, c: V, r: V, axis: V, srgb: u32) {
        let w = unit(axis);
        let (u, v) = frame(w);
        self.grid(10, 6, |_, _| srgb, |s, t| {
            let (a, b) = (s * TAU, (t - 0.5) * PI);
            let q = [b.cos() * a.cos(), b.cos() * a.sin(), b.sin()];
            let p = add(add(mul(u, q[0] * r[0]), mul(v, q[1] * r[1])), mul(w, q[2] * r[2]));
            let n = add(add(mul(u, q[0] / r[0]), mul(v, q[1] / r[1])), mul(w, q[2] / r[2]));
            (add(c, p), n)
        });
    }

    /// Open cone frustum from `a` (radius `r0`) to `b` (radius `r1`).
    fn tube(&mut self, a: V, b: V, r0: f32, r1: f32, srgb: u32) {
        let d = sub(b, a);
        let length = (d[0] * d[0] + d[1] * d[1] + d[2] * d[2]).sqrt();
        let w = unit(d);
        let (u, v) = frame(w);
        self.grid(10, 1, |_, _| srgb, |s, t| {
            let out = add(mul(u, (s * TAU).cos()), mul(v, (s * TAU).sin()));
            (add(add(a, mul(d, t)), mul(out, r0 + (r1 - r0) * t)), add(out, mul(w, (r0 - r1) / length)))
        });
    }

    /// Elliptic ring of half axes `x` and `y` (vectors) round `c`, section `r`;
    /// `check`: every other segment and half of the section in this colour.
    fn ring(&mut self, c: V, x: V, y: V, r: f32, seg: usize, srgb: u32, check: u32) {
        let z = unit([x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]]);
        self.grid(seg, 6, |i, j| if (i + j / 3) % 2 == 0 { srgb } else { check }, |s, t| {
            let (a, b) = (s * TAU, t * TAU);
            let p = add(mul(x, a.cos()), mul(y, a.sin()));
            let out = unit(add(mul(unit(x), a.cos()), mul(unit(y), a.sin())));
            let n = add(mul(out, b.cos()), mul(z, b.sin()));
            (add(add(c, p), mul(n, r)), n)
        });
    }
}

fn wear(m: &mut Mesh, routine: &str) {
    const UP: V = [0.0, 0.0, 1.0];
    match routine {
        // Baker: a crooked white toque.
        "brioche" => {
            m.tube([0.035, 0.0, 0.468], [0.068, 0.0, 0.575], 0.078, 0.082, 0xf2ede4);
            m.ball([0.076, 0.0, 0.592], [0.112, 0.105, 0.055], [0.3, 0.0, 1.0], 0xfaf6ee);
        }
        // Fisher: a midnight blue bucket hat.
        "sillage" => {
            m.tube([0.0, 0.0, 0.432], [0.0, 0.0, 0.478], 0.205, 0.148, 0x2b3a70);
            m.tube([0.0, 0.0, 0.478], [0.0, 0.0, 0.548], 0.148, 0.108, 0x34467f);
            m.ball([0.0, 0.0, 0.548], [0.108, 0.108, 0.022], UP, 0x34467f);
        }
        // Lamplighter: a pointed nightcap, its tip bent, with a pompom.
        "falot" => {
            // One bending cone: points of a curve, radius falling to the tip.
            let at = |t: f32| [0.17 * t * t, 0.0, 0.448 + 0.36 * t - 0.19 * t * t];
            for k in 0..6 {
                let (a, b) = (k as f32 / 6.0, (k + 1) as f32 / 6.0);
                m.tube(at(a), at(b), 0.142 - 0.128 * a, 0.142 - 0.128 * b, 0x4a47a0);
            }
            m.ball([0.182, 0.0, 0.615], [0.04; 3], UP, 0xf6f1e6);
        }
        // Gardener: a two-leaf sprout.
        "mousse" => {
            m.tube([0.0, 0.0, 0.47], [0.0, 0.0, 0.59], 0.013, 0.01, 0x4f8a2e);
            for side in [-1.0, 1.0] {
                m.ball([side * 0.058, 0.0, 0.605], [0.036, 0.009, 0.072], [side, 0.0, 0.45], 0x5fae35);
            }
        }
        // Postman: a leather satchel on his side, a letter showing, its strap.
        "pli" => {
            m.ball([0.237, -0.04, 0.15], [0.085, 0.04, 0.068], UP, 0x8a5a32);
            m.ball([0.255, -0.045, 0.172], [0.072, 0.034, 0.03], UP, 0x6e4526);
            m.grid(1, 1, |_, _| 0xf7f3e8, |u, v| ([0.2 + 0.095 * u, -0.078, 0.19 + 0.062 * v + 0.012 * u], [0.0, -1.0, 0.0]));
            m.ball([0.248, -0.081, 0.232], [0.011, 0.005, 0.011], UP, 0xc23a2e);
            m.ring([0.0, 0.0, 0.162], [0.214, 0.0, -0.07], [0.0, 0.19, 0.0], 0.011, 32, 0x6e4526, 0x6e4526);
        }
        // Sweeper: a checked scarf knotted in front.
        "brosse" => {
            m.ring([0.0, 0.0, 0.158], [0.206, 0.0, 0.0], [0.0, 0.176, 0.0], 0.023, 32, 0xc23a2e, 0xf0e2c8);
            m.ball([0.0, -0.198, 0.152], [0.036, 0.028, 0.03], UP, 0xc23a2e);
            for side in [-1.0, 1.0] {
                m.tube([side * 0.012, -0.2, 0.14], [side * 0.058, -0.198, 0.062], 0.014, 0.03, 0xc23a2e);
            }
        }
        // Washer: a giant wooden clothes peg in her fur.
        "clapotis" => {
            for side in [-1.0, 1.0] {
                m.tube([0.085 + side * 0.012, 0.0, 0.43], [0.14 - side * 0.02, 0.0, 0.615], 0.034, 0.016, 0xe6bc74);
            }
            m.ring([0.113, 0.0, 0.525], [0.042, 0.0, 0.012], [0.0, 0.04, 0.0], 0.009, 16, 0xb8bec8, 0xb8bec8);
        }
        // Miller: an ear of wheat on the side of his head.
        "farine" => {
            m.tube([0.13, -0.05, 0.41], [0.205, -0.07, 0.545], 0.008, 0.006, 0xc99a2e);
            for k in 0..4 {
                let t = 0.018 * k as f32;
                for side in [-1.0, 1.0] {
                    let c = [0.208 + t * 0.55 + side * 0.017, -0.07, 0.548 + t];
                    m.ball(c, [0.015, 0.015, 0.027], [0.5 + side * 0.5, 0.0, 1.0], 0xe8b93c);
                }
            }
            m.ball([0.255, -0.07, 0.63], [0.013, 0.013, 0.03], [0.55, 0.0, 1.0], 0xe8b93c);
        }
        // Clockmaker: big round golden glasses.
        "tictac" => {
            for side in [-1.0, 1.0] {
                m.ring([side * 0.062, -0.196, 0.286], [0.044, 0.0, 0.0], [0.0, 0.0, 0.044], 0.008, 20, 0xe0ac3a, 0xe0ac3a);
                m.tube([side * 0.106, -0.196, 0.29], [side * 0.19, -0.075, 0.285], 0.006, 0.006, 0xe0ac3a);
            }
            m.tube([-0.018, -0.198, 0.294], [0.018, -0.198, 0.294], 0.006, 0.006, 0xe0ac3a);
        }
        _ => unreachable!("routine without accessory"),
    }
}

/// All the vertices (triangle list) and, per villager, `[first, count]`.
pub fn build() -> (Vec<Vertex>, [[u32; 2]; COUNT]) {
    let mut m = Mesh(Vec::new());
    let ranges = std::array::from_fn(|i| {
        let first = m.0.len();
        wear(&mut m, crate::villagers::VILLAGERS[i].routine);
        [first as u32, (m.0.len() - first) as u32]
    });
    (m.0, ranges)
}
