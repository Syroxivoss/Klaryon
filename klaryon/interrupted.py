"""Follow a continuous article across controls, repeated sections and short lists."""

from __future__ import annotations

from collections import defaultdict
import re
from typing import TYPE_CHECKING

from .article import paper_text
from .boundaries import _ordinary, _owner
from .contacts import mask
from .editorial import opening_prompt, reading_label, story_label

if TYPE_CHECKING:
    from .quality import _Observed


def _section_level(row: _Observed) -> int:
    b, m = row.block, row.block.article
    if (not m or not m.outline or b.kind != "heading" or b.link_ratio or not _ordinary(row)
            or row.masks or not 1 <= row.words <= 20 or not paper_text(b.text, heading=True)
            or mask(b.text)[1] or opening_prompt(b.text)):
        return 0
    return m.outline[1]


def _description(row: _Observed, *, allow_prompt: bool = False) -> bool:
    b, m = row.block, row.block.article
    return bool(m and not (m.hint or m.interactive or m.figure or m.publication or m.paper
                           or m.widget or m.box or row.masks or b.math_images
                           or b.notation or b.literal_spans)
                and b.kind == "paragraph" and b.link_ratio < 0.5 and len(b.text) <= 2000
                and 12 <= row.words <= 240 and not mask(b.text)[1]
                and (not row.flags or (row.flags == ("no_terminal",) and row.words >= 25)
                     or (allow_prompt and row.flags == ("interface",) and opening_prompt(b.text))))


def _subsections(rows: list[_Observed], inside: range, blocked: set[int]) -> set[int]:
    """A run of similarly structured subsections may outweigh a short final section."""
    right = inside.start
    owner = _owner(rows[right])
    if (not owner or not (owner[0] or owner[1]) or right in blocked
            or not (level := _section_level(rows[right])) or right < 12):
        return set()
    anchors = {rows[i].block.text for i in range(right + 1, min(inside.stop, right + 16))
               if i not in blocked and _owner(rows[i]) == owner and rows[i].dense
               and not rows[i].flags and _ordinary(rows[i]) and not rows[i].masks}
    if len(anchors) < 2:
        return set()

    # Read backwards to the preceding peer heading. Intervening headings
    # must all be direct children in the outline, with no intervening owner.
    start = right - 1
    while start >= max(0, right - 640):
        row = rows[start]
        if start in blocked or _owner(row) != owner:
            return set()
        if row.block.kind == "heading":
            rank = _section_level(row)
            if rank == level:
                break
            if rank != level + 1:
                return set()
        start -= 1
    else:
        return set()
    if start < 2 or start + 1 >= right or _section_level(rows[start + 1]) != level + 1:
        return set()

    # A substantive introduction must establish that this is an article.
    intro = []
    for i in range(start - 1, max(-1, start - 5), -1):
        if i in blocked or _owner(rows[i]) != owner or not _description(rows[i]) or rows[i].flags:
            break
        intro.append(i)
    if len(intro) < 2 or sum(rows[i].dense for i in intro) < 2:
        return set()

    titles = {rows[start].block.text.casefold(), rows[right].block.text.casefold()}
    descriptions = set()
    keep = set()
    i = start + 1
    while i < right:
        heading = rows[i].block.text.casefold()
        if heading in titles or _section_level(rows[i]) != level + 1:
            return set()
        titles.add(heading)
        first = i
        i += 1
        while i < right and _description(rows[i], allow_prompt=True):
            i += 1
        if not 1 <= i - first - 1 <= 3 or "no_terminal" in rows[first + 1].flags:
            return set()
        detail = rows[first + 1].block.text.casefold()
        if detail in descriptions:
            return set()
        descriptions.add(detail)
        if all(paper_text(rows[j].block.text, heading=False) and not opening_prompt(rows[j].block.text)
               for j in range(first + 1, i)):
            keep.update(range(first, i))
        # Exclude all controls, even when they are repeated in every subsection.
        links = i
        while i < right and rows[i].block.link_ratio == 1:
            x, m = rows[i].block, rows[i].block.article
            if (not m or m.figure or m.publication or m.widget or m.hint or m.interactive
                    or x.kind not in {"paragraph", "list"} or x.math_images or x.notation
                    or x.literal_spans or rows[i].masks or rows[i].words > 15
                    or set(rows[i].flags) - {"short", "no_terminal", "link_heavy", "interface"}):
                return set()
            i += 1
        if not 1 <= i - links <= 6:
            return set()
    if len(descriptions) < 3 or sum(rows[j].dense for j in keep) < 3:
        return set()
    keep.add(start)
    keep.update(i for i in intro if paper_text(rows[i].block.text, heading=False)
                and not opening_prompt(rows[i].block.text))
    return keep


