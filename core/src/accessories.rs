//! What each villager wears (`village-pomplis.json`, `accessoire`): the meshes of the boards
//! (`art/blender/village_pomplis.py`), reduced and indexed by `scripts/cook_accessories.py`.
//! Model frame (Z up, face on -Y); the shader bends them with the body, nothing per frame.

use crate::accessories_data::{INDICES, RANGES, VERTICES};
use crate::villagers::COUNT;

/// 20 bytes, `PompliAccessory` of Scene.metal. Colour: square root of the linear albedo
/// (as the strands), alpha its own light.
#[repr(C)]
#[derive(Clone, Copy)]
pub struct Vertex {
    pub position: [f32; 3],
    pub normal: [i8; 4],
    pub color: [u8; 4],
}

pub(crate) const fn v(position: [f32; 3], n: [i8; 3], color: [u8; 4]) -> Vertex {
    Vertex { position, normal: [n[0], n[1], n[2], 0], color }
}

/// Vertices, 16-bit indices and `[first index, count]` per villager (`VILLAGERS` order).
pub fn build() -> (Vec<Vertex>, Vec<u16>, [[u32; 2]; COUNT]) {
    (VERTICES.to_vec(), INDICES.to_vec(), RANGES)
}
