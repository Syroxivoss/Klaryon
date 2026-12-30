"""Exercise the timing harness with synthetic data and a deterministic clock."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from experiments import throughput as bench
from experiments import matching_speed


class ThroughputTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        fixture = {
            "private-id": {"url": "https://example.org/item", "articleBody": "Café."},
            "held": {"url": "https://dev.example.org/", "articleBody": "Other."},
        }
        self.enterContext(patch.object(bench, "_EXPECTED", 1))
        self.enterContext(patch.object(bench, "load_fixture", return_value=(fixture, {})))
        self.enterContext(patch.object(bench, "split_id", side_effect=lambda key:
                                       "test" if key == bench.host_key("https://example.org") else "dev"))
        self.enterContext(patch.object(bench, "_read_page", return_value="<p>Café.</p>"))

    def test_rotating_trials_medians_and_payload_sizes(self):
        calls, destinations = [], set()

        def run(source, destination, **policy):
            row = json.loads(source.read_bytes())
            kind = source.stem
            self.assertEqual(row["id"], "private-id")
            self.assertEqual(row[kind], "Café." if kind == "text" else "<p>Café.</p>")
            self.assertNotIn(destination, destinations)
            destinations.add(destination)
            destination.mkdir()
            calls.append((kind, policy["mode"]))
            self.assertEqual(policy["dedup"], "exact")
            if policy["mode"] == "english":
                for flag in ("review_repeats", "audit_coherence", "audit_density"):
                    self.assertTrue(policy[flag])
            return {"documents": 1, "written": 1, "clean_characters": 5, "empty_after_filter": 0,
                    "source_characters": len(row[kind]), "processing_seconds": 99}

        ticks = [t for seconds in (7, 1, 2) for _ in range(4) for t in (0, seconds)]
        with patch.object(bench.pipeline, "run", side_effect=run), \
                patch.object(bench, "perf_counter", side_effect=ticks):
            report = bench.measure(self.root, temp=self.root)
        self.assertEqual(calls[4:8], calls[1:4] + calls[:1])
        self.assertEqual(calls[8:], calls[2:4] + calls[:2])
        self.assertEqual(len(destinations), 12)
        self.assertEqual(report["inputs"]["text"]["payload_bytes"], len("Café.".encode()))
        for kind in ("html", "text"):
            for name in ("combined", "full"):
                stats = report["results"][kind][name]
                self.assertEqual(stats["trial_seconds"], [7, 1, 2])
                self.assertEqual(stats["median_seconds"], 2)
                self.assertEqual(stats["documents_per_second"], 0.5)
                self.assertEqual(stats["mb_per_second"], report["inputs"][kind]["jsonl_bytes"] / 2e6)
        for fragment in ("private-id", "Café", "example.org", str(self.root)):
            self.assertNotIn(fragment, json.dumps(report, ensure_ascii=False))
        self.assertFalse(list(self.root.iterdir()))

    def test_optional_corpus_case_checks_all_counts_and_does_not_change_defaults(self):
        def fake(source, destination, **kwargs):
            summary = {"documents": 1, "written": 1, "clean_characters": 5,
                       "empty_after_filter": 0, "source_characters": 10}
            if kwargs.get("audit_corpus"):
                self.assertEqual(kwargs, {"mode": "combined", "dedup": "exact", "audit_corpus": True})
                summary["corpus"] = {"sentence_reuse": {"shared_words": next(totals)}}
            return summary

        with patch.object(bench.pipeline, "run", side_effect=fake), \
                patch.object(bench, "perf_counter", side_effect=range(200)):
            totals = iter([42] * 4)
            report = bench.measure(self.root, repeats=2, temp=self.root, include_corpus=True)
            for kind in ("html", "text"):
                stats = report["results"][kind]["corpus_audit"]["corpus"]
                self.assertEqual(stats["sentence_reuse"]["shared_words"], 42)
            totals = iter([42, 42, 42, 41])
            with self.assertRaisesRegex(ValueError, "inconsistent"):
                bench.measure(self.root, repeats=2, temp=self.root, include_corpus=True)
            default = bench.measure(self.root, repeats=1, temp=self.root)
            self.assertNotIn("corpus_audit", default["policies"])
        self.assertFalse(list(self.root.iterdir()))

    def test_changed_counts_abort_and_clear_scratch(self):
        outputs = [{"documents": 1, "written": 1, "clean_characters": n,
                    "source_characters": 10, "empty_after_filter": 0} for n in (5, 5, 5, 5, 4)]
        with patch.object(bench.pipeline, "run", side_effect=outputs), \
                patch.object(bench, "perf_counter", side_effect=range(10)):
            with self.assertRaisesRegex(ValueError, "inconsistent"):
                bench.measure(self.root, temp=self.root)
        self.assertFalse(list(self.root.iterdir()))

    def test_extended_audits_compare_outputs_outside_the_clock(self):
        seen = []
        change = None

        def run(source, destination, **kwargs):
            destination.mkdir()
            trial = int(destination.name.split("-")[0])
            for name in ("clean", "review", "audit"):
                data = b"changed" if trial and name == change else b"private"
                (destination / f"{name}.jsonl").write_bytes(data)
            seen.append(kwargs)
            return {"documents": 1, "written": 1, "clean_characters": 5, "empty_after_filter": 0,
                    "source_characters": 10, "processing_seconds": trial,
                    "subcounts": int(bool(trial) and change == "summary")}

        with patch.object(bench.pipeline, "run", side_effect=run), \
                patch.object(bench, "perf_counter", side_effect=range(500)):
            report = bench.measure(self.root, repeats=2, temp=self.root, include_audits=True)
            self.assertEqual(len(seen), 16)
            self.assertIn({"mode": "combined", "dedup": "exact", "audit_near": True}, seen)
            for flag in ("audit_information", "audit_corpus", "audit_near", "review_noise",
                         "audit_density", "review_repeats", "audit_coherence"):
                self.assertTrue(report["policies"]["all_audits"][flag])
            self.assertNotIn("private", json.dumps(report))
            for change in ("summary", "clean", "review", "audit"):
                with self.assertRaisesRegex(ValueError, "Output changed"):
                    bench.measure(self.root, repeats=2, temp=self.root, include_audits=True)
        self.assertFalse(list(self.root.iterdir()))

    def test_worker_comparison_checks_file_and_summary_parity_even_in_one_trial(self):
        change = ""

        def run(source, destination, **policy):
            destination.mkdir()
            many = policy.get("workers", 1) > 1
            for label in ("clean", "review", "audit"):
                payload = b"different" if many and change == label else b"same"
                (destination / f"{label}.jsonl").write_bytes(payload)
            return {"documents": 1, "written": 1, "clean_characters": 5, "empty_after_filter": 0,
                    "source_characters": 10, "processing_seconds": 2 if many else 3,
                    "summary_detail": int(many and change == "summary")}

        with patch.object(bench.pipeline, "run", side_effect=run), \
                patch.object(bench, "perf_counter", side_effect=range(500)):
            for invalid in (0, 1, True, 33, 3.5):
                with self.assertRaisesRegex(ValueError, "comparison workers"):
                    bench.measure(self.root, temp=self.root, compare_workers=invalid)
            report = bench.measure(self.root, repeats=1, temp=self.root, compare_workers=3)
            for name in ("combined", "full", "article_body"):
                key = name + "_3_workers"
                self.assertEqual(report["policies"][key], {**report["policies"][name], "workers": 3})
                self.assertIn(key, report["results"]["html"])
            self.assertNotIn("article_body_3_workers", report["results"]["text"])
            for change in ("summary", "clean", "review", "audit"):
                with self.assertRaisesRegex(ValueError, "Output changed"):
                    bench.measure(self.root, repeats=1, temp=self.root, compare_workers=2)
        self.assertFalse(list(self.root.iterdir()))

    def test_invalid_repeats_wrong_split_and_existing_file_never_run(self):
        with patch.object(bench.pipeline, "run") as run:
            with self.assertRaises(ValueError):
                bench.measure(self.root, 0, temp=self.root)
            with patch.object(bench, "_EXPECTED", 122), self.assertRaises(ValueError):
                bench.measure(self.root, temp=self.root)
            report = self.root / "report.json"
            report.write_text("existing", encoding="utf-8")
            with patch("sys.argv", ["throughput", "--save", str(report)]), \
                    patch("sys.stderr"), self.assertRaises(SystemExit):
                bench.main()
            self.assertEqual(report.read_text("utf-8"), "existing")
            run.assert_not_called()


class MatchingSpeedTests(unittest.TestCase):
    def test_matching_inputs_and_rotated_trials(self):
        scenarios = matching_speed._SCENARIOS
        groups = {k: matching_speed._records(k, groups=1, copies=4) for k in scenarios}
        self.assertTrue(all(len(set(rows)) == 4 for rows in groups.values()))
        self.assertEqual(groups["two"], matching_speed._records("two", groups=1, copies=4))
        ticks = [t for seconds in (5, 3, 1) for _ in scenarios for t in (0, seconds)]
        with patch.object(matching_speed, "_records", side_effect=groups.__getitem__), \
                patch.object(matching_speed, "perf_counter", side_effect=ticks):
            result = matching_speed.measure(3)
        for stats in result["results"].values():
            self.assertEqual(stats["median_seconds"], 3)
            self.assertEqual(stats["documents"], 4)
            self.assertEqual(stats["duplicates"], 0)
        self.assertEqual(result["results"]["revision"]["candidates"], 3)
        self.assertNotIn("museum", json.dumps(result))

    def test_mismatched_decisions_and_invalid_iterations(self):
        with self.assertRaises(ValueError):
            matching_speed.measure(0)
        trials = [(1, [(i > 3, None)]) for i in range(5)]
        with patch.object(matching_speed, "_records", return_value=["text"]), \
                patch.object(matching_speed, "_trial", side_effect=trials), \
                self.assertRaisesRegex(ValueError, "Inconsistent decisions"):
            matching_speed.measure(2)
