"""Identify ordinary data tables whose labels sometimes contain links."""

from __future__ import annotations

from dataclasses import replace
import re
from typing import TYPE_CHECKING, Iterator

from .article import InlineLinks, _LINK_PROMPT, link_target
from .contacts import mask
from .types import Block

if TYPE_CHECKING:
    from .quality import Decision, _Observed


_CONTENT = {"td", "th", "tr", "thead", "tbody", "p", "span", "b", "strong", "i", "em", "small", "a", "br"}
_ACTION = re.compile(
    r"\b(?:buy|shop|order|claim|save|deal|coupon|purchase|more info|details here|book now|"
    r"satın al|sipariş|sepete ekle|indirim|acheter|comprar|oferta)\b", re.I,
)


_SUMMARY = re.compile(r"(?:summary|overview|özet|resumen|résumé|zusammenfassung|sommario)[:：]?", re.I)
_CHART = re.compile(
    r"(?:table|chart|tablo|grafik|tableau|tabla|tabelle|tabella) *#?[0-9]{1,3}[.:：] .{3,120}", re.I,
)
_RANK = re.compile(r"(?:rank|ranking|position|sıra|rang|puesto|posizione)", re.I)
_VALUE = re.compile(r"[-+−]?[$€£₺¥]? *[0-9]{1,12}(?:[., ][0-9]{1,6}){0,3}(?: ?[%$€£₺¥])?")


class ArticleTable:
    """Check a labeled summary cell or a numbered data table near a story boundary."""

    def __init__(self, start: int, summary: bool) -> None:
        self.start = self.cell = start
        self.summary = summary
        self.resources = False
        self.width = self.rows = self.columns = self.size = 0
        self.in_row = self.in_cell = False

    @classmethod
    def begin(cls, blocks: list[Block]) -> ArticleTable | None:
        if not blocks:
            return None
        lead = blocks[-1]
        if lead.kind in {"paragraph", "heading"} and not lead.link_ratio and _CHART.fullmatch(lead.text):
            return cls(len(blocks), False)
        # A short line of links may separate the title from the summary.
        if len(blocks) > 1 and lead.kind == "paragraph" and lead.link_ratio == 1 and len(lead.text) <= 80:
            lead = blocks[-2]
        if lead.kind == "heading" and lead.article and lead.article.hint == "article_title":
            return cls(len(blocks), True)
        return None

    def accepts(self, tag: str, attrs: dict[str, str], index: int) -> bool:
        if (attrs.keys() & {"rowspan", "onclick", "tabindex", "inert", "aria-disabled"}
                or attrs.get("role", "").strip().lower() not in {"", "row", "cell", "columnheader", "rowheader"}
                or index - self.start > 512):
            return False
        if "colspan" in attrs:
            value = attrs["colspan"]
            if (self.summary or self.rows or self.columns or self.width or tag not in {"td", "th"}
                    or not re.fullmatch("[3-8]", value)):
                return False
            self.width = int(value)
        if tag in {"thead", "tbody"}:
            return not self.in_row
        if tag == "tr":
            if self.in_row or (self.summary and self.rows):
                return False
            self.in_row = True
            self.columns = 0
            return True
        if tag in {"td", "th"}:
            if (not self.in_row or self.in_cell or self.columns >= (2 if self.summary else self.width)):
                return False
            self.in_cell = True
            self.cell = index
            self.columns += 1
            return True
        if not self.in_cell:
            return False
        if tag == "a":
            return self.summary and self.columns == 2
        return tag in _CONTENT or (self.summary and tag == "div")

    def close_cell(self, index: int) -> bool:
        if not self.in_cell:
            return False
        self.in_cell = False
        if self.summary and self.columns == 1:
            self.size = index - self.cell
            return 3 <= self.size <= 6
        return index == self.cell + 1

    def close_row(self) -> bool:
        if not self.in_row or self.in_cell:
            return False
        self.in_row = False
        self.rows += 1
        if self.summary:
            return self.columns in {1, 2}
        return self.columns == (1 if self.rows == 1 else self.width)

    def finish(self, blocks: list[Block]) -> None:
        size = len(blocks) - self.start
        if self.in_row or self.in_cell or not self.rows or size > 512:
            return
        if self.summary:
            if not self.size or size != self.size + self.columns - 1:
                return
            if self.columns == 2 and not (blocks[-1].link_ratio == 1 and blocks[-1].text.casefold() in {
                    "tweet", "share", "paylaş", "partager", "teilen", "compartir"}):
                return
            size = self.size
        elif self.rows < 6 or size != 1 + (self.rows - 1) * self.width:
            return
        items = blocks[self.start:self.start + size]
        b = items[0]
        m = b.article
        if not m or any(x.kind != "table" or x.link_ratio or not x.article or x.region != b.region
                        or x.article.scope != m.scope or x.article.main != m.main or x.article.box
                        or x.article.hint or x.article.widget or x.article.figure or x.article.interactive
                        or x.article.publication or x.literal_spans or x.notation or x.math_images for x in items):
            return
        if self.summary:
            if not _SUMMARY.fullmatch(b.text):
                return
            label = "table_summary"
        else:
            if not _numbered_rows(items, self.width):
                return
            label = "referenced_table" if self.resources else "ranked_table"
        blocks[self.start] = replace(b, article=replace(m, box=(label, size)))


