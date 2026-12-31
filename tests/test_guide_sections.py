"""Article-only guide recovery and repeated teaser checks."""

import unittest

from klaryon import filter_document, filter_markdown
from klaryon.quality import comparison_decisions


OPENING = (
    "<p>Rain gauges in the northern valley stayed dry during the first part of the survey. "
    "The team recorded the height of the water in each tank before the crew went home that evening.</p>"
    "<p>Daily temperatures changed by 12 degrees between the upper and lower fields, "
    "so the two groups did not combine their observations in the final report. "
    "Several teams checked the same readings for a second time.</p>"
)
CREDIT = '<p><a href="/photo">Field photograph</a></p>'
QUESTION = "<h2>How can we reproduce these observations next year?</h2>"


def section(name: str, count: int = 5) -> str:
    items = "".join(
        f"<li>Record the temperature at {name} station {n} and do not round the result "
        "until both observers have checked their notes.</li>"
        for n in range(count)
    )
    return f"<h2>{name} checks</h2>{CREDIT}<ul>{items}</ul>"


def card(n: int, tag: str = "figure") -> str:
    return (
        f'<{tag} class="card-content"><h3><a href="/news/{n}" target="_blank">Weather report {n}</a></h3>'
        f"<p><strong>Regional dispatch {n}</strong> describes a separate investigation of the local roads "
        "and the cost of maintaining them over the winter.</p>"
        f"</{tag}>"
    )


def select(body: str, tag: str = "main", **options):
    return filter_document(f"<{tag}>{body}</{tag}>", input_format="html", article_body=True, **options)


GUIDE = section("Upper") + section("Lower")
CARDS = "".join(card(i) for i in range(3))


def tagged(result, signal):
    return [d for d in result.decisions if signal in d.evidence]


class GuideTests(unittest.TestCase):
    def test_linked_instructions_in_an_established_guide(self):
        for a, body, b in (
            ("Map every station", "in the survey and give each a number.",
             "Check the height of the instrument above the ground."),
            ("Her istasyonu işaretleyin", "ve notlarınıza her biri için bir numara yazın.",
             "Ölçüm aletinin yerden yüksekliğini aynı gün tekrar kontrol edin."),
        ):
            instruction = f'<li><a href="/map">{a}</a> {body} <a href="/height">{b}</a></li>'
            source = OPENING + CREDIT * 2 + GUIDE.replace("</ul>", instruction + "</ul>", 1)
            with self.subTest(step=a):
                result = select(source)
                matches = [d for d in tagged(result, "guide_section") if d.reasons == ("linked_item",)]
                self.assertEqual([d.kept_text for d in matches], [" ".join((a, body, b))])
                markdown = filter_markdown(f"<main>{source}</main>").markdown
                self.assertIn(" ".join((a, body, b)), markdown)
                self.assertNotIn("/height", markdown)
                self.assertIn("Upper station 4", result.text)
                self.assertLess(result.text.index(b), result.text.index("Lower station 0"))
                self.assertNotIn("Field photograph", result.text)

    def test_unverified_actions_do_not_become_guide_instructions(self):
        item = ('<li><a href="/map">Mark each station</a> in the survey and give each a number. '
                '<a href="/level">Note the height of the instrument above the ground.</a></li>')
        guide = GUIDE.replace("</ul>", item + "</ul>", 1)
        source = OPENING + CREDIT * 2 + guide
        self.assertIn("Mark each station", select(source).text)
        for before, after in (
            ('href="/level"', 'rel="sponsored" href="/level"'), ('href="/map"', 'href="/level"'),
            ("<a ", '<a onclick="return false" '), ("<a ", '<a aria-disabled="true" '),
            ("Note the height", "Buy now and check the height"),
            ("Note the height", "İlgili haberler"), ("Note the height", "Hemen satın alın"),
            ("in the survey and give each a number.", "now."),
            ("each a number.", "each a number,"), ("each a number.", "each <code>a number</code>."),
            ('href="/map"', 'class="related-links" href="/map"'),
            ('href="/map"', 'role="button" href="/map"'), ("<ul>", '<ul class="ad">'),
        ):
            with self.subTest(change=after):
                self.assertNotIn("Mark each station", select(source.replace(before, after)).text)
        self.assertNotIn("Mark each station", select(OPENING + "<ul>" + item + "</ul>").text)
        self.assertNotIn("Mark each station", select(source.replace(section("Lower"), "")).text)

    def test_separated_sections_keep_numbers_and_negation_in_order(self):
        for region in ("main", "article"):
            with self.subTest(region=region):
                r = select(QUESTION + CREDIT + OPENING + GUIDE + CARDS, region)
                self.assertTrue(r.text.startswith("How can we reproduce"))
                self.assertEqual(r.text.count("do not round"), 10)
                self.assertLess(r.text.index("Upper station 4"), r.text.index("Lower station 0"))
                self.assertIn("Lower station 4", r.text)
                self.assertNotIn("Field photograph", r.text)
                self.assertNotIn("Regional dispatch", r.text)
                # In a main container the sibling sections already join the main span.
                self.assertEqual(len(tagged(r, "guide_section")), 12 if region == "article" else 0)

    def test_two_linked_breaks_do_not_promote_buttons_or_a_table(self):
        prompt = "<li>Sign up for a free trial before the next field visit.</li>"
        guide = GUIDE.replace("</ul>", prompt + "</ul>", 1)
        rows = '<table><tr><td>Prices</td><td>Special offers</td></tr></table>'
        r = select(OPENING + CREDIT * 2 + guide + rows)
        self.assertIn("Lower station 4", r.text)
        self.assertNotIn("free trial", r.text)
        self.assertNotIn("Prices", r.text)
        self.assertTrue(all(d.block.kind in {"list", "heading"} for d in tagged(r, "guide_section")))

    def test_distinct_sibling_headings_and_sentence_lists_are_required(self):
        first = section("First")
        for tail in (
            first, first * 2, first + section("Next", 2), first + section("Next").replace("h2", "h3"),
            first + "<div>" + section("Next") + "</div>",
            first + "<p>A separate story</p>" + section("Next"),
            first + "<table><tr><td>Category</td></tr></table>" + section("Next"),
            first + section("Next").replace("<li>", '<li><a href="/x">').replace("</li>", "</a></li>"),
            first + section("Next").replace(".</li>", "</li>"),
            first + section("Next").replace("station 4", "station 3").replace("station 2", "station 1"),
        ):
            with self.subTest(tail=tail[-96:]):
                self.assertFalse(tagged(select(OPENING + tail), "guide_section"))

    def test_other_owners_controls_and_contact_fields_do_not_supply_evidence(self):
        for extra in (
            "<aside>" + GUIDE + "</aside>",
            "<article>" + GUIDE + "</article>",
            GUIDE.replace("<ul>", '<ul role="menu">'),
            GUIDE.replace("<ul>", "<menu>").replace("</ul>", "</menu>"),
            GUIDE.replace("Upper station 1", "field@example.org"),
        ):
            for mask in (False, True):
                with self.subTest(extra=extra[:120], mask=mask):
                    r = select(OPENING + extra, mask_contacts=mask)
                    self.assertFalse(tagged(r, "guide_section"))
                    if mask:
                        self.assertNotIn("field@example.org", r.text)

    def test_opening_question_needs_the_same_outline(self):
        for head in ("<h2>Subscribe to the newsletter for the latest updates?</h2>",
                     QUESTION.replace("h2", "h3"), QUESTION.replace("?", "."),
                     QUESTION.replace("<h2>", '<h2><a href="/x">').replace("</h2>", "</a></h2>")):
            with self.subTest(head=head):
                r = select(head + CREDIT + OPENING + GUIDE)
                self.assertNotIn("guide_section", r.decisions[0].evidence)
                self.assertIn("Lower station 4", r.text)


