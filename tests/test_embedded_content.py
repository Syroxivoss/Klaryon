"""Article paragraphs shipped only in page data, and collapsed disclosure panels."""

import json
import unittest

from klaryon import filter_document
from klaryon.disclosure import reveal_hidden_runs, reveal_panels
from klaryon.embedded import restore_embedded

EN = [
    "Hennepin County reduced the number of people living on its streets by more than a third in two years.",
    "In 2017 the county was home to hundreds of people who had been without housing for more than a year.",
    "Over the next six years more than fifteen hundred residents moved into permanent housing with support.",
    "The program pairs each resident with a case worker who stays in contact long after the move.",
    "Officials say the hardest part is finding landlords willing to rent to people with past evictions.",
    "Several buildings were bought outright by the county and turned into single room apartments.",
    "Each unit has its own kitchen, and residents sign a regular lease with the same rights as other tenants.",
    "Advocates warn that rising rents could undo the progress if the county cannot keep adding units.",
]
TR = [
    "Belediye, sokakta yaşayan insan sayısını iki yılda üçte birden fazla azalttığını açıkladı.",
    "Program kapsamında her kişiye taşındıktan sonra da görüşmeye devam eden bir sosyal çalışmacı atanıyor.",
    "Yetkililere göre en zor kısım, geçmişte tahliye kararı almış kişilere ev kiralayacak mülk sahiplerini bulmak.",
    "Bazı binalar doğrudan belediye tarafından satın alınarak tek odalı dairelere dönüştürüldü.",
    "Her dairenin kendi mutfağı var ve sakinler diğer kiracılarla aynı haklara sahip bir sözleşme imzalıyor.",
    "Uzmanlar, kiraların yükselmesi durumunda bu ilerlemenin tersine dönebileceği konusunda uyarıyor.",
    "Belediye önümüzdeki yıl iki yeni bina daha satın almayı planlıyor ve başvurular şimdiden başladı.",
]
# The missing part must be long enough to indicate a truncated body.
EN += [f"Resident number {n} described the first night indoors as quiet, safe and strange after years outside." for n in range(1, 6)]
TR += [f"{n} numaralı sakin, yıllar sonra içeride geçirdiği ilk geceyi sessiz, güvenli ve tuhaf diye anlattı." for n in range(1, 9)]
FILLER = "x" * 2500


def _tree(paragraphs):
    nodes = [{"type": "paragraph", "data": {}, "content": [{"type": "text", "value": p}]} for p in paragraphs]
    return {"props": {"story": {"body": {"content": nodes}}, "padding": FILLER}}


def _page(paragraphs, shown=3, data=None):
    visible = "".join(f"<p class='para'>{p}</p>" for p in paragraphs[:shown])
    # Frameworks escape "</" inside script data so the element cannot end early.
    data = json.dumps(data if data is not None else _tree(paragraphs), ensure_ascii=False).replace("</", "<\\/")
    return (f"<html><body><main><article><h1>Housing</h1>{visible}<p><a href='/s'>Subscribe to read more</a></p>"
            f"</article></main><footer><a href='/t'>Terms</a></footer>"
            f"<script id='__NEXT_DATA__' type='application/json'>{data}</script></body></html>")


class EmbeddedParagraphTest(unittest.TestCase):
    def test_missing_paragraphs_follow_the_visible_opening(self):
        for paragraphs in (EN, TR):
            for article_body in (False, True):
                text = filter_document(_page(paragraphs), input_format="html", article_body=article_body).text
                for p in paragraphs:
                    self.assertIn(p, text)
                self.assertEqual(text.count(paragraphs[0]), 1)
                self.assertLess(text.index(paragraphs[2]), text.index(paragraphs[3]))

    def test_structured_data_article_body(self):
        data = {"@type": "NewsArticle", "articleBody": "\n".join(EN), "padding": FILLER}
        page = _page(EN, data=data).replace("application/json", "application/ld+json")
        self.assertIn(EN[-1], filter_document(page, input_format="html").text)

    def test_nothing_changes_without_a_truncated_visible_body(self):
        cases = (
            _page(EN, shown=len(EN)),                       # everything visible
            _page(EN, shown=0),                             # opening not visible
            _page(EN[:6], shown=3),                         # too little missing
            _page(EN).replace(EN[1], "A different second paragraph that does not match the data at all.", 1),
            _page(EN, data={"props": {"items": [{"type": "card", "text": p} for p in EN], "padding": FILLER}}),
            _page(EN).replace("'application/json'", "'text/plain'"),
        )
        for page in cases:
            self.assertEqual(restore_embedded(page), page)

    def test_invalid_or_partial_json_is_ignored(self):
        page = _page(EN).replace('"props"', '"props', 1)
        self.assertEqual(restore_embedded(page), page)

    def test_inserted_text_is_escaped(self):
        paragraphs = EN[:3] + [p + " <script>alert(1)</script> & more." for p in EN[3:]]
        out = restore_embedded(_page(paragraphs))
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt; &amp; more.", out)
        self.assertNotIn("<p>" + paragraphs[3], out)