def _numbered_rows(items: list[Block], width: int) -> bool:
    headers = [b.text.casefold() for b in items[1:1 + width]]
    if (not 8 <= len(items[0].text) <= 180 or not _RANK.fullmatch(headers[0])
            or len(set(headers)) != width or any(len(h) > 80 or not any(c.isalpha() for c in h) for h in headers)):
        return False
    labels = set()
    for rank, start in enumerate(range(1 + width, len(items), width), 1):
        row = items[start:start + width]
        name = row[1].text.casefold()
        if (row[0].text != str(rank) or len(name) > 96 or not any(c.isalpha() for c in name)
                or name in labels or not all(_VALUE.fullmatch(x.text) for x in row[2:])):
            return False
        labels.add(name)
    return True


_RESOURCE_TITLE = re.compile(
    r"(?:(?:related|further|additional|other) )?(?:resources|references|reading|links|sources)|"
    r"(?:ilgili |ek )?(?:kaynaklar|bağlantılar)|kaynakça|referencias|ressources|quellen", re.I,
)
_DATA = re.compile(
    r"\b(?:table|data|dataset|results|rankings?|tablo|veriler|sonuçlar|tabla|tableau|tabelle)\b", re.I,
)
_ROW_COUNT = re.compile(r"\b(?:all|tüm|bütün|alle|les|los|las) +([0-9]+)\b", re.I)
_BYLINE = re.compile(r"^(?:by|written by|author|yazan|yazar|por|par|von)(?: *: *| +)\w", re.I)


class TableResources:
    """Keep links local to a short reading list followed by two unlinked lines."""

    def __init__(self) -> None:
        self.targets: set[str] = set()
        self.tail = 0

    @staticmethod
    def heading(b: Block) -> bool:
        return bool(b.kind == "heading" and not b.link_ratio and len(b.text) < 80
                    and _RESOURCE_TITLE.fullmatch(b.text.rstrip(":")))

    def accept(self, block: Block, links: InlineLinks) -> bool:
        if not block.link_ratio:
            self.tail += 1
            return self.tail <= 2 and len(self.targets) >= 2 and block.kind in {"paragraph", "heading"}
        if (self.tail or len(self.targets) >= 8 or block.kind != "paragraph" or block.link_ratio != 1
                or links.citation_links != 1 or len(links.spans) != 1 or len(links.targets) != 1):
            return False
        value, = links.targets
        path = value.partition("?")[0].rstrip("/")
        if not path or path in self.targets:
            return False
        self.targets.add(path)
        return True


