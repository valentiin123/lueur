//! Pompli for the engine: the numbers his shaders read (`lueur_core::pompli`).

use crate::Handle;
use lueur_core::pompli::{Input, Pompli, Uniform};
use lueur_core::village;

/// # Safety
/// `h` comes from `noolume_new`; `eye` holds 3 floats; `out` has room for two
/// `NoolumePompli` (this frame's, then the previous one's).
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_pompli(h: *mut Handle, dt: f32, eye: *const f32, strands: u32, out: *mut Uniform) {
    let h = unsafe { &mut *h };
    let eye: [f32; 3] = unsafe { *eye.cast() };
    let (player, world) = (&h.game.player, &h.game.world);
    let (x, z) = (player.x, player.z);
    // The floor he stands on, not the street under an upper storey.
    let ground = player.floor_below(world);
    let input = Input {
        at: [x, player.foot_height(), z],
        view_yaw: player.yaw,
        airborne: player.airborne(),
        ground,
        pushing: h.push > 0.5,
        indoor: village::site().map_or(0.0, |v| v.indoors(x, z)),
    };
    let pompli = h.pompli.get_or_insert_with(|| Box::new(Pompli::default()));
    pompli.update(dt, &input, eye, strands);
    unsafe {
        out.write_unaligned(pompli.uniform);
        out.add(1).write_unaligned(pompli.previous);
    }
}
