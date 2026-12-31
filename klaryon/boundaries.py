"""Recover article boundaries from independent prose and explicit document landmarks."""

from __future__ import annotations

from collections import Counter, defaultdict
from itertools import groupby
import re
from typing import TYPE_CHECKING

from .article import _LINK_PROMPT, paper_text
from .contacts import mask
from .editorial import chapter_prompt, opening_prompt, preview_label, reading_label
from .sentences import has_number_or_negation, word_sequences
from .types import CONTINUATION_LABELS
from .units import word_count

if TYPE_CHECKING:
    from .quality import Decision, _Observed


_NOTE = re.compile(
    r"\b(?:note|notes|explanation|example|background|notlar|hakkında not|açıklama|örnek|"
    r"hinweis|anmerkung|remarque|nota|explicación|exemplo)\b", re.I,
)


def section_notes(rows: list[_Observed], ds: list[Decision], span: tuple[int, int],
                  blocked: set[int], boxes: list[int]) -> set[int]:
    """A substantial explanatory note needs topic support from prose on both sides."""
    first, last = span
    candidates = []

    def terms(text: str) -> set[str]:
        return set(re.findall(r"[^\W\d_]{5,}", text.casefold()))

    for start in boxes:
        title = rows[start]
        heading = title.block
        mark = heading.article
        if not mark or not mark.box or mark.box[0] != "section_note":
            continue
        stop = start + mark.box[1]
        if (not first < start < stop <= last or not 3 <= mark.box[1] <= 7
                or not (mark.scope or mark.main) or not 2 <= title.words <= 16
                or not _NOTE.search(heading.text) or not paper_text(heading.text, heading=True)
                or ds[start].reasons != ("link_collection",)):
            continue
        left, right = rows[start - 1].block, rows[stop].block
        parent = left.article.paragraph_parent if left.article else 0
        if (not parent or not right.article or right.article.paragraph_parent != parent
                or left.region != right.region or left.region not in {"main", "article"}
                or left.text == right.text):
            continue
        context = set()
        total = 0
        for i in range(start - 1, stop + 1):
            row = rows[i]
            b = row.block
            m = b.article
            if (not m or (m.scope, m.main) != (mark.scope, mark.main)
                    or i in blocked or row.masks or ds[i].review_spans or b.literal_spans or b.math_images
                    or b.notation or m.hint or m.publication or m.figure or m.interactive or m.widget
                    or (m.box and i != start) or len(b.text) > 4096 or mask(b.text)[1]):
                break
            if i in {start - 1, stop}:
                if (not row.dense or row.flags or ds[i].action != "keep" or ds[i].reasons != ("prose",)
                        or b.kind != "paragraph" or b.link_ratio >= 0.25):
                    break
            elif (b.region != "aside" or opening_prompt(b.text) or _LINK_PROMPT.search(b.text)
                  or chapter_prompt(b.text, linked=i == start)):
                break
            elif i != start:
                if (ds[i].reasons != ("position",) or row.flags != ("peripheral",)
                        or row.words < 12 or b.text.endswith(("...", "…"))
                        or b.text.startswith(('"', '“', '«', '‘', '„'))):
                    break
                total += row.words
                context.update(terms(b.text))
        else:
            if not 45 <= total <= 550 or min(len(context & terms(x.text)) for x in (left, right)) < 2:
                continue
            texts = {rows[i].block.text.casefold() for i in range(start, stop)}
            if len(texts) == stop - start:
                candidates.append(range(start, stop))
    return _original_notes(ds, candidates) if candidates else set()


def _original_notes(ds: list[Decision], groups: list[range]) -> set[int]:
    """Check a whole note before restoring it. Pull quotes may vary in case or punctuation."""
    # Bound the lookup to phrases in the candidate notes, not the length of the page.
    windows = {i: set(word_sequences(ds[i].block.text)) for group in groups for i in group[1:]}
    needed = {p for items in windows.values() for p in items}
    seen = set()
    headings = set()
    for d in ds:
        if d.kept_text:
            if d.block.kind == "heading":
                headings.add(d.kept_text.casefold())
            else:
                seen.update(p for p in word_sequences(d.kept_text) if p in needed)
    found = set()
    for group in groups:
        title = ds[group.start].block.text.casefold()
        if title in headings or any(5 * len(windows[i] & seen) >= 3 * len(windows[i]) for i in group[1:]):
            continue
        headings.add(title)
        for i in group[1:]:
            seen.update(windows[i])
        found.update(group)
    return found


