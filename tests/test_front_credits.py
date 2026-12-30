"""Treat only corroborated opening media and date fields as secondary material."""

import unittest

from klaryon import filter_document


LEAD = "<p>The team compared the old harbour records with several accounts from people who had worked there during the winter.</p>"
END = "<p>Five years later the new measurements established that the original map had been surprisingly accurate.</p>"


def page(label, *, date="June 8, 2023", caption="", end=END):
    return (
        '<article><h1>A map of the old harbour</h1>'
        f'<p class="byline">By <a href="/name">Casey Green | {date}</a></p>'
        f'{caption}<p>{label}</p>{LEAD}{end}</article>'
    )


def read(source):
    return filter_document(source, input_format="html", article_body=True)

CAPTION = '<div class="image-caption">A view of the river entrance and the old harbour taken before sunrise from the small boat at the southern end of town.</div>'


class FrontCreditTests(unittest.TestCase):
    def test_linked_publication_details_support_separate_video_credit(self):
        for title in ("Video by River Media.", "Görüntü: Deniz Yıldız.", "Fotoğraf: Ece Kaya."):
            source = page(title)
            with self.subTest(label=title):
                out = read(source)
                self.assertEqual(out.decisions[2].reasons, ("article_caption",))
                self.assertNotIn(title, out.text)
                self.assertIn("map had been surprisingly accurate", out.text)
                self.assertIn(title, filter_document(source, input_format="html").text)

    def test_validate_date_and_exact_visible_share_label_after_caption(self):
        for text in ('June 8, 2023 <a href="/share">Share link</a>',
                     '8 Haziran 2023 <a href="/paylas">Paylaş</a>',
                     '19 Mayıs 2024 <a href="/link">Linki paylaş</a>'):
            with self.subTest(date=text):
                source = page(text, caption=CAPTION)
                if ">Paylaş<" in text:
                    self.assertNotEqual(read(source).decisions[3].reasons, ("article_metadata",))
                else:
                    self.assertEqual(read(source).decisions[3].reasons, ("article_metadata",))
                    self.assertNotEqual(read(page(text)).decisions[2].reasons, ("article_metadata",))

    def test_ambiguous_cases_and_reported_speech_survive(self):
        credit = "Video by River Media."
        for source in (
            page(credit, date="February 30, 2024"), page(credit, date="today"), page(credit, end=""),
            page(credit, end=LEAD), page(credit).replace('class="byline"', ""),
            page(credit).replace("By <a", "Information <a"),
            page("Video by River Media shows the progress on the eastern section."),
            page("Video by River Media 2023."), page("Görüntü: Su Yok"),
            page("Video by Not Published."), page("Video by <code>River Media</code>"),
            page("June 8, 2023 Share link", caption=CAPTION),
            page('June 31, 2023 <a href="/share">Share link</a>', caption=CAPTION),
        ):
            with self.subTest(source=source):
                self.assertNotIn(read(source).decisions[-3].reasons, {("article_metadata",), ("article_caption",)})
    def test_already_excluded_fields_are_never_revived(self):
        for source in (page("Görüntü: Deniz Yıldız"), page("Fotoğraf: Ece Kaya"),
                       page('2024-05-19 <a href="/link">Linki paylaş</a>', caption=CAPTION)):
            with self.subTest(source=source):
                self.assertFalse(read(source).decisions[-3].kept_text)
