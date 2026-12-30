"""Keep site notices separate from similar sentences in the article itself."""

import unittest

from klaryon import filter_document


INTRO = (
    "<p>The committee asked several different groups to compare their records after the meeting ended.</p>"
    "<p>Over the summer the volunteers read every available report and marked the missing sections.</p>"
)
ENDING = "<p>Toward the end of the project the group published a detailed account of what they found.</p>"
TITLE = "<h1>Collecting the reports</h1>"
CREDITS = '<p class="byline">Written by the science desk.</p>'
LINK = '<h2><a href="/">Main page</a></h2>'
FEE = "We may receive a small commission when you buy through our links on this page."
NOTICE = "Notice: We are currently reviewing new comments to prevent spam."


def page(tail, *, start=TITLE + INTRO + ENDING, table=False):
    if table:
        return f'<table role="presentation"><tr><td>{start}{tail}</td></tr></table>'
    return f"<article>{start}{tail}</article>"


def disclosure(text=FEE, label="link-disclosure"):
    return f'<div class="{label}">{text}</div>'


def read(html):
    return filter_document(html, input_format="html", article_body=True)


def notices(html):
    return [(d.block.text, d.reasons[0]) for d in read(html).decisions
            if d.action == "review" and d.reasons[0] in {"article_comments", "article_promotion"}]


class ClosingNoticeTests(unittest.TestCase):
    def test_marked_purchase_disclosure_ends_the_article(self):
        for label in ("link-disclosure", "affiliate_notice", "commission-notice"):
            for text in (
                FEE, "Our editors can earn an affiliate commission if you purchase via links in this story.",
                "Bu yazıdaki bağlantılar üzerinden alışveriş yaparsanız komisyon alabiliriz.",
                "Si compras a través de los enlaces de este artículo, podemos recibir una comisión.",
                "Si vous achetez via les liens de cet article, nous pouvons recevoir une commission.",
                "Se comprar através dos links deste artigo, podemos receber uma comissão.",
                "Wenn Sie über die Links in diesem Artikel einkaufen, erhalten wir möglicherweise eine Provision.",
            ):
                with self.subTest(label=label, text=text):
                    html = page(disclosure(text, label))
                    self.assertEqual(notices(html), [(text, "article_promotion")])
                    self.assertEqual(read(html).text, read(page("")).text)

    def test_labels_and_individual_terms_are_insufficient(self):
        for tail in (
            disclosure(label="item"), disclosure() + ENDING,
            disclosure(f"<p>{FEE}</p>{ENDING}"), disclosure(f"<q>{FEE}</q>"),
            disclosure(FEE.replace("may", "may not")), disclosure(FEE.replace("small", "5%")),
            disclosure(FEE + " Contact the office for details."), disclosure(f'<a href="/terms">{FEE}</a>'),
            disclosure(f"<code>{FEE}</code>"), f"<blockquote>{disclosure()}</blockquote>",
        ):
            with self.subTest(tail=tail):
                self.assertEqual(notices(page(tail)), [])
        for start in (TITLE, INTRO.split("</p>")[0] + "</p>", ENDING * 2):
            self.assertEqual(notices(page(disclosure(), start=start)), [])
        self.assertIn(FEE, read(page(disclosure(label="other"))).text)
        self.assertIn(FEE, filter_document(page(disclosure()), input_format="html").text)

    def test_postscript_after_a_credit(self):
        for text in (
            NOTICE, "Note: We will be temporarily screening comments due to excessive spam.",
            "Uyarı: Spam nedeniyle yeni yorumları geçici olarak denetliyoruz.",
            "Aviso: Estamos moderando temporalmente todos los comentarios para reducir el spam.",
            "Attention: Nous modérons temporairement les commentaires pour limiter le spam.",
            "Aviso: Estamos moderando temporariamente os comentários para reduzir o spam.",
            "Hinweis: Wir prüfen vorübergehend alle Kommentare, um Spam zu reduzieren.",
        ):
            for table, last in ((False, ""), (True, ""), (True, LINK)):
                with self.subTest(table=table, text=text, last=last):
                    html = page(CREDITS + f"<p>{text}</p>" + last, table=table)
                    self.assertEqual(notices(html), [(text, "article_comments")])
                    self.assertEqual(read(html).text, read(page(CREDITS, table=table)).text)

    def test_a_detached_tail_stays_in_review(self):
        html = page(CREDITS.replace("desk.", "desk") + f"<p>{NOTICE}</p>")
        self.assertEqual([d.action for d in read(html).decisions[-2:]], ["review", "review"])
        self.assertNotIn(NOTICE, read(html).text)

    def test_reject_ordinary_reporting_and_continuations(self):
        for table in (True, False):
            for text in (
                f"An example from the report: {NOTICE}", NOTICE + " There are other problems.",
                NOTICE.replace("new", "15"), NOTICE.replace("reviewing", "not reviewing"),
                f"<q>{NOTICE}</q>", f'<a href="/policy">{NOTICE}</a>', f"<code>{NOTICE}</code>",
            ):
                with self.subTest(table=table, text=text):
                    self.assertEqual(notices(page(CREDITS + f"<p>{text}</p>", table=table)), [])
            body = f"<p>{NOTICE}</p>"
            for extra in ("<div>Final report</div>", "<blockquote>Evidence</blockquote>",
                          "<ul><li>Source</li></ul>", "<pre>exit()</pre>", "More detail"):
                for link in ("", LINK):
                    with self.subTest(table=table, extra=extra, link=link):
                        self.assertEqual(notices(page(CREDITS + body + link + extra, table=table)), [])
            for tail in (body, CREDITS + body + ENDING, CREDITS + body + LINK + ENDING,
                         CREDITS + INTRO + body, CREDITS + body + "<h2>Follow-up</h2>"):
                with self.subTest(table=table, tail=tail):
                    self.assertEqual(notices(page(tail, table=table)), [])
            self.assertEqual(notices(page(CREDITS + body, table=table, start=INTRO + ENDING)), [])
            self.assertIn(NOTICE, filter_document(page(CREDITS + body, table=table), input_format="html").text)

    def test_table_credit_and_three_other_paragraphs_must_share_one_cell(self):
        body = f"<p>{NOTICE}</p>"
        self.assertEqual(notices(page(CREDITS + body, start=TITLE + INTRO, table=True)), [])
        self.assertEqual(notices(page(CREDITS + "</td><td>" + body, table=True)), [])
        source = page(CREDITS + body, table=True)
        for html in (source.replace("presentation", "grid"), source.replace("<tr>", "<tr><th>Data</th>"),
                     source.replace("</table>", ""), source.replace("</table>", "<tr><td>More</td></tr></table>")):
            self.assertEqual(notices(html), [])
