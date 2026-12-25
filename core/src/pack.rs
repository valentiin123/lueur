//! Decoder of the packed cooked files, written by `scripts/pack_assets.py`.
//!
//! `"NPK1"`, u32 segment count, u64 decoded length, then one 24 byte entry per
//! segment (u64 offset, u32 length, u32 stored length, u32 filter, u32 runs),
//! then for each segment its runs (u32 offset, count, width) and a zstd frame.
//! Segments follow one another and cover the decoded file: they are decoded in
//! parallel, each straight into its own slice (`unpack_into`) or into the
//! destinations of the engine (`scatter`). O(bytes), once, at loading.
//!
//! `"NPK2"` is the same followed by the CRC-32 of everything before it, checked
//! before anything is decoded: a damaged byte is always refused (the zstd
//! checksums miss the table, the runs and the segments stored as they are).

use std::sync::Mutex;
use std::sync::atomic::{AtomicBool, Ordering};

const STRIDE: usize = 28;
const PLAIN: u32 = 0;
const VERTICES: u32 = 1;
const INDICES: u32 = 2;
/// Kept as it is by the packer: compression gained next to nothing.
const STORED: u32 = 3;
/// 24 byte skinned vertices of the characters.
const SKINNED: u32 = 4;
const SKIN: usize = 24;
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

fn packed(data: &[u8]) -> bool {
    matches!(data.get(..4), Some(b"NPK1" | b"NPK2"))
}

/// Length of the decoded file; `None` when `data` is not packed.
pub fn decoded_length(data: &[u8]) -> Option<usize> {
    if !packed(data) {
        return None;
    }
    u64_at(data, 8).filter(|&n| n <= LIMIT)
}

fn segments(data: &[u8]) -> Option<Vec<Segment<'_>>> {
    let total = decoded_length(data)?;
    let data = if data.starts_with(b"NPK2") {
        let (body, sum) = data.split_last_chunk::<4>()?;
        (crc32fast::hash(body) == u32::from_le_bytes(*sum)).then_some(body)?
    } else {
        data
    };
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
    let mut rest = out;
    let mut jobs = Vec::with_capacity(segments.len());
    for s in segments {
        let (slice, tail) = rest.split_at_mut(s.length);
        jobs.push((s, slice));
        rest = tail;
    }
    // Largest last, so that `pop` hands it out first.
    jobs.sort_by_key(|(s, _)| s.length);
    parallel(jobs, |(segment, slice), context, scratch, _| decode(&segment, slice, context, scratch))
}

/// A part of the decoded file that the caller wants.
pub struct Piece<'a> {
    pub offset: usize,
    pub length: usize,
    /// Where to write it (`length` bytes); `None`: it is handed to the sink.
    pub into: Option<&'a mut [u8]>,
}

enum Part<'a> {
    Into(&'a mut [u8]),
    /// A whole piece inside one segment.
    Hand(usize),
    /// Bytes `at..` of a piece that straddles segments.
    Join { piece: usize, at: usize },
}

/// A piece being put together: its bytes so far and how many are missing.
type Joined = Mutex<(Vec<u8>, usize)>;

