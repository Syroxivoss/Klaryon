"""Place streamed server-rendered segments where a browser would show them.

Streaming React servers first send a placeholder boundary for content that is
not ready, for example ``<!--$?--><template id="B:0"></template>…<!--/$-->``.
The finished markup follows later inside ``<div hidden id="S:0">`` and an
inline script moves it into the boundary. Klaryon never runs scripts, so the
segment would stay hidden. This module performs the same move on the markup.

A segment is moved only when a matching placeholder appears earlier in the
document: a boundary template ``B:`` or a postponed placeholder ``P:``, which
the segment replaces outright. The fallback between the placeholder and the end of its boundary,
usually a loading skeleton, is discarded as the browser would. Anything that
does not match this structure is left unchanged and stays hidden.
"""
import re

_SEGMENT = re.compile(
    r'<div\s+(?:hidden(?:=(?:""|"hidden"))?\s+id="S:([0-9a-z]{1,8})"'
    r'|id="S:([0-9a-z]{1,8})"\s+hidden(?:=(?:""|"hidden"))?)\s*>',
    re.I,
)
_DIV = re.compile(r"<(/?)div\b[^>]*>", re.I)
_MARK = re.compile(r"<!--(/?)\$[?!]?-->")
_OPEN = re.compile(r"<!--\$\?-->\s*$")
# Bound the number of moves for adversarial or very fragmented pages.
_LIMIT = 256


def reveal_segments(html: str) -> str:
    """Return markup with each matched streaming segment moved into place."""
    if 'id="S:' not in html or ('id="B:' not in html and 'id="P:' not in html):
        return html
    for _ in range(_LIMIT):
        for m in _SEGMENT.finditer(html):
            key = m.group(1) or m.group(2)
            close = _closing_div(html, m.end())
            spot = _boundary(html, key, m.start())
            if close is None or spot is None:
                continue
            start, stop = spot
            html = html[:start] + html[m.end():close[0]] + html[stop:m.start()] + html[close[1]:]
            break
        else:
            return html
    return html


def _closing_div(html: str, pos: int) -> tuple[int, int] | None:
    depth = 1
    for m in _DIV.finditer(html, pos):
        depth += -1 if m.group(1) else 1
        if depth == 0:
            return m.start(), m.end()
    return None


def _boundary(html: str, key: str, limit: int) -> tuple[int, int] | None:
    """Return the span the segment replaces, which must end before the segment."""
    m = re.compile(r'<template\s+id="B:' + key + r'"\s*>\s*</template>', re.I).search(html, 0, limit)
    if m is None:
        # A postponed segment replaces its own placeholder template outright.
        p = re.compile(r'<template\s+id="P:' + key + r'"\s*>\s*</template>', re.I).search(html, 0, limit)
        return None if p is None else (p.start(), p.end())
    opening = _OPEN.search(html, max(0, m.start() - 64), m.start())
    if opening is None:
        return m.start(), m.end()
    depth = 1
    for mark in _MARK.finditer(html, m.end(), limit):
        depth += -1 if mark.group(1) else 1
        if depth == 0:
            return opening.start(), mark.end()
    return None
