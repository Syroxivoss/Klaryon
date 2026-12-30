"""Bounded, presentation-only reading of common mathematical expressions in HTML."""

from __future__ import annotations

from dataclasses import dataclass, field
import re


_ATOMS = {"mi", "mn", "mo", "mtext"}
_ROWS = {"math", "mrow", "mstyle"}
_ARITY = {"mfrac": 2, "mroot": 2, "msup": 2, "msub": 2, "msubsup": 3, "semantics": 1,
          "munder": 2, "munderover": 3}
_GRID = {"mtable": "mtr", "mtr": "mtd"}
_LIMITS = {"munder", "munderover"}
_POSITIONAL = _GRID.keys() | (_ARITY.keys() - {"semantics"}) | {"mfenced", "mtd"}
_LARGE = frozenset("∑∏∐⋃⋂∫∬∭∮")
_FENCES = {"()", "[]", "{}", "(]", "[)", "||", "‖‖", "⌊⌋", "⌈⌉", "⟨⟩"}
_SUPPORTED = _ATOMS | _ROWS | _ARITY.keys() | _GRID.keys() | {"msqrt", "mspace", "mfenced", "mtd"}
_OMIT = {"annotation", "annotation-xml", "mphantom"}
_MAX_LEVELS = 48
_MAX_NODES = 2048
_MAX_TEXT = 32768


@dataclass(slots=True)
class _Part:
    name: str
    attributes: dict[str, str] = field(default_factory=dict)
    children: list[str] = field(default_factory=list)
    data: list[str] = field(default_factory=list)
    grid: tuple[int, int] | None = None
    single: str | None = None

    def accept(self, child: _Part, value: str) -> bool:
        """Check structural slots before spacing or omitted children can shift them."""
        tag = self.name
        if not value:
            return tag not in _POSITIONAL or tag == "mtd"
        if tag == "mtr" and not self.children:
            self.single = value
        elif tag == "mtable":
            columns = len(child.children)
            if self.grid and columns != self.grid[1]:
                return False
            self.grid = len(self.children) + 1, columns
            if self.grid == (1, 1) and self.attributes.get("displaystyle") == "true":
                self.single = child.single
        elif tag == "math" and child.name == "mtable" and child.grid == (1, 1):
            self.single = child.single
        elif tag in {"mfenced", "mrow", "mstyle"}:
            if child.name in {"mtable", "mrow", "mstyle"} and not self.children:
                self.grid = child.grid
            else:
                self.grid = None
        if tag in _LIMITS:
            if not self.children:
                if child.name != "mo" or value not in _LARGE:
                    return False
            elif (child.name not in {"mi", "mn", "mrow", "msub", "msup", "msubsup"}
                  or not any(c.isalnum() or c == "∞" for c in value)):
                return False
        self.children.append(value)
        return True

    def fenced(self) -> str | None:
        opening = self.attributes.get("open", "(").strip()
        closing = self.attributes.get("close", ")").strip()
        raw = self.attributes.get("separators", ",")
        if len(raw) > 64:
            return None
        separators = "".join(raw.split())
        if not set(separators).issubset(",;|"):
            return None
        if opening == "{" and not closing:
            # A left brace around two columns can express cases. Keep the grid
            # explicit without inferring which cell is a value or a condition.
            if self.grid and self.grid[0] >= 2 and self.grid[1] == 2:
                return f"left_brace({self.children[0]})"
            return None
        if len(opening) != 1 or len(closing) != 1 or opening + closing not in _FENCES:
            return None
        pieces = [opening, self.children[0]]
        for i, value in enumerate(self.children[1:]):
            if separators:
                pieces.append(separators[min(i, len(separators) - 1)])
            pieces.extend((" ", value))
        pieces.append(closing)
        return "".join(pieces)

    def render(self) -> str | None:
        """Keep grouping explicit. Reject incomplete or ambiguous operators."""
        tag, parts = self.name, self.children
        direct = " ".join("".join(self.data).split())
        if tag in _ATOMS:
            # Some publishers encode nonbreaking spacing as an operator token.
            if tag == "mo" and not parts and not direct and any("\u00a0" in s for s in self.data):
                return ""
            if parts or not direct:
                return None
            return direct.replace("\u2062", "×")
        if tag == "mspace" and not direct and not parts:
            return ""
        if direct or not parts or (tag in _ARITY and len(parts) != _ARITY[tag]):
            return None
        # A displayed equation may use one cell purely for alignment. Only
        # unwrap that cell if it is the entire presentation of the formula.
        if tag == "math" and len(parts) == 1 and self.single:
            return self.single
        if tag == "mfenced":
            return self.fenced()
        if tag == "mtable":
            return "table(" + ", ".join(parts) + ")"
        if tag == "mtr":
            return "row(" + ", ".join(f"({value})" for value in parts) + ")"
        if tag in _ROWS or tag in {"semantics", "mtd"}:
            return " ".join(parts)
        if tag == "mfrac":
            return f"({parts[0]})/({parts[1]})"
        if tag == "msqrt":
            return "sqrt(" + " ".join(parts) + ")"
        if tag == "mroot":
            return f"root({parts[1]}, {parts[0]})"
        if tag in {"msup", "msub", "msubsup", "munder", "munderover"}:
            base = parts[0]
            if not base.isalnum():
                base = f"({base})"
            sub = "" if tag == "msup" else f"_({parts[1]})"
            sup = "" if tag in {"msub", "munder"} else f"^({parts[-1]})"
            return base + sub + sup
        return None


