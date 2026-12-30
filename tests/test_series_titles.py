"""Repeated chapter titles need independent support in the same article."""

import unittest

from klaryon import filter_document
from klaryon.markdown import extract_markdown


INTRO = (
    "<h1>A walk through the orchard</h1>"
    "<p>The field guide describes what to look for in early summer and how to identify healthy fruit trees.</p>"
)
EN = (
    ("Part 1: Inspecting the orchard",
     "The first step in our field survey is to check how much sunlight the trees receive in the morning."),
    ("Part 2: Measuring the leaves",
     "Our volunteers record the typical size and shape of the new leaves when the flowering season is over."),
    ("Part 3: Following the fruit",
     "After a few more weeks have passed, each tree is photographed from the ground to follow its progress."),
)
TR = (
    ("Bölüm 1: Kıyı boyunca yürüyüş",
     "Güneş doğmadan önce ekibin ilk görevi sahildeki yuvaların yerini belirlemek ve kıyı boyunca yürümektir."),
    ("Bölüm 2: Arazi notlarının kaydı",
     "Araştırmacılar defterlerine ayrı ayrı not ettikleri bilgileri daha sonra ortak bir tabloda topluyorlar."),
    ("Bölüm 3: Haritaların yeniden çizilmesi",
     "Her bir yuvanın konumunu kontrol eden ekip bölgenin ayrıntılı haritasını güncel bilgilerle yeniden çizdi."),
)


def story(parts=EN):
    groups = "".join(f"<h1>{title}</h1><p>{body}</p>" for title, body in parts)
    return f"<article>{INTRO}{groups}</article>"


def titles(page):
    r = filter_document(page, input_format="html", article_body=True)
    return [d.kept_text for d in r.decisions if d.reasons == ("numbered_heading",)]


class SeriesHeadingTests(unittest.TestCase):
    def test_preserve_each_named_step_with_its_body(self):
        for parts in (EN, TR):
            with self.subTest(lang=parts[0][0]):
                self.assertEqual(titles(story(parts)), [x[0] for x in parts])

    def test_markdown_preserves_heading_levels(self):
        lines = extract_markdown(story(), include_title=False).splitlines()
        self.assertEqual([x for x in lines if x.startswith("#")], ["# " + x[0] for x in EN])

    def test_require_unbroken_sequence_and_distinct_names(self):
        page = story()
        for bad in (story(EN[:2]), page.replace("Part 2", "Part 4"),
                    page.replace("Part 3", "Chapter 3"),
                    page.replace("Following the fruit", "Measuring the leaves"),
                    page.replace("Part 2", "Part II"), page.replace(EN[1][1], "More.")):
            with self.subTest(size=len(bad)):
                self.assertFalse(titles(bad))

    def test_no_cross_section_or_promotional_recovery(self):
        page = story()
        for bad in (page.replace(EN[1][0], f'<a href="#buy">{EN[1][0]}</a>'),
                    page.replace(EN[1][0], "Part 2: Buy these books"),
                    story(TR).replace(TR[0][0], "Bölüm 1: Hemen satın al"),
                    page.replace("<h1>Part 2", "</article><article><h1>Part 2"),
                    page.replace(EN[1][1], EN[0][1])):
            with self.subTest(size=len(bad)):
                self.assertFalse(titles(bad))
