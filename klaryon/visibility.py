"""Decide a small set of explicit inline CSS declarations without rendering."""

from collections.abc import Iterator
import re

_GLOBAL = {"inherit", "initial", "revert", "revert-layer", "unset"}
_DISPLAY = {
    "none", "contents", "inline", "block", "inline-block", "flow-root", "list-item",
    "table", "inline-table", "table-row", "table-cell", "table-caption", "table-row-group",
    "table-header-group", "table-footer-group", "table-column-group", "table-column",
    "grid", "inline-grid", "flex", "inline-flex", "-webkit-box", "-webkit-inline-box",
    "ruby", "ruby-base", "ruby-text", "ruby-base-container", "ruby-text-container",
} | {outer + " " + inner for outer in ("block", "inline")
     for inner in ("flow", "flow-root", "flex", "grid", "table")}
_VALID = {
    "display": _DISPLAY,
    "content-visibility": {"auto", "hidden", "visible"},
    "visibility": {"hidden", "collapse", "visible"},
}
_SPECIAL = re.compile(r"""["'\\(){}\[\]]|/\*""")
_CLOSE = {"(": ord(")"), "{": ord("}"), "[": ord("]")}


def _declarations(style: str) -> Iterator[str]:
    """Only separate at top level. Ignore declarations with complex values."""
    if len(style) <= 8192 and not _SPECIAL.search(style):
        yield from style.split(";")
        return
    quote = ""
    stack = bytearray()
    start = i = 0
    valid = True
    parts = []
    while i < len(style):
        c = style[i]
        if c == "\\":
            valid = False
            i += 2
            continue
        if quote:
            if c == quote or c in "\n\r\f":
                quote = ""
        elif c in "'\"":
            quote = c
            valid = False
        elif c == "/" and style.startswith("/*", i):
            if valid and (part := style[start:i].strip()):
                parts.append(part)
                # Name, colon, up to two value keywords, ! and important.
                valid = len(parts) <= 6
            end = style.find("*/", i + 2)
            i = len(style) if end < 0 else end + 2
            start = i
            continue
        elif c in _CLOSE:
            valid = False
            stack.append(_CLOSE[c])
        elif stack:
            if ord(c) == stack[-1]:
                stack.pop()
        elif c == ";":
            if valid:
                yield " ".join([*parts, style[start:i]])
            parts.clear()
            start = i + 1
            valid = True
        i += 1
    if valid:
        yield " ".join([*parts, style[start:]])


def inline_hiding(style: str) -> tuple[bool, bool | None]:
    """Return subtree suppression and the inherited visibility override, if any."""
    style = style.lower()
    if "display" not in style and "visibility" not in style and "all" not in style:
        return False, None

    winners = {}
    important = set()
    for item in _declarations(style):
        name, colon, raw = item.partition(":")
        name = name.strip()
        if not colon or (name not in _VALID and name != "all"):
            continue
        raw, bang, priority = raw.partition("!")
        if bang and priority.strip() != "important":
            continue
        value = " ".join(raw.split(None, 2))
        if value not in _GLOBAL and value not in _VALID.get(name, ()):
            continue
        for key in _VALID if name == "all" else (name,):
            if bang:
                important.add(key)
            if bang or key not in important:
                winners[key] = value

    suppressed = winners.get("display") == "none" or winners.get("content-visibility") == "hidden"
    visibility = winners.get("visibility")
    if visibility in {"visible", "initial"}:
        return suppressed, False
    if visibility in {"hidden", "collapse"}:
        return suppressed, True
    return suppressed, None
