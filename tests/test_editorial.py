"""Keep introductions distinct from sidebars and picture credits from ordinary prose."""

from dataclasses import replace
import unittest

from klaryon import filter_blocks, filter_document
from klaryon.html import extract_html


TITLE = "<h1>The northern railway</h1>"
FIRST = "<p>The new railway connects several towns in the valley to the mines in the north.</p>"
LAST = "<p>The early trains ran twice a day until workers opened a second track in the spring.</p>"
START = (
    "<p>Before the first railway was built, a coach left the old station by the river every morning. "
    "Over the following decades the opening of new rail routes changed the way that people and "
    "goods moved through the whole region.</p>"
)
MORE = ("<p>Earlier plans for a railway along the valley had been postponed because of a series "
        "of unusually harsh winters in the mountains.</p>")
INTRO = f'<aside class="story-intro"><h2>Introduction</h2>{START}</aside>'
PIC = '<figure><img src="/station" alt="The station"></figure>'
CAPTION = "<p>İlk tren. Fotoğraf: Eski şehir arşivi, CC BY-SA 4.0</p>"
CREDITS = ('<p>Map by <a href="/archive">the cartographer</a>, CC BY 4.0.</p>'
           '<p>Station, collage CC-BY-SA 4.0. Original by <a href="/design">the engineer</a>.</p>')


def page(intro="", body=FIRST + LAST, tail="", tag="main"):
    return f"<{tag}>{TITLE}{intro}{body}{tail}</{tag}>"


def select(source, **options):
    return filter_document(source, input_format="html", article_body=True, **options)


def tagged(source, reason="article_intro", **options):
    return [d.block.text for d in select(source, **options).decisions if d.reasons == (reason,)]


