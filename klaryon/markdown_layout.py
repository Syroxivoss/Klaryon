"""Optional HTML layout sidecar. All block selection stays in the ordinary reader."""
from __future__ import annotations

from dataclasses import dataclass, field
import re

from .html import _Blocks, _HEADINGS, _collapse_literals
from .math_markdown import MarkdownFormula


_LANGUAGE = re.compile(r"(?:lang|language)-([a-zA-Z][a-zA-Z0-9_+#.-]{0,31})\Z", re.ASCII)
_LAYOUT = _HEADINGS | {"ol", "ul", "li", "table", "tr", "td", "th", "pre", "code", "kbd", "samp", "math", "br"}
_MAX_DEPTH = 16


def _number(value: str) -> int | None:
    value = value.strip()
    return int(value) if re.fullmatch(r"[+-]?[0-9]{1,9}", value) else None


@dataclass(slots=True, eq=False)
class Listing:
    ordered: bool
    start: int | None = None
    step: int = 1
    count: int = 0
    next_value: int | None = None

    def item(self, value: int | None) -> Item:
        self.count += 1
        if value is not None:
            self.next_value = value
        elif self.count == 1:
            self.next_value = self.start
        number = self.next_value
        if number is not None:
            self.next_value += self.step
        return Item(self, number, self.count)


@dataclass(slots=True, eq=False)
class Item:
    listing: Listing
    number: int | None
    ordinal: int

    def marker(self) -> str:
        if not self.listing.ordered:
            return "- "
        n = self.number
        if n is None:
            n = self.ordinal if self.listing.step == 1 else self.listing.count + 1 - self.ordinal
        return f"{n}. "


@dataclass(slots=True, eq=False)
class Cell:
    heading: bool
    width: int
    height: int


@dataclass(slots=True, eq=False)
class Row:
    table: object
    cells: list[Cell] = field(default_factory=list)


@dataclass(slots=True)
class Part:
    cell: Cell
    start: int
    stop: int


@dataclass(slots=True)
class Literal:
    kind: str
    formula: str = ""
    source: str = ""
    display: bool = False


@dataclass(slots=True)
class Layout:
    level: int = 0
    quotes: int = 0
    items: tuple[Item, ...] = ()
    language: str = ""
    literals: tuple[Literal | None, ...] = ()
    row: Row | None = None
    parts: tuple[Part, ...] = ()
    breaks: tuple[int, ...] = ()


