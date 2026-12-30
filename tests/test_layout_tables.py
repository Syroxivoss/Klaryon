"""Article boundaries in legacy presentation tables and conservative exclusions."""

from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.html import extract_html
from klaryon.pipeline import run
from klaryon.verify import verify_run

_FIRST = "The team mapped the western shore and recorded the positions of all six landing sites."
_SECOND = "The larger boats stayed close to the dock until the heavy morning fog began to clear."
_THIRD = "A family fishing near the stone bridge reported seeing two otters before sunrise."
_TITLE = "<h1>Morning survey</h1>"
_AUTHOR = '<h3 class="post-byline">The river desk</h3>'
_BODY = "".join(f"<p>{s}</p>" for s in (_FIRST, _SECOND, _THIRD))
_CONTENT = _TITLE + _AUTHOR + _BODY


def _table(content=_CONTENT, *, attrs='role="presentation"', before="", after="", head="", end=""):
    return (f"<table {attrs}><tbody>{head}<tr>{before}<td>{content}</td>"
            f"{after}</tr>{end}</tbody></table>")


def _article(source):
    return filter_document(source, input_format="html", article_body=True)


class LayoutTableTests(unittest.TestCase):
    def unchanged(self, source):
        ordinary = filter_document(source, input_format="html")
        result = _article(source)
        self.assertEqual(result.text, ordinary.text)
        self.assertEqual([(d.action, d.reasons) for d in result.decisions],
                         [(d.action, d.reasons) for d in ordinary.decisions])

    def test_only_title_and_credit_are_reviewed(self):
        for attrs in ('role="presentation"', 'role="none"', 'width="90%" cellspacing="2"'):
            source = _table(attrs=attrs, before="<td>Left</td>", after="<td>Right</td>")
            result = _article(source)
            self.assertEqual(result.text, "\n\n".join(["Left", _FIRST, _SECOND, _THIRD, "Right"]))
            self.assertEqual([(d.block.text, d.reasons) for d in result.decisions if d.action == "review"], [
                ("Morning survey", ("article_title",)), ("The river desk", ("article_metadata",)),
            ])
            self.assertIn("The river desk", filter_document(source, input_format="html").text)
            self.assertEqual(extract_html(source), [
                replace(b, article=None) for b in extract_html(source, article_body=True)
            ])

    def test_table_and_cell_structure_must_be_unambiguous(self):
        for example in [
            _table(attrs=""), _table(attrs='role="table" width="600" align="center"'),
            _table(attrs='role="grid"'), _table(head="<caption>Moorings</caption>"),
            _table(head="<colgroup><col></colgroup>"), _table(before="<th>Time</th>"),
            _table(before='<td headers="year">2026</td>'), _table(after='<td rowspan="2">Day</td>'),
            _table(after='<td role="gridcell">Signal</td>'), _table(end="<tr><td>More</td></tr>"),
            _table(after="<td>" + _TITLE + "</td>"), _table(_TITLE + _BODY, after="<td>" + _AUTHOR + "</td>"),
            _table(_BODY, before="<td>" + _TITLE + _AUTHOR + "</td>"),
            _table()[:-8], _table().replace("</tr>", ""), _table().replace("</td>", ""),
            _table(_table()),
        ]:
            with self.subTest(example=example[:65]):
                self.unchanged(example)

    def test_distinct_unlinked_prose_and_visible_authorship_are_required(self):
        masked = "".join(f"<p>{_FIRST} Ask {i}@example.org.</p>" for i in range(3))
        for content in [
            _TITLE + _AUTHOR + f"<p>{_FIRST}</p>" * 3,
            _TITLE + _AUTHOR + masked,
            _TITLE + _AUTHOR + _BODY.replace("<p>", '<p><a href="#">').replace("</p>", "</a></p>"),
            _TITLE + _BODY, _AUTHOR + _BODY, _TITLE + '<p itemprop="datePublished">June</p>' + _BODY,
            _TITLE + _AUTHOR.replace("<h3", "<h3 hidden") + '<p class="article-date">Friday</p>' + _BODY,
            '<h2 itemprop="headline">Morning</h2>' + _AUTHOR + _BODY,
            _TITLE + _AUTHOR + _BODY.replace("<p>", "<p hidden>"),
        ]:
            with self.subTest(content=content[:80]):
                self.unchanged(_table(content))

    def test_nested_data_and_code_keep_original_structure(self):
        nested = ('<table><tr><th>Day</th><th>Reading</th></tr>'
                  '<tr><td>Monday</td><td>42</td></tr></table>')
        sample = '<pre>  count = 42</pre><blockquote>Read the chart.</blockquote>'
        source = _table(_CONTENT + nested + sample)
        result = _article(source)
        tail = [(d.block.kind, d.kept_text) for d in result.decisions[-4:]]
        self.assertEqual(tail, [("table", "Day Reading"), ("table", "Monday 42"),
                                ("code", "  count = 42"), ("quote", "Read the chart.")])
        self.assertNotIn("Morning survey", result.text)

    def test_masked_metadata_is_visible_only_in_review(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "index.html"
            source.write_text(_table(_TITLE + '<p itemprop="author">desk@example.org</p>' + _BODY),
                              encoding="utf-8")
            output = root / "run"
            report = run(source, output, article_body=True, audit_corpus=True)
            self.assertEqual(report["masked_occurrences"], 1)
            self.assertEqual(report["written"], 1)
            self.assertTrue(verify_run(output, source=source)["replayed"])
            queue = [json.loads(row)["text"] for row in (output / "review.jsonl").read_bytes().splitlines()]
            self.assertEqual(queue, ["Morning survey", "[EMAIL]"])
            for path in output.iterdir():
                self.assertNotIn(b"@example.org", path.read_bytes())
