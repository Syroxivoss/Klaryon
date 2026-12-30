"""Confirm enrollment forms and publisher appeals without suppressing ordinary reporting."""

from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.pipeline import run
from klaryon.quality import comparison_decisions
from klaryon.verify import verify_run


FIRST = "<p>A large team from the local council met in the old library to prepare new plans for the spring market.</p>"
SECOND = "<p>The organizers showed us their drawings and talked through the details of the project after the meeting.</p>"
THIRD = "<p>Other people in the neighborhood also offered their services when they heard about the plan last week.</p>"
OPEN = "<article><h1>A city market</h1>" + FIRST + SECOND
CLOSE = THIRD + "</article>"
JOIN = (
    "<h3>Garden Journal</h3><div>Get our weekly Garden Journal updates!</div>"
    "<form><button>Sign me up</button></form>"
    "<p>By signing up, you agree to our <a href='/t'>Terms of Use</a> and "
    "<a href='/p'>Privacy Policy</a>.</p><div>Thanks for signing up!</div>"
)
FOOT = "<footer><a href='/issue'>More from the publisher</a></footer>"
APPEAL = (
    "<section><h2>Help us continue our work</h2>"
    "<p>If you enjoyed this article, please support our reporting.</p>"
    "<p>Consider a <a href='/offer'>subscription</a> to keep the news service available to our readers.</p>"
    "<p><a href='/join'>Subscribe</a></p></section>"
)
SHORT = (
    "<h2>Supporting local journalism</h2>"
    "<p>If you enjoyed this article, please support us by <a href='/join'>subscribing</a>.</p>"
)

CONTACT = (
    "<section class='contact-us'><h2>Get in touch</h2>"
    "<p>Use this form to ask our staff for a callback during the next working day.</p>"
    "<form><button>Send</button></form><h3>Contacts</h3>"
    "<ul><li><a href='/one'>First office</a></li><li><a href='/two'>Second office</a></li></ul></section>"
)
ACTION = "<section class='cta'><h3>Questions?</h3><a href='/help'>Write to us</a></section>"
ENDORSEMENTS = (
    "<section class='testimonials'><div><h2>Clients</h2>"
    + "".join(f"<h3>Visitor {name}</h3><p>We worked with the staff in {name} and have already "
              "recommended the team to a friend.</p>" for name in ("North", "South", "West"))
    + "</div></section>"
)
STORY = OPEN + THIRD + "".join(
    f"<p>The team invited local residents from district {i} to come to the hall after work. "
    "They had received many letters from that part of the city over the course of the last year.</p>"
    for i in range(3)
) + "</article>"


def read(page, **options):
    return filter_document(page, input_format="html", article_body=True, **options)


def panels(result):
    return [d for d in result.decisions if d.reasons == ("article_promotion",)]