def _paragraph(row: _Observed) -> int:
    m = row.block.article
    return m.paragraph_parent if m else 0


def _headline_break(rows: list[_Observed], gap: range, blocked: set[int], parent: int) -> bool:
    """Check a run of linked headlines between paragraphs in the same container."""
    # The main span can include a trailing header when inside an article.
    # Count that label with the following links, leaving its review intact.
    if gap.start >= 2 and gap.start - 1 in blocked:
        mark = rows[gap.start - 1].block.article
        if mark and mark.hint == "article_header":
            gap = range(gap.start - 1, gap.stop)
    if not 4 <= len(gap) <= 14:
        return False
    left, right = gap.start - 1, gap.stop
    owner = _owner(rows[left])
    if not owner or not (owner[0] or owner[1]) or _owner(rows[right]) != owner:
        return False
    for i in (left, right):
        row = rows[i]
        if (i in blocked or not row.dense or row.flags or _paragraph(row) != parent
                or row.block.link_ratio >= 0.25 or not _description(row)
                or opening_prompt(row.block.text) or not paper_text(row.block.text, heading=False)):
            return False

    labels = 0
    titles = set()
    for i in gap:
        row = rows[i]
        b, m = row.block, row.block.article
        if (not m or b.kind != "heading" or (m.scope, m.main) != owner[:2]
                or m.figure or m.interactive or m.publication or m.widget or m.box
                or m.paper or b.literal_spans or b.notation or b.math_images or row.masks
                or len(b.text) > 200 or mask(b.text)[1]):
            return False
        if not b.link_ratio:
            # An explicit article header is already omitted. Only its short
            # label can support the gap. Never recover the header itself.
            if (i in blocked or m.hint) and m.hint != "article_header":
                return False
            if (labels or b.region not in {owner[2], "header"} or i > gap.start + 1
                    or not 1 <= row.words <= 7 or set(row.flags) - {"short", "no_terminal", "peripheral"}
                    or not _suggestions(b.text)):
                return False
            labels += 1
        elif (m.hint or i in blocked or b.region != owner[2] or b.link_ratio != 1 or not 3 <= row.words <= 28
              or set(row.flags) - {"link_heavy", "short", "no_terminal"} or m.self_heading
              or b.text.casefold() in titles):
            return False
        else:
            titles.add(b.text.casefold())
    return len(titles) >= 3 and labels == 1


def _suggestions(text: str) -> bool:
    return story_label(text) or text.casefold().replace("i\u0307", "i").replace("’", "'").rstrip(":：") in {
        "editor's picks", "editors' picks", "editor's choice", "staff picks", "editörün seçtikleri",
        "editörün seçimi", "selección del editor", "choix de la rédaction", "auswahl der redaktion",
    }


