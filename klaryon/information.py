"""Local evidence about repeated wording and changes in retained paragraphs.

This diagnostic never edits a sentence. A shared phrasing or an added clause
does not establish factual agreement, relevance or educational value.
"""

from collections import Counter, deque
from dataclasses import asdict, dataclass, field
import re
import unicodedata

from .sentences import protect_literals, sentence_ranges


_WORD = re.compile(r"\w+(?:['’]\w+)*")
_GAP = re.compile(r"\n[^\S\n]*\n")
_PROTECTED = re.compile(r'[\x00@\x60"“”]|https?://|\[(?:IP|EMAIL)\]', re.I)
_FRAME = re.compile(
    r"^(?:(?:in other words|to put it another way|put another way|that is to say|"
    r"simply put|to put it simply|to reiterate|in short|in summary), |"
    r"(?:it is (?:important to note|worth noting)|it should be noted) that )", re.I,
)
_INITIAL = re.compile(r"^(?:The|An|A|These|Those|This|We|They|She|He|It|If|Because|To) ")
_NEGATIVE = re.compile(r"\b(do|does|did|is|are|was|were|have|has|had|could|should|would)n't\b")
_PHRASES = (
    (re.compile(r"\b[Ii]n order to\b"), "to"),
    (re.compile(r"\b[Dd]ue to the fact that\b"), "because"),
    (re.compile(r"\b[Ii]n the event that\b"), "if"),
)
_UNITS = {
    "kilograms": "kg", "grams": "g", "milligrams": "mg", "micrograms": "µg",
    "kilometers": "km", "kilometres": "km", "centimeters": "cm", "centimetres": "cm",
    "millimeters": "mm", "millimetres": "mm", "milliliters": "mL", "millilitres": "mL",
    "kilowatts": "kW", "watts": "W", "milliwatts": "mW", "megawatts": "MW",
    "degrees Celsius": "°C", "degrees Fahrenheit": "°F", "milliseconds": "ms",
}
_UNIT_NAME = re.compile(r"(?<=\d) (" + "|".join(map(re.escape, _UNITS)) + r")\b")
_PASSIVE = re.compile(
    r"the ([a-z]+(?: [a-z]+){0,2}) (?:was|were) ([a-z]{3,}ed|written|found|built|chosen|taken) "
    r"by the ([a-z]+(?: [a-z]+){0,2})"
    r"( on (?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)| in \d{4})?\."
)
_PAST = {"written": "wrote", "taken": "took", "chosen": "chose"}
_FUNCTION = frozenset("""
    the a an and or but for in of by to on at from that as this these those with
    its it they their there is was has have are had were will be been do does did
    not no if then so which who each can may should would must could more than
    his her he she we you our your them all into out after before about
""".split())
_CLAUSE = re.compile(
    r"^,? (?:because|if|unless|while|when|where|which|who|before|after|since|"
    r"although|including|during|provided that|for example|such as|but|except|only)\b", re.I,
)
_NUMBER = re.compile(r"[+\-−]?\d+(?:[.,:/]\d+)*%?")
_UNIT = re.compile(r"(?<=\d)\s*(?:°[a-zA-Z]+|[a-zA-Zµμ]+)\b")
_MARKERS = (
    ("number", _NUMBER),
    ("unit_or_label", _UNIT),
    ("comparison", re.compile(r"<=|>=|[<>≤≥=≠]")),
    ("negation", re.compile(r"\b(?:no|not|never|none|neither|nor|without|cannot|nothing|\w+n't)\b", re.I)),
    ("modality", re.compile(r"\b(?:can|may|might|could|would|should|must|shall|will|cannot)\b", re.I)),
    ("condition", re.compile(r"\b(?:if|unless|except|only|until|before|after|always|sometimes)\b", re.I)),
)
_MEASURES = "|".join(map(re.escape, sorted(set(_UNITS.values()) | {"°F", "°C", "%", "percent"})))
_CUES = (
    ("example", re.compile(r"\b(?:for example|for instance|such as)\b", re.I)),
    ("definition", re.compile(r"\b(?:defined as|refers to|means that|known as)\b", re.I)),
    ("reason", re.compile(r"\b(?:because|as a result|consequently|therefore)\b", re.I)),
    ("condition", re.compile(r"\b(?:if|unless|provided that|only when|as long as)\b", re.I)),
    ("measurement", re.compile(r"(?<!\w)\d+(?:[.,]\d+)? ?(?:" + _MEASURES + r")(?!\w)")),
)
_WINDOW = 8
_MAX_EXAMPLES = 8


