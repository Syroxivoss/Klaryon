"""Recover a verified article introduction without including the intervening directory."""
import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


FIRST = (
    "When the first survey began, the river was 15 metres wider than the old map showed. "
    "The team went back to each marker and checked the same distances in the winter."
)
SECOND = (
    "The measurements did not show a steady decrease. We compared the earlier notebooks "
    "with the recent visits to account for the changing seasons on both banks."
)


def section(i):
    return (
        f"<h2>Field station {i}</h2>"
        f"<p>The observers at point {i} counted the saplings on the river bank and "
        "recorded the amount of rainfall in the neighbourhood after the autumn storms.</p>"
    )


def report(*, intro=None, order=range(8), title="<h1>Mapping the river</h1>", wrapper="",
           tail="", label="<li>On this page</li>", tag="li"):
    if intro is None:
        intro = f"<p>{FIRST}</p><p>{SECOND}</p>"
    menu = "".join(f'<{tag}><a href="#s{i}">Field station {i}</a></{tag}>' for i in order)
    return (title + f"<div{wrapper}>{intro}</div>" + "<ul>" + label + menu + "</ul>"
            + "".join(section(i) for i in range(8)) + tail)


def extract(html, **options):
    return filter_document(html, input_format="html", article_body=True, **options)


def restored(result):
    return [d.block.text for d in result.decisions if "article_intro_outline" in d.evidence]


class SeparatedOpeningTests(unittest.TestCase):
    def test_preserves_both_paragraphs_and_no_index_or_title(self):
        html = report()
        result = extract(html)
        self.assertEqual(restored(result), [FIRST, SECOND])
        self.assertTrue(result.text.startswith(FIRST))
        self.assertNotIn("Mapping the river", result.text)
        self.assertNotIn("On this page", result.text)
        self.assertEqual(result.text.count("Field station 4"), 1)
        self.assertEqual(comparison_decisions(html, "html")[2], result.decisions)

    def test_partial_outline_with_metadata_and_unmatched_links(self):
        html = report(order=[0, 10, 1, 2, 3, 4, 12, 14], tag="h3",
                      title='<h1>Field notes</h1><p class="byline">J. K.</p><p>March 2022</p>')
        result = extract(html, review_noise=True, review_repeats=True, preserve_math=True)
        self.assertEqual(restored(result), [FIRST, SECOND])
        self.assertNotIn("Field station 10", result.text)
        self.assertNotIn("March 2022", result.text)

    def test_requires_the_first_section_and_three_distinct_matches_in_order(self):
        for links in [range(1, 9), range(7, -1, -1), [0, 1] * 5, [0, 1, 10, 11, 12, 13, 14, 15]]:
            with self.subTest(order=links):
                self.assertEqual(restored(extract(report(order=links))), [])

    def test_no_title_or_sibling_relationship(self):
        for html in [report(title=""), report(title="<h2>An earlier story</h2>"),
                     report(intro=f"<div><p>{FIRST}</p></div><div><p>{SECOND}</p></div>"),
                     report(intro=f"<p>{FIRST}</p>"), report(intro=f"<p>{FIRST}</p><p>{FIRST}</p>")]:
            self.assertEqual(restored(extract(html)), [])

    def test_prompts_contacts_and_interactive_widgets_do_not_qualify(self):
        for wrapper in [' class="sponsored"', ' class="related-posts"', ' role="menu"']:
            self.assertEqual(restored(extract(report(wrapper=wrapper))), [])
        for prefix in ["Buy now! ", "Read the newsletter. ", "Desk team@example.org. ",
                       "<code>sample</code> ", '<a href="/sign">Join</a> ']:
            html = report(intro=f"<p>{prefix}{FIRST}</p><p>{SECOND}</p>")
            self.assertEqual(restored(extract(html, mask_contacts=False)), [])
            self.assertEqual(restored(extract(html)), [])

    def test_no_copy_of_later_material_or_other_modes(self):
        self.assertEqual(restored(extract(report(tail=f"<p>{SECOND}</p>"))), [])
        for options in ({}, {"mode": "baseline"}):
            self.assertEqual(restored(filter_document(report(), input_format="html", **options)), [])
