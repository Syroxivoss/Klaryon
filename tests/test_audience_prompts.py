"""Standalone engagement prompts have both direct language and structural evidence."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


ARTICLE = (
    "<p>The research team measured the sediment under the bridge after several weeks of heavy rain in the valley.</p>"
    "<p>Before dawn they returned to collect a second sample and checked the readings in the nearby village.</p>"
    "<p>The lower layer contained river sand as well as tiny fragments of the rock found along the eastern bank.</p>"
    "<p>The next measurements will help determine how long it takes for water to move between the two sites.</p>"
)
TURKISH = (
    "<p>İlkbahar yağmurlarının ardından köprünün altındaki tortuyu ölçmek için kasabanın doğu sınırına gittik.</p>"
    "<p>Güneş doğmadan dere yatağına dönen araştırmacılar ikinci bir örnek alıp ilk ölçümleri yeniden kontrol etti.</p>"
    "<p>Alt katmanda kumla birlikte karşı kıyıdaki kayalardan kopmuş çok küçük taş parçaları da bulunuyordu.</p>"
    "<p>Sonraki ölçümler suyun iki nokta arasında ne kadar zamanda hareket ettiğini anlamamıza yardımcı olacak.</p>"
)
CALL = 'If you enjoyed this report, <a href="/news">subscribe to our newsletter</a> and follow us on social media!'
CALL_TR = 'Bu yazıyı beğendiyseniz <a href="/bulten">bültenimize abone olun</a> ve bizi takip edin!'
REPLY = "Did you visit the river? Please share your experiences in the comments below!"
REPLY_TR = "Dereyi daha önce gördünüz mü? Yorumlarda görüşlerinizi paylaşın!"


def story(text, body=ARTICLE):
    return f"<article>{body}<p>{text}</p></article>"


def read(html):
    return filter_document(html, input_format="html", article_body=True)


class PromptTests(unittest.TestCase):
    def test_localized_audience_request_and_comment_prompt(self):
        for body, call, response in ((ARTICLE, CALL, REPLY), (TURKISH, CALL_TR, REPLY_TR)):
            source = story(call + "</p><p>" + response, body)
            result = read(source)
            self.assertEqual(result.text, read(f"<article>{body}</article>").text)
            self.assertEqual([d.reasons for d in result.decisions[-2:]],
                             [("article_promotion",), ("article_comments",)])
            self.assertTrue(all(d.action == "review" for d in result.decisions[-2:]))
            before, default, article = comparison_decisions(source, "html")
            self.assertEqual(article, result.decisions)
            for other in (before, default):
                self.assertFalse(any("publisher_notice" in d.evidence for d in other))

    def test_free_course_invitation_at_end(self):
        offer = 'Never miss our coastal updates. Sign up for our free <a href="/learn">coastal course</a> today!'
        self.assertIn("publisher_notice", read(story(offer)).decisions[-1].evidence)

    def test_retain_evidence_and_ordinary_mentions(self):
        for example in (
            CALL.replace("this report", "this 2025 report"),
            CALL.replace("this report", "this report with <code>x = 2</code>"),
            CALL.replace("this report", "this report by river@example.org"),
            CALL.replace("subscribe", "do not subscribe"),
            CALL.replace("and follow us on social media", "at the end of the season"),
            CALL.replace('<a href="/news">', "").replace("</a>", ""),
            CALL.replace("subscribe to our newsletter", "“subscribe to our newsletter”"),
            CALL_TR.replace("abone olun", "asla abone olmayın"),
            "Local residents can subscribe to the official updates and follow us on the field trip.",
        ):
            with self.subTest(example=example):
                self.assertNotIn("publisher_notice", read(story(example)).decisions[-1].evidence)
        self.assertNotIn("publisher_notice", read(story(CALL, body="")).decisions[-1].evidence)
        middle = read(f"<article>{ARTICLE}<p>{CALL}</p>{TURKISH}</article>")
        self.assertNotIn("publisher_notice", middle.decisions[4].evidence)

    def test_do_not_extend_a_panel_into_the_next_fact(self):
        next_line = "Did you collect 23 samples? Please share your experiences in the comments below!"
        result = read(story(CALL + "</p><p>" + next_line))
        self.assertIn(next_line, result.text)
