"""Bilingual Markdown contracts and safety invariants for local HTML."""
from contextlib import redirect_stderr, redirect_stdout
import gzip
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from experiments.structure import common_lines, measure, read_pairs
from tests.test_news_flow import news
from klaryon import extract_markdown, filter_document, filter_markdown
from klaryon.cli import main
from klaryon.html import _parse_html, html_with_gaps
from klaryon.markdown_layout import LayoutReader


def snippet(topic, tr):
    """Make small bilingual unit inputs without reading an evaluation directory."""
    if topic == "news":
        return news(tr)
    title, first, last = (("Deney kaydı", "Ölçümler", "Sonuçlar") if tr
                          else ("Trial log", "Observations", "Results"))
    a = ("Salı günü kuzeydeki iki farklı noktadan toplanan örneklerin sayısını bütün ekip üyeleriyle birlikte deftere kaydettik."
         if tr else "The team recorded the number of samples collected in two northern districts on Tuesday.")
    b = ("Güneyde çalışan ekipler gün boyunca toplanan örneklerin haritaya göre daha geniş bir alana yayıldığını fark etti."
         if tr else "Three teams working in the south reported that the number of samples was much higher than expected.")
    if topic == "headings":
        levels = [(i, f"{first} {i}") for i in range(2, 7)]
        tags = "".join(f"<h{i}>{text}</h{i}>" for i, text in levels)
        return (f"<article><h1>{title}</h1><p>{a}</p>{tags}<p>{b}</p></article>",
                "\n\n".join([f"# {title}", a, *("#" * i + " " + text for i, text in levels), b]))
    if topic == "intro":
        heading = "Ekibin ilk gözlemleri yayımlandı" if tr else "First results of the field study"
        lead = ("İlk gözlemler kuzeydeki iki farklı noktadan toplanan örneklerin eski haritaya göre daha geniş bir alana yayıldığını gösterdi"
                if tr else "The first field study found that the number of samples collected in two northern districts was higher than expected")
        date = "Yayın tarihi 16 Nisan 2025" if tr else "Published: 16 Apr 2025"
        source = (f'<main><h1>{heading}</h1><p>{lead}</p><p><a href="/a">Avery Reed</a></p>'
                  f'<p>{date}</p><p><a href="/b">Full archive</a></p><p><a href="/c">Photo gallery</a></p>'
                  f'<p>{a}</p><p>{b}</p></main>')
        return source, "\n\n".join((f"# {heading}", lead, a, b))
    if topic == "lists":
        return (f'<ol start="2"><li>{title}<ul><li>{first}</li></ul></li><li>{last}</li></ol>',
                f"2. {title}\n   - {first}\n3. {last}")
    if topic == "tables":
        return (f"<table><tr><th>{first}</th><th>{last}</th></tr><tr><td>{title}</td><td>9</td></tr></table>",
                f"| {first} | {last} |\n| --- | --- |\n| {title} | 9 |")
    if topic == "code":
        value = f'if sample:\n    print("{title}")'
        return f'<pre><code class="language-python">{value}</code></pre>', f"```python\n{value}\n```"
    if topic == "latex":
        return f"<p>{a} \\(n=4\\)</p>", f"{a} $n=4$"
    if topic == "mathml":
        return (f"<p>{a} <math><mfrac><mi>n</mi><mn>2</mn></mfrac></math></p>",
                f"{a} $\\frac{{n}}{{2}}$")
    raise ValueError(topic)


def examples():
    for topic in ("intro", "headings", "news", "lists", "tables", "code", "latex", "mathml"):
        for language in ("en", "tr"):
            yield topic, language, *snippet(topic, language == "tr")


def check_fixture(case: unittest.TestCase, topic: str) -> None:
    for tr in (False, True):
        with case.subTest(topic=topic, tr=tr):
            source, expected = snippet(topic, tr)
            case.assertEqual(extract_markdown(source), expected)


