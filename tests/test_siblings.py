"""Optional sibling closures must release local styles and retain ancestor boundaries."""

from itertools import product
import unittest

from klaryon import filter_document
from klaryon.html import extract_html
from klaryon.types import Block


class SiblingTests(unittest.TestCase):
    def test_hidden_siblings_match_explicit_closures(self):
        fact = "Do not turn off the pump before the gauge reaches 42 kPa."
        cases = (
            ("<article>", "p", "p", "</article>"),
            ("<article>", "p", "div", "</article>"),
            ("<ul>", "li", "li", "</ul>"),
            ("<dl>", "dt", "dd", "</dl>"),
            ("<dl>", "dd", "dt", "</dl>"),
            ("<article>", "h1", "h3", "</article>"),
            ("<table><tr>", "td", "th", "</tr></table>"),
            ("<table><tr>", "th", "td", "</tr></table>"),
            ("<table>", "tr", "tr", "</table>"),
            ("<table>", "thead", "tbody", "</table>"),
        )
        masks = ('hidden', 'style="display:none"', 'style="visibility:hidden"', 'aria-hidden="true"')
        for (start, first, second, end), mask in product(cases, masks):
            inside = {"tr": "<td>", "thead": "<tr><td>"}.get(first, "")
            child = "" if first == "h1" else "<span>"
            before = f"{start}<{first} {mask}>{inside}{child}Private"
            after = f"<{second}>{inside}{fact}{end}"
            with self.subTest(tag=first, mask=mask):
                actual = extract_html(before + after)
                self.assertEqual(actual, extract_html(before + f"</{first}>" + after))
                self.assertEqual([b.text for b in actual], [fact])
                self.assertEqual(filter_document(before + after, input_format="html",
                                                 article_body=True).text, fact)

    def test_end_inline_scopes_at_cells_and_definitions(self):
        for start, first, second, end in (("<table><tr>", "th", "td", "</table>"),
                                          ("<dl>", "dt", "dd", "</dl>")):
            for inline in ('<a href="#">', "<q>", "<code>", "<kbd>"):
                with self.subTest(first=first, inline=inline):
                    a, b = f"{start}<{first}>{inline}Label", f"<{second}>Actual value 9{end}"
                    self.assertEqual(extract_html(a + b), extract_html(a + f"</{first}>" + b))
        self.assertEqual(extract_html('<table><tr><td><a href="#">Link<td>Body</table>'),
                         [Block("Link Body", kind="table", link_ratio=0.5)])

    def test_inner_lists_and_tables_do_not_close_hidden_ancestors(self):
        pages = (
            "<ul><li hidden><ol><li>A<li>B</ol>C</li><li>Public</ul>",
            "<dl><dd hidden><dl><dt>A<dd>B</dl>C<dt>Public</dl>",
            "<table><tr><td hidden><table><tr><td>A<td>B<tr><td>C</table>D</td><td>Public</table>",
            "<div hidden><p>A<p>B</div><p>Public</p>",
            "<ul hidden><li>A<li>B</ul><p>Public</p>",
            "<table hidden><tr><td>A<td>B<tr><td>C</table><p>Public</p>",
            "<table><tr hidden><td>A<td>B</tr><tr><td>Public</tr></table>",
            "<p><span hidden>A<p>B</p></span></p><p>Public</p>",
        )
        for page in pages:
            with self.subTest(page=page):
                self.assertEqual([b.text for b in extract_html(page)], ["Public"])

    def test_mismatched_end_tags_cannot_escape_skipped_subtrees(self):
        # An SVG is left at an outer end tag instead, as browsers do (test_svg_breakout).
        for element in ("template", "noscript", "iframe", "canvas"):
            with self.subTest(element=element):
                page = (f"<article><{element}></article><p>Private</p></{element}></article>"
                        "<p>Public</p>")
                self.assertEqual(extract_html(page), [Block("Public")])
        page = "<head><iframe><p>Private</p></iframe></head><p>Public</p>"
        self.assertEqual(extract_html(page), [Block("Public")])
        page = "<p>Public <template><p>Private</p></template>text.</p>"
        self.assertEqual(extract_html(page), [Block("Public text.")])

    def test_repeated_and_deep_omissions(self):
        levels = 1600
        nested = "<table><tr><td hidden>" + "<table><tr><td>" * levels
        page = nested + "Private" + "</table>" * levels + "<td>Public</table>"
        self.assertEqual(extract_html(page), [Block("Public", kind="table")])
        self.assertEqual(extract_html("<dl>" + "<dt hidden>A<dd>B" * 600 + "</dl>"),
                         [Block("B", kind="list")] * 600)


if __name__ == "__main__":
    unittest.main()
