//! Learning core of Noolum: imported courses, notions, recall scheduling, saving.
//!
//! No network and no secret here: the app sends the request built by
//! [`contract`] and adds the API key itself.

pub mod contract;
pub mod memory;
pub mod round;
pub mod save;
pub mod schema;

/// Stable 64-bit FNV-1a, used for identifiers kept in the save file.
pub(crate) fn fnv1a(text: &str) -> u64 {
    text.bytes().fold(0xcbf2_9ce4_8422_2325, |h, b| {
        (h ^ u64::from(b)).wrapping_mul(0x0100_0000_01b3)
    })
}
