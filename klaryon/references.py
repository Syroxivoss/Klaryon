"""Recognize annotated groups of references that conclude a web article."""

from __future__ import annotations

from dataclasses import replace
import re
from typing import TYPE_CHECKING

from .article import InlineLinks, paper_text, reading_target
from .boundaries import _ordinary, _owner
from .contacts import mask
from .editorial import opening_prompt
from .types import Block

if TYPE_CHECKING:
    from .quality import _Observed


_WORD = re.compile(r"[^\W\d_]+")
_REFERENCE_LABEL = re.compile(
    r"\b(?:resources|references|sources|bibliography|kaynaklar[ıi]?|kaynakça|referanslar|"
    r"fuentes|recursos|referencias|bibliograf[ií]a|ressources|références|quellen|literatur)\b", re.I,
)
_REFERENCE_OFFER = re.compile(
    r"[$€£₺]|\b(?:price|save|sale|deals?|catalog(?:ue)?|store|shopping|exclusive|"
    r"recommended|related|popular|trending|dealers?|cart|promo\w*|satış|fiyat\w*|önerilen|comprar|ofertas?)\b",
    re.I,
)


class ReadingSection:
    """Validate linked reading groups at the end of one article container.

    The heading can introduce a row of document titles, then captions with
    their own lists. Keep targets local until the container closes.
    """

    def __init__(self, start: int, depth: int) -> None:
        self.start = start
        self.depth = depth
        self.targets: set[str] = set()
        self.documents: list[str] = []
        self.linked = False
        self.caption = False
        self.groups = self.items = self.explained = self.checked = 0

    def accept(self, depth: int, parent: str, tag: str, attrs: dict[str, str]) -> bool:
        level = depth - self.depth
        if tag == "a":
            target = reading_target(attrs)
            if not target or target in self.targets:
                return False
            if not self.groups and not self.caption:
                fmt = target.rsplit(".", 1)[-1].lower()
                if not level or fmt not in {"pdf", "epub", "odt", "docx"} or len(self.documents) >= 8:
                    return False
                self.documents.append(fmt)
            elif not self.items or self.linked or level != 2 or parent != "li":
                return False
            self.linked = True
            self.targets.add(target)
            return True
        if attrs.keys() - {"class", "id", "lang", "dir"} and not (
            tag == "p" and attrs.keys() <= {"class", "id", "lang", "dir", "style"}
        ):
            return False
        if level == 0:
            if tag == "p":
                return not self.caption and not self.items
            if tag in {"ul", "ol"} and self.caption and self.groups < 4:
                self.groups += 1
                self.caption = False
                return True
            return False
        if tag == "li" and level == 1 and parent in {"ul", "ol"} and self.items < 16:
            self.items += 1
            return True
        return tag in {"em", "i", "b", "strong", "span", "br", "sup", "sub"}

    def check(self, block: Block, links: InlineLinks, chunks: list[str], listing: int) -> bool:
        if len(chunks) > 96 or len(block.text) > 1200:
            return False
        linked, self.linked = self.linked, False
        if block.kind == "paragraph" and not linked:
            self.caption = block.text.endswith((":", "：")) and not block.link_ratio
            return self.caption
        if not linked or not links.spans or len(links.spans) != len(links.targets):
            return False
        if block.kind == "list":
            if not listing or len(links.spans) != 1:
                return False
            a, b = links.spans[0]
            outside = len(_WORD.findall("".join(chunks[:a]) + " " + "".join(chunks[b:])))
            self.checked += 1
            self.explained += outside >= 12
            return len(_WORD.findall("".join(chunks[a:b]))) >= 2 and outside >= 2
        if (block.kind != "paragraph" or self.groups or len(self.documents) < 2
                or len(self.documents) != len(links.spans) or "".join(chunks[:links.spans[0][0]]).strip()):
            return False
        end = len(chunks)
        for (a, b), fmt in zip(reversed(links.spans), reversed(self.documents), strict=True):
            if ("".join(chunks[b:end]).strip().lower() != f"({fmt})"
                    or len(_WORD.findall("".join(chunks[a:b]))) < 2):
                return False
            end = a
        return True

    def close_list(self) -> bool:
        complete = self.items >= 2 and self.items == self.checked and self.explained > 0
        self.items = self.checked = self.explained = 0
        return complete

    def finish(self, blocks: list[Block]) -> None:
        b = blocks[self.start]
        if (self.groups >= 2 and not self.items and not self.caption and not self.linked
                and b.article and b.article.outline):
            # Freeze the length here. A sibling container may share the same article.
            reading = b.article.outline[0], len(blocks) - self.start - 1, 0
            blocks[self.start] = replace(b, article=replace(b.article, reading=reading))


