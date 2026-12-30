"""Keep chapter headings that point back to themselves between independent paragraphs."""
from dataclasses import replace
import unittest

from klaryon import filter_blocks, filter_document
from klaryon.html import extract_html

BEFORE = "<p>We measured the height of every tree in the southern part of the protected valley.</p>"
AFTER = "<p>Each group recorded the measurements in a separate notebook before returning to the bus.</p>"
LABEL = "Field measurements"
LINK = '<h3 id="private-part"><a href="#private-part">Field measurements</a></h3>'


def titles(page, **options):
    result = filter_document(page, input_format="html", article_body=True, **options)
    return [d.kept_text for d in result.decisions if d.reasons == ("section_heading",)]


def body(heading, tag="main"):
    return f"<{tag}>{BEFORE}{heading}{AFTER}</{tag}>"


class LocalHeadingTests(unittest.TestCase):
    def test_one_link_back_to_its_own_heading(self):
        for parent in ("article", "main"):
            for level in ("h2", "h3", "h4", "h5", "h6"):
                page = body(LINK.replace("h3", level), parent)
                self.assertEqual(titles(page), [LABEL])
                result = filter_document(page, input_format="html", article_body=True)
                blocks = extract_html(page, article_body=True)
                self.assertEqual(filter_blocks(blocks, web=True), result)
                self.assertEqual([replace(b, article=None) for b in blocks], extract_html(page))
                self.assertNotIn("private-part", repr(result))
                self.assertNotIn(LABEL, filter_document(page, input_format="html").text)
                self.assertEqual(result.text, "\n\n".join(b.text for b in blocks))
                self.assertEqual(result.decisions[1].block.link_ratio, 1)
                self.assertIn("link_heavy", result.decisions[1].evidence)

    def test_link_with_inline_literal_and_short_preceding_list(self):
        heading = LINK.replace("private-part", "ağaç-ölçümü").replace(LABEL, "Using <code>length</code>")
        items = "<ul><li>First measurement</li><li>Second measurement</li></ul>"
        page = body(items + heading).replace("valley.", "valley:")
        self.assertEqual(titles(page, mode="english", review_repeats=True), ["Using length"])
        source = extract_html(page, article_body=True)
        self.assertEqual(source[-2].literal_spans, ((6, 12),))
        self.assertNotIn("ağaç-ölçümü", repr(source))

    def test_wrong_destination_or_interactive_label(self):
        for change in (
            LINK.replace(' id="private-part"', ""), LINK.replace("#private-part", "#private-Part"),
            LINK.replace("#private-part", "other#private-part"), LINK.replace("#private-part", "#other"),
            LINK.replace("#private-part", "https://example.org/#private-part"),
            LINK.replace("private-part", "z" * 257), LINK.replace("private-part", "two words"),
            LINK.replace("h3", "h1"), LINK.replace(LABEL, "Read more"),
            LINK.replace(LABEL, "Send mail to team@example.org"),
            LINK.replace(LABEL, "Only</a><a href='#private-part'> one"),
            LINK.replace(LABEL, "Field</a> measurements<a href='#other'>"),
            LINK.replace(LABEL, "Field measurements " * 14),
            LINK.replace(LABEL, "123"), LINK.replace(LABEL, "??????"),
            *(LINK.replace("<a ", "<a " + attribute + " ") for attribute in
              ("download", 'role="button"', 'target="_blank"', 'onclick="show()"',
               'rel="ugc"', 'rel="sponsored"', 'class="sponsored-content"')),
        ):
            with self.subTest(change=change):
                self.assertEqual(titles(body(change)), [])
                self.assertEqual(titles(body(change), mask_contacts=False), [])

    def test_skip_titles_menus_cross_article_links_and_lists_of_links(self):
        for page in (
            LINK, body(LINK, "div"), "<main>" + LINK + AFTER + BEFORE + "</main>",
            body(LINK).replace(AFTER, BEFORE), body(LINK).replace(BEFORE, "<p>Short.</p>"),
            body(LINK).replace(AFTER, "<p>Short.</p>"), body(LINK + LINK),
            body("<ul><li><a href='/'>Other page</a></li></ul>" + LINK),
            body("<ol>" + "<li>Field label</li>" * 9 + "</ol>" + LINK),
            body("</main><main>" + LINK), body(LINK + "</main><main>"),
            body('<div class="related-posts">' + LINK + "</div>"),
            *(body(f"<{tag}>{LINK}</{tag}>") for tag in ("nav", "footer", "aside", "header", "form", "figure")),
        ):
            with self.subTest(page=page):
                self.assertEqual(titles(page), [])
