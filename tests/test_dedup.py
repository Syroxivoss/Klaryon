from collections import Counter
from itertools import product
import random
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from klaryon.dedup import Deduplicator, Duplicate, _shingles, _verified_overlap


# Test fixture only. Isolated typo, extra paragraphs and punctuation exercise
# different decision paths without relying on an external corpus.
ARTICLE = (
    "The town library opened its reading room on Tuesday morning after a long "
    "winter of repairs. Visitors found wooden desks near the windows and a "
    "quiet corner filled with maps of the valley. Inside the entrance, volunteers "
    "had arranged the donated books in several distinct collections. Local "
    "students gathered around the central table to discuss plans for their "
    "next visit while staff answered questions from the youngest readers."
)
TYPO = ARTICLE.replace("windows", "windws")


class DedupTests(unittest.TestCase):
    def check_window_counts(self, source, target):
        def encode(words):
            return b"".join(w.to_bytes(8, "little") for w in words)

        def counts(words):
            return Counter(tuple(words[i:i + 4]) for i in range(len(words) - 3))

        left, right = counts(source), counts(target)
        maximum = max(len(source), len(target)) - 3
        expected = (left & right).total() / maximum
        actual = _verified_overlap(
            Counter(_shingles(encode(source))), Counter(_shingles(encode(target))),
            len(source) - 3, maximum,
        )
        if expected < 0.9:
            self.assertLess(actual, 0.9)
        else:
            self.assertEqual(actual, expected)

    def test_cached_counts_evict_by_size_and_are_cleared_on_exit(self):
        def packed(offset, size):
            return b"".join(i.to_bytes(8, "little") for i in range(offset, offset + size))

        with patch("klaryon.dedup._CACHE_WINDOWS", 6), Deduplicator() as index:
            first = index._counts(1, packed(0, 6))
            index._counts(2, packed(10, 6))
            self.assertIs(index._counts(1, packed(0, 6)), first)
            index._counts(3, packed(20, 6))
            self.assertEqual(list(index._windows), [1, 3])
            self.assertEqual(index._used, 6)
            self.assertEqual(len(index._counts(4, packed(30, 15))), 12)
            self.assertEqual(list(index._windows), [1, 3])
            self.assertEqual(index._used, 6)
        self.assertFalse(index._windows)
        self.assertEqual(index._used, 0)

    def test_threshold_handles_multiplicity_in_both_directions(self):
        counts = Counter({"a": 80, "b": 20})
        for n in (9, 10, 11):
            other = Counter({"a": 80 - n, "b": 20 + n})
            for left, right in ((counts, other), (other, counts)):
                result = _verified_overlap(left, right, 100, 100)
                self.assertEqual(result, (100 - n) / 100 if n <= 10 else 0.0)

    def test_overlap_preserves_multiplicities_in_every_short_binary_pair(self):
        series = list(product((0, 1), repeat=6))
        for source, target in product(series, repeat=2):
            self.check_window_counts(source, target)

    def test_insertions_deletions_and_edits_near_both_edges(self):
        rng = random.Random(9821)
        for size in (4, 5, 7, 32, 50, 51, 360, 8192):
            original = rng.choices([0, 1, 255, 256, 1 << 63], k=size)
            for pos in sorted({0, 1, 2, 3, size // 2, size - 3, size - 2, size - 1, size}):
                inserted = original[:pos] + [1, 256] + original[pos:]
                self.check_window_counts(original, inserted)
                self.check_window_counts(inserted, original)
                if pos < size:
                    edited = original.copy()
                    edited[pos] = 2**64 - 1
                    self.check_window_counts(original, edited)
                    edited[-pos - 1] = 19
                    self.check_window_counts(edited, original)

    def test_ignore_empty_and_match_even_short_exact_copies(self):
        with Deduplicator() as index:
            self.assertIsNone(index.check("blank", ""))
            self.assertIsNone(index.check("tabs", " \t\n"))
            self.assertIsNone(index.check("a", "Café   now open.\r\n"))
            self.assertEqual(
                index.check("b", "Cafe\u0301 now open."), Duplicate("a", "exact", 1.0)
            )
            self.assertIsNone(index.check("c", "Café now open?"))

    def test_near_copy_reports_verified_similarity_and_first_match(self):
        with Deduplicator() as index:
            self.assertIsNone(index.check("first", ARTICLE))
            for doc_id in ("second", "third"):
                duplicate = index.check(doc_id, TYPO)
                self.assertEqual(duplicate.of, "first")
                self.assertEqual(duplicate.kind, "near")
                self.assertGreaterEqual(duplicate.similarity, 0.9)
                self.assertLess(duplicate.similarity, 1.0)

    def test_disable_near_matching(self):
        with Deduplicator(near=False) as index:
            self.assertIsNone(index.check("a", ARTICLE))
            self.assertIsNone(index.check("b", TYPO))
            self.assertEqual(index.check("c", TYPO), Duplicate("b", "exact", 1.0))

    def test_one_word_or_punctuation_change_is_not_a_typo_by_default(self):
        for replacement in ("Thursday", "Tuesday?", "tuesday", "October", "later",
                            "Tuesday afternoon", "2025", "the first"):
            changed = ARTICLE.replace("Tuesday", replacement)
            for a, b in ((ARTICLE, changed), (changed, ARTICLE)):
                with self.subTest(replacement=replacement), Deduplicator() as index:
                    self.assertIsNone(index.check("original", a))
                    self.assertIsNone(index.check("revised", b))
                    self.assertEqual(index.check("copy", b), Duplicate("revised", "exact", 1.0))

    def test_typo_checks_are_symmetric_and_keep_word_ends_and_case(self):
        for word, expected in (("windws", True), ("windowsill", False), ("window", False),
                               ("Windows", False), ("wndows", False), ("windaws", False),
                               ("windwos", False), ("windws!", False), ("windws.", False)):
            revision = ARTICLE.replace("windows", word)
            for a, b in ((ARTICLE, revision), (revision, ARTICLE)):
                with self.subTest(word=word), Deduplicator() as index:
                    self.assertIsNone(index.check("a", a))
                    self.assertEqual(bool(index.check("b", b)), expected)

    def test_two_edits_never_hide_behind_high_overlap(self):
        extra = "The volunteers kept additional reading materials beside the entrance."
        first = ARTICLE + " " + extra
        second = TYPO + " " + extra.replace("reading", "writing")
        with Deduplicator() as index:
            self.assertIsNone(index.check("first", first))
            self.assertIsNone(index.check("second", second))

    def test_only_inner_apostrophes_are_typographic_variants(self):
        with Deduplicator() as index:
            text = ARTICLE.replace("town library", "town's library")
            self.assertIsNone(index.check("first", text))
            self.assertEqual(index.check("variant", text.replace("'", "’")).kind, "near")
            self.assertIsNone(index.check("changed", text.replace("'", "")))

    def test_keep_critical_changes_and_additions(self):
        pairs = [
            (ARTICLE + " 42.", ARTICLE + " 43."),
            (ARTICLE, ARTICLE.replace("had arranged", "had not arranged")),
            (ARTICLE + " Go now.", ARTICLE + " Don't go now."),
            (ARTICLE + " https://a.com", ARTICLE + " https://b.com"),
            (ARTICLE + "\na = b + c", ARTICLE + "\na = b - c"),
            (ARTICLE, ARTICLE + "\n\nRevised edition."),
            (ARTICLE, ARTICLE + " Another reading room is due to open in spring."),
        ]
        for first, second in pairs:
            with self.subTest(change=second[-30:]), Deduplicator() as index:
                self.assertIsNone(index.check("a", first))
                self.assertIsNone(index.check("b", second))

    def test_code_indentation_survives_exact_match(self):
        with Deduplicator() as index:
            original = "if ready:\n    a = b\n    c = d"
            self.assertIsNone(index.check("a", original))
            self.assertIsNone(index.check("b", original.replace("    c", "c")))
            self.assertEqual(index.check("c", original).of, "a")

    def test_shared_prefix_is_not_enough(self):
        with Deduplicator() as index:
            self.assertIsNone(index.check("a", ARTICLE))
            changed = ARTICLE[:200] + " Every team wrote a different report. " * 8
            self.assertIsNone(index.check("b", changed))

    def test_disk_index_commit_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "dedup.sqlite")
            with Deduplicator(path=path) as index:
                self.assertIsNone(index.check("a", ARTICLE))
            with self.assertRaises(InterruptedError), Deduplicator(path=path) as index:
                self.assertEqual(index.check("b", TYPO).of, "a")
                self.assertIsNone(index.check("c", "New book."))
                raise InterruptedError
            with Deduplicator(path=path) as index:
                self.assertIsNone(index.check("d", "New book."))
                self.assertEqual(index.check("e", ARTICLE).of, "a")