def _resource_text(rows: list[_Observed], ds: list[Decision], indices: range,
                   caption: str, paragraphs: Iterator[str], blocked: set[int]) -> bool:
    """A topic shared by the caption, body paragraphs and every title ties the list to the data."""
    def terms(text: str) -> set[str]:
        return set(re.findall(r"[^\W\d_]{4,}", text.casefold()))

    common = terms(caption)
    titles = set()
    for i in indices:
        r = rows[i]
        b = r.block
        m = b.article
        if (i in blocked or not m or m.hint or m.figure or m.widget or m.publication or m.box or m.interactive
                or ds[i].reasons != ("link_collection",) or ds[i].masks or ds[i].review_spans
                or b.literal_spans or b.math_images or b.notation or not 7 <= r.words <= 40 or len(b.text) > 360
                or set(r.flags) - {"link_heavy", "no_terminal"} or _LINK_PROMPT.search(b.text)
                or _ACTION.search(b.text) or mask(b.text)[1] or b.text.endswith(("...", "…"))
                or any(c in b.text for c in "$€£₺%@")
                or re.search(r"\b(?:sponsored|partner|advert|discount)\b", b.text, re.I)):
            return False
        common &= terms(b.text)
        titles.add(b.text.casefold())
    if len(common) < 2 or len(titles) != len(indices):
        return False
    # Look across the article, not just at the paragraphs nearest the data.
    seen = set()
    corroborated = set()
    for text in paragraphs:
        overlap = terms(text) & common
        corroborated.update(overlap & seen)
        if len(corroborated) >= 2:
            return True
        seen.update(overlap)
    return False


def _matches_count(lead: str, cells: list[Decision]) -> bool:
    """When the introduction states a total, verify that even the last row is present."""
    counts = _ROW_COUNT.findall(lead)
    if not counts:
        return True
    # The caption occupies one block. Each column name contains a letter.
    for width in range(3, 9):
        if width + 1 < len(cells) and cells[width + 1].block.text == "1":
            total = (len(cells) - 1) // width - 1
            return all(str(total) == count for count in counts)
    return False


def _discussion_terms(lead: str, grid: list[Decision], conclusion: str, support: set[str]) -> set[str]:
    """Tie a final table to independent article prose and the sentence interpreting it."""
    def terms(text: str) -> set[str]:
        return {s for s in re.findall(r"[^\W\d_]{4,}", text.casefold())
                if s not in {"with", "from", "this", "that", "other", "more", "have", "their",
                             "olan", "olarak", "için", "gibi", "daha", "diğer", "veya"}}

    words = terms(conclusion)
    if not words.intersection(terms(lead)) or conclusion in support:
        return set()
    body = set().union(*(terms(text) for text in support if len(text) <= 8192))
    cells = set().union(*(terms(d.block.text) for d in grid))
    topic = cells & body
    return topic if len(words & topic) >= 2 and len(topic) >= 3 else set()


def _resource_fields(rows: list[_Observed], gap: range, topic: set[str]) -> bool:
    """Recover labelled references only if every linked value repeats the same technical terms."""
    title = rows[gap.start].block
    if len(title.text) > 80 or (title.kind != "heading" and not (title.article and title.article.comparison)):
        return False
    values: set[str] = set()
    labels: set[str] = set()
    for i in gap[1:]:
        r = rows[i]
        b = r.block
        field = re.fullmatch(r"([^\W\d_]+(?: [^\W\d_]+){0,3})[:：] ([^\s@?&#|]{2,180})", b.text)
        if (not field or b.notation or b.math_images or mask(b.text)[1] or _ACTION.search(b.text)
                or set(r.flags) - {"short", "link_heavy", "no_terminal"}
                or field[1].casefold() in labels or _LINK_PROMPT.search(field[1])):
            return False
        labels.add(field[1].casefold())
        value = field[2]
        if not b.link_ratio:
            if (i != gap.stop - 1 or not re.fullmatch(r"(?:license|licence|lisans)", field[1], re.I)
                    or not re.fullmatch(r"[A-Za-z][A-Za-z0-9.-]{1,23}", value)):
                return False
            continue
        if (b.link_ratio < 0.52 or b.link_ratio != len(value) / sum(map(len, b.text.split()))
                or value.casefold() in values):
            return False
        values.add(value.casefold())
        topic = topic.intersection(re.findall(r"[^\W\d_]{4,}", value.casefold()))
        if len(topic) < 2:
            return False
    return 2 <= len(values) <= 6


