"""A short lead-in ending with a colon carries the main text into the list it introduces."""

import unittest

from klaryon import filter_document

INTRO = ("<p>The framework helps you create stand-alone applications that you can run with a single command, "
         "and it takes an opinionated view of the platform so that you can get started with minimum fuss.</p>"
         "<p>You can use it to build services that start quickly, and most applications need very little "
         "configuration before they are ready for production.</p>")
GOALS = ("<li>Provide a radically faster getting-started experience for all development work.</li>"
         "<li>Be opinionated out of the box but get out of the way when requirements change.</li>"
         "<li>Provide the features that are common to large classes of projects, such as metrics.</li>")


class ColonLeadTest(unittest.TestCase):
    def extract(self, lead, items=GOALS):
        page = (f"<html><body><nav><a href='/'>Docs</a></nav><article><h1>Framework</h1>{INTRO}"
                f"<p>{lead}</p><ul>{items}</ul></article><footer>Copyright</footer></body></html>")
        return filter_document(page, input_format="html", article_body=True).text

    def test_list_after_colon_lead_is_kept(self):
        text = self.extract("Our primary goals are:")
        self.assertIn("Our primary goals are:", text)
        self.assertIn("radically faster getting-started", text)

    def test_linked_items_are_not_pulled_in(self):
        links = "".join(f'<li><a href="/{i}">Related guide number {i} for this topic</a></li>' for i in range(3))
        self.assertNotIn("Related guide number", self.extract("See also:", links))
