//! GDExtension entry point: exposes `lueur-core` to Godot.

mod device;
mod worldgen;

use godot::prelude::*;

struct LueurExtension;

#[gdextension]
unsafe impl ExtensionLibrary for LueurExtension {}

#[derive(GodotClass)]
#[class(init, base=RefCounted)]
struct LueurCore {
    base: Base<RefCounted>,
}

#[godot_api]
impl LueurCore {
    #[func]
    fn retrievability(&self, elapsed_days: f64, stability_days: f64) -> f64 {
        lueur_core::retrievability(elapsed_days, stability_days)
    }

    /// Target the library was compiled for, shown on screen as load proof.
    #[func]
    fn build_target(&self) -> GString {
        GString::from(&format!(
            "{}-{}",
            std::env::consts::OS,
            std::env::consts::ARCH
        ))
    }
}
