"""Service pages whose main text is written as lists of full sentences."""

import unittest

from klaryon import filter_document

POINTS = [
    "We stand behind the quality of our work with a guarantee that gives you peace of mind all year.",
    "From seasonal pests to year round problems, we offer plans that protect every part of your home.",
    "Every home is different, so our team builds a treatment plan that matches what we find on site.",
    "When you have a pest problem time matters, which is why we offer visits on the same or next day.",
]
POINTS_TR = [
    "İşimizin arkasında duruyoruz ve size yıl boyunca huzur veren bir memnuniyet garantisi sunuyoruz.",
    "Mevsimlik zararlılardan yıl boyu süren sorunlara kadar evinizin her köşesini koruyan planlarımız var.",
    "Her ev farklıdır, bu yüzden ekibimiz yerinde gördüklerine uygun bir uygulama planı hazırlar her zaman.",
    "Zararlı sorunu yaşadığınızda zaman önemlidir, bu nedenle aynı gün ya da ertesi gün ziyaret sunuyoruz.",
]
REVIEWS = ["Matthew was very professional and friendly. He answered all my questions and took care of the "
           "problem in our basement on the very first visit, which we really appreciated",
           "Neah was professional, knowledgeable and efficient, and she explained every step of the treatment "
           "before she started so we always knew what was going on in the house"]


def page(points):
    sections = "".join(
        f"<h2>Service area {i}</h2><ul>" + "".join(f"<li>{p[:-1]} in area {i}.</li>" for p in points)
        + "</ul><p><a href='/offer'>Get 10% off today</a></p>" for i in range(2))
    reviews = "".join(f"<p>5 star review</p><p>{r} on visit {i}.</p><p>Customer {i}</p>"
                      for i, r in enumerate(REVIEWS * 3))
    return ("<html><body><nav><a href='/'>Home</a> <a href='/services'>Services</a></nav><article>"
            f"<h1>Pest control</h1>{sections}<h2>Reviews</h2>{reviews}</article>"
            "<footer><a href='/privacy'>Privacy</a></footer></body></html>")


class SentenceListTest(unittest.TestCase):
    def test_sentence_lists_outweigh_short_reviews(self):
        for points in (POINTS, POINTS_TR):
            text = filter_document(page(points), input_format="html", article_body=True).text
            for point in points:
                self.assertIn(point[:-1] + " in area 1.", text)
