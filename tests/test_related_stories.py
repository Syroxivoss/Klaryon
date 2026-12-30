"""Review a closing list of related stories without suppressing reading lists."""

from dataclasses import replace
import unittest

from klaryon import filter_document
from klaryon.article import article_plan
from klaryon.html import extract_html
from klaryon.quality import _observe


TITLE = "<h1>Night trains</h1>"
FIRST = "<p>The first night train crossed the border before the end of the summer festival.</p>"
LAST = "<p>During winter the same trains took skiers to the small towns in the mountains.</p>"
LABEL = "<h2>More local stories</h2>"
LINES = (
    '<li>Travelers describe <a href="/snow">winter delays</a></li>',
    '<li>Inspectors test a <a href="/test">new signal</a></li>',
    '<li>Engineers join <a href="/hub">the tracks</a> at a junction</li>',
)
CATEGORY = '<h2>More from <a href="/news">Travel</a></h2>'
SIDE = ('<aside><h3><a href="/city">Top stories</a></h3><ul>'
        '<li><a href="/schedule">New timetable</a></li>'
        '<li><a href="/route">Expanded routes</a></li></ul></aside>')


def page(tail, tag="article", body=FIRST + LAST):
    return f"<{tag}>{TITLE}{body}{tail}</{tag}>"


def feed(title=LABEL, items=LINES, tag="ul"):
    return f"{title}<{tag}>{''.join(items)}</{tag}>"


def related(source, *, mask_contacts=True):
    rows = [_observe(b, mask_contacts, legacy_agreement=True)
            for b in extract_html(source, article_body=True)]
    plan, _, _ = article_plan(rows)
    return [row.block.text for i, row in enumerate(rows) if plan.get(i) == "related_links"]


class RelatedStoriesTests(unittest.TestCase):
    def test_moderately_linked_stories_need_a_label_and_sibling_list(self):
        for tag in ("main", "article"):
            for heading in (LABEL, "<h3>Diğer haberler</h3>", '<div role="heading">Más noticias</div>',
                            '<div class="heading-h3">Recent articles</div>'):
                tail = feed(title=heading)
                source = page(tail, tag)
                self.assertEqual(related(source), [b.text for b in extract_html(tail)])
                self.assertEqual([replace(b, article=None) for b in extract_html(source, article_body=True)],
                                 extract_html(source))
                self.assertNotIn("/snow", repr(extract_html(source, article_body=True)))
                result = filter_document(source, input_format="html", article_body=True)
                if heading.startswith("<h"):
                    self.assertIn("winter delays", filter_document(source, input_format="html").text)
                    self.assertEqual(sum(d.reasons == ("related_links",) for d in result.decisions), 4)
                self.assertNotIn("winter delays", result.text)
                self.assertEqual(result.text, extract_html(FIRST)[0].text + "\n\n" + extract_html(LAST)[0].text)

    def test_only_distinct_visible_stories_at_the_end_qualify(self):
        tail = feed()
        for part in (
            feed(title=""), feed(title="<p>More local stories</p>"), feed(title="<h2>Train schedules</h2>"),
            feed(title="<h2>More people tell stories</h2>"), feed(title="<p>Ek okumalar:</p>"),
            feed(items=LINES[:2]), feed(items=LINES + ('<li>Other sources</li>',)),
            tail.replace("/hub", "/snow#map"), tail.replace("/hub", "#index"),
            tail.replace('href="/hub"', 'rel="sponsored" href="/hub"'),
            tail.replace("the tracks", "<code>the tracks</code>"),
            tail.replace("Travelers", "ticket@train.example"), tail.replace("Travelers", "<q>Travelers</q>"),
            tail.replace(LINES[0], LINES[1].replace("/test", "/a")),
            tail.replace("<ul>", "<ul role='menu'>"), tail.replace("<ul>", "<div><ul>") + "</div>",
            tail.replace(LINES[-1], "</ul><ul>" + LINES[-1]), tail + "<p>Regular reporting follows.</p>",
            tail + FIRST, tail.replace("href=", "download href=", 1),
        ):
            with self.subTest(part=part):
                self.assertEqual(related(page(part), mask_contacts=False), [])
        for body in (FIRST, FIRST * 2, FIRST + "</article><article>" + LAST):
            self.assertEqual(related(page(tail, body=body)), [])

    def test_category_heading_needs_a_link_and_a_linked_aside(self):
        for tag in ("main", "article"):
            source = page(CATEGORY + SIDE, tag)
            self.assertEqual(related(source), ["More from Travel"])
        for tail in (
            CATEGORY, CATEGORY.replace("More from", "Reports about") + SIDE,
            CATEGORY.replace("href", "id") + SIDE, CATEGORY + FIRST + SIDE,
            CATEGORY + SIDE.replace("aside", "section"), CATEGORY + SIDE.replace("href", "id", 1),
            CATEGORY.replace("Travel", "<code>Travel</code>") + SIDE,
            CATEGORY.replace("More from ", "More from") + SIDE, CATEGORY + SIDE + LAST,
            CATEGORY + "</article><article>" + SIDE,
        ):
            self.assertEqual(related(page(tail)), [])
