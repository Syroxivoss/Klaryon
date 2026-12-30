"""Synthetic chapter archives for the offline sentence order controls."""

from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

from experiments import book_order as books


_CHAPTER = b"""<html xmlns="http://www.w3.org/1999/xhtml"><body><section>
<p>A <em>short</em> note. The note lists a date. The date is unknown. It remains a puzzle.</p>
<p>See the <a href="notes">note</a>.</p>
<blockquote><p>Quoted text.</p></blockquote>
</section></body></html>"""


def _fixture(data=_CHAPTER):
    stream = BytesIO()
    with ZipFile(stream, "w") as z:
        z.writestr("sample-r1/src/epub/text/chapter-1.xhtml", data)
        z.writestr("sample-r1/src/epub/text/endnotes.xhtml", b"not a chapter")
        z.writestr("sample-r1/other/ignored.xhtml", b"other data")
    digest = sha256(b"chapter-1.xhtml\0" + sha256(_CHAPTER).digest()).hexdigest()
    return books.Book("sample", "r1", digest), stream.getvalue()


class BookOrderTests(TestCase):
    def test_fetch_is_explicit_and_cache_is_verified(self):
        book, raw = _fixture()
        with TemporaryDirectory() as tmp, patch.object(books, "urlopen") as get:
            folder = Path(tmp)
            with self.assertRaises(FileNotFoundError):
                books.load_book(book, folder)
            get.assert_not_called()
            get.return_value = BytesIO(raw)
            rows = books.load_book(book, folder, fetch=True)
            self.assertEqual(rows, [("sample", "A short note. The note lists a date. "
                                      "The date is unknown. It remains a puzzle.")])
            self.assertEqual(books.load_book(book, folder, fetch=True), rows)
            get.assert_called_once()
            (folder / "sample.zip").write_bytes(_fixture(b"tampered")[1])
            with self.assertRaisesRegex(ValueError, "digest"):
                books.load_book(book, folder)

    def test_size_bounds_and_digest_fail_before_caching(self):
        book, raw = _fixture()
        with TemporaryDirectory() as tmp, patch.object(books, "urlopen") as get:
            folder = Path(tmp)
            for attr in ("_MAX_ARCHIVE", "_MAX_CONTENT"):
                get.return_value = BytesIO(raw)
                with patch.object(books, attr, 16), self.assertRaises(ValueError):
                    books.load_book(book, folder, fetch=True)
            get.return_value = BytesIO(_fixture(b"bad XML")[1])
            with self.assertRaisesRegex(ValueError, "digest"):
                books.load_book(book, folder, fetch=True)
            self.assertEqual(list(folder.iterdir()), [])

    def test_report_contains_only_aggregate_results(self):
        book, raw = _fixture()

        def constant(_):
            return {"overlap": 0.5, "links": 0.5, "combined": 0.5}

        with TemporaryDirectory() as tmp, patch.object(books, "BOOKS", (book,)):
            folder = Path(tmp)
            (folder / "sample.zip").write_bytes(raw)
            report = books.evaluate(folder, constant)
            self.assertEqual(report["books"]["sample"]["results"], report["pooled"])
            self.assertEqual(report["pooled"]["eligible"], 1)
            self.assertNotIn("puzzle", json.dumps(report))
