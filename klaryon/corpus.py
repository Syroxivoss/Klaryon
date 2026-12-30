"""Optional, run-local vocabulary and phrase statistics over retained prose.

Document frequencies include later documents. Phrase novelty deliberately uses
only preceding written documents. Neither observation changes selection.
"""

from collections import Counter, deque
from collections.abc import Iterable
from hashlib import blake2b
import json
import math
from pathlib import Path
import re
import sqlite3
from typing import TextIO

from .density import sentence_runs, words_in

_COMPLETE = re.compile(r"""[.!?][)\]}"'’”»]*$""")
_MASK = re.compile(r"\[(?:IP|EMAIL)\]", re.I)
_MIN_SENTENCE_WORDS = 8


def _fingerprint(value: bytes) -> bytes:
    return blake2b(value, digest_size=16).digest()


def has_mask(text: str) -> bool:
    """Exclude ambiguous matches introduced by contact placeholders."""
    return _MASK.search(text) is not None


def sentence_key(sentence: str, words: int) -> bytes | None:
    """Use the same complete, unmasked sentence rule within and between runs."""
    if words < _MIN_SENTENCE_WORDS or not _COMPLETE.search(sentence) or has_mask(sentence):
        return None
    # Preserve case, numbers, punctuation, order and signs.
    return _fingerprint(" ".join(sentence.split()).encode("utf-8"))


