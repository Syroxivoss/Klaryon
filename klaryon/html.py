"""Structural text extraction for the two filtering paths.

Keep the visible boilerplate as labelled blocks: deciding what to train on is
the caller's job. No page rendering, network access or learned language model.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from html import unescape
from html.parser import HTMLParser
from typing import TypeVar

from . import charset
from .appeals import (
    AffiliatePanel, OfferPanel, mark_offer, mark_outside, mark_panel, offer_label, outside_kind, pitch_title,
)
from .article import (
    ImageLabels, InlineLinks, LayoutPhoto, LayoutTable, PageForm, SentenceList, inline_caption, layout_wrapper,
    confirm_description, confirm_headline, link_box, link_target, mark_heading_numbers, mark_section, paper_text, record_description,
)
from .consent import consent_window, mark_consent
from .data_grid import ArticleTable, DataGrid, RatingGrid, TableResources
from .directories import Directory, directory_container
from .editorial import (
    compact_byline, gallery_rights, opening_label, reading_label, small_title, suggestion_heading,
    story_label, suggestion_label,
)
from .endmatter import author_container, image_signature, mark_writer, signed_writer
from .enumeration import mark_numbered_row, numbered_title
from .linked_fields import HeadingList
from .indexed import LocalOutline, SidebarOutline
from .journal import InlineRecord, inline_field
from .notation import Formula, FormulaImages, script_marker
from .opening import event_date
from .photos import caption_class, image_holder, small_label
from .publisher import SERVICE_BOXES, mark_service, service_call, service_label
from .recommendations import mark_preview, mark_story_box, notes_section
from .references import ReadingSection
from .disclosure import (
    reveal_deferred_article, reveal_hidden_runs, reveal_page_shell, reveal_panels, reveal_tabs, reveal_noscript_page,
    unwrap_content_forms, unwrap_page_form,
)
from .embedded import restore_embedded
from .streaming import reveal_fragments, reveal_segments
from .sections import RatingImages, highlights_container, promotional_label, speaker_range
from .technical import CodeListing, DefinitionGroup, ExpandedGuide, SectionNote
from .types import ArticleMark, Block
from .visibility import inline_hiding
from .widgets import (
    ShareQuote, box_kind, comment_list, comments_section, feedback_label, mark_button, mark_media_card, mark_media_clips,
    mark_comments, mark_post, mark_post_runs, mark_products, product_list,
    mark_replies, post_target,
    post_container, reaction_label,
)


_VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
_SKIP = frozenset(
    "head script style template title svg canvas iframe noscript noembed noframes textarea".split()
)
# HTML elements that end SVG content when they appear outside an integration point (HTML parsing rules).
_SVG_BREAKOUT = frozenset(
    "b big blockquote body br center code dd div dl dt em embed h1 h2 h3 h4 h5 h6 head hr i img li listing "
    "menu meta nobr ol p pre ruby s small span strong strike sub sup table tt u ul var".split()
)
_LITERALS = frozenset({"code", "q", "kbd", "samp"})
_HEADINGS = frozenset("h1 h2 h3 h4 h5 h6".split())
_BOUNDARIES = _HEADINGS | frozenset(
    "address article aside blockquote body caption dd details dialog div dl dt fieldset "
    "figcaption figure footer form header hr li main menu nav ol p pre xmp plaintext section summary "
    "table tbody tfoot thead tr ul".split()
)
_LIST_CONTAINERS = ("ul", "ol", "menu", "table", "td", "th")
_CELLS = ("td", "th")
# Cells have their own implicit closing rules without a paragraph break.
_OPTIONAL_STARTS = _BOUNDARIES.union(_CELLS, {"a"})
_TABLE_SECTIONS = ("thead", "tbody", "tfoot")
_DEFINITIONS = ("dt", "dd")
_P_SCOPE = ("table", "td", "th", "caption", "button", "object")
# Controls that a browser draws as their own boxes, separated from adjacent text.
_EDIT_MARKER = re.compile(
    r"\s*\[((?:edit|edit source|düzenle|kaynağı değiştir|modifier|modifier le code|bearbeiten|"
    r"quelltext bearbeiten|editar|editar código-fonte|modifica)(?: \| [^\]]{2,30})?)\]$", re.I,
)
_SEPARATE = frozenset({"button", "select", "option", "label", "input", "textarea"})
_CONTROL_TEXT = frozenset({"button", "select", "option", "label"})
_ISOLATED = _SKIP - {"head"}
_LANDMARKS = {
    "navigation": "nav", "banner": "header", "contentinfo": "footer",
    "main": "main", "article": "article", "complementary": "aside",
    "form": "form", "search": "form",
}
_HINTS = {
    "nav": "nav", "navbar": "nav", "navigation": "nav", "menu": "nav",
    "breadcrumb": "nav", "breadcrumbs": "nav", "pagination": "nav",
    "footer": "footer", "site-footer": "footer", "site-header": "header",
    "aside": "aside", "sidebar": "aside", "related": "aside",
    "related-posts": "aside", "related-articles": "aside", "recommendations": "aside",
    "share-buttons": "aside", "social-share": "aside", "ad-container": "aside",
    "articlebody": "article", "article-body": "article", "article-content": "article",
    "entry-content": "article", "post-content": "article", "story-body": "article",
    "main-content": "main",
}


@dataclass(slots=True)
class _PlainList:
    """Count direct list items that each yield one plain block."""

    start: int
    items: int = 0
    plain: int = 0

    def finish(self, blocks: list[Block], parent: int) -> None:
        if 3 <= self.items <= 10 and self.items == self.plain == len(blocks) - self.start:
            first = blocks[self.start]
            if first.article:
                mark = replace(first.article, steps=(parent, self.items))
                blocks[self.start] = replace(first, article=mark)

    def label(self, blocks: list[Block], parent: int) -> None:
        """A closed bulleted list must sit directly below its own label."""
        if not (self.start and 2 <= self.items <= 12 and self.items == self.plain == len(blocks) - self.start):
            return
        b = blocks[self.start - 1]
        m = b.article
        if (m and len(b.text) <= 64 and not b.link_ratio
                and ((b.kind == "heading" and m.outline and m.outline[0] == parent)
                     or m.comparison == (parent, 0))):
            blocks[self.start - 1] = replace(b, article=replace(m, comparison=(parent, self.items)))


@dataclass(slots=True)
class _Frame:
    tag: str
    region: str = "body"
    kind: str = "paragraph"
    hidden: bool = False
    link: bool = False
    inline_code: bool = False
    boundary: bool = False
    literal: object | None = None
    article: ArticleMark | None = None
    caption: bool = False
    suppressed: bool = False
    hidden_at: int = 0
    link_box: bool = False
    list_barrier: bool = False
    table: LayoutTable | None = None
    image_start: tuple[int, int] | None = None
    math_group: object | None = None
    field: int = 0
    container: int = 0
    prose: int = 0
    listing: int = 0
    plain_list: _PlainList | None = None
    section_heading: bool = False
    fragment: str = ""
    first_block: int = -1
    continuation: tuple[str, int] | None = None
    paragraphs: int = 0
    abstract: int = 0
    box: str = ""
    box_title: bool = False
    panel: tuple[int, str] | None = None
    image_holder: bool = False
    photo_note: bool = False
    summary_barrier: bool = False
    button: tuple[int, bool] | None = None

    def finish_lead(self, blocks: list[Block]) -> None:
        first = blocks[self.first_block]
        if first.article:
            mark = replace(first.article, lead_paragraphs=self.paragraphs)
            blocks[self.first_block] = replace(first, article=mark)


def _visibility(tag: str, fields: dict[str, str], parent: _Frame) -> tuple[bool, bool]:
    """Return whether this element is hidden and whether all descendants must be."""
    if (parent.suppressed or tag in _SKIP or "hidden" in fields
            or ("aria-hidden" in fields and fields["aria-hidden"].strip().lower() == "true")):
        return True, True
    if style := fields.get("style"):
        suppressed, hidden = inline_hiding(style)
        if suppressed:
            return True, True
        if hidden is not None:
            return hidden, False
    return parent.hidden, False


def _collapse_literals(
    chunks: list[str], literals: dict[int, object],
    positions: dict[int, int] | None = None,
) -> tuple[str, tuple[tuple[int, int], ...]]:
    """Collapse whitespace across text nodes while tracking inline literal offsets.

    Each outermost literal owns a distinct identity, so matching content in
    nearby prose never affects offsets. Spaces at the edges stay outside.
    """
    parts: list[str] = []
    spans: list[tuple[int, int]] = []
    position = 0
    pending_space = False
    previous = None
    for index, chunk in enumerate(chunks):
        if positions and index in positions:
            positions[index] = position
        value = " ".join(chunk.split())
        if not value:
            pending_space = pending_space or bool(chunk)
            continue
        if position and (pending_space or chunk[0].isspace()):
            parts.append(" ")
            position += 1
        start = position
        parts.append(value)
        position += len(value)
        literal = literals.get(index)
        if literal is not None:
            if literal is previous:
                spans[-1] = (spans[-1][0], position)
            else:
                spans.append((start, position))
        previous = literal
        pending_space = chunk[-1].isspace()
    if positions and len(chunks) in positions:
        positions[len(chunks)] = position
    return "".join(parts), tuple(spans)


def _region(tag: str, attrs: dict[str, str], parent: str) -> str:
    """Use explicit semantics before conservative whole-class-name hints."""
    role = _LANDMARKS.get(attrs["role"].lower()) if "role" in attrs else None
    if tag == "header" and parent == "article":
        return parent
    if role in {"nav", "aside", "footer", "form"}:
        return role
    if tag in {"nav", "footer", "aside", "form"}:
        return tag
    # A related-articles widget can contain its own article cards.
    if parent in {"nav", "aside", "footer", "form"}:
        return parent
    if role:
        return role
    if tag in {"header", "article", "main"}:
        return tag
    if "itemprop" in attrs and "articlebody" in attrs["itemprop"].lower().split():
        return "article"
    if tag in {"div", "section", "ul", "ol", "menu"} and ("id" in attrs or "class" in attrs):
        for label in (attrs.get("id", "") + " " + attrs.get("class", "")).lower().split():
            hint = _HINTS.get(label.replace("_", "-"))
            if hint:
                return hint
    return parent


def _split_gutter(text: str) -> str:
    """Separate a line-number gutter that a highlighter rendered flush against the code.

    Every line must open with its own number, counting from one, and at least a third of
    the numbered lines must run straight into the code, as in "2import os", which becomes
    "2 import os". Numbered data such as "1 apple" is unchanged.
    """
    lines = text.split("\n")
    if len(lines) < 3:
        return text
    rest = []
    for n, line in enumerate(lines, 1):
        number = str(n)
        if not line.startswith(number) or line[len(number):len(number) + 1].isdigit():
            return text
        rest.append(line[len(number):])
    filled = [r for r in rest if r.strip()]
    if not filled or 3 * sum(not r[0].isspace() for r in filled) < len(filled):
        return text
    return "\n".join(f"{n} {r}" if r and not r[0].isspace() else f"{n}{r}" for n, r in enumerate(rest, 1))


def _kind(tag: str, parent: str) -> str:
    if tag in {"pre", "xmp", "plaintext"} or parent == "code":
        return "code"
    if tag in _HEADINGS:
        return "heading"
    if tag in {"li", "dt", "dd"}:
        return "list"
    if tag == "blockquote":
        return "quote"
    if tag in {"table", "tr", "th", "td"}:
        return "table"
    if parent == "heading" and tag in _BOUNDARIES:
        return "paragraph"
    return parent


# Shortcut for lowercase tags with no attributes or only simple, quoted
# values. Delegate raw text and ambiguous character references to HTMLParser.
_SIMPLE_TAGS = frozenset(
    "html body div span main article section aside ul ol li dl dd dt button form header footer nav "
    "a p h1 h2 h3 h4 h5 h6 b i strong em small sup sub time blockquote code pre figure figcaption "
    "br hr img input label table tbody thead tfoot tr td th meta link head option optgroup picture source "
    "svg path symbol use g circle defs rect polygon line polyline ellipse".split()
)
_SIMPLE_OPEN = re.compile(
    r'<([a-z][a-z0-9-]*+)((?:[ \t\r\n\f]++[a-z][a-z0-9:_.-]*+="[^"<>\x00]*+")*+)[ \t\r\n\f]*+(/?)>'
)
_OTHER_ENTITY = re.compile(r"&(?!amp;|quot;)")
_SIMPLE_ATTR = re.compile(r'[ \t\r\n\f]([a-z][a-z0-9:_.-]*+)="([^"]*+)"')
_SIMPLE_CLOSE = re.compile(r"</([a-z][a-z0-9-]*+)>")


class _BlockReader(HTMLParser):
    """Read common tags cheaply. Block offsets use visible characters only."""

    _simple_text: str | None = None

    def get_starttag_text(self) -> str | None:
        return self._simple_text if self._simple_text is not None else super().get_starttag_text()

    def updatepos(self, i: int, j: int) -> int:
        # This internal reader never requests source line/column coordinates.
        # HTMLParser calls this hook on tags and on intervening stretches of text.
        return j

    def _simple_run(self, i: int) -> int:
        """Consume complete ordinary tags. Leave the first uncertain token to HTMLParser."""
        raw = self.rawdata
        pos = i
        while pos >= 0 and not self.cdata_elem:
            closing = raw.startswith("</", pos)
            if closing:
                match = _SIMPLE_CLOSE.match(raw, pos, pos + 64)
                if not match:
                    break
            else:
                match = _SIMPLE_OPEN.match(raw, pos, pos + 16384)
                if not match:
                    break
                tag = match[1]
                if tag not in _SIMPLE_TAGS and not ("-" in tag and len(tag) <= 64):
                    break
                source = raw[pos:match.end()]
                encoded = "&" in source
                if encoded and _OTHER_ENTITY.search(source):
                    break
            # Never consume a trailing text fragment. A character reference
            # or the next tag can span two calls to feed().
            if i < pos:
                data = raw[i:pos]
                self.handle_data(unescape(data) if "&" in data else data)
            i = match.end()
            if closing:
                self.handle_endtag(match[1])
            else:
                self._simple_text = source
                self.lasttag = tag
                start, end = match.span(2)
                attrs = _SIMPLE_ATTR.findall(raw, start, end) if end > start else []
                if encoded:
                    # Decode once. An encoded ampersand cannot start a new reference.
                    attrs = [(k, v.replace("&quot;", '"').replace("&amp;", "&")) for k, v in attrs]
                if match[3]:
                    self.handle_startendtag(self.lasttag, attrs)
                else:
                    self.handle_starttag(self.lasttag, attrs)
            if not self.convert_charrefs:
                break
            pos = raw.find("<", i)
        return i

    def parse_starttag(self, i: int) -> int:
        end = self._simple_run(i)
        if end != i:
            return end
        self._simple_text = None
        return super().parse_starttag(i)

    def parse_endtag(self, i: int) -> int:
        end = self._simple_run(i)
        return end if end != i else self._other_endtag(i)

    _other_endtag = HTMLParser.parse_endtag


class _Blocks(_BlockReader):
    """Collect text once, in source order, without building a DOM."""

    # HTMLParser owns its parser attributes. Keep frequently read block state
    # in fixed slots even when the base class also provides an instance dict.
    __slots__ = (
        "stack", "preserve_math", "encoding", "formula", "formula_images", "math_labels", "script_start",
        "after_formula", "article_serial", "stories", "properties", "headline", "heading_numbers", "posts", "media", "signature",
        "ordinary", "class_boxes", "image_classes", "plain_sections", "jumps", "destinations", "abstract_scope",
        "panel_range", "form_field_at", "offer", "affiliate", "has_input", "box_links", "share",
        "scored_label", "rating_images", "highlights", "card", "card_targets", "component_serial",
        "page_form", "images", "layout_photo", "article_table", "table_resources", "data_grid", "ratings",
        "example", "definitions", "sentence_list", "directory", "heading_list", "list_intro",
        "section_note", "expanded", "sidebar_outline", "local_outline", "reading_section", "figure_parent",
        "caption_paragraph", "uncited", "gallery", "portrait", "paired_title", "headline_parent", "after_picture",
        "inline_links", "record", "positions", "blocks", "control", "free_text", "label", "chunks", "literals",
        "linked_chars", "only_code", "line_break", "break_span", "saw_image", "only_caption", "only_small", "only_italic",
    )

    # Older HTMLParser versions parse nested tags in text controls and
    # alternate content. Keep them in raw text mode so stray tags cannot
    # affect the surrounding article or swallow a later paragraph.
    if not hasattr(HTMLParser, "RCDATA_CONTENT_ELEMENTS"):
        CDATA_CONTENT_ELEMENTS = (*HTMLParser.CDATA_CONTENT_ELEMENTS,
                                  "iframe", "noembed", "noframes", "textarea", "title", "xmp", "plaintext")

        def set_cdata_mode(self, elem: str) -> None:
            self.cdata_elem = elem.lower()
            if elem == "plaintext":
                # The legacy plaintext element extends to the end of the input.
                self.interesting = re.compile(r"(?!)")
            else:
                self.interesting = re.compile(r"</" + re.escape(elem) + r"(?=[\t\n\f\r />])", re.I | re.ASCII)

        _END_NAME = re.compile(r"</([A-Za-z][^\t\n\f\r />]*+)")
        _VALUE_START = re.compile(r"""[^\t\n\f\r /=][\t\n\f\r ]*+=[\t\n\f\r ]*+(["'])""")

        def _other_endtag(self, i: int) -> int:
            # Malformed end tags may still carry quoted attributes. A '>'
            # in a value must not expose the rest of that value as prose.
            raw = self.rawdata
            name = self._END_NAME.match(raw, i)
            if not name:
                return super()._other_endtag(i)
            pos = name.end()
            end = raw.find(">", pos)
            while end >= 0:
                quote = self._VALUE_START.search(raw, pos, end)
                if not quote:
                    self.handle_endtag(name[1].lower())
                    self.clear_cdata_mode()
                    return end + 1
                pos = raw.find(quote[1], quote.end()) + 1
                if not pos:
                    return -1
                if pos > end:
                    end = raw.find(">", pos)
            return -1

        def parse_comment(self, i: int, report: bool = True) -> int:
            # An abruptly closed empty comment does not own the text after it.
            if self.rawdata.startswith("<!-->", i):
                return i + 5
            if self.rawdata.startswith("<!--->", i):
                return i + 6
            return super().parse_comment(i, report)

        def close(self) -> None:
            if self.cdata_elem in {"xmp", "plaintext"} and self.rawdata:
                # Older readers leave unterminated raw text in the input buffer.
                self.handle_data(self.rawdata)
                self.rawdata = ""
            elif not self.cdata_elem and re.match(r"<!--|</?[a-zA-Z]", self.rawdata):
                # Only an unfinished token remains after feed(). Do not emit
                # a cut-off comment, tag or its attributes as article text.
                self.rawdata = ""
            super().close()

    def __init__(self, *, article_body: bool = False, preserve_math: bool = False) -> None:
        super().__init__(convert_charrefs=True)
        self.stack = [_Frame("", article=ArticleMark() if article_body else None)]
        self.preserve_math = preserve_math
        self.encoding: charset.Repair | None = None
        self.formula: Formula | None = None
        self.formula_images = FormulaImages() if preserve_math else None
        self.math_labels: dict[str, None] = {}
        self.script_start: int | None = None
        self.after_formula = False
        self.article_serial = 0
        self.stories: dict[tuple[int, int], int] = {}
        self.properties: dict[str, str] = {}
        self.headline: tuple[int, str, bool] | None = None
        self.break_span: tuple[_Frame, int] | None = None
        self.heading_numbers: dict[int, int] | None = {}
        self.posts: list[tuple[int, int, str, str]] | None = []
        self.media: list[tuple[int, int]] | None = []
        self.signature: tuple[int, int, str, str] | None = None
        # Per-document caches only. Landmark and attribute changes must remain observable.
        self.ordinary: set[tuple[str, str, bool]] = set()
        self.class_boxes: dict[tuple[str, str], bool] = {}
        self.image_classes: dict[str, bool] = {}
        self.plain_sections: dict[tuple[str, str, bool], ArticleMark] = {}
        self.jumps: dict[str, tuple[int, int]] = {}
        self.destinations: dict[str, tuple[int, int]] = {}
        self.abstract_scope = 0
        self.panel_range = (-1, -1, "")
        self.form_field_at = -1
        self.offer: tuple[_Frame, OfferPanel] | None = None
        self.affiliate: tuple[_Frame, AffiliatePanel] | None = None
        self.has_input = False
        self.box_links: tuple[_Frame, set[str]] | None = None
        self.share: ShareQuote | None = None
        self.scored_label: _Frame | None = None
        self.rating_images: RatingImages | None = None
        self.highlights: _Frame | None = None
        self.card: tuple[_Frame, int, str] | None = None
        self.card_targets: dict[str, int] = {}
        self.component_serial = 0
        self.page_form = PageForm() if article_body else None
        self.images = ImageLabels() if article_body else None
        self.layout_photo: LayoutPhoto | None = None
        self.article_table: ArticleTable | None = None
        self.table_resources: tuple[_Frame, TableResources] | None = None
        self.data_grid: DataGrid | None = None
        self.ratings: RatingGrid | None = None
        self.example: CodeListing | None = None
        self.definitions: DefinitionGroup | None = None
        self.sentence_list: SentenceList | None = None
        self.directory: Directory | None = None
        self.heading_list: HeadingList | None = None
        self.list_intro: tuple[_Frame, int] | None = None
        self.section_note: SectionNote | None = None
        self.expanded: ExpandedGuide | None = None
        self.sidebar_outline: SidebarOutline | None = None
        self.local_outline: LocalOutline | None = None
        self.reading_section: ReadingSection | None = None
        self.figure_parent: _Frame | None = None
        self.caption_paragraph: _Frame | None = None
        self.uncited: _Frame | None = None
        self.gallery: tuple[_Frame, int, int, int] | None = None
        self.portrait: tuple[_Frame, int, int] | None = None
        self.paired_title: tuple[_Frame, int] | None = None
        self.headline_parent: _Frame | None = None
        self.after_picture = False
        self.inline_links = InlineLinks() if article_body else None
        self.record = InlineRecord() if article_body else None
        # Close a mismatched end tag without repeated full-stack searches.
        self.positions: dict[str, list[int]] = {}
        self.blocks: list[Block] = []
        self.control = False
        # Whether the pending block has visible words outside form controls.
        self.free_text = False
        self.label: tuple[_Frame, str] | None = None
        self.chunks: list[str] = []
        self.literals: dict[int, object] = {}
        self.linked_chars = 0
        self.only_code = True
        self.line_break = False
        self.saw_image = False
        self.only_caption = True
        self.only_small = self.only_italic = True

    def _outline(self, kind: str) -> tuple[int, int] | None:
        """Mark sibling subheadings and adjacent paragraphs in an article."""
        i = len(self.stack) - 1
        if kind == "heading" and self.stack[i].tag in {"strong", "em", "b", "i", "span"}:
            i -= 1
        if i < 1 or self.stack[i].first_block != len(self.blocks):
            return None
        owner = self.stack[i - 1].container
        tag = self.stack[i].tag
        if not owner:
            return None
        if kind == "heading" and tag in {"h2", "h3", "h4", "h5"}:
            return owner, int(tag[1])
        if kind == "paragraph" and tag == "p" and self.blocks:
            prior = self.blocks[-1].article
            if prior and prior.outline and prior.outline[0] == owner and prior.outline[1] != 2:
                return owner, 0
        return None

    def _associate(self, block: Block, frame: _Frame) -> Block:
        """Associate only adjacent label and value blocks in the same container."""
        parent = self.stack[-2] if len(self.stack) > 1 else None
        prior, self.label = self.label, None
        if self.control or not parent or frame.region not in {"main", "body", "article"}:
            return block
        if frame.tag in _HEADINGS or frame.tag in {"dt", "summary"}:
            self.label = parent, frame.tag
            return block
        if not prior:
            return block
        owner, tag = prior
        if tag == "dt" and frame.tag == "dd" and parent is owner:
            if owner.tag != "dl" and not (
                owner.tag == "div" and len(self.stack) >= 3 and self.stack[-3].tag == "dl"
            ):
                return block
            relation = "definition"
        elif tag == "summary" and owner.tag == "details" and (
            frame is owner or (parent is owner and frame.tag in {"p", "div"})
        ):
            relation = "answer"
        elif tag in _HEADINGS and frame.tag == "p" and owner is parent:
            if not any(c.isdecimal() for c in block.text[:64]):
                return block
            relation = "measurement"
        else:
            return block
        pair = (relation, len(self.blocks) - 1)
        self.blocks[-1] = replace(self.blocks[-1], pair=pair)
        return replace(block, pair=pair)

    def _flush(self) -> None:
        share, self.share = self.share, None
        # Adjacent boundaries commonly have no text between them. Literal
        # and inline metadata are collected only as chunks arrive. Math
        # mode also tracks empty images and needs the full reset below.
        if not self.chunks and (not self.formula_images or (
                not self.formula_images.counts and not self.formula_images.alternatives
                and not self.math_labels and self.script_start is None and not self.after_formula)):
            self.saw_image = self.after_picture = self.has_input = self.control = self.free_text = False
            return
        images = self.formula_images
        controls_only, self.free_text = not self.free_text, False
        missing, indices = images.take() if images else (0, ())
        labels = tuple(self.math_labels)
        self.math_labels.clear()
        self.script_start = None
        self.after_formula = False
        after_picture, self.after_picture = self.after_picture, False
        record = self.record.take() if self.record else ""
        only_small, only_italic = self.only_small, self.only_italic
        self.only_small = self.only_italic = True
        picture = self.saw_image
        input_field, self.has_input = self.has_input, False
        image_caption = picture and self.only_caption
        self.saw_image = False
        self.only_caption = True
        if not self.chunks:
            if images:
                images.standalone += missing
            self.control = False
            return
        frame = self.stack[-1]
        kind = "code" if self.only_code else frame.kind
        spans = ()
        positions = dict.fromkeys(indices, -1) if indices and kind == "paragraph" else None
        if frame.kind == "code":
            text = _split_gutter("".join(self.chunks).replace("\r\n", "\n").replace("\r", "\n").strip("\n"))
        elif (self.literals or positions) and kind != "code":
            text, spans = _collapse_literals(self.chunks, self.literals, positions)
        else:
            text = " ".join("".join(self.chunks).split())
        if kind == "heading" and self.linked_chars and not spans:
            marker = _EDIT_MARKER.search(text)
            if marker and marker.start():
                # A linked wiki edit marker is not part of the section title.
                self.linked_chars = max(0, self.linked_chars - len(marker.group(1).replace(" ", "")))
                text = text[:marker.start()].rstrip()
        if text and not text.isspace():
            ratio = 0.0
            if self.linked_chars:
                ratio = self.linked_chars / sum(map(len, text.split()))
            article = frame.article
            if (article and self.properties and kind == "heading" and frame.tag in {"h2", "h3", "h4"}
                    and frame.region in {"main", "body", "article"} and not ratio and not self.control
                    and not labels and not spans and not missing and not picture and not input_field
                    and len(text) <= 240 and not self.positions.keys() & {
                        "blockquote", "li", "td", "th", "table", "figure", "aside", "nav", "form", "menu",
                    }):
                # Save a bounded value locally for comparison. A blocked
                # layout cannot supply a missing heading to Markdown.
                declared = self.properties.get("og:title", "")
                if declared == text or (declared.startswith(text + " | ") and len(declared) <= len(text) + 84):
                    intro = self.properties.get("og:description", "")
                    if self.headline is None:
                        self.headline = len(self.blocks), intro, frame.summary_barrier or frame.link_box
                    else:
                        self.headline = -1, "", True
            if (article and frame.summary_barrier and self.properties
                    and (text in self.properties.values() or article.hint == "article_caption")):
                # A shared description cannot authorize an ad, even when the
                # marker is on an outer wrapper instead of the text itself.
                self.properties.clear()
            if article and (self.control or input_field):
                article = replace(article, interactive=True, controls=controls_only and self.control)
            if after_picture and article and not article.hint and kind == "paragraph" and not self.control:
                article = replace(article, after_picture=True)
            if (only_italic and self.portrait and article and not article.hint and not article.small_print
                    and frame.tag in {"div", "p"} and kind == "paragraph" and not ratio and not self.control
                    and not labels and not spans and not missing and self.images and len(self.stack) > 1
                    and self.portrait[0] is self.stack[-2] and self.portrait[1] == self.images.count
                    and self.portrait[2] == len(self.blocks)):
                article = replace(article, small_print="photo_name")
            if image_caption and article and not article.hint and kind == "paragraph":
                article = replace(article, hint="article_caption")
            if (article and kind == "paragraph" and frame.region in {"body", "article", "main"}
                    and not article.hint and not article.widget and not article.publication and not article.figure
                    and not self.control and not frame.link_box and not spans and not labels and not missing):
                parent = self.stack[-2] if len(self.stack) >= 2 else None
                if (self.inline_links and self.images and self.blocks and 0 < ratio < 0.75
                        and self.images.signature_link == len(self.blocks) and not article.small_print):
                    prior = self.blocks[-1].article
                    image = self.images.latest
                    if prior and prior.hint == "article_title" and image and image[0] == len(self.blocks):
                        if image_signature(self.chunks, self.inline_links.spans, image[3]):
                            self.images.signed_at = len(self.blocks)
                    elif prior and prior.small_print == "opening_photo" and signed_writer(
                            self.chunks, self.inline_links.spans):
                        article = replace(article, small_print="linked_writer")
                if (only_small and self.inline_links and 0 < ratio < 0.52 and self.headline_parent
                        and (self.headline_parent is frame or self.headline_parent is parent)
                        and compact_byline(self.chunks, self.inline_links.spans)):
                    article = replace(article, small_print="byline")
                elif (only_italic and not ratio and self.gallery and self.images and frame.tag == "p"
                      and self.gallery[0] is parent and self.gallery[1] == self.images.count
                      and self.gallery[2] == len(self.blocks) and self.gallery[3] >= 2 and gallery_rights(text)):
                    article = replace(article, small_print="gallery")
            if article:
                if (kind == "heading" and frame.tag in {"h1", "h2"} and len(self.stack) >= 2
                        and frame.region in {"body", "header"} and not article.scope and not article.main
                        and not frame.summary_barrier and not frame.link_box and not ratio and not self.control
                        and 140 <= len(text) <= 640 and text.endswith(".")):
                    if frame.tag == "h1" and article.hint == "article_title":
                        self.paired_title = self.stack[-2], len(self.blocks)
                    elif (frame.tag == "h2" and self.paired_title and self.stack[-2] is self.paired_title[0]
                          and 2 <= len(self.blocks) - self.paired_title[1] <= 5 and not article.small_print):
                        article = replace(article, small_print="second_lead")
                        self.paired_title = None
                self.headline_parent = None
                if len(self.stack) >= 2 and (article.small_print == "title" or article.hint == "article_title"):
                    self.headline_parent = self.stack[-2]
            if (article and (article.scope or article.main) and frame.region in {"article", "main"}
                    and not article.hint and not article.figure and not article.publication
                    and not article.widget and not frame.link_box and not self.control
                    and not spans and not labels and not missing and self.inline_links):
                if (frame.section_heading and kind in {"heading", "paragraph"} and len(self.stack) >= 2
                        and self.stack[-2].container):
                    if not ratio and suggestion_label(text):
                        article = replace(article, suggestion=(self.stack[-2].container, 0, ()))
                    elif 0 < ratio < 0.8 and self.inline_links.category(self.chunks):
                        if targets := self.inline_links.story_targets():
                            article = replace(article, suggestion=(self.stack[-2].container, 0, targets))
                if frame.tag == "p" and kind == "paragraph":
                    if 0.52 <= ratio < 0.75 and self.inline_links.lead(self.chunks):
                        article = replace(article, linked_lead=True)
                    if (not ratio and len(self.stack) >= 2 and self.stack[-2].container
                            and reading_label(text)):
                        article = replace(article, reading=(self.stack[-2].container, 0, 0))
                if (frame.tag == "li" and kind == "list" and len(self.stack) >= 3
                        and self.stack[-2].listing and self.stack[-3].container):
                    owner_id, listing = self.stack[-3].container, self.stack[-2].listing
                    tracker = self.stack[-2].plain_list
                    if (tracker and not ratio and tracker.start + tracker.plain == len(self.blocks)
                            and tracker.items == tracker.plain + 1
                            and (self.stack[-2].tag == "ol" or not (
                                picture or input_field or self.control or frame.list_barrier or frame.link_box
                            ))):
                        tracker.plain += 1
                    previous = self.blocks[-1].article if self.blocks else None
                    if (0 < ratio < 0.8
                            and (target := self.inline_links.reference(self.chunks, long_link=ratio >= 0.7))):
                        article = replace(article, reading=(owner_id, listing, target))
                    elif (0.52 <= ratio < 0.7 and not (frame.list_barrier or picture or input_field)
                          and self.inline_links.instructions(self.chunks)):
                        article = replace(article, instruction_links=True)
                    if (ratio >= 0.25 and previous and previous.suggestion
                            and previous.suggestion[0] == owner_id
                            and (targets := self.inline_links.story_targets())):
                        article = replace(article, suggestion=(owner_id, listing, targets))
            if (record and article and article.scope and not article.hint and not article.publication
                    and frame.region == "article" and kind == "paragraph" and not article.figure
                    and not ratio and not spans and not labels and not missing and not self.control):
                self.component_serial += 1
                article = replace(article, publication=(record, self.component_serial))
            if (article and not article.hint and frame.tag == "p" and kind == "paragraph"
                    and not spans and 0.52 <= ratio <= 0.8 and self.inline_links):
                if article.scope and frame.region == "article" and self.inline_links.embedded(self.chunks):
                    article = replace(article, embedded_links=True)
                elif ((article.scope or article.main) and frame.region in {"article", "main"}
                      and not frame.link_box and not self.control and not labels and not missing
                      and not article.widget and not article.publication and not article.figure
                      and self.inline_links.manual(self.chunks)):
                    article = replace(article, embedded_links=True)
            if (article and frame.region in {"article", "main", "body"} and not article.hint
                    and (frame.tag == "p" or (frame.tag == "em" and len(self.stack) > 1
                                              and self.stack[-2].tag == "p"))
                    and kind == "paragraph" and not spans and 0.52 <= ratio <= 0.8 and self.inline_links
                    and not frame.link_box and not self.control and not input_field and not labels
                    and not missing and not picture and not article.widget and not article.publication
                    and not article.figure and not article.box and not article.component
                    and not article.embedded_links and self.inline_links.cited_sentence(self.chunks)):
                article = replace(article, box=("linked_citation", 1))
            if (article and article.scope and not article.hint and frame.tag == "p"
                    and frame.region == "article" and kind == "paragraph" and not frame.link_box
                    and not self.control and not spans and not labels and not missing and ratio < 0.35
                    and self.inline_links and self.inline_links.facts(self.chunks)):
                article = replace(article, facts=True)
            if (article and not article.hint and not article.figure
                    and ((article.scope and frame.region == "article")
                         or (article.main and frame.region == "main" and not frame.link_box and not article.widget))
                    and not article.publication and frame.tag in {"h2", "h3", "h4"}
                    and ratio == 1 and not self.control
                    and not spans and not labels and not missing and len(text) <= 160
                    and self.inline_links and len(self.stack) >= 2):
                owner = self.stack[-2].container
                # A list card can wrap the heading itself in an anchor.
                if (not owner and len(self.stack) >= 3 and self.stack[-2].tag == "a"
                        and self.stack[-2].kind == "list" and self.stack[-2].link
                        and not frame.link_box):
                    owner = self.stack[-3].container
                if owner and (target := self.inline_links.section_target()):
                    key = owner, frame.tag, target
                    article = replace(article, section_link=key)
            if (article and kind == "heading" and frame.tag in {"h2", "h3", "h4", "h5"}
                    and not article.section_link and not frame.link_box and not self.control
                    and not article.hint and not article.publication and not article.figure and not article.widget
                    and 0.52 <= ratio <= 1 and not (spans or labels or missing or picture)
                    and self.inline_links and len(text) <= 160 and numbered_title(text)
                    and (target := self.inline_links.section_target())):
                key = self.stack[-2].container, frame.tag, target
                article = replace(article, section_link=key)
            if (article and article.scope and article.scope == self.abstract_scope
                    and frame.region == "article" and frame.tag in {"h2", "h3", "p"}
                    and not frame.link_box and not self.control and not input_field and not article.hint
                    and not article.publication and not article.widget and not article.figure
                    and len(self.stack) >= 2 and self.stack[-2].container
                    and ((frame.tag == "p" and self.blocks and self.blocks[-1].kind == "heading")
                         or (frame.tag in {"h2", "h3"} and not (ratio or spans or labels or missing or picture)))
                    and paper_text(text, heading=frame.tag != "p")):
                article = replace(article, paper=(frame.abstract, frame.tag, self.stack[-2].container))
            elif article and frame.abstract:
                # An ineligible block interrupts the abstract even at its edges.
                article = replace(article, paper=(frame.abstract, "", 0))
            if (article and (article.scope or article.main) and frame.region in {"article", "main"}
                    and kind in {"paragraph", "heading"} and not article.hint and not article.figure
                    and not article.publication and not article.widget and not article.component
                    and not frame.abstract and not frame.link_box and not self.control and not input_field
                    and not picture and not labels and not spans and not missing):
                if outline := self._outline(kind):
                    article = replace(article, outline=outline)
                    if (kind == "paragraph" and 0 < ratio <= 0.8 and " | " in text and len(text) <= 260
                            and self.inline_links and self.inline_links.citation_links == 1
                            and len(self.inline_links.spans) == 1 and self.inline_links.spans[0][0] == 0
                            and self.inline_links.spans == self.inline_links.labels
                            and (stamp := event_date(text, ratio))):
                        article = replace(article, event=stamp)
                if (frame.tag == "p" and frame.prose and not frame.list_barrier
                        and not article.interactive and frame.first_block == len(self.blocks)
                        and self.stack[-2].container and not ratio and 1 <= len(text) <= 64
                        and self.inline_links and self.inline_links.labels == [(0, len(self.chunks))]):
                    article = replace(article, comparison=(self.stack[-2].container, 0))
            if (article and frame.tag == "p" and frame.prose and kind == "paragraph"
                    and not self.control and not input_field and not picture and not frame.abstract
                    and not labels and not missing and not spans and not article.hint and not article.figure
                    and not article.widget and not article.publication and not article.component
                    and ratio < 0.52 and self.stack[-2].prose
                    and (len(text) >= 64 or text.startswith(("©", "Copyright ")))):
                article = replace(article, paragraph_parent=self.stack[-2].prose)
                if (0 < ratio < 0.25 and self.inline_links and len(text) <= 480
                        and (jump := self.inline_links.continuation(self.chunks, text))):
                    target, size = jump
                    if target in self.jumps:
                        self.jumps[target] = (-1, 0)
                    elif len(self.jumps) < 128:
                        self.jumps[target] = len(self.blocks), size
            if (article and frame is self.scored_label and frame.tag == "li" and not frame.list_barrier
                    and kind == "list" and 0 < ratio < 1 and ":" in text and len(text) <= 140
                    and not picture and not self.control and not input_field and self.stack[-2].listing
                    and self.inline_links and len(self.inline_links.spans) == 1):
                left, right = self.inline_links.spans[0]
                if left == 0 and "".join(self.chunks[right:]).lstrip().startswith(":"):
                    article = replace(article, label_list=self.stack[-2].listing)
                    if self.rating_images:
                        self.rating_images.remember(len(self.blocks), text)
            if self.rating_images:
                cards = self.rating_images
                if kind == "heading":
                    if article and len(cards.images) == len(cards.names) >= 4:
                        article = replace(article, rating_images=tuple(cards.images))
                    self.rating_images = None
                elif not cards.names or len(self.blocks) - cards.start > 500:
                    self.rating_images = None
            if (share and article and ratio == 1 and kind == "paragraph" and not self.control
                    and not frame.list_barrier and not picture and not input_field and not frame.abstract
                    and not spans and not labels and not missing and self.inline_links
                    and len(self.inline_links.spans) == 1):
                if length := share.suffix(self.chunks, text):
                    article = replace(article, share_label=length)
            if (article and frame.tag in _HEADINGS and frame.tag != "h1" and kind == "heading"
                    and not frame.link_box and not self.control and not labels and not missing
                    and self.inline_links and self.inline_links.first_local and len(self.inline_links.spans) == 1):
                if frame.fragment and ratio == 1:
                    article = replace(article, self_heading=True)
                elif 0 < ratio < 0.52 and len(text) <= 256:
                    length = self.inline_links.heading_marker(self.chunks, text)
                    if length and ratio < 0.35 and not any(end > len(text) - length for _, end in spans):
                        article = replace(article, marker_length=length)
                    elif (article.outline and not spans and self.heading_numbers is not None
                          and (size := self.inline_links.numbered_heading(self.chunks, text))):
                        if len(self.heading_numbers) == 128:
                            self.heading_numbers = None
                        else:
                            self.heading_numbers[len(self.blocks)] = size
            if (article and frame.tag == "p" and frame.first_block == len(self.blocks) and kind == "paragraph"
                    and not self.control and not ratio and not picture and not article.hint and not article.widget
                    and not article.figure and not article.publication and not article.component):
                owner = self.stack[-2]
                if (owner.tag in {"body", "main", "article", "section", "div"} and owner.paragraphs < 8
                        and owner.first_block + owner.paragraphs == len(self.blocks)):
                    owner.paragraphs += 1
            if self.sentence_list and ratio and frame.tag == "li" and self.inline_links:
                self.sentence_list.check(self.chunks, self.inline_links.spans)
            if (article and frame.tag == "p" and kind == "paragraph" and not self.control
                    and not frame.list_barrier and not ratio and text.endswith((":", "："))):
                self.list_intro = self.stack[-2], len(self.blocks) + 1
            if (frame is self.uncited and article and kind == "quote" and self.inline_links
                    and not picture and 0 < ratio < 0.25 and len(self.inline_links.spans) == 1
                    and len(self.inline_links.targets) == 1 and len(self.stack) >= 2 and service_call(text)):
                article = replace(article, paragraph_parent=self.stack[-2].prose)
            if (frame.tag == "figcaption" and self.inline_links and kind == "paragraph"
                    and article and article.hint == "article_caption" and article.scope and article.figure
                    and not (picture or spans or labels or missing or article.interactive)
                    and self.blocks and self.blocks[-1].kind == "quote"
                    and (speaker := speaker_range(self.chunks, text, self.inline_links))):
                article = replace(article, speaker=speaker)
            if self.example and frame.tag == "figcaption" and self.inline_links:
                self.example.check_label(self.chunks, self.inline_links.spans)
            offsets = ()
            if positions and -1 not in positions.values():
                offsets = tuple(positions[index] for index in indices)
            if self.inline_links and article:
                if ratio < 0.65:
                    self.inline_links.headlines = None
                    if not ratio and kind in {"heading", "paragraph"} and story_label(text):
                        self.inline_links.headlines = {}
                elif self.inline_links.headlines is not None and not self.control and not input_field:
                    if target := self.inline_links.headline_target():
                        article = replace(article, headline_target=target)
            block = Block(text=text, kind=kind, link_ratio=ratio, region=frame.region,
                          literal_spans=spans, article=article, notation=labels, math_images=missing,
                          math_image_offsets=offsets,
                          level=int(frame.tag[1]) if kind == "heading" and frame.tag in _HEADINGS else 0)
            self.blocks.append(self._associate(block, frame))
            if self.affiliate:
                owner, pitch = self.affiliate
                if (len(self.stack) < 2 or self.stack[-2] is not owner or frame.tag != "p"
                        or not self.inline_links or not pitch.paragraph(block, self.chunks, self.inline_links)):
                    self.affiliate = None
            if (frame.tag in {"h2", "h3", "h4"} and article and (article.scope or article.main)
                    and not ratio and not article.hint and frame.region in {"article", "main"}
                    and self.stack[-2].tag in {"div", "section"} and self.stack[-2].prose and pitch_title(text)):
                self.affiliate = self.stack[-2], AffiliatePanel(len(self.blocks) - 1)
            if self.table_resources:
                owner, links = self.table_resources
                if (len(self.stack) < 2 or self.stack[-2] is not owner or not self.inline_links
                        or not links.accept(block, self.inline_links)):
                    self.table_resources = None
            if (article and kind == "heading" and len(self.stack) >= 2 and not frame.link_box
                    and frame.region in {"body", "main", "article"} and TableResources.heading(block)):
                self.table_resources = self.stack[-2], TableResources()
            if self.offer and self.inline_links and 0 < ratio < 1:
                self.offer[1].inline_link(self.chunks, self.inline_links.spans)
            if self.signature and self.signature[1] == len(self.blocks) - 1:
                # Only the final date may be linked, immediately after the visible author.
                if (frame.tag != "blockquote" or len(self.chunks) != 2 or not self.inline_links
                        or self.inline_links.spans != [(1, 2)] or len(self.inline_links.targets) != 1
                        or not self.chunks[0].rstrip().endswith(")")):
                    self.signature = None
            if self.reading_section and self.inline_links:
                if not self.reading_section.check(block, self.inline_links, self.chunks, self.stack[-2].listing):
                    self.reading_section = None
            if (kind == "heading" and article and article.outline and text.endswith((":", "："))
                    and not ratio and frame.tag in {"h2", "h3", "h4", "h5"} and not frame.list_barrier):
                self.reading_section = ReadingSection(len(self.blocks) - 1, len(self.stack) - 1)
            if frame.table is not None:
                frame.table.record(frame.tag, len(self.blocks) - 1, self.inline_links)
        elif images:
            images.standalone += missing
        if self.inline_links:
            self.inline_links.reset()
        self.control = False
        self.chunks.clear()
        self.literals.clear()
        self.linked_chars = 0
        self.only_code = True
        self.line_break = False

    def _finish_formula(self, complete: bool) -> None:
        assert self.formula is not None
        value, label = self.formula.finish(complete)
        self.formula = None
        self.math_labels[label] = None
        group = self.stack[-1].math_group
        if label == "mathml" and group is not None and self.formula_images:
            self.formula_images.alternatives.add(group)
        if not value:
            self.handle_data(" ")
            return
        if self.chunks and (self.after_formula or self.chunks[-1][-1:].isalnum()):
            self.chunks.append(" ")
        self.literals[len(self.chunks)] = object()
        self.after_formula = False
        self.handle_data(value)
        self.after_formula = True

    def _finish_script(self, tag: str) -> None:
        i, self.script_start = self.script_start, None
        if (i is None or tag not in {"sup", "sub"} or self.stack[-1].tag != tag
                or not 1 <= len(self.chunks) - i <= 8):
            return
        if marker := script_marker(tag, self.chunks, i, i - 1 in self.literals):
            self.chunks[i:] = [marker]
            self.literals[i] = object()
            self.math_labels["html_superscript" if tag == "sup" else "html_subscript"] = None

    def handle_data(self, data: str) -> None:
        if self.formula is not None:
            self.formula.data(data)
            return
        frame = self.stack[-1]
        if frame.hidden or not data:
            return
        if (self.encoding and not data.isascii() and frame.literal is None and frame.kind != "code"
                and frame.region in {"body", "main", "article"} and "button" not in self.positions
                and "math" not in self.positions and "sup" not in self.positions
                and "sub" not in self.positions and len(self.chunks) not in self.literals):
            data = self.encoding.process(data)
        if self.after_formula:
            if data[0].isalnum():
                self.chunks.append(" ")
            self.after_formula = False
        if self.offer and "button" in self.positions:
            self.offer[1].button(data)
        if data.isspace() and frame.kind != "code":
            if self.chunks:
                self.chunks.append(" ")
            return
        if self.ratings:
            self.ratings.word_count(data)
        if frame.literal is not None and frame.kind != "code":
            self.literals[len(self.chunks)] = frame.literal
        if frame.article and "button" in self.positions:
            self.control = True
        if not self.free_text and not _CONTROL_TEXT.intersection(self.positions):
            self.free_text = True
        self.chunks.append(data)
        if self.images and self.images.series.eligible and not frame.photo_note:
            self.images.series.eligible = False
        if frame.link:
            self.linked_chars += sum(map(len, data.split()))
            if self.inline_links:
                self.inline_links.append(len(self.chunks) - 1)
        if self.inline_links and ("strong" in self.positions or "b" in self.positions):
            self.inline_links.emphasize(len(self.chunks) - 1)
        self.only_code &= frame.inline_code
        self.only_caption &= frame.caption
        if self.record and frame.kind == "paragraph":
            self.only_small &= "small" in self.positions
            self.only_italic &= "em" in self.positions or "i" in self.positions
            self.record.observe(frame.field)
        self.line_break = False

    def _close(self, tag: str) -> None:
        indices = self.positions.get(tag)
        if not indices:
            return
        target = indices[-1]
        direct = target == len(self.stack) - 1
        if (direct and tag not in _BOUNDARIES and not self.stack[-1].boundary
                and not self.stack[-1].button and not self.ratings and not self.data_grid
                and not self.article_table and not self.layout_photo):
            self.stack.pop()
            indices.pop()
            if not indices:
                del self.positions[tag]
            return
        # A layout div may be missing its closing tag before an explicit section end.
        layout_end = tag == "section" and len(self.stack) == target + 2 and self.stack[-1].tag == "div"
        while len(self.stack) > target:
            frame = self.stack[-1]
            if frame.boundary:
                self._flush()
            if self.section_note and (not direct or len(self.stack) == self.section_note.depth):
                if direct and frame.tag == "aside":
                    self.section_note.finish(self.blocks)
                self.section_note = None
            if self.expanded and len(self.stack) <= self.expanded.depth + 1:
                if len(self.stack) == self.expanded.depth:
                    if direct:
                        self.expanded.finish(self.blocks)
                    self.expanded = None
                elif not direct or frame.tag != "details" or not self.expanded.close(self.blocks):
                    self.expanded = None
            if self.affiliate and self.affiliate[0] is frame:
                if direct:
                    self.affiliate[1].finish(self.blocks)
                self.affiliate = None
            if self.offer and not direct and frame.tag in {"form", "button", "a"}:
                self.offer[1].invalid = True
            if self.offer and frame is self.offer[0]:
                if direct:
                    self.offer[1].finish(self.blocks)
                self.offer = None
            if self.card and frame is self.card[0]:
                if direct and self.card[2]:
                    mark_preview(self.blocks, self.card[1], self.card[2], self.card_targets)
                self.card = None
            if direct and frame.continuation:
                key, start = frame.continuation
                if self.jumps[key][0] >= 0 and 2 <= len(self.blocks) - start <= 96:
                    self.destinations[key] = start, len(self.blocks)
            if (direct and frame.tag == "tr" and frame.first_block >= 0 and frame.table and not frame.table.layout):
                mark_numbered_row(self.blocks, frame.first_block)
            if self.ratings:
                if frame.tag == "tr" and (not direct or not self.ratings.finish_row(self.blocks)):
                    self.ratings = None
                elif frame.tag == "table":
                    if direct:
                        self.ratings.finish(self.blocks)
                    self.ratings = None
            if self.article_table:
                grid = self.article_table
                if not direct:
                    self.article_table = None
                elif frame.tag in _CELLS:
                    if not grid.close_cell(len(self.blocks)):
                        self.article_table = None
                elif frame.tag == "tr" and not grid.close_row():
                    self.article_table = None
                elif frame.tag == "table":
                    grid.finish(self.blocks)
                    self.article_table = None
            if self.data_grid:
                if frame.tag == "tr":
                    if not direct or not self.data_grid.finish_row(self.blocks):
                        self.data_grid = None
                elif frame.tag == "table":
                    if direct:
                        self.data_grid.finish(self.blocks)
                    self.data_grid = None
            if self.layout_photo:
                if not direct or (tag in {"p", "div"} and len(self.blocks) != self.layout_photo.first + 1):
                    self.layout_photo = None
                elif len(self.stack) == self.layout_photo.depth:
                    if tag == "table":
                        self.layout_photo.finish(self.blocks)
                    self.layout_photo = None
            if self.box_links and self.box_links[0] is frame:
                if len(self.box_links[1]) != len(self.blocks) - frame.first_block - 1:
                    frame.box = ""
                self.box_links = None
            if direct and frame.first_block >= 0 and (frame.box or self.stack[-2].box):
                parent = self.stack[-2]
                count = len(self.blocks) - frame.first_block
                if (parent.box and count == 1 and frame.first_block == parent.first_block
                        and (frame.tag in _HEADINGS or frame.section_heading)):
                    parent.box_title = True
                if frame.box and frame.box_title and 2 <= count <= 25:
                    first = self.blocks[frame.first_block]
                    if first.article:
                        mark = replace(first.article, box=(frame.box, count))
                        self.blocks[frame.first_block] = replace(first, article=mark)
            if direct and frame.button and not self.chunks and frame.button[0] + 1 == len(self.blocks):
                mark_button(self.blocks, frame.button[1])
            if frame.panel and (direct or (layout_end and frame.tag == tag and frame.panel[1])):
                first, category = frame.panel
                if self.panel_range != (first, len(self.blocks), category):
                    self.panel_range = first, len(self.blocks), category
                    if category == "consent":
                        if direct:
                            mark_consent(self.blocks, first)
                    elif category == "writer":
                        if direct:
                            mark_writer(self.blocks, first)
                    elif category == "post":
                        if direct:
                            if self.media is not None:
                                if len(self.media) < 128:
                                    self.media.append((first, len(self.blocks)))
                                else:
                                    self.media = None
                            mark_post(self.blocks, first)
                            if self.signature and self.posts is not None:
                                start, index, name, key = self.signature
                                if start == first and index == len(self.blocks) - 1 and 1 <= index - start <= 7:
                                    if len(self.posts) < 128:
                                        self.posts.append((start, index + 1, name, key))
                                    else:
                                        self.posts = None
                                self.signature = None
                    elif category == "reader_comments":
                        if direct:
                            mark_comments(self.blocks, first, self.stories)
                    elif category == "comments":
                        if direct:
                            mark_replies(self.blocks, first)
                    elif category == "products":
                        if direct:
                            mark_products(self.blocks, first)
                    elif category == "coupon":
                        if self.form_field_at == len(self.blocks):
                            mark_offer(self.blocks, first)
                    elif category == "choice_menu":
                        parent = self.stack[-2]
                        if direct and parent.panel == (first - 3, "") and len(self.blocks) == first + 2:
                            parent.panel = first - 3, "choice_pending"
                        mark_panel(self.blocks, first)
                    elif category in {"choice_pending", "notes"}:
                        mark_panel(self.blocks, first)
                    elif category in SERVICE_BOXES:
                        mark_panel(self.blocks, first)
                        if direct:
                            mark_service(self.blocks, first, category)
                    elif category:
                        mark_outside(self.blocks, first, category)
                    else:
                        mark_panel(self.blocks, first)
                        if direct and 2 <= len(self.blocks) - first <= 9 and self.blocks[-1].link_ratio == 1:
                            mark_story_box(self.blocks, first)
            if self.highlights is frame:
                self.highlights = None
                start = frame.first_block
                count = len(self.blocks) - start
                if direct and start >= 0 and 2 <= count <= 6:
                    first = self.blocks[start]
                    if first.article:
                        mark = replace(first.article, highlights=count)
                        self.blocks[start] = replace(first, article=mark)
            if (direct and 2 <= frame.paragraphs < 4 and frame.region == "body" and not frame.link_box
                    and any(b.article and b.article.hint == "article_title"
                            for b in self.blocks[max(0, frame.first_block - 3):frame.first_block])):
                frame.finish_lead(self.blocks)
            elif direct and frame.paragraphs >= 4:
                frame.finish_lead(self.blocks)
            if self.sidebar_outline:
                side = self.sidebar_outline
                if len(self.stack) == side.depth:
                    if direct:
                        side.finish(self.blocks)
                    self.sidebar_outline = None
                elif not side.stop and len(self.stack) == side.depth + 1:
                    if direct and frame.tag == "aside":
                        side.stop = len(self.blocks)
                    else:
                        self.sidebar_outline = None
            if self.local_outline:
                outline = self.local_outline
                if len(self.stack) == outline.depth:
                    if direct:
                        outline.finish(self.blocks)
                    self.local_outline = None
                elif not outline.closed:
                    if not direct:
                        self.local_outline = None
                    elif len(self.stack) == outline.depth + 1:
                        n = len(self.blocks) - outline.start
                        if n == len(outline.targets) and 3 <= n <= 64:
                            outline.closed = True
                        else:
                            self.local_outline = None
            if self.reading_section:
                reading = self.reading_section
                if not direct:
                    self.reading_section = None
                elif len(self.stack) == reading.depth:
                    reading.finish(self.blocks)
                    self.reading_section = None
                elif frame.tag in {"ul", "ol"} and not reading.close_list():
                    self.reading_section = None
            if self.heading_list and (not direct or len(self.stack) == self.heading_list.depth):
                if direct and frame.tag == "ul":
                    self.heading_list.finish(self.blocks)
                self.heading_list = None
            if self.directory and (not direct or len(self.stack) == self.directory.depth):
                if direct and frame.tag == "ul":
                    self.directory.finish(self.blocks)
                self.directory = None
            if self.sentence_list and (not direct or len(self.stack) == self.sentence_list.depth):
                if direct and frame.tag in {"ul", "ol"}:
                    self.sentence_list.finish(self.blocks)
                self.sentence_list = None
            if self.definitions and (not direct or len(self.stack) == self.definitions.depth):
                if direct and frame.tag == "dl":
                    self.definitions.finish(self.blocks)
                self.definitions = None
            if self.example and (not direct or len(self.stack) == self.example.depth):
                if direct and frame.tag == "figure" and frame.article:
                    self.example.finish(self.blocks, frame.article)
                self.example = None
            if frame.plain_list and frame.tag == tag:
                if tag == "ol":
                    frame.plain_list.finish(self.blocks, self.stack[-2].container)
                elif direct:
                    frame.plain_list.label(self.blocks, self.stack[-2].container)
            if direct and frame.image_start and self.images:
                if frame.tag != "p":
                    self.images.finish(frame.image_start, len(self.stack), self.blocks, self.stack[-2])
                elif self.caption_paragraph is frame:
                    self.images.explicit = frame.image_start == (self.images.count, len(self.blocks) - 1)
                    self.caption_paragraph = None
                if (frame.image_start == (self.images.count - 1, len(self.blocks))
                        and self.images.usable and len(self.stack) >= 2):
                    parent = self.stack[-2]
                    if frame.tag == "figure":
                        self.figure_parent = parent
                    elif frame.tag == "div":
                        self.portrait = parent, self.images.count, len(self.blocks)
                    elif frame.tag == "p":
                        run = 1
                        if (self.gallery and self.gallery[0] is parent
                                and self.gallery[1:3] == frame.image_start):
                            run += self.gallery[3]
                        self.gallery = parent, self.images.count, len(self.blocks), run
            self.stack.pop()
            positions = self.positions[frame.tag]
            positions.pop()
            if not positions:
                del self.positions[frame.tag]

    def handle_endtag(self, tag: str) -> None:
        if (tag in _SEPARATE and self.chunks and self.stack[-1].tag == tag and not self.stack[-1].hidden
                and not self.chunks[-1][-1:].isspace()):
            self.chunks.append(" ")
        if self.break_span:
            frame, size = self.break_span
            self.break_span = None
            if (tag == "span" and self.stack[-1] is frame and len(self.chunks) == size
                    and not self.chunks[-1][-1:].isspace()):
                self.chunks.append(" ")
        if self.share and not self.share.complete and (
            self.stack[-1].tag != tag or not self.share.close(tag, len(self.stack), len(self.chunks))
        ):
            self.share = None
        if self.formula is not None:
            if tag == "math" and self.formula.muted not in _ISOLATED and not self.formula.nested:
                self._finish_formula(True)
                return
            if self.formula.muted or tag not in self.positions:
                self.formula.end(tag)
                return
            self._finish_formula(False)
        if self.script_start is not None and not (tag in {"em", "i"} and self.stack[-1].tag == tag):
            self._finish_script(tag)
        if self.stack[-1].suppressed and self.stack[-1].tag != tag and tag in self.positions:
            # A stray end tag in a template must not reopen visible content.
            target = self.positions[tag][-1]
            blockers = [t for t in _ISOLATED if t in self.positions and self.positions[t][-1] > target]
            # An end tag of an HTML element outside an open SVG closes the SVG too, as in browsers.
            if blockers and (blockers != ["svg"] or any(
                    i > self.positions["svg"][-1] for t in ("foreignobject", "desc", "title")
                    for i in self.positions.get(t, ()))):
                return
        if self.page_form is not None and tag in {"article", "form"}:
            self.page_form.end(tag, self.positions)
        if (table := self.stack[-1].table) is not None and tag in {"td", "tr", "table"}:
            table.end(tag, self.blocks)
        self._close(tag)

    def _close_sibling(self, previous: tuple[str, ...], containers: tuple[str, ...]) -> None:
        # Bound the lookup by the fixed set of possible tags, even in deep trees.
        pos = self.positions
        index = max((pos[t][-1] for t in previous if t in pos), default=0)
        if not index or index < self.stack[-1].hidden_at:
            return
        if any(t in pos and pos[t][-1] > index for t in containers):
            return
        self._close(self.stack[index].tag)

    def _close_optional(self, tag: str) -> None:
        # HTMLParser reports tags literally. End a previous sibling before
        # inheriting its visibility, links, literal spans or landmark.
        pos = self.positions
        if self.stack[-1].suppressed and pos.keys() & _ISOLATED:
            return
        if tag in _BOUNDARIES and "p" in pos:
            self._close_sibling(("p",), _P_SCOPE)
        if tag == "li" and "li" in pos:
            self._close_sibling(("li",), _LIST_CONTAINERS)
        elif tag in _DEFINITIONS:
            self._close_sibling(_DEFINITIONS, ("dl", "table", "td", "th"))
        elif tag in _HEADINGS and self.stack[-1].tag in _HEADINGS:
            self._close(self.stack[-1].tag)
        elif tag in _CELLS or tag == "tr" or tag in _TABLE_SECTIONS:
            if "table" in pos:
                self._close_sibling(_CELLS, ("tr", "table"))
                if tag not in _CELLS:
                    self._close_sibling(("tr",), ("table",))
                if tag in _TABLE_SECTIONS:
                    self._close_sibling(_TABLE_SECTIONS, ("table",))
        elif tag == "a" and "a" in pos and not self.stack[-1].hidden:
            self._close("a")

    def _link_box(self, tag: str, fields: dict[str, str]) -> bool:
        if "class" not in fields or "id" in fields or len(fields["class"]) > 256 or len(tag) > 32:
            return link_box(tag, fields)
        key = tag, fields["class"]
        if key in self.class_boxes:
            return self.class_boxes[key]
        value = link_box(tag, fields)
        if len(self.class_boxes) < 512:
            self.class_boxes[key] = value
        return value

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.break_span = None
        # A short subscript can alternate italic letters with plain digits.
        if self.script_start is not None and (
                attrs or tag not in {"em", "i"} or self.stack[-1].tag not in {"sub", "sup"}):
            self.script_start = None
        if self.formula is not None:
            if self.formula.muted or tag not in _BOUNDARIES:
                fields = {k: v or "" for k, v in attrs}
                hidden = _visibility(tag, fields, self.stack[-1])[0]
                self.formula.start(tag, fields, hidden=hidden, empty=tag in _VOID)
                return
            self._finish_formula(False)
        if ("head" in self.positions and tag in _BOUNDARIES
                and not self.positions.keys() & _ISOLATED):
            self._close("head")
        if "svg" in self.positions and (tag in _SVG_BREAKOUT or tag == "font" and {k for k, _ in attrs} & {
                "color", "face", "size"}):
            # An unclosed <svg> must not swallow the page: browsers leave it at the first HTML element.
            start = self.positions["svg"][-1]
            if not any(i > start for t in ("foreignobject", "desc", "title") for i in self.positions.get(t, ())):
                self._close("svg")
        if tag in _OPTIONAL_STARTS:
            self._close_optional(tag)
        parent = self.stack[-1]
        following = tag == "p" and self.figure_parent is parent and not self.chunks
        self.figure_parent = None
        fields = {k: v or "" for k, v in attrs}
        if self.rating_images:
            if promotional_label(fields):
                self.rating_images = None
            elif tag == "a":
                self.rating_images.link = bool(link_target(fields) and not fields.get("role", "").strip()
                                               and not fields.keys() & {"onclick", "aria-disabled", "download"})
        if self.uncited and (tag not in {"a", "b", "em", "strong", "span", "i"}
                             or "cite" in fields or fields.get("role", "").strip()):
            self.uncited = None
        if self.affiliate and (_visibility(tag, fields, parent)[0] or not self.affiliate[1].accept(tag, fields)):
            self.affiliate = None
        if self.offer:
            offer = self.offer[1]
            if "inert" in fields or "disabled" in fields or fields.get("aria-disabled", "").strip().lower() == "true":
                offer.invalid = True
            if tag in {"input", "form", "a", "button"}:
                available = not _visibility(tag, fields, parent)[0]
                if tag == "a":
                    destination = link_target(fields).partition("#")[0]
                    available = available and bool(destination) and not any(c.isspace() for c in destination)
                offer.observe(tag, fields, available, "form" in self.positions)
            elif tag == "q" and not _visibility(tag, fields, parent)[0] and offer.quote_at == -1:
                offer.quote_at = len(self.blocks)
            elif tag in {"q", "code", "kbd", "samp", "blockquote", "pre", "select", "textarea", "table"}:
                offer.invalid = True
        if self.card:
            owner, start, destination = self.card
            if (tag not in {"h2", "h3", "h4", "p", "a", "em", "strong", "b", "i", "span", "br"}
                    or fields.keys() & {"role", "onclick", "aria-disabled", "tabindex"}
                    or _visibility(tag, fields, parent)[0]):
                self.card = None
            elif tag == "a":
                dest = link_target(fields).partition("#")[0]
                if (destination or parent.tag not in _HEADINGS or self.stack[-2] is not owner
                        or len(self.blocks) != start or not 1 <= len(dest) <= 512
                        or not dest.isprintable() or any(c.isspace() or c == "@" for c in dest)):
                    self.card = None
                else:
                    self.card = owner, start, dest
            elif tag in _BOUNDARIES and parent is not owner:
                self.card = None
        if self.highlights and (
            tag not in {"div", "p", "ul", "ol", "li", "span", "b", "i", "strong", "em", "h2", "h3", "h4"}
            or fields.get("role", "").strip() or "hidden" in fields
            or fields.get("aria-hidden", "").strip().lower() == "true" or "onclick" in fields
        ):
            self.highlights = None
        if self.definitions and (link_box(tag, fields) or not self.definitions.accept(
                len(self.stack), parent.tag, tag, fields, len(self.blocks))):
            self.definitions = None
        if self.example and (link_box("div", fields)
                             or not self.example.accept(len(self.stack), parent.tag, tag, fields)):
            self.example = None
        if self.reading_section and (
            link_box(tag, fields) or _visibility(tag, fields, parent)[0]
            or not self.reading_section.accept(len(self.stack), parent.tag, tag, fields)
        ):
            self.reading_section = None
        if self.sentence_list and (link_box(tag, fields) or not self.sentence_list.accept(
                len(self.stack), parent.tag, tag, fields, len(self.blocks))):
            self.sentence_list = None
        if self.directory and (link_box(tag, fields) or not self.directory.accept(
                len(self.stack), parent.tag, tag, fields, len(self.blocks))):
            self.directory = None
        if self.heading_list and (
            link_box(tag, fields) or _visibility(tag, fields, parent)[0]
            or not self.heading_list.accept(len(self.stack), parent.tag, tag, fields, len(self.blocks))
        ):
            self.heading_list = None
        boxed, barrier = parent.link_box, parent.list_barrier
        own_box = False
        if self.inline_links and not barrier and (tag in _BOUNDARIES or tag in {"a", "span", "button"}
                                                 or "-" in tag) and self._link_box(tag, fields):
            boxed = own_box = True
            barrier = not layout_wrapper(tag, fields)
        if self.inline_links and "role" in fields and fields["role"].strip().lower() in {
            "toolbar", "menu", "menubar", "menuitem", "tablist", "listbox", "button", "dialog",
        }:
            boxed = barrier = True
        if self.section_note and (_visibility(tag, fields, parent)[0]
                                  or not self.section_note.accept(tag, fields, parent.tag,
                                                                  len(self.stack), len(self.blocks))):
            self.section_note = None
        if self.expanded:
            group = self.expanded
            if len(self.stack) == group.depth:
                if tag != "details":
                    group.finish(self.blocks)
                    self.expanded = None
            else:
                extra = tag == "a" and not group.pending and not _HEADINGS.isdisjoint(self.positions)
                if not group.accept(tag, fields, parent.tag, parent.fragment,
                                    _visibility(tag, fields, parent)[0], boxed or barrier or extra):
                    self.expanded = None
        if self.box_links and (barrier or "onclick" in fields or tag in {"button", "input", "form"}
                               or fields.get("aria-disabled", "").strip().lower() == "true"):
            self.box_links[0].box = ""
            self.box_links = None
        if self.box_links and tag == "a":
            frame, targets = self.box_links
            # One distinct destination per visible item, compared only inside the parser.
            target = link_target(fields).partition("#")[0]
            if (not target or target in targets or len(targets) >= 12
                    or len(self.blocks) != frame.first_block + 1 + len(targets)
                    or _visibility(tag, fields, parent)[0] or not target.strip()
                    or any(c.isspace() or ord(c) < 32 for c in target)):
                frame.box = ""
                self.box_links = None
            else:
                targets.add(target)
        if self.share and not self.share.complete and (
            barrier or not self.share.open(tag, fields, len(self.stack) + 1, len(self.chunks))
        ):
            self.share = None
        if (self.inline_links and tag == "a" and not self.chunks and not parent.link and not parent.hidden
                and not barrier and parent.region in {"main", "article", "body"} and parent.kind == "paragraph"
                and not parent.inline_code and not parent.literal and "href" in fields):
            self.share = ShareQuote.begin(len(self.stack) + 1, fields, link_target(fields))
        if self.inline_links and tag == "a" and "href" in fields:
            # Do not let an empty or inaccessible anchor confirm a choice panel.
            if parent.panel and len(self.stack) >= 2:
                outer = parent if parent.panel[1] == "choice_pending" else self.stack[-2]
                if outer.panel and outer.panel[1] in {"choice_pending", "choice_panel"}:
                    start, state = outer.panel
                    if (state == "choice_pending" and len(self.blocks) == start + 5 and not parent.hidden
                            and not _visibility(tag, fields, parent)[0] and link_target(fields)
                            and "disabled" not in fields
                            and fields.get("aria-disabled", "").strip().lower() != "true"):
                        outer.panel = start, "choice_panel"
                    else:
                        outer.panel = start, ""
            if self.images and self.images.latest and len(self.blocks) <= self.images.latest[0] + 1:
                plain = (not self.inline_links.spans and not boxed and not parent.hidden
                         and not fields.keys() & {"onclick", "aria-disabled", "role"}
                         and link_target(fields).partition("#")[0])
                self.images.signature_link = len(self.blocks) if plain else -1
            if parent.tag == "li":
                self.scored_label = None
                if (not self.chunks and not boxed and not parent.link and not parent.hidden
                        and not fields.keys() & {"onclick", "aria-disabled", "role"} and link_target(fields)):
                    self.scored_label = parent
            if parent.panel and parent.panel[1] == "post" and self.posts is not None:
                self.signature = None
                if (len(self.chunks) == 1 and not self.inline_links.spans and not boxed
                        and not _visibility(tag, fields, parent)[0] and (sig := post_target(fields))):
                    self.signature = parent.panel[0], len(self.blocks), *sig
            inside = parent.region == "article" or (
                parent.region == "main" and parent.article is not None and bool(parent.article.main)
            )
            fragment = section = ""
            if parent.tag in _HEADINGS and not parent.link:
                fragment = parent.fragment
                if len(self.stack) >= 2 and self.stack[-2].tag == "section":
                    section = self.stack[-2].fragment
            citation = (parent.tag == "cite" and len(self.stack) >= 2 and (
                self.stack[-2].tag == "p" or (self.stack[-2].tag == "cite" and len(self.stack) >= 3
                                              and self.stack[-3].tag == "p")))
            if parent.region == "body" and (parent.kind == "heading" or (
                    self.inline_links.headlines is None and (parent.tag == "p" or citation))):
                inside = True
            if (self.inline_links.headlines is not None and ("onclick" in fields
                    or fields.get("aria-disabled", "").strip().lower() == "true"
                    or _visibility(tag, fields, parent)[0])):
                self.inline_links.headlines = None
            command = parent.kind == "heading" and "onclick" in fields
            if parent.kind == "list" and ("onclick" in fields or "aria-disabled" in fields):
                command = True
            self.inline_links.start(fields, blocked=boxed or command or not inside, fragment=fragment, section=section,
                                    paragraph=(parent.tag == "p" or citation) and not parent.link,
                                    cited=citation)
        if self.layout_photo and (
            _visibility(tag, fields, parent)[0] or not self.layout_photo.accept(parent.tag, tag, fields)
            or (tag in {"p", "div"} and (self.chunks or len(self.blocks) != self.layout_photo.first))
        ):
            self.layout_photo = None
        if self.ratings and (_visibility(tag, fields, parent)[0] or not self.ratings.accepts(tag, fields)):
            self.ratings = None
        if self.article_table:
            grid = self.article_table
            # Scripts and styles in the sharing cell never supply article text.
            if not (tag in {"script", "style"} and grid.summary and grid.in_cell and grid.columns == 2):
                if _visibility(tag, fields, parent)[0] or not grid.accepts(tag, fields, len(self.blocks)):
                    self.article_table = None
        if self.data_grid and (_visibility(tag, fields, parent)[0] or not self.data_grid.accepts(tag, fields)):
            self.data_grid = None
        table = parent.table
        if self.page_form is not None:
            if not self.page_form.blocked:
                self.page_form.start(tag, fields, parent.region, self.positions)
            if tag == "table":
                if table:
                    table.notice = False
                table = None if "table" in self.positions else LayoutTable(fields)
            elif table is not None:
                if table.notice and tag == "img" and _visibility(tag, fields, parent)[0]:
                    table.notice = False
                table.start(tag, fields)
        if tag in _VOID:
            if (tag == "meta" and parent.article and parent.tag == "head" and not self.blocks and len(fields) == len(attrs)
                    and (len(self.stack) == 2 or (len(self.stack) == 3 and self.stack[1].tag == "html"))):
                record_description(self.properties, fields)
            if (tag == "input" and parent.article and fields.get("type", "").strip().lower() != "hidden"
                    and not _visibility(tag, fields, parent)[0]):
                self.has_input = True
                if ("form" in self.positions and not parent.hidden
                        and fields.get("type", "").strip().lower() not in {"reset", "button", "submit"}):
                    self.form_field_at = len(self.blocks)
            if tag not in {"hr", "br", "img"} or _visibility(tag, fields, parent)[0]:
                return
            if (tag == "img" and self.formula_images and not parent.inline_code
                    and parent.kind != "code" and not parent.literal
                    and self.formula_images.image(parent.math_group, fields, len(self.chunks))):
                # A formula on a line of its own interrupts a run of line breaks.
                self.line_break = False
                if self.chunks and self.chunks[-1][-1:].isalnum():
                    # Omitting a formula between two numbers must never fuse them.
                    self.after_formula = True
            if tag == "img" and parent.article and self.images:
                self.saw_image = True
                eligible = (not self.chunks and not parent.article.hint
                            and parent.region in {"article", "main", "body"})
                self.images.image(fields, parent.article.scope, len(self.stack),
                                  len(self.blocks) if eligible else -1)
                self.images.series.eligible = bool(self.images.latest and parent.image_holder)
                self.images.credit_main = None
                if (self.images.latest and not parent.link and not parent.inline_code
                        and not parent.article.widget and not parent.article.interactive
                        and not parent.article.publication
                        and (parent.article.main or parent.article.scope or parent.region == "body")
                        and "onclick" not in fields
                        and fields.get("src", "").strip()
                        and all(fields.get(key, "").strip() not in {"0", "1"} for key in ("width", "height"))):
                    self.images.credit_main = parent.article.main
                if (self.rating_images and eligible and parent.link and parent.tag == "a"
                        and not parent.article.widget and not parent.article.interactive
                        and not parent.inline_code and fields.get("src", "").strip()
                        and not fields.get("role", "").strip() and "onclick" not in fields
                        and all(fields.get(k, "").strip() not in {"0", "1"} for k in ("width", "height"))):
                    self.rating_images.image(len(self.blocks), fields.get("alt", "").strip())
            if tag == "hr":
                self._flush()
            if tag == "br":
                if parent.kind == "code":
                    self.chunks.append("\n")
                elif self.line_break:
                    self._flush()
                else:
                    self.chunks.append(" ")
                    self.line_break = True
            return

        # The field's value is never prose. Separate adjacent words around
        # a visible control without adding whitespace to code or hidden text.
        if (tag == "textarea" and self.chunks and parent.kind != "code" and not parent.hidden
                and not _visibility("span", fields, parent)[0]):
            self.chunks.append(" ")
        hidden, suppressed = _visibility(tag, fields, parent)
        region = _region(tag, fields, parent.region)
        kind = _kind(tag, parent.kind)
        if tag == "p" and parent.tag == "dd":
            # Paragraphs of a definition, as in reference documentation, are
            # prose about the term. A definition written as bare text stays a list item.
            kind = "paragraph"
        if (self.preserve_math and not hidden and not parent.hidden and not parent.inline_code
                and kind != "code" and region == parent.region):
            if tag == "math":
                self.formula = Formula()
                return
            if (tag in {"sub", "sup"} and not fields and not parent.link and self.chunks
                    and not parent.literal and not self.after_formula
                    and "sub" not in self.positions and "sup" not in self.positions):
                self.script_start = len(self.chunks)
        boundary = (not parent.hidden or not hidden) and (
            (tag in _BOUNDARIES and parent.kind != "code") or region != parent.region
        )
        if boundary:
            self._flush()
            if hidden or tag not in {"p", "div", "dd"}:
                self.label = None
        elif tag in {"th", "td"} and self.chunks and not hidden:
            self.chunks.append(" ")
        elif tag == "a" and self.chunks and region == "nav" and not hidden:
            self.chunks.append(" ")
        if not hidden and (tag in {"button", "select", "textarea", "option"}
                           or fields.get("role", "").strip().lower() in {
                               "button", "tab", "link", "menuitem", "switch", "checkbox", "radio"
                           }):
            self.control = True
            self.label = None
        if tag in _SEPARATE and not hidden and self.chunks and not self.chunks[-1][-1:].isspace():
            # Form controls render as separate boxes. Never fuse their words.
            self.chunks.append(" ")
        self.positions.setdefault(tag, []).append(len(self.stack))
        literal = parent.literal
        if literal is None and tag in _LITERALS:
            literal = object()
        article = parent.article
        # Custom containers may label descendant blocks. They never add
        # block boundaries or force a split inside a sentence.
        if article is not None and (boundary or "-" in tag) and not hidden:
            scope = article.scope
            if (article.component or article.hint == "article_header") and _region(
                    tag, fields, "body") in {"main", "article"}:
                # An explicit body container overrides a weak ancestor label.
                article = ArticleMark(scope)
            if tag == "article" or (not scope and region == "article"):
                self.article_serial += 1
                scope = self.article_serial
                if article.scope or article.main:
                    owner = article.scope, article.main
                    self.stories[owner] = 0 if owner in self.stories else scope
            self.component_serial += 1
            opening = article.opening if scope == article.scope else 0
            main = article.main if not scope else 0
            if not scope and region == "main" and (tag == "main" or parent.region != "main"):
                main = self.component_serial
            header = region == "header"
            # Reuse only unchanged immutable ancestry for the exact same class.
            # Component identifiers and scope transitions must still be evaluated.
            if (scope == article.scope and len(fields) == 1 and "class" in fields
                    and len(fields["class"]) <= 256):
                key = tag, fields["class"], header
                if self.plain_sections.get(key) is not article:
                    marked = mark_section(tag, fields, article, scope, self.component_serial, header=header,
                                          ordinary=self.ordinary)
                    if marked is article and len(self.plain_sections) < 512:
                        self.plain_sections[key] = article
                    article = marked
            else:
                article = mark_section(tag, fields, article, scope, self.component_serial, header=header,
                                       ordinary=self.ordinary)
            if article.main != main or article.opening != opening:
                article = replace(article, main=main, opening=opening)
            if (fields and tag in {"div", "p", "section"} and not article.hint and not article.box
                    and self.blocks and self.blocks[-1].article and self.blocks[-1].article.interactive
                    and region in {"main", "article"} and not boxed and feedback_label(fields)):
                article = replace(article, box=("field_error", 1))
            if (tag == "aside" and parent.region in {"article", "main"} and region == "aside"
                    and (main or scope) and not article.hint and not parent.link_box
                    and not link_box("div", fields) and opening_label(fields)):
                article = replace(article, opening=self.component_serial)
            if (tag == "p" and "class" in fields and not boxed
                    and not article.hint and small_title(fields)):
                article = replace(article, small_print="title")
            if following and not boxed and (main or scope) and region in {"article", "main"}:
                self.after_picture = True
        caption = bool(article and not boundary and not hidden
                       and (parent.caption or inline_caption(tag, fields)))
        # Pass the hot ancestry fields in declaration order. Keyword binding on
        # every tag would also walk all the rarely used optional frame fields.
        frame = _Frame(
            tag, region, kind, hidden, parent.link or (tag == "a" and "href" in fields),
            parent.inline_code or tag == "code", boundary, literal, article, caption,
            suppressed, (parent.hidden_at or len(self.stack)) if hidden else 0, boxed, barrier, table,
        )
        # Some editors represent a line break as an empty span. Never
        # separate words wrapped in ordinary inline emphasis or code.
        if (tag == "span" and article and not hidden and parent.tag in {"p", "div", "section", "article", "main"}
                and not parent.hidden and not boundary and not frame.link and kind == "paragraph"
                and region in {"body", "main", "article"} and not parent.inline_code and not literal
                and not self.control and not article.hint and self.chunks
                and "class" in fields and len(fields["class"]) <= 256
                and not self.positions.keys() & {"table", "li", "blockquote", "form", "button"}
                and {"br", "line-break", "linebreak"}.intersection(fields["class"].lower().split())
                and not {"onclick", "role", "aria-label", "contenteditable"}.intersection(fields)):
            self.break_span = frame, len(self.chunks)
        if (tag == "blockquote" and article and boundary and parent.prose and not hidden and not boxed
                and (article.main or article.scope) and region in {"main", "article"}
                and not fields.keys() & {"cite", "role", "tabindex", "onclick"}):
            self.uncited = frame
        if self.formula_images and not hidden:
            frame.math_group = self.formula_images.group(tag, fields, None if boundary else parent.math_group)
        if not article:
            self.stack.append(frame)
            return

        if not hidden and not article.scope and region in {"body", "main", "header"}:
            frame.summary_barrier = (parent.summary_barrier or "onclick" in fields
                                     or (boxed and self._link_box("div", fields))
                                     or (boundary and bool(fields) and promotional_label(fields)))
        if (tag == "aside" and not hidden and boundary and region == "aside"
                and parent.region in {"article", "main"} and parent.container and self.blocks
                and not (parent.link or parent.link_box or article.hint or article.widget or link_box("div", fields))
                and fields.keys() <= {"class", "id", "lang", "dir", "role"}
                and not SectionNote.unrelated(fields) and fields.get("role", "").lower() in {"", "note"}):
            before = self.blocks[-1]
            if (before.kind == "paragraph" and before.article
                    and before.article.paragraph_parent == parent.container):
                self.section_note = SectionNote(len(self.blocks), len(self.stack) + 1)
        if tag == "details":
            if ("open" not in fields or hidden or boxed or barrier or parent.link
                    or parent.tag not in {"body", "div", "section", "main", "article"}
                    or region not in {"body", "main", "article"} or region != parent.region
                    or fields.keys() - {"class", "id", "open", "lang", "dir"}
                    or len(self.positions[tag]) != 1 or article.hint or article.widget
                    or self.positions.keys() & {"nav", "aside", "form", "header", "footer", "li", "table"}):
                self.expanded = None
            elif not self.expanded or self.expanded.ends[-1] != len(self.blocks):
                self.expanded = ExpandedGuide(len(self.stack), len(self.blocks))
        if self.sidebar_outline:
            if ("id" in fields or (not self.sidebar_outline.stop and tag == "a")):
                blocked = (hidden or parent.link or bool(article.hint or article.widget or article.figure)
                           or (not self.sidebar_outline.stop and parent.tag != "li")
                           or bool(fields.keys() & {"role", "onclick", "tabindex", "aria-disabled", "inert"}))
                if not self.sidebar_outline.accept(tag, fields, len(self.blocks), blocked):
                    self.sidebar_outline = None
        elif (tag == "aside" and not (hidden or parent.link or parent.link_box or article.hint or article.widget)
              and parent.region in {"main", "article"} and region == "aside"
              and parent.tag in {"div", "main", "article", "section"}):
            self.sidebar_outline = SidebarOutline.begin(self.blocks, len(self.stack))
        if self.local_outline:
            if not self.local_outline.closed or "id" in fields:
                blocked = (hidden or boxed or barrier or region != "body" or bool(article.hint)
                           or bool(fields.keys() & {"role", "onclick", "tabindex", "aria-disabled", "inert"}))
                if not self.local_outline.accept(tag, fields, len(self.stack), len(self.blocks), blocked):
                    self.local_outline = None
        elif (tag in {"ul", "ol"} and boundary and region == "body" and not (hidden or boxed or barrier)
              and not (article.main or article.scope or article.hint or parent.link)
              and 2 <= parent.paragraphs <= 5 and parent.first_block + parent.paragraphs == len(self.blocks)
              and fields.keys() <= {"class", "lang", "id", "dir"}):
            self.local_outline = LocalOutline(len(self.stack), parent.first_block, len(self.blocks))
        if (not hidden and (article.scope or article.main)
                and (tag == "menu" or (boundary and "role" in fields and fields["role"].strip().lower() in {
                    "menu", "menubar", "menuitem", "listbox", "tablist",
                }))):
            frame.article = replace(article, interactive=True)
        if tag == "button" and not hidden and article.scope and not parent.link and not self.chunks:
            frame.button = len(self.blocks), reaction_label(fields)
        if self.images and not hidden:
            if "class" in fields and tag in {"div", "span", "picture", "figure"}:
                # All four tags use the same class-only test. Do not retain long or unbounded labels.
                label = fields["class"]
                if 0 < len(label) <= 512:
                    holder = self.image_classes.get(label)
                    if holder is None:
                        holder = image_holder(tag, fields)
                        if len(self.image_classes) < 512:
                            self.image_classes[label] = holder
                    frame.image_holder = holder
            if self.images.series.eligible and not boundary:
                frame.photo_note = parent.photo_note or small_label(tag, fields)
        # Inline elements cannot start layout groups. Keep their semantic
        # field and abstract ancestry even between adjacent text fragments.
        if not boundary and tag not in _BOUNDARIES and not (self.jumps and "id" in fields):
            self.list_intro = None
            if not hidden and article.scope and region == "article":
                frame.field = inline_field(fields, parent.field)
            frame.abstract = parent.abstract
            self.stack.append(frame)
            return
        if (boundary and not hidden and self.offer is None and tag in {"section", "div"}
                and article.hint in {"", "article_promotion"} and not parent.link
                and region in {"article", "main"} and (article.scope or article.main)
                and offer_label(fields)):
            self.offer = frame, OfferPanel(len(self.blocks))
        if (boundary and not hidden and tag in {"section", "div", "dialog", "form"}
                and not article.hint and not parent.link and consent_window(tag, fields)):
            frame.panel = len(self.blocks), "consent"
        elif (tag == "blockquote" and boundary and not hidden and article.scope and not article.hint
              and not parent.link and region == "article" and post_container(fields.get("class", ""))):
            frame.panel = len(self.blocks), "post"
        elif (tag in {"ol", "ul"} and boundary and not hidden and article.scope and not article.hint
              and not parent.link and region == "article" and comment_list(fields)):
            frame.panel = len(self.blocks), "comments"
        elif (tag == "ul" and boundary and not hidden and article.scope and not article.hint
              and not barrier and not parent.link and region == "article" and product_list(fields.get("class", ""))):
            frame.panel = len(self.blocks), "products"
        elif boundary and not hidden and tag in {"section", "div"} and not article.hint and not parent.link:
            if region in {"article", "main"} and (article.scope or article.main):
                classes = fields.get("class", "")
                sidebar = (len(classes) <= 512 and "sidebar" in classes.lower()
                           and "sidebar" in re.split(r"[-_\s]+", classes.lower()))
                if (not article.scope and article.main and comments_section(fields)):
                    frame.panel = len(self.blocks), "reader_comments"
                elif author_container(classes):
                    frame.panel = len(self.blocks), "writer"
                elif notes_section(fields):
                    frame.panel = len(self.blocks), "notes"
                else:
                    frame.panel = len(self.blocks), "coupon" if sidebar else service_label(fields)
            elif region == "body" and self.blocks:
                if category := outside_kind(fields):
                    frame.panel = len(self.blocks), category
        if (tag == "table" and boundary and not hidden and not barrier and len(self.positions["table"]) == 1
                and region in {"body", "main", "article"} and not parent.link and not boxed
                and not article.hint and not article.publication and not article.figure and not article.widget
                and not fields.keys() & {"onclick", "tabindex", "inert", "aria-disabled"}
                and fields.get("role", "").strip().lower() in {"", "table"}):
            self.article_table = ArticleTable.begin(self.blocks)
            if self.article_table and self.table_resources:
                owner, links = self.table_resources
                self.article_table.resources = owner is parent and links.tail == 2
                self.table_resources = None
        # This grid forbids links in every cell. A page builder may label
        # the container of a whole article as a widget.
        if (tag == "table" and boundary and not hidden and table and not table.layout
                and region in {"article", "main"} and not parent.link and not article.hint
                and not article.publication and not article.figure and not article.widget
                and not link_box(tag, fields) and not fields.keys() & {"tabindex", "onclick"}
                and fields.get("role", "").strip().lower() in {"", "table"}):
            self.ratings = RatingGrid(len(self.blocks))
        if boundary and not hidden and not barrier:
            frame.first_block = len(self.blocks)
            if (tag == "table" and region in {"article", "main"} and len(self.positions["table"]) == 1
                    and not parent.link and not article.hint and not article.publication and not article.figure
                    and not article.widget and not fields.keys() & {"tabindex", "onclick", "width", "cellspacing"}
                    and fields.get("role", "").strip().lower() in {"", "table"}):
                self.data_grid = DataGrid(len(self.blocks))
                if boxed or fields.keys() & {"inert", "aria-disabled", "contenteditable", "disabled"}:
                    self.data_grid.regular = False
            if (tag == "table" and parent.tag == "td" and parent.table and parent.table.valid
                    and parent.table.layout and parent.table.cell == [] and parent.table.titled is None
                    and not parent.link and not boxed and region in {"main", "article", "body"}
                    and not fields.keys() & {"onclick", "tabindex", "headers", "summary"}
                    and LayoutTable(fields).layout):
                self.layout_photo = LayoutPhoto(parent.table, len(self.blocks), len(self.stack) + 1)
        if boundary and not boxed:
            frame.section_heading = suggestion_heading(tag, fields)
        if (self.images and tag in {"div", "figure", "p"} and boundary and not hidden
                and kind == "paragraph" and region in {"body", "main", "article"}):
            frame.image_start = self.images.count, len(self.blocks)
            if (tag == "p" and self.images.latest and "class" in fields and not parent.link
                    and caption_class(fields)):
                self.caption_paragraph = frame
        if self.list_intro:
            owner, index = self.list_intro
            if (owner is parent and index == len(self.blocks) and tag in {"ul", "ol"} and boundary
                    and not hidden and not barrier and not parent.link and region in {"body", "article", "main"}
                    and parent.tag in {"", "div", "article", "section", "main", "body"}
                    and fields.keys() <= {"class", "id", "lang", "dir"}
                    and not self.positions.keys() & {"li", "table", "aside", "nav", "form", "menu"}):
                self.sentence_list = SentenceList(len(self.blocks), len(self.stack) + 1)
                if (tag == "ul" and region in {"article", "main"} and not boxed and index >= 2
                        and self.blocks[index - 2].kind == "heading" and directory_container(fields)):
                    self.directory = Directory(index, len(self.stack) + 1)
            self.list_intro = None
        if tag == "li" and parent.plain_list:
            if (hidden or fields.get("role", "").strip() or "value" in fields
                    or (parent.tag == "ul" and not fields.keys() <= {"class", "id", "lang", "dir"})):
                parent.plain_list = None
            else:
                parent.plain_list.items += 1
        if not hidden and (article.scope or article.main) and region in {"article", "main"}:
            if (boundary and tag in {"div", "section", "main", "article", "p"}
                    and not fields.keys() & {"tabindex", "onclick"} and not fields.get("role", "").strip()
                    and not parent.link and not own_box and not (parent.list_barrier and link_box(tag, fields))):
                frame.prose = self.component_serial
            if (tag in {"figure", "div"} and boundary and "class" in fields and len(fields["class"]) <= 512
                    and not parent.link and not article.hint and not article.widget and not article.publication
                    and not fields.keys() & {"role", "onclick", "tabindex"} and not parent.article.figure
                    and {"card-body", "card-content", "post-card", "story-card"}.intersection(
                        fields["class"].lower().replace("_", "-").split())):
                self.card = frame, len(self.blocks), ""
            if (tag == "dl" and boundary and not boxed and not parent.link and parent.container
                    and not article.hint and not article.widget and not article.publication
                    and len(self.positions["dl"]) == 1 and fields.keys() <= {"class", "id", "lang", "dir"}):
                glossary = bool({"glossary", "definitions"}.intersection(fields.get("class", "").split()))
                self.definitions = DefinitionGroup(len(self.stack) + 1, len(self.blocks), glossary)
            if (tag == "figure" and boundary and not parent.link_box and not parent.link
                    and parent.container and not article.hint and not article.widget
                    and not article.publication and not link_box("div", fields)):
                self.example = CodeListing.open(fields, len(self.stack) + 1, len(self.blocks))
            if not boundary and article.scope and region == "article":
                frame.field = inline_field(fields, parent.field)
            elif boundary and not boxed and tag in {"div", "article", "section", "main"}:
                frame.container = self.component_serial
            elif (boundary and tag in {"ul", "ol"} and "li" not in self.positions
                    and not fields.get("role", "").strip()):
                frame.listing = self.component_serial
                if (not boxed and len(self.blocks) >= 2 and self.blocks[-2].kind == "heading"
                        and self.blocks[-1].kind == "paragraph" and self.blocks[-1].text.endswith((":", "："))
                        and not promotional_label(fields)):
                    self.rating_images = RatingImages(len(self.blocks))
                if (tag == "ol" and parent.container and not boxed
                        and "reversed" not in fields and "start" not in fields):
                    frame.plain_list = _PlainList(len(self.blocks))
                elif (tag == "ul" and parent.container and parent.prose and not boxed and not parent.link
                      and self.blocks and self.blocks[-1].kind in {"heading", "paragraph"}
                      and fields.keys() <= {"class", "id", "lang", "dir"}):
                    frame.plain_list = _PlainList(len(self.blocks))
                    label = self.blocks[-1]
                    if (label.kind == "heading" and len(label.text) <= 64 and not label.link_ratio
                            and label.article and label.article.outline
                            and label.article.outline[0] == parent.container and directory_container(fields)):
                        self.heading_list = HeadingList(len(self.blocks), len(self.stack) + 1)
            elif tag == "li" and article.widget and article.widget[0] == "social_icon":
                frame.article = replace(article, widget=("social_icon", parent.listing))
        if self.jumps and (key := fields.get("id")) and key in self.jumps:
            if key in self.destinations:
                self.jumps[key] = (-1, 0)
            else:
                self.destinations[key] = (0, 0)
                if (tag in {"div", "section"} and boundary and not hidden and not parent.link_box
                        and region in {"main", "article"} and not parent.link and not article.hint
                        and not fields.keys() & {"role", "onclick", "tabindex"}
                        and (not boxed or layout_wrapper(tag, fields, named=True))):
                    frame.continuation = key, len(self.blocks)
        if ((tag in _HEADINGS or tag == "section") and tag != "h1"
                and boundary and not hidden and not boxed):
            value = fields.get("id", "")
            if value and len(value) <= 256 and value.isprintable() and not any(c in value for c in " #"):
                frame.fragment = value
        abstract = parent.abstract
        if article.scope:
            if not parent.article or article.scope != parent.article.scope:
                abstract = 0
            if (tag in {"div", "section"} and not abstract and not hidden and not boxed and not article.hint
                    and not article.publication and not article.widget and not article.figure
                    and region == "article"
                    and (fields.get("role", "").strip().lower() == "doc-abstract"
                         or "abstract" in fields.get("class", "").lower().split())):
                abstract = self.component_serial
                self.abstract_scope = article.scope
        frame.abstract = abstract
        self.stack.append(frame)
        if (article and boundary and "class" in fields and not hidden and not barrier and not abstract
                and region in {"body", "article", "main"} and not article.publication
                and not article.widget and not article.figure and not parent.link and "onclick" not in fields
                and fields.get("role", "").strip().lower() in {"", "group", "region", "heading"}):
            if (tag in _HEADINGS and parent.tag == "article" and parent.first_block == len(self.blocks)
                    and article.hint in {"", "related_links"} and box_kind(tag, fields["class"]) == "cards"):
                parent.box = "cards"
            elif tag in {"div", "section"} and not article.hint:
                self.stack[-1].box = box_kind(tag, fields["class"])
                if self.stack[-1].box == "links":
                    if self.box_links:
                        self.box_links[0].box = ""
                    self.box_links = self.stack[-1], set()
        if (not self.highlights and article and (article.scope or article.main)
                and tag in {"section", "div"} and "class" in fields and not hidden and not barrier
                and region in {"article", "main"} and not boxed and not parent.link
                and not article.hint and not article.publication and not article.figure
                and not article.widget and not article.component and not abstract
                and "onclick" not in fields and fields.get("role", "").lower() in {"", "group"}
                and highlights_container(fields["class"])):
            self.highlights = self.stack[-1]


def extract_html(html: str, *, article_body: bool = False, preserve_math: bool = False) -> list[Block]:
    """Extract ordered visible blocks. Link share excludes whitespace."""
    return html_with_gaps(html, article_body=article_body, preserve_math=preserve_math)[0]


def html_with_gaps(html: str, *, article_body: bool, preserve_math: bool) -> tuple[list[Block], int]:
    """Return blocks and a count of formula images with no surrounding text."""
    parser, missing = _parse_html(html, lambda: _Blocks(article_body=article_body, preserve_math=preserve_math))
    return parser.blocks, missing


_Reader = TypeVar("_Reader", bound=_Blocks)


def _drop_unclosed_cdata(html: str) -> str:
    """Remove CDATA markers that no "]]>" ever closes.

    Browsers read "<![CDATA[" in HTML content as a short bogus comment, but
    the standard library parser waits for "]]>" and would swallow the rest
    of the page, as on forum themes that print a stray marker after <body>.
    """
    last = html.rfind("]]>")
    start = html.find("<![CDATA[", last + 3 if last >= 0 else 0)
    if start < 0:
        return html
    return html[:start] + html[start:].replace("<![CDATA[", "")


def _parse_html(html: str, create: Callable[[], _Reader]) -> tuple[_Reader, int]:
    """Retry visibly damaged prose once, with fresh block and layout state."""
    html = _drop_unclosed_cdata(html)
    html = reveal_segments(html)
    html = reveal_fragments(html)
    html = reveal_page_shell(html)
    html = reveal_deferred_article(html)
    html = unwrap_page_form(html)
    html = unwrap_content_forms(html)
    html = reveal_noscript_page(html)
    html = restore_embedded(html)
    html = reveal_panels(html)
    html = reveal_tabs(html)
    html = reveal_hidden_runs(html)
    parser = create()
    if parser.stack[0].article:
        parser.encoding = charset.Repair()
    try:
        parser.feed(html)
        parser.close()
    except charset.Confirmed:
        parser = create()
        parser.encoding = charset.Repair(confirmed=True)
        parser.feed(html)
        parser.close()
    if parser.formula is not None:
        parser._finish_formula(False)
    parser._flush()
    for key, (start, stop) in parser.destinations.items():
        i, size = parser.jumps[key]
        if 0 <= i < start < stop:
            b = parser.blocks[i]
            if b.article:
                parser.blocks[i] = replace(b, article=replace(b.article, continuation=(start, stop, size)))
    if parser.media and len(parser.media) == 1:
        mark_media_card(parser.blocks, *parser.media[0])
    if parser.posts and len(parser.posts) >= 4:
        mark_post_runs(parser.blocks, parser.posts)
    if parser.media and len(parser.media) >= 2:
        mark_media_clips(parser.blocks, parser.media)
    if parser.heading_numbers:
        mark_heading_numbers(parser.blocks, parser.heading_numbers)
    if parser.headline:
        confirm_headline(parser.headline, parser.blocks)
    if parser.properties:
        confirm_description(parser.properties, parser.blocks, parser.stories)
    if parser.stories:
        for i, block in enumerate(parser.blocks):
            m = block.article
            if m and m.standfirst == 0 and (story := parser.stories.get((m.scope, m.main))):
                parser.blocks[i] = replace(block, article=replace(m, standfirst=story))
    if parser.page_form is not None:
        parser.page_form.mark(parser.blocks)
    if parser.images is not None:
        parser.images.series.finish(parser.blocks)
    return parser, parser.formula_images.standalone if parser.formula_images else 0


_HEADING = re.compile(r"^#{1,6}\s+(.+)")
_ITEM = re.compile(r"^(?:[-*+•]|\d{1,5}[.)])\s+(.+)")
_FENCE = re.compile(r"^(\x60{3,}|~{3,})")


def _marked_line(line: str) -> tuple[str, str] | None:
    if match := _HEADING.match(line):
        return "heading", match[1]
    if match := _ITEM.match(line):
        return "list", match[1]
    if line.startswith(">") and line[1:].strip():
        return "quote", line[1:].strip()
    return None


def extract_text(text: str, *, review_noise: bool = False,
                 wrapped_prose: bool = False) -> list[Block]:
    """Keep blank lines and fences. Optionally preserve line prefixes in wrapped prose."""
    blocks: list[Block] = []
    pending: list[str] = []
    fence = ""

    def flush() -> None:
        if not pending:
            return
        # Preserve short standalone list items and headings. If an unmarked
        # line shares the paragraph, a prefix may instead be part of a fact.
        if wrapped_prose and not fence:
            marked_blocks = []
            for line in pending:
                marked = _marked_line(line)
                if not marked:
                    break
                marked_blocks.append(Block(text=line, kind=marked[0]))
            else:
                blocks.extend(marked_blocks)
                pending.clear()
                return
        # The optional noise pass needs original line boundaries. It folds
        # soft wraps only after inspecting each paragraph once.
        value = ("\n" if fence or review_noise else " ").join(pending)
        if value.strip():
            blocks.append(Block(text=value, kind="code" if fence else "paragraph"))
        pending.clear()

    for raw in text.splitlines():
        line = raw.strip()
        if fence:
            if line.startswith(fence) and not line.strip(fence[0]):
                flush()
                fence = ""
            else:
                pending.append(raw)
        elif match := _FENCE.match(line):
            flush()
            fence = match[1]
        elif not line:
            flush()
        elif wrapped_prose:
            # A year, a sign or a comparison can begin a new physical line.
            pending.append(line)
        elif marked := _marked_line(line):
            flush()
            kind, content = marked
            blocks.append(Block(text=content, kind=kind))
        else:
            pending.append(line)
    flush()
    return blocks
