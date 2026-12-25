//! Decoder of the packed cooked files, written by `scripts/pack_assets.py`.
//!
//! `"NPK1"`, u32 segment count, u64 decoded length, then one 24 byte entry per
//! segment (u64 offset, u32 length, u32 stored length, u32 filter, u32 runs),
//! then for each segment its runs (u32 offset, count, width) and a zstd frame.
//! Segments follow one another and cover the decoded file: they are decoded in
//! parallel, each straight into its own slice. O(bytes), once, at loading.

use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering};

const STRIDE: usize = 28;
const PLAIN: u32 = 0;
const VERTICES: u32 = 1;
const INDICES: u32 = 2;
/// Kept as it is by the packer: compression gained next to nothing.
const STORED: u32 = 3;
/// Far above any cooked file: a corrupt length must not ask for all memory.
const LIMIT: usize = 1 << 30;

struct Segment<'a> {
    length: usize,
    filter: u32,
    runs: &'a [u8],
    frame: &'a [u8],
}

fn u32_at(data: &[u8], at: usize) -> Option<usize> {
    Some(u32::from_le_bytes(data.get(at..at.checked_add(4)?)?.try_into().ok()?) as usize)
}

fn u64_at(data: &[u8], at: usize) -> Option<usize> {
    usize::try_from(u64::from_le_bytes(data.get(at..at.checked_add(8)?)?.try_into().ok()?)).ok()
}

/// Length of the decoded file; `None` when `data` is not packed.
pub fn decoded_length(data: &[u8]) -> Option<usize> {
    if data.get(..4)? != b"NPK1" {
        return None;
    }
    u64_at(data, 8).filter(|&n| n <= LIMIT)
}

fn segments(data: &[u8]) -> Option<Vec<Segment<'_>>> {
    let total = decoded_length(data)?;
    let count = u32_at(data, 4)?;
    let mut body = count.checked_mul(24)?.checked_add(16)?;
    if body > data.len() {
        return None;
    }
    let mut done = 0;
    let mut out = Vec::with_capacity(count);
    for i in 0..count {
        let at = 16 + 24 * i;
        let length = u32_at(data, at + 8)?;
        if u64_at(data, at)? != done {
            return None;
        }
        done += length;
        let runs = data.get(body..body.checked_add(u32_at(data, at + 20)?.checked_mul(12)?)?)?;
        body += runs.len();
        let frame = data.get(body..body.checked_add(u32_at(data, at + 12)?)?)?;
        body += frame.len();
        out.push(Segment { length, filter: u32_at(data, at + 16)? as u32, runs, frame });
    }
    (done == total && body == data.len()).then_some(out)
}

/// Decodes into `out`, of `decoded_length` bytes. False on a damaged file.
pub fn unpack_into(data: &[u8], out: &mut [u8]) -> bool {
    let Some(segments) = segments(data) else { return false };
    if decoded_length(data) != Some(out.len()) {
        return false;
    }
    let workers = std::thread::available_parallelism().map_or(1, |n| n.get()).min(segments.len());
    let mut rest = out;
    let mut jobs = Vec::with_capacity(segments.len());
    for s in segments {
        let (slice, tail) = rest.split_at_mut(s.length);
        jobs.push((s, slice));
        rest = tail;
    }
    // Largest last, so that `pop` hands it out first.
    jobs.sort_by_key(|(s, _)| s.length);
    let jobs = Mutex::new(jobs);
    let good = AtomicBool::new(true);
    let work = || {
        let mut scratch = Vec::new();
        loop {
            let Some((segment, slice)) = jobs.lock().ok().and_then(|mut j| j.pop()) else { break };
            if decode(&segment, slice, &mut scratch).is_none() {
                good.store(false, Ordering::Relaxed);
            }
        }
    };
    std::thread::scope(|scope| {
        for _ in 1..workers {
            scope.spawn(work);
        }
        work();
    });
    good.into_inner()
}

/// The decoded file, or `data` itself when it is not packed.
pub fn load(data: &[u8]) -> Option<std::borrow::Cow<'_, [u8]>> {
    if data.get(..4) != Some(b"NPK1") {
        return Some(data.into());
    }
    let mut out = vec![0; decoded_length(data)?];
    unpack_into(data, &mut out).then(|| out.into())
}

