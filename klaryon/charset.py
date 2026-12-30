"""Conservative repair of UTF-8 decoded as a Western single-byte encoding."""
from __future__ import annotations

import re


# Some archives use Latin-1 control code points for Windows-1252's undefined
# bytes. Keep those bytes intact while reversing the printable replacements.
_EXTRA = "".join(bytes([n]).decode("cp1252", "ignore") for n in range(128, 160))
_REVERSE = str.maketrans({c: c.encode("cp1252")[0] for c in _EXTRA})
_CONT = rf"[\x80-\xbf{_EXTRA}]"
_SEQUENCE = re.compile(rf"(?:[ÂÃÄÅ]{_CONT}|[âï]{_CONT}{_CONT}|ð{_CONT}{_CONT}{_CONT})")


def _reverse(match: re.Match[str]) -> str:
    raw = match[0]
    try:
        candidate = raw.translate(_REVERSE).encode("latin-1").decode("utf-8")
    except UnicodeError:
        return raw
    if candidate == "\ufffd":
        return raw
    return candidate if candidate.isprintable() or candidate == "\xa0" else raw


class Confirmed(Exception):
    """Request a fresh parse after repeated independent visible evidence."""


class Repair:
    def __init__(self, *, confirmed: bool = False) -> None:
        self.confirmed = confirmed
        self.hits = 0
        self.seen: set[str] = set()

    def process(self, text: str) -> str:
        # Do not touch apparent TeX or escaped literal examples.
        if "$" in text or "\\" in text:
            return text
        if self.confirmed:
            return _SEQUENCE.sub(_reverse, text)
        for match in _SEQUENCE.finditer(text):
            value = _reverse(match)
            if value != match[0]:
                self.seen.add(value)
                self.hits += 1
                if self.hits >= 3 and len(self.seen) > 1:
                    raise Confirmed
        return text
