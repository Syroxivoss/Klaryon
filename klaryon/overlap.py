"""Read-only overlap diagnostics between two independently filtered splits."""

from __future__ import annotations

from collections import deque
from collections.abc import Callable, Iterator
from contextlib import closing
from hashlib import blake2b, sha256
import heapq
from pathlib import Path
import re
import sqlite3
from tempfile import TemporaryDirectory
import unicodedata

from .corpus import has_mask, sentence_key
from .density import sentence_runs, words_in
from .input_overlap import PathPair, compare_inputs
from .verify import checked_rows, checked_run

_DOCUMENT = 0
_SENTENCE = 1
_PASSAGE = 2
_BATCH = 2048
_MAX_EXAMPLES = 100
_MAX_PART = 256
_MEMORY_KEYS = 32_768
_BREAKS = r"\n\r\v\f\x1c-\x1e\x85\u2028\u2029"
_LINE_BREAK = re.compile(rf"[{_BREAKS}]")
_PART = re.compile(rf"(?:[+±−-][^\S{_BREAKS}]++(?=\d))?\S+")
_ALNUM = re.compile(r"[^\W_]")
_TR_CASE = str.maketrans("Iİ", "ıi")
_BOUNDARY_MARKS = '.,;:!?…“”«»"()[]{}。！？、，：；'
_APOSTROPHE = re.compile("['’]")
_ENDS_NUMBER = re.compile(r"\d[.,;:)\]]*\Z")


def _fold_word(word: str, mode: str) -> str:
    """Fold ordinary words only. Keep numbers, units attached to figures and code symbols."""
    core = word.strip(_BOUNDARY_MARKS)
    if not core.isalpha() and not all(p.isalpha() for p in _APOSTROPHE.split(core)):
        return word
    if mode == "turkish":
        core = core.translate(_TR_CASE)
    return unicodedata.normalize("NFC", core.casefold())


def _passages(text: str, width: int, mode: str = "exact") -> Iterator[tuple[int, int, bytes]]:
    """Fingerprint consecutive words on one line, retaining original character offsets."""
    words = deque(maxlen=width)
    starts = deque(maxlen=width)
    previous = 0
    after_number = False
    for match in _PART.finditer(text):
        start, end = match.span()
        if _LINE_BREAK.search(text, previous, start):
            words.clear()
            starts.clear()
            after_number = False
        previous = end
        if (end - start > _MAX_PART or not _ALNUM.search(text, start, end)
                or has_mask(match[0])):
            words.clear()
            starts.clear()
            after_number = False
            continue
        # A separated sign belongs to the following number. Do not ignore
        # a change from "- 42" to "+ 42" at the beginning of a window.
        word = " ".join(match[0].split())
        word = unicodedata.normalize("NFC", word)
        if mode != "exact":
            # A unit can be case sensitive even when separated from its value.
            folded = word if after_number else _fold_word(word, mode)
            after_number = _ENDS_NUMBER.search(word) is not None
            word = folded
        words.append(word.encode("utf-8"))
        starts.append(start)
        if len(words) == width:
            yield starts[0], end, blake2b(b" ".join(words), digest_size=16).digest()


def _scan(db: sqlite3.Connection, directory: Path, side: int,
          passage_words: int | None, expected: dict, mode: str = "exact") -> dict:
    documents = eligible = sentences = total_words = passages = 0
    batch = []

    def insert(kind, key, start, end, words):
        batch.append((kind, key, side, documents, start, end, words))
        if len(batch) >= _BATCH:
            flush()

    def flush():
        # Index the first side once. The second side only needs entries for
        # fingerprints already present on the first, even for disjoint splits.
        db.executemany("""
            INSERT INTO occurrences SELECT ?1, ?2, ?3, ?4, ?5, ?6, ?7, 1
            WHERE ?3=0 OR EXISTS (
                SELECT 1 FROM occurrences WHERE kind=?1 AND key=?2 AND side=0
            )
            ON CONFLICT(kind, key, side, doc) DO UPDATE SET hits=hits+1
        """, batch)
        batch.clear()

    path = directory / "clean.jsonl"
    for row, record in checked_rows(path, expected):
        documents = row
        text = record.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ValueError(f"Invalid clean text at row {row}")
        if not has_mask(text):
            eligible += 1
            insert(_DOCUMENT, sha256(text.encode("utf-8")).digest(), 0, len(text), 0)
        for start, end, sentence in sentence_runs(text):
            words = sum(1 for _ in words_in(sentence))
            key = sentence_key(sentence, words)
            if key is not None:
                sentences += 1
                total_words += words
                insert(_SENTENCE, key, start, end, words)
        if passage_words is not None:
            for start, end, key in _passages(text, passage_words, mode):
                passages += 1
                insert(_PASSAGE, key, start, end, passage_words)
        if documents % 256 == 0:
            flush()
            db.commit()
    flush()
    db.commit()
    info = {
        "documents": documents, "eligible_documents": eligible,
        "excluded_masked_documents": documents - eligible,
        "eligible_sentences": sentences, "eligible_words": total_words,
    }
    if passage_words is not None:
        info["eligible_passages"] = passages
    return info


