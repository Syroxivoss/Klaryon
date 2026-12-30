//! Statistics for an already tokenized document. Zero separates runs.

pub mod density;

use std::collections::HashSet;
use std::mem::size_of;
use std::panic::catch_unwind;
use std::slice;

/// Count all windows and distinct five-ID tuples. A tuple can recur across runs.
pub fn count_windows(words: &[u64]) -> (usize, usize) {
    let mut distinct = HashSet::new();
    let mut total = 0;
    for run in words.split(|&id| id == 0) {
        for window in run.windows(5) {
            let mut key = [0_u64; 5];
            key.copy_from_slice(window);
            distinct.insert(key);
            total += 1;
        }
    }
    (total, distinct.len())
}

/// Return 0 on success, 1 for detected invalid arguments or 2 for a caught panic.
/// Output values are written only on success.
///
/// # Safety
/// For nonzero length, words must point to len initialized, aligned u64 values
/// in one allocation, readable and unchanged during this call. A null pointer
/// is valid for empty input. Outputs must be distinct aligned writable usize
/// locations outside the input. The caller owns all buffers.
#[no_mangle]
pub unsafe extern "C" fn klaryon_windows_v1(
    words: *const u64,
    len: usize,
    total: *mut usize,
    distinct: *mut usize,
) -> i32 {
    if total.is_null()
        || distinct.is_null()
        || total == distinct
        || !total.is_aligned()
        || !distinct.is_aligned()
        || len > isize::MAX as usize / size_of::<u64>()
        || (len > 0 && (words.is_null() || !words.is_aligned()))
    {
        return 1;
    }

    let input: &[u64] = if len == 0 {
        &[]
    } else {
        // SAFETY: the caller guarantees allocation validity and initialized data.
        unsafe { slice::from_raw_parts(words, len) }
    };
    match catch_unwind(|| count_windows(input)) {
        Ok((n, unique)) => {
            // SAFETY: both output locations are writable under the caller contract.
            unsafe {
                total.write(n);
                distinct.write(unique);
            }
            0
        }
        Err(_) => 2,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::ptr;

    #[test]
    fn short_runs_never_combine() {
        assert_eq!(count_windows(&[]), (0, 0));
        assert_eq!(count_windows(&[0, 1, 2, 3, 4, 0, 0, 5, 6, 7, 8, 0]), (0, 0));
    }

    #[test]
    fn repeated_and_overlapping_windows_count_once_per_distinct_tuple() {
        assert_eq!(count_windows(&[7; 8]), (4, 1));
        assert_eq!(count_windows(&[1, 2, 3, 4, 5, 6, 0, 1, 2, 3, 4, 5]), (3, 2));
        assert_eq!(count_windows(&[1, 2, 3, 4, 5, 0, 5, 4, 3, 2, 1]), (2, 2));
    }

    #[test]
    fn ffi_supports_empty_inputs_and_full_width_ids() {
        let (mut n, mut unique) = (42, 42);
        let data = [u64::MAX, 1, 2, 3, 4, 5];
        unsafe {
            assert_eq!(klaryon_windows_v1(ptr::null(), 0, &mut n, &mut unique), 0);
            assert_eq!((n, unique), (0, 0));
            assert_eq!(
                klaryon_windows_v1(data.as_ptr(), data.len(), &mut n, &mut unique),
                0
            );
            assert_eq!((n, unique), (2, 2));
        }
    }

    #[test]
    fn ffi_rejects_invalid_arguments_without_writing() {
        let (mut n, mut unique) = (42_usize, 24_usize);
        let out: *mut usize = &mut n;
        unsafe {
            assert_eq!(klaryon_windows_v1(ptr::null(), 1, out, &mut unique), 1);
            assert_eq!(klaryon_windows_v1(ptr::null(), 0, out, out), 1);
            assert_eq!(klaryon_windows_v1(ptr::null(), 0, out, ptr::null_mut()), 1);
            assert_eq!(
                klaryon_windows_v1(ptr::null(), usize::MAX, out, &mut unique),
                1
            );
        }
        assert_eq!((n, unique), (42, 24));
    }
}
