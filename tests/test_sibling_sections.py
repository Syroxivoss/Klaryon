"""Landing pages whose text is split into sibling sections under headings of one level."""

import unittest

from klaryon import filter_document

SECTIONS = [
    ("Accounting that stays on your desk",
     ["Our desktop software keeps your company file on your own computer, so you decide who can open it and "
      "when, without paying every month for space on somebody else's server.",
      "Every plan includes ten company files and the full feature set, so a growing business never has to "
      "move to a more expensive edition just to keep its books in order."]),
    ("Payroll priced by the month",
     ["Payroll costs one flat monthly fee for any number of employees, and it covers time tracking, tax "
      "tables and direct deposit without charging extra for each person you pay.",
      "Small teams that run payroll twice a month save the most, because the price stays the same whether "
      "they pay three people or thirty people in a single run."]),
    ("Questions before you switch",
     ["Most customers move their contacts and items in an afternoon, and our conversion team can bring over "
      "the full transaction history when an older file needs to come along too.",
      "You can cancel at any time and you will always keep read only access to your data, so your records "
      "stay with you even after the subscription ends."]),
]
SECTIONS_TR = [
    ("Masaüstünde kalan muhasebe",
     ["Masaüstü yazılımımız şirket dosyanızı kendi bilgisayarınızda tutar, böylece kimin ne zaman açacağına "
      "siz karar verirsiniz ve başkasının sunucusundaki yer için her ay ödeme yapmazsınız.",
      "Her plan on şirket dosyası ve tüm özellikleri içerir, bu yüzden büyüyen bir işletme defterlerini "
      "düzenli tutmak için daha pahalı bir sürüme geçmek zorunda kalmaz."]),
    ("Aylık fiyatlı bordro",
     ["Bordro, çalışan sayısından bağımsız olarak sabit bir aylık ücrete sahiptir ve mesai takibini, vergi "
      "tablolarını ve doğrudan ödemeyi kişi başı ek ücret almadan kapsar.",
      "Ayda iki kez bordro çalıştıran küçük ekipler en çok tasarrufu yapar, çünkü üç kişiye de otuz kişiye "
      "de ödeme yapsalar fiyat tek bir çalıştırmada aynı kalır."]),
    ("Geçmeden önce sorular",
     ["Müşterilerin çoğu kişi ve ürün kayıtlarını bir öğleden sonra taşır, eski bir dosyanın da gelmesi "
      "gerektiğinde dönüşüm ekibimiz tüm işlem geçmişini aktarabilir.",
      "İstediğiniz zaman iptal edebilirsiniz ve verilerinize her zaman salt okunur erişiminiz kalır, böylece "
      "abonelik bittikten sonra da kayıtlarınız sizinle kalır."]),
]
RELATED = "Ten ways to close your books faster at the end of every quarter without hiring extra staff."
REVIEW = "They were a great company to work with and very easy to reach whenever we had a question for them."


def landing(sections, wrap="main", related=False, reviews=False):
    parts = []
    for i, (title, paragraphs) in enumerate(sections):
        parts.append(f"<section><h2>{title}</h2>" + "".join(f"<p>{p}</p>" for p in paragraphs)
                     + "<p><a href='/demo'>Watch the demo</a></p><p><a href='/trial'>Start a free trial</a></p>"
                     "<p><a href='/call'>Book a call</a></p></section>")
        if reviews and i == 0:
            parts.append("<section><h2>What our clients say</h2>" + "".join(
                f"<p><a href='/r{k}'>Client {k}</a></p><p>12 Oct 2{k}</p><p>{REVIEW}</p>" for k in range(4))
                + "</section>")
    if related:
        parts.append("<section><h2>Related articles</h2>" + f"<p>{RELATED}</p><p>Read it in five minutes or save "
                     "it for later, and share it with the people who keep your books.</p></section>")
    return (f"<html><body><nav><a href='/'>Home</a> <a href='/pricing'>Pricing</a></nav><{wrap}>"
            "<h1>Desktop accounting software</h1>" + "".join(parts)
            + f"</{wrap}><footer><a href='/privacy'>Privacy</a></footer></body></html>")


def text(html):
    return filter_document(html, input_format="html", article_body=True).text


class SiblingSectionTest(unittest.TestCase):
    def test_sibling_section_before_a_box_joins_the_text(self):
        # The best run starts after a box of client reviews; the section above it is a sibling.
        for sections in (SECTIONS, SECTIONS_TR):
            out = text(landing(sections, reviews=True))
            for title, paragraphs in sections:
                self.assertIn(title, out.splitlines())
                for p in paragraphs:
                    self.assertIn(p, out)

    def test_walk_stops_at_related(self):
        self.assertNotIn(RELATED, text(landing(SECTIONS, related=True, reviews=True)))

    def test_heading_level_is_recorded(self):
        blocks = [d.block for d in filter_document(landing(SECTIONS), input_format="html").decisions]
        self.assertTrue(any(b.kind == "heading" and b.level == 2 for b in blocks))
        self.assertTrue(all(b.level == 0 for b in blocks if b.kind != "heading"))


if __name__ == "__main__":
    unittest.main()
