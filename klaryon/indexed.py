"""Read the expanded entries of an article that also contains a compact index."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field, replace
import re
from typing import TYPE_CHECKING

from .article import link_target, paper_text
from .contacts import mask
from .editorial import opening_prompt
from .types import Block

if TYPE_CHECKING:
    from .quality import _Observed


@dataclass(frozen=True, slots=True)
class Entry:
    index: int
    title: int
    label: int | None
    paragraphs: tuple[int, ...]


def _usable(row: _Observed) -> bool:
    b = row.block
    m = b.article
    return bool(m and not (m.hint or m.publication or m.figure or m.interactive
                           or m.widget or m.box or row.masks or b.literal_spans
                           or b.notation or b.math_images))


def _entry(rows: list[_Observed], index: int, title: int, blocked: set[int]) -> Entry | None:
    def section(start: int) -> range:
        mark = rows[start].block.article
        end = start + 1
        while end < len(rows) and end - start <= 8:
            b = rows[end].block
            if (not mark or not b.article or mark.scope != b.article.scope
                    or b.region != "article" or b.kind == "heading"):
                break
            end += 1
        return range(start + 1, end)

    brief = section(index)
    detail = section(title)
    if (len(brief) > 7 or len(detail) > 7 or any(rows[i].dense for i in brief)
            or not detail or index + len(brief) >= title):
        return None
    paragraphs = tuple(
        i for i in detail if i not in blocked and rows[i].dense and _usable(rows[i])
        and rows[i].block.kind == "paragraph" and rows[i].block.link_ratio < 0.25
        and not set(rows[i].flags) - {"no_terminal"}
    )
    if not paragraphs or len(paragraphs) > 3 or len(rows[paragraphs[0]].block.text) < 140:
        return None
    lead = rows[paragraphs[0]]
    if lead.words < 18 or lead.block.text.endswith(("...", "…")):
        return None

    # A qualifier must occur under the same title in both views. The two
    # layouts may use different tags and put links between it and the title.
    def qualifier(i: int) -> bool:
        r = rows[i]
        b = r.block
        return (i not in blocked and _usable(r) and b.kind in {"list", "paragraph"}
                and not b.link_ratio and not set(r.flags) - {"short", "no_terminal"}
                and 1 <= r.words <= 10 and 3 <= len(b.text) <= 80 and any(c.isalpha() for c in b.text)
                and not any(c in b.text for c in "$€£₺%@") and not mask(b.text)[1]
                and all(paper_text(part.strip(), heading=True) for part in b.text.split("|")))

    known = {rows[i].block.text for i in brief if qualifier(i)}
    labels = [i for i in detail if i < paragraphs[0] and qualifier(i) and rows[i].block.text in known]
    return Entry(index, title, labels[0] if len(labels) == 1 else None, paragraphs)


def indexed_entries(rows: list[_Observed], blocked: set[int]) -> tuple[list[Entry], dict[int, str]]:
    """Require the same distinct titles and link destinations, in the same order."""
    # Six pairs of titles and at least one description per pair.
    if len(rows) < 18:
        return [], {}
    matches = defaultdict(list)
    for i, row in enumerate(rows):
        b = row.block
        m = b.article
        if not m or not m.section_link or not m.scope or i in blocked:
            continue
        _, level, target = m.section_link
        if (target and b.region == "article" and b.kind == "heading" and b.link_ratio == 1
                and _usable(row) and 1 <= row.words <= 18
                and paper_text(b.text, heading=True) and not mask(b.text)[1]
                and not set(row.flags) - {"short", "no_terminal", "link_heavy"}):
            matches[m.main, level, target, b.text].append(i)
    if len(matches) < 6:
        return [], {}
    entries: list[Entry] = []
    for pair in matches.values():
        if len(pair) != 2:
            continue
        first, second = pair
        a, b = rows[first].block.article, rows[second].block.article
        if not a or not b or a.scope == b.scope:
            continue
        if entry := _entry(rows, first, second, blocked):
            entries.append(entry)
    if len(entries) < 6 or entries[-1].index >= entries[0].title:
        return [], {}
    if any(left.title >= right.title or right.title - left.title > 10
           or right.index - left.index > 10 for left, right in zip(entries, entries[1:])):
        return [], {}
    groups = set()
    scopes = set()
    targets = set()
    titles = set()
    descriptions = set()
    for entry in entries:
        for i in (entry.index, entry.title):
            m = rows[i].block.article
            if not m or not m.section_link:
                return [], {}
            groups.add((m.main, m.section_link[1]))
            scopes.add(m.scope)
            targets.add(m.section_link[2])
        titles.add(rows[entry.title].block.text.casefold())
        descriptions.add(rows[entry.paragraphs[0]].block.text.casefold())
    if not (len(groups) == 1 and len(scopes) == 2 * len(entries)
            and len(targets) == len(titles) == len(descriptions) == len(entries)):
        return [], {}

    support = {i: "indexed_entry" for entry in entries for i in entry.paragraphs}
    start = entries[0].index
    intro = []
    for i in range(start - 1, max(-1, start - 5), -1):
        row = rows[i]
        b = row.block
        if (i in blocked or not _usable(row) or row.flags or b.link_ratio >= 0.25
                or b.region not in {"main", "body"} or b.kind != "paragraph"):
            break
        intro.append(i)
    if len(intro) >= 2 and any(rows[i].dense for i in intro) and any(
        rows[i].block.article and rows[i].block.article.hint == "article_title"
        for i in range(max(0, start - 12), intro[-1])
    ):
        support.update(dict.fromkeys(intro, "indexed_intro"))
    # Do not let a directory below another article displace that article.
    rest = size = 0
    for i, row in enumerate(rows):
        if row.dense and i not in support and i not in blocked:
            rest += 1
            if rest > 2:
                return [], {}
            size += len(row.block.text)
    if size * 4 > sum(map(len, descriptions)):
        return [], {}
    return entries, support


_INDEX_LABEL = re.compile(
    r"\b(?:contents|sections?|jump|skip to|quick links|içindekiler|bölüm\w*|secciones|índice|sommaire|"
    r"chapitres|inhalt\w*|abschnitte|sommario|sezioni)\b", re.I,
)


@dataclass(slots=True)
class LocalOutline:
    """Validate a plain page's local links while their containing element is open."""

    depth: int
    first: int
    start: int
    targets: dict[str, int] = field(default_factory=dict)
    headings: list[int] = field(default_factory=list)
    closed: bool = False
    level: str = ""

    def accept(self, tag: str, attrs: dict[str, str], depth: int, index: int, blocked: bool) -> bool:
        if self.closed:
            key = attrs.get("id")
            if not key or len(key) > 256 or key not in self.targets:
                return True
            if (blocked or depth != self.depth or tag not in {"h2", "h3"}
                    or (self.level and self.level != tag) or self.targets[key] != len(self.headings)
                    or (not self.headings and index != self.start + len(self.targets))
                    or (self.headings and self.headings[-1] + 1 >= index)):
                return False
            self.level = tag
            self.headings.append(index)
            return True
        if blocked or index - self.start > 64:
            return False
        if tag == "li":
            return depth == self.depth + 1 and index == self.start + len(self.targets)
        if tag != "a":
            return tag in {"span", "b", "strong", "i", "em"} and depth >= self.depth + 2
        value = link_target(attrs)
        key = value[1:]
        if (not value.startswith("#") or not 1 <= len(key) <= 256 or not key.isprintable()
                or any(c.isspace() or c == "#" for c in key) or key in self.targets
                or depth < self.depth + 2 or index != self.start + len(self.targets) or len(self.targets) >= 64):
            return False
        self.targets[key] = len(self.targets)
        return True

    def finish(self, blocks: list[Block]) -> None:
        if (not self.closed or not self.headings or len(self.headings) != len(self.targets)
                or self.headings[-1] + 1 >= len(blocks)):
            return
        opening = blocks[self.first].article
        if not opening or opening.lead_paragraphs != self.start - self.first:
            return
        for i, position in enumerate(self.headings, self.start):
            b = blocks[i]
            if (not b.article or b.article.section_link or b.kind != "list" or b.link_ratio != 1
                    or blocks[position].kind != "heading" or blocks[position + 1].kind != "paragraph"):
                return
        for i, position in enumerate(self.headings, self.start):
            b = blocks[i]
            if b.article:
                link = self.first + 1, self.level, position + 1
                blocks[i] = replace(b, article=replace(b.article, section_link=link))


