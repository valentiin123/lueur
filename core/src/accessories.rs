//! What each villager wears (`village-pomplis.json`, `accessoire`): small rigid
//! meshes in the model frame (Z up, face on -Y), built once at loading. The
//! shader bends them with the body; nothing is computed per frame.

use std::collections::HashMap;
use std::f32::consts::{PI, TAU};

use crate::villagers::COUNT;

/// 20 bytes, `PompliAccessory` of Scene.metal. Colour: square root of the linear
/// albedo (as the strands), alpha its own light.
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

/// Half width and half depth of the rest skin by height (measured on `pompli.npom`).
const PROFILE: [[f32; 3]; 10] = [
    [0.06, 0.200, 0.159], [0.12, 0.202, 0.167], [0.18, 0.203, 0.164], [0.24, 0.200, 0.161], [0.30, 0.188, 0.154],
    [0.36, 0.168, 0.143], [0.40, 0.145, 0.126], [0.44, 0.112, 0.096], [0.46, 0.089, 0.074], [0.481, 0.02, 0.02],
];

/// Point `out` metres outside the skin at height `z`; angle 0 = front, +90 degrees = the +x side
/// (`skin` of `art/blender/village_pomplis.py`, the boards).
fn skin(degrees: f32, z: f32, out: f32) -> V {
    let i = PROFILE.iter().position(|p| p[0] >= z).unwrap_or(PROFILE.len() - 1).max(1);
    let (a, b) = (PROFILE[i - 1], PROFILE[i]);
    let t = ((z - a[0]) / (b[0] - a[0])).clamp(0.0, 1.0);
    let (hx, hy) = (a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t);
    let (s, c) = degrees.to_radians().sin_cos();
    let r = (s / hx).hypot(c / hy).recip() + out;
    [s * r, -c * r, z]
}

/// sRGB to the square root of linear (close to `c^1.1`); `light`: its own, for the whites.
fn colour(srgb: u32, light: f32) -> [u8; 4] {
    let c = [16, 8, 0].map(|s| ((((srgb >> s) & 255) as f32 / 255.0).powf(1.1) * 255.0).round() as u8);
    [c[0], c[1], c[2], (light * 255.0) as u8]
}

impl Mesh {
    fn vertex(&mut self, p: V, n: V, color: [u8; 4]) {
        let n = unit(n).map(|x| (x * 127.0) as i8);
        self.0.push(Vertex { position: p, normal: [n[0], n[1], n[2], 0], color });
    }

    /// A grid of `nu` by `nv` quads of the surface `at(i, j) -> (point, normal)`, corners counted in quads.
    fn grid(&mut self, nu: usize, nv: usize, color: impl Fn(usize, usize) -> [u8; 4], at: impl Fn(usize, usize) -> (V, V)) {
        for j in 0..nv {
            for i in 0..nu {
                for (a, b) in [(0, 0), (1, 0), (1, 1), (0, 0), (1, 1), (0, 1)] {
                    let (p, n) = at(i + a, j + b);
                    self.vertex(p, n, color(i, j));
                }
            }
        }
    }

    /// Rounded solid of half sizes `r` on the orthonormal `axes`; `power` 1 is an ellipsoid,
    /// smaller is closer to a box.
    fn solid(&mut self, c: V, r: V, axes: [V; 3], power: f32, color: [u8; 4]) {
        // As few quads as the size on screen needs.
        let (nu, nv) = if power < 0.7 { (12, 6) } else if r[0].max(r[1]).max(r[2]) < 0.035 { (8, 4) } else if r[0] > 0.1 { (12, 8) } else { (10, 6) };
        let bend = |x: f32, e: f32| if x.abs() < 1e-4 { 0.0 } else { x.signum() * x.abs().powf(e) };
        self.grid(nu, nv, |_, _| color, |i, j| {
            let (a, b) = ((i % nu) as f32 / nu as f32 * TAU, (j as f32 / nv as f32 - 0.5) * PI);
            let q = [b.cos() * a.cos(), b.cos() * a.sin(), b.sin()];
            let (mut p, mut n) = (c, [0.0; 3]);
            for k in 0..3 {
                p = add(p, mul(axes[k], bend(q[k], power) * r[k]));
                n = add(n, mul(axes[k], bend(q[k], 2.0 - power) / r[k]));
            }
            (p, n)
        });
    }

    /// Ellipsoid of half axes `r`, its third one along `axis`.
    fn ball(&mut self, c: V, r: V, axis: V, color: [u8; 4]) {
        let w = unit(axis);
        let (u, v) = frame(w);
        self.solid(c, r, [u, v, w], 1.0, color);
    }