def table_edges(rows: list[_Observed], ds: list[Decision], span: tuple[int, int],
                blocked: set[int], boxes: list[int]) -> dict[int, str]:
    """Recover only complete tables supported by a substantial article."""
    first, last = span
    found = {}
    for start in boxes:
        mark = rows[start].block.article
        if not mark or not mark.box or mark.box[0] not in {
                "table_summary", "ranked_table", "referenced_table", "comparison_grid"}:
            continue
        kind, size = mark.box
        end = start + size
        region = rows[start].block.region
        opening = kind == "table_summary"
        if (end > len(rows) or region not in {"body", "main", "article"}
                or not (end <= first <= end + 2 if opening else last < start <= last + 11)):
            continue

        def same(i: int) -> bool:
            b = rows[i].block
            return bool(b.article and b.region == region
                        and (b.article.scope, b.article.main) == (mark.scope, mark.main))

        def safe(i: int) -> bool:
            b = rows[i].block
            m = b.article
            return bool(m and i not in blocked and same(i)
                        and not (m.hint or m.figure or m.publication or m.widget or m.interactive
                                 or (i != start and m.box) or b.literal_spans or b.notation or b.math_images
                                 or ds[i].masks or ds[i].review_spans or mask(b.text)[1])
                        and not set(rows[i].flags) - {"short", "no_terminal"}
                        and not b.link_ratio and not _LINK_PROMPT.search(b.text) and not _ACTION.search(b.text))

        near = range(first, min(first + 8, last + 1)) if opening else range(max(first, last - 7), last + 1)
        support = {ds[i].block.text for i in near if same(i) and ds[i].action == "keep"
                   and ds[i].reasons == ("prose",) and rows[i].dense and not ds[i].masks}
        if len(support) < 2:
            continue
        if any(not safe(i) or ds[i].reasons != ("detached_from_body",) or rows[i].block.kind != "table"
               for i in range(start, end)):
            continue
        if kind == "comparison_grid":
            lead = start - 1
            if (lead <= last or end >= len(rows) or not rows[end].dense or rows[end].flags
                    or rows[end].block.kind != "paragraph" or not 12 <= rows[end].words <= 160
                    or not 2 <= rows[lead].words <= 16 or any(d.kept_text for d in ds[end:])
                    or any(not safe(i) or ds[i].reasons != ("detached_from_body",) for i in (lead, end))):
                continue
            # A short list can interrupt an article. Validate it separately.
            gap = range(last + 1, lead)
            if gap and (len(gap) < 3 or not safe(gap.start) or rows[gap.start].block.kind not in {"heading", "paragraph"}
                        or not rows[gap.start].block.text.endswith((":", "："))
                        or any(not same(i) or i in blocked or ds[i].kept_text or ds[i].masks
                               or ds[i].reasons not in {("detached_from_body",), ("linked_structure",)}
                               or (i > gap.start and rows[i].block.kind != "list")
                               or rows[i].block.article.hint or rows[i].block.article.widget
                               or rows[i].block.article.interactive or rows[i].block.article.publication
                               or ds[i].review_spans or rows[i].block.literal_spans for i in gap)):
                continue
            topic = _discussion_terms(rows[lead].block.text, ds[start:end], rows[end].block.text, support)
            if topic:
                if gap and _resource_fields(rows, gap, topic):
                    found.update(dict.fromkeys(gap, "comparison_resources"))
                found.update(dict.fromkeys(range(lead, end + 1), kind))
            continue
        if opening:
            j = end
            if j < first and ds[j].block.kind == "table" and ds[j].block.link_ratio == 1:
                if not same(j) or ds[j].kept_text:
                    continue
                j += 1
            if j < first:
                line = rows[j].block
                if (j != first - 1 or ds[j].kept_text or not same(j) or line.kind != "paragraph"
                        or line.link_ratio >= 0.5
                        or len(line.text) > 180 or not _BYLINE.match(line.text)):
                    continue
            paragraphs = {rows[i].block.text for i in range(start + 1, end)}
            if (len(paragraphs) != size - 1 or sum(map(len, paragraphs)) < 220
                    or any(len(s) > 2048 or s.endswith(("...", "…")) for s in paragraphs)
                    or any(rows[i].flags or rows[i].words < 12 for i in range(start + 1, end))
                    or any(d.kept_text in paragraphs for d in ds[first:])
                    or any(d.kept_text for d in ds[:start])):
                continue
            found.update(dict.fromkeys(range(start, end), kind))
            continue

        # A reading list may break the connection between a discussion and its appendix.
        h = rows[last].block
        if (not same(last) or h.kind != "heading" or h.link_ratio
                or not _RESOURCE_TITLE.fullmatch(h.text.rstrip(":"))
                or not 5 <= start - last <= 11 or ds[last].action != "keep" or ds[last].reasons != ("structured",)):
            continue
        lead = start - 2
        if any(not same(i) or ds[i].kept_text or rows[i].block.kind not in {"paragraph", "list"}
               or rows[i].block.link_ratio != 1 for i in range(last + 1, lead)):
            continue
        if (not all(safe(i) and ds[i].reasons == ("detached_from_body",) for i in (lead, start - 1))
                or rows[lead].block.kind != "paragraph" or not 4 <= rows[lead].words <= 32
                or not _DATA.search(rows[lead].block.text) or rows[lead].flags
                or not _matches_count(rows[lead].block.text, ds[start:end])
                or any(d.kept_text for d in ds[end:])):
            continue
        body = (ds[i].block.text for i in range(first, last)
                if same(i) and ds[i].action == "keep" and ds[i].reasons == ("prose",)
                and not ds[i].masks and rows[i].dense and len(ds[i].block.text) <= 8192)
        if kind == "referenced_table" and _resource_text(
                rows, ds, range(last + 1, lead), rows[start].block.text, body, blocked):
            found.update(dict.fromkeys(range(last + 1, lead), "table_resources"))
        else:
            found[last] = "unconfirmed_resources"
        found.update(dict.fromkeys(range(lead, end), "ranked_table"))
    return found


