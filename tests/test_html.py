"""Small structural fixtures, used only by the extractor unit tests."""

import unittest

from klaryon.html import extract_html, extract_text
from klaryon.types import Block


class HTMLExtractionTests(unittest.TestCase):
    def test_text_order_entities_and_inline_nodes(self):
        html = (
            "<html><head><title>Not the body</title></head><body>"
            "<p>Caf<em>é</em> &amp; tea&nbsp;&#8212; today.</p>"
            "<p>See <a href='post'><strong>more</strong></a>!</p></body></html>"
        )
        self.assertEqual(extract_html(html), [
            Block("Café & tea — today."),
            Block("See more!", link_ratio=4 / 8),
        ])

    def test_link_density_counts_nonspace_characters(self):
        html = "<p><a href='/'> a <em>b</em> c </a> xy <a name='id'>z</a></p>"
        self.assertEqual(extract_html(html), [Block("a b c xy z", link_ratio=0.5)])

    def test_invisible_nodes_do_not_leak(self):
        html = """
        <head><title>N</title><noscript><div>N</div></noscript></head>
        <p>Start<span aria-hidden='TRUE'>N</span><!--N--> here</p>
        <p hidden>N</p><div hidden='hidden'><b>N</b></div>
        <div style="padding: 0; Display: none !important; color:red">N</div>
        <span style='visibility:hidden'>N</span><script>const a = '<p>N</p>';</script>
        <style>N</style><template><b>N</b></template><svg><text>N</text></svg>
        <noscript>N</noscript><iframe>N</iframe><p aria-hidden="false">OK</p>
        """
        self.assertEqual(extract_html(html), [Block("Start here"), Block("OK")])

    def test_regions_and_boilerplate_stay_available(self):
        html = """
        <header>Company</header>
        <nav><a href="/">Home</a><a href="/shop">Shop</a></nav>
        <main>Intro<article><header><h1>Title</h1></header>
        <p>Body.</p><aside>Note</aside>End</article></main>
        <form>Login</form><footer>Copyright</footer>
        """
        self.assertEqual(extract_html(html), [
            Block("Company", region="header"),
            Block("Home Shop", link_ratio=1, region="nav"),
            Block("Intro", region="main"),
            Block("Title", kind="heading", region="article"),
            Block("Body.", region="article"),
            Block("Note", region="aside"),
            Block("End", region="article"),
            Block("Login", region="form"),
            Block("Copyright", region="footer"),
        ])

    def test_roles_classes_and_related_cards(self):
        html = """
        <div role="main">Intro</div>
        <div class="x post_content">A</div>
        <div itemprop="articleBody">B</div>
        <div class="related-articles"><article>C</article></div>
        <section role="navigation">D</section><div class="menu-history">E</div>
        """
        self.assertEqual(
            [b.region for b in extract_html(html)],
            ["main", "article", "article", "aside", "nav", "body"],
        )

    def test_keep_prose_in_document_order_without_double_emission(self):
        html = "<div>Before<div>Second<p>Third.</p>Fourth</div>Last</div>"
        self.assertEqual(
            [b.text for b in extract_html(html)], ["Before", "Second", "Third.", "Fourth", "Last"]
        )

    def test_nested_list_quote_and_table(self):
        html = """
        <blockquote><p>Quote</p></blockquote>
        <ul><li>A<ol><li>Inner</li></ol></li><li>B</li></ul>
        <table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>2</td></tr></table>
        """
        self.assertEqual(extract_html(html), [
            Block("Quote", "quote"),
            Block("A", "list"), Block("Inner", "list"), Block("B", "list"),
            Block("A B", "table"), Block("1 2", "table"),
        ])

    def test_code_and_line_breaks(self):
        html = (
            "<p>Use <code>max()</code> here.<br>Then wait.<br><br>Next</p>"
            "<pre><code>if a &lt; b:<br>    go()\n</code></pre>"
            "<p><code>f()</code></p>"
        )
        self.assertEqual(extract_html(html), [
            Block("Use max() here. Then wait.", literal_spans=((4, 9),)), Block("Next"),
            Block("if a < b:\n    go()", "code"), Block("f()", "code"),
        ])

    def test_inline_literal_offsets_in_final_text(self):
        html = (
            "<p>  Type&nbsp; <kbd> Ctrl\t + <em>C</em> </kbd>  to copy "
            "<samp>X &amp; Y</samp>, then <q> press <b>go</b></q>.</p>"
        )
        block, = extract_html(html)
        self.assertEqual(block.text, "Type Ctrl + C to copy X & Y, then press go.")
        self.assertEqual(block.literal_spans, ((5, 13), (22, 27), (34, 42)))
        self.assertEqual([block.text[a:b] for a, b in block.literal_spans],
                         ["Ctrl + C", "X & Y", "press go"])

    def test_nested_literal_markup_and_hidden_content(self):
        html = (
            "<p>He wrote <q>do <code>foo<b>bar</b>()</code> "
            "<span hidden>nothing</span><br>now</q> first.</p>"
        )
        self.assertEqual(extract_html(html), [
            Block("He wrote do foobar() now first.", literal_spans=((9, 24),)),
        ])

    def test_repeated_adjacent_and_empty_literals(self):
        html = "<p>A<q>A</q><kbd>A</kbd> <samp>  </samp> A <code>A</code>A</p>"
        self.assertEqual(extract_html(html), [
            Block("AAA A AA", literal_spans=((1, 2), (2, 3), (6, 7))),
        ])

    def test_unicode_and_line_breaks_have_block_local_offsets(self):
        html = (
            "<p>\U0001f339 e\u0301 <q>yes<br>or<br><br>no</q>?"
            "<p>And <a href='ok'><code>x</code></a>."
        )
        self.assertEqual(extract_html(html), [
            Block("\U0001f339 e\u0301 yes or", literal_spans=((5, 11),)),
            Block("no?", literal_spans=((0, 2),)),
            Block("And x.", link_ratio=1 / 5, literal_spans=((4, 5),)),
        ])

    def test_many_inline_fragments_do_not_confuse_repeated_text(self):
        block, = extract_html("<p>" + "x<q>x</q>" * 1000 + "</p>")
        self.assertEqual(block.text, "x" * 2000)
        self.assertEqual(block.literal_spans, tuple((i, i + 1) for i in range(1, 2000, 2)))

    def test_unclosed_elements(self):
        self.assertEqual(
            extract_html("<head><title>Ignored</title><body><p><a href='/'>X<p>Y<ol><li>A<li>B"),
            [Block("X", link_ratio=1), Block("Y"), Block("A", "list"), Block("B", "list")],
        )
        self.assertEqual(extract_html("<p>Saved<script>discard()"), [Block("Saved")])

    def test_empty_input(self):
        for html in ("", " \n", "<p>&nbsp;</p><div></div>", "<img src='x'>"):
            with self.subTest(html=html):
                self.assertEqual(extract_html(html), [])

    def test_deep_input_does_not_use_the_python_call_stack(self):
        html = "<article>" + "<span>" * 2200 + "A" + "</b>" * 200 + "</article>B"
        self.assertEqual(extract_html(html), [Block("A", region="article"), Block("B")])


class TextExtractionTests(unittest.TestCase):
    def test_plain_text_soft_wraps_and_blank_lines(self):
        self.assertEqual(extract_text("First\r\nline.\r\n\r\nNext sentence.\n"),
                         [Block("First line."), Block("Next sentence.")])
        self.assertEqual(extract_text(" \n\n\t"), [])

    def test_simple_markdown(self):
        source = "# Title\n- Item\n2. Two\n> Said.\n~~~py\ndef a():\n    run()\n~~~\nAfter"
        self.assertEqual(extract_text(source), [
            Block("Title", "heading"), Block("Item", "list"), Block("Two", "list"),
            Block("Said.", "quote"), Block("def a():\n    run()", "code"), Block("After"),
        ])

    def test_unclosed_fenced_code(self):
        self.assertEqual(extract_text("```text\n  <p>literal</p>\n\n  # not a heading"),
                         [Block("  <p>literal</p>\n\n  # not a heading", "code")])


if __name__ == "__main__":
    unittest.main()