def closing_references(rows: list[_Observed], span: tuple[int, int], blocked: set[int],
                       seen: set[tuple[str, str]]) -> range:
    """Connect a complete, annotated bibliography to two preceding paragraphs."""
    first, title = span
    heading = rows[title]
    h = heading.block
    mark = h.article
    owner = _owner(heading)
    if (title < first + 2 or not owner or not mark or not mark.reading or not mark.outline
            or not mark.reading[1] or mark.reading[2] or mark.outline[0] != mark.reading[0]
            or h.kind != "heading" or h.link_ratio or not _ordinary(heading) or title in blocked
            or not 2 <= heading.words <= 14 or heading.masks or mask(h.text)[1] or opening_prompt(h.text)
            or not paper_text(h.text, heading=True) or _REFERENCE_OFFER.search(h.text)):
        return range(0)
    for j in (title - 2, title - 1):
        row = rows[j]
        b = row.block
        if (j in blocked or not row.dense or row.flags or not _ordinary(row) or _owner(row) != owner
                or not b.article or b.article.paragraph_parent != mark.outline[0] or b.kind != "paragraph"):
            return range(0)
    start = title + 1
    group = items = long_items = complete = words = 0
    seen_text = set()
    topic: set[str] | None = None
    named = False
    end = start + mark.reading[1]
    if not 1 <= mark.reading[1] <= 69 or end > len(rows):
        return range(0)
    for i in range(start, end):
        row = rows[i]
        b, m, text = row.block, row.block.article, row.block.text
        if (_owner(row) != owner or i in blocked or not m or m.hint or m.interactive or m.box or m.figure
                or m.widget or m.publication or m.component or b.notation or b.literal_spans or b.math_images
                or row.masks or mask(text)[1] or opening_prompt(text) or _REFERENCE_OFFER.search(text)
                or (b.kind, text) in seen or text.casefold() in seen_text
                or set(row.flags) - {"short", "link_heavy", "no_terminal"}):
            return range(0)
        seen_text.add(text.casefold())
        # A single separator inside a dated citation may divide the title and venue.
        citation = (text.count("|") == 1 and re.search(r"\((?:18|19|20)[0-9]{2}\)", text)
                    and row.words >= 20 and b.kind == "list" and text.endswith("."))
        if not paper_text(text.replace("|", " ") if citation else text, heading=False):
            return range(0)
        if b.kind == "paragraph" and not b.link_ratio:
            if (not text.endswith((":", "：")) or not 3 <= row.words <= 24
                    or (group and (items < 2 or not long_items))):
                return range(0)
            named |= bool(_REFERENCE_LABEL.search(text))
            terms = {w.casefold() for w in re.findall(r"[^\W\d_]{4,}", text)
                     if not _REFERENCE_LABEL.fullmatch(w)}
            topic = terms if topic is None else topic & terms
            group += 1
            items = long_items = 0
        elif b.kind == "list" and group and 0 < b.link_ratio < 0.85 and 4 <= row.words <= 120:
            items += 1
            words += row.words
            if "no_terminal" not in row.flags:
                complete += 1
                long_items += row.words >= 20 and b.link_ratio < 0.5
        elif not (i == start and b.kind == "paragraph" and b.link_ratio and row.words <= 100):
            return range(0)
    if (group < 2 or items < 2 or not long_items or not named or not topic or len(topic) < 2
            or words < 90 or complete < 4):
        return range(0)
    context = " ".join(rows[j].block.text[:1024] for j in range(title - 2, title + 1))
    if not topic.intersection(re.findall(r"[^\W\d_]{4,}", context.casefold())):
        return range(0)
    return range(start, end)
