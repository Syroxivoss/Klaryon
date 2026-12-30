"""Signed multi-sentence introductions and independent choice panels in articles."""

import unittest

from klaryon import filter_document, filter_markdown


EN = (
    "Coastal wetlands support winter bird populations along the northern shore of the island. Repeated observations reveal how the winter habitat changes as the sea level rises every year.",
    "Observations in the northern wetlands reveal a wider range of seasonal changes than expected. The island population does not stay in the same habitat throughout the winter months.",
    "By Deniz Kaya Updated March 5, 2026",
    "The northern wetlands provide shelter on the island during the coldest winter months, according to our recent survey of coastal settlements.",
    "Our observations reveal that the winter population follows the changes in habitat as fresh water spreads across the northern shore.",
    "Plan your visit", "Find the best route for your group", "Which route suits you?",
    "Village walk", "Village walk Coastal path Valley trail", "Get started",
)
TR = (
    "Kıyı boyunca uzanan sulak alanlar kış aylarında adadaki kuşlara barınak sağlar. Kuzey kıyılarında yapılan gözlemler deniz seviyesi değiştikçe yaşam alanlarının nasıl şekillendiğini gösteriyor.",
    "Kuzey kıyılarında yapılan gözlemler sulak alanlar için beklenenden daha büyük değişimler ortaya koydu. Adaya gelen kuşların sayısı kış aylarında sabit kalmıyor.",
    "Yazan Deniz Kaya Güncelleme: 5 Mart 2026",
    "Kuzey kıyılarında yapılan araştırmanın sonuçlarına göre sulak alanlar kış aylarında birçok göçmen kuş türüne güvenli bir barınak sağlıyor.",
    "Son gözlemler deniz seviyesi yükseldikçe sulak alanlar için daha büyük değişimler ortaya çıktığını gösteriyor ve araştırmacılara yeni bilgiler sunuyor.",
    "Gezinizi planlayın", "Grubunuza en uygun rotayı bulun", "Rotanız hangisi?",
    "Köy yürüyüşü", "Köy yürüyüşü Kıyı yolu Vadi turu", "Başlayın",
)


def panel(data):
    title, prompt, label, option, options, action = data[5:]
    return (f'<div><p class="title">{title}</p><p>{prompt}</p><p>{label}</p>'
            f'<div class="dropdown"><div>{option}</div><div>{options}</div></div>'
            f'<div><a href="/start">{action}</a></div></div>')


def story(data, controls=True, headings=True):
    first, second, credit, a, b = data[:5]
    header = f'<div><h1>{first}</h1><div class="byline">{credit}</div><h2>{second}</h2></div>'
    return ((header if headings else "") + "<article>" + (panel(data) if controls else "")
            + f"<p>{a}</p><p>{b}</p></article>")


def article(src):
    return filter_document(src, input_format="html", article_body=True)


def restored(src):
    return [d.block.text for d in article(src).decisions if d.reasons == ("standfirst",)]


class SignedIntroTests(unittest.TestCase):
    def test_prose_headings_keep_original_levels_with_and_without_a_panel(self):
        for data in (EN, TR):
            for controls in (True, False):
                with self.subTest(language=data[-1], controls=controls):
                    src = story(data, controls)
                    self.assertEqual(restored(src), list(data[:2]))
                    result = article(src)
                    self.assertNotIn(data[2], result.text)
                    for part in data[3:5]:
                        self.assertIn(part, result.text)
                    for part in data[5:]:
                        self.assertNotIn(part, result.text)
                    md = filter_markdown(src).markdown
                    self.assertTrue(md.startswith(f"# {data[0]}\n\n## {data[1]}\n"))
                    self.assertEqual(filter_markdown(src).body, result)

    def test_reject_ambiguous_headers_and_repeated_text(self):
        for data in (EN, TR):
            for a, b in (
                    (data[2], "Deniz Kaya"), (data[2], "By Deniz Kaya Updated February 29, 2025"),
                    (data[0], data[1]), (data[0], data[0] + " Read more."), (data[0], data[0] + " Satın alın."),
                    (data[1], data[1] + " Sponsored content."), (data[1], data[1].rstrip(".")),
                    ("<h2>", "</div><div><h2>"), ("<h2>", '<h2 class="related-stories">'),
                    ("<div><h1>", '<div aria-label="Advertisement"><h1>'),
                    (data[4], data[3]), (data[4], data[1]), (data[4], data[0]),
                    (data[3], "An unrelated report discusses how new graduate students can use the library during examinations."),
                    (data[1], f"<code>{data[1]}</code>"),
                    ("</article>", f"<p>{data[0]}</p></article>")):
                with self.subTest(before=a[:28], after=b[:28]):
                    src = story(data, controls=False)
                    self.assertIn(a, src)
                    self.assertFalse(restored(src.replace(a, b, 1)))

    def test_signed_profile_separated_from_the_intro(self):
        profile = ("Deniz Kaya has been documenting the history of local conservation for several years. "
                   "Her reporting covers the coastline and the islands where birds make their winter homes.")
        line = (f'<div class="byline">{EN[2]}<div><a href="/bio">Full bio</a></div>'
                f'<div>{profile}</div></div>')
        src = story(EN, controls=False).replace(f'<div class="byline">{EN[2]}</div>', line)
        self.assertEqual(restored(src), list(EN[:2]))
        self.assertNotIn(profile, article(src).text)
        self.assertFalse(restored(src.replace("Deniz Kaya has", "Somebody Else has")))
        self.assertFalse(restored(src.replace("Full bio", "See the rest of the report")))
        self.assertFalse(restored(src.replace(EN[1], EN[1].replace(". The island", ", the island"))))

    def test_detached_controls_can_be_ignored_without_becoming_evidence(self):
        for data in (EN, TR):
            src = story(data)
            self.assertFalse(restored(src.replace('href="/start"', 'href=""')))
            self.assertFalse(restored(src.replace('href="/start"', 'href="/start" aria-disabled="true"')))
            self.assertFalse(restored(src.replace('class="dropdown"', 'class="article-detail"')))

    def test_an_opening_form_needs_all_controls_and_retained_support(self):
        for data in (EN, TR):
            # An optional chooser description can itself pass the density gate.
            longer = list(data)
            longer[6] = ("Find the most suitable route for your group and compare available destinations in your area"
                         if data is EN else "Grubunuz için en uygun rotayı seçmek üzere farklı bölgelerde bulunan tüm güzergahları karşılaştırın")
            data = tuple(longer)
            src = story(data, headings=False)
            self.assertTrue(any(d.reasons == ("article_widget",) for d in article(src).decisions))
            for a, b in (
                    ("dropdown", "ordinary"), (data[-1], "Read report"), (data[-2], "Another unrelated sentence."),
                    (data[5], data[5] + " is not confirmed"), (data[6], data[6] + ". An independent result."),
                    (data[7], "This is an explanation."), (data[6], f"<code>{data[6]}</code>"),
                    (data[4], data[3]), (data[-2], data[-2] + " yok"), ("<article>", "<article><p>" + data[4] + "</p>"),
                    ('<a href="/start">', '<a href="">')):
                with self.subTest(before=a[:28], after=b[:28]):
                    r = article(src.replace(a, b, 1))
                    self.assertFalse(any(d.reasons == ("article_widget",) for d in r.decisions))
