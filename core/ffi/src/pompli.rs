//! Pompli for the engine: the numbers his shaders read (`lueur_core::pompli`).

use crate::Handle;
use lueur_core::pompli::{HALF, Input, Pompli, Uniform};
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
    let pompli = h.pompli.get_or_insert_with(|| Box::new(Pompli::default()));
    let foot = player.foot_height();
    // No village yet: not kept, so the first one installed is looked at.
    let room = village::site().map_or([0.0, 0.0, 1.0], |v| {
        pompli.around.around([x, z, foot, pompli.heading()], |[x, z, foot, heading]| {
            let ([dx, dz], wide) = v.fit(x, z, foot, heading, HALF);
            [dx, dz, wide]
        })
    });
    let input = Input {
        room,
        at: [x, foot, z],
        view_yaw: player.yaw,
        airborne: player.airborne(),
        ground,
        pushing: h.push > 0.5,
        indoor: village::site().map_or(0.0, |v| v.indoors(x, z)),
    };
    pompli.update(dt, &input, eye, strands);
    // Wet prints go where the feet come down; drawn from the next frame on.
    for i in 0..2 {
        h.game.water.foot(i, pompli.grounded(i, input.airborne), pompli.sole(i), player.yaw);
    }
    unsafe {
        // `lod.y`: how soaked he is, for the coat to hug the body.
        let t = ((h.game.water.wetness() - 0.03) / 0.82).clamp(0.0, 1.0);
        let (mut now, mut before) = (pompli.uniform, pompli.previous);
        now.lod[1] = t * t * (3.0 - 2.0 * t);
        before.lod[1] = now.lod[1];
        out.write_unaligned(now);
        out.add(1).write_unaligned(before);
    }
}