def _after_reading(rows: list[_Observed], last: int, blocked: set[int]) -> range:
    """A complete conclusion may follow a separate reading list."""
    owner = _owner(rows[last])
    if (not owner or not (owner[0] or owner[1]) or last in blocked or not rows[last].dense
            or not _ordinary(rows[last]) or rows[last].flags or rows[last].masks):
        return range(0)
    i = last + 1
    if i < len(rows):
        mark = rows[i].block.article
        if (mark and mark.hint == "article_header" and rows[i].words <= 3
                and _owner(rows[i]) == owner and not rows[i].block.link_ratio):
            i += 1
    if (i >= len(rows) or i in blocked or _owner(rows[i]) != owner or not _ordinary(rows[i])
            or rows[i].block.link_ratio or rows[i].block.kind not in {"paragraph", "heading"}
            or not reading_label(rows[i].block.text)):
        return range(0)
    i += 1
    links = set()
    while i < len(rows) and rows[i].block.kind == "list":
        r = rows[i]
        b, m = r.block, r.block.article
        if (i in blocked or _owner(r) != owner or len(links) >= 8 or not m or b.link_ratio < 0.95
                or m.widget or m.hint or m.interactive or m.figure or m.publication or m.paper or m.box
                or b.notation or b.math_images or b.literal_spans or r.masks or len(b.text) > 240
                or mask(b.text)[1] or opening_prompt(b.text) or not 3 <= r.words <= 28
                or set(r.flags) - {"link_heavy", "short", "no_terminal"}
                or b.text.casefold() in links):
            return range(0)
        links.add(b.text.casefold())
        i += 1
    if len(links) < 3 or i >= len(rows):
        return range(0)
    start = i
    parent = _paragraph(rows[start])
    if not parent:
        return range(0)
    distinct = set()
    words = 0
    while i < len(rows) and rows[i].block.kind == "paragraph" and _owner(rows[i]) == owner:
        r = rows[i]
        t = r.block.text
        if (i in blocked or len(distinct) >= 5 or not _ordinary(r) or r.flags or r.masks
                or not 6 <= r.words <= 180 or not paper_text(t, heading=False) or mask(t)[1]
                or opening_prompt(t) or t in distinct or r.block.link_ratio >= 0.2
                or (_paragraph(r) != parent and (r.dense or _paragraph(r)))):
            return range(0)
        distinct.add(t)
        words += r.words
        i += 1
    if (len(distinct) < 2 or not rows[start].dense or not rows[i - 1].dense
            or _paragraph(rows[i - 1]) != parent or words < 60):
        return range(0)
    return range(start, i)


def _playback(rows: list[_Observed], gap: range) -> bool:
    """Require a player control and a playlist, not just links to more stories."""
    if not 5 <= len(gap) <= 32:
        return False
    control = shared = False
    links = 0
    for i in gap:
        row = rows[i]
        b, m = row.block, row.block.article
        if (not m or m.hint not in {"", "article_share"} or b.kind not in {"paragraph", "list"}
                or m.paper or m.publication or m.figure or row.masks or b.notation or b.math_images
                or b.literal_spans or row.dense or row.words > 18 or len(b.text) > 180):
            return False
        links += b.link_ratio == 1
        if m.hint == "article_share" or (m.widget and m.widget[0] == "share_bar"):
            shared = True
        elif (m.interactive and not b.link_ratio and b.text.casefold() in {
            "cc", "subtitles", "captions", "closed captions", "alt yazı", "altyazı", "sous-titres",
            "subtítulos", "untertitel", "mute", "unmute", "play video", "pause video",
        }):
            control = True
    return links >= 3 and control and shared


_CONTINUATION = {
    "article continues below", "story continues below", "text continues below",
    "yazı aşağıda devam ediyor", "haber aşağıda devam ediyor",
    "la suite de l’article ci-dessous", "der artikel geht unten weiter",
    "el artículo continúa abajo", "la historia continúa abajo",
}
_SHARING = {
    "share", "share this", "share this story", "share this article", "share this post",
    "paylaş", "yazıyı paylaş", "haberi paylaş", "compartir", "compartir este artículo",
    "teilen", "artikel teilen", "partager", "partager cet article",
}


def _aside_break(rows: list[_Observed], gap: range, owner: tuple[int, int, str]) -> bool:
    """An explicit continuation marker followed by a separate sidebar of links."""
    if not 5 <= len(gap) <= 18:
        return False
    marker = ""
    links = set()
    heading = False
    for i in gap:
        row = rows[i]
        b, m = row.block, row.block.article
        if (not m or (m.scope, m.main) != owner[:2] or m.interactive or m.box
                or m.hint not in {"", "article_share"}
                or m.figure or m.paper or m.publication or m.widget or row.masks or b.literal_spans
                or b.math_images or b.notation or len(b.text) > 220 or mask(b.text)[1]):
            return False
        text = b.text.casefold().rstrip(":.…").replace("'", "’")
        if b.region == owner[2]:
            if (i > gap.start + 1 or heading or links or m.hint or b.kind != "paragraph" or b.link_ratio
                    or text not in _CONTINUATION or (marker and text != marker)):
                return False
            marker = text
        elif b.region != "aside" or not marker:
            return False
        elif b.kind == "heading":
            label, marker_char, suffix = text.partition("#")
            if heading or label.rstrip(": ") not in _SHARING:
                return False
            if marker_char and (not b.link_ratio or not suffix.isalnum() or len(suffix) > 32):
                return False
            heading = True
        elif b.kind in {"list", "paragraph"} and b.link_ratio == 1 and row.words:
            links.add(text)
        else:
            return False
    return heading and len(links) >= 3


