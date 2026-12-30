"""A visible empty line marker can separate adjacent words."""
import unittest

from klaryon import filter_document, filter_markdown


LEAD = "After closing time we set a lamp on the table to check how well it lit the room."
END = "We repeated the experiment in the library on the other side of the river and compared notes."


def document(value):
    return f"<article><p>{LEAD}</p><div>{value}</div><p>{END}</p></article>"


class EmptyBreakTests(unittest.TestCase):
    def test_empty_markers_keep_words_separate_even_next_to_emphasis(self):
        for label in ("br", "line-break", "linebreak", "plain BR", "line-break spacer"):
            for heading, body in (
                ("The final trial", "The instrument showed a different value when the second lamp was switched off."),
                ("Deneyin sonucu", "Akşam bir kez daha ölçüm yaptık ve ilk sonucu doğruladık."),
            ):
                src = document(f'<span class="strong">{heading}</span><span class="{label}"></span>{body}')
                with self.subTest(label=label, title=heading):
                    md = filter_markdown(src)
                    self.assertIn(heading + " " + body, md.body.text)
                    self.assertIn(heading + " " + body, md.markdown)
                    self.assertEqual(md.body.text, filter_document(src, input_format="html", article_body=True).text)
                    self.assertIn(heading + body, filter_document(src, input_format="html", mode="baseline").text)

    def test_marks_are_local_and_never_change_an_emphasized_word(self):
        for token in (
            '<span class="br">li</span>', '<span class="br"><i>li</i></span>',
            '<span>li</span>', '<span class="bright">li</span>', '<span class="line-break">li</span>',
            '<span class="br" hidden></span>li', '<span class="br" aria-hidden="true"></span>li',
            '<span class="br" style="display:none"></span>li', '<span class="br" role="button"></span>li',
            '<span class="br" onclick="void(0)"></span>li', '<span class="breakfast"></span>li',
            '<span class="br"><span></span></span>li',
        ):
            src = document(f'The pub{token}cation date of the original report was recorded on the cover of each book.')
            with self.subTest(token=token):
                ds = filter_document(src, input_format="html", article_body=True).decisions
                self.assertIn("publication", " ".join(d.block.text for d in ds))

    def test_inline_and_indented_code_keep_their_original_spacing(self):
        split = '<span class="br"></span>'
        src = document(f'Use the identifier <code>doc{split}Id</code> in the following line of this example.')
        self.assertIn("`docId`", filter_markdown(src).markdown)
        pre = document(f'<pre><code>if flag:\n    doc{split}Id = 17</code></pre>')
        self.assertIn("    docId = 17", filter_markdown(pre).markdown)

    def test_equations_and_adjacent_literals_keep_their_offsets(self):
        for formula, expected in (
            (r"\(a^2+b^2=c^2\)", "$a^2+b^2=c^2$"),
            ("<math><mrow><mi>a</mi><mo>+</mo><mi>b</mi></mrow></math>", "$a + b$"),
        ):
            source = document(f'The result<span class="br"></span>Our expression {formula} '
                              'keeps the same letters and the original identifier <code>resultId</code>.')
            md = filter_markdown(source).markdown
            self.assertIn("The result Our expression " + expected, md)
            self.assertIn("`resultId`.", md)
