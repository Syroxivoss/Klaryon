"""Keep the numbered description with a distinct code example."""

import unittest

from klaryon import filter_document
from klaryon.html import extract_html


FIRST = "<p>The instruments record a separate measurement at each step along the coastal trail.</p>"
NEXT = "<p>We can now use the observations to produce a table that shows changes over time.</p>"
LAST = "<p>Compare the results from each instrument before applying the correction to the final table.</p>"
FILE = '<span class="file-name">Filename: src/weather.py</span>'
CODE = "<pre><code>for x in records:\n    print(<span>x</span>)</code></pre>"
LABEL = '<a href="#private-target">Example 2-3</a>'
NOTE = ": Store the daily <code>value</code> before processing the next record"


def example(code=CODE, label=LABEL, note=NOTE, filename=""):
    return ('<figure class="code-example" id="private-target">' + filename + code
            + '<figcaption>' + label + note + '</figcaption></figure>')


def decisions(page, **options):
    return filter_document(page, input_format="html", article_body=True, **options).decisions


def body(text, tag="main"):
    return f"<{tag}>{FIRST}{text}{LAST}</{tag}>"


def recovered(page, **options):
    return [d for d in decisions(page, **options) if d.reasons[0] in {"code_caption", "code_filename"}]


class CodeExamples(unittest.TestCase):
    def test_numbered_link_supports_literal_explanation(self):
        for tag in ("main", "article"):
            page = body(example() + "<p>The reader can now choose:</p><ul><li>Minimum</li><li>Maximum</li></ul>", tag)
            for settings in ({}, {"mode": "english"}, {"review_repeats": True}, {"review_noise": True}):
                note, = recovered(page, **settings)
                self.assertEqual(note.reasons, ("code_caption",))
                self.assertEqual(note.action, "keep")
                self.assertEqual(note.kept_text, "Example 2-3: Store the daily value before processing the next record")
                a, b = note.block.literal_spans[0]
                self.assertEqual(note.kept_text[a:b], "value")
            self.assertNotIn("private-target", repr(extract_html(page, article_body=True)))

    def test_filenames_follow_different_code(self):
        second = example(CODE.replace("print", "save"), LABEL.replace("2-3", "2-4"), filename=FILE)
        page = body(example(filename=FILE) + NEXT + second.replace("private-target", "second"))
        self.assertEqual([d.reasons[0] for d in recovered(page)], ["code_filename", "code_caption"] * 2)
        kept = [d.kept_text for d in decisions(page) if d.kept_text]
        self.assertEqual(kept.count("Filename: src/weather.py"), 2)
        self.assertEqual(kept[2], "for x in records:\n    print(x)")
        self.assertEqual(kept[6], "for x in records:\n    save(x)")

    def test_copied_code_does_not_restore_a_repeat_or_an_orphan_caption(self):
        second = example(label=LABEL.replace("2-3", "2-4"), filename=FILE)
        page = body(example(filename=FILE) + NEXT + second.replace("private-target", "second"))
        rows = decisions(page)
        self.assertEqual([d.reasons[0] for d in rows[-4:-1]], ["block_copy", "block_copy", "article_caption"])
        self.assertFalse(any(d.kept_text for d in rows[-4:-1]))

    def test_not_photos_widgets_or_unrelated_links(self):
        for fragment in (
            example('<img alt="Example" src="local.png">'), example(CODE + "<img>"),
            example(CODE.replace("x</span>", "x<img></span>")), example(CODE + "<button>Run</button>"),
            example(CODE + CODE), example(CODE.replace("code", "b")),
            example(label=LABEL.replace("#", "/ad#")), example(label=LABEL.replace("href", "download href")),
            example(label=LABEL.replace("href", 'role="button" href')),
            example(label=LABEL.replace("Example 2-3", "More examples")),
            example(note=NOTE + ' <a href="/next">more</a>'),
            example(note=": Subscribe to see the next part of the exercise"),
            example(note=": The reader can contact someone@example.org to order the book"),
            example(filename=FILE.replace("src/", "../")), example(filename=FILE.replace("src/", "https://")),
            example().replace("code-example", "sponsored listing"), example().replace("code-example", "photo"),
            example().replace("</figure>", ""), example().replace("</figcaption>", ""),
            '<div class="ad-banner">' + example() + "</div>", "<aside>" + example() + "</aside>",
        ):
            with self.subTest(fragment=fragment):
                self.assertFalse(recovered(body(fragment)))
                self.assertFalse(recovered(body(fragment), mask_contacts=False))

    def test_separate_articles_do_not_supply_each_others_context(self):
        for page in (FIRST + example() + LAST, "<main>" + example() + LAST + "</main>",
                     "<article>" + FIRST + example() + FIRST + "</article>",
                     "<article>" + FIRST + example() + "</article><article>" + LAST + "</article>"):
            self.assertFalse(recovered(page))

    def test_general_filter_and_ordinary_caption_stay_independent(self):
        page = body(example())
        plain = filter_document(page, input_format="html")
        self.assertFalse(any(d.block.article or d.reasons == ("code_caption",) for d in plain.decisions))
        with self.assertRaisesRegex(ValueError, "Article body selection requires"):
            recovered(page, mode="baseline")
        rows = decisions(body(example(CODE + "<img>") + NEXT + example().replace("private-target", "next")))
        self.assertEqual(rows[2].reasons, ("article_caption",))
        self.assertEqual(rows[4].reasons, ("block_copy",))
        self.assertEqual(rows[5].reasons, ("article_caption",))

    def test_localized_example_and_filename(self):
        sample = example(label=LABEL.replace("Example", "Örnek"), filename=FILE.replace("Filename", "Dosya adı"),
                         note=": Program bir sonraki kaydı işlemeden önce son ölçümü saklar.")
        self.assertEqual([d.reasons for d in recovered(body(sample))], [("code_filename",), ("code_caption",)])
