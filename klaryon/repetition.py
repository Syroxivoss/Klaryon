"""Find local sentence copies while preserving a retained source for every match."""

from collections import deque
from dataclasses import dataclass
import re

from .sentences import protect_literals, sentence_ranges

_WINDOW = 8
_MIN_WORDS = 8
_MAX_CHARS = 4096
_WORD = re.compile(r"\w+(?:['’]\w+)*")
_SKIP = re.compile(r'[\x00@\x60"“”]|https?://|\[(?:IP|EMAIL)\]', re.I)
_PARAGRAPH = re.compile(r"\n[^\S\n]*\n")
_INITIAL = re.compile(r"^(?:The|An|A|These|Those|This|We|They|She|He|It|However|For|In) ")
_INTRO = re.compile(r"^([Hh]owever|[Ff]or example|[Ii]n addition), ")
_NEGATIVE = re.compile(r"\b(do|does|did|is|are|was|were|have|has|had|could|should|would)n't\b")
_DIGIT = re.compile(r"\d")


@dataclass(frozen=True, slots=True)
class Repetition:
    start: int
    end: int
    source_start: int
    source_end: int
    rule: str


def _key(sentence: str) -> str | None:
    """Allow a small set of written variants. Keep word order, numbers and polarity."""
    if _SKIP.search(sentence):
        return None
    if len(_WORD.findall(sentence)) < _MIN_WORDS:
        return None
    normalized = " ".join(sentence.split()).replace("’", "'")
    normalized = _INTRO.sub(r"\1 ", normalized)
    normalized = _INITIAL.sub(lambda m: m[0].lower(), normalized)
    return _NEGATIVE.sub(r"\1 not", normalized)


def _small_change(a: list[str], b: list[str]) -> bool:
    """Find one or two changed fields inside a substantial shared context."""
    if a == b or abs(len(a) - len(b)) > 2:
        return False
    if len(a) == len(b):
        # Separate columns can change together, e.g. the day and its reading.
        same = [x for x, y in zip(a, b) if x == y]
        if len(a) - len(same) > 2:
            return False
    else:
        # Allow short insertions such as "not" without shifting the suffix.
        left = 0
        limit = min(len(a), len(b))
        while left < limit and a[left] == b[left]:
            left += 1
        right = 0
        while left + right < limit and a[-right - 1] == b[-right - 1]:
            right += 1
        if max(len(a), len(b)) - left - right > 2:
            return False
        same = a[:left] + a[len(a) - right:]
    # A sales slogan or a single repeated word provides weak evidence.
    words = [m[0].casefold() for part in same if (m := _WORD.search(part))]
    return len(words) >= _MIN_WORDS and len(set(words)) >= 4


def _numeric_pattern(sentence: str) -> tuple[str, ...] | None:
    """Keep field positions and surrounding words, even for short records."""
    if not _DIGIT.search(sentence):
        return None
    fields = tuple("" if _DIGIT.search(part) else part.casefold() for part in sentence.split())
    labels = {m[0] for part in fields if (m := _WORD.search(part)) and m[0].isalpha()}
    return fields if len(labels) >= 4 else None


def loop_review_reason(text: str) -> str | None:
    """Inspect uncertain records for whole-block review. Never infer a removable copy."""
    numeric = False
    # An abbreviation may also end a record. Copy detection retains its
    # usual boundaries. Never compare entries across two segmentations.
    for tentative in (False, True):
        recent = deque(maxlen=_WINDOW)
        patterns = deque(maxlen=_WINDOW)
        internal_period = False
        for start, end in sentence_ranges(text, split_abbreviations=tentative):
            internal_period |= text.find(".", start, end - 1) >= 0
            sentence = text[start:end] if end - start <= _MAX_CHARS else ""
            key = _key(sentence)
            current = key.split() if key else None
            if current and any(old and _small_change(old, current) for old in recent):
                return "varying_loop"
            recent.append(current)
            # Keep looking for the more specific variation signal after a
            # numeric pattern matches. Equal values may be separate readings.
            if not numeric:
                pattern = _numeric_pattern(sentence)
                if pattern and patterns.count(pattern) >= 2:
                    numeric = True
                patterns.append(pattern)
        if not internal_period:
            break
    return "numeric_loop" if numeric else None


def has_template_variation(text: str) -> bool:
    """Check for a small edit within substantial shared context."""
    return loop_review_reason(text) == "varying_loop"


def inspect_repetition(
    text: str, *, literal_spans: tuple[tuple[int, int], ...] = (),
    excluded: frozenset[tuple[int, int]] = frozenset(),
) -> tuple[Repetition, ...]:
    """Compare a paragraph to its previous eight sentences, using character offsets.

    Excluded sentence ranges can neither provide evidence nor become copies.
    A review can only point to an earlier sentence still in the retained text.
    """
    visible = protect_literals(text, literal_spans)
    recent = deque()
    matches = []
    previous_end = 0
    for index, (start, end) in enumerate(sentence_ranges(visible)):
        while recent and index - recent[0][0] > _WINDOW:
            recent.popleft()
        if _PARAGRAPH.search(text, previous_end, end):
            recent.clear()
        previous_end = end
        if (start, end) in excluded or end - start > _MAX_CHARS:
            continue
        sentence = text[start:end]
        if visible[start:end] != sentence or _PARAGRAPH.search(sentence):
            continue
        key = _key(sentence)
        if key is None:
            continue
        for _, left, right, reference in recent:
            if key == reference:
                rule = "sentence_copy" if text[left:right] == sentence else "sentence_variant"
                matches.append(Repetition(start, end, left, right, rule))
                break
        else:
            left, right = start, end
        # Refresh the eight-sentence window without ever making a removed
        # copy the reference. A long consecutive run keeps its first source.
        recent.append((index, left, right, key))
    return tuple(matches)
