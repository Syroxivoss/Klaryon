"""Keep a saved feed of independently signed stories from becoming one article."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import TYPE_CHECKING

from .article import paper_text
from .contacts import mask
from .editorial import opening_prompt

if TYPE_CHECKING:
    from .quality import Decision, _Observed

_SHARE = re.compile(
    r"(?:share (?:this|the) (?:article|story|post)|(?:bu )?(?:haberi|yazıyı) paylaş|"
    r"compartir (?:este artículo|esta historia)|partager cet article|diesen (?:artikel|beitrag) teilen)",
    re.I,
)
_STAMP = re.compile(r"\b(?:19|20)\d\d\b")
_RELATED = re.compile(
    r"(?:more (?:on|about|from)|related (?:articles|stories)|latest from|ilgili haberler|"
    r"más sobre|sur le même sujet|mehr zum thema)\b", re.I,
)


@dataclass(frozen=True, slots=True)
class _Story:
    title: str
    stamp: str
    opening: str
    summary: int | None
    first: int
    close: int
    end: int


def _clean(row: _Observed) -> bool:
    b, m = row.block, row.block.article
    return bool(m and b.region == "article" and not (
        b.literal_spans or b.notation or b.math_images or row.masks or m.interactive
        or m.publication or m.figure or m.widget or m.box
    ) and len(b.text) <= 360 and not mask(b.text)[1])


def _story(rows: list[_Observed], ds: list[Decision], run: range) -> _Story | None:
    if len(run) < 7:
        return None
    credits, stamps, headings, shares, prose = [], [], [], [], []
    for i in run:
        row, d = rows[i], ds[i]
        b, m = row.block, row.block.article
        if not m or d.action == "partial" or (d.action == "keep" and b.math_images):
            return None
        if m.hint == "article_title":
            if b.kind != "heading" or b.link_ratio or not _clean(row) or not 2 <= row.words <= 65:
                return None
            headings.append(i)
        elif m.hint == "article_metadata" and _clean(row) and b.kind == "paragraph":
            if (2 <= row.words <= 9 and (b.link_ratio >= 0.65 or re.match(
                    r"(?:by|written by|yazan|von|par|por)[: ]", b.text, re.I))
                    and not any(c.isdigit() for c in b.text)):
                credits.append(i)
            elif (not b.link_ratio and 2 <= row.words <= 14 and _STAMP.search(b.text)
                  and len(re.findall(r"\d+", b.text)) >= 2):
                stamps.append(i)
        elif (not b.link_ratio and not d.kept_text and b.kind == "paragraph" and not b.literal_spans
              and (m.widget and m.widget[0] == "share_bar" or "interface" in row.flags)
              and _SHARE.fullmatch(b.text)):
            shares.append(i)
        elif (b.kind == "paragraph" and b.region == "article" and d.reasons == ("prose",)
              and d.action == "keep" and not row.flags and row.dense and row.words >= 15):
            prose.append(i)
    if (not 1 <= len(headings) <= 2 or len(credits) != 1 or len(stamps) != 1 or len(shares) != 2
            or len(prose) < 3 or sum(rows[i].words for i in prose) < 80):
        return None
    first, close = shares
    if (max(headings[-1], credits[0], stamps[0], first) >= prose[0] or prose[0] - run.start > 16
            or close <= prose[-1] or run.stop - close > 9 or rows[first].block.text != rows[close].block.text
            or any(ds[j].kept_text for j in range(run.start, min(headings[0], first)))):
        return None
    for j in range(close + 1, run.stop):
        tail = rows[j].block
        if not ds[j].kept_text:
            # A short correction may have fallen outside the selected body.
            if (tail.link_ratio < 0.65 and
                    (rows[j].dense or rows[j].words > 8 or "no_terminal" not in rows[j].flags
                     or tail.kind in {"code", "quote", "table"})):
                return None
            continue
        if (not _clean(rows[j]) or rows[j].words > 12 or tail.kind not in {"heading", "paragraph"}
                or tail.link_ratio or not (
                    (_RELATED.match(tail.text) and j + 1 < run.stop
                     and rows[j + 1].block.link_ratio >= 0.9 and not ds[j + 1].kept_text)
                    or (tail.text.casefold() in {"most recent post", "latest post", "previous post", "next post"}
                        and j > close + 1 and rows[j - 1].block.link_ratio >= 0.9)
                )):
            return None
    summary = headings[1] if len(headings) == 2 and headings[1] == headings[0] + 1 else None
    return _Story(rows[headings[0]].block.text.casefold(), rows[stamps[0]].block.text,
                  rows[prose[0]].block.text.casefold(), summary, run.start, close, run.stop)


def story_feed(rows: list[_Observed], ds: list[Decision], span: tuple[int, int],
               blocked: set[int]) -> tuple[dict[int, str], int | None]:
    """Require a consecutive series of distinct, complete articles with their own headers and footers."""
    first, last = span
    left, right = rows[first].block.article, rows[last].block.article
    if not left or not right or not left.scope or not right.scope or left.scope == right.scope:
        return {}, None
    while first and (m := rows[first - 1].block.article) and m.scope == left.scope:
        first -= 1
    while last + 1 < len(rows) and (m := rows[last + 1].block.article) and m.scope == right.scope:
        last += 1
    if any(d.kept_text for i, d in enumerate(ds) if i < first or i > last):
        return {}, None
    stories = []
    scopes = set()
    i = first
    while i <= last:
        m = rows[i].block.article
        if not m or not m.scope or m.scope in scopes or len(stories) >= 32:
            return {}, None
        scopes.add(m.scope)
        j = i + 1
        while j <= last and (next_mark := rows[j].block.article) and next_mark.scope == m.scope:
            j += 1
        if not (item := _story(rows, ds, range(i, j))):
            return {}, None
        stories.append(item)
        i = j
    if (len({s.title for s in stories}) != len(stories) or len({s.stamp for s in stories}) < 2
            or len({s.opening for s in stories}) != len(stories)):
        return {}, None

    primary = stories[0]
    moves = {}
    for i in range(primary.close + 1, primary.end):
        if not ds[i].kept_text:
            continue
        if i in blocked or not _RELATED.match(rows[i].block.text):
            return {}, None
        moves[i] = "related_links"
    for story in stories[1:]:
        for i in range(story.first, story.end):
            if ds[i].action == "keep":
                moves[i] = "other_article" if i < story.close else "article_footer"
    k = primary.summary
    if k is not None:
        row, d = rows[k], ds[k]
        text = row.block.text
        if (d.reasons not in {("detached_from_body",), ("article_title",)} or d.action != "review"
                or row.flags or not 10 <= row.words <= 65 or opening_prompt(text)
                or not paper_text(text, heading=False) or text.endswith(("...", "…")) or "://" in text
                or any(text.casefold() in ds[i].block.text.casefold()
                       for i in range(primary.first, primary.end) if i != k)):
            k = None
    return moves, k
