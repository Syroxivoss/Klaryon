"""The wording audit distinguishes evidence without making removal decisions."""

from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from experiments import information as experiment
from klaryon import inspect_information
from klaryon.pipeline import run


STATEMENT = "The laboratory recorded a reading of 12 mW during the final test."
RESTATED = "In other words, the laboratory recorded a reading of 12 mW during the final test."
LONGER = STATEMENT[:-1] + " because the detector had cooled overnight."
FILLER = "A volunteer stayed behind to record names and addresses."


class InformationTests(unittest.TestCase):
    def pair(self, a, b):
        text = f"  {a}  {b}  "
        result = inspect_information(text)
        self.assertEqual(result.status, "measured")
        self.assertEqual((result.sentences, result.eligible, result.comparisons), (2, 2, 1))
        self.assertEqual(result.pairs, 1)
        example, = result.examples
        self.assertEqual(text[example.source_start:example.source_end], a)
        self.assertEqual(text[example.start:example.end], b)
        self.assertLess(example.source_end, example.start)
        self.assertEqual(result.by_kind, {example.kind: 1})
        return example

    def test_repeat_against_restatement_and_unsupported_paraphrase(self):
        self.assertEqual(self.pair(STATEMENT, STATEMENT).kind, "copy")
        self.assertEqual(self.pair(STATEMENT, RESTATED).kind, "restatement")
        report = inspect_information(RESTATED + " " + FILLER)
        self.assertEqual(report.pairs, 0)
        self.assertEqual(report.framed, 1)
        self.assertNotIn("laboratory", json.dumps(asdict(report)))

    def test_only_limited_rewrites_are_matched(self):
        first = "The guide did not lock the doors because the workers stayed late."
        for second in (first.replace("did not", "didn’t"),
                       first.replace("because", "due to the fact that"),
                       "It is important to note that " + first.replace("The", "the")):
            with self.subTest(second=second):
                self.assertEqual(self.pair(first, second).kind, "restatement")
        for first, second in (
            ("If the canal freezes then the workers will close the gate.",
             "In the event that the canal freezes then the workers will close the gate."),
            ("To unlock the window the caretaker needs a key.",
             "In order to unlock the window the caretaker needs a key."),
        ):
            self.assertEqual(self.pair(first, second).kind, "restatement")

    def test_clauses_keep_the_direction_and_changed_qualifiers(self):
        self.assertEqual(self.pair(STATEMENT, LONGER).kind, "added_clause")
        self.assertEqual(self.pair(LONGER, STATEMENT).kind, "shortened")
        extra = STATEMENT[:-1] + " only if the hatch was closed."
        self.assertIn("condition", self.pair(STATEMENT, extra).changes)
        self.assertEqual(self.pair(RESTATED, extra).kind, "added_clause")

    def test_factual_edits_are_never_reported_as_restatements(self):
        for old, new, reason in [
            ("12", "12.3", "number"), ("12", "−12", "number"), ("12", "<=12", "comparison"),
            ("12", "≥12", "comparison"), ("mW", "MW", "case"), ("mW", "kg", "unit_or_label"),
            ("recorded", "did not record", "negation"), ("recorded", "could record", "modality"),
            ("during", "before", "condition"), ("laboratory", "museum", "wording"),
            ("final", "first", "wording"), ("test.", "test?", "punctuation"),
        ]:
            for first, second in [(STATEMENT, RESTATED.replace(old, new)),
                                  (RESTATED.replace(old, new), STATEMENT)]:
                with self.subTest(new=new, reason=reason):
                    outcome = self.pair(first, second)
                    self.assertEqual(outcome.kind, "changed")
                    self.assertIn(reason, outcome.changes)

    def test_swapping_agents_or_measurements_is_visible(self):
        first = "The teacher gave the student a book after class."
        second = "The student gave the teacher a book after class."
        self.assertIn("order", self.pair(first, second).changes)
        first = "The group recorded 3 degrees in town and 7 degrees outside."
        second = "The group recorded 7 degrees in town and 3 degrees outside."
        self.assertIn("number", self.pair(first, second).changes)

    def test_voice_keeps_agent_patient_time_and_qualifiers(self):
        active = "The editor checked the original report on Friday."
        passive = "The original report was checked by the editor on Friday."
        for first, other in ((active, passive), (passive, active)):
            pair = self.pair(first, other)
            self.assertEqual(pair.kind, "restatement")
            self.assertIn("voice", pair.transformations)
        for other in ("The original report checked the editor on Friday.",
                      "The editor was checked by the original report on Friday.",
                      passive.replace("Friday", "Saturday"), passive.replace("was", "was not"),
                      passive.replace("was", "could have been"), passive.replace("editor", "reviewer")):
            self.assertEqual(self.pair(active, other).kind, "changed")

    def test_scientific_unit_spelling_is_case_sensitive(self):
        for earlier, later in (("mW", "milliwatts"), ("MW", "megawatts"), ("mm", "millimetres"),
                               ("°C", "degrees Celsius"), ("mg", "milligrams")):
            pair = self.pair(STATEMENT.replace("mW", earlier), STATEMENT.replace("mW", later))
            self.assertEqual(pair.kind, "restatement")
            self.assertIn("unit_spelling", pair.transformations)
        for wrong in ("MW", "megawatts", "MILLIWATTS", "mV", "mW per second"):
            self.assertEqual(self.pair(STATEMENT, STATEMENT.replace("mW", wrong)).kind, "changed")

    def test_cues_count_sentences_once_even_when_cues_overlap(self):
        first = "For example, the final limit was 25 kilograms because the cart was fragile."
        second = "The label refers to the red handle if the alarm rings."
        text = first + " " + second
        report = inspect_information(text)
        self.assertEqual(report.sentences_with_cues, 2)
        self.assertEqual(report.by_cue, {"measurement": 1, "condition": 1, "example": 1,
                                         "definition": 1, "reason": 1})
        self.assertEqual([text[c.start:c.end] for c in report.cue_examples], [first, second])
        self.assertEqual(report.pairs, 0)
        repeated = inspect_information(" ".join([first] * 10))
        self.assertEqual((repeated.sentences_with_cues, len(repeated.cue_examples)), (10, 8))
        self.assertFalse(inspect_information("The new room opened during winter in 2001.").by_cue)
        self.assertFalse(inspect_information(f'"{first}"').by_cue)

    def test_copy_has_priority_over_more_recent_rewording(self):
        report = inspect_information(f"{STATEMENT} {RESTATED} {STATEMENT}")
        self.assertEqual(report.examples[-1].kind, "copy")
        self.assertEqual(report.examples[-1].source_start, 0)

    def test_masked_literal_and_inline_spans_prevent_cross_gap_matches(self):
        for protected in ("Contact somebody@example.org.", "Contact [EMAIL].", "Contact [IP].",
                          "Use `print()` in the terminal.", 'They said "Hello" yesterday.',
                          "See https://example.org for a complete explanation."):
            report = inspect_information(f"{STATEMENT} {protected} {RESTATED}")
            self.assertEqual(report.protected, 1)
            self.assertFalse(report.pairs)
        text = STATEMENT + " " + RESTATED
        start = text.index("laboratory")
        report = inspect_information(text, literal_spans=((start, start + 10),))
        self.assertEqual(report.protected, 1)
        self.assertFalse(report.examples)
        with self.assertRaises(ValueError):
            inspect_information(text, literal_spans=((-1, 3),))

    def test_windows_limits_and_unsupported_text(self):
        self.assertEqual(inspect_information("  ").status, "empty")
        self.assertEqual(inspect_information("a" * 32769).status, "too_long")
        self.assertEqual(inspect_information(STATEMENT + "\n \n" + RESTATED).status,
                         "multiple_paragraphs")
        for text in (STATEMENT[:-1], "Only one.", "A a a a a a a a a.", ("x" * 4097) + STATEMENT):
            self.assertEqual(inspect_information(text).eligible, 0)
        for gap, expected in ((7, 1), (8, 0)):
            result = inspect_information(STATEMENT + " Next." * gap + " " + RESTATED)
            self.assertEqual(result.pairs, expected)
        report = inspect_information(" ".join([STATEMENT] * 20))
        self.assertEqual(report.pairs, 19)
        self.assertEqual(len(report.examples), 8)
        self.assertEqual(report.comparisons, sum(min(i, 8) for i in range(20)))

    def test_unicode_offsets_and_closest_source(self):
        statement = "The cafe\u0301 prepared a large tray of freshly baked croissants."
        self.assertEqual(self.pair(statement, statement.replace("e\u0301", "é")).kind, "copy")
        text = f"\U0001f5c2 Records. {STATEMENT} {FILLER} {STATEMENT} {RESTATED}"
        report = inspect_information(text)
        self.assertEqual(report.examples[-1].source_start, text.rindex(STATEMENT))
        self.assertEqual(report.examples[-1].start, text.index(RESTATED))


class InformationPipelineTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_cli_keeps_outputs_and_indexes_only_written_intact_prose(self):
        source = self.root / "input.jsonl"
        page = (f"<h2>Index</h2><pre>line()</pre><p>{STATEMENT} {RESTATED}</p>"
                f"<p>She go home. {FILLER}</p><p>Send updates to private@example.org.</p>"
                f"<p>The <code>laboratory</code> recorded a reading of 12 mW during the final test.</p>")
        rows = [{"id": "a", "html": page}, {"id": "b", "html": page},
                {"id": "c", "html": "<nav>Hidden</nav>"}, {"id": "d", "text": "# Heading"}]
        source.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
        original, out = self.root / "original", self.root / "new"
        run(source, original, mode="english", audit_corpus=True)
        result = subprocess.run([sys.executable, "-B", "-m", "klaryon", "filter", source,
                                 "--mode", "english", "--audit-corpus", "--audit-information",
                                 "--out", out], capture_output=True, check=True)
        for name in ("clean.jsonl", "review.jsonl"):
            self.assertEqual((original / name).read_bytes(), (out / name).read_bytes())
        summary = json.loads(result.stdout)
        self.assertEqual(summary, json.loads((out / "summary.json").read_bytes()))
        report = summary["information"]
        self.assertEqual((report["documents"], report["documents_with_pairs"]), (2, 1))
        self.assertEqual((report["skipped_partial"], report["protected"]), (1, 2))
        self.assertEqual(report["by_kind"], {"restatement": 1})
        audit = [json.loads(s) for s in (out / "audit.jsonl").read_bytes().splitlines()]
        for row in audit[1:]:
            self.assertFalse(any("information" in b for b in row["blocks"]))
        paragraph = audit[0]["blocks"][2]["information"]
        pair, = paragraph["examples"]
        clean = json.loads((out / "clean.jsonl").read_bytes().splitlines()[0])["text"]
        pos = paragraph["clean_start"]
        self.assertEqual(clean[pos + pair["start"]:pos + pair["end"]], RESTATED)
        self.assertEqual(clean[pos + pair["source_start"]:pos + pair["source_end"]], STATEMENT)
        for term in ("laboratory", "example.org", "private@", "final test"):
            self.assertNotIn(term, json.dumps([summary, audit]))

    def test_disabled_empty_and_failed_measurement(self):
        source = self.root / "source.txt"
        source.write_text(STATEMENT, encoding="utf-8")
        with patch("klaryon.information.inspect_information", side_effect=ValueError("interrupted")):
            self.assertNotIn("information", run(source, self.root / "default"))
            with self.assertRaisesRegex(ValueError, "interrupted"):
                run(source, self.root / "failed", audit_information=True)
        self.assertFalse((self.root / "failed").exists())
        self.assertFalse(list(self.root.glob(".klaryon-*")))
        source.write_text("She go home.", encoding="utf-8")
        summary = run(source, self.root / "empty", audit_information=True)
        self.assertEqual(summary["information"]["documents"], 0)
        self.assertEqual(summary["information"]["pairs"], 0)