@dataclass(slots=True)
class SidebarOutline:
    """Resolve grouped local links between an introduction and its expanded sections."""

    depth: int
    first: int
    start: int
    stop: int = 0
    links: dict[str, int] = field(default_factory=dict)
    targets: dict[int, tuple[str, int]] = field(default_factory=dict)

    @classmethod
    def begin(cls, blocks: list[Block], depth: int) -> SidebarOutline | None:
        start = len(blocks)
        first = start
        while first and start - first < 4 and blocks[first - 1].kind == "paragraph":
            first -= 1
        if first and start - first >= 2:
            m = blocks[first - 1].article
            if blocks[first - 1].kind == "heading" and m and m.hint == "article_title" and (m.main or m.scope):
                return cls(depth, first, start)
        return None

    def accept(self, tag: str, attrs: dict[str, str], index: int, blocked: bool) -> bool:
        if not self.stop:
            if tag != "a":
                return True
            target = link_target(attrs)
            key = target[1:]
            if (blocked or not target.startswith("#") or not 1 <= len(key) <= 256 or len(self.links) >= 64
                    or key in self.links or not key.isprintable() or any(c.isspace() or c == "#" for c in key)):
                return False
            self.links[key] = index
        elif (key := attrs.get("id")) and len(key) <= 256 and key in self.links:
            source = self.links[key]
            if blocked or tag not in {"h2", "h3", "li"}:
                return False
            # A list item and its first subheading may name the very same location.
            if source in self.targets and not (tag == "h3" and self.targets[source] == ("li", index)):
                return False
            self.targets[source] = tag, index
        return True

    def finish(self, blocks: list[Block]) -> None:
        """Every link must resolve in order. Record only the leading target of each group."""
        if (not 6 <= len(self.links) <= 64 or not self.start < self.stop < len(blocks)
                or self.stop - self.start > 74 or len(self.targets) != len(self.links)):
            return
        stop = self.stop
        end = blocks[stop - 1].article
        if end and end.interactive and blocks[stop - 1].kind == "paragraph":
            stop -= 1
        entries = set(self.links.values())
        if len(entries) != len(self.links) or not all(self.start <= i < stop for i in entries):
            return
        title = blocks[self.first - 1]
        origin = title.article
        if not origin:
            return
        titles = []
        group = 0
        matched = self.stop - 1
        for i in range(self.start, stop):
            b = blocks[i]
            if b.region != "aside" or not b.article or b.article.section_link or b.article.interactive:
                return
            if i not in entries:
                if (b.kind not in {"paragraph", "heading"} or b.link_ratio or len(b.text) > 100
                        or (i > self.start and group < 3)):
                    return
                group = 0
                continue
            if b.kind != "list" or b.link_ratio != 1 or len(b.text) > 180:
                return
            tag, target = self.targets[i]
            if not matched < target < len(blocks):
                return
            dest = blocks[target]
            mark = dest.article
            if (not mark or dest.kind != "heading" or dest.region != title.region or dest.link_ratio
                    or (mark.scope, mark.main) != (origin.scope, origin.main)
                    or mark.hint or mark.widget or mark.interactive or mark.box or mark.figure
                    or dest.math_images or dest.notation or dest.literal_spans):
                return
            if not group:
                if tag != "h2" or (not titles and target != self.stop):
                    return
                titles.append((i, target))
            elif tag == "h2" or (tag == "li" and dest.text.casefold() != b.text.casefold()):
                return
            matched = target
            group += 1
        if group < 3 or not 2 <= len(titles) <= 8:
            return
        for i, position in titles:
            entry = blocks[i]
            if entry.article:
                key = self.first + 1, "h2", position + 1
                blocks[i] = replace(entry, article=replace(entry.article, section_link=key))


