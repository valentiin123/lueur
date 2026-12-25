//! What the camera may not cross: a grid of distances to the built geometry,
//! computed by the cook from the triangles (`DIST` section), so walls, roofs,
//! floors, ceilings, stairs and furniture all count, on any number of levels.
//! A sweep reads a few tens of bytes and allocates nothing.

use super::{LEVEL, ORIGIN, Reader, Site};
use crate::math::V3;
use crate::world::noise::smoothstep;

/// Metres per step of a stored byte.
const UNIT: f32 = 0.02;
/// Radius of the ball swept from the walker to the camera (near plane: 0.17 m).
pub const BALL: f32 = 0.25;
/// Closer than this to geometry the near plane cuts into it.
const HARD: f32 = 0.1;

pub struct Field {
    size: [usize; 3],
    cell: f32,
    low: V3,
    data: Vec<u8>,
}

impl Field {
    /// `u32` nx, ny, nz, `f32` cell, x, y, z of the low corner (village space),
    /// then nx*ny*nz bytes, x fastest, then y.
    pub(super) fn parse(r: &Reader) -> Option<Self> {
        let (o, s, _) = r.section(b"DIST")?;
        let size = [r.u(o)? as usize, r.u(o + 4)? as usize, r.u(o + 8)? as usize];
        let [cell, x, y, z] = r.floats(o + 12)?;
        let cells = size[0].checked_mul(size[1])?.checked_mul(size[2])?;
        (size.iter().all(|&n| n > 1) && cell > 0.0 && 28 + cells <= s).then(|| Self {
            size,
            cell,
            low: [x + ORIGIN.0, y + LEVEL, z + ORIGIN.1],
            data: r.0[o + 28..o + 28 + cells].to_vec(),
        })
    }

    /// Distance from `p` to the nearest geometry, far outside the grid.
    pub fn at(&self, p: V3) -> f32 {
        let mut i = [0usize; 3];
        let mut t = [0.0f32; 3];
        for k in 0..3 {
            let v = (p[k] - self.low[k]) / self.cell - 0.5;
            if v < 0.0 || v >= (self.size[k] - 1) as f32 {
                return 9.0;
            }
            i[k] = v as usize;
            t[k] = v - i[k] as f32;
        }
        let [nx, ny, _] = self.size;
        let at = |x: usize, y: usize, z: usize| f32::from(self.data[((i[2] + z) * ny + i[1] + y) * nx + i[0] + x]);
        let row = |y, z| at(0, y, z) + (at(1, y, z) - at(0, y, z)) * t[0];
        let face = |z| row(0, z) + (row(1, z) - row(0, z)) * t[1];
        (face(0) + (face(1) - face(0)) * t[2]) * UNIT
    }
}

/// One bit per cell where the built geometry is (`SOLV` section): `u32` nx,
/// ny, nz, `f32` width, height of a cell, x, y, z of the low corner.
pub struct Voxels {
    size: [usize; 3],
    cell: V3,
    low: V3,
    bits: Vec<u8>,
}

impl Voxels {
    pub(super) fn parse(r: &Reader) -> Option<Self> {
        let (o, s, _) = r.section(b"SOLV")?;
        let size = [r.u(o)? as usize, r.u(o + 4)? as usize, r.u(o + 8)? as usize];
        let [w, h, x, y, z] = r.floats(o + 12)?;
        let bytes = size[0].checked_mul(size[1])?.checked_mul(size[2])?.div_ceil(8);
        (w > 0.0 && h > 0.0 && 32 + bytes <= s).then(|| Self {
            size,
            cell: [w, h, w],
            low: [x + ORIGIN.0, y + LEVEL, z + ORIGIN.1],
            bits: r.0[o + 32..o + 32 + bytes].to_vec(),
        })
    }

    fn at(&self, p: V3) -> bool {
        let mut i = [0usize; 3];
        for k in 0..3 {
            let v = (p[k] - self.low[k]) / self.cell[k];
            if v < 0.0 || v >= self.size[k] as f32 {
                return false;
            }
            i[k] = v as usize;
        }
        let n = (i[2] * self.size[1] + i[1]) * self.size[0] + i[0];
        self.bits[n / 8] >> (n % 8) & 1 != 0
    }
}

/// Heights above the feet of the two rings of voxels the body keeps out of:
/// a cell is 0.2 m tall, so nothing lower than a step (0.3 m) ever blocks.
const RING: [f32; 2] = [0.5, 0.7];
/// A voxel is larger than what it holds: its contact is this much closer.
const VOXEL_SLACK: f32 = 0.04;

impl Voxels {
    /// Calls `each` with the lowest corner and the side of every occupied cell
    /// that a disc of `radius` at `p` may meet.
    fn around(&self, p: V3, radius: f32, mut each: impl FnMut(f32, f32, f32)) {
        let side = self.cell[0];
        let cell = |v: f32, k: usize| ((v - self.low[k]) / self.cell[k]).floor();
        let y = cell(p[1], 1);
        if y < 0.0 || y >= self.size[1] as f32 {
            return;
        }
        let range = |v: f32, k: usize| (cell(v - radius, k).max(0.0) as usize, (cell(v + radius, k).max(-1.0) + 1.0) as usize);
        let ((x0, x1), (z0, z1)) = (range(p[0], 0), range(p[2], 2));
        for iz in z0..z1.min(self.size[2]) {
            for ix in x0..x1.min(self.size[0]) {
                let n = (iz * self.size[1] + y as usize) * self.size[0] + ix;
                if self.bits[n / 8] >> (n % 8) & 1 != 0 {
                    each(self.low[0] + ix as f32 * side, self.low[2] + iz as f32 * side, side);
                }
            }
        }
    }
}

