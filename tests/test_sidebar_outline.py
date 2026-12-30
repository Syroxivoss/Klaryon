"""Check introductions before an on-page index of sections and subsections."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


INTRO = (
    "<p>Before we began the survey the engineers spent three weeks measuring water levels on the southern shore.</p>"
    "<p>Our instruments gave very similar results to those recorded by the local authority on earlier visits.</p>"
)
HEADING = "<h1>Collecting data along the shore</h1>"


def links(n):
    return (
        f"<details><summary>Section {n}</summary><ul>"
        f'<li><a href="#part-{n}">Visit section {n}</a></li>'
        f'<li><a href="#a-{n}">Morning records {n}</a></li>'
        f'<li><a href="#b-{n}">Afternoon records {n}</a></li>'
        "</ul></details>"
    )


def section(n):
    return (
        f'<h2 id="part-{n}">Observations at site {n}</h2>'
        f"<p>We spent the first hour on day {n} checking the calibration of the gauge at each location.</p>"
        f'<h3 id="a-{n}">Morning records {n}</h3>'
        f"<p>Early arrivals at station {n} found the sea had changed colour after several days of strong winds.</p>"
        f'<h3 id="b-{n}">Afternoon records {n}</h3>'
        f"<p>At the end of day {n} the water level rose again and we returned to the original location.</p>"
    )


def page(*, intro=INTRO, count=3, title=HEADING, tag="main", extra=""):
    index = "".join(links(n) for n in range(count))
    story = "".join(section(n) for n in range(count))
    return f"<{tag}><div>{title}{intro}</div><aside>{index}{extra}</aside><div>{story}</div></{tag}>"


def read(source, **options):
    return filter_document(source, input_format="html", article_body=True, **options)


def restored(r):
    return [d for d in r.decisions if "before_contents" in d.evidence]

class SidebarOutlineTests(unittest.TestCase):
    def test_only_the_intro_returns_before_two_groups_and_their_nested_headings(self):
        for tag in ("main", "article"):
            with self.subTest(tag=tag):
                source = page(tag=tag, count=2)
                r = read(source)
                self.assertEqual([d.block.text for d in restored(r)], [d.block.text for d in r.decisions[1:3]])
                self.assertTrue(all(d.action == "keep" and d.reasons == ("prose",) for d in restored(r)))
                self.assertTrue(r.text.startswith("Before we began"))
                self.assertNotIn("Visit section", r.text)
                self.assertEqual(r.text.count("Morning records 0"), 1)
                self.assertEqual(r.decisions, comparison_decisions(source, "html")[2])
                plain = filter_document(source, input_format="html")
                self.assertFalse(restored(plain))
                self.assertNotIn("part-0", repr(r.decisions))

    def test_an_index_can_have_a_second_set_of_controls(self):
        result = read(page(extra="<select><option>Jump to a section</option></select>"))
        self.assertEqual(len(restored(result)), 2)
        self.assertNotIn("Jump to a section", result.text)
        positioned = [d for d in result.decisions if d.block.article.section_link]
        self.assertEqual(len(positioned), 3)
        for n, d in enumerate(positioned):
            self.assertFalse(d.kept_text)
            start, level, target = d.block.article.section_link
            self.assertEqual((start, level), (2, "h2"))
            self.assertEqual(result.decisions[target - 1].block.text, f"Observations at site {n}")

    def test_a_list_and_its_heading_can_identify_the_same_position(self):
        html = page()
        head = '<h3 id="a-1">Morning records 1</h3>'
        for tag in (head, "<h3>Morning records 1</h3>"):
            linked = html.replace(head, f'<ul><li id="a-1">{tag}</li></ul>')
            self.assertEqual(len(restored(read(linked))), 2)
        changed = html.replace(head, '<ul><li id="a-1"><h3>Visit our store</h3></li></ul>')
        self.assertFalse(restored(read(changed)))

    def test_every_link_must_have_a_different_local_destination(self):
        for target in ("", "#", "#missing", "#part-0", "#a-2", "https://example.org/#part-1",
                       "another.html#part-1", "#part 1", "#part-1#tail", "#" + "a" * 257):
            with self.subTest(target=target[:30]):
                source = page().replace('href="#part-1"', f'href="{target}"')
                self.assertFalse(restored(read(source)))

    def test_a_broken_or_reordered_subsection_is_not_confirmation(self):
        for source in (page().replace('id="b-2"', ""), page().replace('id="a-0"', 'id="a-0" hidden'),
                       page().replace(section(0) + section(1), section(1) + section(0)),
                       page().replace("</main>", '<h3 id="a-0">Second heading</h3></main>'),
                       page().replace('href="#a-2"', 'rel="sponsored" href="#a-2"'),
                       page().replace('href="#a-2"', 'onclick="jump()" href="#a-2"'),
                       page().replace('id="part-2"', 'role="button" id="part-2"')):
            self.assertFalse(restored(read(source)))

    def test_no_implicit_join_across_unrelated_regions(self):
        for source in (page(tag="div"), page(title=""), page(count=1), page().replace("</aside>", ""),
                       page().replace("</aside>", "</aside><p>Other content</p>"),
                       page().replace("</aside>", "</aside></main><main>"),
                       page().replace("<aside>", "<aside><p>Subscribe for deals</p>"),
                       page().replace("</aside>", "</aside><article>").replace("</main>", "</article></main>")):
            self.assertFalse(restored(read(source)))

    def test_ignore_contacts_promotions_repetition_and_embedded_examples(self):
        first = INTRO.partition("</p>")[0] + "</p>"
        for intro in (first, first * 2, INTRO * 3, INTRO.replace("weeks", "weeks at crew@example.org"),
                      INTRO.replace("the engineers", "subscribe to our newsletter before the engineers"),
                      INTRO.replace("water", "<code>water</code>"),
                      INTRO.replace("shore.</p>", "shore…</p>"),
                      INTRO.replace("</p><p>", "</p></div><div><p>")):
            with self.subTest(intro=intro[:78]):
                self.assertFalse(restored(read(page(intro=intro), mask_contacts=False)))

    def test_each_group_requires_independent_explanatory_prose(self):
        for source in (page().replace("day 1 checking", "day 0 checking"),
                       page().replace("day 2 checking", "<code>day 2</code> checking"),
                       page().replace("day 1 checking", "day 1 at crew@example.org checking")):
            self.assertFalse(restored(read(source)))
