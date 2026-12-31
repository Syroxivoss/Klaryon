"""Conservative extraction artifacts in plain prose, with recoverable offsets."""

from dataclasses import dataclass, replace
import re

from .sentences import ends_in_abbreviation, has_number_or_negation, protect_literals, sentence_ranges
from .types import Block
from .units import word_count


@dataclass(frozen=True, slots=True)
class Noise:
    start: int
    end: int
    rule: str


_PAGE = re.compile(
    r"(?:page|página|seite|sayfa)\s+\d{1,6}\s*(?:of|/|de|von)\s*\d{1,6}", re.I
)
_TIME = r"\d{2}:[0-5]\d:[0-5]\d[.,]\d{3}"
_TIMECODE = re.compile(rf"{_TIME}\s*-->\s*{_TIME}")
_MARKER = re.compile(r"\ufffd|[ÃÂ][\x80-\xbf]|â(?:€|[\x80-\x9f])|ðŸ|ï¿½")
_URL = re.compile(r"https?://[^\s]+", re.I)
_LINK_LABELS = {"links", "related links", "external links", "useful links", "more links",
                "resources", "sources", "references", "further reading", "see also"}
_LINK_SEPARATORS = " \t|,;»"
_SINGLE = re.compile(r"(?<!\w)[a-zA-Z](?:[ \t]+[a-zA-Z]){7,}(?!\w)")
_SEPARATOR = re.compile(r"[|»]")
_TERMINAL = re.compile(r"""[.?!…。！？」।؟…]['"’”»)\]]*$""")
_NEGATION_END = re.compile(r"\b(?:not|never|cannot|[a-z]+n['’]t)$", re.I)
_COMMAND = re.compile(r"[A-Z]{2,}\s+(?:a|an|the|this|that|any|these|those|my|our|your|its|it|them)\b")
_NUMBER = r"[+\-−]?\d{1,16}(?:[,.]\d{1,16}){0,5}"
_NUMBER_END = re.compile(rf"\s{_NUMBER}$")
_UNIT = re.compile(
    r"(?:%|°[CF]|[kMG]?Hz|[kM]?Wh|[cmk]?m|[mk]?g|[mun]?s|mph|"
    r"(?:milli)?seconds?|minutes?|hours?|days?|(?:milli|centi|kilo)?met(?:er|re)s?|"
    r"(?:milli|kilo)?grams?|degrees?|miles?|pounds?|percent|times)(?!\w)"
)
_AMOUNT = re.compile(rf"(?:[$€£¥₹₺]\d|{_NUMBER}\s*{_UNIT.pattern})")
_NONSPACE = re.compile(r"\S")
_WORD_BREAK = re.compile(r"\S\s+\S")
_BREAKS = {"page_counter", "subtitle_timecode"}
_LAYOUT = _BREAKS | {"navigation_line", "spaced_letters", "link_list"}
_MENU = {"home", "about", "about us", "contact", "contact us", "privacy", "terms", "help",
         "login", "sign in", "register", "subscribe", "sign up", "search", "products", "support"}


def _link_list(line: str) -> bool:
    """Keep instructions, quantities and other prose attached to their links."""
    count = end = 0
    for link in _URL.finditer(line):
        gap = line[end:link.start()].strip(_LINK_SEPARATORS)
        if gap and (count or gap.rstrip(":").casefold() not in _LINK_LABELS):
            return False
        count += 1
        end = link.end()
    return (count >= 3 and not line[end:].strip(_LINK_SEPARATORS)
            and not any(c in line for c in '"“”‘’\x60'))


def _standalone(line: str) -> str | None:
    if line.startswith(("'", '"', "“", "‘", "\x60", ">")):
        return None
    if _PAGE.fullmatch(line):
        return "page_counter"
    if _TIMECODE.fullmatch(line):
        return "subtitle_timecode"
    if len(line) <= 240 and ("|" in line or "»" in line) and not line.startswith("|"):
        parts = [s.strip().casefold() for s in _SEPARATOR.split(line) if s.strip()]
        if (4 <= len(parts) <= 16 and len(set(parts) & _MENU) >= 2
                and all(len(p) <= 32 and word_count(p) <= 4 for p in parts)
                and not has_number_or_negation(line) and protect_literals(line, ()) == line):
            return "navigation_line"
    if "://" in line and _link_list(line):
        return "link_list"
    return None