def _summarize(db: sqlite3.Connection, side: int, info: dict) -> None:
    exact, sentence_docs, shared, words, any_match = db.execute("""
        SELECT coalesce(sum(o.kind=0),0),
               count(DISTINCT CASE WHEN o.kind=1 THEN o.doc END),
               coalesce(sum(CASE WHEN o.kind=1 THEN o.hits END),0),
               coalesce(sum(CASE WHEN o.kind=1 THEN o.words*o.hits END),0),
               count(DISTINCT o.doc)
        FROM shared s JOIN occurrences o USING (kind, key) WHERE o.side=?
    """, (side,)).fetchone()
    total = info["eligible_words"]
    info.update(
        exact_documents=exact, documents_with_shared_sentences=sentence_docs,
        documents_with_overlap=any_match, shared_sentences=shared, shared_words=words,
        shared_word_fraction=words / total if total else None,
    )
    if "eligible_passages" in info:
        docs, hits = db.execute("""
            SELECT count(DISTINCT o.doc), coalesce(sum(o.hits),0)
            FROM shared s JOIN occurrences o USING (kind, key)
            WHERE o.side=? AND o.kind=?
        """, (side, _PASSAGE)).fetchone()
        total = info["eligible_passages"]
        info.update(documents_with_shared_passages=docs, shared_passages=hits,
                    shared_passage_fraction=hits / total if total else None)


def _matching_keys(db: sqlite3.Connection, count: int) -> Callable[[bytes], bool]:
    if count <= _MEMORY_KEYS:
        rows = db.execute("SELECT key FROM shared WHERE kind=?", (_PASSAGE,))
        return {row[0] for row in rows}.__contains__

    def contains(key: bytes) -> bool:
        return db.execute("SELECT 1 FROM shared WHERE kind=? AND key=?",
                          (_PASSAGE, key)).fetchone() is not None
    return contains


def _regions(text: str, width: int,
             matches: Callable[[bytes], bool], mode: str = "exact") -> Iterator[tuple[int, int, int, int]]:
    """Take the union of matching windows by position within a single document."""
    first = last = words = windows = previous = 0
    for index, (start, end, key) in enumerate(_passages(text, width, mode)):
        if not matches(key):
            continue
        if start < last:
            # Overlapping windows must be in the same uninterrupted run.
            words += index - previous
            windows += 1
        else:
            if windows:
                yield first, last, words, windows
            first, words, windows = start, width, 1
        previous, last = index, end
    if windows:
        yield first, last, words, windows


def _coverage(db: sqlite3.Connection, directory: Path, side: int, expected: dict,
              info: dict, width: int, matches: Callable[[bytes], bool], limit: int,
              mode: str = "exact") -> list[dict]:
    """Replay only the affected rows for positions, checking the complete file again."""
    info.update(shared_passage_regions=0, covered_passage_words=0)
    if not info["shared_passages"]:
        return []
    documents = db.execute("""
        SELECT DISTINCT o.doc FROM shared s JOIN occurrences o USING (kind, key)
        WHERE o.side=? AND o.kind=? ORDER BY o.doc
    """, (side, _PASSAGE))
    target = next(documents, (None,))[0]
    samples = []
    seen = 0
    for row, record in checked_rows(directory / "clean.jsonl", expected):
        if row != target:
            continue
        text = record.get("text")
        if not isinstance(text, str):
            raise ValueError(f"Invalid clean text at row {row}")
        for start, end, words, windows in _regions(text, width, matches, mode):
            seen += windows
            info["shared_passage_regions"] += 1
            info["covered_passage_words"] += words
            if limit:
                heapq.heappush(samples, (words, -row, -start, end, windows))
                if len(samples) > limit:
                    heapq.heappop(samples)
        target = next(documents, (None,))[0]
    if seen != info["shared_passages"]:
        raise ValueError("Shared passage count changed during analysis")
    return [
        {"row": -row, "start": -start, "end": end, "words": words, "windows": windows}
        for words, row, start, end, windows in sorted(samples, reverse=True)
    ]