class PreviewTests(unittest.TestCase):
    def test_closed_cards_are_reviewable_and_do_not_leak_destinations(self):
        for tag in ("figure", "div"):
            with self.subTest(tag=tag):
                cards = "".join(card(i, tag) for i in range(3))
                r = select(OPENING + cards + "<footer>Contact</footer>")
                held = tagged(r, "story_cards")
                self.assertEqual(len(held), 6)
                self.assertTrue(all(d.action == "review" for d in held))
                self.assertEqual([d.reasons for d in held[1::2]], [("article_preview",)] * 3)
                self.assertIn("Regional dispatch 2", held[-1].block.text)
                self.assertEqual(r.text, select(OPENING).text)
                self.assertNotIn("/news/", repr(r.decisions))

    def test_card_directory_and_isolated_summaries_are_not_classified(self):
        for body in (
            CARDS, OPENING + card(1) + card(2), OPENING + card(0) * 3,
            OPENING + CARDS + "<p>One last note for the next survey.</p>",
            OPENING + CARDS.replace("card-content", "exhibit"),
            OPENING + CARDS.replace("/news/2", "/news/1#topic"),
            OPENING + CARDS.replace("Weather report 2", "Weather report 1"),
            OPENING + CARDS.replace("Regional dispatch 2", "Regional dispatch 1"),
            OPENING + CARDS.replace("dispatch 1", "dispatch field@example.org"),
        ):
            with self.subTest(body=body[-64:]):
                self.assertFalse(tagged(select(body, mask_contacts=False), "story_cards"))

    def test_ambiguous_link_or_incomplete_card_prevents_classification(self):
        for change in (
            'href="#local"', 'href="/news/0" download', 'href="/news/0" rel="sponsored"',
            'href="/news/0" onclick="play()"', 'href="/news/0" hidden',
            'href="/news/0" role="button"', 'href="mailto:field@example.org"',
        ):
            with self.subTest(change=change):
                cards = CARDS.replace('href="/news/0"', change)
                self.assertFalse(tagged(select(OPENING + cards), "story_cards"))
        for change in ("", "<figcaption>Scale in meters</figcaption></figure>",
                       "<p>Extra evidence</p></figure>", "<button>Open</button></figure>"):
            with self.subTest(change=change):
                cards = CARDS.rsplit("</figure>", 1)[0] + change
                self.assertFalse(tagged(select(OPENING + cards), "story_cards"))

    def test_policy_isolation_and_comparison(self):
        # In a main container the sibling sections join the span, so guide recovery is shown in an article.
        html = "<article>" + OPENING + GUIDE + CARDS + "</article>"
        opts = (dict(mode="baseline"), {}, dict(article_body=True))
        for kw, sample in zip(opts, comparison_decisions(html, "html"), strict=True):
            with self.subTest(kw=kw):
                r = filter_document(html, input_format="html", **kw)
                self.assertEqual(sample, r.decisions)
                self.assertEqual(bool(tagged(r, "guide_section")), bool(kw.get("article_body")))
                self.assertEqual(bool(tagged(r, "story_cards")), bool(kw.get("article_body")))
