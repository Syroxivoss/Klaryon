"""A named discount between paragraphs needs an explicit offer and matching link."""
import unittest

from klaryon import filter_document


OPENING = (
    "The planting guide describes how gardeners collect rainwater from the greenhouse roof. "
    "Before filling the barrels, volunteers check the screens and record measurements in a shared log."
)
BODY = (
    "During the warmer months, the garden uses a smaller tank to keep young plants alive. "
    "The team marked 12 beds on the map, but the second survey did not include the upper terrace."
)
TITLE = "Grove Planner: Up to 45% off + 2 free months!"
COPY = (
    "Unlock premium scheduling tools for your garden with a library of 130 plants. "
    "Plan your entire year now and keep your calendar up to date with automatic reminders."
)
LABEL = "PROMOTION"
CTA = "Get Grove Planner"
SUBJECT = "<h2>How much water do the beds need?</h2>"


def page(*, label=LABEL, title=TITLE, copy=COPY, action=CTA, link=True, marker="promo",
         start=OPENING, end=BODY, heading=SUBJECT, inserted=""):
    control = f'<a href="/offer">{action}</a>' if link else action
    return (f"<article><h1>Planning a garden</h1><p>{start}</p>"
            f'<div class="{marker}"><p>{label}</p><p>{title}</p><p>{copy}</p>'
            f"{inserted}<p>{control}</p></div>{heading}<p>{end}</p></article>")


def extract(source, **kwargs):
    return filter_document(source, input_format="html", article_body=True, **kwargs)


def reviews(result):
    return [d.block.text for d in result.decisions if d.reasons == ("article_promotion",)]


class LabeledDiscountTests(unittest.TestCase):
    def test_review_the_offer_and_keep_the_surrounding_article(self):
        for heading in ("", SUBJECT):
            for mode in ("combined", "english"):
                with self.subTest(heading=heading, mode=mode):
                    result = extract(page(heading=heading), mode=mode)
                    self.assertEqual(reviews(result), [LABEL, TITLE, COPY])
                    self.assertEqual([d.action for d in result.decisions[2:5]], ["review"] * 3)
                    self.assertEqual(result.decisions[5].reasons, ("link_collection",))
                    self.assertEqual(result.decisions[5].block.text, CTA)
                    pieces = [OPENING] + (["How much water do the beds need?"] if heading else []) + [BODY]
                    self.assertEqual(result.text, "\n\n".join(pieces))

    def test_turkish_discount_and_link_to_the_named_product(self):
        copy = ("Şimdi yıllık planınızla 20 farklı özelliği deneyin ve 7 gün boyunca "
                "tüm ekip üyelerine ücretsiz erişim sağlayın.")
        title = "Bahçe Takvimi: %25 indirim + 3 ay ücretsiz!"
        result = extract(page(label="Kampanya", title=title, copy=copy, action="Bahçe Takvimi Satın Al"))
        self.assertEqual(reviews(result), ["Kampanya", title, copy])
        self.assertIn("12 beds", result.text)
        self.assertIn("did not include", result.text)

    def test_demand_all_four_pieces_and_a_specific_full_link(self):
        for options in (dict(label="Product details"), dict(title="Grove Planner: 45% more flowers"),
                        dict(title="Grove Planner: 110% off"), dict(title="Grove Planner: 0% off"),
                        dict(action="Get a different planner"), dict(action="Learn more"), dict(link=False),
                        dict(marker="details"), dict(inserted="<p>Pricing during summer</p>"),
                        dict(copy="Unlock a premium plan."), dict(copy=BODY)):
            with self.subTest(options=options):
                self.assertFalse(reviews(extract(page(**options))))
        self.assertFalse(reviews(extract(page().replace('href="/offer">Get ', 'href="/offer">').replace(
            '<p><a ', '<p>Get <a '))))

    def test_ordinary_promotional_classes_are_weak_evidence(self):
        for marker in ("promo", "subscriber-preview", "teaser"):
            source = f'<article><p>{OPENING}</p><div class="{marker}"><p>{COPY}</p></div><p>{BODY}</p></article>'
            with self.subTest(marker=marker):
                result = extract(source)
                self.assertFalse(reviews(result))
                self.assertIn(COPY, result.text)

    def test_preserve_research_qualifications_code_and_quotes(self):
        for extra in (" Bad text \ufffd.", " We measured 12 beds.", " Our results show a change.", " According to the report.",
                      " The offer does not include the trial.", " The service is not free.",
                      " Bu bir indirim değildir.", " See <code>price = 45</code>.",
                      ' They wrote “try this first”.', " Get in touch via contact@example.org.",
                      " More details at https://example.org/guide.", ' <a href="/">See the report</a>.'):
            for mask in (True, False):
                with self.subTest(extra=extra, mask=mask):
                    result = extract(page(copy=COPY + extra), mask_contacts=mask)
                    self.assertFalse(reviews(result))
                    self.assertIn(COPY, result.text)

    def test_demand_independent_surrounding_prose_under_one_parent(self):
        for options in (dict(start="A short heading."), dict(end=""), dict(end=OPENING),
                        dict(start=OPENING + " Consider the following example:"),
                        dict(heading="<h2><a href='/guide'>Next story</a></h2>"),
                        dict(heading=SUBJECT + "<h3>More details</h3>")):
            with self.subTest(options=options):
                self.assertFalse(reviews(extract(page(**options))))
        for boundary in ("</article><article>", "<section>"):
            html = page().replace(SUBJECT, boundary + SUBJECT)
            if boundary == "<section>":
                html = html.replace("</article>", "</section></article>")
            self.assertFalse(reviews(extract(html)))

    def test_code_tables_and_quotations_break_the_group(self):
        for inserted in ("<pre>total = 15</pre>", "<table><tr><td>May</td><td>13</td></tr></table>",
                         "<blockquote>We measured 10 beds.</blockquote>"):
            with self.subTest(inserted=inserted):
                self.assertFalse(reviews(extract(page(inserted=inserted))))

    def test_default_policy_keeps_its_existing_text(self):
        for mode in ("baseline", "combined", "english"):
            r = filter_document(page(), input_format="html", mode=mode)
            self.assertFalse(reviews(r))
            self.assertIn(COPY, r.text)