def misplaced_story(rows: list[_Observed], noise: dict[int, str]) -> range:
    """Find the only substantial, titled story when an outer landmark hides it."""
    # An isolated short footer can be the only ordinary paragraph left on the page.
    ordinary = 0
    for row in rows:
        if row.dense:
            ordinary += 1
            if ordinary > 1 or row.block.region != "body" or len(row.block.text) > 200:
                return range(0)

    def owner(row: _Observed) -> tuple[str, int, int] | None:
        b = row.block
        mark = b.article
        if mark and b.region in {"header", "aside"} and (mark.scope or mark.main):
            return b.region, mark.scope, mark.main
        return None

    found = range(0)
    for key, indices in groupby(range(len(rows)), lambda i: owner(rows[i])):
        if not key:
            continue
        start = -1
        sections: set[str] = set()
        paragraphs: set[str] = set()
        length = 0
        stop = 0
        for i in indices:
            stop = i + 1
            row = rows[i]
            b = row.block
            mark = b.article
            if not mark or i in noise or row.masks or mark.interactive or mark.widget or mark.figure:
                continue
            if b.kind == "heading" and mark.hint == "article_title" and not b.link_ratio:
                if start >= 0:
                    start = -1
                    break
                start = i
            if start < 0 or mark.hint:
                continue
            if (b.kind == "heading" and not b.link_ratio and paragraphs
                    and not set(row.flags) - {"peripheral", "short", "no_terminal"}):
                sections.add(b.text)
            if (b.kind == "paragraph" and row.flags == ("peripheral",) and b.link_ratio < 0.25
                    and not b.literal_spans and row.words >= 12 and len(b.text) >= 80):
                if b.text not in paragraphs:
                    paragraphs.add(b.text)
                    length += len(b.text)
        if start < 0 or len(sections) < 2 or len(paragraphs) < 4 or length < 600:
            continue
        if found:
            return range(0)
        found = range(start, stop)
    return found


def _owner(row: _Observed) -> tuple[int, int, str] | None:
    b = row.block
    mark = b.article
    if not mark or b.region not in {"article", "main", "body"}:
        return None
    return mark.scope, mark.main, b.region


def _ordinary(row: _Observed) -> bool:
    b = row.block
    mark = b.article
    return bool(mark and not (mark.hint or mark.interactive or mark.figure or mark.publication or mark.widget
                              or mark.box or b.notation or b.math_images or b.literal_spans)
                and b.link_ratio < 0.35 and b.kind in {"paragraph", "list", "table", "heading", "quote"}
                and not set(row.flags).difference({"short", "no_terminal"}))


def _between(rows: list[_Observed], indices: list[int], inside: range, blocked: set[int],
             named: bool) -> dict[int, str]:
    """Reconnect prose on both sides of a broken run without admitting the links."""
    regular = [i for i in indices if i not in blocked and rows[i].dense and _ordinary(rows[i])
               and not rows[i].flags and not rows[i].masks]
    if len(regular) < 4:
        return {}
    retained = {rows[i].block.text for i in regular if i in inside}
    if len(retained) < 2:
        return {}
    # Require fresh, adjacent sentences on the same side of the interruption.
    # A sidebar of unrelated summaries can otherwise supply many isolated anchors.
    first, last = inside.start, inside.stop - 1
    for left, right in zip(regular, regular[1:]):
        if right != left + 1:
            continue
        a, b = rows[left].block, rows[right].block
        if (max(a.link_ratio, b.link_ratio) >= 0.25 or a.text == b.text
                or a.text in retained or b.text in retained):
            continue
        if right < inside.start:
            first = min(first, left)
        elif left >= inside.stop:
            last = max(last, right)
    if first < inside.start and not any(
        first < i < inside.start and rows[i].block.link_ratio >= 0.52 for i in indices
    ):
        first = inside.start
    if last >= inside.stop and not any(
        inside.stop <= i < last and rows[i].block.link_ratio >= 0.52 for i in indices
    ):
        last = inside.stop - 1
    if first in inside and last in inside:
        return {}
    start = next(i for i in regular if i >= first)
    end = next(i for i in reversed(regular) if i <= last)
    tables = {rows[i].block.text for i in indices if start < i < end and i not in blocked
              and rows[i].block.kind == "table" and _ordinary(rows[i]) and not rows[i].flags
              and rows[i].words >= 16 and not rows[i].masks}
    if not named and len(tables) < 3:
        return {}
    result = {}
    for i in indices:
        if i in inside or i in blocked or not first <= i <= last or not _ordinary(rows[i]):
            continue
        row = rows[i]
        if row.dense or row.block.kind in {"heading", "quote"} or (
                row.block.kind == "table" and len(tables) >= 3):
            result[i] = "article_across_links" if named else "article_across_tables"
    return result


_MONEY = r"(?:\d{1,3}(?:[.,]\d{3}){1,4}|\d{1,12})(?:[.,]\d{2})?"
_UNIT = r"(?:[$₺€£]|USD|TL|TRY|EUR|GBP)"
_ESTIMATE = re.compile(
    rf"(?:({_UNIT}) ?({_MONEY})|({_MONEY}) ?({_UNIT})) ([^\d]{{10,110}}) \(((?:19|20)\d{{2}})\)", re.I,
)
_STATISTIC = re.compile(r"\b(?:average|mean|median|ortalama|ortanca|medyan)\b", re.I)
_ATTRIBUTION = re.compile(r"(?:source|kaynak)[:：] [\w ’'&.,-]{5,120}", re.I)


def _estimate_pitch(text: str) -> bool:
    # Turkish "satın alma maliyeti" denotes a purchase cost. Treat an actual
    # invitation anywhere else on the line as a veto, even after a noun phrase.
    phrase = re.sub(r"\bsatın alma (?=(?:maliyet|fiyat|bedel|gider)\w*\b)", "", text, flags=re.I)
    return chapter_prompt(phrase, linked=True) or bool(re.search(
        r"\b(?:for sale|sale ends|use code|limited offer|order today|hemen sipariş|kampanya\w*)\b", text, re.I,
    ))


