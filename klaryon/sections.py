"""Keep labels and repeated statements in their article context."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
import re
from typing import TYPE_CHECKING
import unicodedata

from .article import InlineLinks, _LINK_PROMPT, paper_text
from .contacts import mask
from .editorial import opening_prompt
from .types import TAB_NOTICE

if TYPE_CHECKING:
    from .quality import Decision

_WORDS = re.compile(r"\w+")


_PARTIAL_NAME = re.compile(r"[–—-] [^\W\d_]{2,20}\*{1,12}(?: [^\W\d_]{2,20}\*{1,12}){0,3}")
_QUOTES = {("“", "”"), ('"', '"'), ("«", "»"), ("„", "“"), ("‘", "’")}


def speaker_range(chunks: list[str], text: str, links: InlineLinks) -> tuple[int, int] | None:
    """A marked speaker, an unlinked role, then an affiliation. Keep only the credit."""
    if (not 15 <= len(text) <= 240 or len(links.labels) != 1 or len(chunks) > 24
            or not 1 <= len(links.spans) <= 4 or "\u200b" in text or not unicodedata.is_normalized("NFC", text)):
        return None
    first, last = links.labels[0]
    org, stop = links.spans[-1]
    if last >= org or stop != len(chunks):
        return None
    pos = 0
    for a, b in links.spans[:-1]:
        # Button labels may be concatenated directly with a person's name.
        label = "".join(chunks[a:b]).strip()
        if (a != pos or not 1 <= len(label) <= 20 or not label.isalpha()
                or not label[0].isupper() or _LINK_PROMPT.search(label)):
            return None
        pos = b
    if pos != first:
        return None
    name = " ".join("".join(chunks[first:last]).split()).rstrip(",")
    words = name.split()
    if (not 2 <= len(words) <= 5 or not words[0][0].isupper() or not words[-1][0].isupper()
            or any(not re.fullmatch(r"[^\W\d_][^\W\d_’'.-]{0,31}", w) for w in words)):
        return None
    label = " ".join("".join(chunks[first:org]).split())
    if not label.startswith(name + ", ") or not label.endswith(","):
        return None
    role = label[len(name) + 2:-1]
    company = " ".join("".join(chunks[org:]).split())
    suffix = TAB_NOTICE.search(company)
    if suffix:
        company = company[:suffix.start()].rstrip()
    if (not 2 <= len(role) <= 100 or not 2 <= len(company) <= 64
            or not role[0].isupper() or not company[0].isupper()
            or not all(re.fullmatch(r"[\w &'’.,/+-]+", t) for t in (role, company))
            or mask(text)[1] or _LINK_PROMPT.search(text) or opening_prompt(text)
            or opening_prompt(name) or opening_prompt(role) or opening_prompt(company)):
        return None
    prefix = " ".join("".join(chunks[:first]).split())
    start = len(prefix)
    if text[start:start + 1] == " ":
        start += 1
    content = label + " " + company
    end = start + len(content)
    if text[start:end] != content or (end != len(text) and not TAB_NOTICE.fullmatch(text[end:])):
        return None
    return len(prefix), end


def speaker_credit(ds: list[Decision], i: int, span: tuple[int, int]) -> bool:
    """Require a retained quote in this very figure. Never restore a stand-alone author box."""
    if not span[0] < i < span[1]:
        return False
    prev, d = ds[i - 1], ds[i]
    b, q = d.block, prev.block
    m, source = b.article, q.article
    if (not m or not m.speaker or not m.figure or not m.scope or not source
            or (m.figure, m.scope) != (source.figure, source.scope)
            or m.hint != "article_caption" or b.kind != "paragraph"
            or q.kind != "quote" or prev.action != "keep" or prev.reasons != ("structured",)
            or not 28 <= len(q.text) <= 3000 or q.link_ratio >= 0.25
            or d.action != "review" or d.reasons not in {("article_caption",), ("web_ui",)}
            or set(d.evidence) - {"link_heavy", "short", "no_terminal"}):
        return False
    for item in (prev, d):
        x = item.block
        if (x.region != "article" or x.literal_spans or x.notation or x.math_images
                or item.masks or item.review_spans or not x.article or x.article.interactive
                or x.article.widget or x.article.publication or x.article.box):
            return False
    start, end = m.speaker
    return 0 <= start < end <= len(b.text) and not opening_prompt(q.text) and not mask(q.text)[1]


def quote_credit(ds: list[Decision], i: int, span: tuple[int, int], blocked: set[int]) -> bool:
    """Keep a source-obscured attribution between two already attributed quotes."""
    if not span[0] <= i - 3 < i + 2 <= span[1]:
        return False
    owner = ds[i].block.article
    if not owner or not owner.scope or ds[i].reasons != ("check_symbols",):
        return False
    complete = 0
    for k in range(i - 3, i + 3):
        d = ds[k]
        b = d.block
        m = b.article
        if (not m or m.scope != owner.scope or b.region != "article" or k in blocked or d.masks
                or m.hint or m.widget or m.box or m.figure or m.interactive or m.publication
                or b.link_ratio or b.literal_spans or b.notation or b.math_images or d.review_spans):
            return False
        if k in (i - 3, i - 1, i + 1):
            if (b.kind != "quote" or d.action != "keep" or d.reasons != ("structured",)
                    or not 36 <= len(b.text) <= 2400 or (b.text[0], b.text[-1]) not in _QUOTES
                    or set(d.evidence) - {"no_terminal"}
                    or opening_prompt(b.text) or mask(b.text)[1]):
                return False
            # A low opening quote may pair with a high left quote as a closer.
            ended = b.text[-2] in ".?!…。！？।؟"
            if k == i - 1 and not ended:
                return False
            complete += ended
        else:
            if (b.kind != "paragraph" or not _PARTIAL_NAME.fullmatch(b.text)
                    or b.text[0] != ds[i].block.text[0] or not b.text[2].isupper()):
                return False
            if k != i and (d.action != "keep" or d.reasons != ("context",)):
                return False
            if set(d.evidence) - {"short", "no_terminal", "symbol_heavy", "repetitive"}:
                return False
    return complete >= 2 and len({ds[j].block.text.casefold() for j in range(i - 3, i + 3)}) == 6


def _words(text: str) -> tuple[str, ...]:
    return tuple(_WORDS.findall(text.casefold()))


def _plain(d: Decision, *, allow_detached: bool = False, rate: bool = False) -> bool:
    flags = {"short", "no_terminal"}
    if rate and d.action == "keep" and d.block.kind == "heading":
        flags.add("article_across_links")
    return (not d.masks and not d.review_spans and not d.block.literal_spans
            and not d.block.notation and not d.block.math_images
            and not set(d.evidence).difference(flags)
            and (d.action == "keep" or d.reasons == ("block_copy",)
                 or (allow_detached and d.reasons == ("detached_from_body",))))


_COUNT = r"(?:[0-9]{1,3}(?:,[0-9]{3}){1,3}|[0-9]{1,3}(?:\.[0-9]{3}){1,3}|[0-9]{1,10})"
_RATE = re.compile(rf"({_COUNT})\s*\((%?)\s*([0-9]{{1,3}})(?:[.,]([0-9]{{1,3}}))?\s*(%?)\)")
_TOTAL = re.compile(rf"(?:out of|of|total|toplam)\s+({_COUNT})(?:\s+[^\W\d_]{{1,28}}){{0,5}}", re.I)
_COMMERCE = re.compile(
    r"\b(?:sale|off|discount|coupon|sponsored|advertisement|subscribe|reklam|indirim\w*|fırsat\w*|sponsor\w*)\b",
    re.I,
)


_POINTS = r"([0-9]{1,3}(?:[.,][0-9]{1,3})?)"
_SCORE = re.compile(_POINTS + r"\s*(?:/|out of)\s*([1-9][0-9]?(?:0)?)(?:\s+(?:stars?|points?|puan|yıldız))?", re.I)
_SCALE_FIRST = re.compile(r"([1-9][0-9]?(?:0)?)\s+üzerinden\s+" + _POINTS + r"(?:\s+(?:puan|yıldız))?", re.I)


def _rating(text: str) -> tuple[float, int] | None:
    if m := _SCORE.fullmatch(text):
        value, scale = m.groups()
    elif m := _SCALE_FIRST.fullmatch(text):
        scale, value = m.groups()
    else:
        return None
    v, limit = float(value.replace(",", ".")), int(scale)
    return (v, limit) if v <= limit <= 100 else None


_LOGO = re.compile(r"(.{3,96})\s+(?:logo|logosu)", re.I)
_RANK = re.compile(r"(?:rating|score|puan[ıi]?|değerlendirme)\s*:?\s+(.{3,32})", re.I)


_ADVERT = re.compile(
    r"\b(?:ads?|advert\w*|promo(?:tion\w*|ted)?|partner offers?|offers?|deals?|sponsor\w*|"
    r"other[ -]?news|related|satın al\w*|tanıtım\w*|teklif\w*|ilgili[ -]?haber\w*)\b", re.I,
)


def promotional_label(fields: dict[str, str]) -> bool:
    """Detect explicit ad signals, including those provided to assistive technology."""
    for key in ("class", "id", "aria-label"):
        if label := fields.get(key):
            if len(label) > 512:
                return True
            label = label.replace("_", " ")
            if _COMMERCE.search(label) or _ADVERT.search(label):
                return True
    return False


class RatingImages:
    """Match visible linked logos to earlier list entries. Never export text or link targets."""

    def __init__(self, start: int):
        self.start = start
        self.names: dict[str, int] = {}
        self.images: list[tuple[int, int]] = []
        self.link = False

    def remember(self, index: int, text: str) -> None:
        label, _, tail = text.partition(":")
        if index == self.start + len(self.names) and len(self.names) < 20 and _rating(tail.strip()):
            self.names[label.casefold()] = index

    def image(self, index: int, alt: str) -> None:
        if (self.link and len(self.names) >= 4 and len(self.images) <= len(self.names)
                and len(alt) <= 108 and (m := _LOGO.fullmatch(alt))):
            self.images.append((self.names.get(m[1].casefold(), -1), index))


def _card_scores(ds: list[Decision], start: int, end: int,
                 values: dict[str, tuple[float, int]], clean: Callable[[int], bool]) -> bool:
    """Require the entire ordered index to agree with independently labelled comparison cards."""
    title, lead = ds[start - 2:start]
    t, p = title.block, lead.block
    if (len(values) < 4 or len(set(values.values())) < 3 or not clean(start - 2) or not clean(start - 1)
            or title.action != "keep" or t.kind != "heading" or t.link_ratio or not t.article.outline
            or lead.action != "keep" or lead.reasons != ("prose",) or p.kind != "paragraph"
            or p.article.paragraph_parent != t.article.outline[0] or not 80 <= len(p.text) <= 1000
            or p.link_ratio > 0.3 or not p.text.endswith((":", "："))
            or any(_COMMERCE.search(s) or _ADVERT.search(s) for s in (t.text, p.text, *values))):
        return False
    stop = next((i for i in range(end, min(len(ds), end + len(values) * 24 + 1))
                 if ds[i].block.kind == "heading"), -1)
    width, extra = divmod(stop - end, len(values))
    if (extra or not 3 <= width <= 24 or not clean(stop) or ds[stop].action != "keep"
            or ds[stop].block.link_ratio or ds[stop].block.article.outline != t.article.outline):
        return False
    images = ds[stop].block.article.rating_images
    if len(images) != len(values):
        return False
    shape = []
    for row, expected in enumerate(values.values()):
        first = end + row * width
        label, image = images[row]
        if label != start + row or not first <= image < first + width:
            return False
        found = False
        for offset, d in enumerate(ds[first:first + width]):
            b = d.block
            m = b.article
            if (not m or (m.scope, m.main) != (t.article.scope, t.article.main) or m.widget or m.hint
                    or m.page_form or m.interactive or m.box or b.region != t.region
                    or b.kind not in {"paragraph", "list"} or len(b.text) > 240):
                return False
            score = _RANK.fullmatch(b.text)
            pattern = (b.kind, bool(b.link_ratio), b.link_ratio == 1, bool(score))
            if not row:
                shape.append(pattern)
            elif pattern != shape[offset]:
                return False
            if score:
                if (found or not 0 <= first + offset - image <= 6 or _rating(score[1]) != expected
                        or not clean(first + offset) or b.kind != "paragraph"):
                    return False
                found = True
        if not found:
            return False
    return True


def _scored_group(ds: list[Decision], start: int, blocked: set[int]) -> range:
    """Require independent support for every numerical label in its original order."""
    owner = ds[start].block.article
    if (not owner or not owner.label_list or not (owner.scope or owner.main) or start < 2
            or ds[start - 1].block.kind == "list"
            or ds[start].block.region not in {"main", "article"}):
        return range(0)

    def clean(i: int) -> bool:
        d = ds[i]
        b, m = d.block, d.block.article
        return bool(i not in blocked and m and (m.scope, m.main) == (owner.scope, owner.main)
                    and b.region == ds[start].block.region and not m.hint and not m.widget
                    and not m.box and not m.figure and not m.interactive and not m.publication and not m.paper
                    and not d.masks and not b.literal_spans and not b.notation and not b.math_images
                    and not d.review_spans and not mask(b.text)[1])

    def anchor(i: int) -> bool:
        d = ds[i]
        return (d.action == "keep" and d.reasons == ("prose",) and d.block.kind == "paragraph"
                and not d.block.link_ratio and 80 <= len(d.block.text) <= 4096 and clean(i))

    values = {}
    end = start
    while end < len(ds) and ds[end].block.kind == "list":
        d = ds[end]
        b = d.block
        if (len(values) >= 20 or not 0 < b.link_ratio < 0.92 or len(b.text) > 140
                or not b.article or b.article.label_list != owner.label_list
                or d.reasons not in {("structured",), ("linked_structure",), ("detached_from_body",), ("web_ui",)}
                or set(d.evidence) - {"link_heavy", "short", "no_terminal"} or not clean(end)
                or _COMMERCE.search(b.text)):
            return range(0)
        label, _, tail = b.text.partition(":")
        points = _rating(tail.strip())
        if (not points or not 3 <= len(label) <= 96 or not any(c.isalpha() for c in label)
                or label.casefold() in values or len("".join(label.split())) / len("".join(b.text.split())) != b.link_ratio):
            return range(0)
        values[label.casefold()] = points
        end += 1
    if len(values) < 3 or len(set(values.values())) < 2 or len({v[1] for v in values.values()}) != 1:
        return range(0)
    if _card_scores(ds, start, end, values, clean):
        return range(start, end)
    if not anchor(start - 1):
        return range(0)
    i = end
    pattern = None
    stop = min(len(ds), end + 512)
    for offset, name in enumerate(values):
        labels = []
        while i < stop:
            b = ds[i].block
            if b.kind == "heading":
                if b.text.casefold() == name:
                    break
                if (not offset or len(labels) >= 6 or b.link_ratio or not clean(i)
                        or not b.article.outline or len(b.text) > 80 or b.text.casefold() in values):
                    return range(0)
                labels.append((b.article.outline[1], b.text.casefold()))
            i += 1
        if offset:
            if pattern is not None and labels != pattern:
                return range(0)
            pattern = labels
        if (i >= stop or not clean(i) or ds[i].block.text.casefold() != name
                or ds[i].reasons not in {("structured",), ("linked_structure",), ("detached_from_body",)}):
            return range(0)
        for j in range(i + 1, min(i + 17, len(ds))):
            if ds[j].block.kind == "heading":
                return range(0)
            if anchor(j) and name in ds[j].block.text.casefold():
                i = j + 1
                break
        else:
            return range(0)
    # A detached section label must own the two retained paragraphs before the index.
    h = start - 3
    if h >= 0 and anchor(h + 1):
        title = ds[h]
        a, b = ds[h + 1].block.article, ds[h + 2].block.article
        m = title.block.article
        if (m and m.outline and a and b and a.paragraph_parent == b.paragraph_parent == m.outline[0]
                and title.block.kind == "heading" and title.reasons == ("detached_from_body",)
                and not title.block.link_ratio and len(title.block.text) <= 120 and clean(h)
                and not set(title.evidence) - {"short", "no_terminal"} and not _COMMERCE.search(title.block.text)):
            start = h
    return range(start, end)


def scored_indices(ds: list[Decision], blocked: set[int], starts: list[int]) -> Iterator[int]:
    """Restore only held rows within fully supported numerical comparisons."""
    for start in starts:
        for i in _scored_group(ds, start, blocked):
            if ds[i].action == "review":
                yield i


def _count(text: str) -> int:
    return int(text.replace(",", "").replace(".", ""))


def _consistent_rate(rate: str, total: str) -> bool:
    if len(rate) > 64 or len(total) > 120:
        return False
    value = _RATE.fullmatch(rate)
    base = _TOTAL.fullmatch(total)
    if not value or not base or bool(value[2]) == bool(value[5]):
        return False
    n, size = _count(value[1]), _count(base[1])
    decimals = value[4] or ""
    scale = 10 ** len(decimals)
    shown = int(value[3]) * scale + int(decimals or 0)
    # Compare in integer units of the last displayed digit, including rounded halves.
    return (0 <= n <= size and size > 0 and shown <= 100 * scale
            and 2 * abs(n * 100 * scale - shown * size) <= size)


def rate_comparisons(rows: list[Decision], blocked: set[int]) -> Iterator[int]:
    """Keep repeated comparison labels with distinct, independently checkable percentages."""
    groups: dict[tuple, list[int]] = {}
    # A section title and a comparison heading introduce two named groups.
    # Each group contains a count with its percentage and an explicit total.
    for k in range(3, len(rows) - 4):
        if "%" not in rows[k].block.text or rows[k].block.kind != "paragraph":
            continue
        i = k - 3
        page = rows[i:i + 8]
        if (page[0].action != "keep" or page[0].block.region not in {"article", "main"}
                or not _consistent_rate(page[3].block.text, page[4].block.text)
                or not _consistent_rate(page[6].block.text, page[7].block.text)):
            continue
        titles = (0, 1, 2, 5)
        if any(not _title(page[j], rate=True) for j in titles):
            continue
        if any(page[j].block.kind != "paragraph" for j in (3, 4, 6, 7)):
            continue
        mark = page[0].block.article
        if not mark or not (mark.scope or mark.main):
            continue
        for j, d in enumerate(page):
            b = d.block
            m = b.article
            if (i + j in blocked or not m or b.region != page[0].block.region
                    or (m.scope, m.main) != (mark.scope, mark.main)
                    or m.hint or m.widget or m.box or m.interactive or m.figure or m.publication
                    or m.page_form or b.link_ratio or not _plain(d, allow_detached=True, rate=True)
                    or len(b.text) > 120 or _COMMERCE.search(b.text)
                    or opening_prompt(b.text) or mask(b.text)[1]):
                break
        else:
            outlines = [page[j].block.article.outline for j in titles]
            if not all(outlines):
                continue
            topic, heading, a, b = outlines
            if (topic[0] != heading[0] or not topic[1] < heading[1] < a[1] == b[1]
                    or _title(page[2], rate=True) == _title(page[5], rate=True)):
                continue
            key = (mark.scope, mark.main, topic[1], heading[1], a[1],
                   *(page[j].block.text.casefold() for j in (1, 2, 4, 5, 7)))
            groups.setdefault(key, []).append(i)
    for group in groups.values():
        if (len(group) < 3 or len({_title(rows[i], rate=True) for i in group}) != len(group)
                or not any(all(rows[i + j].action == "keep" for j in (1, 2, 5)) for i in group)
                or any(len({rows[i + j].block.text for i in group}) < 2 for j in (3, 6))):
            continue
        for i in group:
            yield from (j for j in range(i + 1, i + 8) if rows[j].action != "keep")


def _title(d: Decision, *, rate: bool = False) -> str:
    text = d.block.text
    if (d.block.kind != "heading" or d.block.link_ratio or len(text) > 120
            or not _plain(d, rate=rate) or not any(ch.isalpha() for ch in text)):
        return ""
    return " ".join(_words(text))


@dataclass(slots=True)
class _Section:
    end: int
    title: str
    labels: dict[str, int]
    outline: tuple[int, int]


def _read(rows: list[Decision], start: int, secondary: dict[int, str]) -> _Section | None:
    d = rows[start]
    mark = d.block.article
    if not mark or not mark.outline or not mark.outline[1] or d.action != "keep" or start in secondary:
        return None
    parent, level = mark.outline
    title = _title(d)
    if not title:
        return None
    labels = {}
    j = start + 1
    count = 0
    while j < len(rows):
        item = rows[j]
        other = item.block.article
        if not other or not other.outline or other.outline[0] != parent:
            break
        if other.scope != mark.scope or other.main != mark.main or item.block.region != d.block.region:
            return None
        depth = other.outline[1]
        if depth and depth <= level:
            break
        if depth == level + 1:
            name = _title(item)
            if (not name or name == title or name in labels or j in secondary
                    or len(labels) >= 16 or (labels and not count)):
                return None
            labels[name] = j
            count = 0
        elif depth or not labels or item.block.kind != "paragraph" or count >= 4:
            return None
        else:
            count += 1
        j += 1
    if len(labels) >= 3 and count:
        return _Section(j, title, labels, mark.outline)
    return None


def _fields(group: _Section) -> Iterator[range]:
    starts = list(group.labels.values())
    for start, stop in zip(starts, starts[1:] + [group.end]):
        yield range(start, stop)


def _eligible(rows: list[Decision], field: range, secondary: dict[int, str]) -> bool:
    return all(i not in secondary and _plain(rows[i]) and rows[i].block.link_ratio < 0.35
               and len(rows[i].block.text) <= 1000 for i in field)


def _different(rows: list[Decision], old: range, new: range) -> bool:
    previous = {_words(rows[i].block.text) for i in old[1:]}
    # Extra prose after the last field can belong to the entire article.
    for i in new[1:len(old)]:
        d = rows[i]
        if d.action == "keep" and d.reasons in {("prose",), ("context",)}:
            words = _words(d.block.text)
            if len(words) >= 6 and words not in previous and sum(w.isalpha() for w in words) >= 3:
                return True
    return False


def _measurement(rows: list[Decision], field: range, blocked: dict[int, str],
                 stop: int, *, min_words: int = 8) -> tuple[tuple[str, ...], tuple[str, ...]] | None:
    """Read a bounded label, interval, observation and total. Never recover a trailing link."""
    if len(field) == 5:
        end = rows[field[-1]]
        if end.block.link_ratio < 0.52 or end.action == "keep":
            return None
        field = field[:-1]
    if (len(field) != 4 or field[-1] > stop or not _eligible(rows, field, blocked)
            or rows[field[0]].block.pair != ("measurement", field[0])
            or rows[field[1]].block.pair != ("measurement", field[0])):
        return None
    label, interval, detail, total = (rows[i].block for i in field)
    if (label.link_ratio or interval.link_ratio or total.link_ratio or detail.link_ratio >= 0.25
            or len(interval.text) > 80 or "no_terminal" not in rows[field[1]].evidence
            or not min_words <= len(_words(detail.text)) <= 64
            or not 3 <= len(_words(total.text)) <= 24):
        return None
    for b in (label, interval, detail, total):
        if (mask(b.text)[1] or opening_prompt(b.text) or not paper_text(b.text, heading=False)
                or any(c in b.text for c in "$€£₺@")):
            return None
    reading = tuple(re.findall(r"\d+", detail.text))
    summary = tuple(re.findall(r"\d+", total.text))
    if (not reading or not summary or not any(c.isalpha() for c in total.text)
            or sum(w.isalpha() for w in _words(detail.text)) < 3):
        return None
    return reading, summary


def _linked_observation(rows: list[Decision], field: range, blocked: dict[int, str]) -> bool:
    """Check the surrounding plain parts of one reviewed, linked observation."""
    label, interval, i, total = field
    detail = rows[i]
    b = detail.block
    pair = ("measurement", label)
    return (detail.action == "review" and detail.reasons == ("web_ui",) and b.link_ratio >= 0.52
            and not detail.masks and not detail.review_spans and i not in blocked
            and not b.literal_spans and not b.notation and not b.math_images
            and rows[label].block.pair == rows[interval].block.pair == pair
            and not any(rows[j].block.link_ratio for j in (label, interval, total))
            and _eligible(rows, field[:2], blocked) and _eligible(rows, field[3:], blocked))


def _compact_fields(rows: list[Decision], fields: tuple[range, ...], stop: int,
                    blocked: dict[int, str]) -> Iterator[int]:
    """Read shorter observations only after three full columns establish the series."""
    if (any(len(f) != 4 or f[-1] > stop or len(rows[f[2]].block.text) > 1000 for f in fields)
            or len({rows[f[1]].block.text for f in fields}) != 1
            or not any(6 <= len(_words(rows[f[2]].block.text)) < 8 for f in fields)):
        return
    accepted = set()
    readings, totals = set(), set()
    plain = {}
    linked = None
    for field in fields:
        blocks = [rows[i].block for i in field]
        if any(b.article and (b.article.interactive or b.article.widget or b.article.box) for b in blocks):
            return
        texts = tuple(b.text for b in blocks)
        if blocks[2].link_ratio:
            # A single linked observation may repeat a plain entry. Leave it
            # for review and do not count it towards the independent readings.
            if linked is not None or not _linked_observation(rows, field, blocked):
                return
            linked = texts
        else:
            pair = _measurement(rows, field, blocked, stop, min_words=6)
            if not pair:
                return
            readings.add(pair[0])
            totals.add(pair[1])
            plain[field] = texts
        for pos, i in enumerate(field):
            if rows[i].action == "keep" and not blocks[pos].link_ratio:
                accepted.add((pos, texts[pos]))
    if (len(plain) < 4 or len(readings) < 2 or len(totals) < 2
            or (linked is not None and linked not in plain.values())):
        return
    for field, texts in plain.items():
        if all(item in accepted for item in enumerate(texts)):
            yield from (i for i in field if rows[i].reasons == ("block_copy",))


def _records(rows: list[Decision], groups: list[_Section], stop: int,
             blocked: dict[int, str]) -> Iterator[int]:
    """Keep a repeated observation when each record has a different set of values."""
    if not 4 <= len(groups) <= 16 or len({g.title for g in groups}) != len(groups):
        return
    for group in groups:
        title = rows[next(iter(group.labels.values())) - 1].block.text
        if opening_prompt(title) or not paper_text(title, heading=True) or mask(title)[1]:
            return
    columns = []
    for fields in zip(*(_fields(g) for g in groups), strict=True):
        values = [_measurement(rows, f, blocked, stop) for f in fields]
        if (any(v is None for v in values)
                or len({v[0] for v in values if v}) < 2 or len({v[1] for v in values if v}) < 2
                or len({rows[f[1]].block.text for f in fields}) > 1):
            continue
        columns.append((fields, values))
    if len(columns) < 3:
        return
    # A different date or title on the same report does not justify another copy.
    signatures = set()
    for j in range(len(groups)):
        if not any(rows[fields[j][2]].action == "keep" for fields, _ in columns):
            return
        signatures.add(tuple(values[j] for _, values in columns))
    if len(signatures) != len(groups):
        return
    for fields in zip(*(_fields(g) for g in groups), strict=True):
        yield from _compact_fields(rows, fields, stop, blocked)
    # Only reuse text that independently passed all checks in the same series.
    accepted = {(rows[i].block.kind, rows[i].block.text)
                for fields, _ in columns for f in fields for i in f[:4] if rows[i].action == "keep"}
    for fields, _ in columns:
        for field in fields:
            if all((rows[i].block.kind, rows[i].block.text) in accepted for i in field[:4]):
                for i in field[:4]:
                    if rows[i].reasons == ("block_copy",):
                        yield i


def measured_records(rows: list[Decision], span: tuple[int, int],
                     blocked: dict[int, str]) -> Iterator[int]:
    """Compare adjacent records with the same field order and one common parent."""
    # Four titles and three complete four-block fields under each.
    if span[1] - span[0] + 1 < 52:
        return
    series = []
    for i in range(span[0], span[1] + 1):
        group = _read(rows, i, blocked)
        if not group:
            continue
        if series and (series[-1].end != i or series[-1].outline != group.outline
                       or tuple(series[-1].labels) != tuple(group.labels)):
            yield from _records(rows, series, span[1], blocked)
            series = []
        if len(series) <= 16:
            series.append(group)
        else:
            # Retain one excess member to disqualify the entire run.
            series[-1] = group
    yield from _records(rows, series, span[1], blocked)


def section_context(rows: list[Decision], span: tuple[int, int],
                    secondary: dict[int, str]) -> Iterator[tuple[int, str]]:
    """Only restore a duplicate beside different, independently retained text."""
    previous = None
    for start in range(span[0], span[1] + 1):
        item = _read(rows, start, secondary)
        if not item:
            continue
        prior, previous = previous, item
        if (not prior or prior.end != start or prior.outline != item.outline or prior.title == item.title
                or tuple(prior.labels) != tuple(item.labels)):
            continue
        for old, new in zip(_fields(prior), _fields(item)):
            if (new[-1] > span[1] or not _eligible(rows, old, secondary) or not _eligible(rows, new, secondary)
                    or not _different(rows, old, new)):
                continue
            label, value = rows[new[0]], rows[new[1]]
            if label.reasons == ("block_copy",):
                yield new[0], "section_label"
            if (value.reasons == ("block_copy",) and label.block.pair == ("measurement", new[0])
                    and label.block.pair == value.block.pair and len(new) > 2 and "no_terminal" in value.evidence
                    and not value.block.link_ratio and not rows[old[1]].block.link_ratio
                    and value.block.text == rows[old[1]].block.text and len(value.block.text) <= 80
                    and len(_WORDS.findall(value.block.text)) <= 8):
                yield new[1], "section_value"


_HIGHLIGHT_TITLES = frozenset({
    "highlights", "story highlights", "article highlights", "key points", "key takeaways",
    "öne çıkanlar", "önemli noktalar", "puntos clave", "points clés",
})


def _highlights_title(text: str) -> bool:
    title = text.rstrip(" :：")
    # Try Turkish casing only for the short heading. Statements must match exactly.
    return (title.casefold() in _HIGHLIGHT_TITLES
            or title.replace("I", "ı").replace("İ", "i").casefold() in _HIGHLIGHT_TITLES)


def highlights_container(classes: str) -> bool:
    names = ("highlights", "key-points", "key-takeaways")
    for name in classes.lower().replace("_", "-").split():
        if name in names or name.endswith(("-highlights", "-key-points", "-key-takeaways")):
            return True
    return False


def opening_highlights(ds: list[Decision], span: tuple[int, int], blocked: set[int]) -> range:
    """Verify a distinct summary just before the first two retained paragraphs."""
    first, last = span
    if first < 3 or first >= last or ds[first - 1].block.kind != "list":
        return range(0)
    for count in range(2, min(5, first - 1) + 1):
        label, bullet = ds[first - count - 1].block.article, ds[first - count].block.article
        if (label and bullet and ds[first - count - 1].block.kind == "heading"
                and (label.highlights == count + 1 or bullet.highlights == count)):
            start = first - count - 1
            break
    else:
        return range(0)

    title = ds[start].block
    mark = title.article
    if (not mark or not mark.main or mark.scope or title.region != "main" or title.kind != "heading"
            or not (_highlights_title(title.text) or title.text.casefold().rstrip(" :：") == "takeaways")):
        return range(0)

    # A summary can be in main while the story has its own nested article.
    lead = ds[first].block.article
    if not lead or not lead.scope or not lead.paragraph_parent:
        return range(0)
    paragraphs = []
    for i in (first, first + 1):
        d = ds[i]
        b, m = d.block, d.block.article
        if (i in blocked or not m or m.scope != lead.scope or b.region != "article"
                or m.paragraph_parent != lead.paragraph_parent or b.kind != "paragraph"
                or d.action != "keep" or d.reasons != ("prose",) or d.evidence or d.masks
                or b.link_ratio >= 0.25 or m.box or m.interactive or m.paper or len(b.text) > 2400
                or mask(b.text)[1] or opening_prompt(b.text) or not paper_text(b.text, heading=False)):
            return range(0)
        parts = _words(b.text)
        if not 18 <= len(parts) <= 300:
            return range(0)
        paragraphs.append(parts)
    if paragraphs[0] == paragraphs[1]:
        return range(0)

    words = set(paragraphs[0] + paragraphs[1])
    summaries = set()
    shared = set()
    for i in range(start, first):
        d = ds[i]
        b, m = d.block, d.block.article
        if (i in blocked or not m or m.main != mark.main or m.scope or b.region != "main"
                or d.reasons != ("detached_from_body",) or not _plain(d, allow_detached=True)
                or b.link_ratio or m.box or m.hint or m.widget or m.interactive or m.figure
                or m.publication or m.paper or m.component or len(b.text) > 640 or mask(b.text)[1]):
            return range(0)
        if i == start:
            continue
        parts = _words(b.text)
        if (b.kind != "list" or d.evidence or not 8 <= len(parts) <= 70 or parts in summaries
                or opening_prompt(b.text) or not paper_text(b.text, heading=False)):
            return range(0)
        summaries.add(parts)
        overlap = {x for x in parts if x in words and len(x) >= 5 and x.isalpha()}
        if len(overlap) < 2:
            return range(0)
        shared.update(overlap)
    if len(shared) < 5:
        return range(0)
    # Never recover a bullet that repeats a retained sentence of the story.
    statements = [" " + " ".join(parts) + " " for parts in summaries]
    for i in range(first, last + 1):
        if value := ds[i].kept_text:
            text = " " + " ".join(_words(value)) + " "
            if any(statement in text for statement in statements):
                return range(0)
    return range(start, first)


def highlight_copies(rows: list[Decision], start: int, span: tuple[int, int],
                     secondary: dict[int, str]) -> tuple[int, ...]:
    """Locate complete copies of a marked highlights box in contiguous body prose."""
    label = rows[start]
    origin = label.block
    mark = origin.article
    if (not mark or not 2 <= mark.highlights <= 6 or not (mark.scope or mark.main)
            or origin.region not in {"article", "main"} or origin.kind not in {"paragraph", "heading"}
            or mark.interactive or start in secondary or origin.link_ratio or origin.literal_spans or label.masks
            or (label.action != "keep" and label.reasons != ("detached_from_body",))
            or set(label.evidence) - {"short", "no_terminal"}
            or not _highlights_title(origin.text)):
        return ()
    after = start + mark.highlights
    if (after < span[0] or start > span[0] + 6 or after + mark.highlights + 1 > span[1]
            or any(rows[k].reasons == ("prose",) for k in range(span[0], start))):
        return ()

    def related(i: int, *, summary: bool = False) -> bool:
        b = rows[i].block
        m = b.article
        return bool(m and b.region == origin.region and (m.scope, m.main) == (mark.scope, mark.main)
                    and not (m.hint or m.component or m.widget or m.publication or m.figure
                             or m.highlights or m.interactive or m.paper)
                    and (not b.pair or (summary and b.pair == ("measurement", start)))
                    and i not in secondary and _plain(rows[i], allow_detached=summary))

    candidates = {}
    for i in range(start + 1, after):
        d = rows[i]
        b = d.block
        if (not related(i, summary=True) or d.action not in {"keep", "review"}
                or b.kind not in {"paragraph", "list"}
                or b.link_ratio or not 40 <= len(b.text) <= 640 or not b.text.endswith((".", "?", "!"))
                or len(_WORDS.findall(b.text)) < 7 or b.text in candidates):
            return ()
        # Only a retained paragraph can have caused an exact body duplicate.
        candidates[b.text] = b.kind == "paragraph" and d.action == "keep"

    # Require two substantial introductions and prose following the last copy.
    targets = []
    lead = set()
    for j in range(after, min(span[1] + 1, after + 64)):
        d = rows[j]
        b = d.block
        if not related(j) or b.kind != "paragraph" or b.link_ratio >= 0.35 or d.evidence:
            return ()
        if b.text in candidates:
            if len(lead) < 2 or b.link_ratio:
                return ()
            if candidates.pop(b.text):
                if d.reasons != ("block_copy",):
                    return ()
            elif d.action != "keep":
                return ()
            targets.append(j)
        elif d.action != "keep":
            return ()
        elif d.reasons == ("prose",) and len(b.text) >= 80:
            if not candidates:
                return tuple(targets)
            if len(lead) < 2:
                lead.add(b.text)
    return ()