class DataGrid:
    """Track a rectangular table locally. No link or field value enters an audit mark."""

    def __init__(self, first: int) -> None:
        self.first = first
        self.columns = self.rows = self.headers = self.cells = 0
        self.header = self.in_row = False
        self.links: set[str] = set()
        self.row_start = first
        self.numeric_rows = self.descriptions = 0
        self.declared: int | None = None
        self.regular = True

    def accepts(self, tag: str, attrs: dict[str, str]) -> bool:
        if tag in {"col", "colgroup"}:
            if (self.in_row or self.rows or self.header or attrs.keys() & {
                    "span", "rowspan", "colspan", "role", "onclick", "tabindex", "aria-disabled", "inert"}):
                return False
            if tag == "colgroup":
                if self.declared is not None:
                    return False
                self.declared = 0
            elif self.declared is not None and self.declared < 8:
                self.declared += 1
            else:
                return False
            return True
        if attrs.keys() & {"aria-disabled", "inert", "disabled", "contenteditable"}:
            self.regular = False
        if (tag not in _CONTENT or attrs.keys() & {"rowspan", "colspan", "onclick", "tabindex"}
                or attrs.get("role", "").lower() not in {"", "row", "cell", "columnheader", "rowheader"}):
            return False
        if tag == "thead":
            if self.rows or self.header or self.in_row:
                return False
            self.header = True
        elif tag == "tr":
            if self.in_row or self.rows >= 128:
                return False
            self.in_row = True
            self.cells = 0
        elif tag in {"td", "th"}:
            if not self.in_row or self.cells == 12:
                return False
            self.cells += 1
            if tag == "th" and not self.rows:
                self.headers += 1
        elif tag == "a":
            target = link_target(attrs).partition("#")[0]
            if (not target or not self.in_row or not self.cells or len(self.links) >= 32
                    or target in self.links):
                return False
            self.links.add(target)
        return True

    def finish_row(self, blocks: list[Block]) -> bool:
        if not self.in_row or self.row_start == len(blocks) or not 2 <= self.cells <= 12:
            return False
        if not self.rows:
            if not self.header and self.headers != self.cells:
                return False
            self.columns = self.cells
        elif self.cells != self.columns:
            return False
        else:
            current = blocks[self.row_start:]
            self.numeric_rows += any(any(c.isdecimal() for c in b.text) for b in current)
            self.descriptions += any(not b.link_ratio and len(set(re.findall(r"[^\W\d_]{3,}", b.text))) >= 4
                                     for b in current)
        if len(blocks) - self.row_start not in {1, self.cells}:
            self.regular = False
        self.row_start = len(blocks)
        self.in_row = False
        self.rows += 1
        return True

    def _comparison(self, blocks: list[Block]) -> None:
        if (not self.first or self.in_row or not self.header or self.headers != self.columns
                or not 4 <= self.rows <= 64 or not self.regular or self.row_start != len(blocks)
                or not 2 <= self.columns <= 8 or self.declared not in {None, self.columns}):
            return
        lead = blocks[self.first - 1]
        items = blocks[self.first:]
        b = items[0]
        m = b.article
        if (not m or m.box or not (m.main or m.scope) or not lead.article or lead.link_ratio
                or (lead.kind != "heading" and not (lead.kind == "paragraph" and lead.article.comparison))
                or len(lead.text) > 120
                or any(x.kind != "table" or x.link_ratio or len(x.text) > 360
                       or not x.article or x.region != b.region for x in items)):
            return
        blocks[self.first] = replace(b, article=replace(m, box=("comparison_grid", len(items))))

    def finish(self, blocks: list[Block]) -> None:
        if not self.links:
            self._comparison(blocks)
            return
        if (self.declared is not None or self.in_row or self.row_start != len(blocks)
                or self.rows < 4 or self.numeric_rows < 2 or self.descriptions < 2
                or len(self.links) * 3 > self.rows * self.columns
                or len(blocks) - self.first > 512):
            return
        items = blocks[self.first:]
        b = items[0]
        m = b.article
        if (not m or m.box or not (m.main or m.scope) or not any(x.link_ratio >= 0.52 for x in items)
                or any(x.kind != "table" or x.region != b.region or not x.article
                       or x.article.scope != m.scope or x.article.main != m.main for x in items)):
            return
        blocks[self.first] = replace(b, article=replace(m, box=("data_table", len(items))))


