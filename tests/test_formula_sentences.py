"""Review sentences with known formula gaps and require whole-block fallback on ambiguity."""

from dataclasses import replace
import gzip
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from klaryon import Block, filter_blocks, filter_document
from klaryon.html import extract_html
from klaryon.pipeline import run
from klaryon.preview import build_preview
from klaryon.report import build_report
from klaryon.review import build_review
from klaryon.verify import verify_run


GAP = '<img role="math" src="PRIVATE" alt="NEVER_USE">'
FIRST = "Some members of the team arrived earlier to prepare the measuring equipment."
LAST = "A second group checked the data again before sending out the final report."
ONE = f"The remaining distance was {GAP} metres from the station."
TWO = f"The differences were {GAP} and {GAP} at noon."
XML = "<math><mfrac><mn>2</mn><mn>9</mn></mfrac></math>"


def paragraph(*parts):
    return "<article><p>" + " ".join(parts) + "</p></article>"


def read(*parts, **opts):
    result = filter_document(paragraph(*parts), input_format="html", review_math_sentences=True, **opts)
    d, = result.decisions
    return d


class GapSentences(unittest.TestCase):
    def test_ordered_gaps_and_disjoint_ranges(self):
        d = read(FIRST, ONE, TWO, LAST)
        self.assertEqual((d.action, d.reasons), ("partial", ("math_image_sentence",)))
        self.assertEqual(d.kept_text, FIRST + "\n\n" + LAST)
        text = d.block.text
        self.assertEqual([text[s.start:s.end] for s in d.review_spans], [
            "The remaining distance was metres from the station.", "The differences were and at noon.",
        ])
        self.assertEqual(d.block.math_images, 3)
        self.assertEqual(d.block.math_image_offsets, tuple(text.index(word) + len(word)
                                                         for word in ("was", "were", "and")))
        self.assertNotIn("PRIVATE", repr(d))
        self.assertNotIn("NEVER_USE", repr(d))

    def test_edge_positions_and_adjacent_missing_values(self):
        d = read(f"{GAP} is the first value recorded.", FIRST, f"The last value is {GAP}")
        self.assertEqual(d.kept_text, FIRST)
        self.assertEqual(d.block.math_image_offsets, (0, len(d.block.text)))
        pair = read(FIRST, f"From 12{GAP}{GAP}34 there was no change.", LAST)
        left, right = pair.block.math_image_offsets
        self.assertEqual(left, right)
        self.assertEqual(pair.block.text[left-2:left+3], "12 34")
        self.assertEqual(len(pair.review_spans), 1)
        self.assertEqual(pair.kept_text, FIRST + "\n\n" + LAST)

    def test_formula_on_its_own_line_does_not_split_the_sentence(self):
        for option in (dict(review_math_images=True), dict(review_math_sentences=True)):
            page = paragraph(FIRST, f"The river was<br>{GAP}<br>metres deep.", LAST)
            d, = filter_document(page, input_format="html", **option).decisions
            self.assertNotIn("metres", d.kept_text)
            self.assertIn("was metres deep", d.block.text)
            self.assertEqual(d.kept_text, FIRST + "\n\n" + LAST if "review_math_sentences" in option else "")
        kept = read(FIRST, f"The river was<br> {GAP}\n<br>metres deep.", LAST)
        self.assertEqual(kept.action, "partial")
        a, b = extract_html(f"<p>{FIRST}<br><br>{LAST}</p>", preserve_math=True)
        self.assertEqual((a.text, b.text), (FIRST, LAST))

    def test_inline_literals_whitespace_and_mathml_fallback(self):
        spare = f'<span class="inline-formula"><img>{XML}</span>'
        last = "İkinci ekip tüm ölçümleri inceleyip sonuçları onayladı."
        for s in (spare, f'<span class="inline-formula">{XML}<img></span>'):
            d = read(f"An initial check confirmed the reported value of {s}.",
                     f"We used <code>p. q.</code>\n   and <em>then</em>\t{GAP} metres.", last)
            self.assertEqual(d.kept_text, "An initial check confirmed the reported value of (2)/(9).\n\n" + last)
            self.assertEqual(d.block.math_images, 1)
            self.assertEqual(d.block.math_image_offsets, (d.block.text.index("then") + 4,))
            self.assertEqual(len(d.block.literal_spans), 2)
            self.assertEqual(len(d.review_spans), 1)

    def test_ambiguous_and_shifted_positions_use_whole_blocks(self):
        for parts in (
            (ONE,), (FIRST, f"{GAP} follows the observation.", LAST), (FIRST, GAP, TWO, LAST),
            (FIRST, "Cafe\u0301", ONE, LAST), (FIRST, "hidden\u200btext", TWO, LAST),
            ("A.", ONE, "A short ending."), (FIRST, ONE, "No."),
            (FIRST, f"Measurements {GAP * 65} were written down.", LAST),
            (FIRST, ONE, " ".join(f"measurement{i}" for i in range(2400)), LAST),
            (FIRST, TWO, "Send the record to clerk@example.org today."),
        ):
            with self.subTest(length=sum(map(len, parts))):
                d = read(*parts)
                self.assertEqual((d.action, d.reasons, d.review_spans), ("review", ("math_image_gap",), ()))
                self.assertEqual(d.kept_text, "")
                self.assertNotIn("clerk@example", d.block.text)

    def test_long_loop_remains_excluded_for_its_original_reason(self):
        d = read(FIRST, ONE, "very long " * 3400, LAST)
        self.assertEqual((d.action, d.reasons), ("drop", ("loop",)))

    def test_bad_offsets_and_existing_reviews(self):
        b, = extract_html(paragraph(FIRST, ONE, LAST), preserve_math=True)
        self.assertEqual(filter_blocks([b], review_math_sentences=True).text, FIRST + "\n\n" + LAST)
        for positions in ((), (False,), (-1,), (17, 4), (len(b.text)+1,), (4, 7)):
            bad = replace(b, math_image_offsets=positions)
            d, = filter_blocks([bad], review_math_sentences=True).decisions
            self.assertEqual(d.reasons, ("math_image_gap",))
        d = read(FIRST, TWO, "We was late.", mode="english")
        self.assertEqual(d.reasons, ("math_image_gap",))
        self.assertEqual(d.review_spans, ())
        d = read(FIRST, TWO, "<math><unknown>x</unknown></math>", LAST)
        self.assertEqual(d.reasons, ("unresolved_math",))
        self.assertEqual(d.action, "review")

    def test_scientific_abbreviations_on_either_side_of_a_gap(self):
        for term in ("Eq.", "Eqs.", "Refs.", "et al.", "approx."):
            for text in (f"The station distance was first derived from {term} 5 using {GAP} values.",
                         f"The first measurement was {GAP} according to {term} 7 in the last report."):
                with self.subTest(text=text):
                    d = read(FIRST, text, LAST)
                    self.assertEqual((d.reasons, d.kept_text), (("math_image_gap",), ""))
        d = read(FIRST, f"Dr. Lane measured {GAP} at 12.25 on Tuesday.", LAST)
        self.assertEqual(d.kept_text, FIRST + "\n\n" + LAST)

    def test_safe_runs_interleaved_with_several_sentences_for_review(self):
        middle = "The instruments were checked separately after this series of readings."
        for opts in ({}, dict(mode="english"), dict(article_body=True, review_repeats=True, review_noise=True)):
            d = read(FIRST, ONE, middle, TWO, LAST, **opts)
            self.assertEqual(d.kept_text, "\n\n".join((FIRST, middle, LAST)))
            self.assertEqual(len(d.review_spans), 2)
        with self.assertRaisesRegex(ValueError, "whole blocks"):
            read(FIRST, TWO, review_math_images=True)
        with self.assertRaisesRegex(ValueError, "baseline|combined"):
            read(FIRST, TWO, mode="baseline")


