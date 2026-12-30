"""Keep form values and incomplete markup separate from visible HTML prose."""

import gzip
from html import escape
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.html import _Blocks, extract_html
from klaryon.pipeline import run
from klaryon.preview import build_preview
from klaryon.quality import comparison_decisions
from klaryon.verify import verify_run


LEFT = "Researchers collected rainwater from the roof of the school every day for the first three months of the year."
RIGHT = "They used a second gauge on the other side of the village to check their results during the rainy season."
DRAFT = "Sample local note that should never enter the text, reports, reviews or rule evidence."
VALUE = '<div data-note="canary">This material belongs to the control.</div>'
INTRO = f"<article><p>{LEFT}</p>"
END = f"<p>{RIGHT}</p></article>"


def texts(source, **opts):
    return [b.text for b in extract_html(source, **opts)]


class FieldTextTests(unittest.TestCase):
    def test_ignore_controls_and_fallback_markup_at_extraction(self):
        for tag in ("textarea", "TEXTAREA", "noembed", "noframes", "iframe", "title"):
            for inside in (DRAFT, escape(VALUE), VALUE, f"</article><p>{DRAFT}</p>", "<script>" + DRAFT):
                html = INTRO + f'<{tag} id="opaque">{inside}</{tag.lower()}>' + END
                for article in (False, True):
                    with self.subTest(tag=tag, article=article, inside=inside[:20]):
                        self.assertEqual(texts(html, article_body=article, preserve_math=True), [LEFT, RIGHT])
                self.assertNotIn(DRAFT, repr(comparison_decisions(html, "html")))

    def test_inline_control_preserves_the_visible_word_boundary(self):
        for attr in ("", ' readonly', ' disabled', ' name="local"'):
            self.assertEqual(texts(f"<p>North<textarea{attr}>draft</textarea>station.</p>"), ["North station."])
        for attr in (' hidden', ' aria-hidden="true"', ' style="display:none"'):
            self.assertEqual(texts(f"<p>Rain<textarea{attr}>draft</textarea>fall.</p>"), ["Rainfall."])
        self.assertEqual(texts("<p>left <textarea>draft</textarea> right</p>"), ["left right"])
        self.assertEqual(texts("<pre>cat<textarea>value</textarea>alog</pre>"), ["catalog"])
        self.assertEqual(texts("<p>First.</p><textarea>draft<p>More unpublished text."), ["First."])

    def test_escaped_examples_and_literal_blocks_stay_intact(self):
        code = '<textarea id="example">A &amp; B</textarea>'
        literal = f"<pre><code>{escape(code)}</code></pre>"
        for html in (literal, f"<xmp>{code}</xmp>", f"<xmp>{code}</xmp/>", f"<plaintext>{code}"):
            for article in (False, True):
                result = filter_document(html, input_format="html", article_body=article)
                self.assertEqual(result.text, code)
                self.assertEqual(result.decisions[0].block.kind, "code")
        self.assertEqual(texts("<xmp>  a < b\n  c > d</xmp><p>Next.</p>"), ["  a < b\n  c > d", "Next."])
        self.assertEqual(texts("<plaintext>one</plaintext><p>two</p>"), ["one</plaintext><p>two</p>"])
        self.assertEqual(texts("<xmp>Unclosed <p>example"), ["Unclosed <p>example"])

    def test_cut_off_attributes_and_comments_do_not_become_prose(self):
        for tail in ("<!--", "<!-- draft <div>hidden</div>", "</section", "<a", '<a href="quoted > text',
                     "<textarea name='draft'", '<p data-name="secret', '<!--<p>unexpected'):
            self.assertEqual(texts(INTRO + tail), [LEFT])
        for visible in ("2 < 3", "3 > 1", "a <= 8", "value <-1", "x < y", "less than <"):
            self.assertEqual(texts("<p>" + visible), [visible])
        self.assertEqual(texts("<p>a&lt;b</p>"), ["a<b"])
        for comment in ("<!-->", "<!--->", "<!-- empty -->"):
            self.assertEqual(texts(f"{INTRO}{comment}{END}"), [LEFT, RIGHT])

    def test_quotes_do_not_close_a_tag_early(self):
        for attrs in (' name=">hidden"', ' value = ">secret" title=">hidden"', " item='a > b'",
                      ' data-id="> > >" foo=" > > >"'):
            html = f"<p>{LEFT}</p{attrs}><p>{RIGHT}</p>"
            self.assertEqual(texts(html), [LEFT, RIGHT])
        self.assertEqual(texts(f'<p>{LEFT}</p data-id="private > value'), [LEFT])

    def test_fragmented_reader_and_complete_input_agree(self):
        for tag in ("textarea", "noembed", "noframes", "xmp", "plaintext"):
            html = f'{INTRO}<{tag}>{VALUE}</{tag}>{END}'
            expected = extract_html(html, article_body=True)
            for size in (1, 2, 5, 30, 71):
                reader = _Blocks(article_body=True)
                for index in range(0, len(html), size):
                    reader.feed(html[index:index + size])
                reader.close()
                reader._flush()
                self.assertEqual(reader.blocks, expected)

    def test_reviews_workers_audit_and_replay_omit_field_values(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source, dest = root / "records.jsonl.gz", root / "out"
            with gzip.open(source, "wt", encoding="utf8") as stream:
                for tag in ("textarea", "noembed", "noframes"):
                    html = f"{INTRO}<{tag}>{DRAFT}{VALUE}</{tag}>{END}"
                    print(json.dumps({"id": tag, "html": html}), file=stream)
            dest.mkdir()
            outputs = []
            for mode, expected in (("none", 3), ("exact", 1)):
                where = dest / mode
                stats = run(source, where, workers=2, dedup=mode, article_body=True, audit_information=True)
                self.assertEqual(stats["written"], expected)
                records = [json.loads(row) for row in (where / "clean.jsonl").read_bytes().splitlines()]
                self.assertEqual([r["text"] for r in records], ["\n\n".join((LEFT, RIGHT))] * expected)
                self.assertTrue(verify_run(where, source=source)["replayed"])
                outputs.extend(where.iterdir())
            preview = root / "sample.html"
            build_preview(source, preview, article_body=True)
            for path in [*outputs, preview]:
                data = path.read_bytes()
                for value in (DRAFT, "canary", "belongs to the control"):
                    self.assertNotIn(value.encode("utf8"), data)
