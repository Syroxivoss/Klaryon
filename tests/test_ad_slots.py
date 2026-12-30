"""Short ad labels belong to a single marked slot, not to arbitrary discussions."""

import unittest

from klaryon import filter_document


LEAD = "<p>The committee invited a group of local publishers to speak about the recent changes to public information campaigns.</p>"
END = "<p>The full results of the research will be presented at the university when the remaining interviews are complete.</p>"


def page(content, name="ad-slot", lead=LEAD, end=END):
    return f'<article>{lead}<section class="{name}">{content}</section>{end}</article>'


def read(source):
    return filter_document(source, input_format="html", article_body=True)


class AdvertisementSlots(unittest.TestCase):
    def test_lone_headings_and_labels_inside_confirmed_slots(self):
        for name, label in (("news__adv-row", "Advertising"), ("ad-slot", "Advert"),
                            ("haber-reklam-alani", "REKLAM"), ("ads_unit", "Reklam")):
            with self.subTest(name=name):
                html = page(f"<h2>{label}</h2>", name)
                out = read(html)
                self.assertEqual(out.text, read(page("")).text)
                self.assertEqual(out.decisions[1].reasons, ("article_widget",))
                self.assertIn(label, filter_document(html, input_format="html").text)
        out = read(page("<p>Advertising</p>"))
        self.assertNotIn("Advertising", out.text)

    def test_keep_articles_on_advertising_and_unrelated_headings(self):
        for name in ("advanced", "advice", "world-news", "reklamcılık"):
            self.assertIn("Advertising", read(page("<h2>Advertising</h2>", name)).text)
        for content in (
            "<h2>Advertising and ethics</h2>",
            "<h2>Advertising</h2><p>The effect of these changes on the public is worth a closer look.</p>",
            "<h2>Reklam değil</h2>", "<pre>Advertising</pre>", "<blockquote>Advertising</blockquote>",
            "<table><tr><td>Advertising</td></tr></table>",
        ):
            with self.subTest(content=content):
                out = read(page(content))
                self.assertFalse(any(d.reasons == ("article_widget",) for d in out.decisions))
                self.assertIn("Reklam" if "Reklam" in content else "Advertising", out.text)

    def test_incomplete_markup_insufficient_support_and_multiple_slots(self):
        for source in (page("<h2>Advertising</h2>", end=""), page("<h2>Advertising</h2>", end=LEAD),
                       page("<h2>Advertising</h2>").replace("</section>", "")):
            self.assertFalse(any(d.reasons == ("article_widget",) for d in read(source).decisions))
        many = (LEAD + '<div class="reklam"><h2>Reklam</h2></div>'
                + '<div class="ad-slot"><h3>Advertising</h3></div>' + END)
        self.assertEqual(read(f"<article>{many}</article>").text, read(page("")).text)