def _matching_estimates(title: str, left: str, right: str, context: str) -> bool:
    def terms(t: str) -> set[str]:
        return set(re.findall(r"[^\W\d_]{4,}", t.casefold()))

    first, second = _ESTIMATE.fullmatch(left), _ESTIMATE.fullmatch(right)
    if not first or not second:
        return False
    unit1, prefix1, suffix1, code1, label1, year1 = first.groups()
    unit2, prefix2, suffix2, code2, label2, year2 = second.groups()
    stat1 = _STATISTIC.search(label1)
    stat2 = _STATISTIC.search(label2)
    if ((unit1 or code1) != (unit2 or code2) or year1 != year2
            or (prefix1 or suffix1) == (prefix2 or suffix2)
            or not stat1 or not stat2 or stat1[0].lower() != stat2[0].lower()
            or has_number_or_negation(label1) or has_number_or_negation(label2)):
        return False
    a, b = terms(label1), terms(label2)
    shared = a & b
    return bool(len(shared) >= 3 and a - b and b - a and shared & terms(title) and shared & terms(context))


def sourced_values(ds: list[Decision], recovered: dict[int, str], blocked: set[int],
                   secondary: dict[int, str]) -> Iterator[int]:
    """Restore paired statistical estimates and their source as one unit."""
    for i, why in recovered.items():
        if why != "article_across_links" or i + 5 >= len(ds) or ds[i].block.kind != "heading":
            continue
        title, left, right, source, first, second = ds[i:i + 6]
        owner = title.block.article
        if (title.reasons != ("structured",) or title.block.link_ratio or not owner or not owner.scope
                or not owner.outline or owner.outline[1] not in {2, 3, 4}
                or secondary.get(i + 3) != "article_caption" or source.reasons != ("link_collection",)
                or left.reasons != ("detached_from_body",) or right.reasons != ("detached_from_body",)
                or left.block.link_ratio or right.block.link_ratio or not 0.5 < source.block.link_ratio < 1
                or first.reasons != ("prose",) or second.reasons != ("prose",)
                or any(j in blocked for j in (i, i + 1, i + 2, i + 4, i + 5))
                or any(recovered.get(j) != why for j in (i + 4, i + 5))
                or not _ATTRIBUTION.fullmatch(source.block.text) or word_count(source.block.text) < 3):
            continue
        for d in (title, left, right, source, first, second):
            b = d.block
            m = b.article
            if (not m or b.region != "article" or (m.scope, m.main) != (owner.scope, owner.main)
                    or d.masks or d.review_spans or b.literal_spans or b.math_images or b.notation
                    or (d is not title and b.kind != "paragraph") or m.box or m.interactive or m.widget
                    or m.paper or m.publication or m.figure or m.page_form or "corrupt" in d.evidence
                    or m.hint != ("article_caption" if d is source else "")
                    or len(b.text) > (1600 if d is first or d is second else 180)
                    or _estimate_pitch(b.text) or mask(b.text)[1]):
                break
        else:
            if _matching_estimates(title.block.text, left.block.text, right.block.text, first.block.text):
                yield i + 1


_FAQ = re.compile(r"(?:frequently asked questions|faqs?|sık(?:ça)? sorulan sorular|sss)[:：]?", re.I)
_QUESTION = re.compile(
    r"^(?:what|when|where|why|which|who|how|can|does|do|is|are)\b|"
    r"\b(?:nasıl|neden|ne|hangi|kim|nerede|kaç|m[ıiuü](?:d[ıiuü]r)?)\b", re.I,
)
_TOGGLE = re.compile(
    r"(?:(?:collapse(?:d)?|expand(?:ed)?)(?: all)? ?){1,2}|(?:tümünü|hepsini) (?:aç|kapat|göster|gizle)", re.I,
)


def _faq_rows(rows: list[_Observed], found: dict[int, str], blocked: set[int]) -> Iterator[int]:
    """Connect questions to their own visible answers beyond an interruption."""
    for previous in found:
        i = previous + 1
        if i + 4 >= len(rows) or rows[i].block.kind != "heading" or not _FAQ.fullmatch(rows[i].block.text):
            continue
        owner = _owner(rows[i])
        if (not owner or not owner[0] or owner[2] != "article" or i in blocked
                or not _ordinary(rows[i]) or rows[i].block.link_ratio or rows[i].masks
                or any(found.get(j) != "article_across_links" or _owner(rows[j]) != owner
                       or rows[j].block.kind != "paragraph" or rows[j].flags or not rows[j].dense
                       for j in (i - 2, i - 1))):
            continue
        j = i + 1
        control = rows[j].block
        if (control.kind == "paragraph" and control.article and control.article.interactive
                and not control.link_ratio and _owner(rows[j]) == owner and j not in blocked
                and _TOGGLE.fullmatch(control.text)):
            j += 1
        questions, answers = set(), set()
        keep = [i]
        for _ in range(16):
            if j + 1 >= len(rows) or rows[j].block.kind != "heading":
                break
            q, a = rows[j:j + 2]
            b, reply = q.block, a.block
            m = b.article
            if (not m or not m.interactive or m.hint or m.figure or m.widget or m.box or m.publication
                    or m.page_form or m.paper or b.link_ratio or b.literal_spans or b.math_images or b.notation
                    or _owner(q) != owner or j in blocked or q.masks or not 3 <= q.words <= 32
                    or set(q.flags) - {"short", "no_terminal"} or b.text.casefold() in questions
                    or len(b.text) > 240 or mask(b.text)[1] or chapter_prompt(b.text, linked=True)
                    or not (b.text.endswith("?") or _QUESTION.search(b.text))):
                break
            if (j + 1 in blocked or _owner(a) != owner or not _ordinary(a) or a.masks or a.flags or not a.dense
                    or reply.kind != "paragraph" or reply.text in answers or reply.link_ratio >= 0.25
                    or chapter_prompt(reply.text, linked=True) or mask(reply.text)[1]):
                break
            terms = set(re.findall(r"[^\W\d_]{4,}", b.text.casefold()))
            if not terms.intersection(re.findall(r"[^\W\d_]{4,}", reply.text.casefold())):
                break
            questions.add(b.text.casefold())
            answers.add(reply.text)
            keep.extend((j, j + 1))
            j += 2
            # Only cross additional answer text already recovered as ordinary prose.
            while (found.get(j) == "article_across_links" and rows[j].block.kind == "paragraph"
                   and _owner(rows[j]) == owner and rows[j].dense and not rows[j].flags):
                j += 1
        if len(questions) >= 2:
            yield from (k for k in keep if k not in found)


