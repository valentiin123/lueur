//! Camera and sun, as column-major matrices with Metal's 0..1 depth range.

use lueur_core::world::terrain::World;

#[repr(C)]
#[derive(Clone, Copy, Debug)]
pub struct Camera {
    pub view_projection: [f32; 16],
    pub inverse_view_projection: [f32; 16],
    pub light_view_projection: [f32; 16],
    pub eye: [f32; 3],
    pub sun_direction: [f32; 3],
}

type V = [f32; 3];
type M = [f32; 16];

fn sub(a: V, b: V) -> V {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
fn dot(a: V, b: V) -> f32 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
fn cross(a: V, b: V) -> V {
    [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
}
fn norm(a: V) -> V {
    let l = dot(a, a).sqrt();
    [a[0] / l, a[1] / l, a[2] / l]
}

pub fn mul(a: &M, b: &M) -> M {
    std::array::from_fn(|i| (0..4).map(|k| a[k * 4 + i % 4] * b[i / 4 * 4 + k]).sum())
}

fn look_at(eye: V, target: V) -> M {
    let f = norm(sub(target, eye));
    let s = norm(cross(f, [0.0, 1.0, 0.0]));
    let u = cross(s, f);
    [
        s[0],
        u[0],
        -f[0],
        0.0,
        s[1],
        u[1],
        -f[1],
        0.0,
        s[2],
        u[2],
        -f[2],
        0.0,
        -dot(s, eye),
        -dot(u, eye),
        dot(f, eye),
        1.0,
    ]
}

fn perspective(fov_y: f32, aspect: f32, near: f32, far: f32) -> M {
    let y = 1.0 / (fov_y * 0.5).tan();
    let z = far / (near - far);
    [
        y / aspect,
        0.0,
        0.0,
        0.0,
        0.0,
        y,
        0.0,
        0.0,
        0.0,
        0.0,
        z,
        -1.0,
        0.0,
        0.0,
        z * near,
        0.0,
    ]
}

fn orthographic(half: f32, near: f32, far: f32) -> M {
    let z = 1.0 / (near - far);
    [
        1.0 / half,
        0.0,
        0.0,
        0.0,
        0.0,
        1.0 / half,
        0.0,
        0.0,
        0.0,
        0.0,
        z,
        0.0,
        0.0,
        0.0,
        z * near,
        1.0,
    ]
}

pub fn invert(m: &M) -> M {
    let mut a: [[f64; 8]; 4] = std::array::from_fn(|r| {
        std::array::from_fn(|c| {
            if c < 4 {
                m[c * 4 + r] as f64
            } else {
                f64::from(u8::from(c - 4 == r))
            }
        })
    });
    for col in 0..4 {
        let pivot = (col..4)
            .max_by(|&i, &j| a[i][col].abs().total_cmp(&a[j][col].abs()))
            .unwrap_or(col);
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

/// The camera slowly swings around the hero; `time` 0 is the launch image.
pub fn at(seed: u32, time: f32, aspect: f32) -> Camera {
    let ground = World { seed }.height(0.0, 0.0);
    let angle = -0.35 + (time * 0.12).sin() * 0.9;
    let target = [0.0, ground + 1.6, 0.0];
    let eye = [angle.sin() * 9.5, ground + 4.2, angle.cos() * 9.5];
    let view_projection = mul(&perspective(0.9, aspect, 0.2, 600.0), &look_at(eye, target));
    let sun = norm([-0.55, 0.62, 0.45]);
    let center = [0.0, ground, -18.0];
    let sun_eye = std::array::from_fn(|i| center[i] + sun[i] * 150.0);
    Camera {
        view_projection,
        inverse_view_projection: invert(&view_projection),
        light_view_projection: mul(&orthographic(55.0, 1.0, 300.0), &look_at(sun_eye, center)),
        eye,
        sun_direction: sun,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn apply(m: &M, p: V) -> [f32; 4] {
        std::array::from_fn(|r| m[r] * p[0] + m[4 + r] * p[1] + m[8 + r] * p[2] + m[12 + r])
    }

    #[test]
    fn hero_is_in_front_of_the_camera() {
        let ground = World { seed: 7 }.height(0.0, 0.0);
        for t in [0.0, 10.0, 100.0] {
            let p = apply(&at(7, t, 2.16).view_projection, [0.0, ground + 1.0, 0.0]);
            assert!(
                (p[0] / p[3]).abs() < 0.2 && (p[1] / p[3]).abs() < 0.7,
                "{p:?}"
            );
            assert!((0.0..1.0).contains(&(p[2] / p[3])));
        }
    }

    #[test]
    fn inverse_gives_identity() {
        let c = at(7, 3.0, 1.33);
        let id = mul(&c.view_projection, &c.inverse_view_projection);
        for (i, v) in id.iter().enumerate() {
            assert!(
                (v - f32::from(u8::from(i % 5 == 0))).abs() < 1e-2,
                "{i} {v}"
            );
        }
    }
}
