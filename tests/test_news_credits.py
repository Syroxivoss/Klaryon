"""Short news fields need both matching structure and independent reporting."""

import unittest

from klaryon import filter_document, filter_markdown


HEAD = "<h2>How the river path changed</h2><p>Several districts along the river worked together to repair the walkway before winter arrived.</p>"
CREDIT = "Residents on the old bridge on November 17 during the first public walk of the season. | Archive staff"
BY = 'By <a href="/profile">Riley Morris</a>'
STAMP = "11/17/2024 02:15 PM EST"
REPORT = (
    "<p>The first inspection revealed several drainage problems along a short stretch of the path near the public library.</p>"
    "<p>Engineers plan to return in early spring to record the level of the river and examine the new timber supports.</p>"
)


def story(credit=CREDIT, author=BY, stamp=STAMP, report=REPORT):
    return (
        f'<main>{HEAD}<div><p class="article-meta__credit">{credit}</p>'
        f'<p class="article-meta__authors">{author}</p><p class="article-meta__timestamp">{stamp}</p>'
        f'</div><aside>Share this page</aside>{report}</main>'
    )


def read(html):
    return filter_document(html, input_format="html", article_body=True)


class NewsCredits(unittest.TestCase):
    def test_preserve_title_and_deck_and_avoid_altering_plain_policy(self):
        out = read(story())
        self.assertIn("How the river path changed", out.text)
        self.assertIn("Several districts", out.text)
        self.assertIn("Engineers plan", out.text)
        self.assertNotIn(CREDIT, out.text)
        self.assertNotIn(STAMP, out.text)
        self.assertNotIn("Riley", out.text)
        self.assertEqual(out.decisions[2].reasons, ("article_caption",))
        self.assertEqual(out.decisions[4].reasons, ("article_metadata",))
        self.assertIn(CREDIT, filter_document(story(), input_format="html").text)
        self.assertIn("## How the river path changed", filter_markdown(story()).markdown)

    def test_localized_dates_names_and_credits(self):
        heading = "Köprüdeki çalışmalar tamamlandı"
        credit = "Köprüden geçen ilk gönüllüler | Yerel arşiv"
        author = 'Yazan <a href="/yazar">Deniz Yılmaz</a>'
        source = (story(credit, author, "17.11.2024 14:15").replace("article-meta__", "haber-meta-")
                  .replace("credit", "fotoğraf").replace("authors", "yazar").replace("timestamp", "tarih")
                  .replace("How the river path changed", heading))
        out = read(source)
        self.assertIn(heading, out.text)
        self.assertNotIn(credit, out.text)
        self.assertNotIn("14:15", out.text)
        self.assertNotIn("Deniz", out.text)

    def test_protect_important_text_next_to_real_metadata(self):
        for text in (
            "The footbridge reaches 12 m above the river bank. | Survey team",
            "A reading of 7.3 was recorded late in the afternoon. | Survey team",
            "The proposed changes did not affect the path leading to the library. | Local archive",
            "Ekipler kasım ayından beri bu alanda herhangi bir çalışma yapmıyor | Yerel arşiv",
            "The city has restored access to the path across the entire northern bank.",
        ):
            with self.subTest(text=text):
                self.assertIn(text, read(story(text)).text)

    def test_incomplete_or_ambiguous_evidence(self):
        for html in (
            story(author="By the road at dawn"), story(author='By <a href="/">River 3</a>'),
            story(stamp="02/29/2023 18:35"), story(stamp="17/11/2024 25:00"),
            story(stamp="17/11/2024 18:15 PM"), story(stamp=STAMP + " and the investigation continued"),
            story().replace("article-meta__credit", "credit"),
            story().replace("article-meta__authors", "footer-author"),
            story().replace("article-meta__timestamp", "timer"),
            story().replace(REPORT, REPORT.split("</p>")[0] + "</p>"),
            story().replace(REPORT, "</main><main>" + REPORT),
        ):
            with self.subTest(html=html):
                self.assertNotEqual(read(html).decisions[2].reasons, ("article_caption",))