def _short_details(rows: list[_Observed], result: dict[int, str], inside: range,
                   blocked: set[int], counts: Counter[tuple[str, str]], left: int) -> range:
    """Join concise bullets when the surrounding paragraphs were recovered together."""
    owner = _owner(rows[left])
    m = rows[left].block.article
    if not m or not m.paragraph_parent or result[left] != "article_across_links":
        return range(0)

    def safe(i: int) -> bool:
        r = rows[i]
        b = r.block
        return bool(i not in inside and i not in blocked and _owner(r) == owner and _ordinary(r)
                    and not (r.masks or b.link_ratio or mask(b.text)[1] or opening_prompt(b.text))
                    and counts[b.kind, b.text] == 1 and not _LINK_PROMPT.search(b.text)
                    and paper_text(b.text, heading=False))

    start = left
    if not rows[left].block.text.endswith((":", "：")):
        start += 1
        if (rows[start].dense or rows[start].block.kind != "paragraph"
                or not rows[start].block.text.endswith((":", "：")) or rows[start].words > 12):
            return range(0)
    lead = rows[start]
    if (not 3 <= lead.words <= 64 or not safe(start) or reading_label(lead.block.text)
            or preview_label(lead.block.text) or rows[start + 1].block.kind != "list"):
        return range(0)
    i = start + 1
    seen = set()
    words = 0
    while i < len(rows) and rows[i].block.kind == "list":
        r = rows[i]
        key = r.block.text.casefold()
        if (not 3 <= r.words <= 32 or len(r.block.text) > 256 or len(seen) == 12
                or key in seen or not safe(i)):
            return range(0)
        seen.add(key)
        words += r.words
        i += 1
    if len(seen) < 3 or words < 18 or i == len(rows):
        return range(0)
    if i not in result:
        end = rows[i]
        if (end.block.kind != "paragraph" or not 6 <= end.words <= 18 or end.dense
                or end.flags or not safe(i) or end.block.text == lead.block.text):
            return range(0)
        i += 1
    if result.get(i) != result[left]:
        return range(0)
    right = rows[i]
    b = right.block
    if (not right.dense or right.flags or right.masks or b.kind != "paragraph" or mask(b.text)[1]
            or not b.article or b.article.paragraph_parent != m.paragraph_parent or _owner(right) != owner
            or b.text == rows[left].block.text or b.link_ratio >= 0.2 or opening_prompt(b.text)
            or _LINK_PROMPT.search(b.text)):
        return range(0)
    return range(left + 1, i)


def _detail_lists(rows: list[_Observed], result: dict[int, str], inside: range,
                  blocked: set[int]) -> set[int]:
    """Reconnect complete list sentences between two already supported parts of a story."""
    found = set()
    counts = None
    for left in result:
        if left + 3 >= len(rows) or rows[left].block.kind != "paragraph" or not rows[left].dense:
            continue
        owner = _owner(rows[left])
        if not owner or not (owner[0] or owner[1]) or rows[left].masks or left in blocked:
            continue
        if (rows[left + 1].block.kind in {"paragraph", "list"}
                and any(rows[j].block.text.endswith((":", "：")) and rows[j + 1].block.kind == "list"
                        for j in (left, left + 1))):
            if counts is None:
                counts = Counter((r.block.kind, r.block.text) for r in rows)
            found.update(_short_details(rows, result, inside, blocked, counts, left))
        i = left + 1
        seen = set()
        while i < len(rows) and rows[i].block.kind == "list":
            row = rows[i]
            b = row.block
            if (i in blocked or i in inside or len(seen) >= 12 or _owner(row) != owner
                    or not _ordinary(row) or row.flags or row.masks or b.link_ratio >= 0.2
                    or not 15 <= row.words <= 180 or not paper_text(b.text, heading=False)
                    or opening_prompt(b.text) or b.text in seen or mask(b.text)[1]):
                break
            seen.add(b.text)
            i += 1
        if (len(seen) >= 2 and i in result and rows[i].block.kind in {"heading", "paragraph"}
                and _owner(rows[i]) == owner and not rows[i].masks and rows[i].block.text != rows[left].block.text):
            found.update(range(left + 1, i))
    return found


