"""Interactions between sentence review, structural checks and document matching."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document, inspect_repetition


SENTENCE = "The archive opens its reading room every morning."


class RepeatPipelineTests(unittest.TestCase):
    def test_opt_in_retains_first_copy_and_surrounding_content(self):
        text = f"{SENTENCE} Rain fell. {SENTENCE} The doors opened."
        self.assertEqual(filter_document(text).text, text)
        for mode in ("combined", "english", "baseline"):
            with self.subTest(mode=mode):
                result = filter_document(text, mode=mode, review_repeats=True)
                self.assertEqual(result.text, f"{SENTENCE} Rain fell.\n\nThe doors opened.")
                self.assertEqual(result.decisions[0].action, "partial")

    def test_three_copies_recover_one_sentence_after_the_loop_check(self):
        text = " ".join([SENTENCE] * 3)
        self.assertEqual(filter_document(text).text, "")
        result = filter_document(text, review_repeats=True)
        self.assertEqual(result.text, SENTENCE)
        decision, = result.decisions
        self.assertIn("recovered_loop", decision.reasons)
        self.assertEqual([s.source_start for s in decision.review_spans], [0, 0])

    def test_long_runs_keep_a_single_stable_source(self):
        text = " ".join([SENTENCE] * 100)
        result = filter_document(text, review_repeats=True)
        self.assertEqual(result.text, SENTENCE)
        spans = result.decisions[0].review_spans
        self.assertEqual(len(spans), 99)
        self.assertTrue(all(s.source_start == 0 for s in spans))

    def test_same_retained_paragraph_appears_only_once_in_either_order(self):
        doubled = f"{SENTENCE} {SENTENCE}"
        for parts in ((SENTENCE, doubled), (doubled, SENTENCE)):
            result = filter_document("\n\n".join(parts), review_repeats=True)
            self.assertEqual(result.text, SENTENCE)
            self.assertIn("block_copy", result.decisions[-1].reasons)

    def test_protected_loop_is_reviewed_whole_when_structural_gate_fails(self):
        sentence = "The manual explains how to use <code>run()</code> in the first example."
        html = "<p>" + " ".join([sentence] * 4) + "</p>"
        result = filter_document(html, input_format="html", review_repeats=True)
        decision, = result.decisions
        self.assertEqual((decision.action, decision.reasons), ("review", ("protected_loop",)))
        self.assertFalse(decision.review_spans)

    def test_residual_spam_and_navigation_do_not_reenter_clean_text(self):
        spam = "The " + "spam " * 12 + "stays here."
        for html in (f"<p>{spam} {spam} {spam}</p>",
                     f"<nav>{SENTENCE} {SENTENCE} {SENTENCE}</nav>"):
            result = filter_document(html, input_format="html", review_repeats=True)
            self.assertFalse(result.text)
            self.assertFalse(any(d.review_spans for d in result.decisions))

    def test_context_and_structure_do_not_supply_sources(self):
        for tag in ("q", "code", "kbd", "samp"):
            html = f"<p><{tag}>{SENTENCE}</{tag}> {SENTENCE}</p>"
            result = filter_document(html, input_format="html", review_repeats=True)
            self.assertEqual(result.text, f"{SENTENCE} {SENTENCE}")
        for tag in ("pre", "blockquote", "h2"):
            html = f"<{tag}>{SENTENCE} {SENTENCE}</{tag}>"
            result = filter_document(html, input_format="html", review_repeats=True)
            self.assertEqual(result.text, f"{SENTENCE} {SENTENCE}")
        self.assertFalse(inspect_repetition(f"{SENTENCE}\n\n{SENTENCE}"))

    def test_masked_contacts_do_not_make_sentences_equivalent(self):
        for first, second in (("info@example.org", "help@example.org"), ("10.0.0.1", "10.0.0.2")):
            text = f"Every new visitor should contact {first} before the first meeting."
            result = filter_document(text + " " + text.replace(first, second), review_repeats=True)
            self.assertEqual(result.decisions[0].masks, 2)
            self.assertFalse(result.decisions[0].review_spans)
            self.assertEqual(result.text.count("Every new visitor"), 2)

    def test_grammar_review_cannot_be_the_source_or_target_of_a_copy(self):
        suspect = "the people dont need to arrive before seven."
        good = "The people dont need to arrive before seven."
        for text in (f"{suspect} {good}", f"{good} {suspect}"):
            result = filter_document(text, mode="english", review_repeats=True)
            self.assertEqual(result.text, good)
            span, = result.decisions[0].review_spans
            self.assertEqual(span.rules, ("combined_surface",))
            self.assertIsNone(span.source_start)

    def test_contractions_preserve_negation(self):
        source = "We do not plan to open the archive on Fridays."
        target = source.replace("do not", "don’t")
        changed = source.replace("do not ", "")
        self.assertEqual(filter_document(f"{source} {changed} {target}", review_repeats=True).text,
                         f"{source} {changed}")

    def test_cli_mixed_reviews_after_masking_before_document_dedup(self):
        with TemporaryDirectory() as tmp:
            original = f"Contact help@example.org. {SENTENCE}"
            base = Path(tmp)
            source, out = base / "input.jsonl", base / "run"
            rows = [{"id": "one", "text": f"{original} She go home. {SENTENCE}"},
                    {"id": "two", "text": original}]
            source.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
            process = subprocess.run([sys.executable, "-B", "-m", "klaryon", "filter", str(source),
                                      "--mode", "english", "--review-repeats", "--out", str(out)],
                                     capture_output=True, check=True)
            report = json.loads(process.stdout)
            self.assertEqual(report["sentences_for_review"], 2)
            self.assertEqual(report["repeat_rules"], {"sentence_copy": 1})
            self.assertEqual(report["english_rules"], {"subject_agreement": 1})
            self.assertEqual(report["duplicates"], {"exact": 1})
            review = (out / "review.jsonl").read_text(encoding="utf8")
            grammar, copy = [json.loads(s) for s in review.splitlines()]
            self.assertNotIn("source_start", grammar)
            self.assertEqual(copy["source_start"], len("Contact [EMAIL]. "))
            self.assertEqual(copy["source_end"] - copy["source_start"], len(SENTENCE))
            audit = (out / "audit.jsonl").read_text(encoding="utf8")
            self.assertNotIn(SENTENCE, audit)
            self.assertNotIn("help@", audit + review)
            spans = json.loads(audit.splitlines()[0])["blocks"][0]["review_spans"]
            self.assertEqual(spans[1]["source_start"], copy["source_start"])
