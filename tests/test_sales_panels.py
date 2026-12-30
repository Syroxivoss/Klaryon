"""Commercial panels with explicit, bounded trial and sales requests."""
import unittest

from klaryon import filter_document


_LEAD = (
    "<p>We placed the sample in a sealed box and took a reading every hour for the next six days.</p>"
    "<p>Another team repeated this procedure and recorded each result in a separate laboratory notebook.</p>"
)
_END = "<p>The final sample did not change after the second night and the recorded value remained 37.</p>"
_EN = (
    "<h2>Explore new tools</h2><p>Access all the resources you need in one place.</p>"
    '<p><a href="/one">Free individual trial</a></p><p><a href="/two">Free team trial</a></p>'
)
_TR = (
    "<h2>Yeni araçları keşfedin</h2><p>Tüm eğitim materyallerine tek bir yerden erişin.</p>"
    '<p><a href="/one">Ücretsiz bireysel deneme</a></p><p><a href="/two">Ücretsiz kurumsal deneme</a></p>'
)
_QUOTE = "<h2>Get started today</h2><p>Let us help you plan your next project.</p>"
_DEMO = ("<p>Put every tool in one place</p>"
         "<p>Connect your dashboards and bring the results together for the whole team in a single "
         "workspace you can customize.</p>"
         '<p><a href="/try">Book a demo</a></p>')


def result(content, label="cta", lead=_LEAD, end=_END):
    return filter_document(f'<article>{lead}<div class="{label}">{content}</div>{end}</article>',
                           input_format="html", article_body=True)


def offers(doc):
    return [d for d in doc.decisions if d.reasons == ("article_promotion",)]


class SalesPanelTests(unittest.TestCase):
    def test_contrasting_free_trials_and_form_invitation(self):
        for sample in (_EN, _TR, _QUOTE + "<p>Complete this form to get a free estimate.</p>",
                       "<h2>Hemen başlayın</h2><p>Birlikte yeni projenizi planlayalım.</p>"
                       "<p>Ücretsiz teklif almak için aşağıdaki formu doldurun.</p>"):
            with self.subTest(sample=sample):
                r = result(sample)
                self.assertEqual(r.text, result("").text)
                self.assertGreaterEqual(len(offers(r)), 2)
                self.assertIn("37", r.text)

    def test_explicit_demo_and_numbered_call_to_action(self):
        for link in ("Book a demo", "Ücretsiz demo talep et"):
            with self.subTest(link=link):
                r = result(_DEMO.replace("Book a demo", link), label="panel-cta23_content")
                self.assertEqual(r.text, result("").text)
                self.assertEqual(len(offers(r)), 2)

    def test_keep_measurements_negations_reports_and_code(self):
        for sample in (_DEMO.replace("your dashboards", "your 500 dashboards"),
                       _DEMO.replace("Connect", "Do not connect"),
                       _DEMO.replace("Connect", "In our tests we measured"),
                       _DEMO.replace("Connect", "Sonuçları ölçtük"),
                       _DEMO.replace("Connect", "<code>connect()</code>"),
                       _DEMO.replace("Connect", "<q>Connect</q>"),
                       _QUOTE + "<p>Complete this form only if the estimate is 42 or higher.</p>"):
            with self.subTest(sample=sample):
                self.assertFalse(offers(result(sample)))

    def test_require_the_component_controls_and_independent_prose(self):
        for sample in (_EN.replace("team", "individual"), _EN.replace("Free team trial", "Full report"),
                       _EN.replace('href="/two"', "disabled"), _DEMO.replace('href="/try"', 'href=""'),
                       _DEMO.replace("Book a demo", "Read about the demonstration")):
            with self.subTest(sample=sample):
                self.assertFalse(offers(result(sample)))
        self.assertFalse(offers(result(_DEMO, label="tactical")))
        self.assertFalse(offers(result(_DEMO, lead="", end="")))
