"""Listing pages whose content is a run of linked teaser cards."""

import unittest

from klaryon import filter_document

CARDS_EN = [
    ("Renting a car could lead to your arrest",
     "Police drew their guns on a customer whose rental car had been wrongly listed as stolen."),
    ("What to know about the car sharing app behind two incidents",
     "Both trucks in the incidents were rented through the same app, which lets owners rent out cars."),
    ("Rental company chief leaves after electric car troubles",
     "Trouble continues at the rental company after a costly bet on electric cars went badly."),
    ("Woman charged fees after her rental car was stolen",
     "A consumer story explains the right way to rent a car and why the contract matters."),
    ("How to avoid hidden charges at the rental counter",
     "Experts explain which insurance offers are worth buying and which ones you can refuse."),
]
CARDS_TR = [
    ("Araç kiralamak tutuklanmanıza yol açabilir",
     "Polis, kiralık aracı yanlışlıkla çalıntı olarak kaydedilen bir müşteriye silah doğrulttu."),
    ("İki olayın arkasındaki araç paylaşım uygulaması hakkında bilmeniz gerekenler",
     "Olaylardaki iki kamyon da sahiplerin araçlarını kiralamasına izin veren aynı uygulamayla kiralandı."),
    ("Kiralama şirketinin yöneticisi elektrikli araç sorunlarının ardından görevden ayrıldı",
     "Elektrikli araçlara yapılan pahalı yatırım kötü sonuçlanınca şirketteki sıkıntılar sürüyor."),
    ("Kiralık aracı çalınan kadından ek ücret istendi",
     "Bir tüketici haberi, araç kiralamanın doğru yolunu ve sözleşmenin neden önemli olduğunu anlatıyor."),
]
ARTICLE = [
    "The city council voted on Tuesday to extend the bus network to three new neighbourhoods next spring.",
    "Officials said the new routes would serve about twelve thousand residents who now drive to work.",
    "The plan also adds evening buses on weekends, which riders had asked for in a survey last year.",
    "Work on the new stops will start in January and should finish before the routes open in April.",
    "Council members who opposed the plan said the money would be better spent on repairing roads.",
    "The mayor answered that more buses would reduce traffic and save money on road repairs over time.",
]


def cards(items):
    return "".join(f"<h3><a href='/story/{n}'>{t}</a></h3><p><a href='/story/{n}'>{s}</a></p>"
                   for n, (t, s) in enumerate(items))


def page(body):
    return ("<html><body><nav><a href='/'>Home</a><a href='/news'>News</a></nav>"
            f"<h1>Vehicle rental</h1>{body}<footer><a href='/about'>About</a></footer></body></html>")


def read(source):
    return filter_document(source, input_format="html", article_body=True).text


class TeaserCardTest(unittest.TestCase):
    def test_teaser_listing_keeps_headlines_and_summaries(self):
        for items in (CARDS_EN, CARDS_TR):
            text = read(page(cards(items)))
            for title, summary in items:
                self.assertIn(title, text)
                self.assertIn(summary, text)

    def test_teaser_grid_after_an_article_is_removed(self):
        article = "".join(f"<p>{p}</p>" for p in ARTICLE)
        text = read(page(article + "<h2>Related</h2>" + cards(CARDS_EN[:4])))
        for paragraph in ARTICLE:
            self.assertIn(paragraph, text)
        for title, summary in CARDS_EN:
            self.assertNotIn(summary, text)

    def test_three_cards_or_bare_titles_are_not_enough(self):
        text = read(page(cards(CARDS_EN[:3])))
        self.assertNotIn(CARDS_EN[0][1], text)
        bare = "".join(f"<h3><a href='/s/{n}'>{t}</a></h3><p><a href='/s/{n}'>Read more</a></p>"
                       for n, (t, _) in enumerate(CARDS_EN))
        self.assertNotIn(CARDS_EN[0][0], read(page(bare)))


    def test_product_cards_with_feature_lists(self):
        def grid(features):
            return "".join(f"<div class='card'><h3><a href='/p/{n}'>{title} camera {n}</a></h3>"
                           f"<p>SKU: CAM{n}</p><ul>{''.join(f'<li>{f} Model {n} edition.</li>' for f in features)}</ul>"
                           f"<p><a href='/cart/{n}'>Add to cart</a></p></div>"
                           for n, title in enumerate(["Nikon", "Canon", "Sony", "Fujifilm", "Leica"]))
        short = ["Capture every moment with swift autofocus speed.",
                 "Record cinematic video with up to six thousand lines.",
                 "Enjoy a compact body that travels well on long trips."]
        text = read(page(grid(short)))
        self.assertIn("Leica camera 4", text)
        self.assertIn(short[0] + " Model 4 edition.", text)
        replies = [p + " " + p for p in ARTICLE[:3]]
        self.assertNotIn("Leica camera 4", read(page(grid(replies))))


    def test_summaries_in_list_items(self):
        grid = "".join(f"<article><h3><a href='/story/{n}'>{t}</a></h3><ul><li>{s}</li></ul>"
                       f"<footer><a href='/a/{n}'>Staff writer</a> · May {n + 1}, 2025</footer></article>"
                       for n, (t, s) in enumerate(CARDS_EN))
        spotlight = "<h2>Spotlight</h2><h3>Ten years of rental data</h3>" + "".join(f"<p>{p}</p>" for p in ARTICLE[:3])
        text = read(page(f"<main>{spotlight}{grid}</main>"))
        for title, summary in CARDS_EN:
            self.assertIn(title, text)
            self.assertIn(summary, text)


    def test_short_taglines_need_a_large_grid(self):
        shop = [("Arkansas Sharpening Stones $7.95 - $179.95", "The stones that built this country in large sizes"),
                ("Diamond Sharpening Stones $17.95 - $108.95", "Ultra sharp fast working diamond plates for every edge"),
                ("Japanese Water Stones $43.95 - $359.95", "Preferred by discerning chefs and woodworkers around the world"),
                ("Guided Knife Sharpener $199 - $1499", "Simply the best guided sharpener we have ever sold here"),
                ("Angle Guided Sharpeners $159.95 - $224.90", "Foolproof angle guided system for kitchen and pocket knives"),
                ("American Water Stones $24.95 - $144.95", "Quality water stones made by hand in a small workshop"),
                ("Leather Paddle Strops $27.95 - $47.95", "Heirloom paddle strops designed for ease of daily use"),
                ("Micro Lapping Film $6.95 - $26.95", "Lapping film sheets and strips for ultra fine polished edges")]
        intro = "<div><h2>Welcome</h2>" + "".join(f"<span>{p}</span> " for p in ARTICLE[:4]) + "</div>"

        def grid(items):
            return intro + "<div>" + "".join(
                f"<div class='box'><a href='/c/{n}'><p>{t.split(' $')[0]}</p></a><h2><a href='/c/{n}'>{t}</a></h2>"
                f"<span>{s}</span><span>In Stock</span><a href='/c/{n}'>Get Details</a></div>"
                for n, (t, s) in enumerate(items)) + "</div>"
        text = read(page(grid(shop)))
        for title, tagline in shop:
            self.assertIn(title, text)
        self.assertNotIn(shop[0][0], read(page(grid(shop[:4]))))


if __name__ == "__main__":
    unittest.main()
