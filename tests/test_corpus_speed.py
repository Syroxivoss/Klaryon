"""Verify the synthetic corpus experiment and its consistency checks."""

import json
import unittest
from unittest.mock import patch

from experiments.corpus_speed import measure


class CorpusSpeedTests(unittest.TestCase):
    def test_each_group_reports_medians_and_coverage_without_text(self):
        report = measure(2, scale=8)
        self.assertEqual(report["repeats"], 2)
        self.assertEqual(set(report["results"]), {"distinct", "shared", "short", "long"})
        for name, info in report["results"].items():
            self.assertEqual(info["documents"], {"long": 1, "short": 40}.get(name, 8))
            for key in ("seconds", "index_seconds", "finish_seconds", "database_bytes", "unique_phrases"):
                self.assertGreater(info[key], 0)
        rendered = json.dumps(report)
        for field in ("word19", "summary", "pending.jsonl", "audit", "sha256", ".sqlite"):
            self.assertNotIn(field, rendered)

    def test_stop_if_output_changes_or_counts_are_invalid(self):
        with self.assertRaises(ValueError):
            measure(0)
        with self.assertRaises(ValueError):
            measure(1, scale=0)
        trials = [({}, {"audit": "first"})] * 4 + [({}, {"audit": "changed"})]
        with patch("experiments.corpus_speed._trial", side_effect=trials):
            with self.assertRaisesRegex(ValueError, "changed"):
                measure(2, scale=2)
