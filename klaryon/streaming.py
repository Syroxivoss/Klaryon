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

Marko servers stream async fragments the same way under other names: a
placeholder element ``<span id="appph15">`` holds a loading skeleton, and the
finished markup arrives later in ``<div id="app15" style="display:none">``.
An inline loader that looks both ids up, ``getElementById("appph"+d)``, moves
the fragment into place. Fragments are moved only on a page that carries
this loader and only into a placeholder of the same name and number.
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


_LOADER = re.compile(r"""getElementById\(\s*["']([A-Za-z_$][\w$]{0,30})ph["']\s*\+""")
_TAG_NAME = re.compile(r"<(/?)([a-z][\w-]*)\b[^<>]*?(/?)>", re.I)


def _element_end(html: str, name: str, pos: int) -> int | None:
    depth = 1
    for m in _TAG_NAME.finditer(html, pos):
        if m.group(2).lower() != name or m.group(3):
            continue
        depth += -1 if m.group(1) else 1
        if depth == 0:
            return m.end()
    return None


def reveal_fragments(html: str) -> str:
    """Return markup with each streamed async fragment moved into its placeholder."""
    loader = _LOADER.search(html)
    if loader is None:
        return html
    prefix = re.escape(loader.group(1))
    holder = re.compile(r"<([a-z][\w-]*)\b[^<>]*\bid=[\"']?" + prefix + r"ph(\d{1,5})\b[^<>]*>", re.I)
    wanted = {m.group(2) for m in holder.finditer(html)}
    fragment = re.compile(r"<div\s+id=[\"']?" + prefix + r"(\d{1,5})[\"']?\s+style=[\"']?\s*display\s*:\s*none\s*;?\s*[\"']?\s*>", re.I)
    fragments: dict[str, str] = {}
    kept, at = [], 0
    for m in fragment.finditer(html):
        if m.start() < at or m.group(1) not in wanted or m.group(1) in fragments:
            continue
        close = _closing_div(html, m.end())
        if close is None:
            continue
        fragments[m.group(1)] = html[m.end():close[0]]
        kept.append(html[at:m.start()])
        at = close[1]
    if not fragments:
        return html
    kept.append(html[at:])
    budget = [_LIMIT]

    def fill(text: str) -> str:
        out, at = [], 0
        for m in holder.finditer(text):
            key = m.group(2)
            if m.start() < at or key not in fragments or budget[0] <= 0:
                continue
            end = _element_end(text, m.group(1).lower(), m.end())
            if end is None:
                continue
            budget[0] -= 1
            out.append(text[at:m.start()])
            # A fragment can hold placeholders of later fragments.
            out.append(fill(fragments.pop(key)))
            at = end
        out.append(text[at:])
        return "".join(out)

    html = fill("".join(kept))
    # A fragment whose placeholder was not reached stays hidden where the page ends.
    return html + "".join(f'<div style="display:none">{rest}</div>' for rest in fragments.values())
