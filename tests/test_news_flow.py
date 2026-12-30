"""Reader discussions and linked panels should stay separate from the surrounding report."""

import unittest

from klaryon import filter_document, filter_markdown


A = "The field notes describe how local volunteers counted visitors to the reading room during the first week of winter."
B = "Each group arrived at a different time so that the team could compare changes throughout the entire afternoon."
C = "The results of the survey will be presented to the neighborhood committee after all of the reports have been collected."
X = "A look inside the new exhibition at the museum"
Y = "Students make plans for the summer concert series"


def extract(source):
    return filter_document(source, input_format="html", article_body=True)


def removed(source):
    return [d.block.text for d in extract(source).decisions if d.reasons == ("related_links",)]


def single(label, title):
    return f'<div><p>{label}</p><a href="/story">{title}</a></div>'


def links(label, a=X, b=Y):
    return (f'<div><h3>{label}</h3><ul><li><a href="/a">{a}</a></li>'
            f'<li><a href="/b">{b}</a></li></ul></div>')


def news(tr):
    """Exercise news controls with small in-memory elements and no saved page."""
    if tr:
        title = "Gözlem ekibi yeni haritayı tanıttı"
        first = "Mahallede yaşayan gönüllüler ayın ilk gününde kıyı boyunca yaptıkları yürüyüş sırasında geçtikleri yolların durumunu defterlerine kaydetti."
        middle = "Bu yıl hiç kapanmayan 32 geçit, yapılan ölçümler tamamlanınca yeni bir çalışma ile güncellendi."
        last = "Araştırmacılar doğu yakasındaki geçiş noktalarının günlük kullanımını incelemek üzere üç ekip oluşturdu."
        label, ad, discussion = "Çok Okunan Haberler", "Reklam", "Yorumlar"
        x, y = "Bahçedeki fidanların dikimi tamamlandı", "Yeni otobüs hattı bu hafta açılıyor"
        reply = "Rota konusunda farklı bir görüşüm var ve bunu toplantıda anlatmak istiyorum."
    else:
        title = "Survey team presents the new map"
        first, middle, last = A, B.replace("a different time", "one of 32 different times"), C
        label, ad, discussion = "Most Read Local Stories", "Advertisement", "Comments"
        x, y = X, Y
        reply = "I had a different idea for this event and would like to explain it at the meeting."
    tail = ("Yeni harita bölgeyi ilk kez gezecek öğrencilerin yönlerini daha kolay bulmasına yardımcı olacak."
            if tr else "Some visitors will need a little more time to learn how to follow the new signs in the rooms.")
    html = (
        f'<main><article><h1>{title}</h1><p>{first}</p>'
        f'<section class="ad-slot"><h3>{ad}</h3></section><p>{middle}</p>'
        f'{links(label, x, y)}<p>{last}</p><p>{tail}</p></article>'
        f'<section class="comments"><h2>{discussion}</h2><p>{reply}</p></section>\n</main>'
    )
    return html, "\n\n".join((f"# {title}", first, middle, last, tail))


def page(items):
    return f"<article><p>{A}</p><p>{B}</p>{items}<p>{C}</p></article>"


