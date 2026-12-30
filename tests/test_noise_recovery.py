"""Controls for inserted extraction artifacts, never using external examples."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from experiments import noise_recovery as recovery


PROSE = "I did not approve the use of those 42 documents."


class RecoveryTests(unittest.TestCase):
    def test_two_positions_per_case_and_exact_recovery(self):
        report = recovery.measure(iter([PROSE]))
        self.assertEqual(report["natural"]["changed_articles"], 0)
        self.assertEqual(report["wrap_only"], {"trials": 2, "default_changed": 0, "review_changed": 0})
        self.assertEqual(set(report["injected"]), {"menu_and_page", "page_counter", "subtitle_timecode"})
        for case in report["injected"].values():
            self.assertEqual(case["trials"], 2)
            self.assertEqual(case["restored_and_reviewed"], 2)
            self.assertEqual(case["default_text_restored"], 0)
            self.assertEqual(case["number_loss"] + case["negation_loss"], 0)
        self.assertNotIn("approve", json.dumps(report))

    def test_untouched_changes_and_skips_are_visible(self):
        corpus = [f"{PROSE}\nPage 8 of 20\nThe two copies are still different.",
                  "Too short.\n\nA stray label\n\n# A heading",
                  "Contact author@example.org for more details about this project."]
        report = recovery.measure(corpus)
        self.assertEqual(report["natural"], {
            "articles": 3, "changed_articles": 1, "paragraphs": 4,
            "eligible": 1, "short": 1, "masked": 1, "excluded_by_filter": 1,
        })
        self.assertNotIn("example.org", json.dumps(report))

    def test_wrap_only_failures_stay_in_the_denominator(self):
        report = recovery.measure(["The project began 2020. Two other facts remain unchanged."])
        self.assertEqual(report["wrap_only"], {"trials": 2, "default_changed": 1, "review_changed": 1})
        for case in report["injected"].values():
            self.assertEqual(case["trials"], 2)
            self.assertEqual(case["number_loss"], 1)
            self.assertEqual(case["matches_wrapped_control"], 2)
            self.assertEqual(case["restored_and_reviewed"], 1)

    def test_wrapped_prose_uses_fixed_probes_and_counts_layout_changes_separately(self):
        corpus = ["The project began 2020. Two other facts remain unchanged.",
                  "- First entry in a list with many words.\n- Second entry."]
        original = recovery.measure(corpus)
        wrapped = recovery.measure(corpus, wrapped_prose=True)
        self.assertNotIn("wrapped_prose", original)
        self.assertEqual(original["natural"], wrapped["natural"])
        self.assertEqual(wrapped["natural"]["eligible"], 1)
        self.assertEqual(wrapped["wrapped_prose"], {
            "changed_articles": 1, "number_loss": 0, "negation_loss": 0, "word_loss": 0,
        })
        self.assertEqual(wrapped["natural"]["changed_articles"], 0)
        self.assertEqual(wrapped["wrap_only"], {"trials": 2, "default_changed": 0, "review_changed": 0})
        for case in wrapped["injected"].values():
            self.assertEqual(case["trials"], 2)
            self.assertEqual(case["number_loss"], 0)
            self.assertEqual(case["restored_and_reviewed"], 2)

    def test_text_alone_is_insufficient_and_marker_counts_include_repetitions(self):
        from klaryon import filter_document
        clean_only = filter_document(PROSE)
        with patch.object(recovery, "filter_document", return_value=clean_only):
            report = recovery.measure([PROSE])
        for case in report["injected"].values():
            self.assertEqual(case["text_restored"], 2)
            self.assertEqual(case["exact_review"], 0)
            self.assertEqual(case["restored_and_reviewed"], 0)
        self.assertTrue(recovery._lost(recovery._NEGATION, "Do not. Do not.", "Do not."))
        self.assertTrue(recovery._lost(recovery._NUMBER, "42, 42", "42"))

    def test_splits_and_reports_stay_separate(self):
        with self.assertRaises(ValueError):
            recovery.evaluate(Path("absent"), "all")
        fixture = {"dev-doc": {"url": "https://example.org", "articleBody": PROSE},
                   "test-doc": {"url": "https://other.org", "articleBody": "Very short."}}
        with TemporaryDirectory() as folder, \
                patch.object(recovery, "load_fixture", return_value=(fixture, {})), \
                patch.object(recovery, "split_id", side_effect=lambda key:
                             "dev" if key == recovery.host_key("https://example.org") else "test"):
            dev = recovery.evaluate(Path(folder), "dev")
            test = recovery.evaluate(Path(folder), "test")
            self.assertEqual(dev["natural"]["eligible"], 1)
            self.assertEqual(test["natural"]["eligible"], 0)
            for result in (dev, test):
                self.assertEqual(result["natural"]["articles"], 1)
                for secret in ("-doc", ".org", "approve", folder):
                    self.assertNotIn(secret, json.dumps(result))
            output = Path(folder) / "report.json"
            output.write_bytes(b"previous")
            with patch("sys.argv", ["noise_recovery", "--save", str(output)]), \
                    patch("sys.stderr"), self.assertRaises(SystemExit):
                recovery.main()
            self.assertEqual(output.read_bytes(), b"previous")
