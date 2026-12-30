"""Repeated author credits can support a closing profile without removing article prose."""
import unittest

from klaryon import filter_document


TITLE = "How much water reaches the community gardens?"
NAME = "Avery Morgan"
ROLE = "Editor"
A = (
    "The community gardens fill their barrels from the roofs of the storage sheds. "
    "After every storm, a volunteer measures the depth of the water and collects the readings in a notebook."
)
B = (
    "At the beginning of spring the club installed a line of rain gauges beside the main footpath. "
    "They recorded eight dry days in a row before the first storm arrived."
)
C = (
    "The largest garden has 21 beds and four tall fruit trees along its western edge. "
    "The volunteers do not count the neighbouring orchard when they report the total area."
)
PROSE = f"<p>{A}</p><p>{B}</p><p>{C}</p>"
EARLY = (
    "Avery Morgan has 15 years of experience writing about local government. "
    "She began her career at a small weekly newspaper and later took a position at the city desk. "
    "She holds a degree in journalism from the regional university."
)
LATE = (
    "By Avery Morgan Avery Morgan is a journalist with 15 years of experience writing about local government. "
    "She began her career at a small weekly newspaper and later took a position at the city desk. "
    "She holds a degree in journalism from the regional university."
)
INTRO = (
    "Avery is a writer with over 15 years of experience following local government. "
    "She has not only covered community gardens but has also edited a weekly column on housing."
)
BACKGROUND = (
    "Beginning her career as a journalist in a small town, she worked at two regional newspapers. "
    "She later joined the newsroom as an editor on the environment desk."
)


def bio_html(*, credit=NAME, opening=EARLY, ending=LATE, label="Full bio", second="Full bio",
             title=TITLE, body=PROSE, extra=""):
    return (f'<h1>{title}</h1><div class="byline">'
            f'<p>By {credit} Updated May 8, 2024</p><p><a href="/writer">{label}</a></p>'
            f'<p>{opening}</p></div><article>{body}<p><a href="/writer">{second}</a></p>'
            f'<p>{ending}</p>{extra}</article>')


def profile_html(*, title=TITLE, credit="Avery Morgan Editor", role=ROLE, name=NAME,
                 intro=INTRO, last=BACKGROUND, body=PROSE, bridge="", after=""):
    return (f'<main><h1>{title}</h1><p><a href="/team">{credit}</a></p>{body}{bridge}'
            f'<h3>{NAME} {role}</h3><h3><a href="/author">{NAME}</a> {role}</h3>'
            f'<section><p>{intro}</p><p>{last}</p></section>'
            f'<p><a href="/articles">View all posts by {name}</a></p>{after}</main>')


def extract(source, **options):
    return filter_document(source, input_format="html", article_body=True, **options)


def profiles(result):
    return [d.block.text for d in result.decisions if d.reasons == ("article_bio",)]


