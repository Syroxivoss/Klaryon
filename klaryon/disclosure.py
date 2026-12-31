"""Show collapsed disclosure panels, such as accordion answers, before parsing.

A control with aria-expanded="false" and aria-controls names a panel the
reader can open. That panel, and an element that only wraps it, often carry
display:none or the hidden attribute until the control is used. Their text is
part of the page, like the content of a closed details element, so the
hiding is removed for exactly those elements. Other hidden content, panels
named by no collapsed control, and anything inside templates are unchanged.

A second, separate case is an article body split into many hidden blocks of
one paragraph each, with nothing visible between them except short labels.
reveal_hidden_runs shows such a run when it holds at least five prose
paragraphs and 150 words. Hidden answers separated by visible questions, and
hidden blocks of other shapes, stay hidden.

Tabbed code samples, the same example in several programming languages,
work the same way: reveal_tabs shows a hidden element with role="tabpanel"
that holds preformatted code when a tab control, an element with role="tab",
names it with aria-controls or is the element its aria-labelledby points to.
Panels without code, such as product warranty or specification tabs, and
panels without such a tab stay hidden.

A further case is a page shell hidden until its scripts finish loading, a
common guard against a flash of unstyled content. reveal_page_shell removes
visibility:hidden from the outermost wrappers that open the body before any
text. A wrapper hidden with display:none, and hidden elements anywhere
deeper in the page, stay hidden.
"""
from __future__ import annotations

import html as _html
import re

from .units import word_pattern

_CONTROL = re.compile(r"<[a-z][\w-]*\b[^<>]*\baria-expanded\s*=\s*[\"']?false[^<>]*>", re.I)
_CONTROLS = re.compile(r"\baria-controls\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))", re.I)
_DISPLAY_NONE = re.compile(r"display\s*:\s*none\s*(?:!\s*important)?\s*;?", re.I)
_HIDDEN_ATTR = re.compile(r"\s+hidden(?:\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+))?(?=[\s/>])", re.I)
_ID_TAG = re.compile(r"<[a-z][\w-]*\s[^<>]*?(?<![\w-])id\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))[^<>]*>", re.I)
_MAX_PANELS = 200


def _show(tag: str) -> str:
    """Remove hiding from one opening tag, leaving every other attribute."""
    def style(m: re.Match[str]) -> str:
        return _DISPLAY_NONE.sub("", m.group(0))
    tag = re.sub(r"\bstyle\s*=\s*(?:\"[^\"]*\"|'[^']*')", style, tag, flags=re.I)
    name = re.match(r"<[\w-]+", tag)
    head, rest = tag[:name.end()], tag[name.end():]
    return head + _HIDDEN_ATTR.sub("", rest)


def _hides(tag: str) -> bool:
    style = re.search(r"\bstyle\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", tag, re.I)
    return bool((style and _DISPLAY_NONE.search(style.group(1) or style.group(2) or ""))
                or _HIDDEN_ATTR.search(tag[tag.find(" "):] if " " in tag else ""))


def reveal_panels(markup: str) -> str:
    if "aria-controls" not in markup or "aria-expanded" not in markup:
        return markup
    ids: list[str] = []
    at = -1
    while (at := markup.find("aria-expanded", at + 1)) >= 0:
        if not re.match(r"aria-expanded\s*=\s*[\"']?false", markup[at:at + 40], re.I):
            continue
        start = markup.rfind("<", 0, at)
        control = _CONTROL.match(markup, start) if start >= 0 else None
        if not control:
            continue
        found = _CONTROLS.search(control.group(0))
        if found:
            ids.extend((found.group(1) or found.group(2) or found.group(3) or "").split())
    if not ids:
        return markup
    wanted = set(ids)
    index: dict[str, list[re.Match[str]]] = {}
    for key in wanted:
        for form in (f'id="{key}"', f"id='{key}'"):
            at = markup.find(form)
            while at >= 0:
                start = markup.rfind("<", 0, at)
                tag = _ID_TAG.match(markup, start) if start >= 0 and markup[at - 1] in " \t\n\r" else None
                if tag and (tag.group(1) or tag.group(2) or tag.group(3)) == key:
                    index.setdefault(key, []).append(tag)
                at = markup.find(form, at + 1)
    edits: dict[int, tuple[int, str]] = {}
    for panel_id in dict.fromkeys(ids):
        if len(edits) >= _MAX_PANELS * 2 or not panel_id:
            break
        opening = index.get(panel_id, [])
        if len(opening) != 1:
            continue
        tag = opening[0]
        if markup.rfind("<template", 0, tag.start()) > markup.rfind("</template", 0, tag.start()):
            continue
        if _hides(tag.group(0)):
            edits[tag.start()] = (tag.end(), _show(tag.group(0)))
        # An element that only wraps the panel can hold the hiding instead.
        before = re.search(r"<[a-z][\w-]*\b[^<>]*>\s*$", markup[max(0, tag.start() - 2000):tag.start()], re.I)
        if before and _hides(before.group(0)):
            start = tag.start() - len(markup[max(0, tag.start() - 2000):tag.start()]) + before.start()
            edits[start] = (start + len(before.group(0)), _show(before.group(0)))
    if not edits:
        return markup
    out, at = [], 0
    for start in sorted(edits):
        end, text = edits[start]
        if start < at:
            continue
        out.append(markup[at:start])
        out.append(text)
        at = end
    out.append(markup[at:])
    return "".join(out)