ANSWER = "Most orders arrive within three to five working days after dispatch from our warehouse."


def _accordion(expanded="false", hide="style='overflow:hidden;display:none;height:0px'", controls="a1"):
    return (f"<main><h1>Questions</h1><p>Answers to common questions about delivery, returns and payment options.</p>"
            f"<h2><button type='button' aria-expanded='{expanded}' aria-controls='{controls}'>How long does delivery take?</button></h2>"
            f"<div class='collapse' {hide}><div role='region' id='a1'><p>{ANSWER}</p></div></div></main>")


class DisclosurePanelTest(unittest.TestCase):
    def test_collapsed_panel_text_is_kept(self):
        for hide in ("style='overflow:hidden;display:none;height:0px'", "hidden", "style='display: none !important'"):
            for article_body in (False, True):
                self.assertIn(ANSWER, filter_document(_accordion(hide=hide), input_format="html",
                                                      article_body=article_body).text)

    def test_panel_hidden_on_itself(self):
        page = _accordion(hide="").replace("<div role='region' id='a1'>", "<div role='region' id='a1' hidden>")
        self.assertIn(ANSWER, filter_document(page, input_format="html").text)

    def test_hidden_content_without_a_collapsed_control_stays_hidden(self):
        for page in (_accordion(controls="other"), _accordion().replace(" aria-controls='a1'", ""),
                     _accordion().replace("aria-expanded='false'", "data-state='closed'"),
                     _accordion().replace("id='a1'", "id='a1'></div><div id='a1'")):
            self.assertEqual(reveal_panels(page), page)
            self.assertNotIn(ANSWER, filter_document(page, input_format="html").text)

    def test_only_the_panel_and_its_wrapper_change(self):
        page = _accordion() + "<div style='display:none'><p>Unrelated hidden note that should stay out.</p></div>"
        out = reveal_panels(page)
        self.assertIn("style='display:none'><p>Unrelated", out)
        self.assertIn("style='overflow:hidden;height:0px'", out)

    def test_data_id_attributes_are_not_ids(self):
        page = _accordion().replace("id='a1'", "data-id='a1'")
        self.assertEqual(reveal_panels(page), page)


class HiddenParagraphRunTest(unittest.TestCase):
    _LEAD = "<p>The council met on Tuesday to review the plan for the harbor district and its new ferry terminal.</p>"

    def _page(self, paragraphs, gap="", hidden="style='display:none'"):
        body = "".join(f"<div class='locked' {hidden}><p>{p}</p></div>{gap}" for p in paragraphs)
        return f"<html><body><main><article><h1>Harbor plan</h1>{self._LEAD}{body}</article></main></body></html>"

    def test_a_split_hidden_body_is_shown(self):
        for paragraphs in (EN[2:], TR):
            page = self._page(paragraphs, gap="<div class='ad'><span>Advertisement</span></div>")
            for article_body in (False, True):
                text = filter_document(page, input_format="html", article_body=article_body).text
                for p in paragraphs:
                    self.assertIn(p, text)

    def test_a_short_aside_inside_the_run_is_shown(self):
        paragraphs = EN[2:6] + ["Pundits predict, fate laughs."] + EN[6:]
        text = filter_document(self._page(paragraphs), input_format="html").text
        self.assertIn("Pundits predict, fate laughs.", text)

    def test_hidden_answers_between_visible_questions_stay_hidden(self):
        body = "".join(f"<h3>Question {n} about the harbor plan?</h3><div style='display:none'><p>{p}</p></div>"
                       for n, p in enumerate(EN[2:]))
        page = f"<main><article><h1>Harbor plan</h1>{self._LEAD}{body}</article></main>"
        self.assertEqual(reveal_hidden_runs(page), page)

    def test_short_or_few_hidden_blocks_stay_hidden(self):
        for page in (self._page(EN[2:6]),                                  # four blocks
                     self._page([f"Item number {n} in the hidden menu" for n in range(8)]),
                     self._page(EN[2:], hidden="class='locked'")):          # not hidden at all
            self.assertEqual(reveal_hidden_runs(page), page)


if __name__ == "__main__":
    unittest.main()