class Formula:
    """One MathML element. Hidden branches never enter the diagnostic fallback."""

    def __init__(self):
        self.frames = [_Part("math")]
        self.visible: list[str] = []
        self.size = self.nodes = self.nested = self.mute_depth = 0
        self.muted = ""
        self.invalid = False

    def start(self, tag: str, fields: dict[str, str], *, hidden: bool, empty: bool) -> None:
        if self.muted:
            self.nested += tag == "math"
            self.mute_depth += tag == self.muted and not empty
            return
        if tag in _OMIT or hidden:
            if self.frames[-1].name in _POSITIONAL:
                self.invalid = True
            if not empty:
                self.nested += tag == "math"
                self.muted = tag
                self.mute_depth = 1
            return
        self.nested += tag == "math"
        self.nodes += 1
        # A zero-width line can mean a binomial coefficient. Guessing division
        # when custom line thickness is present could invert the meaning.
        parent = self.frames[-1]
        if (tag not in _SUPPORTED or tag == "math" or empty
                or tag == "mfrac" and "linethickness" in fields
                or self.nodes > _MAX_NODES or len(self.frames) >= _MAX_LEVELS):
            self.invalid = True
        if parent.name in _GRID and (_GRID[parent.name] != tag or len(parent.children) >= 16):
            self.invalid = True
        if (tag == "mtr" and parent.name != "mtable") or (tag == "mtd" and parent.name != "mtr"):
            self.invalid = True
        if tag == "mtable" and (any(p.name == "mtable" for p in self.frames)
                                or any(a in fields for a in ("frame", "rowlines", "columnlines"))):
            self.invalid = True
        if tag == "mtd" and any(fields.get(a, "1") != "1" for a in ("rowspan", "columnspan", "colspan")):
            self.invalid = True
        if tag in _LIMITS and any(fields.get(a, "false") != "false" for a in ("accentunder", "accent")):
            self.invalid = True
        if not self.invalid:
            self.frames.append(_Part(tag, fields))

    def data(self, data: str) -> None:
        if self.muted:
            return
        if data and not data.isspace():
            self.visible.append(data)
        self.size += len(data)
        if self.size > _MAX_TEXT:
            self.invalid = True
        if not self.invalid:
            self.frames[-1].data.append(data)

    def end(self, tag: str) -> None:
        if tag == "math" and self.nested:
            self.nested -= 1
        if self.muted:
            if tag == self.muted:
                self.mute_depth -= 1
                if not self.mute_depth:
                    self.muted = ""
            return
        if self.invalid:
            return
        if len(self.frames) == 1 or tag != self.frames[-1].name:
            self.invalid = True
            return
        child = self.frames.pop()
        value = child.render()
        if value is None or not self.frames[-1].accept(child, value):
            self.invalid = True

    def finish(self, complete: bool) -> tuple[str, str]:
        if complete and not self.invalid and not self.muted and len(self.frames) == 1:
            value = self.frames[0].render()
            if value:
                return value, "mathml"
        return " ".join(self.visible), "unresolved_math"


_MATH_GROUPS = {
    "equation", "inline-formula", "disp-formula", "display-formula", "math-formula",
    "inline-math", "display-math", "math-inline", "math-display", "mwe-math-element",
}
_MATH_IMAGES = {
    "math-image", "equation-image", "math-equation", "inline-formula", "display-formula",
    "mwe-math-fallback-image-inline", "mwe-math-fallback-image-display",
}