_HIDDEN_OPEN = re.compile(r"<([a-z][\w-]*)\b[^<>]*\bstyle\s*=\s*(?:\"[^\"]*display\s*:\s*none[^\"]*\"|'[^']*display\s*:\s*none[^']*')[^<>]*>",
                          re.I)
_TAG = re.compile(r"<(/?)([a-z][\w-]*)\b[^<>]*?(/?)>", re.I)
_RAW = re.compile(r"<(script|style|template|noscript|svg)\b.*?</\1\s*>", re.I | re.S)
_SENTENCE = re.compile(r"[.?!…][\"”’)\]]*(?:\s|$)|[。！？]+")
_WORD = word_pattern("W+")
_NONE = re.compile(r"display\s*:\s*none", re.I)
_LEADS_P = re.compile(r"\s*(?:<(?!p[\s>])[a-z][^<>]*>\s*){0,3}<p[\s>]", re.I)
_VOID = frozenset({"br", "img", "meta", "link", "input", "hr", "source", "wbr", "area", "col", "embed", "param", "track", "base"})


def _close(markup: str, name: str, start: int, limit: int = 60_000) -> int:
    """End offset of the element whose opening tag ends at start, or -1."""
    depth = 1
    name = name.lower()
    for tag in _TAG.finditer(markup, start, min(len(markup), start + limit)):
        if tag.group(2).lower() != name or tag.group(3) or name in _VOID:
            continue
        depth += -1 if tag.group(1) else 1
        if depth == 0:
            return tag.end()
    return -1


def _plain(fragment: str) -> str:
    return " ".join(_html.unescape(re.sub(r"<[^<>]*>", " ", _RAW.sub(" ", fragment))).split())


def reveal_hidden_runs(markup: str) -> str:
    if markup.count("display") < 5:
        return markup
    # Cheap gate: at least five hidden elements must open with a paragraph.
    candidates, seen, at = [], set(), -1
    while (at := markup.find("display", at + 1)) >= 0:
        if not _NONE.match(markup, at):
            continue
        start = markup.rfind("<", max(0, at - 3000), at)
        if start < 0 or start in seen or markup.find(">", start, at) >= 0:
            continue
        seen.add(start)
        m = _HIDDEN_OPEN.match(markup, start)
        if m and _LEADS_P.match(markup[m.end():m.end() + 600]):
            candidates.append(m)
    if len(candidates) < 5:
        return markup
    blocks = []
    at = 0
    for opening in candidates:
        if opening.start() < at:
            continue
        end = _close(markup, opening.group(1), opening.end())
        if end < 0:
            continue
        inner = markup[opening.end():end]
        text = _plain(inner)
        words = len(_WORD.findall(text))
        # One paragraph, possibly beside a short label paragraph or two.
        prose = (1 <= len(re.findall(r"<p[\s>]", inner, re.I)) <= 3 and words >= 10
                 and _SENTENCE.search(text) is not None)
        blocks.append((opening.start(), opening.end(), end, prose, words))
        at = end
    runs, run, previous = [], [], None
    for start, head_end, end, prose, words in blocks:
        gap = len(_WORD.findall(_plain(markup[previous:start]))) if previous is not None else 0
        previous = end
        if run and gap <= 4 and (prose or words <= 8):
            # A short paragraph inside the run, such as a one-line aside, belongs to it.
            run.append((start, head_end, words, prose))
        elif prose:
            runs.append(run)
            run = [(start, head_end, words, prose)]
        else:
            runs.append(run)
            run = []
    runs.append(run)
    edits = [item[:3] for r in runs
             if sum(1 for x in r if x[3]) >= 5 and sum(x[2] for x in r if x[3]) >= 150 for item in r]
    if not edits:
        return markup
    out, at = [], 0
    for start, head_end, _ in edits:
        out.append(markup[at:start])
        out.append(_show(markup[start:head_end]))
        at = head_end
    out.append(markup[at:])
    return "".join(out)


