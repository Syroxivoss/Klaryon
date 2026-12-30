"""Distinguish opening prose from repeated headlines and conflicting calendar summaries."""

from __future__ import annotations

from datetime import date
import re
from typing import TYPE_CHECKING

from .contacts import mask
from .sentences import has_number_or_negation

if TYPE_CHECKING:
    from .quality import Decision, _Observed


# Month words in a calendar can conflict with an older copy of its summary.
# Keep abbreviations for dated entries only. In particular, "may" is also a verb.
_MONTHS = (
    ("january", "ocak", "enero", "janvier"), ("february", "şubat", "febrero", "février"),
    ("march", "mart", "marzo", "mars"), ("april", "nisan", "abril", "avril"),
    ("may", "mayıs", "mayo", "mai"), ("june", "haziran", "junio", "juin"),
    ("july", "temmuz", "julio", "juillet"), ("august", "ağustos", "agosto", "août"),
    ("september", "eylül", "septiembre", "septembre"), ("october", "ekim", "octubre", "octobre"),
    ("november", "kasım", "noviembre", "novembre"), ("december", "aralık", "diciembre", "décembre"),
)
_MONTH = {name: i for i, names in enumerate(_MONTHS, 1) for name in names}
_SHORT_MONTH = {names[0][:3]: i for i, names in enumerate(_MONTHS, 1)}
_SHORT_MONTH["sept"] = 9
_MONTH_WORD = re.compile(r"\b[^\W\d_]{3,12}\b")
_MONTH_NAME = "|".join(_MONTH | _SHORT_MONTH)
_DAY = r"(?:0?[1-9]|[12]\d|3[01])"
_EVENT = re.compile(
    rf"\b(?:({_MONTH_NAME})\.? ({_DAY})|({_DAY}) (?:de )?({_MONTH_NAME}))\b", re.I,
)


def _months(text: str) -> set[int]:
    return {_MONTH[w] for term in _MONTH_WORD.findall(text)
            if (w := term.casefold().replace("i\u0307", "i")) in _MONTH}


def calendar_date(name: str, day: int, year: int, *, short: bool = False) -> date | None:
    """Validate a written month and day without guessing the numeric date order."""
    key = name.casefold().replace("i\u0307", "i")
    month = _MONTH.get(key) or (_SHORT_MONTH.get(key) if short else None)
    if not month:
        return None
    try:
        return date(year, month, day)
    except ValueError:
        return None


def calendar_day(name: str, day: int, year: int, *, short: bool = False) -> bool:
    return calendar_date(name, day, year, short=short) is not None


def _events(text: str) -> set[tuple[int, int]]:
    events = set()
    for hit in _EVENT.finditer(text):
        name = (hit[1] or hit[4]).casefold().replace("i\u0307", "i")
        month = _MONTH.get(name) or _SHORT_MONTH.get(name)
        if month:
            day = int(hit[2] or hit[3])
            try:
                date(2000, month, day)  # Allow a possible leap day.
            except ValueError:
                continue
            events.add((month, day))
    return events


_PERIOD = re.compile(
    r"\b(?:(?:month of|mes de|mois de) ([^\W\d_]+)|([^\W\d_]+) ayında)\.?\Z", re.I,
)
_NEGATION = re.compile(r"\b(?:değil|yok|olmayan|jamais|pas|aucun|nunca|sin)\b", re.I)


