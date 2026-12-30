"""Recognize named entries in a list explicitly introduced by the surrounding prose."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field, replace
import re
from typing import TYPE_CHECKING
import unicodedata

from .contacts import mask
from .editorial import opening_prompt
from .types import Block

if TYPE_CHECKING:
    from .quality import Decision, _Observed

_PATH = re.compile(r"/(?:[\w-]+/){1,8}[\w-]+/?")
_TERM = re.compile(r"\b[^\W\d_]{4,}\b")
_MENU = re.compile(
    r"\b(?:related|advertis\w*|sponsored|popular|trending|latest|read more|more stories|"
    r"buy now|shop now|add to cart|s’abonner|suscríbete|abonnez|newsletter|subscribe|"
    r"click here|log in|privacy|terms of use|previous|next|menu|menü|home|başka haberler|"
    r"gizlilik|anasayfa|ilgili|popüler|devamını oku|tıkla|son dakika)\b", re.I,
)

_NAVIGATION = re.compile(
    r"(?:^|[\s_-])(?:site[-_]?map|navigation|nav|menu|banners?|categories|links?|popular|"
    r"footer|sidebar|breadcrumb\w*|related|recommend\w*|sponsors?|partners?|tags?|"
    r"menü|kategoriler|bağlantılar|popüler)(?:$|[\s_-])", re.I,
)


def _key(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold().replace("i\u0307", "i")


def directory_container(attrs: dict[str, str]) -> bool:
    label = attrs.get("class", "") + " " + attrs.get("id", "")
    if len(label) > 512:
        return False
    return not _NAVIGATION.search(re.sub(r"(?<=[a-z])(?=[A-Z])", "-", label))


@dataclass(slots=True)
class Directory:
    """Track one flat list of local links. Only the item count may leave the parser."""

    start: int
    depth: int
    count: int = 0
    prefix: str = ""
    names: set[str] = field(default_factory=set)

    def accept(self, depth: int, parent: str, tag: str, attrs: dict[str, str], blocks: int) -> bool:
        if depth == self.depth:
            if (tag != "li" or self.count >= 256 or blocks != self.start + self.count
                    or self.count != len(self.names) or attrs.keys() - {"class", "id", "lang", "dir"}
                    or not directory_container(attrs)):
                return False
            self.count += 1
            return True
        if (depth != self.depth + 1 or parent != "li" or tag != "a" or self.count != len(self.names) + 1
                or attrs.keys() - {"href", "title", "lang", "dir", "rel"}
                or set(attrs.get("rel", "").lower().split()) - {"noopener", "noreferrer"}):
            return False
        target = attrs.get("href", "")
        if len(target) > 512 or not _PATH.fullmatch(target):
            return False
        prefix, name = target.rstrip("/").rsplit("/", 1)
        if self.prefix and prefix != self.prefix:
            return False
        self.prefix = prefix
        self.names.add(_key(name))
        return self.count == len(self.names)

    def finish(self, blocks: list[Block]) -> None:
        if self.count < 6 or self.count != len(self.names) or len(blocks) != self.start + self.count:
            return
        first = blocks[self.start]
        if first.article and all(b.kind == "list" and b.link_ratio == 1 for b in blocks[self.start:]):
            blocks[self.start] = replace(first, article=replace(first.article, directory_size=self.count))


def _eligible(row: _Observed) -> bool:
    b = row.block
    m = b.article
    return bool(m and (m.scope or m.main) and b.region in {"article", "main"}
                and not (m.hint or m.interactive or m.figure or m.widget or m.box or m.publication
                         or m.paper or row.masks or b.literal_spans or b.notation or b.math_images)
                and len(b.text) <= 640 and "\ufffd" not in b.text
                and not (opening_prompt(b.text) or _MENU.search(b.text) or mask(b.text)[1]))


def _names(rows: list[_Observed], ds: list[Decision], first: int, end: int,
           blocked: set[int], selected: set[str]) -> bool:
    if first < 2 or end + 1 >= len(rows) or not 6 <= end - first <= 256:
        return False
    heading, intro = ds[first - 2:first]
    following, prose = ds[end:end + 2]
    a, b, c = heading.block.article, intro.block.article, following.block.article
    # A long list can split off the very last heading and paragraph. Recheck
    # both through the normal prose gates before accepting any of the list.
    tail = (
        end + 2 == len(rows) and first >= 4
        and (previous := ds[first - 3].block.article) and a
        and (previous.scope, previous.main) == (a.scope, a.main)
        and ds[first - 3].reasons == ("prose",) and ds[first - 3].action == "keep"
        and following.reasons == prose.reasons == ("detached_from_body",)
        and rows[end + 1].dense and not rows[end + 1].flags
        and not set(rows[end].flags) - {"short", "no_terminal"}
        and not any(_key(d.block.text) in selected for d in (following, prose))
    )
    attached = (following.action == prose.action == "keep" and prose.reasons == ("prose",))
    if (not a or not b or not c or not a.outline or not b.outline or not c.outline
            or a.outline[0] != b.outline[0] or not 2 <= c.outline[1] <= a.outline[1] <= 4
            or heading.block.kind != "heading" or following.block.kind != "heading"
            or _key(heading.block.text) == _key(following.block.text)
            or min(rows[first - 1].words, rows[end + 1].words) < 12
            or intro.reasons != ("prose",) or not (attached or tail)
            or prose.block.kind != "paragraph" or intro.block.kind != "paragraph"
            or heading.action != "keep" or intro.action != "keep"
            or not intro.block.text.endswith((":", "："))
            or any(d.block.link_ratio for d in (heading, intro, following, prose))):
        return False
    for i in range(first - 2, end + 2):
        m = rows[i].block.article
        if (not m or i in blocked or (m.scope, m.main) != (a.scope, a.main)
                or rows[i].block.region != intro.block.region or not _eligible(rows[i])):
            return False
    topics = set.intersection(*(set(_TERM.findall(_key(d.block.text))) for d in (heading, intro, following)))
    topics.difference_update({"other", "more", "this", "that", "these", "their", "your", "some"})
    if not topics:
        return False
    closing = {_key(following.block.text), _key(prose.block.text)}
    names: set[tuple[str, ...]] = set()
    shared = titled = several = 0
    for j in range(first, end):
        d, row = ds[j], rows[j]
        text = d.block.text
        key = _key(text)
        # Page numbers and punctuation alone cannot distinguish two names.
        name = tuple(re.findall(r"[^\W\d_]+", key))
        if (d.action != "review" or d.reasons != ("linked_structure",) or d.block.kind != "list"
                or d.block.link_ratio != 1 or key in selected or key in closing or not name or name in names
                or set(row.flags) - {"link_heavy", "short", "no_terminal"}
                or not 1 <= row.words <= 12 or not 2 <= len(text) <= 96
                or re.search(r"[@#?!=:]|(?<!\d)/|/(?!\d)|\w\.[a-z]{2,}\b", text, re.I)):
            return False
        names.add(name)
        shared += not topics.isdisjoint(_TERM.findall(key))
        titled += text[0].isupper()
        several += row.words >= 2
    n = len(names)
    return shared * 6 >= n and titled * 4 >= n * 3 and several * 3 >= n * 2


def directory_items(rows: list[_Observed], ds: list[Decision], blocked: set[int],
                    lists: list[tuple[int, int]]) -> Iterator[tuple[int, int]]:
    """Only select complete lists when prose and headings on both sides confirm the topic."""
    selected = {_key(text) for x in ds if (text := x.kept_text) and len(text) <= 640}
    for i, n in lists:
        if _names(rows, ds, i, i + n, blocked, selected):
            yield i, i + n
            selected.update(_key(item.block.text) for item in ds[i:i + n])
