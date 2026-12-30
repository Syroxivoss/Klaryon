"""Linked field values need a repeated structure and independent prose."""
from __future__ import annotations

import unittest

from klaryon import filter_document


def sample(*, lang="en", count=3, label=None, replace_name=False, scope="article", detached=False):
    names = ("Willow", "Dahlia", "Clover", "Maple") if lang == "en" else ("Menekşe", "Badem", "Papatya", "Kiraz")
    intro = (
        "The city has opened its woodland records to people who want to study how older trees respond to drought."
        " Our survey team recorded the rain in three gardens and compared the soils over an entire year."
        if lang == "en" else
        "Belediyenin yeni çalışmasında farklı bahçelerdeki bitkilerin yağış miktarına nasıl tepki verdiği incelendi."
        " Gözlem ekibi her hafta örnek alarak toprağın nemini ve havanın sıcaklığını karşılaştırdı."
    )
    field = label or ("Local varieties" if lang == "en" else "Yerel türler")
    entries = []
    for number, title in enumerate(names[:count], 1):
        description = (
            f"The {title} collection occupies the shaded corner of the garden close to the canal. "
            f"The park staff measured {number + 10} specimens during their first survey this spring."
            if lang == "en" else
            f"{title} örneklerini bahçenin gölgelik bölümünde inceledik. "
            f"Çalışma boyunca ekip bu bölgedeki {number + 10} bitkinin gelişimini düzenli aralıklarla kayıt altına aldı."
        )
        if not detached:
            detail = (
                f"At the end of the season the team collected soil samples from the {title} plots near the stream."
                if lang == "en" else
                f"Mevsimin sonunda gözlem ekibi {title} parselinin yanındaki gölgeli alandan birkaç toprak örneği aldı."
            )
            description += f"</p><p>{detail}"
        links = "".join(
            f'<li><h5><a href="/item-{number}-{i}" rel="noopener"><span>'
            f'{"Catalog" if replace_name else title} {number}{i}</span></a></h5></li>'
            for i in "AB"
        )
        entries.append(f"<h2>{number}. {title}</h2><p>{description}</p><h3>{field}</h3><ul>{links}</ul>")
    close = (
        "A copy of the field report is available in the reading room and will be updated in autumn."
        if lang == "en" else
        "Sonbaharda elde edilecek yeni veriler de bahçedeki gözlemlere eklenecek ve sonuçlar arşive gönderilecek."
    )
    return f"<{scope}><p>{intro}</p>{''.join(entries)}<p>{close}</p></{scope}>"


def result(source):
    return filter_document(source, input_format="html", article_body=True)


def recovered(source):
    return [d.block.text for d in result(source).decisions if d.reasons == ("section_value",)]


class LinkedFieldTests(unittest.TestCase):
    def test_field_labels_and_values_keep_original_order(self):
        for lang, text, label in (("en", "Dahlia", "Local varieties"), ("tr", "Badem", "Yerel türler")):
            for scope in ("main", "article"):
                with self.subTest(lang=lang, scope=scope):
                    source = sample(lang=lang, scope=scope)
                    parsed = result(source)
                    self.assertEqual(parsed.text.count(label), 3)
                    self.assertIn(f"{label}\n\n{text} 2A\n\n{text} 2B", parsed.text)
                    self.assertEqual(len(recovered(source)), 8)
                    self.assertNotIn("item-2-", parsed.text)
                    self.assertFalse(any(d.reasons == ("section_value",) for d in
                                         filter_document(source, input_format="html").decisions))

    def test_reject_navigation_related_news_and_adverts(self):
        for label in ("Read more", "More from our network", "Related links", "Other news",
                      "Buy now", "Diğer haberler", "İlgili haberler", "Son dakika", "Reklam", "İndirimler"):
            with self.subTest(label=label):
                self.assertFalse(recovered(sample(label=label)))
        clean = sample()
        for old, new in (
            ("<ul>", '<ul class="related-posts">'), ("<ul>", '<ul role="menu">'),
            ("<li>", '<li class="advertisement">'), ("<li>", "<li hidden>"),
            ("<li>", "<li onclick='false'>"), ("<li>", '<li role="button">'),
            ('rel="noopener"', 'rel="sponsored"'), ("<span>", '<span aria-hidden="true">'),
            ("<a ", "<a download "), ("<h5>", "<h5><a href='/'>Other</a>"),
            ("<span>", "<span>Shop now "), ("<span>", "<span>Hemen al "),
            ("<span>", "<span>Temmuz fırsatları "), ("<span>", "<span>a@example.org "),
            ("<h5>", "<h5><img alt='ad'>"), ("</ul>", "</ol>"),
        ):
            with self.subTest(old=old, new=new):
                self.assertFalse(recovered(clean.replace(old, new)))

    def test_isolated_lists_and_unrelated_titles_do_not_qualify(self):
        for lang in ("en", "tr"):
            self.assertFalse(recovered(sample(lang=lang, detached=True)))
        self.assertFalse(recovered(sample(count=2)))
        self.assertFalse(recovered(sample(replace_name=True)))
        self.assertFalse(recovered(sample(scope="nav")))
        clean = sample()
        for changed in (
            clean.replace("3. Clover", "8. Clover"),
            clean.replace("2. Dahlia", "Dahlia"),
            clean.replace("Dahlia 2B", "Dahlia 2A"),
            clean.replace("Dahlia 2B", "Willow 1B"),
            clean.replace("<h3>", "<h2>").replace("</h3>", "</h2>"),
            clean.replace("<ul>", "<section><ul>").replace("</ul>", "</ul></section>"),
        ):
            self.assertFalse(recovered(changed))

    def test_destinations_do_not_affect_selection(self):
        clean = sample()
        altered = clean.replace("/item-", "https://unrelated.example/field/")
        self.assertEqual(result(clean).text, result(altered).text)
        self.assertEqual([d.reasons for d in result(clean).decisions],
                         [d.reasons for d in result(altered).decisions])
