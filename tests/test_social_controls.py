"""Separate controls from discussion of the same subjects."""

from dataclasses import replace
import unittest

from klaryon import filter_document
from klaryon.article import article_plan
from klaryon.html import extract_html
from klaryon.quality import _observe


TITLE = "<h1>Changes at the town library</h1>"
FIRST = "<p>Volunteers brought new children's books to the town library during the spring festival.</p>"
LAST = "<p>Readers can now find an expanded collection of local history and travel books upstairs.</p>"
STORY = FIRST + LAST
PANEL = ('<ul class="social-icons"><li>Share on Facebook</li><li>Share via WhatsApp</li>'
         '<li>Share to LinkedIn</li></ul>')
LINK = '<p><a href="/message">Share on Telegram</a></p>'
NOTICE = "<p>Notice: Comments containing insults will be removed by the moderator.</p>"
FOLLOW = '<p>Follow us on <a href="/news">Twitter</a> and <a href="/video">YouTube</a>.</p>'


def page(body=STORY, tail="", tag="article"):
    return f"<{tag}>{TITLE}{body}{tail}</{tag}>"


def planned(source, reason="article_share", *, mask_contacts=True):
    rows = [_observe(b, mask_contacts, legacy_agreement=True)
            for b in extract_html(source, article_body=True)]
    decisions, _, _ = article_plan(rows)
    return [row.block.text for i, row in enumerate(rows) if decisions.get(i) == reason]


def review(source, reason="article_share", **options):
    result = filter_document(source, input_format="html", article_body=True, **options)
    return [d.block.text for d in result.decisions if d.action == "review" and d.reasons == (reason,)]


class SocialControlsTests(unittest.TestCase):
    def test_repeated_social_icons_are_separate_from_list_prose(self):
        for tag in ("main", "article"):
            for group in (PANEL, PANEL.replace(' class="social-icons"', "").replace(
                    "<li>", '<li class="share-icon">'),
                    PANEL.replace("Share on Facebook", "Facebook’ta paylaş"),
                    PANEL.replace("Share via WhatsApp", "Compartir en WhatsApp")):
                source = page(FIRST + group + LAST, tag=tag)
                marked = extract_html(source, article_body=True)
                self.assertEqual([replace(b, article=None) for b in marked], extract_html(source))
                self.assertEqual(planned(source), [b.text for b in extract_html(group)])
                self.assertIn("Share to LinkedIn", review(source))
                self.assertEqual(filter_document(source, input_format="html", article_body=True).text,
                                 filter_document(page(tag=tag), input_format="html", article_body=True).text)

    def test_icon_words_alone_cannot_exclude_a_list(self):
        for group in (
            PANEL.replace(' class="social-icons"', ""),
            PANEL.replace("Share on Facebook", "Read the archived letters"),
            PANEL.replace("Share on Facebook", "<code>Share on Facebook</code>"),
            PANEL.replace("Share on Facebook", "Share to LinkedIn"),
            PANEL.replace("Share to LinkedIn", "Share to LinkedIn before class."),
            '<ul class="social-icons"><li>Share on Facebook</li></ul>',
            '<ul><li class="share-icon">Share on Facebook</li></ul>'
            '<ul><li class="share-icon">Share on Twitter</li></ul>',
            '<li class="social-icon">Share on Facebook</li><li class="social-icon">Share on Twitter</li>',
        ):
            with self.subTest(group=group):
                self.assertEqual(planned(page(FIRST + group + LAST)), [])
        for doc in (page(FIRST + PANEL), page(FIRST + PANEL + FIRST),
                    page(FIRST + PANEL, tag="main") + page(LAST, tag="main")):
            self.assertEqual(planned(doc), [])

    def test_follow_prompt_requires_links_and_a_finished_story(self):
        for tail in (FOLLOW, FOLLOW.replace("YouTube</a>.", "YouTube</a>. Visit our website."),
                     FOLLOW.replace("Follow us on", "Bizi").replace(" and ", " ve ").replace(
                         "YouTube</a>.", "YouTube</a> üzerinden takip edin.")):
            self.assertEqual(review(page(tail=tail)), [extract_html(tail)[0].text])
        for tail in (
            FOLLOW.replace("href", "id"), FOLLOW.replace("and", "and also consider"),
            FOLLOW.replace("Follow us", "The notice reads: Follow us"),
            FOLLOW.replace("Twitter", "<q>Twitter</q>"), FOLLOW.replace("Twitter", "Twitter 2"),
            FOLLOW + FIRST, FOLLOW.replace("YouTube", "another platform"),
        ):
            self.assertEqual(review(page(tail=tail)), [])

    def test_final_moderation_notice_requires_a_share_button(self):
        for message in (
            NOTICE, "<p>Uyarı: Saygısız ifadeler içeren yorumlar moderatör tarafından silinecektir.</p>",
            "<p>Os comentários com insultos serão removidos pelo moderador.</p>",
            "<p>Los comentarios con insultos serán eliminados por el moderador.</p>",
            "<p>Les commentaires offensants seront supprimés par les modérateurs.</p>",
        ):
            for links in ("", '<p><a href="/topics">More from this collection</a></p>' * 2):
                source = page(tail=LINK + links + message)
                expected = extract_html(message)[0].text
                self.assertEqual(planned(source, "article_comments"), [expected])
                self.assertNotIn(expected, filter_document(source, input_format="html", article_body=True).text)
        for tail in (
            NOTICE, LINK + NOTICE + "<p>More reporting follows.</p>", LINK.replace("href", "id") + NOTICE,
            LINK + "<p>Other information</p>" + NOTICE, LINK + NOTICE.replace("moderator", "council"),
            LINK + NOTICE.replace("will be removed", "were reviewed"),
            LINK + "<p>Los comentarios del moderador serán importantes para la próxima revisión.</p>",
            LINK + NOTICE.replace("insults", "2 insults"), LINK + NOTICE.replace("insults", "me@example.org"),
            LINK + NOTICE.replace("insults", "<q>insults</q>"),
            LINK + NOTICE.replace("Notice:", "The mayor explained our policy."),
            LINK + "</article><article>" + NOTICE,
        ):
            self.assertEqual(planned(page(tail=tail), "article_comments", mask_contacts=False), [])
        for source in (page(FIRST, LINK + NOTICE), page(tail=LINK + NOTICE).replace(TITLE, ""),
                       page(tail=LINK + NOTICE).replace(TITLE, TITLE * 2)):
            self.assertEqual(planned(source, "article_comments"), [])

    def test_long_report_can_supply_independent_context(self):
        report = ("<p>The council posted a detailed list of all changes to the library timetable, "
                  "including the extension of opening hours for students preparing for exams and "
                  "a new set of reading groups for residents who are interested in discussing "
                  "the history of the neighborhood with local authors.</p>")
        notice = NOTICE.replace("insults", "personal insults or threats")
        source = page(report, LINK + notice)
        self.assertEqual(review(source, "article_comments"), [extract_html(notice)[0].text])
        self.assertIn(extract_html(report)[0].text,
                      filter_document(source, input_format="html", article_body=True).text)
