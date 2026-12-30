"""Summary recovery across a separate group of sidebar controls."""
from __future__ import annotations

import unittest

from klaryon import filter_document


def _story(*, turkish=False, before="", button=True, copies=False, other=False,
           label="", split=False, linked=False, long_gap=False):
    if turkish:
        title = "Kuzey Gözlem İstasyonu"
        intro = ("Kuzey Gözlem İstasyonu bu yıl ilk kez hem sabah hem de akşam aynı yöntemle ölçüm yaptı. "
                 "Bu sayede değişik mevsimlerde ve farklı sıcaklıklarda veri toplayan iki ekibin sonuçlarını "
                 "çok daha açık biçimde ve ortak bir ölçekte doğrudan karşılaştırabildik.")
        first = "Kuzey Gözlem İstasyonu kayıtlarını bu kez her gün aynı saatte iki defa kontrol ederek dosyaladık."
        second = "Kuzey Gözlem İstasyonu tarafından gönderilen ölçümlerden ilk beşini başka bir raporda bağımsız olarak inceledik."
        third = "Aynı dönemde güneyden gelen veriler ile bu istasyonun kayıtları arasında da önemli bir uyum vardı."
    else:
        title = "Northern Mountain Station"
        intro = ("Northern Mountain Station has enough independent measurements to compare the two approaches "
                 "in a wide range of weather conditions. We can now study the response of the devices over an "
                 "entire year with readings taken at regular intervals in both locations.")
        first = "Northern Mountain Station reported a significant change in the morning readings during the winter months."
        second = "Northern Mountain Station used the same reference instrument every evening to cross check the earlier results."
        third = "The additional readings from other sites show that the local measurements were consistent across all seasons."
    if copies:
        second = first
    if linked:
        intro = f'<a href="/extra">{intro}</a>'
    if other:
        intro = intro.replace(title, "Southern Coastal Observatory")
    tag = "button" if button else "span"
    menu = "".join(f'<p><{tag}>{i}</{tag}></p><p><a href="/{i}">Option {i}</a></p>' for i in range(12))
    if long_gap:
        menu = menu * 10
    closer = "</article><article>" if split else ""
    source = (f'<article>{before}<h2>Özet</h2><div {label}><p>{intro}</p></div>'
              f'<aside>{menu}</aside>{closer}<h2>{title}</h2><p>{first}</p><p>{second}</p><p>{third}</p></article>')
    return filter_document(source, input_format="html", article_body=True)


class SummaryTests(unittest.TestCase):
    def test_keep_only_the_supported_opening(self):
        for turkish in (True, False):
            with self.subTest(turkish=turkish):
                result = _story(turkish=turkish)
                self.assertEqual([i for i, d in enumerate(result.decisions)
                                  if "summary_across_controls" in d.evidence], [1])
                self.assertIn(result.decisions[1].block.text, result.text)
                self.assertNotIn("Option", result.text)
                self.assertFalse(any(d.kept_text for d in result.decisions if d.block.region == "aside"))

    def test_require_a_single_scope_and_distinct_supporting_paragraphs(self):
        for turkish in (True, False):
            for option in (dict(copies=True), dict(split=True), dict(other=True), dict(button=False),
                           dict(before="<p>Another account.</p>"), dict(linked=True), dict(long_gap=True)):
                with self.subTest(turkish=turkish, option=option):
                    result = _story(turkish=turkish, **option)
                    self.assertFalse(any("summary_across_controls" in d.evidence for d in result.decisions))

    def test_advertising_and_related_containers_are_ineligible(self):
        for marker in ("reklam", "ilgili-haberler", "ad", "related-news", "sponsorlu"):
            with self.subTest(marker=marker):
                result = _story(label=f'class="{marker}"')
                self.assertNotIn("summary_across_controls", result.decisions[1].evidence)
                self.assertFalse(result.decisions[1].kept_text)
