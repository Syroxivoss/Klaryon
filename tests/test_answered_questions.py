"""Check interactive FAQ headings and sourced comparisons beyond a long list of links."""

import unittest

from klaryon import filter_document
from klaryon.markdown import extract_markdown


INTRO = "".join(
    f"<p>On field visit {n} the research team carried its calibrated equipment to the eastern valley "
    "to sample water from a different spring and track the movement of sediment after the recent storms.</p>"
    for n in range(8)
)
LINKS = "<ul>" + "".join(f'<li><a href="#n{n}">Next section {n}</a></li>' for n in range(20)) + "</ul>"
LEAD = (
    "<p>Four different teams work in the protected area to measure the depth of the water in each basin.</p>"
    "<p>The teams also visit all the springs at night to record changes in the temperature of the soil.</p>"
)
QA = (
    "<h2>Frequently Asked Questions</h2>"
    "<h3><button>When are measurements taken?</button></h3>"
    "<p>All measurements begin before the sun rises and the first light reaches the valley below.</p>"
    "<h3><button>How long are samples stored?</button></h3>"
    "<p>The team retains its samples for two months in a dark refrigerated room near the laboratory.</p>"
)
TR_QA = (
    "<h2>Sıkça Sorulan Sorular</h2>"
    "<h3><button>Ölçümler hangi saatte başlıyor?</button></h3>"
    "<p>Ölçümler sabah saat altıda başlar ve güneş iyice yükselmeden günün ilk turu tamamlanmış olur.</p>"
    "<h3><button>Örnekler ne kadar süre saklanır</button></h3>"
    "<p>Örnekler iki ay boyunca serin ve karanlık bir odada kalır ve her hafta yeniden kontrol edilir.</p>"
)


def source(section):
    return f"<article>{INTRO}{LINKS}{LEAD}{section}</article>"


def read(section):
    page = source(section)
    return filter_document(page, input_format="html", article_body=True)


def recovered(section):
    return [d for d in read(section).decisions if "article_questions" in d.evidence]


class AnsweredQuestionsTests(unittest.TestCase):
    def test_questions_and_their_own_answers_keep_their_levels(self):
        for part, toggle in ((QA, "Expand all"), (TR_QA, "Tümünü aç")):
            for control in ("", f"<button>{toggle}</button>"):
                block = part.replace("</h2>", "</h2>" + control)
                found = recovered(block)
                self.assertEqual(len(found), 5)
                self.assertEqual([d.block.kind for d in found],
                                 ["heading", "heading", "paragraph", "heading", "paragraph"])
                self.assertTrue(all(d.action == "keep" for d in found))
                md = extract_markdown(source(block))
                self.assertNotIn(toggle, md)
                for item in found[1::2]:
                    self.assertIn("### " + item.kept_text, md)
                self.assertNotIn("Next section", md)

    def test_missing_and_unrelated_answers_do_not_establish_a_section(self):
        for part in (
            QA.replace("Asked Questions", "Articles"),
            QA.replace("The team retains its samples", "The crew retains its equipment"),
            QA.replace("How long are samples stored?", "When are measurements taken?"),
            QA.replace("When are measurements taken?", "Subscribe for measurements?"),
            QA.split("How long")[0],
            QA.replace("samples stored?", "<code>samples</code> stored?"),
            QA.replace("All measurements", "For measurements visit us before work. All measurements"),
            QA.replace("When are", "Call now at team@example.org. When are"),
            TR_QA.replace("Örnekler ne kadar", "Hemen satın al! Örnekler ne kadar"),
            TR_QA.replace("Ölçümler hangi", "<a href='#jump'>Ölçümler</a> hangi"),
            TR_QA.replace("<p>Örnekler", "<aside><p>Örnekler") + "</aside>",
        ):
            with self.subTest(section=part[:95]):
                self.assertFalse(recovered(part))

    def test_question_cannot_recruit_a_promotion_or_another_article(self):
        for part in (QA.replace("</h2>", "</h2><button>Donate now</button>"),
                     QA.replace("<p>All measurements", "</article><article><p>All measurements"),
                     "<form>" + QA + "</form>", "<footer>" + TR_QA + "</footer>"):
            with self.subTest(section=part[:80]):
                self.assertFalse(recovered(part))

    def test_recovery_does_not_change_default_html_mode(self):
        self.assertFalse(any("article_questions" in d.evidence
                             for d in filter_document(source(QA), input_format="html").decisions))