class LayoutReader(_Blocks):
    """Record only presentation facts. Do not change text, links, spans or block IDs."""

    def __init__(self, *, article_body: bool):
        super().__init__(article_body=article_body, preserve_math=True)
        self.layout: list[Layout] = []
        self._plain = Layout()
        self._lists: dict[int, Listing] = {}
        self._items: dict[int, Item] = {}
        self._tables: dict[int, object] = {}
        self._rows: dict[int, Row] = {}
        self._cells: dict[int, Cell] = {}
        self._starts: list[tuple[int, Cell]] = []
        self._breaks: list[int] = []
        self._language: dict[int, str] = {}
        self._literal: dict[object, Literal] = {}

    def _at(self, *tags: str) -> int:
        return max((self.positions[t][-1] for t in tags if t in self.positions), default=0)

    def _row(self) -> Row | None:
        table = self._at("table")
        tr = self._at("tr")
        return self._rows.get(id(self.stack[max(table, tr)])) if table else None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        previous = self.stack[-1]
        was_math = self.formula is not None
        before = len(self.chunks)
        super().handle_starttag(tag, attrs)
        if tag not in _LAYOUT:
            return
        frame = self.stack[-1]
        if tag == "math" and self.formula is not None and not was_math:
            self.formula = MarkdownFormula(dict(attrs).get("display") == "block")
            return
        if tag == "br":
            if self._starts and len(self.chunks) > before and self.chunks[-1] == " ":
                self._breaks.append(before)
            return
        if frame is previous or frame.hidden or frame.tag != tag or self.formula is not None:
            return
        key = id(frame)
        fields = {k: v or "" for k, v in attrs}
        if tag in {"ul", "ol"}:
            self._lists[key] = Listing(tag == "ol", _number(fields.get("start", "")),
                                       -1 if "reversed" in fields else 1)
        elif tag == "li":
            owner = self._at("ol", "ul")
            listing = self._lists.get(id(self.stack[owner])) or Listing(False)
            self._items[key] = listing.item(_number(fields.get("value", "")))
        elif tag == "table":
            self._tables[key] = object()
            self._rows[key] = Row(self._tables[key])
        elif tag == "tr" and "table" in self.positions:
            table = self._tables.get(id(self.stack[self._at("table")]))
            if table is not None:
                self._rows[key] = Row(table)
        elif tag in {"td", "th"} and (row := self._row()):
            width = _number(fields.get("colspan", "")) or 1
            height = _number(fields.get("rowspan", "")) or 1
            header = tag == "th" and fields.get("scope", "").lower() not in {"row", "rowgroup"}
            cell = Cell(header or self._at("thead") > self._at("table"), width, height)
            self._cells[key] = cell
            row.cells.append(cell)
            self._starts.append((len(self.chunks), cell))
        if tag in {"pre", "code"}:
            owner = self._at("pre") or self._at("code")
            scope = id(self.stack[owner])
            if frame is self.stack[owner]:
                self._language[scope] = ""
            for label in fields.get("class", "").split():
                if match := _LANGUAGE.fullmatch(label):
                    self._language[scope] = match[1]
                    break
        if tag in {"code", "kbd", "samp"} and frame.literal is not None and frame.literal is not previous.literal:
            self._literal[frame.literal] = Literal("code")

    def handle_data(self, data: str) -> None:
        if not self._starts and "table" in self.positions and not self.stack[-1].hidden:
            # A paragraph inside a cell can start a fresh block in the same row.
            pos = self._at("td", "th")
            if pos > self._at("table") and (cell := self._cells.get(id(self.stack[pos]))):
                self._starts.append((0, cell))
        super().handle_data(data)

    def _finish_formula(self, complete: bool) -> None:
        formula = self.formula
        if isinstance(formula, MarkdownFormula):
            source, label = formula.finish(complete)
            if label == "mathml":
                super()._finish_formula(complete)
                token = self.literals.get(len(self.chunks) - 1)
                if token is not None:
                    self._literal[token] = Literal("math", formula.tex(), source, formula.display)
                return
        super()._finish_formula(complete)

    def _marks(self) -> tuple[Literal | None, ...]:
        # Mirrors the distinct outer literal identities in _collapse_literals.
        previous = None
        tokens = []
        for i, chunk in enumerate(self.chunks):
            if not chunk or chunk.isspace():
                continue
            owner = self.literals.get(i)
            if owner is not None and owner is not previous:
                tokens.append(self._literal.get(owner))
            previous = owner
        return tuple(tokens)

    def _shape(self) -> Layout:
        if (self.stack[-1].kind == "paragraph" and not self._starts and not self.literals
                and "li" not in self.positions and "blockquote" not in self.positions):
            return self._plain
        level = self._at(*_HEADINGS) if self.stack[-1].kind == "heading" else 0
        items = tuple(item for i in self.positions.get("li", ())[-_MAX_DEPTH:]
                      if (item := self._items.get(id(self.stack[i]))))
        layout = Layout(
            level=int(self.stack[level].tag[1]) if level else 0,
            quotes=min(_MAX_DEPTH, len(self.positions.get("blockquote", ()))),
            items=items,
            language=self._language.get(id(self.stack[self._at("pre", "code")]), ""),
            literals=self._marks() if self.literals else (),
        )
        if self._starts and (row := self._row()):
            points = dict.fromkeys([i for i, _ in self._starts] + self._breaks, -1)
            text, _ = _collapse_literals(self.chunks, {}, points)
            offsets = [points[i] for i, _ in self._starts] + [len(text)]
            layout.row = row
            layout.parts = tuple(Part(cell, offsets[i], offsets[i + 1])
                                 for i, (_, cell) in enumerate(self._starts))
            layout.breaks = tuple(points[i] for i in self._breaks)
        return layout

    def _flush(self) -> None:
        shape = self._shape() if self.chunks else None
        self._starts.clear()
        self._breaks.clear()
        before = len(self.blocks)
        super()._flush()
        if len(self.blocks) > before:
            self.layout.append(shape or Layout())
