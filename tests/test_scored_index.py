"""Structural checks for rating indexes followed by detailed sections."""
from __future__ import annotations

import unittest

from klaryon import filter_document


def _page(*, turkish: bool = False, omit: int = -1, first: str = "", mark: str = "",
          series: bool = True, reorder: bool = False, wrap: str = "section", linked: bool = True) -> str:
    if turkish:
        names = ["Kuzey Gözlem İstasyonu", "Güney Ölçüm İstasyonu", "Doğu Araştırma İstasyonu"]
        scores = ["5 üzerinden 4,6 puan", "5 üzerinden 3,8 puan", "5 üzerinden 4,9 puan"]
        start = "Üç farklı istasyonu aynı ölçü aletleriyle her gün aynı saatte inceledik ve her birine aynı koşullarda puan verdik."
        detail = "sabah ve akşam ayrı ayrı ölçüm yaparak sıcaklık değişimini kaydeden istasyonlardan biridir."
        title = "Dönem karşılaştırması"
    else:
        names = ["Northern Mountain Station", "Southern Mountain Station", "Eastern Weather Station"]
        scores = ["4.6 out of 5 stars", "3.8 out of 5 stars", "4.9 out of 5 stars"]
        start = "We tested each station using the same set of measuring devices under matching conditions."
        detail = "records the temperature once in the morning and a second time before sunset on each visit."
        title = "Seasonal comparisons"
    if first:
        scores[0] = first
    if not series:
        names.pop()
    context = ("Dört mevsim boyunca her sabah aynı yöntemle çevredeki değişimleri ölçtük ve aylık raporlardaki eski değerlerle karşılaştırdık."
               if turkish else "We also recorded the change in humidity for each season and compared it with the local reports.")
    lines = [f"<article><h2>{title}</h2><p>{context}</p><p>{start}</p><{wrap} {mark}><ul>"]
    for i, name in enumerate(names):
        value = f"{name}: {scores[i]}"
        if linked:
            value = f'<a href="#s{i}">{name}</a>: {scores[i]}'
        else:
            value = f'<a href="#s{i}">{value}</a>'
        lines.append(f"<li>{value}</li>")
    lines.append(f"</ul></{wrap}>")
    if reorder:
        names.reverse()
    for i, name in enumerate(names):
        lines.append(f'<h3 id="s{i}">{name}</h3><p>{name if i != omit else title} {detail}</p>')
    return "".join(lines) + "</article>"


def _result(html: str):
    return filter_document(html, input_format="html", article_body=True)


class ScoredIndexTests(unittest.TestCase):
    def test_bilingual_scores_match_explanations_in_order(self):
        for turkish in (True, False):
            result = _result(_page(turkish=turkish))
            items = [d for d in result.decisions if d.block.kind == "list"]
            self.assertEqual(len(items), 3)
            self.assertTrue(all(d.action == "keep" for d in items))
            self.assertGreaterEqual(sum("scored_index" in d.reasons for d in items), 2)
            self.assertEqual(len({d.block.article.label_list for d in items}), 1)
            self.assertTrue(items[0].block.article.label_list)
            self.assertIn("4,9" if turkish else "4.9", result.text)
            self.assertIn("Dönem karşılaştırması" if turkish else "Seasonal comparisons", result.text)

    def test_inconsistent_or_unexplained_menu_items_do_not_qualify(self):
        for options in ({"first": "8 / 5"}, {"first": "2 / 10"}, {"first": "Save 25%"},
                        {"omit": 1}, {"reorder": True}, {"series": False}, {"linked": False}):
            with self.subTest(options=options):
                self.assertFalse(any("scored_index" in d.reasons for d in _result(_page(**options)).decisions))

    def test_no_recovery_in_controls_sponsored_and_related_boxes(self):
        for mark in ("ad", "ads", "ad-container", "sponsorlu", "reklam", "ilgili-haberler", "sponsored",
                     "related-news", "related-posts", "related-links", "advertorial"):
            for turkish in (False, True):
                with self.subTest(mark=mark, turkish=turkish):
                    r = _result(_page(mark=f'class="{mark}"', turkish=turkish))
                    self.assertFalse(any("scored_index" in d.reasons for d in r.decisions))
        for tag in ("nav", "aside", "form", "footer"):
            r = _result(_page(wrap=tag))
            self.assertFalse(any("scored_index" in d.reasons for d in r.decisions))

    def test_starts_with_a_single_inert_link_per_row(self):
        for attr in ('rel="sponsored"', 'onclick="run()"', 'role="button"', 'aria-disabled="true"'):
            with self.subTest(attr=attr):
                source = _page().replace("<a ", "<a " + attr + " ", 1)
                self.assertFalse(any("scored_index" in d.reasons for d in _result(source).decisions))
        source = _page().replace("</li><li>", "</li></ul><ul><li>", 1)
        self.assertFalse(any("scored_index" in d.reasons for d in _result(source).decisions))

    def test_subheadings_must_follow_a_consistent_pattern(self):
        source = _page().replace("</p><h3", "</p><h4>Technical details</h4><h3")
        self.assertTrue(any("scored_index" in d.reasons for d in _result(source).decisions))
        source = source.replace("Technical details", "Related news", 1)
        self.assertFalse(any("scored_index" in d.reasons for d in _result(source).decisions))

    def test_link_destination_does_not_choose_an_extractor(self):
        a = _page().replace('href="#', 'href="https://example.org/item#')
        b = a.replace("https://example.org/item#", "https://other.example.tr/detay#")
        self.assertEqual(_result(a), _result(b))
        self.assertTrue(any("scored_index" in d.reasons for d in _result(a).decisions))