_BODY = re.compile(r"<body\b[^<>]*>", re.I)
_OPEN = re.compile(r"\s*<(div|main|section|span)\b[^<>]*>", re.I)
_VISIBILITY_HIDDEN = re.compile(r"visibility\s*:\s*hidden\s*(?:!\s*important)?\s*;?", re.I)
_SHELL_DEPTH = 6


def reveal_page_shell(html: str) -> str:
    """Show a body whose outermost wrappers are hidden only by visibility:hidden."""
    body = _BODY.search(html)
    if not body or "visibility" not in html[body.end():body.end() + 2000].lower():
        return html
    pos, edits = body.end(), []
    for _ in range(_SHELL_DEPTH):
        m = _OPEN.match(html, pos)
        if not m:
            break
        tag = m.group(0)
        style = re.search(r"\bstyle\s*=\s*(?:\"([^\"]*)\"|'([^']*)')", tag, re.I)
        if style:
            value = style.group(1) if style.group(1) is not None else style.group(2)
            if _DISPLAY_NONE.search(value):
                # A wrapper removed from layout is hidden on purpose; the
                # shell above it may still be shown.
                break
            if _VISIBILITY_HIDDEN.search(value):
                edits.append((m.start(), m.end(), re.sub(
                    r"\bstyle\s*=\s*(?:\"[^\"]*\"|'[^']*')",
                    lambda x: _VISIBILITY_HIDDEN.sub("", x.group(0)), tag, count=1, flags=re.I)))
        pos = m.end()
    for start, end, new in reversed(edits):
        html = html[:start] + new + html[end:]
    return html


_PANEL = re.compile(r"<[a-z][\w-]*\b[^<>]*\brole\s*=\s*[\"']?tabpanel\b[^<>]*>", re.I)
_TAB = re.compile(r"<[a-z][\w-]*\b[^<>]*\brole\s*=\s*[\"']?tab[\"'\s>][^<>]*>", re.I)
_ATTR = r"\b{}\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))"


def _attr(tag: str, name: str) -> list[str]:
    m = re.search(_ATTR.format(name), tag, re.I)
    return (m.group(1) or m.group(2) or m.group(3) or "").split() if m else []


def reveal_tabs(markup: str) -> str:
    """Show hidden tab panels that a role="tab" control names or labels."""
    if "tabpanel" not in markup:
        return markup
    tabs_ids: set[str] = set()
    controlled: set[str] = set()
    for m in _TAB.finditer(markup):
        tabs_ids.update(_attr(m.group(0), "id"))
        controlled.update(_attr(m.group(0), "aria-controls"))
    if not tabs_ids and not controlled:
        return markup
    panels = list(_PANEL.finditer(markup))
    out, at, shown = [], 0, 0
    for n, m in enumerate(panels):
        tag = m.group(0)
        # Only alternative code samples: the panel holds preformatted code
        # before the next panel begins.
        stop = panels[n + 1].start() if n + 1 < len(panels) else min(len(markup), m.end() + 20000)
        segment = markup[m.end():min(stop, m.end() + 20000)].lower()
        if "<pre" not in segment and "<code" not in segment:
            continue
        if shown >= _MAX_PANELS or not _hides(tag):
            continue
        if not (set(_attr(tag, "id")) & controlled or set(_attr(tag, "aria-labelledby")) & tabs_ids):
            continue
        if markup.rfind("<template", 0, m.start()) > markup.rfind("</template", 0, m.start()):
            continue
        out.append(markup[at:m.start()])
        out.append(_show(tag))
        at = m.end()
        shown += 1
    if not shown:
        return markup
    out.append(markup[at:])
    return "".join(out)


_DEFERRED = re.compile(
    r"<(div|section)\b[^<>]*\bstyle\s*=\s*(?:\"[^\"]*display\s*:\s*none[^\"]*\"|'[^']*display\s*:\s*none[^']*')[^<>]*>"
    r"\s*<(article|main)\b", re.I)
_LANDMARK = re.compile(r"<(?:article|main)\b", re.I)


