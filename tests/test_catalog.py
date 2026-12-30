"""Protect the main descriptions on list pages built from interactive articles."""

from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.html import extract_html
from klaryon.pipeline import run
from klaryon.quality import comparison_decisions
from klaryon.verify import verify_run


INTRO = (
    "This guide describes a selection of public observatories in different regions, "
    "with details of their projects, instruments and recent discoveries."
)
SUMMARY = (
    "The team at observatory {i} records the stars in the northern sky. "
    "It combines the observations from several nights to produce a map for the local school."
)
COMMENT = (
    "We have been back to this interesting place a number of times over the years, "
    "and the volunteers were very helpful on all our visits."
)


def card(i, *, label=None, text=SUMMARY, title=None, fields=("Country", "Instrument"),
         link="", role=True, details=COMMENT, close="", outer=False, destination=""):
    name = f"Site {i}" if title is None else title
    score = f'<button>{i + 1} votes</button>' if label is None else label
    facts = "".join(f"<h3>{f}</h3><span>Record {j}</span><div>Details {i}</div>"
                    for j, f in enumerate(fields))
    prompt = "<button>Read all</button>" if role else ""
    url = destination or f"/reference/{i}"
    heading = (f'<a href="{url}"{link}><h2>{name}</h2></a>' if outer
               else f'<h2><a href="{url}"{link}>{name}</a></h2>')
    return (f'<li><article>{heading}'
            f'<div>{score}</div><p>{text.format(i=i)}</p><p><a href="/all">Other sites</a></p>'
            f"{facts}<div>{prompt}</div><h4>Comments for {i}</h4><p>{details}</p>{close}</article></li>")


def page(n=6, *, introduction=INTRO, options=None):
    options = options or {}
    return (f"<main><h1>Observatory guide</h1><header><p>{introduction}</p></header><ul>"
            + "".join(card(i, **options.get(i, {})) for i in range(n)) + "</ul></main>")


def read(raw, **options):
    return filter_document(raw, input_format="html", article_body=True, **options)


def tagged(result, reason):
    return [d for d in result.decisions if d.reasons == (reason,)]


class CatalogTests(unittest.TestCase):
    def test_only_descriptions_and_titles_with_their_own_introduction(self):
        for size in (4, 9):
            raw = page(size)
            result = read(raw)
            expected = [INTRO]
            for i in range(size):
                expected.extend((f"Site {i}", SUMMARY.format(i=i)))
            self.assertEqual(result.text, "\n\n".join(expected))
            self.assertEqual(len(tagged(result, "catalog_title")), size)
            self.assertEqual(len(tagged(result, "catalog_description")), size)
            self.assertEqual(len(tagged(result, "catalog_intro")), 1)
            self.assertIn(COMMENT, {d.block.text for d in tagged(result, "catalog_details") if d.action == "review"})
            self.assertIn(COMMENT, filter_document(raw, input_format="html").text)
            self.assertEqual([d.block for d in result.decisions], extract_html(raw, article_body=True))
            self.assertEqual(comparison_decisions(raw, "html")[2], result.decisions)

    def test_wrapped_headings_require_distinct_eligible_destinations(self):
        for outer in (False, True):
            raw = page(options={i: dict(outer=outer) for i in range(6)})
            self.assertEqual(len(tagged(read(raw), "catalog_title")), 6)
            for options in (dict(link=' rel="sponsored"'), dict(link=' role="button"'),
                            dict(link=' download'), dict(destination="/reference/2"),
                            dict(destination="#part"), dict(destination="mailto:tips@example.org")):
                raw = page(options={3: dict(outer=outer, **options)})
                self.assertFalse(tagged(read(raw), "catalog_title"))

    def test_keep_an_incomplete_or_sponsored_entry_in_review(self):
        for badge in ("Sponsored", "Reklam", "SponsorlU", "Anzeige", "Publicité"):
            raw = page(options={1: dict(text=SUMMARY + " Details…"), 3: dict(label=badge)})
            result = read(raw, mode="english", review_noise=True)
            self.assertEqual(len(tagged(result, "catalog_title")), 4)
            self.assertNotIn("Site 1", result.text)
            self.assertNotIn("Site 3", result.text)
            self.assertTrue(any("Details…" in d.block.text for d in tagged(result, "catalog_excerpt")))
            self.assertTrue(any(badge == d.block.text for d in tagged(result, "article_promotion")))

    def test_ordinary_content_with_a_similar_layout_is_unchanged(self):
        for raw in (
            page(3), page(options={2: dict(label="Measurements in metres")}),
            page(options={4: dict(fields=("Station", "Instrument"))}),
            page(options={2: dict(title="Site 0")}), page(options={0: dict(title="Buy now")}),
            page(options={4: dict(text=SUMMARY.format(i=2))}),
            page(options={0: dict(text=SUMMARY + " Contact user@example.org.")}),
            page(options={5: dict(close="<pre>keep_this()</pre>")}),
            page(options={2: dict(close='<p>Use <code>N = 5</code> for this station.</p>')}),
            page(options={4: dict(label="", role=False)}),
            page(options={i: dict(label="Sponsored") for i in range(5)}),
            page().replace("<article>", "<article><p>Another value</p>"),
            "<p>" + INTRO + "</p>" + page(), "<aside>" + page() + "</aside>",
            page().replace("<li><article>", "<li><section>").replace("</article></li>", "</section></li>"),
        ):
            with self.subTest(start=raw[:90]):
                result = read(raw)
                self.assertFalse(any(d.reasons[0].startswith("catalog_") for d in result.decisions))

    def test_intro_needs_its_own_support(self):
        for raw in (
            page(introduction="A short list."), page(introduction=INTRO + " Write to hi@example.org."),
            page().replace("<h1>Observatory guide</h1>", ""),
            page(introduction='<a href="/all">' + INTRO + "</a>"),
        ):
            result = read(raw)
            self.assertFalse(tagged(result, "catalog_intro"))
            self.assertEqual(len(tagged(result, "catalog_description")), 6)

    def test_preserve_private_review_and_replay(self):
        raw = page(options={3: dict(details="Email archivist@example.org for the complete history.")})
        result = read(raw, review_repeats=True)
        self.assertEqual(len(tagged(result, "catalog_description")), 6)
        self.assertEqual(sum(d.masks for d in result.decisions), 1)
        self.assertNotIn("archivist@example.org", json.dumps(asdict(result)))
        with TemporaryDirectory() as work:
            folder = Path(work)
            src = folder / "sites.html"
            src.write_text(raw, encoding="utf-8")
            output = folder / "filtered"
            run(src, output, article_body=True, audit_corpus=True)
            self.assertTrue(verify_run(output, source=src)["replayed"])
            for p in output.iterdir():
                self.assertNotIn(b"archivist@example.org", p.read_bytes())
                self.assertNotIn(b"/reference/", p.read_bytes())