_RATING_CONTENT = (_CONTENT - {"a"}) | {"img"}
_SCALE = re.compile(r"\(([^\W\d_]{1,24}(?:\s*/\s*[^\W\d_]{1,24}){1,4})\)")


class RatingGrid:
    """Verify every result against the choices named in the header of this table."""

    def __init__(self, first: int) -> None:
        self.first = self.start = first
        self.width = 0
        self.rows = 0
        self.cells: list[int] = []
        self.open = False
        self.logos = 0
        self.values: list[int] = []
        self.scale: set[str] = set()
        self.names: set[str] = set()
        self.patterns: set[tuple[str, ...]] = set()

    def accepts(self, tag: str, attrs: dict[str, str]) -> bool:
        if (tag not in _RATING_CONTENT or (tag == "img" and self.width)
                or attrs.keys() & {"onclick", "rowspan", "colspan", "tabindex"}
                or attrs.get("role", "").lower() not in {"", "cell", "row", "rowheader", "columnheader"}):
            return False
        if tag == "tr":
            if self.open or self.rows >= 64:
                return False
            self.open = True
            self.cells.clear()
        elif tag in {"th", "td"}:
            if not self.open or len(self.cells) >= 13:
                return False
            self.cells.append(0)
        return True

    def word_count(self, text: str) -> None:
        if self.open and self.cells:
            self.cells[-1] += len(text.split(maxsplit=1))

    def finish_row(self, blocks: list[Block]) -> bool:
        n = len(blocks) - self.start
        if not self.open or not 4 <= len(self.cells) <= 13:
            return False
        self.open = False
        if not self.width:
            if not n and not self.logos:
                self.logos = len(self.cells)
                return True
            if (n != 1 or len(blocks[-1].text) > 420 or not all(self.cells)
                    or (self.logos and self.logos != len(self.cells))):
                return False
            choices = _SCALE.findall(blocks[-1].text)
            if len(choices) != 1:
                return False
            scale = re.split(r"\s*/\s*", choices[0].casefold())
            self.scale = set(scale)
            if len(self.scale) != len(scale):
                return False
            self.width = len(self.cells)
        else:
            if (self.width != len(self.cells) or n not in {1, 2} or not self.cells[0]
                    or any(value != 1 for value in self.cells[1:]) or len(blocks[-1].text) > 480):
                return False
            parts = blocks[-1].text.casefold().split()
            if n == 2:
                name = blocks[-2].text.casefold()
            else:
                name = " ".join(parts[:1 - self.width])
                parts = parts[1 - self.width:]
            if (not 1 <= len(name) <= 100 or not any(c.isalpha() for c in name)
                    or name in self.names or len(parts) != self.width - 1 or not self.scale.issuperset(parts)):
                return False
            self.names.add(name)
            self.patterns.add(tuple(parts))
            self.values.append(len(blocks) - 1)
            self.rows += 1
        self.start = len(blocks)
        return True

    def finish(self, blocks: list[Block]) -> None:
        if (self.open or self.start != len(blocks) or self.rows < 3 or len(self.patterns) < 2
                or not self.scale.issubset({v for pattern in self.patterns for v in pattern})):
            return
        header = blocks[self.first]
        mark = header.article
        if not mark or any(not b.article or b.article.box or b.kind != "table"
                           for b in blocks[self.first:]):
            return
        box = "rating_grid", len(blocks) - self.first
        blocks[self.first] = replace(header, article=replace(mark, box=box))
        for i in self.values:
            b = blocks[i]
            if b.article:
                blocks[i] = replace(b, article=replace(b.article, box=("rating_value", self.width - 1)))


