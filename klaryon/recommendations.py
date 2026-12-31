"""Identify labeled story recommendations surrounded by confirmed article text."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
import re
from typing import TYPE_CHECKING

from .contacts import mask
from .editorial import _date_stamp, _dateline, preview_label, story_label
from .sentences import has_number_or_negation
from .types import AD_LABELS, Block
from .units import word_count

if TYPE_CHECKING:
    from .quality import Decision, _Observed


_INVITE = re.compile(
    r"(?:don['’]t miss|do not miss|you may have missed|recommended for you|"
    r"bunları kaçırmayın|kaçırmayın|sizin için seçtiklerimiz|no te pierdas|à ne pas manquer)"
    r"[ :：!]*", re.I,
)
_QUESTION = re.compile(
    r"(?:(?:what|which) (?:other )?(?:[\w’'-]{1,32} ){0,8}(?:reviews|stories|articles|posts) "
    r"(?:can|should) I read|where can I read (?:more|other) (?:reviews|articles|stories)|"
    r"başka hangi (?:yazıları|haberleri|incelemeleri) okuyabilirim)[?？]", re.I,
)
_CUE = re.compile(
    r"^(?:read (?:this|our|more|the)|see (?:how|what|our)|details (?:on|about)|"
    r"find out (?:why|more|how)|learn more|discover (?:how|why)|"
    r"daha fazlası|ayrıntılar|incelememiz|nasıl)\b", re.I,
)
_REFERENCE = re.compile(r"(?:\bdoi\b|\bisbn\b|https?://|^\s*\[\d+\]|\bet al\.)", re.I)
_OFFER = re.compile(
    r"\b(?:click here to (?:start|begin|claim|get|activate)|start your|try (?:it|our))\b"
    r"[^.!?]{0,56}\b(?:trial|free access|subscription)(?: now| today)?[.!]$", re.I,
)
_FEED = re.compile(
    r"get (?:the )?latest (?:[\w-]{1,24} ){0,3}(?:news|analysis|updates) "
    r"from [\w’'-]+(?: [\w’'-]+){0,3}[!?.]", re.I,
)


def _plain(row: _Observed) -> bool:
    b, m = row.block, row.block.article
    return bool(m and (m.scope or m.main) and b.region in {"article", "main"}
                and not (m.interactive or m.hint or m.publication or m.figure or m.widget or m.paper
                         or m.box or b.math_images or b.notation or b.literal_spans or row.masks)
                and len(b.text) <= 600 and not mask(b.text)[1])


def _same(x: _Observed, y: _Observed) -> bool:
    a, b = x.block, y.block
    return bool(a.article and b.article and a.region == b.region
                and (a.article.scope, a.article.main) == (b.article.scope, b.article.main))


def mark_preview(blocks: list[Block], start: int, target: str, numbers: dict[str, int]) -> None:
    """Remember only an opaque destination and a closed heading/summary pair."""
    if len(blocks) != start + 2 or len(numbers) >= 256:
        return
    head, body = blocks[start:]
    m, n = head.article, body.article
    if (not m or not n or m.box or n.box or m.headline_target
            or head.kind != "heading" or body.kind != "paragraph"
            or head.link_ratio < 0.98 or body.link_ratio or head.region != body.region
            or (m.scope, m.main, m.figure) != (n.scope, n.main, n.figure)):
        return
    number = numbers.setdefault(target, len(numbers) + 1)
    blocks[start] = replace(head, article=replace(m, headline_target=number, box=("story_card", 2)))


def _visible_end(rows: list[_Observed]) -> int:
    end = len(rows)
    while end and rows[end - 1].block.region in {"nav", "aside", "footer"}:
        end -= 1
    return end


def clipped_stories(rows: list[_Observed], decisions: list[Decision], blocked: set[int]) -> range:
    """Short excerpts clipped to a common length and followed by the same reading link."""
    end = _visible_end(rows)
    first = end
    lengths = []
    labels, titles, summaries, scopes = set(), set(), set(), set()
    while first >= 3:
        link = rows[first - 1]
        b, m = link.block, link.block.article
        if not m or not m.scope or b.kind != "paragraph" or b.link_ratio < 0.95:
            break
        i = first - 1
        while i > 0 and first - i <= 4 and _same(rows[i - 1], link):
            i -= 1
        if first - i not in {3, 4} or m.scope in scopes or len(scopes) >= 16:
            return range(0)
        head, excerpt = rows[first - 3:first - 1]
        if (len(b.text) > 80 or not 1 <= link.words <= 6 or head.block.kind != "heading"
                or head.block.link_ratio < 0.95
                or not 2 <= head.words <= 26 or excerpt.block.kind != "paragraph" or excerpt.block.link_ratio
                or not 8 <= excerpt.words <= 65 or not 60 <= len(excerpt.block.text) <= 360
                or excerpt.flags != ("no_terminal",) or _REFERENCE.search(excerpt.block.text)):
            return range(0)
        if first - i == 4 and (rows[i].block.kind != "paragraph" or rows[i].words > 14
                               or rows[i].block.link_ratio or "no_terminal" not in rows[i].flags):
            return range(0)
        for j in range(i, first):
            row = rows[j]
            x, a = row.block, row.block.article
            title = j == first - 3 and a and a.hint == "article_title"
            if (not a or x.region != "article" or (not title and (j in blocked or a.hint))
                    or len(x.text) > 360 or row.masks or x.literal_spans or x.math_images
                    or x.notation or mask(x.text)[1]
                    or a.widget or a.interactive or a.box or a.paper or a.publication or a.figure
                    or set(row.flags) - {"short", "no_terminal", "link_heavy"}):
                return range(0)
        scopes.add(m.scope)
        labels.add((first - i, b.text.casefold()))
        titles.add(head.block.text.casefold())
        summaries.add(excerpt.block.text.casefold())
        lengths.append(len(excerpt.block.text))
        first = i
    if (len(labels) != 1 or not 3 <= len(titles) == len(scopes) == len(summaries)
            or max(lengths) - min(lengths) > 3):
        return range(0)

    # A heading and standfirst in the outer main region may introduce the series.
    if first >= 3:
        control, heading, intro = rows[first - 3:first]
        m = heading.block.article
        if (m and m.main and not m.scope and m.outline and m.outline[0] == _parent(intro)
                and _same(control, heading) and _same(heading, intro) and "interface" in control.flags
                and control.words <= 5 and heading.block.kind == "heading" and heading.words <= 12
                and intro.block.kind == "paragraph" and intro.words <= 32 and intro.dense
                and all(j not in blocked and _plain(rows[j]) and not rows[j].block.link_ratio
                        and not has_number_or_negation(rows[j].block.text) for j in (first - 2, first - 1))):
            first -= 2
    j = first - 1
    if j >= 0 and "interface" in rows[j].flags and rows[j].words <= 5:
        j -= 1
    if j < 0:
        return range(0)
    final = rows[j]
    m = final.block.article
    if not m or not m.scope or m.scope in scopes:
        return range(0)
    prose = set()
    while j >= 0 and _same(rows[j], final):
        r = rows[j]
        if j not in blocked and _anchor(r, decisions[j]) and _plain(r):
            prose.add(r.block.text)
            if len(prose) >= 3:
                return range(first, end)
        j -= 1
    return range(0)


def closing_cards(rows: list[_Observed], blocked: set[int]) -> range:
    """Recognize an independent story followed by several separate linked teasers."""
    end = _visible_end(rows)
    first = end
    targets, titles, summaries = set(), set(), set()
    while first >= 2:
        head, body = rows[first - 2:first]
        m = head.block.article
        if not m or m.box != ("story_card", 2):
            break
        if (end - first >= 32 or first - 2 in blocked or first - 1 in blocked or not m.headline_target
                or not _same(head, body) or not _same(head, rows[end - 1])
                or not (2 <= head.words <= 22 and 12 <= body.words <= 100)
                or not body.dense or body.flags or _REFERENCE.search(body.block.text)
                or set(head.flags) - {"link_heavy", "short", "no_terminal"}):
            return range(0)
        for row in (head, body):
            b = row.block
            a = b.article
            if (not a or a.hint or a.widget or a.publication or a.component or a.interactive
                    or a.paper or b.literal_spans or b.notation or b.math_images
                    or row.masks or mask(b.text)[1]):
                return range(0)
        targets.add(m.headline_target)
        titles.add(head.block.text.casefold())
        summaries.add(body.block.text.casefold())
        first -= 2
    if not (3 <= len(targets) == len(titles) == len(summaries) == (end - first) // 2 <= 16):
        return range(0)
    # A rejected card must not turn into evidence for a shorter suffix.
    if (first >= 2 and rows[first - 2].block.kind == "heading"
            and rows[first - 2].block.link_ratio >= 0.9 and rows[first - 1].block.kind == "paragraph"):
        return range(0)
    prose = {}
    for j in range(first - 1, -1, -1):
        r = rows[j]
        if (j not in blocked and r.dense and not r.flags and not r.block.link_ratio
                and r.block.kind == "paragraph" and _same(r, rows[first]) and _plain(r)):
            prose[r.block.text] = r.words
            if len(prose) >= 2 and sum(prose.values()) >= 60:
                return range(first, end)
    return range(0)


def _parent(row: _Observed) -> int:
    return row.block.article.paragraph_parent if row.block.article else 0


def _anchor(row: _Observed, decision: Decision) -> bool:
    return bool(_parent(row) and row.dense and not row.flags and not row.masks and row.words >= 15
                and decision.action == "keep" and decision.reasons == ("prose",))


def _previews(rows: list[_Observed], ds: list[Decision], first: int, last: int) -> range:
    """Check the whole list and leave incomplete or mixed groups alone."""
    stop = first + 1
    labels = set()
    while stop < len(rows) and rows[stop].block.kind == "list":
        row = rows[stop]
        b = row.block
        if (stop > last or len(labels) == 8 or not _plain(row) or not _same(row, rows[first])
                or not 0.12 <= b.link_ratio < 0.52 or not 10 <= row.words <= 65 or row.flags
                or ds[stop].reasons != ("structured",) or ds[stop].action != "keep"
                or b.text.casefold() in labels or _REFERENCE.search(b.text)):
            return range(0)
        labels.add(b.text.casefold())
        stop += 1
    return range(first, stop) if len(labels) >= 2 else range(0)


def _trial(rows: list[_Observed], ds: list[Decision], section: range, last: int) -> range:
    """Require a linked trial invitation and a feed label backed by separate topic links."""
    i = section.stop
    if i + 1 != last or i + 3 >= len(rows):
        return range(0)
    offer, feed = rows[i].block, rows[i + 1].block
    if (offer.kind != "paragraph" or not 0 < offer.link_ratio < 0.5 or not _OFFER.search(offer.text)
            or feed.kind != "paragraph" or feed.link_ratio or not _FEED.fullmatch(feed.text)
            or ds[i].action != "keep" or ds[i + 1].action != "keep" or rows[i + 1].flags
            or _parent(rows[i]) != _parent(rows[section.start - 1])):
        return range(0)
    if any(not _same(rows[section.start], rows[j]) or not _plain(rows[j]) for j in range(i, i + 4)):
        return range(0)
    for j in (i + 2, i + 3):
        if rows[j].block.kind != "list" or rows[j].block.link_ratio != 1 or ds[j].kept_text:
            return range(0)
    return range(i, i + 2)


def _other_articles(rows: list[_Observed], ds: list[Decision], first: int, last: int) -> range:
    """Recognize a question about further reading followed by linked headings and short teasers."""
    m = rows[first].block.article
    if not m or not m.outline or not _QUESTION.fullmatch(rows[first].block.text):
        return range(0)
    parent, level = m.outline
    if _parent(rows[first - 1]) != parent:
        return range(0)
    i = first + 1
    links = set()
    labels = set()
    while i < last:
        b = rows[i].block
        mark = b.article
        if not mark or mark.outline != (parent, level + 1):
            break
        detail = rows[i + 1].block
        if (not _same(rows[first], rows[i]) or not _same(rows[i], rows[i + 1])
                or not _plain(rows[i]) or not _plain(rows[i + 1]) or len(links) == 8
                or b.kind != "heading" or b.link_ratio != 1 or not mark.section_link
                or not mark.section_link[2] or mark.section_link[2] in links or ds[i].kept_text
                or not 3 <= rows[i].words <= 28 or b.text.casefold() in labels
                or detail.kind != "paragraph" or _parent(rows[i + 1]) != parent or detail.link_ratio
                or not 8 <= rows[i + 1].words <= 45 or not _CUE.match(detail.text)
                or _REFERENCE.search(detail.text) or detail.text.casefold() in labels
                or ds[i + 1].action != "keep" or ds[i + 1].reasons not in {("prose",), ("context",)}):
            return range(0)
        links.add(mark.section_link[2])
        labels.update((b.text.casefold(), detail.text.casefold()))
        i += 2
    if len(links) < 3 or i >= last:
        return range(0)
    next_heading = rows[i].block
    if (not next_heading.article or next_heading.article.outline != m.outline or next_heading.link_ratio
            or not _plain(rows[i]) or ds[i].action != "keep" or _parent(rows[i + 1]) != parent
            or not _anchor(rows[i + 1], ds[i + 1]) or rows[i + 1].block.text == rows[first - 1].block.text):
        return range(0)
    return range(first, i)


_DIRECTORY = re.compile(
    r"(?:(?:the )?editor(?:['’]s|s['’]?) (?:picks|recommendations)|"
    r"editörün (?:seçtikleri|önerileri)|editörlerimizin seçtikleri|la sélection de la rédaction|"
    r"recomendaciones (?:de la redacción|del editor)|empfehlungen der redaktion|"
    r"(?:(?:our|(?:[^\W\d_]{1,24} ){0,3}[^\W\d_]{1,24}['’]s) )?most[- ]read (?:articles|posts|stories|news)"
    r"(?: (?:in|of) (?:19|20)\d\d)?|(?:19|20)\d\d yılının en çok okunan (?:haberleri|yazıları))"
    r"[ :：]*", re.I,
)
_MORE = re.compile(
    r"(?:explore further|read further|daha fazla oku|weiterlesen|pour aller plus loin)[ :：]*", re.I,
)


def _single_label(rows: list[_Observed], ds: list[Decision], i: int, last: int) -> bool:
    """A single story link is separate from a later publication reference."""
    if (i + 2 > last or not _MORE.fullmatch(rows[i].block.text) or not _plain(rows[i + 1])
            or not _same(rows[i], rows[i + 1]) or not _same(rows[i], rows[i + 2])):
        return False
    story = rows[i + 1].block
    citation = rows[i + 2]
    return (story.kind in {"heading", "paragraph"} and not ds[i + 1].kept_text and story.link_ratio == 1
            and 5 <= rows[i + 1].words <= 28 and not _REFERENCE.search(story.text)
            and ds[i + 2].action == "keep" and citation.dense and citation.block.kind == "paragraph"
            and re.match(r"(?:more information|reference|référence|daha fazla bilgi|kaynak)\s*[:：]",
                         citation.block.text, re.I) is not None
            and re.search(r"\b(?:doi|isbn|arxiv)\b", citation.block.text, re.I) is not None)


def _final_directory(rows: list[_Observed], ds: list[Decision], first: int, last: int) -> bool:
    """Ignore a final heading only when all the linked titles have already been excluded."""
    b = rows[last].block
    if (last < first + 2 or last + 3 >= len(rows) or b.kind != "heading" or b.link_ratio
            or ds[last].reasons != ("structured",) or ds[last].action != "keep" or not _plain(rows[last])
            or len(b.text) > 108 or not _DIRECTORY.fullmatch(b.text)
            or re.search(r"\b(?:not|no|never|none|except|unlike|without|no longer)\b", b.text, re.I)
            or any(d.kept_text for d in ds[last + 1:])):
        return False
    anchors = {rows[i].block.text for i in range(max(first, last - 12), last)
               if _anchor(rows[i], ds[i]) and _same(rows[last], rows[i])}
    if len(anchors) < 2:
        return False
    titles = set()
    strong = 0
    for j in range(last + 1, len(rows)):
        row = rows[j]
        item = row.block
        if not _same(rows[last], row):
            break
        if item.kind != "list":
            if row.dense or item.kind in {"quote", "table", "code"}:
                return False
            break
        if (not _plain(row) or len(titles) >= 20 or item.link_ratio < 0.32
                or not 3 <= row.words <= 35 or item.text.casefold() in titles
                or _REFERENCE.search(item.text)):
            return False
        titles.add(item.text.casefold())
        strong += item.link_ratio >= 0.52
    return len(titles) >= 3 and strong >= 3


_RELATION = re.compile(
    r"(?:related(?: (?:reading|story|article))?|read next|more like this|"
    r"ilgili (?:yazı|haber)|benzer (?:yazı|haber)|à lire aussi|también te interesa)[ :：]*", re.I,
)
_COMMENTS = re.compile(r"(?:comments?|replies|posts?|yorum(?:lar)?)\s*:?\s*\d{1,6}", re.I)
_BYLINE = re.compile(r"(?:by|yazan|par|por) [^\W\d_]", re.I)


_STORY_BOX = re.compile(
    r"(?:recommended(?: (?:for you|by (?:our |the )?editors))?|more coverage|"
    r"most[- ]read (?:[^\W\d_]{2,24} ){0,2}(?:news|stories|articles|posts)|"
    r"(?:en )?çok okunan(?:lar| (?:haberler|yazılar))|editörün (?:seçimi|seçtikleri)|"
    r"sizin için seçtiklerimiz|gözden kaçırmayın|bunlar da ilginizi çekebilir|"
    r"ilgili (?:haberler|yazılar)|benzer (?:haberler|yazılar)|related (?:news|articles|stories))"
    r"[ :：]*", re.I,
)
_WEAK_LABEL = re.compile(r"(?:see|bakınız|ayrıca bakınız)[ :：]+", re.I)


_NOTES_SECTION = re.compile(
    r"(?:^|[\s_-])(?:notes|endnotes|footnotes|refs|references|citations|bibliography|"
    r"notlar|dipnotlar|kaynaklar|kaynakça)(?:$|[\s_-])", re.I,
)


def notes_section(fields: dict[str, str]) -> bool:
    """Linked reading in notes and bibliographies needs independent evidence."""
    return any(0 < len(value) <= 512 and _NOTES_SECTION.search(value)
               for value in (fields.get("class", ""), fields.get("id", "")))


def mark_story_box(blocks: list[Block], first: int) -> None:
    """Record only complete, labeled containers made of distinct, fully linked headlines."""
    if not 0 <= first < len(blocks) - 1 or len(blocks) - first > 9:
        return
    head = blocks[first]
    m = head.article
    if (not m or not (m.scope or m.main) or m.box or m.hint or head.link_ratio
            or head.region not in {"article", "main"} or head.kind not in {"heading", "paragraph"}
            or len(head.text) > 72 or not (_STORY_BOX.fullmatch(head.text)
                or _RELATION.fullmatch(head.text) or _WEAK_LABEL.fullmatch(head.text))):
        return
    kind = blocks[first + 1].kind
    # When the parser has marked an explicit reading list, require
    # its independently verified links and retain its other evidence.
    tracked = m.suggestion and kind == "list"
    targets = set()
    titles = set()
    for b in blocks[first:]:
        x = b.article
        if (not x or x.scope != m.scope or x.main != m.main or b.region != head.region
                or x.hint or x.interactive or x.figure or x.widget or x.paper or x.publication or x.box
                or x.page_form or b.literal_spans or b.notation or b.math_images):
            return
        if b is not head:
            if (b.kind != kind or kind not in {"paragraph", "list", "heading"} or b.link_ratio != 1
                    or not 16 <= len(b.text) <= 220 or not 3 <= word_count(b.text) <= 36
                    or _REFERENCE.search(b.text) or mask(b.text)[1] or "://" in b.text):
                return
            if tracked:
                info = x.suggestion
                if (not info or not info[1] or info[0] != m.suggestion[0] or not info[2]
                        or targets.intersection(info[2])):
                    return
                targets.update(info[2])
            elif m.suggestion:
                return
            titles.add(b.text.casefold())
    if len(titles) == len(blocks) - first - 1:
        blocks[first] = replace(head, article=replace(m, box=("story_box", len(titles) + 1)))


def story_labels(rows: list[_Observed], ds: list[Decision], boxes: list[int],
                 span: tuple[int, int]) -> set[int]:
    """Review a stranded label only if every linked title was already excluded."""
    strong = set()
    weak = defaultdict(list)
    echoes = {}
    for i in boxes:
        d = ds[i]
        m = d.block.article
        if (not m or not m.box or m.box[0] != "story_box" or not span[0] < i <= span[1]
                or d.action != "keep" or d.reasons not in {("structured",), ("context",)}
                or set(d.evidence) - {"short", "no_terminal"} or d.masks or d.review_spans):
            continue
        stop = i + m.box[1]
        if (not 2 <= m.box[1] <= 9 or stop > len(ds)
                or any(x.kept_text or x.masks or x.review_spans or x.reasons not in {
                    ("linked_structure",), ("link_collection",), ("block_copy",),
                } for x in ds[i + 1:stop])):
            continue

        def prose(j: int) -> bool:
            return bool(0 <= j < len(rows) and _same(rows[i], rows[j]) and rows[j].dense
                        and not rows[j].flags and rows[j].block.kind == "paragraph" and ds[j].action == "keep"
                        and ds[j].reasons == ("prose",) and not ds[j].masks)

        if (m.box[1] == 2 and _STORY_BOX.fullmatch(d.block.text) and d.block.kind == "heading"
                and stop < span[1] and ds[stop].reasons == ("ui_text",)
                and ds[stop].block.text.casefold() in AD_LABELS and _same(rows[i], rows[stop])):
            key = m.scope, m.main, d.block.text, ds[i + 1].block.text
            echoes[key] = i
            continue
        if (not prose(i - 1) or ds[i - 1].block.text.endswith((":", "："))
                or not (prose(stop) or (prose(i - 2) and i == span[1]))):
            continue
        if m.box[1] >= 3 and _STORY_BOX.fullmatch(d.block.text):
            strong.add(i)
        elif (m.box[1] == 2 and prose(stop) and d.block.kind == "paragraph"
              and rows[i + 1].block.kind == "paragraph" and ds[i - 1].block.text != ds[stop].block.text):
            weak[m.scope, m.main].append(i)
    if echoes:
        # An advertisement alone cannot establish whether a single link is
        # an interruption. Look for the same labeled module after the body.
        for j in range(span[1] + 1, len(ds) - 1):
            m = ds[j].block.article
            if (m and ds[j].reasons == ("block_copy",) and ds[j].block.kind == "heading"
                    and not ds[j].block.link_ratio and ds[j + 1].block.link_ratio == 1
                    and not ds[j + 1].kept_text and _same(rows[j], rows[j + 1])):
                key = m.scope, m.main, ds[j].block.text, ds[j + 1].block.text
                if key in echoes and _same(rows[j], rows[echoes[key]]):
                    strong.add(echoes[key])
    # A bare "See" can point to a real citation. Require a separate explicitly
    # related item in the same story with a different target title.
    for items in weak.values():
        if (2 <= len(items) <= 8 and any(_RELATION.fullmatch(ds[i].block.text) for i in items)
                and len({ds[i + 1].block.text.casefold() for i in items}) == len(items)):
            strong.update(items)
    return strong


def _reading_break(i: int, rows: list[_Observed], reviews: dict[int, str]) -> range:
    """A bold label, a list of linked headlines and a new section in the same outline."""
    b = rows[i].block
    m = b.article
    if (not m or not m.comparison or b.kind != "paragraph" or not _RELATION.fullmatch(b.text)
            or not b.text.endswith((":", "：")) or _parent(rows[i - 1]) != m.comparison[0]
            or not _plain(rows[i]) or i in reviews):
        return range(0)
    j = i + 1
    titles = set()
    while j < len(rows) and rows[j].block.kind == "list":
        r = rows[j]
        x = r.block
        if (len(titles) >= 8 or j in reviews or x.link_ratio != 1 or not 4 <= r.words <= 32
                or not 20 <= len(x.text) <= 200 or _REFERENCE.search(x.text)
                or not _plain(r) or not _same(rows[i], r) or x.text.casefold() in titles):
            return range(0)
        titles.add(x.text.casefold())
        j += 1
    if len(titles) < 2 or j + 1 >= len(rows):
        return range(0)
    head = rows[j].block
    if (head.kind != "heading" or not head.article or not head.article.outline or j in reviews
            or head.article.outline[0] != m.comparison[0] or head.link_ratio
            or not _plain(rows[j]) or not _same(rows[i], rows[j])):
        return range(0)
    for k in (i - 1, j + 1):
        r = rows[k]
        if (not _same(rows[i], r) or k in reviews or not r.dense or r.flags or r.masks
                or r.block.kind != "paragraph" or r.block.text.endswith((":", "："))):
            return range(0)
    return range(i, j) if rows[i - 1].block.text != rows[j + 1].block.text else range(0)


def news_break(i: int, rows: list[_Observed], reviews: dict[int, str]) -> range | tuple[int, ...]:
    """Prevent an independent story strip from splitting article prose."""
    owner = rows[i].block.article
    if not owner or not i:
        return range(0)
    if not owner.box:
        return _reading_break(i, rows, reviews)
    kind, size = owner.box
    if (kind not in {"links", "story_box"} or not 2 <= size <= 9 or i + size >= len(rows)
            or not _STORY_BOX.fullmatch(rows[i].block.text)):
        return range(0)
    stop = i + size
    if size == 2:
        # A single suggestion cannot extend the body on its own. Confirm
        # an adjacent advertising label and an exact repeat after the prose.
        if (kind != "story_box" or stop + 3 >= len(rows) or rows[stop].block.link_ratio
                or rows[stop].block.text.casefold() not in AD_LABELS or not _same(rows[i], rows[stop])
                or not rows[stop + 2].block.article or rows[stop + 2].block.article.box != owner.box
                or rows[stop + 2].block.kind != rows[i].block.kind
                or rows[stop + 2].block.text != rows[i].block.text
                or rows[stop + 3].block.text != rows[i + 1].block.text
                or not _same(rows[i], rows[stop + 2]) or rows[stop + 3].block.link_ratio != 1):
            return range(0)
        stop += 1
    if kind == "links":
        # The link tracker verified distinct targets. Also check for prose.
        if (rows[i].block.link_ratio or owner.hint or owner.interactive
                or any(r.block.kind != "list" or r.block.link_ratio != 1 or not _plain(r)
                       or not 3 <= r.words <= 36 or not _same(rows[i], r) or _REFERENCE.search(r.block.text)
                       for r in rows[i + 1:stop])):
            return range(0)
    parent = _parent(rows[i - 1])
    if (not parent or parent != _parent(rows[stop]) or rows[i - 1].block.text.endswith((":", "："))
            or any(k in reviews or rows[k].masks for k in range(i, stop))):
        return range(0)
    texts = set()
    final = size == 2 or stop + 1 == len(rows) or rows[stop + 1].block.region in {"footer", "nav"}
    # A closed discussion outside the only article is also a structural end.
    # Do not use a comment as a second supporting paragraph for the story.
    if not final:
        after = rows[stop + 1].block.article
        if after and after.box and after.box[0] == "reader_comments":
            end = stop + 1 + after.box[1]
            final = 2 <= after.box[1] <= 256 and (
                end == len(rows) or (end < len(rows) and rows[end].block.region in {"footer", "nav"})
            )
    for start, step in ((i - 1, -1), (stop, 1)):
        edges = [start]
        if step < 0 or not final:
            other = start + step
            if not 0 <= other < len(rows):
                return range(0)
            side = rows[other].block
            mark = side.article
            if (mark and _same(rows[i], rows[other]) and not side.link_ratio
                    and ((side.kind == "heading" and mark.outline and mark.outline[0] == parent and not mark.hint)
                         or mark.box == ("ad_slot", 1))):
                other += step
            if not 0 <= other < len(rows):
                return range(0)
            edges.append(other)
        for j in edges:
            r = rows[j]
            if (not r.dense or r.flags or r.masks or j in reviews or not _same(rows[i], r)
                    or r.block.kind != "paragraph" or _parent(r) != parent or r.block.text in texts):
                return range(0)
            texts.add(r.block.text)
    # The second copy would otherwise survive once the first leaves the text.
    if size == 2:
        return i, i + 1, stop + 1, stop + 2
    return range(i, i + size)


def _teaser(rows: list[_Observed], ds: list[Decision], title: int, excerpt: int) -> bool:
    head, body = rows[title], rows[excerpt]
    a, b = head.block, body.block
    return bool(a.article and not a.article.self_heading and a.link_ratio == 1
                and 2 <= head.words <= 24 and len(a.text) <= 180 and _plain(head)
                and not set(head.flags) - {"link_heavy", "no_terminal", "short"}
                and ds[title].reasons in {("linked_structure",), ("link_collection",)}
                and not ds[title].kept_text and _same(head, body) and not _REFERENCE.search(a.text)
                and b.kind == "paragraph" and not b.link_ratio and _plain(body)
                and 7 <= body.words <= 55 and 40 <= len(b.text) <= 360
                and not set(body.flags) - {"no_terminal"} and not _REFERENCE.search(b.text))


def _related_boxes(rows: list[_Observed], ds: list[Decision], span: tuple[int, int]) -> set[int]:
    """Repeated labels with separate linked titles and short unlinked previews."""
    first, last = span
    groups = defaultdict(list)
    for i in range(first, min(len(rows), last + 9)):
        r = rows[i]
        b, m = r.block, r.block.article
        if not m or not (m.scope or m.main):
            continue
        owner = m.scope, m.main
        if (i + 2 >= len(rows) or b.kind not in {"heading", "paragraph"} or b.link_ratio
                or len(b.text) > 40 or not _RELATION.fullmatch(b.text) or not _plain(r)
                or not _same(r, rows[i + 1]) or rows[i + 1].block.kind != "heading"
                or not _teaser(rows, ds, i + 1, i + 2) or rows[i + 2].flags):
            continue
        groups[owner, b.text.casefold()].append(i)
    if not groups:
        return set()
    # A teaser cannot count as one of its own article's supporting paragraphs.
    bodies = {i + 2 for indices in groups.values() for i in indices}
    anchors = defaultdict(list)
    for i in range(first, last + 1):
        if i not in bodies and _anchor(rows[i], ds[i]):
            a = rows[i].block.article
            if a:
                anchors[a.scope, a.main].append(i)
    found = set()
    for (owner, _), indices in groups.items():
        context = anchors[owner]
        if (not 2 <= len(indices) <= 16 or len(context) < 3 or context[0] >= indices[0]
                or not any(indices[0] < j < indices[-1] for j in context)
                or len({rows[j].block.text for j in context}) < 3
                or len({rows[i + 1].block.text.casefold() for i in indices}) != len(indices)
                or len({rows[i + 2].block.text.casefold() for i in indices}) != len(indices)):
            continue
        prose_parents = {_parent(rows[j]) for j in context}
        for i in indices:
            title = rows[i + 1].block.article
            container = _parent(rows[i + 2]) or (title.outline[0] if title and title.outline else 0)
            if not container or container in prose_parents:
                continue
            if (ds[i + 2].reasons not in {("prose",), ("context",)} or ds[i + 2].action != "keep"
                    or ds[i].reasons not in {("context",), ("structured",), ("block_copy",), ("ui_text",)}):
                continue
            if ds[i].action == "keep":
                found.add(i)
            found.add(i + 2)
            if i + 4 < len(rows):
                count, author = rows[i + 3:i + 5]
                if (ds[i + 3].action == "keep" and not ds[i + 4].kept_text
                        and _same(rows[i], count) and _same(count, author)
                        and count.block.kind == author.block.kind == "paragraph"
                        and _plain(count) and _plain(author) and author.block.link_ratio > 0.5
                        and _COMMENTS.fullmatch(count.block.text) and _BYLINE.match(author.block.text)):
                    found.add(i + 3)
    return found


_CARD_LABEL = re.compile(
    r"(?:(?:suggested|recommended|related|similar) (?:resources|articles|stories|guides|posts)|"
    r"(?:ilgili|benzer|önerilen) (?:kaynaklar|haberler|yazılar|makaleler))[ :：]*", re.I,
)
_CATEGORY = re.compile(r"(?:posted (?:under|in)|filed under|category|kategori)[: ]+\w", re.I)
_SHORT_DATE = re.compile(r"(\d{1,2}[-./]\d{1,2}[-./])(\d{2})")
_DURATION = re.compile(r"[1-9]\d? (?:min(?:ute)?s?\.? read|dk\.? okuma|dakika okuma)", re.I)


def _card_date(row: _Observed) -> bool:
    """Allow short years only inside the repeated card format."""
    b = row.block
    if b.kind != "paragraph" or b.link_ratio or len(b.text) > 10:
        return False
    match = _SHORT_DATE.fullmatch(b.text)
    value = match[1] + "20" + match[2] if match else b.text
    return _date_stamp(value)


def _card_series(rows: list[_Observed], ds: list[Decision], first: int, end: int) -> bool:
    """Check a uniform run of categorized titles or dated previews with reading times."""
    i = first + 1
    dates = _card_date(rows[i])
    times = 0
    titles, summaries = set(), set()
    while i < end:
        if len(titles) == 16 or i + 3 > end:
            return False
        if dates:
            if not _card_date(rows[i]):
                return False
            i += 1
            if (rows[i].block.kind == "paragraph" and not rows[i].block.link_ratio
                    and _DURATION.fullmatch(rows[i].block.text)):
                times += 1
                i += 1
            if i + 3 > end:
                return False
            title, excerpt = i, i + 1
            category = rows[i + 2].block
            if (category.kind != "paragraph" or category.link_ratio or has_number_or_negation(category.text)
                    or not 1 <= rows[i + 2].words <= 12 or len(category.text) > 96
                    or "no_terminal" not in rows[i + 2].flags or _REFERENCE.search(category.text)):
                return False
        else:
            title, excerpt = i, i + 2
            category = rows[i + 1].block
            if (rows[i].block.kind != "heading" or category.kind != "paragraph"
                    or not _CATEGORY.match(category.text) or not 0 < category.link_ratio < 0.9
                    or not 2 <= rows[i + 1].words <= 12 or len(category.text) > 96
                    or has_number_or_negation(category.text) or _REFERENCE.search(category.text)):
                return False
        if (not _teaser(rows, ds, title, excerpt)
                or ds[excerpt].reasons not in {("prose",), ("context",)}):
            return False
        label, summary = rows[title].block.text.casefold(), rows[excerpt].block.text.casefold()
        if label in titles or summary in summaries:
            return False
        titles.add(label)
        summaries.add(summary)
        i += 3
    return len(titles) >= 3 and (not dates or times >= 2)


def _tail_previews(rows: list[_Observed], ds: list[Decision], span: tuple[int, int]) -> set[int]:
    """Only a complete, explicitly labeled suffix can put preview text in review."""
    first, last = span
    stop = end = _visible_end(rows)
    if end - first < 12:
        return set()
    if (rows[end - 2].block.kind == "heading" and not rows[end - 2].block.link_ratio
            and rows[end - 2].block.text.casefold().rstrip(":") in {"tags", "etiketler"}
            and rows[end - 1].block.link_ratio >= 0.9 and not ds[end - 1].kept_text):
        end -= 2
    for i in range(max(first + 3, end - 81), min(last + 1, end - 9)):
        b = rows[i].block
        if (b.kind != "heading" or b.link_ratio or len(b.text) > 68 or not _CARD_LABEL.fullmatch(b.text)
                or ds[i].reasons != ("structured",)):
            continue
        for j in range(i, stop):
            r = rows[j]
            if (r.block.kind not in {"paragraph", "heading"} or not _same(rows[i], r) or not _plain(r)
                    or set(r.flags) - {"short", "no_terminal", "link_heavy"}
                    or ds[j].action == "partial"):
                return set()
        if not _card_series(rows, ds, i, end):
            return set()
        anchors = defaultdict(set)
        for j in range(i - 1, first - 1, -1):
            if _anchor(rows[j], ds[j]):
                key = _parent(rows[j])
                anchors[key].add(rows[j].block.text)
                if len(anchors[key]) == 3:
                    return {j for j in range(i, stop) if ds[j].action == "keep"}
        break
    return set()


_EXPLORE = re.compile(
    r"(?:also in (?:the )?(?:news|headlines)|(?:keep |continue )?exploring (?:this|the) (?:topic|subject)|"
    r"(?:more|other|related) (?:reviews|guides|interviews|features|tutorials|workflows)|"
    r"(?:başka|diğer|ilgili) (?:haberler|makaleler|yazılar)|"
    r"también en las noticias|à lire aussi|auch interessant)[ .:：!]*", re.I,
)


def _card_shape(rows: list[_Observed], ds: list[Decision], start: int, end: int) -> tuple[str, ...]:
    """A single linked title, short publishing details and one retained excerpt."""
    shape = []
    for j in range(start, end):
        row = rows[j]
        x, m = row.block, row.block.article
        if (not m or not m.scope or x.region != "article" or x.kind not in {"paragraph", "heading"}
                or m.hint not in {"", "article_title", "article_metadata"} or m.interactive
                or m.publication or m.figure or m.reading or m.facts or m.self_heading or m.widget or m.box
                or m.paper or m.component
                or x.notation or x.literal_spans or x.math_images or row.masks or ds[j].review_spans
                or len(x.text) > 420 or set(row.flags) - {"short", "no_terminal", "link_heavy"}
                or mask(x.text)[1] or _REFERENCE.search(x.text)):
            return ()
        if j == end - 1:
            if (not row.dense or row.flags or x.link_ratio or x.kind != "paragraph" or m.hint
                    or not 10 <= row.words <= 70 or ds[j].action != "keep" or ds[j].reasons != ("prose",)):
                return ()
            shape.append("clipped" if x.text.endswith(("...", "…")) else "summary")
        elif m.hint != "article_metadata" and x.link_ratio == 1:
            if (not 3 <= row.words <= 26 or len(x.text) > 180 or ds[j].kept_text
                    or ds[j].reasons not in {("linked_structure",), ("link_collection",)}
                    or not any(c.isalpha() for c in x.text)):
                return ()
            shape.append("headline" if x.kind == "heading" and m.hint == "article_title" else "linked")
        elif (x.kind == "paragraph" and m.hint != "article_title" and 1 <= row.words <= 12
              and len(x.text) <= 108 and "no_terminal" in row.flags):
            if m.hint == "article_metadata":
                shape.append("metadata")
            elif not x.link_ratio and _dateline(x.text):
                shape.append("date")
            elif not x.link_ratio and row.words <= 5 and not has_number_or_negation(x.text):
                shape.append("label")
            else:
                return ()
        else:
            return ()
    if shape.count("headline") + shape.count("linked") != 1:
        return ()
    if "linked" in shape and ("date" not in shape or shape[-1] != "clipped"):
        return ()
    return tuple(shape)


def _article_strip(rows: list[_Observed], ds: list[Decision], start: int, stop: int,
                   parent: int, spans: dict[int, list[int]]) -> range:
    """Check every consecutive child story before returning a single review range."""
    titles, summaries = set(), set()
    shape: tuple[str, ...] = ()
    i = start
    while i < stop:
        m = rows[i].block.article
        if not m or not m.scope or m.scope == parent:
            break
        group = spans[m.scope]
        end = group[-1] + 1
        if (group[0] != i or end > stop or end - i != len(group)
                or not 2 <= len(group) <= 6 or len(titles) >= 16):
            return range(0)
        candidate = _card_shape(rows, ds, i, end)
        if not candidate or (shape and candidate != shape):
            return range(0)
        shape = candidate
        index = shape.index("headline" if "headline" in shape else "linked")
        title, summary = rows[i + index].block.text.casefold(), rows[end - 1].block.text.casefold()
        if title in titles or summary in summaries:
            return range(0)
        titles.add(title)
        summaries.add(summary)
        i = end
    if len(titles) < 3:
        return range(0)
    if i == stop:
        return range(start, i) if shape[-1] == "clipped" else range(0)
    # A strip inside a story must return to the original article, not a
    # neighboring publication, before any passage can be set aside.
    following = set()
    for j in range(i, min(i + 12, stop)):
        m = rows[j].block.article
        if not m or m.scope != parent:
            break
        if _anchor(rows[j], ds[j]):
            following.add(rows[j].block.text)
            if len(following) >= 2:
                return range(start, i)
    return range(0)


def _separate_note(rows: list[_Observed], i: int, *, label: bool = False) -> bool:
    x = rows[i].block
    a = x.article
    allowed = {"short", "no_terminal", "interface"} if label else {"short", "no_terminal"}
    return bool(a and not a.scope and x.region in {"main", "body"} and not x.link_ratio
                and x.kind in {"heading", "paragraph", "list"} and not (a.hint or a.box or a.widget or a.component
                or a.interactive or a.publication or a.paper or a.figure or x.math_images
                or x.literal_spans or x.notation or rows[i].masks)
                and not set(rows[i].flags) - allowed
                and len(x.text) <= 180 and not has_number_or_negation(x.text) and not mask(x.text)[1])


def _contact_panel(rows: list[_Observed], ds: list[Decision], start: int) -> bool:
    title, note, link = rows[start:start + 3]
    b = link.block
    if any(re.search(r"\b(?:avoid|except|without|unless|warning)\b", r.block.text, re.I)
           for r in (title, note, link)):
        return False
    return bool(_separate_note(rows, start) and _separate_note(rows, start + 1)
                and title.block.kind == "heading" and note.block.kind == b.kind == "paragraph"
                and title.words <= 16 and note.words <= 28
                and re.match(r"ready to |interested in ", title.block.text, re.I)
                and b.link_ratio == 1 and 2 <= link.words <= 9 and b.article and not b.article.scope
                and not (b.article.hint or b.article.interactive or b.article.publication or b.article.figure
                         or b.article.widget or b.article.box or b.article.component or b.article.paper
                         or b.literal_spans or b.math_images or b.notation or link.masks)
                and not ds[start + 2].kept_text
                and len(b.text) < 96 and _same(title, note) and _same(note, link)
                and not mask(b.text)[1] and not has_number_or_negation(b.text)
                and re.match(r"(?:talk|speak) (?:to|with) |(?:contact|get in touch with) (?:us|our) ",
                             b.text, re.I))


def _adjacent_articles(rows: list[_Observed], ds: list[Decision]) -> set[int]:
    """Skip labeled recommendations, never a page consisting of article cards alone."""
    spans = defaultdict(list)
    for j, row in enumerate(rows):
        m = row.block.article
        if m and m.scope:
            spans[m.scope].append(j)
    if len(spans) < 4:
        return set()
    stop = end = _visible_end(rows)
    if stop >= 3 and _contact_panel(rows, ds, stop - 3):
        stop -= 3
    found = set()
    for group in spans.values():
        start = group[0]
        if not 4 <= start < stop or not 2 <= len(group) <= 6:
            continue
        label = start - 1
        x = rows[label].block
        if (_separate_note(rows, label) and x.kind == "paragraph" and rows[label].words <= 24
                and re.match(r"(?:get|find|discover) more ", x.text, re.I)):
            label -= 1
            x = rows[label].block
        if (len(x.text) > 92 or x.kind not in {"paragraph", "heading"} or x.link_ratio or rows[label].masks
                or has_number_or_negation(x.text) or (x.article and x.article.component)
                or not (story_label(x.text) or _EXPLORE.fullmatch(x.text))
                or not (_plain(rows[label]) or _separate_note(rows, label, label=True))):
            continue
        left = label
        if (_separate_note(rows, left - 1) and _same(rows[left - 1], rows[label]) and rows[left - 1].words <= 4
                and re.fullmatch(r"(?:(?:\w+ ){0,3}blog|comments|yorumlar)", rows[left - 1].block.text, re.I)):
            left -= 1
        parent = rows[left - 1].block.article
        if (not parent or not parent.scope or rows[left - 1].block.region != "article"
                or not ds[left - 1].kept_text or (x.article and x.article.scope not in (0, parent.scope))):
            continue
        if label + 1 < start and not _same(rows[label], rows[label + 1]):
            continue
        prose = {}
        for j in range(left - 1, max(-1, left - 65), -1):
            if not _same(rows[j], rows[left - 1]):
                break
            if _anchor(rows[j], ds[j]):
                prose[rows[j].block.text] = rows[j].words
                if len(prose) >= 3 and sum(prose.values()) >= 100:
                    break
        if len(prose) < 3 or sum(prose.values()) < 100:
            continue
        strip = _article_strip(rows, ds, start, stop, parent.scope, spans)
        if strip:
            right = end if strip.stop == stop else strip.stop
            if all(ds[j].action != "partial" and not ds[j].review_spans for j in range(left, right)):
                found.update(j for j in range(left, right) if ds[j].action == "keep")
    return found


def recommended_stories(rows: list[_Observed], ds: list[Decision], span: tuple[int, int]) -> set[int]:
    """Paired invitations in one article are stronger evidence than a list label alone."""
    first, last = span
    candidates = defaultdict(list)
    found = {last} if _final_directory(rows, ds, first, last) else set()
    found.update(_adjacent_articles(rows, ds))
    found.update(_related_boxes(rows, ds, span))
    found.update(_tail_previews(rows, ds, span))
    for i in range(first + 1, last):
        b = rows[i].block
        if (b.kind not in {"heading", "paragraph"} or b.link_ratio or len(b.text) > 108 or not _plain(rows[i])
                or not _anchor(rows[i - 1], ds[i - 1]) or not _same(rows[i], rows[i - 1])):
            continue
        if b.kind == "paragraph":
            if ds[i].action == "keep" and ds[i].reasons == ("context",) and _single_label(rows, ds, i, last):
                found.add(i)
            continue
        if ds[i].reasons == ("structured",):
            found.update(j for j in _other_articles(rows, ds, i, last) if ds[j].action == "keep")
        if (ds[i].reasons not in {("structured",), ("ui_text",)}
                or not (story_label(b.text) or preview_label(b.text) or _INVITE.fullmatch(b.text))):
            continue
        group = _previews(rows, ds, i, last)
        if group:
            candidates[_parent(rows[i - 1])].append(group)
    for parent, groups in candidates.items():
        for left, right in zip(groups, groups[1:]):
            if (left.stop + 1 >= right.start or right.start - left.stop > 64
                    or not _same(rows[left.start], rows[right.start])
                    or not _anchor(rows[left.stop], ds[left.stop]) or _parent(rows[left.stop]) != parent
                    or rows[left.start].block.text.casefold() == rows[right.start].block.text.casefold()
                    or len({rows[j].block.text for j in (left.start - 1, left.stop, right.start - 1)}) < 3):
                continue
            if (right.stop > last or _parent(rows[right.stop]) != parent
                    or not _anchor(rows[right.stop], ds[right.stop])):
                continue
            labels = [rows[j].block.text.casefold() for group in (left, right)
                      for j in range(group.start + 1, group.stop)]
            if len(set(labels)) != len(labels):
                continue
            for section in (left, right):
                found.update(j for j in section if ds[j].action == "keep")
            found.update(_trial(rows, ds, right, last))
    return found
