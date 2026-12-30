"""Independent checks for paired extraction metrics with no external data."""
from random import Random
import unittest

from experiments.paired_metrics import Counts, Pair, paired_summary, _quantile
from klaryon.benchmark import _score, _windows, _WORDS, score_pairs


def _counts(expected, produced):
    a, b = _windows(_WORDS.findall(expected)), _windows(_WORDS.findall(produced))
    return Counts((a & b).total(), b.total(), _score(_WORDS.findall(expected), produced, 0.0).exact)


class PairedMetricTests(unittest.TestCase):
    def test_agree_with_official_macro_and_empty_predictions(self):
        pages = [("a b c d", "a b c d", "e f g h"),
                 ("a b c d e f", "a b c d", "a b c d e f g"),
                 ("a b c d e f g h i", "", "a b c d e f g"),
                 ("東京 için ek", "東京 için ek!", "ek")]
        pairs = [Pair(_windows(_WORDS.findall(ref)).total(), _counts(ref, x), _counts(ref, y), 1)
                 for ref, x, y in pages]
        report = paired_summary(pairs, seed=123)
        self.assertEqual(report["draws"], 1000)
        self.assertEqual(report["empty"], {"candidate": 1, "baseline": 0})
        for j, method in enumerate(("candidate", "baseline"), 1):
            values = score_pairs([(page[0], page[j]) for page in pages])
            for metric in ("precision", "recall", "f1"):
                self.assertEqual(report["estimates"][method][metric], values[metric])
            self.assertEqual(report["estimates"][method]["exact"], values["accuracy"])
        self.assertEqual(report["estimates"]["candidate"]["zero_precision"], 0.75)

    def test_estimate_is_harmonic_mean_of_two_means(self):
        pairs = [Pair(9, Counts(1, 1, False), Counts(0, 0, False), 1),
                 Pair(1, Counts(1, 9, False), Counts(1, 1, True), 2)]
        scores = paired_summary(pairs, seed=8, draws=5)["estimates"]
        self.assertAlmostEqual(scores["candidate"]["f1"], 5 / 9)
        self.assertAlmostEqual(scores["baseline"]["f1"], 2 / 3)
        self.assertAlmostEqual(scores["baseline"]["zero_f1"], 0.5)
        self.assertAlmostEqual(scores["difference"]["f1"], -1 / 9)

    def test_pairing_keeps_identical_arms_together(self):
        pairs = [Pair(n, Counts(1, n, n == 1), Counts(1, n, n == 1), n) for n in range(1, 10)]
        a = paired_summary(pairs, seed=42, draws=101)
        self.assertEqual(a, paired_summary(pairs, seed=42, draws=101))
        self.assertLess(*a["intervals"]["candidate"]["f1"])
        self.assertEqual(a["intervals"]["difference"]["f1"], [0.0, 0.0])

    def test_repeated_clusters_retain_all_their_pages(self):
        good, bad = Counts(1, 1, True), Counts(0, 1, False)
        pairs = [Pair(1, good, bad, 7), Pair(1, good, bad, 7), Pair(1, bad, good, 2)]
        draws = 119
        stats = paired_summary(pairs, seed=8, draws=draws, clustered=True)
        self.assertEqual(stats["units"], 2)
        self.assertEqual(stats["pages"], 3)
        self.assertAlmostEqual(stats["estimates"]["difference"]["f1"], 1 / 3)
        # Enumerate the sampled groups independently of the estimator.
        for seed in range(9):
            rng = Random(seed)
            chosen = [rng.randrange(2), rng.randrange(2)]
            count = chosen.count(0)
            expected = (2 * count - (2 - count)) / (2 * count + (2 - count))
            point = paired_summary(pairs, seed=seed, draws=1, clustered=True)
            self.assertAlmostEqual(point["intervals"]["difference"]["f1"][0], expected)
        self.assertEqual(stats["intervals"]["difference"]["f1"], [-1.0, 1.0])
        for cluster in (True, False):
            alone = paired_summary(pairs[:1], seed=42, draws=2, clustered=cluster)
            self.assertEqual(alone["intervals"]["difference"]["recall"], [1.0, 1.0])

    def test_linear_interpolation_and_reversed_arms(self):
        self.assertAlmostEqual(_quantile([1, 2, 3, 7], 0.25), 1.75)
        self.assertAlmostEqual(_quantile([1, 2, 3, 7], 0.975), 6.7)
        pairs = [Pair(10, Counts(k, 10, False), Counts(3, 10, False), k % 4) for k in (1, 2, 4, 5, 6)]
        reversed_pairs = [Pair(p.reference, p.baseline, p.candidate, p.cluster) for p in pairs]
        left = paired_summary(pairs, seed=92, draws=103)
        right = paired_summary(reversed_pairs, seed=92, draws=103)
        for metric, (lo, hi) in left["intervals"]["difference"].items():
            a, b = right["intervals"]["difference"][metric]
            self.assertAlmostEqual(lo, -b)
            self.assertAlmostEqual(hi, -a)

    def test_reject_unmatched_counts_and_empty_datasets(self):
        with self.assertRaises(ValueError):
            paired_summary([], seed=99)
        for bad in (Counts(2, 1, False), Counts(-1, 1, False), Counts(0, 2, True),
                    Counts(0, 0, True), Counts(2, 2, True), Counts(0, 1, 1)):
            with self.assertRaises(ValueError):
                paired_summary([Pair(1, bad, bad, 9)], seed=1, draws=5)
        pair = Pair(1, Counts(1, 1, True), Counts(1, 1, True), 0)
        for draws in (0, -1, 1.5, True):
            with self.assertRaises(ValueError):
                paired_summary([pair], seed=5, draws=draws)