def rating_values(rows: list[_Observed], decisions: list[Decision],
                  span: tuple[int, int], blocked: set[int]) -> set[int]:
    """Different row labels can legitimately have exactly the same ratings."""
    first, last = span
    found = set()
    for i in range(first, last):
        b = rows[i].block
        m = b.article
        if not m or not m.box or m.box[0] != "rating_grid" or decisions[i].action != "keep":
            continue
        end = i + m.box[1]
        if end > last + 1 or not 4 <= m.box[1] <= 129:
            continue
        cells = set()
        for j in range(i, end):
            d = decisions[j]
            x, mark = d.block, d.block.article
            if (j in blocked or not mark or not (m.scope or m.main)
                    or (x.region, mark.scope, mark.main) != (b.region, m.scope, m.main)
                    or x.kind != "table" or x.link_ratio or x.literal_spans or x.math_images or x.notation
                    or d.masks or mask(x.text)[1] or mark.hint or mark.interactive or mark.figure
                    or mark.widget or mark.paper or mark.publication or len(x.text) > 480
                    or set(rows[j].flags) - {"short", "no_terminal", "repetitive"}):
                break
            if d.action == "keep":
                continue
            if (not mark.box or mark.box[0] != "rating_value"
                    or d.reasons not in {("loop",), ("block_copy",)}):
                break
            cells.add(j)
        else:
            anchors = {rows[k].block.text for k in range(max(first, i - 24), min(end + 24, last + 1))
                       if not i <= k < end and k not in blocked and rows[k].dense and not rows[k].flags
                       and decisions[k].reasons == ("prose",) and decisions[k].action == "keep"
                       and (parent := rows[k].block.article) and rows[k].block.region == b.region
                       and (parent.main, parent.scope) == (m.main, m.scope)}
            if len(anchors) >= 2:
                found.update(cells)
    return found


