"""Preserve individual facts repeated across independently described entries."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import re
from typing import TYPE_CHECKING

from .article import paper_text
from .contacts import mask
from .editorial import opening_prompt
from .units import word_count

if TYPE_CHECKING:
    from .quality import Decision

_LABEL = re.compile(r"([^\W\d_][\w /()'-]{0,38})[:：] *(\S.*)")
_NUMBER = re.compile(r"^\d{1,4}[.)] +")


@dataclass(slots=True)
class _Entry:
    title: str
    paragraph: str
    fields: range
    keys: tuple[str, ...]
    label: int | None


def _plain(d: Decision, owner: tuple[int, int, str], limit: int, *,
           prose: bool = False, measured: bool = False) -> bool:
    b = d.block
    m = b.article
    return bool(m and (m.scope, m.main, b.region) == owner and len(b.text) <= limit
                and not (m.hint or m.publication or m.figure or m.widget or m.box or m.interactive
                         or m.paper or m.component or b.notation or b.math_images or b.literal_spans
                         or d.masks or d.review_spans)
                and not set(d.evidence) - ({"no_terminal", "repetitive"} if measured else {"short", "no_terminal"})
                and (d.action == "keep" or d.reasons == ("block_copy",)
                     or (measured and d.action == "review" and d.reasons == ("loop",)))
                and "@" not in b.text and "://" not in b.text
                and (prose or not any(x in b.text for x in "$€£₺"))
                and paper_text(b.text, heading=False) and not opening_prompt(b.text)
                and not mask(b.text)[1])


_WEEKDAYS = {
    "week": ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"),
    "hafta": ("pazartesi", "salı", "çarşamba", "perşembe", "cuma", "cumartesi", "pazar"),
    "semana": ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"),
    "semaine": ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"),
    "woche": ("montag", "dienstag", "mittwoch", "donnerstag", "freitag", "samstag", "sonntag"),
}
_WEEK = re.compile(r"(?:(week|hafta|semana|semaine|woche) ([1-9]\d?)|([1-9]\d?)\. (hafta|woche))(?=[:：. –—-]|$)")
_DAY = re.compile(r"([^\W\d_]+)(?=[:：. –—-]|$)")
_MEASURE = re.compile(
    r"\b(\d{1,4})\s*(minute|second|hour|mile|metre|meter|kilometre|kilometer|min|sec|km|"
    r"dakika|saniye|saat|dk|sn|minuto|segundo|hora|heure|seconde|mètre|kilomètre|"
    r"minuten|sekunden|stunden|kilómetro)s?\b", re.I,
)


def _varying_units(text: str) -> bool:
    """Check for changing measurements inside an otherwise repetitive list item."""
    tokens = text.casefold().split()
    if not 24 <= len(tokens) <= 110 or len(set(tokens)) < 12 or re.search(r"([^\s\d])\1{6}", text):
        return False
    values = defaultdict(list)
    sequence = _MEASURE.findall(text.casefold())
    if not 4 <= len(sequence) <= 32:
        return False
    for size in range(1, len(sequence) // 2 + 1):
        if sequence == sequence[:size] * (len(sequence) // size):
            return False
    for number, unit in sequence:
        values[unit].append(int(number))
    return (any(len(v) >= 4 and len(set(v)) >= 2 for v in values.values())
            and len({n for v in values.values() for n in v}) >= 3)


def _weekly_items(ds: list[Decision], run: range, blocked: set[int]) -> set[int]:
    """Read the complete schedule before restoring any repeated item."""
    intro = ds[run.start - 1]
    a = intro.block.article
    if (not a or intro.block.region not in {"article", "main", "body"}
            or intro.block.kind != "paragraph" or intro.reasons != ("prose",)
            or intro.action != "keep" or intro.block.link_ratio or len(intro.block.text) > 1200
            or word_count(intro.block.text) < 15):
        return set()
    owner = a.scope, a.main, intro.block.region
    if run.start - 1 in blocked or not _plain(intro, owner, 1200, prose=True):
        return set()
    weeks = 0
    days: tuple[str, ...] = ()
    signatures = set()
    saved, restore = set(), set()
    measurements = defaultdict(list)
    today = set()
    count = 0
    for i in run:
        d = ds[i]
        b = d.block
        loop = d.reasons == ("loop",)
        if (i in blocked or b.link_ratio or not _plain(d, owner, 640, measured=loop)
                or d.reasons not in {("structured",), ("block_copy",), ("loop",)}):
            return set()
        text = b.text.replace("İ", "i").casefold()
        if week := _WEEK.match(text):
            labels = _WEEKDAYS[week[1] or week[4]]
            if (int(week[2] or week[3]) != weeks + 1 or weeks >= 52
                    or d.action != "keep" or (days and days != labels)):
                return set()
            if weeks:
                if count != 7 or len(measurements) < 2:
                    return set()
                signatures.add(tuple((day, tuple(v)) for day, v in measurements.items()))
            days = labels
            count = 0
            measurements.clear()
            weeks += 1
            continue
        day = _DAY.match(text)
        if day and day[1] in days:
            if count >= 7 or day[1] != days[count]:
                return set()
            count += 1
            today.clear()
        elif day and day[1] in _WEEKDAYS:
            return set()
        if not count or text in today or len(today) >= 12:
            return set()
        today.add(text)
        if loop:
            if not _varying_units(b.text):
                return set()
            restore.add(i)
        elif d.reasons == ("block_copy",):
            if b.text not in saved:
                return set()
            restore.add(i)
        else:
            saved.add(b.text)
            if word_count(text) >= 4 and (values := _MEASURE.findall(text)):
                measurements[count].extend(values)
    if weeks < 3 or count != 7 or len(measurements) < 2:
        return set()
    signatures.add(tuple((day, tuple(v)) for day, v in measurements.items()))
    return restore if len(signatures) == weeks else set()


def weekly_items(ds: list[Decision], span: tuple[int, int], blocked: set[int]) -> set[int]:
    """Keep numbered weeks with seven ordered weekdays and distinct measurements."""
    found = set()
    start, last = span
    i = start + 1
    while i <= last:
        if ds[i].block.kind != "list" or ds[i - 1].block.kind == "list":
            i += 1
            continue
        first = i
        while i < len(ds) and ds[i].block.kind == "list":
            i += 1
        if (24 <= i - first <= 1024 and i - 1 <= last
                and _WEEK.match(ds[first].block.text[:24].casefold())):
            found.update(_weekly_items(ds, range(first, i), blocked))
    return found


def _entry(ds: list[Decision], section: range, span: tuple[int, int],
           owner: tuple[int, int, str], blocked: set[int]) -> _Entry | None:
    keys = []
    numeric = False
    for i in section:
        d = ds[i]
        b = d.block
        if i in blocked or b.link_ratio or not _plain(d, owner, 150):
            return None
        match = _LABEL.fullmatch(b.text)
        if not match or not any(c.isalnum() for c in match[2]) or word_count(match[2]) > 16:
            return None
        key = match[1].strip().casefold()
        if key in keys or word_count(key) > 6:
            return None
        numeric |= any(c.isdecimal() for c in match[2])
        keys.append(key)
    if not numeric:
        return None
    title = section.start - 1
    paragraph = section.stop
    label = None
    head = ds[title].block
    if (title in blocked or head.kind not in {"paragraph", "heading"}
            or head.link_ratio or not _plain(ds[title], owner, 150)):
        return None
    if head.kind == "heading" and head.article and head.article.outline and head.article.outline[1] >= 3:
        # A common field heading can follow the entry's full explanation.
        # Anchor it to the nearest higher heading and one intervening paragraph.
        label = title
        depth = head.article.outline[1]
        paragraph = -1
        for j in range(title - 1, max(span[0] - 1, title - 33), -1):
            d = ds[j]
            b = d.block
            if not b.article or (b.article.scope, b.article.main, b.region) != owner:
                return None
            if b.kind == "heading" and b.article.outline and b.article.outline[1] < depth:
                title = j
                break
            if b.kind == "heading" and b.article.outline == head.article.outline:
                return None
            if d.reasons == ("prose",) and paragraph == -1:
                paragraph = j
        else:
            return None
        head = ds[title].block
    if (title in blocked or not _plain(ds[title], owner, 150) or head.kind not in {"heading", "paragraph"}
            or ds[title].action != "keep" or head.link_ratio or not 2 <= word_count(head.text) <= 18
            or paragraph < span[0] or paragraph > span[1] or paragraph in blocked):
        return None
    detail = ds[paragraph]
    b = detail.block
    if (detail.action != "keep" or detail.reasons != ("prose",) or not _plain(detail, owner, 2000, prose=True)
            or b.kind != "paragraph" or b.link_ratio >= 0.25 or word_count(b.text) < 12):
        return None
    name = _NUMBER.sub("", head.text).casefold()
    if not any(c.isalpha() for c in name):
        return None
    return _Entry(name, b.text.casefold(), section, tuple(keys), label)


def _repeated(ds: list[Decision], entries: list[_Entry]) -> set[int]:
    count = len(entries)
    if not 3 <= count <= 128 or len({e.title for e in entries}) != count:
        return set()
    if len({e.paragraph for e in entries}) != count:
        return set()
    shortest = min(len(e.keys) for e in entries)
    longest = max(entries, key=lambda e: len(e.keys))
    if any(e.keys != longest.keys[:len(e.keys)] for e in entries):
        return set()
    records = [tuple(ds[i].block.text for i in e.fields[:shortest]) for e in entries]
    if len(set(records)) != count:
        return set()
    varying = [k for k in range(shortest) if len({r[k] for r in records}) >= 2]
    if len(varying) < 2 or any(not any(ds[e.fields[k]].action == "keep" for k in varying) for e in entries):
        return set()
    result = set()
    for k in varying:
        indices = [e.fields[k] for e in entries]
        accepted = {ds[i].block.text for i in indices if ds[i].action == "keep"}
        result.update(i for i in indices if ds[i].reasons == ("block_copy",) and ds[i].block.text in accepted)
    if all(e.label is not None for e in entries):
        labels = [e.label for e in entries if e.label is not None]
        if (len({ds[i].block.text for i in labels}) == 1 and ds[labels[0]].action == "keep"
                and len({ds[i].block.article.outline for i in labels if ds[i].block.article}) == 1):
            result.update(i for i in labels if ds[i].reasons == ("block_copy",))
    return result


def repeated_fields(ds: list[Decision], span: tuple[int, int], blocked: set[int]) -> set[int]:
    """Never use a name or an ordinal alone to justify repeating a value."""
    groups = defaultdict(list)
    i = span[0]
    while i <= span[1]:
        if ds[i].block.kind != "list":
            i += 1
            continue
        start = i
        while i <= span[1] and ds[i].block.kind == "list":
            i += 1
        b = ds[start].block
        m = b.article
        if (start == span[0] or not 4 <= i - start <= 12 or not m or not (m.scope or m.main)
                or b.region not in {"article", "main"}):
            continue
        owner = m.scope, m.main, b.region
        record = _entry(ds, range(start, i), span, owner, blocked)
        if record:
            groups[owner, record.keys[:4], record.label is None].append(record)
    result = set()
    for records in groups.values():
        result.update(_repeated(ds, records))
    return result


@dataclass(slots=True)
class _Comparison:
    labels: tuple[int, int]
    anchor: str
    details: tuple[str, str]
    extra: tuple[int, int] | None = None


def _content(text: str) -> str:
    return " ".join(re.findall(r"[^\W\d_]+", text.replace("İ", "i").casefold()))


def _label(d: Decision, owner: tuple[int, int, str]) -> bool:
    text = d.block.text
    return bool(not d.block.link_ratio and _plain(d, owner, 64) and paper_text(text, heading=True)
                and 1 <= word_count(text) <= 5 and len(_content(text)) >= 2
                and all(c.isalpha() or c in " '-’" for c in text.rstrip(":：")))


def _paired_headings(ds: list[Decision], i: int, span: tuple[int, int], owner: tuple[int, int, str],
                     blocked: set[int]) -> _Comparison | None:
    """Two methods or viewpoints under a distinct title in each section."""
    if i + 4 > span[1] or any(j in blocked for j in range(i, i + 5)):
        return None
    title = ds[i]
    m = title.block.article
    if (not m or not m.outline or title.block.kind != "heading" or title.action != "keep"
            or title.block.link_ratio or not _plain(title, owner, 128)):
        return None
    parent, level = m.outline
    if i + 5 <= span[1]:
        next_mark = ds[i + 5].block.article
        if (next_mark and next_mark.outline and next_mark.outline[0] == parent
                and next_mark.outline[1] > level):
            return None
    first = ds[i + 1].block.article
    if (not first or not first.outline or first.outline[0] != parent or first.outline[1] <= level):
        return None
    details = []
    for j in (i + 1, i + 3):
        d, value = ds[j], ds[j + 1]
        label, b = d.block, value.block
        if (label.kind != "heading" or not label.article or label.article.outline != first.outline
                or not _label(d, owner) or not label.text.endswith((":", "："))
                or b.kind != "paragraph" or not b.article or b.article.outline != (parent, 0)
                or b.link_ratio or value.action != "keep" or value.reasons not in {("prose",), ("context",)}
                or not _plain(value, owner, 1000, prose=True)):
            return None
        content = _content(b.text)
        if word_count(content) < 5:
            return None
        details.append(content)
    return _Comparison((i + 1, i + 3), _content(title.block.text), (details[0], details[1]))


def _adjacent_labels(ds: list[Decision], start: int, end: int, parent: int, span: tuple[int, int],
                     owner: tuple[int, int, str], blocked: set[int]) -> tuple[int, int] | None:
    """Optional bold labels introducing prose before and after the two lists."""
    if end + 1 > span[1] or end in blocked or end + 1 in blocked:
        return None

    def detail(j: int) -> bool:
        d = ds[j]
        m = d.block.article
        return bool(j not in blocked and m and m.paragraph_parent == parent
                    and d.action == "keep" and d.reasons == ("prose",)
                    and _plain(d, owner, 2000, prose=True) and d.block.link_ratio < 0.25)

    def heading(i: int) -> bool:
        m = ds[i].block.article
        return bool(m and m.comparison == (parent, 0) and _label(ds[i], owner))

    if not heading(end) or not detail(end + 1):
        return None
    for j in range(start - 1, max(span[0] + 1, start - 5), -1):
        if detail(j):
            continue
        if (j == start - 1 or j in blocked or j - 2 in blocked or not heading(j)
                or not detail(j - 1)):
            break
        title = ds[j - 2]
        m = title.block.article
        if (m and m.outline and m.outline[0] == parent and title.block.kind == "heading"
                and not title.block.link_ratio and title.action == "keep"
                and _plain(title, owner, 150) and _NUMBER.match(title.block.text)):
            return j, end
        break
    return None


def _paired_lists(ds: list[Decision], start: int, span: tuple[int, int], owner: tuple[int, int, str],
                  blocked: set[int]) -> _Comparison | None:
    """Only use surviving descriptions and list entries to identify separate comparisons."""
    label = ds[start].block
    m = label.article
    if not m or not m.comparison or not m.comparison[1] or start <= span[0]:
        return None
    parent = m.comparison[0]
    intro = ds[start - 1]
    b = intro.block
    if (start - 1 in blocked or b.kind != "paragraph" or not b.article
            or b.article.paragraph_parent != parent or intro.action != "keep"
            or intro.reasons != ("prose",) or intro.masks or intro.review_spans
            or (b.article.scope, b.article.main, b.region) != owner or b.article.interactive
            or b.link_ratio >= 0.25 or len(b.text) > 2000 or word_count(b.text) < 12):
        return None
    j = start
    details = []
    labels = []
    for _ in range(2):
        if j > span[1] or j in blocked:
            return None
        d = ds[j]
        mark = d.block.article
        if (not mark or not mark.comparison or mark.comparison[0] != parent
                or d.block.kind != label.kind or (label.kind == "heading" and m.outline != mark.outline)
                or not _label(d, owner)):
            return None
        count = mark.comparison[1]
        if not 2 <= count <= 12 or j + count > span[1]:
            return None
        labels.append(j)
        kept = set()
        for k in range(j + 1, j + count + 1):
            item = ds[k]
            if (k in blocked or item.block.kind != "list" or item.block.link_ratio
                    or not _plain(item, owner, 360)):
                return None
            if item.action == "keep" and item.reasons == ("structured",):
                if content := _content(item.block.text):
                    kept.add(content)
        if len(kept) < 2 or sum(word_count(s) for s in kept) < 4:
            return None
        details.append("\n".join(sorted(kept)))
        j += count + 1
    if j <= span[1]:
        after = ds[j].block.article
        if after and after.comparison and after.comparison[0] == parent and after.comparison[1]:
            return None
    extra = _adjacent_labels(ds, start, j, parent, span, owner, blocked) if label.kind == "paragraph" else None
    return _Comparison((start, labels[1]), _content(b.text), (details[0], details[1]), extra)


def _restore(ds: list[Decision], pairs: list[tuple[int, int]]) -> set[int]:
    if len(pairs) < 3 or not all(ds[i].action == "keep" for i in pairs[0]):
        return set()
    return {i for pair in pairs[1:] for i in pair if ds[i].reasons == ("block_copy",)}


def comparison_labels(ds: list[Decision], span: tuple[int, int], blocked: set[int]) -> set[int]:
    """A different name alone cannot justify keeping a repeated pair of labels."""
    groups = defaultdict(list)
    for i in range(span[0], span[1] + 1):
        b = ds[i].block
        m = b.article
        if not m or not (m.scope or m.main) or b.region not in {"article", "main"}:
            continue
        owner = m.scope, m.main, b.region
        lists = bool(m.comparison and m.comparison[1])
        if not lists and (b.kind != "heading" or not m.outline):
            continue
        reader = _paired_lists if lists else _paired_headings
        pair = reader(ds, i, span, owner, blocked)
        if not pair or not pair.anchor or pair.details[0] == pair.details[1]:
            continue
        names = tuple(ds[j].block.text for j in pair.labels)
        if _content(names[0]) != _content(names[1]):
            depth = m.outline[1] if m.outline else 0
            head = ds[pair.labels[0]].block.article
            sublevel = head.outline[1] if head and head.outline and b.kind == "heading" else 0
            groups[owner, lists, b.kind, depth, sublevel, names].append(pair)
    result = set()
    for entries in groups.values():
        n = len(entries)
        if (not 3 <= n <= 128 or len({e.anchor for e in entries}) < n
                or any(len({e.details[k] for e in entries}) < n for k in (0, 1))):
            continue
        result.update(_restore(ds, [e.labels for e in entries]))
        extras = defaultdict(list)
        for entry in entries:
            if entry.extra is not None:
                names = tuple(ds[j].block.text for j in entry.extra)
                if _content(names[0]) != _content(names[1]):
                    extras[names].append(entry.extra)
        for values in extras.values():
            # Check the numbered title, introduction and both explanations separately.
            context = [(start - 2, start - 1, start + 1, end + 1) for start, end in values]
            if all(len({_content(ds[i].block.text) for i in column}) == len(values)
                   for column in zip(*context)):
                result.update(_restore(ds, values))
    return result

@dataclass(slots=True)
class _Copy:
    title: int
    original: range
    detail: range
    split: int


def _copy_in_detail(ds: list[Decision], i: int, paragraphs: list[int], owner: tuple[int, int, str],
                    blocked: set[int]) -> _Copy | None:
    """Find the exact same pair of lists below the named destination's prose."""
    mark = ds[i].block.article
    if not mark or not mark.continuation:
        return None
    start, stop, _ = mark.continuation
    titles = {d.block.text for j in range(max(0, i - 2), i) if j not in blocked
              and (d := ds[j]).block.kind == "heading" and d.action == "keep" and not d.block.link_ratio
              and _plain(d, owner, 150) and _content(d.block.text)}
    names = [j for j in range(start, start + 2) if j not in blocked and ds[j].block.text in titles
             and ds[j].block.kind in {"heading", "paragraph"} and not ds[j].block.link_ratio
             and _plain(ds[j], owner, 150)
             and (ds[j].action == "keep" or ds[j].block.kind == "heading")]
    if len(names) != 1 or names[0] >= paragraphs[0]:
        return None
    j = i + 1
    split = 0
    for side in range(2):
        if j >= start or j in blocked:
            return None
        d = ds[j]
        m = d.block.article
        if (not m or not m.comparison or m.comparison[0] != mark.paragraph_parent
                or d.action != "keep" or d.block.kind != "heading"
                or d.reasons not in {("comparison_label",), ("structured",)}):
            return None
        n = m.comparison[1]
        if not 2 <= n <= 12 or j + n >= start:
            return None
        if side:
            split = j - i - 1
        items = ds[j + 1:j + n + 1]
        if (any(k in blocked for k in range(j + 1, j + n + 1))
                or any(item.block.kind != "list" or item.block.link_ratio or not _plain(item, owner, 360)
                       for item in items)
                or len({item.block.text for item in items}) != n
                or sum(item.action == "keep" for item in items) < 2):
            return None
        j += n + 1
    original = range(i + 1, j)
    if len({ds[k].block.text for k in original}) != len(original):
        return None
    matches = []
    for k in range(paragraphs[1] + 1, stop - len(original) + 1):
        if ds[k].block.kind != "heading":
            continue
        detail = range(k, k + len(original))
        if all(y not in blocked and ds[y].reasons == ("block_copy",)
               and ds[y].block.kind == ds[x].block.kind and ds[y].block.text == ds[x].block.text
               and not ds[y].block.link_ratio and _plain(ds[y], owner, 360)
               for x, y in zip(original, detail, strict=True)):
            matches.append(detail)
    return _Copy(names[0], original, matches[0], split) if len(matches) == 1 else None


