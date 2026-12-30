"""Local diversity probes and document-level audit behavior on synthetic text."""

from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import zlib

from klaryon import inspect_density
from klaryon.density import words_in
from klaryon.pipeline import run


class DensityTests(unittest.TestCase):
    def test_long_and_short_sentence_scanners_casefold_after_tokenization(self):
        sample = "İstanbul Straße can’t WON'T café R2D2 𝟘"
        expected = ["i\u0307stanbul", "strasse", "can't", "won't", "café", "r2d2", "𝟘"]
        for length in (len(sample), 32768, 32769, 65536):
            self.assertEqual(list(words_in(sample.ljust(length, "."))), expected)

    def test_identical_and_changed_train_sentences(self):
        first = "The train leaves at nine."
        for last, unique in [(first, 3), ("The train arrives at noon.", 6)]:
            with self.subTest(last=last):
                report = inspect_density(f"{first} {last}")
                self.assertEqual(report.status, "measured")
                self.assertEqual((report.words, report.trigrams), (10, 6))
                self.assertEqual(report.unique_trigrams, unique)
                self.assertEqual(report.trigram_diversity, unique / 6)
                self.assertIsNone(report.lexical_diversity_50)
                self.assertIsNone(report.compressed_fraction)
                self.assertNotIn("train", json.dumps(asdict(report)).lower())

    def test_trigrams_never_cross_boundaries(self):
        for separator in (". ", "? ", "! ", "\n", "\r\n", "\n\n"):
            with self.subTest(separator=separator):
                report = inspect_density("Early birds" + separator + "Start singing.")
                self.assertEqual(report.status, "no_trigrams")
                self.assertEqual(report.words, 4)
                self.assertEqual((report.trigrams, report.unique_trigrams), (0, 0))
                self.assertIsNone(report.trigram_diversity)

    def test_empty_and_oversized_text_produce_no_ratios(self):
        for text, status in [("", "no_prose"), ("   \n ", "no_prose"),
                             ("x" * 262145, "too_long")]:
            report = inspect_density(text)
            self.assertEqual(report.status, status)
            self.assertIsNone(report.trigram_diversity)
            self.assertIsNone(report.lexical_diversity_50)
            self.assertIsNone(report.compressed_fraction)

    def test_lexical_diversity_uses_every_complete_fifty_word_window(self):
        words = ["red", "RED", "blue"] + ["green"] * 48 + ["gold", "gold", "grey"]
        for length in (49, 50, 51, len(words)):
            with self.subTest(length=length):
                value = inspect_density(" ".join(words[:length])).lexical_diversity_50
                windows = [words[i:i + 50] for i in range(length - 49)]
                if not windows:
                    self.assertIsNone(value)
                else:
                    distinct = sum(len({w.casefold() for w in window}) for window in windows)
                    self.assertAlmostEqual(value, distinct / (50 * len(windows)))

    def test_compression_threshold_and_denominator_use_utf8_bytes(self):
        text = "Café " * 84 + "platform"
        raw = text.encode("utf-8")
        self.assertEqual(len(raw), 512)
        self.assertIsNone(inspect_density(text[:-1]).compressed_fraction)
        self.assertAlmostEqual(inspect_density(text).compressed_fraction,
                               len(zlib.compress(raw, level=1)) / len(raw))


class DensityPipelineTests(unittest.TestCase):
    def test_optional_cli_audit_measures_retained_prose_before_matching(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            source, plain, audited = base / "input.jsonl", base / "plain", base / "audited"
            html = ("<h2>Timetable</h2><p>The train leaves at nine. She go home. "
                    "Write to help@example.org for details.</p><pre>print('clock')</pre>")
            rows = [{"id": "one", "html": html}, {"id": "two", "html": html},
                    {"id": "three", "html": "<pre>print('code')</pre>"}]
            source.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
            default = run(source, plain, mode="english")
            process = subprocess.run([sys.executable, "-B", "-m", "klaryon", "filter", str(source),
                                      "--out", str(audited), "--mode", "english", "--audit-density"],
                                     capture_output=True, check=True)
            summary = json.loads(process.stdout)
            self.assertEqual(summary, json.loads((audited / "summary.json").read_bytes()))
            self.assertNotIn("density", default)
            self.assertEqual(summary["duplicates"], {"exact": 1})
            self.assertEqual(summary["density"]["documents"], 3)
            self.assertEqual(summary["density"]["by_status"], {"measured": 2, "no_prose": 1})
            for name in ("clean.jsonl", "review.jsonl"):
                self.assertEqual((plain / name).read_bytes(), (audited / name).read_bytes())
            original = (plain / "audit.jsonl").read_bytes().splitlines()
            output = (audited / "audit.jsonl").read_bytes().splitlines()
            self.assertEqual(len(output), 3)
            expected = inspect_density("The train leaves at nine.\n\nWrite to [EMAIL] for details.")
            for i, (before, after) in enumerate(zip(original, output, strict=True)):
                self.assertNotIn(b"train", after)
                self.assertNotIn(b"help@", after)
                row = json.loads(after)
                density = row.pop("density")
                self.assertEqual(row, json.loads(before))
                self.assertEqual(density, asdict(expected if i < 2 else inspect_density("")))
