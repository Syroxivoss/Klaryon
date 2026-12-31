"""An unclosed inline SVG icon no longer hides the rest of the page."""

import unittest

from klaryon import filter_document
from klaryon.html import extract_html

PROSE = ("Our consultants review the network, the cloud accounts and the remote access setup of each customer, "
         "then write a plan that ranks every risk by cost and urgency before any change is made.")


def page(icon):
    return (f'<html><body><header><a href="/">Home</a>{icon}</header><main><h1>Security consulting</h1>'
            f'<p>{PROSE}</p><h2>Assessments</h2><p>{PROSE.replace("Our", "The")}</p></main></body></html>')


class SvgBreakoutTest(unittest.TestCase):
    def extract(self, icon):
        return filter_document(page(icon), input_format="html", article_body=True).text

    def test_unclosed_svg_ends_at_html_content(self):
        text = self.extract('<svg width="18" height="18" class="icon"></a>')
        self.assertIn("Assessments", text)
        self.assertIn("ranks every risk", text)

    def test_closed_svg_is_unchanged(self):
        text = self.extract('<svg width="18" height="18"><path d="M0 0h18v18H0z"/><text>Menu label</text></svg>')
        self.assertIn("ranks every risk", text)
        self.assertNotIn("Menu label", text)

    def test_html_inside_foreign_object_stays_inside(self):
        text = self.extract('<svg><foreignObject><div>Drawing note</div></foreignObject></svg>')
        self.assertNotIn("Drawing note", text)
        self.assertIn("ranks every risk", text)

    def test_outer_end_tag_closes_svg(self):
        blocks = extract_html("<article><svg></article><p>Shown</p></svg></article><p>After</p>")
        self.assertEqual([b.text for b in blocks], ["Shown", "After"])

    def test_svg_drawing_text_stays_hidden(self):
        blocks = extract_html("<p>Before.</p><svg><g><text>Axis</text><a><path></path></a></g></svg><p>After.</p>")
        self.assertEqual([b.text for b in blocks], ["Before.", "After."])
