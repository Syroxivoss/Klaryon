"""An attribution belongs with its own quote, including visible redaction marks."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


INTRO = "<p>The residents have started a club to share their observations about the history of the neighbourhood and the nearby river.</p>"
END = "<p>The group will meet again in the town library before the end of the month to discuss the changes in more detail.</p>"
POST = '<p><a href="/local-photo">The photograph of the dam</a></p>'
SIGNATURE = '— River Group (@river_group) <a href="/archive">January 3, 2025</a>'
FIRST = (
    "<blockquote>“The eastern side of the river used to flood in the spring each year.”</blockquote>"
    "<p>– Val***</p>"
)
MIDDLE = (
    "<blockquote>“The old road led to the northern crossing and through the forest.”</blockquote>"
    "<p>– El**** Re****</p>"
)
LAST = (
    "<blockquote>“The wooden bridge was rebuilt by a group of neighbours after the last flood.”</blockquote>"
    "<p>– Geo**</p>"
)


def post(text=POST, signature=SIGNATURE):
    return f'<blockquote class="social-post">{text}{signature}</blockquote>'


def story(middle):
    return f"<article>{INTRO}{middle}{END}</article>"


def read(raw, **kwargs):
    return filter_document(raw, input_format="html", article_body=True, **kwargs)


def orphaned(r):
    return [d for d in r.decisions if "orphaned_credit" in d.evidence]


def credits(r):
    return [d for d in r.decisions if d.reasons == ("quote_credit",)]


class PostSignatures(unittest.TestCase):
    def test_signature_follows_the_decision_for_its_own_post(self):
        raw = story(post())
        r = read(raw)
        self.assertEqual(r.text, read(story("")).text)
        d, = orphaned(r)
        self.assertEqual((d.action, d.reasons), ("review", ("article_metadata",)))
        self.assertEqual(d.block.text, "— River Group (@river_group) January 3, 2025")
        before, ordinary, article = comparison_decisions(raw, "html")
        self.assertEqual(article, r.decisions)
        for mode in (before, ordinary):
            self.assertFalse(any("orphaned_credit" in d.evidence for d in mode))

    def test_quotes_do_not_lose_their_sources(self):
        text = "<p>The afternoon rain has washed away a small part of the eastern bank.</p>"
        first = post(text + POST)
        second = post(signature=SIGNATURE.replace("River Group", "Village Archive"))
        for raw in (first + second, second + first):
            r = read(story(raw))
            self.assertIn("River Group", r.text)
            self.assertEqual(len(orphaned(r)), 1)
            self.assertIn("Village Archive", orphaned(r)[0].block.text)

    def test_unconfirmed_credits_and_ordinary_dates_stay_readable(self):
        for html in (
            post().replace("social-post", "interview"),
            post().replace("</blockquote>", ""),
            post().replace("@river_group", "research notes"),
            post().replace("River Group", "River Group 901.555.0199"),
            post().replace("January 3", "April 31"),
            post().replace("January 3", "February 29"),
            post().replace("January 3", "Volume 3"),
            post().replace("January 3", "January 3 or 4"),
            post().replace("2025</a>", "2025</a> made the statement."),
            post().replace(POST, ""),
            post().replace(POST, "<p>This is the original report.</p>"),
            post().replace("social-post", "social-postscript"),
        ):
            with self.subTest(markup=html):
                self.assertFalse(orphaned(read(story(html))))
        self.assertFalse(orphaned(read("<article>" + INTRO + post() + "</article>")))


class ObscuredAttributions(unittest.TestCase):
    def test_keep_original_stars_between_supported_quotations(self):
        for initial in (FIRST, FIRST.replace("year.”", "year”")):
            raw = story(initial + MIDDLE + LAST)
            for masking in (True, False):
                r = read(raw, mask_contacts=masking, mode="english", review_repeats=True)
                d, = credits(r)
                self.assertEqual(d.kept_text, "– El**** Re****")
                self.assertIn("symbol_heavy", d.evidence)
                self.assertEqual(r.text.count("– El**** Re****"), 1)
                self.assertLess(r.text.index("the forest."), r.text.index(d.kept_text))
                self.assertLess(r.text.index(d.kept_text), r.text.index("wooden bridge"))

    def test_low_opening_quotes_pair_with_high_closing_quotes(self):
        raw = story(FIRST + MIDDLE + LAST).replace("“", "„").replace("”", "“")
        d, = credits(read(raw))
        self.assertEqual(d.kept_text, "– El**** Re****")
        self.assertFalse(credits(read(raw.replace("forest.“", "forest“"))))

    def test_only_a_complete_series_can_support_a_name(self):
        for html in (
            MIDDLE + LAST, FIRST + MIDDLE, FIRST + MIDDLE + FIRST,
            FIRST + MIDDLE.replace("forest.”", "forest”") + LAST,
            FIRST.replace("year.”", "year”") + MIDDLE + LAST.replace("flood.”", "flood”"),
            FIRST + MIDDLE.replace("El****", "el****") + LAST,
            FIRST + MIDDLE.replace("El****", "11****") + LAST,
            FIRST + MIDDLE.replace("El****", "El****@") + LAST,
            FIRST + MIDDLE.replace("Re****", "Re**************") + LAST,
            FIRST + MIDDLE.replace("–", "—") + LAST,
            FIRST + MIDDLE.replace("blockquote", "p") + LAST,
            FIRST + MIDDLE + "</article><article>" + LAST,
        ):
            with self.subTest(markup=html):
                self.assertFalse(credits(read(story(html))))