def _opening_break(rows: list[_Observed], gap: range, blocked: set[int], parent: int) -> str:
    """Require unlinked opening prose with a strong anchor immediately after a break."""
    left, right = gap.start - 1, gap.stop
    lead, body = rows[left], rows[right]
    owner = _owner(lead)
    if (not owner or not (owner[0] or owner[1]) or _owner(body) != owner or right in blocked
            or _paragraph(body) != parent or body.flags or not body.dense or not _description(body)
            or not paper_text(body.block.text, heading=False) or opening_prompt(body.block.text)
            or body.block.link_ratio >= 0.25 or lead.block.link_ratio or not lead.dense
            or lead.words < 16 or len(lead.block.text) < 90):
        return ""
    if _aside_break(rows, gap, owner):
        return "article_across_aside"
    # A short introduction needs a direct transition from the playlist to prose.
    if (lead.words < 25 and rows[gap[-1]].block.link_ratio == 1 and _playback(rows, gap)
            and all(_owner(rows[i]) == owner and not mask(rows[i].block.text)[1] for i in gap)):
        return "article_across_player"
    return ""


def _ad_break(rows: list[_Observed], gap: range) -> bool:
    return 1 <= len(gap) <= 2 and all(
        not rows[i].masks and not rows[i].block.link_ratio and "interface" in rows[i].flags
        and rows[i].block.text.casefold() in {"advertisement", "reklam", "advertising"}
        for i in gap
    )


def _short_list(rows: list[_Observed], i: int, end: int, blocked: set[int]) -> int:
    lead = rows[i]
    b = lead.block
    if (i in blocked or not _description(lead) or not lead.dense or not b.text.endswith((":", "："))
            or b.link_ratio >= 0.2 or not paper_text(b.text, heading=False) or opening_prompt(b.text)):
        return i
    names = set()
    j = i + 1
    while j < end and rows[j].block.kind == "list":
        row = rows[j]
        t = row.block.text
        if (j in blocked or not _ordinary(row) or row.masks or row.block.link_ratio
                or not 2 <= row.words <= 24 or len(names) == 12 or t in names or mask(t)[1]
                or not paper_text(t, heading=False) or opening_prompt(t)):
            return i
        names.add(t)
        j += 1
    return j if len(names) >= 3 else i


def _lists(rows: list[_Observed], gap: range, blocked: set[int], parent: int) -> set[int]:
    """At least two separate lists, each introduced in prose and followed by a conclusion."""
    if not 9 <= len(gap) <= 48:
        return set()
    found = set()
    sections = set()
    links = last_parent = 0
    i = gap.start
    while i < gap.stop:
        row = rows[i]
        b, m = row.block, row.block.article
        if (i not in blocked and b.link_ratio == 1 and b.kind in {"heading", "paragraph"} and m
                and not (m.hint or m.figure or m.widget or m.paper or m.publication or b.math_images
                         or b.literal_spans or b.notation or row.masks)
                and row.words <= 14 and len(b.text) <= 144):
            links += 1
            if links > 6:
                return set()
            i += 1
            continue
        j = _short_list(rows, i, gap.stop, blocked)
        if j == i or not links or b.text in sections or not _paragraph(row):
            return set()
        last_parent = _paragraph(row)
        sections.add(b.text)
        found.update(range(i, j))
        i, links = j, 0
    if links or len(sections) < 2 or last_parent != parent:
        return set()
    return found


def _phrases(text: str) -> set[tuple[str, str, str]]:
    words = re.findall(r"\w+", text.replace("İ", "i").casefold())
    return {p for p in zip(words, words[1:], words[2:])
            if sum(map(len, p)) >= 9 and len(set(p)) == 3 and any(len(w) >= 4 and w.isalpha() for w in p)}


