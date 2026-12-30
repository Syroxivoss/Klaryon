"""Evaluate sentence ordering on three pinned Standard Ebooks editions."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from urllib.request import urlopen
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile


@dataclass(frozen=True)
class Book:
    slug: str
    revision: str
    digest: str


BOOKS = (
    Book("jane-austen_pride-and-prejudice", "91ffbebc833e7e4d06730afbb81a6024dc92e7cc",
         "32eee818c36faebf83c00fbe0204e069e19c798ffb69f27c9525400316a87e66"),
    Book("h-g-wells_the-time-machine", "fbd98543d4195ffdd8dbb90facb4309223bcb147",
         "c0783a3806ab9846b28ba90f109173d07980f986312dbcb33cb319220bfec260"),
    Book("henry-david-thoreau_walden", "73623f64b08fbb42c5c5fee2a057f3e5e8b69dfa",
         "e12b91b1619d479a4c9a7f9a75233498a5df15debb97f61e2fc8f93c46089a3c"),
)
DEFAULT_FOLDER = Path("work/order-books")
_MAX_ARCHIVE = 8 * 1024**2
_MAX_CONTENT = 4 * 1024**2
_EXCLUDE = {"colophon", "endnotes", "imprint", "titlepage", "uncopyright"}


def _chapters(raw: bytes, book: Book) -> list[bytes]:
    """Verify chapter bytes before parsing, independent of ZIP metadata."""
    prefix = f"{book.slug}-{book.revision}/src/epub/text/"
    files = {}
    remaining = _MAX_CONTENT
    with ZipFile(BytesIO(raw)) as archive:
        for entry in archive.infolist():
            if not entry.filename.startswith(prefix):
                continue
            name = entry.filename[len(prefix):]
            if "/" in name or not name.endswith(".xhtml") or name[:-6] in _EXCLUDE:
                continue
            if name in files or entry.file_size > remaining:
                raise ValueError("Duplicate or oversized chapter")
            with archive.open(entry) as stream:
                data = stream.read(remaining + 1)
            if len(data) != entry.file_size or len(data) > remaining:
                raise ValueError("Unexpected chapter length")
            files[name] = data
            remaining -= len(data)
    digest = sha256()
    for name in sorted(files):
        digest.update(name.encode() + b"\0" + sha256(files[name]).digest())
    if not files or digest.hexdigest() != book.digest:
        raise ValueError(f"Unexpected chapter digest for {book.slug}")
    return [files[name] for name in sorted(files)]


def load_book(book: Book, folder: Path, *, fetch: bool = False) -> list[tuple[str, str]]:
    """Keep only direct section paragraphs. Omit tables, block quotes and linked notes."""
    path = folder / (book.slug + ".zip")
    missing = not path.exists()
    if missing and not fetch:
        raise FileNotFoundError(f"Missing {path}. Use --fetch to request the pinned editions.")
    url = f"https://codeload.github.com/standardebooks/{book.slug}/zip/{book.revision}"
    with (urlopen(url, timeout=60) if missing else path.open("rb")) as stream:
        raw = stream.read(_MAX_ARCHIVE + 1)
    if len(raw) > _MAX_ARCHIVE:
        raise ValueError("Book archive exceeds size limit")
    rows = []
    for data in _chapters(raw, book):
        for p in ET.fromstring(data).findall(".//{*}section/{*}p"):
            if p.find(".//{*}a") is None:
                rows.append((book.slug, " ".join("".join(p.itertext()).split())))
    if not rows:
        raise ValueError(f"No prose paragraphs found for {book.slug}")
    if missing:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as out:
            out.write(raw)
    return rows


def evaluate(folder: Path, scorer, *, fetch: bool = False) -> dict:
    from .coherence import measure

    pooled, books = [], {}
    for book in BOOKS:
        rows = load_book(book, folder, fetch=fetch)
        pooled.extend(rows)
        books[book.slug] = {
            "source": f"https://github.com/standardebooks/{book.slug}/tree/{book.revision}",
            "chapter_sha256": book.digest,
            "results": measure(rows, scorer),
        }
    return {
        "interpretation": "Each book is one host group. Artificial reorderings compare "
                          "the same sentences. These are not human judgments of coherence.",
        "books": books, "pooled": measure(pooled, scorer),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--data", type=Path, default=DEFAULT_FOLDER, help="Local ZIP folder")
    source.add_argument("--fetch", action="store_true", help="Fetch missing ZIPs in work/order-books")
    parser.add_argument("--save", type=Path, help="New aggregate JSON path")
    args = parser.parse_args()
    from klaryon.coherence import score_sentences

    try:
        result = evaluate(args.data, score_sentences, fetch=args.fetch)
        output = json.dumps(result, indent=2, allow_nan=False)
        if args.save:
            args.save.parent.mkdir(parents=True, exist_ok=True)
            with args.save.open("x", encoding="utf-8") as stream:
                stream.write(output + "\n")
        print(output)
    except (OSError, ValueError, BadZipFile, ET.ParseError) as exc:
        parser.exit(1, f"Evaluation failed: {exc}\n")


if __name__ == "__main__":
    main()