def _damage(sentence: str) -> str | None:
    markers = _MARKER.finditer(sentence)
    if next(markers, None) and next(markers, None):
        return "encoding_damage"
    match = _SINGLE.search(sentence)
    if match and len(match[0]) >= len(sentence) * 0.6:
        return "spaced_letters"
    return None


def inspect_noise(text: str) -> tuple[Noise, ...]:
    """Inspect raw lines. Findings use half-open character offsets into text."""
    hits = []
    position = 0
    for raw in text.splitlines(keepends=True):
        line = raw.strip()
        start = position + len(raw) - len(raw.lstrip())
        position += len(raw)
        if not line:
            continue
        if rule := _standalone(line):
            hits.append(Noise(start, start + len(line), rule))
            continue
        # An example in quotes or code can legitimately contain broken text.
        if not (_MARKER.search(line) or _SINGLE.search(line)):
            continue
        visible = protect_literals(line, ())
        for left, right in sentence_ranges(visible):
            sentence = visible[left:right]
            if "\x00" in sentence:
                continue
            if rule := _damage(sentence):
                hits.append(Noise(start + left, start + right, rule))
    return tuple(hits)


def _adjacent(text: str, hits: tuple[Noise, ...]):
    """Group artifacts separated only by whitespace inside this paragraph."""
    start = 0
    for i in range(1, len(hits)):
        if text[hits[i - 1].end:hits[i].start].strip():
            yield hits[start:i]
            start = i
    if hits:
        yield hits[start:]


def _menu_interrupts(prefix: str, text: str, offset: int) -> bool:
    """Join across a menu only with a specific clue on both sides."""
    tail = _NONSPACE.search(text, offset)
    if tail is None:
        return False
    if _NEGATION_END.search(prefix):
        # A leading acronym or a year alone can start an unrelated sentence.
        return (tail[0].islower() or _COMMAND.match(text, tail.start()) is not None
                or _AMOUNT.match(text, tail.start()) is not None)
    number = _NUMBER_END.search(prefix, max(0, len(prefix) - 48))
    # A two-word label such as "Section 5" can precede unrelated prose.
    return (number is not None and _WORD_BREAK.search(prefix, 0, number.start()) is not None
            and _UNIT.match(text, tail.start()) is not None)


def _pieces(text: str, hits: tuple[Noise, ...], *, wrapped_prose: bool):
    """Keep interrupted prose together without crossing a paragraph boundary."""
    offset = 0
    pending = []
    for group in _adjacent(text, hits):
        if prefix := text[offset:group[0].start].strip():
            pending.append(prefix.replace("\n", " "))
        # A page label or subtitle cue can interrupt a single sentence.
        # Evaluate that sentence as one block so a short prefix such as
        # "do not" cannot be dropped or deduplicated independently.
        rules = {hit.rule for hit in group}
        if wrapped_prose:
            # The caller supplied real paragraph boundaries. Keep neighboring
            # sentences together, but never bridge a damaged sentence.
            interrupted = rules <= _LAYOUT and rules != {"spaced_letters"}
        elif rules <= {"navigation_line", "link_list"}:
            interrupted = _menu_interrupts(prefix, text, group[-1].end)
        else:
            interrupted = (
                rules <= _LAYOUT and not _BREAKS.isdisjoint(rules)
                and (not _TERMINAL.search(prefix) or ends_in_abbreviation(prefix))
            )
        if pending and not interrupted:
            yield " ".join(pending), None
            pending.clear()
        for hit in group:
            yield text[hit.start:hit.end], hit.rule
        offset = group[-1].end
    if suffix := text[offset:].strip():
        pending.append(suffix.replace("\n", " "))
    if pending:
        yield " ".join(pending), None


def separate_noise(blocks: list[Block], *, wrapped_prose: bool = False) -> tuple[list[Block], dict[int, str]]:
    """Partition prose before applying structural rules, leaving other blocks intact."""
    parts, reasons = [], {}
    for block in blocks:
        text = block.text
        if (block.kind != "paragraph" or block.literal_spans or block.notation
                or block.math_images or "\x00" in text
                or block.region in {"nav", "form", "footer"}):
            parts.append(block)
            continue
        for piece, rule in _pieces(text, inspect_noise(text), wrapped_prose=wrapped_prose):
            if rule:
                reasons[len(parts)] = rule
            parts.append(replace(block, text=piece, pair=block.pair if piece == text else None))
    return parts, reasons