def _calendar_copy(rows: list[_Observed], ds: list[Decision], first: int, title: int) -> bool:
    """Require an exact copy, a competing month, a dateline and three dated entries."""
    if first - title < 3:
        return False
    copy = ds[title + 1]
    lead = ds[first]
    text = lead.block.text
    if (not lead.block.article or not lead.block.article.scope
            or copy.reasons not in {("article_header",), ("detached_from_body",)}
            or not copy.block.article or copy.block.article.hint != "article_header"
            or copy.block.article.standfirst is None
            or copy.block.text != text or copy.block.link_ratio or copy.block.kind != "paragraph"
            or lead.reasons not in {("prose",), ("context",)} or rows[first].flags
            or lead.block.kind != "paragraph" or lead.block.link_ratio
            or not 9 <= rows[first].words <= 45 or not 54 <= len(text) <= 340
            or has_number_or_negation(text) or _NEGATION.search(text) or mask(text)[1]):
        return False
    period = _PERIOD.search(text)
    if not period or not _months(period[1] or period[2]):
        return False
    headline = _months(ds[title].block.text)
    stated = _months(text)
    if len(headline) != 1 or len(stated) != 1 or headline == stated:
        return False
    month, = headline
    published = False
    for k in range(title + 2, first):
        d, b = ds[k], ds[k].block
        if (not b.article or b.article.hint not in {"article_metadata", "article_header"}
                or d.kept_text or len(b.text) > 160):
            return False
        if not b.link_ratio and re.search(r"\b(?:19|20)\d\d\b", b.text):
            events = _events(b.text)
            if events and (len(events) > 1 or next(iter(events))[0] != month):
                return False
            if events:
                published = True
    if not published:
        return False
    dates = set()
    entries = anchors = 0
    for k in range(first + 1, len(ds)):
        d = ds[k]
        if not d.kept_text:
            continue
        b = d.block
        if (not b.article or b.article.scope != lead.block.article.scope or b.region != lead.block.region
                or d.reasons not in {("prose",), ("context",)} or d.action != "keep" or b.kind != "paragraph"
                or rows[k].words < 9 or rows[k].flags or b.article.hint or b.article.interactive
                or b.article.widget or b.article.figure or b.article.publication or b.article.box
                or b.link_ratio >= 0.25 or d.masks or b.literal_spans or b.notation or b.math_images
                or not 70 <= len(b.text) <= 1200 or entries >= 36):
            return False
        events = _events(b.text)
        if not events or any(m != month for m, _ in events) or _months(b.text) & stated:
            return False
        dates.update(events)
        anchors += rows[k].dense
        entries += 1
    return anchors >= 2 and entries >= 3 and len(dates) >= 3


_CONTENTS_LABEL = re.compile(
    r"(?:table of contents|contents|içindekiler|sommaire|tabla de contenidos|inhalt(?:sverzeichnis)?)[ :：]*", re.I,
)


def _trail(rows: list[_Observed], ds: list[Decision], first: int, title: int) -> int:
    """Require an exact headline at the end of an otherwise fully linked path."""
    current = ds[first]
    if (current.reasons != ("structured",) or current.block.kind != "list"
            or not current.block.article or current.block.link_ratio or not 4 <= rows[first].words <= 36
            or current.block.text != ds[title].block.text or current.block.article.hint):
        return 0
    links = set()
    for k in range(first - 1, title, -1):
        d, b = ds[k], ds[k].block
        if mask(b.text)[1]:
            return 0
        if (b.kind == "paragraph" and k == title + 1 and b.link_ratio >= 0.8
                and d.reasons == ("link_collection",)):
            break
        if (b.kind != "list" or b.link_ratio != 1 or d.kept_text or rows[k].words > 6
                or d.reasons not in {("link_collection",), ("linked_structure",)}
                or b.text.casefold() in links or not b.article or b.article.hint):
            return 0
        links.add(b.text.casefold())
    if not 2 <= len(links) <= 8 or first + 1 >= len(ds):
        return 0
    after = first + 1
    if ds[after].block.kind == "heading":
        h = ds[after]
        if (h.action != "keep" or h.reasons != ("structured",) or not _CONTENTS_LABEL.fullmatch(h.block.text)
                or h.block.link_ratio or not h.block.article or h.block.article.hint
                or h.block.article.interactive or h.block.literal_spans or h.masks
                or _area(h) != _area(current)):
            return 0
        after += 1
    body = set()
    for k in range(after, min(after + 8, len(ds))):
        d = ds[k]
        if d.action != "keep" or _area(d) != _area(current):
            return 0
        if d.reasons == ("prose",) and d.block.kind == "paragraph" and d.block.link_ratio < 0.25:
            body.add(d.block.text)
            if len(body) == 2:
                return after - first
        elif k == after or d.block.kind != "heading" or d.block.link_ratio:
            return 0
    return 0


