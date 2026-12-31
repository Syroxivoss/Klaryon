"""Documentation landing pages, hidden page shells and postponed streamed segments."""

import unittest

from klaryon import filter_document, quality
from klaryon.disclosure import reveal_page_shell, reveal_tabs
from klaryon.streaming import reveal_segments

CARDS_EN = [
    ("Build user interfaces", "The interface toolkit simplifies layout work with less code and live previews of every screen."),
    ("Write in a modern language", "Most of the top applications use this language because it is concise, safe and fully supported."),
    ("Use the shared libraries", "The suite of libraries implements common patterns so you can focus on the code that matters to you."),
    ("Test before you ship", "Testing guidance explains how to check every layer of an application before it reaches real users."),
]
CARDS_TR = [
    ("Arayüz oluşturun", "Arayüz araç takımı, daha az kodla ve her ekranın canlı önizlemesiyle düzen işini kolaylaştırır."),
    ("Modern bir dil kullanın", "Önde gelen uygulamaların çoğu bu dili kullanır çünkü kısa, güvenli ve tam olarak desteklenir."),
    ("Ortak kütüphaneleri kullanın", "Kütüphane paketi yaygın kalıpları uygular, böylece önemli olan koda odaklanabilirsiniz."),
    ("Yayından önce test edin", "Test rehberi, bir uygulamanın her katmanını gerçek kullanıcılara ulaşmadan önce nasıl denetleyeceğinizi anlatır."),
]
INTRO_EN = "Start here to learn the platform, from your first project to a published application used by many people."
INTRO_TR = "Platformu öğrenmeye buradan başlayın; ilk projenizden birçok kişinin kullandığı yayımlanmış bir uygulamaya kadar."


def _landing(intro, cards, action="Learn more"):
    body = "".join(
        f"<h3><a href='/guide/{i}'>{title}</a></h3><p>{text}</p><p><a href='/guide/{i}/start'>{action}</a></p>"
        for i, (title, text) in enumerate(cards))
    return ("<html><body><header><nav><a href='/'>Home</a> <a href='/docs'>Docs</a> <a href='/blog'>Blog</a></nav>"
            f"</header><main><h1>Get started</h1><p>{intro}</p>{body}</main>"
            "<footer><a href='/terms'>Terms</a> <a href='/privacy'>Privacy</a></footer></body></html>")


