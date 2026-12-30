"""Treat linked heading symbols as layout, preserving the source and review offsets."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.decisions import summarize_decisions
from klaryon.html import extract_html
from klaryon.pipeline import run
from klaryon.preview import build_preview
from klaryon.quality import comparison_decisions
from klaryon.report import build_report
from klaryon.review import _entry, build_review
from klaryon.verify import verify_run


FIRST = "<p>Our next project covers the physical properties of materials found across the plateau.</p>"
LAST = "<p>Compare the result with the previous measurement before moving on to the final exercise.</p>"
LINK = '<a href="#private-location" class="headerlink">¶</a>'


def lesson(text="Field notes", link=LINK, *, section=True):
    attrs = ' id="private-location"'
    return ("<main>" + FIRST + "<section" + (attrs if section else "") + ">"
            + "<h3" + ("" if section else attrs) + ">" + text + link + "</h3>"
            + LAST + "</section></main>")


def one(page, **options):
    rows = filter_document(page, input_format="html", article_body=True, **options)
    return next(d for d in rows.decisions if d.block.kind == "heading")


class HeadingMarkers(unittest.TestCase):
    def test_linked_symbol_in_one_review_span_with_original_offsets(self):
        for direct in (True, False):
            for symbol in ("¶", "#", "🔗", "🔗\ufe0f"):
                raw = lesson("A <code>cafe\u0301</code> ☀ example ", LINK.replace("¶", symbol), section=direct)
                heading = one(raw)
                self.assertEqual((heading.action, heading.kept_text), ("partial", "A café ☀ example"))
                span, = heading.review_spans
                self.assertEqual(span.rules, ("heading_marker",))
                self.assertEqual(span.start, len(heading.kept_text) + 1)
                self.assertEqual(heading.block.text[span.start:span.end], symbol)
                self.assertNotIn("private-location", repr(heading.block))
                self.assertEqual(heading.block.literal_spans, ((2, 6),))
                self.assertTrue(extract_html(raw)[1].text.endswith(symbol))
                self.assertIn(symbol, filter_document(raw, input_format="html").text)

    def test_skip_nonlocal_links_trailing_words_code_and_unmarked_symbols(self):
        for link in (
            "¶", LINK + " later", LINK + " another " + LINK, LINK.replace("¶", "§"),
            LINK.replace("¶", "¶¶"), LINK.replace("¶", "<code>¶</code>"),
            LINK.replace("¶", "reference ¶"), LINK.replace("¶", "1"),
            LINK.replace("headerlink", "ordinary"), LINK.replace(' href', ' download href'),
            LINK.replace("#private-location", "#different"), LINK.replace("#private", "/other#private"),
            LINK.replace("<a ", '<a rel="sponsored" '), LINK.replace("<a ", '<a role="button" '),
            LINK.replace("<a ", '<a target="_blank" '), LINK.replace("<a ", '<a onclick="go()" '),
        ):
            with self.subTest(link=link):
                self.assertNotIn("heading_marker", one(lesson(link=link)).reasons)
        self.assertEqual(one(lesson("Programming in C", LINK.replace("¶", "#"))).kept_text, "Programming in C#")
        self.assertEqual(one(lesson("Call team@example.org")).review_spans, ())
        self.assertEqual(one(lesson().replace("<h3>", '<h3 id="other">')).review_spans, ())
        self.assertEqual(one(lesson().replace("<section", "<div").replace("</section>", "</div>")).review_spans, ())
        self.assertEqual(one(lesson().replace(FIRST, "").replace(LAST, "")).review_spans, ())
        self.assertEqual(one(lesson().replace("<main>", "<nav>").replace("</main>", "</nav>")).review_spans, ())

    def test_keep_other_occurrences_in_text_and_code(self):
        sample = '<pre>print("¶")</pre><p>Try the ¶ symbol here.</p>'
        article = lesson("Section ¶ in a paragraph")
        raw = article.replace(LAST, sample + LAST)
        self.assertEqual(one(raw).kept_text, "Section ¶ in a paragraph")
        self.assertEqual(filter_document(raw, input_format="html", article_body=True).text.count("¶"), 3)
        for option in (True, False):
            result = filter_document(article + sample, input_format="html", article_body=option)
            last = result.decisions[-1]
            self.assertEqual((last.action, last.block.text), ("review", "Try the ¶ symbol here."))
            self.assertEqual(last.review_spans, ())

    def test_no_second_copy_when_the_marker_is_removed(self):
        for repeat in (True, False):
            for page in (lesson().replace(FIRST, FIRST + "<h3>Field notes</h3>"),
                         lesson().replace(LAST, "<h3>Field notes</h3>" + LAST)):
                result = filter_document(page, input_format="html", article_body=True, review_repeats=repeat)
                self.assertEqual(result.text.count("Field notes"), 1)
                self.assertEqual(sum("block_copy" in d.reasons for d in result.decisions), 1)
                self.assertNotIn("¶", result.text)

    def test_queue_report_replay_and_preview_distinguish_markers_from_language_checks(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "page.html"
            source.write_text(lesson(), encoding="utf-8")
            for name in ("combined", "english"):
                opt = dict(mode=name, article_body=True, review_repeats=True, audit_english=name == "combined")
                target = root / name
                info = run(source, target, audit_corpus=True, audit_density=True, **opt)
                self.assertEqual(info["heading_markers_for_review"], 1)
                self.assertEqual(info["sentences_for_review"], 0)
                self.assertEqual(info.get("english_rules", {}), {})
                self.assertEqual(info["repeat_rules"], {})
                verify_run(target, source=source)
                marker = json.loads((target / "review.jsonl").read_bytes())
                self.assertEqual(marker["text"], "¶")
                self.assertEqual((marker["start"], marker["end"]), (11, 12))
                self.assertNotIn("private-location", (target / "audit.jsonl").read_text(encoding="utf-8"))
                self.assertEqual(summarize_decisions(target)["by_reason"]["heading_marker"]["pending"], 1)
                overview = build_report(target, root / (name + "-report.html"))
                self.assertEqual(overview["review_groups"], {"Article layout": 1})
                self.assertEqual(overview["heading_markers_for_review"], 1)
                review = build_review(target, root / (name + "-review.html"), reason="heading_marker")
                self.assertEqual(review["matching_rows"], 1)
                for hide in (False, True):
                    preview = root / f"{name}-{hide}.html"
                    totals = build_preview(source, preview, hide_text=hide, **opt)
                    self.assertEqual(totals["reviewed_sentences"], 0)
                    self.assertEqual(totals["heading_markers_for_review"], 1)
                    self.assertEqual("Field notes" in preview.read_text(encoding="utf-8"), not hide)


def numbered_page(
    numbers=(1, 2, 3), *, prefix="section", tag="main", level="h2", kind="heading-anchor",
    before="", inside="", after="", suffix="", parent="", headings=None,
):
    parts = [f"<{tag}>", FIRST]
    for i, value in enumerate(numbers):
        target = f"{prefix}{value}"
        title = headings[i] if headings else f"Details of station {chr(65 + i % 26)} in report {i + 1}"
        link = f'<a href="#{target}" class="{kind}">{inside}#{target}{suffix}</a>'
        line = f'<{level} id="{target}">{title}{before}{link}{after}</{level}>'
        if parent:
            line = f"<{parent}>{line}</{parent}>"
        parts += [line, f"<p>Our colleagues compared the local survey with the observations from visit {i + 1}.</p>"]
    return "".join(parts) + LAST + f"</{tag}>"


def reviewed(source, **options):
    result = filter_document(source, input_format="html", article_body=True, **options)
    return [d for d in result.decisions if "numbered_heading_link" in d.evidence]


class NumberedHeadingTests(unittest.TestCase):
    def test_matching_sibling_anchors_can_be_reviewed_in_place(self):
        for tag, prefix in (("main", "section"), ("article", "BÖLÜM_"), ("article", "heading-")):
            for space in ("", " "):
                page = numbered_page(prefix=prefix, tag=tag, before=space)
                headings = reviewed(page)
                self.assertEqual(len(headings), 3)
                for i, d in enumerate(headings, 1):
                    self.assertEqual((d.action, d.reasons), ("partial", ("heading_marker",)))
                    span, = d.review_spans
                    self.assertEqual(d.block.text[span.start:span.end], f"#{prefix}{i}")
                    self.assertEqual(span.start, len(d.kept_text) + len(space))
                    self.assertEqual(d.kept_text, f"Details of station {chr(64 + i)} in report {i}")
                default = filter_document(page, input_format="html")
                self.assertIn(f"#{prefix}2", default.text)
                self.assertEqual(default.decisions, comparison_decisions(page, "html")[1])
                self.assertEqual(reviewed(page, review_noise=True, preserve_math=True), headings)

    def test_requires_a_consistent_series_of_distinct_titles(self):
        for values in ((1,), (1, 2), (1, 3, 4), (3, 2, 1), (3, 3, 4), (0, 1, 2), (1, 2, 3, 8)):
            self.assertFalse(reviewed(numbered_page(values)), values)
        for page in (
            numbered_page(parent="section"), numbered_page(tag="nav"), numbered_page(tag="div"),
            numbered_page(level="h1"), numbered_page(kind="link"), numbered_page(suffix=" above"),
            numbered_page(headings=("Report by the river", "Report by the river", "High water in town")),
            numbered_page().replace("section2", "heading2"),
            numbered_page().replace('<h2 id="section2"', '<h2 id="unrelated"'),
            numbered_page().replace('href="#section2"', 'href="/page#section2"'),
            numbered_page().replace(">#section2", ">#section7"),
            numbered_page().replace("</a>", "</a> is an example", 1),
            numbered_page().replace("section3", "section03"),
        ):
            self.assertFalse(reviewed(page))
        self.assertEqual(len(reviewed(numbered_page(range(1, 129)))), 128)
        self.assertFalse(reviewed(numbered_page(range(1, 130))))

    def test_keep_other_numbers_tags_and_code(self):
        for prefix in ("", "item", "price", "page", "issue", "version", "C", "project_"):
            self.assertFalse(reviewed(numbered_page(prefix=prefix)))
        for before in (" except for #", " C#", " <code>5</code>", " desk@example.org"):
            self.assertFalse(reviewed(numbered_page(before=before), mask_contacts=False))
        page = numbered_page(before=" 2026")
        self.assertEqual(len(reviewed(page)), 3)
        self.assertTrue(all(d.kept_text.endswith("2026") for d in reviewed(page)))
        self.assertIn("#section3", one(numbered_page((3,))).kept_text)

    def test_never_remove_a_control_or_an_unrelated_link(self):
        for attr in (
            'onclick="go()"', 'role="button"', 'aria-disabled="true"', 'target="_blank"',
            'download', 'rel="sponsored"', 'title="unrelated" onclick="go()"',
        ):
            self.assertFalse(reviewed(numbered_page().replace("<a ", f"<a {attr} ", 1)), attr)
        for text in ("<code>#section2</code>", "<a href='/else'>extra</a>", "§2"):
            self.assertFalse(reviewed(numbered_page().replace(">#section2<", f">{text}<")))
        page = numbered_page().replace("<h2", '<h2 class="promo"')
        self.assertFalse(reviewed(page))

    def test_a_numbered_permalink_does_not_count_as_a_sentence(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "note.html"
            source.write_text(numbered_page(before=" cafe\u0301 "), encoding="utf-8")
            target = root / "output"
            stats = run(source, target, article_body=True, review_repeats=True)
            self.assertEqual(stats["heading_markers_for_review"], 3)
            self.assertEqual(stats["sentences_for_review"], 0)
            verify_run(target, source=source)
            rows = [json.loads(s) for s in (target / "review.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual([d["text"] for d in rows], ["#section1", "#section2", "#section3"])
            for d in rows:
                self.assertEqual(d["end"] - d["start"], len(d["text"]))
            counts = build_report(target, root / "report.html")
            self.assertEqual(counts["heading_markers_for_review"], 3)
            queue = build_review(target, root / "review.html", reason="heading_marker")
            self.assertEqual(queue["matching_rows"], 3)
            for hide in (True, False):
                preview = root / f"preview-{hide}.html"
                stats = build_preview(source, preview, hide_text=hide, article_body=True)
                self.assertEqual(stats["heading_markers_for_review"], 3)
                self.assertEqual("#section3" in preview.read_text(encoding="utf-8"), not hide)

    def test_review_needs_article_evidence_and_matching_marker_text(self):
        span = {"start": 18, "end": 27, "rules": ["heading_marker"]}
        item = dict(id="1", index=1, text="#section2", reason=span["rules"], start=18, end=27)
        block = dict(index=1, kind="heading", region="main", action="partial", reason=item["reason"],
                     signals=["numbered_heading_link"], masks=0, review_spans=[span])
        self.assertEqual(_entry(item, block, span, show_text=True)["text"], "#section2")
        for change in (dict(signals=[]), dict(kind="paragraph"), dict(masks=1), dict(region="footer"),
                       dict(reason=["block_copy"]), dict(review_spans=[span, span])):
            with self.assertRaises(ValueError):
                _entry(item, dict(block, **change), span, show_text=True)
        with self.assertRaises(ValueError):
            _entry(dict(item, text="#project2"), block, span, show_text=True)

    def test_deduplication_uses_the_preserved_title(self):
        page = numbered_page()
        plain = "<h2>Details of station A in report 1</h2>"
        source = page.replace(FIRST, FIRST + plain)
        result = filter_document(source, input_format="html", article_body=True)
        self.assertEqual(result.text.count("Details of station A in report 1"), 1)
        d = next(d for d in result.decisions if d.block.text.endswith("#section1"))
        self.assertEqual((d.action, d.reasons), ("drop", ("heading_marker", "block_copy")))
