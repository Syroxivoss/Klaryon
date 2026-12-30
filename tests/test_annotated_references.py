"""Check the boundary between annotated reading material and link menus."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


INTRO = (
    "<p>Researchers recorded water levels in winter along two rivers in the western valley.</p>"
    "<p>The northern basin did not freeze during the final week despite the earlier fall in temperature.</p>"
)
TITLE = "<h3>Sources for the survey:</h3>"
FILES = (
    '<p><a href="/private-key/methods.pdf">Winter survey methods</a> (PDF)<br>'
    '<a href="/private-key/results.epub">Analysis of the final measurements</a> (epub)</p>'
)
FIRST = (
    "<p>Field studies on winter rivers:</p><ul>"
    '<li>Field notes from <a href="/private-key/maps">River Atlas</a> explain how depth is measured '
    "at each station and how to calculate the flow when water covers both banks.</li>"
    '<li>The <a href="/private-key/ice">Snow and ice report</a> covers the same valley but compares '
    "more than a decade of data with separate figures for every month.</li></ul>"
)
LAST = (
    "<p>Additional resources on winter rivers:</p><ol>"
    '<li>Coastal institute (2018). <a href="/private-key/wind">Wind over frozen water</a> '
    "| Volume four. The last chapter discusses the effect of wind on the rate of evaporation.</li>"
    '<li>Stream monitors describe <a href="/private-key/banks">Changing river banks</a> and explain '
    "why water levels measured near the shore differ from those reported for the main channel.</li></ol>"
)
DOC = "<article>" + INTRO + TITLE + FILES + FIRST + LAST + "</article>"


def select(source, **opts):
    return filter_document(source, input_format="html", article_body=True, **opts)


def references(result):
    return [d for d in result.decisions if d.reasons == ("annotated_reference",)]


class ClosingReferencesTests(unittest.TestCase):
    def test_distinct_linked_titles_and_annotated_lists_are_one_section(self):
        result = select(DOC)
        self.assertEqual(len(references(result)), 7)
        self.assertTrue(all(d.action == "keep" and d.block.text == d.kept_text for d in result.decisions))
        self.assertIn("did not freeze", result.text)
        self.assertIn("(2018)", result.text)
        self.assertIn("(PDF)", result.text)
        self.assertNotIn("/private-key", repr(result))
        self.assertEqual(comparison_decisions(DOC, "html")[2], result.decisions)

    def test_file_titles_optional_and_localized_captions(self):
        for tag in ("article", "main"):
            source = DOC.replace("article", tag).replace(FILES, "")
            source = source.replace("Sources for the survey", "Karlı vadiler üzerine rapor")
            source = source.replace("Field studies on winter rivers", "Karlı vadiler üzerine çalışmalar")
            source = source.replace("Additional resources on winter rivers", "Karlı vadiler için kaynaklar")
            with self.subTest(tag=tag):
                self.assertEqual(len(references(select(source))), 6)

    def test_article_policy_only_and_review_remains_available(self):
        for mode in ("combined", "english", "baseline"):
            self.assertFalse(references(filter_document(DOC, input_format="html", mode=mode)))
        self.assertEqual(len(references(select(DOC, mode="english", review_repeats=True))), 7)
        source = DOC.replace("The last chapter", "Contact report@example.org. The last chapter")
        for mask in (True, False):
            self.assertFalse(references(select(source, mask_contacts=mask)))

    def test_reject_incomplete_or_unrelated_lists(self):
        for part in (
            INTRO, TITLE, FIRST, LAST, "</article>", "</ol>", "Additional resources",
            "Field studies on winter rivers", "The northern basin did not freeze during the final week",
        ):
            with self.subTest(part=part):
                self.assertFalse(references(select(DOC.replace(part, ""))))

    def test_reject_commands_sponsored_and_repeated_destinations(self):
        for attr in (
            'rel="sponsored"', 'rel="ugc"', 'role="button"', "download", 'onclick="x"',
            'aria-disabled="true"', 'class="cta"', "hidden",
        ):
            with self.subTest(attr=attr):
                source = DOC.replace('<a href="/private-key/banks"', f'<a {attr} href="/private-key/banks"')
                self.assertFalse(references(select(source)))
        for target in ("#fragment", "/private-key/ice", "/private-key/results.epub#next", "mailto:x@y.test"):
            with self.subTest(target=target):
                self.assertFalse(references(select(DOC.replace("/private-key/banks", target))))

    def test_reject_prompts_disguised_as_annotations(self):
        for title in ("Visit our shop", "Subscribe today", "Buy now", "Sponsored offer", "Read more",
                      "İndirimli fiyat", "See https://example.org", "Field notes | Next story"):
            with self.subTest(title=title):
                self.assertFalse(references(select(DOC.replace("Changing river banks", title))))

    def test_reject_inconsistent_format_markers(self):
        for part in ("(PDF)", "methods.pdf", "(epub)", "Winter survey methods"):
            with self.subTest(part=part):
                self.assertFalse(references(select(DOC.replace(part, "invalid"))))

    def test_an_untrusted_last_item_cannot_leave_a_trusted_prefix(self):
        for extra in (
            "<li>New section</li>", "<li><a href='/contact'>Contact us</a></li>",
            "<li><button>Continue</button></li>", "<li><code>rate = 0</code></li>",
        ):
            with self.subTest(extra=extra):
                self.assertFalse(references(select(DOC.replace("</ol>", extra + "</ol>"))))

    def test_other_containers_cannot_finish_the_section(self):
        for container in ("aside", "div", "nav", "article", "form", "footer", "template"):
            with self.subTest(container=container):
                source = DOC.replace(LAST, f"<{container}>{LAST}</{container}>")
                self.assertFalse(references(select(source)))

    def test_a_sibling_list_cannot_extend_the_verified_section(self):
        following = "<ul><li>Read the <a href='/index'>other local titles</a> from this publisher.</li></ul>"
        for heading in ("h2", "h3", "h4", "h5"):
            source = "<article><div>" + INTRO + TITLE.replace("h3", heading)
            source += FILES + FIRST + LAST + "</div>" + following + "</article>"
            with self.subTest(heading=heading):
                result = select(source)
                self.assertEqual(len(references(result)), 7)
                self.assertNotIn("other local titles", result.text)
                self.assertNotIn(result.decisions[-1], references(result))

    def test_explanatory_prose_required_in_each_group(self):
        group = (
            "<p>Field studies on winter rivers:</p><ul>"
            '<li>Local pages on <a href="/north">Town streets</a>.</li>'
            '<li>Our pages on <a href="/south">Railway stations</a>.</li></ul>'
        )
        self.assertFalse(references(select(DOC.replace(FIRST, group))))

    def test_needs_overlap_with_the_article_and_the_other_caption(self):
        for source in (DOC.replace("winter rivers", "desert wells"), DOC.replace("winter rivers", "dry land", 1)):
            self.assertFalse(references(select(source)))

    def test_nested_typography_and_visible_symbols_survive(self):
        source = DOC.replace("Volume four", "Volume four, 15<sup>th</sup> edition")
        result = select(source)
        self.assertEqual(len(references(result)), 7)
        self.assertIn("15th edition", result.text)