/// Heights above the feet that the middle of the walker keeps out of geometry.
const MIDDLE: f32 = 0.55;
const BODY: [f32; 3] = [0.4, MIDDLE, 0.75];

impl Site {
    /// Whether the middle of a walker standing there would be in geometry.
    pub fn in_solid(&self, x: f32, feet: f32, z: f32) -> bool {
        // Rooms, stairs and doorways have exact shapes; a voxel would shut them.
        !self.at_home(x, z) && self.voxels.as_ref().is_some_and(|v| BODY.iter().any(|&up| v.at([x, feet + up, z])))
    }

    /// How far a body of `radius` at `(x, z)` must move to leave each voxel it
    /// meets outdoors, the deepest one. Doors and rooms have exact shapes, so
    /// their voxels (which would shut them) are left out.
    pub fn voxel_contact(&self, x: f32, z: f32, feet: f32, radius: f32) -> Option<(f32, f32)> {
        let v = self.voxels.as_ref()?;
        let r = radius - VOXEL_SLACK;
        let mut worst: Option<(f32, f32, f32)> = None;
        for up in RING {
            let low = v.low[1] + ((feet + up - v.low[1]) / v.cell[1]).floor() * v.cell[1];
            v.around([x, feet + up, z], r, |x0, z0, side| {
                // What is no higher than a step above its own ground (the
                // next treads, the deck of the bridge) is walked onto.
                if self.surface(x0 + side * 0.5, z0 + side * 0.5).is_some_and(|g| low < g + 0.25) {
                    return;
                }
                let (dx, dz) = (x - x.clamp(x0, x0 + side), z - z.clamp(z0, z0 + side));
                let d = dx.hypot(dz);
                // The axis inside a cell is `in_solid`'s business.
                if d > 1e-5 && d < r - 0.004 && worst.is_none_or(|w| r - d > w.0) && !self.at_home(x0 + side * 0.5, z0 + side * 0.5) {
                    worst = Some((r - d, dx / d, dz / d));
                }
            });
        }
        worst.map(|(depth, nx, nz)| (nx * depth, nz * depth))
    }

    /// Whether a move takes the middle of the walker into geometry, at home
    /// too: one point, so doorways stay open. From inside, any way out is free.
    pub fn enters(&self, from: (f32, f32, f32), to: (f32, f32, f32)) -> bool {
        let middle = |(x, feet, z): (f32, f32, f32)| [x, feet + MIDDLE, z];
        let (a, b) = (middle(from), middle(to));
        // Four samples: a step (9 cm) never skips the corner of a voxel.
        self.voxels.as_ref().is_some_and(|v| !v.at(a) && (1..=4).any(|i| v.at(std::array::from_fn(|k| a[k] + (b[k] - a[k]) * i as f32 * 0.25))))
    }

    /// Room left around `p`: `None` when the village file has no field.
    pub fn clearance(&self, p: V3) -> Option<f32> {
        self.field.as_ref().map(|f| f.at(p))
    }

    /// For a walker well inside a room, how far the camera may go from `from`
    /// towards `dir` without leaving it, and how much that applies (0 in the
    /// doorway, 1 away from the walls): a door frame never fills the picture.
    pub fn room_exit(&self, x: f32, feet: f32, z: f32, from: V3, dir: V3) -> (f32, f32) {
        let Some(v) = self.volumes.iter().find(|v| {
            let p = v.local(x, z);
            p[0].abs() < v.half[0] && p[1].abs() < v.half[1] && feet >= v.height[0] - 0.1 && feet < v.height[1] - 0.1
        }) else {
            return (f32::INFINITY, 0.0);
        };
        let p = v.local(x, z);
        let weight = smoothstep(0.2, 0.7, (v.half[0] - p[0].abs()).min(v.half[1] - p[1].abs()));
        let o = v.local(from[0], from[2]);
        let d = [v.cos * dir[0] - v.sin * dir[2], v.sin * dir[0] + v.cos * dir[2]];
        let mut far = f32::INFINITY;
        for k in 0..2 {
            if d[k].abs() > 1e-5 {
                far = far.min(((v.half[k] - 0.1) * d[k].signum() - o[k]) / d[k]);
            }
        }
        (far.max(0.0), weight)
    }

    /// How far a ball goes from `from` towards `dir` (unit), at most `longest`,
    /// before it touches something. It starts smaller in a tight spot.
    pub fn sweep(&self, from: V3, dir: V3, longest: f32) -> f32 {
        let at = |d: f32| [from[0] + dir[0] * d, from[1] + dir[1] * d, from[2] + dir[2] * d];
        let Some(field) = &self.field else {
            // Without a field: march against the buildings only.
            let mut d = 0.0;
            while d < longest && !self.inside_building(at(d + 0.1)) {
                d += 0.1;
            }
            return d.min(longest);
        };
        // Near a wall the walker's own point is already closer than the ball:
        // what counts then is coming closer still, not running along it.
        let start = field.at(from);
        let ball = (start - 0.04).clamp(HARD, BALL);
        let (mut d, mut last) = (0.0, start);
        while d < longest {
            let free = field.at(at(d));
            if free < ball && d > 0.0 && free <= last + 0.005 {
                return (d - 0.04).max(0.0);
            }
            last = free;
            d += (free - ball).max(0.04);
        }
        longest
    }
}