class CorpusIndex:
    """Temporary SQLite index for a single pass over one corpus split."""

    def __init__(self, path: Path):
        self.db = sqlite3.connect(path)
        self.documents = self.prose_documents = 0
        self.eligible_words = self.shared_words = self.shared_documents = 0

    def __enter__(self):
        try:
            self.db.executescript("""
                PRAGMA cache_size = -8192;
                BEGIN;
                CREATE TABLE terms (
                    doc INTEGER, term BLOB, PRIMARY KEY(doc, term)
                ) WITHOUT ROWID;
                CREATE TABLE phrases (phrase BLOB PRIMARY KEY, owner INTEGER) WITHOUT ROWID;
                CREATE TABLE current_phrases (phrase BLOB PRIMARY KEY) WITHOUT ROWID;
                CREATE TABLE sentences (
                    doc INTEGER, key BLOB, words INTEGER, start INTEGER, stop INTEGER,
                    hits INTEGER, PRIMARY KEY(doc, key)
                ) WITHOUT ROWID;
                COMMIT;
            """)
        except BaseException:
            self.db.close()
            raise
        return self

    def __exit__(self, exc_type, exc, tb):
        self.db.close()

    def _store(self, keys: Iterable[bytes], *, terms: bool) -> None:
        """Insert a bounded batch of sorted keys, binding every value."""
        values = sorted(keys)
        if terms:
            prefix, item = "INSERT OR IGNORE INTO terms VALUES ", "(?1, ?)"
        else:
            prefix, item = "INSERT OR IGNORE INTO current_phrases VALUES ", "(?)"
        start = 0
        while start < len(values):
            # Reuse eight statement sizes per table. Slot 1 holds the document
            # number for all terms, so a batch needs at most 129 parameters.
            count = 1 << min(7, (len(values) - start).bit_length() - 1)
            part = values[start:start + count]
            statement = prefix + ",".join([item] * count)
            self.db.execute(statement, (self.documents, *part) if terms else part)
            start += count

    def observe(self, paragraphs: Iterable[str], *, starts: list[int] | None = None) -> dict:
        """Index only written documents. Flush once per batch to bound Python memory."""
        self.documents += 1
        words = eligible = eligible_words = offset = 0
        terms, phrases = {}, set()
        sentences = []
        self.db.execute("DELETE FROM current_phrases")

        def flush():
            self._store(terms.values(), terms=True)
            self._store(phrases, terms=False)
            self.db.executemany("""
                INSERT INTO sentences VALUES (?, ?, ?, ?, ?, 1)
                ON CONFLICT(doc, key) DO UPDATE SET hits=hits+1
            """, sentences)
            terms.clear()
            phrases.clear()
            sentences.clear()

        for i, paragraph in enumerate(paragraphs):
            if starts is not None:
                offset = starts[i]
            for left, right, sentence in sentence_runs(paragraph):
                before = words
                window = deque(maxlen=5)
                for word in words_in(sentence):
                    words += 1
                    # Cache within this bounded batch only. SQLite receives
                    # fingerprints, never the words used to compute them.
                    key = terms.get(word)
                    if key is None:
                        key = terms[word] = _fingerprint(word.encode("utf-8"))
                    window.append(key)
                    if len(window) == 5:
                        phrases.add(_fingerprint(b"".join(window)))
                    if len(terms) + len(phrases) + len(sentences) >= 4096:
                        flush()
                length = words - before
                key = sentence_key(sentence, length)
                if key is not None:
                    sentences.append((self.documents, key, length, offset + left, offset + right))
                    eligible += 1
                    eligible_words += length
            offset += len(paragraph) + 2
        flush()
        self.eligible_words += eligible_words
        if words:
            self.prose_documents += 1
        unique = self.db.execute("SELECT count(*) FROM current_phrases").fetchone()[0]
        new = self.db.execute("""
            INSERT OR IGNORE INTO phrases SELECT phrase, ? FROM current_phrases
        """, (self.documents,)).rowcount
        # Only revisit the global index if a phrase has an earlier owner.
        # An owner of zero means that at least two documents contain it.
        if new < unique:
            self.db.execute("""
                UPDATE phrases SET owner=0
                WHERE phrase IN (SELECT phrase FROM current_phrases) AND owner>0 AND owner<>?
            """, (self.documents,))
        # This is a private scratch database. Amortize durable writes across
        # documents, then close the last batch before building the final indexes.
        if self.documents % 256 == 0:
            self.db.commit()
        return {"terms": words, "unique_phrases": unique, "new_phrases": new,
                "novelty": new / unique if unique else None,
                "sentence_reuse": {"eligible_sentences": eligible, "eligible_words": eligible_words}}

    def _reuse(self, doc: int, stats: dict) -> None:
        # Two owners suffice to give every occurrence a different example.
        # Avoid joining all pairs for a sentence shared by thousands of rows.
        rows = self.db.execute("""
            SELECT s.words, s.hits, s.start, s.stop, p.doc, p.start, p.stop
            FROM sentences s JOIN shared c ON c.key=s.key
            JOIN sentences p ON p.key=s.key
                AND p.doc=CASE WHEN s.doc=c.first_doc THEN c.last_doc ELSE c.first_doc END
            WHERE s.doc=?
        """, (doc,))
        shared = words = 0
        longest = None
        for n, hits, start, end, peer, other_start, other_end in rows:
            shared += hits
            words += n * hits
            if longest is None or (-n, start) < (-longest["words"], longest["start"]):
                longest = {"words": n, "start": start, "end": end,
                           "other_row": peer, "other_start": other_start, "other_end": other_end}
        self.shared_documents += bool(shared)
        self.shared_words += words
        total = stats["eligible_words"]
        stats.update(shared_sentences=shared, shared_words=words,
                     shared_fraction=words / total if total else None, longest=longest)

    def finish(self, source: Path, destination: Path) -> dict:
        """Fill each provisional row using the complete written vocabulary."""
        with source.open(encoding="utf-8") as rows, destination.open(
            "x", encoding="utf-8", newline="\n"
        ) as out:
            return self.finish_streams(rows, out)

    def finish_streams(self, rows: Iterable[str], out: TextIO) -> dict:
        """Complete an audit from open streams owned by the caller."""
        self.db.commit()
        # Keep the private index open in one transaction for all per-document
        # queries. A failed output stream rolls back the derived tables.
        with self.db:
            self.db.executescript("""
                BEGIN;
                CREATE TABLE exclusive (doc INTEGER PRIMARY KEY, hits INTEGER);
                INSERT INTO exclusive SELECT owner, count(*) FROM phrases WHERE owner>0 GROUP BY owner;
                CREATE TABLE frequency (term BLOB PRIMARY KEY, df INTEGER) WITHOUT ROWID;
                INSERT INTO frequency SELECT term, count(*) FROM terms GROUP BY term;
                CREATE TABLE shared (key BLOB PRIMARY KEY, first_doc INTEGER, last_doc INTEGER) WITHOUT ROWID;
                INSERT INTO shared SELECT key, min(doc), max(doc) FROM sentences
                    GROUP BY key HAVING count(*) > 1;
            """)
            return self._fill(rows, out)

    def _fill(self, rows: Iterable[str], out: TextIO) -> dict:
        self.shared_documents = self.shared_words = 0
        count = with_shared_phrases = 0
        for line in rows:
            record = json.loads(line)
            if record["written"]:
                count += 1
                stats = record["corpus"]
                self._reuse(count, stats["sentence_reuse"])
                values = self.db.execute("""
                    SELECT f.df FROM terms t JOIN frequency f USING (term)
                    WHERE t.doc=? ORDER BY t.term
                """, (count,))
                frequencies = Counter(df for (df,) in values)
                unique = frequencies.total()
                shared = unique - frequencies[1]
                total = math.fsum(
                    n * (1.0 + math.log((1 + self.prose_documents) / (1 + df)))
                    for df, n in frequencies.items()
                )
                exclusive = self.db.execute(
                    "SELECT hits FROM exclusive WHERE doc=?", (count,)
                ).fetchone()
                stats.update(unique_terms=unique, shared_terms=shared,
                             exclusive_phrases=exclusive[0] if exclusive else 0,
                             mean_idf=total / unique if unique else None)
                with_shared_phrases += stats["unique_phrases"] > stats["exclusive_phrases"]
            out.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
        if count != self.documents:
            raise ValueError("Corpus index and audit rows disagree")
        return {
            "documents": count, "prose_documents": self.prose_documents,
            "documents_with_shared_phrases": with_shared_phrases,
            "vocabulary": self.db.execute("SELECT count(*) FROM frequency").fetchone()[0],
            "exclusive_phrases": self.db.execute(
                "SELECT coalesce(sum(hits), 0) FROM exclusive"
            ).fetchone()[0],
            "unique_phrases": self.db.execute("SELECT count(*) FROM phrases").fetchone()[0],
            "sentence_reuse": {
                "documents_with_shared_sentences": self.shared_documents,
                "distinct_shared_sentences": self.db.execute("SELECT count(*) FROM shared").fetchone()[0],
                "eligible_words": self.eligible_words, "shared_words": self.shared_words,
                "shared_fraction": self.shared_words / self.eligible_words if self.eligible_words else None,
            },
        }
