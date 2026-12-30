"""Offline extraction of one journal article from a conservative JATS subset."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from xml.etree.ElementTree import Element

from .html import _collapse_literals
from .jats_xml import mathml, parse_article
from .types import Block, JournalCounts

_SKIP = {"#foreign", "#hidden", "script", "style", "object-id", "article-id", "uri-id", "alt-text",
         "long-desc", "graphic", "inline-graphic", "media", "sub-article", "response",
         "annotation", "annotation-xml", "supplementary-material-id"}
_FORMULAS = {"inline-formula", "disp-formula", "math", "tex-math"}
_SECONDARY = {"fig", "fig-group", "table-wrap", "table-wrap-group", "table",
              "supplementary-material", "fn", "fn-group", "ref-list", "ack"}
_EMBEDDED = {"list", "def-list", "disp-quote", "boxed-text", "preformat", "verse-group"}
_CONTAINERS = {"body", "sec", "abstract", "back", "app", "app-group", "boxed-text", "caption",
               "notes", "fn-group", "fig-group", "table-wrap-group", "disp-formula-group",
               "list", "def-list", "def-item", "def", "disp-quote", "verse-group", "ref-list",
               "ack", "statement", "speech", "permissions", "floats-group", "table-wrap-foot"}
_SCRIPT_TEXT = {"italic", "bold", "roman", "styled-content", "named-content", "xref", "sc"}
_LITERAL = {"monospace", "code", "inline-quote", "preformat", "uri", "email"}
_REVIEW = {"ack": "credits", "fn-group": "note", "ref-list": "reference",
           "supplementary-material": "supplement", "permissions": "publication",
           "table-wrap-foot": "note", "notes": "note", "app-group": "supplement",
           "app": "supplement", "back": "note"}


def _choice(parent: Element) -> Element | None:
    """Select one supported representation without combining its alternatives."""
    for tag in ("math", "table", "inline-formula", "disp-formula", "fig",
                "table-wrap", "mixed-citation", "element-citation", "p", "textual-form"):
        item = parent.find(tag)
        if item is not None:
            return item
    return None


def _supplements_only(section: Element) -> bool:
    """Recognize an untyped section with files but no primary content."""
    return (not section.get("sec-type", "").strip() and not (section.text or "").strip()
            and section.find("supplementary-material") is not None
            and all(child.tag in {"title", "label", "supplementary-material", "#hidden"}
                    and not (child.tail or "").strip() for child in section))


def _rows(table: Element) -> Iterator[Element]:
    """Visit only this table's rows. Nested tables own separate rows."""
    for child in table:
        if child.tag == "tr":
            yield child
        elif child.tag in {"thead", "tbody", "tfoot"}:
            yield from child.findall("tr")


@dataclass(slots=True)
class _Text:
    kind: str
    review: str = ""
    chunks: list[str] = field(default_factory=list)
    literals: dict[int, object] = field(default_factory=dict)
    notation: dict[str, None] = field(default_factory=dict)
    deferred: list[Element] = field(default_factory=list)
    after_formula: bool = False
    images: int = 0

    def add(self, data: str | None, literal: object | None = None) -> None:
        if not data:
            return
        if self.after_formula and data[0].isalnum():
            self.chunks.append(" ")
        self.after_formula = False
        if literal is not None:
            self.literals[len(self.chunks)] = literal
        self.chunks.append(data)

    def expression(self, text: str, label: str) -> None:
        self.notation[label] = None
        if not text:
            self.add(" ")
            return
        if self.chunks and (self.after_formula or self.chunks[-1][-1:].isalnum()):
            self.add(" ")
        self.add(text, object())
        self.after_formula = True

    def block(self) -> Block | None:
        if self.kind == "code":
            value, spans = "".join(self.chunks).strip("\n"), ()
        else:
            value, spans = _collapse_literals(self.chunks, self.literals)
        if not value.strip():
            return None
        return Block(value, kind=self.review or self.kind, region="journal" if self.review else "journal_body",
                     literal_spans=spans, notation=tuple(self.notation), math_images=self.images)


