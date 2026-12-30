"""Conservative document deduplication. First accepted version wins.

The optional SQLite file holds document IDs and fingerprints. Keep it private
and use a fresh index for each dataset split and filtering policy. A matching
fingerprint is not proof of semantic equivalence. Short or code-like documents
are only checked for exact matches.
"""

from __future__ import annotations

import hashlib
import heapq
import re
import sqlite3
import unicodedata
import zlib
from collections import Counter, OrderedDict
from dataclasses import dataclass

_WORD = re.compile(r"\w+(?:['’]\w+)*")
_CODE = re.compile(
    r"[\t\x60{}\[\]<>_=|\\^~*/@]|(?:^|\n) {4}|\w\(|\bwww\.|"
    r"(?m:^ {0,3}(?:def|class|import|return|function|SELECT)\s)"
)
_CRITICAL = re.compile(
    r"[+-]?\d[\d.,:%-]*|\b(?:no|not|never|none|nothing|without|cannot|"
    r"neither|nor|except|unless|only|few|more|less|must|may|\w+n['’]t)\b",
    re.IGNORECASE,
)
_MIN_WORDS = 50
_MAX_WORDS = 8192
_MIN_OVERLAP = 0.90
_WIDTH = 4  # Words per shingle.
_ANCHORS = 8
_PER_ANCHOR = 4
_CACHE_WINDOWS = 32768
_TYPO_WORD = re.compile("[a-z]{6,32}")
_VOWELS = "aeiou"
_NEAR_MATCH = {"internal_vowel", "apostrophe_style"}


@dataclass(frozen=True, slots=True)
class Duplicate:
    of: str
    kind: str
    similarity: float


@dataclass(frozen=True, slots=True)
class NearCandidate:
    of: str
    similarity: float
    reason: str


@dataclass(slots=True)
class _Profile:
    words: list[str]
    guard: bytes
    tokens: bytes
    grams: list[bytes]
    anchors: list[int]


def _fingerprint(word: str) -> bytes:
    return hashlib.blake2b(word.encode(), digest_size=8).digest()


def _shingles(tokens: bytes) -> list[bytes]:
    end = len(tokens) - 8 * (_WIDTH - 1)
    return [tokens[i:i + 8 * _WIDTH] for i in range(0, end, 8)]


def _profile(text: str) -> tuple[_Profile | None, str]:
    if len(text) > 262_144:  # Bound temporary work for very large inputs.
        return None, "character_limit"
    # Case can distinguish units or names. Normalize only word-internal apostrophes.
    words = [word.replace("’", "'") for word in _WORD.findall(text)]
    if not _MIN_WORDS <= len(words) <= _MAX_WORDS:
        return None, "word_count"
    # Reuse repeated words within this one bounded profile only.
    vocabulary = {word: _fingerprint(word) for word in set(words)}
    tokens = b"".join(map(vocabulary.__getitem__, words))
    grams = _shingles(tokens)
    # Cheap, deterministic bottom-k sketch. CRC collisions only create candidates.
    keys = {zlib.crc32(gram) for gram in grams}
    if len(keys) < 32:
        return None, "low_diversity"
    # Preserve every word position, separator, sign and paragraph boundary.
    # Version the guard so an older lowercased profile cannot authorize removal.
    guard = hashlib.blake2b(b"layout-v2\0", digest_size=16)
    guard.update(_WORD.sub("\0", text).encode())
    for match in _CRITICAL.finditer(text):
        guard.update(b"\0")
        guard.update(text[max(0, match.start() - 12):match.end() + 12].encode())
    return _Profile(words, guard.digest(), tokens, grams, heapq.nsmallest(_ANCHORS, keys)), "eligible"


def _internal_vowel(word: str, other: bytes) -> bool:
    """Check a small symmetric set of spelling variants without storing the source."""
    if not _TYPO_WORD.fullmatch(word):
        return False
    # Keep two letters at each end. Only an isolated vowel between consonants
    # can be absent. No substitutions, transpositions or affix changes.
    for i in range(2, len(word) - 1):
        if word[i - 1] in _VOWELS:
            continue
        if word[i] in _VOWELS:
            if len(word) > 6 and i < len(word) - 2 and word[i + 1] not in _VOWELS:
                if _fingerprint(word[:i] + word[i + 1:]) == other:
                    return True
        elif len(word) < 32:
            for vowel in _VOWELS:
                if _fingerprint(word[:i] + vowel + word[i:]) == other:
                    return True
    return False


def _verified_overlap(
    current: Counter[bytes], other: Counter[bytes], size: int, maximum: int,
) -> float:
    """Subtract missing occurrences until even a perfect remainder cannot qualify."""
    possible = size
    for key, count in current.items():
        n = other.get(key, 0)
        if n < count:
            possible -= count - n
            if possible / maximum < _MIN_OVERLAP:
                return 0.0
    return possible / maximum


