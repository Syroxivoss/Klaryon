"""Parse a bounded UTF-8 JATS document without loading a DTD or resolving resources."""

from __future__ import annotations

from xml.etree.ElementTree import Element, TreeBuilder
from xml.parsers import expat

from .notation import Formula
from .visibility import inline_hiding

_MAX_BYTES = 16 * 1024 * 1024
_MAX_NODES = 150_000
_MAX_DEPTH = 96
_JATS = {"http://jats.nlm.nih.gov", "https://jats.nlm.nih.gov"}
_MATH = "http://www.w3.org/1998/Math/MathML"
_KEEP = {"sec-type", "abstract-type", "linethickness", "open", "close", "separators",
         "accent", "accentunder", "rowspan", "columnspan", "frame", "rowlines", "columnlines",
         "displaystyle", "colspan"}


def _tag(name: str) -> str:
    namespace, _, local = name.rpartition("}")
    if not namespace or namespace.rstrip("/") in _JATS:
        return local
    if namespace == _MATH and (local.startswith("m") or local in {"semantics", "annotation", "annotation-xml"}):
        return local
    return "#foreign"


def _unsupported(*args) -> None:
    raise ValueError("Unsupported XML declaration or entity in JATS input")


def _doctype(name: str, system: str | None, public: str | None, subset: int) -> None:
    # An ordinary publisher declaration may identify the external DTD. Its
    # identifiers are opaque. Internal subsets must stop before any expansion.
    if subset or name.rsplit(":", 1)[-1] != "article":
        _unsupported()


def _declaration(version: str, encoding: str | None, standalone: int) -> None:
    if version != "1.0" or encoding and encoding.lower() not in {"utf-8", "utf8"}:
        raise ValueError("Expected UTF-8 XML 1.0 for JATS input")


def _namespace(prefix: str | None, uri: str | None) -> None:
    if len(uri or "") > 512:
        raise ValueError("Oversized namespace in JATS input")


def parse_article(source: str) -> Element:
    """Require an article root and one body. This does not validate a JATS schema."""
    if len(source) > _MAX_BYTES or len(source.encode("utf-8")) > _MAX_BYTES:
        raise ValueError("JATS input exceeds 16 MiB")
    builder = TreeBuilder()
    suppressed: list[Element] = []
    depth = nodes = 0

    def start(name: str, attrs: dict[str, str]) -> None:
        nonlocal depth, nodes
        depth += 1
        nodes += 1
        if depth > _MAX_DEPTH or nodes > _MAX_NODES or len(attrs) > 128 or len(name) > 1024:
            raise ValueError("JATS structure exceeds parser limits")
        kept = {k: v for k, v in attrs.items() if k in _KEEP}
        # Keep only the visibility decision. The raw style has no place in
        # formula output, including the fallback for an unsupported layout.
        if ("hidden" in attrs or attrs.get("aria-hidden", "").strip().lower() == "true"
                or "style" in attrs and any(inline_hiding(attrs["style"]))):
            kept["hidden"] = ""
        builder.start(_tag(name), kept)

    def end(name: str) -> None:
        nonlocal depth
        node = builder.end(_tag(name))
        if "hidden" in node.attrib:
            suppressed.append(node)
        depth -= 1

    parser = expat.ParserCreate(namespace_separator="}")
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    parser.XmlDeclHandler = _declaration
    parser.StartNamespaceDeclHandler = _namespace
    parser.StartDoctypeDeclHandler = _doctype
    parser.EntityDeclHandler = _unsupported
    parser.SkippedEntityHandler = _unsupported
    parser.ExternalEntityRefHandler = _unsupported
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = builder.data
    parser.buffer_text = True
    try:
        parser.Parse(source, True)
        root = builder.close()
    except expat.ExpatError:
        raise ValueError("Malformed JATS XML") from None
    if (root.tag != "article" or len(root.findall("body")) != 1
            or len(root.findall("front")) > 1 or len(root.findall("back")) > 1):
        raise ValueError("Expected one JATS article with a single body")
    # Validate the original shape first. Erase hidden branches before any
    # caller can read attributes, formula labels or descendants via itertext.
    # A tail belongs to the visible parent. Keep an empty formula slot so an
    # absent quantity cannot be mistaken for an ordinary complete sentence.
    for node in suppressed:
        tail = node.tail
        node.clear()
        node.tail = tail
        node.set("hidden", "")
        if node.tag not in {"math", "inline-formula", "disp-formula", "tex-math"}:
            node.tag = "#hidden"
    return root


def mathml(element: Element) -> tuple[str, str]:
    """Read just the presentation tree, using the same notation rules as HTML."""
    if "hidden" in element.attrib:
        return "", "unresolved_math"
    formula = Formula()

    def visit(parent: Element) -> None:
        if parent.text:
            formula.data(parent.text)
        for child in parent:
            muted = child.tag in {"script", "style", "#foreign"} or "hidden" in child.attrib
            formula.start(child.tag, child.attrib, hidden=muted, empty=False)
            visit(child)
            formula.end(child.tag)
            if child.tail:
                formula.data(child.tail)

    visit(element)
    return formula.finish(True)