def _edges(rows: list[_Observed], sections: list[int], inside: range, blocked: set[int]) -> set[int]:
    """Identify short text outside a strong, separate article."""
    anchors = [i for i in sections if i in inside and i not in blocked and rows[i].dense
               and not rows[i].flags and _ordinary(rows[i])]
    if len(anchors) < 3 or len({rows[i].block.text for i in anchors}) < 3:
        return set()
    size = sum(len(rows[i].block.text) for i in anchors)
    if size < 500 or not any(
        rows[i].block.kind == "heading" and not rows[i].block.link_ratio
        and rows[i].block.article and rows[i].block.article.hint == "article_title"
        for i in range(max(0, sections[0] - 12), anchors[0])
    ):
        return set()
    result = set()
    for side in (range(inside.start, sections[0]), range(sections[-1] + 1, inside.stop)):
        if not side:
            continue
        fringe = []
        for i in side:
            row = rows[i]
            b = row.block
            if i in blocked or b.region not in {"article", "body", "main"}:
                continue
            if (row.masks or b.kind in {"code", "quote", "table"}
                    or b.literal_spans or b.math_images or b.notation):
                break
            if row.dense and ((b.article and b.article.scope) or (not row.flags and len(b.text) > 400)):
                break
            if b.region in {"body", "main"} and b.link_ratio < 0.52:
                fringe.append(i)
        else:
            if (sum(not rows[i].flags and rows[i].dense for i in fringe) <= 1
                    and sum(len(rows[i].block.text) for i in fringe) * 4 <= size):
                result.update(fringe)
    return result


def closing_fields(rows: list[_Observed], span: tuple[int, int], blocked: set[int],
                   reviews: dict[int, str]) -> dict[int, str]:
    """Keep a headed list of measurements or consecutive records at the end."""
    end = span[1]
    owner = _owner(rows[end])
    if (not owner or not owner[0] or owner[2] != "article" or end + 1 >= len(rows)
            or end in blocked or not _ordinary(rows[end]) or not rows[end].dense
            or rows[end].flags or rows[end].masks):
        return {}

    def clean(i: int) -> bool:
        row = rows[i]
        return bool(i not in blocked and _owner(row) == owner and _ordinary(row)
                    and not row.block.link_ratio and not row.masks and len(row.block.text) <= 200
                    and not mask(row.block.text)[1] and not opening_prompt(row.block.text)
                    and paper_text(row.block.text, heading=row.block.kind == "heading"))

    # A slide number or a small table can precede the heading. Neither is
    # evidence for keeping the fields, and neither is added to the result.
    start = end + 1
    if reviews.get(start) == "slide_number" and _owner(rows[start]) == owner:
        start += 1
    else:
        if (rows[start].block.kind == "paragraph" and rows[start].words <= 6
                and "no_terminal" in rows[start].flags and clean(start)):
            start += 1
        first = start
        while start < len(rows) and rows[start].block.kind == "table":
            if start - first >= 48 or rows[start].words > 12 or not clean(start):
                return {}
            start += 1
        if first != end + 1 and start == first:
            return {}
    if start + 6 >= len(rows):
        return {}
    head = rows[start]
    if (head.block.kind != "heading" or not head.block.article or not head.block.article.outline
            or not 2 <= head.words <= 16 or not clean(start)):
        return {}
    if not any(i not in blocked and rows[i].dense and not rows[i].flags and _owner(rows[i]) == owner
               and rows[i].block.text != rows[end].block.text for i in range(span[0], end)):
        return {}
    stop = start + 1
    labels = set()
    values = set()
    words = 0
    years = []
    while stop < len(rows) and rows[stop].block.kind == "list":
        row = rows[stop]
        if stop - start > 64 or not 2 <= row.words <= 36 or not clean(stop):
            return {}
        key, sep, value = row.block.text.replace("：", ":").partition(":")
        key = key.casefold().strip()
        value = value.casefold().strip()
        if (not sep or not value or not any(c.isalnum() for c in value)
                or not 1 <= len(key) <= 60 or key in labels):
            return {}
        if len(key) == 4 and key.isascii() and key.isdigit():
            years.append(int(key))
        elif not any(c.isalpha() for c in key):
            return {}
        labels.add(key)
        values.add(value)
        words += row.words
        stop += 1
    if (len(labels) < 6 or len(values) * 2 < len(labels) or words < 32
            or (years and (len(years) != len(labels)
                           or {y - x for x, y in zip(years, years[1:])} not in ({1}, {-1})))):
        return {}
    # If earlier content would remove a duplicate, avoid a partial record.
    added = {(row.block.kind, row.block.text) for row in rows[start:stop]}
    if any((rows[i].block.kind, rows[i].block.text) in added for i in range(start)):
        return {}
    return dict.fromkeys(range(start, stop), "closing_fields")


