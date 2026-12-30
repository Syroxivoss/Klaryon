"""Local text diversity diagnostics. No corpus state or learned parameters."""

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
import re
import unicodedata
import zlib

from .sentences import sentence_ranges

_MAX_CHARS = 262_144
_MIN_BYTES = 512
_WINDOW = 50
_WORD = re.compile(r"\w+(?:['’]\w+)*")


@dataclass(frozen=True, slots=True)
class Density:
    status: str
    words: int = 0
    trigrams: int = 0
    unique_trigrams: int = 0
    trigram_diversity: float | None = None
    lexical_diversity_50: float | None = None
    compressed_fraction: float | None = None


def sentence_runs(text: str):
    """Yield offsets in the supplied prose and the corresponding NFC sentence."""
    offset = 0
    for raw in text.splitlines(keepends=True):
        line = raw.rstrip()
        for left, right in sentence_ranges(line, include_closing_quotes=True):
            piece = line[left:right]
            value = piece.lstrip()
            start = offset + left + len(piece) - len(value)
            yield start, offset + right, unicodedata.normalize("NFC", value)
        offset += len(raw)


def words_in(sentence: str):
    # Keep large lines lazy. For ordinary sentences, collecting matches
    # in C avoids a Python regex match object for every word.
    if len(sentence) <= 32768:
        return map(str.casefold, _WORD.findall(sentence.replace("’", "'")))
    return (m[0].casefold().replace("’", "'") for m in _WORD.finditer(sentence))


def word_runs(text: str):
    """Yield one word iterator per sentence, respecting line and review gaps."""
    for _, _, sentence in sentence_runs(text):
        yield words_in(sentence)


def _counts(text: str) -> tuple[int, int, int, int]:
    recent = deque()
    last_seen = {}
    triples = set()
    total = word_count = window_sum = 0
    for run in word_runs(text):
        first = second = None
        for word in run:
            word_count += 1
            if first is not None:
                triples.add((first, second, word))
                total += 1
            first, second = second, word

            if len(recent) == _WINDOW:
                old = recent.popleft()
                # A later occurrence keeps this word in the sliding vocabulary.
                if last_seen[old] == word_count - _WINDOW:
                    del last_seen[old]
            recent.append(word)
            last_seen[word] = word_count
            if len(recent) == _WINDOW:
                window_sum += len(last_seen)

    return word_count, total, len(triples), window_sum


def _measure(text: str, counter: Callable[[str], tuple[int, int, int, int]]) -> Density:
    """Share input limits, ratios and compression across counter experiments."""
    if len(text) > _MAX_CHARS:
        return Density("too_long")
    if not text.strip():
        return Density("no_prose")
    word_count, total, unique, window_sum = counter(text)
    windows = word_count - _WINDOW + 1
    raw = text.encode("utf-8")
    return Density(
        status="measured" if total else "no_trigrams",
        words=word_count,
        trigrams=total,
        unique_trigrams=unique,
        trigram_diversity=unique / total if total else None,
        lexical_diversity_50=window_sum / (windows * _WINDOW) if windows > 0 else None,
        compressed_fraction=len(zlib.compress(raw, level=1)) / len(raw) if len(raw) >= _MIN_BYTES else None,
    )


def inspect_density(text: str) -> Density:
    """Measure repetition in one document. Never assign a grade or retain text.

    Count three-word runs inside sentences, pooling their distinct types across
    the document. Vocabulary windows span consecutive retained words, including
    across paragraph boundaries. Small inputs omit unavailable measurements.
    """
    return _measure(text, _counts)