def _area(d: Decision) -> tuple[int, int, str] | None:
    b = d.block
    return (b.article.scope, b.article.main, b.region) if b.article else None


_WHEN_EN = re.compile(
    rf"([^\W\d_]{{3,12}}) ({_DAY})(?: ?[-–—] ?(?:([^\W\d_]{{3,12}}) )?({_DAY}))?,? (\d{{4}})", re.I,
)
_WHEN_TR = re.compile(
    rf"({_DAY})(?:(?: ([^\W\d_]{{3,12}}))? ?[-–—] ?({_DAY}))? ([^\W\d_]{{3,12}}) (\d{{4}})", re.I,
)
_EVENT_PROMPT = re.compile(
    r"\b(?:register|tickets?|book now|sign up|discount|buy|sponsored|advertisement|read more|"
    r"click here|join now|sign in|registration|daha fazla|devamını oku\w*|tıkla\w*|hemen katıl\w*|"
    r"related|bilet\w*|kayıt ol\w*|satın al\w*|indirim\w*|sponsorlu|reklam|ilgili haber\w*)\b", re.I,
)


def event_date(text: str, ratio: float) -> tuple[int, int, int] | None:
    """Check the unlinked date range and location after an emphasized linked name."""
    label, _, details = text.rpartition(": ")
    when, _, where = details.partition(" | ")
    if (not 2 <= len(label) <= 120 or not 3 <= len(where) <= 80 or _EVENT_PROMPT.search(text)
            or "$" in label or "₺" in label or "€" in label or not any(c.isalpha() for c in label)
            or len("".join(label.split())) / len("".join(text.split())) != ratio
            or not all(part[:1].isupper() and all(c.isalpha() or c in ".-'’," for c in part)
                       for part in where.split())):
        return None
    if stamp := _WHEN_EN.fullmatch(when):
        first, start, last, stop, year = stamp.groups()
    elif stamp := _WHEN_TR.fullmatch(when):
        start, first, stop, last, year = stamp.groups()
    else:
        return None
    a, b = (_MONTH.get(w.casefold().replace("i\u0307", "i")) for w in (first or last, last or first))
    if not a or not b:
        return None
    try:
        begin = date(int(year), a, int(start))
        finish = date(int(year), b, int(stop or start))
    except ValueError:
        return None
    return (begin.year, a, begin.day) if 0 <= (finish - begin).days <= 31 else None


