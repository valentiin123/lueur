//! C ABI of the game core for the Metal engine. Scene generation, camera and
//! frame statistics live here so they can be tested on Linux.
//! The header is `engine/Sources/CNoolumeCore/noolume_core.h`.

pub mod camera;
pub mod scene;
pub mod stats;

use camera::Camera;
use scene::{Mesh, Vertex};

/// # Safety
/// The returned pointer must be released once with `noolume_scene_free`.
#[unsafe(no_mangle)]
pub extern "C" fn noolume_scene_new(seed: u32, resolution: u32) -> *mut Mesh {
    Box::into_raw(Box::new(scene::build(seed, resolution)))
}

/// # Safety
/// `mesh` comes from `noolume_scene_new` and is not used afterwards.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_scene_free(mesh: *mut Mesh) {
    if !mesh.is_null() {
        drop(unsafe { Box::from_raw(mesh) });
    }
}

/// # Safety
/// `mesh` is a live scene and `count` is writable.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_scene_vertices(
    mesh: *const Mesh,
    count: *mut u32,
) -> *const Vertex {
    let m = unsafe { &*mesh };
    unsafe { *count = m.vertices.len() as u32 };
    m.vertices.as_ptr()
}

/// # Safety
/// `mesh` is a live scene and `count` is writable.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_scene_indices(mesh: *const Mesh, count: *mut u32) -> *const u32 {
    let m = unsafe { &*mesh };
    unsafe { *count = m.indices.len() as u32 };
    m.indices.as_ptr()
}

#[unsafe(no_mangle)]
pub extern "C" fn noolume_camera(seed: u32, time: f32, aspect: f32) -> Camera {
    camera::at(seed, time, aspect)
}

/// # Safety
/// `frame_ms` points to `count` readable values; both outputs are writable.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_frame_stats(
    frame_ms: *const f32,
    count: u32,
    fps: *mut f32,
    worst_ms: *mut f32,
) {
    let frames = if frame_ms.is_null() {
        &[][..]
    } else {
        unsafe { std::slice::from_raw_parts(frame_ms, count as usize) }
    };
    let (f, w) = stats::summarize(frames);
    unsafe {
        *fps = f;
        *worst_ms = w;
    }
}
