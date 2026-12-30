"""The blind comparison must reproduce three isolated policy runs."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from klaryon import quality, samples
from klaryon.quality import comparison_decisions, filter_document


_FIRST = "Months of collecting temperature data have changed the way the volunteers plan their surveys."
_LAST = "For the next visit, the team packed notebooks and several new measuring instruments."
_FORM = (f"<form><nav><a href='/home'>Home</a></nav><article><p>{_FIRST}</p>"
         f"<p>{_LAST}</p></article></form>")


def separate(text, kind):
    return tuple(
        filter_document(text, input_format=kind, **flags).decisions
        for flags in ({"mode": "baseline"}, {}, {"article_body": True})
    )


class SharedReadingTests(unittest.TestCase):
    def test_html_decisions_include_evidence_offsets_and_masks(self):
        lead = "<h2 id='section'>Local results<a class='headerlink' href='#section'>¶</a></h2>"
        html = (f"<main><p>{_FIRST}</p>{lead}<p>{_LAST}</p>"
                "<p>Send <code>data</code> to field@example.org before the next visit.</p></main>")
        actual = comparison_decisions(html, "html")
        self.assertEqual(actual, separate(html, "html"))
        baseline, general, article = actual
        self.assertTrue(all(d.block.article is None for d in baseline + general))
        self.assertEqual(general[1].kept_text, "Local results¶")
        self.assertEqual(article[1].action, "partial")
        self.assertEqual(article[1].kept_text, "Local results")
        self.assertTrue(all(group[-1].masks == 1 for group in actual))
        self.assertNotIn("field@example.org", repr(actual))

    def test_form_regions_change_only_for_article_selection(self):
        for html in (_FORM, _FORM.replace("<form>", "<form><input type='password'>"),
                     _FORM.replace(_LAST, _FIRST), _FORM.replace("</form>", "")):
            with self.subTest(html=html):
                self.assertEqual(comparison_decisions(html, "html"), separate(html, "html"))
        base, general, article = comparison_decisions(_FORM, "html")
        self.assertEqual([base[-1].block.region, general[-1].block.region], ["form", "form"])
        self.assertEqual(article[-1].block.region, "article")
        self.assertTrue(article[-1].kept_text)

    def test_other_formats_and_empty_input(self):
        for kind, content in (
            ("text", "# Field notes\n\n" + _FIRST + "\n\n- Run 2"),
            ("vtt", "WEBVTT\n\n00:00.000 --> 00:01.000\nNo.\n"),
            ("srt", "1\n00:00:00,000 --> 00:00:01,000\nNo.\n"),
            ("jats", f"<article><body><sec><title>Survey</title><p>{_FIRST}</p></sec></body></article>"),
            ("html", "<p hidden>Do not show this passage.</p>"), ("text", ""),
        ):
            with self.subTest(kind=kind):
                self.assertEqual(comparison_decisions(content, kind), separate(content, kind))
        for kind, content in (("unknown", "test"), ("jats", "<"), ("srt", "mistimed")):
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                comparison_decisions(content, kind)

    def test_parse_and_mask_once_in_an_ordinary_document(self):
        html = f"<p>{_FIRST}</p><p>{_LAST}</p>"
        with patch.object(quality, "html_with_gaps", wraps=quality.html_with_gaps) as read:
            with patch.object(quality, "_observe", wraps=quality._observe) as observe:
                comparison_decisions(html, "html")
        self.assertEqual(read.call_count, 1)
        self.assertEqual(observe.call_count, 2)

    def test_identical_questionnaire_and_returned_answers(self):
        with TemporaryDirectory() as path:
            root = Path(path)
            source = root / "data.jsonl"
            source.write_text("\n".join(json.dumps(record) for record in [
                {"id": "one", "html": _FORM},
                {"id": "two", "text": _FIRST + "\n\n" + _LAST},
                {"id": "three", "html": "<p>Contact a@example.org for more details.</p>"},
            ]), encoding="utf-8")
            options = dict(size=3, disagreements=2, seed=33)
            with patch.object(samples, "comparison_decisions", separate):
                expected = samples.build_sample(source, root / "old.html", **options)
            actual = samples.build_sample(source, root / "new.html", **options)
            self.assertEqual(actual, expected)
            self.assertEqual((root / "new.html").read_bytes(), (root / "old.html").read_bytes())
            votes = {"schema": samples._SCHEMA, "sample": expected["sample"], "settings": expected["settings"],
                     "answers": ["keep"] * (expected["random"] + expected["disagreements"])}
            ballot = root / "votes.json"
            ballot.write_text(json.dumps(votes), encoding="utf-8")
            result = samples.score_sample(source, [ballot])
            with patch.object(samples, "comparison_decisions", separate):
                self.assertEqual(result, samples.score_sample(source, [ballot]))

    def test_experiment_compares_all_three_decisions_and_the_draw(self):
        from experiments.sample_speed import measure

        with TemporaryDirectory() as path:
            source = Path(path) / "private.html"
            source.write_text(_FORM, encoding="utf-8")
            report = measure(source, 2)
            self.assertEqual(report["documents"], 1)
            self.assertEqual(report["parsed_blocks"], 3)
            self.assertEqual(report["random"], 3)
            self.assertNotIn("private", str(report))
            self.assertNotIn(_FIRST, str(report))
            for key in ("separate", "shared"):
                self.assertEqual(len(report["results"][key]["wall_seconds"]), 2)
            with patch.object(samples, "comparison_decisions", return_value=()):
                with self.assertRaisesRegex(ValueError, "Decisions differ"):
                    measure(source, 1)
            with self.assertRaises(ValueError):
                measure(source, 0)
