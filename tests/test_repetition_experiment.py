"""Controlled sentence-copy scoring on synthetic fixtures only."""

import json
from types import SimpleNamespace
import unittest

from experiments import repetition as exp


_SENTENCE = "We found four blue notebooks beside the café window."


def _tsv(*rows):
    lines = [exp.gug._HEADER]
    for i, (text, label, split) in enumerate(rows):
        lines.append(f"item{i}\t{text}\t{label}\t\t\t{split}")
    return ("\r\n".join(lines) + "\r\n").encode("utf-8")


def _hit(source, target, rule="sentence_copy"):
    start = len(source + exp._SPACER)
    return SimpleNamespace(source_start=0, source_end=len(source), start=start,
                           end=start + len(target), rule=rule)


class RepetitionEvaluationTests(unittest.TestCase):
    def test_split_eligibility_skips_and_original_counts(self):
        raw = _tsv((_SENTENCE, 1, "dev"), ("Too short.", 2, "dev"),
                   (_SENTENCE[:-1], 3, "dev"), ("`book` " + _SENTENCE, 4, "dev"),
                   ("unscored", 0, "dev"), ("other", "O", "dev"),
                   ("held out", 3, "test"), ("training", 4, "train"))
        seen = []

        def inspect(text):
            seen.append(text)
            return [object(), object()] if text == "Too short." else []

        report = exp.evaluate(raw, "dev", inspect)
        self.assertEqual(report["excluded_nonordinal"], 2)
        self.assertEqual(report["original"], {"total": 4, "flagged_rows": 1, "findings": 2})
        self.assertEqual(report["skipped"], {"too_short": 1, "missing_terminal": 1,
                                              "nested_delimiter": 1})
        self.assertEqual(report["eligible"], 1)
        self.assertEqual(len(seen), 4 + 3 + 7)
        self.assertFalse(set(seen).intersection({"held out", "training", "other", "unscored"}))
        encoded = json.dumps(report, allow_nan=False)
        for fragment in ("notebooks", "item0", "Too short"):
            self.assertNotIn(fragment, encoded)

    def test_correct_source_target_and_rule_across_families(self):
        def inspect(text):
            source, sep, target = text.partition(exp._SPACER)
            if not sep:
                return ()
            if source == target:
                return (_hit(source, target),)
            if source.startswith("However,") or "don’t" in target:
                return (_hit(source, target, "sentence_variant"),)
            return ()

        raw = _tsv(("  " + _SENTENCE, 4, "test"), (_SENTENCE, 3, "test"))
        result = exp.evaluate(raw, "test", inspect)
        for case in result["copies"].values():
            self.assertEqual(case, {"total": 2, "strict": 2, "other": 0, "missed": 0})
        for case in result["protected"].values():
            self.assertEqual(case, {"total": 2, "any_hit": 0, "target_hit": 0})

    def test_wrong_spans_rule_and_extra_warnings_fail_strict_scoring(self):
        raw = _tsv((_SENTENCE, 4, "dev"))
        for field in ("start", "end", "source_start", "source_end", "rule", "extra"):
            with self.subTest(field=field):
                def inspect(text):
                    source, sep, target = text.partition(exp._SPACER)
                    if not sep or source != target:
                        return ()
                    hit = _hit(source, target)
                    if field == "extra":
                        return hit, hit
                    setattr(hit, field, "wrong" if field == "rule" else getattr(hit, field) + 1)
                    return (hit,)

                result = exp.evaluate(raw, "dev", inspect)
                self.assertEqual(result["copies"]["exact"], {
                    "total": 1, "strict": 0, "missed": 0, "other": 1,
                })
                self.assertEqual(result["copies"]["contraction"]["missed"], 1)

    def test_protected_overlap_separate_from_unrelated_hits(self):
        def inspect(text):
            source, sep, target = text.partition(exp._SPACER)
            if not sep:
                return ()
            if "2025" in target:
                return (_hit(source, target),) * 2
            if target.startswith("“"):
                return (SimpleNamespace(start=0, end=len(source + sep)),)
            return ()

        result = exp.evaluate(_tsv((_SENTENCE, 3, "test")), "test", inspect)
        cases = result["protected"]
        self.assertEqual(set(cases), {"year", "modality", "negation", "acronym",
                                      "word_order", "quote", "code"})
        self.assertEqual(cases["year"], {"total": 1, "any_hit": 1, "target_hit": 1})
        self.assertEqual(cases["quote"], {"total": 1, "any_hit": 1, "target_hit": 0})

    def test_no_eligible_pairs_and_invalid_inputs(self):
        raw = _tsv(("Small.", 1, "test"))
        report = exp.evaluate(raw, "test", lambda _: ())
        self.assertEqual(report["copies"]["exact"]["total"], 0)
        self.assertEqual(report["eligible"], 0)
        for data, split in ((raw, "dev"), (raw, "train"), (b"", "test"),
                            (raw + b"bad", "test"), (_tsv(("x", 7, "test")), "test")):
            with self.assertRaises(ValueError):
                exp.evaluate(data, split, lambda _: ())


if __name__ == "__main__":
    unittest.main()
