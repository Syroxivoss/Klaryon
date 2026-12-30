"""Local checks for explicit inline visibility, with no browser dependency."""

from html import escape
import unittest

from klaryon import filter_document
from klaryon.html import extract_html
from klaryon.types import Block
from klaryon.visibility import inline_hiding


class InlineHidingTests(unittest.TestCase):
    def test_cascade_priority_and_invalid_values(self):
        for key, hide, show in [
            ("display", "none", "block"),
            ("visibility", "hidden", "visible"),
            ("visibility", "collapse", "initial"),
            ("content-visibility", "hidden", "auto"),
        ]:
            for earlier, later, hidden in [
                (hide, show, False), (show, hide, True),
                (hide + "!important", show, True),
                (hide + "! IMPORTANT", show + " !important", False),
                (show + "!important", hide, False),
                (hide, show + " !other", True),
                (hide, "not-a-value", True), (show, hide + " later", False),
            ]:
                style = f"{key}:{earlier};color:blue; {key.upper()}: {later}"
                value = f'<div style="{style}">Example</div>'
                self.assertEqual(extract_html(value), [] if hidden else [Block("Example")], style)

    def test_style_shorthand_and_display_keywords(self):
        self.assertEqual(inline_hiding("display:none;display:inline grid"), (False, None))
        self.assertEqual(inline_hiding("display:none; all:initial"), (False, False))
        self.assertEqual(inline_hiding("all:initial!important; visibility:hidden"), (False, False))
        self.assertEqual(inline_hiding("visibility:hidden; visibility:inherit"), (False, None))
        self.assertEqual(inline_hiding("display:none!important;all:unset"), (True, None))
        self.assertEqual(inline_hiding("display:none;visibility:visible"), (True, False))

    def test_comments_distinguish_identifiers_from_separate_tokens(self):
        for css in [
            "/* ignored */display:/**/none", "Display/**/:NONE !/**/important",
            "color:red;visibility: /* ; display:block; */ hidden", "visibility:collapse/*",
        ]:
            self.assertEqual(extract_html(f'<p style="{css}">Test</p>'), [], css)
        for css in ("disp/**/lay:none", "display:no/**/ne", "/* display:none; */"):
            self.assertEqual(extract_html(f'<p style="{css}">Test</p>'), [Block("Test")])

    def test_declarations_in_quoted_or_nested_values_are_inert(self):
        for custom in [
            "'name;display:none;'", '"name;visibility:collapse;"',
            r"'x\' ;display:none;'", "fn(abc;visibility:hidden;)",
            "{a;display:none;}", "[;display:none;]", "x\\;display:none;",
            "fn(first(');display:none;'), second)",
        ]:
            style = "--content:" + escape(custom) + ";color:blue"
            self.assertEqual(extract_html(f'<p style="{style}">Test</p>'), [Block("Test")])
            self.assertFalse(extract_html(f'<p style="{style};display:none">Test</p>'))

    def test_large_declarations_and_deep_nesting(self):
        for prefix in (";" * 50000, "/*x*/" * 15000, "--x:" + "(" * 10000 + ")" * 10000 + ";"):
            self.assertEqual(inline_hiding(prefix + "display:none"), (True, None))
        self.assertEqual(inline_hiding("color:blue; --x:';display:none;"), (False, None))


class NestedVisibilityTests(unittest.TestCase):
    def test_visibility_can_be_reset_inside_an_ancestor(self):
        html = (
            '<div style="visibility:hidden">Discard <span>still hidden</span>'
            '<p style="visibility:visible">First <i>paragraph.</i></p>'
            '<p style="visibility:initial">Second paragraph.</p>'
            '<div style="visibility:inherit">Still hidden</div></div><p>Last.</p>'
        )
        self.assertEqual(extract_html(html),
                         [Block("First paragraph."), Block("Second paragraph."), Block("Last.")])

    def test_descendants_cannot_reopen_suppressed_subtrees(self):
        for element in ("div hidden", 'div aria-hidden="true"', "template", "noscript",
                        'div style="display:none"', 'div style="content-visibility:hidden"'):
            content = (f"<{element}>" + '<p style="display:block; visibility:visible">'
                       "Discard this material.</p>" + f"</{element.split()[0]}>")
            self.assertFalse(extract_html(content), element)

    def test_hidden_breaks_and_inline_literals_preserve_offsets(self):
        html = ('<p>Run <code>go<br hidden>()</code><br style="display:none">'
                '<br aria-hidden="true"> now.</p><pre>left<br hidden>right</pre>')
        self.assertEqual(extract_html(html), [
            Block("Run go() now.", literal_spans=((4, 8),)), Block("leftright", "code"),
        ])
        self.assertEqual(extract_html("left<hr hidden>right"), [Block("leftright")])

    def test_hidden_text_does_not_count_as_visible_links_or_article_evidence(self):
        html = ('<article><p>This passage describes a small port on the northern coast.'
                '<a href="#" style="display:/**/none">' + "Hidden " * 50 + '</a></p>'
                '<h1 style="visibility:hidden">Hidden</h1>'
                '<p style="display:none; display:block">The boats returned before nightfall.</p>'
                '</article>')
        for mode in ("combined", "english"):
            for body in (False, True):
                result = filter_document(html, input_format="html", mode=mode, article_body=body)
                self.assertEqual([d.block.link_ratio for d in result.decisions], [0, 0])
                self.assertEqual(result.text, "This passage describes a small port on the northern coast."
                                 "\n\nThe boats returned before nightfall.")
