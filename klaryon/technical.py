"""Structural evidence for guides, code examples and definitions in technical prose."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
import re
from typing import TYPE_CHECKING

from .contacts import mask
from .types import ArticleMark, Block

if TYPE_CHECKING:
    from .quality import _Observed


_NUMBER = re.compile(r"[^\W\d_]{1,20}(?: [^\W\d_]{1,20})? \d{1,5}(?:[-.]\d{1,5}){0,3}")
_FILENAME = re.compile(
    r"(?:file(?: ?name)?|dosya(?: adı)?|fichier|archivo|datei): "
    r"(?:[\w-]{1,40}/){0,5}[\w-]{1,64}\.[a-z0-9]{1,12}", re.I,
)


_OTHER_PANEL = re.compile(
    r"(?:^|[\s_-])(?:ads?|adverts?|comments?|commentlist|discussion|replies|forum|feedback|"
    r"social|reviews?|sidebar|newsletter|signup|recommendations?|related|promo|sponsored|"
    r"reklam|yorumlar?|yanıtlar?|comentarios|commentaires|kommentare)(?:$|[\s_-])", re.I,
)


@dataclass(slots=True)
class SectionNote:
    """A self-linked note between two paragraphs belonging to the same section."""

    start: int
    depth: int
    target: str = ""
    linked: bool = False
    paragraphs: int = 0

    @staticmethod
    def unrelated(attrs: dict[str, str]) -> bool:
        return any(len(s) > 512 or _OTHER_PANEL.search(s)
                   for s in (attrs.get("id", ""), attrs.get("class", "")))

    def accept(self, tag: str, attrs: dict[str, str], parent: str, depth: int, index: int) -> bool:
        if (self.unrelated(attrs)
                or attrs.keys() & {"onclick", "tabindex", "inert", "aria-disabled", "role", "download"}):
            return False
        if depth == self.depth:
            if tag == "p" and self.linked and self.paragraphs < 6:
                self.paragraphs += 1
                return index == self.start + self.paragraphs
            if tag not in {"h2", "h3", "h4"} or index != self.start or self.linked:
                return False
            self.target = attrs.get("id", "")
            return True
        if tag == "a" and parent in {"h2", "h3", "h4"} and not self.linked and index == self.start:
            if "href" not in attrs and not self.target:
                self.target = attrs.get("id", "")
                return bool(self.target)
            self.linked = (0 < len(self.target) <= 160 and self.target.isprintable()
                           and not any(c.isspace() or c == "#" for c in self.target)
                           and attrs.get("href") == "#" + self.target and "rel" not in attrs)
            return self.linked
        if tag == "img":
            return self.linked and index == self.start and len(attrs.get("alt", "")) <= 12
        return tag in {"span", "em", "strong", "b", "i", "sup", "sub", "small"}

    def finish(self, blocks: list[Block]) -> None:
        if (not self.linked or self.paragraphs < 2 or len(blocks) != self.start + self.paragraphs + 1):
            return
        note = blocks[self.start]
        m = note.article
        if not m or note.kind != "heading" or note.link_ratio != 1 or m.box:
            return
        if any(b.kind != "paragraph" or b.link_ratio or b.region != "aside" for b in blocks[self.start + 1:]):
            return
        blocks[self.start] = replace(note, article=replace(m, box=("section_note", self.paragraphs + 1)))


@dataclass(slots=True)
class ExpandedGuide:
    """Record consecutive, explicitly open chapters with same-page section titles."""

    depth: int
    first: int
    ends: list[int] = field(default_factory=list)
    targets: set[str] = field(default_factory=set)
    summary: bool = False
    title: bool = False
    pending: bool = False

    def accept(self, tag: str, attrs: dict[str, str], parent: str, fragment: str,
               hidden: bool, blocked: bool) -> bool:
        if hidden:
            return True
        if (blocked or attrs.keys() & {"role", "tabindex", "inert", "aria-disabled"}
                or tag in {"article", "aside", "nav", "main", "header", "footer", "details",
                           "form", "button", "input", "textarea", "select", "dialog", "iframe", "menu"}):
            return False
        if self.pending:
            if (tag != "a" or parent not in {"h2", "h3", "h4"} or not fragment
                    or attrs.get("href") != "#" + fragment or fragment in self.targets
                    or len(self.targets) >= 96 or attrs.keys() - {"href", "class", "title", "onclick"}):
                return False
            self.targets.add(fragment)
            self.pending = False
            return True
        if "onclick" in attrs:
            return False
        if not self.summary:
            self.summary = tag == "summary" and parent == "details"
            return self.summary
        if not self.title:
            self.title = self.pending = tag == "h2" and parent == "summary"
            return self.title
        if tag in {"h3", "h4"}:
            self.pending = parent == "details"
            return self.pending
        return tag not in {"summary", "h1", "h2", "h5", "h6"} and parent != "summary"

    def close(self, blocks: list[Block]) -> bool:
        start = self.ends[-1] if self.ends else self.first
        if (not self.title or self.pending or not 2 <= len(blocks) - start <= 128
                or len(blocks) - self.first > 512 or len(self.ends) == 32
                or blocks[start].kind != "heading"):
            return False
        self.ends.append(len(blocks))
        self.title = self.summary = False
        return True

    def finish(self, blocks: list[Block]) -> None:
        if len(self.ends) < 3:
            return
        first = blocks[self.first]
        if first.article:
            mark = replace(first.article, expanded_sections=tuple(self.ends))
            blocks[self.first] = replace(first, article=mark)


@dataclass(slots=True)
class CodeListing:
    """Follow one closed figure. Discard its local target before emitting blocks."""

    depth: int
    start: int
    target: str
    filename: bool = False
    pre: bool = False
    code: bool = False
    caption: bool = False
    local: bool = False
    label: bool = False

    @classmethod
    def open(cls, attrs: dict[str, str], depth: int, start: int) -> CodeListing | None:
        ident = attrs.get("id", "")
        if (ident and len(ident) <= 256 and ident.isprintable() and not any(c in ident for c in " #")
                and {"listing", "code-listing", "code-example"}.intersection(attrs.get("class", "").split())
                and attrs.keys() <= {"id", "class", "lang", "dir"}):
            return cls(depth, start, "#" + ident)
        return None

    def accept(self, depth: int, parent: str, tag: str, attrs: dict[str, str]) -> bool:
        if tag == "a":
            if (parent != "figcaption" or depth != self.depth + 1 or self.local
                    or attrs != {"href": self.target}):
                return False
            self.local = True
            return True
        if attrs.keys() - {"id", "class", "lang", "dir"}:
            return False
        if depth == self.depth:
            if tag == "span" and not self.filename and not self.pre:
                self.filename = bool({"file-name", "filename"}.intersection(attrs.get("class", "").split()))
                return self.filename
            if tag == "pre" and not self.pre:
                self.pre = True
                return True
            if tag == "figcaption" and self.code and not self.caption:
                self.caption = True
                return True
            return False
        if parent == "pre":
            if tag != "code" or self.code:
                return False
            self.code = True
            return True
        return self.code and tag in {"span", "em", "strong", "b", "i", "code", "kbd", "samp"}

    def check_label(self, chunks: list[str], links: list[tuple[int, int]]) -> None:
        # A single numbered link must introduce the explanation.
        self.label = (self.local and links == [(0, 1)] and len(chunks) <= 128
                      and _NUMBER.fullmatch(chunks[0].strip()) is not None
                      and "".join(chunks[1:]).lstrip().startswith((":", "：")))

    def finish(self, blocks: list[Block], owner: ArticleMark) -> None:
        length = 3 if self.filename else 2
        if self.label and len(blocks) - self.start == length:
            note = blocks[-1]
            if note.article and note.article.hint == "article_caption" and blocks[-2].kind == "code":
                mark = replace(note.article, main=owner.main, code_listing=length)
                blocks[-1] = replace(note, article=mark)


@dataclass(slots=True)
class DefinitionGroup:
    """Recognize bounded, alternating pairs. Targets exist only until the list closes."""

    depth: int
    start: int
    glossary: bool
    items: int = 0
    targets: set[str] = field(default_factory=set)

    def accept(self, depth: int, parent: str, tag: str, attrs: dict[str, str], count: int) -> bool:
        if attrs.keys() - {"class", "lang", "dir", "id", "href", "title"}:
            return False
        if depth == self.depth:
            if count != self.start + self.items or self.items >= 24:
                return False
            if tag == ("dt" if self.items % 2 == 0 else "dd"):
                self.items += 1
                return True
            return False
        if tag == "a":
            href = attrs.get("href", "")
            if (len(href) > 512 or not href.isprintable() or " " in href
                    or any(c in href for c in (":", "\\", "//", "?", "@"))
                    or not href.partition("#")[2] or href.count("#") != 1):
                return False
            if self.items % 2:
                classes = set(attrs.get("class", "").split())
                marked = {"reference", "internal"} <= classes or bool({"xref", "cross-reference"} & classes)
                if (parent != "dt" or href in self.targets or self.items != 2 * len(self.targets) + 1
                        or not (self.glossary or marked)):
                    return False
                self.targets.add(href)
            return True
        return (tag in {"span", "code", "em", "i", "b", "strong", "kbd", "samp"}
                or (parent == "dd" and tag == "p"))

    def finish(self, blocks: list[Block]) -> None:
        count = len(self.targets)
        if 3 <= count <= 12 and count * 2 == self.items == len(blocks) - self.start:
            first = blocks[self.start]
            if first.article:
                mark = replace(first.article, definition_pairs=count)
                blocks[self.start] = replace(first, article=mark)


def _definitions(rows: list[_Observed], marks: list[ArticleMark], reviews: dict[int, str],
                 prompt: re.Pattern[str], start: int) -> range:
    owner = marks[start]
    stop = start + 2 * owner.definition_pairs
    region = rows[start].block.region
    if (not 3 <= owner.definition_pairs <= 12 or stop >= len(rows)
            or not (owner.scope or owner.main) or region not in {"main", "article"}):
        return range(0)
    unique = set()
    long_notes = 0
    for j in range(start, stop):
        row, mark = rows[j], marks[j]
        block = row.block
        if (j in reviews or mark.scope != owner.scope or mark.main != owner.main
                or mark.hint or mark.widget or mark.publication or mark.figure
                or block.region != region or row.masks or block.math_images
                # A term is a list item; its explanation may be a paragraph inside the definition.
                or block.kind not in ({"list"} if (j - start) % 2 == 0 else {"list", "paragraph"})
                or len(block.text) > 480 or prompt.search(block.text) or mask(block.text)[1]):
            return range(0)
        if (j - start) % 2 == 0:
            if (block.link_ratio != 1 or not 1 <= row.words <= 12 or len(block.text) > 96
                    or not any(c.isalpha() for c in block.text)
                    or set(row.flags) - {"link_heavy", "short", "no_terminal"}):
                return range(0)
        else:
            if (block.link_ratio >= 0.35 or row.words < 4 or len(block.text) < 28
                    or set(row.flags) - {"short"}):
                return range(0)
            long_notes += len(block.text) >= 64 and row.words >= 8
        unique.add(block.text.casefold())
    if len(unique) != stop - start or long_notes < 2:
        return range(0)
    return range(start, stop, 2)


def technical_notes(rows: list[_Observed], marks: list[ArticleMark], reviews: dict[int, str],
                    prompt: re.Pattern[str]) -> dict[int, str]:
    """Require distinct substantial paragraphs on either side in the same body."""
    supported = {}

    def context(edge: int, step: int, owner: ArticleMark, region: str) -> str:
        kinds = {"paragraph", "list", "code", "heading"} if owner.definition_pairs else {"paragraph", "list"}
        for n in range(1, 9 if owner.definition_pairs else 7):
            j = edge + n * step
            if not 0 <= j < len(rows) or j in reviews:
                break
            row, mark = rows[j], marks[j]
            if (mark.scope != owner.scope or mark.main != owner.main or row.block.region != region
                    or mark.hint or mark.widget or mark.publication or mark.figure or row.masks
                    or row.block.kind not in kinds or row.block.link_ratio >= 0.35
                    or set(row.flags) - {"short", "no_terminal"}):
                break
            if row.dense and row.block.kind == "paragraph":
                return row.block.text
        return ""

    for i, mark in enumerate(marks):
        if mark.definition_pairs:
            terms = _definitions(rows, marks, reviews, prompt, i)
            if terms:
                region = rows[i].block.region
                before = context(i, -1, mark, region)
                after = context(terms.stop - 1, 1, mark, region)
                if before and after and before != after:
                    supported.update(dict.fromkeys(terms, "definition_term"))
        if mark.code_listing not in {2, 3} or i + 1 < mark.code_listing:
            continue
        start = i + 1 - mark.code_listing
        note, code = rows[i], rows[i - 1]
        block = note.block
        if (reviews.get(i) != "article_caption" or block.region not in {"main", "article"}
                or not (mark.scope or mark.main) or block.kind != "paragraph"
                or not 0 < block.link_ratio < 0.35 or not 6 <= note.words <= 80
                or len(block.text) > 512 or prompt.search(block.text) or mask(block.text)[1]
                or code.block.kind != "code" or not code.words or code.block.link_ratio
                or any(j in reviews for j in range(start, i))):
            continue
        if any(marks[j].scope != mark.scope or marks[j].main != mark.main
               or marks[j].figure != mark.figure or rows[j].block.region != block.region
               or marks[j].widget or marks[j].publication or rows[j].masks or rows[j].block.math_images
               or set(rows[j].flags) - {"short", "no_terminal"} for j in range(start, i + 1)):
            continue
        if mark.code_listing == 3:
            name = rows[start].block
            if (name.kind != "paragraph" or name.link_ratio or name.literal_spans
                    or len(name.text) > 128 or not _FILENAME.fullmatch(name.text) or mask(name.text)[1]):
                continue
        before = context(start, -1, mark, block.region)
        after = context(i, 1, mark, block.region)
        if before and after and before != after:
            supported[i] = "code_caption"
            if mark.code_listing == 3:
                supported[start] = "code_filename"
    return supported