def sidebar_lead(rows: list[_Observed], span: tuple[int, int], blocked: set[int]) -> dict[int, str]:
    """Reconnect sibling introductory paragraphs without retaining the sidebar."""
    first, last = span
    anchor = rows[first].block
    mark = anchor.article
    if (first < 9 or not mark or not mark.outline or mark.outline[1] != 2
            or anchor.region not in {"main", "article"} or rows[first - 1].block.region != "aside"):
        return {}

    def same(i: int) -> bool:
        m = rows[i].block.article
        return bool(m and (m.main, m.scope) == (mark.main, mark.scope))

    start = first
    groups = []
    while start and first - start < 75 and rows[start - 1].block.region == "aside":
        start -= 1
        b = rows[start].block
        if (not same(start) or not b.article or b.literal_spans or b.math_images
                or b.notation or rows[start].masks or b.article.widget or b.article.box):
            return {}
        if b.article.section_link:
            groups.append(b.article.section_link)
    if len(groups) < 2 or groups[-1][2] != first + 1:
        return {}
    begin = groups[-1][0] - 1
    if not 0 < begin < start or not 2 <= start - begin <= 4:
        return {}
    title = rows[begin - 1]
    head = title.block
    if (not same(begin - 1) or not head.article or head.article.hint != "article_title"
            or head.region != anchor.region or head.link_ratio or title.masks or mask(head.text)[1]
            or head.literal_spans or head.article.interactive or not paper_text(head.text, heading=True)):
        return {}
    paragraphs = set()

    def prose(i: int) -> bool:
        row = rows[i]
        b = row.block
        if (i in blocked or not row.dense or row.flags or not same(i) or not _usable(row)
                or b.region != anchor.region or b.kind != "paragraph" or b.link_ratio >= 0.25
                or b.text in paragraphs or mask(b.text)[1] or not paper_text(b.text, heading=False)
                or opening_prompt(b.text) or b.text.endswith(("...", "…"))):
            return False
        paragraphs.add(b.text)
        return True

    for source, level, target in groups:
        if source != begin + 1 or level != "h2" or not first < target <= last:
            return {}
        heading = rows[target - 1]
        h = heading.block
        if (target - 1 in blocked or not same(target - 1) or not _usable(heading) or mask(h.text)[1]
                or not h.article or h.article.outline != mark.outline or h.region != anchor.region
                or h.link_ratio or not paper_text(h.text, heading=True) or not prose(target)):
            return {}
    parent = rows[begin].block.article
    if not parent or not parent.paragraph_parent:
        return {}
    for i in range(begin, start):
        m = rows[i].block.article
        if not m or m.paragraph_parent != parent.paragraph_parent or not prose(i):
            return {}
    return dict.fromkeys(range(begin, start), "before_contents")


