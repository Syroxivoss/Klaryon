"""Require independent publication controls before setting aside an article edge."""

from dataclasses import asdict
import json
import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


REPORT = (
    "<p>The field group walked the southern ridge to measure the amount of rainfall in the last month.</p>"
    "<p>Those measurements appear on a detailed map of streams prepared by volunteers from several nearby villages.</p>"
    "<p>During the winter the team will test a different method for tracking the depth of standing water.</p>"
)
FORM = (
    '<div class="city-newsletter__form"><section><h2>Stay connected</h2></section>'
    "<section><p>Join the readers who have followed our work for over 15 years. "
    "We'll send a weekly report directly to your inbox.</p>"
    '<form><p><label>Contact me with updates<input type="checkbox"></label></p></form>'
    '<footer><p>By signing up, you agree to our <a href="/policy">privacy policy</a>.</p></footer></section></div>'
)
CONFIRMATION = (
    '<div class="newsletterForm"><h3>Thank you!</h3><p>You have successfully subscribed.</p></div>'
    '<form><h3>Subscribe to our newsletter</h3><button>Subscribe</button></form>'
)
CHECKS = (
    '<p><a role="button" href="#notes">Editorial notes</a></p>'
    '<div id="fact-check-popover"><p>This article has been reviewed by our team using '
    'the following <a href="/policy">editorial standards</a> for reliability and accuracy:</p>'
    '<p>Fact-checked</p><p>Peer-reviewed publication</p><p>Proofread</p></div>'
    "<h1>Mapping the southern ridge</h1>"
)
QUOTE = (
    "<blockquote><p>We used a new instrument to determine the level of water on either side of the old bridge.</p>"
    "<p>The second group started measuring the water in the neighboring valley in the middle of winter.</p></blockquote>"
)


def thread(names=("River", "Meadow", "Valley")):
    return '<ul class="site-comments-list">' + "".join(
        f"<li><header>{name}</header>" + (QUOTE if i == 2 else "") +
        f'<p>I have another observation from the {name} station.</p><a href="/reply/{i}">Reply</a></li>'
        for i, name in enumerate(names)
    ) + "</ul>"


def read(body, **options):
    return filter_document(f"<article>{body}</article>", input_format="html", article_body=True, **options)


def notes(result):
    return [d for d in result.decisions if "publisher_notice" in d.evidence]


class PublisherBoxes(unittest.TestCase):
    def test_confirmation_and_delivery_need_a_subscription_form(self):
        for box in (FORM, CONFIRMATION):
            r = read(REPORT + box)
            self.assertEqual(r.text, read(REPORT).text)
            self.assertEqual([d.reasons for d in notes(r)], [("article_promotion",)] * 2)
            self.assertNotIn('href=', json.dumps(asdict(r)))
            self.assertEqual(read(REPORT + box, mode="english", review_repeats=True).text, r.text)

    def test_keep_the_example_if_doubt_remains(self):
        for raw in (
            FORM.replace("newsletter__form", "newsletter-post"),
            FORM.replace("We'll send", "We will not send"),
            FORM.replace("15 years", "15 days"),
            FORM.replace('type="checkbox"', 'hidden type="checkbox"').replace("label", "span"),
            FORM.replace("</div>", ""), FORM.replace("weekly", "120 page"),
            FORM.replace("your inbox", "a public archive"),
            CONFIRMATION.replace("newsletterForm", "news"),
            CONFIRMATION.replace("<form>", "</article><article><form>"),
            CONFIRMATION.replace("<button>Subscribe</button>", "<p>Subscribe</p>"),
        ):
            with self.subTest(raw=raw[:120]):
                self.assertFalse(notes(read(REPORT + raw)))
        self.assertFalse(notes(read(REPORT.replace("water.", "water:") + FORM)))
        self.assertFalse(notes(read(REPORT + FORM + REPORT.replace("the team", "our group"))))

    def test_checklist_and_original_article_survive_in_separate_views(self):
        r = read(CHECKS + REPORT)
        self.assertEqual(r.text, read(REPORT).text)
        self.assertEqual([d.reasons for d in notes(r)], [("article_metadata",)] * 4)
        self.assertIn("Proofread", [d.block.text for d in notes(r)])
        for raw in (CHECKS.replace('role="button"', ""), CHECKS.replace("fact-check-popover", "story"),
                    CHECKS.replace("Proofread", "Details of the inspection"),
                    CHECKS.replace("Proofread", "Fact-checked"), CHECKS.replace("h1", "h2"),
                    CHECKS.replace("reviewed", "not reviewed"), CHECKS.replace("reviewed", "studied")):
            with self.subTest(raw=raw[:160]):
                self.assertFalse(notes(read(raw + REPORT)))

    def test_discussion_replies_cannot_extend_a_story(self):
        body = REPORT + FORM + thread()
        r = read(body)
        self.assertEqual(r.text, read(REPORT).text)
        quotes = [d for d in r.decisions if d.block.kind == "quote"]
        self.assertEqual(len(quotes), 2)
        for d in quotes:
            self.assertEqual(d.reasons, ("article_comments",))
            self.assertIn("comment_thread", d.evidence)
        baseline, combined, article = comparison_decisions(f"<article>{body}</article>", "html")
        self.assertEqual(r.decisions, article)
        for mode in (baseline, combined):
            self.assertFalse(any("comment_thread" in d.evidence for d in mode))
        self.assertIn("new instrument", read(REPORT + QUOTE).text)

    def test_ordinary_lists_and_articles_are_not_comment_threads(self):
        good = thread()
        for raw in (good.replace("-comments-list", "-list"), good.replace("header", "div"),
                    good.replace("Reply", "Read more"), good.replace("</ul>", ""), thread(("A", "B")),
                    thread(("A", "A", "A")), good.replace("</header>", "</header><code>y</code>", 1)):
            with self.subTest(raw=raw[:130]):
                r = read(REPORT + raw)
                self.assertFalse(any("comment_thread" in d.evidence for d in r.decisions))

    def test_only_visible_controls_support_a_form(self):
        control = '<input type="checkbox">'
        for field in ('<input type="hidden" value="secret">', '<input hidden>',
                      '<input aria-hidden="true">', '<input style="display:none">',
                      '<button hidden>Confirm</button>', '<select hidden></select>',
                      '<span role="button" hidden>Send</span>', '<textarea hidden></textarea>'):
            with self.subTest(field=field):
                r = read(REPORT + FORM.replace(control, field))
                self.assertFalse(notes(r))
                self.assertIn("weekly report", r.text)
                self.assertFalse(r.decisions[-2].block.article.interactive)
                self.assertNotIn("secret", json.dumps(asdict(r)))
                # A later hidden field must not clear a visible one.
                self.assertEqual(len(notes(read(REPORT + FORM.replace(control, control + field)))), 2)
