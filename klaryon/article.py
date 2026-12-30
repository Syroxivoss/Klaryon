"""Optional HTML article evidence. Keep page text and attribute values out of marks."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, replace
from itertools import islice
import re
from typing import TYPE_CHECKING

from .appeals import closing_panels, discount_panel, panel_reviews
from .consent import consent_reviews
from .contacts import mask
from .editorial import (
    category_label, editorial_plan, opening_prompt, preview_label, preview_series, reading_label, short_opening,
    story_links,
)
from .journal import CONTAINERS, figure_plan, print_only, publication_reviews
from .photos import PhotoSeries, figure_credit, numbered_caption, signed_caption
from .publisher import form_interruption
from .recommendations import news_break
from .sentences import has_number_or_negation, sentence_ranges
from .technical import technical_notes
from .types import CONTINUATION_LABELS, HEADING_MARKERS, NUMBERED_HEADING, ArticleMark, Block
from .widgets import (
    UI_GROUPS, link_interruption, moderation_pause, post_break, product_break, reader_comments, widget_reviews,
)

if TYPE_CHECKING:
    from .quality import _Observed

_CREDITS = {"author", "datepublished", "datemodified", "publisher", "copyrightholder"}
_META_FIELDS = {
    "credit": "meta_credit", "photo": "meta_credit", "fotoğraf": "meta_credit",
    "authors": "meta_author", "author": "meta_author", "yazar": "meta_author",
    "timestamp": "meta_time", "time": "meta_time", "tarih": "meta_time",
}
_BYLINE = {
    "article-meta", "entry-meta", "post-meta", "postmeta", "article-author", "article-date",
    "author-info", "author-bio", "author-box", "author-name", "author-details",
}
_RELATED = {"posts", "stories", "articles", "news", "reading", "content", "links"}
_NEWS_LINKS = frozenset({"ilgili", "benzer", "önerilen", "onerilen", "diğer", "diger"})
_NEWS_ITEMS = frozenset({"haber", "haberler", "yazılar", "yazilar", "içerikler", "icerikler"})
_HEADERS = {"article-header", "entry-header", "story-header", "post-header", "single-header"}
_BIO = re.compile(r"(?:^|-)(?:author|contrib|contributor|writer|reporter|journalist)"
                  r"-+(?:full-+)?(?:bio|biography)(?:-|$)")
_SHARING = {"toolbox", "tools", "toolbar", "buttons", "widget", "icons"}
_PROMOTION = {"promo", "teaser", "preview"}
_COMPONENTS = {"article_bio", "article_share", "article_promotion"}
_CAMEL = re.compile(r"(?<=[a-z])(?=[A-Z])")
_FIELDS = {"input", "textarea", "button", "label", "select", "option", "optgroup",
           "output", "fieldset", "legend", "datalist"}
_WIDGETS = {"form", "search", "searchbox", "textbox", "combobox", "listbox", "button",
            "spinbutton", "checkbox", "radio", "radiogroup", "switch", "slider"}


_WORD = re.compile(r"[^\W\d_]+")
_LINK_PROMPT = re.compile(
    r"https?://|www\.|[|»]|\b(?:click|subscribe|subscription|sign (?:in|up)|log in|inbox|"
    r"buy now|shop now|order now|follow us|share (?:this|on)|learn more|read (?:more|next)|"
    r"related (?:articles|stories)|newsletter|register (?:here|now)|download now|"
    r"for (?:more|further) (?:details|information)|privacy policy|terms of (?:use|service)|"
    r"join us|limited time|special offers?|add to cart|recommended articles|discount|"
    r"checkout|become a member|free trial|buy a copy|stay up to date|our readers|donation|"
    r"tıklayın|kaydolun|abone ol\w*|ücretsiz|suscr[ií]b\w*|inscrivez-vous)\b", re.I,
)


_CITATION = re.compile(
    r"\b(?:paper|study|research|report|article|journal|chapter|publication|conference|"
    r"based on|adapted from|makale\w*|çalışma\w*|araştırma\w*|rapor\w*|estudio|artículo|étude|recherche)\b", re.I,
)
_CITATION_PROMPT = re.compile(
    r"\b(?:follow|stream|bookmark|sponsored|advertisement|buy|shop|discount|offer|register|"
    r"recommended|donate|explore|sign up|join|read on|try (?:out|our)|see also|take a look|"
    r"find out|add to|our shop|takip e[td]\w*|satın al\w*)\b",
    re.I,
)


_FIELD_NAME = re.compile(r"[^\W\d_]+(?:[ \-][^\W\d_]+){0,3}")
_FIELD_SITE = re.compile(r"(?:https?://)?((?:[a-z0-9-]{1,36}\.){1,4}[a-z]{2,16})/?", re.I | re.ASCII)
_CREDIT_FIELDS = {"author", "written by", "by", "date", "editor", "published", "published by",
                  "updated", "last updated", "time", "posted", "yorum", "yazar", "yayın tarihi",
                  "sponsored", "sponsor", "views", "comments", "advertisement", "promotion",
                  "sale", "buy", "order", "coupon", "author name", "published on", "posted by"}


_LINK_BOX = re.compile(
    r"(?:^|[\s_-])(?:ad|ads|advertisement|advertising|sponsored|sponsor|partners?|banner|"
    r"reklam(?:lar)?|sponsorlu|tanıtım|advertorial|ilgili[-_]?haber(?:ler)?|related[-_]?(?:news|links)|"
    r"promotion|recommendations?|news[-_]?letter|subscriptions?|subscribe|cta|call-to-action|"
    r"signup|sign-up|copyright|disclaimer|tools|tool[-_]?bar|share|social|teaser|widget)(?=$|[\s_-])",
    re.I,
)


def link_box(tag: str, attrs: dict[str, str]) -> bool:
    """Exclude labeled promotions even if their links look like prose references."""
    if tag in {"figure", "header", "aside", "footer", "form", "nav", "button"}:
        return True
    if not ("class" in attrs or "id" in attrs or "-" in tag):
        return False
    label = " ".join((tag, attrs.get("class", ""), attrs.get("id", "")))
    return len(label) > 2048 or _LINK_BOX.search(_CAMEL.sub("-", label)) is not None


def paper_text(text: str, *, heading: bool) -> bool:
    """An invitation or short credit cannot establish a scientific section."""
    if len(text) > (100 if heading else 8192) or _LINK_PROMPT.search(text):
        return False
    if not heading:
        return True
    label = text.replace("İ", "i").casefold().rstrip(" :：.!?")
    return label not in _CREDIT_FIELDS and label not in {
        "subscribe", "sponsor", "more", "sign up", "giriş yap", "indirim", "daha fazla",
    }


def layout_wrapper(tag: str, attrs: dict[str, str], *, named: bool = False) -> bool:
    """Some page builders label every layout column as a widget."""
    classes = attrs.get("class", "")
    suffix = r"[-_]widget(?:[-_\s]|$)" if named else r"[-_]widget[-_]"
    if tag != "div" or len(classes) > 2048 or "role" in attrs or not re.search(suffix, classes, re.I):
        return False
    # Keep all other exclusions, including a second advertising label.
    clean = re.sub(r"(?<=[-_])widget(?=[-_\s]|$)", "", classes, flags=re.I)
    return not link_box(tag, {**attrs, "class": clean})


def reading_target(attrs: dict[str, str]) -> str:
    """A plain document link, for structural checks within one list or section."""
    target = link_target(attrs)
    if (not target or len(target) > 512 or not target.isprintable() or target.startswith(("#", "//"))
            or any(c in target for c in " ?@\\")
            or attrs.keys() - {"href", "rel", "target", "title", "lang", "dir"}
            or attrs.get("target", "").lower() not in {"", "_self", "_blank"}
            or set(attrs.get("rel", "").lower().split()) - {"noopener", "noreferrer"}):
        return ""
    return target.partition("#")[0]


@dataclass(slots=True)
class SentenceList:
    """Follow one list of sentences. Only its size and the item's position survive."""

    start: int
    depth: int
    items: int = 0
    linked: int = -1
    phrase: bool = False

    def accept(self, depth: int, parent: str, tag: str, attrs: dict[str, str], count: int) -> bool:
        if tag == "a":
            if self.linked >= 0 or parent != "li" or depth != self.depth + 1 or not reading_target(attrs):
                return False
            self.linked = self.items - 1
            return True
        if attrs.keys() - {"class", "id", "lang", "dir"}:
            return False
        if depth == self.depth:
            if tag != "li" or self.items >= 12 or count != self.start + self.items:
                return False
            self.items += 1
            return True
        return tag in {"span", "b", "i", "strong", "em"}

    def check(self, chunks: list[str], spans: list[tuple[int, int]]) -> None:
        if len(spans) != 1 or len(chunks) > 64 or sum(map(len, chunks)) > 480:
            return
        left, right = spans[0]
        label = _WORD.findall("".join(chunks[left:right]))
        outside = _WORD.findall("".join(chunks[:left]) + " " + "".join(chunks[right:]))
        self.phrase = len(label) >= 3 and any(len(word) >= 3 for word in outside)

    def finish(self, blocks: list[Block]) -> None:
        if self.phrase and 4 <= self.items <= 12 and len(blocks) == self.start + self.items:
            index = self.start + self.linked
            block = blocks[index]
            if block.article and 0.52 <= block.link_ratio <= 0.9:
                mark = replace(block.article, sentence_list=(self.linked, self.items))
                blocks[index] = replace(block, article=mark)