/// Decodes only the wanted pieces, on every core, without ever holding the
/// whole decoded file: each segment is decoded once, straight into the
/// destination when it lies in one. Pieces are sorted by offset and do not
/// overlap. `sink(index, bytes)` is called from several threads, once for each
/// piece without destination. A file that is not packed is read as it is.
/// False on a damaged file or a wrong piece; destinations are then unspecified.
pub fn scatter(data: &[u8], pieces: Vec<Piece>, sink: &(dyn Fn(usize, &[u8]) + Sync)) -> bool {
    let packed = packed(data);
    let total = if packed { decoded_length(data) } else { Some(data.len()) };
    let Some(total) = total else { return false };
    let mut end = 0;
    for p in &pieces {
        let Some(next) = p.offset.checked_add(p.length) else { return false };
        let overlaps = p.length > 0 && p.offset < end;
        if overlaps || next > total || p.into.as_ref().is_some_and(|d| d.len() != p.length) {
            return false;
        }
        end = end.max(next);
    }
    if !packed {
        for (i, p) in pieces.into_iter().enumerate() {
            let bytes = &data[p.offset..p.offset + p.length];
            match p.into {
                Some(to) => to.copy_from_slice(bytes),
                None => sink(i, bytes),
            }
        }
        return true;
    }
    let Some(segments) = segments(data) else { return false };
    let mut parts: Vec<Vec<(usize, usize, Part)>> = segments.iter().map(|_| Vec::new()).collect();
    let joined: Vec<Joined> = pieces.iter().map(|_| Mutex::new((Vec::new(), 0))).collect();
    let (mut first, mut start) = (0, 0);
    for (i, p) in pieces.into_iter().enumerate() {
        if p.length == 0 {
            if p.into.is_none() {
                sink(i, &[]);
            }
            continue;
        }
        while start + segments[first].length <= p.offset {
            start += segments[first].length;
            first += 1;
        }
        let (mut k, mut from, mut done, mut into) = (first, start, 0, p.into);
        while done < p.length {
            let inside = p.offset + done - from;
            let n = (segments[k].length - inside).min(p.length - done);
            let part = match into.take() {
                Some(to) => {
                    let (head, tail) = to.split_at_mut(n);
                    into = Some(tail);
                    Part::Into(head)
                }
                None if n == p.length => Part::Hand(i),
                None => Part::Join { piece: i, at: done },
            };
            if let (Part::Join { .. }, 0, Ok(mut j)) = (&part, done, joined[i].lock()) {
                j.1 = p.length;
            }
            // An empty segment (damaged file) adds nothing to the piece.
            if n > 0 {
                parts[k].push((inside, n, part));
            }
            done += n;
            from += segments[k].length;
            k += 1;
        }
    }
    let mut jobs: Vec<_> = segments.into_iter().zip(parts).filter(|(_, p)| !p.is_empty()).collect();
    // Largest last, so that `pop` hands it out first.
    jobs.sort_by_key(|(s, _)| s.length);
    parallel(jobs, |(segment, mut parts), context, scratch, whole| {
        // The segment is one destination: decoded in place.
        if parts.len() == 1
            && parts[0].1 == segment.length
            && let Part::Into(to) = &mut parts[0].2
        {
            return decode(&segment, to, context, scratch);
        }
        let bytes: &[u8] = if segment.filter == STORED {
            (segment.frame.len() == segment.length).then_some(segment.frame)?
        } else {
            whole.resize(segment.length, 0);
            decode(&segment, whole, context, scratch)?;
            whole
        };
        for (inside, n, part) in parts {
            let slice = &bytes[inside..inside + n];
            match part {
                Part::Into(to) => to.copy_from_slice(slice),
                Part::Hand(i) => sink(i, slice),
                Part::Join { piece, at } => {
                    let complete = {
                        let mut j = joined[piece].lock().ok()?;
                        if j.0.is_empty() {
                            let length = j.1;
                            j.0.resize(length, 0);
                        }
                        j.0[at..at + n].copy_from_slice(slice);
                        j.1 -= n;
                        (j.1 == 0).then(|| std::mem::take(&mut j.0))
                    };
                    if let Some(all) = complete {
                        sink(piece, &all);
                    }
                }
            }
        }
        Some(())
    })
}