def _across_controls(rows: list[_Observed], span: tuple[int, int], blocked: set[int]) -> int | None:
    """Match a lone opening summary across an interactive sidebar to a later section."""
    first, last = span
    title = rows[first]
    owner = _owner(title)
    if (first < 8 or first in blocked or not owner or not owner[0] or owner[2] != "article"
            or title.block.kind != "heading" or not _ordinary(title) or title.block.link_ratio
            or not 3 <= title.words <= 20 or title.masks or len(title.block.text) > 160):
        return None
    start = 0
    while start < first and _owner(rows[start]) != owner:
        start += 1
    if not 2 < first - start <= 192 or rows[start].block.kind != "heading" or start in blocked:
        return None
    intro = rows[start + 1]
    if (start + 1 in blocked or _owner(intro) != owner or not _ordinary(rows[start])
            or rows[start].block.link_ratio or not _paragraph(intro) or not _description(intro)
            or intro.flags or intro.block.link_ratio or not intro.dense or intro.words < 32
            or not paper_text(intro.block.text, heading=False) or opening_prompt(intro.block.text)):
        return None
    controls = links = 0
    i = start + 2
    while i < first and rows[i].block.region == "aside":
        row = rows[i]
        mark = row.block.article
        if (not mark or mark.scope != owner[0] or row.dense or row.block.kind not in {"list", "paragraph"}):
            return None
        controls += mark.interactive
        links += row.block.link_ratio >= 0.52
        i += 1
    if controls < 2 or links < 2 or first - i > 48:
        return None
    # An intervening short menu or disclosure never becomes part of the body.
    if any(_owner(rows[j]) != owner or rows[j].words > 40 for j in range(i, first)):
        return None
    phrases = _phrases(title.block.text) & _phrases(intro.block.text)
    if phrases:
        corroborated = set()
        seen = {tuple(re.findall(r"\w+", intro.block.text.casefold()))}
        for j in range(first + 1, min(last + 1, first + 9)):
            row = rows[j]
            if (j in blocked or not row.dense or row.flags or _owner(row) != owner
                    or not _paragraph(row) or not _description(row) or row.block.text == intro.block.text):
                continue
            key = tuple(re.findall(r"\w+", row.block.text.casefold()))
            if key in seen:
                continue
            seen.add(key)
            common = phrases & _phrases(row.block.text)
            if common & corroborated:
                return start + 1
            corroborated.update(common)
    return None


def interrupted(rows: list[_Observed], span: tuple[int, int], blocked: set[int]) -> dict[int, str]:
    """Use only the local parents of paragraphs that established the selected body."""
    first, last = span
    inside = range(first, last + 1)
    recovered = dict.fromkeys(_subsections(rows, inside, blocked), "article_subsection")
    if (summary := _across_controls(rows, span, blocked)) is not None:
        recovered[summary] = "summary_across_controls"
    parents = defaultdict(set)
    for i in inside:
        row = rows[i]
        if (i not in blocked and row.dense and not row.flags and _ordinary(row)
                and not row.masks and (parent := _paragraph(row))):
            parents[parent].add(row.block.text)
    if not parents:
        return recovered
    if len(parents.get(_paragraph(rows[last]), ())) >= 2:
        recovered.update(dict.fromkeys(_after_reading(rows, last, blocked), "after_reading_list"))

    for edge, offsets in ((first, range(first - 2, max(-1, first - 34), -1)),
                          (last, range(last + 2, min(len(rows), last + 50)))):
        for i in offsets:
            row = rows[i]
            parent = _paragraph(row)
            if not parent or len(parents.get(parent, ())) < 2:
                continue
            text = row.block.text
            if (i in blocked or i in recovered or row.flags or not _description(row)
                    or not paper_text(text, heading=False) or opening_prompt(text)
                    or text in parents[parent]):
                continue
            gap = range(i + 1, edge) if i < first else range(edge + 1, i)
            if i < first and (signal := _opening_break(rows, gap, blocked, parent)):
                recovered[i] = signal
                continue
            if row.words < 25:
                continue
            if _headline_break(rows, gap, blocked, parent):
                recovered[i] = "article_across_headlines"
                continue
            owner = _owner(row)
            if not owner or _owner(rows[edge]) != owner or any(_owner(rows[j]) != owner for j in gap):
                continue
            if i < first and _playback(rows, gap):
                recovered[i] = "article_across_player"
            elif _ad_break(rows, gap):
                recovered[i] = "article_across_ad"
            elif i > last and (items := _lists(rows, gap, blocked, parent)):
                recovered.update(dict.fromkeys(items | {i}, "article_list_series"))
    return recovered
