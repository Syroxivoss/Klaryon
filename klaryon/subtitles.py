"""Read local subtitle cues without interpreting them as HTML or Markdown."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from html import unescape
from io import StringIO
import re
import unicodedata

from .sentences import ends_in_abbreviation, folded_words
from .types import Block

_CLOCK = re.compile(
    r"(?:(?P<h>[0-9]{2,6}):)?(?P<m>[0-5][0-9]):(?P<s>[0-5][0-9])(?P<sep>[.,])(?P<ms>[0-9]{3})"
)
_TIMING = re.compile(r"([0-9.,:]{9,16})[ \t]*-->[ \t]*([0-9.,:]{9,16})(?:[ \t]+(.*))?")
_COORDINATE = re.compile(r"[XY][12]:[0-9]{1,6}")
_SETTING = re.compile(r"(?:vertical|line|position|size|align|region):[^\s<>]{1,128}")
_TAG = re.compile(r"<([^<>\r\n]{1,256})>")
_STYLE = re.compile(r"/?(?:[ibu]|font|ruby|rt|c|v|lang)(?:\.[^\s.<>]+)*", re.I)
_ENTITY = re.compile(r"&(?:amp|lt|gt|quot|apos|nbsp|lrm|rlm|#[0-9]{1,7}|#[xX][0-9a-fA-F]{1,6});")
_STOP = re.compile(r"""[.?!…。！？।؟]['"’”»)\]]*$""")
_TURN = re.compile(r"^(?:[-–—]\s+(?!\d)|[♪♫\[(]|[^\W\d_][\w '’.-]{0,40}:\s)")
_NEGATED = re.compile(r"\b(?:no|not|never|cannot|[a-z]+n['’]t)$", re.I)
_UNIT = re.compile(
    r"(?:[kMGT]?Hz|[kMGT]?Wh?|[km]?V|[km]?A|[kMG]?Pa|[kM]?J|[kMG]?B|"
    r"[CFK]|[kM]?N|RPM|PSI|USD|EUR|GBP|TRY|JPY|CAD|AUD|INR|TL)(?!\w)"
)
_PROTECTED = re.compile(r"""[\x00@\x60"“”<>]|https?://|\[(?:EMAIL|IP)\]""", re.I)
_WORD = re.compile(r"[^\W\d_]+")
_MAX_CUES = 12
_MAX_CHARS = 4096


@dataclass(frozen=True, slots=True)
class _Cue:
    start: int
    end: int
    text: str
    voice: str
    isolated: bool
    metadata: str


def _groups(text: str) -> Iterator[tuple[int, list[str]]]:
    """Use only physical line breaks. Count positions before stripping whitespace."""
    lines = []
    first = 0
    with StringIO(text.removeprefix("\ufeff"), newline=None) as stream:
        for number, raw in enumerate(stream, 1):
            line = raw.strip()
            if line:
                if not lines:
                    first = number
                lines.append(line)
            elif lines:
                yield first, lines
                lines = []
    if lines:
        yield first, lines


def _milliseconds(token: str, vtt: bool) -> int:
    m = _CLOCK.fullmatch(token)
    if not m or (vtt and m["sep"] != ".") or (not vtt and m["h"] is None):
        raise ValueError
    return ((int(m["h"] or 0) * 60 + int(m["m"])) * 60 + int(m["s"])) * 1000 + int(m["ms"])


def _cue(lines: list[str], vtt: bool) -> _Cue:
    # A cue ID is optional. Never guess whether extra prose after a time is a setting.
    index = 0 if "-->" in lines[0] else 1
    if index and not vtt and not re.fullmatch("[0-9]{1,12}", lines[0]):
        raise ValueError
    if len(lines) < index + 2 or not (times := _TIMING.fullmatch(lines[index])):
        raise ValueError
    start, end = _milliseconds(times[1], vtt), _milliseconds(times[2], vtt)
    settings = _SETTING if vtt else _COORDINATE
    if end <= start or any(not settings.fullmatch(x) for x in (times[3] or "").split()):
        raise ValueError
    metadata = lines[:index + 1]
    voices = []

    def tag(match: re.Match[str]) -> str:
        token = match[1]
        name, _, label = token.partition(" ")
        key = name.split(".", 1)[0].lower()
        if key == "v" and label and vtt and _STYLE.fullmatch(name):
            voices.append(label.strip())
            metadata.append(match[0])
            return "\n"
        if _STYLE.fullmatch(token) or (key == "font" and label) or (vtt and key == "lang" and label):
            return ""
        if vtt and _CLOCK.fullmatch(token) and "," not in token:
            metadata.append(match[0])
            return ""
        return match[0]

    turns = []
    parts = []
    isolated = False
    for raw in lines[index + 1:]:
        if "-->" in raw and re.match(r"[0-9]+:", raw):
            raise ValueError
        text = _TAG.sub(tag, raw)
        text = _ENTITY.sub(lambda m: unescape(m[0]), text)
        for i, fragment in enumerate(text.split("\n")):
            value = unicodedata.normalize("NFC", " ".join(fragment.split()))
            new_turn = bool(_TURN.match(value))
            isolated |= new_turn
            if parts and (i or new_turn):
                turns.append(" ".join(parts))
                parts.clear()
            if value:
                parts.append(value)
    if parts:
        turns.append(" ".join(parts))
    if not turns:
        raise ValueError
    text = "\n".join(turns)
    isolated |= len(turns) > 1
    return _Cue(start, end, text, voices[0] if voices else "", isolated or len(voices) > 1,
                "\n".join(metadata))


def _continues(left: _Cue, right: _Cue) -> bool:
    if (left.isolated or right.isolated or left.voice != right.voice
            or not 0 <= right.start - left.end <= 1000):
        return False
    if _STOP.search(left.text) and not ends_in_abbreviation(left.text):
        return False
    # A capital can mark a new turn even when the previous cue lacks punctuation.
    return (not right.text[0].isupper() or ends_in_abbreviation(left.text)
            or _NEGATED.search(left.text) is not None
            or (left.text[-1].isdecimal() and _UNIT.match(right.text) is not None))


def _items(groups: Iterator[tuple[int, list[str]]], vtt: bool) -> Iterator[Block | _Cue]:
    for number, lines in groups:
        if vtt and (lines[0] in {"STYLE", "REGION"} or re.match(r"NOTE(?:[ \t]|$)", lines[0])):
            if any("-->" in line for line in lines):
                raise ValueError(f"Unexpected timing inside subtitle metadata at line {number}")
            yield Block("\n".join(lines), kind="metadata", region="subtitle")
            continue
        try:
            yield _cue(lines, vtt)
        except ValueError:
            raise ValueError(f"Invalid subtitle cue starting at line {number}") from None


def _extends(left: _Cue, right: _Cue) -> bool:
    """Match only exact, whole-word growth from an unfinished display."""
    return (not left.isolated and not right.isolated and left.voice == right.voice
            and left.start <= right.start <= left.end + 150 and left.end <= right.end
            and len(right.text) <= _MAX_CHARS and not _STOP.search(left.text)
            and right.text.startswith(left.text + " "))


def _settle(chain: list[_Cue], retain: Callable[[str], bool]) -> Iterator[tuple[_Cue, bool]]:
    # Two consecutive occurrences alone could be an intentional repetition.
    collapse = False
    if (len(chain) >= 3 and _STOP.search(chain[-1].text)
            and not ends_in_abbreviation(chain[-1].text)
            and not _PROTECTED.search(chain[-1].text)):
        words = folded_words(chain[-2].text, _WORD)
        collapse = len(words) >= 4 and len(set(words)) >= 3 and retain(chain[-1].text)
    for i, cue in enumerate(chain):
        last = i == len(chain) - 1
        if collapse:
            cue = replace(cue, isolated=True)
        yield cue, collapse and not last


def _frames(items: Iterator[Block | _Cue],
            retain: Callable[[str], bool] | None) -> Iterator[tuple[Block | _Cue, bool]]:
    if retain is None:
        for item in items:
            yield item, False
        return
    chain: list[_Cue] = []
    for item in items:
        if isinstance(item, Block):
            yield from _settle(chain, retain)
            chain.clear()
            yield item, False
            continue
        if chain and (len(chain) >= _MAX_CUES or not _extends(chain[-1], item)):
            yield from _settle(chain, retain)
            chain.clear()
        chain.append(item)
    yield from _settle(chain, retain)


def extract_subtitles(source: str, *, vtt: bool,
                      retain: Callable[[str], bool] | None = None) -> list[Block]:
    """Keep timing and notes for review. Positions refer to cues in file order."""
    blocks: list[Block] = []
    groups = _groups(source)
    if vtt:
        first, header = next(groups, (0, []))
        if (first != 1 or not re.fullmatch(r"WEBVTT(?:[ \t].*)?", header[0])
                or any("-->" in line for line in header)):
            raise ValueError("Expected a WEBVTT header followed by a blank line")
        blocks.append(Block("\n".join(header), kind="metadata", region="subtitle"))
    pending: list[str] = []
    previous = None
    count = characters = 0

    def flush() -> None:
        nonlocal characters, previous
        if pending:
            blocks.append(Block(" ".join(pending), region="subtitle",
                                cues=(count - len(pending) + 1, count)))
            pending.clear()
        previous = None
        characters = 0

    for cue, preview in _frames(_items(groups, vtt), retain):
        if isinstance(cue, Block):
            flush()
            blocks.append(cue)
            continue
        if (previous is None or len(pending) >= _MAX_CUES
                or characters + 1 + len(cue.text) > _MAX_CHARS or not _continues(previous, cue)):
            flush()
        count += 1
        blocks.append(Block(cue.metadata, kind="timing", region="subtitle", cues=(count, count)))
        if preview:
            blocks.append(Block(cue.text, kind="preview", region="subtitle", cues=(count, count)))
            continue
        if "\n" in cue.text:
            # Multiple visible turns within a single cue share its origin.
            for turn in cue.text.split("\n"):
                blocks.append(Block(turn, region="subtitle", cues=(count, count)))
            continue
        characters += len(cue.text) + bool(pending)
        pending.append(cue.text)
        previous = cue
    flush()
    if not count:
        raise ValueError("Expected at least one subtitle cue")
    return blocks