class ArticleFlowTests(unittest.TestCase):
    def test_news_panels_reconnect_the_article_and_keep_the_conclusion(self):
        for language, label in (("tr", "İLGİLİ HABERLER"), ("en", "Related Articles")):
            html, expected = news(language == "tr")
            for name in ("", "related-news", "related-stories", "ilgili-haberler", "haber-icerik",
                         "article-related", "related-posts", "news-box", "benzerhaberler"):
                sample = html.replace("<div>", f'<div class="{name}">', 1)
                sample = sample.replace("Çok Okunan Haberler", label).replace("Most Read Local Stories", label)
                with self.subTest(language=language, name=name):
                    doc = filter_markdown(sample)
                    self.assertEqual(doc.markdown, expected)
                    self.assertIn("32", doc.body.text)
                    self.assertEqual(len([d for d in doc.body.decisions if d.reasons == ("article_comments",)]), 2)

    def test_last_paragraph_before_an_external_discussion(self):
        for tr in (False, True):
            html, expected = news(tr)
            short, _, _ = expected.rpartition("\n\n")
            title = expected.split("\n\n")[-1]
            sample = html.replace(f"<p>{title}</p>", "")
            with self.subTest(tr=tr):
                self.assertEqual(filter_markdown(sample).markdown, short)
                self.assertNotIn("article_comments", {
                    d.reasons[0] for d in extract(sample.replace('class="comments"', 'class="notes"')).decisions
                })

    def test_closed_panel_needs_distinct_headlines_and_no_citations(self):
        for label in ("Most Read World Stories", "Çok Okunan Haberler", "More Coverage", "Editörün Seçimi"):
            src = page(links(label))
            with self.subTest(label=label):
                self.assertIn(label, removed(src))
                self.assertEqual(extract(src).text, "\n\n".join((A, B, C)))
                for a, b in ((Y, X), (Y, "DOI 10.5000 Local library survey"),
                             ("</ul></div>", "</ul>"), (Y, f"<code>{Y}</code>")):
                    self.assertNotIn(label, removed(src.replace(a, b)))
        self.assertNotIn("Research references", removed(page(links("Research references"))))

    def test_a_bare_reference_needs_a_second_related_box(self):
        for a, b in (("Related:", "SEE:"), ("İlgili haber:", "Bakınız:")):
            src = f"<main><p>{A}</p>{single(a, X)}<p>{B}</p>{single(b, Y)}<p>{C}</p></main>"
            with self.subTest(label=b):
                self.assertEqual(removed(src), [a, b])
                self.assertNotIn(b, removed(src.replace(single(a, X), "")))
                self.assertNotIn(b, removed(src.replace(Y, X)))
                self.assertNotIn(b, removed(src.replace(Y, "A journal report by the research team et al.")))

    def test_a_bold_label_requires_a_new_section_and_links_only(self):
        label = "<p><strong>Related:</strong></p>"
        items = links("More Coverage").partition("</h3>")[2].removesuffix("</div>")
        src = page(label + items + "<h4>Results</h4>")
        self.assertIn("Related:", removed(src))
        self.assertEqual(extract(src).text, "\n\n".join((A, B, "Results", C)))
        for needle, change in (("<h4>Results</h4>", ""), ("<strong>", ""), (Y, "See also"),
                               ("Related:", "Sources:"), ("</a></li>", "</a> More details about the study.</li>")):
            self.assertNotIn("Related:", removed(src.replace(needle, change)))

    def test_duplicate_recommendation_beside_an_ad_needs_both_signals(self):
        group = f'<div><h4>Recommended</h4><a href="/story">{X}</a></div>'
        src = page(group + "<p>Advertisement</p>").replace("</article>", group + "</article>")
        labels = [d for d in extract(src).decisions if d.block.text == "Recommended"]
        self.assertEqual(len(labels), 2)
        self.assertTrue(all(d.action == "review" and "article_link_box" in d.evidence for d in labels))
        self.assertEqual(extract(src).text, "\n\n".join((A, B, C)))
        self.assertNotIn("Recommended", removed(src.replace("Advertisement", "Methodology")))
        self.assertNotIn("Recommended", removed(src.replace(X, Y, 1)))

    def test_editorial_notes_are_ambiguous_even_with_a_familiar_title(self):
        for label, attr in (("İlgili yazılar", 'class="yazi-dipnotlar"'),
                            ("Related Articles", 'id="article-references"'),
                            ("Most Read Stories", 'class="notes"')):
            src = page(links(label).replace("<div>", f"<div {attr}>"))
            with self.subTest(label=label):
                self.assertFalse(any("article_link_box" in d.evidence for d in extract(src).decisions))

    def test_a_discussion_can_be_the_page_content(self):
        for language in ("en", "tr"):
            src, _ = news(language == "tr")
            for before, after in (('class="comments"', 'class="content"'), ("<h1>", "<h2>"),
                                  ("</article>", "</article><article><p>Another article.</p></article>"),
                                  ("</p></section>", "</p><pre><code>return x</code></pre></section>"),
                                  ("</p></section>", "</p>"), ("</section>\n</main>", "</section><p>Next item</p>\n</main>")):
                with self.subTest(language=language, after=after):
                    self.assertIn(before, src)
                    revised = src.replace(before, after)
                    self.assertFalse(any(d.reasons == ("article_comments",) for d in extract(revised).decisions))
        comments = f'<main><section class="comments"><h2>Comments</h2><p>{A}</p><p>{B}</p></section></main>'
        self.assertIn(B, extract(comments).text)