def _classes(fields: dict[str, str]) -> set[str]:
    return set(fields.get("class", "").lower().replace("_", "-").split())


def _math_role(fields: dict[str, str]) -> bool:
    return "role" in fields and fields["role"].strip().lower() == "math"


class FormulaImages:
    """Match explicit formula images to a presentation fallback in the same block."""

    def __init__(self):
        self.counts: dict[object | None, int] = {}
        self.alternatives: set[object] = set()
        self.standalone = 0
        self.positions: list[tuple[object | None, int]] = []

    @staticmethod
    def group(tag: str, fields: dict[str, str], parent: object | None) -> object | None:
        # A wrapper can contain the image before or after a MathML representation.
        if (tag in {"inline-formula", "disp-formula"} or _math_role(fields)
                or "class" in fields and tag in {"p", "span", "div", "picture"} and _MATH_GROUPS & _classes(fields)):
            return object()
        return parent

    def image(self, group: object | None, fields: dict[str, str], position: int) -> bool:
        classes = _classes(fields)
        if not (_math_role(fields) or classes & _MATH_IMAGES or
                group is not None and (not classes or classes & {"inline-graphic", "graphic", "formula"})):
            return False
        self.counts[group] = self.counts.get(group, 0) + 1
        if len(self.positions) <= 64:
            self.positions.append((group, position))
        return True

    def take(self) -> tuple[int, tuple[int, ...]]:
        # Only suppress a single fallback image with local structured evidence.
        if not self.counts:
            self.alternatives.clear()
            return 0, ()

        def missing(key: object | None) -> bool:
            return self.counts[key] != 1 or key not in self.alternatives

        n = sum(count for key, count in self.counts.items() if missing(key))
        positions = ()
        if n and len(self.positions) <= 64:
            positions = tuple(index for key, index in self.positions if missing(key))
        self.positions.clear()
        self.counts.clear()
        self.alternatives.clear()
        return n, positions


@dataclass(slots=True)
class MathImageAudit:
    """Text-free counts. Standalone images have no extracted block to attach to."""

    images: int = 0
    standalone: int = 0
    blocks: int = 0
    documents: int = 0
    retained_blocks: int = 0
    written_documents: int = 0

    def observe(self, rows: list[dict], standalone: int, written: bool) -> bool:
        if type(standalone) is not int or standalone < 0:
            raise ValueError("Invalid standalone math image count")
        total = standalone
        for row in rows:
            count = row.get("math_images", 0)
            signals = row.get("signals", ())
            if (type(count) is not int or count < 0 or not isinstance(signals, (tuple, list))
                    or ("math_images" in row) != bool(count)
                    or signals.count("math_image") != int(bool(count))):
                raise ValueError("Inconsistent math image count")
            if count:
                total += count
                self.blocks += 1
                self.retained_blocks += written and row["action"] in {"keep", "partial"}
        if total:
            self.images += total
            self.standalone += standalone
            self.documents += 1
            self.written_documents += written
        return total > 0


# Restrict HTML script notation to short, adjacent scientific forms. Linked
# references, styled citations and ordinal suffixes stay on the ordinary path.
_INDEX = re.compile(r"[+−-]?[0-9]{1,5}")
_LABEL = re.compile(r"[A-ZΑ-Ω][A-ZΑ-Ω0-9]{0,7}|[a-zα-ω]")
_VARIABLE = re.compile(r"(?<!\w)[A-Za-zΑ-Ωα-ω]\Z")
_BASE = re.compile(r"(?:(?<![\w.])(?:[A-Za-zΑ-Ωα-ω]|[0-9]{1,3}(?:[.,][0-9]{1,5})?|"
                   r"[A-Z]{2,5}|[A-Z][a-z])|(?<![^\W\d_])(?:[cmknµμ]?m|[GkM]?Hz|mol|kg|s))\Z")


def script_marker(tag: str, chunks: list[str], index: int, literal: bool) -> str | None:
    content = "".join(chunks[index:])
    number = _INDEX.fullmatch(content)
    if not number and (tag != "sub" or not _LABEL.fullmatch(content)):
        return None
    attached = literal and chunks[index - 1].startswith("_(" if tag == "sup" else "^(")
    # A word can be split across inline elements. Only inspect its short suffix.
    prior = ""
    while index and len(prior) < 12:
        index -= 1
        prior = chunks[index][-12:] + prior
    if not attached and not (_BASE if number else _VARIABLE).search(prior):
        return None
    return ("^" if tag == "sup" else "_") + f"({content})"