def link_target(attrs: dict[str, str]) -> str:
    """Return an eligible target for local structural comparisons only."""
    href = attrs.get("href", "")
    if len(href) > 2048:
        return ""
    target = href.strip()
    if (not target or "download" in attrs or attrs.get("role", "").strip().lower() == "button"
            or {"sponsored", "ugc"}.intersection(attrs.get("rel", "").lower().split())
            or re.match(r"(?!https?://)[a-z][a-z0-9+.-]*:", target, re.I)):
        return ""
    return target


def mark_heading_numbers(blocks: list[Block], candidates: dict[int, int]) -> None:
    """Approve only consecutive self-links under the same article parent."""
    groups = defaultdict(list)
    for i, size in candidates.items():
        b = blocks[i]
        m = b.article
        if m and m.outline and m.outline[1] and not (m.box or m.interactive or m.hint):
            groups[m.scope, m.main, b.region, m.outline[0]].append((i, size))
    for group in groups.values():
        if len(group) < 3:
            continue
        prefix = ""
        expected = 0
        titles = set()
        for i, size in group:
            text = blocks[i].text
            label = text[:-size].rstrip().casefold()
            link = NUMBERED_HEADING.fullmatch(text[-size:])
            if (not link or label in titles or (prefix and (link[1] != prefix or int(link[2]) != expected))):
                break
            titles.add(label)
            prefix, expected = link[1], int(link[2]) + 1
        else:
            for i, size in group:
                b = blocks[i]
                if b.article:
                    blocks[i] = replace(b, article=replace(b.article, marker_length=size))


class InlineLinks:
    """Bound the linked and emphasized runs used to assess one visible block."""

    def __init__(self) -> None:
        self.spans: list[tuple[int, int]] = []
        self.targets: set[str] = set()
        self.sections: dict[str, int] = {}
        self.references: dict[str, int] = {}
        self.headlines: dict[str, int] | None = None
        self.labels: list[tuple[int, int]] = []
        self.target = ""
        self.new = True
        self.local = self.first_local = ""
        self.source = ""
        self.sources: list[str] = []
        self.citation_links = 0
        self.cited = 0

    def start(self, attrs: dict[str, str], *, blocked: bool, fragment: str = "",
              section: str = "", paragraph: bool = False,
              cited: bool = False) -> None:
        # The parser only uses targets for local comparisons. No URL leaves it.
        self.target = self.source = ""
        self.new = True
        self.local = ""
        target = "" if blocked else link_target(attrs)
        if self.citation_links >= 0:
            if (not paragraph or not target or target.startswith(("#", "//")) or len(target) > 512
                    or not target.isprintable() or any(c in target for c in (" ", "@", "\\"))
                    or "onclick" in attrs or attrs.get("role", "").strip() or "aria-disabled" in attrs):
                self.citation_links = -1
            else:
                self.citation_links += 1
                self.cited += cited
        if not target:
            return
        if ((fragment or section) and target == "#" + (fragment or section)
                and "onclick" not in attrs and "target" not in attrs and not attrs.get("role", "").strip()):
            classes = attrs.get("class", "").split()
            if {"headerlink", "header-anchor", "anchor-link"}.intersection(classes):
                self.local = "marker"
            elif fragment:
                self.local = "heading"
            # Validate the exact visible label later. This fragment remains local to the parser.
            named = {"heading-anchor", "subhead-anchor", "permalink"}
            if (fragment and (self.local == "marker" or named.intersection(classes))
                    and attrs.keys() <= {"href", "class", "title", "aria-label", "lang", "dir"}
                    and NUMBERED_HEADING.fullmatch(target)):
                self.local += target
        if (paragraph and not cited and target.startswith("#") and 1 < len(target) <= 128
                and attrs.keys() <= {"href", "class", "title", "lang", "dir"}
                and re.fullmatch(r"#[\w.:-]+", target)):
            self.local = target
        self.target = target.partition("#")[0]
        if (paragraph and self.target and len(target) <= 512 and len(self.sources) < 12
                and attrs.keys() <= {"href", "class", "title", "lang", "dir"}):
            self.source = target

    def reset(self) -> None:
        self.spans.clear()
        self.targets.clear()
        self.sources.clear()
        self.citation_links = 0
        self.cited = 0
        self.source = ""
        self.labels.clear()

    def append(self, index: int) -> None:
        # Only a paragraph with eligible references can need more than five spans.
        if len(self.spans) > 4 and len(self.sources) != len(self.spans):
            return
        if self.new or not self.spans:
            if self.source and len(self.sources) == len(self.spans):
                self.sources.append(self.source)
            if not self.spans:
                self.first_local = self.local
            self.spans.append((index, index + 1))
            if self.target:
                self.targets.add(self.target)
            self.new = False
        else:
            self.spans[-1] = self.spans[-1][0], index + 1

    def manual(self, chunks: list[str]) -> bool:
        """One sentence citing manuals and specific sections of each manual."""
        if (not 6 <= len(self.sources) == len(self.spans) <= 12 or len(chunks) > 96
                or sum(map(len, chunks)) > 768 or len(self.targets) not in {2, 3}):
            return False
        words = links = offset = 0
        description = set()
        current = ""
        seen = set()
        for href, (a, b) in zip(self.sources, self.spans, strict=True):
            if (href in seen or not href.isprintable() or " " in href or href.count("#") > 1
                    or any(c in href for c in (":", "\\", "//", "?", "@"))):
                return False
            doc, marker, section = href.partition("#")
            label = _WORD.findall("".join(chunks[a:b]))
            gap = _WORD.findall("".join(chunks[offset:a]))
            if not 1 <= len(label) <= 8:
                return False
            if marker:
                if not section or doc != current or not current:
                    return False
                links += 1
                description.update(word.casefold() for word in gap)
            else:
                if (len(label) < 2 or (current and (links < 2 or not gap or len(description) < 2))
                        or not doc.lower().endswith((".html", ".htm"))):
                    return False
                current = doc
                links = 0
                description.clear()
            words += len(gap)
            offset = b
            seen.add(href)
        if (words < 7 or len(description) < 2 or links < 2
                or "".join(chunks[offset:]).strip() not in {".", "。"}):
            return False
        text = "".join(chunks)
        return not mask(text)[1] and next(islice(sentence_ranges(text), 1, 2), None) is None

    def continuation(self, chunks: list[str], text: str) -> tuple[str, int] | None:
        """A standalone local link following a complete sentence."""
        if not self.first_local.startswith("#") or len(self.spans) != 1 or len(chunks) > 64:
            return None
        i, j = self.spans[0]
        if not i or j != i + 1 or any(s.strip() for s in chunks[j:]):
            return None
        label = " ".join(chunks[i].split())
        if (label.replace("İ", "i").casefold() in CONTINUATION_LABELS
                and text.endswith(" " + label) and text[:-len(label)].rstrip().endswith((".", "!", "?"))):
            return self.first_local[1:], len(label)
        return None

    def numbered_heading(self, chunks: list[str], text: str) -> int:
        """Check the final visible label against its own heading's fragment."""
        if len(self.spans) != 1 or len(chunks) > 64 or "#" not in self.first_local:
            return 0
        kind, _, fragment = self.first_local.partition("#")
        if kind not in {"marker", "heading"} or not fragment:
            return 0
        start, end = self.spans[0]
        if not start or end != start + 1 or any(x.strip() for x in chunks[end:]):
            return 0
        symbol = chunks[start].strip()
        if symbol != "#" + fragment or not text.endswith(symbol):
            return 0
        body = text[:-len(symbol)].rstrip()
        if len(body) < 12 or len(_WORD.findall(body)) < 2 or "#" in body or mask(text)[1]:
            return 0
        return len(symbol)

    def heading_marker(self, chunks: list[str], text: str) -> int:
        """Only a final isolated link symbol, never part of a word like C#."""
        if self.first_local.partition("#")[0] != "marker" or len(self.spans) != 1 or len(chunks) > 64:
            return 0
        start, end = self.spans[0]
        if start == 0 or end != start + 1 or any(p.strip() for p in chunks[end:]):
            return 0
        symbol = chunks[start].strip()
        if symbol not in HEADING_MARKERS or not text.endswith(symbol):
            return 0
        if symbol == "#" and not text.endswith(" #"):
            return 0
        return len(symbol)

    def emphasize(self, index: int) -> None:
        if len(self.labels) > 5:
            return
        if self.labels and self.labels[-1][1] == index:
            self.labels[-1] = self.labels[-1][0], index + 1
        else:
            self.labels.append((index, index + 1))

    def facts(self, chunks: list[str]) -> bool:
        """Require distinct emphasized labels followed by plain values and a number."""
        if not 2 <= len(self.labels) <= 5 or len(chunks) > 64 or sum(map(len, chunks)) > 512:
            return False
        if "".join(chunks[:self.labels[0][0]]).strip():
            return False
        if self.spans and (len(self.labels) < 3 or len(self.spans) != 1 or not self.targets):
            return False
        seen = set()
        number = False
        for i, (start, end) in enumerate(self.labels):
            key = " ".join("".join(chunks[start:end]).split()).replace("İ", "i").casefold()
            if not key.endswith((":", "：")):
                return False
            key = key[:-1].strip()
            if (len(key) > 40 or not _FIELD_NAME.fullmatch(key) or key in seen or key in _CREDIT_FIELDS
                    or _LINK_PROMPT.search(key)):
                return False
            seen.add(key)
            last = i + 1 == len(self.labels)
            stop = len(chunks) if last else self.labels[i + 1][0]
            raw = "".join(chunks[end:stop])
            if not last and not raw[-1:].isspace():
                return False
            value = raw.strip()
            if last and self.spans:
                a, b = self.spans[0]
                if a < end or "".join(chunks[end:a]).strip() or "".join(chunks[b:]).strip():
                    return False
                href = next(iter(self.targets))
                if not href.lower().startswith(("http://", "https://")):
                    return False
                site = _FIELD_SITE.fullmatch(value)
                target = _FIELD_SITE.fullmatch(href)
                if not site or not target or site[1].lower() != target[1].lower():
                    return False
                continue
            if (not value or len(value) > 80 or not any(c.isalnum() for c in value)
                    or _LINK_PROMPT.search(value) or "@" in value):
                return False
            number |= any(c.isdecimal() for c in value)
        return number

    def section_target(self) -> int:
        """Number the single editorial link within a fully linked heading."""
        if len(self.spans) != 1 or len(self.targets) != 1 or len(self.sections) >= 512:
            return 0
        target, = self.targets
        return self.sections.setdefault(target, len(self.sections) + 1)

    def lead(self, chunks: list[str]) -> bool:
        """Two references in a single sentence with ordinary prose between them."""
        if len(self.spans) != 2 or len(self.targets) != 2 or sum(map(len, chunks)) > 1200:
            return False
        (a, b), (c, d) = self.spans
        if "".join(chunks[d:]).strip() not in {".", "!", "?", "。"}:
            return False
        text = "".join(chunks).strip()
        if (not 16 <= len(_WORD.findall(text)) <= 80 or _LINK_PROMPT.search(text)
                or next(islice(sentence_ranges(text), 1, 2), None)):
            return False
        return all(len(_WORD.findall("".join(chunks[left:right]))) >= count
                   for left, right, count in ((0, a, 2), (a, b, 2), (b, c, 4), (c, d, 2)))

    def category(self, chunks: list[str]) -> bool:
        if len(self.spans) != 1 or not self.targets or sum(map(len, chunks)) > 160:
            return False
        a, b = self.spans[0]
        return category_label("".join(chunks[:a]), "".join(chunks[a:b]), "".join(chunks[b:]))

    def headline_target(self) -> int:
        """Number single links within one short run. Never retain a URL in a mark."""
        if (self.headlines is None or len(self.headlines) >= 16
                or len(self.spans) != 1 or len(self.targets) != 1):
            return 0
        target = next(iter(self.targets))
        if len(target) > 512 or any(c.isspace() or ord(c) < 32 for c in target):
            return 0
        return self.headlines.setdefault(target, len(self.headlines) + 1)

    def story_targets(self) -> tuple[int, ...]:
        """Number one or two distinct eligible story targets."""
        if (not 1 <= len(self.spans) <= 2 or len(self.spans) != len(self.targets)
                or len(self.references) + len(self.spans) > 512):
            return ()
        return tuple(self.references.setdefault(t, len(self.references) + 1) for t in sorted(self.targets))

    def instructions(self, chunks: list[str]) -> bool:
        """Two separate directions with substantial ordinary prose between links."""
        if (len(self.spans) != 2 or len(self.targets) != 2 or self.labels or len(chunks) > 64
                or sum(map(len, chunks)) > 480):
            return False
        (a, b), (c, d) = self.spans
        if "".join(chunks[:a]).strip() or "".join(chunks[d:]).strip():
            return False
        begin = "".join(chunks[a:b]).strip()
        body = "".join(chunks[b:c]).strip()
        end = "".join(chunks[c:d]).strip()
        if (not 2 <= len(_WORD.findall(begin)) <= 6 or len(_WORD.findall(body)) < 6
                or len(_WORD.findall(end)) < 6 or not body.endswith((".", "?")) or not end.endswith((".", "?"))):
            return False
        text = " ".join((begin, body, end))
        return (len(list(sentence_ranges(text))) == 2 and not _LINK_PROMPT.search(text)
                and not _LIST_OFFER.search(text) and not _RELATED_SOURCE.search(text)
                and not _CITATION_PROMPT.search(text) and not mask(text)[1])

    def reference(self, chunks: list[str], *, long_link: bool = False) -> int:
        """Require a short phrase introducing a single multiword reference."""
        if (len(self.spans) != 1 or len(self.targets) != 1 or len(self.references) >= 512
                or sum(map(len, chunks)) > 512):
            return 0
        a, b = self.spans[0]
        if (len(_WORD.findall("".join(chunks[:a]))) < 2
                or len(_WORD.findall("".join(chunks[a:b]))) < 2
                or _LINK_PROMPT.search("".join(chunks))):
            return 0
        target, = self.targets
        if long_link:
            outside = "".join(chunks[:a]) + " " + "".join(chunks[b:])
            if len(_WORD.findall(outside)) < 4 or not _CITATION.search(outside):
                return 0
        return self.references.setdefault(target, len(self.references) + 1)

    def cited_sentence(self, chunks: list[str]) -> bool:
        """Distinguish linked titles in prose from lists of recommendations."""
        size = len(self.spans)
        if (not 1 <= size <= 12 or self.citation_links != size or len(self.targets) != size
                or len(chunks) > 128 or sum(map(len, chunks)) > 1600):
            return False
        text = " ".join("".join(chunks).split())
        if (not text or text[-1] not in ".!?。！？" or not 20 <= len(_WORD.findall(text)) <= 180
                or _LINK_PROMPT.search(text) or opening_prompt(text) or mask(text)[1]
                or _CITATION_PROMPT.search(text)):
            return False
        gaps, titles = [], []
        seen = set()
        last = 0
        for start, stop in self.spans:
            gaps.append(" ".join("".join(chunks[last:start]).split()))
            label = " ".join("".join(chunks[start:stop]).split())
            words = _WORD.findall(label)
            if not 1 <= len(words) <= 30 or len(label) > 250 or label.casefold() in seen:
                return False
            seen.add(label.casefold())
            titles.append(len(words))
            last = stop
        gaps.append("".join(chunks[last:]).strip())
        plain = [len(_WORD.findall(s)) for s in gaps]
        if sum(plain) < 9:
            return False

        # A single title needs prose on both sides. For two related titles
        # require a substantial passage between them and an unlinked ending.
        if size == 1:
            return (min(plain) >= 4 and titles[0] >= 6 and not gaps[0].endswith((":", "："))
                    and bool(_CITATION.search(" ".join(gaps))))
        if size == 2:
            return (min(titles) >= 4 and plain[0] >= 1 and plain[1] >= 12
                    and gaps[-1].endswith((".", "?", "!")) and bool(_CITATION.search(text)))

        # A cluster of parenthesized works must be embedded in complete
        # statements. Punctuation alone between names is not sufficient.
        if (size < 5 or self.cited != size or len(self.sources) != size
                or plain[-1] < 3 or not text.endswith(".")):
            return False
        groups = 0
        inside = False
        for i, gap in enumerate(gaps):
            if gap == "(":
                if inside or not i or i == size or not 2 <= titles[i - 1] <= 5:
                    return False
                groups += 1
                inside = True
            elif gap.startswith(")"):
                if not inside:
                    return False
                inside = False
            elif inside and gap not in {",", ";", "and", ", and", "ve", "et", "y"}:
                return False
        return (not inside and groups >= 2 and sum(n >= 3 for n in plain) >= 2
                and sum(1 for g in gaps if g.endswith(".")) >= 2)

    def embedded(self, chunks: list[str]) -> bool:
        """Require two sentences with separate links and a complete unlinked sentence."""
        if not 2 <= len(self.spans) <= 4 or len(self.targets) != len(self.spans):
            return False
        if sum(map(len, chunks)) > 8192:
            return False
        ranges = []
        offset = pos = 0
        for start, end in self.spans:
            gap = "".join(chunks[offset:start])
            if not _WORD.search(gap):
                return False
            left = pos + len(gap)
            pos = left + sum(map(len, chunks[start:end]))
            ranges.append((left, pos))
            offset = end
        text = "".join(chunks)
        complete = False
        linked = 0
        for start, end in sentence_ranges(text):
            if text[end - 1] not in ".!?":
                continue
            links = [(a, b) for a, b in ranges if a < end and b > start]
            if not links:
                if next(islice(_WORD.finditer(text, start, end), 7, 8), None):
                    complete = True
            elif (links[0][0] >= start and links[-1][1] <= end
                  and _WORD.search(text, start, links[0][0])
                  and next(islice(_WORD.finditer(text, start, end), 5, 6), None)):
                linked += 1
        return complete and linked >= 2


