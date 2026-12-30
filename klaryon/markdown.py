"""Render local HTML as structured Markdown with the shared content selector."""
from __future__ import annotations

from dataclasses import dataclass, replace
import gzip
from pathlib import Path
from typing import Iterator

from .html import _parse_html
from .markdown_inline import code_block, inline, standalone
from .markdown_layout import Item, Layout, LayoutReader
from .markdown_table import Table
from .quality import Decision, Result, filter_blocks
from .types import Block


def _scope(b: Block) -> tuple[int, int]:
    return (b.article.scope, b.article.main) if b.article else (0, 0)


def _lead_title(decisions: tuple[Decision, ...], layouts: list[Layout]) -> Decision | None:
    """Associate one top-level heading with an adjacent confirmed introduction."""
    i = next((j for j, d in enumerate(decisions)
              if d.action == "keep" and (d.reasons == ("standfirst",)
                                         or (d.block.kind == "heading" and "opening_procedure" in d.evidence))), 0)
    expected = ("detached_from_body",)
    if not i:
        # A signed photo followed by an independently verified writer card
        # can separate a plain-page headline from the first retained paragraph.
        i = next((j for j, d in enumerate(decisions)
                  if d.reasons == ("article_caption",) and d.block.article
                  and d.block.article.small_print == "opening_photo" and j + 3 < len(decisions)
                  and decisions[j + 1].reasons == ("article_metadata",)
                  and decisions[j + 2].reasons == ("article_bio",)
                  and decisions[j + 3].action == "keep" and decisions[j + 3].reasons == ("prose",)), 0)
        expected = ("article_title",)
    if not i or layouts[i - 1].level != 1:
        return None
    title, summary = decisions[i - 1:i + 1]
    b, lead = title.block, summary.block
    m = b.article
    if (title.reasons != expected or not m or m.hint != "article_title"
            or title.action != "review" or title.masks or title.review_spans or b.link_ratio
            or b.region not in {"article", "main", "body", "header"} or b.region != lead.region
            or _scope(b) != _scope(lead) or m.interactive or m.widget or m.figure or m.publication
            or m.box or m.page_form or b.math_images or b.notation or b.literal_spans
            or layouts[i - 1].items or layouts[i - 1].row or layouts[i - 1].quotes
            or set(title.evidence) - {"peripheral", "short", "no_terminal"}):
        return None
    for other, shape in zip(decisions, layouts, strict=True):
        if (other is not title and shape.level == 1 and not other.block.link_ratio
                and _scope(other.block) == _scope(b) and other.block.region == b.region):
            return None
    return title


def _structure(d: Decision, shape: Layout, body: set[tuple[int, int]], include_title: bool) -> bool:
    """Two explicit Markdown exceptions for titles and complete TeX fragments."""
    b = d.block
    m = b.article
    if (d.action != "review" or b.region not in {"body", "article", "main"} or b.link_ratio
            or d.masks or b.math_images or shape.items or shape.row
            or {"navigation", "peripheral", "interface", "corrupt", "repetitive"}.intersection(d.evidence)
            or m and (m.interactive or m.widget or m.publication or m.figure)):
        return False
    if d.reasons == ("article_title",):
        if "headline_and_lead" in d.evidence:
            return bool(include_title and 2 <= shape.level <= 4 and _scope(b) in body and m
                        and m.small_print in {"declared_headline", "signed_headline"}
                        and not (shape.quotes or d.review_spans or b.literal_spans))
        return bool(include_title and shape.level == 1 and m and m.hint == "article_title"
                    and _scope(b) != (0, 0) and _scope(b) in body)
    return (b.kind == "paragraph" and d.reasons in {("isolated_fragment",), ("check_symbols",)}
            and not b.literal_spans and not (m and (m.hint or m.component)) and standalone(b.text))


