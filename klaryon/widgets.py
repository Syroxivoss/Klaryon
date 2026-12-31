"""Review standalone page controls against the surrounding article text."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import replace
import re
from typing import TYPE_CHECKING

from .contacts import mask
from .editorial import opening_prompt, preview_label
from .opening import calendar_day
from .sentences import has_number_or_negation
from .types import AD_LABELS, SHARE_LABELS, ArticleMark, Block
from .units import word_count

if TYPE_CHECKING:
    from .quality import Decision, _Observed


UI_GROUPS = {"media_footer", "script_notice", "share_bar", "social_icon", "disclosure"}
_SCRIPT = re.compile(
    r"(?:(?:(?:this|the) )?(?:slide ?show|gallery|player|video|map|feature|content) "
    r"(?:requires|needs) javascript(?: to (?:run|work|load|display))?|"
    r"(?:please )?(?:enable|turn on) javascript(?: in your browser)?"
    r"(?: to (?:see|view|load|display|use) (?:this|the) "
    r"(?:slide ?show|gallery|video|content|map|player))?)[.!]?", re.I,
)
_SHARE_PROMPT = re.compile(
    r"(?:did you |do you |if you )?(?:like|enjoy|liked|enjoyed) "
    r"this (?:story|article|post|video|report|page)[?!. ,]+\s*(?:please )?share "
    r"(?:it )?(?:with|on) (?:[\w-]+ ){0,2}[\w-]+[.!]?", re.I,
)
_BUTTON = re.compile(
    r"\[(?P<tag>button|btn)\b[^\[\]]{0,240}?\s(?:link|href|url)\s*=\s*[\x22'“”‘’]?"
    r"https?://[^\[\]]{1,320}\]\s*[^\[\]]{1,80}\[/(?P=tag)\]", re.I,
)
_OFFER = re.compile(
    r"(?:get|order|subscribe|buy|save|claim|try|grab)\b.{0,120}?"
    r"\b\d{1,3} (?:issues|months|weeks) for (?:(?:just|only) )?[$£€]\s?\d+"
    r"(?:[.,]\d{1,2})?[!. ]+click here(?: for (?:more )?(?:information|details))?[.!]?", re.I,
)
_SUBSCRIBE = re.compile(
    r"(?:(?:please )?(?:subscribe to|sign up for|join) (?:the |our )?"
    r"(?:(?:daily|weekly|monthly|free|email) )?(?:newsletters?|mailing list)|"
    r"(?:ücretsiz )?bültenimize (?:abone olun|kaydolun))[.!]?", re.I,
)


_COMMENT_INVITE = re.compile(
    r"(?:tell us what you think|what do you think|share your thoughts|leave a (?:comment|reply)|"
    r"join the (?:discussion|conversation)|add a comment|yorum (?:yazın|bırakın|yapın)|"
    r"siz ne düşünüyorsunuz|düşüncelerinizi paylaşın|deja un comentario|laissez un commentaire)"
    r"[.!?…:]*", re.I,
)
_COMMENT_COUNT = re.compile(
    r"(?:(?:no|\d{1,6}) )?(?:comments?|replies|yorum(?:lar)?|comentarios?|commentaires?)"
    r"(?:\s*(?:\(\d{1,6}\)|: ?\d{1,6}))?", re.I,
)


_NETWORK = r"(?:facebook|twitter|linkedin|instagram|pinterest|reddit|mastodon|bluesky|whatsapp|telegram|youtube)"
_SHARE_LINK = re.compile(
    rf"(?:(?:share(?: (?:this|it))? (?:on|to|via)|partager sur|compartir en|compartilhar no) {_NETWORK}|"
    rf"{_NETWORK}['’]?(?:da|de|ta|te) paylaş)[!.]?", re.I,
)
_FOLLOW = re.compile(
    rf"(?:follow (?:me|us) on {_NETWORK}(?:(?:, (?:and )?| (?:and|or) ){_NETWORK}){{1,3}}"
    rf"(?:[.!] (?:check out|visit) (?:our|my) (?:blog|website))?|"
    rf"(?:beni|bizi) {_NETWORK} (?:ve|veya) {_NETWORK}(?:['’]?(?:da|de|ta|te)| üzerinden) takip edin)[.!]?", re.I,
)
_NOTICE = re.compile(
    r"^(?:(?:warning|notice|attention|atenção|aviso|atención|uyarı|dikkat)[:!]\s+)?"
    r"(?:(?:all |os |los |les )?(?:comments|coment[áa]rios|comentarios|commentaires)\b|"
    r".{0,64}\byorumlar\b)", re.I,
)
_MODERATION = re.compile(r"\b(?:moderat(?:or[sa]?|ör\w*)|mod[ée]rateurs?|moderador(?:es|as?)?)\b", re.I)
_POLICY = re.compile(
    r"\b(?:(?:will|may|can) (?:not )?be (?:removed|approved|deleted|rejected|published|reviewed)|"
    r"(?:não )?serão (?:aprovados|removidos|apagados|rejeitados|publicados|moderados)|"
    r"(?:no )?serán (?:aprobados|eliminados|rechazados|publicados|moderados)|"
    r"seront (?:pas )?(?:approuvés|supprimés|rejetés|publiés|modérés)|"
    r"silin\w*|kaldırıl\w*|onaylan\w*|yayınlan\w*)\b", re.I,
)


_COMMISSION = re.compile(
    r"(?:(?:[^\W\d_][\w’'-]{0,31} ){1,3}(?:may|can) (?:earn|receive) (?:an? |a small )?"
    r"(?:affiliate )?commission (?:when|if) you (?:make a purchase|buy|purchase)(?: something)? "
    r"(?:through|via|using) (?:(?:our|the|recommended|affiliate) )?links? "
    r"(?:in (?:this|the) (?:article|post|story)|on this page)|"
    r"(?:bu (?:yazıdaki|makaledeki|sayfadaki)|aşağıdaki) bağlantılar(?:ı kullanarak| üzerinden) "
    r"(?:alışveriş|satın alma) yaparsanız,? (?:küçük bir )?komisyon (?:kazanabiliriz|alabiliriz)|"
    r"si compras a través de los enlaces de este artículo,? podemos recibir una comisión|"
    r"si vous achetez via les liens de cet article,? nous pouvons recevoir une commission|"
    r"se comprar através dos links deste artigo,? podemos receber uma comissão|"
    r"wenn sie über die links in diesem artikel einkaufen,? erhalten wir möglicherweise eine provision)\.", re.I,
)
_MODERATION_PAUSE = re.compile(
    r"(?:note|notice|attention|aviso|uyarı|duyuru|hinweis)[:!]\s+(?:"
    r"we (?:are|will be) (?:temporarily|currently) (?:moderating|reviewing|screening) "
    r"(?:all |new )?comments(?: submitted)? (?:to (?:reduce|limit|control|combat|prevent|deal with)|"
    r"due to|because of) (?:a (?:rise|surge|spike|recent increase) in |increased |excessive )?spam|"
    r"spam nedeniyle (?:tüm |yeni )?yorumları geçici olarak (?:inceliyoruz|denetliyoruz)|"
    r"estamos (?:moderando|revisando) temporalmente todos los comentarios para reducir el spam|"
    r"nous modérons temporairement les commentaires pour limiter le spam|"
    r"estamos moderando temporariamente os comentários para reduzir o spam|"
    r"wir prüfen vorübergehend alle kommentare, um spam zu reduzieren)\.", re.I,
)


def moderation_pause(row: _Observed) -> bool:
    """An explicit short service notice following the article credits."""
    b = row.block
    return bool(not (row.flags or row.masks or b.literal_spans or b.math_images or b.notation or b.link_ratio)
                and len(b.text) <= 240 and _MODERATION_PAUSE.fullmatch(b.text))


def _commission(row: _Observed) -> bool:
    b = row.block
    return bool(not b.link_ratio and not row.flags and len(b.text) <= 280
                and _COMMISSION.fullmatch(b.text) and not has_number_or_negation(b.text))


def _closing_notice(i: int, rows: list[_Observed], marks: list[ArticleMark]) -> bool:
    """Require a linked share control just before a closing moderation policy."""
    row = rows[i]
    text = row.block.text
    if (row.block.link_ratio or not 7 <= row.words <= 48 or len(text) > 420 or row.flags
            or not _NOTICE.search(text) or not _MODERATION.search(text) or not _POLICY.search(text)
            or any(c.isdecimal() for c in text) or mask(text)[1]):
        return False
    for j in range(i - 1, max(-1, i - 4), -1):
        b = rows[j].block
        if (marks[j].scope != marks[i].scope or b.region != "article" or b.kind != "paragraph"
                or b.link_ratio < 0.8 or b.literal_spans or b.notation or b.math_images or rows[j].masks):
            return False
        if b.link_ratio == 1 and _SHARE_LINK.fullmatch(b.text):
            return True
    return False


_REACTION = re.compile(
    r"(?<![^\W_])(?:likes?|claps?|reactions?|replies|comments?|reposts?|"
    r"beğen\w*|yorum\w*|favoris?|comentarios?|commentaires?)(?![^\W_])", re.I,
)
_SHARE_WORDS = {"share", "share this", "paylaş", "bunu paylaş", "partager", "compartir", "teilen", "compartilhar"}


def reaction_label(fields: dict[str, str]) -> bool:
    """Read only the purpose of a button. Never retain its label or counter."""
    for key in ("aria-label", "title", "class"):
        value = fields.get(key, "")
        if value and len(value) <= 256 and _REACTION.search(value):
            return True
    return False


def mark_button(blocks: list[Block], labeled: bool) -> None:
    """A closed button enclosing a single, separately rendered label."""
    b = blocks[-1]
    mark = b.article
    if (b.region != "article" or b.kind != "paragraph" or not mark or mark.widget or mark.hint
            or not mark.scope or not mark.interactive or b.literal_spans or len(b.text) > 24):
        return
    if b.text.isdecimal() and len(b.text) <= 8:
        name = "reaction_count" if labeled else "button_count"
    elif b.text.casefold() in _SHARE_WORDS:
        name = "share_button"
    else:
        return
    blocks[-1] = replace(b, article=replace(mark, widget=(name, len(blocks))))


def _reaction_bar(rows: list[_Observed], marks: list[ArticleMark], end: int,
                  reviews: dict[int, str]) -> range:
    """Recognize several separate counters followed by a final share button."""
    mark = marks[end]
    if not mark.widget or mark.widget[0] != "share_button":
        return range(0)
    first = end
    identified = 0
    for i in range(end, max(-1, end - 8), -1):
        row, m = rows[i], marks[i]
        block = row.block
        if (not m.interactive or m.scope != mark.scope or m.main != mark.main
                or block.region != "article" or block.kind != "paragraph"):
            break
        if (i in reviews or row.masks or block.link_ratio or block.literal_spans or block.notation
                or block.math_images or m.hint or m.figure or m.publication or m.box
                or not m.widget):
            return range(0)
        if i < end:
            if m.widget[0] not in {"button_count", "reaction_count"} or not block.text.isdecimal():
                return range(0)
            if m.widget[0] == "reaction_count":
                identified += 1
        first = i
    if not identified or not 2 <= end - first <= 6:
        return range(0)
    return range(first, end + 1)


def _share_controls(rows: list[_Observed], marks: list[ArticleMark],
                    reviews: dict[int, str]) -> set[int]:
    """Confirm a run of labeled share buttons separately from an ordinary list."""
    icons = set()
    i = 0
    while i < len(rows):
        group = marks[i].widget
        if not group or group[0] != "social_icon":
            i += 1
            continue
        first = i
        region = rows[first].block.region
        key = marks[first].scope, marks[first].main
        while (i < len(rows) and marks[i].widget == group
               and key == (marks[i].scope, marks[i].main) and rows[i].block.region == region):
            i += 1
        if (region not in {"main", "article"} or not group[1] or not any(key)
                or not 2 <= i - first <= 8
                or (first and rows[first - 1].block.kind == "list")
                or (i < len(rows) and rows[i].block.kind == "list")):
            continue
        labels = set()
        for j in range(first, i):
            row = rows[j]
            b = row.block
            if (j in reviews or row.masks or b.kind != "list" or b.literal_spans or b.notation
                    or b.math_images or marks[j].figure or marks[j].publication
                    or len(b.text) > 60 or not _SHARE_LINK.fullmatch(b.text)):
                break
            labels.add(b.text.casefold())
        if len(labels) == i - first:
            icons.update(range(first, i))
    return icons


def _comment_pair(rows: list[_Observed], marks: list[ArticleMark],
                  reviews: dict[int, str], i: int) -> bool:
    if i + 1 >= len(rows) or rows[i + 1].block.kind != "paragraph":
        return False
    for j in (i, i + 1):
        b, mark = rows[j].block, marks[j]
        if (j in reviews or mark.scope != marks[i].scope or b.region != "article" or mark.hint
                or mark.figure or mark.publication or mark.widget or b.link_ratio
                or b.literal_spans or b.notation or b.math_images or rows[j].masks):
            return False
    return bool(_COMMENT_INVITE.fullmatch(rows[i].block.text)
                and _COMMENT_COUNT.fullmatch(rows[i + 1].block.text))


def _component(kind: str, row: _Observed) -> str:
    b = row.block
    if kind == "share_bar" and row.words <= 6 and "no_terminal" in row.flags:
        if len(b.text) <= 64 and not has_number_or_negation(b.text):
            return "article_share"
    if b.link_ratio >= 0.35:
        return ""
    if kind == "media_footer" and len(b.text) <= 280 and "©" in b.text:
        return "article_caption"
    if kind == "script_notice" and len(b.text) <= 128 and _SCRIPT.fullmatch(b.text):
        return "article_widget"
    return ""


def _slide_numbers(rows: list[_Observed], marks: list[ArticleMark],
                   reviews: dict[int, str]) -> set[int]:
    """Only a complete sequence of interactive figures proves a slide count."""
    groups = defaultdict(list)
    for i, mark in enumerate(marks):
        if not (mark.scope and mark.figure and mark.interactive):
            continue
        b = rows[i].block
        if (i in reviews or mark.hint or mark.widget or mark.publication or mark.box
                or b.region != "article" or b.kind != "paragraph" or b.link_ratio
                or b.literal_spans or b.notation or b.math_images or rows[i].masks
                or (i and marks[i - 1].figure == mark.figure)
                or i + 1 == len(rows) or marks[i + 1].figure == mark.figure):
            continue
        match = re.fullmatch(r"([1-9][0-9]?)\s*/\s*([1-9][0-9]?)", b.text)
        if match:
            groups[mark.scope, mark.main, int(match[2])].append((i, int(match[1])))
    result = set()
    for (scope, main, total), items in groups.items():
        if total < 3 or total != len(items):
            continue
        if any(value != n for n, (_, value) in enumerate(items, 1)):
            continue
        # A series of slide labels alone does not distinguish quiz or lab data.
        # Each counter must lead a section, and each interval must include prose.
        levels = set()
        for n, (i, _) in enumerate(items):
            j = i + 1
            h = marks[j]
            if (not h.outline or h.hint or h.interactive or h.figure or h.publication or h.widget
                    or rows[j].block.region != "article" or rows[j].block.kind != "heading"
                    or rows[j].block.link_ratio or j in reviews or (h.scope, h.main) != (scope, main)):
                break
            levels.add(h.outline[1])
            if n + 1 < total:
                stop = items[n + 1][0]
                if not 1 <= stop - j - 1 <= 8 or not all(
                    k not in reviews and rows[k].block.kind == "paragraph" and rows[k].dense
                    and rows[k].block.region == "article" and not rows[k].flags
                    and not (marks[k].figure or marks[k].interactive or marks[k].widget)
                    and (marks[k].scope, marks[k].main) == (scope, main) for k in range(j + 1, stop)
                ):
                    break
        else:
            if len(levels) == 1:
                result.update(i for i, _ in items)
    return result


_CONTROL_TEXT = re.compile(
    r"(?:copy link|save (?:article|story|to bookmarks)|play (?:video|audio)(?: content)?|"
    r"view all [1-9]\d{0,3} (?:images|photos|slides)|"
    r"bağlantıyı kopyala|(?:videoyu|sesi) oynat|tüm fotoğrafları göster|copiar enlace|"
    r"reproducir vídeo|copier le lien|lire la vidéo|link kopieren|video abspielen)", re.I,
)
COPY_LABELS = frozenset({"copy", "copy code", "kopyala", "kodu kopyala", "copiar", "copier", "kopieren"})
_COPY = COPY_LABELS
_BOOKMARK = {"save", "print", "bookmark", "kaydet", "yazdır", "guardar", "imprimir", "drucken", "imprimer"}
_CONTINUE = {"story continues", "continue reading", "read the full story", "okumaya devam et", "seguir leyendo"}
_FALLBACK = re.compile(
    r"(?:your|this) browser (?:does not|doesn['’]t) support (?:the )?"
    r"(?:<audio>|<video>|audio|video)(?: element| tag)?[.]?", re.I,
)
_LISTEN = re.compile(
    r"(?:listen to|watch) (?:this|the) (?:article|story|video|report|episode)[.!]?", re.I,
)


_STEP_NUMBER = re.compile(r"([1-9][0-9]?)([.)])\s+\S")
_FEEDBACK = re.compile(r"(?:^|[-_\s])(?:error|validation[-_]message|hata|uyarı|uyari)(?:[-_\s]|$)", re.I)


def feedback_label(fields: dict[str, str]) -> bool:
    """Read only labels for a feedback element immediately after a control."""
    return fields.get("role", "").casefold() == "alert" or any(
        value and len(value) <= 512 and _FEEDBACK.search(value)
        for value in (fields.get("class"), fields.get("id"))
    )


def guided_feedback(rows: list[_Observed], ds: list[Decision], blocked: set[int],
                    i: int) -> tuple[range, range] | None:
    """Restore a repeated instruction under the next numbered heading, once."""
    status = ds[i]
    mark = status.block.article
    if (not mark or not (mark.scope or mark.main) or status.block.region not in {"article", "main"}
            or i < 4 or i + 2 >= len(ds) or not ds[i - 1].block.article
            or not ds[i - 1].block.article.interactive
            or ds[i - 1].reasons != ("context",) or not 1 <= rows[i - 1].words <= 6
            or status.reasons not in {("prose",), ("context",)} or len(status.block.text) > 420
            or any(c.isdigit() for c in status.block.text) or status.block.text.startswith(('"', '“', '«'))):
        return None
    start = i - 1
    if ds[i - 2].block.text.casefold() in {"or", "veya", "ya da", "yahut"}:
        start -= 1
    step = next((j for j in range(start - 1, max(-1, start - 6), -1)
                 if ds[j].block.kind == "heading"), None)
    end = i + 1
    if ds[end].block.kind == "paragraph" and rows[end].words <= 4 and ds[end].block.text.endswith(":"):
        end += 1
    if step is None or step + 1 >= start or end + 1 >= len(ds):
        return None
    first, second = ds[step], ds[end]
    a, b = first.block.article, second.block.article
    if (not a or not b or not a.outline or not b.outline or a.outline[1] != b.outline[1]
            or first.reasons != ("structured",) or ds[step + 1].reasons != ("prose",)
            or second.block.kind != "heading" or not 2 <= rows[end].words <= 20):
        return None
    old, new = _STEP_NUMBER.match(first.block.text), _STEP_NUMBER.match(second.block.text)
    if not old or not new or new[2] != old[2] or int(old[1]) + 1 != int(new[1]):
        return None
    for j in range(step, end + 2):
        d = ds[j]
        x, m = d.block, d.block.article
        if (j in blocked or d.masks or d.review_spans or x.region != status.block.region
                or not m or (m.scope, m.main) != (mark.scope, mark.main)
                or m.hint or m.publication or m.widget or m.figure or m.paper or m.box and j != i
                or m.interactive and j != i - 1 or x.link_ratio or x.notation or x.math_images
                or x.literal_spans or mask(x.text)[1] or set(rows[j].flags) - {"short", "no_terminal"}
                or j not in {step, end} and x.kind != "paragraph"
                or d.action != "keep" and d.reasons != ("detached_from_body",)):
            return None
    # Use word positions so punctuation and an extra directional word can vary.
    instruction = ds[end + 1].block.text
    if not 6 <= rows[end + 1].words <= 24 or len(instruction) > 180 or rows[end + 1].flags:
        return None
    words = re.findall(r"\w+", status.block.text.casefold())
    repeat = re.findall(r"\w+", instruction.casefold())
    if len(words) < len(repeat) + 4 or not (words[-len(repeat):] == repeat
                                            or words[-len(repeat) - 1:-1] == repeat):
        return None
    return range(start, i + 1), range(end, end + 2)


def _control(i: int, rows: list[_Observed], marks: list[ArticleMark]) -> bool:
    """Require a standalone interactive control with an explicit action."""
    row, m = rows[i], marks[i]
    b = row.block
    if (not m.interactive or not (m.scope or m.main) or m.hint or m.figure or m.widget or m.box
            or m.publication or m.paper or b.kind not in {"paragraph", "list"} or b.link_ratio
            or b.region not in {"article", "main"} or len(b.text) > 64
            or b.literal_spans or b.notation or b.math_images or row.masks):
        return False
    label = b.text.replace("İ", "i").casefold()
    if _CONTROL_TEXT.fullmatch(b.text):
        return True

    def same(j: int) -> bool:
        return (0 <= j < len(rows) and rows[j].block.region == b.region
                and (marks[j].scope, marks[j].main) == (m.scope, m.main))

    if label in _COPY:
        return any(same(j) and rows[j].block.kind == "code" for j in (i - 1, i + 1))
    if label in _BOOKMARK:
        return any(same(j) and marks[j].hint in {"article_metadata", "article_header", "article_title"}
                   for j in range(i - 3, i + 2))
    return label in _CONTINUE and all(
        same(j) and rows[j].dense and not rows[j].flags and rows[j].block.kind == "paragraph"
        for j in (i - 1, i + 1)
    )


def _player(i: int, rows: list[_Observed], marks: list[ArticleMark]) -> range:
    """Match a playback caption, optional app prompt and a browser fallback in one figure."""
    m = marks[i]
    b = rows[i].block
    if (i == 0 or not m.figure or not m.scope or m.hint or b.link_ratio or len(b.text) > 96
            or not _FALLBACK.fullmatch(b.text)):
        return range(0)
    j = i - 1
    prompt = rows[j].block
    if not marks[j].hint and j and 0 < prompt.link_ratio < 0.5 and len(prompt.text) <= 160:
        if not re.fullmatch(r"(?:enjoy|find|discover) more (?:audio|videos?|podcasts?)\b"
                            r"[^.!?]{1,96}\b(?:ios|android|app)[.!]?", prompt.text, re.I):
            return range(0)
        j -= 1
    if marks[j].hint != "article_caption" or not _LISTEN.fullmatch(rows[j].block.text):
        return range(0)
    for k in range(j, i + 1):
        part, mark = rows[k].block, marks[k]
        if (mark.figure != m.figure or mark.scope != m.scope or part.region != "article"
                or part.kind != "paragraph" or part.literal_spans or part.notation or part.math_images
                or mark.interactive or mark.publication or mark.widget or rows[k].masks):
            return range(0)
    return range(j + 1, i + 1)


_COMMENT_LIST = re.compile(
    r"(?:^|[\s_-])(?:comments?[-_]+(?:list|thread|feed)|list[-_]+comments?|"
    r"commentlist|discussion[-_]list|yorum[-_]listesi|lista[-_]comentarios)(?:$|[\s_-])", re.I,
)
_REPLY = re.compile(r"(?:reply|yanıtla|cevap ver|responder|répondre|antworten)[!…]?", re.I)


_COMMENTS_SECTION = re.compile(
    r"(?:^|[\s_-])(?:comments|reader[-_]comments|comment[-_](?:area|section)|"
    r"yorumlar|okur[-_]yorumları|yorum[-_](?:alanı|bolumu|bölümü))(?:$|[\s_-])", re.I,
)


def comments_section(fields: dict[str, str]) -> bool:
    return any(0 < len(value) <= 512 and _COMMENTS_SECTION.search(value)
               for value in (fields.get("class", ""), fields.get("id", "")))


def mark_comments(blocks: list[Block], start: int, stories: dict[tuple[int, int], int]) -> None:
    """Confirm a closed, labeled comments area immediately after one article in main."""
    size = len(blocks) - start
    if start < 4 or not 2 <= size <= 256:
        return
    title = blocks[start]
    m = title.article
    before = blocks[start - 1].article
    if (not m or not m.main or m.scope or title.kind != "heading" or title.link_ratio
            or not before or not before.scope or stories.get((0, m.main)) != before.scope
            or not _COMMENT_COUNT.fullmatch(title.text)):
        return
    messages = 0
    for j in range(start, len(blocks)):
        b = blocks[j]
        a = b.article
        if (not a or a.scope or a.main != m.main or b.region != "main" or a.box or a.hint
                or a.paper or a.widget or a.interactive or a.page_form or a.figure or a.publication
                or b.literal_spans or b.math_images or b.notation or len(b.text) > 2400
                or (j != start and b.kind not in {"paragraph", "list"})):
            return
        messages += b.kind == "paragraph" and b.link_ratio < 0.2 and len(b.text) >= 40
    if messages:
        blocks[start] = replace(title, article=replace(m, box=("reader_comments", size)))


def reader_comments(i: int, rows: list[_Observed], marks: list[ArticleMark],
                    reviews: dict[int, str]) -> range:
    """The discussion cannot itself supply evidence for a story or set its boundaries."""
    box = marks[i].box
    if not i or not box or not 2 <= box[1] <= 256 or box[0] != "reader_comments":
        return range(0)
    end = i + box[1]
    if end > len(rows) or (end < len(rows) and rows[end].block.region not in {"footer", "nav"}):
        return range(0)
    scope = marks[i - 1].scope
    text = set()
    titled = False
    for j in range(i - 1, max(-1, i - 513), -1):
        if marks[j].scope != scope:
            break
        row = rows[j]
        b = row.block
        if b.kind == "heading" and not b.link_ratio and marks[j].hint == "article_title":
            titled = True
            break
        if (row.dense and not row.flags and b.kind == "paragraph" and b.region == "article"
                and not marks[j].hint and not marks[j].box and j not in reviews):
            text.add(b.text)
    return range(i, end) if titled and len(text) >= 3 else range(0)


def comment_list(fields: dict[str, str]) -> bool:
    return any(len(value) <= 512 and _COMMENT_LIST.search(value)
               for value in (fields.get("class", ""), fields.get("id", "")))


def mark_replies(blocks: list[Block], start: int) -> None:
    """Recognize complete visitor messages delimited by a header and a reply link."""
    if not 9 <= len(blocks) - start <= 512:
        return
    first = blocks[start]
    owner = first.article
    if not owner or owner.box or not owner.scope or first.region != "article":
        return
    end = len(blocks)
    if blocks[-1].link_ratio == 1 and not _REPLY.fullmatch(blocks[-1].text):
        end -= 1  # Unrelated, fully linked continuation control.
    authors = set()
    count = 0
    need_header = True
    content = 0
    for i in range(start, end):
        b = blocks[i]
        m = b.article
        if (not m or m.scope != owner.scope or b.region != first.region or m.figure or m.widget
                or m.publication or b.kind not in {"list", "quote"} or b.literal_spans
                or b.math_images or b.notation or len(b.text) > 2400):
            return
        if need_header:
            if (m.hint != "article_header" or b.kind != "list" or len(b.text) > 80
                    or word_count(b.text) > 6 or b.link_ratio or not b.text.strip()):
                return
            authors.add(b.text.casefold())
            need_header = False
        elif m.hint:
            return
        elif b.kind == "list" and b.link_ratio == 1 and _REPLY.fullmatch(b.text):
            if not content:
                return
            count += 1
            need_header = True
            content = 0
        elif b.link_ratio < 0.35:
            content += b.kind == "list"
        else:
            return
    if need_header and count >= 3 and len(authors) >= 3:
        mark = replace(owner, box=("comment_thread", end - start))
        blocks[start] = replace(first, article=mark)


def widget_reviews(rows: list[_Observed], marks: list[ArticleMark],
                   reviews: dict[int, str]) -> dict[int, str]:
    """Match isolated interface labels or compound prompts near established prose."""
    support = defaultdict(set)
    candidates = {}
    ads = Counter()
    comments = []
    last = {mark.scope: i for i, mark in enumerate(marks)
            if mark.scope and rows[i].block.region == "article"}
    titles = Counter()
    substantial = set()
    notices = []
    follows = {}
    last_prose = {}
    slides = _slide_numbers(rows, marks, reviews)
    icons = _share_controls(rows, marks, reviews)
    for end in last.values():
        icons.update(_reaction_bar(rows, marks, end, reviews))
    sizes = Counter(mark.widget for mark in marks if mark.widget)
    for i, (row, mark) in enumerate(zip(rows, marks, strict=True)):
        b = row.block
        key = mark.scope, mark.main, b.region
        if mark.box and mark.box[0] == "comment_thread" and len(support[key]) >= 2:
            # Quotes inside a reply can otherwise look like a second run of dense prose.
            for j in range(i, min(len(rows), i + mark.box[1])):
                if j not in reviews and rows[j].block.link_ratio < 0.35:
                    candidates[j] = key, "article_comments"
        if i not in reviews and mark.interactive and _control(i, rows, marks):
            candidates[i] = key, "article_widget"
            continue
        if mark.figure and i not in reviews:
            for part in _player(i, rows, marks):
                if part not in reviews:
                    candidates[part] = key, "article_widget"
        if i in slides:
            candidates[i] = key, "slide_number"
            continue
        if i in icons:
            candidates[i] = key, "article_share"
            continue
        if mark.scope and b.region == "article":
            if mark.hint == "article_title" and b.kind == "heading" and not b.link_ratio:
                titles[mark.scope] += 1
            if b.kind == "heading" and _comment_pair(rows, marks, reviews, i):
                comments.append(i)
        if mark.box == ("ad_slot", 1) and i not in reviews and not row.masks:
            candidates[i] = key, "article_widget"
            continue
        if (i in reviews or mark.hint or mark.figure or mark.publication
                or b.kind != "paragraph" or b.region not in {"main", "body", "article"}
                or b.literal_spans or b.notation or b.math_images or row.masks):
            continue
        if mark.widget:
            if sizes[mark.widget] == 1:
                if (mark.widget[0] == "disclosure" and not mark.interactive and last.get(mark.scope) == i
                        and _commission(row)):
                    candidates[i] = key, "article_promotion"
                elif label := _component(mark.widget[0], row):
                    candidates[i] = key, label
            continue
        if last.get(mark.scope) == i and (
                _closing_notice(i, rows, marks)
                or (i and not mark.interactive and marks[i - 1].scope == mark.scope
                    and reviews.get(i - 1) == "article_metadata" and moderation_pause(row))):
            notices.append(i)
            continue
        reason = ""
        if len(b.text) <= 200:
            if (mark.scope and not b.link_ratio and row.words == 1
                    and b.text.casefold().strip(" -–—:") in AD_LABELS):
                ads[key] += 1
                candidates[i] = key, "ad"
                continue
            if _SHARE_PROMPT.fullmatch(b.text) and not has_number_or_negation(b.text):
                reason = "article_share"
            elif (mark.scope or mark.main) and 0 < b.link_ratio < 0.52 and _FOLLOW.fullmatch(b.text):
                follows[i] = key
                continue
            elif (mark.scope and b.link_ratio and _OFFER.fullmatch(b.text)
                  and not has_number_or_negation(re.sub(r"\d+", "", b.text))):
                reason = "article_promotion"
            elif mark.scope and b.link_ratio and _SUBSCRIBE.fullmatch(b.text):
                reason = "article_promotion"
        if mark.scope and len(b.text) <= 600 and b.text.startswith("[") and _BUTTON.fullmatch(b.text):
            reason = "article_widget"
        if reason:
            candidates[i] = key, reason
        elif row.dense and not row.flags and len(support[key]) < 2:
            support[key].add(b.text)
        if not reason and row.dense:
            last_prose[key] = i
            if row.words >= 40 and set(row.flags) <= {"no_terminal"}:
                substantial.add(key)
    for i, key in follows.items():
        if last_prose.get(key, i) < i:
            candidates[i] = key, "article_share"
    for i in comments:
        key = marks[i].scope, marks[i].main, "article"
        if last[key[0]] == i + 1:
            candidates[i] = candidates[i + 1] = key, "article_comments"
    confirmed = {i: "article_widget" if reason == "ad" else reason
                 for i, (key, reason) in candidates.items()
                 if len(support[key]) >= 2 and (reason != "ad" or ads[key] >= 2)}
    for i in notices:
        key = marks[i].scope, marks[i].main, "article"
        if titles[key[0]] == 1 and (len(support[key]) >= 2 or key in substantial):
            confirmed[i] = "article_comments"
    return confirmed


_LINK_BOXES = ("related", "related-links", "related-posts", "related-stories", "sibling-links",
               "story-links", "more-posts", "more-stories", "post-navigation", "recommendations")
_BOX_SUFFIXES = tuple("-" + name for name in _LINK_BOXES)
_SIGNUP_BOXES = {"signup", "sign-up", "newsletter", "subscribe", "callout", "subscription", "newsletter-signup"}
_RECOMMEND = re.compile(
    r"(?:related|see also|also read|veja também|você pode gostar|publicações relacionadas|"
    r"ilginizi çekebilir|bunları da beğenebilirsiniz|también te puede gustar)[ :：?.…]*", re.I,
)
_SIGNUP = re.compile(
    r"(?:subscribe|sign up|newsletter|abone ol(?:un)?|bülten|suscríbete|assine|inscrivez-vous)[!:：]*", re.I,
)
_SIGNUP_CALL = re.compile(
    r"(?:(?:please )?(?:subscribe to|sign up for|join our)|(?:ücretsiz )?bültenimize|suscríbete a|assine|inscrivez-vous à)\b",
    re.I,
)


def box_kind(tag: str, classes: str) -> str:
    if len(classes) > 1024:
        return ""
    for name in classes.lower().replace("_", "-").split():
        if tag in {"h2", "h3", "h4", "h5", "h6"}:
            if name.replace("-", "") in {"relatedpoststitle", "relatedstoriestitle", "recommendationstitle"}:
                return "cards"
        elif name in _SIGNUP_BOXES:
            return "signup"
        elif name in _LINK_BOXES or ("-" in name and name.endswith(_BOX_SUFFIXES)):
            return "links"
    return ""


def _related(b: Block) -> bool:
    return bool(len(b.text) <= 96 and (preview_label(b.text) or _RECOMMEND.fullmatch(b.text)))


def _link_list(items: list[Block]) -> bool:
    if not 2 <= len(items) <= 12:
        return False
    titles = set()
    for b in items:
        if (b.kind != "list" or b.link_ratio <= 0.9 or not 15 <= len(b.text) <= 240
                or not b.article or b.article.interactive or b.literal_spans or b.notation or b.math_images
                or mask(b.text)[1]):
            return False
        titles.add(b.text.casefold())
    return len(titles) == len(items)


def link_interruption(rows: list[_Observed], index: int, reviews: dict[int, str]) -> range:
    """Avoid losing a real conclusion just because a link box precedes it."""
    label = rows[index]
    b = label.block
    mark = b.article
    if (not mark or not mark.box or mark.box[0] != "links" or not index or b.link_ratio
            or b.kind not in {"heading", "paragraph"} or mark.interactive or b.literal_spans
            or b.notation or b.math_images or label.masks
            or set(label.flags) - {"short", "no_terminal"} or not _related(b)):
        return range(0)
    end = index + mark.box[1]
    if not 3 <= mark.box[1] <= 13 or end >= len(rows):
        return range(0)
    left, right = rows[index - 1], rows[end]
    if left.block.text == right.block.text:
        return range(0)
    for edge in (left, right):
        if (not edge.dense or edge.flags or edge.masks or edge.block.kind != "paragraph"
                or len(edge.block.text) < 100 or edge.block.link_ratio or mask(edge.block.text)[1]):
            return range(0)
    for i in range(index - 1, end + 1):
        block = rows[i].block
        current = block.article
        if (i in reviews or not current or current.scope != mark.scope or current.main != mark.main
                or block.region != b.region or current.interactive or current.hint or current.figure
                or current.widget or current.publication or rows[i].masks):
            return range(0)
    if not _link_list([r.block for r in rows[index + 1:end]]):
        return range(0)
    return range(index, end)


def _anchor(d: Decision) -> bool:
    return (d.action == "keep" and d.reasons == ("prose",) and not d.masks
            and d.block.kind == "paragraph" and d.block.region in {"body", "article", "main"}
            and d.block.link_ratio < 0.35 and len(d.block.text) >= 100)


_PRICE_REQUEST = re.compile(
    r"(?:get (?:a )?price|ask for (?:a )?price|request (?:a )?quote|fiyat al(?:ın)?|"
    r"fiyat sor(?:un)?|teklif al(?:ın)?|fiyat iste(?:yin)?)[!›→]*", re.I,
)
_CASH = r"(?:\d{1,7}|\d{1,3}(?:[.,]\d{3}){1,2})(?:[.,]\d{2})?"
_AMOUNT = rf"(?:[€$£₺] ?{_CASH}|{_CASH} ?(?:TL|TRY|USD|EUR|GBP|[₺€$£]))"
_PRICED = re.compile(rf"(.{{2,48}}) {_AMOUNT}", re.I)
_PRODUCT_LIST = {"products", "product-grid", "product-list", "products-grid", "ürünler", "ürün-listesi"}


def product_list(classes: str) -> bool:
    return (0 < len(classes) <= 512
            and not _PRODUCT_LIST.isdisjoint(classes.lower().replace("_", "-").split()))


def _product_name(text: str) -> bool:
    return bool(2 <= len(text) <= 72 and word_count(text) <= 8 and text[:1].isupper()
                and not has_number_or_negation(text)
                and all(c.isalpha() or c in " -'’&" for c in text))


_SELLER = re.compile(
    rf"{_AMOUNT}(?: {_AMOUNT})? (?:at |from |satıcı: |[-–—|] )([^\W\d_](?:[^\W\d_]|[ &'’-]){{0,47}})",
    re.I,
)


def repeated_offers(ds: list[Decision], span: tuple[int, int]) -> set[int]:
    """Review only repeated names above linked prices when the story retains the full name."""
    start, end = span
    labels = {}

    def clean(d: Decision) -> bool:
        b = d.block
        m = b.article
        return bool(m and (m.main or m.scope) and b.region in {"main", "article"} and b.kind == "paragraph"
                    and not (m.hint or m.figure or m.interactive or m.widget or m.publication or m.box
                             or m.page_form or m.paper or m.component or d.masks or d.review_spans
                             or b.literal_spans or b.math_images or b.notation))

    def owner(d: Decision) -> tuple[str, int, int]:
        b = d.block
        return b.region, b.article.main, b.article.scope

    for i in range(start, end - 1):
        d = ds[i]
        if d.reasons != ("context",) or d.action != "keep" or d.block.link_ratio:
            continue
        link = ds[i + 1]
        if (link.reasons != ("link_collection",) or link.block.link_ratio != 1 or link.kept_text
                or not clean(d) or not clean(link) or owner(d) != owner(link)
                or not _product_name(d.block.text) or word_count(d.block.text) < 2 or len(link.block.text) > 100):
            continue
        if match := _SELLER.fullmatch(link.block.text):
            labels[i] = owner(d), match[1].casefold()

    groups = defaultdict(dict)
    for i, key in labels.items():
        j = i + 2
        while j <= i + 10 and labels.get(j) == key:
            j += 2
        name = ds[i].block.text.casefold()
        for k in range(j, min(j + 3, end + 1)):
            prose = ds[k]
            if (not _anchor(prose) or prose.block.link_ratio or not clean(prose)
                    or owner(prose) != key[0] or len(prose.block.text) > 4096):
                break
            text = prose.block.text.casefold()
            offset = text.find(name)
            if offset < 0:
                continue
            left = text[offset - 1] if offset else " "
            right = text[offset + len(name):offset + len(name) + 1] or " "
            # A partial match inside a model code is not a second copy.
            if not (left.isalnum() or right.isalnum() or left in "-_+" or right in "-_+"):
                groups[key][name] = i
                break
    return {i for group in groups.values() if len(group) >= 3 for i in group.values()}


def mark_products(blocks: list[Block], start: int) -> None:
    """A closed offer grid must mix displayed prices and explicit price requests."""
    size = len(blocks) - start
    if not 7 <= size <= 36:
        return
    m = blocks[start].article
    if not m or not m.scope:
        return
    for b in blocks[start:]:
        a = b.article
        if (not a or a.scope != m.scope or a.main != m.main or b.region != "article"
                or a.hint or a.interactive or a.paper or a.box or a.figure or a.widget or a.page_form
                or a.publication or b.notation or b.math_images or b.literal_spans or len(b.text) > 96
                or mask(b.text)[1]):
            return
    names = set()
    prices = requests = matched = 0
    i = start
    while i < len(blocks) - 1:
        head, link = blocks[i:i + 2]
        if (head.kind != "heading" or head.link_ratio or not _product_name(head.text)
                or link.kind != "list" or not link.link_ratio):
            return
        i += 2
        if link.link_ratio == 1:
            if (i >= len(blocks) or blocks[i].kind != "list" or blocks[i].link_ratio != 1
                    or not _PRICE_REQUEST.fullmatch(blocks[i].text)):
                return
            category = link.text
            requests += 1
            i += 1
        elif price := _PRICED.fullmatch(link.text):
            category = price[1]
            prices += 1
        else:
            return
        if not _product_name(category):
            return
        name = head.text.casefold()
        names.add(name)
        matched += f" {category.casefold()} " in f" {name} "
    if (i == len(blocks) and prices and requests and 3 <= len(names) == prices + requests <= 12
            and matched >= len(names) - 1):
        blocks[start] = replace(blocks[start], article=replace(m, box=("product_grid", size)))


def product_break(index: int, rows: list[_Observed], marks: list[ArticleMark],
                  reviews: dict[int, str]) -> range:
    """Retain catalogs. Only skip grids bounded by the same narrative on both sides."""
    grid = marks[index]
    if not grid.box or grid.box[0] != "product_grid" or not 7 <= grid.box[1] <= 36:
        return range(0)
    stop = index + grid.box[1]
    if not index or stop + 1 >= len(rows):
        return range(0)
    left, head, right = (rows[j].block for j in (index - 1, stop, stop + 1))
    parent = marks[index - 1].paragraph_parent
    heading = marks[stop].outline
    if (not parent or not heading or heading[0] != parent or head.kind != "heading" or head.link_ratio
            or marks[stop + 1].paragraph_parent != parent or left.text.endswith((":", "："))
            or left.text == right.text or not 200 <= len(left.text) + len(right.text) <= 4000):
        return range(0)
    for j in (index - 1, stop + 1):
        r = rows[j]
        list_intro = (j > stop and r.flags == ("no_terminal",) and r.block.text.endswith((":", "："))
                      and j + 1 < len(rows) and rows[j + 1].block.kind == "list"
                      and not rows[j + 1].flags and marks[j + 1].scope == grid.scope)
        if (r.block.kind != "paragraph" or r.block.link_ratio >= 0.35 or len(r.block.text) < 70
                or r.words < 10 or (r.flags and not list_intro)):
            return range(0)
    for j in range(index - 1, stop + 2):
        m, b = marks[j], rows[j].block
        if (j in reviews or rows[j].masks or b.region != "article" or m.scope != grid.scope or m.main != grid.main
                or m.figure or m.hint or m.interactive or m.widget or m.publication or m.paper or m.page_form
                or (m.box and j != index) or b.literal_spans or b.notation or b.math_images):
            return range(0)
    context = (left.text + " " + head.text + " " + right.text).casefold()
    if any(r.block.text.casefold() in context for r in rows[index:stop] if r.block.kind == "heading"):
        return range(0)
    return range(index, stop)


_POST_CREDIT = re.compile(
    r"[—–-] [^@\r\n\d]{1,80} \(@\w{1,32}\) ([^\W\d_]{3,12}) (\d{1,2}), ((?:19|20)\d{2})", re.I,
)


def _post_credit(text: str) -> bool:
    matched = _POST_CREDIT.fullmatch(text)
    return bool(matched and calendar_day(matched[1], int(matched[2]), int(matched[3])))


def mark_post(blocks: list[Block], start: int) -> None:
    """Keep the bounds only if all text above the signature is link-heavy."""
    size = len(blocks) - start
    if not 2 <= size <= 8:
        return
    credit = blocks[-1]
    owner = credit.article
    if (not owner or not owner.scope or credit.region != "article"
            or not 0 < credit.link_ratio < 0.52 or not _post_credit(credit.text)):
        return
    for i in range(start, len(blocks)):
        b = blocks[i]
        m = b.article
        if (not m or m.scope != owner.scope or b.region != credit.region or b.kind != "quote"
                or m.hint or m.box or m.figure or m.widget or m.interactive or m.publication
                or b.literal_spans or b.notation or b.math_images or len(b.text) > 560
                or (i < len(blocks) - 1 and b.link_ratio < 0.52)):
            return
    first = blocks[start]
    if first.article:
        blocks[start] = replace(first, article=replace(first.article, box=("linked_post", size)))


# Destination syntax may corroborate a visible action or credit. Do not
# identify a publisher or store the host. Only canonical absolute links
# with a simple authority qualify, including two-part country suffixes.
_ORIGIN = r"https://(?:www\.)?[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.(?:[a-z]{2,63}|[a-z]{2,3}\.[a-z]{2})"
_STATUS = re.compile(
    _ORIGIN + r"/@?(\w{1,32})/(?:status|posts?|messages?|notes?|updates?)/([1-9]\d{4,23})(?:\?[^#\s]+)?",
    re.I | re.ASCII,
)
_POST_CLASS = re.compile(r"(?:(?:embedded|social|shared)[-_](?:post|status)|(?:[\w-]+[-_])?tweet)")


def post_container(classes: str) -> bool:
    return len(classes) <= 512 and any(_POST_CLASS.fullmatch(token) for token in classes.lower().split())


_STREAM_TITLES = {"tweets", "social posts", "social media posts", "reactions on social media",
                  "sosyal medya paylaşımları", "sosyal medyadan tepkiler", "publicaciones en redes sociales"}
_RESPONSES = re.compile(
    r"\b(?:critics|reactions?|responded|replies|replied|reacted|commenters|responses|weighed in|"
    r"tepkiler\w*|yanıtlar\w*|yorumcular\w*|tepkisini|reacciones|respuestas)\b", re.I,
)


def post_target(fields: dict[str, str]) -> tuple[str, str] | None:
    """Check a claimed author and post identifier against the visible signature."""
    if (fields.keys() - {"href", "rel", "target", "title", "lang", "dir"}
            or set(fields.get("rel", "").lower().split()) - {"noopener", "noreferrer", "nofollow"}
            or fields.get("target", "").lower() not in {"", "_blank", "_self"}):
        return None
    raw = fields.get("href", "")
    match = _STATUS.fullmatch(raw) if len(raw) <= 512 else None
    return (match[1].lower(), match[2]) if match else None


def _signed_post(blocks: list[Block], first: int, stop: int, name: str) -> bool:
    credit = blocks[stop - 1]
    m = credit.article
    match = _POST_CREDIT.fullmatch(credit.text)
    if (not m or not m.scope or not match or not _post_credit(credit.text)
            or not credit.text[:match.start(1)].lower().endswith(f"(@{name}) ")
            or not credit.link_ratio):
        return False
    for i in range(first, stop):
        b = blocks[i]
        mark = b.article
        if (b.region != "article" or b.kind != "quote" or not mark or mark.scope != m.scope
                or mark.figure or mark.widget or mark.publication or mark.hint or mark.interactive
                or b.math_images or b.literal_spans or b.notation or len(b.text) > 560 or mask(b.text)[1]
                or (mark.box and mark.box != ("linked_post", stop - first))
                or (i < stop - 1 and _post_credit(b.text))):
            return False
    return True


def mark_post_runs(blocks: list[Block], posts: list[tuple[int, int, str, str]]) -> None:
    """Mark uninterrupted runs only. A standalone ad label can split two posts."""
    pos = 0
    while pos < len(posts):
        first = pos
        pos += 1
        while pos < len(posts):
            prev, start = posts[pos - 1][1], posts[pos][0]
            if prev != start and not (
                prev + 1 == start and blocks[prev].kind == "paragraph" and not blocks[prev].link_ratio
                and blocks[prev].text.casefold() in AD_LABELS
            ):
                break
            pos += 1
        group = posts[first:pos]
        if (not 4 <= len(group) <= 12 or len({p[2] for p in group}) < 4
                or len({p[3] for p in group}) != len(group)):
            continue
        start, end = group[0][0], group[-1][1]
        b = blocks[start]
        if (not start or not b.article or b.article.box or end - start > 96
                or not all(_signed_post(blocks, i, j, name) for i, j, name, _ in group)):
            continue
        blocks[start] = replace(b, article=replace(b.article, box=("post_run", end - start)))


def post_break(i: int, rows: list[_Observed], marks: list[ArticleMark],
               reviews: dict[int, str]) -> range:
    """A bounded post list between matching headings cannot split direct prose."""
    box = marks[i].box
    if not box or box[0] != "post_run" or i < 4 or not 8 <= box[1] <= 96:
        return range(0)
    end = i + box[1]
    heading = marks[i - 1].outline
    if (end + 1 >= len(rows) or not heading or not heading[1] or marks[end].outline != heading
            or rows[i - 1].block.text.casefold().rstrip(":：") not in _STREAM_TITLES
            or rows[i - 1].block.text == rows[end].block.text):
        return range(0)
    for j in (i - 4, i - 3, i - 2, i - 1, end, end + 1):
        row, mark = rows[j], marks[j]
        b = row.block
        if (j in reviews or mark.scope != marks[i].scope or b.region != "article"
                or mark.box or mark.widget or mark.interactive or b.link_ratio or row.masks
                or b.literal_spans or b.notation or b.math_images or mask(b.text)[1]):
            return range(0)
        if j in {i - 1, end}:
            if b.kind != "heading" or set(row.flags) - {"short", "no_terminal"}:
                return range(0)
        elif (not row.dense or row.flags or b.kind != "paragraph" or len(b.text) < 100
              or mark.paragraph_parent != heading[0] or opening_prompt(b.text)):
            return range(0)
    return range(i, end)


def post_runs(ds: list[Decision], boxes: list[int]) -> dict[int, str]:
    """Separate a titled social feed or closing reaction roundup from independent reporting."""
    candidates = [(i, m) for i in boxes if i >= 3 and (m := ds[i].block.article)
                  and m.box and m.box[0] == "post_run"]
    if not candidates:
        return {}
    last = {d.block.article.scope: j for j, d in enumerate(ds)
            if d.action in {"keep", "partial"} and d.block.article and d.block.article.scope}
    result = {}
    for i, mark in candidates:
        end = i + mark.box[1]
        if not i < end <= len(ds) or end - i > 96:
            continue
        lead = ds[i - 1]
        b = lead.block
        if (lead.action != "keep" or lead.masks or lead.review_spans or b.link_ratio
                or not b.article or b.article.scope != mark.scope or b.region != "article"
                or mask(b.text)[1] or len(b.text) > 240):
            continue
        titled = (b.kind == "heading" and b.article.outline and lead.reasons == ("structured",)
                  and b.text.casefold().rstrip(":：") in _STREAM_TITLES)
        after = ds[end] if end < len(ds) else None
        closing = last.get(mark.scope, -1) < end and (
            not after or after.block.region != "article" or (
                after.action == "review" and after.reasons == ("article_promotion",)
                and "publisher_notice" in after.evidence
            )
        )
        if titled:
            if not closing and not (
                after and after.action == "keep" and after.block.kind == "heading"
                and after.block.article and after.block.article.outline == b.article.outline
            ):
                continue
        elif not (closing and lead.reasons == ("prose",) and _RESPONSES.search(b.text)):
            continue
        if len({d.block.text for d in ds[max(0, i - 32):i - 1] if _anchor(d)
                and d.block.article and d.block.article.scope == mark.scope}) < 3:
            continue
        entries = {}
        first = True
        for j in range(i, end):
            d = ds[j]
            x = d.block
            if (not x.article or x.article.scope != mark.scope or x.region != "article"
                    or d.masks or d.review_spans):
                break
            if first and d.reasons == ("ui_text",) and x.text.casefold() in AD_LABELS:
                continue
            if (x.kind != "quote" or not ((d.action == "keep" and d.reasons == ("structured",))
                    or (d.action == "review" and (d.reasons in {("web_ui",), ("linked_structure",)}
                                                  or "orphaned_credit" in d.evidence)))):
                break
            entries[j] = "post_start" if first else "post_feed"
            first = _post_credit(x.text)
        else:
            if first and sum(v == "post_start" for v in entries.values()) >= 4:
                if titled:
                    result[i - 1] = "post_heading"
                result.update(entries)
    return result


_DAY_FIRST = re.compile(r"[—–-] [^@\r\n\d]{1,80} \(@\w{1,32}\) (\d{1,2}) ([^\W\d_]{3,12}) ((?:19|20)\d{2})")
_MEDIA_END = re.compile(r"(?:^|\s)(?:https?://)?(?:[\w-]+\.)+[\w-]+/[^\s]{1,80}$", re.I)
_REPORTING = re.compile(
    r"\b(?:said|wrote|quoted|statement|explained|reported|told|according to|söyledi|açıkladı|"
    r"dedi|yazdı|ifade etti|açıklamasında|alıntı)\b", re.I,
)


def _dated_card(text: str) -> bool:
    if stamp := _DAY_FIRST.fullmatch(text):
        return calendar_day(stamp[2], int(stamp[1]), int(stamp[3]))
    return _post_credit(text)


def mark_media_card(blocks: list[Block], start: int, end: int) -> None:
    """Keep the boundaries of a single short media teaser with its own linked signature."""
    if not 3 <= end - start <= 5 or start == 0 or end >= len(blocks):
        return
    first, tail, credit = blocks[start], blocks[end - 2], blocks[end - 1]
    owner = first.article
    if (not owner or not owner.scope or not 0 < credit.link_ratio < 0.52
            or not _dated_card(credit.text) or not 0.25 <= tail.link_ratio <= 0.65
            or len(tail.text) > 120 or not _MEDIA_END.search(tail.text)):
        return
    for i in range(start, end):
        b = blocks[i]
        m = b.article
        if (not m or m.scope != owner.scope or m.figure != owner.figure or b.region != "article"
                or b.kind != "quote" or m.hint or m.widget or m.interactive or m.box or m.publication
                or m.page_form or b.literal_spans or b.notation or b.math_images
                or len(b.text) > 220 or mask(b.text)[1]):
            return
        if i < end - 1 and (any(c in b.text for c in '"“”«»') or _REPORTING.search(b.text)):
            return
        if i < end - 2 and (b.link_ratio or _dated_card(b.text)):
            return
    blocks[start] = replace(first, article=replace(owner, box=("media_card", end - start)))


def media_card(ds: list[Decision], boxes: list[int]) -> range:
    """Protect sources, incomplete decisions and articles built around a post."""
    for i in boxes:
        mark = ds[i].block.article
        if not mark or not mark.box or mark.box[0] != "media_card":
            continue
        end = i + mark.box[1]
        if not 0 < i < end < len(ds) or not 3 <= end - i <= 5:
            return range(0)
        if any(d.action != "keep" or d.masks or d.review_spans or d.reasons != ("structured",)
               for d in ds[i:end]):
            return range(0)
        before, after = ds[i - 1], ds[end]
        if (not _anchor(before) or not _anchor(after) or _REPORTING.search(before.block.text[-120:])
                or any(not d.block.article or d.block.article.scope != mark.scope for d in (before, after))):
            return range(0)
        if sum(1 for d in ds if _anchor(d) and d.block.article and d.block.article.scope == mark.scope) < 3:
            return range(0)
        return range(i, end)
    return range(0)


def mark_media_clips(blocks: list[Block], posts: list[tuple[int, int]]) -> None:
    """Retain only bounds of short, signed attachments, after checking whole feeds."""
    for start, end in posts:
        if end - start != 2 or not 0 < start < end < len(blocks):
            continue
        body, credit = blocks[start:end]
        owner = body.article
        if (not owner or not owner.scope or not 0.30 <= body.link_ratio < 0.52
                or not 0 < credit.link_ratio < 0.52 or len(body.text) > 120
                or not _dated_card(credit.text)):
            continue
        tail = _MEDIA_END.search(body.text)
        if (not tail or not tail.start() or has_number_or_negation(body.text[:tail.start()])
                or any(c in body.text for c in '"“”«»') or _REPORTING.search(body.text)):
            continue
        for b in (body, credit):
            m = b.article
            if (not m or m.scope != owner.scope or m.figure or b.region != "article"
                    or b.kind != "quote" or m.hint or m.widget or m.interactive or m.box or m.publication
                    or m.page_form or b.literal_spans or b.notation or b.math_images or mask(b.text)[1]):
                break
        else:
            blocks[start] = replace(body, article=replace(owner, box=("media_clip", 2)))


def media_clips(ds: list[Decision], boxes: list[int]) -> list[range]:
    """Require two separate clips surrounded by independent reporting in a single article."""
    candidates = defaultdict(list)
    for i in boxes:
        mark = ds[i].block.article
        if not mark or mark.box != ("media_clip", 2) or not 0 < i < i + 2 < len(ds):
            continue
        body, credit = ds[i:i + 2]
        if (body.action != "keep" or body.reasons != ("structured",)
                or body.masks or credit.masks or body.review_spans or credit.review_spans
                or (credit.action, credit.reasons) not in {("keep", ("structured",)), ("drop", ("block_copy",))}):
            continue
        before, after = ds[i - 1], ds[i + 2]
        if (not _anchor(before) or not _anchor(after) or before.block.text.endswith((":", "："))
                or _REPORTING.search(before.block.text[-120:])
                or any(not d.block.article or d.block.article.scope != mark.scope for d in (before, after))):
            continue
        candidates[mark.scope].append(i)
    clips = []
    for group in candidates.values():
        if len({ds[i].block.text for i in group}) < 2:
            continue
        for i in group:
            clips.append(range(i, i + (2 if ds[i + 1].action == "keep" else 1)))
    return clips


def orphaned_credits(ds: list[Decision], boxes: list[int]) -> list[int]:
    """Group posts once and verify the actual decisions, including sentence review."""
    pending = []
    for index in boxes:
        m = ds[index].block.article
        if not m or not m.box or m.box[0] != "linked_post":
            continue
        last = index + m.box[1] - 1
        if not index < last < len(ds):
            continue
        credit = ds[last]
        if (credit.action != "keep" or credit.reasons != ("structured",) or credit.masks
                or not _post_credit(credit.block.text) or mask(credit.block.text)[1]):
            continue
        if all(d.action == "review" and d.reasons in {("web_ui",), ("linked_structure",)}
               and not d.masks and not d.review_spans and not mask(d.block.text)[1]
               for d in ds[index:last]):
            pending.append((last, m.scope))
    if not pending:
        return []
    support = defaultdict(set)
    for d in ds:
        m = d.block.article
        if m and m.scope and _anchor(d) and len(support[m.scope]) < 2:
            support[m.scope].add(d.block.text)
    return [i for i, scope in pending if len(support[scope]) >= 2]


def _cards(others: list[Decision]) -> bool:
    """Require multiple separate articles that were already set aside as previews."""
    scopes = set()
    for d in others:
        mark = d.block.article
        if not mark or not mark.scope or d.block.region != "article" or mask(d.block.text)[1]:
            return False
        if d.reasons == ("article_preview",) and d.action == "review":
            scopes.add(mark.scope)
        elif d.reasons != ("link_collection",) or d.block.link_ratio < 0.9:
            return False
    return 2 <= len(scopes) <= 12


def box_label(rows: list[Decision], index: int) -> str:
    """Review only the label when none of the box contents reached the text."""
    d = rows[index]
    b = d.block
    mark = b.article
    if (not mark or not mark.box or d.action != "keep" or b.link_ratio or d.masks or mark.interactive
            or b.kind not in {"heading", "paragraph"} or b.literal_spans or b.notation or b.math_images
            or len(b.text) > 96
            or set(d.evidence) - {"short", "no_terminal", "article_link_box"} or not index):
        return ""
    kind, size = mark.box
    end = index + size
    if kind not in {"signup", "links", "cards"} or not 2 <= size <= 25 or end > len(rows):
        return ""
    others = rows[index + 1:end]
    if any(x.action not in {"drop", "review"} or x.review_spans or x.masks or x.block.literal_spans
           or x.block.notation or x.block.math_images or not x.block.article or x.block.article.interactive
           for x in others):
        return ""
    prior = rows[index - 1]
    if kind == "cards" and prior.reasons == ("link_collection",) and index >= 2:
        prior = rows[index - 2]
    if not _anchor(prior) or mask(prior.block.text)[1]:
        return ""
    if kind != "cards" and any(x.block.region != b.region or not x.block.article
                               or x.block.article.scope != mark.scope or x.block.article.main != mark.main
                               for x in [prior, *others]):
        return ""
    if kind == "signup":
        if (size == 2 and _SIGNUP.fullmatch(b.text) and end < len(rows) and _anchor(rows[end])
                and rows[end].block.region == b.region and rows[end].block.text != prior.block.text
                and rows[end].block.article and rows[end].block.article.scope == mark.scope
                and rows[end].block.article.main == mark.main
                and others[0].reasons in {("web_ui",), ("article_promotion",), ("ui_text",)}
                and 0 < others[0].block.link_ratio and _SIGNUP_CALL.match(others[0].block.text)
                and not mask(others[0].block.text)[1] and not mask(rows[end].block.text)[1]):
            return "article_promotion"
        return ""
    if not _related(b):
        return ""
    if kind == "cards":
        return "related_links" if _cards(others) else ""
    if (kind == "links" and all(item.reasons in {("linked_structure",), ("link_collection",)}
                                for item in others) and _link_list([item.block for item in others])):
        return "related_links"
    return ""


_SHARE_TARGET = re.compile(
    _ORIGIN + r"/(?:(?:intent/)?(?:tweet|share|post|compose|publish))\?[^\s#]+", re.I | re.ASCII,
)
_QUOTE_PART = re.compile(r"(?:(?:[\w]+-)*(?:ctt|bctt|click-to-tweet)-(text|quote|btn|button))", re.ASCII)


class ShareQuote:
    """Track two sibling spans inside one sharing link. Store no destination text."""

    def __init__(self, depth: int):
        self.depth = depth
        self.level = self.middle = self.label = self.end = 0
        self.complete = False

    @classmethod
    def begin(cls, depth: int, attrs: dict[str, str], target: str) -> ShareQuote | None:
        if (not _SHARE_TARGET.fullmatch(target) or attrs.get("data-link", target) != target
                or attrs.keys() - {"class", "id", "href", "target", "title", "aria-label", "rel", "data-link"}
                or not any(field.startswith("text=") and len(field) > 5
                           for field in target.partition("?")[2].split("&"))):
            return None
        return cls(depth)

    def open(self, tag: str, attrs: dict[str, str], depth: int, chunks: int) -> bool:
        if (self.end or depth > self.depth + 3 or tag not in {"span", "i"}
                or attrs.keys() - {"class", "lang", "dir"} or len(attrs.get("class", "")) > 256):
            return False
        if tag == "i":
            return bool(self.label and depth == self.level + 1)
        classes = attrs.get("class", "").lower().replace("_", "-").split()
        parts = [m[1] for token in classes if (m := _QUOTE_PART.fullmatch(token))]
        if not parts:
            return depth == self.depth + 1 and not self.level and not chunks
        if len(parts) != 1:
            return False
        if parts[0] in {"text", "quote"}:
            if self.level or chunks:
                return False
            self.level = depth
        elif self.middle and self.level == depth and not self.label:
            self.label = chunks
        else:
            return False
        return True

    def close(self, tag: str, depth: int, chunks: int) -> bool:
        if depth == self.level:
            if tag != "span":
                return False
            if self.label:
                self.end = chunks
            else:
                self.middle = chunks
        if depth == self.depth:
            self.complete = tag == "a" and bool(self.end)
            return self.complete
        return True

    def suffix(self, chunks: list[str], text: str) -> int:
        if not (self.complete and 0 < self.middle <= self.label < self.end <= len(chunks) <= 16
                and len(text) <= 440 and not "".join(chunks[self.middle:self.label]).strip()
                and not "".join(chunks[self.end:]).strip()):
            return 0
        label = " ".join("".join(chunks[self.label:self.end]).split())
        quote = " ".join("".join(chunks[:self.middle]).split())
        if label.casefold() in SHARE_LABELS and text in {quote + label, quote + " " + label}:
            return len(label)
        return 0