def record_description(properties: dict[str, str], attrs: dict[str, str]) -> None:
    """Read two bounded head fields solely for comparison with visible text."""
    key = attrs.get("property", "").strip().lower()
    value = attrs.get("content", "")
    if key not in {"og:title", "og:description"} or "hidden" in attrs:
        return
    label = " ".join(value.split()) if 1 <= len(value) <= 640 else ""
    properties[key] = label if properties.get(key, label) == label else ""


def confirm_headline(candidate: tuple[int, str, bool], blocks: list[Block]) -> None:
    """Corroborate a unique visible heading and its own opening. Never insert head text."""
    i, description, blocked = candidate
    if i < 0 or i + 2 >= len(blocks) or not 50 <= len(description) <= 640:
        return
    title = blocks[i]
    m = title.article
    if (not m or m.hint or m.small_print or len(title.text) > 240 or len(_WORD.findall(title.text)) < 4
            or description == title.text or _LINK_PROMPT.search(title.text)
            or any(j != i and x.kind == "heading" and (x.text == title.text or
                   (x.article and x.article.hint == "article_title")) for j, x in enumerate(blocks))):
        return
    lead = blocks[i + 1]
    credit = ""
    if lead.article and lead.article.hint == "article_caption" and i + 3 < len(blocks):
        # A separate photo caption can precede an author and a datelined lead.
        credit = blocks[i + 2].text
        if blocked or not 5 <= len(credit) <= 96:
            return
        lead = blocks[i + 3]
    if lead.kind != "paragraph" or not 50 <= len(lead.text) <= 4096:
        return
    opening = credit + " " + lead.text if credit else lead.text
    if opening != description and (min(len(description), len(opening)) - len(credit) < 80
                                   or not (opening.startswith(description) or description.startswith(opening))):
        return
    signal = "signed_headline" if credit else "declared_headline"
    blocks[i] = replace(title, article=replace(m, small_print=signal))