    /// A tube along the smooth curve through `points`; `radii` (along `side`, across) at each
    /// point; `steps` pieces between two points.
    fn sweep(&mut self, points: &[V], radii: &[[f32; 2]], side: V, steps: usize, sides: usize, color: impl Fn(usize) -> [u8; 4]) {
        let last = points.len() - 1;
        let at = |j: usize| {
            let i = (j / steps).min(last - 1);
            let t = (j - i * steps) as f32 / steps as f32;
            let [a, b, c, d] = [i.saturating_sub(1), i, i + 1, (i + 2).min(last)].map(|k| points[k]);
            let (m0, m1) = (mul(sub(c, a), 0.5), mul(sub(d, b), 0.5));
            let (t2, t3) = (t * t, t * t * t);
            let p = add(
                add(mul(b, 2.0 * t3 - 3.0 * t2 + 1.0), mul(m0, t3 - 2.0 * t2 + t)),
                add(mul(c, 3.0 * t2 - 2.0 * t3), mul(m1, t3 - t2)),
            );
            let dp = add(
                add(mul(b, 6.0 * t2 - 6.0 * t), mul(m0, 3.0 * t2 - 4.0 * t + 1.0)),
                add(mul(c, 6.0 * t - 6.0 * t2), mul(m1, 3.0 * t2 - 2.0 * t)),
            );
            let r = [0, 1].map(|k| radii[i][k] + (radii[i + 1][k] - radii[i][k]) * t);
            (p, unit(dp), r)
        };
        self.grid(sides, last * steps, |_, j| color(j), |i, j| {
            let (p, d, r) = at(j);
            let along = side[0] * d[0] + side[1] * d[1] + side[2] * d[2];
            let u = unit(sub(side, mul(d, along)));
            let v = [d[1] * u[2] - d[2] * u[1], d[2] * u[0] - d[0] * u[2], d[0] * u[1] - d[1] * u[0]];
            let (s, c) = ((i % sides) as f32 / sides as f32 * TAU).sin_cos();
            (add(p, add(mul(u, c * r[0]), mul(v, s * r[1]))), add(mul(u, c / r[0]), mul(v, s / r[1])))
        });
    }

    fn tube(&mut self, points: &[V], r: &[f32], color: [u8; 4]) {
        let radii: Vec<[f32; 2]> = (0..points.len()).map(|i| [r[i.min(r.len() - 1)]; 2]).collect();
        let (side, _) = frame(unit(sub(points[points.len() - 1], points[0])));
        self.sweep(points, &radii, side, if points.len() > 2 { 3 } else { 1 }, 5, |_| color);
    }