def calendar_labels(rows: list[_Observed], ds: list[Decision], span: tuple[int, int],
                    blocked: set[int], entries: list[int]) -> list[int]:
    """A schedule needs retained events and descriptions in chronological order under month headings."""
    accepted = []
    run = []
    headings = []

    def flush() -> None:
        if (len(run) >= 3 and sum(ds[i].action == "keep" or i < span[0] for i in run) >= 2
                and len({ds[i].block.article.event for i in run}) >= 3
                and len({ds[i].block.text.rpartition(": ")[0].casefold() for i in run}) == len(run)
                and len({ds[i + 1].block.text for i in run}) == len(run)):
            if run[0] < span[0]:
                accepted.extend((run[0] - 2, run[0] - 1))
            accepted.extend(i for i in run if ds[i].action == "review")
            if len(headings) >= 2:
                accepted.extend(j for j in headings if ds[j].reasons == ("block_copy",))
        run.clear()
        headings.clear()

    def clean(i: int, owner: int) -> bool:
        d = ds[i]
        b, m = d.block, d.block.article
        return bool(i not in blocked and m and m.outline and m.outline[0] == owner
                    and not m.hint and not m.interactive and not m.widget and not m.figure
                    and not m.page_form and not m.publication and not m.box and not d.review_spans
                    and not d.masks and not b.notation and not b.math_images and not b.literal_spans)

    for i in entries:
        d = ds[i]
        m = d.block.article
        if not m or not m.outline or not m.event or not span[0] - 1 <= i < span[1] or i == 0:
            flush()
            continue
        after = ds[i + 1]
        owner = m.outline[0]
        opening = i < span[0]
        if opening:
            # Only extend beyond the estimated body when a matching year
            # heading independently anchors the first month and first event.
            if i < 2 or not clean(i - 2, owner) or not clean(i - 1, owner):
                continue
            year, month = ds[i - 2], ds[i - 1]
            if (year.block.kind != "heading" or year.block.link_ratio or year.block.text != str(m.event[0])
                    or year.reasons != ("detached_from_body",) or month.reasons != year.reasons
                    or year.block.article.outline[1] + 1 != month.block.article.outline[1]
                    or _area(d) != _area(year) or d.reasons != year.reasons):
                continue
        if (not clean(i, owner) or not clean(i + 1, owner) or _area(d) != _area(after)
                or (not opening and d.reasons not in {("context",), ("web_ui",)})
                or d.action not in {"keep", "review"} or set(d.evidence) - {"link_heavy", "no_terminal"}
                or after.block.kind != "paragraph" or not rows[i + 1].dense or rows[i + 1].flags or after.reasons != ("prose",)
                or after.action != "keep" or after.block.link_ratio >= 0.35 or len(after.block.text) < 80):
            flush()
            continue
        if run:
            previous = ds[run[-1]].block.article
            if (_area(d) != _area(ds[run[-1]]) or previous.outline[0] != owner
                    or previous.event[0] != m.event[0] or previous.event > m.event
                    or i - run[-1] not in {2, 3} or (i == run[-1] + 2 and previous.event[1] != m.event[1])):
                flush()
        if not run or i == run[-1] + 3:
            h = ds[i - 1]
            if (not clean(i - 1, owner) or _area(d) != _area(h)
                    or h.block.kind != "heading" or h.block.link_ratio
                    or (not opening and h.reasons not in {("structured",), ("block_copy",)})
                    or (headings and h.block.article.outline != ds[headings[-1]].block.article.outline)
                    or _MONTH.get(h.block.text.casefold().replace("i\u0307", "i")) != m.event[1]):
                flush()
                continue
            headings.append(i - 1)
        run.append(i)
    flush()
    return accepted


def opening_copies(rows: list[_Observed], ds: list[Decision]) -> dict[int, str]:
    """Find an independently corroborated navigation label or conflicting calendar copy."""
    first = next((i for i, d in enumerate(ds) if d.kept_text), None)
    if first is None or first < 3:
        return {}
    lead = ds[first]
    if (lead.action != "keep" or lead.block.region not in {"article", "main", "body"}
            or lead.block.kind not in {"paragraph", "list"}):
        return {}
    area = _area(lead)
    for k in range(first, max(-1, first - 17), -1):
        d = ds[k]
        b = d.block
        m = b.article
        if (not m or _area(d) != area or m.figure or m.widget or m.interactive
                or m.paper or m.publication or m.box or d.masks or b.literal_spans or b.notation
                or b.math_images or len(b.text) > 360 or d.action == "partial"):
            return {}
        if m.hint == "article_title":
            if (b.kind != "heading" or b.link_ratio or not b.text or mask(b.text)[1]
                    or d.reasons not in {("article_title",), ("detached_from_body",)}):
                break
            if lead.block.region == "article" and _calendar_copy(rows, ds, first, k):
                return {first: "conflicting_month"}
            if count := _trail(rows, ds, first, k):
                return dict.fromkeys(range(first, first + count), "headline_trail")
            break
    return {}
