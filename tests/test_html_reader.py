"""Match built-in HTML parsing at the block boundary, including fallback syntax."""
from html.parser import HTMLParser
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from klaryon import html
from experiments.html_reader import _Standard, _trials, measure


class _Trace:
    def record(self, parts):
        self.events = []
        for part in parts:
            self.feed(part)
        self.close()
        return self.events, self.lasttag, self.rawdata, self.cdata_elem

    def handle_starttag(self, tag, attrs):
        self.events.append(("start", tag, attrs, self.get_starttag_text()))

    def handle_endtag(self, tag):
        self.events.append(("end", tag))

    def handle_data(self, text):
        self.events.append(("data", text))

    def handle_comment(self, text):
        self.events.append(("comment", text))


class _BuiltinEvents(_Trace, HTMLParser):
    pass


class _SpecializedEvents(_Trace, html._BlockReader):
    pass


class ReaderTests(unittest.TestCase):
    def assert_events(self, source, step=None):
        parts = [source] if step is None else [source[i:i + step] for i in range(0, len(source), step)]
        self.assertEqual(_BuiltinEvents().record(parts), _SpecializedEvents().record(parts))

    def test_plain_and_quoted_attributes_and_exact_lengths(self):
        for tag in sorted(html._SIMPLE_TAGS):
            self.assert_events(f'<{tag} data-k="a\tb" x:y="ü 一" id="" id="other">X &amp; Y</{tag}>')
            self.assert_events(f"<{tag}></{tag}>")
        for length in (511, 512, 513, 8192):
            start = '<p class="' + 'a' * (length - 12) + '">'
            self.assertEqual(len(start), length)
            self.assert_events(start + "A paragraph.</p>", 16)
        for length in (63, 64, 65, 1024):
            self.assert_events("A</" + "b" * (length - 3) + ">B")

    def test_raw_text_modes_and_attributes_requiring_the_builtin_parser(self):
        for tag in ("title", "textarea", "script", "style", "noscript", "iframe", "xmp", "plaintext"):
            src = f'Before<{tag}><p hidden="hidden">Hi</p>&amp;: </div></{tag}><p>After</p>'
            for step in (None, 1, 9):
                self.assert_events(src, step)
        for attr in (" hidden", " disabled=true", " a='one'", ' a="one > two"', ' a="x&amp;yy"',
                     ' a="&#33;"', ' xml:lang="Ş"', ' foo="x"bar="y"', ' a="x\x00y"', ' A="y"',
                     ' attr = "one" ', "\nrole=\"button\"", ' a="a < b"', ' /', ' z="'):
            self.assert_events(f'<div{attr}>content</div><p>after</p>', 3)

    def test_shortcuts_and_fallbacks_mix_in_one_page(self):
        page = (
            '<main><header><h1>Read &amp; learn</h1></header>'
            '<p>First <b>step</b> before <a href="index">opening</a> the archive.'
            '<p hidden="hidden">Skip this<p>Keep <code>a &lt; b</code> afterwards. '
            '<script>let el = "<p>";</script><a href="/?x=a&amp;y=b">Details</a></p>'
            '<p>Water H<sub>2</sub>O. <img alt="icon" src="icon"/></p>'
            '<table><tr><th>Sample<td>12<td>30</table>'
            '<ol><li>First<li>Second<li>Last</ol>'
            '<p>Read <math><mfrac><mn>1</mn><mn>2</mn></mfrac></math> carefully.</p></main>'
        )
        for article in (False, True):
            for math in (False, True):
                opts = dict(article_body=article, preserve_math=math)
                with patch.object(html, "_Blocks", _Standard):
                    reference = html.html_with_gaps(page, **opts)
                self.assertEqual(html.html_with_gaps(page, **opts), reference)
                self.assertGreater(len(reference[0]), 5)

    def test_invalid_or_fragmented_html(self):
        for src in ('<p>One</p bad="case"><div>Two</div>', '<article><!--End</article>',
                    'x</>y<SPAN class="box">Four</SPAN>', 'a<!--b--><p>c<',
                    'x</a></A><p><a href="private">Open</p>', '<p>mixed &am',
                    '<a href="x" title="a=\'b\'">caption</a>', '<p>Just a <div class="title'):
            for step in (None, 1, 5):
                self.assert_events(src, step)

    def test_supported_syntax_avoids_general_tag_parsing(self):
        source = '<article><p class="lead" lang="tr">Açık hava.</p></article>'
        expected = _BuiltinEvents().record([source])
        with patch.object(HTMLParser, "parse_starttag", side_effect=AssertionError), \
                patch.object(HTMLParser, "parse_endtag", side_effect=AssertionError):
            self.assertEqual(_SpecializedEvents().record([source]), expected)

    def test_wrapped_and_self_closing_tags_keep_events_including_attribute_order(self):
        source = ('<main  lang="tr"\n><p id="a"\tid="b" \n class="c">İçerik'
                  '<img  src="foto" \r\nalt="a b"/><br \f/>İkinci satır</p>'
                  '<span \tclass="empty" /><link rel="next" href="more"  /></main>')
        expected = _BuiltinEvents().record([source])
        with patch.object(HTMLParser, "parse_starttag", side_effect=AssertionError):
            self.assertEqual(_SpecializedEvents().record([source]), expected)
        for i in range(len(source) + 1):
            parts = [source[:i], source[i:]]
            self.assertEqual(_SpecializedEvents().record(parts), _BuiltinEvents().record(parts))

    def test_common_entities_in_attributes_are_decoded_only_once(self):
        source = ('<main><item-card data-value="&quot;A&amp;B&quot;" class="x" class="y">'
                  '<p>A &amp; B</p><a href="?q=&amp;quot;s&amp;x=1">İçerik</a></item-card>'
                  '<img title="&amp;amp;&amp;#39;" alt="&amp;quot;" /></main>')
        expected = _BuiltinEvents().record([source])
        with patch.object(HTMLParser, "parse_starttag", side_effect=AssertionError):
            self.assertEqual(_SpecializedEvents().record([source]), expected)
        for pos in range(len(source) + 1):
            parts = [source[:pos], source[pos:]]
            self.assertEqual(_SpecializedEvents().record(parts), _BuiltinEvents().record(parts))

    def test_unknown_or_incomplete_references_use_standard_semantics(self):
        for value in ("&amp", "&quot", "&AMP;", "&apos;", "&#65;", "&#x20;", "&amp=x",
                      "&foo;", "a&b=1", "&&amp;", "&quo&amp;t;", "&amp; &lt;"):
            page = f'<p>Before</p><entry-part data-label="{value}">Visible</entry-part>'
            for step in (None, 1, 11):
                self.assert_events(page, step)

    def test_long_quoted_attributes_preserve_parser_events_across_the_bound(self):
        for length in (16383, 16384, 16385):
            prefix, suffix = '<div data-field="&quot;', '&quot;">'
            tag = prefix + "x" * (length - len(prefix) - len(suffix)) + suffix
            source = tag + "<p>Kitaplık ve okuma salonu</p></div>"
            self.assert_events(source)
            self.assert_events(source, 1024)
        for name in ("x-" + "z" * 62, "z-" + "y" * 63):
            self.assert_events(f'<{name} data-x="y"></{name}>', 17)

    def test_non_html_spaces_and_uncertain_slashes_preserve_fallback_behavior(self):
        for token in ('<div\u00a0class="x">', '<p\vhidden="hidden">', '<input / >', '<img a="b"//>',
                      '<a href="a&amp;b"\n />', '<b title="5 > 4" />', '<img src="x"/', '<br \f'):
            for step in (None, 1, 4):
                self.assert_events("<p>Before</p>" + token + " after.<p>end</p>", step)

    def test_runs_stop_before_special_syntax_and_split_entities(self):
        sources = (
            "<main><p>A &#62; B &amp; C</p><p>D &lt; E</p><img alt='X'><p>End</p></main>",
            '<li><em>Value</em><b>Two</b></li><!-- divider --><a href="one&amp;two">After</a>',
            '<p>First</p><script>ignored("<b>word</b>")</script><p>Next</p>',
            '<article><p>One</p></article><title>Title &amp; Subtitle</title>after &amp',
            "<div><p>02 &copy; 03</p></div><p>End</p><p",
            '<p>Before</p><textarea><em>text</em></textarea><h2>Later</h2>',
        )
        for source in sources:
            for i in range(len(source) + 1):
                parts = [source[:i], source[i:]]
                for convert in (True, False):
                    self.assertEqual(_SpecializedEvents(convert_charrefs=convert).record(parts),
                                     _BuiltinEvents(convert_charrefs=convert).record(parts))

    def test_cells_implicitly_close_without_losing_text_or_leaking_links(self):
        for prev in ("th", "td"):
            for new in ("th", "td"):
                for article in (True, False):
                    page = (f'<table><tr><{prev} hidden>Lost<{new}>First'
                            f'<{prev}><a href="/a">Header<{new}>Cell<{new}>Cell 2</tr></table>')
                    row, = html.extract_html(page, article_body=article)
                    self.assertEqual(row.text, "First Header Cell Cell 2")
                    self.assertEqual(row.link_ratio, 6 / 20)

    def test_class_reuse_preserves_scope_parent_and_explicit_attributes(self):
        def para(text, extra=""):
            return f'<div class="normal"{extra}><p>{text}</p></div>'

        parts = (para("A"), para("B"), "<figure>", para("C"), "</figure>", para("D"),
                 para("E", ' itemprop="caption"'), para("F"), para("G", ' id="byline"'))
        source = "<article>" + "".join(parts) + "</article><article>" + para("H") + "</article>"
        rows = html.extract_html(source, article_body=True)
        self.assertEqual("".join(row.text for row in rows), "ABCDEFGH")
        self.assertEqual([i for i, row in enumerate(rows) if row.article.figure], [2])
        self.assertEqual([row.article.hint for row in rows],
                         ["", "", "", "", "article_caption", "", "article_metadata", ""])
        self.assertNotEqual(rows[0].article.scope, rows[-1].article.scope)

    def test_repeated_classes_with_independent_local_components(self):
        parts = [f'<div class="promo"><p>Preview {i}</p></div>' for i in range(8)]
        source = "<article>" + "".join(parts) + "</article>"
        rows = html.extract_html(source, article_body=True)
        self.assertEqual(len({b.article.component for b in rows}), len(parts))
        self.assertTrue(all(b.article.hint == "article_promotion" for b in rows))

    def test_class_reuse_stays_bounded_and_local_to_one_document(self):
        parser = html._Blocks(article_body=True)
        parser.feed("<article>" + "".join(f'<p class="line{i}">Line {i}</p>' for i in range(800)))
        parser.close()
        self.assertEqual(len(parser.blocks), 800)
        self.assertLessEqual(len(parser.plain_sections), 512)
        self.assertFalse(html._Blocks(article_body=True).plain_sections)

    def test_layout_only_optimizations_leave_inline_bounds_intact(self):
        source = ('<article><p>Start <strong>bold</strong> <code>2 &lt; 3</code>'
                  ' <span style="display:none">ignored</span> end.</p>'
                  '<p>Next <a href="/one"><span>item</span></a> and more.</p></article>')
        for article in (False, True):
            a, b = html.extract_html(source, article_body=article)
            self.assertEqual(a.text, "Start bold 2 < 3 end.")
            self.assertEqual([a.text[i:j] for i, j in a.literal_spans], ["2 < 3"])
            self.assertEqual(b.text, "Next item and more.")
            self.assertEqual(b.link_ratio, 4 / 16)

    def test_only_visible_image_container_labels_share_bounded_hints(self):
        parser = html._Blocks(article_body=True)
        markup = '<article><span class="article_photo">Top</span><figure class="article_photo"></figure>'
        markup += '<div class="not-a-holder">Text</div><div hidden class="secret-label">Invisible</div>'
        markup += '<div class="' + "a" * 513 + '">Long value</div>'
        markup += "".join(f'<div class="item{i}">Row {i}</div>' for i in range(640))
        parser.feed(markup + "</article>")
        parser.close()
        self.assertIs(parser.image_classes["article_photo"], True)
        self.assertIs(parser.image_classes["not-a-holder"], False)
        self.assertNotIn("secret-label", parser.image_classes)
        self.assertTrue(all(len(k) <= 512 for k in parser.image_classes))
        self.assertLessEqual(len(parser.image_classes), 512)
        self.assertFalse(html._Blocks(article_body=True).image_classes)

    def test_suppression_inside_layout_and_form_after_disqualification(self):
        page = ('<article><div><p>Intro</p></div></article>'
                '<form><nav><a href="/a">Row</a></nav><article><p>Item</p></article></form>'
                '<section hidden><span style="visibility: visible">Outer suppression</span></section>'
                '<p>Also <span style="visibility: hidden">absent'
                '<span style="visibility: visible">visible</span></span> after.</p>')
        blocks = html.extract_html(page, article_body=True)
        self.assertEqual([b.text for b in blocks], ["Intro", "Row", "Item", "Also visible after."])
        self.assertFalse(any(b.article.page_form for b in blocks))

    def test_measurement_alternates_readers_and_checks_medians(self):
        from experiments import html_reader as benchmark

        calls = []

        def fake_run(source, target, *, dedup, article_body=False):
            calls.append((article_body, html._Blocks is _Standard))
            self.assertEqual(dedup, "exact")
            return {"documents": 1}

        with patch.object(benchmark.pipeline, "run", side_effect=fake_run), \
                patch.object(benchmark, "_evidence", return_value=("same",)), \
                patch.object(benchmark, "perf_counter", side_effect=[i for j in range(1, 9) for i in [0, j]]):
            report = _trials(Path("input"), Path("output"), 2, 1)
        self.assertEqual(calls, [
            (False, True), (False, False), (True, False), (True, True),
            (True, True), (True, False), (False, False), (False, True),
        ])
        self.assertEqual(report["general"]["standard"]["wall_seconds"], [1, 8])
        self.assertEqual(report["article"]["specialized"]["wall_seconds"], [3, 6])
        self.assertEqual(report["general"]["standard"]["median_wall_seconds"], 4.5)

    def test_benchmark_checks_both_policies_and_restores_the_reader(self):
        initial = html._Blocks
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "one.jsonl"
            path.write_text(json.dumps({"id": "x", "html": "<article><p>Words on a page.</p></article>"}) + "\n",
                            encoding="utf-8")
            result = _trials(path, root, 2, 1)
            self.assertEqual(set(result), {"article", "general"})
            for numbers in result.values():
                self.assertEqual(set(numbers), {"standard", "specialized"})
                for record in numbers.values():
                    self.assertEqual(len(record["wall_seconds"]), 2)
                    self.assertEqual(len(record["cpu_seconds"]), 2)
            self.assertIs(html._Blocks, initial)
            other = root / "changed"
            other.mkdir()
            with patch("experiments.html_reader._evidence", side_effect=[("a",), ("b",)]):
                with self.assertRaisesRegex(ValueError, "Results differ"):
                    _trials(path, other, 1, 1)
            self.assertIs(html._Blocks, initial)
            with self.assertRaises(ValueError):
                measure(root, repeats=0)
