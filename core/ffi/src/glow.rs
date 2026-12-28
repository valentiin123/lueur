//! The evening's glows (core/src/glow.rs): one call a frame after `noolume_frame`.

use lueur_core::glow::{ALL_LIT, Glows, LIT, PICKED, Sprite, open_way};
use lueur_core::reactions::Situation;
use lueur_core::village;

use crate::Handle;

#[repr(C)]
pub struct GlowFrame {
    pub sprites: *const Sprite,
    pub count: u32,
    pub events: u32,
    /// To keep and give back to `noolume_glow_restore`.
    pub saved: u64,
}

/// Made once, when the village is there.
fn made(h: &mut Handle) -> Option<&mut Glows> {
    if h.glows.is_none() {
        let site = village::site()?;
        let world = &h.game.world;
        let mut glows = Glows::new(|x, z| site.surface(x, z).unwrap_or_else(|| world.height(x, z)));
        glows.restore(h.glow_saved);
        h.glows = Some(Box::new(glows));
    }
    h.glows.as_deref_mut()
}

/// Takes back a saved evening; call before the first `noolume_glow`.
///
/// # Safety
/// `h` is live.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_glow_restore(h: *mut Handle, saved: u64) {
    let h = unsafe { &mut *h };
    h.glow_saved = saved;
    if let Some(glows) = h.glows.as_deref_mut() {
        glows.restore(saved);
    }
}

/// Plays one frame. `width` and `height` are the screen in points, as the
/// touches are. During a measure run nothing plays or shows.
///
/// # Safety
/// `h` is live, `view_projection` holds 16 floats. The sprites stay valid until
/// the next call with `h`.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn noolume_glow(h: *mut Handle, dt: f32, view_projection: *const f32, width: f32, height: f32) -> GlowFrame {
    let h = unsafe { &mut *h };
    let matrix: [f32; 16] = unsafe { *view_projection.cast() };
    let tap = h.touches.take_tap();
    let idle = GlowFrame { sprites: std::ptr::null(), count: 0, events: 0, saved: h.glow_saved };
    if h.game.running().is_some() || made(h).is_none() {
        return idle;
    }
    let (feet, speed) = (h.game.player.feet(), h.game.player.speed());
    let Some(glows) = h.glows.as_deref_mut() else { return idle };
    if let Some(tap) = tap {
        glows.touch(tap, [width, height], &matrix, feet);
    }
    let Some(site) = village::site() else { return idle };
    let open = |a: [f32; 3], b: [f32; 3], ground: f32| open_way(site, a, b, ground);
    let events = glows.update(dt.clamp(0.0, 0.1), feet, speed, open);
    h.glow_saved = glows.save();
    if let Some(pompli) = h.pompli.as_mut() {
        for (event, situation) in [(PICKED, Situation::GlowCaught), (LIT, Situation::LanternFilled), (ALL_LIT, Situation::AllLit)] {
            if events & event != 0 {
                pompli.notice(situation);
            }
        }
    }
    // The staging: an inhabitant shows or cheers, the camera turns to the goal.
    if let Some(cast) = h.cast.as_mut() {
        if let Some((owner, lantern)) = glows.just_lit() {
            cast.cue(owner, lantern, 4.0);
        } else if let Some((owner, lantern)) = glows.shown(feet) {
            cast.cue(owner, lantern, 0.2);
        }
    }
    if let Some(to) = glows.glance(feet) {
        h.game.player.glance(to, dt.clamp(0.0, 0.1));
    }
    let sprites = glows.sprites();
    GlowFrame { sprites: sprites.as_ptr(), count: sprites.len() as u32, events, saved: h.glow_saved }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn without_a_village_nothing_shows_and_the_save_is_kept() {
        unsafe {
            let h = crate::noolume_new(std::ptr::null());
            noolume_glow_restore(h, 5);
            let matrix = [0.0f32; 16];
            let f = noolume_glow(h, 0.016, matrix.as_ptr(), 844.0, 390.0);
            assert_eq!((f.count, f.saved), (0, 5));
            crate::noolume_free(h);
        }
    }
}
