"""JATS source structure controls visibility before block and formula extraction."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.jats_xml import parse_article
from klaryon.pipeline import run
from klaryon.preview import build_preview
from klaryon.review import build_review
from klaryon.verify import verify_run


_LEAD = "The local group completed a survey of the river bank at noon."
_END = "The station recorded the final measurement before sunset."
_FILE = "<supplementary-material><label>Map</label><caption><p>A second route.</p></caption></supplementary-material>"


def document(value, front="", after=""):
    return f"<article><front><article-meta>{front}</article-meta></front><body>{value}</body>{after}</article>"


def read(value, **opts):
    return filter_document(document(value), input_format="jats", **opts)


class VisibleArticle(unittest.TestCase):
    def test_hidden_content_is_unavailable_even_to_secondary_readers(self):
        source = document(
            f'<p>{_LEAD}</p><sec hidden="hidden"><title>SECRET</title>'
            '<p style="visibility:visible">SECRET</p></sec>'
            '<fig><caption><p aria-hidden=" TRUE ">SECRET</p></caption></fig>'
            '<table-wrap><table><tr><td hidden="">SECRET</td><td>Included</td></tr></table></table-wrap>'
            f'<p>{_END}</p>',
            '<title-group><article-title style="display:none">SECRET</article-title></title-group>'
            '<abstract hidden=""><p>SECRET</p></abstract><abstract><p>Observed.</p></abstract>',
            '<back><ref-list><ref hidden="hidden"><mixed-citation>SECRET</mixed-citation></ref>'
            '<ref><mixed-citation>Book <italic hidden="">SECRET</italic> reference</mixed-citation></ref>'
            '</ref-list></back>',
        )
        self.assertNotIn("SECRET", "".join(parse_article(source).itertext()))
        result = filter_document(source, input_format="jats")
        self.assertNotIn("SECRET", str(result))
        self.assertEqual(result.text, "\n\n".join(["Observed.", _LEAD, _END]))
        self.assertEqual(result.jats.abstracts, 1)
        self.assertEqual(result.jats.references, 1)
        self.assertEqual([d.block.text for d in result.decisions if d.action == "review"],
                         ["Included", "Book reference"])

    def test_tail_and_neighbor_boundaries_survive_hidden_descendants(self):
        source = document(
            '<p>First<italic style="content-visibility:hidden">SECRET<bold>SECRET</bold></italic>'
            'second<bold aria-hidden="true">SECRET</bold>third.</p>',
            '<abstract>Early<bold hidden="">SECRET</bold>observations.</abstract>')
        result = filter_document(source, input_format="jats")
        self.assertEqual(result.text, "Early observations.\n\nFirst second third.")
        self.assertNotIn("SECRET", str(result))

    def test_overridden_and_unrelated_attributes_remain_visible(self):
        for attrs in ('aria-hidden="false"', 'style="display:none;display:block"',
                      'style="visibility:visible"', 'other:hidden="true" xmlns:other="urn:other"',
                      'title="hidden"'):
            with self.subTest(attrs=attrs):
                self.assertEqual(read(f"<p {attrs}>{_LEAD}</p>").text, _LEAD)

    def test_structure_checks_still_inspect_suppressed_subtrees(self):
        with self.assertRaisesRegex(ValueError, "single body"):
            parse_article('<article><body/><body hidden="hidden"/></article>')
        with self.assertRaisesRegex(ValueError, "limits"):
            parse_article(document('<sec hidden="">' + "<sec>" * 96 + "</sec>" * 96 + "</sec>"))
        for root in ('<article hidden="hidden"><body>', '<article><body aria-hidden="true">'):
            self.assertFalse(filter_document(root + '<p>SECRET</p></body></article>',
                                             input_format="jats").decisions)

    def test_missing_value_is_not_silently_joined_to_its_unit(self):
        formula = '<math><mn>SECRET</mn></math>'
        for tag in ("inline-formula", "disp-formula", "tex-math"):
            result = read(f'<p>The value was <{tag} hidden="">{formula}</{tag}> metres.</p>')
            self.assertEqual(result.text, "")
            self.assertNotIn("SECRET", str(result))
            self.assertEqual(result.decisions[0].reasons, ("unresolved_math",))
            self.assertEqual(result.jats.unresolved, 1)

    def test_visible_output_and_review_pages_never_copy_suppressed_text(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "visible.nxml"
            out = root / "out"
            source.write_text(document(f'<p>{_LEAD}</p><p hidden="">SECRET</p>'
                                       '<fig><caption><p>Map <bold hidden="">SECRET</bold> view</p>'
                                       '</caption></fig>'), encoding="utf-8")
            run(source, out)
            self.assertTrue(verify_run(out, source=source)["replayed"])
            build_preview(source, root / "preview.html")
            build_review(out, root / "review.html")
            for path in [*out.glob("*.json*"), root / "preview.html", root / "review.html"]:
                self.assertNotIn(b"SECRET", path.read_bytes(), path.name)


class AttachmentHeadings(unittest.TestCase):
    def test_untyped_file_section_has_no_orphan_heading(self):
        main = f'<sec><label>4</label><title>Additional maps</title>{_FILE}</sec>'
        for mode in ("combined", "english", "baseline"):
            result = read(f"<p>{_LEAD}</p>{main}<p>{_END}</p>", mode=mode)
            self.assertEqual(result.text, _LEAD + "\n\n" + _END)
            held = [d for d in result.decisions if d.action == "review"]
            self.assertEqual([d.block.text for d in held], ["4 Additional maps", "Map", "A second route."])
            self.assertTrue(all("article_attachment" in d.reasons for d in held))
            self.assertEqual((result.jats.sections, result.jats.supplements), (1, 1))

    def test_mixed_sections_keep_their_headings_and_body(self):
        for item in (f"<p>{_LEAD}</p>", f"<sec><p>{_LEAD}</p></sec>",
                     f"<list><list-item><p>{_LEAD}</p></list-item></list>"):
            for content in (item + _FILE, _FILE + item):
                result = read(f"<sec><title>Maps</title>{content}</sec>")
                self.assertEqual(result.text, "Maps\n\n" + _LEAD)
        for raw in (f'<sec sec-type="methods"><title>Maps</title>{_FILE}</sec>',
                    '<sec><title>Maps</title></sec>'):
            self.assertEqual(read(raw).text, "Maps")

    def test_ancestor_and_explicit_review_categories_are_preserved(self):
        for typed, reason in (("references", "article_references"), ("ack", "article_credits")):
            result = read(f'<sec sec-type="{typed}"><title>Reference</title>{_FILE}</sec>')
            self.assertEqual(result.text, "")
            self.assertIn(reason, result.decisions[0].reasons)
            nested = read(f'<sec sec-type="{typed}"><sec><title>Maps</title>{_FILE}</sec></sec>')
            self.assertEqual(nested.text, "")
            self.assertIn(reason, nested.decisions[0].reasons)