class _Article:
    def __init__(self):
        self.blocks: list[Block] = []
        self.counts = Counter()
        self.standalone = 0

    def flush(self, line: _Text) -> None:
        block = line.block()
        if block is not None:
            self.blocks.append(block)
        else:
            self.standalone += line.images
        # Footnotes and figures embedded in prose follow the complete paragraph.
        for entry in line.deferred:
            self.visit(entry)
        line.chunks.clear()
        line.literals.clear()
        line.notation.clear()
        line.deferred.clear()
        line.after_formula = False
        line.images = 0

    def formula(self, element: Element, line: _Text) -> None:
        self.counts["formulas"] += 1
        target = element
        group = element.find("alternatives")
        if group is not None:
            target = group
        candidates = [target] if target.tag == "math" else target.findall("math")
        value, status = "", "unresolved_math"
        if len(candidates) == 1:
            value, status = mathml(candidates[0])
        elif not candidates:
            # Plain text inside a formula wrapper is still unverified. Never
            # append hidden TeX, graphics, resource names or other encodings.
            available = [target.text or ""] if target.tag != "tex-math" else []
            for child in target:
                if child.tag in _SCRIPT_TEXT and all(n.tag in _SCRIPT_TEXT for n in child.iter()):
                    available.append("".join(child.itertext()))
                available.append(child.tail or "")
            value = " ".join("".join(available).split())
        if status == "unresolved_math":
            self.counts["unresolved"] += 1
            line.images += sum(child.tag in {"graphic", "inline-graphic"} for child in target)
        number = (element.findtext("label") or "").strip()
        line.expression(" ".join(x for x in (value, number) if x), status)

    def inline(self, element: Element, line: _Text, literal: object | None = None) -> None:
        line.add(element.text, literal)
        for item in element:
            tag = item.tag
            if tag in _SKIP or tag == "break":
                line.add(" ")
            elif tag in _FORMULAS:
                self.formula(item, line)
            elif tag in _SECONDARY:
                line.deferred.append(item)
            elif tag in _EMBEDDED:
                self.flush(line)
                self.visit(item, line.kind, line.review)
            elif tag in {"alternatives", "citation-alternatives"}:
                if element.tag == "ref":
                    line.add(" ")
                selected = _choice(item)
                if selected is None:
                    line.add(" ")
                elif selected.tag in _FORMULAS:
                    self.formula(selected, line)
                elif selected.tag in _SECONDARY:
                    line.deferred.append(selected)
                else:
                    self.inline(selected, line, literal)
            elif tag in {"sup", "sub"} and all(n.tag in _SCRIPT_TEXT for n in item.iter() if n is not item):
                value = " ".join("".join(item.itertext()).split())
                if value:
                    line.add(("^(" if tag == "sup" else "_(") + value + ")", object())
                    line.notation["jats_superscript" if tag == "sup" else "jats_subscript"] = None
            else:
                separate = (element.tag in {"element-citation", "person-group", "name", "ref"}
                            or tag in {"p", "label", "license-p"})
                if separate:
                    line.add(" ")
                self.inline(item, line, object() if tag in _LITERAL else literal)
            line.add(item.tail, literal)

    def mixed(self, entry: Element, kind: str, review: str, label: Element | None = None) -> None:
        line = _Text(kind, review)
        if label is not None:
            self.inline(label, line)
            line.add(" ")
        self.inline(entry, line)
        self.flush(line)

    def table(self, node: Element) -> None:
        self.counts["tables"] += 1
        table = node
        if node.tag == "table-wrap":
            self.caption(node, "caption")
            table = node.find("table")
            if table is None:
                table = node.find("alternatives/table")
        if table is not None:
            # Keep each row together for review. A spanned cell may refer to
            # several rows, so these are excerpts rather than inferred records.
            for row in _rows(table):
                line = _Text("table", "table")
                for cell in row:
                    if cell.tag in {"th", "td"}:
                        if line.chunks:
                            line.add(" | ")
                        self.inline(cell, line)
                self.flush(line)
        for foot in node.findall("table-wrap-foot"):
            self.visit(foot)

    def caption(self, node: Element, review: str) -> None:
        for child in node:
            if child.tag in {"label", "title", "p"}:
                self.mixed(child, "paragraph", review)
            elif child.tag == "caption":
                self.visit(child, review=review)

    def visit(self, entry: Element, kind: str = "paragraph", review: str = "") -> None:
        tag = entry.tag
        if tag in _SKIP:
            return
        review = _REVIEW.get(tag, review)
        if tag in {"table-wrap", "table"}:
            self.table(entry)
        elif tag == "fig":
            self.counts["figures"] += 1
            self.caption(entry, "caption")
        elif tag == "supplementary-material":
            self.counts["supplements"] += 1
            self.caption(entry, review)
        elif tag == "ref":
            self.counts["references"] += 1
            # Nested reference alternatives represent a single citation.
            self.mixed(entry, kind, "reference")
        elif tag == "fn":
            self.mixed(entry, kind, "note")
        elif tag in _FORMULAS:
            line = _Text(kind, review)
            self.formula(entry, line)
            self.flush(line)
        elif tag in {"alternatives", "block-alternatives", "citation-alternatives"}:
            selected = _choice(entry)
            if selected is not None:
                self.visit(selected, kind, review)
        elif tag in {"code", "preformat"}:
            self.mixed(entry, "code", review)
        elif tag in {"abstract", "caption"} and all(
            child.tag in _SCRIPT_TEXT | _FORMULAS | {"sub", "sup", "ext-link", "break", "#hidden"}
            for child in entry
        ):
            self.mixed(entry, kind, review)
        elif tag in _CONTAINERS:
            if tag == "sec":
                self.counts["sections"] += 1
                if entry.get("sec-type") in {"supplementary-material", "supplementary-materials"}:
                    review = "supplement"
                elif entry.get("sec-type") in {"ref-list", "references", "bibliography"}:
                    review = "reference"
                elif entry.get("sec-type") in {"ack", "acknowledgments", "acknowledgements"}:
                    review = "credits"
                elif not review and _supplements_only(entry):
                    review = "supplement"
            if tag == "disp-quote":
                kind = "quote"
            label = entry.find("label")
            heading = entry.find("title")
            for child in entry:
                if child is label and heading is not None:
                    continue
                if child is heading:
                    self.mixed(child, "heading", review, label)
                else:
                    self.visit(child, kind, review)
        elif tag == "list-item":
            self.item(entry, review)
        elif tag in {"title", "subtitle", "label", "speaker"}:
            self.mixed(entry, "heading", review)
        elif tag in {"p", "verse-line", "term", "textual-form", "license-p", "copyright-statement"}:
            self.mixed(entry, "list" if tag == "term" else kind, review)
        else:
            # Preserve text in unfamiliar containers for inspection. Do not
            # assign it to the main narrative merely because it is in the body.
            self.mixed(entry, kind, review or "note")

    def item(self, entry: Element, review: str) -> None:
        if entry.find("p") is None:
            self.mixed(entry, "list", review)
            return
        label = entry.find("label")
        for child in entry:
            if child.tag == "p":
                self.mixed(child, "list", review, label)
                label = None
            elif child.tag != "label":
                self.visit(child, "list", review)

    def collect(self, root: Element) -> None:
        meta = root.find("front/article-meta")
        if meta is not None:
            for title in meta.findall("title-group/*"):
                if title.tag in {"article-title", "subtitle"}:
                    self.mixed(title, "heading", "title")
            for info in meta.findall("permissions"):
                self.visit(info)
            for abstract in meta.findall("abstract"):
                alternate = (self.counts["abstracts"] or abstract.get("abstract-type", "").lower()
                             in {"graphical", "toc", "teaser", "short", "summary"})
                if not alternate:
                    self.counts["abstracts"] += 1
                self.visit(abstract, review="note" if alternate else "")
        for child in root:
            if child.tag in {"body", "back", "floats-group"}:
                self.visit(child, review="note" if child.tag == "floats-group" else "")
            elif child.tag in {"sub-article", "response"}:
                self.counts["sub_articles"] += 1


def extract_jats(source: str) -> tuple[list[Block], JournalCounts, int]:
    """Return primary and review blocks in reading order, with text-free counts."""
    article = _Article()
    article.collect(parse_article(source))
    return article.blocks, JournalCounts(**article.counts), article.standalone