def outline_lead(rows: list[_Observed], span: tuple[int, int], blocked: set[int]) -> dict[int, str]:
    """Recover a plain page's introduction across a verified directory of sections."""
    first, last = span

    def local(i: int) -> bool:
        b = rows[i].block
        return bool(b.article and b.region == "body" and not (b.article.scope or b.article.main))

    if first < 6 or not local(first) or rows[first].block.kind != "heading":
        return {}
    # Without a wrapping article, require a nearby title, consecutive opening
    # paragraphs and an index echoed by distinct expanded sections.
    start = first
    links = {}
    labels = 0
    tail = rows[first - 1].block
    jumps = tail.article.section_link if tail.kind == "list" and tail.article else None
    while start > 0 and first - start <= 64:
        i = start - 1
        row = rows[i]
        b = row.block
        if row.dense or not local(i) or (jumps and b.kind != "list"):
            break
        if (i in blocked or not _usable(row) or not 1 <= row.words <= 18
                or set(row.flags) - {"short", "no_terminal", "link_heavy"}):
            return {}
        if b.link_ratio == 1 and b.kind in {"heading", "list", "paragraph"}:
            links.setdefault(b.text, i)
        elif not b.link_ratio and b.kind in {"list", "heading"} and row.words <= 8:
            labels += 1
            if labels > 3:
                return {}
        else:
            return {}
        start -= 1
    if not 3 <= len(links) <= 64 or first - start > 64:
        return {}

    # Some indexes summarize each section instead of repeating its title.
    # In that case use only the destinations verified in the same container.
    directory = start
    label = 0
    if jumps and start:
        r = rows[start - 1]
        b = r.block
        if (not r.dense and local(start - 1) and start - 1 not in blocked and _usable(r)
                and b.kind == "paragraph" and not b.link_ratio and b.text.endswith((":", "："))
                and 1 <= r.words <= 14 and _INDEX_LABEL.search(b.text)
                and not opening_prompt(b.text) and not mask(b.text)[1]):
            start -= 1
            label = 1

    lead = {}
    seen = set()
    for i in range(start - 1, max(-1, start - 6), -1):
        row = rows[i]
        b = row.block
        if not row.dense:
            break
        if (i in blocked or row.flags or not local(i) or not _usable(row)
                or b.kind != "paragraph" or b.link_ratio or b.text in seen
                or len(b.text) > 4096 or opening_prompt(b.text)
                or b.text.endswith(("...", "…")) or mask(b.text)[1]):
            return {}
        seen.add(b.text)
        lead[i] = "article_intro_outline"
    if not 2 <= len(lead) <= 4 or sum(map(len, seen)) < 280:
        return {}
    opening = rows[min(lead)].block.article
    if not opening or opening.lead_paragraphs != len(lead) + label:
        return {}
    for i in range(min(lead) - 1, max(-1, min(lead) - 4), -1):
        row = rows[i]
        b = row.block
        if not local(i) or row.masks or not b.article:
            return {}
        if b.link_ratio:
            # Tolerate one linked byline between a title and a short date row.
            if (jumps and i == min(lead) - 2 and i > 0 and b.kind == "paragraph"
                    and b.link_ratio == 1 and _usable(row) and 1 <= row.words <= 5
                    and rows[i - 1].block.kind == "heading" and not opening_prompt(b.text)
                    and any(c.isdecimal() for c in rows[i + 1].block.text)):
                continue
            return {}
        if (b.kind == "heading" and b.article.hint == "article_title"
                and not opening_prompt(b.text) and paper_text(b.text, heading=True)):
            break
        if (b.kind != "paragraph" or row.words > 7 or b.article.hint not in {"", "article_metadata"}
                or set(row.flags) - {"short", "no_terminal"}):
            return {}
    else:
        return {}

    if jumps:
        if jumps[0] != min(lead) + 1 or len(links) != first - directory:
            return {}
        if any(rows[i].block.text in seen for i in range(directory, last + 1)):
            return {}
        headings = set()
        previous = first - 2
        for j in range(directory, first):
            entry = rows[j].block.article
            target = entry.section_link if entry else None
            if (not target or target[:2] != jumps[:2] or not previous + 2 <= target[2] - 1 < last
                    or mask(rows[j].block.text)[1] or opening_prompt(rows[j].block.text)):
                return {}
            pos = target[2] - 1
            title, body = rows[pos], rows[pos + 1]
            if ((j == directory and pos != first) or pos in blocked or pos + 1 in blocked
                    or not local(pos) or not local(pos + 1) or not _usable(title) or not _usable(body)
                    or title.block.kind != "heading" or title.block.link_ratio or title.block.text in headings
                    or set(title.flags) - {"short", "no_terminal"} or opening_prompt(title.block.text)
                    or mask(title.block.text)[1]
                    or body.block.kind != "paragraph" or not body.dense or body.flags or body.block.link_ratio >= 0.25
                    or opening_prompt(body.block.text) or mask(body.block.text)[1] or body.block.text in seen):
                return {}
            headings.add(title.block.text)
            seen.add(body.block.text)
            previous = pos
        return lead

    previous = -1
    descriptions = set()
    for i in range(first, last):
        row = rows[i]
        b = row.block
        if b.text in seen:
            return {}
        if (b.kind != "heading" or b.link_ratio or not local(i) or i in blocked
                or not _usable(row) or set(row.flags) - {"short", "no_terminal"}
                or links.get(b.text, -1) <= previous):
            if i == first:
                return {}
            continue
        after = rows[i + 1]
        if (i + 1 in blocked or not local(i + 1) or not after.dense or after.flags
                or after.block.kind != "paragraph" or not _usable(after)):
            if i == first:
                return {}
            continue
        previous = links[b.text]
        descriptions.add(after.block.text)
    if len(descriptions) < 3 or rows[last].block.text in seen:
        return {}
    return lead