/// Runs `run` on each job, one worker a core, with its zstd context and two
/// buffers. False when one of them failed.
fn parallel<J: Send>(
    jobs: Vec<J>,
    run: impl Fn(J, &mut zstd::bulk::Decompressor, &mut Vec<u8>, &mut Vec<u8>) -> Option<()> + Sync,
) -> bool {
    let workers = std::thread::available_parallelism().map_or(1, |n| n.get()).min(jobs.len());
    let jobs = Mutex::new(jobs);
    let good = AtomicBool::new(true);
    let work = || {
        let (mut scratch, mut whole) = (Vec::new(), Vec::new());
        // One context a thread, not one a segment.
        let Ok(mut context) = zstd::bulk::Decompressor::new() else {
            good.store(false, Ordering::Relaxed);
            return;
        };
        loop {
            let Some(job) = jobs.lock().ok().and_then(|mut j| j.pop()) else { break };
            if run(job, &mut context, &mut scratch, &mut whole).is_none() {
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
    if !packed(data) {
        return Some(data.into());
    }
    // The whole table is checked before the memory is asked for.
    segments(data)?;
    let mut out = vec![0; decoded_length(data)?];
    unpack_into(data, &mut out).then(|| out.into())
}

fn decode(
    segment: &Segment,
    out: &mut [u8],
    context: &mut zstd::bulk::Decompressor,
    scratch: &mut Vec<u8>,
) -> Option<()> {
    let mut inflate = |to: &mut [u8]| {
        let n = context.decompress_to_buffer(segment.frame, to).ok()?;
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
        SKINNED => skinned(scratch, out),
        _ => None,
    }
}

/// From 24 byte planes of differences back to skinned vertices: u16 zigzag
/// differences for bytes 0..6 and 20..24, byte differences for 6..20, then the
/// bytes after the last whole vertex as they are. One column at a time.
fn skinned(planes: &[u8], out: &mut [u8]) -> Option<()> {
    let n = out.len() / SKIN;
    if planes.len() != out.len() {
        return None;
    }
    let (columns, tail) = planes.split_at(n * SKIN);
    let (vertices, rest) = out.split_at_mut(n * SKIN);
    rest.copy_from_slice(tail);
    if n == 0 {
        return Some(());
    }
    for k in [0, 2, 4, 20, 22] {
        let mut word = 0u16;
        let (low, high) = columns[k * n..(k + 2) * n].split_at(n);
        for ((vertex, &l), &h) in vertices.chunks_exact_mut(SKIN).zip(low).zip(high) {
            let z = u16::from_le_bytes([l, h]);
            word = word.wrapping_add((z >> 1) ^ 0u16.wrapping_sub(z & 1));
            vertex[k..k + 2].copy_from_slice(&word.to_le_bytes());
        }
    }
    for k in 6..20 {
        let mut byte = 0u8;
        for (vertex, &d) in vertices.chunks_exact_mut(SKIN).zip(&columns[k * n..(k + 1) * n]) {
            byte = byte.wrapping_add(d);
            vertex[k] = byte;
        }
    }
    Some(())
}

/// From 28 byte planes of differences back to whole vertices: u16 zigzag
/// differences for the 12 first bytes, byte differences for the others.
fn vertices(planes: &[u8], out: &mut [u8]) -> Option<()> {
    let n = out.len() / STRIDE;
    if n * STRIDE != out.len() || planes.len() != out.len() {
        return None;
    }
    #[cfg(target_arch = "aarch64")]
    let (done, words, bytes) = vertex_blocks(planes, out);
    #[cfg(not(target_arch = "aarch64"))]
    let (done, words, bytes) = (0, [0; 6], [0; 16]);
    vertices_from(planes, out, done, words, bytes);
    Some(())
}

/// One vertex at a time, from vertex `first`, after the values `words` and
/// `bytes` of the one before it.
fn vertices_from(planes: &[u8], out: &mut [u8], first: usize, mut words: [u16; 6], mut bytes: [u8; 16]) {
    let n = out.len() / STRIDE;
    if first == n {
        return;
    }
    let plane: [&[u8]; STRIDE] = std::array::from_fn(|k| &planes[k * n..][..n]);
    for (i, vertex) in out.chunks_exact_mut(STRIDE).enumerate().skip(first) {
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
}

/// The same, sixteen vertices at a time with NEON: prefix sum of each column in
/// a register, then the columns transposed into vertices. Returns the number of
/// vertices written and the last values, for the rest.
#[cfg(target_arch = "aarch64")]
fn vertex_blocks(planes: &[u8], out: &mut [u8]) -> (usize, [u16; 6], [u8; 16]) {
    use std::arch::aarch64::*;
    let n = out.len() / STRIDE;
    let blocks = n / 16;
    assert!(planes.len() >= n * STRIDE && out.len() >= n * STRIDE);
    // SAFETY: NEON is part of every aarch64 target. Column `k` is read in
    // `k * n .. k * n + 16 * blocks`, inside `STRIDE * n`; vertex `v < 16 *
    // blocks <= n` is written in `28 v .. 28 v + 28`.
    unsafe {
        let zero = vdupq_n_u8(0);
        let none = vdupq_n_u16(0);
        let mut last_word = [none; 6];
        let mut last_byte = [zero; 16];
        for block in 0..blocks {
            let i = 16 * block;
            let load = |k: usize| vld1q_u8(planes.as_ptr().add(k * n + i));
            // Four bytes of a vertex a column, four vertices a register.
            let mut columns = [[vdupq_n_u32(0); 4]; 7];
            let mut words = [[none; 2]; 6];
            for k in 0..6 {
                let (low, high) = (load(2 * k), load(2 * k + 1));
                for (half, z) in [vzip1q_u8(low, high), vzip2q_u8(low, high)].into_iter().enumerate() {
                    let z = vreinterpretq_u16_u8(z);
                    let sign = vsubq_u16(none, vandq_u16(z, vdupq_n_u16(1)));
                    let mut x = veorq_u16(vshrq_n_u16::<1>(z), sign);
                    x = vaddq_u16(x, vextq_u16::<7>(none, x));
                    x = vaddq_u16(x, vextq_u16::<6>(none, x));
                    x = vaddq_u16(x, vextq_u16::<4>(none, x));
                    x = vaddq_u16(x, last_word[k]);
                    last_word[k] = vdupq_laneq_u16::<7>(x);
                    words[k][half] = x;
                }
            }
            for c in 0..3 {
                for half in 0..2 {
                    let (a, b) = (words[2 * c][half], words[2 * c + 1][half]);
                    columns[c][2 * half] = vreinterpretq_u32_u16(vzip1q_u16(a, b));
                    columns[c][2 * half + 1] = vreinterpretq_u32_u16(vzip2q_u16(a, b));
                }
            }
            for c in 0..4 {
                let mut sums = [zero; 4];
                for (j, sum) in sums.iter_mut().enumerate() {
                    let k = 4 * c + j;
                    let mut x = load(12 + k);
                    x = vaddq_u8(x, vextq_u8::<15>(zero, x));
                    x = vaddq_u8(x, vextq_u8::<14>(zero, x));
                    x = vaddq_u8(x, vextq_u8::<12>(zero, x));
                    x = vaddq_u8(x, vextq_u8::<8>(zero, x));
                    x = vaddq_u8(x, last_byte[k]);
                    last_byte[k] = vdupq_laneq_u8::<15>(x);
                    *sum = x;
                }
                let [a, b, d, e] = sums;
                let first = [vzip1q_u8(a, b), vzip2q_u8(a, b)];
                let second = [vzip1q_u8(d, e), vzip2q_u8(d, e)];
                for half in 0..2 {
                    let (x, y) = (vreinterpretq_u16_u8(first[half]), vreinterpretq_u16_u8(second[half]));
                    columns[3 + c][2 * half] = vreinterpretq_u32_u16(vzip1q_u16(x, y));
                    columns[3 + c][2 * half + 1] = vreinterpretq_u32_u16(vzip2q_u16(x, y));
                }
            }
            for quad in 0..4 {
                let at = out.as_mut_ptr().add((i + 4 * quad) * STRIDE);
                // Bytes 0..16 then 12..28 of the four vertices.
                for (start, from) in [(0, 0), (12, 3)] {
                    let (a, b) = (columns[from][quad], columns[from + 1][quad]);
                    let (c, d) = (columns[from + 2][quad], columns[from + 3][quad]);
                    let t0 = vreinterpretq_u64_u32(vtrn1q_u32(a, b));
                    let t1 = vreinterpretq_u64_u32(vtrn2q_u32(a, b));
                    let t2 = vreinterpretq_u64_u32(vtrn1q_u32(c, d));
                    let t3 = vreinterpretq_u64_u32(vtrn2q_u32(c, d));
                    let rows = [vtrn1q_u64(t0, t2), vtrn1q_u64(t1, t3), vtrn2q_u64(t0, t2), vtrn2q_u64(t1, t3)];
                    for (v, row) in rows.into_iter().enumerate() {
                        vst1q_u8(at.add(v * STRIDE + start), vreinterpretq_u8_u64(row));
                    }
                }
            }
        }
        let words = last_word.map(|v| vgetq_lane_u16::<0>(v));
        let bytes = last_byte.map(|v| vgetq_lane_u8::<0>(v));
        (16 * blocks, words, bytes)
    }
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

    /// Characters: `tests/data/skin.*` (same command).
    const SKIN_PACKED: &[u8] = include_bytes!("../tests/data/skin.npk");
    const SKIN_RAW: &[u8] = include_bytes!("../tests/data/skin.raw");

    #[test]
    fn characters_decode_to_the_cooked_bytes() {
        assert_eq!(load(SKIN_PACKED).as_deref(), Some(SKIN_RAW));
        assert!(crate::character::Library::parse(SKIN_RAW).is_some());
    }

    /// What the engine does: the header and models alone, then the rest.
    #[test]
    fn the_head_of_the_characters_is_enough_to_read_them() {
        let start = u32_at(SKIN_RAW, 16).unwrap();
        let head = &SKIN_RAW[..start];
        let library = crate::character::Library::parse_head(head, SKIN_RAW.len()).unwrap();
        assert_eq!(library.geometry.0 as usize, start);
        assert_eq!((library.models.len(), library.textures.len()), (1, 1));
        let end = start + library.geometry.1 as usize;
        assert!(crate::character::Library::parse_head(head, end - 1).is_none(), "geometry past the file");
        assert!(crate::character::Library::parse_head(&head[..24], SKIN_RAW.len()).is_none(), "cut head");
    }

    #[test]
    fn a_damaged_characters_file_is_refused() {
        for length in 4..SKIN_PACKED.len() {
            assert!(load(&SKIN_PACKED[..length]).is_none(), "cut at {length}");
        }
        let mut bad = SKIN_PACKED.to_vec();
        for at in 0..bad.len() {
            for bit in 0..8 {
                bad[at] ^= 1 << bit;
                // A damaged signature reads the file as it is: the parser refuses it.
                let read = load(&bad);
                assert!(read.is_none_or(|b| crate::character::Library::parse(&b).is_none()), "byte {at} bit {bit}");
                bad[at] ^= 1 << bit;
            }
        }
    }

    /// Every length around the blocks of sixteen, against the plain decoder.
    /// Every cut of the sample into pieces gives the same bytes, whether they
    /// are written or handed over, packed or not.
    #[test]
    fn scattered_pieces_are_the_decoded_bytes() {
        for data in [PACKED, RAW] {
            for (step, gap) in [(1, 0), (7, 3), (28, 0), (255, 1), (256, 0), (257, 0), (1000, 500), (RAW.len(), 0)] {
                let mut out = vec![0; RAW.len()];
                let mut pieces = Vec::new();
                let (mut rest, mut at, mut taken) = (&mut out[..], 0, 0);
                while at < RAW.len() {
                    let length = step.min(RAW.len() - at);
                    let (head, tail) = rest.split_at_mut(length);
                    rest = tail;
                    let into = (pieces.len() % 2 == 0).then_some(head);
                    pieces.push(Piece { offset: at, length, into });
                    taken += length;
                    let skip = gap.min(RAW.len() - at - length);
                    rest = &mut std::mem::take(&mut rest)[skip..];
                    at += length + skip;
                }
                let spans: Vec<_> = pieces.iter().map(|p| (p.offset, p.length, p.into.is_none())).collect();
                let handed = Mutex::new(Vec::new());
                assert!(scatter(data, pieces, &|i, b| handed.lock().unwrap().push((i, b.to_vec()))));
                let handed = handed.into_inner().unwrap();
                assert_eq!(handed.len(), spans.iter().filter(|s| s.2).count());
                for (i, bytes) in handed {
                    assert_eq!(bytes, RAW[spans[i].0..][..spans[i].1], "step {step} piece {i}");
                }
                for &(at, length, handed) in &spans {
                    if !handed {
                        assert_eq!(out[at..at + length], RAW[at..at + length], "step {step} at {at}");
                    }
                }
                assert!(taken > 0);
            }
        }
    }

    #[test]
    fn wrong_pieces_and_cut_files_are_refused() {
        let none = |_: usize, _: &[u8]| {};
        let piece = |offset, length| Piece { offset, length, into: None };
        // An empty section may share its offset with the next one.
        assert!(scatter(PACKED, vec![piece(10, 10), piece(10, 0), piece(20, 1)], &none));
        assert!(!scatter(PACKED, vec![piece(0, RAW.len() + 1)], &none));
        assert!(!scatter(PACKED, vec![piece(10, 10), piece(19, 1)], &none));
        assert!(!scatter(PACKED, vec![piece(usize::MAX, 2)], &none));
        for n in 4..PACKED.len() {
            assert!(!scatter(&PACKED[..n], vec![piece(0, 1)], &none), "{n}");
        }
    }

    /// A damaged table with an empty segment in the middle of a piece.
    #[test]
    fn an_empty_segment_does_not_panic() {
        let mut data = b"NPK1".to_vec();
        data.extend(3u32.to_le_bytes());
        data.extend(8u64.to_le_bytes());
        for (at, length) in [(0u64, 4u32), (4, 0), (4, 4)] {
            data.extend(at.to_le_bytes());
            for v in [length, length, STORED, 0] {
                data.extend(v.to_le_bytes());
            }
        }
        data.extend([1, 2, 3, 4, 5, 6, 7, 8]);
        let handed = Mutex::new(Vec::new());
        let piece = Piece { offset: 0, length: 8, into: None };
        assert!(scatter(&data, vec![piece], &|_, b| handed.lock().unwrap().extend_from_slice(b)));
        assert_eq!(handed.into_inner().unwrap(), [1, 2, 3, 4, 5, 6, 7, 8]);
    }

    #[test]
    fn scattering_a_damaged_file_does_not_panic() {
        for at in 0..PACKED.len() {
            let mut bad = PACKED.to_vec();
            bad[at] ^= 0x55;
            let piece = Piece { offset: 0, length: RAW.len(), into: None };
            scatter(&bad, vec![piece], &|_, _| {});
        }
    }

    #[test]
    fn blocks_and_single_vertices_agree() {
        let mut seed = 1u32;
        for n in (0..70).chain([1000, 4097]) {
            let planes: Vec<u8> = (0..n * STRIDE)
                .map(|_| {
                    seed = seed.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
                    (seed >> 24) as u8
                })
                .collect();
            let (mut fast, mut plain) = (vec![0; n * STRIDE], vec![0; n * STRIDE]);
            vertices(&planes, &mut fast).unwrap();
            vertices_from(&planes, &mut plain, 0, [0; 6], [0; 16]);
            assert_eq!(fast, plain, "{n} vertices");
        }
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
