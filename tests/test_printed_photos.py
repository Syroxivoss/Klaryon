"""Printed credits in alt descriptions must agree with visible captions."""

import unittest

from klaryon import filter_document


START = (
    "<p>The crew visited the western shore on Friday to count the nesting birds before the morning tide came in.</p>"
    "<p>Several volunteers walked along the coast and counted each of the nests before returning to the field station.</p>"
)
TR_START = (
    "<p>Araştırmacılar sabah kıyıdaki kum tepelerini dolaşarak kuşların yuvalarını tek tek saymaya başladılar.</p>"
    "<p>Gönüllüler yağmur dinince batıdaki tüm kıyıyı tarayarak yumurtaların bulunduğu yerleri haritaya işledi.</p>"
)
PRINT = "PHOTO BY MARTA GREEN Volunteers carry 2 baskets of supplies along the river at dawn."
SIGNED = "FOTOĞRAF: ESİN KAYA Araştırma ekibi sabah saatlerinde kıyıya ulaşırken kuşların yuvalarını kontrol ediyor."


def photo(text, alt=None, role="", contents=None):
    original = alt if alt is not None else text
    body = contents if contents is not None else text
    return (f'<div><a href="#large"><img alt="{original}" {role}>'
            f'<noscript><img alt="{original}"></noscript></a><p>{body}</p></div>')


def read(page, mode=True):
    return filter_document(page, input_format="html", article_body=mode)


def captions(page, mode=True):
    return [d for d in read(page, mode).decisions if "article_caption" in d.reasons]


class PrintedPhotoTests(unittest.TestCase):
    def test_caption_is_reviewed_once(self):
        for intro, label in ((START, PRINT), (TR_START, SIGNED),
                             (START, PRINT.replace("PHOTO BY MARTA GREEN", "SUBMITTED PHOTO")),
                             (TR_START, SIGNED.replace("FOTOĞRAF: ESİN KAYA", "GÖNDERİLEN FOTOĞRAF"))):
            with self.subTest(label=label):
                page = f"<article>{intro}{photo(label)}</article>"
                self.assertEqual([d.action for d in captions(page)], ["review"])
                self.assertNotIn(label, read(page).text)
                self.assertFalse(captions(page, False))

    def test_matching_alt_and_body_are_required(self):
        for markup in (photo(PRINT, alt="Another picture"), photo(PRINT, role='role="presentation"'),
                       photo(PRINT, contents=f'<a href="#story">{PRINT}</a>'),
                       photo(PRINT, contents=PRINT.replace("carry", "<code>carry</code>")),
                       photo(PRINT).replace("</a>", "</a><img alt='Another picture'>")):
            with self.subTest(markup=markup):
                self.assertFalse(captions(f"<article>{START}{markup}</article>"))
        self.assertFalse(captions(f"<article>{START}</article><article>{photo(PRINT)}</article>"))
        self.assertFalse(captions(f"<article>{photo(PRINT)}</article>"))

    def test_protect_facts_and_ordinary_sentences(self):
        for text in (PRINT.replace("2 baskets", "20 kg"), PRINT.replace("2 baskets", "$3"),
                     PRINT.replace("carry", "do not carry"), PRINT.replace("2 baskets", "2 or 3 or 4 baskets"),
                     PRINT + " The trip lasted three days.", SIGNED.replace("kontrol ediyor", "orada değil"),
                     SIGNED.split("KAYA ")[1], PRINT.replace("PHOTO BY MARTA GREEN", "An eyewitness said"),
                     PRINT.replace("PHOTO BY MARTA GREEN", "PHOTO BY MARTA")):
            with self.subTest(text=text):
                page = f"<article>{START}{photo(text)}</article>"
                self.assertFalse(captions(page))
                self.assertIn(text, read(page).text)
