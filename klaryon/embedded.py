"""Restore article paragraphs that a page ships only in its embedded JSON data.

Some pages render the first paragraphs of an article and keep the remaining
paragraphs in a JSON script, such as framework page data or a structured
data articleBody. When the opening paragraphs of such a sequence are visible
in the markup and the rest are absent, the absent paragraphs are inserted as
plain paragraphs after the last visible one. Nothing is inserted when the
visible text cannot be located, when the sequence is already visible, or when
too little text is missing to indicate a truncated body.
"""
from __future__ import annotations

import html as _html
import json
import re
from .units import word_count

_SCRIPT = re.compile(
    r"<script\b[^>]*\btype\s*=\s*[\"']?application/(?:ld\+)?json[\"']?[^>]*>(.*?)</script\s*>",
    re.I | re.S,
)
_MAX_SCRIPT = 8_000_000
_MAX_NODES = 400_000
_MIN_TEXT = 40
_PARAGRAPH_TYPES = frozenset({"paragraph", "p"})


def _text(node: object, budget: list[int]) -> str:
    """Concatenate the text values below a rich text node."""
    budget[0] -= 1
    if budget[0] < 0:
        return ""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(_text(n, budget) for n in node)
    if isinstance(node, dict):
        for key in ("value", "text"):
            if isinstance(node.get(key), str):
                return node[key]
        for key in ("content", "children"):
            if key in node:
                return _text(node[key], budget)
    return ""


def _sequences(data: object) -> list[list[str]]:
    """Paragraph sequences in rich text trees and articleBody strings."""
    found: list[list[str]] = []
    budget = [_MAX_NODES]
    stack = [data]
    while stack and budget[0] > 0:
        node = stack.pop()
        budget[0] -= 1
        if isinstance(node, dict):
            body = node.get("articleBody")
            if isinstance(body, str) and "\n" in body:
                found.append([p for p in (" ".join(x.split()) for x in body.split("\n")) if p])
            stack.extend(v for v in node.values() if isinstance(v, (dict, list)))
        elif isinstance(node, list):
            paragraphs = [" ".join(_text(n, budget).split()) for n in node
                          if isinstance(n, dict) and isinstance(n.get("type"), str) and n["type"] in _PARAGRAPH_TYPES]
            if len(paragraphs) >= 5:
                found.append([p for p in paragraphs if p])
            stack.extend(v for v in node if isinstance(v, (dict, list)))
    return found


def _locate(markup: str, text: str) -> int:
    """Return the markup offset just after the element holding the end of text, or -1."""
    words = text.split()
    for size in (8, 6, 4):
        if len(words) < size:
            continue
        tail = words[-size:]
        # Inline tags and entities may sit between the words.
        gap = r"(?:\s|<[^<>]{0,300}>|&[#\w]{1,10};)*"
        pattern = gap.join(re.escape(_html.escape(w, quote=False)).replace("&amp;", "&(?:amp;)?") for w in tail)
        matches = list(re.finditer(pattern, markup))
        if len(matches) == 1:
            close = re.compile(r"</(?:p|div|li|blockquote)\s*>", re.I).search(markup, matches[0].end())
            return close.end() if close else -1
        if matches:
            return -1
    return -1


def _present(markup: str, text: str) -> bool:
    words = text.split()
    if len(words) < 4:
        return False
    gap = r"(?:\s|<[^<>]{0,300}>|&[#\w]{1,10};)*"
    probe = words[len(words) // 2 - 2:len(words) // 2 + 2]
    if max(probe, key=len) not in markup:
        return False
    pattern = gap.join(re.escape(_html.escape(w, quote=False)).replace("&amp;", "&(?:amp;)?") for w in probe)
    return re.search(pattern, markup) is not None


def restore_embedded(markup: str) -> str:
    if "application/" not in markup or ('"paragraph"' not in markup and '"articleBody"' not in markup
                                         and '"p"' not in markup):
        return markup
    scripts = list(_SCRIPT.finditer(markup))
    if not scripts:
        return markup
    visible = None
    for m in scripts:
        raw = m.group(1)
        if (len(raw) > _MAX_SCRIPT or len(raw) < 2000
                or ('"paragraph"' not in raw and '"p"' not in raw and '"articleBody"' not in raw)):
            continue
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        for seq in _sequences(data):
            seq = [p for p in seq if len(p) >= _MIN_TEXT or p.endswith((".", "?", "!", "”", '"'))]
            if len(seq) < 5:
                continue
            if visible is None:
                # Search visible text outside every script, keeping offsets intact.
                parts, at = [], 0
                for block in re.finditer(r"<script\b.*?</script\s*>", markup, re.I | re.S):
                    parts += [markup[at:block.start()], " " * (block.end() - block.start())]
                    at = block.end()
                visible = "".join(parts) + markup[at:]
            if not (_present(visible, seq[0]) and _present(visible, seq[1])):
                continue
            shown = [True, True] + [_present(visible, p) for p in seq[2:]]
            last = max(i for i, s in enumerate(shown) if s)
            rest = seq[last + 1:]
            if any(shown[last + 1:]) or len(rest) < 3 or sum(word_count(p) for p in rest) < 150:
                continue
            at = _locate(visible, seq[last])
            if at < 0:
                continue
            addition = "".join(f"<p>{_html.escape(p, quote=False)}</p>" for p in rest)
            return markup[:at] + addition + markup[at:]
    return markup
