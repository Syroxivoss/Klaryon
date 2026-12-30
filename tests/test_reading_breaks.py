"""Follow prose after a reading list and keep separate article feeds out of it."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


LEAD = (
    "<p>The project began with a survey of older bridges and the trees that shade them in summer. "
    "A small group visited every location twice during the same season.</p>"
    "<p>At each crossing we measured how much light reached the surface of the river. "
    "Overcast days were marked separately in the record.</p>"
    "<p>A second group checked the written logs against the photographs before the report was published. "
    "It found no reason to exclude any of the entries.</p>"
)
READING = (
    "<p>Further reading:</p><ul>"
    '<li><a href="/valley">The oldest bridges of the upper valley</a></li>'
    '<li><a href="/survey">How local groups record seasonal change</a></li>'
    '<li><a href="/gauges">The evolution of rainfall gauges</a></li>'
    '<li><a href="/archive">History of transportation in the region</a></li>'
    '<li><a href="/light">A history of measurements of light</a></li></ul>'
)
ENDING = (
    "<p>At the end of the year the team still had records from all 16 crossings. "
    "The measurements do not support the claim that every crossing experienced the same change.</p>"
    "<p>One final point deserves a closer look.</p>"
    "<p>On the eastern side, a group of young trees grew beside the footpath. "
    "The new shade reduced the light in May and June without changing the measurements in December.</p>"
)
BANNER = (
    "<h5>Share this post</h5><div><h2>More from the field</h2>"
    "<p>Explore the latest notes from readers and researchers working in our region this season.</p></div>"
)


def teaser(n: int) -> str:
    return (
        f"<article><p>Issue {n}</p>"
        f'<h1><a href="/report/{n}">News from survey area {n}</a></h1>'
        f"<p>Regional brief {n} looks at the effects of a long winter on other paths through the upper valley</p>"
        f'<p><a href="/report/{n}">Read full report</a></p></article>'
    )


def select(body):
    return filter_document("<main>" + body + "</main>", input_format="html", article_body=True)


ARTICLE = f"<article>{LEAD}</article>"
TEASERS = "".join(teaser(i) for i in range(3))


def marked(result, signal):
    return [d for d in result.decisions if signal in d.evidence]


class ReadingBreakTests(unittest.TestCase):
    def test_two_prose_anchors_restore_a_complete_conclusion(self):
        for tag in ("main", "article"):
            with self.subTest(tag=tag):
                r = select(f"<{tag}>{LEAD}{READING}{ENDING}</{tag}>")
                self.assertEqual(r.text, select(LEAD + ENDING).text)
                self.assertIn("16 crossings", r.text)
                self.assertIn("do not support", r.text)
                self.assertIn("One final point", r.text)
                self.assertNotIn("The oldest bridges", r.text)
                self.assertEqual([d.kept_text for d in marked(r, "after_reading_list")],
                                 [d.kept_text for d in select(ENDING).decisions])

    def test_header_and_turkish_label(self):
        label = "<header>Highlights</header>" + READING.replace("Further reading:", "Ek okumalar:")
        body = f"<article>{LEAD}{label}<div>{ENDING}</div></article>"
        r = select(body)
        self.assertEqual(len(marked(r, "after_reading_list")), 3)
        self.assertNotIn("Highlights", r.text)
        self.assertIn("December.", r.text)

    def test_reading_items_cannot_be_miscellaneous_controls(self):
        for altered in (
            READING.replace("Further reading:", "Updates:"),
            READING.replace("Further reading:", "Further reading"),
            READING.replace("/light", "/other").replace("A history of measurements of light",
                                                            "The oldest bridges of the upper valley"),
            READING.replace("The oldest", "Subscribe to the oldest"),
            READING.replace("The oldest", "field@example.org"),
            READING.replace("<ul>", '<ul role="menu">'),
            READING.replace("</a>", "</a> is one of many regional projects", 1),
            READING.replace("<li>", "<li><code>", 1).replace("</li>", "</code></li>", 1),
        ):
            with self.subTest(altered=altered[:140]):
                self.assertFalse(marked(select(LEAD + altered + ENDING), "after_reading_list"))

    def test_no_partial_or_unrelated_conclusion(self):
        short = ENDING.split("</p>")[0] + "</p>"
        for end in (
            short,
            ENDING.replace("One final", "Sign up for the next"),
            ENDING.replace("One final", "info@example.org is the final"),
            ENDING.replace("One final", "<code>One</code> final"),
            ENDING.replace("One final", "Open") + short,
            ENDING.replace("<p>On the eastern", "<div><p>On the eastern") + "</div>",
            "<article>" + ENDING + "</article>",
            "<footer>" + ENDING + "</footer>",
        ):
            with self.subTest(end=end[-90:]):
                self.assertFalse(marked(select(LEAD + READING + end), "after_reading_list"))


class ClippedStoryTests(unittest.TestCase):
    def test_summaries_of_other_articles_do_not_extend_a_story(self):
        r = select(ARTICLE + BANNER + TEASERS + "<footer>Site credits</footer>")
        self.assertEqual(r.text, select(ARTICLE).text)
        group = marked(r, "story_cards")
        self.assertEqual(len(group), 14)
        self.assertTrue(all(not d.kept_text for d in group))
        self.assertEqual([d.reasons for d in group[:2]], [("article_preview",)] * 2)
        self.assertTrue(all(d.action == "review" and d.reasons == ("article_preview",)
                            for d in group[4::4]))

    def test_explicit_reading_link_and_matching_shape_required(self):
        for feed in (
            TEASERS.replace("Read full report", "Open a book", 1),
            TEASERS.replace("Issue 0", "<code>Issue 0</code>"),
            TEASERS.replace("upper valley", "upper valley and every surrounding village", 1),
            TEASERS.replace("upper valley", "upper valley.", 1),
            TEASERS.replace("Regional brief 0", "Regional brief 1"),
            TEASERS.replace("survey area 0", "survey area 1"),
            TEASERS.replace("<p>Issue 1</p>", ""),
            TEASERS.replace("Regional brief 2", "field@example.org"),
            TEASERS.replace("<h1>", "<h1>Independent story "),
            TEASERS + "<p>The original article continues here.</p>",
        ):
            with self.subTest(feed=feed[:180]):
                self.assertFalse(marked(select(ARTICLE + BANNER + feed), "story_cards"))

    def test_standalone_feed_and_full_articles_are_untouched(self):
        for doc in (
            TEASERS, BANNER + TEASERS, ARTICLE + teaser(1) + teaser(2),
            LEAD + TEASERS, ARTICLE + TEASERS.replace("upper valley", "upper valley."),
            ARTICLE + TEASERS.replace("</article>", LEAD + "</article>"),
            ARTICLE + TEASERS.replace("<article>", "<div>").replace("</article>", "</div>"),
        ):
            with self.subTest(doc=doc[:120]):
                self.assertFalse(marked(select(doc), "story_cards"))

    def test_final_publication_link_keeps_its_own_review(self):
        source = '<p>Publication: <a href="/paper">December report of bridge counts</a></p>'
        banner = BANNER.replace("this season.", "this season, with more articles on public projects "
                                                 "and the challenges facing every district during the long winter.")
        r = select("<article>" + LEAD + source + "</article>" + banner + TEASERS)
        self.assertEqual(len(marked(r, "story_cards")), 14)
        self.assertEqual(r.decisions[3].action, "review")
        self.assertEqual(r.decisions[3].reasons, ("web_ui",))
        self.assertNotIn("story_cards", r.decisions[3].evidence)

    def test_preserve_a_factual_lead_outside_the_article(self):
        for label in ("New information about 18 sites", "No changes were recorded"):
            with self.subTest(label=label):
                r = select(ARTICLE + BANNER.replace("More from the field", label) + TEASERS)
                self.assertFalse(marked(r, "story_cards"))
                self.assertIn(label, r.text)

    def test_comparison_matches_separate_policies(self):
        html = "<main><article>" + LEAD + READING + ENDING + "</article>" + BANNER + TEASERS + "</main>"
        outputs = comparison_decisions(html, "html")
        for kw, decisions in zip((dict(mode="baseline"), {}, dict(article_body=True)), outputs, strict=True):
            r = filter_document(html, input_format="html", **kw)
            self.assertEqual(r.decisions, decisions)
            for signal in ("after_reading_list", "story_cards"):
                self.assertEqual(bool(marked(r, signal)), bool(kw.get("article_body")))