class InformationExperimentTests(unittest.TestCase):
    def test_directions_and_abstentions_are_in_denominators(self):
        results = experiment.evaluate()["cases"]
        self.assertEqual(sum(stats["total"] for stats in results.values()), 308)
        for name, stats in results.items():
            self.assertEqual(stats["total"], sum(stats[key] for key in (
                "strict", "unmatched", "other_class", "wrong_offsets")))
            self.assertEqual(stats["false_repeat"], 0)
            if name != "free_rewording":
                self.assertEqual(stats["total"], stats["strict"], name)
        self.assertEqual(results["free_rewording"]["total"], 12)

    def test_local_web_trials_are_independent_of_natural_counts(self):
        pages = [f"<p>{STATEMENT} {RESTATED}</p><p>Small.</p>",
                 f"<aside>{FILLER}</aside><nav>{STATEMENT}</nav>"]
        results = experiment.measure_web(pages)
        self.assertEqual(results["natural"]["pages"], 2)
        self.assertEqual(results["natural"]["pairs"], 1)
        self.assertEqual(results["natural_cues"]["measurement"], 2)
        for stats in results["cases"].values():
            self.assertEqual(stats, {"total": 1, "strict": 1})
        self.assertNotIn("laboratory", json.dumps(results))
        with self.assertRaises(ValueError):
            experiment.web_report(Path("missing"), "all")