def reveal_deferred_article(markup: str) -> str:
    """Show the page's only article or main element while its wrapper waits for styles.

    Some shops render the whole product inside a wrapper hidden with
    display:none until a deferred stylesheet loads. The wrapper must open
    directly with an article or main element, no other article or main
    element may exist in the document, and the hidden content must hold at
    least three sentences.
    """
    if "display" not in markup:
        return markup
    found = _DEFERRED.search(markup)
    if not found or len(_LANDMARK.findall(markup)) != 1:
        return markup
    opening_end = markup.index(">", found.start()) + 1
    end = _close(markup, found.group(1), opening_end, limit=400_000)
    if end < 0 or len(_SENTENCE.findall(_plain(markup[opening_end:end]))) < 3:
        return markup
    tag = markup[found.start():opening_end]
    return markup[:found.start()] + _DISPLAY_NONE.sub("", tag, count=1) + markup[opening_end:]


_FORM_OPEN = re.compile(r"<form\b[^<>]*>", re.I)
_BODY_END = re.compile(r"</body\s*>", re.I)
# Fields whose text a visitor may have typed: never read them as page text.
_EDITABLE = re.compile(
    r"<(?:textarea|output|fieldset)\b|\bcontenteditable\b|\brole\s*=\s*[\"']?(?:textbox|search)\b"
    r"|<input\b[^<>]*\btype\s*=\s*[\"']?password|<form\b", re.I)


# Fields that can hold several lines of a visitor's text, or a hidden one.
_MULTILINE = re.compile(
    r"<(?:textarea|select|output)\b|\bcontenteditable\b|\brole\s*=\s*[\"']?textbox\b"
    r"|<input\b[^<>]*\btype\s*=\s*[\"']?password", re.I)


def _typed_field(inner: str) -> bool:
    """A field whose text a visitor may have typed and the page would show.

    A field group of single-line boxes, such as a site search or a newsletter
    signup, does not count: the value of a one-line box is never page text.
    A site search role does not count either.
    """
    for found in _EDITABLE.finditer(inner):
        opening = found.group(0).lower()
        if opening.startswith("role") and opening.endswith("search"):
            continue
        if opening.startswith("<fieldset"):
            end = inner.lower().find("</fieldset", found.end())
            group = inner[found.end():end] if end >= 0 else inner[found.end():]
            if not _MULTILINE.search(group):
                continue
        return True
    return False


def _visible(fragment: str) -> str:
    """Plain text of a fragment without its elements hidden with display:none."""
    out, at = [], 0
    for opening in _HIDDEN_OPEN.finditer(fragment):
        if opening.start() < at:
            continue
        end = _close(fragment, opening.group(1), opening.end(), limit=len(fragment))
        if end < 0:
            continue
        out.append(fragment[at:opening.start()])
        at = end
    out.append(fragment[at:])
    return _plain("".join(out))


def unwrap_page_form(markup: str) -> str:
    """Read a form that wraps the whole page body as an ordinary container.

    Server frameworks such as ASP.NET Web Forms put every page inside one
    form element, so documentation and articles would otherwise be read as a
    form. The form must hold all visible text of the body, with none before
    or after it outside elements hidden with display:none (such as a closed
    sponsor dialog), and at least three sentences. It must hold no field whose
    text a visitor may have typed (a text area, a list, an editable element,
    a text box or a password) and no nested form, so a login page, a contact
    form or a draft is never read as page text. A field group of one-line
    boxes, such as a site search or a newsletter signup, is allowed.
    """
    body = _BODY.search(markup)
    if not body:
        return markup
    found = _FORM_OPEN.search(markup, body.end())
    if not found or _visible(markup[body.end():found.start()]):
        return _wrapper_form(markup, body.end())
    end = _close(markup, "form", found.end(), limit=len(markup))
    if end < 0:
        return markup
    tail = _BODY_END.search(markup, end)
    rest = markup[end:tail.start() if tail else len(markup)]
    inner = markup[found.end():end]
    if _visible(rest) or _typed_field(inner) or len(_SENTENCE.findall(_plain(inner))) < 3:
        return _wrapper_form(markup, body.end())
    close = markup.rindex("<", found.end(), end)
    return (markup[:found.start()] + "<div" + found.group(0)[5:] + inner[:close - found.end()]
            + "</div>" + markup[end:])


_EDITED = re.compile(r"\bcontenteditable\b|\brole\s*=\s*[\"']?textbox\b", re.I)


