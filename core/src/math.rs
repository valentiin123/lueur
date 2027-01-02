//! Column-major 4 x 4 matrices, Metal clip space.

pub type V3 = [f32; 3];
pub type M4 = [f32; 16];

pub fn add(a: V3, b: V3) -> V3 {
    [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
}
pub fn sub(a: V3, b: V3) -> V3 {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
pub fn scale(a: V3, s: f32) -> V3 {
    [a[0] * s, a[1] * s, a[2] * s]
}
pub fn dot(a: V3, b: V3) -> f32 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
pub fn cross(a: V3, b: V3) -> V3 {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}
pub fn norm(a: V3) -> V3 {
    scale(a, 1.0 / dot(a, a).sqrt().max(1e-9))
}

pub fn mul(a: &M4, b: &M4) -> M4 {
    std::array::from_fn(|i| (0..4).map(|k| a[k * 4 + i % 4] * b[i / 4 * 4 + k]).sum())
}

pub fn apply(m: &M4, p: V3) -> [f32; 4] {
    std::array::from_fn(|r| m[r] * p[0] + m[4 + r] * p[1] + m[8 + r] * p[2] + m[12 + r])
}

pub fn look_at(eye: V3, target: V3) -> M4 {
    let f = norm(sub(target, eye));
    let s = norm(cross(f, [0.0, 1.0, 0.0]));
    let u = cross(s, f);
    [
        s[0], u[0], -f[0], 0.0, //
        s[1], u[1], -f[1], 0.0, //
        s[2], u[2], -f[2], 0.0, //
        -dot(s, eye), -dot(u, eye), dot(f, eye), 1.0,
    ]
}

/// Reversed depth: 1 at `near`, 0 at `far`, for precision over kilometres.
pub fn perspective_reversed(fov_y: f32, aspect: f32, near: f32, far: f32) -> M4 {
    let y = 1.0 / (fov_y * 0.5).tan();
    let z = near / (far - near);
    [
        y / aspect, 0.0, 0.0, 0.0, //
        0.0, y, 0.0, 0.0, //
        0.0, 0.0, z, -1.0, //
        0.0, 0.0, z * far, 0.0,
    ]
}

/// Square orthographic box with the usual 0..1 depth.
pub fn orthographic(half: f32, near: f32, far: f32) -> M4 {
    let z = 1.0 / (near - far);
    [
        1.0 / half, 0.0, 0.0, 0.0, //
        0.0, 1.0 / half, 0.0, 0.0, //
        0.0, 0.0, z, 0.0, //
        0.0, 0.0, z * near, 1.0,
    ]
}

pub fn invert(m: &M4) -> M4 {
    let mut a: [[f64; 8]; 4] = std::array::from_fn(|r| {
        std::array::from_fn(|c| if c < 4 { m[c * 4 + r] as f64 } else { f64::from(u8::from(c - 4 == r)) })
    });
    for col in 0..4 {
        let pivot = (col..4).max_by(|&i, &j| a[i][col].abs().total_cmp(&a[j][col].abs())).unwrap_or(col);
        a.swap(col, pivot);
        let p = a[col][col];
        a[col].iter_mut().for_each(|v| *v /= p);
        for r in 0..4 {
            if r != col {
                let f = a[r][col];
                let row = a[col];
                a[r].iter_mut().zip(row).for_each(|(v, p)| *v -= f * p);
            }
        }
    }
    std::array::from_fn(|i| a[i % 4][4 + i / 4] as f32)
}

/// Frustum planes (inside is positive), for sphere tests. Works for both depth
/// directions.
///
/// Stored by component, eight lanes wide, so that the compiler tests all planes
/// of one sphere in two SIMD operations without a branch per plane.
pub struct Frustum {
    x: [f32; 8],
    y: [f32; 8],
    z: [f32; 8],
    w: [f32; 8],
}

impl Frustum {
    pub fn new(m: &M4) -> Self {
        let row = |r: usize| [m[r], m[4 + r], m[8 + r], m[12 + r]];
        let (x, y, z, w) = (row(0), row(1), row(2), row(3));
        let plane = |a: [f32; 4], s: f32, b: [f32; 4]| {
            let p: [f32; 4] = std::array::from_fn(|i| a[i] + s * b[i]);
            let l = (p[0] * p[0] + p[1] * p[1] + p[2] * p[2]).sqrt().max(1e-9);
            p.map(|v| v / l)
        };
        // The sixth plane (far or near depending on the depth direction) is
        // left out: distance limits already bound what is submitted. The
        // spare lanes repeat the first plane.
        let first = plane(w, 1.0, x);
        let planes = [first, plane(w, -1.0, x), plane(w, 1.0, y), plane(w, -1.0, y), plane(w, -1.0, z), first, first, first];
        let lanes = |k: usize| std::array::from_fn(|p| planes[p][k]);
        Self { x: lanes(0), y: lanes(1), z: lanes(2), w: lanes(3) }
    }

    #[inline]
    fn distances(&self, c: V3) -> [f32; 8] {
        std::array::from_fn(|p| self.x[p] * c[0] + self.y[p] * c[1] + self.z[p] * c[2] + self.w[p])
    }

    #[inline]
    pub fn sphere(&self, c: V3, r: f32) -> bool {
        self.distances(c).iter().fold(true, |all, &d| all & (d > -r))
    }

    /// Whether the box `low`..`high` of a model placed by `rows`, widened by
    /// `pad` metres, is on the inner side of every plane: never false for a box
    /// that meets the frustum.
    pub fn oriented(&self, rows: &[[f32; 4]; 3], low: V3, high: V3, pad: f32) -> bool {
        let mid: V3 = std::array::from_fn(|k| (low[k] + high[k]) * 0.5);
        let half: V3 = std::array::from_fn(|k| (high[k] - low[k]) * 0.5);
        let centre = std::array::from_fn(|k| rows[k][0] * mid[0] + rows[k][1] * mid[1] + rows[k][2] * mid[2] + rows[k][3]);
        let distances = self.distances(centre);
        (0..8).fold(true, |all, p| {
            let across: f32 = (0..3).map(|i| half[i] * (self.x[p] * rows[0][i] + self.y[p] * rows[1][i] + self.z[p] * rows[2][i]).abs()).sum();
            all & (distances[p] + across > -pad)
        })
    }

    /// 0 when the sphere is outside, 1 once its centre is inside, continuous
    /// in between: for what is counted, not for what is drawn.
    #[inline]
    pub fn coverage(&self, c: V3, r: f32) -> f32 {
        let nearest = self.distances(c).iter().fold(f32::MAX, |m, &d| m.min(d));
        ((nearest + r) / r).clamp(0.0, 1.0)
    }

    /// `boxed` for a box turned by an affine transform (three rows), tighter
    /// than the upright box around it; `pad` in metres.
    #[inline]
    pub fn turned(&self, rows: &[[f32; 4]; 3], centre: V3, half: V3, pad: f32) -> bool {
        let at: V3 = std::array::from_fn(|k| rows[k][0] * centre[0] + rows[k][1] * centre[1] + rows[k][2] * centre[2] + rows[k][3]);
        let distance = self.distances(at);
        (0..8).fold(true, |all, p| {
            let along = |a: usize| (self.x[p] * rows[0][a] + self.y[p] * rows[1][a] + self.z[p] * rows[2][a]).abs() * half[a];
            all & (distance[p] + along(0) + along(1) + along(2) + pad > 0.0)
        })
    }

    /// Whether a box meets the view: for each plane, its farthest corner along
    /// the plane's normal is inside. Never rejects a box that shows.
    #[inline]
    pub fn boxed(&self, low: V3, high: V3) -> bool {
        (0..8).fold(true, |all, p| {
            let far = |n: f32, k: usize| (n * low[k]).max(n * high[k]);
            all & (far(self.x[p], 0) + far(self.y[p], 1) + far(self.z[p], 2) + self.w[p] > 0.0)
        })
    }

    /// Where a group lies, from the sphere that holds it: `OUT`, no sphere
    /// inside can pass `sphere`; `IN`, all of them do; `CUT`, test each.
    #[inline]
    pub fn classify(&self, c: V3, r: f32) -> u8 {
        let d = self.distances(c);
        if !d.iter().fold(true, |all, &d| all & (d > -r)) {
            OUT
        } else if d.iter().fold(true, |all, &d| all & (d > r + 0.05)) {
            IN
        } else {
            CUT
        }
    }
}

pub const OUT: u8 = 0;
pub const CUT: u8 = 1;
pub const IN: u8 = 2;

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn inverse_gives_identity_and_depth_is_reversed() {
        let vp = mul(&perspective_reversed(0.9, 2.0, 0.2, 4000.0), &look_at([0.0, 2.0, 5.0], [0.0, 1.0, 0.0]));
        let id = mul(&vp, &invert(&vp));
        for (i, v) in id.iter().enumerate() {
            assert!((v - f32::from(u8::from(i % 5 == 0))).abs() < 1e-2, "{i} {v}");
        }
        let near = apply(&vp, [0.0, 1.8, 4.0]);
        let far = apply(&vp, [0.0, -30.0, -200.0]);
        assert!(near[2] / near[3] > far[2] / far[3]);
        let f = Frustum::new(&vp);
        assert!(f.sphere([0.0, 1.0, 0.0], 0.1));
        assert!(!f.sphere([0.0, 1.0, 30.0], 1.0));
        assert!(!f.sphere([100.0, 1.0, 0.0], 1.0));
    }
}
