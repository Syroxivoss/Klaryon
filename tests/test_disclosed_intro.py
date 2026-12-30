"""Keep a visible partnership label together with a supported story summary."""
import unittest

from klaryon import filter_document


TITLE = "How the river meadows protect nesting birds"
LEAD = (
    "Across the river meadows, volunteers measured changes in nesting birds after the spring floods. "
    "Their notebook records show that 27 nests survived, but the survey does not cover the western marsh."
)
PARA = (
    "The volunteers walked beside the river each morning before the spring floods reached the village. "
    "They counted nesting birds from a wooden platform and measured the water level along the path."
)
MORE = (
    "The notebook records from the meadows describe the condition of every nest on the final survey. "
    "Several birds moved into the western marsh before the volunteers could finish checking the reeds."
)
CAPTION = "<figure><figcaption>Above the footbridge</figcaption></figure>"
LABEL = "Partner Content"
DAY = "Tuesday 14 May 2024 08:35"
TOPIC = "<h3>The meadows</h3>"
CONTROL = (
    "<aside><h3>Reminder saved</h3><p>Find it on your reading list</p>"
    "<button>Close this reminder</button></aside>"
)


def article(lead=LEAD, *, label=LABEL, day=DAY, title=TITLE, linked=True, control="",
            caption=CAPTION, heading=TOPIC, text=PARA, more=MORE, before="", after=""):
    notice = f'<a href="/about">{label}</a>' if linked else label
    return (f"<article><header><h1>{title}</h1><p>{lead}</p><p>{notice}</p>"
            f"<p>{day}</p>{control}</header>{caption}{heading}"
            f"{before}<p>{text}</p><p>{more}</p>{after}</article>")


def extract(source, **options):
    return filter_document(source, input_format="html", article_body=True, **options)


def reasons(result):
    return [d.reasons[0] for d in result.decisions if d.kept_text]


class DisclosedIntroductionTests(unittest.TestCase):
    def assert_abstains(self, html, **options):
        result = extract(html, **options)
        self.assertNotIn("standfirst", reasons(result))
        self.assertNotIn("content_disclosure", reasons(result))

    def test_partner_label_and_body_remain_in_source_order(self):
        for control in ("", CONTROL):
            for linked in (True, False):
                with self.subTest(control=bool(control), linked=linked):
                    result = extract(article(control=control, linked=linked))
                    kept = [d.kept_text for d in result.decisions if d.kept_text]
                    self.assertEqual(kept, [LEAD, LABEL, "The meadows", PARA, MORE])
                    self.assertEqual(reasons(result)[:2], ["standfirst", "content_disclosure"])
                    self.assertNotIn("Reminder saved", result.text)
                    self.assertNotIn("footbridge", result.text)
                    self.assertNotIn(DAY, result.text)

    def test_it_needs_a_publication_date_and_a_caption_or_heading(self):
        for day in ("29 February 2024", "May 14, 2024", "2024-03-05", "Salı 14 Mayıs 2024 09:15"):
            for part in ({"caption": ""}, {"heading": ""}):
                with self.subTest(day=day, part=part):
                    result = extract(article(day=day, **part))
                    self.assertEqual(reasons(result)[:2], ["standfirst", "content_disclosure"])
        for day in ("14 April", "29 February 2023", "2024-06-31", "12 April 2024 26:01",
                    "Book on 8 April 2024", "12 autumn 2025", "<a href='/'>2025-08-14</a>"):
            with self.subTest(day=day):
                self.assert_abstains(article(day=day))
        self.assert_abstains(article(caption="", heading=""))

    def test_keep_the_original_wording_of_the_disclosure(self):
        for label in ("Sponsored Article", "Paid partnership", "Sponsorlu İçerik", "Ücretli iş birliği"):
            with self.subTest(label=label):
                result = extract(article(label=label, control=CONTROL), mode="english", review_repeats=True)
                self.assertEqual(result.decisions[2].kept_text, label)
                self.assertEqual(result.decisions[2].reasons, ("content_disclosure",))
                self.assertIn("27 nests", result.text)
                self.assertIn("does not cover", result.text)

    def test_explicit_summary_cannot_bypass_the_partner_check(self):
        def marked(**kwargs):
            return article(heading="", caption="", **kwargs).replace("</h1><p>", '</h1><p class="standfirst">')

        self.assertEqual(reasons(extract(marked()))[:2], ["standfirst", "content_disclosure"])
        self.assert_abstains(marked(lead=LEAD + " Book your stay."))
        self.assert_abstains(marked(day="31 February 2025"))
        self.assert_abstains(marked(lead=LEAD + " Use code SPRING at checkout."))
        self.assert_abstains(marked(day="2024-06-07", linked=False, label="Partner <code>Content</code>"))

    def test_reject_similar_navigation_and_nested_messages(self):
        for label in ("Related content", "Partner content directory", "Sponsored links", "Partner",
                      "Read our partner content", "Partner <code>Content</code>", "Partner Content 4"):
            with self.subTest(label=label):
                self.assert_abstains(article(label=label))
        self.assert_abstains(article(linked=False, label='Partner <a href="/">Content</a>'))
        self.assert_abstains(article(control="<aside>Other unrelated advice</aside>"))
        self.assert_abstains(article(control="<section>Elsewhere on the river</section>"))
        self.assert_abstains(article(control="<aside><pre>print(27)</pre></aside>"))
        self.assert_abstains(article().replace("<p>Tuesday", "<p hidden>Tuesday"))

    def test_abstain_on_sales_copy_and_protected_material(self):
        for pitch in ("Book now.", "Click here.", "Read more.", "Save 30% off.", "Hemen inceleyin.",
                      "Buy this guide today.", "Get your tickets.", "https://example.org/info"):
            with self.subTest(pitch=pitch):
                self.assert_abstains(article(LEAD + " " + pitch))
        for extra in (" <code>x = 27</code>.", ' <a href="/">Details</a>.',
                      " Email info@example.org.", " More to follow…"):
            for enabled in (False, True):
                with self.subTest(extra=extra, mask=enabled):
                    self.assert_abstains(article(LEAD + extra), mask_contacts=enabled)
        self.assert_abstains(article(title="Get your river meadows checklist now"))

    def test_require_distinct_support_and_reject_copies(self):
        self.assert_abstains(article(title="What the researchers discovered"))
        self.assert_abstains(article(text=PARA, more=PARA))
        self.assert_abstains(article(more="A short ending."))
        self.assert_abstains(article(more=LEAD))
        self.assert_abstains(article(more=LEAD.replace("western", "northwestern")))
        other = ("The station collects weather observations every forty minutes. "
                 "Its thermometers were replaced during the winter, and its new equipment works reliably.")
        self.assert_abstains(article(more=other))

    def test_do_not_bridge_article_scopes_or_resurrect_hidden_notices(self):
        source = article()
        self.assert_abstains(source.replace("</header>", "</header></article><article>"))
        self.assert_abstains(source.replace('<p><a href="/about">', '<p hidden><a href="/about">'))
        self.assert_abstains(source.replace("<header>", "<header hidden>"))
        self.assert_abstains(source.replace(LEAD, f"<span hidden>{LEAD}</span>"))

    def test_context_sensitive_recovery_is_opt_in(self):
        for mode in ("baseline", "combined", "english"):
            result = filter_document(article(), mode=mode, input_format="html")
            self.assertNotIn("content_disclosure", reasons(result))
            self.assertNotIn("standfirst", reasons(result))
