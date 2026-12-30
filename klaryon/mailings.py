"""Bounded subscription notices in article and mailing layouts."""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from .appeals import _ACTION
from .contacts import mask
from .sentences import has_number_or_negation

if TYPE_CHECKING:
    from .quality import Decision, _Observed


_RECEIVED = re.compile(
    r"\b(?:you (?:received|are receiving|got) this (?:e-?mail|newsletter|message)|"
    r"bu (?:e-?postayı|iletiyi|bülteni) .{1,72}?(?:aldınız|alıyorsunuz)|"
    r"recibes este (?:correo|boletín)|vous recevez (?:cet e-mail|cette lettre))\b", re.I,
)
_UNSUBSCRIBE = re.compile(
    r"\b(?:unsubscribe|abonelikten (?:çık\w*|ayrıl\w*)|darte de baja|désabonner)\b", re.I,
)
_FORWARDED = re.compile(
    r"(?:was this (?:email|e-mail|issue|newsletter) forwarded to you|"
    r"did someone forward (?:this|you this)(?: (?:e-?mail|newsletter))?(?: to you)?|"
    r"bu (?:bülten|e-?posta) size mi iletildi|bu (?:bülteni|e-?postayı) size biri mi iletti)"
    r"\? (?:sign up|subscribe|join|abone ol\w*|kaydol\w*)\b[^!?.]{0,100}[.!]?", re.I,
)
_THANKS = re.compile(
    r"(?:(?:thanks|thank you) for reading(?: [^.!?]{1,60})?[!.] "
    r"subscribe (?:for free )?to (?:get|receive) (?:our |my )?(?:new posts?|updates?)|"
    r"okuduğunuz için teşekkürler[!.] yeni (?:yazılar\w*|gönderiler\w*) "
    r"[^.!?]{0,42}abone ol(?:un)?)[.!]?", re.I,
)
_PAID = re.compile(
    r"(?:(?:become|join as) a (?:paid|premium) (?:subscriber|member)\b[^!?.]{1,150}:|"
    r"(?:ücretli|premium) (?:üye|abone)\b[^!?.]{1,140}:)", re.I,
)
_TRIAL = re.compile(
    r"(?:(?:start|try) (?:(?:a|your) )?free trial|try (?:it )?for free|"
    r"ücretsiz (?:deneyin|deneme(?:yi)? başlat\w*))[.!]?", re.I,
)
_INCLUDED = re.compile(
    r"(?:what(?: is|['’]s) included (?:in|with) (?:a |your )?(?:paid |premium )?"
    r"(?:membership|subscription)|(?:üyeliğe|aboneliğe) neler dahil)\??", re.I,
)


def _owner(row: _Observed) -> tuple[int, int] | None:
    m = row.block.article
    return (m.scope, m.main) if m and (m.scope or m.main) else None


def _clean(row: _Observed) -> bool:
    b = row.block
    m = b.article
    return bool(m and not (m.hint or m.figure or m.interactive or m.publication or m.widget
                           or m.box or b.literal_spans or b.notation or b.math_images or row.masks)
                and len(b.text) <= 240 and not mask(b.text)[1])


def _tail(rows: list[_Observed], first: int, end: int) -> range:
    """One paid introduction, outline, two controls, benefit heading and short list."""
    if not 8 <= end - first <= 24:
        return range(0)
    title = rows[first].block
    cell = title.article.layout_cell if title.article else 0
    if (not cell or title.kind != "table" or not 0 < title.link_ratio < 0.52
            or not _PAID.fullmatch(title.text) or has_number_or_negation(title.text)):
        return range(0)
    owner = _owner(rows[first])
    for row in rows[first:end]:
        if row.block.region != title.region or _owner(row) != owner or not _clean(row):
            return range(0)
    i = first + 1
    while i < end and rows[i].block.kind == "list" and not rows[i].block.link_ratio:
        if len(rows[i].block.text) > 140 or rows[i].words > 22:
            return range(0)
        i += 1
    if not 2 <= i - first - 1 <= 8 or not 2 <= end - i - 3 <= 12:
        return range(0)
    link, trial, benefits = (r.block for r in rows[i:i + 3])
    if (link.link_ratio != 1 or trial.link_ratio != 1 or link.kind != trial.kind
            or link.kind != "table" or not _ACTION.fullmatch(link.text) or not _TRIAL.fullmatch(trial.text)
            or benefits.kind != "heading" or benefits.link_ratio or not benefits.article
            or benefits.article.layout_cell != cell or not _INCLUDED.fullmatch(benefits.text)):
        return range(0)
    for row in rows[i + 3:end]:
        b = row.block
        if (b.kind not in {"list", "table"} or b.link_ratio or len(b.text) > 120
                or row.words > 18 or b.text.endswith((".", "!", "?")) or has_number_or_negation(b.text)):
            return range(0)
    return range(first, end)


_CREDIT = re.compile(
    r"\b(?:illustration|image|photo|photography|artwork|art|graphics?|görsel|fotoğraf|çizim|"
    r"ilustración|imagen|fotografía|illustrations)\b", re.I,
)


