"""A linked sales appeal can bracket useful answers. Both ends need separate evidence."""

import unittest

from klaryon import filter_document


EN = (
    "Paper texture changes the way ink settles on a page and also affects the reflections seen under a strong reading lamp.",
    "The longest trial involved identical sheets in a room with carefully controlled temperature and humidity throughout the day.",
    "If you are ready to plan the next printing project, Amber Press can help with the entire process. Our team provides friendly guidance at every step.",
    "How is the paper tested?",
    "A sample is placed on a neutral background before the team measures the intensity of the reflected light.",
    "Why do the readings vary?",
    "Different fibres absorb the ink at different rates as the surface gradually dries inside the testing room.",
    "Ready to publish your next book? Partner with Amber Press to find the perfect paper. Explore our <a href='/samples'>available print services</a> today.",
    "Author", "Alex Waters", "Editor",
    "Alex conducts interviews with illustrators and printers for the history museum.",
    "Start a project", "We will find the perfect print solution for your readers and arrange a sample delivery to your home.", "Get a free quote",
)
TR = (
    "Kâğıdın yüzeyindeki küçük farklılıklar hem baskı kalitesini hem de sayfadan göze yansıyan ışık miktarını etkiler.",
    "Araştırma ekibi aynı özelliklere sahip kâğıtları gün boyunca sıcaklığı ve nemi denetlenen odada bekletti.",
    "Yeni kitabınızı yayımlamaya hazırsanız Mavi Kalem size yardımcı olabilir. Ekibimiz tüm baskı sürecini planlar.",
    "Kâğıt nasıl ölçülür?",
    "Örnek önce renkli bir yüzeye yerleştirilir ve daha sonra yansıyan ışığın yoğunluğu düzenli olarak kaydedilir.",
    "Değerler neden farklı çıkar?",
    "Kâğıtta bulunan liflerin özelliğine bağlı olarak mürekkebin yüzeye nüfuz etme süresi de değişiklik gösterir.",
    "Yeni kitabınız için hazır mısınız? Mavi Kalem ile çalışın ve doğru kâğıdı bulun. <a href='/hizmet'>Hizmetlerimizi inceleyin</a> ve ekibimize ulaşın.",
    "Yazar", "Deniz Kaya", "Editör",
    "Deniz baskı teknikleri ve kâğıt üretimi üzerine yazılar hazırlayan bir editördür.",
    "Projenizi başlatın", "Kitabınız için en uygun baskı türünü birlikte seçelim ve hazırlanan ilk örnekleri adresinize gönderelim.", "Ücretsiz teklif alın",
)


def page(data=EN):
    a, b, pitch, q, x, r, y, appeal, who, name, title, bio, slogan, tail, button = data
    return (
        f"<main><div><p>{a}</p><p>{b}</p><p>{pitch}</p><h2>{q}</h2><p>{x}</p>"
        f"<h2>{r}</h2><p>{y}</p><blockquote>{appeal}</blockquote></div>"
        f'<div class="post-author-details"><h3>{who}</h3><p>{name}</p><p>{title}</p>'
        f'<div class="writer-bio">{bio}</div></div>'
        f'<h2>{slogan}</h2><p>{tail}</p><p><a href="/quote">{button}</a></p></main>'
    )


def read(source):
    return filter_document(source, input_format="html", article_body=True)


def pair(source):
    return [d for d in read(source).decisions if "publisher_notice" in d.evidence and d.block.text.startswith((
        "If you", "Ready", "Yeni", "“Ready",
    ))]


class PairedServiceTests(unittest.TestCase):
    def test_remove_shared_pitch_but_keep_all_questions_and_answers(self):
        for data in (EN, TR):
            source = page(data)
            result = read(source)
            self.assertEqual(len(pair(source)), 2)
            self.assertTrue(all(d.action == "review" and d.reasons == ("article_promotion",) for d in pair(source)))
            for text in (*data[:2], *data[3:7]):
                self.assertIn(text, result.text)
            self.assertNotIn(data[2], result.text)
            self.assertNotIn(data[7].split("?")[0], result.text)
            self.assertNotIn(data[9], result.text)

    def test_attributed_words_and_reported_results_are_protected(self):
        for before, after in (
                ("<blockquote>", '<blockquote cite="/source">'), ("<blockquote>", "<blockquote>“"),
                ("Partner with", "<cite>Partners</cite> Partner with"),
                ("Partner with", "Research participants said to partner with"),
                ("perfect paper.", "perfect paper. The study found an improvement."),
                ("entire process.", "entire process. We measured the change."),
                ("perfect paper.", "perfect paper after 25 trials."),
                ("perfect paper.", "perfect paper, but we cannot guarantee this."),
                ("Partner with", "Partner with <code>Sample</code>")):
            source = page().replace(before, after, 1)
            self.assertFalse(pair(source), (before, after))
            self.assertIn("available print services", read(source).text)

    def test_two_endpoints_require_a_shared_organization_and_a_verified_button(self):
        for before, after in (
                ("Amber Press", "Copper Press"), ("Amber Press", "amber press"),
                ("Our team", "The group"), ("Get a free quote", "Project notes"),
                ("post-author-details", "ordinary-content"), ("<blockquote>", "<blockquote role='dialog'>"),
                ("<h2>", "<h2><a href='/news'>News</a>"), (EN[3], ""),
                ("<p>" + EN[4], "</div><div><p>" + EN[4]),
                ("<blockquote>", "</div><div><blockquote>")):
            self.assertFalse(pair(page().replace(before, after, 1)), (before, after))

    def test_turkish_reporting_and_unrelated_offers(self):
        for before, after in (
                ("Mavi Kalem", "Yeşil Yaprak"), ("hazırsanız", "okuyorsanız"),
                ("Ücretsiz teklif alın", "Kaynaklara dön"), ("bulun.", "bulun. Araştırma sonuçları açıklandı."),
                ("baskı sürecini planlar", "bu bilgiyi doğrulamıyor")):
            self.assertFalse(pair(page(TR).replace(before, after, 1)), (before, after))
