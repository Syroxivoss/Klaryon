//! Integer counts for the document density audit.

use std::collections::HashSet;
use std::panic::catch_unwind;
use std::slice;

const WIDTH: usize = 50;
// The caller limits prose to 262,144 characters and inserts at most one
// sentence boundary per word. No allocation depends on an unbounded word ID.
const LIMIT: usize = 2 * 262_144;

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
#[repr(C)]
pub struct Counts {
    pub words: u64,
    pub trigrams: u64,
    pub unique_trigrams: u64,
    pub distinct_sum: u64,
}

/// Count trigrams within sentences and distinct IDs in every full vocabulary
/// window across the document. IDs are local to one document and start at 1.
/// Return None for oversized input or an ID greater than the buffer length.
pub fn count(ids: &[u32]) -> Option<Counts> {
    if ids.len() > LIMIT {
        return None;
    }
    let mut counts = Counts::default();
    let mut frequency = vec![0_u8; ids.len() + 1];
    let mut recent = [0_usize; WIDTH];
    let mut slot = 0;
    let mut distinct = 0_u64;
    let mut triples = HashSet::new();
    for run in ids.split(|&id| id == 0) {
        for &word in run {
            let id = word as usize;
            if id > ids.len() {
                return None;
            }
            let old = recent[slot];
            if old != 0 {
                frequency[old] -= 1;
                if frequency[old] == 0 {
                    distinct -= 1;
                }
            }
            if frequency[id] == 0 {
                distinct += 1;
            }
            frequency[id] += 1;
            recent[slot] = id;
            slot = (slot + 1) % WIDTH;
            counts.words += 1;
            if counts.words >= WIDTH as u64 {
                counts.distinct_sum += distinct;
            }
        }
        for words in run.windows(3) {
            triples.insert([words[0], words[1], words[2]]);
            counts.trigrams += 1;
        }
    }
    counts.unique_trigrams = triples.len() as u64;
    Some(counts)
}

/// Return 0 on success, 1 for invalid arguments or 2 on a caught panic.
/// Only successful calls write the four output counts.
///
/// # Safety
/// For nonempty input, ids points to len aligned, readable u32 values in a
/// single allocation. The values must stay unchanged for this call. The
/// output must point to a writable, aligned Counts outside that allocation.
#[no_mangle]
pub unsafe extern "C" fn klaryon_density_v1(
    ids: *const u32,
    len: usize,
    output: *mut Counts,
) -> i32 {
    if len > LIMIT
        || output.is_null()
        || !output.is_aligned()
        || (len != 0 && (ids.is_null() || !ids.is_aligned()))
    {
        return 1;
    }
    let input = if len == 0 {
        &[]
    } else {
        // SAFETY: The caller provides a valid buffer and its size is bounded.
        unsafe { slice::from_raw_parts(ids, len) }
    };
    match catch_unwind(|| count(input)) {
        Ok(Some(result)) => {
            // SAFETY: The caller owns a separate, writable Counts value.
            unsafe { output.write(result) };
            0
        }
        Ok(None) => 1,
        Err(_) => 2,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::ptr;

    fn reference(data: &[u32]) -> Counts {
        let words: Vec<u32> = data.iter().copied().filter(|&id| id != 0).collect();
        let triples: Vec<_> = data.windows(3).filter(|s| !s.contains(&0)).collect();
        Counts {
            words: words.len() as u64,
            trigrams: triples.len() as u64,
            unique_trigrams: triples.iter().copied().collect::<HashSet<_>>().len() as u64,
            distinct_sum: words
                .windows(WIDTH)
                .map(|w| w.iter().collect::<HashSet<_>>().len() as u64)
                .sum(),
        }
    }

    #[test]
    fn trigrams_reset_but_vocabulary_windows_continue() {
        let words = [1, 2, 0, 3, 4, 0].repeat(15);
        let stats = count(&words).unwrap();
        assert_eq!(stats.trigrams, 0);
        assert_eq!(stats.words, 60);
        assert_eq!(stats.distinct_sum, 44);
        assert_eq!(count(&[1, 2, 3, 0, 1, 2, 3]).unwrap().unique_trigrams, 1);
    }

    #[test]
    fn first_and_last_full_windows_match_reference() {
        for size in [0, 1, 2, 3, 49, 50, 51, 99, 100, 101, 1001] {
            for period in [1, 3, 49, 50, 51, 75] {
                let ids: Vec<_> = (0..size).map(|n| n % period + 1).collect();
                assert_eq!(count(&ids), Some(reference(&ids)));
            }
        }
    }

    #[test]
    fn irregular_boundaries_and_high_ids_match_reference() {
        for step in 1..25 {
            let input: Vec<_> = (1..=321)
                .map(|i| if i % step == 0 { 0 } else { (i * 19) % 321 + 1 })
                .collect();
            assert_eq!(count(&input), Some(reference(&input)));
        }
    }

    #[test]
    fn strict_length_and_id_bounds() {
        assert_eq!(count(&[2]), None);
        assert_eq!(count(&[0, 1, u32::MAX]), None);
        assert_eq!(count(&vec![0; LIMIT + 1]), None);
        let stats = count(&vec![1; LIMIT]).unwrap();
        assert_eq!(stats.trigrams, LIMIT as u64 - 2);
        assert_eq!(stats.unique_trigrams, 1);
        assert_eq!(stats.distinct_sum, (LIMIT - WIDTH + 1) as u64);
    }

    #[test]
    fn ffi_success_and_rejection_are_atomic() {
        let data = [3, 2, 1, 0, 3, 2, 1];
        let invalid = [3, 2];
        let mut result = Counts::default();
        unsafe {
            assert_eq!(
                klaryon_density_v1(data.as_ptr(), data.len(), &mut result),
                0
            );
            let saved = result;
            assert_eq!(saved, reference(&data));
            assert_eq!(klaryon_density_v1(ptr::null(), 1, &mut result), 1);
            assert_eq!(klaryon_density_v1(ptr::null(), 0, ptr::null_mut()), 1);
            assert_eq!(
                klaryon_density_v1(data.as_ptr(), usize::MAX, &mut result),
                1
            );
            assert_eq!(klaryon_density_v1(invalid.as_ptr(), 2, &mut result), 1);
            assert_eq!(result, saved);
            assert_eq!(klaryon_density_v1(ptr::null(), 0, &mut result), 0);
            assert_eq!(result, Counts::default());
        }
    }
}