@dataclass(frozen=True, slots=True)
class InformationPair:
    kind: str
    source_start: int
    source_end: int
    start: int
    end: int
    changes: tuple[str, ...]
    transformations: tuple[str, ...]
    shared_words: int
    source_words: int
    words: int


@dataclass(frozen=True, slots=True)
class Cue:
    start: int
    end: int
    kinds: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Information:
    status: str
    sentences: int = 0
    eligible: int = 0
    protected: int = 0
    comparisons: int = 0
    framed: int = 0
    pairs: int = 0
    by_kind: dict[str, int] = field(default_factory=dict)
    examples: tuple[InformationPair, ...] = ()
    sentences_with_cues: int = 0
    by_cue: dict[str, int] = field(default_factory=dict)
    cue_examples: tuple[Cue, ...] = ()


@dataclass(slots=True)
class _Line:
    start: int
    end: int
    original: str
    normalized: str
    words: tuple[str, ...]
    counts: Counter
    terms: set[str]
    transformations: tuple[str, ...]


def _normalize(original: str) -> tuple[str, tuple[str, ...]]:
    """Record the limited English transformations that lead to a match."""
    operations = []
    plain = original.replace("’", "'")
    if plain != original:
        operations.append("apostrophe")
    plain, framed = _FRAME.subn("", plain)
    if framed:
        operations.append("frame")
    plain, changed = _INITIAL.subn(lambda m: m[0].lower(), plain)
    if changed:
        operations.append("initial")
    plain, changed = _NEGATIVE.subn(r"\1 not", plain)
    if changed:
        operations.append("contraction")
    for pattern, replacement in _PHRASES:
        plain, changed = pattern.subn(replacement, plain)
        if changed:
            operations.append("phrase")
    plain, changed = _UNIT_NAME.subn(lambda m: " " + _UNITS[m[1]], plain)
    if changed:
        operations.append("unit_spelling")
    # Only two definite noun phrases, an explicit agent and an optional
    # weekday or year. Reversing roles changes the resulting word order.
    if match := _PASSIVE.fullmatch(plain):
        patient, verb, agent, time = match.groups()
        if not _FUNCTION.intersection(patient.split() + agent.split()):
            plain = f"the {agent} {_PAST.get(verb, verb)} the {patient}{time or ''}."
            operations.append("voice")
    return plain, tuple(operations)


def _describe(text: str, start: int, end: int) -> _Line | None:
    original = " ".join(unicodedata.normalize("NFC", text[start:end]).split())
    if not original.endswith((".", "?", "!")):
        return None
    plain, operations = _normalize(original)
    words = tuple(_WORD.findall(plain))
    if len(words) < 6:
        return None
    counts = Counter(word.casefold() for word in words)
    terms = {w for w in counts if w not in _FUNCTION and any(c.isalpha() for c in w)}
    if len(terms) < 3:
        return None
    return _Line(start, end, original, plain, words, counts, terms, operations)


def _changes(a: _Line, b: _Line) -> tuple[str, ...]:
    changes = [name for name, pattern in _MARKERS
               if pattern.findall(a.normalized) != pattern.findall(b.normalized)]
    if a.counts == b.counts and a.words != b.words:
        left = tuple(w.casefold() for w in a.words)
        right = tuple(w.casefold() for w in b.words)
        changes.append("case" if left == right else "order")
    if _WORD.sub("", a.normalized).split() != _WORD.sub("", b.normalized).split():
        changes.append("punctuation")
    if not changes:
        changes.append("wording" if a.words != b.words else "spacing")
    return tuple(changes)


def _extends(short: str, long: str) -> bool:
    if not short.endswith("."):
        return False
    body = short[:-1]
    return long.startswith(body) and _CLAUSE.match(long[len(body):]) is not None


def _match(previous: _Line, current: _Line) -> InformationPair | None:
    if previous.original == current.original:
        kind = "copy"
    elif previous.normalized == current.normalized:
        kind = "restatement"
    elif _extends(previous.normalized, current.normalized):
        kind = "added_clause"
    elif _extends(current.normalized, previous.normalized):
        kind = "shortened"
    else:
        kind = "changed"
        if len(previous.terms & current.terms) < 3:
            return None
    shared = sum(min(n, previous.counts[w]) for w, n in current.counts.items())
    size = len(previous.words) + len(current.words)
    if kind == "changed" and (shared < 5 or 3 * shared < size):
        return None
    changes = () if kind in ("copy", "restatement") else _changes(previous, current)
    operations = tuple(sorted(set(previous.transformations + current.transformations)))
    return InformationPair(kind, previous.start, previous.end, current.start, current.end,
                           changes, operations, shared, len(previous.words), len(current.words))


