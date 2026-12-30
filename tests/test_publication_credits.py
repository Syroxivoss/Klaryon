"""Keep signed acknowledgments and confirmed author profiles available in review."""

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
CREW = "Photography: Jules Shale. Styling: Kai Birch. Set design: Nila Park/River Studio. Production: Moss & Co."
REPORT = "—By Jules Shale. City News reporter Kai Birch in Lake City contributed to this report."
PROFILE = (
    "Nila Park is a Research Director with extensive field experience in the region. "
    "Her work focuses on river systems and the impact of local rainfall."
)
HEADING = '<header><h1>Harbour measurements</h1><p><a href="/bio">Nila Park</a></p></header>'
NAME = '<p><a href="/bio">Nila Park</a></p><p>Research Director</p>'
ABOUT = (
    "<h3>Written by Nila Park</h3>"
    "<p>Nila Park is a science writer who has covered river life for a variety of publications "
    "and helped establish a local newsletter about conservation.</p>"
)
RELATED = (
    '<h3>Read more:</h3><ul><li><a href="/east">Another visit to the eastern shore</a></li>'
    '<li><a href="/west">Field work on the western side</a></li></ul>'
)
FOOTER = "<footer>See the rest of the local archive</footer>"


def article(note, *, body=FIRST + NEXT, after=FOOTER):
    return f"<article>{body}<p>{note}</p></article>{after}"


def read(page, **options):
    return filter_document(page, input_format="html", article_body=True, **options)


def credits(result):
    return [d for d in result.decisions if d.reasons == ("article_credits",)]


def bios(result):
    return [d for d in result.decisions if d.reasons == ("article_bio",)]


class PublicationCreditTests(unittest.TestCase):
    def test_production_roles_and_agency_dispatch_remain_intact(self):
        for text in (CREW, CREW.upper(), REPORT, REPORT.replace("Shale.", "Shale Riverside, N.D."),
                     "Fotoğraf: Ece Tuna. Işık: Nehir Ovalı. Yapım: Kıyı Stüdyo.",
                     "FOTOĞRAF: Ece Tuna. IŞIK: Nehir Ovalı. YAPIM: Kıyı Stüdyo."):
            with self.subTest(text=text):
                page = article(text)
                result = read(page)
                note, = credits(result)
                self.assertEqual((note.action, note.block.text), ("review", text))
                self.assertIn("publisher_notice", note.evidence)
                self.assertNotIn(text, result.text)
                self.assertIn("into millimetres", result.text)
                self.assertEqual(result.decisions, comparison_decisions(page, "html")[2])
                self.assertIn(text, filter_document(page, input_format="html").text)

    def test_missing_exit_an_example_or_insufficient_reporting_keeps_the_credit(self):
        for source in (article(CREW, after=""), article(CREW, body="<p>Short.</p>"),
                       article(CREW, body=FIRST + NEXT + "<p>The following text appeared on the screen:</p>"),
                       article(REPORT, after="<p>Further reporting continued in another area of the state.</p>")):
            self.assertFalse(credits(read(source)))

    def test_uncertain_fields_are_protected(self):
        for text in ("Photography: Jules Shale. Styling: Kai Birch.", CREW.replace("Production", "Photography"),
                     CREW.replace("Production", "Correction"), CREW.replace("Jules", "Jules 2025"),
                     CREW.replace("Jules Shale", "No Change"), CREW.replace("Jules Shale", "Correction"),
                     CREW.replace("Jules", "<code>Jules</code>"),
                     CREW.replace("Jules Shale", "team@example.org"), CREW + " A final update followed.",
                     REPORT.replace("Kai Birch", "Jules Shale"), REPORT.replace("By", "According to"),
                     REPORT.replace("Shale.", "Shale Riverside, N.D.").replace("Kai Birch", "Jules Shale"),
                     REPORT.replace("report.", "report. The value has since changed."),
                     REPORT.replace("contributed", "did not contribute")):
            with self.subTest(text=text):
                self.assertFalse(credits(read(article(text), mask_contacts=False)))

    def test_body_content_with_a_similar_sentence_is_not_a_credit(self):
        for note in (CREW, REPORT):
            result = read(f"<article>{FIRST}<p>{note}</p>{NEXT}</article>{FOOTER}")
            self.assertIn(note, result.text)
            self.assertFalse(credits(result))

    def test_quoted_and_literal_credits_are_protected(self):
        for item in (f"“{CREW}”", f"<code>{REPORT}</code>", f"<a href='/profile'>{REPORT}</a>"):
            self.assertFalse(credits(read(article(item))))


class NamedProfileTests(unittest.TestCase):
    def test_labeled_role_matches_both_the_opening_name_and_the_profile(self):
        page = f"<article>{HEADING}{FIRST}{NEXT}{NAME}<p>{PROFILE}</p></article>"
        result = read(page)
        self.assertEqual([d.block.text for d in bios(result)], ["Research Director", PROFILE])
        self.assertTrue(all(d.action == "review" for d in bios(result)))
        self.assertEqual(result.decisions, comparison_decisions(page, "html")[2])

    def test_names_roles_and_the_opening_credit_are_all_required(self):
        for header, tail in ((HEADING.replace("Nila", "Jules"), NAME), ("", NAME),
                             (HEADING, NAME.replace("Director", "Editor")),
                             (HEADING, NAME.replace("Nila", "Jules"))):
            source = f"<article>{header}{FIRST}{NEXT}{tail}<p>{PROFILE}</p></article>"
            self.assertFalse(bios(read(source)))

    def test_separate_byline_with_a_following_list(self):
        page = f"<div>{FIRST}{NEXT}{ABOUT}{RELATED}</div>"
        result = read(page)
        self.assertEqual(len(bios(result)), 2)
        self.assertEqual(bios(result)[0].block.text, "Written by Nila Park")
        self.assertNotIn("Nila Park", result.text)
        self.assertIn("noon.", result.text)

    def test_unverified_reading_list_cannot_replace_the_full_name(self):
        for tail in ("", RELATED.replace("Read more:", "Appendix"),
                     RELATED.replace("Field work on the western side", "Another visit to the eastern shore"),
                     "<aside>" + RELATED + "</aside>"):
            page = f"<div>{FIRST}{NEXT}{ABOUT}{tail}</div>"
            self.assertFalse(bios(read(page)))
        self.assertFalse(bios(read(FIRST + NEXT + ABOUT.replace("Nila", "Jules", 1) + RELATED)))

    def test_do_not_classify_corrections_numbers_or_negation_as_biographies(self):
        for ending in ("Correction: The date was wrong.", "An update was published.",
                       "She owns shares in the company.", "Conflict of interest: She owns the business.",
                       "“Timing matters,” she said.", "A revised statement has been issued.",
                       "The data were measured in 2018.", "The readings have not changed.",
                       "The author can be reached at team@example.org."):
            page = FIRST + NEXT + ABOUT.replace("</p>", " " + ending + "</p>") + RELATED
            result = read(page, mask_contacts=False)
            self.assertNotIn("article_bio", {d.reasons[0] for d in result.decisions})
            self.assertIn(ending, result.text)