def _mailing_credit(rows: list[_Observed], i: int) -> bool:
    """Check an explicit, separate figure credit before an independently verified mailing."""
    if not 2 <= i < len(rows) - 1:
        return False
    d = rows[i]
    b = d.block
    m = b.article
    return bool(b.kind == "table" and m and m.figure and m.hint == "article_caption"
                and rows[i - 1].block.article and rows[i - 1].block.article.hint == "article_metadata"
                and all(_owner(rows[j]) == _owner(d) and rows[j].block.region == b.region
                        for j in (i - 1, i + 1))
                and rows[i + 1].block.kind == "table" and len(rows[i + 1].block.text) >= 100
                and not (b.link_ratio or b.math_images or b.notation or b.literal_spans or d.masks)
                and d.words <= 7 and len(b.text) <= 72 and not has_number_or_negation(b.text)
                and not mask(b.text)[1] and _CREDIT.search(b.text))


def mailing_reviews(rows: list[_Observed], decisions: list[Decision]) -> dict[int, str]:
    """Require actual article text and independent delivery controls in the same region."""
    if len(rows) < 5:
        return {}
    footers = []
    notices = []
    for i, row in enumerate(rows):
        b = row.block
        if not b.article or not (b.article.scope or b.article.main) or len(b.text) > 560:
            continue
        if (b.region == "footer" and b.kind == "table" and b.article and b.article.layout_cell
                and 0 < b.link_ratio < 0.52 and _UNSUBSCRIBE.search(b.text) and _RECEIVED.search(b.text)):
            footers.append(i)
        if (b.region in {"article", "main"} and b.kind == "paragraph" and not b.link_ratio
                and i + 1 < len(rows) and _THANKS.fullmatch(b.text) and _clean(row)):
            button = rows[i + 1]
            if (button.block.region == "form" and _owner(button) == _owner(row) and button.block.article
                    and button.block.article.interactive and _ACTION.fullmatch(button.block.text)):
                notices.append(i)
    if not footers and not notices:
        return {}
    anchors = {}
    for i, row in enumerate(rows):
        b = row.block
        m = b.article
        if (m and not m.hint and b.region in {"article", "main"} and not row.masks
                and decisions[i].action == "keep" and not row.flags and b.link_ratio < 0.25
                and b.kind in {"table", "paragraph"} and len(b.text) >= 100 and row.words >= 16):
            area = _owner(row), b.region, m.layout_cell
            group = anchors.setdefault(area, {})
            if len(group) < 3:
                group.setdefault(b.text, i)
    result = {}
    for i in notices:
        group = anchors.get((_owner(rows[i]), rows[i].block.region, 0), {})
        if (len(group) >= 3 and max(group.values()) < i and rows[i - 1].dense
                and _owner(rows[i - 1]) == _owner(rows[i])
                and rows[i - 1].block.region == rows[i].block.region):
            result[i] = "article_promotion"
    if len(footers) != 1:
        return result
    end = footers[0]
    footer = rows[end].block.article
    if not end or not footer or _owner(rows[end - 1]) != _owner(rows[end]):
        return result
    area = _owner(rows[end]), rows[end - 1].block.region, footer.layout_cell
    group = anchors.get(area, {})
    if len(group) < 3 or max(group.values()) >= end:
        return result
    for first in range(max(max(group.values()) + 1, end - 24), end - 7):
        if tail := _tail(rows, first, end):
            result.update(dict.fromkeys(tail, "article_promotion"))
            break
    for i in range(1, end - 1):
        b = rows[i].block
        if (b.kind != "table" or not b.article or not 0 < b.link_ratio < 0.52
                or not _FORWARDED.fullmatch(b.text) or not _clean(rows[i]) or has_number_or_negation(b.text)):
            continue
        if all(rows[j].block.article and rows[j].block.kind == "table"
               and (_owner(rows[j]), rows[j].block.region, rows[j].block.article.layout_cell) == area
               and (j == i or (len(rows[j].block.text) >= 70 and decisions[j].action == "keep"))
               for j in (i - 1, i, i + 1)):
            result[i] = "article_promotion"
            if _mailing_credit(rows, i - 2):
                result[i - 2] = "article_caption"
    # The delivery footer shares the layout cell with the byline. It can
    # otherwise prevent the ordinary presentation-table check from running.
    if any(i < end and _owner(rows[i]) == area[0] for i in result):
        title = next((j for j in range(min(group.values()))
                      if rows[j].block.article and rows[j].block.article.layout_cell == area[2]), None)
        if title is not None and title + 1 < end:
            a, b = rows[title].block, rows[title + 1].block
            if (a.article and b.article and a.article.hint == "article_title"
                    and b.article.hint == "article_metadata" and b.article.layout_cell == area[2]
                    and a.region == b.region == area[1] and a.kind == "heading"
                    and _owner(rows[title]) == _owner(rows[title + 1]) == area[0]
                    and b.kind in {"table", "heading"} and len(a.text) <= 240 and len(b.text) <= 120
                    and not (a.literal_spans or a.math_images or b.literal_spans or b.math_images)):
                result[title] = "article_title"
                result[title + 1] = "article_metadata"
    return result