class EditorialTests(unittest.TestCase):
    def test_intro_is_kept_together_even_at_the_body_boundary(self):
        for tag in ("main", "article"):
            for extra in ("", MORE):
                for between in ("", "<h2>History</h2>",
                                "<figure><figcaption>One track</figcaption></figure><h2>Tracks</h2>"):
                    with self.subTest(tag=tag, extra=bool(extra), between=between):
                        intro = INTRO.replace(START, START + extra)
                        source = page(intro + between, tag=tag)
                        blocks = extract_html(source, article_body=True)
                        self.assertEqual([replace(b, article=None) for b in blocks], extract_html(source))
                        expected = [b.text for b in extract_html(intro)]
                        self.assertEqual(tagged(source), expected)
                        self.assertEqual(filter_blocks(blocks, web=True), select(source))
                        self.assertTrue(select(source).text.startswith("\n\n".join(expected)))
                        self.assertEqual(select(source, mode="english").text, select(source).text)
                        self.assertNotIn(expected[1], filter_document(source, input_format="html").text)

    def test_intro_labels_need_an_opening_position_and_ordinary_prose(self):
        for invalid in (
            INTRO.replace("story-intro", "sidebar-intro"), INTRO.replace("story-intro", "intro widget"),
            INTRO.replace("story-intro", "opening sidebar-menu"), INTRO.replace("story-intro", ""),
            INTRO.replace("aside ", 'aside role="complementary" '),
            INTRO.replace("aside ", 'aside id="right-sidebar" '), INTRO.replace("aside ", "aside hidden "),
            INTRO.replace("Introduction", "Related posts"), INTRO.replace("Introduction", ""),
            INTRO.replace("Introduction", '<a href="/news">Introduction</a>'),
            INTRO.replace("Before", "Subscribe"), INTRO.replace("Before", "<button>Before</button>"),
            INTRO.replace("Before", "<q>Before</q>"), INTRO.replace("Before", "a@rail.example"),
            INTRO.replace(START, FIRST), INTRO.replace(START, START + FIRST),
            INTRO.replace(START, START + MORE + MORE), INTRO.replace(START, START + "<ul><li>See</li></ul>"),
            INTRO + "<p>Advertisement</p>", INTRO + INTRO,
        ):
            with self.subTest(invalid=invalid[:100]):
                self.assertEqual(tagged(page(invalid)), [])
        self.assertEqual(tagged(page(INTRO.replace("Introduction", "GİRİŞ")))[0], "GİRİŞ")

    def test_intro_requires_a_single_title_and_independent_local_support(self):
        for source in (page(INTRO, FIRST), page(INTRO, FIRST * 2), page(INTRO, FIRST) + page(body=LAST),
                       page(body=FIRST + INTRO + LAST + MORE), page(tail=INTRO),
                       page(INTRO).replace(TITLE, ""), page(INTRO).replace(TITLE, TITLE * 2),
                       page(INTRO).replace(TITLE, '<h1><a href="/more">The train</a></h1>'),
                       page(INTRO).replace("main", "div"), page(INTRO).replace("main", "footer")):
            self.assertEqual(tagged(source), [])

    def test_credit_follows_one_picture_and_stays_in_review(self):
        for tag in ("main", "article"):
            for gap in ("", "\n <!-- pixel --> "):
                source = page(body=FIRST + PIC + gap + CAPTION + LAST, tag=tag)
                chosen = select(source)
                reviewed = [d for d in chosen.decisions if d.reasons == ("article_caption",)]
                self.assertEqual([d.action for d in reviewed], ["review"])
                self.assertEqual(reviewed[0].block.text, extract_html(CAPTION)[0].text)
                self.assertEqual(chosen.text, select(page(tag=tag)).text)

    def test_picture_needs_a_direct_close_same_parent_and_license(self):
        for pair in (
            PIC + "<p>Another paragraph.</p>" + CAPTION, PIC + "<hr>" + CAPTION,
            PIC + "<p></p>" + CAPTION, "<div>" + PIC + "</div>" + CAPTION,
            PIC.replace("<img", "<img hidden") + CAPTION, PIC.replace("<img", '<img role="none"') + CAPTION,
            PIC.replace("<img", "<img><img") + CAPTION, PIC.replace("<img", "<span><img") + CAPTION,
            PIC.replace("<img", "Platform<img") + CAPTION, PIC + CAPTION.replace("CC BY-SA 4.0", ""),
            PIC + CAPTION.replace("Fotoğraf:", ""), PIC + CAPTION.replace("arşivi", "<code>arşivi</code>"),
            PIC + CAPTION.replace("arşivi", "desk@rail.example"),
            PIC + CAPTION.replace("İlk tren.", "We describe an example of the word"),
            PIC + CAPTION.replace("4.0", "4.0 was later chosen for this report."),
        ):
            with self.subTest(pair=pair):
                self.assertEqual(tagged(page(body=FIRST + pair + LAST), "article_caption"), [])
        self.assertEqual(tagged(page(body=FIRST + PIC + CAPTION), "article_caption"), [])

    def test_linked_media_credits_need_a_titled_closing_group(self):
        for tag in ("main", "article"):
            source = page(tail=CREDITS, tag=tag)
            self.assertEqual(tagged(source, "article_credits"), [b.text for b in extract_html(CREDITS)])
            self.assertEqual(select(source).text, select(page(tag=tag)).text)
        for source in (
            page(tail=CREDITS).replace(TITLE, ""), page(tail=CREDITS + MORE),
            page(tail=CREDITS.split("</p>")[0] + "</p>"),
            page(tail=CREDITS.replace("CC BY 4.0", "the rail archive")),
            page(tail=CREDITS.replace("Map by", "We examined the map by")),
            page(tail=CREDITS.replace("Map by", "<q>Map</q> by")),
            page(tail=CREDITS.replace("href", "title")), page(tail=CREDITS.replace("Map", "a@rail.example")),
            page(body=FIRST, tail=CREDITS), page(body=FIRST + CREDITS + LAST + MORE),
        ):
            self.assertEqual(tagged(source, "article_credits"), [])