def _wrapper_form(markup: str, start: int) -> str:
    """Read the form that holds most of the page as an ordinary container.

    Shops, result services and sites built on server frameworks put the page
    inside one form next to a search box, a basket or a comment box. The form
    with the most visible words is read as a container when it holds at
    least 100 words and at least half of the visible words of the body, is
    not itself hidden, and holds no nested form and no editable element
    (contenteditable or a text box role), whose text a visitor may have
    typed. Other field contents stay unread: text areas are never parsed as
    page text, input values are attributes, and option labels stay controls.
    A login, search or contact box is far below half of a page.
    """
    best = None
    for found in _FORM_OPEN.finditer(markup, start):
        end = _close(markup, "form", found.end(), limit=len(markup))
        if end < 0:
            continue
        words = len(_WORD.findall(_visible(markup[found.end():end])))
        if best is None or words > best[0]:
            best = words, found, end
    if best is None or best[0] < 100:
        return markup
    words, found, end = best
    inner = markup[found.end():end]
    if (2 * words < len(_WORD.findall(_visible(markup[start:]))) or _HIDDEN_OPEN.match(found.group(0))
            or _FORM_OPEN.search(inner) or _EDITED.search(inner)):
        return markup
    close = markup.rindex("<", found.end(), end)
    return (markup[:found.start()] + "<div" + found.group(0)[5:] + inner[:close - found.end()]
            + "</div>" + markup[end:])


_NOSCRIPT = re.compile(r"<noscript\b[^<>]*>", re.I)


def reveal_noscript_page(markup: str) -> str:
    """Read the body's fallback content when it holds the whole page.

    Forum software such as Discourse renders the full thread inside one
    noscript element and leaves only an application shell outside it. The
    noscript must hold at least three sentences and at least twice as many
    words as the visible body text outside every noscript, so a "please
    enable JavaScript" notice or a tracking pixel is never shown.
    """
    body = _BODY.search(markup)
    if not body or not _NOSCRIPT.search(markup, body.end()):
        return markup
    best = None
    for found in _NOSCRIPT.finditer(markup, body.end()):
        end = _close(markup, "noscript", found.end(), limit=len(markup))
        if end < 0:
            continue
        inner = markup[found.end():markup.rindex("<", found.end(), end)]
        if _NOSCRIPT.search(inner):
            continue
        # noscript content is raw text to an HTML parser; unescape entities only for counting.
        words = len(_WORD.findall(_plain(inner)))
        if best is None or words > best[0]:
            best = words, found, end, inner
    if best is None:
        return markup
    words, found, end, inner = best
    outside = len(_WORD.findall(_plain(markup[body.end():])))
    if len(_SENTENCE.findall(_plain(inner))) < 3 or words < 2 * outside:
        return markup
    return markup[:found.start()] + "<div" + found.group(0)[9:] + inner + "</div>" + markup[end:]


_INPUT = re.compile(r"<input\b[^<>]*>", re.I)
_INPUT_TYPE = re.compile(r"\btype\s*=\s*[\"']?([\w-]+)", re.I)
_FIELD = re.compile(r"<(?:select|textarea|output|fieldset)\b|\bcontenteditable\b|\brole\s*=\s*[\"']?(?:textbox|search)\b", re.I)


def unwrap_content_forms(markup: str) -> str:
    """Read a form that holds only hidden fields and prose as a container.

    Forum software wraps the whole list of posts in a moderation form whose
    only fields are hidden. A form is read as an ordinary container when
    every input in it is hidden, it has no other field and no nested form,
    and it holds at least five sentences. A login, search or reply form
    always has a field a visitor fills in, so it is unchanged.
    """
    body = _BODY.search(markup)
    if not body:
        return markup
    edits, pos = [], body.end()
    while True:
        found = _FORM_OPEN.search(markup, pos)
        if not found:
            break
        end = _close(markup, "form", found.end(), limit=len(markup))
        if end < 0:
            break
        inner = markup[found.end():markup.rindex("<", found.end(), end)]
        hidden = all((_INPUT_TYPE.search(x.group(0)) or [None, "text"])[1].lower() == "hidden"
                     for x in _INPUT.finditer(inner))
        if (hidden and not _FIELD.search(inner) and not _FORM_OPEN.search(inner)
                and len(_SENTENCE.findall(_plain(inner))) >= 5):
            edits.append((found.start(), found.end(), "<div" + found.group(0)[5:], end))
        pos = end
    for start, open_end, tag, end in reversed(edits):
        close = markup.rindex("<", open_end, end)
        markup = markup[:start] + tag + markup[open_end:close] + "</div>" + markup[end:]
    return markup
