"""Check article boundaries and short structured material without site-specific hooks."""

import unittest

from klaryon import filter_document


class ContextTest(unittest.TestCase):
    def test_prose_island_preserves_lists_and_quarantines_detached_cards(self):
        page = """
        <article>
          <p>Building a reliable instrument starts with a clear definition of how it will be measured.</p>
          <ul><li>Temperature</li><li>Pressure</li></ul>
          <p>Each reading uses the same measurement interval so comparisons remain useful over time.</p>
          <nav>Explore more</nav><ul><li>Popular tutorials</li><li>New releases</li></ul>
        </article>
        """
        result = filter_document(page, input_format="html")
        self.assertIn("Temperature", result.text)
        self.assertNotIn("Popular tutorials", result.text)
        self.assertEqual(result.decisions[-1].action, "review")
        self.assertIn("detached_from_body", result.decisions[-1].reasons)

    def test_a_short_reference_page_does_not_require_dense_prose(self):
        page = "<main><h2>Options</h2><ul><li>Small</li><li>Large</li></ul></main>"
        self.assertEqual(filter_document(page, input_format="html").text,
                         "Options\n\nSmall\n\nLarge")

    def test_quoted_grammar_is_not_flattened_into_a_rule(self):
        page = "<article><blockquote>They is here.</blockquote></article>"
        self.assertEqual(filter_document(page, input_format="html").text, "They is here.")