class AppealTests(unittest.TestCase):
    def test_registration_needs_closed_form_and_linked_terms(self):
        for tag in ("section", "div"):
            source = OPEN + f"<{tag}>{JOIN}</{tag}>" + CLOSE
            result = read(source)
            self.assertEqual(result.text, read(OPEN + CLOSE).text)
            self.assertEqual([d.block.text[:5] for d in panels(result)], ["Garde", "Get o", "By si", "Thank"])
            self.assertTrue(all(d.action == "review" for d in panels(result)))
            self.assertIn("Privacy Policy", filter_document(source, input_format="html").text)
            self.assertEqual(result.decisions, comparison_decisions(source, "html")[2])

    def test_registration_preserves_mixed_quoted_or_uncertain_text(self):
        for part in (
            JOIN.replace("Garden Journal", "Reported figures", 1),
            JOIN.replace("Get our", "Get 30 of our"),
            JOIN.replace("weekly", "<code>weekly</code>"),
            JOIN.replace("Get our", "“Get our"), JOIN.replace("button", "span"),
            JOIN.replace("form", "div"), JOIN.replace("Sign me up", "View the record"),
            JOIN.replace("Privacy Policy", "Report"), JOIN.replace("Terms of Use", "Report"),
            JOIN.replace("href", "title"), JOIN.replace("up, you agree", "up, some readers disagree"),
            JOIN.replace("<form>", SECOND + "<form>"), JOIN + "<p>The hearing took place yesterday.</p>",
            JOIN.replace("you agree", "you do not agree"), JOIN.replace("Thanks", "The committee said Thanks"), JOIN.replace("weekly", "tips@example.org"),
        ):
            with self.subTest(part=part):
                result = read(OPEN + "<section>" + part + "</section>" + CLOSE)
                self.assertFalse(panels(result))
                self.assertNotIn("tips@example.org", json.dumps(asdict(result)))

    def test_short_support_request_needs_two_neighbors(self):
        self.assertEqual(len(panels(read(OPEN + SHORT + CLOSE))), 2)
        for part in (
            SHORT.replace("support us", "account for the increase"),
            SHORT.replace("article", "collection"), SHORT.replace("href", "title"),
            SHORT.replace("Supporting", "Studying"), SHORT.replace("local", "the 2023"),
            SHORT.replace("support us", "support us in 2024"), SHORT.replace("<p>", "<p>“"),
            SHORT.replace("subscribing", "<code>subscribing</code>"),
        ):
            self.assertFalse(panels(read(OPEN + part + CLOSE)))
        self.assertFalse(panels(read(OPEN + SHORT + "</article>")))
        self.assertFalse(panels(read("<article>" + SHORT + CLOSE)))

    def test_after_footer_requires_a_final_subscription_link(self):
        result = read(OPEN + FOOT + APPEAL + "</article>")
        self.assertEqual(len(panels(result)), 3)
        self.assertEqual(result.text, read(OPEN + "</article>").text)
        for part in (
            APPEAL, FOOT + APPEAL + THIRD, FOOT + APPEAL.replace("Subscribe", "Continue"),
            FOOT + APPEAL.replace("subscription", "donation"), FOOT + APPEAL.replace("support", "read"),
            FOOT + APPEAL.replace("href='/offer'", "id='offer'"),
            FOOT + APPEAL.replace("</h2>", "</h2><blockquote>One report</blockquote>"),
            FOOT + APPEAL.replace("enjoyed", "<code>enjoyed</code>"),
        ):
            with self.subTest(part=part):
                self.assertFalse(panels(read(OPEN + part + "</article>")))

    def test_distinct_independent_paragraphs_are_required(self):
        for part in ("<section>" + JOIN + "</section>", FOOT + APPEAL):
            for body in ("", FIRST, FIRST * 4):
                self.assertFalse(panels(read("<article>" + body + part + "</article>")))

    def test_probe_does_not_repeat_work_for_nested_wrappers(self):
        depth = 600
        raw = OPEN + "<div>" * depth + JOIN + "</div>" * depth + CLOSE
        self.assertEqual(len(panels(read(raw))), 4)
        self.assertFalse(panels(read(OPEN + "<section>" + JOIN + CLOSE)))

    def test_contact_and_testimonials_outside_main_landmark(self):
        for landmark in ("article", "main"):
            story = STORY.replace("article", landmark)
            for box in (ENDORSEMENTS, ENDORSEMENTS.replace("</div>", "")):
                result = read(story + CONTACT + ACTION + box)
                self.assertEqual(result.text, read(story).text)
                self.assertTrue(panels(result))
                self.assertNotIn("Visitor North", result.text)
                self.assertTrue(all(d.block.region == "body" for d in panels(result)))

    def test_other_body_text_and_unconfirmed_testimonials(self):
        tail = CONTACT + ACTION + ENDORSEMENTS
        for part in (
            ACTION + ENDORSEMENTS, tail.replace("contact-us", "story"),
            tail.replace("Get in touch", "The meeting"), tail.replace("button", "span"),
            tail.replace("form", "section"), tail.replace("href='/one'", "id='one'"),
            tail.replace("testimonials", "opinion"), tail.replace("Visitor North", "Visitor West"),
            tail.replace("Visitor North", "<code>Visitor North</code>"),
            tail + "<p>A separate investigation ended last week with different conclusions.</p>",
            tail.replace("</div>", "<blockquote>News report</blockquote></div>"),
        ):
            with self.subTest(part=part):
                self.assertFalse(panels(read(STORY + part)))
        self.assertFalse(panels(read(OPEN + CLOSE + tail)))
        self.assertFalse(panels(read(STORY.replace("</article>", tail + "</article>"))))

    def test_sidebar_offer_needs_an_input_and_a_verified_contact_panel(self):
        offer = (
            "<div class='other sidebar-right'><h3>Claim your voucher</h3>"
            "<h4>Tell us about your plans for the next season.</h4>"
            "<form><input type='email'></form></div>"
        )
        def page(side, tail=CONTACT):
            return STORY.replace("</article>", side + "</article>") + tail

        result = read(page(offer))
        self.assertTrue(any("Claim your voucher" == d.block.text for d in panels(result)))
        for side, tail in (
            (offer.replace("email", "hidden"), CONTACT),
            (offer.replace("form", "div"), CONTACT),
            (offer.replace("sidebar-right", "report"), CONTACT),
            (offer.replace("Claim your voucher", "What did we find"), CONTACT),
            (offer.replace("plans", "2024 plans"), CONTACT),
            (offer, ACTION), (offer, ""),
        ):
            self.assertFalse(any(d.block.region == "article" for d in panels(read(page(side, tail)))))

    def test_short_turkish_registration_and_limits(self):
        box = (
            "<section><h2>Bültenimize kaydolun</h2><form><button>Abone olun</button></form>"
            "<p>Abone olarak <a href='/privacy'>gizlilik politikasını</a> ve "
            "<a href='/terms'>kullanım koşullarını</a> kabul ediyorsunuz.</p></section>"
        )
        result = read(OPEN + box + CLOSE)
        self.assertEqual(read(OPEN + CLOSE).text, result.text)
        self.assertEqual(sum("article_promotion_group" in d.evidence for d in result.decisions), 3)
        for changed in (
            box.replace("koşullarını", "yönergelerini"), box.replace("Abone olun", "Oku"),
            box.replace("kabul ediyorsunuz", "kabul etmiyorsunuz"),
            box.replace("kabul ediyorsunuz", "kabul edemiyorsunuz"),
        ):
            self.assertNotIn("article_promotion_group", {e for d in read(OPEN + changed + CLOSE).decisions
                                                         for e in d.evidence})

    def test_replay_does_not_persist_form_field_values(self):
        box = JOIN.replace("<form>", "<form><input value='private-example'>")
        html = OPEN + "<section>" + box + "</section>" + CLOSE
        with TemporaryDirectory() as work:
            folder = Path(work)
            src = folder / "story.html"
            src.write_text(html, encoding="utf-8")
            output = folder / "output"
            run(src, output, article_body=True, review_repeats=True)
            self.assertTrue(verify_run(output, source=src)["replayed"])
            for p in output.iterdir():
                self.assertNotIn(b"private-example", p.read_bytes())
