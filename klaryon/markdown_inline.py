"""Escape prose and project retained spans into Markdown, never raw HTML."""
from __future__ import annotations

import re
from typing import Iterator

from .markdown_layout import Layout
from .types import Block


_TICKS = re.compile(r"`+")
_SPECIAL = re.compile(r"[\\`*\[\]]|(?<!\w)_|(?<!_)_(?!\w)|~(?=~)")
_ENTITY = re.compile(r"&(?=(?:[a-zA-Z][a-zA-Z0-9]{1,31}|#[0-9]{1,7}|#[xX][a-fA-F0-9]{1,6});)")
_PREFIX = re.compile(r"^(?:#{1,6}(?=\s|$)|[-+](?=\s)|-{3,}$|={3,}$|[0-9]{1,9}[.)](?=\s))")
_DELIMS = re.compile(r"\\[()[\]]|\$\$?")  # TeX brackets and Markdown dollar math
_CLOSE = {r"\(": r"\)", r"\[": r"\]", "$": "$", "$$": "$$"}
_UNSAFE = re.compile(r"\\(?:href|url|html\w*|includegraphics|require|input|write|read|openout|def|gdef)\b", re.I)


def _prose(text: str, first: bool) -> str:
    # An ordinary ampersand (e.g. research & development) needs no HTML entity.
    if "&" in text:
        text = _ENTITY.sub("&amp;", text)
    text = text.replace("<", "&lt;").replace(">", "&gt;")
    if any(char in text for char in "\\*[]_~`"):
        text = _SPECIAL.sub(lambda m: "\\" + m[0], text)
    if first and (m := _PREFIX.match(text)):
        i = m.end() - 1 if text[0].isdigit() else 0
        text = text[:i] + "\\" + text[i:]
    return text


def _fence(value: str, minimum: int) -> str:
    width = max((m.end() - m.start() for m in _TICKS.finditer(value)), default=0)
    return "`" * max(minimum, width + 1)


def code_block(value: str, language: str) -> str:
    fence = _fence(value, 3)
    return fence + language + "\n" + value + "\n" + fence


def _code(value: str) -> str:
    ticks = _fence(value, 1)
    pad = " " if value.startswith("`") or value.endswith("`") else ""
    return ticks + pad + value + pad + ticks


def _formulas(text: str) -> Iterator[tuple[int, int, str, bool]]:
    """Pair adjacent, unescaped delimiters. A pair of currency amounts is prose."""
    opening = ""
    left = 0
    for token in _DELIMS.finditer(text):
        i, j = token.span()
        back = i
        while back > 0 and text[back - 1] == "\\":
            back -= 1
        if (i - back) % 2:
            continue
        mark = token[0]
        if opening and mark == _CLOSE[opening]:
            begin = left + len(opening)
            if (i > begin and i - begin <= 32768
                    and not (mark == "$" and (text[i - 1].isspace() or text[j:j + 1].isdigit()))):
                value = text[begin:i].strip()
                if value:
                    yield left, j, value, opening in {r"\[", "$$"}
                    opening = ""
                    continue
        opening = mark if mark in _CLOSE and not (mark == "$" and text[j:j + 1].isspace()) else ""
        left = i


def standalone(text: str) -> bool:
    """Only a single visible, delimited formula qualifies as a structured block."""
    first = next(_formulas(text), None)
    if not first or first[:2] != (0, len(text)):
        return False
    value = first[2]
    return (not _UNSAFE.search(value) and not re.search(r"<[!/a-zA-Z]", value)
            and (len(value) == 1 and value.isalpha() or any(s in value for s in r"\=^_+*/−±<>")))


def _math(value: str, display: bool) -> str:
    if _UNSAFE.search(value) or re.search(r"<(?:[!/]|[a-zA-Z][\w:-]*(?:\s+[^<>]*|/?)>)", value):
        return _code(value)
    if display:
        return "$$\n" + value + "\n$$"
    return "$" + value + "$"


def _text(value: str, first: bool, last: bool) -> str:
    if "$" not in value and "\\" not in value:
        return _prose(value, first)
    result = []
    offset = 0
    for i, j, tex, display in _formulas(value):
        result.append(_prose(value[offset:i], first and not offset))
        result.append(_math(tex, display and first and last and i == 0 and j == len(value)))
        offset = j
    result.append(_prose(value[offset:], first and not offset))
    return "".join(result)


def inline(block: Block, layout: Layout, start: int, end: int, *, in_cell: bool = False) -> str:
    """Only slice the normalized and masked decision, even when a block is partial."""
    text = block.text
    first = not layout.level
    tags = layout.literals
    spans = block.literal_spans
    if not spans or len(tags) != len(spans):
        return _text(text[start:end], first, not in_cell)
    parts = []
    pos = start
    for (i, j), tag in zip(spans, tags):
        if i >= end:
            break
        if i < start or j > end or not tag:
            continue
        if pos < i:
            parts.append(_text(text[pos:i], first and pos == start, False))
        piece = text[i:j]
        if tag.kind == "code":
            parts.append(_code(piece))
        elif tag.formula and tag.source == piece:
            # If a mask or normalization changed the formula, do not replay it.
            parts.append(_math(tag.formula, tag.display and first and not in_cell and start == i and j == end))
        else:
            parts.append(_prose(piece, first and start == i))
        pos = j
    parts.append(_text(text[pos:end], first and pos == start, not in_cell))
    return "".join(parts)