def table_labels(rows: list[_Observed], decisions: list[Decision],
                 span: tuple[int, int] | None, blocked: set[int]) -> set[int]:
    """Keep a few linked fields only inside a table supported by real article text."""
    found = set()
    first, last = span or (0, len(rows) - 1)
    for i in range(first + 1, last):
        mark = rows[i].block.article
        if not mark or not mark.box or mark.box[0] != "data_table":
            continue
        end = i + mark.box[1]
        if (end > last or rows[i - 1].block.kind != "heading" or decisions[i - 1].action != "keep"
                or rows[i - 1].block.link_ratio or not 4 <= mark.box[1] <= 512):
            continue
        if any(not (m := rows[j].block.article) or m.scope != mark.scope or m.main != mark.main
               or rows[j].block.region != rows[i].block.region for j in (i - 1, end)):
            continue
        before = [j for j in range(max(first, i - 6), i - 1)
                  if j not in blocked and rows[j].dense and decisions[j].action == "keep"
                  and rows[j].block.kind == "paragraph" and rows[j].block.region == rows[i].block.region
                  and rows[j].block.article and rows[j].block.article.main == mark.main
                  and rows[j].block.article.scope == mark.scope]
        if not before:
            continue
        if span is None:
            # Two heavy links can cancel a short introduction. Require both neighbors.
            if (before[-1] != i - 2 or not rows[end].dense or decisions[end].action != "keep"
                    or rows[end].block.kind != "paragraph" or rows[end].block.text == rows[i - 2].block.text
                    or rows[end].flags or rows[i - 2].flags or end in blocked):
                continue
        titles = []
        descriptions = set()
        for j in range(i, end):
            row, d = rows[j], decisions[j]
            b, m = row.block, row.block.article
            if (j in blocked or b.kind != "table" or not m or m.hint or m.publication or m.figure
                    or m.interactive or m.widget or row.masks or b.literal_spans or b.notation or b.math_images
                    or len(b.text) > 500 or set(row.flags) - {"short", "no_terminal", "link_heavy"}
                    or mask(b.text)[1]):
                break
            if b.link_ratio:
                if _LINK_PROMPT.search(b.text) or _ACTION.search(b.text):
                    break
                if d.reasons in {("linked_structure",), ("web_ui",)}:
                    if row.words > 18 or len(b.text) > 140 or not any(c.isalpha() for c in b.text):
                        break
                    titles.append(j)
            elif d.action == "keep" and row.words >= 4:
                descriptions.add(b.text)
        else:
            if (len(descriptions) >= 2 and len(titles) * 3 <= end - i
                    and len(titles) == len({rows[j].block.text.casefold() for j in titles})):
                found.update(titles)
    return found
