"""JATS validation, private diagnostics, record boundaries and cross-run checks."""

from contextlib import redirect_stderr
import csv
from dataclasses import asdict
import gzip
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from klaryon import filter_document
from klaryon.cli import main
from klaryon.integrity import manifest
from klaryon.pipeline import run
from klaryon.preview import build_preview
from klaryon.records import records
from klaryon.report import build_report
from klaryon.verify import verify_run


_P = "The team completed a second pass through the library to check the page counts."
_BODY = f"<article><body><sec><p>{_P}</p></sec></body></article>"
_DOCTYPE = '<!DOCTYPE article PUBLIC "-//Example//DTD Journal//EN" "https://example.invalid/journal.dtd">'


def filter_xml(text):
    return filter_document(text, input_format="jats")


class JournalParserTests(unittest.TestCase):
    def test_ordinary_declaration_and_character_references_need_no_external_data(self):
        prolog = '<?xml version="1.0" encoding="UTF-8"?>' + _DOCTYPE
        marked = _BODY.replace(_P, "İstanbul &amp; İzmir &#x2192; a study of two locations.")
        with patch("socket.socket", side_effect=AssertionError), patch("builtins.open", side_effect=AssertionError):
            result = filter_xml(prolog + marked)
        self.assertEqual(result.text, "İstanbul & İzmir → a study of two locations.")

    def test_the_article_namespace_is_distinct_from_foreign_markup(self):
        tagged = ('<article xmlns="https://jats.nlm.nih.gov" xmlns:x="https://example.invalid">'
                  '<x:body><x:p>PRIVATE</x:p></x:body>'
                  f'<body><p>{_P}<x:p>PRIVATE</x:p></p></body></article>')
        self.assertEqual(filter_xml(tagged).text, _P)
        with self.assertRaises(ValueError):
            filter_xml(_BODY.replace("<article>", '<article xmlns="https://example.invalid">'))

    def test_invalid_declarations_shapes_and_character_data_are_rejected(self):
        for sample in ("<document/>", "<html><body/></html>", "<article/>",
                       "<article><body/><body/></article>", "<article><back/><body/><back/></article>",
                       "<article><body>PRIVATE</article>", "<article><body></body>",
                       '<?xml version="1.0" encoding="latin1"?>' + _BODY,
                       '<!DOCTYPE article [<!ENTITY local "PRIVATE">]>' + _BODY,
                       '<!DOCTYPE article [<!ENTITY local SYSTEM "file:PRIVATE">]>' + _BODY,
                       _DOCTYPE + _BODY.replace(_P, "&unknown;"), _BODY.replace(_P, "PRIVATE\x00")):
            with self.subTest(sample=sample[:36]), self.assertRaises(ValueError) as caught:
                filter_xml(sample)
            self.assertNotIn("PRIVATE", str(caught.exception))

    def test_bound_depth_attribute_count_namespace_and_bytes(self):
        attrs = " ".join(f'a{i}="1"' for i in range(129))
        for sample in (_BODY.replace(_P, "<i>" * 100 + "Text" + "</i>" * 100),
                       _BODY.replace("<p>", f"<p {attrs}>"),
                       _BODY.replace("<p>", '<p xmlns:large="' + "z" * 513 + '">')):
            with self.assertRaisesRegex(ValueError, "limit|namespace"):
                filter_xml(sample)
        with patch("klaryon.jats_xml._MAX_NODES", 3), self.assertRaisesRegex(ValueError, "limit"):
            filter_xml(_BODY)
        with patch("klaryon.jats_xml._MAX_BYTES", len(_BODY)), self.assertRaisesRegex(ValueError, "MiB"):
            filter_xml(_BODY.replace("a", "ş", 1))

    def test_comment_instruction_and_cdata_are_never_reparsed_as_html(self):
        content = ("<?style href='PRIVATE'?><!-- PRIVATE --><![CDATA[<em>Literal</em>]]>"
                   " terms inside the paper.")
        result = filter_xml(_BODY.replace(_P, content))
        self.assertEqual(result.text, "<em>Literal</em> terms inside the paper.")
        self.assertNotIn("PRIVATE", repr(result))


class JournalInputTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.out = self.root / "out"

    def test_single_files_include_the_utf8_bom_and_gzip_variants(self):
        for ext in ("nxml", "xml", "jats", "XML.gz", "nxml.gz", "jats.gz"):
            p = self.root / ("paper." + ext)
            data = _BODY.encode("utf-8-sig")
            p.write_bytes(gzip.compress(data) if ext.endswith(".gz") else data)
            self.assertEqual(list(records(p)), [("1", "jats", _BODY)])
            out = self.root / ("out." + ext)
            summary = run(p, out)
            self.assertEqual(summary["jats"], asdict(filter_xml(_BODY).jats))
            self.assertEqual(json.loads((out / "clean.jsonl").read_bytes())["text"], _P)
            self.assertTrue(verify_run(out, source=p)["replayed"])

    def test_delimited_and_line_records_require_an_unambiguous_content_type(self):
        for suffix, delimiter in ((".tsv", "\t"), (".csv", ",")):
            p = self.root / ("articles" + suffix)
            with p.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream, delimiter=delimiter)
                writer.writerow(("id", "jats", "source"))
                writer.writerow(("first", _DOCTYPE + "\n" + _BODY, "LOCAL"))
            self.assertEqual(list(records(p)), [("first", "jats", _DOCTYPE + "\n" + _BODY)])
            p.write_text(delimiter.join(["id", "text", "jats"]), encoding="utf-8")
            with self.assertRaises(ValueError):
                list(records(p))
        p = self.root / "data.jsonl"
        for other in ("html", "text", "jats"):
            p.write_text(json.dumps({"id": "a", "jats": _BODY, other: 2}), encoding="utf-8")
            with self.assertRaises(ValueError):
                list(records(p))

    def test_mixed_documents_replay_with_duplicates_workers_and_a_text_free_report(self):
        p = self.root / "records.ndjson.gz"
        rows = [{"id": "1", "jats": _BODY}, {"id": "2", "text": _P},
                {"id": "3", "jats": _BODY.replace(_P, '<inline-formula><graphic href="PRIVATE"/></inline-formula>')},
                {"id": "4", "jats": _BODY}, {"id": "5", "html": "<p>Second result.</p>"}]
        p.write_bytes(gzip.compress("\n".join(map(json.dumps, rows)).encode()))
        summary = run(p, self.out, workers=2, audit_english=True, review_boilerplate=True, audit_corpus=True)
        self.assertEqual(summary["jats"]["documents"], 3)
        self.assertEqual(summary["jats"]["sections"], 3)
        self.assertEqual(summary["jats"]["formulas"], 1)
        self.assertEqual(summary["jats"]["unresolved"], 1)
        self.assertEqual(summary["math_images"]["standalone"], 1)
        self.assertEqual(summary["duplicates"], {"exact": 2})
        self.assertTrue(verify_run(self.out, source=p)["replayed"])
        report = build_report(self.out, self.root / "report.html")
        self.assertEqual(report["jats"], summary["jats"])
        preview = build_preview(p, self.root / "preview.html", record=3, hide_text=True)
        self.assertEqual(preview["jats"]["unresolved"], 1)
        for document in self.root.glob("*.html"):
            self.assertNotIn(_P, document.read_text(encoding="utf-8"))
            self.assertNotIn(b"PRIVATE", document.read_bytes())

    def test_malformed_later_document_does_not_publish_partial_files_or_text(self):
        p = self.root / "data.jsonl"
        rows = [json.dumps({"id": str(i), "jats": _BODY}) for i in range(41)]
        rows.append(json.dumps({"id": "PRIVATE", "jats": "<article><body>PRIVATE"}))
        p.write_text("\n".join(rows), encoding="utf-8")
        with redirect_stderr(StringIO()) as stream:
            status = main(["filter", str(p), "--out", str(self.out), "--workers", "2"])
        self.assertEqual(status, 1)
        self.assertIn("JATS", stream.getvalue())
        self.assertNotIn("PRIVATE", stream.getvalue())
        self.assertEqual(list(self.root.iterdir()), [p])

    def test_report_detects_inconsistent_journal_totals_even_with_updated_checksums(self):
        p = self.root / "paper.nxml"
        p.write_text(_BODY, encoding="utf-8")
        summary = run(p, self.out)
        summary["jats"]["sections"] = 999
        checks = summary["integrity"]
        summary["integrity"] = manifest(summary, checks["source_sha256"], checks["files"])
        (self.out / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "JATS"):
            build_report(self.out, self.root / "report.html")
        self.assertFalse((self.root / "report.html").exists())
