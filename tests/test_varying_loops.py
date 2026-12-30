"""Review small differences that survive sentence matching but fail the loop gate."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.pipeline import run
from klaryon.repetition import has_template_variation, loop_review_reason


READING = "The monitoring station recorded a daily maximum temperature of {} during the morning inspection."


def series(values, template=READING):
    return " ".join(template.format(v) for v in values)


class VaryingLoopTests(unittest.TestCase):
    def assert_routed(self, text, reason="varying_loop"):
        plain, = filter_document(text).decisions
        self.assertEqual((plain.action, plain.reasons), ("drop", ("loop",)))
        fixed, = filter_document(text, mode="baseline", review_repeats=True).decisions
        self.assertEqual((fixed.action, fixed.reasons), ("drop", ("repetitive",)))
        for mode in ("combined", "english"):
            result = filter_document(text, mode=mode, review_repeats=True)
            row, = result.decisions
            self.assertEqual((row.action, row.reasons), ("review", (reason,)))
            self.assertIn("repetitive", row.evidence)
            self.assertEqual(row.review_spans, ())
            self.assertEqual(result.text, "")

    def test_changing_numbers_signs_dates_units_and_wording_get_whole_block_review(self):
        for values in (range(8), ["1", "+1", "-1", "\u22121"] * 3,
                       [f"2026-01-{i:02d}" for i in range(1, 11)],
                       ["1 mW", "1 MW", "1 kW", "1 W", "1 GW", "1 TW", "1 pW", "1 dW"],
                       [f"{i}.25 {unit}" for i, unit in enumerate(["kg", "g"] * 5)]):
            with self.subTest(values=values):
                self.assert_routed(series(values))
        self.assert_routed(series(["may", "may not", "must", "must not", "can", "cannot"] * 2,
                                  "Our visitor {} visit the reading room on the first day of every month."))
        self.assert_routed(series(["Monday", "Tuesday", "Wednesday", "Thursday", "Friday",
                                   "Saturday", "Sunday"],
                                  "The researchers recorded the same number in the report for {} "
                                  "at the northern office."))

    def test_two_measurements_in_different_positions(self):
        text = " ".join(f"On day {n} the station recorded a temperature of {n + 10} degrees "
                        "at the first inspection after sunrise." for n in range(12))
        self.assert_routed(text)

    def test_a_real_copy_among_changed_readings_does_not_hide_failed_recovery(self):
        self.assert_routed(series([*range(8), 7]))

    def test_short_numeric_records_stay_together_when_copy_detection_abstains(self):
        for template in ("The temperature is {} degrees.", "Charge measured at {} mV.",
                         "Result at location A was {} mW.", "Gate closure is now at 1{}:45.",
                         "Bugün nehir seviyesi {} santimetre olarak ölçüldü."):
            for values in ([3] * 8, [1, 2, 3, 4] * 2):
                with self.subTest(template=template, values=values):
                    self.assert_routed(series(values, template), "numeric_loop")
        text = series(range(8), "The survey team @north recorded {} samples in the final count.")
        self.assert_routed(text, "numeric_loop")

    def test_numeric_pattern_is_whole_review_only_and_bounded(self):
        template = "The station reported {} degrees today."
        self.assertIsNone(loop_review_reason(series([1, 2], template)))
        self.assertEqual(loop_review_reason(series([1, 2, 3], template)), "numeric_loop")
        self.assertIsNone(loop_review_reason(series(range(8), "Buy {} more today.")))
        self.assertIsNone(loop_review_reason(series(range(8), "Start {} start start again.")))
        self.assertIsNone(loop_review_reason(series(["early", "late", "new"], template)))
        self.assertIsNone(loop_review_reason(series(["x" * 4096 + "3"] * 3, template)))
        self.assertIsNone(loop_review_reason(series([1, 2], template) + " The 3 station reported degrees today."))
        for gap, expected in ((6, "numeric_loop"), (7, None)):
            text = series([1, 2], template) + " Next." * gap + " " + template.format(3)
            self.assertEqual(loop_review_reason(text), expected)
        text = series([1, 2, 3], template) + " " + series([1, 2])
        self.assertEqual(loop_review_reason(text), "varying_loop")

    def test_new_signal_never_replaces_a_valid_decision_or_creates_a_removed_copy(self):
        text = series(range(8), "The temperature is {} degrees.")
        original = filter_document(text)
        self.assertEqual(original.text, text)
        self.assertEqual(filter_document(text, review_repeats=True), original)
        for tag in ("pre", "blockquote", "nav"):
            html = f"<{tag}>{text}</{tag}>"
            self.assertEqual(filter_document(html, input_format="html", review_repeats=True),
                             filter_document(html, input_format="html"))

    def test_numeric_review_has_one_whole_entry_and_no_sentence_offsets(self):
        text = series([1, 2, 3, 4] * 2, "The lab recorded {} mg this morning.")
        with TemporaryDirectory() as tmp:
            source, dest = Path(tmp) / "sample.txt", Path(tmp) / "out"
            source.write_text(text, encoding="utf-8")
            report = run(source, dest, review_repeats=True)
            self.assertEqual(report["sentences_for_review"], 0)
            self.assertEqual(report["reasons"], {"numeric_loop": 1})
            review = json.loads((dest / "review.jsonl").read_bytes())
            self.assertEqual(review, {"id": "1", "index": 0, "text": text, "reason": ["numeric_loop"]})
            self.assertFalse((dest / "clean.jsonl").read_bytes())
            self.assertNotIn(b"recorded", (dest / "audit.jsonl").read_bytes())

    def test_uncertain_boundaries_can_trigger_review_without_creating_copy_offsets(self):
        # A single final initial is ambiguous in the sentence splitter.
        ending = "Record {} contains a detailed account of the new materials supplied by laboratory B."
        self.assert_routed(series(range(8), ending))
        self.assert_routed(series(range(8), READING.replace("daily", "“daily")), "protected_loop")
        self.assertFalse(has_template_variation(series([1] * 8, ending)))

    def test_unchanged_context_and_distance_are_bounded(self):
        base = "The station recorded a change in reading {}."
        self.assertFalse(has_template_variation(series([1, 2], base)))
        base = "The station recorded a change in reading {} yesterday."
        self.assertTrue(has_template_variation(series([1, 2], base)))
        self.assertFalse(has_template_variation(series([1, 1], base)))
        self.assertFalse(has_template_variation(series(["one two three", "four five six"], base)))
        self.assertFalse(has_template_variation(series(["a" * 4096, "b" * 4096], base)))
        for gap, expected in ((7, True), (8, False)):
            text = base.format(1) + " Next." * gap + " " + base.format(2)
            self.assertEqual(has_template_variation(text), expected)

    def test_negation_insertions_match_in_both_orders_and_respect_contractions(self):
        original = "The researchers did not find any missing entries in the second ledger."
        for other in (original.replace("did not", "did"), original.replace("did not", "could")):
            self.assertTrue(has_template_variation(f"{original} {other}"))
            self.assertTrue(has_template_variation(f"{other} {original}"))
        equivalent = original.replace("did not", "didn't")
        self.assertFalse(has_template_variation(f"{original} {equivalent}"))

    def test_identical_sentences_and_acceptable_residuals_still_recover(self):
        for values in ([4] * 8, [1, 2] * 4):
            result = filter_document(series(values), review_repeats=True)
            row, = result.decisions
            self.assertEqual(row.action, "partial")
            self.assertIn("recovered_loop", row.reasons)
            self.assertEqual(result.text, series(dict.fromkeys(values)))

    def test_masked_loops_do_not_get_lost_or_publish_contact_values(self):
        text = series([f"reader{i}@example.org" for i in range(8)],
                      "Please contact {} to confirm your scheduled time for the final performance.")
        self.assert_routed(text, "masked_loop")
        with TemporaryDirectory() as tmp:
            source = Path(tmp) / "source.jsonl"
            out = Path(tmp) / "run"
            records = [{"id": "masked", "text": text},
                       {"id": "readings", "text": series([*range(8), 7])}]
            source.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
            report = run(source, out, mode="english", review_repeats=True, audit_corpus=True)
            self.assertEqual(report["masked_occurrences"], 8)
            self.assertEqual(report["reasons"], {"masked_loop": 1, "varying_loop": 1})
            self.assertEqual(report["blocks_before_dedup"], {"review": 2})
            self.assertEqual(report["repeat_rules"], {})
            self.assertEqual(report["sentences_for_review"], 0)
            self.assertEqual(report["corpus"]["documents"], 0)
            self.assertFalse((out / "clean.jsonl").read_bytes())
            review = (out / "review.jsonl").read_bytes()
            masked, readings = map(json.loads, review.splitlines())
            self.assertEqual(masked["text"].count("[EMAIL]"), 8)
            self.assertEqual(readings["text"], records[1]["text"])
            self.assertNotIn("start", readings)
            self.assertNotIn(b"temperature", (out / "audit.jsonl").read_bytes())
            for path in out.iterdir():
                self.assertNotIn(b"example.org", path.read_bytes())

    def test_navigation_spam_and_corruption_stay_dropped(self):
        examples = [("html", "<nav><p>" + series(range(8)) + "</p></nav>"),
                    ("text", series(range(8)) + "\x00"),
                    ("text", series(range(12), "Click {} click click click click click click click click.")),
                    ("text", series(range(12), "Buy {} now. Buy now. Buy now. Buy now."))]
        for kind, text in examples:
            with self.subTest(kind=kind, prefix=text[:20]):
                row, = filter_document(text, input_format=kind, review_repeats=True).decisions
                self.assertEqual(row.action, "drop")
                self.assertFalse(row.review_spans)
