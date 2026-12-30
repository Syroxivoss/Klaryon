"""Protect genuine catalogs and lists while reviewing inserted product grids."""

import unittest

from klaryon import filter_document, filter_markdown


EN = (
    "The study followed how public libraries adapted their reading halls to provide more natural light for visiting families.",
    "Researchers compared the size of the windows and the shape of the ceiling across buildings from different periods.",
    "How daylight moves",
    "Over a full day the light moves across the room, so a single measurement cannot represent the experience of readers.",
    ("Oak Bench", "Birch Table", "Copper Lamp"),
    ("Bench", "Table", "Lamp"), "€1.890,00", "Get Price",
)
TR = (
    "Araştırma halk kütüphanelerinin daha çok gün ışığı alabilmek için okuma salonlarını nasıl değiştirdiğini inceliyor.",
    "Araştırmacılar farklı dönemlerde yapılan binalardaki pencerelerin ölçülerini ve tavanın biçimini karşılaştırdı.",
    "Gün ışığının hareketi",
    "Günün değişik saatlerinde ışık odanın içinde yer değiştirdiği için tek bir ölçüm okurların deneyimini yansıtamaz.",
    ("Koz Bank", "Kiraz Masa", "Bakır Lamba"),
    ("Bank", "Masa", "Lamba"), "1.890,00 TL", "Fiyat Al",
)


def grid(data):
    _, _, _, _, names, kinds, price, ask = data
    items = []
    for i, (name, kind) in enumerate(zip(names, kinds)):
        cost = price if i == 0 else f'<div><a href="/quote{i}">{ask}</a></div>'
        items.append(f'<li><h3>{name}</h3><a href="/type{i}">{kind}</a> {cost}</li>')
    return '<ul class="product-grid">' + "".join(items) + "</ul>"


def page(data):
    a, b, c, d = data[:4]
    return f"<article><div><p>{a}</p><p>{b}</p>{grid(data)}<h3>{c}</h3><p>{d}</p></div></article>"


def extract(source, article=True):
    return filter_document(source, input_format="html", article_body=article)


def reviews(source):
    return [d.block.text for d in extract(source).decisions if "product_grid" in d.evidence and d.action == "review"]


class ProductGridTests(unittest.TestCase):
    def test_review_only_control_grids_between_sections(self):
        for data in (EN, TR):
            with self.subTest(name=data[4][0]):
                src = page(data)
                removed = reviews(src)
                self.assertTrue(set(data[4]).issubset(removed))
                result = extract(src)
                for item in data[:4]:
                    self.assertIn(item, result.text)
                for name in data[4]:
                    self.assertNotIn(name, result.text)
                self.assertIn(data[4][0], extract(src, False).text)
                self.assertFalse(any("product_grid" in d.evidence for d in extract(src, False).decisions))
                self.assertTrue(all(d.action == "review" for d in result.decisions if d.block.text in data[4]))
                self.assertIn("### " + data[2], filter_markdown(src).markdown)
                self.assertNotIn(data[6], result.text)

    def test_following_list_introduction_must_reach_its_items(self):
        first = "A single observation cannot reveal how often a seat was in direct sunlight."
        src = page(EN).replace(EN[3], EN[3][:-1] + ":").replace(
            "</div></article>", f"<ul><li>{first}</li></ul></div></article>",
        )
        self.assertIn(first, extract(src).text)
        self.assertIn(EN[4][0], reviews(src))

    def test_catalog_or_unrelated_container_is_untouched(self):
        for data in (EN, TR):
            self.assertFalse(reviews("<article>" + grid(data) + "</article>"))
            for a, b in (("product-grid", "measurements"), ("</ul>", ""), ("</ul>", "</ul></div><div>"),
                         (data[1], data[1][:-1] + ":"), (data[3], data[1]), (data[1], data[1] + " " + data[4][0]),
                         (data[4][0], data[4][2]), (data[4][1], "<code>" + data[4][1] + "</code>"),
                         (data[4][1], "Does Not Work"), (data[4][2], "A Sample 2028"),
                         (data[6], "1.200 kg"), (data[7], "Read details"), (data[2], "<a href='/next'>Next</a>")):
                with self.subTest(before=a, after=b):
                    self.assertFalse(reviews(page(data).replace(a, b)))

    def test_prose_or_a_table_inside_the_list_must_survive(self):
        detail = "We observed a clear difference near the entrance after the windows had been cleaned thoroughly."
        for slot in (f"<p>{detail}</p>", f"<table><tr><td>{detail}</td></tr></table>"):
            src = page(EN).replace("</li>", slot + "</li>", 1)
            self.assertFalse(reviews(src))
            self.assertIn(detail, extract(src).text)