class SentenceImageOutputs(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "rivers.jsonl.gz"
        self.target = self.root / "output"
        with gzip.open(self.source, "wt", encoding="utf-8") as f:
            for i, text in enumerate([paragraph(FIRST, ONE, TWO, LAST), paragraph(ONE), GAP, paragraph(LAST)]):
                print(json.dumps({"id": f"opaque-{i}", "html": text}), file=f)

    def test_audit_preview_queue_report_and_worker_replay(self):
        for mode in ("combined", "english"):
            dest = self.root / mode
            opts = dict(mode=mode, article_body=True, review_math_sentences=True, review_repeats=True,
                        audit_english=mode == "combined")
            summary = run(self.source, dest, workers=2, audit_near=True, audit_corpus=True, audit_coherence=True,
                          audit_information=True, **opts)
            self.assertTrue(summary["preserve_math"] and summary["review_math_sentences"])
            self.assertNotIn("review_math_images", summary)
            self.assertEqual(summary["math_sentences_for_review"], 2)
            self.assertEqual(summary["sentences_for_review"], 2)
            self.assertEqual((summary["written"], summary["empty_after_filter"]), (2, 2))
            self.assertEqual(summary.get("english_rules", {}), {})
            self.assertEqual(summary["repeat_rules"], {})
            self.assertEqual(summary["math_images"]["images"], 5)
            self.assertEqual(summary["math_images"]["retained_blocks"], 1)
            self.assertEqual(summary["math_images"]["standalone"], 1)
            self.assertEqual(summary["coherence"]["skipped_partial"], 1)
            self.assertTrue(verify_run(dest, source=self.source)["replayed"])
            clean, tail = map(json.loads, (dest / "clean.jsonl").read_bytes().splitlines())
            self.assertEqual((clean["text"], tail["text"]), (FIRST + "\n\n" + LAST, LAST))
            rows = list(map(json.loads, (dest / "review.jsonl").read_bytes().splitlines()))
            original = read(FIRST, ONE, TWO, LAST).block.text
            self.assertEqual(len(rows), 3)
            for row in rows[:2]:
                self.assertEqual(row["reason"], ["math_image_sentence"])
                self.assertEqual(original[row["start"]:row["end"]], row["text"])
                self.assertNotIn("source_start", row)
            self.assertEqual(rows[2]["reason"], ["math_image_gap"])
            self.assertNotIn("start", rows[2])
            queue = build_review(dest, self.root / f"{mode}-queue.html", reason="math_image_sentence", hide_text=True)
            self.assertEqual(queue["matching_rows"], 2)
            report = build_report(dest, self.root / f"{mode}-report.html")
            self.assertEqual(report["math_sentences_for_review"], 2)
            self.assertEqual(report["review_groups"], {"Math notation": 3})
            view = build_preview(self.source, self.root / f"{mode}-preview.html", hide_text=True, **opts)
            self.assertEqual(view["math_sentences_for_review"], 2)
            self.assertEqual(view["reviewed_sentences"], 2)
        for page in self.root.glob("*.html"):
            html = page.read_text(encoding="utf-8")
            for secret in ("NEVER_USE", "remaining distance", "PRIVATE", "opaque-", FIRST, LAST):
                self.assertNotIn(secret, html)

    def test_conflicting_or_invalid_options_never_publish(self):
        with self.assertRaisesRegex(ValueError, "whole blocks"):
            run(self.source, self.target, review_math_images=True, review_math_sentences=True)
        self.assertFalse(self.target.exists())
        summary = run(self.source, self.target, review_math_sentences=True)
        for change in ({"review_math_images": True}, {"math_sentences_for_review": -1},
                       {"math_sentences_for_review": True}, {"sentences_for_review": 0},
                       {"sentences_for_review": True}, {"sentences_for_review": "2"}):
            (self.target / "summary.json").write_text(json.dumps({**summary, **change}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "summary"):
                verify_run(self.target, source=self.source)

    def test_cli_filter_and_preview(self):
        for command in ("filter", "preview"):
            path = self.target if command == "filter" else self.root / "view.html"
            output = subprocess.check_output([
                sys.executable, "-B", "-m", "klaryon", command, self.source, "--out", path,
                "--review-math-sentences",
            ])
            stats = json.loads(output)
            self.assertTrue(stats.get("options", stats)["review_math_sentences"])
            self.assertEqual(stats["math_sentences_for_review"], 2)
