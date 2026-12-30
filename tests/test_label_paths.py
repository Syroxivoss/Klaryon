"""Compare the page-local shortcuts with their unoptimized decisions."""
import unittest

from klaryon.article import _hint, inline_caption, link_box
from klaryon.html import _Blocks
from klaryon.photos import figure_credit, image_holder


class LabelPathTests(unittest.TestCase):
    def test_no_shared_cache_across_documents_and_bound_memory(self):
        first = _Blocks(article_body=True)
        for i in range(1500):
            attrs = {"class": f"layout-{i}"}
            _hint("div", attrs, 0, first.ordinary)
            first._link_box("div", attrs)
        self.assertEqual(len(first.ordinary), 1024)
        self.assertEqual(len(first.class_boxes), 512)
        second = _Blocks(article_body=True)
        self.assertFalse(second.class_boxes)
        self.assertFalse(second.ordinary)
        self.assertTrue(first._link_box("div", {"class": "related-news"}))
        self.assertEqual(_hint("div", {"class": "related-posts"}, 1, first.ordinary), "related_links")

    def test_same_class_different_tag_scope_and_position(self):
        cache = set()
        values = ("disclosure", "news_column", "share-buttons", "ordinary", "author_byline", "related-articles",
                  "figure_caption", "article-header", "ilgilihaberler", "küçük-etiket")
        for label in values:
            for tag in ("span", "div", "header", "li", "other-box"):
                for scope in (0, 2, 1, 0):
                    for fields in ({"class": label}, {"class": f"{label} post-title"},
                                   {"class": label, "id": "byline"}, {"class": label, "itemprop": "caption"}):
                        self.assertEqual(_hint(tag, fields, scope, cache), _hint(tag, fields, scope))
        self.assertEqual(_hint("div", {"class": "disclosure"}, 1, cache), "disclosure")
        self.assertEqual(_hint("span", {"class": "disclosure"}, 1, cache), "")

    def test_a_late_id_or_tag_can_override_an_ordinary_class(self):
        reader = _Blocks(article_body=True)
        fields = {"class": "layout"}
        for attrs in (fields, fields, {**fields, "id": "related-links"}, {**fields, "id": "reklam"},
                      {"class": "news " * 60 + "newsletter"}, {**fields, "aria-label": "button"}):
            for tag in ("div", "a", "nav", "section", "related-links"):
                self.assertEqual(reader._link_box(tag, attrs), link_box(tag, attrs))

    def test_captions_keep_item_properties_and_precedence(self):
        for attrs in ({"itemprop": "caption"}, {"class": "fİgcaption"}, {"class": "large photo_CAPTION"},
                      {"id": "figure-caption"}, {"class": "user"}, {"class": "caption", "itemprop": "headline"},
                      {"class": "byline caption"}, {"class": "caption byline"}, {"class": "captioning"}):
            self.assertEqual(inline_caption("span", attrs), _hint("span", attrs, 0) == "article_caption")
        self.assertTrue(inline_caption("span", {"class": "FİGCAPTİON"}))
        self.assertFalse(inline_caption("p", {"class": "caption"}))

    def test_media_tokens_are_exact_and_tag_specific(self):
        self.assertTrue(image_holder("div", {"class": "item gallery_img top"}))
        self.assertTrue(image_holder("span", {"class": "left Picture-HOLDER"}))
        self.assertFalse(image_holder("a", {"class": "gallery-img"}))
        self.assertFalse(image_holder("div", {"class": "gallery-img-wrap"}))
        self.assertTrue(figure_credit("p", {"class": "panel media_attribution"}))
        self.assertFalse(figure_credit("span", {"class": "image-credits"}))
        self.assertFalse(figure_credit("div", {"class": "photo-credits-extra"}))