def linked_details(ds: list[Decision], links: list[int], span: tuple[int, int],
                   blocked: set[int]) -> tuple[dict[int, int], list[_Copy]]:
    """Keep unique summaries. Prefer full sections for matching lists in a series."""
    labels = {}
    groups = defaultdict(list)
    for i in links:
        d = ds[i]
        b = d.block
        m = b.article
        if (not m or not m.continuation or not m.paragraph_parent or d.action != "keep"
                or d.reasons != ("prose",) or i in blocked or m.interactive or m.page_form
                or m.box or m.paper or d.masks or d.review_spans or b.notation or b.literal_spans
                or b.math_images or mask(b.text)[1] or set(d.evidence) - {"no_terminal"}):
            continue
        start, stop, size = m.continuation
        if not span[0] <= i < start < stop <= span[1] + 1 or len(b.text) - size < 49:
            continue
        owner = m.scope, m.main, b.region
        paragraphs = []
        for j in range(start, stop):
            p = ds[j]
            if (j not in blocked and p.block.kind == "paragraph" and p.action == "keep"
                    and p.reasons == ("prose",) and p.block.link_ratio < 0.25
                    and word_count(p.block.text) >= 12 and _plain(p, owner, 2400, prose=True)):
                paragraphs.append(j)
        if len(paragraphs) < 2:
            continue
        labels[i] = size
        if pair := _copy_in_detail(ds, i, paragraphs, owner, blocked):
            names = ds[i + 1].block.text, ds[i + 1 + pair.split].block.text
            if _content(names[0]) != _content(names[1]):
                groups[owner, names].append(pair)
    copies = []
    for group in groups.values():
        if (len(group) < 3 or len({_content(ds[p.title].block.text) for p in group}) != len(group)
                or group[-1].original.stop > group[0].detail.start
                or any(a.detail.stop > b.detail.start or a.original.stop > b.original.start
                       for a, b in zip(group, group[1:]))):
            continue
        # The same property can belong to two entries. A dropped copy must
        # have survived under the same label in a different entry in this series.
        known = set()
        for p in group:
            for k, j in enumerate(p.original):
                if ds[j].action == "keep":
                    known.add((k >= p.split, ds[j].block.text))
        if all((k >= p.split, ds[j].block.text) in known for p in group for k, j in enumerate(p.original)):
            copies.extend(group)
    return labels, copies
