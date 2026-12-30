"""A single inline reference need not turn an entire sentence into navigation."""

import unittest

from klaryon import filter_document
from klaryon.html import extract_html


_START = "The class follows the river each spring to see how its banks have changed since autumn."
_LEAD = "Here are several changes the children noticed during the last survey of the river:"
_ITEMS = (
    "Fine sand now covers the stones below the first bend",
    "Water reaches the lower branches of the old willow",
    "The students <a href='/survey'>record the depth of every channel</a> in June",
    "The bridge casts a shadow on the eastern bank",
)
_AFTER = "These notes help explain how the map has changed since the class last visited the valley."


def story(items=_ITEMS, *, lead=_LEAD, after=_AFTER, tag="ul", owner="article"):
    entries = "".join(f"<li>{text}</li>" for text in items)
    return (f"<{owner}><p>{_START}</p><p>{lead}</p><{tag}>{entries}</{tag}>"
            f"<p>{after}</p></{owner}>")


def included(html, **options):
    result = filter_document(html, input_format="html", article_body=True, **options)
    return [d for d in result.decisions if d.reasons == ("linked_item",)]


class SentenceListTests(unittest.TestCase):
    def test_keep_one_complete_sentence_with_its_evidence(self):
        for owner in ("body", "div", "article", "section", "main"):
            for tag in ("ul", "ol"):
                with self.subTest(owner=owner, tag=tag):
                    html = story(tag=tag, owner=owner)
                    decision, = included(html)
                    self.assertEqual(decision.action, "keep")
                    self.assertEqual(decision.block.article.sentence_list, (2, 4))
                    self.assertEqual(decision.kept_text, "The students record the depth of every channel in June")
                    self.assertIn("link_heavy", decision.evidence)
                    self.assertIn("sentence_list", decision.evidence)
                    result = filter_document(html, input_format="html", article_body=True)
                    self.assertIn(_AFTER, result.text)
                    self.assertNotIn("/survey", repr(decision))
                    for mode in ("baseline", "combined"):
                        other = filter_document(html, input_format="html", mode=mode)
                        self.assertNotIn(decision.kept_text, other.text)
                        self.assertTrue(all(not d.block.article for d in other.decisions))

    def test_reference_at_either_end_and_emphasis(self):
        for item in (
            '<a href="https://example.org/river" rel="noopener noreferrer" target="_blank">'
            'Students record <em>every channel depth</em></a> in the morning',
            'Children <a href="/notes">record the depth of each channel</a>',
        ):
            for start in (0, 3):
                with self.subTest(item=item, start=start):
                    items = list(_ITEMS[:2] + _ITEMS[3:])
                    items.insert(start, item)
                    decision, = included(story(items))
                    self.assertEqual(decision.block.article.sentence_list, (start, 4))

    def test_turkish_and_layout_columns(self):
        items = (
            "İlk ağaçların altında bu yıl daha fazla ot yetişti",
            "Köprüden sonra dere iki küçük kola ayrılıyor",
            "Öğrenciler <a href='/rapor'>dere yatağındaki değişimleri her bahar kaydediyor</a>",
            "Kıyıdaki söğüt ağaçları artık suya kadar uzanıyor",
        )
        html = story(items, lead="Araştırma ekibi bu yıl şu değişiklikleri gözlemledi：", owner="div")
        html = '<div class="page-widget-wrap"><div class="page-widget-content">' + html + '</div></div>'
        decision, = included(html)
        self.assertTrue(decision.kept_text.startswith("Öğrenciler dere"))
        for label in ("widget", "page-widget-share", "ad page-widget-column", "sponsored", "toolBar"):
            with self.subTest(label=label):
                self.assertFalse(included(f'<div class="{label}">{html}</div>'))

    def test_sponsored_links_buttons_prompts_and_contacts(self):
        html = story()
        for attrs in (
            "href='/survey' rel='sponsored'", "href='/survey' download", "href='/survey' rel='ugc'",
            "href='/survey' role='button'", "href='/survey' onclick='go()'", "href='mail:contact'",
            "href='/survey?utm_source=ad'", "href='#menu'", "href='//example.org'", "href=''",
            "href='/survey' hidden", "href='/survey' aria-hidden='true'",
        ):
            with self.subTest(attrs=attrs):
                self.assertFalse(included(html.replace("href='/survey'", attrs)))
        for prompt in ("Click here to download the complete study", "Subscribe to the weekly newsletter",
                       "Shop our summer collection in the local outlet", "Yeni kataloğumuzu hemen inceleyin",
                       "Tıklayın ve hemen abone olun", "Write to editors@example.org about your changes"):
            for mask in (True, False):
                with self.subTest(prompt=prompt, mask=mask):
                    self.assertFalse(included(html.replace("record the depth of every channel", prompt),
                                              mask_contacts=mask))

    def test_require_paragraph_support_and_a_single_list(self):
        html = story()
        for malformed in (
            story(_ITEMS[:3]), story(_ITEMS + (_ITEMS[0],)), story(_ITEMS + ("Short heading",)),
            story(lead="Bunlar da ilginizi çekebilir:"),
            story(lead="You might also enjoy:"), story(lead="What to read next:"),
            story(lead="More:"), story(lead=_LEAD[:-1] + "."), story(after=""),
            story(lead="What stood out:", after="We finished the survey after dark."),
            html.replace("<ul>", "Some other label follows:<ul>"),
            html.replace("<ul>", "<section><ul>").replace("</ul>", "</ul></section>"),
            html.replace("<ul>", '<ul role="menu">'), html.replace("<ul>", '<ul class="related">'),
            html.replace("<ul>", "<ul><li hidden>Entry</li>"),
            html.replace("</ul>", ""), html.replace("</li><li>", "</li></ul><ul><li>", 1),
            html.replace("Water", "<a href='/more'>Water</a>"), html.replace("Water", "<code>Water</code>"),
            html.replace("Water", "<button>Water</button>"), html.replace("Water", "<ul><li>Water</li></ul>"),
            html.replace("Water", "Please subscribe and water"),
            html.replace("Water", "user@example.org"),
            html.replace("<p>" + _LEAD, "<p class='sponsored'>" + _LEAD),
        ):
            with self.subTest(page=malformed):
                self.assertFalse(included(malformed))

    def test_reject_link_only_and_short_anchor_labels(self):
        for item in (
            "<a href='/notes'>A complete title of a different river story</a>",
            "A <a href='/notes'>complete title of a different river</a>",
            "We note the <a href='/notes'>extraordinarily intricate</a> map here",
            "We record <a href='/notes'>the depth</a> of <a href='/more'>every single channel</a>",
        ):
            with self.subTest(item=item):
                self.assertFalse(included(story(_ITEMS[:2] + (item,) + _ITEMS[3:])))

    def test_nav_and_out_of_body_lists_do_not_get_priority(self):
        for owner in ("aside", "header", "nav", "footer", "form", "menu"):
            with self.subTest(owner=owner):
                self.assertFalse(included(f"<{owner}>{story()}</{owner}>"))
        for role in ("menu", "toolbar", "listbox", "button"):
            self.assertFalse(included(f'<div role="{role}">{story()}</div>'))
        self.assertFalse(included('<div class="promo">' + story(owner="div") + '</div>'))
        article = "<main>" + "".join(f"<p>{_START} Visit {i}.</p>" for i in range(12)) + "</main>"
        links = "<nav>" + "".join(f"<p>{i} next item</p>" for i in range(16)) + "</nav>"
        self.assertFalse(included(article + links + story()))

    def test_unrelated_blocks_and_duplicate_rules_stay_intact(self):
        html = story() + story()
        before = extract_html(html)
        after = extract_html(html, article_body=True)
        self.assertEqual([b.text for b in before], [b.text for b in after])
        self.assertEqual(len(included(html)), 1)
        result = filter_document(html, input_format="html", article_body=True)
        self.assertEqual(result.decisions[-3].reasons, ("block_copy",))
