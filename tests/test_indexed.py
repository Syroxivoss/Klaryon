"""Verify the relationship between a compact index and separate full entries."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.pipeline import run
from klaryon.quality import comparison_decisions
from klaryon.verify import verify_run


INTRO = (
    "This field guide documents a series of independent mountain surveys conducted over several summers.",
    "The team revisited the same places in winter to see how quickly the snow cover changed.",
)
LABEL = "Northern ridge"
FORMS = (
    "The survey at station {} took place in late September after the first rain of the season. "
    "Local observers measured the depth of the stream and noted that the bridge was still open."
)
TOOL = '<p><a href="/action">Open the map</a></p>'


def article(i, *, full, tag="h3", label=LABEL, target=None, link="", paragraph=FORMS):
    title = f'<{tag}><a href="/stations/{i if target is None else target}"{link}>Station {i}</a></{tag}>'
    brief = f"<ul><li>{label}</li><li>$$</li></ul>"
    detail = f"{TOOL}<p>{label}</p><p>{paragraph.format(i)}</p>"
    return f"<article><div>{title}{detail if full else brief}</div>{TOOL}</article>"


def guide(n=6, *, introduction=True, brief=None, full=None, **options):
    intro = ("<h1>Station notes</h1>" + "".join(f"<p>{p}</p>" for p in INTRO)) if introduction else ""
    first = "".join(article(i, full=False, **(brief or {})) for i in range(n))
    body = "".join(article(i, full=True, **options) for i in (range(n) if full is None else full))
    return intro + first + '<nav><a href="/about">About the project</a></nav>' + body


def read(raw, **kwargs):
    return filter_document(raw, input_format="html", article_body=True, **kwargs)


def entries(result):
    return [d for d in result.decisions if "indexed_entry" in d.evidence]


class IndexedEntriesTests(unittest.TestCase):
    def test_expanded_descriptions_labels_and_introduction(self):
        for size in (6, 12):
            with self.subTest(size=size):
                raw = guide(size)
                result = read(raw)
                expected = list(INTRO)
                for i in range(size):
                    expected.extend((f"Station {i}", LABEL, FORMS.format(i)))
                self.assertEqual(result.text, "\n\n".join(expected))
                self.assertEqual(len(entries(result)), size)
                self.assertEqual(sum("indexed_intro" in d.evidence for d in result.decisions), 2)
                for reason in ("indexed_label", "indexed_title"):
                    self.assertEqual(sum(d.reasons == (reason,) for d in result.decisions), size)
                self.assertEqual(comparison_decisions(raw, "html")[2], result.decisions)
                default = filter_document(raw, input_format="html")
                self.assertFalse(entries(default))
                self.assertNotIn("Station 0", default.text)

    def test_only_confirmed_indices_qualify(self):
        for raw in (
            guide(5), guide(full=[5, 4, 3, 2, 1, 0]), guide(full=[0, 0, 1, 2, 3, 4]),
            guide(brief={"target": 0}), guide(target=0), guide(tag="h2"),
            guide(brief={"link": ' rel="sponsored"'}), guide(link=' role="button"'),
            guide(link=" download"), guide(link=' rel="ugc"'),
            guide(paragraph=FORMS.format(8)), guide(paragraph="Read the report for station {}."),
            guide(paragraph=FORMS + " Contact desk@example.org."), guide(paragraph=FORMS + " More…"),
            guide().replace("Station 2", "Station 3"), guide().replace("Station 3", "Subscribe now"),
            guide().replace("<article>", "<div>").replace("</article>", "</div>"),
            "<aside>" + guide() + "</aside>",
            guide().replace('href="/stations/3"', 'href="/renamed"', 1),
        ):
            with self.subTest(source=raw[220:340]):
                self.assertFalse(entries(read(raw)))

    def test_keep_only_a_verified_qualifier(self):
        for label in ("Other ridge", "Unverified $45", "Order now", "shop@example.org"):
            raw = guide(label=label, brief={} if label == "Other ridge" else {"label": label})
            result = read(raw)
            self.assertEqual(len(entries(result)), 6)
            self.assertFalse(any(d.reasons == ("indexed_label",) for d in result.decisions))
            self.assertNotIn("shop@example.org", result.text)

    def test_ignore_index_below_a_separate_article(self):
        body = "".join(f"<p>{FORMS.format(i + 100)}</p>" for i in range(5))
        raw = "<article><h1>Independent research</h1>" + body + "</article>" + guide(introduction=False)
        result = read(raw)
        self.assertFalse(entries(result))
        self.assertIn(FORMS.format(104), result.text)

    def test_absence_of_intro_and_noise_review(self):
        result = read(guide(introduction=False), mode="english", review_noise=True, review_repeats=True)
        self.assertEqual(len(entries(result)), 6)
        self.assertTrue(all(FORMS.format(i) in result.text for i in range(6)))
        for text in ("About the project", "Open the map", "$$", "/stations/"):
            self.assertNotIn(text, result.text)

    def test_replay_and_masking(self):
        raw = guide() + "<footer>Contact support@example.net here.</footer>"
        with TemporaryDirectory() as work:
            folder = Path(work)
            src = folder / "guide.html"
            src.write_text(raw, encoding="utf-8")
            output = folder / "filtered"
            run(src, output, article_body=True, audit_corpus=True)
            self.assertTrue(verify_run(output, source=src)["replayed"])
            audit = json.loads((output / "audit.jsonl").read_text(encoding="utf-8"))
            self.assertEqual(sum("indexed_entry" in b["signals"] for b in audit["blocks"]), 6)
            for path in output.iterdir():
                self.assertNotIn(b"support@example.net", path.read_bytes())
                self.assertNotIn(b"/stations/", path.read_bytes())


SECTIONS = ("Collection routes", "Measurements", "Hydrology", "Measurements", "Archive")


def report(*, outline=SECTIONS, sections=SECTIONS, tag="main", intro=INTRO[0], note="Table of contents",
           repeat=False):
    links = "".join(f'<li><a href="#section-{i}">{t}</a></li>' for i, t in enumerate(outline))
    body = "".join(
        f'<h2 id="section-{i}">{t}</h2><p>{FORMS.format(1 if repeat and i == 3 else i)}</p>'
        for i, t in enumerate(sections)
    )
    label = f"<p>{note}</p>" if note else ""
    return (f"<{tag}><h1>River records</h1><p>{intro}</p>{label}"
            f"<nav><ol>{links}</ol></nav>{body}</{tag}>")


class ContentsTests(unittest.TestCase):
    def test_lead_before_matching_contents_and_distinct_sections(self):
        for tag in ("article", "main"):
            for label in ("İçindekiler", "", "Inhaltsverzeichnis"):
                raw = report(tag=tag, note=label)
                result = read(raw)
                expected = [INTRO[0]]
                for i, heading in enumerate(SECTIONS):
                    expected.extend((heading, FORMS.format(i)))
                self.assertEqual(result.text, "\n\n".join(expected))
                self.assertEqual(sum("before_contents" in d.evidence for d in result.decisions), 1)
                self.assertEqual(sum(d.reasons == ("contents_heading",) for d in result.decisions), 1)
                self.assertEqual(comparison_decisions(raw, "html")[2], result.decisions)
                self.assertNotIn(INTRO[0], filter_document(raw, input_format="html").text)

    def test_mismatch_and_duplicate_explanations_are_insufficient(self):
        for raw in (
            report(outline=SECTIONS[:2]), report(outline=SECTIONS[::-1]),
            report(outline=SECTIONS + ("Another item",)), report(repeat=True),
            report(tag="div"), report().replace("Measurements", "Methods", 1),
            report().replace('<li><a href=', '<li>Topic <a href=', 1),
            report().replace("<nav>", "<footer>").replace("</nav>", "</footer>"),
            report().replace("</nav>", "</nav></main><main>"),
            report().replace("Collection routes", "Subscribe now"),
            report().replace(FORMS.format(2), "<code>x = 22</code> " + FORMS.format(2)),
            report().replace(FORMS.format(3), "Try desk@example.org instead."),
        ):
            with self.subTest(start=raw[:90]):
                result = read(raw)
                self.assertFalse(any("before_contents" in d.evidence for d in result.decisions))
                self.assertFalse(any(d.reasons == ("contents_heading",) for d in result.decisions))

    def test_opening_requires_a_clear_unlinked_title_and_ordinary_prose(self):
        for raw in (
            report(intro=INTRO[0] + " Contact desk@example.org."),
            report(intro="<a href='/other'>" + INTRO[0] + "</a>"),
            report(intro=INTRO[0] + " <code>version = 1</code>"),
            report().replace("<h1>River records</h1>", ""),
            report().replace("River records", '<a href="/visit">River records</a>'),
            report().replace("<nav>", "</main><main><nav>"),
            report(note="Subscribe to our newsletter to get a new report by email every month."),
        ):
            with self.subTest(start=raw[:90]):
                self.assertFalse(any("before_contents" in d.evidence for d in read(raw).decisions))

    def test_nested_sections_under_a_separate_page_title(self):
        top = ('<header><h1>Survey results for the river</h1>'
               '<p itemprop="author">By Alex Reed</p><button>Share</button></header>')
        body = report(tag="article", intro=INTRO[1]).replace("<h1>River records</h1>", "")
        sub = "<h3>Depth of the stream</h3><p>Rainfall varies from one year to the next.</p>"
        raw = top + body.replace('<h2 id="section-3"', sub + '<h2 id="section-3"')
        result = read(raw)
        self.assertEqual([d.kept_text for d in result.decisions if "before_contents" in d.evidence], [INTRO[1]])
        self.assertTrue(result.text.startswith(INTRO[1] + "\n\nCollection routes"))
        self.assertIn("Depth of the stream", result.text)
        self.assertNotIn("Share", result.text)
        self.assertNotIn("Table of contents", result.text)
        self.assertEqual(result.text.count("Measurements"), 2)
        self.assertEqual(comparison_decisions(raw, "html")[2], result.decisions)
        self.assertNotIn(INTRO[1], filter_document(raw, input_format="html").text)
        for other in (
            raw.replace(top, ""), raw.replace("<header>", "<footer>").replace("</header>", "</footer>"),
            raw.replace("Share", "Buy now"), raw.replace("By Alex Reed", "<code>By Alex Reed</code>"),
            raw.replace("</header>", "</header><p>Other news</p>"),
            raw.replace("Survey results for the river", '<a href="/latest">Survey results</a>'),
            raw.replace(INTRO[1], INTRO[1] + " Contact desk@example.org."),
            raw.replace(INTRO[1], INTRO[1] + " Read more…"),
            raw.replace("<p>" + INTRO[1] + "</p>", "<div><p>" + INTRO[1] + "</p></div>"),
            raw.replace(sub, sub.replace("h3", "h2")),
            raw.replace(sub, "<div>" + sub + "</div>"),
            raw.replace(sub, "<h3><a href='/story'>Related</a></h3>"),
            raw.replace(FORMS.format(2), FORMS.format(0)),
            raw.replace(FORMS.format(4), "<code>var depth</code> " + FORMS.format(4)),
        ):
            with self.subTest(header=other[:200]):
                self.assertFalse(any("before_contents" in d.evidence for d in read(other).decisions))

    def test_subheadings_do_not_replace_a_missing_section(self):
        extra = "<h3>Field notes</h3><p>The figures in this report describe the last full year of observations.</p>"
        raw = report().replace('<h2 id="section-2"', extra + '<h2 id="section-2"')
        self.assertEqual(read(raw).text.split("\n\n")[0], INTRO[0])
        code = read(raw.replace(extra, "<pre>height = field.depth()</pre>"))
        self.assertTrue(code.text.startswith(INTRO[0]))
        self.assertIn("height = field.depth()", code.text)
        for changed in (
            raw.replace("Hydrology", "Missing chapter", 1),
            raw.replace('<h2 id="section-2">Hydrology</h2>', "<h3>Hydrology</h3>"),
            raw.replace("Field notes", "Subscribe now"),
            raw.replace("Field notes", "Test <code>example</code>"),
        ):
            self.assertFalse(any("before_contents" in d.evidence for d in read(changed).decisions))

    def test_multiple_paragraphs_and_an_independent_outline(self):
        same = read(report(note=INTRO[1]))
        self.assertEqual([d.kept_text for d in same.decisions if "before_contents" in d.evidence], list(INTRO))
        separate = read(report().replace("<nav>", "</main><main><nav>"))
        self.assertFalse(any("before_contents" in d.evidence for d in separate.decisions))
        self.assertTrue(any(d.reasons == ("contents_heading",) for d in separate.decisions))
