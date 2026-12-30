"""Keep mailing controls separate from numbered lists and real mail content."""
import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


INTRO = (
    "This month a team of volunteers visited the coastal reserve to count migratory birds in the estuary "
    "and identify the places that need protection during winter."
)
BODY = (
    "Local observers spotted several species of heron in the shallow water beneath the footbridge. "
    "The park had closed the bridge to the public earlier that month.",
    "In winter the low tide opens a path across the salt marsh where the birds can find food and "
    "shelter behind the tall grass.",
    "A second survey is scheduled for the spring when the flocks will start moving back to their "
    "summer nesting areas across the mountains.",
)
HEADER = '<h1>News from the marsh</h1><p class="byline">The local desk</p>'
CREDIT = '<figure><img src="bird"><figcaption>Illustration by River Studio</figcaption></figure>'
FORWARD = '<p>Was this newsletter forwarded to you? <a href="/join">Sign up</a> for future issues.</p>'
CONTENT = "".join(f"<p>{text}</p>" for text in BODY)
PITCH = (
    '<p><a href="/join">Become a paid subscriber</a> to unlock the rest of the report:</p>'
    '<ol><li>When the first flocks arrive</li><li>What local residents can do</li></ol>'
    '<p><a href="/subscribe">Subscribe</a></p><p><a href="/trial">Start a free trial</a></p>'
    '<h3>What is included in a subscription?</h3>'
    '<p>Local field guides</p><p>Archive access</p>'
)
FOOTER = '<footer><p>You received this email as a member. <a href="/leave">Unsubscribe</a>.</p></footer>'


def letter():
    return ('<article><table role="presentation"><tr><td>' + HEADER + CREDIT
            + f"<p>{INTRO}</p>" + FORWARD + CONTENT + PITCH + FOOTER + "</td></tr></table></article>")


def read(raw, **opts):
    return filter_document(raw, input_format="html", article_body=True, **opts)


def notices(result):
    return [d.block.text for d in result.decisions if "mailing_notice" in d.evidence]


class MailingTests(unittest.TestCase):
    def test_bounded_subscription_with_a_verified_delivery_footer(self):
        source = letter()
        result = read(source)
        self.assertEqual(result.text, "\n\n".join((INTRO, *BODY)))
        self.assertEqual(len(notices(result)), 10)
        self.assertEqual(result.decisions[2].reasons, ("article_caption",))
        self.assertEqual(result.decisions[4].reasons, ("article_promotion",))
        self.assertEqual(result.decisions, comparison_decisions(source, "html")[2])
        for d in result.decisions:
            if "mailing_notice" in d.evidence:
                self.assertEqual(d.action, "review")
                self.assertFalse(d.kept_text)
        for mode in ("baseline", "combined", "english"):
            raw = filter_document(source, input_format="html", mode=mode)
            self.assertEqual(notices(raw), [])
            self.assertIn("What is included in a subscription?", raw.text)
            self.assertEqual("Local field guides" in raw.text, mode != "baseline")
            self.assertEqual(raw.decisions[14].reasons, ("short" if mode == "baseline" else "structured",))

    def test_requires_a_layout_table_and_an_unsubscribe_link(self):
        for source in [
            letter().replace('role="presentation"', 'role="grid"'),
            letter().replace(FOOTER, ""), letter().replace("Unsubscribe", "Website"),
            letter().replace("You received this email", "A new report is available"),
            letter().replace('<a href="/leave">Unsubscribe</a>', "Unsubscribe"),
            letter().replace(HEADER, ""), letter().replace(CONTENT, ""),
            letter().replace(FOOTER, FOOTER + FOOTER),
        ]:
            self.assertEqual(notices(read(source)), [])

    def test_terminal_controls_do_not_capture_another_story_or_a_data_point(self):
        for text in [f"<p>{INTRO}</p>", "<p>Temperatures rose 7 degrees</p>", "<p>No change</p>",
                     "<p><code>index</code></p>", "<h3>Field report</h3>", "<p>team@example.org</p>"]:
            source = letter().replace(FOOTER, text + FOOTER)
            for mask in (False, True):
                result = read(source, mask_contacts=mask)
                self.assertIn("Local field guides", result.text)
                self.assertIn("When the first flocks arrive", result.text)

    def test_opening_question_and_closing_panel_are_independent(self):
        for source in [letter().replace("Start a free trial", "Listen"),
                       letter().replace("What is included in a subscription?", "School activities"),
                       letter().replace("Become a paid subscriber", "Read the study")]:
            self.assertIn("Archive access", read(source).text)
        modified = letter().replace("for future issues", "for 25 future issues")
        self.assertIn("25 future issues", read(modified).text)
        photo = letter().replace("Illustration by River Studio", "Photo of 12 winter birds")
        self.assertIn("Photo of 12 winter birds", read(photo).text)

    def test_form_below_a_thank_you_notice(self):
        prompt = "Thanks for reading the river notes! Subscribe for free to receive new posts."
        form = "<form><button>Subscribe</button></form>"
        source = f"<article>{CONTENT}<p>{prompt}</p>{form}<p>{INTRO}</p></article>"
        result = read(source, review_repeats=True, review_noise=True, preserve_math=True)
        self.assertEqual(notices(result), [prompt])
        self.assertEqual(result.text, "\n\n".join((*BODY, INTRO)))
        self.assertEqual(notices(read(source.replace(form, ""))), [])
        self.assertEqual(notices(read(source.replace("reading", "collecting"))), [])
        self.assertEqual(notices(read(source.replace(form, f"<p>{INTRO}</p>" + form))), [])
