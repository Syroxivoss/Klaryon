"""Checks for summaries separated from articles by a dated credit and links."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


TITLE = "<h1>A second survey of the freshwater marsh</h1>"
LEAD = (
    "Seasonal flooding did not prevent the northern reserve from opening its nesting shelters "
    "to returning swallows after the April survey."
)
OPEN = (
    "The northern reserve kept three shelters above the water throughout the spring and "
    "recorded the arrival of the first swallows before sunrise."
)
MORE = (
    "The university survey examined seasonal flooding in the western fields and "
    "compared nesting activity with earlier observations in the valley."
)
FINAL = (
    "Two additional observers returned in summer to count the birds feeding near the old "
    "sawmill and to repair a damaged observation post."
)
BODY = f"<p>{OPEN}</p><p>{MORE}</p><p>{FINAL}</p>"
NAME = '<p class="byline"><a href="/writer">Robin James</a></p>'
DATE = '<p class="byline">March 07, 2024 • 5 min read</p>'
COMBINED = '<p class="byline">By <a href="/writer">Robin James</a> on Mar 7, 2024 at 12:35</p>'
LINKS = "".join(f'<p><a href="/more/{i}">Weekly dispatch number {i}</a></p>' for i in range(6))
PHOTO = ("<figure><figcaption>The photographer recorded two distinct flocks in this view from "
         "the southern edge of the wetlands</figcaption></figure>")
LABEL = "<p>SHARE</p>"


def inside(lead=LEAD, *, credit=COMBINED, after=LINKS, body=BODY, attrs="", title=TITLE):
    return f"<article>{title}<p{attrs}>{lead}</p>{credit}{after}{body}</article>"


def outside(lead=LEAD, *, one=NAME + DATE, two=NAME + DATE, body=BODY, attrs=' class="story-description"'):
    head = f"{TITLE}{one}<p{attrs}>{lead}</p>"
    return f"{head}<main>{two}<article>{body}</article></main>"


def read(source, **kwargs):
    return filter_document(source, input_format="html", article_body=True, **kwargs)


def recovered(result):
    return [d.kept_text for d in result.decisions if d.reasons == ("standfirst",)]


class DatedSummaries(unittest.TestCase):
    def test_metadata_and_link_break_do_not_swallow_the_lead(self):
        for credit in (COMBINED, NAME + DATE, NAME + DATE.replace("March", "Mar"),
                       '<p class="byline">Yazan Filiz Çelik, 19 Mayıs 2024</p>'):
            with self.subTest(credit=credit):
                source = inside(credit=credit)
                out = read(source)
                self.assertEqual(recovered(out), [LEAD])
                self.assertEqual(out.text.splitlines()[0], LEAD)
                self.assertNotIn("Weekly dispatch", out.text)
                self.assertNotIn("2024", out.text)
                self.assertEqual(out.decisions, comparison_decisions(source, "html")[2])
                self.assertEqual(out.text, read(source, review_repeats=True).text)

    def test_same_linked_byline_and_date_in_two_regions(self):
        for mode in ("combined", "english"):
            for masking in (True, False):
                source = outside()
                out = read(source, mode=mode, mask_contacts=masking)
                self.assertEqual(recovered(out), [LEAD])
                self.assertIn("did not prevent", out.text)
                self.assertEqual([d.block.text for d in out.decisions].count("Robin James"), 2)
                self.assertNotIn("Robin James", out.text)
                self.assertTrue(all(x in out.text for x in (OPEN, MORE, FINAL)))

    def test_neither_similar_nor_missing_credits_are_enough(self):
        for source in (outside(two=NAME + DATE.replace("2024", "2023")),
                       outside(one=NAME.replace("Robin", "Dana") + DATE),
                       outside(two=NAME.replace("href=", "title=") + DATE),
                       outside(one=DATE + NAME), outside(two=NAME),
                       outside(attrs=""), outside(attrs=' class="ad story-description"'),
                       outside(two=NAME + DATE.replace("March", "Invalid"))):
            with self.subTest(document=source[:170]):
                self.assertFalse(recovered(read(source)))

    def test_both_writer_and_calendar_date_are_required(self):
        for credit in (NAME, DATE, NAME + DATE.replace("07", "35"), COMBINED.replace("Mar", "Mayhem"),
                       COMBINED.replace("Mar 7", "Feb 30"), COMBINED.replace("2024", "20240"),
                       NAME + '<p>2024</p>', NAME + DATE.replace("07", "17th"),
                       NAME + DATE.replace("min read", "free trial")):
            with self.subTest(credit=credit):
                self.assertFalse(recovered(read(inside(credit=credit))))

    def test_reject_unrelated_text_and_single_paragraph_support(self):
        other = "Survey staff from the city have now cleared the little path beside the village church."
        for example in (inside(lead=other), outside(lead=other), inside(body=f"<p>{OPEN}</p><p>{FINAL}</p>"),
                        inside(body=BODY + f"<p>{LEAD.upper()}</p>"),
                        outside(body=BODY + f"<p>{LEAD.replace('nesting', 'winter')}</p>")):
            with self.subTest(document=example[:170]):
                self.assertFalse(recovered(read(example)))

    def test_advertisements_and_unsafe_markup_do_not_supply_evidence(self):
        for make in (inside, outside):
            for word in ("subscriber only, subscribe to the reserve", "get started now at the reserve",
                         '<a href="/staff">reserve</a>', "<code>reserve</code>", "reserve for 60% off",
                         "reserve at editor@example.org", "<button>reserve</button>"):
                with self.subTest(make=make.__name__, word=word):
                    src = make(lead=LEAD.replace("reserve", word))
                    for masking in (True, False):
                        self.assertFalse(recovered(read(src, mask_contacts=masking)))

    def test_separate_a_share_label_only_immediately_after_a_photo_caption(self):
        for word in ("SHARE", "PAYLAŞ"):
            label = LABEL.replace("SHARE", word)
            source = inside(after=LINKS + PHOTO + label)
            result = read(source)
            self.assertEqual(recovered(result), [LEAD])
            self.assertNotIn(word, result.text)
            self.assertEqual([d.block.text for d in result.decisions if d.reasons == ("article_share",)],
                             [word])
        for label in ("<h2>SHARE</h2>", "<p>SHARE the northern shelter</p>", "<p>Share</p>",
                      "<p><code>SHARE</code></p>", '<p><a href="/shares">SHARE</a></p>'):
            result = read(inside(after=LINKS + PHOTO + label))
            self.assertNotIn(("article_share",), [d.reasons for d in result.decisions])
        self.assertNotIn(("article_share",), [d.reasons for d in read(inside(after=LINKS + LABEL)).decisions])

    def test_keep_existing_review_reasons_for_already_excluded_controls(self):
        short = "<figure><figcaption>Birds in the wetland</figcaption></figure>"
        result = read(inside(after=LINKS + short + LABEL))
        self.assertEqual(recovered(result), [LEAD])
        label, = (d for d in result.decisions if d.block.text == "SHARE")
        self.assertEqual(label.action, "review")
        self.assertEqual(label.reasons, ("detached_from_body",))

    def test_never_join_sibling_stories_or_insert_a_missing_summary(self):
        cases = [inside(after=LINKS + "<article><p>Another story from the reserve.</p></article>"),
                 inside(title=TITLE + TITLE), inside(lead=LEAD[:-1]), inside(attrs=' class="promo-banner"'),
                 inside(after=LINKS + '<p><code>f(32)</code></p>'),
                 inside(after=LINKS + '<p>Another independent essay is available here today.</p>')]
        for source in cases:
            with self.subTest(source=source[:100]):
                self.assertFalse(recovered(read(source)))

    def test_preserve_the_scope_of_the_article_option(self):
        for source in (inside(), outside()):
            for mode in ("baseline", "combined", "english"):
                self.assertFalse(recovered(filter_document(source, input_format="html", mode=mode)))
