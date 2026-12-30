"""A stray CDATA marker that nothing closes must not hide the page."""

import unittest

from klaryon import filter_document

PARAGRAPHS = [
    "Which of these two graphics cards gives better performance for the price at high resolution?",
    "The newer card is faster in most games, but the older one costs much less right now.",
    "Bu iki ekran kartından hangisi yüksek çözünürlükte fiyatına göre daha iyi performans veriyor?",
]


def page(marker):
    body = "".join(f"<p>{p}</p>" for p in PARAGRAPHS)
    return f"<html><body>{marker}<div class='page'><article>{body}</article></div></body></html>"


class UnclosedCdataTest(unittest.TestCase):
    def test_page_after_an_unclosed_marker_is_read(self):
        for article_body in (False, True):
            text = filter_document(page("<![CDATA["), input_format="html", article_body=article_body).text
            for paragraph in PARAGRAPHS:
                self.assertIn(paragraph, text)

    def test_closed_sections_are_unchanged(self):
        source = page("<![CDATA[ stray note ]]>")
        text = filter_document(source, input_format="html", article_body=True).text
        self.assertNotIn("stray note", text)
        for paragraph in PARAGRAPHS:
            self.assertIn(paragraph, text)


if __name__ == "__main__":
    unittest.main()
