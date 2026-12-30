"""Review groups of related stories with compact author and date footers."""

from dataclasses import replace
import unittest

from klaryon import filter_document
from klaryon.html import extract_html


FIRST = "We walked across the hills every morning and reached the lake before the first ferry arrived."
LAST = "The old lighthouse let us find the harbor long before we could see the village beyond the beach."
LABEL = "<div>You may also enjoy</div>"
TITLE = "Inside the stone lighthouse"
DESC = "The guide explains how stone towers were built along the northern coast."
TITLE_TWO = "Building paths in the hills"
DESC_TWO = "A group of volunteers built paths through the woods."
FOOT = '<footer><p><a href="/writers">The reporter</a></p><p>Local desk</p><p>June 4</p></footer>'


def card(title=TITLE, description=DESC, footer=FOOT, name="teaser", target="/tower"):
    return (f'<article><div class="{name}"><h2><a href="{target}">{title}</a></h2>'
            f'<p>{description}</p>{footer}</div></article>')


ONE = card()
TWO = card(TITLE_TWO, DESC_TWO, target="/hills")


def page(group=ONE + TWO, label=LABEL, tag="article", tail="<div>Topics</div>"):
    return f"<{tag}><p>{FIRST}</p><p>{LAST}</p>{label}{group}{tail}</{tag}>"


def review(html, **options):
    return filter_document(html, input_format="html", article_body=True, **options)


def previews(html, **options):
    return [d.block.text for d in review(html, **options).decisions if d.reasons == ("article_preview",)]


class PreviewSeriesTests(unittest.TestCase):
    def test_recommendations_with_author_and_date_do_not_extend_the_story(self):
        for tag in ("main", "article"):
            for label in ("You may also enjoy", "Other articles", "También te puede interesar", "Bunları da okuyun"):
                html = page(label=f"<h3>{label}</h3>", tag=tag)
                base = filter_document(html, input_format="html")
                self.assertIn(DESC, base.text)
                result = review(html, mode="english", review_repeats=True)
                self.assertEqual(result.text, FIRST + "\n\n" + LAST)
                self.assertEqual(previews(html), [label, DESC])
                self.assertTrue(all(d.action == "drop" and d.reasons == ("navigation",)
                                    for d in result.decisions if d.block.region == "footer"))
                self.assertTrue(all(d.action == "review" for d in result.decisions
                                    if d.reasons == ("article_preview",)))
                self.assertEqual([replace(b, article=None) for b in extract_html(html, article_body=True)],
                                 extract_html(html))

    def test_require_a_recognized_label_after_distinct_anchors(self):
        for source in (
            page(label=""), page(label="<div>Travel report</div>"),
            page(label="<div>Read next year</div>"), page(label="<p><q>Read next</q></p>"),
            page(label='<p><a href="/pick">Read next</a></p>'), page(label="<p>Read next 2026</p>"),
            page(label="<aside>Read next</aside>"), page(tag="div"), page().replace(FIRST, LAST),
            page().replace(LAST, "End."), page().replace(FIRST, "Start."),
            page().replace(LABEL, "<h2>New section</h2>" + LABEL),
            page(tail=f"<p>{LAST}</p>"), page(tail="<article>Next</article>"),
        ):
            with self.subTest(source=source):
                self.assertEqual(previews(source), [])
                general = filter_document(source, input_format="html")
                self.assertEqual(DESC in review(source).text, DESC in general.text)

    def test_incomplete_and_ambiguous_cards_never_supply_the_group(self):
        for bad in (
            "", ONE, card(TITLE_TWO), card(description=DESC_TWO), TWO.replace("href=", "title=", 1),
            TWO.replace("<h2>", "<p>").replace("</h2>", "</p>"), TWO.replace("teaser", "feature"),
            TWO.replace(FOOT, "<p>More information follows.</p>" + FOOT),
            TWO.replace(FOOT, "<pre>  limit = 2</pre>" + FOOT),
            TWO.replace(FOOT, "<table><tr><td>22</td></tr></table>" + FOOT),
            TWO.replace(FOOT, "<footer><p>" + LAST + "</p></footer>"),
            TWO.replace(FOOT, FOOT + FOOT), TWO.replace(FOOT, ""),
            TWO.replace(DESC_TWO, '<a href="/">Paths</a> ' + DESC_TWO),
            TWO.replace(DESC_TWO, "Walking paths."), TWO.replace(DESC_TWO, DESC_TWO * 9),
            TWO.replace(DESC_TWO, "<q>" + DESC_TWO + "</q>"),
            TWO.replace(DESC_TWO, "The team did not find a safe trail through the cliffs."),
            TWO.replace(DESC_TWO, "The team discovered 15 safe trails crossing the island."),
            TWO.replace(DESC_TWO, "Send details to press@news.example before the next meeting."),
            TWO.replace(TITLE_TWO, "<code>" + TITLE_TWO + "</code>"),
            TWO.replace("Local desk", "news@island.example"),
            TWO.replace("Local desk", "<kbd>Home</kbd>"),
        ):
            with self.subTest(bad=bad):
                self.assertEqual(previews(page(ONE + bad), mask_contacts=False), [])
                self.assertIn(DESC, review(page(ONE + bad)).text)

    def test_structured_labels_and_existing_ui_checks(self):
        for label in (f"<figure>{LABEL}</figure>", f'<div class="print-only">{LABEL}</div>',
                      f"<blockquote>{LABEL}</blockquote>"):
            self.assertEqual(previews(page(label=label)), [])
        result = review(page(label="<h2>Read next</h2>"))
        self.assertEqual(result.decisions[2].reasons, ("ui_text",))
        self.assertNotIn(DESC, result.text)
