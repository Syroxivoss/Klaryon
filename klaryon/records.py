"""Stream local UTF-8 records with limits applied after decompression."""

from codecs import BOM_UTF8
from contextlib import contextmanager
import csv
import gzip
import json
from pathlib import Path
from threading import Lock
from typing import BinaryIO, Iterator, NoReturn
import zlib

_LIMIT = 16 * 1024 * 1024
_SINGLE = {".txt": "text", ".md": "text", ".markdown": "text", ".html": "html", ".htm": "html",
           ".srt": "srt", ".vtt": "vtt", ".xml": "jats", ".nxml": "jats", ".jats": "jats"}
_CONTENT = ("html", "text", "jats")
_DELIMITERS = {".csv": ",", ".tsv": "\t"}
_LINES = {".jsonl", ".ndjson"}
_CSV_LOCK = Lock()
_Record = tuple[str, str, str, str]


def _source(value: object) -> str:
    # A source is an explicit opaque grouping key. Never infer it from a URL or ID.
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        return ""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return ""
    return value


def _json_object(pairs: list[tuple[str, object]]) -> dict:
    obj = dict(pairs)
    if len(pairs) != len(obj):
        raise ValueError("Repeated JSON key")
    return obj


def _reject_constant(value: str) -> NoReturn:
    # Python's JSON decoder otherwise accepts NaN and signed infinities.
    raise ValueError("Invalid JSON number")


def _validate_id(value: object) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 256:
        raise ValueError("Invalid document ID")
    value.encode("utf-8")
    return value


def _json_records(stream: BinaryIO) -> Iterator[_Record]:
    line_no = 0
    while raw := stream.readline(_LIMIT + 1):
        line_no += 1
        if len(raw) > _LIMIT:
            raise ValueError(f"Line {line_no} exceeds 16 MiB")
        if line_no == 1:
            raw = raw.removeprefix(BOM_UTF8)
        if not raw.strip():
            continue
        try:
            row = json.loads(raw.decode("utf-8"), object_pairs_hook=_json_object,
                             parse_constant=_reject_constant)
            if not isinstance(row, dict) or sum(k in row for k in _CONTENT) != 1:
                raise ValueError
            doc_id = _validate_id(row.get("id"))
            kind = next(k for k in _CONTENT if k in row)
            if not isinstance(row[kind], str):
                raise ValueError
            row[kind].encode("utf-8")
        except (ValueError, RecursionError):
            raise ValueError(
                f"Invalid JSONL on line {line_no}. Supply a string id and one content field (html, text or jats)."
            ) from None
        yield doc_id, kind, row[kind], _source(row.get("source"))


def _table_records(stream: BinaryIO, delimiter: str) -> Iterator[_Record]:
    # csv.reader requests additional physical lines for a quoted multiline field.
    # Reset the byte budget only after the complete logical record is consumed.
    used = 0

    def lines() -> Iterator[str]:
        nonlocal used
        first = True
        while raw := stream.readline(_LIMIT - used + 1):
            used += len(raw)
            if used > _LIMIT:
                raise ValueError("Delimited record exceeds 16 MiB")
            yield raw.decode("utf-8-sig" if first else "utf-8")
            first = False

    reader = csv.reader(lines(), delimiter=delimiter, strict=True)

    def read_row():
        nonlocal used
        used = 0
        # The stdlib field limit is process-wide. Restore it before yielding
        # control to the caller, including on malformed input and EOF.
        with _CSV_LOCK:
            previous = csv.field_size_limit(_LIMIT)
            try:
                return next(reader, None)
            except csv.Error:
                raise ValueError(f"Invalid delimited record near line {reader.line_num}") from None
            except UnicodeDecodeError:
                # A failed decode never yields a line to csv.reader.
                raise ValueError(f"Invalid delimited record near line {reader.line_num + 1}") from None
            finally:
                csv.field_size_limit(previous)

    header = read_row()
    if (not header or not all(name.strip() for name in header) or len(set(header)) != len(header)
            or "id" not in header or sum(k in header for k in _CONTENT) != 1):
        raise ValueError("Expected unique column names including id and exactly one of html, text or jats")
    kind = next(k for k in _CONTENT if k in header)
    key, content = header.index("id"), header.index(kind)
    group = header.index("source") if "source" in header else None
    while (row := read_row()) is not None:
        if not row:
            continue
        try:
            if len(row) != len(header):
                raise ValueError
            doc_id = _validate_id(row[key])
        except ValueError:
            raise ValueError(f"Invalid delimited record ending on line {reader.line_num}") from None
        yield doc_id, kind, row[content], _source(row[group]) if group is not None else ""


def _decode(stream: BinaryIO, ext: str) -> Iterator[_Record]:
    if ext in _SINGLE:
        data = stream.read(_LIMIT + 1)
        if len(data) > _LIMIT:
            raise ValueError("Document exceeds 16 MiB. Split it into JSONL records.")
        yield "1", _SINGLE[ext], data.decode("utf-8-sig"), ""
    elif ext in _LINES:
        yield from _json_records(stream)
    else:
        yield from _table_records(stream, _DELIMITERS[ext])


def records(source: Path) -> Iterator[tuple[str, str, str]]:
    """Yield (ID, input kind, content) for one file, optionally gzip-compressed."""
    for doc_id, kind, text, _ in sourced_records(source):
        yield doc_id, kind, text


def sourced_records(source: Path) -> Iterator[_Record]:
    """Read the optional source column without exposing it in output records."""
    source = Path(source)
    compressed = source.suffix.lower() == ".gz"
    ext = (source.with_suffix("") if compressed else source).suffix.lower()
    if ext not in _SINGLE and ext not in _LINES and ext not in _DELIMITERS:
        raise ValueError("Expected .txt, .html, .htm, .md, .markdown, .srt, .vtt, .xml, .nxml, .jats, "
                         ".jsonl, .ndjson, .csv or .tsv, optionally .gz")
    with input_stream(source) as stream:
        yield from _decode(stream, ext)


@contextmanager
def input_stream(source: Path) -> Iterator[BinaryIO]:
    """Open local input bytes and check for missing or damaged gzip data."""
    with source.open("rb") as raw:
        if source.suffix.lower() != ".gz":
            yield raw
            return
        try:
            if not raw.peek(2).startswith(b"\x1f\x8b"):
                raise ValueError("Invalid gzip input")
            with gzip.GzipFile(fileobj=raw, mode="rb") as stream:
                yield stream
        except (gzip.BadGzipFile, EOFError, zlib.error):
            raise ValueError("Invalid or truncated gzip input") from None
