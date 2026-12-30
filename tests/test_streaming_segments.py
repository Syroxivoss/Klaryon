"""Streamed server-rendered segments appear where a browser would place them."""

import unittest

from klaryon import filter_document, filter_markdown
from klaryon.streaming import reveal_segments

_EN = [
    "Indexes speed up lookups because the database can skip rows that cannot match the query.",
    "A partial index stores only the rows that satisfy a condition, which keeps it small and fast.",
    "Measure the query plan before and after the change so the improvement is visible in numbers.",
]
_TR = [
    "Dizinler, sorguyla eşleşmeyecek satırları atladığı için aramaları önemli ölçüde hızlandırır.",
    "Kısmi bir dizin yalnızca koşulu sağlayan satırları saklar, bu yüzden küçük ve hızlı kalır.",
    "Değişiklikten önce ve sonra sorgu planını ölçün ki kazanç sayılarla görünür olsun.",
]


def _streamed(paragraphs, *, heading="Faster queries", fallback="Loading…"):
    body = "".join(f"<p>{p}</p>" for p in paragraphs)
    return (
        "<html><body><header><nav><a href='/'>Home</a> <a href='/blog'>Blog</a></nav></header>"
        f"<main><h1>{heading}</h1><!--$?--><template id=\"B:0\"></template>"
        f"<div class=\"skeleton\">{fallback}</div><!--/$--></main>"
        "<footer><a href='/about'>About</a></footer>"
        f"<div hidden id=\"S:0\"><article>{body}</article></div>"
        "<script>$RC(\"B:0\",\"S:0\")</script></body></html>"
    )


class StreamingSegmentTest(unittest.TestCase):
    def test_english_segment_moves_into_its_boundary(self):
        page = _streamed(_EN)
        moved = reveal_segments(page)
        self.assertNotIn('id="S:0"', moved)
        self.assertNotIn("Loading", moved)
        self.assertLess(moved.index(_EN[0]), moved.index("<footer>"))
        for mode in ({}, {"article_body": True}):
            text = filter_document(page, input_format="html", **mode).text
            for sentence in _EN:
                self.assertIn(sentence, text)
            self.assertNotIn("Loading", text)
            self.assertLess(text.index(_EN[0]), text.index(_EN[2]))

    def test_streamed_page_matches_its_static_equivalent(self):
        for paragraphs, heading, fallback in ((_EN, "Faster queries", "Loading…"),
                                              (_TR, "Daha hızlı sorgular", "Yükleniyor…")):
            streamed = _streamed(paragraphs, heading=heading, fallback=fallback)
            static = (
                "<html><body><header><nav><a href='/'>Home</a> <a href='/blog'>Blog</a></nav></header>"
                f"<main><h1>{heading}</h1><article>"
                + "".join(f"<p>{p}</p>" for p in paragraphs)
                + "</article></main><footer><a href='/about'>About</a></footer>"
                "<script>$RC(\"B:0\",\"S:0\")</script></body></html>"
            )
            for article_body in (False, True):
                a = filter_document(streamed, input_format="html", article_body=article_body)
                b = filter_document(static, input_format="html", article_body=article_body)
                self.assertEqual(a.text, b.text)
                self.assertEqual([(d.action, d.reasons) for d in a.decisions],
                                 [(d.action, d.reasons) for d in b.decisions])
            self.assertEqual(filter_markdown(streamed).markdown, filter_markdown(static).markdown)
            self.assertNotIn(fallback, filter_markdown(streamed).markdown)

    def test_nested_segments_resolve_in_order(self):
        page = (
            "<main><!--$?--><template id=\"B:0\"></template><p>wait</p><!--/$--></main>"
            f"<div hidden id=\"S:0\"><p>{_EN[0]}</p><!--$?--><template id=\"B:1\"></template>"
            "<span>wait</span><!--/$--><div><p>" + _EN[2] + "</p></div></div>"
            f"<div hidden id=\"S:1\"><p>{_EN[1]}</p></div>"
        )
        moved = reveal_segments(page)
        self.assertNotIn("wait", moved)
        positions = [moved.index(s) for s in _EN]
        self.assertEqual(positions, sorted(positions))
        self.assertLess(positions[-1], moved.index("</main>"))

    def test_unmatched_hidden_segment_stays_hidden(self):
        page = (
            "<main>" + "".join(f"<p>{p}</p>" for p in _EN[:2]) + "</main>"
            "<div hidden id=\"S:4\"><p>Subscriber-only bonus paragraph that the page never shows.</p></div>"
        )
        self.assertEqual(reveal_segments(page), page)
        self.assertNotIn("Subscriber-only", filter_document(page, input_format="html").text)

    def test_placeholder_after_segment_is_not_used(self):
        page = (
            "<div hidden id=\"S:0\"><p>Hidden draft text.</p></div>"
            "<main><template id=\"B:0\"></template><p>" + _EN[0] + "</p></main>"
        )
        self.assertEqual(reveal_segments(page), page)

    def test_unclosed_segment_is_left_alone(self):
        page = "<main><template id=\"B:0\"></template></main><div hidden id=\"S:0\"><p>Partial"
        self.assertEqual(reveal_segments(page), page)

    def test_template_without_boundary_comment_is_replaced_alone(self):
        page = (
            "<main><p>Intro.</p><template id=\"B:2\"></template><p>Outro.</p></main>"
            "<div hidden=\"\" id=\"S:2\"><p>Middle.</p></div>"
        )
        moved = reveal_segments(page)
        self.assertEqual(moved, "<main><p>Intro.</p><p>Middle.</p><p>Outro.</p></main>")

    def test_ordinary_hidden_elements_are_unchanged(self):
        page = "<main><p>Visible.</p><div hidden id=\"menu\"><p>Hidden menu.</p></div></main>"
        self.assertIs(reveal_segments(page), page)


if __name__ == "__main__":
    unittest.main()
