"""Keep complete bullet lists between paragraphs and review standalone invitations."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


START = (
    "<p>During the first stage of the project, the group built a digital map of the valley using old photographs.</p>"
    "<p>A second survey showed that the footpath along the south bank had not changed course since the flood.</p>"
    "<p>Residents provided additional material from the community archive to help identify the abandoned buildings.</p>"
)
GAP = "".join(f'<p><a href="/chapter-{i}">More information about section {i}</a></p>' for i in range(12))
LEAD = "<p>These findings prompted the team to continue the survey for another season in order to resolve several doubts.</p>"
PROMPT = "<p>The survey collected the following:</p>"
TASKS = (
    "<ul><li>New maps from the municipal archive</li>"
    "<li>Names of the former station buildings</li>"
    "<li>Water levels for the past 12 years</li>"
    "<li>Photographs taken from both banks of the river</li></ul>"
)
SUMMARY = "<p>The new evidence did not support the earlier account.</p>"
END = "<p>After a second visit to the village the team found the old river crossing in a different place on the map.</p>"
SHARE = "<p>Share this article</p>"
FOOT = "<footer>Copyright Example Press</footer>"
RELATED = '<p>Related: <a href="/next">More stories from our local news team</a></p>'
NEXT = "".join(f'<p><a href="/read-{i}">Overview of the other project in district {i}</a></p>' for i in range(3))
TAIL = "<p>The new survey will help the city choose which roads and paths can be reopened again next spring.</p>"
FORM = "<form><p>Required fields</p><p>Email address</p><input type='email'></form>"
SAVE = '<p>Save</p><p><a href="/license">License this article</a></p>'
BULLETIN = '<p>Our bulletin is a weekly newsletter for readers. Get it <a href="/weekly">delivered</a> every Thursday.</p>'
DEMO = '<p>Grow your team! <a href="/demo">Book a free demo</a> to see our latest project management tools.</p>'
MAIL = "<p>Want regular updates? Use the form below to sign up to our weekly newsletter so you never miss out!</p>"
MORE = "<p>Looking for more examples? Read these guides!</p>"
SOCIAL = (
    '<p>Follow our team on <a href="/one">Instagram</a> and <a href="/two">Bluesky</a> '
    'for the latest news from the city council.</p>'
)
FEEDBACK = (
    '<p>Thank you for reading! If you have any feedback, please '
    'send it to <a href="/feedback">[email protected]</a>.</p>'
)


def article(content):
    return "<article>" + START + content + "</article>"


def read(source, **options):
    return filter_document(source, input_format="html", article_body=True, **options)


def joined(r):
    return [d for d in r.decisions if "article_list_context" in d.evidence]


def invitations(r):
    return [d for d in r.decisions if "publisher_notice" in d.evidence and d.reasons == ("article_promotion",)]



class ClosingDetailsTests(unittest.TestCase):
    def test_labels_bullets_and_a_short_outcome_stay_in_order(self):
        for label, conclusion, n in (
            (LEAD + PROMPT, SUMMARY, 6),
            (LEAD + PROMPT, "", 5),
            (LEAD.replace("doubts.", "doubts:"), "", 4),
        ):
            source = article(GAP + label + TASKS + conclusion + END + TAIL)
            result = read(source)
            group = joined(result)
            self.assertEqual(len(group), n)
            self.assertTrue(all(d.kept_text == d.block.text for d in group))
            self.assertIn("past 12 years", result.text)
            self.assertIn("not changed course", result.text)
            self.assertNotIn("More information", result.text)
            if conclusion:
                self.assertIn("did not support", result.text)
            self.assertEqual(comparison_decisions(source, "html")[2], result.decisions)

    def test_no_incomplete_lists(self):
        for box in (
            TASKS.replace("<li>Names", '<li><a href="/names">Names</a>'),
            TASKS.replace("Names", "<code>Names</code>"),
            TASKS.replace("Names", "Contact person@example.org for names"),
            TASKS.replace("Names", "Subscribe to get the names"),
            TASKS.replace("Names", "Read more about the names"),
            TASKS.replace("Names", "Download now for names"),
            TASKS.replace("Names of the former station buildings", "New maps from the municipal archive"),
            TASKS.replace("</ul>", '<li>About</li></ul>'),
            TASKS.replace("</ul>", "".join(f"<li>More observations from plot {i}</li>" for i in range(10)) + "</ul>"),
            "<ul><li>Names of delegates</li><li>Figures for June</li><li>Results for July</li></ul>",
        ):
            with self.subTest(bullets=box):
                r = read(article(GAP + LEAD + PROMPT + box + SUMMARY + END + TAIL))
                self.assertFalse(joined(r))

    def test_require_introductory_colon_and_prose_at_both_ends(self):
        for content in (
            LEAD + PROMPT.replace(":", ".") + TASKS + END + TAIL,
            LEAD + "<p>Related articles to read:</p>" + TASKS + END + TAIL,
            LEAD + PROMPT + TASKS + "<p>Contact us</p>" + END + TAIL,
            LEAD + PROMPT + TASKS + SUMMARY + SUMMARY + END + TAIL,
            LEAD + PROMPT + TASKS + "<div>" + END + TAIL + "</div>",
            LEAD + PROMPT + TASKS + SUMMARY,
            LEAD + PROMPT + TASKS + END.replace("After", "Subscribe after") + TAIL,
        ):
            with self.subTest(content=content):
                self.assertFalse(joined(read(article(GAP + content))))

    def test_identical_earlier_bullet_prevents_restoring_a_partial_copy(self):
        prior = "<ul><li>Names of the former station buildings</li></ul>"
        source = article(prior + GAP + LEAD + PROMPT + TASKS + END + TAIL)
        self.assertFalse(joined(read(source)))

    def test_preserve_facts_up_to_but_excluding_an_invitation(self):
        source = article(GAP + LEAD + PROMPT + TASKS + SUMMARY + END + DEMO + RELATED)
        r = read(source)
        self.assertEqual(len(joined(r)), 6)
        self.assertIn("river crossing", r.text)
        self.assertIn("past 12 years", r.text)
        self.assertNotIn("free demo", r.text)
        self.assertIn("free demo", invitations(r)[0].block.text)


class InvitationTests(unittest.TestCase):
    def test_require_the_matching_control_after_each_invitation(self):
        for invitation, control in (
            (SOCIAL, SHARE), (MORE, NEXT), (FEEDBACK, FOOT),
            (MAIL, FORM), (DEMO, RELATED), (BULLETIN, SAVE),
        ):
            with self.subTest(invitation=invitation):
                source = article(invitation + control)
                result = read(source)
                found, = invitations(result)
                self.assertEqual(found.action, "review")
                self.assertEqual(found.block.kind, "paragraph")
                self.assertNotIn(found.block.text, result.text)
                self.assertIn("not changed course", result.text)
                self.assertEqual(comparison_decisions(source, "html")[2], result.decisions)
                self.assertFalse(invitations(read(article(invitation))))
                self.assertFalse(invitations(read(article(invitation + END + control))))
                self.assertFalse(invitations(read(article(invitation + control).replace("buildings.", "buildings:"))))
                self.assertFalse(invitations(filter_document(source, input_format="html")))

    def test_an_example_inside_the_article_is_not_a_closing_control(self):
        for prompt, control in ((DEMO, RELATED), (MAIL, FORM), (BULLETIN, SAVE)):
            source = article(prompt + control + LEAD + END + TAIL)
            self.assertFalse(invitations(read(source)))
        self.assertFalse(invitations(read("<article>" + END + DEMO + RELATED + "</article>")))

    def test_preserve_numbers_negation_and_editorial_examples(self):
        for content in (
            SOCIAL.replace("our team", "our 12 teams") + SHARE,
            SOCIAL.replace("Bluesky", "Instagram") + SHARE,
            DEMO.replace("team!", "team! The survey is complete.") + RELATED,
            DEMO.replace("to see", "to see how 20 residents use") + RELATED,
            DEMO.replace("to see", "to see why we did not use") + RELATED,
            DEMO.replace("Grow", "<code>Grow</code>") + RELATED,
            BULLETIN.replace("every Thursday", "every Thursday in 2025") + SAVE,
            MORE.replace("examples?", "examples? The experiments failed.") + NEXT,
            MAIL.replace("weekly newsletter", "weekly newsletter 2") + FORM,
            MAIL.replace("to our", "but not to our") + FORM,
            MAIL + FORM.replace("Email address", "Responses"),
            FEEDBACK.replace("Thank you", "She said thank you") + FOOT,
        ):
            with self.subTest(content=content):
                self.assertFalse(invitations(read(article(content))))

    def test_three_distinct_titles_must_follow_a_reading_invitation(self):
        turkish = "<p>Daha fazla örnek için bu yazılara göz atın!</p>"
        self.assertEqual(len(invitations(read(article(turkish + NEXT)))), 1)
        for links in (NEXT.replace("district 1", "district 0"), NEXT.replace("<p>", "<p>Prefix ", 1)):
            self.assertFalse(invitations(read(article(MORE + links))))

    def test_review_flags_do_not_disable_contact_checks(self):
        source = article(SOCIAL.replace("our team", "team@example.org") + SHARE)
        self.assertFalse(invitations(read(source, mask_contacts=False, preserve_math=True)))