def _examples(db: sqlite3.Connection, kind: int, limit: int) -> list[dict]:
    # Each key contributes one example even when both sides repeat it.
    rows = db.execute("""
        SELECT a.doc, a.start, a.stop, b.doc, b.start, b.stop, a.words
        FROM shared s
        JOIN occurrences a ON (a.kind,a.key,a.side,a.doc) = (s.kind,s.key,0,s.first_left)
        JOIN occurrences b ON (b.kind,b.key,b.side,b.doc) = (s.kind,s.key,1,s.first_right)
        WHERE s.kind=?
        ORDER BY a.words DESC, a.doc, a.start, b.doc, b.start LIMIT ?
    """, (kind, limit))
    results = []
    for left, start, end, right, other_start, other_end, words in rows:
        entry = {"left_row": left, "right_row": right}
        if kind in {_SENTENCE, _PASSAGE}:
            entry.update(left_start=start, left_end=end, right_start=other_start,
                         right_end=other_end, words=words)
        results.append(entry)
    return results


def compare_runs(left: Path, right: Path, *, examples: int = 0,
                 passage_words: int | None = None, passage_mode: str = "exact",
                 source_groups: PathPair | None = None,
                 originals: PathPair | None = None, match_ids: bool = False) -> dict:
    """Compare verified clean text and optional fields from verified original inputs."""
    left, right = Path(left), Path(right)
    if type(examples) is not int or not 0 <= examples <= _MAX_EXAMPLES:
        raise ValueError(f"Choose 0 to {_MAX_EXAMPLES} examples")
    if passage_words is not None and (type(passage_words) is not int or not 8 <= passage_words <= 64):
        raise ValueError("Choose a passage length from 8 to 64 words")
    if passage_mode not in ("exact", "folded", "turkish"):
        raise ValueError("Choose exact, folded or turkish for the passage mode")
    if passage_words is None and passage_mode != "exact":
        raise ValueError("Choose a passage length with --passage-words to use this passage mode")
    if type(match_ids) is not bool or (match_ids and originals is None):
        raise ValueError("Use --match-ids only with --originals and consistent document IDs")
    if left.samefile(right):
        raise ValueError("Choose two different run directories")
    with TemporaryDirectory(prefix=".klaryon-overlap-") as scratch, closing(
        sqlite3.connect(Path(scratch) / "overlap.sqlite")
    ) as db:
        db.execute("""
            CREATE TABLE occurrences (
                kind INTEGER, key BLOB, side INTEGER, doc INTEGER,
                start INTEGER, stop INTEGER, words INTEGER, hits INTEGER,
                PRIMARY KEY(kind, key, side, doc)
            ) WITHOUT ROWID
        """)
        left_summary, left_files = checked_run(left)
        right_summary, right_files = checked_run(right)
        extra = compare_inputs(db, left_summary, right_summary, examples, source_groups=source_groups,
                               originals=originals, match_ids=match_ids)
        left_file, right_file = left_files["clean.jsonl"], right_files["clean.jsonl"]
        first = _scan(db, left, 0, passage_words, left_file, passage_mode)
        second = _scan(db, right, 1, passage_words, right_file, passage_mode)
        # Group by fingerprint before any joins. A template on N and M rows
        # needs N+M index entries even if it has N*M possible pairs.
        db.executescript("""
            CREATE TABLE shared (
                kind INTEGER, key BLOB, first_left INTEGER, first_right INTEGER,
                PRIMARY KEY(kind, key)
            ) WITHOUT ROWID;
            INSERT INTO shared
                SELECT kind, key,
                       min(CASE WHEN side=0 THEN doc END),
                       min(CASE WHEN side=1 THEN doc END)
                FROM occurrences GROUP BY kind, key HAVING min(side)<>max(side);
        """)
        _summarize(db, 0, first)
        _summarize(db, 1, second)
        counts = dict(db.execute("SELECT kind, count(*) FROM shared GROUP BY kind"))
        result = {
            "overlap": bool(counts), "left": first, "right": second,
            "distinct_shared_documents": counts.get(_DOCUMENT, 0),
            "distinct_shared_sentences": counts.get(_SENTENCE, 0),
        }
        if extra:
            result.update(extra)
            result["text_overlap"] = bool(counts)
            result["overlap"] = bool(counts) or any(r["distinct_shared"] for r in extra.values())
        if examples:
            result["examples"] = {"documents": _examples(db, _DOCUMENT, examples),
                                  "sentences": _examples(db, _SENTENCE, examples)}
        if passage_words is not None:
            result.update(passage_words=passage_words, distinct_shared_passages=counts.get(_PASSAGE, 0))
            if passage_mode != "exact":
                result["passage_mode"] = passage_mode
            matches = _matching_keys(db, result["distinct_shared_passages"])
            regions = {
                "left": _coverage(db, left, 0, left_file, first, passage_words, matches, examples, passage_mode),
                "right": _coverage(db, right, 1, right_file, second, passage_words, matches, examples, passage_mode),
            }
            if examples:
                result["examples"]["passages"] = _examples(db, _PASSAGE, examples)
                result["examples"]["passage_regions"] = regions
        return result