def confirm_description(properties: dict[str, str], blocks: list[Block],
                        stories: dict[tuple[int, int], int]) -> None:
    """Keep only structural evidence on an adjacent, unique headline and introduction."""
    title, text = properties.get("og:title"), properties.get("og:description")
    if not title or not text or title == text or len(text) < 50:
        return
    start = None
    for i, b in enumerate(blocks):
        if b.kind == "heading" and b.article and b.article.hint == "article_title" and b.text == title:
            if start is not None:
                return
            start = i
    if start is None or start + 1 >= len(blocks):
        return
    lead = blocks[start + 1]
    mark = lead.article
    if (not mark or mark.scope or lead.text != text or lead.link_ratio
            or lead.region not in {"main", "header", "body"}):
        return
    # An outer landmark must own exactly one article. An unscoped header
    # may instead immediately precede the main landmark.
    story = stories.get((mark.scope, mark.main), 0)
    if (mark.main and story) or (not mark.main and lead.region == "body"):
        blocks[start + 1] = replace(lead, article=replace(mark, page_summary=story))


class ImageLabels:
    """Compare one visible image with a single subsequent text block."""

    def __init__(self) -> None:
        self.count = 0
        self.usable = False
        self.latest: tuple[int, int, int, str] | None = None
        self.series = PhotoSeries()
        self.credit_main: int | None = None
        self.signed_at = -1
        self.signature_link = -1
        self.explicit = False

    def image(self, attrs: dict[str, str], scope: int, depth: int, index: int) -> None:
        self.count += 1
        self.latest = None
        self.signed_at = self.signature_link = -1
        self.explicit = False
        alt = attrs.get("alt", "")
        self.usable = index >= 0 and attrs.get("role", "").strip().lower() not in {"none", "presentation"}
        if self.usable and 0 < len(alt) <= 240:
            self.latest = index, depth, scope, " ".join(alt.split())

    def finish(self, start: tuple[int, int], depth: int, blocks: list[Block], parent: object) -> None:
        images, first = start
        if self.latest is None or images + 1 != self.count or first + 1 != len(blocks):
            return
        index, image_depth, scope, label = self.latest
        block = blocks[first]
        mark = block.article
        if (index == first == self.signed_at and 0 <= image_depth - depth <= 2 and mark
                and mark.scope == scope and self.credit_main == mark.main
                and not mark.hint and not mark.small_print and not mark.image_label):
            blocks[first] = replace(block, article=replace(mark, small_print="opening_photo"))
            return
        if (self.series.eligible and index == first and image_depth - depth <= 2 and mark
                and mark.scope == scope and not mark.image_label):
            self.series.record(block, first, parent, label)
        if (index == first and image_depth - depth <= 2 and mark and mark.scope == scope
                and not mark.hint and not mark.image_label and block.kind == "paragraph"
                and not block.link_ratio and not block.literal_spans
                and block.text == label and not mask(label)[1]
                and (not has_number_or_negation(label) or (self.explicit and numbered_caption(block))
                     or (image_depth >= depth and signed_caption(block)))):
            blocks[first] = replace(block, article=replace(mark, image_label=True))
        elif (index == first and image_depth - depth <= 2 and mark and mark.scope == scope
              and self.credit_main == mark.main and block.region in {"article", "main"}
              and not mark.small_print and not mark.image_label):
            self.series.credit(block, first, parent, label)
            self.credit_main = None


class LayoutTable:
    """Track a single closed layout row, including a possible reporting notice."""

    def __init__(self, attrs: dict[str, str]) -> None:
        role = attrs.get("role", "").strip().lower()
        self.layout = role in {"none", "presentation"} or (
            not role and "width" in attrs and bool(attrs.keys() & {"cellspacing", "cellpadding", "align"})
        )
        self.notice = role in {"none", "presentation"} or (
            not role and bool({"noprint", "no-print", "d-print-none", "screen-only"}.intersection(
                attrs.get("class", "").casefold().split()))
        )
        self.valid = self.layout or self.notice
        self.columns = self.icons = 0
        self.caption: int | None = None
        self.linked = False
        self.row = self.closed = False
        self.cell: list[int] | None = None
        self.titled: list[int] | None = None
        self.picture: tuple[list[int], int] | None = None
        self.credited = self.byline = False

    def start(self, tag: str, attrs: dict[str, str]) -> None:
        if not self.valid:
            return
        if self.notice:
            if tag == "td":
                self.columns += 1
            elif tag == "img" and self.columns == 1 and self.cell is not None:
                self.icons += 1
            elif tag not in {"tbody", "tr", "figure", "figcaption", "a", "span", "strong", "b", "em", "i", "p"}:
                self.notice = False
        if (tag in {"th", "thead", "tfoot", "caption", "col", "colgroup"}
                or attrs.keys() & {"scope", "headers", "rowspan", "colspan"}
                or attrs.get("role", "").strip().lower() in {"cell", "gridcell", "columnheader",
                                                              "rowheader", "row", "grid", "table"}):
            self.valid = False
        elif tag == "tr":
            self.valid = not self.row and not self.closed
            self.row = True
        elif tag == "td":
            self.valid = self.row and self.cell is None
            self.cell = []
            self.credited = self.byline = False
        elif self.cell is not None and tag in {"p", "h1", "h2", "h3", "h4", "h5", "h6"}:
            labels = attrs.get("id", "") + " " + attrs.get("class", "")
            self.byline = (
                "author" in attrs.get("itemprop", "").lower().split()
                or "byline" in labels.lower().replace("_", " ").replace("-", " ").split()
            )

    def record(self, tag: str, index: int, links: InlineLinks | None) -> None:
        if self.notice:
            if tag == "figcaption" and self.columns == 1 and self.caption is None:
                self.caption = index
            elif (tag in {"tr", "p"} and self.columns == 2 and self.caption == index - 1
                  and links and 2 <= len(links.spans) <= 4 and len(links.spans) == len(links.targets)):
                self.linked = True
            else:
                self.notice = False
        if self.valid and self.cell is not None and tag in {"p", "h1", "h2", "h3", "h4", "h5", "h6"}:
            self.cell.append(index)
            if tag == "h1":
                self.valid = self.titled is None
                self.titled = self.cell
            elif self.byline:
                self.credited = True

    def end(self, tag: str, blocks: list[Block]) -> None:
        if not self.valid:
            return
        if tag == "td":
            self.valid = self.cell is not None and (self.cell is not self.titled or self.credited)
            self.cell = None
        elif tag == "tr":
            self.valid = self.row and self.cell is None
            self.row = False
            self.closed = True
        elif (tag == "table" and self.closed and self.notice and self.linked
              and self.columns == 2 and self.icons == 1 and self.caption == len(blocks) - 2):
            block = blocks[-1]
            if block.article and not block.article.publication and not block.article.hint:
                mark = replace(block.article, publication=("source_note", len(blocks)))
                blocks[-1] = replace(block, article=mark)
        elif tag == "table" and self.closed and self.layout and self.titled:
            hints = {blocks[i].article.hint for i in self.titled if blocks[i].article}
            if not {"article_title", "article_metadata"} <= hints:
                return
            if self.picture and self.picture[0] is self.titled and self.picture[1] + 1 == self.titled[0]:
                i = self.picture[1]
                if mark := blocks[i].article:
                    mark = replace(mark, publication=("lead_photo", self.titled[0] + 1))
                    blocks[i] = replace(blocks[i], article=mark)
            for i in self.titled:
                if mark := blocks[i].article:
                    blocks[i] = replace(blocks[i], article=replace(mark, layout_cell=self.titled[0] + 1))


_PHOTO_CREDIT = re.compile(
    r"[.!?] \((?:credits?|photo(?:graph)?|image|fotoğraf|görsel|foto|crédit(?:o)?s?|bild)"
    r": [^\W\d_][\w .’'/-]{1,75}\)$", re.I,
)


class LayoutPhoto:
    """Recognize a closed, one-cell picture table at the head of a story cell."""

    def __init__(self, owner: LayoutTable, first: int, depth: int):
        self.owner = owner
        self.first = first
        self.depth = depth
        self.step = 0
        self.body = False
        self.subject: set[str] = set()

    @staticmethod
    def words(text: str) -> set[str]:
        return {word.casefold() for word in re.findall(r"[^\W\d_]{3,}", text)}

    def accept(self, parent: str, tag: str, attrs: dict[str, str]) -> bool:
        if (attrs.keys() & {"role", "rowspan", "colspan", "scope", "headers", "onclick", "tabindex"}
                or self.step >= 4):
            return False
        if tag == "img":
            alt = attrs.get("alt", "")
            if not 7 <= len(alt) <= 160 or not attrs.get("src", "").strip():
                return False
            self.subject = self.words(alt)
        if tag == "tbody" and not self.step and not self.body and parent == "table":
            self.body = True
            return True
        self.step += 1
        if self.step == 4:
            return parent == "td" and tag in {"p", "div"}
        structure = (("tbody" if self.body else "table", "tr"), ("tr", "td"), ("td", "img"))
        return (parent, tag) == structure[self.step - 1]

    def finish(self, blocks: list[Block]) -> None:
        if self.step != 4 or self.owner.cell is None or len(blocks) != self.first + 1:
            return
        block = blocks[self.first]
        mark = block.article
        if (not mark or mark.hint or mark.publication or mark.widget or mark.figure or mark.interactive
                or block.kind != "table" or block.link_ratio or block.literal_spans or block.notation
                or block.math_images or not 24 <= len(block.text) <= 320):
            return
        credit = _PHOTO_CREDIT.search(block.text)
        if not credit or re.search(r"[.?!] ", block.text[:credit.start()]):
            return
        overlap = self.subject & self.words(block.text[:credit.start()])
        if len(overlap) >= 2 and any(len(word) >= 5 for word in overlap) and not mask(block.text)[1]:
            self.owner.picture = self.owner.cell, self.first


