"""Separate repeated recommendations and reconnect conclusions after code listings."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


FIRST = (
    "<p>Before we began the survey the engineers spent three weeks "
    "measuring water levels along the southern shore.</p>"
    "<p>Our instruments gave very similar results "
    "to those recorded by the local harbour authority on previous visits.</p>"
)
NEXT = (
    "<p>We then moved the same equipment to the mouth of a "
    "river where the fluctuations had been particularly high.</p>"
    "<p>The following calculation converts the raw measurements into millimetres "
    "and applies the offset recorded at noon.</p>"
)
LISTING = "<pre>def corrected(samples, offset):\n    return [mm * 1000 + offset for mm in samples]</pre>"
CONTROL = "<div>Read more</div>"
LABEL = "<h3>What we measured</h3>"
CLOSE = (
    "<p>The water <a href='/daily'>level did not rise by more than 12 millimetres on any day</a>, "
    "including the two weeks after the weather station was moved.</p>"
)
CAPTION = LABEL + CLOSE


def preview(n, metadata=False, label="Related"):
    data = ""
    if metadata:
        data = f'<div>Posts {n}</div><p>By <a href="/bio">Morgan Walker</a></p>'
    return (
        f'<div><p>{label}</p><h4><a href="/location-{n}">An unusual bridge in district {n}</a></h4>'
        f"<p>Our correspondent in district {n} explains how the old bridge was saved "
        f"from demolition.</p>{data}</div>"
    )


def category(n):
    return (
        f'<div><h3><a href="/report-{n}">A guide to station {n}</a></h3>'
        '<div>Posted under <a href="/nature">Nature</a></div>'
        f"<p>Read the full story from our local reporter at station {n} "
        "to learn how the area was transformed.</p></div>"
    )


def dated(n, duration=True):
    elapsed = f"<p>{n} min read</p>" if duration else ""
    return (
        f'<div><p>03/{n:02d}/25</p>{elapsed}<p><a href="/place-{n}">Directions to station {n}</a></p>'
        f"<p>Follow this path to find a good view of the old harbour from platform {n}.</p>"
        "<p>Maps and directions</p></div>"
    )


TOPIC = "<h2>Related resources</h2>"
FOOT = '<h3>Tags</h3><p><a href="/coast">Shoreline and coast</a></p>'
SUGGESTIONS = "<h2>Suggested articles</h2>"
CATEGORIES = TOPIC + "".join(category(i) for i in range(1, 4)) + FOOT
CARDS = SUGGESTIONS + dated(1) + dated(2) + dated(3, False)
SAMPLE = FIRST + NEXT + LISTING + CONTROL + CAPTION


def read(body, wrapper="article", **options):
    return filter_document(f"<{wrapper}>{body}</{wrapper}>", input_format="html", article_body=True, **options)


def suggested(result):
    return [d for d in result.decisions if "story_recommendations" in d.evidence]


def conclusion(result):
    return [d for d in result.decisions if "after_code_listing" in d.evidence]


class CodeConclusionTests(unittest.TestCase):
    def test_conclusion_after_local_toggle_retains_measurement_and_negation(self):
        for parent in ("main", "article"):
            for label in ("Read more", "Devamını oku", "Lire la suite", "Leer más"):
                with self.subTest(parent=parent, label=label):
                    result = read(SAMPLE.replace("Read more", label), parent)
                    self.assertEqual([d.block.kind for d in conclusion(result)], ["heading", "paragraph"])
                    self.assertIn("level did not rise by more than 12 millimetres", result.text)
                    self.assertIn("return [mm * 1000 + offset for mm in samples]", result.text)
                    self.assertNotIn(label, result.text)

    def test_prior_paragraphs_and_last_paragraph_share_a_parent(self):
        for source in (LISTING + CONTROL + CAPTION, SAMPLE.replace(CAPTION, "<div>" + CAPTION + "</div>"),
                       SAMPLE.replace(NEXT, "<div>" + NEXT + "</div>"),
                       SAMPLE.replace(CAPTION, "<aside>" + CAPTION + "</aside>"),
                       SAMPLE.replace(CLOSE, "<article>" + CLOSE + "</article>")):
            self.assertFalse(conclusion(read(source)))

    def test_another_heading_link_invitation_or_contact_is_not_a_conclusion(self):
        for replacement in ("Subscribe to our newsletter", "Recommended articles", "team@example.org",
                            '<a href="/next">Further reading here</a>'):
            self.assertFalse(conclusion(read(SAMPLE.replace("What we measured", replacement), mask_contacts=False)))
        for text in ("Click here to buy now", "team@example.org", "Contact us for a free trial"):
            self.assertFalse(conclusion(read(SAMPLE.replace("including", text))))

    def test_require_code_a_local_control_and_a_real_following_paragraph(self):
        for change in (LISTING + LISTING, "<pre>one</pre>", "<p>Example</p>"):
            self.assertFalse(conclusion(read(SAMPLE.replace(LISTING, change))))
        for change in ('<a href="/next">Read more</a>', "<div>Explore now</div>", CONTROL + CONTROL):
            self.assertFalse(conclusion(read(SAMPLE.replace(CONTROL, change))))
        for change in ("<p>Late information.</p>", '<p><a href="/new">Visit the next destination.</a></p>'):
            self.assertFalse(conclusion(read(SAMPLE.replace(CLOSE, change))))


class RecommendedPreviewTests(unittest.TestCase):
    def test_repeated_previews_are_available_in_review(self):
        for metadata in (False, True):
            for label in ("Related", "İlgili yazı", "Read next"):
                markup = FIRST + preview(1, metadata, label) + NEXT + preview(2, metadata, label)
                result = read(markup)
                self.assertEqual(result.text, read(FIRST + NEXT).text)
                held = suggested(result)
                excerpts = [d for d in result.decisions if "correspondent" in d.block.text]
                self.assertEqual(len(excerpts), 2)
                self.assertTrue(all(d.action == "review" for d in excerpts))
                self.assertIn(excerpts[0], held)
                self.assertTrue(all(d.action == "review" and d.reasons == ("related_links",) for d in held))
                self.assertNotIn("Posts 1", result.text)

    def test_isolated_heading_or_tightly_packed_directory_cannot_confirm_itself(self):
        for source in (FIRST + NEXT + preview(1), FIRST + NEXT + preview(1) + preview(2),
                       FIRST + preview(1) + preview(2) + NEXT, preview(1) + preview(2) + preview(3),
                       preview(1) + FIRST + NEXT + preview(2), FIRST + preview(1) + NEXT + preview(1)):
            self.assertFalse(suggested(read(source)))

    def test_headings_in_the_body_and_citation_titles_stay_independent(self):
        series = FIRST + preview(1) + NEXT + preview(2)
        direct = series.replace("<div>", "").replace("</div>", "")
        cited = series.replace("An unusual bridge", "Measurements, DOI")
        for body in (direct, cited):
            result = read(body)
            self.assertFalse(suggested(result))
            self.assertIn("Our correspondent", result.text)

    def test_independent_evidence_is_required_for_each_preview(self):
        left, right = preview(1), preview(2)
        for broken in (right.replace("Related", "Field measurements"),
                       right.replace("bridge in district 2", "bridge in district 1"),
                       right.replace("correspondent in district 2", "correspondent in district 1"),
                       right.replace("Our correspondent", "Our team@example.org"),
                       right.replace("Our correspondent", "Our <code>site</code> correspondent"),
                       right.replace("Our correspondent", "See [1] in the DOI of our paper"),
                       right.replace('<h4>', '<h4 id="x">').replace('href="/location-2"', 'href="#x"')):
            self.assertFalse(suggested(read(FIRST + left + NEXT + broken, mask_contacts=False)))

    def test_dates_reading_times_and_category_lines_support_different_formats(self):
        for cards in (CARDS, CATEGORIES, CATEGORIES.replace("Related resources", "İlgili yazılar"),
                      CARDS.replace("03/01/25", "2025-03-01").replace("min read", "dk okuma")):
            source = FIRST + NEXT + cards + "<footer>Local navigation</footer>"
            result = read(source)
            self.assertEqual(result.text, read(FIRST + NEXT).text)
            self.assertGreaterEqual(len(suggested(result)), 4)
            self.assertIn("station 2", " ".join(d.block.text for d in result.decisions if d.action != "keep"))

    def test_ambiguous_dates_and_damaged_labels_do_not_support_cards(self):
        for bad in (CARDS.replace("03/01/25", "30/30/25"), CARDS.replace("03/01/25", "02/29/25"),
                    CARDS.replace("min read", "days total"), CARDS.replace("min read", "min left", 1),
                    CARDS.replace("Maps and directions", "The map did not change.", 1),
                    CARDS.replace("Suggested articles", "Annual results"),
                    CARDS.replace("station 2", "station 3"), CARDS + "<p>An editorial note follows.</p>"):
            self.assertFalse(suggested(read(FIRST + NEXT + bad)))

    def test_citations_independent_prose_and_partial_series_remain_untouched(self):
        for bad in (CATEGORIES.replace("Posted under", "Further tests", 1),
                    CATEGORIES.replace("station 2", "doi:10.1234/example"),
                    CATEGORIES.replace("local reporter", "local team@example.org", 1),
                    CATEGORIES.replace("our local reporter", "our <code>local</code> reporter", 1),
                    CATEGORIES.replace("Related resources", "Bibliography"),
                    CATEGORIES.replace(category(2), ""), CATEGORIES + NEXT):
            self.assertFalse(suggested(read(FIRST + NEXT + bad, mask_contacts=False)))
        self.assertFalse(suggested(read(CATEGORIES)))
        self.assertFalse(suggested(read(FIRST + CARDS)))

    def test_shared_html_reader_and_default_filter_do_not_cross_policies(self):
        for body in (SAMPLE, FIRST + NEXT + CATEGORIES, FIRST + NEXT + CARDS,
                     FIRST + preview(1) + NEXT + preview(2)):
            source = f"<article>{body}</article>"
            baseline, general, article = comparison_decisions(source, "html")
            self.assertEqual(article, read(body).decisions)
            for mode, expected in (("baseline", baseline), ("combined", general)):
                result = filter_document(source, input_format="html", mode=mode)
                self.assertEqual(result.decisions, expected)
                self.assertFalse(suggested(result) or conclusion(result))