class ConfirmedProfiles(unittest.TestCase):
    def test_preserve_the_complete_report_and_both_original_biographies(self):
        for mode in ("combined", "english"):
            for repeat in (False, True):
                result = extract(bio_html(), mode=mode, review_repeats=repeat)
                self.assertEqual(profiles(result), [LATE])
                self.assertEqual(result.text, "\n\n".join((A, B, C)))
                self.assertEqual(result.decisions[3].block.text, EARLY)
                self.assertEqual(result.decisions[3].action, "review")
                self.assertEqual(result.decisions[-1].action, "review")
                self.assertEqual(result.decisions[-1].evidence, ())

    def test_preserve_changed_qualifications_and_numbers(self):
        for last in (LATE.replace("15", "16"), LATE.replace("15 years", "15 months"),
                     LATE.replace("began", "did not begin"), LATE + " Correction: The job changed.",
                     LATE + " The reporter owns shares in the firm.", LATE + " She said it was late.",
                     LATE + " This was paid for by the union.", LATE + " She reported on the vote."):
            with self.subTest(last=last):
                self.assertFalse(profiles(extract(bio_html(ending=last))))

    def test_a_name_alone_cannot_identify_a_writer(self):
        for settings in (dict(title="An interview with Avery Morgan at the garden"),
                         dict(credit="Avery James"), dict(label="References"), dict(second="Next story"),
                         dict(opening=EARLY.replace(NAME, "Alex Miller")), dict(opening=A),
                         dict(ending=LATE.replace("By Avery Morgan ", "By Another Writer ")),
                         dict(ending="By Avery Morgan Avery Morgan is a writer with 15 years "
                                     "of experience in freight transport who wrote a long study of the city.")):
            with self.subTest(settings=settings):
                self.assertFalse(profiles(extract(bio_html(**settings))))

    def test_series_of_links_before_a_final_writer_card(self):
        links = "".join(f'<li><a href="/{i}">More on route number {i}</a></li>' for i in range(5))
        bridge = f"<h2>Related news</h2><ul>{links}</ul>"
        for gap in ("", bridge):
            with self.subTest(bridge=bool(gap)):
                result = extract(profile_html(bridge=gap))
                self.assertEqual(profiles(result), ["Avery Morgan Editor", INTRO, BACKGROUND])
                self.assertTrue(all(d.action == "review" for d in result.decisions
                                    if d.reasons == ("article_bio",)))
                for part in (A, B, C):
                    self.assertIn(part, result.text)
                self.assertNotIn(BACKGROUND, result.text)

    def test_keep_other_negations_and_contrasting_clauses(self):
        for intro in (INTRO.replace("not only", "not"), INTRO.replace("but has also", "and has"),
                      INTRO.replace("but has also", "but has also not"),
                      INTRO.replace("covered", "covered no"),
                      INTRO + " She never agreed.", INTRO + " She does not own the farm.",
                      INTRO + " She has 17 gardens."):
            with self.subTest(intro=intro):
                result = extract(profile_html(intro=intro))
                self.assertFalse(profiles(result))
                self.assertIn(intro, result.text)

    def test_require_matching_credit_title_and_archive(self):
        for options in (dict(credit="Avery Morgan Reporter"), dict(name="Avery James"),
                        dict(title="What Avery Morgan did next"), dict(credit=""),
                        dict(role="Engineer"), dict(last=B), dict(intro=A),
                        dict(last=BACKGROUND + " She gave a clarification about the survey."),
                        dict(after=f"<p>{A} A further study will be published soon.</p>")):
            with self.subTest(options=options):
                self.assertFalse(profiles(extract(profile_html(**options))))
        for source in (
            profile_html().replace("View all posts by", "An interview with"),
            profile_html().replace(f"<h3>{NAME} {ROLE}</h3>", ""),
            profile_html().replace('href="/author">Avery Morgan</a> Editor',
                                   'href="/author">Avery</a> Morgan Editor'),
            profile_html().replace(f"<p>{BACKGROUND}", f"</section><section><p>{BACKGROUND}"),
        ):
            self.assertFalse(profiles(extract(source)))

    def test_protect_code_contacts_and_quotations(self):
        for ending in (" Contact person@example.org.", " <code>score = 15</code>.",
                       " She wrote “the orchard was closed”.", " There is no evidence for the claim."):
            for enabled in (True, False):
                with self.subTest(extra=ending, mask=enabled):
                    self.assertFalse(profiles(extract(bio_html(ending=LATE + ending), mask_contacts=enabled)))
                    self.assertFalse(profiles(extract(profile_html(last=BACKGROUND + ending),
                                                      mask_contacts=enabled)))

    def test_article_only_and_enough_text_to_support_it(self):
        for html, tail in ((profile_html(), BACKGROUND), (bio_html(), LATE)):
            for mode in ("combined", "english", "baseline"):
                result = filter_document(html, input_format="html", mode=mode)
                self.assertFalse(profiles(result))
                self.assertIn(tail, result.text)
            self.assertFalse(profiles(extract(html.replace(f"<p>{B}</p>", ""))))