def _opening_title(rows: list[_Observed], start: int) -> bool:
    """The page header can end immediately before the first paragraph of an article."""
    b = rows[start].block
    mark = b.article
    if not mark or not mark.scope or b.region != "article":
        return False
    # Only tolerate a credit and a share control. Do not walk through navigation,
    # an earlier article, editorial material or links to other stories.
    credit = control = False
    for i in range(start - 1, max(-1, start - 4), -1):
        row = rows[i]
        item = row.block
        m = item.article
        if (not m or item.region != "header" or m.scope or m.main or m.publication or m.widget
                or m.figure or item.notation or item.literal_spans or item.math_images or row.masks
                or len(item.text) > 220 or mask(item.text)[1]):
            return False
        if item.kind == "heading":
            return bool(m.hint == "article_title" and not item.link_ratio and not m.interactive
                        and 2 <= row.words <= 30 and not opening_prompt(item.text))
        if item.kind != "paragraph":
            return False
        if not credit and m.hint == "article_metadata" and not m.interactive and row.words <= 14:
            credit = True
        elif (not control and m.interactive and not item.link_ratio
              and item.text.casefold() in {"share", "share this article", "paylaş", "compartir", "teilen", "partager"}):
            control = True
        else:
            return False
    return False


def contents(rows: list[_Observed], span: tuple[int, int],
             blocked: set[int]) -> tuple[dict[int, str], list[tuple[int, int]]]:
    """Match a linked outline immediately before the body to actual section headings."""
    first, last = span
    lead = rows[first].block
    mark = lead.article
    if (first < 4 or lead.kind != "heading" or not mark or not (mark.main or mark.scope)
            or lead.region not in {"main", "article"}):
        return {}, []

    def same(i: int) -> bool:
        m = rows[i].block.article
        return bool(m and (m.main, m.scope) == (mark.main, mark.scope))

    start = first
    while start and first - start <= 64:
        i = start - 1
        b = rows[i].block
        if b.kind != "list" or not b.link_ratio:
            break
        if (b.link_ratio != 1 or i in blocked or not same(i) or not _usable(rows[i])
                or b.region not in {lead.region, "nav"} or not 1 <= rows[i].words <= 18
                or set(rows[i].flags) - {"short", "no_terminal", "navigation", "link_heavy"}):
            return {}, []
        start -= 1
    if not 3 <= first - start <= 64:
        return {}, []
    outline = [rows[i].block.text for i in range(start, first)]
    if len(set(outline)) < 3:
        return {}, []
    matched = 0
    repeats = []
    seen = {}
    level = mark.outline
    nested = False
    # A deeper heading can be absent from the directory. In that case require
    # every listed heading and its explanation to share a single parent.
    siblings = bool(level)
    prose = set()
    for i in range(first, last):
        row = rows[i]
        b = row.block
        if b.kind != "heading":
            continue
        if (i in blocked or not same(i) or b.region != lead.region or not _usable(row)
                or b.link_ratio or not paper_text(b.text, heading=True)
                or set(row.flags) - {"short", "no_terminal"}):
            return {}, []
        depth = b.article.outline if b.article else None
        if (level and depth and depth[0] == level[0] and depth[1] > level[1]
                and b.text != outline[matched]):
            nested = True
            continue
        if b.text != outline[matched]:
            return {}, []
        following = rows[i + 1]
        if (i + 1 in blocked or not following.dense or following.flags or not _usable(following)
                or following.block.kind != "paragraph" or following.block.region != lead.region
                or not same(i + 1)):
            return {}, []
        paragraph = following.block
        if (not level or level != depth or not paragraph.article
                or paragraph.article.paragraph_parent != level[0] or paragraph.text in prose):
            siblings = False
        prose.add(paragraph.text)
        if b.text in seen:
            previous = seen[b.text]
            if rows[previous + 1].block.text == following.block.text:
                return {}, []
            repeats.append((previous, i))
        else:
            seen[b.text] = i
        matched += 1
        if matched == len(outline):
            break
    if matched != len(outline) or (nested and not siblings):
        return {}, []

    # Allow one short, unlinked label above the list. Never take its text.
    if start:
        label = rows[start - 1]
        if (label.block.kind in {"heading", "paragraph"} and not label.block.link_ratio
                and label.block.region in {lead.region, "nav"} and same(start - 1)
                and label.words <= 6 and "no_terminal" in label.flags and _usable(label)):
            start -= 1
    intro = {}
    for i in range(start - 1, max(-1, start - 5), -1):
        row = rows[i]
        b = row.block
        if not same(i) or b.region != lead.region:
            break
        if (b.kind == "heading" and b.article and b.article.hint == "article_title"
                and not b.link_ratio and not row.masks):
            return intro, repeats
        if (i in blocked or b.kind != "paragraph" or not row.dense or row.flags or not _usable(row)
                or b.link_ratio >= 0.25 or not paper_text(b.text, heading=False)):
            break
        if nested and (not level or not b.article or b.article.paragraph_parent != level[0]
                       or b.text in prose or mask(b.text)[1] or opening_prompt(b.text)):
            return {}, repeats
        intro[i] = "before_contents"
    if level and siblings and len(intro) == 1 and _opening_title(rows, start - 1):
        row = rows[start - 1]
        b = row.block
        if (b.article and b.article.paragraph_parent == level[0] and b.text not in prose
                and 16 <= row.words <= 200 and not opening_prompt(b.text)
                and not b.text.endswith(("...", "…")) and not mask(b.text)[1]):
            return intro, repeats
    return {}, repeats