class PageForm:
    """Detect a page-wide form containing navigation and one independent article."""

    def __init__(self) -> None:
        self.forms = self.articles = 0
        self.navigation = self.closed_article = self.closed_form = self.blocked = False

    def start(self, tag: str, attrs: dict[str, str], region: str,
              positions: dict[str, list[int]]) -> None:
        if self.blocked:
            return
        if ("contenteditable" in attrs
                or (tag == "input" and attrs.get("type", "").strip().lower() == "password")):
            self.blocked = True
            return
        if tag not in {"article", "form"} and "form" not in positions:
            return
        role = attrs.get("role", "").strip().lower()
        if tag == "form":
            self.forms += 1
            if self.forms != 1 or role or region not in {"body", "main"}:
                self.blocked = True
        if tag == "article":
            self.articles += 1
            if (self.articles != 1 or "form" not in positions or region != "form"
                    or role not in {"", "article"} or positions.keys() & _FIELDS):
                self.blocked = True
        if "form" in positions:
            if role in _WIDGETS or ("article" in positions and tag in _FIELDS):
                self.blocked = True
            if "article" not in positions and (tag == "nav" or role == "navigation"):
                self.navigation = True

    def end(self, tag: str, positions: dict[str, list[int]]) -> None:
        if tag == "article":
            self.closed_article = "article" in positions and "form" in positions
        elif tag == "form":
            self.closed_form = "form" in positions and self.closed_article

    def mark(self, blocks: list[Block]) -> None:
        if (self.blocked or not self.navigation or not self.closed_form or not self.closed_article
                or self.forms != 1 or self.articles != 1):
            return
        if any(b.region not in {"form", "nav", "footer"} for b in blocks):
            return
        if not any(b.region == "nav" and b.link_ratio >= 0.5 for b in blocks):
            return
        for i, b in enumerate(blocks):
            if b.region == "form" and b.article and b.article.scope:
                blocks[i] = replace(b, article=replace(b.article, page_form=True))


def _hint(tag: str, attrs: dict[str, str], scope: int,
          ordinary: set[tuple[str, str, bool]] | None = None) -> str:
    if tag in {"body", "main", "article", "pre", "table"}:
        return ""
    if tag == "figcaption":
        return "article_caption"
    if tag == "h1":
        return "article_title"
    if "itemprop" in attrs:
        props = attrs["itemprop"].lower().split()
        if "articlebody" in props:
            return ""
        if "headline" in props:
            return "article_title"
        if "caption" in props:
            return "article_caption"
        if not _CREDITS.isdisjoint(props):
            return "article_metadata"
    if "class" not in attrs and "id" not in attrs and "-" not in tag:
        return "article_header" if tag == "header" and scope else ""
    labels = attrs.get("id", "") + " " + attrs.get("class", "")
    if "-" in tag:
        labels += " " + tag
    for raw in labels.replace("_", "-").split():
        if len(raw) > 128:
            continue
        if ordinary is not None and (tag, raw, bool(scope)) in ordinary:
            continue
        label = raw.replace("İ", "i").lower().replace("--", "-")
        words = set(label.split("-"))
        if tag == "p" and "meta" in words and "meta-" in label:
            if field := _META_FIELDS.get(label.rpartition("meta-")[2]):
                return field
        if label in _BYLINE or "byline" in words:
            return "article_metadata"
        if "caption" in words or "figcaption" in words:
            return "article_caption"
        if label in {"entry-title", "post-title", "article-title"}:
            return "article_title"
        if (label in {"related", "recommendations", "ilgilihaberler", "benzerhaberler"}
                or "recirc" in words or "recirculation" in words
                or (not words.isdisjoint(_NEWS_LINKS) and not words.isdisjoint(_NEWS_ITEMS))
                or (("related" in words or "recommended" in words) and not words.isdisjoint(_RELATED))):
            return "related_links"
        if scope and label in CONTAINERS:
            return "publication_" + CONTAINERS[label]
        if label in _HEADERS:
            return "article_header"
        if "bio" in label and _BIO.search(label):
            return "article_bio"
        if label in {"image-footer", "photo-footer", "media-footer", "figure-footer"}:
            return "media_footer"
        if scope and ("noscript" in words or label in {"no-js", "no-script", "javascript-disabled"}):
            return "script_notice"
        if (scope and tag in {"div", "section", "p"}
                and ("disclosure" in words or label in {"affiliate-notice", "commission-notice"})):
            return "disclosure"
        if label in {"article-share", "story-share", "post-share", "entry-share", "share-bar"}:
            return "share_bar"
        if (tag in {"li", "ul", "ol"} and not words.isdisjoint(("social", "share", "sharing"))
                and not words.isdisjoint(("icon", "icons", "action", "actions", "buttons"))):
            return "social_icon"
        if "share" in words and not words.isdisjoint(_SHARING):
            return "article_share"
        if (not words.isdisjoint(_PROMOTION) or
                (label.startswith(("promo", "teaser", "preview"))
                 and _CAMEL.split(raw, maxsplit=1)[0].lower() in _PROMOTION)):
            return "article_promotion"
        if ordinary is not None and len(ordinary) < 1024 and len(tag) <= 32:
            ordinary.add((tag, raw, bool(scope)))
    if tag == "header" and scope:
        return "article_header"
    return ""


def inline_caption(tag: str, attrs: dict[str, str]) -> bool:
    """A weak inline label only matters when it covers an entire image caption."""
    if tag not in {"span", "em", "i", "small", "cite"}:
        return False
    if "itemprop" not in attrs:
        labels = attrs.get("id", "") + " " + attrs.get("class", "")
        if "caption" not in labels.replace("İ", "i").lower():
            return False
    return _hint(tag, attrs, 0) == "article_caption"


_SUMMARY_LABEL = re.compile(
    r"(?:^|-)(?:dek|standfirst|(?:article|story|post|entry)-+(?:summary|description|excerpt|subtitle))(?:-|$)"
)
_HEADER_LABEL = re.compile(
    r"(?:^|-)(?:deck|headline-+desc|(?:article|story|post|entry)-+sub-?(?:title|heading))(?:-|$)"
)


def _standfirst_label(value: str, *, header: bool = False) -> bool:
    """Identify an editorial summary without retaining a class name."""
    if not value or len(value) > 1024:
        return False
    for name in value.split():
        label = _CAMEL.sub("-", name).lower().replace("_", "-")
        if _SUMMARY_LABEL.search(label) or (header and _HEADER_LABEL.search(label)):
            return True
    return False


def mark_section(tag: str, attrs: dict[str, str], parent: ArticleMark,
                 scope: int, component: int, *, header: bool = False,
                 ordinary: set[tuple[str, str, bool]] | None = None) -> ArticleMark:
    """Attribute block containers only. Inline markup cannot split a sentence."""
    if scope != parent.scope:
        return ArticleMark(scope, "related_links" if parent.hint == "related_links" else "")
    if parent.hint and parent.hint != "article_header":
        return parent
    if not attrs and tag in {"li", "p", "div", "ul", "ol", "section"}:
        return parent
    hint = _hint(tag, attrs, scope, ordinary)
    if (not hint and scope and "class" in attrs and tag in {"div", "section", "p"}
            and not parent.publication and not parent.figure and print_only(attrs)):
        return replace(parent, publication=("print", component))
    if not hint and scope and tag in {"figure", "div", "section"} and not parent.figure:
        classes = attrs.get("class", "").lower().replace("_", "-").split()
        if (tag == "figure" or attrs.get("role", "").lower() == "figure"
                or {"figure", "article-figure", "table-wrap"}.intersection(classes)):
            return replace(parent, figure=component)
    if not hint and parent.figure and figure_credit(tag, attrs):
        return replace(parent, small_print="credit")
    if (not hint and tag in {"div", "p", "h2", "h3", "h4"} and not parent.figure
            and not parent.widget and not parent.publication and parent.standfirst is None
            and _standfirst_label(attrs.get("class", ""), header=header or parent.hint == "article_header")
            and not link_box(tag, attrs)):
        return replace(parent, standfirst=0)
    if hint and hint.startswith("meta_"):
        return replace(parent, small_print=hint)
    if hint in UI_GROUPS:
        return replace(parent, widget=(hint, component))
    if hint.startswith("publication_"):
        return replace(parent, publication=(hint.removeprefix("publication_"), component))
    if hint in _COMPONENTS or (hint == "article_header" and tag != "header"):
        return ArticleMark(scope, hint, component=component)
    return ArticleMark(scope, hint, figure=parent.figure) if hint else parent


