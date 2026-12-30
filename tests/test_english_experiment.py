"""Synthetic fixtures only. Neither the corpus nor a network is required."""

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from experiments import english as exp


def _tsv(*rows):
    data = [exp._HEADER]
    for i, (text, label, split) in enumerate(rows):
        data.append(f"row{i}\t{text}\t{label}\t\t\t{split}")
    return ("\r\n".join(data) + "\r\n").encode("utf-8")


class EnglishEvaluationTests(unittest.TestCase):
    def test_pipeline_counts_partial_and_empty_documents_separately(self):
        from klaryon import filter_document, inspect_english
        mixed = "The room is ready. She go home. We locked the door."
        raw = _tsv((mixed, 3, "dev"), ("She go home.", 2, "dev"),
                   ("She go home.", 1, "test"), ("She go home.", "O", "dev"))
        report = exp.evaluate(raw, "dev", lambda _: None, inspect_english,
                              pipeline=lambda text, mode: filter_document(text, mode=mode))
        self.assertEqual(report["pipeline"]["combined"]["partial"], 0)
        english = report["pipeline"]["english"]
        self.assertEqual((english["partial"], english["empty"]), (1, 1))
        self.assertEqual(english["by_expert"]["3"]["partial"], 1)
        self.assertEqual(english["by_expert"]["1-2"], {
            "total": 1, "empty": 1, "partial": 0, "empty_reasons": {"english_review": 1}
        })
        self.assertNotIn("She go home", json.dumps(report))

    def test_ordinal_groups_and_one_hit_per_rule_per_row(self):
        raw = _tsv(("a", 1, "dev"), ("b", 2, "dev"), ("c", 3, "dev"),
                   ("d", 4, "dev"), ("skip", 0, "none"), ("held", 4, "test"))
        inspected = []

        def inspect(text):
            inspected.append(text)
            if text == "a":
                return [SimpleNamespace(rule=x) for x in ("A", "A", "B")]
            return [] if text == "b" else [SimpleNamespace(rule="A")]

        result = exp.evaluate(raw, "dev", lambda t: t == "c", inspect)
        self.assertEqual(inspected, list("abcd"))
        self.assertEqual(result["rows"], 4)
        self.assertEqual(result["modes"]["baseline"]["flagged"], 1)
        new = result["modes"]["english"]
        self.assertEqual(new["flagged"], 3)
        self.assertEqual(new["rule_hits"], {"A": 3, "B": 1})
        self.assertEqual(new["fraction_flagged_label_1_to_3"], 2 / 3)
        self.assertEqual(new["by_expert"]["1-2"], {"total": 2, "flagged": 1, "rate": .5})
        for label in ("1", "3", "4"):
            self.assertEqual(new["by_expert"][label]["rate"], 1)
        self.assertEqual(new["by_expert"]["2"]["rate"], 0)

    def test_surface_comparison_counts_unique_extra_flags(self):
        raw = _tsv(("a", 1, "dev"), ("b", 2, "dev"))
        def inspect(value):
            yield SimpleNamespace(rule="combined_surface")
            if value == "a":
                yield SimpleNamespace(rule="agreement")
        modes = exp.evaluate(raw, "dev", lambda _: None, inspect)["modes"]
        self.assertEqual(modes["without_surface"]["flagged"], 1)
        self.assertEqual(modes["english"]["flagged"], 2)

    def test_overlap_does_not_change_input_or_expose_sentences(self):
        raw = _tsv(("Blue  SKY", 3, "train"), ("blue sky", 4, "dev"),
                   ("Ｂlue SKY ", 4, "test"), ('"fun!"', 4, "test"))
        calls = []
        result = exp.evaluate(raw, "test", calls.append, lambda t: ())
        self.assertEqual(calls, ["Ｂlue SKY ", '"fun!"'])
        for key in ("train_dev", "dev_test", "train_test"):
            self.assertEqual(result["normalized_overlap"][key], 1)
        mode = result["modes"]["english"]
        self.assertIsNone(mode["fraction_flagged_label_1_to_3"])
        self.assertIsNone(mode["by_expert"]["1"]["rate"])
        report = json.dumps(result, allow_nan=False)
        for term in ("SKY", "fun!", "row0", "row3"):
            self.assertNotIn(term, report)

    def test_reject_invalid_rows_empty_or_unsupported_split(self):
        valid = ("x", 4, "dev")
        for raw, split in [(b"", "dev"), (_tsv(valid), "train"), (_tsv(valid), "test"),
                           (_tsv(("x", 8, "dev")), "dev"), (_tsv(valid) + b"bad", "dev")]:
            with self.assertRaises(ValueError):
                exp.evaluate(raw, split, bool, lambda t: ())


class EnglishDataTests(unittest.TestCase):
    def test_explicit_first_fetch_and_local_digest(self):
        with TemporaryDirectory() as tmp, patch.object(exp, "urlopen") as get:
            path = Path(tmp) / "raw.tsv"
            with self.assertRaises(FileNotFoundError):
                exp.load_data(path)
            get.assert_not_called()
            get.return_value = BytesIO(b"ok")
            with patch.object(exp, "DIGEST", sha256(b"ok").hexdigest()):
                self.assertEqual(exp.load_data(path, fetch=True), b"ok")
                self.assertEqual(exp.load_data(path, fetch=True), b"ok")
            with self.assertRaises(ValueError):
                exp.load_data(path, fetch=True)
            get.assert_called_once()
            self.assertEqual(path.read_bytes(), b"ok")

    def test_invalid_or_oversized_response_not_saved(self):
        with TemporaryDirectory() as tmp, patch.object(exp, "urlopen") as get:
            path = Path(tmp) / "missing.tsv"
            for body in (b"invalid", b"too long"):
                get.return_value = BytesIO(body)
                with patch.object(exp, "_MAX_BYTES", 7), self.assertRaises(ValueError):
                    exp.load_data(path, fetch=True)
                self.assertFalse(path.exists())


if __name__ == "__main__":
    unittest.main()