def _difference(profile: _Profile, guard: bytes, reference: bytes) -> str:
    if len(reference) != len(profile.tokens):
        return "length_change"
    if guard != profile.guard:
        return "guarded_change"
    if profile.tokens == reference:
        return "apostrophe_style"
    # A high bag-of-shingles score can hide reordered sentences or a new fact.
    # Compare the ordered token fingerprints before accepting any near match.
    for i in range(0, len(reference), 8):
        if profile.tokens[i:i + 8] != reference[i:i + 8]:
            if profile.tokens[i + 8:] != reference[i + 8:]:
                return "multiple_words"
            if _internal_vowel(profile.words[i // 8], reference[i:i + 8]):
                return "internal_vowel"
            return "word_change"
    raise AssertionError("Expected a different token")


class Deduplicator:
    """Streaming first-wins index. A successful context exit commits the batch.

    Use path=None for an in-memory run. With near=True, at most 32 candidates
    are retrieved per document. Common anchors may miss duplicates. Preserve
    the same settings when reusing an index. Exact-only runs store no anchors.
    """

    def __init__(self, near: bool = True, path: str | None = None, *, audit_near: bool = False) -> None:
        self.near = near
        self.audit_near = audit_near
        self.coverage: Counter[str] = Counter()
        self._windows: OrderedDict[int, Counter[bytes]] = OrderedDict()
        self._used = 0
        self._db = sqlite3.connect(":memory:" if path is None else path)
        self._db.executescript("""
            CREATE TABLE IF NOT EXISTS kd1_docs (
                seq INTEGER PRIMARY KEY, digest BLOB UNIQUE NOT NULL,
                doc_id TEXT NOT NULL, guard BLOB, tokens BLOB
            );
            CREATE TABLE IF NOT EXISTS kd1_keys (
                anchor INTEGER, seq INTEGER, PRIMARY KEY (anchor, seq)
            ) WITHOUT ROWID;
        """)

    def __enter__(self) -> Deduplicator:
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            if exc_type is None:
                self._db.commit()
            else:
                self._db.rollback()
        finally:
            self._windows.clear()
            self._used = 0
            self._db.close()

    def _counts(self, seq: int, reference: bytes) -> Counter[bytes]:
        # Common anchors repeatedly select the same earlier documents. Bound
        # the cache by the total number of distinct shingles across its entries.
        if seq in self._windows:
            self._windows.move_to_end(seq)
            return self._windows[seq]
        counts = Counter(_shingles(reference))
        if len(counts) > _CACHE_WINDOWS:
            return counts
        while self._used + len(counts) > _CACHE_WINDOWS:
            _, old = self._windows.popitem(last=False)
            self._used -= len(old)
        self._windows[seq] = counts
        self._used += len(counts)
        return counts

    def _find_near(self, profile: _Profile) -> NearCandidate | None:
        candidates: set[int] = set()
        for anchor in profile.anchors:
            rows = self._db.execute(
                "SELECT seq FROM kd1_keys WHERE anchor=? ORDER BY seq LIMIT ?",
                (anchor, _PER_ANCHOR),
            )
            candidates.update(row[0] for row in rows)
        if not candidates:
            return None
        counts = None
        best = None
        for seq in sorted(candidates):
            doc_id, guard, reference = self._db.execute(
                "SELECT doc_id, guard, tokens FROM kd1_docs WHERE seq=?", (seq,),
            ).fetchone()
            if not self.audit_near and guard != profile.guard:
                continue
            size = len(profile.grams)
            other_size = len(reference) // 8 - _WIDTH + 1
            maximum = max(size, other_size)
            if min(size, other_size) / maximum < _MIN_OVERLAP:
                continue
            if counts is None:
                counts = Counter(profile.grams)
            similarity = _verified_overlap(counts, self._counts(seq, reference), size, maximum)
            if similarity < _MIN_OVERLAP:
                continue
            reason = _difference(profile, guard, reference)
            hit = NearCandidate(doc_id, similarity, reason)
            if reason in _NEAR_MATCH:
                return hit
            if self.audit_near and (best is None or similarity > best.similarity):
                best = hit
        return best

    def check(self, doc_id: str, text: str, *, has_code: bool = False,
              has_math: bool = False) -> Duplicate | None:
        """Add a nonempty unique document or return the earlier matching ID."""
        return self.assess(doc_id, text, has_code=has_code, has_math=has_math)[0]

    def assess(self, doc_id: str, text: str, *,
               has_code: bool = False, has_math: bool = False) -> tuple[Duplicate | None, NearCandidate | None]:
        """Index once, returning the policy decision and optional overlap evidence."""
        duplicate, candidate, status = self._index(doc_id, text, has_code=has_code, has_math=has_math)
        if self.audit_near:
            self.coverage[status] += 1
        return duplicate, candidate

    def _index(self, doc_id: str, text: str, *,
               has_code: bool, has_math: bool) -> tuple[Duplicate | None, NearCandidate | None, str]:
        if not text.strip():
            return None, None, "empty"
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        if not has_code:
            text = text.strip("\n")
        code = has_code or _CODE.search(text)
        if not code:
            text = unicodedata.normalize("NFC", text)
            text = re.sub(r"[^\S\n]+", " ", text).strip()
        digest = hashlib.sha256(text.encode()).digest()
        if has_code:
            # A normalized prose fingerprint may conceal a difference in
            # indentation or Unicode. Keep structural code in its own domain.
            digest = b"code:" + digest
        row = self._db.execute(
            "SELECT doc_id FROM kd1_docs WHERE digest=?", (digest,)
        ).fetchone()
        if row is not None:
            return Duplicate(row[0], "exact", 1.0), None, "exact"

        profile, status = None, "disabled"
        if self.near or self.audit_near:
            # Even a one-letter substitution in an expression can change a result.
            if has_math:
                status = "math_notation"
            else:
                profile, status = (None, "code_like") if code else _profile(text)
        candidate = None
        guard = tokens = None
        if profile is not None:
            guard, tokens = profile.guard, profile.tokens
            hit = self._find_near(profile)
            if self.audit_near:
                candidate = hit
            if self.near and hit and hit.reason in _NEAR_MATCH:
                return Duplicate(hit.of, "near", hit.similarity), candidate, status

        seq = self._db.execute(
            "INSERT INTO kd1_docs(digest,doc_id,guard,tokens) VALUES (?,?,?,?)",
            (digest, doc_id, guard, tokens),
        ).lastrowid
        if profile is not None:
            self._db.executemany(
                "INSERT INTO kd1_keys(anchor,seq) VALUES (?,?)",
                ((key, seq) for key in profile.anchors),
            )
        return None, candidate, status