def _rank(pair: InformationPair) -> tuple[bool, bool, float, int]:
    return (pair.kind == "copy", pair.kind == "restatement",
            pair.shared_words / (pair.source_words + pair.words), pair.source_start)


def inspect_information(text: str, *, literal_spans: tuple[tuple[int, int], ...] = ()) -> Information:
    """Classify at most one earlier match per sentence in an intact paragraph.

    Offsets count Unicode characters in the supplied paragraph. No words or
    replacement strings are returned. The recent window includes short sentences.
    """
    if len(text) > 32768:
        return Information("too_long")
    if _GAP.search(text):
        return Information("multiple_paragraphs")
    if not text.strip():
        return Information("empty")
    protected_text = protect_literals(text, literal_spans)
    recent = deque(maxlen=_WINDOW)
    examples = []
    kinds = Counter()
    cue_counts = Counter()
    with_cues = 0
    cue_examples = []
    sentences = eligible = protected = comparisons = framed = 0
    for start, end in sentence_ranges(protected_text.rstrip(), include_closing_quotes=True):
        sentences += 1
        start += len(text[start:end]) - len(text[start:end].lstrip())
        if protected_text[start:end] != text[start:end] or _PROTECTED.search(text, start, end):
            protected += 1
            recent.clear()
            continue
        line = _describe(text, start, end) if end - start <= 4096 else None
        if line:
            eligible += 1
            framed += "frame" in line.transformations
            cues = tuple(name for name, pattern in _CUES if pattern.search(line.normalized))
            if cues:
                with_cues += 1
                cue_counts.update(cues)
                if len(cue_examples) < _MAX_EXAMPLES:
                    cue_examples.append(Cue(start, end, cues))
            best = None
            for previous in recent:
                if previous is None:
                    continue
                comparisons += 1
                pair = _match(previous, line)
                if pair and (best is None or _rank(pair) > _rank(best)):
                    best = pair
            if best:
                kinds[best.kind] += 1
                if len(examples) < _MAX_EXAMPLES:
                    examples.append(best)
        recent.append(line)
    status = "measured" if comparisons else "no_comparison"
    return Information(
        status=status, sentences=sentences, eligible=eligible, protected=protected,
        comparisons=comparisons, framed=framed, pairs=kinds.total(),
        by_kind=dict(sorted(kinds.items())), examples=tuple(examples),
        sentences_with_cues=with_cues, by_cue=dict(sorted(cue_counts.items())),
        cue_examples=tuple(cue_examples),
    )


class InformationAudit:
    """Accumulate paragraph diagnostics only for documents reaching clean output."""

    _TOTALS = ("sentences", "eligible", "protected", "comparisons", "framed", "sentences_with_cues")

    def __init__(self):
        self.status = Counter()
        self.kinds = Counter()
        self.cues = Counter()
        self.totals = Counter()
        self.skipped_partial = 0
        self.documents = self.documents_with_pairs = 0

    def observe(self, decisions, blocks: list[dict]) -> None:
        self.documents += 1
        position = 0
        matched = False
        for decision, row in zip(decisions, blocks, strict=True):
            text = decision.kept_text
            if not text:
                continue
            if decision.block.kind == "paragraph":
                if decision.action == "partial":
                    self.skipped_partial += 1
                else:
                    report = inspect_information(text, literal_spans=decision.block.literal_spans)
                    row["information"] = {"clean_start": position, **asdict(report)}
                    self.status[report.status] += 1
                    self.kinds.update(report.by_kind)
                    self.cues.update(report.by_cue)
                    for key in self._TOTALS:
                        self.totals[key] += getattr(report, key)
                    matched |= report.pairs > 0
            position += len(text) + 2
        self.documents_with_pairs += matched

    def summary(self) -> dict:
        return {
            "documents": self.documents, "documents_with_pairs": self.documents_with_pairs,
            "paragraphs": self.status.total(), "skipped_partial": self.skipped_partial,
            "by_status": dict(sorted(self.status.items())),
            **{k: self.totals[k] for k in self._TOTALS},
            "by_cue": dict(sorted(self.cues.items())),
            "pairs": self.kinds.total(), "by_kind": dict(sorted(self.kinds.items())),
        }