def expanded_guide(rows: list[_Observed], span: tuple[int, int], blocked: set[int],
                   supported: dict[int, str]) -> dict[int, str]:
    """Use open chapters as boundaries only when they contain the selected prose."""
    first, last = span
    for start in range(max(0, first - 511), last + 1):
        mark = rows[start].block.article
        if (not mark or not mark.expanded_sections or not 3 <= len(mark.expanded_sections) <= 32
                or not first < mark.expanded_sections[-1] <= min(start + 512, len(rows))):
            continue
        result = {}
        owner = _owner(rows[start])
        anchors = set()
        titles = set()
        passages = set()
        for end in mark.expanded_sections:
            if not 2 <= end - start <= 128 or rows[start].block.kind != "heading":
                return {}
            evidence = set()
            safe = []
            headings = []
            words = 0
            dense = set()
            for i in range(start, end):
                r = rows[i]
                b = r.block
                a = b.article
                if (not a or i in blocked or _owner(r) != owner or r.masks
                        or (i in supported and supported[i] != "section_heading")
                        or a.hint or a.widget or a.component or a.interactive or a.publication
                        or a.figure or a.box or a.paper or b.notation or b.math_images):
                    break
                if b.kind == "heading":
                    if b.link_ratio != 1 or not 1 <= r.words <= 24 or len(b.text) > 160:
                        break
                    if (not set(r.flags) - {"short", "link_heavy", "no_terminal"}
                            and any(c.isalpha() for c in b.text) and not _LINK_PROMPT.search(b.text)
                            and not mask(b.text)[1]):
                        headings.append(i)
                elif (b.kind in {"paragraph", "list", "table", "quote"} and b.link_ratio < 0.35
                      and not set(r.flags) - {"short", "no_terminal"}):
                    # Mid-sentence instructions in a guide can name interface actions.
                    if (mask(b.text)[1] or chapter_prompt(b.text, linked=bool(b.link_ratio))
                            or _LINK_PROMPT.match(b.text)):
                        continue
                    words += r.words
                    safe.append(i)
                    if r.dense and b.kind == "paragraph":
                        dense.add(b.text)
                        if first <= i <= last:
                            evidence.add(b.text)
            else:
                if start in headings and (dense or (len(safe) >= 3 and words >= 24)):
                    anchors.update(evidence)
                    if dense:
                        titles.add(rows[start].block.text.casefold())
                        passages.update(dense)
                    for i in safe:
                        if i < first or i > last:
                            result[i] = "expanded_guide"
                    for i in headings:
                        result[i] = "expanded_heading"
            start = end
        if len(titles) >= 3 and len(passages) >= 3 and len(anchors) >= 2:
            return result
    return {}


def opening_procedure(rows: list[_Observed], ds: list[Decision], span: tuple[int, int],
                      blocked: set[int]) -> range:
    """Reconnect a procedure before the first retained section across a linked sentence."""
    first, last = span
    if (first < 7 or ds[first].action != "keep" or ds[first].reasons != ("structured",)
            or rows[first].block.kind != "heading"
            or rows[first].block.link_ratio or ds[first - 1].reasons != ("link_collection",)):
        return range(0)
    owner = _owner(rows[first])
    link, explanation = rows[first - 1], rows[first - 2]
    if (not owner or not explanation.dense or explanation.block.kind != "paragraph"
            or link.block.kind != "paragraph" or not 0.45 <= link.block.link_ratio <= 0.65
            or not 12 <= link.words <= 64 or len(link.block.text) * (1 - link.block.link_ratio) < 32):
        return range(0)
    end = first - 2
    start = end
    while start and end - start < 12 and rows[start - 1].block.kind == "list":
        start -= 1
    if (end - start < 3 or start < 2 or rows[start - 1].block.kind != "paragraph"
            or not 5 <= rows[start - 1].words <= 48 or not rows[start - 1].block.text.endswith(("?", ":", "？", "："))):
        return range(0)
    title = start - 2
    if (rows[title].block.kind != "heading" or not 1 <= rows[title].words <= 15
            or any(d.kept_text for d in ds[:first])):
        return range(0)
    if title and (title_mark := rows[title - 1].block.article) and title_mark.hint == "article_title":
        if (_owner(rows[title - 1]) != owner or rows[title - 1].block.link_ratio
                or rows[title - 1].block.kind != "heading" or title_mark.interactive or title_mark.widget
                or title_mark.publication or title_mark.figure or title_mark.box):
            return range(0)
    elif title or owner[2] == "body":
        return range(0)
    selected = range(title, first)
    texts = set()
    for i in selected:
        r, d = rows[i], ds[i]
        b = r.block
        m = b.article
        if (i in blocked or _owner(r) != owner or not m or m.component or m.hint or m.interactive
                or m.figure or m.publication or m.widget or m.box or m.paper or d.masks or d.review_spans
                or b.literal_spans or b.notation or b.math_images or len(b.text) > 540
                or mask(b.text)[1] or opening_prompt(b.text) or _LINK_PROMPT.search(b.text)
                or b.text.casefold() in texts or b.text.endswith(("...", "…"))):
            return range(0)
        if i != first - 1 and (b.link_ratio or d.reasons != ("detached_from_body",)):
            return range(0)
        if start <= i < end and not 2 <= r.words <= 36:
            return range(0)
        if i >= start and not b.text.endswith((".", "?", "!", "。", "？", "！")):
            return range(0)
        if set(r.flags) - {"short", "no_terminal", "link_heavy"}:
            return range(0)
        texts.add(b.text.casefold())

    def terms(text: str) -> set[str]:
        return set(re.findall(r"[^\W\d_]{4,}", text.casefold()))

    paragraphs = {ds[i].block.text for i in range(first + 1, min(first + 9, last + 1))
                  if _owner(rows[i]) == owner and ds[i].action == "keep" and not ds[i].masks
                  and ds[i].reasons == ("prose",) and rows[i].dense and len(ds[i].block.text) <= 8192}
    if len(paragraphs) < 2 or any(len(d.block.text) <= 540 and d.kept_text.casefold() in texts for d in ds[first:]):
        return range(0)
    evidence = set().union(*(terms(text) for text in paragraphs))
    steps = set().union(*(terms(rows[i].block.text) for i in range(start, end)))
    if (len(steps & evidence) < 3 or len(terms(explanation.block.text) & evidence) < 2
            or len(terms(link.block.text) & evidence) < 2):
        return range(0)
    return selected


