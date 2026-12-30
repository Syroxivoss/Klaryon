"""Check denominators and the distinction between natural and injected results."""

import json
from pathlib import Path
import unittest

from experiments.repeat_web import evaluate, measure


SENTENCE = "The archive opens its reading room every morning."


class RepeatWebTests(unittest.TestCase):
    def test_no_natural_change_and_full_restoration(self):
        report = measure([f"<p>{SENTENCE}</p>"])
        self.assertEqual(report["natural"]["changed_pages"], 0)
        for trial in report["injected"].values():
            self.assertEqual(trial["total"], 1)
            self.assertEqual(trial["default_restored"], 0)
            self.assertEqual(trial["repeat_review_restored"], 1)
        self.assertEqual(report["injected"]["1"]["default_empty"], 0)
        self.assertEqual(report["injected"]["2"]["default_empty"], 1)
        self.assertEqual(report["injected"]["2"]["recovered_loop"], 1)
        self.assertNotIn("archive", json.dumps(report))

    def test_real_copy_counts_as_change_and_original_was_already_repetitive(self):
        report = measure([f"<p>{SENTENCE} {SENTENCE}</p>"])
        self.assertEqual(report["natural"]["changed_pages"], 1)
        self.assertEqual(report["natural"]["sentence_copy"], 1)
        self.assertEqual(report["injected"]["1"]["repeat_review_restored"], 0)

    def test_exclusions_count_as_paragraphs_but_never_supply_probes(self):
        html = (f"<nav><p>{SENTENCE}</p></nav><p>Very short.</p>"
                f"<p>{SENTENCE} Write to info@example.org.</p>"
                f"<p>{SENTENCE} A <code>sample</code> follows.</p>"
                f'<p>{SENTENCE} Another <a href="/">test</a>.</p>')
        report = measure([html])
        self.assertEqual(report["natural"]["paragraphs"], 5)
        self.assertEqual(report["injected"]["1"]["total"], 0)

    def test_invalid_split(self):
        with self.assertRaises(ValueError):
            evaluate(Path("missing"), "all")

    def test_numbered_probes_report_whole_review_separately_from_clean_recovery(self):
        pages = [f"<p>{SENTENCE}</p>", '<p>The archive keeps "old" books near the main entrance.</p>']
        result = measure(pages, include_series=True)
        trials = result.pop("series")
        self.assertEqual(result, measure(pages))
        for name, counts in trials.items():
            self.assertEqual(counts["total"], 2)
            self.assertEqual(counts["default_dropped"], 2)
            self.assertEqual(counts["dropped"] + counts["other"], 0)
            self.assertEqual(counts["whole_review"] + counts["restored"], 2)
            expected = int(name == "identical")
            self.assertEqual(counts["restored"], expected)
            self.assertEqual(counts["varying_loop"], 1 - expected)
        self.assertNotIn("archive", json.dumps(trials))

    def test_literal_diagnostic_does_not_remove_misses_from_the_denominator(self):
        report = measure(['<p>The archive keeps "old" books near the main entrance.</p>'])
        for trial in report["injected"].values():
            self.assertEqual(trial["total"], 1)
            self.assertEqual(trial["repeat_review_restored"], 0)
            self.assertEqual(trial["unrestored_with_literal_or_quote"], 1)
