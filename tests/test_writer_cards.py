"""The story should stand on its own when a closed writer card is present."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


BODY = (
    "<p>Residents of the village have started a collection of photographs showing changes in the surrounding hills over the past century.</p>"
    "<p>The retired teacher who started the project hopes that it will encourage children to learn more about the valley.</p>"
    "<p>Several neighbours have already agreed to share their family photographs and the stories that go with them.</p>"
)
TITLE = "<h1>Village families share their history</h1>"
PROFILE = (
    '<div class="post-author-box"><p>Alex Waters</p>'
    '<p>Alex is a journalist who has covered the surrounding villages and their history for the local newspaper.</p></div>'
)
ROLE = (
    '<div class="post-author-details"><h3>About the author</h3><p>Alex Waters</p>'
    '<p>Research Director</p><div class="author-bio">'
    'For the past ten years Alex has worked with local museums to preserve the history of the district.</div></div>'
)
OPENING = (
    '<div class="author-card"><figure><figcaption>Commentary by</figcaption></figure>'
    '<p><a href="/writers">Alex Waters</a></p><p>Senior Research Fellow, Regional Archives</p>'
    '<p>Waters specializes in local history and the development of rural communities.</p></div>'
)
BYLINE = '<p class="byline"><a href="/authors">By Alex Waters</a></p>'
CREDIT = '<p>County Gazette reporter Jules Finch contributed to this story.</p>'
STAMP = '<p>This story was originally published February 29, 2024, 10:30 AM.</p>'
NESTED = (
    '<article><div class="author-card"><h4 class="byline"><a href="/author">Alex Waters</a></h4>'
    '<p><a href="/contact">555-0100</a></p>'
    '<p>Alex Waters writes about local history and the work of the regional newspaper in the valley. '
    'The county has also been the focus of a series of essays by the same author, which began with '
    'an oral history of the original schools and the people who helped to build them.</p>'
    '</div></article>'
)


def page(tail="", *, intro="", text=BODY):
    return f"<article>{TITLE}{intro}{text}{tail}</article>"


def read(raw, **options):
    return filter_document(raw, input_format="html", article_body=True, **options)


def changed(r):
    return [d for d in r.decisions if "writer_card" in d.evidence]


class WriterCards(unittest.TestCase):
    def test_a_closed_profile_needs_a_name_and_role(self):
        for card in (PROFILE, ROLE):
            with self.subTest(card=card):
                raw = page(card)
                r = read(raw)
                self.assertEqual(r.text, read(page()).text)
                self.assertTrue(changed(r))
                self.assertTrue(all(d.action == "review" for d in changed(r)))
                before, normal, body = comparison_decisions(raw, "html")
                self.assertEqual(body, r.decisions)
                for mode in (before, normal):
                    self.assertFalse(any("writer_card" in d.evidence for d in mode))

    def test_an_introduction_matches_the_credited_surname(self):
        raw = page(intro=OPENING)
        r = read(raw)
        self.assertEqual(r.text, read(page()).text)
        self.assertTrue(any(d.block.text.startswith("Waters specializes") for d in changed(r)))
        self.assertFalse(changed(read(raw.replace("Waters specializes", "Brown specializes"))))

    def test_nested_profile_requires_the_original_byline_and_valid_date(self):
        raw = page(CREDIT + STAMP + NESTED, intro=BYLINE)
        r = read(raw)
        self.assertEqual(r.text, read(page()).text)
        self.assertEqual([d.reasons[0] for d in changed(r)],
                         ["article_credits", "article_metadata", "article_bio"])
        for altered in (
            raw.replace(BYLINE, ""), raw.replace("By Alex", "By Taylor"), raw.replace(STAMP, ""),
            raw.replace("2024", "2025"), raw.replace("10:30", "12:63"),
            raw.replace("555-0100", "More stories"), raw.replace("Waters writes", "Dawson writes"),
        ):
            with self.subTest(altered=altered):
                self.assertFalse(changed(read(altered)))

    def test_already_reviewed_cards_do_not_replace_their_existing_reason(self):
        r = read(page(PROFILE.replace("post-author-box", "author-box")))
        self.assertEqual(r.text, read(page()).text)
        self.assertEqual(r.decisions[-1].reasons, ("article_metadata",))
        self.assertFalse(changed(r))

    def test_a_stamp_can_be_last_when_the_profile_is_already_detached(self):
        raw = page(CREDIT + STAMP + NESTED, intro=BYLINE)
        short = raw[:raw.index(" The county has also")] + "</p></div></article></article>"
        r = read(short)
        self.assertEqual(r.text, read(page()).text)
        self.assertEqual([d.reasons[0] for d in changed(r)], ["article_credits", "article_metadata"])
        self.assertEqual(r.decisions[-1].reasons, ("detached_from_body",))

    def test_do_not_hide_independent_statements_or_contacts(self):
        for raw in (
            page(PROFILE + BODY.split("</p>", 1)[0].replace("hills", "farms") + "</p>"),
            page(PROFILE.replace("Alex is", "Robin is")),
            page(PROFILE.replace("journalist", "visitor")),
            page(PROFILE.replace("author-box", "author-boxes")),
            page(PROFILE.replace("</div>", "")),
            page(PROFILE.replace("villages", "owner@example.org")),
            page(PROFILE.replace("villages", "<code>total()</code>")),
            page(PROFILE, text=BODY.split("</p>", 1)[1]),
            page(PROFILE, text=BODY.replace("hills", "contact@example.org")),
            page(ROLE.replace("Research Director", "Local history")),
            page(ROLE.replace("years Alex", "years Dana")),
        ):
            with self.subTest(raw=raw):
                self.assertFalse(changed(read(raw, mask_contacts=False)))
