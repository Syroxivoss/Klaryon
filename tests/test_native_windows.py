"""Exercise the Python reference and harness without compiling or loading Rust."""

from unittest import TestCase
from unittest.mock import patch

from experiments import native_windows as native


def _stub(packed, length, total, distinct):
    """Independent streaming counter implementing the callable test interface."""
    window, seen = [], set()
    for i in range(length):
        if not packed[i]:
            window.clear()
            continue
        window.append(packed[i])
        if len(window) >= 5:
            total[0] += 1
            seen.add(tuple(window[-5:]))
    distinct[0] = len(seen)
    return 0


class NativeWindowTests(TestCase):
    def test_short_repeated_and_separated_windows(self):
        for words, expected in [
            ([], (0, 0)), ([1, 2, 3, 4], (0, 0)), ([9] * 7, (3, 1)),
            ([1, 2, 3, 0, 4, 5, 6], (0, 0)), ([1, 2, 3, 4, 5, 0] * 3, (3, 1)),
            ([1, 2, 3, 4, 5, 0, 5, 4, 3, 2, 1], (2, 2)),
        ]:
            self.assertEqual(native.count_windows(words), expected)

    def test_harness_preserves_all_64_bits(self):
        words = [1, 2, 3, 4, (1 << 64) - 1, 0, 1, 2, 3, 4, (1 << 32) - 1]
        self.assertEqual(native._call(_stub, native._pack(words)), (2, 2))

    def test_bounded_cases_are_deterministic(self):
        one = native._verify(_stub)
        self.assertEqual(one, native._verify(_stub))
        self.assertEqual(one["cases"], 104)
        self.assertGreater(one["windows"], 0)

    def test_failed_status_or_mismatch_aborts_comparison(self):
        with self.assertRaisesRegex(RuntimeError, "status 2"):
            native._verify(lambda *_: 2)
        with self.assertRaisesRegex(RuntimeError, "mismatch"):
            native._verify(lambda *_: 0)

    def test_no_automatic_library_search(self):
        with patch.object(native.Path, "is_file", return_value=False), patch.object(native.ct, "CDLL") as load:
            with self.assertRaises(FileNotFoundError):
                native._load()
            load.assert_not_called()
