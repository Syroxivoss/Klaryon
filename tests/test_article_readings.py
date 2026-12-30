"""Titled articles sometimes open or close with several useful references."""

from dataclasses import replace
import unittest

from klaryon import filter_document
from klaryon.html import extract_html


TITLE = "<h1>Coastal engineering</h1>"
LEAD = ('<p>Our report uses the <a href="/bay">regional atlas of coastal settlements</a> '
        'to explain the pattern first described in the '
        '<a href="/tide">historical survey of tidal movement across the islands</a>.</p>')
ONE = "<p>Early surveyors camped on a rocky island and mapped the bay over several months.</p>"
TWO = "<p>Their records describe the effects of a major storm on the roads along the shore.</p>"
LABEL = "<p>Further reading:</p>"
ITEMS = (
    '<li>See the original <a href="/archives">harbor survey</a></li>',
    '<li>Study the <a href="/map">route map</a> of the trip</li>',
    '<li>Read the published <a href="/notes">field journal</a></li>',
    '<li>Explore the online <a href="/coast">coastal atlas</a></li>',
)


def source(lead=LEAD, body=ONE + TWO, ending="", tag="article"):
    return f"<{tag}><div>{TITLE}{lead}{body}{ending}</div></{tag}>"


def readings(label=LABEL, items=ITEMS, tag="ul"):
    return f"{label}<{tag}>{''.join(items)}</{tag}>"


def tagged(html, reason="linked_lead", **options):
    result = filter_document(html, input_format="html", article_body=True, **options)
    return [d.kept_text for d in result.decisions if d.reasons == (reason,)]


class ArticleReadingTests(unittest.TestCase):
    def test_single_sentence_lead_can_carry_two_references(self):
        for kind in ("article", "main"):
            for lead in (LEAD, LEAD.replace("coastal", "<em>coastal</em>"),
                         LEAD.replace("tide", "current#chapter")):
                doc = source(lead=lead, tag=kind)
                plain = extract_html(doc)
                blocks = extract_html(doc, article_body=True)
                self.assertEqual([replace(b, article=None) for b in blocks], plain)
                self.assertEqual(tagged(doc), [plain[1].text])
                self.assertEqual(tagged(doc, mode="english"), [plain[1].text])
                self.assertNotIn(plain[1].text, filter_document(doc, input_format="html").text)
                self.assertNotIn("/bay", repr(blocks[1].article))

    def test_lead_rejects_prompts_repeated_targets_and_weak_context(self):
        for lead in (
            LEAD.replace("/tide", "/bay#section"), LEAD.replace("/bay", "#top"),
            LEAD.replace("href=", "download href=", 1), LEAD.replace("/bay", "mailto:reader@example.org"),
            LEAD.replace("href=", 'rel="sponsored" href=', 1),
            LEAD.replace("<p>", '<p class="newsletter">'), LEAD.replace("Our report", "Subscribe now"),
            LEAD.replace("Our report", "Buy this"), LEAD.replace("Our report", "Free trial"),
            LEAD.replace("the pattern", "<q>the pattern</q>"), LEAD.replace("uses", "ends. Uses"),
            LEAD.replace("Our report uses the ", ""), LEAD.replace("</a>.", ".</a>"),
            LEAD.replace("the pattern first described in the ", ""),
            LEAD.replace("pattern", "post@bay.example"), LEAD.replace("uses", "<button>uses</button>"),
        ):
            with self.subTest(lead=lead):
                self.assertEqual(tagged(source(lead=lead), mask_contacts=False), [])
        for doc in (
            source(body=ONE), source(body=ONE * 2), source().replace(TITLE, ""),
            source().replace(TITLE, TITLE * 2), source(tag="aside"), source(tag="div"),
            source(body="<h2>Notes</h2>" + ONE + TWO), source(lead=ONE + LEAD),
            source(body=ONE + "</div></article><article><div>" + TWO),
        ):
            self.assertEqual(tagged(doc), [])

    def test_only_the_reading_list_survives_the_boundary(self):
        footer = '<p>Subscribe today:</p><ul><li>Join our <a href="/club">book club</a></li></ul>'
        for tag in ("main", "article"):
            for kind in ("ul", "ol"):
                for name in ("Ek okumalar:", "Further reading:", "Para saber más:"):
                    group = readings(f"<p>{name}</p>", tag=kind)
                    for body in (ONE + TWO, ONE + TWO.replace("shore.", "shore:")
                                 + "<ul><li>Roads</li><li>Bridges</li></ul>"):
                        doc = source(tag=tag, body=body, ending=group + footer)
                        self.assertEqual(tagged(doc, "reading_list"), [b.text for b in extract_html(group)])
                        clean = filter_document(doc, input_format="html", article_body=True).text
                        self.assertNotIn("book club", clean)
                        self.assertNotIn("Subscribe", clean)
                        self.assertNotIn("/archives", repr(extract_html(doc, article_body=True)))

    def test_decline_the_whole_group_for_an_ineligible_entry(self):
        full = readings()
        for group in (
            readings("<p>Related articles:</p>"), readings("<p>Further reading</p>"),
            readings(items=ITEMS[:2]), readings(items=ITEMS * 2),
            full.replace("/coast", "/archives#archive"), full.replace("/coast", "#advert"),
            full.replace("coastal atlas", "sale"), full.replace('href="/coast"', 'download href="/coast"'),
            full.replace(ITEMS[0], ITEMS[1].replace("/map", "/alt")),
            full.replace('href="/coast"', 'role="button" href="/coast"'),
            full.replace("<ul>", '<ul role="menu">'), full.replace("<ul>", '<ul class="ad-banner">'),
            full.replace("Study the", "Follow our"), full.replace("See the", "Buy the"),
            full.replace("field journal", "<code>field journal</code>"),
            full.replace("field journal", "monthly newsletter"), full.replace("Read the", "a@b.example the"),
            full.replace("Read the", "Join our"), full.replace("Read the", "Üye olun"),
            full.replace(ITEMS[1], "<li>Short notice</li>"),
            full.replace(ITEMS[-1], "<li>Unlinked closing item</li>"),
            full.replace("</ul>", "<li>More items</li></ul>"),
            full.replace(ITEMS[1], "</ul><ul>" + ITEMS[1]),
            full.replace("<ul>", "<div><ul>") + "</div>",
        ):
            with self.subTest(group=group):
                self.assertEqual(tagged(source(ending=group), "reading_list", mask_contacts=False), [])
        for html in (source(ending=full).replace(TITLE, ""), source(body=ONE, ending=full),
                     source(ending="<p>Sidebar</p>" + full), source(ending=full, tag="div"),
                     source(ending=full + TWO.replace("Their", "His"))):
            self.assertEqual(tagged(html, "reading_list"), [])
