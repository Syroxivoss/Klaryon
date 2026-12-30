"""Invented figure, citation and credit layouts for article selection tests."""

import unittest

from klaryon import filter_document

A = "The field team crossed the old bridge and noted the height of every marker in the valley."
B = "Several weeks later the observers walked back along the road and counted the missing signs."
C = "The planners combined the reports to estimate the distance between two towns on the route."
CAP = "Distances include the last bend in the road."


def fig(*, tag="figure", attrs="", body=CAP, title="figcaption", source="caption-source"):
    return (f'<{tag} {attrs}><div class="figure-tools"><p>Download:</p><ul>'
            '<li><a href="/first">View chart</a></li><li><a href="/second">Zoom</a></li>'
            f'</ul></div><div class="{title}">Chart of road lengths</div>'
            + (f'<p>{body}</p>' if body else "")
            + f'<p class="{source}"><a href="/source">Chart archive</a></p></{tag}>')


def article(middle, left=A, right=B):
    return f"<article><p>{left}</p>{middle}<p>{right}</p></article>"


def run(page, **options):
    return filter_document(page, input_format="html", article_body=True, **options)


REFS = ['The report on road planning and land use in the eastern valley (2018).',
        'Survey of routes in the northern district, volume twelve, 2021.',
        'Changes to the main road in the city. doi:10.1234/example.34']


def refs(items=REFS, label='references', title='References'):
    return f'<h2>{title}</h2><ol class="{label}">' + "".join(f"<li>{s}</li>" for s in items) + "</ol>"


def mark(r, rule):
    return [x.block.text for x in r.decisions if rule in x.reasons]


def skipped(r):
    return [x for x in r.decisions if "article_figure_group" in x.evidence]


class FigureRuns(unittest.TestCase):
    def test_downloads_do_not_separate_prose_or_its_headings(self):
        chapters = "<h2>Distances</h2><h3>Western valley</h3>"
        page = article(fig() * 3 + chapters, left=A + "</p><p>" + C)
        result = run(page)
        self.assertEqual(result.text, "\n\n".join((A, C, "Distances", "Western valley", B)))
        self.assertEqual(len(skipped(result)), 18)
        self.assertTrue(all(not d.kept_text for d in skipped(result)))
        self.assertEqual(mark(result, "article_caption"), ["Chart of road lengths", CAP] * 3)
        general = filter_document(page, input_format="html")
        self.assertFalse(skipped(general))
        self.assertFalse(mark(general, "article_caption"))

    def test_evidence_requires_explicit_figure_and_two_caption_markers(self):
        for attr in ('class="article-figure"', 'role="figure"', 'class="table_wrap"'):
            item = fig(tag="div", attrs=attr)
            self.assertEqual(len(skipped(run(article(item)))), 6)
        for item in (fig(tag="div"), fig(title="other"), fig(source="other"),
                     fig().replace("Download:", "Our survey"), fig().replace("figure-tools", "menu"),
                     fig().replace('href="/second"', 'title="second"'),
                     fig().replace('href="/source"', 'title="source"')):
            with self.subTest(item=item):
                result = run(article(item))
                self.assertFalse(skipped(result))
                self.assertNotIn(CAP, mark(result, "article_caption"))

    def test_rejects_ambiguous_continuations(self):
        for body in ("<q>A quotation</q>", "<code>x = 8</code>", C + "</p><p>" + CAP,
                     "write to x@example.org", C * 20, '<a href="/info">Further findings</a>'):
            with self.subTest(body=body[:30]):
                result = run(article(fig(body=body)))
                self.assertFalse(skipped(result))
                self.assertNotIn(result.decisions[5].block.text, mark(result, "article_caption"))
        self.assertEqual(len(skipped(run(article(fig(body=""))))), 5)

    def test_skip_requires_limited_run_and_two_sides_in_one_article(self):
        for item in (fig() * 5, fig() + "<h3>Heading</h3>" * 3,
                     fig() + "<h3><a href='/'>Title</a></h3>", fig() + "<nav>Elsewhere</nav>",
                     fig() + "</article><article>"):
            with self.subTest(item=item[-60:]):
                self.assertFalse(skipped(run(article(item, left=A + "</p><p>" + C))))
        self.assertFalse(skipped(run(article(fig(), right=A))))
        self.assertFalse(skipped(run(article(fig(), left="Short."))))
        self.assertEqual(len(skipped(run(article(fig() * 4)))), 24)

    def test_unrelated_links_do_not_count_as_figure_evidence(self):
        links = '<div class="related"><p><a href="/a">More</a></p><p><a href="/b">Other</a></p></div>'
        result = run(article("<figure>" + links + "</figure>"))
        self.assertFalse(skipped(result))
        self.assertEqual(sum("article_link_box" in d.evidence for d in result.decisions), 2)


class Bibliographies(unittest.TestCase):
    def test_list_or_section_requires_both_structure_and_content(self):
        for layout in (refs(), refs(label="ref-list", title="Kaynakça"),
                       '<section class="bibliography">' + refs(label="plain") + "</section>"):
            result = run(article(layout))
            self.assertEqual(result.text, A + "\n\n" + B)
            self.assertEqual(mark(result, "article_references")[1:], REFS)
            regular = filter_document(article(layout), input_format="html")
            self.assertFalse(mark(regular, "article_references"))
            self.assertIn(REFS[0], regular.text)

    def test_headings_years_or_copied_entries_alone_do_not_identify_a_bibliography(self):
        dates = [f"The route was still open to visitors in {y}." for y in range(2010, 2015)]
        for middle in (refs(label="reading"), refs(title="History"), refs(dates),
                       refs(REFS[:2]), refs(REFS[:1] * 7), refs(REFS + [A, B, C]),
                       refs().replace("</ol>", "<p>Our conclusion.</p></ol>"),
                       refs().replace("</li>", "<q>A note</q></li>"),
                       refs().replace("</h2>", "</h2><p>Another note.</p>")):
            with self.subTest(middle=middle[:60]):
                self.assertFalse(mark(run(article(middle)), "article_references"))

    def test_distinct_prose_is_required_in_the_same_article(self):
        for page in (article(refs(), right=A), article(refs(), right=""),
                     article("</article><article>" + refs()),
                     article(refs()).replace("article", "main")):
            self.assertFalse(mark(run(page), "article_references"))

    def test_credits_must_be_adjacent_to_a_confirmed_reference_list(self):
        lead = "<h2>Acknowledgments</h2>"
        credit = "<p>We thank the field team for documenting every step.</p>"
        thanks = lead + credit
        result = run(article(thanks + refs()))
        self.assertEqual(mark(result, "article_credits"),
                         ["Acknowledgments", "We thank the field team for documenting every step."])
        for item in (thanks, thanks + refs(REFS[:1]), credit + refs(),
                     lead + "<p>" + C + "</p>" + refs(), thanks + "<h3>Details</h3>" + refs(),
                     thanks + "<p>Contact editor@example.org</p>" + refs(),
                     lead + credit * 4 + refs()):
            self.assertFalse(mark(run(article(item)), "article_credits"))
