"""Synthetic HTML for the optional article selection policy."""

from contextlib import redirect_stderr, redirect_stdout
from dataclasses import replace
import gzip
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from experiments import article_body
from klaryon import filter_blocks, filter_document
from klaryon.cli import main
from klaryon.html import extract_html
from klaryon.pipeline import run


FIRST = "Volunteers collected samples of river water at three locations near the old mill."
SECOND = "They measured the temperature at each site before returning to the laboratory."
THIRD = "The second team compared those observations with data from the previous year."
SHORT = "The second team compared those observations with last year's measurements."
LINKS = "".join(f"<h3><a href='story'>More on item {i}</a></h3>" for i in range(7))
BOX = f"<div class='related-stories'><h2>Other articles</h2>{LINKS}</div>"


def article(html, **options):
    return filter_document(html, input_format="html", article_body=True, **options)


class ArticleTests(unittest.TestCase):
    def test_title_credits_and_caption_remain_in_review(self):
        html = (
            "<article><header><h1>Water quality</h1><p>From the science desk.</p></header>"
            f"<p>{FIRST}</p><figure><figcaption>Sampling stations.</figcaption></figure>"
            f"<div class='post_byline'>By the editor.</div><p>{SECOND}</p></article>"
        )
        before = filter_document(html, input_format="html")
        result = article(html)
        self.assertIn("Sampling stations.", before.text)
        self.assertEqual(result.text, f"{FIRST}\n\n{SECOND}")
        self.assertEqual([(d.block.text, d.reasons[0]) for d in result.decisions
                          if d.action == "review"], [
            ("Water quality", "article_title"), ("From the science desk.", "article_header"),
            ("Sampling stations.", "article_caption"), ("By the editor.", "article_metadata"),
        ])
        annotated = extract_html(html, article_body=True)
        self.assertEqual(filter_blocks(annotated, web=True), result)
        self.assertEqual([replace(b, article=None) for b in annotated], extract_html(html))

    def test_only_scope_and_fixed_marks_leave_parser(self):
        html = (
            "<article class='private-token'><h1>Story</h1>"
            "<p itemprop='datePublished'>This morning.</p>"
            "<p>The <span itemprop='author'>scientist</span> checked the "
            "<time datetime='private-time'>Monday</time> results carefully.</p>"
            f"<p>{FIRST}</p></article>"
        )
        result = article(html)
        self.assertIn("The scientist checked the Monday results carefully.", result.text)
        self.assertEqual(result.decisions[1].reasons, ("article_metadata",))
        self.assertNotIn("private-", repr(result))
        self.assertEqual({d.block.article.scope for d in result.decisions}, {1})

    def test_short_article_and_caption_only_pages_fall_back(self):
        for html in (
            "<article><h1>Local news</h1><p>Flood warning.</p></article>",
            f"<figure><figcaption>{FIRST}</figcaption></figure>",
            "<h1>Title</h1><figcaption>Map of sites.</figcaption>",
            f"<h1>Short</h1><p hidden>{SECOND}</p>",
        ):
            with self.subTest(html=html):
                before = filter_document(html, input_format="html")
                self.assertEqual(article(html).text, before.text)

    def test_no_new_empty_page_when_language_review_excludes_the_body(self):
        sentence = "He are learning about the way this very interesting process works at the laboratory."
        html = f"<article><h1>The full story</h1><p>{sentence}</p></article>"
        for mode in ("english", "combined"):
            result = article(html, mode=mode)
            self.assertEqual(result.text, "The full story")
            self.assertEqual(result.decisions[-1].action, "review")

    def test_related_links_do_not_break_a_supported_lead_or_conclusion(self):
        for index in (1, 2):
            pieces = [f"<p>{p}</p>" for p in (FIRST, SECOND, THIRD)]
            pieces.insert(index, BOX)
            html = "<article>" + "".join(pieces) + "</article>"
            before = filter_document(html, input_format="html")
            result = article(html)
            self.assertNotEqual(before.text, result.text)
            self.assertEqual(result.text, "\n\n".join((FIRST, SECOND, THIRD)))
            self.assertNotIn("Other articles", result.text)
            self.assertIn(("related_links",), [d.reasons for d in result.decisions])
            self.assertEqual(sum("article_link_box" in d.evidence for d in result.decisions), 8)

    def test_distinct_scopes_and_unmarked_lists_are_never_bridged(self):
        first = f"<article><p>{FIRST}</p>"
        last = f"<p>{SECOND}</p><p>{THIRD}</p></article>"
        for middle in ("</article>" + BOX + "<article>", LINKS,
                       BOX.replace("related-stories", "unrelated-stories")):
            html = first + middle + last
            self.assertNotIn(FIRST, article(html).text)
            self.assertIn(THIRD, article(html).text)
        for attr in ("itemprop='articleBody'", "role='article'", "class='article-body'"):
            html = (f"<div {attr}><p>{FIRST}</p></div>{BOX}"
                    f"<div {attr}><p>{SECOND}</p><p>{THIRD}</p></div>")
            result = article(html)
            self.assertNotIn(FIRST, result.text)
            self.assertFalse(any("article_link_box" in d.evidence for d in result.decisions))

    def test_short_sentence_is_supported_only_in_the_same_explicit_article(self):
        for tag in ("article", "div"):
            for middle in (BOX, "</article>" + BOX + "<article>" if tag == "article" else LINKS):
                html = f"<{tag}><p>{FIRST}</p><p>{SECOND}</p>{middle}<p>{SHORT}</p></{tag}>"
                with self.subTest(tag=tag, box=middle == BOX):
                    self.assertEqual(SHORT in article(html).text, tag == "article" and middle == BOX)
        for fragment in ("Next story", "<a href='next'>More on the next page.</a>"):
            html = f"<article><p>{FIRST}</p><p>{SECOND}</p>{BOX}<p>{fragment}</p></article>"
            self.assertNotIn("Next", article(html).text)
            self.assertNotIn("More on", article(html).text)

    def test_related_label_without_links_has_no_effect(self):
        html = (f"<article><p>{FIRST}</p><section class='related-content'>"
                f"<p>{SHORT}</p></section><p>{THIRD}</p></article>")
        self.assertEqual(article(html).text, "\n\n".join((FIRST, SHORT, THIRD)))

    def test_card_series_requires_one_titled_story_and_multiple_short_previews(self):
        main = f"<article><h1>Story</h1><p>{FIRST}</p></article>"

        def card(i, text=SECOND, title=""):
            return f"<article><a href='next'>More {i}</a>{title}<p>{text} {i}.</p></article>"

        result = article(main + card(1) + card(2))
        self.assertEqual(result.text, FIRST)
        self.assertEqual(sum(d.reasons == ("article_preview",) for d in result.decisions), 2)
        self.assertIn(SECOND, article(main + card(1)).text)
        ambiguous = article(main + card(1, title="<h1>Another story</h1>") + card(2) + card(3))
        self.assertIn(SECOND, ambiguous.text)
        self.assertNotIn(("article_preview",), [d.reasons for d in ambiguous.decisions])
        long_story = THIRD + " " + " ".join(f"sample{i}" for i in range(250))
        self.assertIn(THIRD, article(main + card(1) + card(2) + card(3, long_story)).text)

    def test_structured_content_and_inline_literals_survive(self):
        html = (
            f"<article><p>{FIRST}</p><h2>Methods</h2><div class='caption'>"
            "<pre>    count = 3</pre><table><tr><td>A</td><td>42</td></tr></table>"
            "<blockquote>Keep the samples dry.</blockquote></div>"
            f"<p>Write <code>42</code> in the log.</p><p>{SECOND}</p></article>"
        )
        result = article(html)
        for part in ("Methods", "    count = 3", "A 42", "Keep the samples dry.", "Write 42"):
            self.assertIn(part, result.text)
        self.assertEqual(result.decisions[-2].block.literal_spans, ((6, 8),))

    def test_mixed_modes_do_not_restore_navigation_corruption_or_caption_loops(self):
        sentence = "The bridge opens again after the last boat has passed."
        html = (f"<article><p>{FIRST}</p><nav>Menu</nav>"
                f"<figcaption>{' '.join([sentence] * 6)}</figcaption>"
                f"<p>Invalid\x00data</p><p>{SECOND}</p></article>")
        result = article(html, mode="english", review_noise=True, review_repeats=True)
        self.assertEqual(result.text, f"{FIRST}\n\n{SECOND}")
        self.assertEqual(result.decisions[1].action, "drop")
        self.assertEqual(result.decisions[2].action, "review")
        self.assertEqual(result.decisions[3].action, "drop")

    def test_text_is_unchanged_and_baseline_rejects_the_option(self):
        self.assertEqual(filter_document(FIRST, article_body=True), filter_document(FIRST))
        with self.assertRaisesRegex(ValueError, "combined or english"):
            article("<h1>Story</h1>", mode="baseline")


