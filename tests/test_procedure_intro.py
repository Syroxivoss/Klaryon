"""Distinguish an opening procedure from introductory navigation and forms."""

import unittest

from klaryon import filter_document, filter_markdown


EN = (
    "Colour in water", "Experiment", "What happens when you mix two paints?",
    ("Take a clean glass.", "Add some water.", "Stir in the blue paint.", "Mix in red paint."),
    "Does the colour change when we stir the paint more slowly or put the red paint in first?",
    "The results are illustrated in ", "the complete sequence of blue and red paint samples in water", " below.",
    "Observations",
    "The colour of the paint in a glass of water depends on how much of each pigment is present in the mixture.",
    "Repeating the experiment with different ratios of red and blue paint allows us to distinguish a range of colours.",
)
TR = (
    "Suda renk değişimi", "Deney", "İki farklı boya karışırsa ne olur?",
    ("Temiz bir bardak alın.", "Bardağa su koyun.", "Mavi boya ekleyin.", "Kırmızı boya karıştırın."),
    "Boyaları daha yavaş karıştırırsak veya önce kırmızı boya eklersek ortaya çıkan renk değişir mi?",
    "Sonuçları aşağıda verilen ", "mavi ve kırmızı boya örneklerinin farklı karışım oranlarında elde edilen renkleri",
    " ile karşılaştırın.", "Gözlemler",
    "Bir bardak su içinde çözülmüş boya miktarı arttıkça elde edilen rengin yoğunluğunda da belirgin bir değişim olur.",
    "Bu deney sırasında mavi ve kırmızı boya farklı oranlarda karıştırılarak çeşitli renk tonları elde edildi.",
)


def page(data=EN):
    title, label, prompt, steps, explanation, before, link, after, next_title, first, second = data
    items = "".join(f"<li>{t}</li>" for t in steps)
    return (f"<body><h1>{title}</h1><h2>{label}</h2><p>{prompt}</p><ol>{items}</ol>"
            f'<p>{explanation}</p><p>{before}<a href="/samples">{link}</a>{after}</p>'
            f"<h2>{next_title}</h2><p>{first}</p><p>{second}</p></body>")


def read(source, **options):
    return filter_document(source, input_format="html", article_body=True, **options)


def restored(source):
    return [d for d in read(source).decisions if "opening_procedure" in d.evidence]


class ProcedureTests(unittest.TestCase):
    def test_questions_steps_and_following_interpretation(self):
        for data in (EN, TR):
            source = page(data)
            kept = restored(source)
            self.assertEqual(len(kept), 8)
            self.assertEqual([d.kept_text for d in kept[2:6]], list(data[3]))
            self.assertEqual(kept[6].kept_text, data[4])
            self.assertEqual(kept[7].kept_text, "".join(data[5:8]))
            self.assertNotIn(data[0], read(source).text)
            doc = filter_markdown(source)
            self.assertEqual(read(source).text, doc.body.text)
            self.assertTrue(doc.markdown.startswith(f"# {data[0]}\n\n## {data[1]}\n\n"))
            for i, step in enumerate(data[3], 1):
                self.assertIn(f"{i}. {step}", doc.markdown)
            self.assertFalse(filter_markdown(source, include_title=False).markdown.startswith("# "))

    def test_multiple_titles_and_links_cannot_supply_a_markdown_title(self):
        for source in (page().replace("<body>", "<body><h1>Other heading</h1>"),
                       page().replace(EN[0], '<a href="/home">Our home</a>')):
            self.assertFalse(filter_markdown(source).markdown.startswith("# "))

    def test_incomplete_questions_navigation_and_interaction_are_not_instructions(self):
        for before, after in (
                (EN[2], "A report on the effects of colour."), (EN[3][1], "Water quality"),
                (EN[3][1], "Click here."), (EN[3][1], "Hemen abone ol."),
                (EN[3][1], "Add a note to field@example.test."),
                (EN[3][1], EN[3][0]), ("<ol>", "<nav><ol>"),
                ("<ol>", "<aside><ol>"), ("<ol>", "<form><ol>"),
                (EN[3][1], '<button>Water the plants.</button>'), ("<li>", '<li class="related">'),
                (EN[3][1], '<a href="/more">Add some water.</a>'),
                (EN[4], "A question?"), (EN[0], "<a href='/other'>Introduction</a>"),
                (EN[7], " below…"), (EN[6], "Buy now to see the complete colour guide for mixing paint"),
                (EN[9], ""), (EN[10], "Other unrelated notes.")):
            self.assertFalse(restored(page().replace(before, after, 1)), (before, after))

    def test_following_text_must_support_more_than_a_shared_heading(self):
        source = page().replace(EN[9], "The new building houses a collection of very rare books from private archives throughout Europe.")
        source = source.replace(EN[10], "Readers can request an appointment with a specialist to study any of the published materials.")
        self.assertFalse(restored(source))
        self.assertFalse(restored(page().replace(EN[6], "the complete sequence of public reports about the new library")))
