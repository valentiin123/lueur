//! Terrain and water meshes for one quadtree node, ready for the renderer.

use super::terrain::{WATER_LEVEL, World};

#[derive(Default)]
pub struct Mesh {
    pub positions: Vec<[f32; 3]>,
    pub normals: Vec<[f32; 3]>,
    /// Terrain: forest, dry, sand, snow. Water: depth in metres in the first channel.
    pub colors: Vec<[f32; 4]>,
    pub indices: Vec<i32>,
}

#[derive(Default)]
pub struct Tile {
    pub land: Mesh,
    pub water: Mesh,
    pub min_y: f32,
    pub max_y: f32,
}

/// Grid of `quads`² cells covering `size` metres from (`x0`, `z0`), positions
/// relative to that corner. A skirt hides cracks between levels of detail.
pub fn build(world: &World, x0: f32, z0: f32, size: f32, quads: usize) -> Tile {
    let n = quads + 1;
    let step = size / quads as f32;
    // One extra ring of samples gives seamless normals.
    let m = n + 2;
    let mut heights = vec![0.0_f32; m * m];
    for j in 0..m {
        for i in 0..m {
            heights[j * m + i] = world.height(
                x0 + (i as f32 - 1.0) * step,
                z0 + (j as f32 - 1.0) * step,
            );
        }
    }
    let at = |i: usize, j: usize| heights[(j + 1) * m + i + 1];

    let mut tile = Tile {
        min_y: f32::MAX,
        max_y: f32::MIN,
        ..Default::default()
    };
    let land = &mut tile.land;
    for j in 0..n {
        for i in 0..n {
            let h = at(i, j);
            tile.min_y = tile.min_y.min(h);
            tile.max_y = tile.max_y.max(h);
            let nx = heights[(j + 1) * m + i] - heights[(j + 1) * m + i + 2];
            let nz = heights[j * m + i + 1] - heights[(j + 2) * m + i + 1];
            let ny = 2.0 * step;
            let l = (nx * nx + ny * ny + nz * nz).sqrt();
            let c = world.cover(x0 + i as f32 * step, z0 + j as f32 * step, h);
            land.positions.push([i as f32 * step, h, j as f32 * step]);
            land.normals.push([nx / l, ny / l, nz / l]);
            land.colors.push([c.forest, c.dry, c.sand, c.snow]);
        }
    }
    for j in 0..quads {
        for i in 0..quads {
            let a = (j * n + i) as i32;
            let b = a + n as i32;
            // Godot treats clockwise triangles (seen from above) as front faces.
            land.indices.extend([a, a + 1, b, a + 1, b + 1, b]);
        }
    }
    skirt(land, n, (size * 0.02).max(0.6));

    if tile.min_y < WATER_LEVEL + 0.25 {
        let wq = quads.min(24);
        let wn = wq + 1;
        let ws = size / wq as f32;
        let water = &mut tile.water;
        for j in 0..wn {
            for i in 0..wn {
                let h = world.height(x0 + i as f32 * ws, z0 + j as f32 * ws);
                water
                    .positions
                    .push([i as f32 * ws, WATER_LEVEL, j as f32 * ws]);
                water.normals.push([0.0, 1.0, 0.0]);
                water.colors.push([WATER_LEVEL - h, 0.0, 0.0, 1.0]);
            }
        }
        for j in 0..wq {
            for i in 0..wq {
                let a = (j * wn + i) as i32;
                let b = a + wn as i32;
                let wet = [a, a + 1, b, b + 1]
                    .iter()
                    .any(|&v| water.colors[v as usize][0] > -0.25);
                if wet {
                    water.indices.extend([a, a + 1, b, a + 1, b + 1, b]);
                }
            }
        }
        if water.indices.is_empty() {
            *water = Mesh::default();
        }
    }
    tile
}

fn skirt(mesh: &mut Mesh, n: usize, depth: f32) {
    // Border vertices walked so that the wall faces outwards.
    let edges: [Vec<usize>; 4] = [
        (0..n).rev().collect(),
        (0..n).map(|i| (n - 1) * n + i).collect(),
        (0..n).map(|j| j * n).collect(),
        (0..n).rev().map(|j| j * n + n - 1).collect(),
    ];
    for edge in edges {
        let base = mesh.positions.len() as i32;
        for &v in &edge {
            let p = mesh.positions[v];
            mesh.positions.push([p[0], p[1] - depth, p[2]]);
            mesh.normals.push(mesh.normals[v]);
            mesh.colors.push(mesh.colors[v]);
        }
        for k in 0..n - 1 {
            let (a, b) = (edge[k] as i32, edge[k + 1] as i32);
            let (c, d) = (base + k as i32, base + k as i32 + 1);
            mesh.indices.extend([a, b, c, b, d, c]);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const W: World = World { seed: 7 };

    #[test]
    fn neighbours_share_their_border() {
        let a = build(&W, 0.0, 0.0, 64.0, 32);
        let b = build(&W, 64.0, 0.0, 64.0, 32);
        for j in 0..33 {
            assert!((a.land.positions[j * 33 + 32][1] - b.land.positions[j * 33][1]).abs() < 1e-3);
        }
    }

    #[test]
    fn indices_are_in_range_and_grid_faces_up() {
        let t = build(&W, 0.0, -64.0, 64.0, 32);
        for m in [&t.land, &t.water] {
            assert!(m.indices.iter().all(|&i| (i as usize) < m.positions.len()));
        }
        let [a, b, c] = [0, 1, 2].map(|k| t.land.positions[t.land.indices[k] as usize]);
        // Clockwise seen from above: the right-hand cross product points down.
        let cross_y = (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2]);
        assert!(cross_y < 0.0);
        assert!(!t.water.indices.is_empty(), "the start lake must hold water");
    }
}