    /// Elliptic ring of half axes `x` and `y` (vectors) round `c`, section `r`;
    /// `check`: every other segment and half of the section in this colour.
    fn ring(&mut self, c: V, x: V, y: V, r: f32, seg: usize, color: [u8; 4], check: [u8; 4]) {
        let z = unit([x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]]);
        self.grid(seg, 6, |i, j| if (i + j / 3) % 2 == 0 { color } else { check }, |i, j| {
            let (a, b) = ((i % seg) as f32 / seg as f32 * TAU, (j % 6) as f32 / 6.0 * TAU);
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
        // Baker: a crooked toque, its band sunk into the fur of her head, warm white.
        "brioche" => {
            let w = colour(0xfffdf6, 0.35);
            m.tube(&[[-0.014, -0.01, 0.434], [-0.026, -0.01, 0.512]], &[0.084, 0.088], w);
            m.ball([-0.030, -0.01, 0.530], [0.104, 0.098, 0.052], [-0.16, 0.0, 1.0], w);
            for [x, y, z] in [[-0.086, -0.02, 0.536], [0.026, -0.02, 0.542]] {
                m.ball([x, y, z], [0.046; 3], UP, w);
            }
        }
        // Fisher: a midnight blue bucket hat.
        "sillage" => {
            m.tube(&[[0.0, 0.0, 0.432], [0.0, 0.0, 0.478]], &[0.205, 0.148], colour(0x2b3a70, 0.0));
            m.tube(&[[0.0, 0.0, 0.478], [0.0, 0.0, 0.548]], &[0.148, 0.108], colour(0x34467f, 0.0));
            m.ball([0.0, 0.0, 0.548], [0.108, 0.108, 0.022], UP, colour(0x34467f, 0.0));
        }
        // Lamplighter: a pointed nightcap, its tip bent, with a pompom.
        "falot" => {
            // One bending cone: points of a curve, radius falling to the tip.
            let at = |t: f32| [0.17 * t * t, 0.0, 0.448 + 0.36 * t - 0.19 * t * t];
            let points: [V; 5] = std::array::from_fn(|k| at(k as f32 / 4.0));
            let radii: [[f32; 2]; 5] = std::array::from_fn(|k| [0.142 - 0.032 * k as f32; 2]);
            m.sweep(&points, &radii, [0.0, 1.0, 0.0], 3, 10, |_| colour(0x4a47a0, 0.0));
            m.ball([0.182, 0.0, 0.615], [0.04; 3], UP, colour(0xf6f1e6, 0.0));
        }
        // Gardener: a two-leaf sprout.
        "mousse" => {
            m.tube(&[[0.0, 0.0, 0.47], [0.0, 0.0, 0.59]], &[0.013, 0.01], colour(0x4f8a2e, 0.0));
            for side in [-1.0, 1.0] {
                m.ball([side * 0.058, 0.0, 0.605], [0.036, 0.009, 0.072], [side, 0.0, 0.45], colour(0x5fae35, 0.0));
            }
        }
        // Postman: a satchel on his front, clear of the arm, a sealed letter standing out; the
        // strap rests over his other shoulder and goes round under the near arm.
        "pli" => {
            let (leather, dark, paper) = (colour(0x8a5530, 0.0), colour(0x6e4222, 0.0), colour(0xfff6de, 0.15));
            let strap = [[34.0, 0.125], [-10.0, 0.180], [-50.0, 0.245], [-90.0, 0.292], [-135.0, 0.305], [-180.0, 0.270],
                [-225.0, 0.190], [-270.0, 0.085], [-300.0, 0.085], [-326.0, 0.125]]
            .map(|[a, z]| skin(a, z, if a > -90.0 { 0.030 } else if a > -250.0 { 0.010 } else { -0.002 }));
            m.sweep(&strap, &[[0.011, 0.007]; 10], UP, 3, 5, |_| dark);
            let (s, c) = 34.0f32.to_radians().sin_cos();
            let (u, f) = ([c, s, 0.0], [s, -c, 0.0]);
            let bag = skin(34.0, 0.092, 0.040);
            let at = |du: f32, df: f32, dz: f32| add(add(add(bag, mul(u, du)), mul(f, df)), [0.0, 0.0, dz]);
            m.solid(bag, [0.062, 0.030, 0.048], [u, f, UP], 0.4, leather);
            m.solid(at(0.0, 0.004, 0.062), [0.046, 0.007, 0.034], [u, f, UP], 0.15, paper);
            m.tube(&[at(-0.044, 0.012, 0.092), at(0.0, 0.014, 0.064)], &[0.0028], dark);
            m.tube(&[at(0.0, 0.014, 0.064), at(0.044, 0.012, 0.092)], &[0.0028], dark);
            m.ball(at(0.0, 0.015, 0.064), [0.011, 0.011, 0.006], f, colour(0xc22a3a, 0.0));
            m.solid(at(0.0, 0.030, 0.014), [0.064, 0.008, 0.028], [u, f, UP], 0.4, dark);
            m.ball(at(0.0, 0.040, 0.0), [0.011, 0.011, 0.006], f, colour(0xe3b04b, 0.0));
        }
        // Sweeper: a checked scarf knotted in front.
        "brosse" => {
            m.ring([0.0, 0.0, 0.158], [0.206, 0.0, 0.0], [0.0, 0.176, 0.0], 0.023, 32, colour(0xc23a2e, 0.0), colour(0xf0e2c8, 0.0));
            m.ball([0.0, -0.198, 0.152], [0.036, 0.028, 0.03], UP, colour(0xc23a2e, 0.0));
            for side in [-1.0, 1.0] {
                m.tube(&[[side * 0.012, -0.2, 0.14], [side * 0.058, -0.198, 0.062]], &[0.014, 0.03], colour(0xc23a2e, 0.0));
            }
        }
        // Washer: a giant wooden clothes peg, two flat jaws and the coil holding them,
        // its foot in the fur.
        "clapotis" => {
            let (s, c) = 0.42f32.sin_cos();
            let (axis, across, mid) = ([s, 0.0, c], [c, 0.0, -s], [0.108, -0.045, 0.523]);
            let at = |t: f32, x: f32| add(add(mid, mul(axis, t)), mul(across, x));
            let wood = colour(0xe8b672, 0.0);
            for side in [-1.0, 1.0] {
                let jaw = [at(-0.085, side * 0.014), at(-0.035, side * 0.024), at(0.0, side * 0.012), at(0.035, side * 0.024), at(0.108, side * 0.042)];
                m.sweep(&jaw, &[[0.015, 0.020], [0.022, 0.026], [0.010, 0.022], [0.021, 0.026], [0.016, 0.026]], across, 2, 8, |_| wood);
                m.solid(jaw[4], [0.016, 0.026, 0.008], [across, [0.0, 1.0, 0.0], axis], 0.5, wood);
            }
            let iron = colour(0x8d99ad, 0.0);
            for k in [-1.0, 0.0, 1.0] {
                m.ring(at(0.008 * k, 0.0), mul(across, 0.027), [0.0, 0.027, 0.0], 0.0048, 12, iron, iron);
            }
            m.tube(&[at(0.0, 0.027), at(0.075, 0.052)], &[0.0045], iron);
        }
        // Miller: an ear of wheat tucked on the side of his head, the stem lying on the fur.
        "farine" => {
            let straw = colour(0xc99a3a, 0.0);
            let stem = [skin(-62.0, 0.385, -0.008), skin(-74.0, 0.425, 0.022), [-0.170, -0.040, 0.490], [-0.208, -0.040, 0.560]];
            m.tube(&stem, &[0.007], straw);
            let (tip, d) = (stem[3], unit(sub(stem[3], stem[2])));
            let side = unit([-d[2], 0.0, d[0]]);
            let grain = colour(0xe8b54a, 0.0);
            for i in 0..5 {
                for k in [-1.0, 1.0] {
                    let c = add(sub(tip, mul(d, 0.020 * i as f32)), mul(side, k * 0.017));
                    m.ball(c, [0.013, 0.013, 0.025], unit(add(d, mul(side, k * 0.5))), grain);
                    if i < 3 {
                        m.tube(&[c, add(c, mul(unit(add(d, mul(side, k * 0.35))), 0.072))], &[0.0018], grain);
                    }
                }
            }
            m.ball(add(tip, mul(d, 0.026)), [0.012, 0.012, 0.028], d, grain);
        }
        // Clockmaker: round golden glasses on the axes of her eyes (rig of `pompli.npom`),
        // the temples running back into the fur.
        "tictac" => {
            let gold = colour(0xe3b04b, 0.12);
            const R: f32 = 0.040;
            for k in [-1.0, 1.0] {
                let right = [0.993, k * 0.119, 0.0];
                let c = [k * 0.066, -0.180, 0.282];
                m.ring(c, mul(right, R), [-k * 0.007 * R, 0.056 * R, 0.998 * R], 0.0048, 20, gold, gold);
                let temple = [add(c, mul(right, k * R)), skin(k * 46.0, 0.288, 0.026), skin(k * 68.0, 0.292, 0.016),
                    skin(k * 90.0, 0.292, 0.0)];
                m.tube(&temple, &[0.0045], gold);
            }
            m.tube(&[[-0.027, -0.185, 0.290], [0.0, -0.191, 0.300], [0.027, -0.185, 0.290]], &[0.0045], gold);
        }
        _ => unreachable!("routine without accessory"),
    }
}

/// The triangles of each villager, corner by corner, and `[first, count]`.
pub fn soup() -> (Vec<Vertex>, [[u32; 2]; COUNT]) {
    let mut m = Mesh(Vec::new());
    let ranges = std::array::from_fn(|i| {
        let first = m.0.len();
        wear(&mut m, crate::villagers::VILLAGERS[i].routine);
        [first as u32, (m.0.len() - first) as u32]
    });
    (m.0, ranges)
}

/// The same triangles indexed: identical corners (all 20 bytes) are shared, so the vertex shader
/// runs once for them. Returns vertices, indices and `[first index, count]` per villager.
pub fn build() -> (Vec<Vertex>, Vec<u16>, [[u32; 2]; COUNT]) {
    let (soup, ranges) = soup();
    let mut vertices = Vec::new();
    let mut seen = HashMap::new();
    let indices = soup
        .iter()
        .map(|v| {
            *seen.entry((v.position.map(f32::to_bits), v.normal, v.color)).or_insert_with(|| {
                vertices.push(*v);
                u16::try_from(vertices.len() - 1).expect("accessories fit 16 bits")
            })
        })
        .collect();
    (vertices, indices, ranges)
}
