"""Separate labels about reporting from the article while keeping ordinary tables."""

from dataclasses import replace
import unittest

from klaryon import filter_document
from klaryon.html import extract_html


FIRST = "<p>The local paper contacted several residents to learn how the riverfront had changed over time.</p>"
SECOND = "<p>They described a quiet summer market where farmers sold vegetables from their gardens.</p>"
TITLE = "<h2>Sources</h2>"
LOGO = "<figure><img src='icon' alt=''><figcaption>News desk</figcaption></figure>"
TEXT = ('This article contains <a href="/field">original reporting</a> by the staff. '
        'See the <a href="/chat">discussion page</a> for details of the interviews.')
TABLE = '<table class="no-print"><tr><td>' + LOGO + '</td><td>' + TEXT + '</td></tr></table>'


def page(table=TABLE, heading=TITLE, body=FIRST + SECOND, tag="article", tail=""):
    return f"<{tag}>{body}{heading}{table}{tail}</{tag}>"


def check(html, **options):
    output = filter_document(html, input_format="html", article_body=True, **options)
    return [d.block.text for d in output.decisions
            if d.action == "review" and d.reasons == ("article_provenance",)]


class SourceNoteTests(unittest.TestCase):
    def test_source_note_and_label_go_to_review_together(self):
        for tag in ("main", "article"):
            for style in ('class="no-print"', 'class="d-print-none"', 'role="presentation"'):
                doc = page(TABLE.replace('class="no-print"', style), tag=tag, tail="<footer>Links</footer>")
                plain = extract_html(doc)
                marked = extract_html(doc, article_body=True)
                self.assertEqual([replace(b, article=None) for b in marked], plain)
                expected = [b.text for b in plain[2:5]]
                self.assertEqual(check(doc), expected)
                self.assertEqual(check(doc, mode="english", review_repeats=True, review_noise=True), expected)
                self.assertIn(expected[-1], filter_document(doc, input_format="html").text)
                body = filter_document(doc, input_format="html", article_body=True)
                self.assertEqual(body.text, "\n\n".join(b.text for b in plain[:2]))
                self.assertNotIn("/field", repr(marked[-2].article))

    def test_skip_measurements_quotations_and_contact_information(self):
        for detail in (
            "staff in 2025", "staff on 7 June", "staff with 3.5 kg of equipment",
            "staff and not the guests", "<q>staff</q>", "“staff”", "<code>staff</code>",
            'staff <a href="mailto:user@desk.example">email</a>', "staff at desk@paper.example",
            "<button>staff</button>", "<em>hayır</em>", "staff with an extra paragraph.</td></tr>"
            "<tr><td>Value</td><td>staff",
        ):
            with self.subTest(detail=detail):
                html = page(TABLE.replace("staff", detail))
                for masking in (True, False):
                    self.assertEqual(check(html, mask_contacts=masking), [])
        self.assertIn("3.5 kg", filter_document(page(TABLE.replace("staff", "staff carrying 3.5 kg")),
                                              input_format="html", article_body=True).text)

    def test_ordinary_tables_and_ambiguous_markup_are_unchanged(self):
        for table in (
            TABLE.replace('class="no-print"', ""), TABLE.replace("no-print", "screen"),
            TABLE.replace("<table ", '<table role="grid" '),
            TABLE.replace("<tr>", "<thead><tr><th>Field</th></tr></thead><tr>"),
            TABLE.replace("<td>", '<td rowspan="2">', 1), TABLE.replace("<td>", '<td scope="row">', 1),
            TABLE.replace("</tr>", "<td>Verified</td></tr>"), TABLE.replace("</table>", ""),
            TABLE.replace("</tr>", ""), TABLE.replace("</td>", "", 1), TABLE.replace(LOGO, ""),
            TABLE.replace(LOGO, "<span>Paper</span>"), TABLE.replace("img", "span"),
            TABLE.replace("<img ", "<img hidden "), TABLE.replace("<img ", "<img style='display:none' "),
            TABLE.replace(LOGO, LOGO * 2), TABLE.replace(LOGO, "<table>" + LOGO + "</table>"),
            TABLE.replace("/chat", "/field#chat"), TABLE.replace("href=", "download href=", 1),
            TABLE.replace("href=", 'rel="sponsored" href=', 1), TABLE.replace("href=", "title=", 1),
            TABLE.replace("original reporting", "original material"), TABLE.replace("discussion page", "news page"),
            TABLE.replace("News desk", "News 3"), TABLE.replace("News desk", "The coastal newspaper report"),
        ):
            with self.subTest(table=table):
                self.assertEqual(check(page(table)), [])

    def test_require_a_source_heading_and_two_separate_body_paragraphs(self):
        for html in (
            page(heading=""), page(heading="<h2>Local sources of energy</h2>"), page(heading="<p>Sources</p>"),
            page(heading="<h2><a href='/s'>Sources</a></h2>"), page(heading="<h2><q>Sources</q></h2>"),
            page(tag="div"), page(tag="aside"), page(body=FIRST * 2), page(body=SECOND),
            page(body=FIRST + "<p>Closing words.</p>"), page(body=FIRST + SECOND + "</article><article>"),
            page(tail="<p>The team continued the investigation.</p>"), page(tail=TABLE),
        ):
            with self.subTest(html=html):
                self.assertEqual(check(html), [])
