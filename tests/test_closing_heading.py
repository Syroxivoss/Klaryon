"""Keep section headings with a body, and separate labels for absent links or credits."""
import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


LEAD = (
    "<p>Every sample from the stream was taken upstream of the road to avoid contamination.</p>"
    "<p>The water was visibly clearer after three days of lighter rainfall in the valley.</p>"
)
LINKS = "".join(f'<li><a href="/ref/{i}">Report {i}</a></li>' for i in range(4))
DIRECTORY = "<ul>" + LINKS + "</ul>"
FULL = "<p>The source collection was moved to a permanent location within the regional archive.</p>"


def page(title, tail, area="article", lead=LEAD):
    return f"<{area}>{lead}<h2>{title}</h2>{tail}</{area}>"


def examined(source, **kwargs):
    return filter_document(source, input_format="html", article_body=True, **kwargs)


def labels(result):
    return [d.block.text for d in result.decisions if d.reasons == ("orphan_heading",)]


class ClosingHeadingTests(unittest.TestCase):
    def test_link_directories_need_three_distinct_items(self):
        for name in ["Sources", "Water quality guides", "Kaynakça", "Fuentes", "Références"]:
            source = page(name, DIRECTORY)
            result = examined(source)
            self.assertEqual(labels(result), [name])
            self.assertNotIn(name, result.text)
            self.assertEqual(result.decisions, comparison_decisions(source, "html")[2])
            self.assertFalse(labels(filter_document(source, input_format="html")))
            self.assertFalse(labels(examined(page(name, DIRECTORY.replace("Report 2", "Report 1")
                                                 .replace("Report 3", "Report 1")))))

    def test_review_the_heading_above_excluded_story_titles(self):
        for title, items in (
            ("You Might Also Like", ["Rain in the valley", "The cost of flooding", "A map of the reservoir"]),
            ("İlgili Haberler", ["Nehirde su seviyesi düştü", "Kıyıdaki yerleşim yerleri", "Kasabada bahar geldi"]),
            ("Bunları da beğenebilirsiniz", ["İlkbaharda kuş göçü", "Göl çevresinde gözlemler", "Yeni yürüyüş rotası"]),
        ):
            links = "".join(f'<h3 class="entry-title"><a href="/item/{i}">{key}</a></h3>'
                            for i, key in enumerate(items))
            with self.subTest(title=title):
                source = page(title, links)
                out = examined(source)
                self.assertEqual(labels(out), [title])
                self.assertNotIn(title, out.text)
                self.assertNotIn(("orphan_heading",), [d.reasons for d in comparison_decisions(source, "html")[1]])

    def test_preserve_ordinary_sections_and_ambiguous_story_labels(self):
        titles = ["Ducks on the lake", "A spring survey", "Notes from winter"]
        links = "".join(f'<h3><a href="/item/{i}">{key}</a></h3>' for i, key in enumerate(titles))
        for source in (
            page("You Might Also Like", links + FULL),
            page("İlgili Haberler", links.replace(titles[1], titles[2].upper())),
            page("You Might Also Like", links.replace("</a></h3>", "</a> plus our notes</h3>", 1)),
            page("Related articles", links.replace(titles[2], "Times at staff@example.org")),
            page("Guide to the lake", links),
            page("İlgili haberler", f"<article>{links}</article>"),
        ):
            with self.subTest(source=source):
                self.assertFalse(labels(examined(source)))

    def test_preserve_heading_before_prose_or_a_separate_article(self):
        for tail in [FULL + DIRECTORY, DIRECTORY + FULL, f"<article>{DIRECTORY}</article>",
                     f"<aside>{DIRECTORY}</aside>", "<ul>" + LINKS + "<li>One real record</li></ul>"]:
            result = examined(page("Sources", tail))
            self.assertFalse(labels(result))
            self.assertIn("Sources", result.text)
        self.assertFalse(labels(examined(page("Sources", DIRECTORY, lead=FULL))))

    def test_numbers_negation_and_statements_survive(self):
        for name in ["Sources for 2023", "No sources", "Not all sources", "No hay fuentes",
                     "Neden hiç kaynak yok", "Sources?", "Temperatures fell", "Stations without data"]:
            result = examined(page(name, DIRECTORY))
            self.assertFalse(labels(result))
            self.assertIn(name, result.text)

    def test_credits_need_a_matching_structure(self):
        authors = "<footer><p>Riley Hill</p><p>Field editor</p></footer>"
        photos = "<p>Photographs: Riley Hill</p><p>Design: Dana Lane</p>"
        for name, tail in [("About the author", authors), ("Fotoğraf kaynakları", photos)]:
            self.assertEqual(labels(examined(page(name, tail))), [name])
            self.assertFalse(labels(examined(page(name, FULL + tail))))

    def test_linked_access_and_sign_up_controls(self):
        urls = '<p><a href="/a">https://example.org/a https://example.org/b</a></p>'
        signup = '<p><a href="/signup">Sign up for our next edition</a></p>'
        self.assertEqual(labels(examined(page("How to listen", urls))), ["How to listen"])
        self.assertEqual(labels(examined(page("Popular on Field Notes", signup))), ["Popular on Field Notes"])
        self.assertFalse(labels(examined(page("How to listen", signup))))
        self.assertFalse(labels(examined(page("How to listen", urls.replace("https://example.org/a ", "")))))
