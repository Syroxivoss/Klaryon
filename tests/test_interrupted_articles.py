"""Keep the text of a single article when controls split its paragraphs."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


INTRO = (
    "<p>As winter approached, the harbor team inspected the old boats before the fishermen returned to the village.</p>"
    "<p>Another group checked the records kept by the dock manager over the previous five seasons.</p>"
)
OPEN = (
    "An expedition along the western shore discovered three places where migrating birds can still "
    "find shelter when the wind turns cold at the end of autumn."
)
ENDING = (
    "Several local families shared <a href='/notes'>important records of the visits to the island in the early years</a> "
    "and explained how the patterns observed over the season had changed."
)
FOLLOWING = (
    "<p>Around the village square the market continued to attract traders from much further away.</p>"
    "<p>The remaining boats in the harbor could only leave when the morning tide reached the stone steps.</p>"
    "<p>Every few years the villagers would meet to compare their notes and draw up a new map.</p>"
)
SHARE = '<div class="share-tools"><p>Share this video</p></div>'
PLAYBACK = '<div><button>CC</button><p>Subtitles</p>' + SHARE
AD = "<p>Advertisement</p>"


def links(n):
    return "".join(f'<p><a href="/controls/{i}">Option {i}</a></p>' for i in range(n))


def article(body, tag="article"):
    return f"<{tag}>{body}</{tag}>"


def run(source, **options):
    return filter_document(source, input_format="html", article_body=True, **options)


def evidence(report, rule):
    return [d for d in report.decisions if rule in d.evidence]


def sections(n=4, tag="article"):
    opening = INTRO.replace("</p><p>", f"</p><p>{ENDING}</p><p>") + "<h2>Original surveys</h2>"
    for i in range(n):
        opening += (
            f"<section><h3>Field survey {i}</h3>"
            f"<p>Group {i} took photographs of the northern cliffs and compared them with the first set of maps.</p>"
            + links(5) + "</section>"
        )
    return article(opening + "<h2>Later trips</h2>" + FOLLOWING + f"<p>{OPEN}</p>", tag)


def details(n):
    return (
        f"<p>In the first stage the team at station {n} prepared a detailed account of the trip "
        "and collected the following materials for the return journey:</p>"
        f"<ul><li>Route maps {n}</li><li>Travel notes {n}</li><li>Weather records {n}</li></ul>"
    )


def series():
    return article(INTRO + FOLLOWING + links(6) + details(1) + links(4) + details(2) + f"<p>{OPEN}</p>")


def player():
    return article(f"<p>{OPEN}</p>" + PLAYBACK + links(7) + "</div>" + INTRO + FOLLOWING)


def advertising():
    return article(INTRO + FOLLOWING + AD + f"<p>{ENDING}</p>")


class InterruptedArticleTests(unittest.TestCase):
    def test_group_of_subsections_stays_with_its_introduction(self):
        for tag in ("article", "main"):
            source = sections(4, tag)
            result = run(source, review_repeats=True)
            self.assertEqual(len(evidence(result, "article_subsection")), 12)
            self.assertTrue(result.text.startswith("As winter"))
            self.assertIn("Group 3 took", result.text)
            self.assertIn("Later trips", result.text)
            self.assertNotIn("Option 1", result.text)
            self.assertFalse(evidence(filter_document(source, input_format="html"), "article_subsection"))

    def test_subsections_require_headings_distinct_prose_and_safe_controls(self):
        for source in (sections(2), sections(4, "div"), sections().replace("Group 2", "Group 1"),
                       sections().replace("Field survey 1", "Field survey 2"),
                       sections().replace("h3", "h4"), sections().replace("Group 2", "desk@example.org"),
                       sections().replace("Group 0", "<code>Group 0</code>"),
                       sections().replace("Option 2", "<button>More</button>")):
            with self.subTest(source=source[:48]):
                self.assertFalse(evidence(run(source), "article_subsection"))
        result = run(sections().replace("Group 1", "Subscribe now"))
        self.assertIn("Group 2 took", result.text)
        self.assertNotIn("Subscribe now", result.text)

    def test_introduced_lists_then_sibling_conclusion(self):
        source = series()
        result = run(source)
        self.assertEqual(len(evidence(result, "article_list_series")), 9)
        self.assertIn("Travel notes 1", result.text)
        self.assertTrue(result.text.endswith(OPEN))
        self.assertNotIn("Option", result.text)
        self.assertEqual(result.decisions, comparison_decisions(source, "html")[2])
        for bad in (source.replace("journey:", "journey."), source.replace("Route maps 1", "Travel notes 1"),
                    source.replace("Travel notes", "Sign up"), source.replace("Travel notes", "desk@example.org"),
                    source.replace(f"<p>{OPEN}</p>", f"<div><p>{OPEN}</p></div>")):
            self.assertFalse(evidence(run(bad), "article_list_series"))

    def test_a_video_between_the_opening_and_the_rest(self):
        source = player()
        result = run(source)
        self.assertEqual([d.kept_text for d in evidence(result, "article_across_player")], [OPEN])
        self.assertNotIn("Share this", result.text)
        self.assertNotIn("Option", result.text)
        for bad in (source.replace("<button>CC</button>", "<p>CC</p>"), source.replace(SHARE, ""),
                    source.replace("CC", "Next"), source.replace("Subtitles", OPEN),
                    source.replace("expedition", "expedition@example.org"),
                    source.replace("expedition", "<code>expedition</code>"),
                    source.replace(f"<p>{OPEN}</p>", f"<div><p>{OPEN}</p></div>")):
            self.assertFalse(evidence(run(bad, mask_contacts=False), "article_across_player"))

    def test_one_ad_marker_cannot_attach_an_unrelated_footer(self):
        source = advertising()
        result = run(source)
        self.assertEqual(len(evidence(result, "article_across_ad")), 1)
        self.assertTrue(result.text.endswith("season had changed."))
        self.assertNotIn("Advertisement", result.text)
        for bad in (source.replace(AD, "<p>Sign up</p>"), source.replace("families", "families subscribe"),
                    source.replace("families", "families@example.org"),
                    source.replace("families", "<button>families</button>"),
                    source.replace(f"<p>{ENDING}</p>", f"<div><p>{ENDING}</p></div>")):
            self.assertFalse(evidence(run(bad), "article_across_ad"))


BRIEF = "Early in spring a survey of the northern coast revealed important changes in the distribution of the local birds."
SIGN = "<p>Story continues below</p>"
SIDEBAR = (
    '<aside><p><a href="/comments">Community discussion</a></p><h3>Share this</h3>'
    '<ul><li><a href="/one">First network</a></li><li><a href="/two">Second network</a></li>'
    '<li><a href="/three">Third network</a></li></ul></aside>'
)


def separated(marker=SIGN, aside=SIDEBAR, lead=BRIEF, tag="article"):
    return article(f"<p>{lead}</p>" + marker + aside + INTRO + FOLLOWING, tag)


class OpeningAcrossControlsTests(unittest.TestCase):
    def assert_opening(self, source, reason):
        result = run(source)
        d, = evidence(result, reason)
        self.assertEqual((d.action, d.reasons), ("keep", ("prose",)))
        self.assertEqual(d.kept_text, BRIEF)
        self.assertEqual(result.text, BRIEF + "\n\n" + run(article(INTRO + FOLLOWING)).text)
        self.assertEqual(comparison_decisions(source, "html")[2], result.decisions)
        self.assertFalse(evidence(filter_document(source, input_format="html"), reason))

    def test_short_opening_before_a_player(self):
        self.assert_opening(player().replace(OPEN, BRIEF), "article_across_player")

    def test_shorter_openings_need_the_same_strong_body_and_an_actual_player(self):
        source = player().replace(OPEN, BRIEF)
        for html in (
            source.replace(BRIEF, "Inside the harbor, the birds were flying."),
            source.replace("a survey", '<a href="/other">a survey</a>'),
            source.replace("a survey", "Subscribe now, a survey"),
            source.replace(PLAYBACK, "<div>"),
            source.replace("<button>CC</button>", "<span>CC</span>"),
            source.replace(SHARE, ""), source.replace(INTRO, "<p>Details</p>" + INTRO),
            source.replace(INTRO + FOLLOWING, "<div>" + INTRO + FOLLOWING + "</div>"),
            source.replace("Option 2", "help@example.org"),
        ):
            with self.subTest(html=html):
                self.assertFalse(evidence(run(html, mask_contacts=False), "article_across_player"))

    def test_explicit_continuation_after_a_sharing_sidebar(self):
        for marker, title in (
            ("Article continues below", "Share this article"),
            ("Yazı aşağıda devam ediyor", "Paylaş"),
            ("La suite de l’article ci-dessous", "Partager"),
            ("El artículo continúa abajo", "Compartir"),
            ("Der Artikel geht unten weiter", "Teilen"),
        ):
            for tag in ("main", "article"):
                with self.subTest(marker=marker, tag=tag):
                    html = separated(f"<p>{marker}</p>", SIDEBAR.replace("Share this", title), tag=tag)
                    self.assert_opening(html, "article_across_aside")

    def test_repeated_navigation_label_and_local_heading_link(self):
        side = SIDEBAR.replace("Share this", 'Share this: <a href="#share">#share</a>')
        self.assert_opening(separated(SIGN * 2, side), "article_across_aside")

    def test_unrelated_or_ambiguous_breaks_supply_no_evidence(self):
        for note in ("", "<p>Continue shopping</p>", SIGN * 3, SIGN + "<p>Text continues below</p>",
                     '<p><a href="/more">Story continues below</a></p>', "<p><code>Story continues below</code></p>"):
            with self.subTest(note=note):
                self.assertFalse(evidence(run(separated(note)), "article_across_aside"))
        for aside in (
            SIDEBAR.replace("aside", "div"), SIDEBAR.replace("Share this", "More stories"),
            SIDEBAR.replace("Share this", "Sign up"), SIDEBAR.replace("Share this", "Share#unlinked"),
            SIDEBAR.replace("aside>", "aside><p>Our editorial statement.</p>", 1),
            SIDEBAR.replace("First network", "<code>First network</code>"),
            SIDEBAR.replace("Third network", "staff@example.org"),
            SIDEBAR.replace("First network", "Community discussion").replace("Third network", "Second network"),
            SIDEBAR.replace("</aside>", links(20) + "</aside>"),
            SIDEBAR.replace("</aside>", "<h3>Share this</h3></aside>"),
        ):
            with self.subTest(aside=aside):
                self.assertFalse(evidence(run(separated(aside=aside), mask_contacts=False), "article_across_aside"))

    def test_protected_content_and_distinct_parents(self):
        source = separated()
        for html in (
            separated(lead=BRIEF.replace("spring", "<code>spring</code>")),
            separated(lead=BRIEF.replace("spring", "spring@example.org")),
            separated(lead=BRIEF.replace("spring", '<a href="/">spring</a>')),
            separated(tag="div"), separated(lead="Sign up today. " + BRIEF),
            source.replace(SIGN, "</article><article>" + SIGN),
            source.replace(INTRO, "<div>" + INTRO + "</div>"),
            source.replace(INTRO + FOLLOWING, "<div>" + INTRO + FOLLOWING + "</div>"),
            source.replace(BRIEF, INTRO.split("</p>")[0][3:]),
        ):
            with self.subTest(html=html[0:70]):
                self.assertFalse(evidence(run(html, mask_contacts=False), "article_across_aside"))