def _confirm_components(rows: list[_Observed], marks: list[ArticleMark]) -> None:
    """Clear weak component labels unless their own block group supports them."""
    groups = defaultdict(list)
    for i, mark in enumerate(marks):
        if mark.component:
            groups[mark.component].append(i)
    for indices in groups.values():
        first = indices[0]
        kind = marks[first].hint
        size = sum(len(rows[i].block.text) for i in indices)
        simple = all(rows[i].block.kind in {"heading", "paragraph", "list"} for i in indices)
        if kind == "article_promotion":
            body = [rows[i] for i in indices if rows[i].block.link_ratio < 0.8]
            accepted = (
                size <= 1400 and len(indices) <= 10 and 1 <= len(body) <= 2
                and rows[first].block.link_ratio >= 0.8
                and all(r.block.kind == "paragraph" and r.block.link_ratio < 0.35 for r in body)
                and any(len(r.block.text) >= 50 for r in body)
            ) or (size <= 1400 and discount_panel(rows, marks, indices))
        elif kind == "article_bio":
            accepted = size <= 900 and sum(rows[i].dense for i in indices) <= 2
        elif kind == "article_header":
            accepted = (size <= 700 and sum(rows[i].dense for i in indices) <= 1
                        and not any(rows[i].block.literal_spans or rows[i].block.notation
                                    or rows[i].block.math_images for i in indices))
        else:
            accepted = size <= 256 and all("no_terminal" in rows[i].flags for i in indices)
        if not (simple and accepted):
            for i in indices:
                marks[i] = ArticleMark(marks[i].scope, page_form=marks[i].page_form, main=marks[i].main,
                                       opening=marks[i].opening, interactive=marks[i].interactive,
                                       box=marks[i].box if marks[i].box and marks[i].box[0] == "inline_offer"
                                       else None)


def _previews(rows: list[_Observed], marks: list[ArticleMark]) -> set[int]:
    """Recognize series of short linked cards accompanying one story."""
    groups = defaultdict(list)
    for i, mark in enumerate(marks):
        if mark.scope:
            groups[mark.scope].append(i)
    previews = preview_series(rows, marks, groups)
    titled = [scope for scope, indices in groups.items()
              if any(marks[i].hint == "article_title" for i in indices)
              and any(rows[i].dense and not marks[i].hint for i in indices)]
    if len(titled) != 1:
        return previews
    cards = []
    for scope, indices in groups.items():
        if scope == titled[0] or rows[indices[0]].block.link_ratio < 0.8:
            continue
        if sum(len(rows[i].block.text) for i in indices) > 1600:
            continue
        if 1 <= sum(rows[i].dense for i in indices) <= 2:
            cards.append(indices)
    if len(cards) >= 2:
        previews.update(i for card in cards for i in card)
    return previews


def _continuation(row: _Observed) -> bool:
    """Accept a short complete sentence at the edge of an explicit article."""
    return (row.block.kind == "paragraph" and not row.flags and row.block.link_ratio == 0
            and row.block.region == "article")


def _image_reviews(rows: list[_Observed], marks: list[ArticleMark]) -> dict[int, str]:
    """Require independent substantial paragraphs in the same part of the article."""
    candidates = [i for i, mark in enumerate(marks) if mark.image_label]
    if not candidates:
        return {}
    anchors = defaultdict(set)
    for row, mark in zip(rows, marks, strict=True):
        if (row.dense and not row.flags and row.block.kind == "paragraph"
                and not mark.hint and not mark.image_label):
            anchors[mark.scope, row.block.region].add(row.block.text)
    reviews = {}
    for i in candidates:
        row = rows[i]
        if (row.words >= 2 and not row.masks and ("no_terminal" in row.flags or signed_caption(row.block))
                and len(anchors[marks[i].scope, row.block.region]) >= 2):
            reviews[i] = "article_caption"
    return reviews


def _layout_reviews(rows: list[_Observed], marks: list[ArticleMark]) -> dict[int, str]:
    """Require several different prose anchors after masking in the same cell."""
    cells = defaultdict(list)
    for i, mark in enumerate(marks):
        if mark.layout_cell:
            cells[mark.layout_cell].append(i)
    reviews = {}
    for indices in cells.values():
        if any(rows[i].block.region not in {"body", "main", "article"} for i in indices):
            continue
        anchors = {
            rows[i].block.text for i in indices
            if not marks[i].hint and rows[i].block.kind == "table"
            and rows[i].block.link_ratio < 0.25 and len(rows[i].block.text) >= 80
            and rows[i].words >= 12 and not rows[i].flags
        }
        if len(anchors) < 3:
            continue
        for i in indices:
            if (marks[i].hint in {"article_title", "article_metadata"}
                    and rows[i].block.kind in {"table", "heading"}
                    and not rows[i].block.literal_spans and len(rows[i].block.text) <= 480):
                reviews[i] = marks[i].hint
        title = indices[0]
        if (title and reviews.get(title) == "article_title" and reviews.get(title + 1) == "article_metadata"
                and marks[title - 1].publication == ("lead_photo", marks[title].layout_cell)
                and marks[title - 1].scope == marks[title].scope and not rows[title - 1].masks
                and rows[title - 1].block.region == rows[title].block.region):
            reviews[title - 1] = "article_caption"
        last = indices[-1]
        # Not every kind of block is a paragraph or heading marked by LayoutTable.
        if last + 1 < len(rows) and rows[last + 1].block.region in {"article", "main", "body"}:
            continue
        # A short, fully linked heading can be the return link after a footer.
        end = rows[last]
        if (len(indices) >= 2 and indices[-2] == last - 1 and end.block.kind == "heading"
                and end.block.link_ratio == 1 and end.words <= 3 and not marks[last].hint
                and "no_terminal" in end.flags and not end.masks):
            last -= 1
        if (last and rows[last].block.kind == "table" and not marks[last].hint
                and not marks[last].interactive and not marks[last].figure and not marks[last].widget
                and not marks[last].publication
                and marks[last - 1].layout_cell == marks[last].layout_cell
                and reviews.get(last - 1) == "article_metadata"
                and any(reviews.get(i) == "article_title" for i in indices)
                and len(anchors - {rows[last].block.text}) >= 3 and moderation_pause(rows[last])):
            reviews[last] = "article_comments"
    return reviews


def _citations(rows: list[_Observed], marks: list[ArticleMark], reviews: dict[int, str]) -> set[int]:
    """Require independently established prose next to a linked sentence."""
    found = set()
    for i, mark in enumerate(marks):
        if not mark.box or mark.box[0] != "linked_citation" or i in reviews:
            continue
        row = rows[i]
        b = row.block
        if row.flags != ("link_heavy",) or row.masks or b.region not in {"article", "main", "body"}:
            continue
        for step in (-1, 1):
            dense = 0
            anchors = set()
            for n in range(1, 4):
                j = i + n * step
                if j < 0 or j >= len(rows) or j in reviews:
                    break
                anchor, other = rows[j], marks[j]
                x = anchor.block
                if (x.region != b.region or (other.scope, other.main) != (mark.scope, mark.main)
                        or x.kind != "paragraph" or x.link_ratio >= 0.45 or anchor.flags or anchor.masks
                        or other.hint or other.widget or other.box or other.publication or other.figure
                        or other.interactive or other.paper or x.notation or x.literal_spans or x.math_images
                        or not 10 <= anchor.words <= 500 or x.text in anchors or mask(x.text)[1]
                        or opening_prompt(x.text) or not paper_text(x.text, heading=False)):
                    break
                dense += anchor.dense
                anchors.add(x.text)
            if dense >= 2 and len(anchors) == 3:
                found.add(i)
                break
    return found


def _linked_paragraphs(rows: list[_Observed], marks: list[ArticleMark],
                       reviews: dict[int, str]) -> set[int]:
    """Recognize sentences with embedded links close to an established article body."""
    candidates = [i for i, mark in enumerate(marks) if mark.embedded_links]
    if not candidates:
        return set()

    def owner(index: int) -> tuple[int, int, str]:
        return marks[index].scope, marks[index].main, rows[index].block.region

    support = defaultdict(set)
    anchors = set()
    for i, (row, mark) in enumerate(zip(rows, marks, strict=True)):
        if ((mark.scope or mark.main) and not mark.hint and i not in reviews and row.dense
                and not row.flags and row.block.kind == "paragraph" and row.block.region in {"article", "main"}):
            support[owner(i)].add(row.block.text)
            anchors.add(i)

    def adjacent(i: int, step: int) -> bool:
        other = i + step
        if not 0 <= other < len(rows) or owner(other) != owner(i):
            return False
        block = rows[other].block
        if (block.kind == "heading" and not block.link_ratio
                and not marks[other].hint and other not in reviews):
            other += step
        return other in anchors and owner(other) == owner(i)

    return {
        i for i in candidates
        if i not in reviews and rows[i].flags == ("link_heavy",)
        and rows[i].words >= 16 and not rows[i].masks
        and len(support[owner(i)]) >= 2
        and not _LINK_PROMPT.search(rows[i].block.text)
        and (adjacent(i, -1) or adjacent(i, 1))
    }


def _linked_headings(rows: list[_Observed], marks: list[ArticleMark],
                     reviews: dict[int, str]) -> set[int]:
    """Require a run of sibling sections separated by substantial body paragraphs."""
    accepted = set()
    run: list[int] = []

    def confirm() -> None:
        if len(run) < 3:
            return
        targets = {marks[i].section_link for i in run}
        titles = {rows[i].block.text.casefold() for i in run}
        leads = {rows[i + 1].block.text for i in run}
        if len(run) == len(targets) == len(titles) == len(leads):
            accepted.update(run)

    def prose(j: int, scope: int) -> bool:
        if not 0 <= j < len(rows):
            return False
        row, mark = rows[j], marks[j]
        return (mark.scope == scope and j not in reviews and not mark.publication
                and not mark.figure and not mark.hint and row.dense and not row.flags
                and row.block.kind == "paragraph" and row.block.region == "article")

    previous = None
    for i, mark in enumerate(marks):
        if not mark.section_link:
            continue
        row = rows[i]
        group = mark.scope, mark.section_link[:2]
        if (not mark.scope or i in reviews or row.masks or not 2 <= row.words <= 24
                or row.block.kind != "heading" or row.block.region != "article"
                or row.block.link_ratio != 1 or row.block.literal_spans
                or set(row.flags) - {"link_heavy", "short", "no_terminal"}
                or _LINK_PROMPT.search(row.block.text) or not prose(i - 1, mark.scope)
                or not prose(i + 1, mark.scope) or not prose(i + 2, mark.scope)
                or rows[i + 1].block.text == rows[i + 2].block.text):
            confirm()
            run.clear()
            continue
        if run and (group != previous
                    or not all(prose(j, mark.scope) for j in range(run[-1] + 1, i))):
            confirm()
            run.clear()
        previous = group
        run.append(i)
    confirm()
    return accepted


