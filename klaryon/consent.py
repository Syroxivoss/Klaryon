"""Recognize closed cookie controls in article mode without relying on their length."""
from __future__ import annotations

from dataclasses import replace
import re
from typing import TYPE_CHECKING

from .types import ArticleMark, Block

if TYPE_CHECKING:
    from .quality import _Observed


_WINDOW = {"modal", "dialog", "banner", "popup", "bar", "panel", "notice", "overlay", "preferences",
           "preference", "consent", "settings", "center", "choices", "manager"}
_PURPOSE = {"privacy", "cookie", "cookies", "consent", "çerez", "gizlilik", "confidentialité",
            "privacidad", "datenschutz", "privacidade"}
_PURPOSE_WORD = re.compile("|".join(sorted(_PURPOSE)))
_TOPIC = re.compile(
    r"\b(?:cookies?|çerez\w*|kişisel veriler\w*|personal (?:data|information)|"
    r"datos personales|données personnelles|personenbezogene daten|dados pessoais)\b", re.I,
)
_CONTROL = re.compile(
    r"(?:(?:accept|reject|allow|decline|deny)(?: all)?(?: cookies)?|"
    r"(?:save|manage|confirm|change|view) (?:my )?(?:consent |cookie |privacy )?(?:choices|preferences|settings)|"
    r"do not sell (?:or share )?my (?:data|personal information)|"
    r"(?:tümünü |tüm çerezleri |çerezleri )?(?:kabul et|reddet)|tercihleri kaydet|"
    r"(?:aceptar|rechazar) (?:todo|todas(?: las cookies)?)|guardar preferencias|"
    r"tout (?:accepter|refuser)|alle (?:akzeptieren|ablehnen)|"
    r"(?:aceitar|rejeitar) (?:todos|todos os cookies))[.!…]*", re.I,
)


def consent_window(tag: str, attrs: dict[str, str]) -> bool:
    """Require a purpose and a window label, or explicit dialog semantics."""
    if tag == "dialog" or attrs.get("role", "").lower() in {"dialog", "alertdialog"}:
        return True
    if "id" not in attrs and "class" not in attrs:
        return False
    label = attrs.get("id", "") + " " + attrs.get("class", "")
    # Camel-case boundaries can separate words but cannot create a purpose.
    if len(label) > 1024 or not _PURPOSE_WORD.search(label.lower()):
        return False
    pieces = set(re.split(r"[-_\s]+", re.sub(r"(?<=[a-z])(?=[A-Z])", "-", label).lower()))
    topic, window = pieces & _PURPOSE, pieces & _WINDOW
    return bool(topic and window and len(topic | window) >= 2)


def _action(text: str, interactive: bool) -> bool:
    if len(text) > 96:
        return False
    if _CONTROL.fullmatch(text):
        return True
    # Adjacent inline buttons can share a text block. Do not split the
    # document or change its visible text to recognize a row of choices.
    if not interactive:
        return False
    if any(_CONTROL.fullmatch(text[:i].rstrip()) and _CONTROL.fullmatch(text[i:].lstrip())
           and text[:i].strip().casefold() != text[i:].strip().casefold() for i in range(2, len(text) - 1)):
        return True
    words = text.split()
    # Each prefix of words remembers the distinct choices of one way to read it as buttons.
    reads: list[frozenset[str] | None] = [frozenset()] + [None] * len(words)
    for j in range(1, len(words) + 1):
        for i in range(max(0, j - 6), j):
            piece = " ".join(words[i:j])
            if reads[i] is not None and _CONTROL.fullmatch(piece):
                choice = reads[i] | {piece.casefold().rstrip("!.…")}
                if reads[j] is None or len(choice) > len(reads[j]):
                    reads[j] = choice
    return reads[-1] is not None and len(reads[-1]) >= 2


def mark_consent(blocks: list[Block], first: int) -> None:
    """Inspect text and control roles. Only the group bounds are retained."""
    size = len(blocks) - first
    if not 2 <= size <= 128:
        return
    initial = blocks[first]
    owner = initial.article
    if not owner or initial.region not in {"main", "article", "body"}:
        return
    actions = set()
    explained = button = False
    length = 0
    for b in blocks[first:]:
        m = b.article
        length += len(b.text)
        # A preference centre already recognised inside this window is part of it.
        if (not m or (m.box and m.box[0] != "consent") or m.publication or m.figure or m.hint == "article_title"
                or (m.scope, m.main) != (owner.scope, owner.main)
                or b.region not in {initial.region, "form"} or b.kind not in {"paragraph", "heading", "list"}
                or b.literal_spans or b.math_images or b.notation or len(b.text) > 4096 or length > 65536):
            return
        if _action(b.text, m.interactive):
            actions.add(b.text.casefold().rstrip('!.…'))
            button |= m.interactive
        elif len(b.text) >= 60 and b.link_ratio < 0.4 and _TOPIC.search(b.text):
            explained = True
    if explained and (len(actions) >= 2 or button):
        blocks[first] = replace(initial, article=replace(owner, box=("consent", size)))


def consent_reviews(rows: list[_Observed], marks: list[ArticleMark],
                    reviews: dict[int, str]) -> set[int]:
    """Every row of a recognised privacy window.

    A consent window is never page content, also on a listing page with no
    prose of its own, where it would otherwise stand in for the main text.
    """
    panels = set()
    for i, m in enumerate(marks):
        if m.box and m.box[0] == "consent" and 2 <= m.box[1] <= 128 and i + m.box[1] <= len(rows):
            panels.update(range(i, i + m.box[1]))
    return panels
