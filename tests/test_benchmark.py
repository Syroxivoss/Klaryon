"""Check matching, aggregation and failure handling without a network or corpus."""

import gzip
import json
from pathlib import Path
import tempfile
import unittest

from klaryon.benchmark import evaluate, score_pairs


class ScoringTests(unittest.TestCase):
    def test_multiplicity_and_case(self):
        result = score_pairs([("A A A A A", "A A A A")])
        self.assertEqual(result["precision"], 1.0)
        self.assertEqual(result["recall"], 0.5)
        self.assertAlmostEqual(result["f1"], 2 / 3)
        self.assertEqual(score_pairs([("A B C D", "a B C D")])["f1"], 0.0)

    def test_short_unicode_and_punctuation(self):
        self.assertEqual(score_pairs([("café?  menu!", "café menu")])["accuracy"], 1.0)
        self.assertEqual(score_pairs([("a b c", "a b c d")])["f1"], 0.0)
        self.assertEqual(score_pairs([("a b c d", "a b c d e")])["precision"], 0.5)

    def test_harmonic_mean_of_macro_scores(self):
        # First page has no prediction. Its recall is zero. Precision is
        # undefined there and omitted from the precision average only.
        scores = score_pairs([("one", ""), ("a b c d e f g", "a b c d e f g")])
        self.assertEqual(set(scores), {"precision", "recall", "f1", "accuracy"})
        self.assertEqual(scores["precision"], 1.0)
        self.assertEqual(scores["recall"], 0.5)
        self.assertAlmostEqual(scores["f1"], 2 / 3)
        self.assertEqual(scores["accuracy"], 0.5)

    def test_degenerate_data(self):
        with self.assertRaises(ValueError):
            score_pairs([])
        self.assertEqual(score_pairs([("one", "")])["f1"], 0.0)
        self.assertEqual(score_pairs([("one", "two")])["f1"], 0.0)


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "html").mkdir()
        self.truth = self.root / "ground-truth.json"
        pages = {"a": "visible", "b": "résumé", "c": "test"}
        self.truth.write_text(json.dumps({
            key: {"articleBody": body, "url": "https://example.org/"}
            for key, body in pages.items()
        }), encoding="utf-8")
        for key, body in pages.items():
            (self.root / "html" / f"{key}.html.gz").write_bytes(
                gzip.compress(f"<p>{body}</p>".encode("utf-8"))
            )

    def test_multi_mode_and_no_raw_data(self):
        report = evaluate(self.root, {
            "control": lambda html: "visible",
            "variant": lambda html: "résumé",
            "empty": lambda html: "",
        })
        self.assertEqual(report["pages"], 3)
        self.assertEqual(report["modes"]["empty"]["empty_predictions"], 3)
        self.assertGreaterEqual(report["modes"]["empty"]["pages_per_second"], 0)
        self.assertEqual(report["comparisons"][0], {
            "mode": "variant", "baseline": "control", "wins": 1, "ties": 1,
            "losses": 1, "delta_f1": 0.0,
        })
        self.assertEqual(report["records"][1], {
            "id": "b", "f1": {"control": 0, "variant": 1, "empty": 0},
        })
        serialized = json.dumps(report, allow_nan=False, ensure_ascii=False)
        for term in ("visible", "résumé", "example.org", "<p>"):
            self.assertNotIn(term, serialized)

    def test_subset_and_input_validation(self):
        modes = {"trial": lambda html: "résumé"}
        (self.root / "html" / "a.html.gz").unlink()
        report = evaluate(self.root, modes, record_ids={"b"})
        self.assertEqual(report["pages"], 1)
        self.assertEqual(report["modes"]["trial"]["f1"], 1.0)
        self.assertEqual(report["comparisons"], [])
        for bad in (set(), {"x"}, {"b", "x"}):
            with self.assertRaises(ValueError):
                evaluate(self.root, modes, record_ids=bad)
        with self.assertRaisesRegex(ValueError, "page a"):
            evaluate(self.root, modes)

    def test_reject_bad_fixtures_and_extractors(self):
        with self.assertRaises(ValueError):
            evaluate(self.root, {})
        with self.assertRaisesRegex(ValueError, "bad failed on page a"):
            evaluate(self.root, {"bad": lambda html: 1 / 0})
        with self.assertRaises(TypeError):
            evaluate(self.root, {"bad": lambda html: None})
        for data in ("{}", '{"x":{},"x":{}}', '{"../x":{}}', '{"a":{"articleBody":3}}'):
            self.truth.write_text(data, encoding="utf-8")
            with self.assertRaises(ValueError):
                evaluate(self.root, {"mode": str})


if __name__ == "__main__":
    unittest.main()