class FeatureTests(unittest.TestCase):
    def test_headings(self):
        check_fixture(self, "headings")

    def test_intro(self):
        check_fixture(self, "intro")

    def test_news_with_ads_and_discussion(self):
        check_fixture(self, "news")

    def test_numbered_headings_and_trailing_hashes_are_literal(self):
        source = "<main><h2>1. River study</h2><h3>2) Örnek <code>x</code></h3><h4>Scale ###</h4></main>"
        rendered = extract_markdown(source, article_body=False)
        self.assertEqual(rendered, "## 1. River study\n\n### 2) Örnek `x`\n\n#### Scale \\###")
        plain = extract_markdown("<p>1. River study and the limits of a small field observation.</p>",
                                 article_body=False)
        self.assertTrue(plain.startswith("1\\. River study"))

    def test_reviewed_title_needs_one_confirmed_neighbor(self):
        source, _ = snippet("intro", False)
        doc = filter_markdown(source)
        self.assertTrue(doc.markdown.startswith("# First results of the field study"))
        self.assertNotIn("First results", doc.body.text)
        self.assertNotIn("First results", extract_markdown(source, include_title=False))
        for html in (source.replace("Avery Reed", "Avery 12"),
                     source.replace("<h1>", "<h1>Directory heading</h1><h1>"),
                     source.replace("First results", "staff@example.org First results"),
                     source.replace("<h1>", '<h1><a href="/">').replace("</h1>", "</a></h1>")):
            with self.subTest(source=html):
                self.assertNotIn("First results", extract_markdown(html))

    def test_lists(self):
        check_fixture(self, "lists")

    def test_tables(self):
        check_fixture(self, "tables")

    def test_code(self):
        check_fixture(self, "code")

    def test_latex(self):
        check_fixture(self, "latex")

    def test_mathml(self):
        check_fixture(self, "mathml")

    def test_feature_metric_counts_reorder_and_indent_errors(self):
        self.assertEqual(common_lines(["a", "    b", "c"], ["a", "c", "    b"]), 2)
        self.assertEqual(common_lines(["\ta"], ["  a"]), 0)
        self.assertEqual(common_lines(["x", "x"], ["x"]), 1)
        s = measure(extract_markdown, examples())
        self.assertEqual(s["en"]["pages"], s["tr"]["pages"])
        self.assertGreaterEqual(s["en"]["pages"], 6)
        self.assertEqual(s["all"]["f1"], 1.0)

    def test_structure_measurement_needs_complete_local_pairs(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                read_pairs(root)
            item = root / "title.tr.html"
            item.write_text("<h2>Başlık</h2>", encoding="utf-8")
            with self.assertRaises(ValueError):
                read_pairs(root)
            item.with_suffix(".md").write_text("## Başlık\n", encoding="utf-8")
            score = measure(extract_markdown, read_pairs(root))
            self.assertEqual(score["all"]["exact"], 1)
            self.assertEqual(score["title"], score["tr"])
            (root / "title.en.md").write_text("## Title", encoding="utf-8")
            with self.assertRaises(ValueError):
                read_pairs(root)

    def test_structural_reader_keeps_block_coordinates_and_evidence(self):
        for topic, lang, source, _ in examples():
            for article in (True, False):
                with self.subTest(topic=topic, language=lang, article=article):
                    reader, gaps = _parse_html(source, lambda: LayoutReader(article_body=article))
                    self.assertEqual((reader.blocks, gaps),
                                     html_with_gaps(source, article_body=article, preserve_math=True))
                    self.assertEqual(len(reader.layout), len(reader.blocks))


class ContentTests(unittest.TestCase):
    def test_title_has_an_explicit_body_only_option(self):
        source, _ = snippet("headings", False)
        self.assertTrue(extract_markdown(source).startswith("# Trial log\n"))
        self.assertNotIn("Trial log", extract_markdown(source, include_title=False))
        self.assertNotIn("Trial log", filter_document(source, input_format="html", article_body=True).text)

    def test_presentation_syntax_never_enters_the_body_text_or_evidence(self):
        for _, _, source, _ in examples():
            for article in (True, False):
                document = filter_markdown(source, article_body=article)
                reference = filter_document(source, input_format="html", article_body=article, preserve_math=True)
                self.assertEqual(document.body, reference)
                self.assertEqual(document.markdown, extract_markdown(source, article_body=article))

    def test_literal_ampersands_and_visible_entity_names_remain_distinct(self):
        source = "<p>Use English &amp; Turkish in the text and show &amp;lt; as a literal example.</p>"
        value = extract_markdown(source)
        self.assertIn("English & Turkish", value)
        self.assertIn("&amp;lt;", value)

    def test_hide_controls_and_nested_templates(self):
        source = (
            '<main><h2>Context</h2><script><h1>Secret</h1></script>'
            '<p>The visible readings were recorded separately on every day of the experiment.</p>'
            '<template><p>Secret</p><div><h1>Secret</h1></div></template>'
            '<ul><li hidden>Secret</li><li>Retained</li></ul>'
            '<nav><p>$$x + Secret$$</p></nav><footer><pre>Secret</pre></footer></main>'
        )
        actual = extract_markdown(source)
        self.assertIn("visible readings", actual)
        self.assertIn("- Retained", actual)
        self.assertNotIn("Secret", actual)

    def test_no_raw_html_link_target_or_unmasked_contact(self):
        source = (
            '<article><p>Use &lt;script&gt; or [text](file) in this ordinary sentence. '
            'Read <a href="/secret">more</a> at test@example.com and try <code>x &lt; 2</code>.</p></article>'
        )
        actual = extract_markdown(source)
        self.assertIn("&lt;script&gt;", actual)
        self.assertIn(r"\[text\](file)", actual)
        self.assertIn("`x < 2`", actual)
        self.assertNotIn("secret", actual)
        self.assertNotIn("example.com", actual)
        self.assertIn("test@example.com", extract_markdown(source, mask_contacts=False))

    def test_currency_is_not_a_formula(self):
        actual = extract_markdown("<p>The two items cost $5 and $10 in the local catalog this week.</p>")
        self.assertIn("$5 and $10", actual)

    def test_no_unclosed_markup_or_block_syntax_from_visible_prose(self):
        for value in ("# User input with a longer sentence that should be read as ordinary text.",
                      "1. A sentence that happened to start with a number in the original context."):
            actual = extract_markdown(f"<p>{value}</p>")
            self.assertIn("\\", actual)
            self.assertEqual(actual.replace("\\", ""), value)

    def test_code_syntax_and_fence_lengths(self):
        for n in (1, 2, 3, 30):
            ticks = "`" * n
            source = '<pre><code class="language-c++">  x &lt; y;\r\n\t' + ticks + "</code></pre>"
            fence = "`" * max(3, n + 1)
            self.assertEqual(extract_markdown(source), f"{fence}c++\n  x < y;\n\t{ticks}\n{fence}")
        self.assertEqual(extract_markdown('<pre class="language-`danger">a<br>b</pre>'), "```\na\nb\n```")

    def test_inline_backticks_and_tags_inside_code(self):
        source = "<p>Run the <code>`a`</code> example before trying the next command in this sequence.</p>"
        self.assertIn("`` `a` ``", extract_markdown(source))
        source = '<pre>one<span hidden>Secret</span>\n    two<script>Secret</script>\nthree</pre>'
        self.assertEqual(extract_markdown(source), "```\none\n    two\nthree\n```")

    def test_reversed_and_continued_items(self):
        self.assertEqual(extract_markdown("<ol reversed><li>A<li>B<li>C</ol>"), "3. A\n2. B\n1. C")
        self.assertEqual(extract_markdown("<ul><li>New<ul><li><p>first</p><p>more</p></li></ul></li></ul>"),
                         "- New\n  - first\n\n    more")

    def test_table_privacy_and_omitted_cells(self):
        source = ('<table><tr><td>Contact</td><td>user@example.com</td><td>Note</td>'
                  '<td hidden>Secret</td></tr><tr><td></td><td>0</td><td>5</td></tr></table>')
        actual = extract_markdown(source)
        self.assertNotIn("Secret", actual)
        self.assertNotIn("example.com", actual)
        self.assertIn(r"| Contact | \[EMAIL\] | Note |", actual)
        self.assertIn("|  | 0 | 5 |", actual)

    def test_table_paragraphs_headerless_and_separate_grids(self):
        first = "<table><tr><th>Name<th>Note<tr><td><p>K</p><p>Copy</p></td><td>ok</td></tr></table>"
        second = "<table><tr><td>Unit</td><td>5</td></tr></table>"
        self.assertEqual(extract_markdown(first + second),
                         "| Name | Note |\n| --- | --- |\n| K<br>Copy | ok |\n\n"
                         "|  |  |\n| --- | --- |\n| Unit | 5 |")

    def test_excessive_spans_never_allocate_a_large_grid(self):
        source = "<table><tr><td colspan='999999999'>Reading<td>42</table>"
        actual = extract_markdown(source)
        self.assertIn("Reading", actual)
        self.assertIn("42", actual)
        self.assertLess(len(actual), 80)

    def test_standalone_tex_and_code_isolation(self):
        self.assertEqual(extract_markdown(r"<p>\[x=2\]</p>"), "$$\nx=2\n$$")
        self.assertEqual(extract_markdown("<p>$x$</p>"), "$x$")
        self.assertEqual(extract_markdown(r"<pre>\[x=2\]</pre>"), "```\n\\[x=2\\]\n```")
        self.assertNotIn("20", extract_markdown("<nav><p>$$x=20$$</p></nav>"))

    def test_malformed_math_is_never_promoted_to_valid_notation(self):
        for formula in ('<mfrac><mi>y</mi></mfrac>', '<mfrac linethickness="0"><mi>x</mi><mi>y</mi></mfrac>',
                        '<mfrac><mi>x</mi><mi hidden>Secret</mi></mfrac>'):
            actual = extract_markdown(f"<main><p>We show <math>{formula}</math> in this explanation of the result.</p></main>")
            self.assertNotIn(r"\frac", actual)
            self.assertNotIn("Secret", actual)

    def test_annotation_omission_and_masked_math_fallback(self):
        source = ('<main><p>Compare the value <math><semantics><mi>α</mi><annotation>Secret</annotation>'
                  '</semantics></math> with the result <math><mtext>test@example.com</mtext></math> today.</p></main>')
        actual = extract_markdown(source)
        self.assertIn(r"$\alpha$", actual)
        self.assertNotIn("Secret", actual)
        self.assertNotIn("example.com", actual)

    def test_empty_and_hidden_document(self):
        for html in ("", "<script>let x = 1;</script>", "<main hidden><h1>Never return</h1></main>"):
            self.assertEqual(extract_markdown(html), "")


class MarkdownCommandTests(unittest.TestCase):
    def test_stdout_and_new_file_with_gzip_and_bom(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "input.html.gz"
            target = Path(folder) / "out.md"
            source.write_bytes(gzip.compress("\ufeff<h2>İşlem</h2>".encode()))
            out = StringIO()
            with redirect_stdout(out):
                self.assertEqual(main(["markdown", str(source), "--general"]), 0)
            self.assertEqual(out.getvalue(), "## İşlem\n")
            args = ["markdown", str(source), "--out", str(target)]
            self.assertEqual(main(args), 0)
            self.assertEqual(target.read_bytes(), "## İşlem\n".encode())
            target.write_text("preserve", encoding="utf-8")
            with redirect_stderr(StringIO()):
                self.assertEqual(main(args), 1)
            self.assertEqual(target.read_text(encoding="utf-8"), "preserve")

    def test_invalid_utf8_does_not_create_output(self):
        with TemporaryDirectory() as folder:
            source = Path(folder) / "input.html"
            target = Path(folder) / "out.md"
            source.write_bytes(b"\xff")
            with redirect_stderr(StringIO()):
                self.assertEqual(main(["markdown", str(source), "--out", str(target)]), 1)
            self.assertFalse(target.exists())