def _local_headings(rows: list[_Observed], marks: list[ArticleMark],
                    reviews: dict[int, str]) -> set[int]:
    """A section title may link directly to its own ID in educational prose."""
    accepted = set()

    def same_body(j: int, mark: ArticleMark, region: str) -> bool:
        if not 0 <= j < len(rows) or j in reviews:
            return False
        other = marks[j]
        return (other.scope == mark.scope and other.main == mark.main and not other.hint
                and not other.widget and not other.figure and not other.publication
                and rows[j].block.region == region)

    def prose(j: int, mark: ArticleMark, region: str) -> bool:
        if not same_body(j, mark, region):
            return False
        row = rows[j]
        return (row.dense and row.block.kind == "paragraph" and not row.masks
                and (not row.flags or (row.flags == ("no_terminal",)
                                       and row.block.text.endswith((":", "：")))))

    for i, mark in enumerate(marks):
        if not mark.self_heading:
            continue
        row = rows[i]
        b = row.block
        if (not (mark.scope or mark.main) or b.region not in {"article", "main"}
                or not same_body(i, mark, b.region) or b.kind != "heading" or b.link_ratio != 1
                or row.masks or not 1 <= row.words <= 24 or len(b.text) > 160
                or set(row.flags) - {"link_heavy", "short", "no_terminal"}
                or not _WORD.search(b.text) or _LINK_PROMPT.search(b.text) or mask(b.text)[1]
                or not prose(i + 1, mark, b.region)):
            continue
        # A definition or bullet list may complete the preceding paragraph.
        before = i - 1
        while (i - before <= 8 and same_body(before, mark, b.region)
               and rows[before].block.kind == "list" and not rows[before].block.link_ratio
               and not rows[before].masks and not set(rows[before].flags) - {"short", "no_terminal"}):
            before -= 1
        if (prose(before, mark, b.region)
                and rows[before].block.text != rows[i + 1].block.text):
            accepted.add(i)
    return accepted


def _fact_leads(rows: list[_Observed], marks: list[ArticleMark],
                reviews: dict[int, str]) -> set[int]:
    """Look only at a field row immediately before the first substantial paragraph."""
    supported = set()
    seen = set()
    for i, (row, mark) in enumerate(zip(rows, marks, strict=True)):
        b, scope = row.block, mark.scope
        if not scope or scope in seen or i in reviews or mark.hint or mark.figure or mark.publication:
            continue
        if b.kind != "paragraph" or b.region != "article":
            continue
        if row.dense:
            seen.add(scope)
            continue
        if (not mark.facts or row.masks or b.link_ratio >= 0.35 or b.literal_spans or mark.widget
                or mask(b.text)[1]
                or set(row.flags) - {"short", "no_terminal"} or "no_terminal" not in row.flags):
            continue
        anchors = set()
        for j in range(i + 1, min(i + 4, len(rows))):
            other, part = rows[j], marks[j]
            if part.scope != scope or other.block.region != "article":
                break
            if j == i + 2 and reviews.get(j) == "article_widget":
                continue
            if (j in reviews or part.hint or part.figure or part.publication or part.widget
                    or other.block.kind != "paragraph" or not other.dense or other.flags):
                break
            anchors.add(other.block.text)
            if len(anchors) == 2:
                supported.add(i)
                break
    return supported


_LIST_OFFER = re.compile(
    r"\b(?:shop|buy\s+(?:our|the|your)|visit our|tap here|sponsored|advertisement|"
    r"satın al\w*|hemen (?:al|incele)\w*|reklam|bültenimize)\b", re.I,
)


_RELATED_SOURCE = re.compile(
    r"\b(?:related (?:news|links?|reading)|see also|promoted|"
    r"(?:ilgili|benzer|diğer|önerilen) (?:haber|içerik|yazı|makale)\w*|"
    r"reklam(?:dır)?|sponsorlu|iş birliğiyle|devamını oku\w*|tıkla\w*)\b", re.I,
)


def _cited_item(i: int, rows: list[_Observed], marks: list[ArticleMark],
                reviews: dict[int, str]) -> bool:
    """Recognize one long linked finding in a list of independent citations."""
    mark = marks[i]
    if (not mark.reading or not mark.reading[1] or rows[i].flags != ("link_heavy",)
            or not _CITATION.search(rows[i].block.text)):
        return False
    start, stop = i, i + 1
    while start and i - start < 12 and rows[start - 1].block.kind == "list":
        start -= 1
    while stop < len(rows) and stop - start <= 12 and rows[stop].block.kind == "list":
        stop += 1
    if not (3 <= stop - start <= 12 and start and stop + 1 < len(rows)):
        return False
    lead, title, after = rows[start - 1], rows[stop], rows[stop + 1]
    parent, group, _ = mark.reading
    if (not parent or marks[start - 1].paragraph_parent != parent or not marks[stop].outline
            or marks[stop].outline[0] != parent or marks[stop + 1].paragraph_parent != parent
            or not lead.dense or not lead.block.text.endswith((":", "：")) or not after.dense
            or title.block.kind != "heading" or lead.block.text == after.block.text
            or reading_label(lead.block.text) or preview_label(lead.block.text)):
        return False
    targets, texts = set(), set()
    citations = 0
    for j in range(start - 1, stop + 2):
        row, m = rows[j], marks[j]
        b = row.block
        if (j in reviews or m.scope != mark.scope or m.main != mark.main or b.region != rows[i].block.region
                or m.hint or m.component or m.widget or m.figure or m.publication or m.box or m.interactive
                or m.paper or m.page_form or row.masks or b.literal_spans or b.math_images or b.notation
                or len(b.text) > 1024 or _LINK_PROMPT.search(b.text) or _LIST_OFFER.search(b.text)
                or mask(b.text)[1]):
            return False
        if j < start or j >= stop:
            if b.link_ratio or set(row.flags) - {"short", "no_terminal"}:
                return False
            continue
        ref = m.reading
        if (not ref or ref[:2] != (parent, group) or not ref[2] or ref[2] in targets
                or not 12 <= row.words <= 80 or not b.text.endswith((".", "。"))
                or b.text.casefold() in texts or (j != i and row.flags)
                or _CITATION_PROMPT.search(b.text) or _RELATED_SOURCE.search(b.text)
                or next(sentence_ranges(b.text))[1] != len(b.text)):
            return False
        targets.add(ref[2])
        texts.add(b.text.casefold())
        citations += bool(_CITATION.search(b.text))
    return citations >= 2


def _sentence_item(i: int, rows: list[_Observed], marks: list[ArticleMark],
                   reviews: dict[int, str]) -> bool:
    """One linked phrase in an otherwise unlinked list between paragraphs."""
    mark = marks[i]
    offset, size = mark.sentence_list or (-1, 0)
    start = i - offset
    stop = start + size
    if not (0 <= offset < size and 4 <= size <= 12 and 0 < start and stop < len(rows)):
        return False
    region = rows[i].block.region

    def same_body(j: int) -> bool:
        other = marks[j]
        original = rows[j].block.article
        return (not (original and original.component) and j not in reviews
                and other.scope == mark.scope and other.main == mark.main
                and not (other.hint or other.widget or other.figure or other.publication or other.component)
                and rows[j].block.region == region)

    lead, after = rows[start - 1], rows[stop]
    if (region not in {"article", "main", "body"} or lead.block.kind != "paragraph"
            or lead.words < 3 or reading_label(lead.block.text) or preview_label(lead.block.text)
            or not lead.block.text.endswith((":", "："))
            or after.block.kind != "paragraph" or after.words < 6
            or not (lead.dense or after.dense) or not 0.52 <= rows[i].block.link_ratio <= 0.9):
        return False
    unique = set()
    for j in range(start - 1, stop + 1):
        row = rows[j]
        block = row.block
        if (not same_body(j) or row.masks or block.literal_spans or block.math_images or block.notation
                or len(block.text) > 480 or (j != i and block.link_ratio)
                or set(row.flags) - {"link_heavy", "no_terminal", "short"}
                or _LINK_PROMPT.search(block.text) or _LIST_OFFER.search(block.text) or mask(block.text)[1]):
            return False
        if start <= j < stop and (block.kind != "list" or row.words < 6):
            return False
        unique.add(block.text.casefold())
    if len(unique) != size + 2:
        return False

    def prose(j: int) -> bool:
        row = rows[j]
        return (row.dense and row.block.kind == "paragraph" and not row.block.link_ratio
                and not row.masks and same_body(j))

    # Look for independent prose on both sides, including the introduction.
    left = {rows[j].block.text for j in range(max(0, start - 8), start) if prose(j)}
    return bool(left) and any(
        prose(j) and (len(left) > 1 or rows[j].block.text not in left)
        for j in range(stop, min(stop + 8, len(rows)))
    )


