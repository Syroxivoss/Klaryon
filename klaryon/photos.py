"""Corroborate small print in repeating photo layouts using only visible text."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
import re
from typing import TYPE_CHECKING

from .contacts import mask
from .sentences import has_number_or_negation
from .types import Block
from .units import word_count

if TYPE_CHECKING:
    from .quality import Decision, _Observed


_MEDIA = ("img", "image", "photo", "picture")
_PHOTO = frozenset(
    f"{prefix}-{name}" for prefix in ("article", "story", "post", "entry", "gallery", "content", "feature", "lead", "main")
    for name in _MEDIA
) | frozenset(
    f"{name}-{suffix}" for name in _MEDIA for suffix in ("wrap", "wrapper", "frame", "container", "holder", "box")
)
_CREDIT = frozenset(
    f"{name}-{suffix}" for name in ("figure", "image", "photo", "picture", "media")
    for suffix in ("credit", "credits", "attribution")
)
_TERMS = re.compile(r"\w+(?:[-./]\w+)*")
_UNCERTAIN = re.compile(
    r"[!?！？。$€£₺%‰=<>±×÷°]|(?<!\w)[−+-]\d|\d[.,:]\d|\d\s+(?:kg|mg|km|mm|cm|ms|mph|kwh)\b|"
    r"\b(?:yok|değil\w*|hayır|jamais|pas|nunca|sin|nicht|kein\w*)\b",
    re.I,
)
_PREFIX = re.compile(
    r"(?:for|of|on|in|with|showing|using|from|de|du|con|avec|pour) "
    r"(?:(?:the|a|an|la|le|el|un|una|les|los|las) )?(?:(?:new|old|latest|nouveau|nuevo) )?", re.I,
)


def image_holder(tag: str, fields: dict[str, str]) -> bool:
    labels = fields.get("class", "")
    return bool(tag in {"div", "span", "picture", "figure"} and 0 < len(labels) <= 512
                and not _PHOTO.isdisjoint(labels.lower().replace("_", "-").split()))


_CAPTION = frozenset({"imagecaption", "photocaption", "figurecaption", "picturecaption"})
_UNIT = re.compile(
    r"\d\s*(?:ml?|g|[mk]g|cm|mm|km|ms|s|mph|kwh|hz|px|"
    r"met(?:re|er)s?|lit(?:re|er)s?|gram\w*|kilo\w*)\b", re.I,
)


def caption_class(fields: dict[str, str]) -> bool:
    labels = fields.get("class", "")
    return 0 < len(labels) <= 512 and not _CAPTION.isdisjoint(labels.lower().split())


def caption_wording(text: str, *, integers: int) -> bool:
    """Protect measurements, negative statements and longer numerical sequences."""
    return (not _UNCERTAIN.search(text) and not _UNIT.search(text)
            and not has_number_or_negation(re.sub(r"(?<!\d)[0-9]{1,4}(?!\d)", " ", text, count=integers)))


def numbered_caption(block: Block) -> bool:
    """Allow one short integer in a substantial, explicitly labelled alt repeat."""
    mark = block.article
    return bool(mark and not (mark.interactive or mark.page_form or mark.publication or mark.widget
                              or block.notation or block.math_images)
                and word_count(block.text) >= 12 and caption_wording(block.text, integers=1))


_PRINT_CREDIT = re.compile(
    r"(?:(?:PHOTO(?:GRAPH)? BY|FOTOĞRAF[:：]|GÖRSEL[:：]) (?:[A-ZÇĞİÖŞÜ][A-ZÇĞİÖŞÜ’'-]{1,38} ){2,4}"
    r"|(?:SUBMITTED PHOTO|COURTESY PHOTO|ARŞİV FOTOĞRAFI|GÖNDERİLEN FOTOĞRAF) )",
)


def signed_caption(block: Block) -> bool:
    """A complete alt copy can carry a printed credit before the description."""
    m = block.article
    if (not m or not m.scope or block.region != "article" or block.kind != "paragraph"
            or m.interactive or m.page_form or m.publication or m.widget or m.box or m.paper
            or block.notation or block.math_images or block.literal_spans or block.link_ratio
            or not 60 <= len(block.text) <= 240 or not block.text.endswith(".")
            or not 12 <= word_count(block.text) <= 40):
        return False
    match = _PRINT_CREDIT.match(block.text)
    if not match:
        return False
    credit = match[0]
    rest = block.text[match.end():]
    return (credit.isupper() and rest[:1].isupper() and word_count(rest) >= 8
            and ". " not in rest and caption_wording(block.text, integers=2))


def figure_credit(tag: str, fields: dict[str, str]) -> bool:
    labels = fields.get("class", "")
    return bool(tag in {"div", "p"} and 0 < len(labels) <= 512
                and not _CREDIT.isdisjoint(labels.lower().replace("_", "-").split()))


def small_label(tag: str, fields: dict[str, str]) -> bool:
    if tag == "small":
        return True
    classes = fields.get("class", "")
    return (tag == "span" and len(classes) <= 512
            and bool({"small", "small-print", "text-small", "text-muted"}.intersection(classes.lower().split())))


def _safe(b: Block) -> bool:
    m = b.article
    return bool(m and not (m.hint or m.interactive or m.publication or m.widget or m.page_form
                           or b.literal_spans or b.notation or b.math_images or b.link_ratio)
                and b.kind == "paragraph" and len(b.text) <= 144 and not mask(b.text)[1])


_SIGNATURE = re.compile(
    r"(?<!\S)(?P<label>photo credit|image credit|photograph|photo|image|credit|"
    r"fotoğraf|görsel|fotoğraf kaynağı|görsel kaynağı)[:：] ", re.I,
)
_COMMON = frozenset("this that these those from with here photo image picture fotoğraf görsel".split())


def _author(value: str) -> bool:
    words = value.split()
    return (1 <= len(words) <= 5 and all(
        len(part) >= 2 and part[0].isupper() and part.replace("-", "").replace("’", "").isalpha()
        for part in words))


def _credit(block: Block, label: str) -> str:
    """Check a visible credit against its own image, without retaining the attribute."""
    if (not label or len(block.text) > 144 or (":" not in block.text and "：" not in block.text)
            or not _safe(block) or _UNCERTAIN.search(block.text)
            or has_number_or_negation(block.text)):
        return ""
    hit = _SIGNATURE.search(block.text)
    if not hit:
        return ""
    caption = block.text[:hit.start()].rstrip()
    sources = block.text[hit.end():].split("/")
    if len(sources) > 2 or not all(map(_author, sources)):
        return ""
    if not caption:
        # A bare "Credit:" can also be a financial or academic field.
        if hit["label"].lower() == "credit" and (len(sources) < 2 or word_count(sources[-1]) < 2):
            return ""
        return "source"
    if (word_count(caption) < 3 or re.search(r"[.:;：]", caption.removesuffix("."))
            or re.search(r"\b(?:\w+m[ıiuü]yor\w*|\w+m[ae]z|asla|hiçbir|sakın|olmadan)\b", caption, re.I)):
        return ""
    terms = {s.casefold() for s in _TERMS.findall(label) if len(s) >= 4} - _COMMON
    if any(s.casefold() in terms for s in _TERMS.findall(caption)):
        return "matched"
    return "candidate"


class PhotoSeries:
    """Compare one image with one unlinked small label under a shared parent."""

    def __init__(self) -> None:
        self.eligible = False
        self.pending: list[tuple[int, object, str]] = []
        self.credits: list[tuple[int, object, str, int, int]] = []

    def credit(self, block: Block, index: int, parent: object, label: str) -> None:
        m = block.article
        if m and len(self.credits) < 256 and (kind := _credit(block, label)):
            self.credits.append((index, parent, kind, m.scope, m.main))

    def _signed_photos(self, blocks: list[Block]) -> None:
        matches = defaultdict(set)
        for i, owner, kind, scope, main in self.credits:
            if kind == "matched":
                matches[id(owner), scope, main].add(blocks[i].text)
        for i, owner, kind, scope, main in self.credits:
            # Require two distinct corroborated siblings for a different description.
            if kind == "candidate" and len(matches[id(owner), scope, main]) < 2:
                continue
            b = blocks[i]
            m = b.article
            if m and not m.small_print and not m.image_label:
                blocks[i] = replace(b, article=replace(m, small_print="signed_photo"))

    def record(self, block: Block, index: int, parent: object, label: str) -> None:
        # Unsupported, long or malformed groups should have no effect on ordinary selection.
        self.eligible = False
        if (len(self.pending) >= 256 or not _safe(block) or not 2 <= word_count(label) <= 18
                or not (label == block.text or block.text.startswith(label + " "))
                or block.text.endswith((".", "…", ":", ";")) or _UNCERTAIN.search(block.text)
                or has_number_or_negation(re.sub(r"\d+", " ", block.text))):
            return
        self.pending.append((index, parent, label))

    def finish(self, blocks: list[Block]) -> None:
        if self.credits:
            self._signed_photos(blocks)
        if len(self.pending) < 3:
            return
        groups = defaultdict(list)
        for i, owner, label in self.pending:
            # The frame stays alive until this pass. No identity or image attribute is exported.
            groups[id(owner)].append((i, label))
        for items in groups.values():
            exact = {label for i, label in items if label == blocks[i].text}
            if len(exact) < 3:
                continue
            for i, label in items:
                b = blocks[i]
                m = b.article
                if not m or m.small_print or m.image_label:
                    continue
                if b.text != label:
                    # An added phrase must only identify another independently labeled subject.
                    tail = b.text[len(label) + 1:]
                    prefix = _PREFIX.match(tail)
                    if not prefix or tail[prefix.end():] not in exact or len(label) < 16:
                        continue
                blocks[i] = replace(b, article=replace(m, small_print="photo"))


def _numbers(text: str) -> set[str]:
    return {word.casefold() for word in _TERMS.findall(text) if any(c.isdecimal() for c in word)}


def _repeated_name(rows: list[_Observed], ds: list[Decision], i: int) -> bool:
    """Confirm an italic photo label against both surrounding retained paragraphs."""
    b = ds[i].block
    owner = b.article
    if (not owner or not (owner.scope or owner.main) or not 0 < i < len(rows) - 1
            or not 2 <= rows[i].words <= 5 or not _author(b.text) or has_number_or_negation(b.text)
            or ds[i - 1].block.text == ds[i + 1].block.text):
        return False
    label = re.compile(r"(?<!\w)" + re.escape(b.text) + r"(?!\w)")
    for j in (i - 1, i + 1):
        d = ds[j]
        m = d.block.article
        if (not m or (m.scope, m.main) != (owner.scope, owner.main) or d.block.region != b.region
                or d.reasons != ("prose",) or d.action != "keep" or d.masks or d.review_spans
                or not rows[j].dense or rows[j].flags or not label.search(d.block.text)):
            return False
    return True


def photo_reviews(rows: list[_Observed], decisions: list[Decision]) -> set[int]:
    """Check measurements against independent, retained paragraphs in the same area."""
    groups = defaultdict(list)
    for i, d in enumerate(decisions):
        b, m = d.block, d.block.article
        if (m and m.small_print in {"photo", "credit", "signed_photo", "photo_name"} and d.action == "keep"
                and not d.masks and _safe(b)
                and 1 <= rows[i].words <= (26 if m.small_print == "signed_photo" else 20)):
            groups[b.region, m.scope, m.main].append(i)
    if not groups:
        return set()
    anchors = defaultdict(set)
    needed = {k: {word for i in group for word in _numbers(rows[i].block.text)}
              for k, group in groups.items()}
    numbers = defaultdict(set)
    for row, d in zip(rows, decisions, strict=True):
        b, m = d.block, d.block.article
        if (not m or d.action != "keep" or d.masks or not row.dense or row.flags or b.kind != "paragraph"
                or m.hint or m.figure or m.small_print or m.interactive or m.publication or m.widget
                or b.literal_spans or b.math_images or b.notation or b.link_ratio >= 0.35):
            continue
        key = b.region, m.scope, m.main
        if key in groups:
            if len(anchors[key]) < 3:
                anchors[key].add(b.text)
            if needed[key] != numbers[key]:
                numbers[key].update(_numbers(b.text) & needed[key])
    found = set()
    for key, indices in groups.items():
        if len(anchors[key]) < 2:
            continue
        for i in indices:
            b = rows[i].block
            m = b.article
            if not m:
                continue
            if m.small_print == "photo_name":
                if _repeated_name(rows, decisions, i):
                    found.add(i)
            elif m.small_print == "signed_photo":
                found.add(i)
            elif m.small_print == "credit":
                prev = rows[i - 1].block.article if i else None
                if (m.figure and prev and prev.figure == m.figure and rows[i].words <= 10
                        and decisions[i - 1].reasons == ("article_caption",)
                        and b.text.startswith("(") and b.text.endswith(")") and len(b.text) <= 88
                        and not _UNCERTAIN.search(b.text) and not has_number_or_negation(b.text)):
                    found.add(i)
            elif ("no_terminal" in rows[i].flags and len(anchors[key]) >= 3
                  and rows[i].words >= 2 and _numbers(b.text) <= numbers[key]):
                found.add(i)
    return found