def guide_sections(rows: list[_Observed], span: tuple[int, int], blocked: set[int]) -> dict[int, str]:
    """Continue a guide across short linked breaks without widening the entire body."""
    first, last = span
    owner = _owner(rows[last])
    if not owner or not (owner[0] or owner[1]):
        return {}

    def available(j: int) -> bool:
        r = rows[j]
        a = r.block.article
        return bool(a and j not in blocked and _owner(r) == owner and not r.masks
                    and not (a.component or a.hint or a.interactive or a.publication or a.figure
                             or a.widget or a.box or a.paper or r.block.math_images or r.block.notation
                             or r.block.literal_spans))

    if not available(last):
        return {}
    # The usual span may already include the heading before the first link.
    i = last if rows[last].block.kind == "heading" else last + 1
    while i < len(rows) and i <= last + 3 and rows[i].block.kind == "paragraph":
        if not available(i) or "link_heavy" not in rows[i].flags:
            return {}
        i += 1
    if i >= len(rows) or rows[i].block.kind != "heading" or not available(i):
        return {}
    outline = rows[i].block.article.outline
    if not outline:
        return {}
    start = i
    labels, unique = set(), set()
    items = []
    words = 0
    while i < len(rows):
        h = rows[i].block
        if (h.kind != "heading" or not available(i) or h.article.outline != outline
                or not _ordinary(rows[i]) or h.link_ratio or h.text.casefold() in labels
                or not paper_text(h.text, heading=True) or mask(h.text)[1]):
            break
        j = i + 1
        anchors = {}
        section = []
        while j < len(rows) and available(j):
            r = rows[j]
            b = r.block
            if b.kind == "list":
                if mask(b.text)[1]:
                    return {}
                section.append(j)
                if (not r.flags and 6 <= r.words <= 150 and b.link_ratio < 0.35
                        and paper_text(b.text, heading=False)):
                    name = b.text.casefold()
                    if name in unique or name in anchors:
                        return {}
                    anchors[name] = r.words
            elif not (b.kind == "paragraph" and b.link_ratio >= 0.9 and r.words <= 12
                      and j + 1 < len(rows) and rows[j + 1].block.kind == "list"):
                break
            j += 1
        if j < len(rows) and rows[j].block.kind == "list" and _owner(rows[j]) == owner:
            return {}
        if len(anchors) < 3 or 2 * len(anchors) < len(section):
            break
        labels.add(h.text.casefold())
        unique.update(anchors)
        words += sum(anchors.values())
        items.append(i)
        items.extend(k for k in section if paper_text(rows[k].block.text, heading=False))
        i = j
    if len(labels) < 2 or len(unique) < 8 or words < 120:
        return {}
    found = {j: "guide_section" for j in items if j > last}
    # An opening question can be separated from its prose by a linked credit.
    q = first - 2
    if (q >= 0 and first + 1 <= last and start <= first + 8
            and all(available(j) for j in range(q, first + 2)) and not rows[q].flags
            and rows[q].block.kind == "heading" and rows[q].block.article.outline == outline
            and not rows[q].block.link_ratio and rows[q].block.text.rstrip("!！”\"'’»").endswith(("?", "？"))
            and paper_text(rows[q].block.text, heading=True) and not mask(rows[q].block.text)[1]
            and rows[q + 1].block.kind == "paragraph" and rows[q + 1].block.link_ratio >= 0.9
            and rows[q + 1].words <= 12
            and all(rows[j].dense and not rows[j].flags for j in (first, first + 1))):
        found[q] = "guide_section"
    return found