def catalog(rows: list[_Observed], blocked: set[int]) -> tuple[dict[int, str], dict[int, str]]:
    """Read list-based descriptions on a page of interactive article cards."""
    if len(rows) < 32 or any(row.dense for row in rows):
        return {}, {}
    groups = defaultdict(list)
    for i, row in enumerate(rows):
        b = row.block
        m = b.article
        if m and m.scope:
            if (b.region != "article" or b.kind not in {"heading", "list"}
                    or b.notation or b.literal_spans or b.math_images):
                return {}, {}
            groups[m.scope].append(i)
    if len(groups) < 4:
        return {}, {}

    def description(i: int) -> bool:
        row = rows[i]
        b = row.block
        return (i not in blocked and _usable(row) and b.kind == "list" and b.link_ratio < 0.25
                and 100 <= len(b.text) <= 1200 and row.words >= 15 and not row.flags
                and not mask(b.text)[1])

    common: set[str] | None = None
    titles = set()
    descriptions = set()
    targets = set()
    reviews = {}
    keep = {}
    for indices in groups.values():
        first = indices[0]
        if len(indices) < 8 or indices[-1] - first + 1 != len(indices) or first in blocked:
            return {}, {}
        title = rows[first]
        b = title.block
        if (b.kind != "heading" or b.link_ratio != 1 or not _usable(title)
                or not 1 <= title.words <= 15 or not paper_text(b.text, heading=True) or mask(b.text)[1]
                or set(title.flags) - {"link_heavy", "short", "no_terminal"}):
            return {}, {}
        lead = next((i for i in indices[1:4] if description(i)), None)
        if lead is None:
            return {}, {}
        sponsored = False
        for i in range(first + 1, lead):
            badge = rows[i]
            if (i in blocked or badge.words > 5 or badge.block.kind != "list"
                    or badge.masks or badge.block.link_ratio):
                return {}, {}
            if badge.block.text.casefold().strip(" .:") in {
                "ad", "advertisement", "sponsored", "sponsored listing", "paid placement",
                "paid partnership", "sponsorlu", "reklam", "anzeige", "gesponsert",
                "publicité", "patrocinado", "sponsorisé",
            }:
                sponsored = True
            elif not (badge.block.article and badge.block.article.interactive
                      and any(c.isdigit() for c in badge.block.text)):
                return {}, {}
        titles.add(b.text.casefold())
        descriptions.add(rows[lead].block.text.casefold())

        # Independent signs of an interactive record, not another section of prose.
        fields = set()
        controls = False
        for i in range(lead + 1, indices[-1] + 1):
            row = rows[i]
            b = row.block
            m = b.article
            if m and m.interactive:
                controls = True
            elif (b.kind == "heading" and _usable(row) and not b.link_ratio
                  and row.words <= 8 and "no_terminal" in row.flags):
                fields.add(b.text.casefold())
            elif description(i) and not controls:
                return {}, {}
        if not controls:
            return {}, {}
        common = fields if common is None else common & fields
        if len(common) < 2:
            return {}, {}
        if sponsored:
            reviews.update(dict.fromkeys(indices, "article_promotion"))
            continue
        if rows[lead].block.text.endswith(("...", "…")):
            reviews.update(dict.fromkeys(indices, "catalog_excerpt"))
            continue
        mark = title.block.article
        if not mark or not mark.section_link or not mark.section_link[2] or mark.section_link[2] in targets:
            return {}, {}
        targets.add(mark.section_link[2])
        keep[first] = "catalog_title"
        keep[lead] = "catalog_description"
        reviews.update({i: "catalog_details" for i in indices if i not in keep})

    # One title and one description per admitted card.
    if (len(titles) != len(groups) or len(descriptions) != len(groups)
            or len(keep) < 6 or len(keep) < len(groups)):
        return {}, {}

    # A single introduction can occur in a header directly after the page title.
    start = next(iter(groups.values()))[0]
    for i in range(max(0, start - 48), start - 1):
        row = rows[i]
        m = row.block.article
        if not m or not m.main or m.hint != "article_title" or row.block.kind != "heading":
            continue
        if row.block.link_ratio or row.masks or i + 1 in blocked:
            continue
        intro = rows[i + 1]
        b = intro.block
        if (b.article and b.article.main == m.main and b.region == "header" and b.kind == "paragraph"
                and _usable(intro) and intro.flags == ("peripheral",) and b.link_ratio < 0.2
                and intro.words >= 20 and 140 <= len(b.text) <= 1500
                and not mask(b.text)[1] and paper_text(b.text, heading=False)):
            keep[i + 1] = "catalog_intro"
            reviews[i] = "article_title"
            break
    for i, row in enumerate(rows):
        b = row.block
        m = b.article
        if (m and m.main and not m.scope and m.interactive and not row.masks
                and b.kind in {"paragraph", "list"} and row.words <= 6 and "no_terminal" in row.flags):
            reviews[i] = "catalog_details"
    return reviews, keep
