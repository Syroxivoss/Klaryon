"""Preserve numbered headings and values belonging to distinct comparisons."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
import re
from typing import TYPE_CHECKING

from .article import _LINK_PROMPT
from .contacts import mask
from .sentences import has_number_or_negation
from .types import Block
from .units import word_count

if TYPE_CHECKING:
    from .quality import Decision, _Observed


_NUMBER = re.compile(r"(?:#\s*)?([1-9]\d{0,2})[.)]\s+(.+)")
_FIELD = re.compile(r"([^\W\d_][\w /&’'-]{0,40})[:：]\s*\S.+")
_ALLOWED = {"no_terminal", "short"}
_LINKS = _ALLOWED | {"link_heavy"}
_CALL = re.compile(
    r"\b(?:buy|shop|coupon|sponsored|advertisement|read more|sign up|order now|save now|view deals?|"
    r"acheter|comprar|satın al|sepete ekle|hemen al|devamını oku)\b", re.I,
)


@dataclass(frozen=True, slots=True)
class _Profile:
    labels: tuple[int, ...]
    fields: range
    lists: tuple[range, ...]


@dataclass(frozen=True, slots=True)
class _Entry:
    title: int
    number: int
    name: str
    lead: int
    layout: str
    area: tuple[str, int, int]
    fields: tuple[str, ...] = ()
    profile: _Profile | None = None


def numbered_title(text: str) -> bool:
    return _NUMBER.fullmatch(text) is not None


def mark_numbered_row(blocks: list[Block], first: int) -> None:
    """Keep a heading and the following table text in the same closed row."""
    size = len(blocks) - first
    if 3 <= size <= 5:
        b = blocks[first]
        m = b.article
        if (m and not m.box and b.kind == "heading" and numbered_title(b.text)
                and all(x.kind == "table" for x in blocks[first + 1:])):
            blocks[first] = replace(b, article=replace(m, box=("numbered_row", size)))


def _area(row: _Observed) -> tuple[str, int, int]:
    b = row.block
    m = b.article
    return b.region, m.scope if m else 0, m.main if m else 0


def _plain(row: _Observed) -> bool:
    b = row.block
    m = b.article
    return bool(m and not (m.hint or m.publication or m.figure or m.interactive or m.widget
                           or (m.box and m.box[0] != "numbered_row") or m.page_form or row.masks
                           or b.literal_spans or b.notation or b.math_images)
                and len(b.text) <= 1800 and not mask(b.text)[1])


def _safe_label(row: _Observed) -> bool:
    b = row.block
    return (len(b.text) <= 160 and not set(row.flags) - _ALLOWED and not b.link_ratio and _plain(row)
            and not _LINK_PROMPT.search(b.text) and not _CALL.search(b.text))


_KEY = re.compile(r"([^\W\d_][\w /&’'()-]{0,40})[:：]\s*(\S.*)")
_PROMPT = re.compile(
    r"^(?:subscribe|newsletter|join|register|download|follow|click|shop|try|start|order|book|learn more|"
    r"abone ol|bülten|reklam|sponsorlu|kaydol|hemen|ücretsiz dene|takip et|incele|indir|başla)\b", re.I,
)


def _profile(rows: list[_Observed], ds: list[Decision], i: int, number: re.Match[str],
             span: tuple[int, int], blocked: set[int]) -> _Entry | None:
    """Recognize a field list, explanation and paired lists below one numbered title."""
    start = rows[i].block.article
    if not start or not start.outline or i < span[0] - 1 or i + 7 > span[1]:
        return None
    parent, level = start.outline
    area = _area(rows[i])
    stop = min(len(rows), i + 48)

    def label(j: int, side: bool = False) -> bool:
        if j >= stop:
            return False
        b = rows[j].block
        m = b.article
        if not m:
            return False
        if side:
            if b.kind != "paragraph" or not m.comparison or m.comparison[0] != parent:
                return False
        elif b.kind != "heading" or m.outline != (parent, level + 1):
            return False
        return bool(not b.link_ratio and 1 <= rows[j].words <= 7 and len(b.text) <= 72
                    and all(c.isalpha() or c in " &'’-:：" for c in b.text)
                    and not _PROMPT.search(b.text) and not _CALL.search(b.text)
                    and not has_number_or_negation(b.text))

    j = i + 1
    while j <= i + 3 and rows[j].block.kind == "paragraph" and len(rows[j].block.text) <= 150:
        j += 1
    if not label(j):
        return None
    labels = [j]
    j += 1
    keys = []
    while j < stop and rows[j].block.kind == "list":
        b = rows[j].block
        key = _KEY.fullmatch(b.text)
        if (not key or b.link_ratio or len(b.text) > 220 or _CALL.match(b.text) or _PROMPT.match(b.text)
                or _CALL.match(key[2]) or _PROMPT.match(key[2])
                or (_CALL.search(b.text) and ds[j].action != "keep")):
            return None
        keys.append(key[1].strip().casefold())
        j += 1
    if not 3 <= len(keys) <= 10 or len(set(keys)) != len(keys) or not label(j):
        return None
    fields = range(labels[0] + 1, j)
    labels.append(j)
    j += 1
    lead = j
    while j < stop and rows[j].block.kind == "paragraph":
        b = rows[j].block
        if (not b.article or b.article.outline != (parent, 0) or b.link_ratio >= 0.25
                or ds[j].reasons != ("prose",) or ds[j].action != "keep" or not rows[j].dense):
            return None
        j += 1
    if j - lead < 2 or j > span[1] + 1 or not label(j):
        return None
    name = number[2].casefold()
    if rows[i].block.link_ratio and (len(name) < 3 or not any(
            name in rows[k].block.text.casefold() for k in range(lead, j))):
        return None
    labels.append(j)
    j += 1
    lists = []
    for _ in range(2):
        if not label(j, side=True):
            return None
        labels.append(j)
        j += 1
        first = j
        while j < stop and rows[j].block.kind == "list":
            b = rows[j].block
            if (b.link_ratio or len(b.text) > 240 or _CALL.match(b.text)
                    or (ds[j].action != "keep" and (_CALL.search(b.text) or _PROMPT.match(b.text)))):
                return None
            j += 1
        if not 1 <= j - first <= 12 or (j < len(rows) and rows[j].block.kind == "list"):
            return None
        section = range(first, j)
        if len({rows[k].block.text for k in section}) < len(section):
            return None
        lists.append(section)
    if (len({rows[k].block.text.casefold() for k in labels}) != len(labels)
            or any(k in blocked or _area(rows[k]) != area or not _plain(rows[k]) for k in range(i + 1, j))
            or any(ds[k].action != "keep" and ds[k].reasons != ("block_copy",)
                   and not (k > span[1] and k > labels[2] and ds[k].reasons == ("detached_from_body",)
                            and not set(rows[k].flags) - _ALLOWED)
                   for k in range(labels[0], j))):
        return None
    info = _Profile(tuple(labels), fields, tuple(lists))
    return _Entry(i, int(number[1]), name, lead, "profile", area, tuple(keys), info)


def _profiles(group: list[_Entry], rows: list[_Observed], ds: list[Decision]) -> set[int]:
    """Never duplicate a whole card. Only repeat supported structure and varying values."""
    profiles = [e.profile for e in group if e.profile]
    if (len(profiles) != len(group) or len({e.name for e in group}) != len(group)
            or len({tuple(rows[j].block.text for j in p.labels) for p in profiles}) != 1
            or len({tuple(rows[j].block.text for j in p.fields) for p in profiles}) < 3
            or not all(ds[j].action == "keep" for j in profiles[0].labels)):
        return set()
    if sum(len({rows[j].block.text for j in positions}) > 1
           for positions in zip(*(p.fields for p in profiles), strict=True)) < 2:
        return set()
    result = {j for p in profiles for j in p.labels if ds[j].action != "keep"}
    for side in range(2):
        if len({tuple(rows[j].block.text for j in p.lists[side]) for p in profiles}) < 3:
            return set()
        accepted = {rows[j].block.text for p in profiles for j in p.lists[side] if ds[j].action == "keep"}
        for p in profiles:
            for j in p.lists[side]:
                if (ds[j].reasons == ("detached_from_body",)
                        or (ds[j].reasons == ("block_copy",) and rows[j].block.text in accepted)):
                    result.add(j)
    for positions in zip(*(p.fields for p in profiles), strict=True):
        kept = {rows[j].block.text for j in positions if ds[j].action == "keep"}
        if len(kept) > 1:
            result.update(j for j in positions if ds[j].reasons == ("block_copy",) and rows[j].block.text in kept)
    return result


def _entry(i: int, rows: list[_Observed], decisions: list[Decision], blocked: set[int],
           span: tuple[int, int] | None) -> _Entry | None:
    row = rows[i]
    b = row.block
    if (b.kind != "heading" or b.region not in {"article", "main", "body"} or i in blocked
            or not 2 <= row.words <= 20 or len(b.text) > 160 or not (number := _NUMBER.fullmatch(b.text))
            or set(row.flags) - _LINKS or not _plain(row)
            or _LINK_PROMPT.search(b.text) or _CALL.search(b.text)
            or not any(c.isalpha() for c in number[2]) or i + 1 >= len(rows)):
        return None
    d = decisions[i]
    if d.action != "keep" and (d.reasons[0] not in {"linked_structure", "link_collection", "web_ui"}
                               or b.link_ratio < 0.52 or not b.article or not b.article.section_link):
        return None

    area = _area(row)
    start = i + 1
    j = start
    fields = []
    m = b.article
    if rows[j].block.kind == "table":
        layout = "table"
        if (not m or not m.box or m.box[0] != "numbered_row" or j + 1 >= len(rows)
                or not _safe_label(rows[j]) or rows[j + 1].block.kind != "table"):
            return None
        j += 1
    elif span and m and m.outline and (m.main or m.scope):
        if rows[j].block.kind in {"paragraph", "heading"} and (profile := _profile(
                rows, decisions, i, number, span, blocked)):
            return profile
        layout = "direct"
        if rows[j].block.kind == "list":
            layout = "fields"
            while j < len(rows) and rows[j].block.kind == "list":
                field = _FIELD.fullmatch(rows[j].block.text)
                if len(fields) == 10 or not field or not _safe_label(rows[j]):
                    return None
                fields.append(field[1].casefold())
                j += 1
            if len(fields) < 3 or len(set(fields)) != len(fields):
                return None
            # Links to other sites remain excluded. Only the later paragraphs can support these facts.
            for _ in range(2):
                if (j < len(rows) and rows[j].block.kind == "paragraph" and rows[j].block.link_ratio == 1
                        and decisions[j].action == "drop" and len(rows[j].block.text) <= 64):
                    j += 1
                else:
                    break
        if j == len(rows) or rows[j].block.kind != "paragraph":
            return None
    else:
        return None
    inside = (span and span[0] <= j <= span[1]) or (
        layout == "table" and (span is None or "article_across_tables" in decisions[j].evidence)
    )
    if (not inside or decisions[j].action != "keep"
            or any(t in blocked or _area(rows[t]) != area for t in range(start, j + 1))):
        return None
    lead = rows[j]
    if (lead.flags or lead.words < 16 or len(lead.block.text) < 110 or lead.block.link_ratio >= 0.25
            or not _plain(lead) or (layout != "table" and not lead.dense)):
        return None
    return _Entry(i, int(number[1]), number[2].casefold(), j, layout, area, tuple(fields))


def _lists(group: list[_Entry], rows: list[_Observed], decisions: list[Decision],
           blocked: set[int], stop: int) -> list[tuple[int, ...]]:
    """Match a label only when it introduces distinct lists in several entries."""
    labels: dict[str, list[tuple[int, ...]]] = defaultdict(list)
    for k, item in enumerate(group):
        end = group[k + 1].title if k + 1 < len(group) else stop
        limit = min(end, item.lead + 48)
        i = item.lead + 1
        while i + 1 < limit:
            row = rows[i]
            b = row.block
            if _area(row) != item.area or b.kind == "heading":
                break
            if (i not in blocked and b.kind == "paragraph" and b.text.endswith((":", "："))
                    and 1 <= row.words <= 6 and not has_number_or_negation(b.text)
                    and _safe_label(row) and rows[i + 1].block.kind == "list"):
                j = i + 1
                while j < limit and rows[j].block.kind == "list":
                    j += 1
                if (2 <= j - i <= 15 and (j >= end or rows[j].block.kind != "list")
                        and all(x not in blocked and _area(rows[x]) == item.area and _safe_label(rows[x])
                                for x in range(i + 1, j))
                        and len({rows[x].block.text for x in range(i + 1, j)}) == j - i - 1):
                    labels[b.text.casefold()].append((k, i, j))
                i = j
            else:
                i += 1
    eligible = []
    for copies in labels.values():
        if len(copies) < 3 or len({k for k, _, _ in copies}) != len(copies):
            continue
        values = {tuple(rows[x].block.text for x in range(i + 1, j)) for _, i, j in copies}
        if len(values) >= 3 and any(decisions[i].action == "keep" for _, i, _ in copies):
            eligible.extend(tuple(range(i, j)) for _, i, j in copies)
    return eligible


def _confirmed(group: list[_Entry], rows: list[_Observed]) -> bool:
    if (len(group) < 3 or group[0].number != 1
            or len({x.name for x in group}) < max(3, len(group) * 0.8)
            or len({rows[x.lead].block.text for x in group}) != len(group)):
        return False
    # Rotating just the title in an otherwise identical directory entry is weak evidence.
    content = {rows[x.lead].block.text.casefold().replace(x.name, "").strip() for x in group}
    if len(content) < max(3, len(group) * 0.8):
        return False
    first = group[0]
    targets = [m.section_link[2] for x in group if (m := rows[x.title].block.article) and m.section_link]
    if len(targets) != len(set(targets)):
        return False
    if first.profile:
        levels = {m.outline[1] for x in group if (m := rows[x.title].block.article) and m.outline}
        return len(levels) == 1 and all(x.fields == first.fields for x in group)
    if first.layout == "table":
        return all(len(rows[x.lead].block.text) >= 200 for x in group)
    if first.layout == "fields":
        levels = {m.outline[1] for x in group if (m := rows[x.title].block.article) and m.outline}
        if len(levels) != 1:
            return False
        fields = {tuple(rows[x.title + j + 1].block.text for j in range(len(x.fields))) for x in group}
        return len(fields) == len(group)
    outlines = {rows[x.title].block.article.outline for x in group}
    return len(outlines) == 1 and sum(
        x.name in rows[x.lead].block.text.casefold() or not rows[x.title].block.link_ratio for x in group
    ) >= 2


def _compatible(first: _Entry, part: _Entry) -> bool:
    if (part.area, part.layout) != (first.area, first.layout) or len(first.fields) != len(part.fields):
        return False
    # A writer may vary one label in an otherwise consistent set of attributes.
    if first.fields != part.fields:
        return len(first.fields) >= 4 and sum(x != y for x, y in zip(first.fields, part.fields)) == 1
    return True


_ACTION_NAME = re.compile(
    r"(?:(?:try|shop|buy|order|get|visit) (.+?)|(.+?)(?:[’']\w{1,4})? "
    r"(?:dene(?:yin)?|incele(?:yin)?|satın al(?:ın)?))[!.]?", re.I,
)
_MORE = re.compile(
    r"\b(?:learn more|read (?:our|the|more)|see (?:more|our)|find out more|"
    r"daha fazla bilgi|ayrıntılar için|incelememizi oku\w*|detaylar için)\b", re.I,
)


_AMOUNT = re.compile(
    r"(?<![\d.,])(?:([$€£₺])\s*([0-9]{1,7}(?:[.,][0-9]{1,2})?)(?![\d.,])|"
    r"([0-9]{1,7}(?:[.,][0-9]{1,2})?)\s*(TL|₺|€|£|USD|EUR|GBP)(?!\w))", re.I,
)
_PRICE = re.compile(r"(?:starting (?:at|from)|from|başlangıç (?:fiyatı|ücreti):?)\s+(.+)", re.I)
_COST = re.compile(r"(?:cost|price|monthly (?:cost|fee)|starting price|fee|fiyat|ücret|maliyet)[:：]", re.I)
_DEAL = re.compile(
    r"(?:(?:active|current|special) (?:deal|offer)|discount|güncel fırsat|özel teklif|kampanya)[:!]?", re.I,
)
_DISCOUNT = re.compile(
    r"(?:(?:get|save|claim|take) (?:[$€£₺] ?[0-9]{1,5}|[0-9]{1,2}%)\s+(?:off|on)\b|"
    r"(?:ilk \w+ )?% ?[0-9]{1,2}\s+indirim\b)", re.I,
)
_CLAIM = re.compile(
    r"\b(?:we (?:tested|found|measured)|in our tests?|according to|reported|"
    r"gözlemledik|bulduk|ölçtük|araştırma\w*|verilere göre)\b", re.I,
)
_VOUCHER = re.compile(r"(?:(?:use |enter )?(?:coupon|promo|discount) code|(?:kupon|indirim) kodu)\b", re.I)


def _money(m: re.Match[str]) -> tuple[str, int]:
    currency = (m[1] or m[4]).upper()
    unit = {"TL": "₺", "EUR": "€", "GBP": "£"}.get(currency, currency)
    amount, _, fraction = (m[2] or m[3]).replace(",", ".").partition(".")
    return unit, int(amount) * 100 + int(fraction.ljust(2, "0"))


def _offers(ds: list[Decision], fields: range, start: int, action: int) -> set[int]:
    """Keep the advertised price unless the same amount and currency survived in a cost field."""
    if not 1 <= action - start <= 4 or not (price := _PRICE.fullmatch(ds[start].block.text)):
        return set()
    amount = _AMOUNT.fullmatch(price[1])
    if not amount or any(ds[i].block.link_ratio for i in range(start, action)):
        return set()
    found = set()
    value = _money(amount)
    if ds[start].action == "keep" and any(
            ds[i].action == "keep" and _COST.match(ds[i].block.text)
            and any(_money(v) == value for v in _AMOUNT.finditer(ds[i].block.text)) for i in fields):
        found.add(start)
    if (action - start >= 3 and _DEAL.fullmatch(ds[start + 1].block.text)
            and _DISCOUNT.match(ds[start + 2].block.text)
            and (action - start == 3 or _VOUCHER.match(ds[start + 3].block.text))
            and not any(_CLAIM.search(ds[j].block.text)
                        or has_number_or_negation(re.sub(r"\d", "", ds[j].block.text))
                        for j in range(start + 1, action))):
        found.update(j for j in range(start + 1, action) if ds[j].action == "keep")
    return found


_IMAGE_SOURCE = re.compile(
    r"(?:(?:image|photo|picture)(?:s)? (?:from|via|by|provided by)|"
    r"(?:image|photo|picture) (?:credit|source):|(?:görsel|fotoğraf)(?: kaynağı)?:)"
    r" [\w’'& -]{3,96}[.]?", re.I,
)
_EDITION = re.compile(r"\b(?:19|20)[0-9]{2} (?=(?:review|report|incelemesi|raporu)\.?\Z)", re.I)
_SOURCE_END = re.compile(
    r"\b(?:review|collection|archive|report|incelemesi|raporu|arşivi|koleksiyonu)\.?\Z", re.I,
)


def _credit(d: Decision) -> bool:
    b = d.block
    return bool(b.kind == "paragraph" and 0.25 <= b.link_ratio <= 0.85 and 3 <= word_count(b.text) <= 9
                and _IMAGE_SOURCE.fullmatch(b.text)
                and (_SOURCE_END.search(b.text) or re.match(r"(?:photo|image) provided by\b", b.text, re.I))
                and not has_number_or_negation(_EDITION.sub("", b.text)))


def _profile_reviews(group: list[_Entry], rows: list[_Observed], ds: list[Decision],
                     blocked: set[int], end: int) -> dict[int, str]:
    """A repeated linked prompt needs a matching named action under each comparison."""
    groups = defaultdict(list)
    for k, item in enumerate(group):
        if not item.profile:
            continue
        start = item.profile.lists[-1].stop
        stop = group[k + 1].title if k + 1 < len(group) else end
        for j in range(start, min(start + 6, stop - 1)):
            button = rows[j].block
            if button.kind != "paragraph" or len(button.text) > 160:
                break
            if not button.link_ratio:
                continue
            link = rows[j + 1].block
            label = _ACTION_NAME.fullmatch(button.text)
            if (button.link_ratio != 1 or not label or (label[1] or label[2]).casefold() != item.name
                    or ds[j].action == "keep" or ds[j + 1].action != "keep" or link.kind != "paragraph"
                    or not 0.15 <= link.link_ratio < 0.8 or len(link.text) > 160
                    or not _MORE.search(link.text) or _CLAIM.search(link.text) or item.name not in link.text.casefold()
                    or has_number_or_negation(link.text) or link.text.startswith(('"', '“', '«', '‘', '„'))
                    or any(p in blocked or _area(rows[p]) != item.area or not _plain(rows[p])
                           for p in range(start, j + 2))):
                break
            pattern = link.text.casefold().replace(item.name, "{}")
            groups[pattern].append((item, start, j))
            break
    reviews = {}
    for boxes in groups.values():
        if len(boxes) < 3:
            continue
        credits = []
        for item, start, action in boxes:
            reviews[action + 1] = "article_promotion"
            if item.profile:
                for j in _offers(ds, item.profile.fields, start, action):
                    reviews[j] = "article_promotion"
                j = item.profile.labels[0] - 1
                if j > item.title and _credit(ds[j]):
                    credits.append(j)
        if len(credits) >= 3:
            reviews.update(dict.fromkeys((j for j in credits if ds[j].action == "keep"), "article_caption"))
    return reviews


def _opening_series(rows: list[_Observed], ds: list[Decision], span: tuple[int, int],
                    blocked: set[int]) -> int | None:
    """A dropped image source can leave the first long numbered heading outside the body."""
    start = span[0] - 2
    if start < 0 or ds[start].reasons != ("detached_from_body",) or rows[start].block.kind != "heading":
        return None
    area = _area(rows[start])
    mark = rows[start].block.article
    if area[0] not in {"article", "main"} or not mark or not mark.outline or not (mark.scope or mark.main):
        return None
    headings, leads = set(), set()
    i = start
    for number in (1, 2, 3):
        if i + 2 > span[1] or any(j in blocked or _area(rows[j]) != area or not _plain(rows[j])
                                  or ds[j].review_spans for j in range(i, i + 3)):
            return None
        title, source, lead = rows[i:i + 3]
        b = title.block
        m = b.article
        label = _NUMBER.fullmatch(b.text)
        if (not label or int(label[1]) != number or not m or not m.outline or m.outline[1] != mark.outline[1]
                or (number > 1 and ds[i].reasons != ("structured",))
                or title.words < 16 or b.link_ratio >= 0.25 or set(title.flags) - _ALLOWED
                or _LINK_PROMPT.search(b.text) or _PROMPT.match(label[2]) or _CALL.match(label[2])):
            return None
        if (source.block.kind != "paragraph" or not 0.52 <= source.block.link_ratio <= 1
                or len(source.block.text) > 96 or set(source.flags) - _LINKS
                or ds[i + 1].action != "drop" or ds[i + 1].reasons[0] not in {"link_collection", "web_ui"}
                or ds[i + 2].reasons != ("prose",) or set(lead.flags) - _ALLOWED
                or not lead.dense or lead.words < 16 or lead.block.link_ratio >= 0.25):
            return None
        headings.add(label[2].casefold())
        leads.add(lead.block.text.casefold())
        if number < 3:
            for j in range(i + 3, min(i + 10, span[1] + 1)):
                if rows[j].block.kind == "heading":
                    i = j
                    break
                if j in blocked or _area(rows[j]) != area or rows[j].block.kind != "paragraph":
                    return None
            else:
                return None
    return start if len(headings) == len(leads) == 3 else None


_CHAPTER = re.compile(r"([^\W\d_]+(?: [^\W\d_]+)?) ([1-9]\d?)[:：]\s+(\S.+)")


def _chapter_titles(rows: list[_Observed], ds: list[Decision], span: tuple[int, int],
                    headings: list[int], blocked: set[int]) -> set[int]:
    """Recognize a repeated top-level heading pattern supported by independent paragraphs."""
    restored = set()
    series: list[int] = []
    labels: set[str] = set()
    shared = None

    def finish() -> None:
        if len(series) >= 3 and len(labels) == len(series):
            restored.update(series)
        series.clear()
        labels.clear()

    for pos, i in enumerate(headings):
        row = rows[i]
        b = row.block
        m = b.article
        if (ds[i].reasons != ("article_title",) or not m or m.hint != "article_title"
                or b.region != "article" or not m.scope or b.link_ratio or b.literal_spans
                or m.interactive or m.page_form or m.widget or m.publication or m.figure or m.box
                or b.math_images or b.notation or row.masks or set(row.flags) - _ALLOWED
                or len(b.text) > 128 or not (part := _CHAPTER.fullmatch(b.text))
                or word_count(part[3]) < 2 or _LINK_PROMPT.search(b.text) or _CALL.search(b.text)
                or mask(b.text)[1]):
            finish()
            continue
        end = headings[pos + 1] if pos + 1 < len(headings) else span[1] + 1
        area = _area(row)
        anchor = None
        for j in range(i + 1, min(i + 6, end)):
            r = rows[j]
            if (j in blocked or ds[j].action != "keep" or r.block.kind != "paragraph"
                    or _area(r) != area or not _plain(r) or r.block.link_ratio >= 0.25
                    or _CALL.search(r.block.text)):
                break
            if r.dense and not r.flags and r.block.article:
                anchor = r.block.article.paragraph_parent
                break
        if not anchor:
            finish()
            continue
        key = area, anchor, part[1].casefold()
        number = int(part[2])
        if number == 1:
            finish()
            shared = key
        if number == len(series) + 1 and shared == key:
            series.append(i)
            labels.add(part[3].casefold())
        else:
            finish()
    finish()
    return restored


def numbered_sections(rows: list[_Observed], decisions: list[Decision],
                      span: tuple[int, int] | None, blocked: set[int]) -> tuple[dict[int, str], dict[int, str]]:
    """Recognize a consecutive series only after its descriptions survived ordinary selection."""
    found: dict[int, str] = {}
    reviews: dict[int, str] = {}
    group: list[_Entry] = []
    headings: list[int] = []
    if span and (opening := _opening_series(rows, decisions, span, blocked)) is not None:
        found[opening] = "numbered_heading"

    def accept(end: int) -> None:
        if not _confirmed(group, rows):
            return
        if span is None:
            # Link-heavy rows can leave two isolated anchors with no main span.
            last = rows[group[-1].title].block.article
            if group[0].layout != "table" or not last or not last.box:
                return
            left, right = group[0].title - 1, group[-1].title + last.box[1]
            if (left < 0 or right >= len(rows) or rows[left].block.text == rows[right].block.text
                    or any(not rows[j].dense or rows[j].flags or decisions[j].action != "keep"
                           or rows[j].block.kind != "paragraph" or _area(rows[j]) != group[0].area
                           or j in blocked or not _plain(rows[j]) for j in (left, right))):
                return
        if group[0].profile:
            positions = _profiles(group, rows, decisions)
            if positions:
                found.update(dict.fromkeys(positions, "section_value"))
                reviews.update(_profile_reviews(group, rows, decisions, blocked, end))
                for part in group:
                    if decisions[part.title].action != "keep":
                        found[part.title] = "numbered_heading"
            return
        names = Counter(x.name for x in group)
        for item in group:
            if names[item.name] != 1:
                continue
            title = item.title
            if decisions[title].action != "keep":
                found[title] = "numbered_heading"
            for j in range(title + 1, title + len(item.fields) + 1):
                if decisions[j].reasons in {("block_copy",), ("detached_from_body",)}:
                    found[j] = "section_value"
            if item.layout == "table" and decisions[title + 1].reasons == ("block_copy",):
                found[title + 1] = "section_value"
        for positions in _lists(group, rows, decisions, blocked, end):
            for j in positions:
                if decisions[j].reasons == ("block_copy",):
                    found[j] = "section_value"

    for i, row in enumerate(rows):
        if row.block.kind != "heading":
            continue
        if span and span[0] < i < span[1]:
            headings.append(i)
        if group and (profile := group[-1].profile) and i < profile.lists[-1].stop:
            continue
        part = _entry(i, rows, decisions, blocked, span)
        if group and (not part or part.number != group[-1].number + 1 or i - group[-1].lead > 48
                      or not _compatible(group[0], part)):
            accept(i)
            group.clear()
        if part and (group or part.number == 1):
            group.append(part)
    accept(span[1] + 1 if span else len(rows))
    if span and len(headings) >= 3:
        for i in _chapter_titles(rows, decisions, span, headings, blocked):
            found[i] = "numbered_heading"
    return found, reviews
