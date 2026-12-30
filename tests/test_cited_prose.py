"""Keep complete sentences with linked source titles near the article body."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


LEAD = (
    "<p>The research team watched wild birds on the northern coast for the entire summer before submitting the final report.</p>"
    "<p>Most of the birds arrived in early April and left the islands before the first storms of the autumn.</p>"
    "<p>They also counted the eggs in each nest and recorded the number of chicks that survived until the end of September.</p>"
)
ONE = (
    '<p>The study draws on the <a href="/report">Longitudinal Assessment of Coastal Habitats and Seasonal Migration Across the Western Islands</a>'
    ' which describes the original survey in detail.</p>'
)
TWO = (
    '<p>A <a href="/observations">research paper about coastal habitat changes and nesting density in the islands</a>'
    ' compares historical observations from volunteer groups and official counts from the site with the'
    ' <a href="/census">national census of breeding birds along protected shores</a>.</p>'
)
WORKS = (
    '<p><cite><a href="/ada">Ada Tern</a></cite> ('
    '<cite><a href="/dunes">The Meadows Beyond the Dunes</a></cite>, '
    '<cite><a href="/bay">One Evening at the Bay</a></cite>) wrote the music for the first production. '
    '<cite><a href="/jules">Jules Finch</a></cite> ('
    '<cite><a href="/ridge">Notes from a Remote Mountain Ridge</a></cite>, '
    '<cite><a href="/pass">A Footpath Through the Mountain Pass</a></cite>) designed the costumes.</p>'
)


def document(paragraph, tag="article", lead=LEAD):
    return f"<{tag}>{lead}{paragraph}</{tag}>"


def read(raw, **opts):
    return filter_document(raw, input_format="html", article_body=True, **opts)


def citations(result):
    return [d for d in result.decisions if d.reasons == ("cited_prose",)]


class CitedProse(unittest.TestCase):
    def test_citations_keep_the_original_sentence_and_no_link_targets(self):
        for sample in (ONE, TWO, WORKS):
            for tag in ("article", "main", "body"):
                raw = document(sample, tag)
                with self.subTest(sample=sample, tag=tag):
                    r = read(raw)
                    d, = citations(r)
                    self.assertTrue(r.text.endswith(d.block.text))
                    self.assertEqual(d.kept_text, d.block.text)
                    self.assertIn("link_heavy", d.evidence)
                    self.assertNotIn("href=", repr(d.block))
                    self.assertNotIn("/report", repr(d.block))
                    before, ordinary, selected = comparison_decisions(raw, "html")
                    self.assertEqual(selected, r.decisions)
                    for other in (before, ordinary):
                        self.assertFalse(any(t.reasons == d.reasons for t in other))

    def test_eligible_prose_can_follow_the_reference(self):
        raw = document(TWO + LEAD, lead="")
        d, = citations(read(raw, mode="english", review_repeats=True))
        self.assertTrue(d.kept_text.startswith("A research paper"))

    def test_calls_to_action_and_links_alone_do_not_qualify(self):
        for sample in (
            ONE.replace("draws", "asks readers to click"),
            ONE.replace("The study", "Follow the study"),
            ONE.replace("The study", "Takip edin The study"),
            ONE.replace("The study", "Take a look at this study"),
            ONE.replace('<a href=', '<a href="/empty"></a><a href='),
            ONE.replace("The study", "The sponsored study"),
            ONE.replace("in detail.", "in detail"),
            ONE.replace("survey", "team@example.org"),
            ONE.replace("survey", "<code>report</code>"),
            ONE.replace("the <a", "the: <a"),
            TWO.replace("/census", "/observations"),
            TWO.replace("compares", "offers a free trial and compares"),
            WORKS.replace("cite>", "span>"),
            WORKS.replace(")", "]", 1),
            WORKS.replace("/ridge", "/bay"),
        ):
            with self.subTest(sample=sample):
                self.assertFalse(citations(read(document(sample), mask_contacts=False)))

    def test_unrelated_widgets_and_weak_neighboring_text_cannot_supply_context(self):
        for raw in (
            document(ONE, lead=LEAD.split("</p>", 1)[1]),
            document(ONE, lead=LEAD.replace("counted", "team@example.org")),
            document('<aside>' + ONE + '</aside>'),
            document('<section class="newsletter">' + TWO + '</section>'),
            document('<div role="dialog">' + TWO + '</div>'),
            document(ONE, lead=LEAD + "</article><article>"),
            document(TWO, lead=LEAD + "<h2>Archive</h2>"),
        ):
            with self.subTest(raw=raw):
                self.assertFalse(citations(read(raw, mask_contacts=False)))

    def test_a_related_link_cannot_supply_a_citation_target(self):
        link = '<p><a href="/essay">A walk through the forest</a></p>'
        raw = document("<h2>Related stories</h2>" + link, tag="body")
        r = read(raw)
        d = r.decisions[-1]
        self.assertFalse(d.block.article.headline_target)
        self.assertFalse(d.kept_text)
        self.assertFalse(citations(r))

    def test_controls_and_ineligible_targets_interrupt_the_sentence(self):
        for attr in ('onclick="play()"', 'rel="sponsored"', 'rel="ugc"', "download",
                     'aria-disabled="true"', 'role="button"'):
            with self.subTest(attr=attr):
                self.assertFalse(citations(read(document(ONE.replace("href", attr + " href")))))
        for target in ("", "#footnote", "//host/path", "user@example.org", "/path with spaces"):
            with self.subTest(target=target):
                self.assertFalse(citations(read(document(ONE.replace("/report", target)))))
