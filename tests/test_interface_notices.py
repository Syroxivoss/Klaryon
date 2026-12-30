"""Separate corroborated interface messages from real examples in an article."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


OPEN = "<p>The river changed its course during the flood and left a new island beside the town.</p>"
MIDDLE = "<p>We studied the records from a nearby station to learn how the water level changed.</p>"
CLOSE = "<p>The measurements showed a steady fall in the following weeks as the ground dried out.</p>"
EMBED = (
    '<div class="videoEmbedContainer"><h4>External video</h4>'
    '<p>View this video on <a href="/private-address">the original site</a>.</p></div>'
)
ACCOUNT = (
    '<section class="subscriber-login"><p>Already a member? Sign in</p>'
    '<p>You are now signed in.</p><p><a href="/account">Switch accounts</a></p></section>'
)
NEWS = (
    '<div class="newsletter_description"><h3>Get our weekly newsletter!</h3>'
    '<p>Enter your email address below to join our mailing list.</p></div>'
)
PROMPT = '<p>Want to keep up with the latest news? <a href="/news">Subscribe to our newsletter.</a></p>'
FORM = (
    '<form><p>Receive our newsletter in your inbox.</p><label>Email<input type="email"></label></form>'
    '<p>Thanks! Check your inbox for a confirmation email.</p>'
    '<p>There was a problem with the form. Please try again.</p>'
)


def page(fragment, tag="article"):
    return f"<{tag}>{fragment}</{tag}>"


def read(source, **options):
    return filter_document(source, input_format="html", article_body=True, **options)


def notices(result):
    return [d for d in result.decisions if "publisher_notice" in d.evidence]


class InterfaceNoticeTests(unittest.TestCase):
    def verify(self, html, count, reason="article_metadata"):
        r = read(html)
        selected = notices(r)
        self.assertEqual(len(selected), count)
        self.assertTrue(all(d.action == "review" and d.reasons == (reason,) for d in selected))
        self.assertTrue(all(d.block.text and not d.kept_text and not d.masks for d in selected))
        self.assertEqual(r.decisions, comparison_decisions(html, "html")[2])
        self.assertEqual(r.text, read(html, preserve_math=True).text)
        self.assertFalse(notices(filter_document(html, input_format="html")))
        return r

    def test_linked_fallback_preserves_the_surrounding_paragraphs(self):
        for tag in ("article", "main"):
            source = page(OPEN + MIDDLE + EMBED + CLOSE, tag)
            r = self.verify(source, 2)
            self.assertEqual(r.text, read(page(OPEN + MIDDLE + CLOSE, tag)).text)
            self.assertEqual(notices(r)[0].block.article.box, ("embed", 2))
            self.assertNotIn("private-address", repr(r))

    def test_ordinary_headers_examples_and_incomplete_panels_stay_out(self):
        for panel in (EMBED.replace("videoEmbedContainer", "chapter"),
                      EMBED.replace("the original site", "the original site for the weather station"),
                      EMBED.replace("External video", "Chapter 3 video"),
                      EMBED.replace('<a href="/private-address">', "").replace("</a>", ""),
                      EMBED.replace("View this video", "Do not view this video"),
                      EMBED.replace("View this video", "<code>View this video</code>"),
                      EMBED.replace("View this video", "<q>View this video</q>"),
                      EMBED.replace("</div>", "<p>Read the field notes as well.</p></div>")):
            with self.subTest(panel=panel):
                self.assertFalse(notices(read(page(OPEN + MIDDLE + panel + CLOSE))))
        self.assertFalse(notices(read(page(OPEN + MIDDLE.replace("changed.", "changed:") + EMBED + CLOSE))))
        self.assertFalse(notices(read(page(OPEN + MIDDLE + CLOSE + EMBED))))

    def test_a_linked_account_switch_requires_both_states(self):
        r = self.verify(page(OPEN + MIDDLE + ACCOUNT + CLOSE), 2)
        self.assertEqual(r.text, read(page(OPEN + MIDDLE + CLOSE)).text)
        for panel in (ACCOUNT.replace("Switch accounts", "Compare reports"),
                      ACCOUNT.replace("You are now signed in.", "You are not signed in."),
                      ACCOUNT.replace("subscriber-login", "chapter")):
            self.assertFalse(notices(read(page(OPEN + MIDDLE + panel + CLOSE))))

    def test_form_receipt_and_error_are_a_pair_at_the_leading_edge(self):
        for tag in ("body", "main", "article"):
            r = self.verify(page(FORM + OPEN + MIDDLE + CLOSE, tag), 2)
            self.assertEqual(r.text, read(page(OPEN + MIDDLE + CLOSE, tag)).text)
        for variant in (FORM.split("</form>")[1], FORM.replace("try again", "open your field guide"),
                        FORM.replace("Thanks!", "We will send a receipt."),
                        FORM.replace("Email", "Location"), FORM.replace("form>", "section>")):
            self.assertFalse(notices(read(page(variant + OPEN + MIDDLE + CLOSE))))

    def test_inline_form_does_not_cut_off_a_paragraph(self):
        for tag in ("article", "main"):
            for body in (OPEN + FORM + MIDDLE + CLOSE, OPEN + MIDDLE + FORM + CLOSE):
                result = read(page(body, tag))
                self.assertEqual(result.text, read(page(OPEN + MIDDLE + CLOSE, tag)).text)
                self.assertEqual(len([d for d in notices(result) if d.action == "review"]), 2)
                self.assertEqual(result.decisions, comparison_decisions(page(body, tag), "html")[2])
        example = OPEN + MIDDLE.replace("changed.", "changed:") + FORM + CLOSE
        self.assertFalse(notices(read(page(example))))
        self.assertFalse(notices(read(page(OPEN + FORM.replace("try again", "learn more") + CLOSE))))

    def test_mailbox_invitation_and_optional_heading_at_the_end(self):
        for intro, n in (("", 2), ("<h2>Connect with us!</h2>", 3)):
            r = self.verify(page(OPEN + MIDDLE + intro + NEWS), n, "article_promotion")
            self.assertEqual(r.text, read(page(OPEN + MIDDLE)).text)
        self.assertFalse(notices(read(page(OPEN + MIDDLE + NEWS + CLOSE))))
        self.assertFalse(notices(read(page(OPEN + NEWS))))
        self.assertFalse(notices(read(page(OPEN + MIDDLE + NEWS.replace("weekly", "2026")))))
        self.assertFalse(notices(read(page(OPEN + MIDDLE + NEWS.replace("Enter", "Do not enter")))))

    def test_final_question_needs_a_link_and_distinct_evidence(self):
        r = self.verify(page(OPEN + MIDDLE + PROMPT, "body"), 1, "article_promotion")
        self.assertEqual(r.text, read(page(OPEN + MIDDLE, "body")).text)
        for s in (OPEN + OPEN + PROMPT, OPEN + MIDDLE + PROMPT + CLOSE,
                  OPEN + MIDDLE + PROMPT.replace('<a href="/news">', "").replace("</a>", ""),
                  OPEN + MIDDLE.replace("changed.", "changed:") + PROMPT,
                  OPEN + MIDDLE + '<blockquote>' + PROMPT + '</blockquote>'):
            self.assertFalse(notices(read(page(s))))

    def test_turkish_and_spanish_interfaces(self):
        note = ('<section class="embed-wrapper"><h4>Video içeriği</h4>'
                '<p>Bu içerik <a href="/video">kaynak sitede</a> de görüntülenebilir.</p></section>')
        self.verify(page(OPEN + MIDDLE + note + CLOSE), 2)
        news = ('<div class="newsletter-intro"><h2>Suscríbete a nuestro boletín</h2>'
                '<p>Introduce tu correo electrónico para recibir nuestro boletín.</p></div>')
        self.verify(page(OPEN + MIDDLE + news), 2, "article_promotion")

    def test_multiple_embeds_cannot_supply_each_others_evidence(self):
        first = EMBED.replace("External video", "Archive video")
        second = EMBED.replace("original site", "original website")
        self.verify(page(OPEN + first + MIDDLE + second + CLOSE), 4)
        self.assertFalse(notices(read(page(MIDDLE + first + MIDDLE + second + MIDDLE))))