def _parallel_steps(rows: list[_Observed], marks: list[ArticleMark],
                    reviews: dict[int, str]) -> dict[int, str]:
    """Keep shared steps when two different procedures have the same endpoints."""
    prior = defaultdict(lambda: (set(), set(), {}))
    supported = {}
    for start, mark in enumerate(marks):
        if not mark.steps:
            continue
        owner, count = mark.steps
        stop = start + count
        if not owner or not 3 <= count <= 10 or start == 0 or stop >= len(rows):
            continue
        lead, closing = rows[start - 1], rows[stop]
        region = lead.block.region
        if (region not in {"article", "main"} or not (mark.scope or mark.main)
                or lead.block.kind != "paragraph" or lead.words < 8 or len(lead.block.text) < 70
                or lead.flags != ("no_terminal",) or not lead.block.text.endswith((":", "："))
                or closing.block.kind != "paragraph" or not closing.dense or closing.flags):
            continue
        if any(
            i in reviews or marks[i].scope != mark.scope or marks[i].main != mark.main
            or marks[i].hint or marks[i].widget or marks[i].figure or marks[i].publication
            or rows[i].block.region != region or rows[i].block.link_ratio
            or rows[i].block.literal_spans or rows[i].block.notation or rows[i].block.math_images
            or rows[i].masks or mask(rows[i].block.text)[1] or _LINK_PROMPT.search(rows[i].block.text)
            for i in range(start - 1, stop + 1)
        ):
            continue
        steps = rows[start:stop]
        if any(r.block.kind != "list" or not 1 <= r.words <= 8 or len(r.block.text) > 80
               or set(r.flags) - {"short", "no_terminal"} or has_number_or_negation(r.block.text)
               for r in steps):
            continue
        items = tuple(r.block.text for r in steps)
        key = mark.scope, mark.main, owner, items[0], items[-1]
        seen, operations, introductions = prior[key]
        intro = lead.block.text.casefold()
        middle = {text.casefold() for text in items[1:-1]}
        if (len(set(map(str.casefold, items))) != count or intro in introductions
                or not middle.difference(operations)):
            continue
        if introductions:
            # In languages with longer words a full introduction may fall
            # just short of the general prose threshold at the left edge.
            for index in (next(iter(introductions.values())), start - 1):
                if not rows[index].dense:
                    supported[index] = "article_instruction"
            for i, text in enumerate(items, start):
                if text in seen:
                    supported[i] = "article_step"
        seen.update(items)
        introductions[intro] = start - 1
        operations.update(middle)
    return supported


def _mixed_recommendations(rows: list[_Observed], start: int, end: int) -> bool:
    """A short labeled row of headlines can link only part of each headline."""
    if not start or not 4 <= end - start <= 13 or not rows[start - 1].dense:
        return False
    title = rows[start]
    b = title.block
    if (b.kind != "heading" or b.link_ratio or title.masks or b.literal_spans or b.notation
            or b.math_images or b.region not in {"main", "article", "body"} or len(b.text) > 96
            or set(title.flags) - {"short", "no_terminal"}):
        return False
    titles = set()
    strong = 0
    for k in range(start + 1, end):
        row = rows[k]
        x = row.block
        if (x.kind != "list" or x.region != b.region or not 12 <= len(x.text) <= 180
                or not 3 <= row.words <= 28 or x.link_ratio < 0.10 or row.dense or row.masks
                or x.notation or x.math_images or x.literal_spans or mask(x.text)[1]
                or not x.article or x.article.interactive or x.article.label_list
                or set(row.flags) - {"short", "no_terminal", "link_heavy"}):
            return False
        strong += x.link_ratio >= 0.5
        titles.add(x.text.casefold())
    return len(titles) == end - start - 1 and strong >= 2


def _recommended_group(rows: list[_Observed], start: int, end: int, links: int) -> bool:
    if links < 2:
        return _mixed_recommendations(rows, start, end)
    summaries = 0
    for i in range(start, end):
        block = rows[i].block
        if block.literal_spans or block.notation or block.math_images:
            return False
        if rows[i].dense:
            # A real paragraph and two references are not a recommendation rail.
            # A run of linked titles with their own short excerpts is.
            if (i == start or block.link_ratio >= 0.25 or len(block.text) > 640
                    or rows[i - 1].block.kind != "heading" or rows[i - 1].block.link_ratio < 0.8):
                return False
            summaries += 1
    return summaries != 1


def article_plan(rows: list[_Observed]) -> tuple[dict[int, str], dict[int, str], dict[int, str]]:
    """Return review reasons, ignorable interruptions and supported body blocks."""
    blank = ArticleMark()
    marks = [row.block.article or blank for row in rows]
    _confirm_components(rows, marks)
    previews = _previews(rows, marks)
    reviews = _layout_reviews(rows, marks)
    if not any(row.dense and not marks[i].hint and i not in previews for i, row in enumerate(rows)):
        return reviews, {}, {}
    reviews.update(_image_reviews(rows, marks))
    for i, row in enumerate(rows):
        if row.block.kind in {"code", "table", "quote"}:
            continue
        if i in previews:
            reviews[i] = "article_preview"
        elif marks[i].hint:
            reviews[i] = marks[i].hint

    reviews.update(publication_reviews(rows, marks, reviews))
    # Heavy links between paragraphs can isolate an introduction or
    # conclusion. Keep the evidence for each kind of interruption distinct.
    captions, figures = figure_plan(rows, marks, reviews)
    interruptions = dict.fromkeys(figures, "article_figure_group")
    reviews.update(dict.fromkeys(captions, "article_caption"))
    i = 0
    while i < len(rows):
        kind = reviews.get(i)
        if kind not in {"related_links", "article_promotion"}:
            i += 1
            continue
        start = i
        links = 0
        while i < len(rows) and reviews.get(i) == kind:
            links += rows[i].block.link_ratio >= 0.8
            i += 1
        if kind == "related_links" and not _recommended_group(rows, start, i, links):
            for index in range(start, i):
                del reviews[index]
            continue
        if start == 0 or i == len(rows) or start - 1 in reviews or i in reviews:
            continue
        left, right = rows[start - 1], rows[i]
        if (marks[start - 1].scope == marks[i].scope
                and left.block.region == right.block.region
                and ((left.dense and right.dense)
                     or (left.dense and _continuation(right))
                     or (right.dense and _continuation(left)))):
            interruptions.update(dict.fromkeys(range(start, i), "article_link_box"))
    # A standalone prompt is outside the link-box and figure rules above.
    # Establish direction from independent article prose. Repeated consent
    # text and testimonials cannot extend the main span themselves.
    panels = panel_reviews(rows, marks, reviews)
    panels.update(closing_panels(rows, marks, reviews))
    for index in panels:
        reviews.setdefault(index, "article_promotion")
        interruptions[index] = "article_promotion_group"
    reviews.update(widget_reviews(rows, marks, reviews))
    credits, supported = editorial_plan(rows, marks, reviews)
    reviews.update(credits)
    supported.update(dict.fromkeys(_linked_paragraphs(rows, marks, reviews), "linked_prose"))
    supported.update(dict.fromkeys(_citations(rows, marks, reviews), "cited_prose"))
    supported.update(dict.fromkeys(_linked_headings(rows, marks, reviews), "linked_heading"))
    supported.update(dict.fromkeys(_local_headings(rows, marks, reviews), "section_heading"))
    supported.update(dict.fromkeys(_fact_leads(rows, marks, reviews), "article_facts"))
    supported.update(_parallel_steps(rows, marks, reviews))
    for i, mark in enumerate(marks):
        if mark.small_print == "meta_author" and credits.get(i) == "article_metadata":
            interruptions[i] = "publisher_notice"
        if mark.interactive and rows[i].block.region == "form":
            gap = form_interruption(rows, i + 1, reviews)
            if gap:
                interruptions.update(dict.fromkeys(gap, "publisher_notice"))
                reviews[i + 1] = reviews[i + 2] = "article_metadata"
        if mark.box and mark.box[0] == "reader_comments":
            for j in reader_comments(i, rows, marks, reviews):
                reviews[j] = "article_comments"
                interruptions[j] = "comment_thread"
        if mark.box and mark.box[0] == "comment_thread" and reviews.get(i + 1) == "article_comments":
            for j in range(i, min(i + mark.box[1], len(rows))):
                interruptions[j] = "comment_thread"
        if mark.comparison or (mark.box and mark.box[0] in {"story_box", "links"}):
            for j in news_break(i, rows, reviews):
                reviews[j] = "related_links"
                interruptions[j] = "article_link_box"
        if mark.box and mark.box[0] == "product_grid":
            for j in product_break(i, rows, marks, reviews):
                reviews[j] = "article_promotion"
                interruptions[j] = "product_grid"
        if mark.box and mark.box[0] == "post_run":
            interruptions.update(dict.fromkeys(post_break(i, rows, marks, reviews), "post_section"))
        if mark.box and mark.box[0] == "links":
            for index in link_interruption(rows, i, reviews):
                interruptions[index] = "article_link_box"
        links = story_links(i, rows, marks, reviews, interruptions)
        if links:
            reviews[i] = "related_links"
            interruptions.update(dict.fromkeys(links, "article_link_box"))
        if mark.sentence_list and _sentence_item(i, rows, marks, reviews):
            supported[i] = "linked_item"
            interruptions[i] = "sentence_list"
        elif mark.reading and _cited_item(i, rows, marks, reviews):
            supported[i] = "linked_item"
        if mark.lead_paragraphs:
            group = short_opening(i, rows, marks, reviews, _LINK_PROMPT)
            supported.update(dict.fromkeys(group, "short_opening"))
    notes = technical_notes(rows, marks, reviews, _LINK_PROMPT)
    supported.update(notes)
    # A run of fully linked terms otherwise separates the surrounding paragraphs.
    interruptions.update({i: "definition_group" for i, role in notes.items() if role == "definition_term"})
    for index in consent_reviews(rows, marks, reviews):
        reviews[index] = "article_consent"
        interruptions[index] = "consent_window"
        supported.pop(index, None)
    return reviews, interruptions, supported
