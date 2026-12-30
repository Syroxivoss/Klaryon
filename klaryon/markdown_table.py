"""Bounded Markdown grids for selected rows, with explicit empty slots."""
from __future__ import annotations

from dataclasses import dataclass, field

from .markdown_inline import inline
from .markdown_layout import Cell, Layout, Row
from .quality import Decision, _normalize_prose
from .types import Block


_MAX_COLUMNS = 128
_MAX_SLOTS = 65536


def _rebase(source: Block, block: Block, shape: Layout, mask_contacts: bool) -> dict[int, int] | None:
    """Rebase offsets only when the normalized pieces reproduce the exact safe text."""
    points = {i for part in shape.parts for i in (part.start, part.stop)}
    points.update(shape.breaks)
    if source.text == block.text:
        return dict(zip(points, points))
    parts = []
    result = {}
    previous = offset = 0
    for point in sorted(points | {len(source.text)}):
        part, _ = _normalize_prose(source.text[previous:point], mask_contacts)
        parts.append(part)
        offset += len(part)
        result[point] = offset
        previous = point
    return result if "".join(parts) == block.text else None


def _safe_cell(value: str) -> str:
    return value.replace("|", r"\|").replace("\n", "<br>")


def _segment(block: Block, shape: Layout, start: int, end: int) -> str:
    while start < end and block.text[start].isspace():
        start += 1
    while start < end and block.text[end - 1].isspace():
        end -= 1
    if start == end:
        return ""
    return _safe_cell(inline(block, shape, start, end, in_cell=True))


@dataclass(slots=True)
class Table:
    identity: object
    rows: dict[Row, dict[Cell, list[str]]] = field(default_factory=dict)
    fallback: list[str] = field(default_factory=list)
    invalid: bool = False

    def add(self, source: Block, decision: Decision, shape: Layout, mask_contacts: bool) -> None:
        row = shape.row
        assert row is not None and row.table is self.identity
        block = decision.block
        self.fallback.append(" ".join(inline(block, shape, a, b, in_cell=True)
                                      for a, b in decision.retained_ranges()))
        if (self.invalid or decision.action != "keep" or block.kind == "code" or not shape.parts
                or shape.parts[0].start != 0 or shape.parts[-1].stop != len(source.text)
                or len(row.cells) > _MAX_COLUMNS):
            self.invalid = True
            return
        offsets = _rebase(source, block, shape, mask_contacts)
        if offsets is None:
            self.invalid = True
            return
        values = self.rows.setdefault(row, {})
        breaks = iter(shape.breaks)
        cut = next(breaks, None)
        for part in shape.parts:
            cell = values.setdefault(part.cell, [])
            start = offsets[part.start]
            while cut is not None and cut <= part.stop:
                if value := _segment(block, shape, start, offsets[cut]):
                    cell.append(value)
                start = offsets[cut]
                cut = next(breaks, None)
            if value := _segment(block, shape, start, offsets[part.stop]):
                cell.append(value)

    def _grid(self) -> list[list[str]] | None:
        """Keep merged values once. Never guess a column or expand an unbounded span."""
        occupied: dict[int, int] = {}
        grid = []
        width = 0
        for index, (row, values) in enumerate(self.rows.items()):
            fields = []
            if values.keys() - set(row.cells):
                return None
            for cell in row.cells:
                while occupied.get(len(fields), 0) > index:
                    fields.append("")
                if (not 1 <= cell.width <= _MAX_COLUMNS or not 1 <= cell.height <= _MAX_COLUMNS
                        or len(fields) + cell.width > _MAX_COLUMNS):
                    return None
                for col in range(len(fields), len(fields) + cell.width):
                    if occupied.get(col, 0) > index:
                        return None
                    occupied[col] = index + cell.height
                fields.append("<br>".join(values.get(cell, ())))
                fields.extend([""] * (cell.width - 1))
            width = max(width, len(fields))
            if not width or width * len(self.rows) > _MAX_SLOTS:
                return None
            grid.append(fields)
        if not grid:
            return None
        first = next(iter(self.rows))
        if not all(c.heading for c in first.cells):
            grid.insert(0, [])
        grid.insert(1, ["---"] * width)
        for fields in grid:
            fields.extend([""] * (width - len(fields)))
        return grid

    def render(self) -> str:
        grid = None if self.invalid else self._grid()
        if not grid:
            return "\n\n".join(self.fallback)
        return "\n".join("| " + " | ".join(row) + " |" for row in grid)
