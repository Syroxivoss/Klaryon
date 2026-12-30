"""Inline fields and print-only components in saved articles."""

from dataclasses import replace
import unittest

from klaryon import filter_document
from klaryon.html import extract_html


OPENING = "Our team mapped the channels that supply water to the eastern end of the valley."
ENDING = "The new survey revealed additional springs in woodland just beyond the main ridge."
TITLE = "<h1>Valley survey</h1>"
BODY = f"<p>{OPENING}</p><p>{ENDING}</p>"
RECORD = (
    '<span class="hidden" data-note="private-note">'
    '<span itemprop="image"><span itemprop="url">https://example.org/stream</span>'
    '<span itemprop="width">600</span><span itemprop="height">400</span></span>'
    '<span itemprop="publisher"><span itemprop="name">Valley News</span></span>'
    '<span itemprop="dateModified">2025-01-29</span>'
    '<span itemprop="mainEntityOfPage"><span itemprop="name">Valley survey and detailed '
    'maps of the eastern channel from the river to the forest</span></span>'
    '</span>'
)
PRINT = "Readers of the paper edition can find an additional foldout map on the back cover."


def reasons(source, label="article_metadata"):
    result = filter_document(source, input_format="html", article_body=True)
    return [d.block.text for d in result.decisions if d.reasons == (label,)]


class PublicationMarkupTests(unittest.TestCase):
    def test_inline_metadata_is_retained_in_review_and_never_splits_the_body(self):
        source = f"<article>{TITLE}{BODY}{RECORD}</article>"
        visible = extract_html(source)
        marked = extract_html(source, article_body=True)
        self.assertEqual([replace(b, article=None) for b in marked], visible)
        self.assertEqual(len(visible), 4)
        self.assertNotIn("private-note", repr(marked))
        self.assertEqual(reasons(source), [visible[-1].text])
        self.assertIn(visible[-1].text, filter_document(source, input_format="html").text)
        for mode in ("combined", "english"):
            result = filter_document(source, input_format="html", article_body=True, mode=mode)
            self.assertEqual(result.text, f"{OPENING}\n\n{ENDING}")
            self.assertEqual(result.decisions[-1].action, "review")

    def test_mixed_or_incomplete_records_do_not_trigger_review(self):
        for line in (
            "See " + RECORD, RECORD + " changed during the project.",
            RECORD.replace('class="hidden"', 'class="hidden-md"'),
            RECORD.replace("https://", ""), RECORD.replace("dateModified", "eventDate"),
            RECORD.replace('itemprop="publisher"', 'itemprop="location"'),
            RECORD.replace("image", "tour"), RECORD.replace("Valley News", "<q>Valley News</q>"),
            RECORD.replace("Valley News", '<span itemprop="description">A long history</span>'),
            RECORD.replace("Valley News", '<a href="news">Valley News</a>'),
            RECORD.replace("Valley News", "editor@example.org"),
        ):
            with self.subTest(line=line):
                html = f"<article><p>{OPENING}</p><p>{line}</p><p>{ENDING}</p></article>"
                self.assertEqual(reasons(html), [])
        for html in (f"<article>{BODY}</article>{RECORD}",
                     f"<article>{BODY}</article><article>{RECORD}</article>",
                     f"<article>{RECORD}<p>Short note.</p></article>"):
            self.assertEqual(reasons(html), [])

    def test_date_needs_a_whole_line_after_a_title(self):
        for date in ("29 Aralık 2025", "Monday, December 29, 2025 at 8:30 am",
                     "Segunda-feira, 29 de dezembro de 2025 às 8:30", "2025-12-29T08:30:15Z"):
            for key in ("datePublished", "DATEMODIFIED"):
                field = f'<time itemprop="{key}"><b>{date}</b></time>'
                html = f"<article>{TITLE} {field} <p>{OPENING}</p></article>"
                self.assertEqual(reasons(html), [date])
                self.assertEqual(reasons(html.replace(TITLE, "")), [])
                self.assertEqual(reasons(html.replace(key, "startDate")), [])
                self.assertEqual(reasons(html.replace(TITLE, TITLE + "<h2>Schedule</h2>")), [])
        for date in ("12", "Autumn", "The results changed on 29 December 2025",
                     "29 December 2025 appeared twice in this account.", "A" * 75 + " 10, 2025"):
            self.assertEqual(reasons(
                f'<article>{TITLE}<span itemprop="datePublished">{date}</span>{BODY}</article>'
            ), [])

    def test_text_near_fields_and_between_blocks_survives(self):
        date = '<span itemprop="datePublished">2025-12-29</span>'
        content = f"<p>The two sites were still connected on {date} when our group returned.</p>"
        html = f"<article>{TITLE}{content}<hr>{BODY}<p>{RECORD}</p><p>{content}</p></article>"
        result = filter_document(html, input_format="html", article_body=True)
        self.assertIn("The two sites were still connected on 2025-12-29 when our group returned.", result.text)
        self.assertIn(ENDING, result.text)
        self.assertEqual(reasons(html), [extract_html(RECORD)[0].text])
        self.assertEqual(reasons(f"<article>{TITLE}{date}<br><br>{date}<p>{OPENING}</p></article>"),
                         ["2025-12-29"])
        edges = f"<article>{TITLE}{date}<br><br>{date}{BODY}</article>"
        result = filter_document(edges, input_format="html", article_body=True)
        self.assertEqual([d.reasons for d in result.decisions[1:3]], [("detached_from_body",)] * 2)

    def test_confirmed_print_component_has_independent_support(self):
        for label in ("print-only", "show-for-print", "visible-print", "d-print-block d-none"):
            group = f'<div class="{label}"><div>{PRINT}</div><p>Fold along the edge.</p></div>'
            html = f"<article>{BODY}{group}</article>"
            self.assertEqual(reasons(html, "article_print"), [PRINT, "Fold along the edge."])
            self.assertIn(PRINT, filter_document(html, input_format="html").text)
            for outside in ("", f"<p>{OPENING}</p>", f"<p>{OPENING}</p>" * 2):
                self.assertEqual(reasons(html.replace(BODY, outside), "article_print"), [])

    def test_responsive_or_ambiguous_components_stay_available(self):
        for label in ("d-none", "d-print-block", "d-none d-md-block d-print-block",
                      "d-none d-print-none", "print", "print-only-text", "hidden-print"):
            html = f'<article>{BODY}<div class="{label}">{PRINT}</div></article>'
            self.assertEqual(reasons(html, "article_print"), [])
        for extra in ("<p>editor@example.org</p>", "<p><code>V = 8</code></p>",
                      "<blockquote>Quoted passage</blockquote>", "<h2>Map</h2>",
                      "<p>More details</p>" * 3, f"<p>{PRINT * 12}</p>"):
            html = f'<article>{BODY}<section class="print-only"><p>{PRINT}</p>{extra}</section></article>'
            self.assertEqual(reasons(html, "article_print"), [])