class DocumentationCardTest(unittest.TestCase):
    def test_card_descriptions_are_kept_in_both_languages(self):
        for intro, cards in ((INTRO_EN, CARDS_EN), (INTRO_TR, CARDS_TR)):
            text = filter_document(_landing(intro, cards), input_format="html", article_body=True).text
            for _, description in cards:
                self.assertIn(description, text)
            self.assertNotIn("Learn more", text)
            self.assertNotIn("Privacy", text)

    def test_card_titles_are_kept_with_their_descriptions(self):
        for intro, cards in ((INTRO_EN, CARDS_EN), (INTRO_TR, CARDS_TR)):
            result = filter_document(_landing(intro, cards), input_format="html", article_body=True)
            for title, description in cards:
                self.assertIn(title + "\n\n" + description, result.text)
            self.assertIn("card_title", {e for d in result.decisions for e in d.evidence})

    def test_span_reaches_back_across_earlier_cards(self):
        # Later cards carry the longest descriptions, so the span starts there
        # and must extend back across the earlier titles and the introduction.
        cards = [(t, d if i < 2 else f"{d} {d}") for i, (t, d) in enumerate(CARDS_EN)]
        body = "".join(f"<h3><a href='/g/{i}'>{t}</a></h3><p>{d}</p>" for i, (t, d) in enumerate(cards))
        page = ("<html><body><main><h1>Writing workflows</h1>"
                f"<p>{INTRO_EN}</p>{body}</main><footer><a href='/terms'>Terms</a></footer></body></html>")
        text = filter_document(page, input_format="html", article_body=True).text
        self.assertIn(INTRO_EN, text)
        for _, description in cards:
            self.assertIn(description, text)

    def test_two_linked_headings_stay_in_review(self):
        result = filter_document(_landing(INTRO_EN, CARDS_EN[:2]), input_format="html", article_body=True)
        self.assertNotIn("card_title", {e for d in result.decisions for e in d.evidence})

    def test_teaser_grid_beside_a_longer_article_is_not_neutral(self):
        article = "".join(
            f"<p>The council met for the {n} time this year and debated the new transport budget in detail, "
            "with residents speaking on both sides of the proposal for several hours.</p>" for n in
            ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth"))
        teasers = "".join(f"<h3><a href='/story/{i}'>{t}</a></h3><p>{d}</p>" for i, (t, d) in enumerate(CARDS_EN))
        page = (f"<html><body><article><h1>Council budget</h1>{article}"
                f"<h2>More stories</h2>{teasers}</article></body></html>")
        found = []
        original = quality._card_links

        def spy(rows, skip):
            result = original(rows, skip)
            found.append(result)
            return result

        quality._card_links = spy
        try:
            text = filter_document(page, input_format="html", article_body=True).text
            landing = filter_document(_landing(INTRO_EN, CARDS_EN), input_format="html", article_body=True).text
        finally:
            quality._card_links = original
        self.assertIn("eighth time", text)
        self.assertIn(CARDS_EN[0][1], landing)
        self.assertEqual(found[0], set())
        self.assertTrue(found[-1])

    def test_two_cards_are_not_a_grid(self):
        page = _landing(INTRO_EN, CARDS_EN[:2])
        reference = _landing(INTRO_EN, CARDS_EN[:2], action="Learn more")
        self.assertEqual(filter_document(page, input_format="html", article_body=True).text,
                         filter_document(reference, input_format="html", article_body=True).text)


def _shell(style, inner_style="display:block"):
    paragraphs = "".join(f"<p>{text}</p>" for _, text in CARDS_EN)
    return (f"<html><body><div id='app'><div style='{style}'><div style='{inner_style}'>"
            f"<article><h1>Guide</h1>{paragraphs}</article></div></div></div></body></html>")


class PageShellTest(unittest.TestCase):
    def test_outer_wrapper_hidden_until_scripts_load_is_shown(self):
        page = _shell("visibility:hidden;min-height:100vh")
        self.assertNotIn("visibility:hidden", reveal_page_shell(page))
        text = filter_document(page, input_format="html", article_body=True).text
        for _, description in CARDS_EN:
            self.assertIn(description, text)

    def test_wrapper_removed_from_layout_stays_hidden(self):
        page = _shell("display:none")
        self.assertEqual(reveal_page_shell(page), page)
        self.assertEqual(filter_document(page, input_format="html", article_body=True).text, "")

    def test_shell_below_a_removed_wrapper_stays_hidden(self):
        page = _shell("display:block", inner_style="display:none")
        page = page.replace("<div style='display:none'>", "<div style='display:none'><div style='visibility:hidden'>", 1)
        page = page.replace("</article>", "</article></div>", 1)
        self.assertEqual(reveal_page_shell(page), page)

    def test_hidden_element_after_text_is_unchanged(self):
        page = ("<html><body><p>Visible introduction.</p><div style='visibility:hidden'>"
                "<p>Secret draft text.</p></div></body></html>")
        self.assertEqual(reveal_page_shell(page), page)


class PostponedSegmentTest(unittest.TestCase):
    def test_letter_ids_and_postponed_placeholders_move(self):
        cards = "".join(f"<li>{text}</li>" for _, text in CARDS_TR)
        page = ("<html><body><main><h1>Ürün özellikleri</h1><template id=\"P:2e\"></template></main>"
                f"<div hidden id=\"S:2e\"><ul>{cards}</ul></div>"
                "<script>$RS(\"S:2e\",\"P:2e\")</script></body></html>")
        moved = reveal_segments(page)
        self.assertNotIn('id="S:2e"', moved)
        self.assertNotIn('P:2e"></template>', moved)
        self.assertLess(moved.index(CARDS_TR[0][1]), moved.index("</main>"))
        text = filter_document(page, input_format="html").text
        for _, description in CARDS_TR:
            self.assertIn(description, text)

    def test_unmatched_postponed_segment_stays_hidden(self):
        page = ("<html><body><main><h1>Title</h1><p>Visible text stays here for the reader.</p></main>"
                "<div hidden id=\"S:9z\"><p>Never placed.</p></div></body></html>")
        self.assertEqual(reveal_segments(page), page)


FEATURES_EN = [
    "Solid alder body with a gloss polyurethane finish and a modern C shaped maple neck.",
    "Three single coil pickups with a five way switch for a wide range of classic tones.",
    "Two point tremolo with bent steel saddles keeps the tuning stable during long sets.",
    "Vintage style tuners and a synthetic bone nut make string changes quick and simple.",
]
FEATURES_TR = [
    "Masif kızılağaç gövde parlak bir cila ve modern C profilli akçaağaç sap ile geliyor.",
    "Üç tek bobinli manyetik ve beş konumlu anahtar geniş bir klasik ton yelpazesi sunuyor.",
    "Bükülmüş çelik eyerli iki noktalı tremolo uzun çalışlarda akordu sabit tutuyor.",
    "Klasik tarz burgular ve sentetik kemik eşik tel değişimini hızlı ve kolay hale getiriyor.",
]
REVIEWS_EN = [
    "I have owned this guitar for a year and it still plays beautifully every single day.",
    "The frets arrived perfectly smooth and the neck feels great in my hands for hours.",
    "Shipping was fast, although the strings that came with it were not very good at all.",
]
REVIEWS_TR = [
    "Bu gitarı bir yıldır kullanıyorum ve hâlâ her gün harika bir şekilde çalıyor.",
    "Perdeler kusursuz geldi ve sap saatlerce elimde çok rahat hissettiriyor.",
    "Kargo hızlıydı, ancak gitarla birlikte gelen teller pek iyi değildi.",
]


def _product(features, heading, summary, reviews, dated=("Alex 09.08.2024", "Sam 18.02.2025", "Kim 03.03.2025")):
    items = "".join(f"<li>{f}</li>" for f in features)
    posts = "".join(f"<p>{who}</p><p>{text}</p>" for who, text in zip(dated, reviews))
    head = f"<p>{summary}</p>" if summary else ""
    about = "".join(f"<p>{f} {f}</p>" for f in features[:2])
    return ("<html><body><main><h1>Electric guitar</h1>" + about + "<ul>" + items + "</ul>"
            f"<h2>{heading}</h2>{head}{posts}</main></body></html>")


class CustomerReviewTest(unittest.TestCase):
    def test_rated_review_section_goes_to_review(self):
        for features, heading, summary, reviews in (
                (FEATURES_EN, "Customer reviews", "4.6 out of 5 stars", REVIEWS_EN),
                (FEATURES_TR, "Müşteri yorumları", "5 üzerinden 4,6", REVIEWS_TR)):
            result = filter_document(_product(features, heading, summary, reviews),
                                     input_format="html", article_body=True)
            for feature in features:
                self.assertIn(feature, result.text)
            for review in reviews:
                self.assertNotIn(review, result.text)
            # The section stays out of the main span; the post-pass remains a fallback.
            sent = [d for d in result.decisions if d.block.text in reviews]
            self.assertEqual({d.action for d in sent}, {"review"})
            self.assertTrue({d.reasons for d in sent} <= {("customer_reviews",), ("detached_from_body",)})

    def test_dated_reviewer_lines_confirm_the_section(self):
        result = filter_document(_product(FEATURES_EN, "8 Reviews", "", REVIEWS_EN),
                                 input_format="html", article_body=True)
        for review in REVIEWS_EN:
            self.assertNotIn(review, result.text)

    def test_press_quotes_without_ratings_stay(self):
        quotes = [f"\u201c{t}\u201d" for t in REVIEWS_EN]
        page = _product(FEATURES_EN, "Reviews", "", quotes, dated=("", "", ""))
        result = filter_document(page, input_format="html", article_body=True)
        self.assertNotIn("customer_reviews", {r for d in result.decisions for r in d.reasons})

    def test_baseline_mode_is_unchanged(self):
        page = _product(FEATURES_EN, "Customer reviews", "4.6 out of 5 stars", REVIEWS_EN)
        text = filter_document(page, input_format="html", mode="baseline").text
        self.assertIn(REVIEWS_EN[0], text)


def _tabs(panels, *, labelled=True, code=True):
    tabs = "".join(f'<button role="tab" id="t-{name}" aria-selected="{str(i == 0).lower()}">{name}</button>'
                   for i, (name, _) in enumerate(panels))
    body = ""
    for i, (name, sample) in enumerate(panels):
        hidden = "" if i == 0 else " hidden"
        label = f' aria-labelledby="t-{name}"' if labelled else ""
        inner = f"<pre><code>{sample}</code></pre>" if code else f"<p>{sample}</p>"
        body += f'<div role="tabpanel"{label}{hidden}>{inner}</div>'
    intro = "".join(f"<p>{t}</p>" for _, t in CARDS_EN[:2])
    return f"<html><body><main><h1>Send a message</h1>{intro}<div role='tablist'>{tabs}</div>{body}</main></body></html>"


SAMPLES = [("Python", "client.messages.create(body='Hello', to=number)"),
           ("Node.js", "client.messages.create({ body: 'Merhaba', to: number })"),
           ("Ruby", "client.messages.create(body: 'Hola', to: number)")]


class TabPanelTest(unittest.TestCase):
    def test_hidden_code_samples_of_a_tab_list_are_shown(self):
        page = _tabs(SAMPLES)
        self.assertNotIn(" hidden>", reveal_tabs(page))
        text = filter_document(page, input_format="html", article_body=True).text
        for _, sample in SAMPLES:
            self.assertIn(sample, text)

    def test_panels_without_code_stay_hidden(self):
        page = _tabs([("Warranty", "Two years of free parts and labor."), ("Shipping", "Ships in two days.")],
                     code=False)
        self.assertEqual(reveal_tabs(page), page)

    def test_panels_without_a_tab_stay_hidden(self):
        page = _tabs(SAMPLES, labelled=False)
        self.assertEqual(reveal_tabs(page), page)


def _chapters(intro, cards, container="div"):
    # Chapter descriptions on real guides run to two sentences.
    body = "".join(f"<p>/0{i + 1}</p><p><a href='/guide/{i}'>{title}</a></p><p>{text} {cards[i - 1][1]}</p>"
                   for i, (title, text) in enumerate(cards))
    return (f"<html><body><{container} class='page'><h1>Beginner guide</h1><p>{intro}</p>{body}</{container}>"
            "<footer><a href='/terms'>Terms</a></footer></body></html>")


class ChapterLineTest(unittest.TestCase):
    def test_linked_chapter_lines_do_not_split_the_guide(self):
        original = quality._card_links
        for intro, cards in ((INTRO_EN, CARDS_EN), (INTRO_TR, CARDS_TR)):
            found = []

            def spy(rows, skip):
                result = original(rows, skip)
                found.append({rows[i].block.text for i in result})
                return result

            quality._card_links = spy
            try:
                result = filter_document(_chapters(intro, cards), input_format="html", article_body=True)
            finally:
                quality._card_links = original
            self.assertEqual(found[0], {title for title, _ in cards})
            for _, description in cards:
                self.assertIn(description, result.text)
            # Each linked title sits under its chapter number above a kept description.
            self.assertIn(cards[0][0], result.text)

    def test_linked_headings_outside_main_are_not_cards(self):
        sections = "".join(f"<h2><a href='#s{i}'>{title}</a></h2><p>{text}</p>"
                           for i, (title, text) in enumerate(CARDS_EN))
        page = f"<html><body><div class='post'><h1>Guide</h1>{sections}</div></body></html>"
        found = []
        original = quality._card_links

        def spy(rows, skip):
            result = original(rows, skip)
            found.append(result)
            return result

        quality._card_links = spy
        try:
            filter_document(page, input_format="html", article_body=True)
        finally:
            quality._card_links = original
        self.assertEqual(found[0], set())


API_EN = [
    ("cache(func)", "Simple lightweight unbounded function cache, sometimes called memoize. It returns the same result as a bounded cache without a size limit, so it is smaller and faster."),
    ("partial(func, *args)", "Return a new partial object which when called will behave like func called with the positional arguments args. Later arguments are appended to the stored ones."),
    ("reduce(function, iterable)", "Apply a function of two arguments cumulatively to the items of an iterable, from left to right, so as to reduce the iterable to a single value."),
]
API_TR = [
    ("cache(func)", "Basit ve hafif, sınırsız bir işlev önbelleği sağlar. Boyut sınırı olmayan bir önbellekle aynı sonucu verir, bu yüzden daha küçük ve daha hızlıdır."),
    ("partial(func, *args)", "Çağrıldığında konumsal argümanlarla çağrılmış func gibi davranan yeni bir kısmi nesne döndürür. Sonraki argümanlar saklananlara eklenir."),
    ("reduce(function, iterable)", "İki argümanlı bir işlevi bir yinelenebilirin öğelerine soldan sağa birikimli olarak uygular ve onu tek bir değere indirger."),
]


def _reference(entries, wrap=True):
    rows = "".join(f"<dt>{name}<a class='headerlink' href='#f{i}'>¶</a></dt><dd>{'<p>' + text + '</p>' if wrap else text}</dd>"
                   for i, (name, text) in enumerate(entries))
    return ("<html><body><div class='sidebar'><a href='/'>Home</a> <a href='/lib'>Library</a></div>"
            f"<div class='body'><h1>functools</h1><dl>{rows}</dl></div></body></html>")


class DefinitionParagraphTest(unittest.TestCase):
    def test_paragraphs_inside_definitions_are_prose(self):
        for entries in (API_EN, API_TR):
            result = filter_document(_reference(entries), input_format="html", article_body=True)
            kinds = {d.block.text: d.block.kind for d in result.decisions}
            for _, text in entries:
                self.assertEqual(kinds[text], "paragraph")
                self.assertIn(text, result.text)

    def test_bare_definition_text_stays_a_list_item(self):
        result = filter_document(_reference(API_EN, wrap=False), input_format="html", article_body=True)
        kinds = {d.block.text: d.block.kind for d in result.decisions}
        for _, text in API_EN:
            self.assertEqual(kinds[text], "list")


READING_EN = [("Tuning your database server", "Greg Smith and Robert Treat"),
              ("Replacing slow loops", "Joel Burton"),
              ("Hardware performance tuning", "Bruce Momjian"),
              ("Understanding query plans", "Craig Kerstiens")]
READING_TR = [("Veritabanı sunucusunu ayarlamak", "Ayşe Yılmaz"),
              ("Yavaş döngüleri değiştirmek", "Mehmet Demir"),
              ("Donanım performans ayarı", "Zeynep Kaya"),
              ("Sorgu planlarını anlamak", "Ali Şahin")]


def _reading(items, word="by"):
    first = items[0]
    rows = f"<li>{first[0]} {word} {first[1]}, an overview of the main settings</li>"
    rows += "".join(f"<li><a href='https://example.org/{i}'>{t}</a> {word} {a}</li>" for i, (t, a) in enumerate(items[1:]))
    prose = "".join(f"<p>{t}</p>" for _, t in CARDS_EN[:2])
    return f"<html><body><main><h1>Performance</h1>{prose}<h2>Guides</h2><ul>{rows}</ul>{prose}</main></body></html>"


class ReadingListTest(unittest.TestCase):
    def test_linked_titles_with_author_credits_are_kept(self):
        for items, word in ((READING_EN, "by"), (READING_TR, "yazan:")):
            result = filter_document(_reading(items, word), input_format="html", article_body=True)
            for title, author in items[1:]:
                self.assertIn(f"{title} {word} {author}", result.text)

    def test_linked_titles_without_credits_stay_in_review(self):
        page = _reading(READING_EN).replace(" by ", " — ")
        result = filter_document(page, input_format="html", article_body=True)
        self.assertNotIn("reading_list", {e for d in result.decisions for e in d.evidence})


BULLETS_EN = [
    "Fourth generation tensor cores with up to four times the performance",
    "Axial fans scaled up for nearly a quarter more airflow through the cooler",
    "New vapor chamber with a milled heat spreader for lower temperatures",
    "Die cast shroud, frame and backplate add rigidity to the whole card",
    "Digital power control with high current stages and durable capacitors",
]
BULLETS_TR = [
    "Dördüncü nesil tensör çekirdekleriyle dört kata kadar daha yüksek performans",
    "Soğutucudan yaklaşık dörtte bir daha fazla hava akışı sağlayan büyük fanlar",
    "Daha düşük sıcaklıklar için frezelenmiş ısı dağıtıcılı yeni buhar odası",
    "Döküm kasa, çerçeve ve arka plaka kartın tamamına sağlamlık katar",
    "Yüksek akım katlarına ve dayanıklı kondansatörlere sahip dijital güç denetimi",
]
AD = "You are seeing this advertisement based on the relevance of the product to your recent searches."


def _feature_page(features, spec=False):
    items = "".join(f"<li>{'Spec: ' + f.split()[0] if spec else f}</li>" for f in features)
    return ("<html><body><div class='page'><h1>Gaming Graphics Card</h1><a href='#reviews'>(1) Write a Review</a>"
            f"<ul>{items}</ul><a href='/sale'>Game sale with many titles</a><p>Sponsored</p><p>{AD}</p>"
            "<a href='/psu'>Power supply</a></div></body></html>")


class FeatureListTest(unittest.TestCase):
    def test_feature_bullets_outweigh_a_promotional_sentence(self):
        for features in (BULLETS_EN, BULLETS_TR):
            text = filter_document(_feature_page(features), input_format="html", article_body=True).text
            for feature in features:
                self.assertIn(feature, text)
            self.assertNotIn(AD, text)

    def test_short_specification_items_are_not_features(self):
        import klaryon.quality as quality
        seen = []
        original = quality._feature_list
        quality._feature_list = lambda rows, skip: seen.append(original(rows, skip)) or seen[-1]
        try:
            filter_document(_feature_page(BULLETS_EN, spec=True), input_format="html", article_body=True)
            filter_document(_feature_page(BULLETS_EN), input_format="html", article_body=True)
        finally:
            quality._feature_list = original
        self.assertFalse(seen[0])
        self.assertEqual(len(seen[-1]), len(BULLETS_EN))


DEFERRED_EN = ("Our family created these crunchy almond crisps for special occasions. "
               "They are a lighter version of an old family recipe. Each batch is baked by hand in small ovens.")
DEFERRED_TR = ("Ailemiz bu çıtır bademli atıştırmalıkları özel günler için hazırladı. "
               "Eski bir aile tarifinin daha hafif bir hâlidir. Her parti küçük fırınlarda elde pişirilir.")


def _deferred(text, landmark="article", extra=""):
    return ("<html><body><header><a href='/'>Shop</a></header>"
            f"<div class='modal'><p>Email a friend.</p></div>{extra}"
            f"<div class='defer-block' style='display: none'><{landmark}><h1>Almond Thins</h1>"
            f"<p>{text}</p></{landmark}></div><footer><a href='/terms'>Terms</a></footer></body></html>")


class DeferredArticleTest(unittest.TestCase):
    def test_only_article_hidden_until_styles_load_is_shown(self):
        for text in (DEFERRED_EN, DEFERRED_TR):
            for landmark in ("article", "main"):
                result = filter_document(_deferred(text, landmark), input_format="html", article_body=True)
                self.assertIn(text, result.text)

    def test_hidden_article_beside_a_visible_one_stays_hidden(self):
        visible = "<article><p>A visible story about the harbour and its boats. It has two sentences.</p></article>"
        result = filter_document(_deferred(DEFERRED_EN, extra=visible), input_format="html", article_body=True)
        self.assertNotIn(DEFERRED_EN, result.text)

    def test_short_hidden_article_stays_hidden(self):
        result = filter_document(_deferred("Out of stock"), input_format="html", article_body=True)
        self.assertNotIn("Out of stock", result.text)


def _quickstart(steps):
    intro = ("<p>In this quickstart you will build your first application that sends a message. "
             "It takes about ten minutes and needs a free account to complete every step.</p>"
             "<p>Follow these steps to send a message from your own number to a test phone.</p>")
    items = "".join(f"<li>{a}</li><pre><code>{b}</code></pre>" for a, b in steps)
    return ("<html><body><nav><a href='/'>Docs</a> <a href='/api'>API</a></nav><article><h1>Quickstart</h1>"
            f"{intro}<p>PythonNode.jsPHPRuby</p><ul>{items}</ul></article>"
            "<footer><a href='/terms'>Terms</a></footer></body></html>")


STEPS_EN = [
    ("Create and open a new file called send.py anywhere on your machine and paste this code:", "import client"),
    ("Replace the values for the account and the token with your own credentials.", "client.login()"),
    ("Save your changes and run this command from your terminal in the same folder:", "python send.py"),
]
STEPS_TR = [
    ("Bilgisayarınızın herhangi bir yerinde send.py adlı yeni bir dosya açın ve bu kodu yapıştırın:", "import client"),
    ("Hesap ve anahtar değerlerini kendi kimlik bilgilerinizle değiştirin.", "client.login()"),
    ("Değişikliklerinizi kaydedin ve aynı klasörde terminalden bu komutu çalıştırın:", "python send.py"),
]


class QuickstartStepsTest(unittest.TestCase):
    def test_steps_with_code_after_a_language_bar_are_kept(self):
        for steps in (STEPS_EN, STEPS_TR):
            text = filter_document(_quickstart(steps), input_format="html", article_body=True).text
            for step, _ in steps:
                self.assertIn(step, text)


def _course(furniture=""):
    prose = ("<p>This is a graduate class on algorithmic challenges that arise in modern data science. "
             "We study provable methods for learning from data.</p>"
             "<p>Lectures meet twice a week, and the homework sets are due every second Friday at noon.</p>"
             "<p>Office hours take place in the main building on Thursday afternoons, in room two.</p>"
             "<p><a href='/canvas'>Canvas (for recordings and announcements)</a></p>"
             "<p><a href='/gradescope'>Gradescope</a></p><p><a href='/ed'>Ed (discussion)</a></p>")
    weeks = "".join(f"<h2>Week {n}</h2><ul><li>Reading {n}: chapter {n} of the lecture notes on tensors</li>"
                    f"<li>Problem set {n} due on day {n} of the month at noon</li>"
                    f"<li>Optional survey {n} on spectral methods and their history</li></ul>" for n in range(1, 7))
    return (f"<html><body>{furniture}<h1>Algorithms for Data Science</h1>{prose}{weeks}"
            "<footer><p>Course template</p></footer></body></html>")


class PlainPageTest(unittest.TestCase):
    def test_course_page_without_site_furniture_is_kept_whole(self):
        text = filter_document(_course(), input_format="html", article_body=True).text
        for n in range(1, 7):
            self.assertIn(f"Reading {n}: chapter {n} of the lecture notes on tensors", text)
            self.assertIn(f"Problem set {n} due on day {n} of the month at noon", text)

    def test_page_with_navigation_keeps_its_prose_span(self):
        nav = "<nav><a href='/'>Home</a> <a href='/blog'>Blog</a> <a href='/about'>About</a></nav>"
        text = filter_document(_course(nav), input_format="html", article_body=True).text
        self.assertNotIn("Reading 6: chapter 6 of the lecture notes on tensors", text)


TOPICS_EN = ["Linear regression predicts numbers with a straight line through the observed points.",
             "Logistic regression answers yes or no questions and returns a probability for each case.",
             "Decision trees split the data by simple questions until each leaf holds one class.",
             "Support vector machines draw the widest possible margin between two groups of points.",
             "Nearest neighbours label a new point with the most common label among the closest ones."]
TOPICS_TR = ["Doğrusal regresyon, gözlenen noktalardan geçen düz bir çizgiyle sayıları tahmin eder.",
             "Lojistik regresyon evet ya da hayır sorularını yanıtlar ve her durum için bir olasılık verir.",
             "Karar ağaçları veriyi basit sorularla böler, ta ki her yaprakta tek bir sınıf kalana dek.",
             "Destek vektör makineleri iki nokta grubu arasına olabilecek en geniş aralığı çizer.",
             "En yakın komşular yeni bir noktayı en yakın noktalar arasındaki en yaygın etiketle işaretler."]


def _tutorial(topics):
    intro = ("<p>Machine learning is a branch of artificial intelligence that builds systems which learn "
             "patterns from data and improve their results with experience over time.</p>")
    sections = "".join(f"<h3>{n + 1}. Topic {n + 1}</h3><p>{text}</p><ul>"
                       + "".join(f"<li><a href='/t{n}/{j}'>Lesson {n}.{j}</a></li>" for j in range(3)) + "</ul>"
                       for n, text in enumerate(topics))
    return (f"<html><body><h1>Tutorial</h1>{intro}<h2>Module 1</h2>{sections}<h2>Related</h2>"
            "<footer><a href='/terms'>Terms</a></footer></body></html>")


def _grouped_tutorial(topics, image_label="Supervised learning"):
    intro = ("<p>Machine learning is a branch of artificial intelligence that builds systems which learn "
             "patterns from data and improve their results with experience over time.</p>")
    sections = ""
    for n, text in enumerate(topics):
        groups = "".join(f"<p>Group {n}.{g} methods:</p><ul>"
                         + "".join(f"<li><a href='/t{n}/{g}/{j}'>Elbow method for choosing the value {n}{g}{j}</a></li>"
                                   for j in range(2)) + "</ul>" for g in range(2))
        sections += f"<h3>{n + 1}. Topic {n + 1}</h3><p>{text}</p><p>{image_label}</p>{groups}"
    return (f"<html><body><h1>Tutorial</h1>{intro}<h2>Module 1</h2>{sections}<h2>Related</h2>"
            "<footer><a href='/terms'>Terms</a></footer></body></html>")


class TutorialIndexTest(unittest.TestCase):
    def test_labelled_lesson_groups_and_image_labels_do_not_split_the_text(self):
        for topics in (TOPICS_EN, TOPICS_TR):
            result = filter_document(_grouped_tutorial(topics), input_format="html", article_body=True)
            for text in topics:
                self.assertIn(text, result.text)
            self.assertNotIn("Elbow method for choosing the value 000", result.text)

    def test_short_line_after_a_bare_heading_is_not_an_image_label(self):
        import klaryon.quality as quality
        seen = []
        original = quality._lesson_lists
        quality._lesson_lists = lambda rows, skip: seen.append((rows, original(rows, skip))) or seen[-1][1]
        page = _grouped_tutorial(TOPICS_EN).replace("<h2>Module 1</h2>", "<h2>Module 1</h2><p>See less</p>")
        try:
            filter_document(page, input_format="html", article_body=True)
        finally:
            quality._lesson_lists = original
        rows, found = seen[-1]
        labels = [i for i in range(len(rows)) if rows[i].block.text == "Supervised learning"]
        self.assertTrue(labels and all(i in found for i in labels))
        self.assertFalse([i for i in found if rows[i].block.text == "See less"])

    def test_topic_sentences_between_lesson_lists_are_kept(self):
        for topics in (TOPICS_EN, TOPICS_TR):
            result = filter_document(_tutorial(topics), input_format="html", article_body=True)
            for text in topics:
                self.assertIn(text, result.text)
            # The lesson links under each kept topic heading are the index itself.
            self.assertIn("Lesson 0.1", result.text)

    def test_three_lesson_lists_are_not_a_tutorial_index(self):
        import klaryon.quality as quality
        seen = []
        original = quality._lesson_lists
        quality._lesson_lists = lambda rows, skip: seen.append(original(rows, skip)) or seen[-1]
        try:
            filter_document(_tutorial(TOPICS_EN[:3]), input_format="html", article_body=True)
        finally:
            quality._lesson_lists = original
        self.assertFalse(any(seen))


FACTS_EN = ["Body: Alder", "Neck: Maple", "Fingerboard: Rosewood", "Scale: 648 mm", "22 Medium jumbo frets",
            "Three single coil pickups", "One master volume", "Two tone controls", "Five way switch"]
LONG_REVIEWS = [
    "I have to say I am very pleasantly surprised with this guitar after owning the older model for a year. "
    "The frets are smooth, the neck feels great and the tuning stays stable even after long rehearsals.",
    "The first one arrived with a crack in the neck pocket and the second one had a paint mark on the body. "
    "Overall I like the looks of the guitar, but the quality control is just not good enough for this price.",
    "Great value for money and the pickups sound much warmer than I expected from an instrument in this range. "
    "I had to adjust the truss rod a little, but after that the action was low and the playing was easy.",
]


def _facts_page(rating="4.7 / 5"):
    facts = "".join(f"<li>{f}</li>" for f in FACTS_EN)
    reviews = "".join(f"<p>guitar_{i} 09.08.2024</p><p>{text}</p>" for i, text in enumerate(LONG_REVIEWS))
    return ("<html><body><nav><a href='/'>Shop</a> <a href='/guitars'>Guitars</a></nav><main>"
            "<h1>Player Strat Electric Guitar</h1><p><a href='#ratings'>4.7 out of 5 stars from 10 ratings</a></p>"
            f"<h2>Electric Guitar</h2><ul>{facts}</ul><p><a href='/cart'>Add to basket</a></p>"
            f"<h2>10 Customer ratings</h2><p>{rating}</p><h2>3 Reviews</h2>{reviews}</main>"
            "<footer><a href='/terms'>Terms</a></footer></body></html>")


class ProductReviewSpanTest(unittest.TestCase):
    def test_key_facts_win_over_buyer_reviews(self):
        text = filter_document(_facts_page(), input_format="html", article_body=True).text
        for fact in FACTS_EN:
            self.assertIn(fact, text)
        for review in LONG_REVIEWS:
            self.assertNotIn(review, text)

    def test_slash_rating_confirms_a_review_section(self):
        from klaryon.quality import _RATING
        self.assertTrue(_RATING.search("4.7 / 5"))
        self.assertFalse(_RATING.search("Page 4 / 50"))


if __name__ == "__main__":
    unittest.main()