fn decode(segment: &Segment, out: &mut [u8], scratch: &mut Vec<u8>) -> Option<()> {
    let inflate = |to: &mut [u8]| {
        let n = zstd::bulk::decompress_to_buffer(segment.frame, to).ok()?;
        (n == to.len()).then_some(())
    };
    if segment.filter == PLAIN {
        return inflate(out);
    }
    if segment.filter == STORED {
        return (segment.frame.len() == out.len()).then(|| out.copy_from_slice(segment.frame));
    }
    scratch.resize(out.len(), 0);
    inflate(scratch)?;
    match segment.filter {
        VERTICES => vertices(scratch, out),
        INDICES => indices(scratch, segment.runs, out),
        _ => None,
    }
}

/// From 28 byte planes of differences back to whole vertices: u16 zigzag
/// differences for the 12 first bytes, byte differences for the others.
fn vertices(planes: &[u8], out: &mut [u8]) -> Option<()> {
    let n = out.len() / STRIDE;
    if n * STRIDE != out.len() {
        return None;
    }
    if n == 0 {
        return Some(());
    }
    let plane: [&[u8]; STRIDE] = std::array::from_fn(|k| &planes[k * n..][..n]);
    let mut words = [0u16; 6];
    let mut bytes = [0u8; 16];
    for (i, vertex) in out.chunks_exact_mut(STRIDE).enumerate() {
        for (k, word) in words.iter_mut().enumerate() {
            let z = u16::from_le_bytes([plane[2 * k][i], plane[2 * k + 1][i]]);
            *word = word.wrapping_add((z >> 1) ^ 0u16.wrapping_sub(z & 1));
            vertex[2 * k..2 * k + 2].copy_from_slice(&word.to_le_bytes());
        }
        for (k, byte) in bytes.iter_mut().enumerate() {
            *byte = byte.wrapping_add(plane[12 + k][i]);
            vertex[12 + k] = *byte;
        }
    }
    Some(())
}

/// From two byte planes of `next - index` back to the indices of each run.
fn indices(planes: &[u8], runs: &[u8], out: &mut [u8]) -> Option<()> {
    let half = out.len() / 2;
    let (low, high) = planes[..half * 2].split_at(half);
    for ((pair, &l), &h) in out.chunks_exact_mut(2).zip(low).zip(high) {
        pair.copy_from_slice(&[l, h]);
    }
    out[half * 2..].copy_from_slice(&planes[half * 2..]);
    for run in runs.chunks_exact(12) {
        let (at, count, width) = (u32_at(run, 0)?, u32_at(run, 4)?, u32_at(run, 8)?);
        let span = out.get_mut(at..at.checked_add(count.checked_mul(width)?)?)?;
        let mut next = 0u32;
        match width {
            2 => {
                for v in span.chunks_exact_mut(2) {
                    let index = (next as u16).wrapping_sub(u16::from_le_bytes([v[0], v[1]]));
                    next = next.max(index as u32 + 1);
                    v.copy_from_slice(&index.to_le_bytes());
                }
            }
            4 => {
                for v in span.chunks_exact_mut(4) {
                    let index = next.wrapping_sub(u32::from_le_bytes([v[0], v[1], v[2], v[3]]));
                    next = next.max(index.saturating_add(1));
                    v.copy_from_slice(&index.to_le_bytes());
                }
            }
            _ => return None,
        }
    }
    Some(())
}

#[cfg(test)]
mod tests {
    use super::*;

    /// `tests/data/pack.*` come from `scripts/pack_assets.py --sample`.
    const PACKED: &[u8] = include_bytes!("../tests/data/pack.npk");
    const RAW: &[u8] = include_bytes!("../tests/data/pack.raw");

    #[test]
    fn decodes_what_the_packer_wrote() {
        assert_eq!(load(PACKED).as_deref(), Some(RAW));
        assert_eq!(load(RAW).as_deref(), Some(RAW), "a raw file is read as it is");
    }

    #[test]
    fn refuses_damaged_files_without_panicking() {
        for end in 4..PACKED.len() {
            assert!(load(&PACKED[..end]).is_none(), "cut at {end}");
        }
        for at in 4..PACKED.len() {
            let mut bad = PACKED.to_vec();
            bad[at] ^= 0x5a;
            // Some bytes of a zstd frame are not checked: no panic is enough.
            let _ = load(&bad);
        }
    }
}
