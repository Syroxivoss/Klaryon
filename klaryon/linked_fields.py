"""Recognize small labelled lists that belong to a sequence of numbered sections."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
import re
from typing import TYPE_CHECKING

from .article import _LINK_PROMPT
from .enumeration import _CALL, _LINKS, _NUMBER, _area, _plain, _safe_label
from .types import Block

if TYPE_CHECKING:
    from .quality import Decision, _Observed


_NEWS = re.compile(
    r"\b(?:related|recommended (?:reading|news)|you may also|more (?:on|from)|latest|breaking|"
    r"next (?:story|article)|other (?:news|stories)|sponsored|partner|advert|deal|sale|price|"
    r"ilgili|benzer|son dakika|diğer haberler|önerilen (?:haber|yazı)\w*|ilginizi çekebilir|"
    r"ayrıca oku\w*|reklam|sponsor\w*|fırsat\w*|indirim\w*|fiyat\w*)\b|[$€£₺]", re.I,
)
_WORD = re.compile(r"[^\W\d_]{4,}")
_INLINE = {"span", "b", "strong", "i", "em"}
_HEADINGS = {"h2", "h3", "h4", "h5", "h6"}


@dataclass(slots=True)
class HeadingList:
    """Accept a closed flat list. Every item is one heading containing a single link."""

    start: int
    depth: int
    items: int = 0
    titles: int = 0
    links: int = 0

    def accept(self, depth: int, parent: str, tag: str, fields: dict[str, str], size: int) -> bool:
        if fields.keys() & {"role", "onclick", "tabindex", "aria-disabled", "inert", "disabled"}:
            return False
        if depth == self.depth:
            if not (tag == "li" and self.items == self.links == size - self.start and self.items < 6):
                return False
            self.items += 1
            return True
        if depth == self.depth + 1:
            if tag not in _HEADINGS or parent != "li" or self.titles + 1 != self.items:
                return False
            self.titles += 1
            return True
        if depth == self.depth + 2:
            if (tag != "a" or parent not in _HEADINGS or self.links + 1 != self.titles
                    or not fields.get("href", "").strip() or "download" in fields
                    or set(fields.get("rel", "").lower().split()) - {"noopener", "noreferrer"}):
                return False
            self.links += 1
            return True
        return tag in _INLINE and depth <= self.depth + 6

    def finish(self, blocks: list[Block]) -> None:
        if not 2 <= self.items == self.links == len(blocks) - self.start:
            return
        label = blocks[self.start - 1]
        if label.article and all(b.kind == "heading" and b.link_ratio == 1 for b in blocks[self.start:]):
            blocks[self.start - 1] = replace(label, article=replace(label.article, value_links=self.items))


@dataclass(frozen=True, slots=True)
class _Field:
    number: int
    title: int
    label: int
    end: int
    match: bool


def _field(rows: list[_Observed], ds: list[Decision], blocked: set[int], label: int) -> _Field | None:
    row = rows[label]
    mark = row.block.article
    if (not mark or not mark.outline or not 2 <= mark.value_links <= 6
            or not 1 <= row.words <= 7 or not _safe_label(row)
            or (ds[label].action != "keep" and ds[label].reasons != ("block_copy",))):
        return None
    end = label + 1 + mark.value_links
    if end > len(rows):
        return None
    title = label - 1
    prose = False
    while title >= 0 and label - title <= 16 and rows[title].block.kind in {"paragraph", "list"}:
        desc = rows[title]
        if ds[title].action != "keep" or desc.block.link_ratio >= 0.25:
            return None
        prose |= desc.block.kind == "paragraph" and desc.dense and not desc.flags
        title -= 1
    if not prose or title < 0 or ds[title].action != "keep" or not _safe_label(rows[title]):
        return None
    heading = rows[title].block
    parent, level = mark.outline
    if (heading.kind != "heading" or not heading.article or not heading.article.outline
            or heading.article.outline[0] != parent or not 0 < heading.article.outline[1] < level
            or not (number := _NUMBER.fullmatch(heading.text))):
        return None
    for j in range(title, end):
        part = rows[j]
        text = part.block.text
        if (j in blocked or _area(part) != _area(row) or not _plain(part)
                or _LINK_PROMPT.search(text) or _CALL.search(text) or _NEWS.search(text)):
            return None
        if j > label and (part.block.kind != "heading" or part.block.link_ratio != 1
                          or ds[j].reasons != ("linked_structure",) or set(part.flags) - _LINKS
                          or len(text) > 110 or not 1 <= part.words <= 14):
            return None
    names = {rows[j].block.text.casefold() for j in range(label + 1, end)}
    if len(names) != mark.value_links:
        return None
    echo = set(_WORD.findall(number[2].casefold())).intersection(_WORD.findall(" ".join(names)))
    return _Field(int(number[1]), title, label, end, bool(echo))


def linked_fields(rows: list[_Observed], ds: list[Decision], blocked: set[int],
                  labels: list[int], span: tuple[int, int]) -> list[int]:
    """Require independent descriptions and distinct related values across a numbered series."""
    groups = defaultdict(list)
    for i in labels:
        if part := _field(rows, ds, blocked, i):
            b = rows[i].block
            groups[(_area(rows[i]), b.article.outline, b.text.casefold().rstrip(":："))].append(part)
    found = []
    for group in groups.values():
        if (len(group) < 3 or not any(span[0] <= part.title + 1 <= span[1] for part in group)
                or not any(ds[part.label].action == "keep" for part in group)
                or sum(part.match for part in group) * 3 < len(group) * 2
                or any(not 1 <= b.number - a.number <= 2 for a, b in zip(group, group[1:]))):
            continue
        descriptions = {rows[p.title + 1].block.text.casefold() for p in group}
        links = [rows[i].block.text.casefold() for p in group for i in range(p.label + 1, p.end)]
        if len(descriptions) != len(group) or len(set(links)) != len(links):
            continue
        for part in group:
            found.extend(i for i in range(part.label, part.end) if ds[i].action != "keep")
    return found
