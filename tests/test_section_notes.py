"""Validate local explanatory asides embedded between substantial paragraphs."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


INTRO = (
    "<p>We have collected measurements of rainfall and surface water at the same station each autumn.</p>"
    "<p>The water pressure at the northern station was steady during the storm, despite the surge upstream.</p>"
)
OUTRO = (
    "<p>After checking the pressure at the station, we used the readings to calculate the final flow rate.</p>"
    "<p>Thousands of other observations from the area helped confirm the timing of the autumn flooding.</p>"
)
TITLE = '<h3><a id="regional-note"></a><a href="#regional-note">A note on seasonal readings</a></h3>'
FIRST = (
    "<p>The pressure gauge at our station records the weight of water above a fixed point on the bed. "
    "One change to its position can affect the entire time series.</p>"
)
SECOND = (
    "<p>There is no need to discard the old series as long as a crew measures the offset and keeps "
    "the original observations available for later analysis.</p>"
)


def page(note=TITLE + FIRST + SECOND, *, intro=INTRO, after=OUTRO, attrs="", tag="article"):
    return f"<{tag}><section>{intro}<aside{attrs}>{note}</aside>{after}</section></{tag}>"


def read(source, **options):
    return filter_document(source, input_format="html", article_body=True, **options)


def selected(result):
    return [d for d in result.decisions if "section_note" in d.evidence]

class SectionNoteTests(unittest.TestCase):
    def test_confirmed_note_follows_the_previous_paragraph_in_order(self):
        for tag in ("main", "article"):
            source = page(tag=tag)
            r = read(source)
            note = selected(r)
            self.assertEqual(len(note), 3)
            self.assertEqual(note, list(r.decisions[2:5]))
            self.assertEqual([d.reasons[0] for d in note], ["structured", "prose", "prose"])
            self.assertTrue(all(d.block.region == "aside" and d.action == "keep" for d in note))
            self.assertIn("There is no need to discard", r.text)
            self.assertNotIn("regional-note", repr(r.decisions))
            self.assertEqual(r.decisions, comparison_decisions(source, "html")[2])
            self.assertFalse(selected(filter_document(source, input_format="html")))

    def test_link_can_point_to_the_heading_itself(self):
        title = '<h2 id="field"><a href="#field"><em>A note on water levels</em></a></h2>'
        r = read(page(title + FIRST + SECOND, attrs=' role="note"'))
        self.assertEqual(len(selected(r)), 3)
        self.assertEqual(selected(r)[0].kept_text, "A note on water levels")

    def test_a_separate_explanation_requires_a_nearby_named_target(self):
        for href in ("#other", "/elsewhere#regional-note", "https://example.org/#regional-note", ""):
            with self.subTest(href=href):
                self.assertFalse(selected(read(page().replace("#regional-note", href))))
        for title in (TITLE.replace('id="regional-note"', ""), TITLE.replace("note", "panel"),
                      TITLE.replace("A note on seasonal readings", "Our most popular stories"),
                      TITLE.replace("href=", "download href="), TITLE.replace("href=", 'onclick="run()" href=')):
            self.assertFalse(selected(read(page(title + FIRST + SECOND))))

    def test_advertising_comments_and_unrelated_boxes_are_excluded(self):
        for label in ("sponsored", "banner-ad", "comments", "feedback", "comment-thread", "newsletter",
                      "related", "guest-reviews", "social", "discussion", "commentlist", "promo"):
            with self.subTest(label=label):
                self.assertFalse(selected(read(page(attrs=f' class="{label}"'))))
        for attrs in (' hidden', ' role="navigation"', ' tabindex="0"', ' aria-hidden="true"', ' onclick="open()"'):
            self.assertFalse(selected(read(page(attrs=attrs))))

    def test_no_undoing_contact_protection_or_keeping_advertising(self):
        for word in ("subscribe to our newsletter", "write to crew@example.org", "<code>instruments</code>",
                     '<a href="/next">instruments</a>', "<button>GO</button>", "<span hidden>other</span>"):
            with self.subTest(word=word):
                source = page().replace("crew", word)
                for masking in (True, False):
                    self.assertFalse(selected(read(source, mask_contacts=masking)))

    def test_interrupted_or_mixed_content_is_not_reconnected(self):
        for source in (page(tag="div"), page(intro=""), page(after=""), page(TITLE + FIRST),
                       page(TITLE + FIRST + FIRST), page().replace("</aside>", ""),
                       page().replace("<aside>", "</section><section><aside>"),
                       page().replace("</aside>", "</aside></section><section>"),
                       page(TITLE + "<figure>" + FIRST + "</figure>" + SECOND),
                       page(TITLE + FIRST + "<h4>Another heading</h4>" + SECOND)):
            self.assertFalse(selected(read(source)))

    def test_matching_the_topic_on_only_one_side_is_insufficient(self):
        different = OUTRO.replace("pressure", "weather").replace("station", "office")
        self.assertFalse(selected(read(page(after=different))))
        different_intro = INTRO.replace("pressure", "weather").replace("station", "office")
        self.assertFalse(selected(read(page(intro=different_intro))))

    def test_copies_outside_the_note_do_not_return_even_with_minor_changes(self):
        for copy in (FIRST, FIRST.replace("fixed", "high"), FIRST.upper(), FIRST.replace("above", "above,")):
            with self.subTest(copy=copy[:70]):
                r = read(page(after=OUTRO + copy))
                self.assertFalse(selected(r))
                self.assertEqual(r.text.casefold().count("gauge"), 1)

    def test_sentence_review_still_applies_inside_recovered_notes(self):
        source = page().replace("time series.", "time series. They is ready.")
        r = read(source, mode="english")
        self.assertEqual(selected(r)[1].reasons, ("english_review",))
        self.assertIn("entire time series.", r.text)
        self.assertNotIn("They is ready.", r.text)