def after_listing(rows: list[_Observed], span: tuple[int, int], blocked: set[int]) -> dict[int, str]:
    """Follow a code expansion label back to the same article's prose."""
    first, last = span
    if last - first < 2 or last + 3 >= len(rows) or rows[last].block.kind != "code":
        return {}
    earlier, before, code, toggle, heading, closing = rows[last - 2:last + 4]
    owner = _owner(before)
    if (not owner or not (owner[0] or owner[1]) or not before.block.article
            or not (parent := before.block.article.paragraph_parent)
            or code.words < 8 or code.block.link_ratio
            or toggle.block.kind != "paragraph" or toggle.block.link_ratio or toggle.block.literal_spans
            or toggle.block.text.casefold() not in CONTINUATION_LABELS
            or heading.block.kind != "heading" or not 2 <= heading.words <= 20
            or not _ordinary(heading) or heading.block.link_ratio or len(heading.block.text) > 160
            or reading_label(heading.block.text) or preview_label(heading.block.text)):
        return {}
    for i in range(last - 2, last + 4):
        r = rows[i]
        b, m = r.block, r.block.article
        if (not m or i in blocked or _owner(r) != owner or r.masks
                or m.component or m.hint or m.publication or m.widget or m.figure or m.paper or m.box
                or b.notation or b.math_images):
            return {}
        if i == last or i == last + 1:
            continue
        if (m.interactive or mask(b.text)[1] or opening_prompt(b.text) or _LINK_PROMPT.search(b.text)):
            return {}
        if i != last + 2 and (b.kind != "paragraph" or m.paragraph_parent != parent or r.flags):
            return {}
    if (not earlier.dense or not before.dense or earlier.block.text == before.block.text
            or closing.words < 18 or len(closing.block.text) < 96 or closing.block.link_ratio >= 0.52):
        return {}
    expected = {(x.block.kind, x.block.text) for x in (code, heading, closing)}
    if any((rows[i].block.kind, rows[i].block.text) in expected for i in range(last)):
        return {}
    return {last + 2: "after_code_listing", last + 3: "after_code_listing"}


def closing_list(rows: list[_Observed], span: tuple[int, int], blocked: set[int]) -> dict[int, str]:
    """Connect a final list introduced by a sentence ending in a colon."""
    start = span[1] + 1
    if start + 2 >= len(rows):
        return {}
    lead = rows[start]
    b = lead.block
    owner = _owner(lead)
    if (not owner or b.kind != "paragraph" or not b.text.endswith((":", "："))
            or not 5 <= lead.words <= 36 or start in blocked or b.link_ratio or lead.masks
            or not _ordinary(lead) or mask(b.text)[1] or opening_prompt(b.text)
            or not paper_text(b.text, heading=False)):
        return {}
    before = start - 1
    if rows[before].block.kind == "heading" and _owner(rows[before]) == owner and before not in blocked:
        before -= 1
    if (before < span[0] or before in blocked or _owner(rows[before]) != owner
            or not rows[before].dense or rows[before].flags or rows[before].masks):
        return {}
    # Some conclusions are a single nested list. Others have a short heading
    # before every group. Never return a prefix of a list that failed validation.
    pos = start + 1
    grouped = rows[pos].block.kind == "heading"
    groups = items = complete = words = 0
    seen = set()
    while pos < len(rows) and _owner(rows[pos]) == owner:
        if grouped:
            heading = rows[pos]
            h = heading.block
            if h.kind != "heading":
                break
            if (pos in blocked or not _ordinary(heading) or h.link_ratio or heading.masks
                    or not 1 <= heading.words <= 10 or h.text in seen or mask(h.text)[1]
                    or not paper_text(h.text, heading=True)):
                return {}
            seen.add(h.text)
            pos += 1
        first = pos
        while pos < len(rows) and rows[pos].block.kind == "list" and _owner(rows[pos]) == owner:
            row = rows[pos]
            item = row.block
            m = item.article
            if (pos in blocked or not m or m.hint or m.publication or m.figure or m.interactive
                    or m.widget or m.box or item.link_ratio >= 0.25 or item.math_images or item.notation
                    or row.masks or not 3 <= row.words <= 120 or mask(item.text)[1] or item.text in seen
                    or not paper_text(item.text, heading=False)
                    or set(row.flags) - {"short", "no_terminal"}):
                return {}
            seen.add(item.text)
            items += 1
            words += row.words
            complete += "no_terminal" not in row.flags
            pos += 1
            if items > 48 or pos - first > 24:
                return {}
        if pos - first < 2:
            return {}
        groups += 1
        if not grouped:
            break
        if groups > 12:
            return {}
    if (grouped and groups < 2) or words < 24 or complete < 2:
        return {}
    return dict.fromkeys(range(start, pos), "closing_list")


def boundaries(rows: list[_Observed], span: tuple[int, int],
               blocked: set[int]) -> tuple[dict[int, str], set[int]]:
    """Run only for article selection. Scope identifiers never cross documents."""
    inside = range(span[0], span[1] + 1)
    groups = defaultdict(list)
    for i, row in enumerate(rows):
        if key := _owner(row):
            groups[key].append(i)
    recovered = {}
    primary = []
    for key, indices in groups.items():
        if not (indices[0] in inside and indices[-1] in inside):
            recovered.update(_between(rows, indices, inside, blocked, bool(key[0] or key[1])))
        if key[0] and key[2] == "article" and sum(
                i in inside and rows[i].dense and i not in blocked for i in indices
        ) >= 3:
            primary.append(indices)
    if recovered:
        recovered.update(dict.fromkeys(_faq_rows(rows, recovered, blocked), "article_questions"))
        recovered.update(dict.fromkeys(_detail_lists(rows, recovered, inside, blocked), "article_list_context"))
    outside = _edges(rows, primary[0], inside, blocked) if len(primary) == 1 else set()
    return recovered, outside
