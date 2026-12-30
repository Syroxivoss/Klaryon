"""Exercise the optional counter's interface without loading a compiled library."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from experiments import native_density as native
from klaryon import pipeline


def _stub(packed, length, result):
    """Use explicit slices to count windows independently of both implementations."""
    ids = list(packed[:length])
    words = [word for word in ids if word]
    triples = [tuple(ids[i:i + 3]) for i in range(length - 2) if 0 not in ids[i:i + 3]]
    result[0] = native._Counts(
        len(words), len(triples), len(set(triples)),
        sum(len(set(words[i:i + 50])) for i in range(len(words) - 49)),
    )
    return 0


class NativeDensityTests(unittest.TestCase):
    def test_word_ids_use_reference_normalization_and_reset_per_document(self):
        encoded = native._encode("Straße Can’t Café.\n STRASSE can't cafe\u0301.\n\n!!!\nNext.")
        self.assertEqual(list(encoded), [1, 2, 3, 0, 1, 2, 3, 0, 4, 0])
        self.assertEqual(list(native._encode("Next café.")), [1, 2, 0])
        self.assertEqual(list(native._encode("")), [])

    def test_deterministic_cases_match_explicit_windows(self):
        self.assertEqual(native.verify(native.NativeDensity(_stub)), 136)

    def test_word_entering_exactly_as_an_earlier_copy_exits(self):
        counter = native.NativeDensity(_stub)
        for count in (49, 50, 51, 99, 100, 101, 231):
            for period in (1, 2, 49, 50, 51, 113):
                text = " ".join(f"word{i % period}" for i in range(count))
                with self.subTest(count=count, period=period):
                    self.assertEqual(native.inspect_density(text), counter(text))

    def test_empty_and_long_inputs_bypass_the_library(self):
        counter = native.NativeDensity(lambda *_: self.fail("Unexpected native call"))
        self.assertEqual(counter("    ").status, "no_prose")
        oversized = "z" * 262145
        self.assertEqual(counter(oversized).status, "too_long")
        with self.assertRaisesRegex(ValueError, "limit"):
            counter.counts(oversized)

    def test_errors_and_wrong_results_abort_comparison(self):
        with self.assertRaisesRegex(RuntimeError, "status 2"):
            native.verify(native.NativeDensity(lambda *_: 2))
        with self.assertRaisesRegex(RuntimeError, "Different counts"):
            native.verify(native.NativeDensity(lambda *_: 0))
        with self.assertRaisesRegex(RuntimeError, "different outputs"):
            native._compare({"one": lambda: None, "two": lambda: 2}, 1)
        with self.assertRaisesRegex(ValueError, "repetition"):
            native.measure(native.NativeDensity(_stub), Path("."), 0)

    def test_alternating_trials_detect_changes_and_leave_no_outputs(self):
        visits = []

        def visit(name):
            visits.append(name)
            return (100,)

        medians = native._compare({"one": lambda: visit(1), "two": lambda: visit(2)}, 3)
        self.assertEqual(visits, [1, 2, 2, 1, 1, 2])
        self.assertEqual(set(medians), {"one", "two"})
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "text.jsonl"
            source.write_text('{"id":"a","text":"One two three four. This is a sample."}\n',
                              encoding="utf-8")
            before = native._pipeline_trial(source, root, native.inspect_density)
            after = native._pipeline_trial(source, root, native.NativeDensity(_stub))
            self.assertEqual(before, after)
            with self.assertRaisesRegex(RuntimeError, "status 1"):
                native._pipeline_trial(source, root, native.NativeDensity(lambda *_: 1))
            self.assertIs(pipeline.inspect_density, native.inspect_density)
            self.assertEqual(list(root.iterdir()), [source])

    def test_aggregate_timing_uses_both_input_formats(self):
        def prepare(_data, root):
            for key in ("text", "html"):
                content = "<article><p>A short sentence in a sample.</p></article>"
                (root / f"{key}.jsonl").write_text(
                    '{"id":"a","' + key + '":"' + content + '"}\n', encoding="utf-8",
                )

        with patch("experiments.throughput._prepare_inputs", side_effect=prepare):
            stats = native.measure(native.NativeDensity(_stub), Path("."), 1)
        self.assertEqual(stats["documents"], 1)
        self.assertEqual(set(stats["median_seconds"]),
                         {"document_density", "text_pipeline", "html_pipeline"})
        for data in stats["median_seconds"].values():
            self.assertEqual(set(data), {"python", "native"})
            self.assertTrue(all(time >= 0 for time in data.values()))
        self.assertNotIn("sentence", str(stats))

    def test_no_loading_on_import_or_search_for_missing_artifacts(self):
        with patch.object(native.Path, "is_file", return_value=False), patch.object(native.ct, "CDLL") as load:
            with self.assertRaises(FileNotFoundError):
                native.NativeDensity()
            load.assert_not_called()