def _content(d: Decision, shape: Layout) -> str:
    if d.block.kind == "code":
        return code_block(d.kept_text, shape.language)
    text = "\n\n".join(inline(d.block, shape, a, b) for a, b in d.retained_ranges())
    if shape.level:
        # A final run of hashes after a space would close the heading and disappear.
        if text.endswith("#"):
            suffix = text.rpartition(" ")[2]
            if not suffix.strip("#"):
                text = text[:-len(suffix)] + "\\" + suffix
        return "#" * shape.level + " " + text
    if d.block.kind == "list" and not shape.items:
        return "- " + text
    return text


@dataclass(slots=True)
class _Section:
    value: str
    layout: Layout


def _sections(blocks: list[Block], decisions: tuple[Decision, ...], layouts: list[Layout],
              include_title: bool, mask_contacts: bool) -> Iterator[_Section]:
    body = {_scope(d.block) for d in decisions if d.action in {"keep", "partial"}
            and d.block.kind in {"paragraph", "list", "code", "table"}}
    table = None
    owner = None
    lead = _lead_title(decisions, layouts) if include_title else None
    for b, d, shape in zip(blocks, decisions, layouts, strict=True):
        if d is lead or _structure(d, shape, body, include_title):
            d = replace(d, action="keep")
        if d.action not in {"keep", "partial"} or not d.kept_text:
            continue
        if table and (not shape.row or shape.row.table is not table.identity):
            yield _Section(table.render(), owner)
            table = None
        if shape.row:
            if not table:
                table = Table(shape.row.table)
                owner = shape
            table.add(b, d, shape, mask_contacts)
        else:
            yield _Section(_content(d, shape), shape)
    if table:
        yield _Section(table.render(), owner)


def _assemble(sections: Iterator[_Section]) -> str:
    previous: tuple[Item, ...] = ()
    seen: set[Item] = set()
    output = []
    for section in sections:
        shape = section.layout
        items = shape.items
        prefix = continuation = "> " * shape.quotes
        separator = "\n\n"
        if items:
            item = items[-1]
            parents = [parent.marker() for parent in items[:-1] if parent in seen]
            indent = " " * sum(map(len, parents))
            marker = item.marker()
            continuation += indent + " " * len(marker)
            if item in seen:
                prefix = continuation
            else:
                if previous and previous[0].listing is items[0].listing:
                    separator = "\n"
                prefix += indent + marker
                seen.add(item)
        if output:
            output.append(separator)
        output.append(prefix + section.value.replace("\n", "\n" + continuation))
        previous = items
    return "".join(output)


@dataclass(frozen=True, slots=True)
class MarkdownDocument:
    """Body decisions and a formatted view, both from a single parse."""

    body: Result
    markdown: str


def filter_markdown(html: str, *, article_body: bool = True, mask_contacts: bool = True,
                    include_title: bool = True) -> MarkdownDocument:
    """Keep Markdown syntax out of the body score and the review queue."""
    parser, missing = _parse_html(html, lambda: LayoutReader(article_body=article_body))
    blocks = parser.blocks
    result = filter_blocks(blocks, web=True, mask_contacts=mask_contacts)
    if missing:
        result = replace(result, standalone_math_images=missing)
    sections = _sections(blocks, result.decisions, parser.layout, include_title, mask_contacts)
    return MarkdownDocument(result, _assemble(sections))


def extract_markdown(html: str, *, article_body: bool = True, mask_contacts: bool = True,
                     include_title: bool = True) -> str:
    """Filter one local HTML document and return Markdown with no final newline.

    This view retains an article's supported main heading and explicit TeX.
    Use filter_markdown to inspect the underlying body decisions.
    """
    return filter_markdown(html, article_body=article_body, mask_contacts=mask_contacts,
                           include_title=include_title).markdown


def convert_file(source: Path, destination: Path | None, *, article_body: bool, include_title: bool) -> None:
    """Read a single UTF-8 page. Never replace an input or existing output."""
    reader = gzip.open if source.suffix.lower() == ".gz" else open
    with reader(source, "rt", encoding="utf-8-sig") as stream:
        value = extract_markdown(stream.read(), article_body=article_body, include_title=include_title)
    if value:
        value += "\n"
    if destination is None:
        print(value, end="")
    else:
        with destination.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(value)