class ArticlePipelineTests(unittest.TestCase):
    def test_cli_mixed_input_masking_audits_and_replay(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            src, dst = path / "mixed.jsonl", path / "result"
            html = (f"<article><p>{FIRST}</p><div class='byline'>desk@example.org</div>"
                    f"<p>{SECOND}</p></article>")
            records = [{"id": "a", "html": html, "source": "example"},
                       {"id": "b", "text": THIRD, "source": "example"}]
            src.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf8")
            with redirect_stdout(StringIO()) as output:
                code = main(["filter", str(src), "--out", str(dst), "--article-body",
                             "--audit-corpus", "--review-boilerplate", "--audit-information"])
            self.assertEqual(code, 0)
            self.assertTrue(json.loads(output.getvalue())["article_body"])
            self.assertEqual(json.loads((dst / "review.jsonl").read_bytes())["text"], "[EMAIL]")
            self.assertNotIn("desk@example.org", (dst / "audit.jsonl").read_text("utf8"))
            self.assertEqual([json.loads(s)["text"] for s in (dst / "clean.jsonl").read_bytes().splitlines()],
                             [f"{FIRST}\n\n{SECOND}", THIRD])
            other = path / "invalid"
            with self.assertRaises(ValueError):
                run(src, other, mode="baseline", article_body=True)
            with redirect_stderr(StringIO()):
                self.assertEqual(main(["filter", str(src), "--out", str(other), "--article-body",
                                       "--mode", "baseline"]), 1)
            self.assertFalse(other.exists())


class ArticleExperimentTests(unittest.TestCase):
    def test_comparison_checks_split_and_only_exposes_aggregates(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)
            fixture = {
                "opaque-id": {"url": "https://example.org/", "articleBody": FIRST},
                "other": {"url": "https://example.com/", "articleBody": SECOND},
            }
            (path / "ground-truth.json").write_text(json.dumps(fixture), encoding="utf8")
            (path / "html").mkdir()
            html = f"<article><h1>Private heading</h1><p>{FIRST}</p></article>"
            (path / "html" / "opaque-id.html.gz").write_bytes(gzip.compress(html.encode()))
            with patch.object(article_body, "load_fixture", return_value=(fixture, {})), \
                    patch.object(article_body, "split_id", side_effect=["dev", "test"]):
                report = article_body.compare(path, "dev")
            self.assertEqual(report["pages"], 1)
            self.assertEqual(report["changed_pages"], 1)
            self.assertEqual(report["modes"]["article_body"]["f1"], 1.0)
            self.assertEqual(report["comparisons"][0]["wins"], 1)
            self.assertEqual(report["transitions"], {"keep_to_review": {"article_title": 1}})
            self.assertGreater(report["mean_page_f1_gain"]["lower_95"], 0)
            for value in ("opaque-id", "example.org", "Private heading", FIRST, "seconds"):
                self.assertNotIn(value, json.dumps(report))
            with self.assertRaises(ValueError):
                article_body.compare(path, "all")

    def test_extractor_drift_is_an_error(self):
        before = filter_document(FIRST)
        for after in (filter_document(SECOND), filter_document(FIRST + "\n\n" + SECOND)):
            with self.assertRaises(ValueError):
                article_body._changes(before, after, {})

    def test_existing_report_stays_intact(self):
        with TemporaryDirectory() as folder:
            report = Path(folder) / "result.json"
            report.write_bytes(b"previous")
            with patch("sys.argv", ["compare", "--save", str(report)]), \
                    patch.object(article_body, "compare") as compare, redirect_stderr(StringIO()), \
                    self.assertRaises(SystemExit):
                article_body.main()
            compare.assert_not_called()
            self.assertEqual(report.read_bytes(), b"previous")
