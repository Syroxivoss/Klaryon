"""Separate author information and player controls from the article body."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


OPEN = "<p>The first boats arrived quietly on a cloudy morning at the new harbor on the coast.</p>"
SECOND = "<p>Several visitors stepped onto the pier and walked through the market to the main square.</p>"
THIRD = "<p>The local guide told them that the lighthouse was not open to visitors on Fridays.</p>"
STORY = OPEN + SECOND + THIRD
NAME = "Robin Taylor"
TITLE = "<h1>Summer on the coast</h1>"
INTRO = "<p>After a long winter without many visitors, the port is finally reopening its passenger terminal.</p>"
CARD = (
    "<p>Robin Taylor Staff Writer</p>"
    "<p>Robin is a writer covering local news and tourism for the daily newspaper in the city.</p>"
    "<p>Expertise Maritime history and railways</p><ul><li>The annual harbor festival</li></ul>"
    '<p><a href="/profile">See full bio</a></p>'
    "<p>Robin Taylor</p><p>June 22, 2024</p><p>5 min read</p>"
)
PROFILE = (
    '<h3>About the author</h3><p><a href="/writer">Robin Taylor</a></p><p>Senior reporter</p>'
    '<p>Robin Taylor joined the city desk in 2003 and has covered the coast since then. '
    'Contact the author at desk@example.org</p>'
)
GALLERY = (
    "<h2>Meet the volunteers at the weekend festival</h2>"
    "<p>This collection shows a selection of pictures from the celebration at the end of last season.</p>"
    "<p>Gallery Credit: River Team</p>"
    '<p>Source: <a href="/photos">Pictures from the weekend festival</a></p>'
    '<p>Filed Under: <a href="/list">Photographs of the harbor</a></p>'
)
PLAYER = (
    "<figure><figcaption>Listen to this story.</figcaption>"
    '<p>Enjoy more audio and podcasts on <a href="/phone">iOS or Android</a>.</p>'
    "<audio><p>Your browser does not support the &lt;audio&gt; element.</p></audio></figure>"
)


def check(source, **opts):
    return filter_document("<article>" + source + "</article>", input_format="html", article_body=True, **opts)


def tagged(result, reason):
    return [d for d in result.decisions if d.reasons == (reason,)]


class EditorialDetails(unittest.TestCase):
    def test_opening_profile_preserves_summary_and_body(self):
        src = TITLE + INTRO + CARD + STORY
        result = check(src)
        self.assertEqual(result.text, check(INTRO + STORY).text)
        self.assertEqual(len(tagged(result, "article_bio")), 4)
        self.assertEqual(len(tagged(result, "article_metadata")), 3)
        self.assertEqual(result.decisions, comparison_decisions("<article>" + src + "</article>", "html")[2])

    def test_profile_needs_corresponding_byline_and_details(self):
        for patch in (CARD.replace("Robin Taylor</p>", "Casey Lee</p>"),
                      CARD.replace("See full bio", "More pictures"), CARD.replace("2024", "last summer"),
                      CARD.replace("Expertise", "Chapter"), CARD.replace("5 min read", "First rule"),
                      CARD.replace("history", "<code>history</code>")):
            self.assertFalse(tagged(check(TITLE + INTRO + patch + STORY), "article_bio"))
        self.assertFalse(tagged(check(INTRO + CARD + STORY), "article_bio"))

    def test_linked_profile_after_the_story(self):
        result = check(STORY + PROFILE)
        self.assertEqual(result.text, check(STORY).text)
        self.assertEqual(tagged(result, "article_bio")[-1].masks, 1)
        self.assertNotIn("desk@example.org", repr(result))
        self.assertIn("[EMAIL]", result.decisions[-1].block.text)
        self.assertEqual(check(STORY + PROFILE, mask_contacts=False).text, result.text)
        for other in (PROFILE.replace("Taylor joined", "King joined"),
                      PROFILE.replace("Senior reporter", "Chief engineer"),
                      PROFILE.replace("the author</h3>", "the project</h3>")):
            self.assertIn("2003", check(STORY + other).text)

    def test_declared_author_with_matching_credit(self):
        credit = '<p class="byline">By Robin Taylor</p>'
        bio = ("<h2>About the author</h2><p>Robin Taylor is a reporter for the city newspaper "
               "covering the main islands and their ports.</p>")
        self.assertEqual(len(tagged(check(TITLE + credit + STORY + bio), "article_bio")), 2)
        self.assertIn("is a reporter", check(TITLE + STORY + bio).text)
        self.assertIn("is a reporter", check(TITLE + credit + STORY + bio.replace("Robin", "Casey")).text)

    def test_gallery_requires_its_own_credit_source_and_tags(self):
        self.assertEqual(check(STORY + GALLERY).text, check(STORY).text)
        for part in (GALLERY.replace("Gallery Credit", "Overview"),
                     GALLERY.replace("Source:", "Find:"),
                     GALLERY.replace("Filed Under", "Read More"),
                     GALLERY.replace("collection", "<code>collection</code>")):
            self.assertIn("volunteers", check(STORY + part).text)

    def test_control_text_does_not_override_prose_or_headings(self):
        for literal in ("Copy link", "Play video content", "View all 25 images", "Story continues"):
            result = check(OPEN + f"<p><button>{literal}</button></p>" + SECOND + THIRD)
            self.assertEqual(result.text, check(STORY).text)
            self.assertEqual(len(tagged(result, "article_widget")), 1)
            self.assertIn(literal, check(OPEN + f"<h2>{literal}</h2>" + SECOND + THIRD).text)
        self.assertIn("Water quality", check(OPEN + "<h2><button>Water quality</button></h2>" + SECOND).text)

    def test_closing_separator_requires_a_reporting_credit(self):
        tail = "<h2>___</h2><p>Smith reported from the island.</p><h2>___</h2>"
        self.assertEqual(len(tagged(check(STORY + tail), "orphan_heading")), 1)
        self.assertIn("Smith reported", check(STORY + tail).text)
        self.assertFalse(tagged(check(STORY + tail.replace("reported", "returned")), "orphan_heading"))
        self.assertFalse(tagged(check(STORY + tail.removesuffix("<h2>___</h2>")), "orphan_heading"))

    def test_empty_profile_label_needs_a_matching_name(self):
        credit = ('<h2>About the writer</h2><div class="author-box">'
                  '<p><a href="/author">Robin Taylor</a></p>'
                  '<p>Robin Taylor is a local journalist covering the harbor for the city newspaper.</p></div>')
        self.assertTrue(tagged(check(STORY + credit), "orphan_heading"))
        self.assertFalse(tagged(check(STORY + credit.replace("Taylor is", "River is")), "orphan_heading"))

    def test_bookmark_needs_a_title_or_byline(self):
        button = "<p><button>Save</button></p>"
        self.assertEqual(len(tagged(check(TITLE + INTRO + button + STORY), "article_widget")), 1)
        self.assertFalse(tagged(check(STORY + button + INTRO), "article_widget"))
        self.assertFalse(tagged(check(TITLE + INTRO + "<p>Save</p>" + STORY), "article_widget"))

    def test_copy_action_requires_code_beside_it(self):
        button = "<p><button>Kopyala</button></p>"
        program = "<pre>sample = [1, 2, 3]\nprint(sum(sample))</pre>"
        result = check(OPEN + button + program + SECOND + THIRD)
        self.assertNotIn("Kopyala", result.text)
        self.assertIn("print(sum(sample))", result.text)
        self.assertIn("Kopyala", check(OPEN + button + SECOND + THIRD).text)

    def test_audio_fallback_needs_a_matching_figure(self):
        body = OPEN + PLAYER + SECOND + THIRD
        article = check(body)
        self.assertEqual(article.text, check(STORY).text)
        self.assertEqual(len(tagged(article, "article_widget")), 2)
        for source in (body.replace("Listen to this story.", "Browser availability"),
                       body.replace("audio and podcasts", "technical details"),
                       body.replace("browser", "<code>browser</code>")):
            self.assertFalse(tagged(check(source), "article_widget"))
