"""Editorial introductions, references and picture credits in HTML documents."""

from __future__ import annotations

from collections import defaultdict
from datetime import date
import re
from typing import TYPE_CHECKING, NamedTuple

from .contacts import mask
from .opening import calendar_date, calendar_day
from .photos import caption_wording
from .sentences import folded_words, has_number_or_negation, word_sequences
from .types import ArticleMark
from .units import word_count

if TYPE_CHECKING:
    from .quality import Decision, _Observed


_OPENING_CLASSES = {"opening", "intro", "introduction", "article-intro", "story-intro",
                    "post-intro", "entry-intro", "article-introduction"}
_TITLES = {"introduction", "overview", "giriş", "introducción", "introdução", "einleitung",
           "introduzione", "inleiding"}
_ACTION = re.compile(
    r"\b(?:sign up|sponsored|advertisement|click here|buy now|order now|subscribe|our newsletter|"
    r"follow us|shop now|abone ol\w*|satın al\w*|bültenimize|reklam)\b", re.I,
)
_LICENSE = re.compile(
    r"\b(?:CC[ -]BY(?:-(?:ND|NC|SA)){0,2} \d\.\d|CC0(?: 1\.0)?|public domain|kamu malı)\b", re.I,
)
_CREDIT = re.compile(
    r"(?:^|[.?!;|–—] )(?:credits?|attribution|photo(?:graph)?|illustration|fotoğraf|görsel|atıflar|atıf)"
    r"\s*[:：]", re.I,
)
_ARTIST = re.compile(
    r"^(?:picture|photo(?:graph)?|collage|image|gif|animation|artwork|illustration|graphic|"
    r"art|map|drawing|video)(?:\s+[\w-]+){0,2}\s+by\b|"
    r"\b(?:photo(?:graph)?|artwork|illustration|collage|image|drawing)\s+CC[ -]BY\b", re.I,
)


_OFFER = re.compile(
    r"\b(?:buy|order now|shop|save up to|upgrade|sign in|sign up|newsletter|sponsor\w*|"
    r"register|donate|affiliate|subscribe|subscriptions?|join (?:our|the)|become a|membership|"
    r"merchandise|follow (?:our|us)|discount|free trial|special offer|coupon|flash sale|"
    r"sepete ekle|hemen al|kaydol\w*|kayıt ol\w*|üye ol\w*|indirim\w*|s'abonner|suscríb\w*)\b", re.I,
)
_READING = {
    "further reading", "suggested reading", "to find out more", "additional reading", "reading list",
    "ek okumalar", "ileri okumalar", "daha fazla bilgi için", "ayrıntılı bilgi için",
    "para saber más", "lecturas adicionales", "pour en savoir plus", "weiterführende literatur",
}


_TITLE_WORDS = {"title", "headline", "titulo", "título", "başlık", "baslik", "titre", "titel", "titolo"}
_CREDIT_PREFIX = {"published by", "posted by", "author", "yazar", "yayınlayan", "publicado por",
                  "escrito por", "publié par", "veröffentlicht von", "scritto da"}
_CATEGORY = {"category", "section", "kategori", "bölüm", "categoria", "categoría", "catégorie", "kategorie"}
_TAGS = {"tags", "topics", "etiketler", "etiquetas", "mots-clés", "schlagwörter"}
_DIVIDER = re.compile(r" [-–—|•] ")
_DATE_STAMP = re.compile(r"(?:\d{4}[-./]\d{1,2}[-./]\d{1,2}|\d{1,2}[-./]\d{1,2}[-./]\d{4})")
_RIGHTS = re.compile(r"©\s*(?:[^\W\d_][^\s\d]* ){0,7}[^\W\d_][^\s\d]* (?:18|19|20)\d\d[.]?$")


def small_title(attrs: dict[str, str]) -> bool:
    return any(word.replace("İ", "i").casefold() in _TITLE_WORDS for word in attrs.get("class", "").split())


def _date_stamp(value: str) -> bool:
    if not _DATE_STAMP.fullmatch(value) or len(set(re.findall(r"[-./]", value))) != 1:
        return False
    parts = re.split(r"[-./]", value)
    a, b, c = map(int, parts)
    formats = ((a, b, c),) if len(parts[0]) == 4 else ((c, b, a), (c, a, b))
    for fields in formats:
        try:
            date(*fields)
        except ValueError:
            continue
        return True
    return False


def compact_byline(chunks: list[str], spans: list[tuple[int, int]]) -> bool:
    """Match a date, author, linked category and linked tag fields in order."""
    if not 2 <= len(spans) <= 4 or len(chunks) > 64 or sum(map(len, chunks)) > 440:
        return False

    def part(start: int, stop: int) -> str:
        return " ".join("".join(chunks[start:stop]).split()).replace("İ", "i").casefold()

    fields = _DIVIDER.split(part(0, spans[0][0]))
    if len(fields) != 3 or not _date_stamp(fields[0]):
        return False
    label, _, name = fields[1].partition(":")
    if (label.rstrip() not in _CREDIT_PREFIX or not fields[2].endswith(":")
            or fields[2][:-1].rstrip() not in _CATEGORY or not name.strip()
            or not any(c.isalpha() for c in name) or word_count(name) > 8
            or any(c.isdecimal() or c in "?!@:" for c in name)):
        return False
    label = part(spans[0][1], spans[1][0])
    if (not label.startswith(("- ", "– ", "— ", "| ", "• ")) or not label.endswith(":")
            or label[2:-1].rstrip() not in _TAGS):
        return False
    for i, (start, end) in enumerate(spans):
        value = part(start, end)
        if not value or len(value) > 64 or word_count(value) > 6:
            return False
        if i > 1 and part(spans[i - 1][1], start).strip(",• "):
            return False
    return not part(spans[-1][1], len(chunks))


def gallery_rights(text: str) -> bool:
    """Only a terminal credit and year can qualify after a gallery."""
    if len(text) > 280 or text.count("©") != 1 or word_count(text) > 36:
        return False
    prefix, _, credit = text.partition("©")
    return (bool(prefix.strip()) and not re.search(r"[.?!\d]|\b(?:no|not|never|não|değil\w*|yok)\b", prefix, re.I)
            and any(c.isalpha() for c in credit) and _RIGHTS.search(text) is not None)


_CLOCK = re.compile(r"([01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?( [APap][Mm])?(?: [A-Z]{2,5})?")
_PHOTO_END = re.compile(r"(?: [|•] | © )([^\W\d_][^\d|•!?]{1,78}[^\W\d_])$")


def _news_credits(rows: list[_Observed], marks: list[ArticleMark], reviews: dict[int, str],
                  author: int) -> dict[int, str]:
    """A linked byline and dated timestamp may follow a separately credited photograph."""
    stamp = author + 1
    if not author or stamp >= len(rows) or marks[stamp].small_print != "meta_time":
        return {}
    owner = marks[author]
    by = rows[author].block
    when = rows[stamp].block
    if (by.region not in {"article", "main"} or not (owner.main or owner.scope)
            or not 0 < by.link_ratio <= 1 or not 2 <= rows[author].words <= 10 or len(by.text) > 96
            or not _LINK_CREDIT.match(by.text) or has_number_or_negation(by.text)
            or by.text.endswith((".", "!", "?")) or when.link_ratio):
        return {}
    day, _, time = when.text.partition(" ")
    clock = _CLOCK.fullmatch(time)
    if not clock or (clock[2] and not 1 <= int(clock[1]) <= 12) or not _date_stamp(day):
        return {}

    def clean(i: int) -> bool:
        r, m = rows[i], marks[i]
        b = r.block
        return (i not in reviews and (m.scope, m.main) == (owner.scope, owner.main)
                and b.region == by.region and b.kind == "paragraph" and not r.masks
                and not (m.widget or m.box or m.interactive or m.figure or m.publication or m.page_form
                         or b.literal_spans or b.math_images or b.notation or mask(b.text)[1]))

    if not clean(author) or not clean(stamp):
        return {}
    anchors = {rows[j].block.text for j in range(stamp + 1, min(stamp + 8, len(rows)))
               if rows[j].dense and not rows[j].flags and not marks[j].small_print and clean(j)}
    if len(anchors) < 2:
        return {}
    result = {author: "article_metadata", stamp: "article_metadata"}
    credit = rows[author - 1].block
    if (marks[author - 1].small_print == "meta_credit" and clean(author - 1)
            and not credit.link_ratio and len(credit.text) <= 320 and _PHOTO_END.search(credit.text)
            and caption_wording(credit.text, integers=3)):
        result[author - 1] = "article_caption"
    return result


def _small_print(rows: list[_Observed], marks: list[ArticleMark],
                 reviews: dict[int, str]) -> dict[int, str]:
    """Use the immediate neighbors of a compact credit on a plain page."""
    result = {}
    for i, mark in enumerate(marks):
        if mark.small_print == "meta_author":
            result.update(_news_credits(rows, marks, reviews, i))
            continue
        if mark.small_print not in {"byline", "gallery"} or not 0 < i < len(rows) - 1:
            continue
        b = rows[i].block
        if (b.region not in {"main", "article", "body"} or b.kind != "paragraph" or mask(b.text)[1]
                or set(rows[i].flags) - {"short", "no_terminal"}):
            continue
        pair = marks[i - 1], marks[i + 1]
        if any(m.scope != mark.scope or m.main != mark.main for m in pair):
            continue
        if (i in reviews or i + 1 in reviews or reviews.get(i - 1) not in {None, "article_title"}):
            continue
        if any(rows[j].block.region != b.region or rows[j].masks or rows[j].block.notation
               or rows[j].block.math_images or rows[j].block.literal_spans or marks[j].publication
               or marks[j].widget or marks[j].figure for j in (i - 1, i, i + 1)):
            continue
        left, right = rows[i - 1], rows[i + 1]
        if not right.dense or right.flags or right.block.kind != "paragraph":
            continue
        if mark.small_print == "byline":
            if (not left.block.link_ratio and len(left.block.text) <= 240 and 2 <= left.words <= 32
                    and (pair[0].hint == "article_title" or pair[0].small_print == "title")
                    and right.words >= 20):
                result[i] = "article_metadata"
        elif (left.dense and not left.flags and left.block.kind == "paragraph"
              and right.block.text != left.block.text):
            result[i] = "article_caption"
    return result


_SUGGESTIONS = re.compile(
    r"(?:(?:more|other|related|recommended|recent|latest) (?:(?:great|top|popular|featured|best) )?"
    r"(?:[\w-]{1,24} )?(?:stories|posts|news|articles)|you (?:may|might) also like|"
    r"(?:diğer|ilgili|benzer|önerilen|son) (?:haberler|yazılar|makaleler|içerikler)|"
    r"(?:más|otras) noticias|(?:otros|más) artículos|autres articles|weitere beiträge)[ :：]*", re.I,
)
_CATEGORY_PREFIX = re.compile(
    r"(?:next up in|up next in|more from|latest in|more in|more on|otros artículos de|"
    r"más de|daha fazla haber|daha fazlası)[ :：-]* ", re.I,
)


def suggestion_heading(tag: str, attrs: dict[str, str]) -> bool:
    if tag in {"h2", "h3", "h4", "h5", "h6"} or attrs.get("role", "").strip().lower() == "heading":
        return True
    return tag in {"div", "p"} and any(
        label.lower().replace("_", "-") in {"heading", "heading-h2", "heading-h3", "heading-h4",
                                             "section-title", "section-heading", "subheading"}
        for label in attrs.get("class", "").split()
    )


def suggestion_label(text: str) -> bool:
    return len(text) <= 96 and _SUGGESTIONS.fullmatch(text) is not None


_NEXT_READ = re.compile(
    r"(?:what to read next|read next|you might also enjoy|you may also enjoy|"
    r"bunları da okuyun|sıradaki yazılar|okuma önerileri|bunlar da ilginizi çekebilir|"
    r"à lire aussi|lire aussi|también te puede interesar|das könnte sie auch interessieren)[ :：]*", re.I,
)


def preview_label(text: str) -> bool:
    return suggestion_label(text) or _NEXT_READ.fullmatch(text) is not None


_LINK_LABEL = re.compile(
    r"(?:you (?:may|might) like|"
    r"ilginizi çekebilir|bunları da beğenebilirsiniz|você pode gostar|publicações relacionadas|"
    r"también te puede gustar|articles similaires|weitere artikel)[ :：]*", re.I,
)
_INVITATION = re.compile(
    r"(?:more (?:articles|stories|posts) you (?:may|might) (?:also )?(?:enjoy|like)|"
    r"ilginizi çekebilecek (?:diğer )?(?:yazılar|haberler|makaleler)|"
    r"artículos que te pueden interesar|articles qui pourraient vous intéresser|"
    r"artigos que você pode gostar)[ :：]*", re.I,
)
_LINK_CREDIT = re.compile(r"(?:by|yazan|par|por|von) [^\W\d_]", re.I)


def story_label(text: str) -> bool:
    return len(text) <= 72 and bool(
        suggestion_label(text) or _LINK_LABEL.fullmatch(text) or _INVITATION.fullmatch(text)
    )


def _strip_end(rows: list[_Observed], marks: list[ArticleMark], first: int) -> int:
    """Find a uniform run of linked headlines, optionally with author links."""
    label, owner = rows[first].block, marks[first]
    shape = rows[first + 1].block.kind
    # A generic label can introduce a bibliography. A plain list needs
    # both an invitation to the reader and an explicit story category.
    if shape == "list" and not _INVITATION.fullmatch(label.text):
        return first
    local = owner.scope, owner.main, label.region
    titles: set[str] = set()
    targets: set[int] = set()
    cards: set[int] = set()
    i = first + 1
    signed = None
    while i < len(rows) and rows[i].block.link_ratio == 1:
        row, m = rows[i], marks[i]
        b = row.block
        if (len(titles) == 8 or b.kind != shape or shape not in {"heading", "paragraph", "list"}
                or not 14 <= len(b.text) <= 240 or not 3 <= row.words <= 40
                or not m.headline_target or m.headline_target in targets
                or b.text.casefold() in titles or _ACTION.search(b.text) or _OFFER.search(b.text)):
            return first
        if (m.scope, m.main, b.region) != local:
            if (owner.scope or not owner.main or not m.scope or b.region != "article"
                    or m.scope in cards or m.main not in {0, owner.main}):
                return first
            cards.add(m.scope)
        targets.add(m.headline_target)
        titles.add(b.text.casefold())
        i += 1
        byline = (shape == "heading" and i < len(rows) and rows[i].block.kind == "paragraph"
                  and rows[i].block.link_ratio >= 0.65 and 2 <= rows[i].words <= 6
                  and bool(_LINK_CREDIT.match(rows[i].block.text)))
        if signed is not None and byline != signed:
            return first
        signed = byline
        if byline:
            if (not marks[i].headline_target or _OFFER.search(rows[i].block.text)
                    or (marks[i].scope, marks[i].main, rows[i].block.region) != (m.scope, m.main, b.region)):
                return first
            i += 1
    if len(titles) < 2 or (cards and len(cards) != len(titles)):
        return first
    return i


def story_links(i: int, rows: list[_Observed], marks: list[ArticleMark],
                reviews: dict[int, str], interruptions: dict[int, str]) -> range:
    """Reconnect prose across a labeled strip without relying on CSS classes."""
    row = rows[i]
    b = row.block
    if (not i or i + 3 >= len(rows) or b.link_ratio or b.kind not in {"heading", "paragraph"}
            or b.region not in {"article", "main", "body"}
            or rows[i + 1].block.link_ratio != 1 or not rows[i - 1].dense
            or not story_label(b.text)):
        return range(0)
    end = _strip_end(rows, marks, i)
    if end == i or end >= len(rows) or rows[i - 1].block.text == rows[end].block.text:
        return range(0)
    owner = marks[i].scope, marks[i].main, b.region
    for j in (i - 1, end):
        edge, m = rows[j], marks[j]
        x = edge.block
        if (not edge.dense or edge.flags or edge.words < 12 or x.kind != "paragraph"
                or x.link_ratio >= 0.2 or (m.scope, m.main, x.region) != owner):
            return range(0)
    for j in range(i - 1, end + 1):
        x, m = rows[j].block, marks[j]
        if (j in reviews or j in interruptions or m.hint or m.interactive or m.widget or m.box
                or m.publication or m.paper or m.figure or x.notation or x.literal_spans or x.math_images
                or rows[j].masks or "corrupt" in rows[j].flags or mask(x.text)[1]):
            return range(0)
    return range(i, end)


def _preview_card(rows: list[_Observed], indices: list[int]) -> bool:
    """Check the original component evidence including a compact trailing footer."""
    if not 3 <= len(indices) <= 6 or indices[-1] - indices[0] + 1 != len(indices):
        return False
    title, summary = rows[indices[0]], rows[indices[1]]
    component = title.block.article
    if not component or not component.component or component.hint != "article_promotion":
        return False
    if (title.block.kind != "heading" or title.block.region != "article" or title.block.link_ratio != 1
            or not 2 <= title.words <= 24 or len(title.block.text) > 180
            or set(title.flags) - {"short", "no_terminal", "link_heavy"}
            or summary.block.kind != "paragraph" or summary.block.region != "article"
            or summary.flags or summary.block.link_ratio or not 6 <= summary.words <= 55
            or not 40 <= len(summary.block.text) <= 360 or has_number_or_negation(summary.block.text)):
        return False
    for i in indices:
        row = rows[i]
        b = row.block
        if (not b.article or b.article.component != component.component
                or b.literal_spans or b.notation or b.math_images or row.masks or mask(b.text)[1]):
            return False
        if i > indices[1] and (b.region != "footer" or b.kind != "paragraph"
                               or row.words > 8 or len(b.text) > 80):
            return False
    return True


def preview_series(rows: list[_Observed], marks: list[ArticleMark],
                   scopes: dict[int, list[int]]) -> set[int]:
    """A separate suggestion label can introduce multiple compact articles with footers."""
    cards = {indices[0]: indices for indices in scopes.values() if _preview_card(rows, indices)}
    if len(cards) < 2:
        return set()
    anchors = defaultdict(set)
    accepted = set()
    for i, (row, mark) in enumerate(zip(rows, marks, strict=True)):
        block = row.block
        if not (mark.scope or mark.main) or block.region not in {"article", "main"} or mark.hint:
            continue
        key = mark.scope, mark.main, block.region
        if row.dense and not row.flags and block.kind == "paragraph":
            anchors[key].add(block.text)
        if (i + 1 not in cards or i == 0 or len(anchors[key]) < 2
                or not rows[i - 1].dense or rows[i - 1].flags or marks[i - 1].hint
                or marks[i - 1].scope != mark.scope or marks[i - 1].main != mark.main
                or rows[i - 1].block.region != block.region or rows[i - 1].block.kind != "paragraph"
                or block.kind not in {"heading", "paragraph"} or block.link_ratio or block.literal_spans
                or block.notation or block.math_images or row.masks or mark.figure or mark.widget
                or mark.publication or len(block.text) > 96
                or not preview_label(block.text)):
            continue
        stop = i + 1
        titles, descriptions = set(), set()
        count = 0
        while stop in cards and count <= 12:
            titles.add(rows[stop].block.text.casefold())
            descriptions.add(rows[stop + 1].block.text.casefold())
            count += 1
            stop = cards[stop][-1] + 1
        if not 2 <= count <= 12 or len(titles) != count or len(descriptions) != count:
            continue
        if stop < len(rows) and (
            marks[stop].scope != mark.scope or marks[stop].main != mark.main or rows[stop].dense
        ):
            continue
        accepted.update(range(i, stop))
    return accepted


def category_label(before: str, label: str, after: str) -> bool:
    return (before[-1:].isspace() and not after.strip(" .!：:")
            and _CATEGORY_PREFIX.fullmatch(" ".join(before.split()) + " ") is not None
            and 1 <= word_count(label) <= 5 and any(c.isalpha() for c in label))


def _suggestions(i: int, rows: list[_Observed], marks: list[ArticleMark],
                 reviews: dict[int, str], last: int) -> list[int]:
    """Confirm a closing recommendation list or a category leading into a linked aside."""
    mark = marks[i]
    label = mark.suggestion
    if (not label or label[1] or i <= last or i > last + 3 or i in reviews
            or rows[i].masks or mask(rows[i].block.text)[1]):
        return []
    region = rows[i].block.region
    for j in range(last + 1, i):
        if (rows[j].block.kind != "paragraph" or rows[j].block.region != region
                or marks[j].scope != mark.scope or marks[j].main != mark.main or j in reviews
                or rows[j].flags or rows[j].block.link_ratio >= 0.35):
            return []
    if label[2]:
        if i + 3 >= len(rows):
            return []
        for j in range(i + 1, i + 4):
            block = rows[j].block
            if (marks[j].scope != mark.scope or marks[j].main != mark.main or block.region != "aside"
                    or block.link_ratio < 0.8 or block.kind != ("heading" if j == i + 1 else "list")):
                return []
        return [i]
    group = [i]
    targets = set()
    seen_text = set()
    container = None
    for j in range(i + 1, len(rows)):
        row, other = rows[j], marks[j]
        if other.scope != mark.scope or other.main != mark.main:
            break
        if row.block.region == "footer":
            break
        value = other.suggestion
        if (not value or not value[1] or value[0] != label[0] or j in reviews or len(group) > 12
                or row.block.kind != "list" or row.block.region != region or not 3 <= row.words <= 32
                or len(row.block.text) > 240 or row.masks or mask(row.block.text)[1]
                or set(row.flags) - {"short", "no_terminal", "link_heavy"}):
            return []
        if container is None:
            container = value[1]
        if (value[1] != container or not value[2] or targets.intersection(value[2])
                or row.block.text.casefold() in seen_text):
            return []
        seen_text.add(row.block.text.casefold())
        targets.update(value[2])
        group.append(j)
    return group if len(group) >= 4 else []


def reading_label(text: str) -> bool:
    return (len(text) <= 64 and text.endswith((":", "："))
            and text[:-1].rstrip().replace("İ", "i").casefold() in _READING)


def _reading_group(i: int, rows: list[_Observed], marks: list[ArticleMark],
                   reviews: dict[int, str], last: int) -> list[int]:
    """A reading label and one uninterrupted list next to the article."""
    label = marks[i].reading
    if (not label or label[1] or i in reviews or not last < i <= last + 13
            or set(rows[i].flags) - {"short", "no_terminal"}):
        return []
    region = rows[last].block.region
    if rows[i].block.region != region:
        return []
    for j in range(last + 1, i):
        b = rows[j].block
        if (b.region != region or b.kind != "list" or b.link_ratio or j in reviews
                or marks[j].scope != marks[i].scope or marks[j].main != marks[i].main
                or set(rows[j].flags) - {"short", "no_terminal"}):
            return []
    group = [i]
    targets = set()
    texts = set()
    container = None
    for j in range(i + 1, len(rows)):
        row, mark = rows[j], marks[j]
        b = row.block
        if b.kind != "list":
            break
        value = mark.reading
        if (len(group) > 6 or not value or value[0] != label[0] or j in reviews
                or b.region != region or mark.scope != marks[i].scope or mark.main != marks[i].main
                or b.link_ratio >= 0.7
                or not 4 <= row.words <= 28 or row.masks or mask(b.text)[1] or _ACTION.search(b.text)
                or _OFFER.search(b.text) or set(row.flags) - {"link_heavy", "short", "no_terminal"}):
            return []
        if container is None:
            container = value[1]
        if value[1] != container or not value[2] or value[2] in targets or b.text.casefold() in texts:
            return []
        targets.add(value[2])
        texts.add(b.text.casefold())
        group.append(j)
    return group if len(group) >= 4 else []


def opening_label(attrs: dict[str, str]) -> bool:
    words = attrs.get("class", "").lower().replace("_", "-").split()
    label = " ".join([*words, attrs.get("id", "").lower()])
    return (not attrs.get("role", "").strip() and bool(_OPENING_CLASSES.intersection(words))
            and not re.search(r"aside|related|sidebar|widget|promo|sponsor|newsletter|banner|"
                              r"advert|(?:^|[ _-])ads?(?:[ _-]|$)", label))


def _intro(indices: list[int], rows: list[_Observed], marks: list[ArticleMark],
           reviews: dict[int, str], first: int) -> bool:
    """Require an opening heading and substantial prose before the first body paragraph."""
    if not 2 <= len(indices) <= 3 or indices[-1] - indices[0] + 1 != len(indices):
        return False
    head = rows[indices[0]].block
    title = head.text.replace("İ", "i").casefold().rstrip(" :：")
    if (head.kind != "heading" or head.link_ratio or title not in _TITLES
            or set(rows[indices[0]].flags) - {"peripheral", "short", "no_terminal"}):
        return False
    size = 0
    for i in indices:
        row, mark = rows[i], marks[i]
        b = row.block
        if (i in reviews or mark.hint or mark.widget or mark.publication or mark.figure or mark.interactive
                or b.region != "aside" or b.literal_spans or b.notation or b.math_images or row.masks):
            return False
        if i != indices[0]:
            if (b.kind != "paragraph" or row.words < 20 or row.flags != ("peripheral",)
                    or b.link_ratio >= 0.25 or len(b.text) > 3500 or _ACTION.search(b.text)
                    or mask(b.text)[1]):
                return False
            size += len(b.text)
    if not 200 <= size <= 4500 or not indices[-1] < first <= indices[-1] + 3:
        return False
    for j in range(indices[-1] + 1, first):
        b = rows[j].block
        if (marks[j].scope != marks[first].scope or marks[j].main != marks[first].main
                or b.region != rows[first].block.region):
            return False
        if reviews.get(j) == "article_caption":
            continue
        if b.kind != "heading" or b.link_ratio or j in reviews:
            return False
    return True


_OPENING_CREDIT = re.compile(
    r"^(?:by |posted |published |written |edited |(?:last )?updated |author[: ]|"
    r"yazar[: ]|yayı[nm]la\w*[: ]|güncelle\w*[: ]|fotoğraf[: ]|photo[: ])|"
    r"\b(?:written|posted|published|updated|edited) by\b", re.I,
)


_GUIDE_APPEAL = re.compile(
    r"https?://|www\.|\b(?:(?:contact|visit|follow|join) us|(?:contact|download|try|visit|explore|check out) our|"
    r"(?:request|book|schedule) a (?:demo|call)|get started now|click (?:here|below)|"
    r"bize ulaşın|hemen indir\w*|demo talep edin)\b", re.I,
)


def chapter_prompt(text: str, *, linked: bool) -> bool:
    """Distinguish invitations from ordinary mentions of a product or subscription."""
    offer = _OFFER.search(text) if linked else _OFFER.match(text)
    return bool(offer or _ACTION.search(text) or _GUIDE_APPEAL.search(text))


def opening_prompt(text: str) -> bool:
    return bool(_ACTION.search(text) or _OFFER.search(text))


def _opening_body(rows: list[_Observed], decisions: list[Decision],
                  span: tuple[int, int]) -> int | None:
    """Find two independent paragraphs within the start of the chosen body."""
    first = None
    for i in range(span[0], min(span[1] + 1, span[0] + 20)):
        row = rows[i]
        b, d = row.block, decisions[i]
        m = b.article
        if (not m or not row.dense or row.flags or b.kind != "paragraph"
                or d.action != "keep" or d.reasons != ("prose",)
                or m.figure or m.interactive or m.hint or m.widget or m.publication):
            continue
        if first is None:
            first = i
        else:
            opening = rows[first].block
            a = opening.article
            if (a and (a.scope, a.main, opening.region) == (m.scope, m.main, b.region)
                    and opening.text != b.text):
                return first
    return None


def _byline_gap(rows: list[_Observed], decisions: list[Decision],
                i: int, first: int, header: bool) -> bool:
    """Allow short publishing details to separate a summary and its article."""
    before, after = rows[i].block, rows[first].block
    m, owner = before.article, after.article
    if not m or not owner:
        return False
    date = credit = False
    shares = 0
    for j in range(i + 1, first):
        gap = rows[j]
        b = gap.block
        mark = b.article
        if (not mark or b.kind not in {"paragraph", "list", "heading"} or gap.masks
                or b.region not in {before.region, after.region} or b.notation or b.literal_spans
                or (mark.scope, mark.main) not in {(owner.scope, owner.main), (m.scope, m.main)}
                or b.math_images or "corrupt" in gap.flags):
            return False
        if mark.hint == "article_caption" or (mark.figure and gap.words <= 16):
            continue
        if decisions[j].kept_text:
            return False
        if b.kind == "list" and "interface" in gap.flags and b.link_ratio >= 0.8:
            shares += 1
        elif mark.hint == "article_metadata":
            credit = True
        elif gap.words <= 8 and b.kind in {"paragraph", "list"}:
            if (re.search(r"\b(?:19|20)\d\d\b", b.text)
                    and re.search(r"\b(?:0?[1-9]|[12]\d|3[01])(?:st|nd|rd|th)?\b", b.text, re.I)):
                date = True
        elif shares >= 2 and b.kind == "heading" and "sharing" in b.text.lower():
            continue
        elif "interface" not in gap.flags and not (
            m.standfirst is not None and gap.words <= 20 and opening_prompt(b.text)
        ):
            return False
    return (date or credit) and (not header or shares >= 2)


def _before_tags(rows: list[_Observed], decisions: list[Decision],
                 title: int, first: int) -> int | None:
    """Find a complete introduction between publication details and linked topics."""
    story = rows[first].block.article
    if not story or not story.scope or rows[first].block.region != "article":
        return None
    i = first - 1
    while i > title and rows[i].block.kind == "list":
        row, b = rows[i], rows[i].block
        m = b.article
        if (not m or m.scope != story.scope or b.region != "article" or b.link_ratio != 1
                or m.hint or m.interactive or m.widget or m.figure or m.publication or m.box
                or not 1 <= row.words <= 5 or row.masks or b.literal_spans or b.math_images
                or decisions[i].reasons != ("linked_structure",)):
            return None
        i -= 1
    if not 2 <= first - i - 1 <= 6 or i < title + 3:
        return None
    if (rows[i].block.kind != "heading" or rows[i].flags or rows[i].words < 18
            or any(decisions[k].kept_text for k in range(title + 1, i))):
        return None
    for j in (i - 2, i - 1):
        b = rows[j].block
        m = b.article
        if (not m or m.scope != story.scope or b.region != "article" or rows[j].words > 12
                or b.kind != "paragraph" or rows[j].masks or m.interactive or m.figure or m.widget):
            return None
        if m.hint != "article_metadata" and not (
            j == i - 2 and not m.hint and re.match(r"(?:by|yazan|von|par|por) ", b.text, re.I)
        ):
            return None
    if (rows[i - 2].block.link_ratio < 0.52
            or not re.search(r"\b(?:19|20)\d\d\b", rows[i - 1].block.text)):
        return None
    return i


_PUBLISHED = re.compile(
    r"(?:(?P<initial>published|posted|yayınlandı|yayımlandı|publicado|publié|veröffentlicht)|"
    r"updated|güncellendi|actualizado|mis à jour|aktualisiert)\s*[:：]\s*"
    r"(?:(?P<date>\d{4}[-./]\d{1,2}[-./]\d{1,2}|\d{1,2}[-./]\d{1,2}[-./]\d{4})|"
    r"(?:[^\W\d_]{3,12}\.? (?:0?[1-9]|[12]\d|3[01])|(?:0?[1-9]|[12]\d|3[01])\.? [^\W\d_]{3,12}\.?),? "
    r"(?:19|20)\d\d)(?:[,]? (?:[01]?\d|2[0-3]):[0-5]\d(?::[0-5]\d)?(?: [ap]m)?(?: [a-z]{2,5})?)?", re.I,
)


def _plain_summary(rows: list[_Observed], decisions: list[Decision], i: int, first: int) -> bool:
    """On an unscoped page require a linked byline, dated stamps and a picture caption."""
    row = rows[i]
    if (row.block.region != "body" or row.words < 18 or row.flags or first - i not in {4, 5}
            or rows[first].block.region != "body"):
        return False
    for j in range(i, first + 1):
        b = rows[j].block
        m = b.article
        if (not m or m.main or m.scope or b.region != "body" or m.widget or m.interactive
                or m.publication or m.paper or m.box or rows[j].masks or b.notation or b.literal_spans
                or b.math_images or "corrupt" in rows[j].flags or (j < first and decisions[j].kept_text)):
            return False
        if j == i or j == first:
            continue
        if j == i + 1:
            if (m.hint != "article_metadata" or b.kind != "paragraph" or b.link_ratio < 0.6
                    or not 2 <= rows[j].words <= 8 or not _LINK_CREDIT.match(b.text)):
                return False
        elif j == first - 1:
            if m.hint != "article_caption" or b.kind != "paragraph":
                return False
        else:
            stamp = _PUBLISHED.fullmatch(b.text) if len(b.text) <= 96 else None
            if (m.hint or b.kind != "paragraph" or b.link_ratio or not stamp
                    or bool(stamp["initial"]) != (j == i + 2)
                    or (stamp["date"] and not _date_stamp(stamp["date"]))):
                return False
    return True


_SUMMARY_WORD = re.compile(r"\w+")
_SUMMARY_TERM = re.compile(r"\b[^\W\d_]{5,}\b")


def _deck_terms(text: str) -> set[str]:
    return {word.replace("i\u0307", "i") for word in folded_words(text, _SUMMARY_TERM)}


_PITCH = re.compile(
    r"\b\d{1,3}\s*%\s*off\b|\b(?:sale ends|use code|promo code|on sale now|"
    r"limited time|shop (?:this|the)|read more|learn more|click to)\b", re.I,
)


def _brief_deck(rows: list[_Observed], decisions: list[Decision], i: int, first: int) -> bool:
    """Corroborate a short marked paragraph before accepting it from a byline group."""
    b = rows[i].block
    if (not 12 <= rows[i].words < 40 or b.link_ratio or b.kind != "paragraph"
            or b.text.endswith(("...", "…")) or "://" in b.text
            or _PITCH.search(b.text)):
        return False
    for j in range(i + 1, first):
        gap = rows[j]
        mark = gap.block.article
        if (not mark or (gap.words > 8 and mark.hint not in {"article_caption", "article_metadata"})
                or mark.publication or mark.box or mark.hint in {"disclosure", "article_promotion"}
                or opening_prompt(gap.block.text)):
            return False

    words = _deck_terms(b.text)
    shared: set[str] = set()
    owner = rows[first].block.article
    for d in decisions[first:first + 12]:
        m = d.block.article
        if (m and owner and (m.scope, m.main) == (owner.scope, owner.main)
                and d.reasons == ("prose",) and d.kept_text):
            shared.update(words.intersection(_deck_terms(d.kept_text)))
            if len(shared) >= 2:
                return True
    return False


def _captioned_deck(rows: list[_Observed], decisions: list[Decision], i: int, first: int) -> bool:
    """A compact header summary can end at a photo credit rather than a dateline."""
    row = rows[i]
    b = row.block
    m = b.article
    if (not m or not m.scope or b.region != "article" or m.hint != "article_header"
            or not 12 <= row.words <= 48 or (row.words < 16 and len(b.text) < 100)
            or b.link_ratio or not i + 2 <= first <= i + 12
            or b.text.endswith(("...", "…", ":", "：", "!", "?")) or "://" in b.text
            or _GUIDE_APPEAL.search(b.text) or b.text.startswith(('"', "“", "‘", "«"))):
        return False
    # A paragraph lacking terminal punctuation needs an explicit deck label,
    # a separate credit and a caption. Otherwise require a complete heading.
    incomplete = "no_terminal" in row.flags
    if (incomplete or b.kind == "paragraph") and m.standfirst is None:
        return False
    caption = credit = False
    for j in range(i + 1, first):
        gap = rows[j]
        x = gap.block
        mark = x.article
        if (not mark or (mark.scope, mark.main) != (m.scope, m.main) or x.region != b.region
                or x.kind != "paragraph" or decisions[j].kept_text or gap.masks or x.literal_spans
                or x.math_images or x.notation or mark.box or mark.interactive or mark.widget
                or mark.paper or mark.publication or "corrupt" in gap.flags or gap.words > 36
                or opening_prompt(x.text) or mask(x.text)[1]):
            return False
        if mark.hint == "article_caption" and not x.link_ratio:
            caption = True
        elif mark.hint == "article_metadata" and not caption:
            credit = True
        else:
            return False
    if not caption or (incomplete and not credit):
        return False
    return _deck_support(rows, decisions, i, first, 3)


_DISCLOSURE = re.compile(
    r"(?:partner content|sponsored (?:content|post|article)|paid (?:post|content|partnership)|"
    r"branded content|sponsorlu (?:içerik|yazı)|ücretli iş ?birliği|tanıtım yazısı)", re.I,
)
_DATELINE = re.compile(
    r"(?:(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday|Pazartesi|Salı|Çarşamba|"
    r"Perşembe|Cuma|Cumartesi|Pazar),? )?"
    r"(?:(\d{1,2}) ([^\W\d_]{3,12})|([^\W\d_]{3,12}) (\d{1,2}),?) (\d{4})"
    r"(?: (?:[01]?\d|2[0-3]):[0-5]\d)?", re.I,
)
_PARTNER_PITCH = re.compile(
    r"\b(?:book (?:now|your)|get (?:your|started)|reserve (?:your|now)|"
    r"hemen (?:incele\w*|başvur\w*|rezervasyon)|fırsatı kaçır\w*)\b", re.I,
)


def _dateline(text: str) -> bool:
    if len(text) > 64:
        return False
    if _date_stamp(text):
        return True
    stamp = _DATELINE.fullmatch(text)
    return bool(stamp and calendar_day(stamp[2] or stamp[3], int(stamp[1] or stamp[4]), int(stamp[5])))


def _disclosed_deck(rows: list[_Observed], decisions: list[Decision], i: int, first: int) -> bool:
    """Recover a substantial introduction only together with its visible partner label."""
    row = rows[i]
    b = row.block
    m = b.article
    title = rows[i - 1].block
    if (not m or not m.scope or m.hint != "article_header" or b.region != "article"
            or not i + 3 <= first <= i + 11 or b.kind != "paragraph" or b.link_ratio
            or row.flags or row.words < 24 or b.text.endswith(("...", "…", "!", "?", ":", "："))
            or len(title.text) > 320 or title.literal_spans or title.notation or title.math_images
            or rows[i - 1].masks or mask(title.text)[1] or _GUIDE_APPEAL.search(b.text) or "://" in b.text
            or _PITCH.search(b.text) or _PARTNER_PITCH.search(b.text) or _PARTNER_PITCH.search(title.text)
            or _PITCH.search(title.text) or chapter_prompt(title.text, linked=True)
            or len(_deck_terms(b.text) & _deck_terms(title.text)) < 2):
        return False

    # Require a short disclosure followed by a publication date. A linked
    # label can otherwise look like navigation. Never follow its destination.
    caption = heading = False
    side = control = False
    for j in range(i + 1, first):
        gap = rows[j]
        x = gap.block
        d = decisions[j]
        mark = x.article
        if (not mark or (mark.scope, mark.main) != (m.scope, m.main) or mark.box or mark.widget
                or mark.publication or mark.paper or x.literal_spans or x.notation or x.math_images
                or "corrupt" in gap.flags or gap.masks or gap.words > 32 or len(x.text) > 420
                or mask(x.text)[1]
                or (x.region != "aside" and (x.region != b.region or mark.interactive))):
            return False
        if j <= i + 2:
            if (x.region != b.region or mark.hint not in {"article_header", "article_metadata"}
                    or mark.figure or x.kind != "paragraph" or d.kept_text):
                return False
            if j == i + 1:
                if (x.link_ratio not in {0, 1}
                        or d.reasons not in {("article_header",), ("article_metadata",), ("link_collection",)}):
                    return False
            elif x.link_ratio or not _dateline(x.text):
                return False
        elif x.region == "aside" and not caption and not heading:
            if (d.kept_text or mark.hint != "article_header" or gap.words > 16
                    or x.kind not in {"paragraph", "heading"} or mark.figure):
                return False
            side = True
            control |= mark.interactive
        elif (not caption and not heading and mark.hint == "article_caption" and mark.figure
              and x.kind == "paragraph" and not x.link_ratio and not d.kept_text):
            caption = True
        elif (j == first - 1 and x.kind == "heading" and d.kept_text and mark.outline
              and mark.outline[1] in {2, 3, 4} and not mark.hint and not x.link_ratio
              and not mark.figure and not chapter_prompt(x.text, linked=True)):
            heading = True
        else:
            return False
    return ((caption or heading or m.standfirst is not None) and (not side or control)
            and _deck_support(rows, decisions, i, first, 5))


def _deck_support(rows: list[_Observed], decisions: list[Decision], i: int, first: int, minimum: int,
                  *, use_body: bool = False) -> bool:
    b = rows[i].block
    area = rows[first].block if use_body else b
    m = area.article
    if not m:
        return False
    terms = _deck_terms(b.text)
    shared = set()
    support = set()
    for j in range(first, min(first + 12, len(rows))):
        d = decisions[j]
        x = d.block
        mark = x.article
        if (not mark or (mark.scope, mark.main) != (m.scope, m.main) or x.region != area.region
                or d.action != "keep" or d.reasons != ("prose",) or not rows[j].dense
                or x.kind != "paragraph" or mark.hint or mark.figure or mark.widget or d.masks):
            continue
        overlap = _deck_terms(x.text) & terms
        if len(overlap) >= 2:
            support.add(x.text)
            shared.update(overlap)
        if len(shared) >= minimum and len(support) >= 2:
            return True
    return False


def _date_in_credit(text: str) -> bool:
    """Allow publication times and reading times next to a calendar date."""
    if len(text) > 160:
        return False
    for pattern in (_DATELINE, _DATE_STAMP):
        for stamp in pattern.finditer(text):
            if ((stamp.start() and text[stamp.start() - 1].isalnum())
                    or text[stamp.end():stamp.end() + 1].isalnum()):
                continue
            if pattern is _DATE_STAMP:
                if _date_stamp(stamp[0]):
                    return True
            elif calendar_day(stamp[2] or stamp[3], int(stamp[1] or stamp[4]), int(stamp[5]), short=True):
                return True
    return False


def _credit_block(rows: list[_Observed], ds: list[Decision], i: int) -> bool:
    row = rows[i]
    b = row.block
    m = b.article
    return bool(m and m.hint == "article_metadata" and b.kind == "paragraph"
                and not ds[i].kept_text and 1 <= row.words <= 20 and len(b.text) <= 160
                and not (row.masks or b.math_images or b.literal_spans or b.notation
                         or m.widget or m.interactive or m.figure or m.box or m.paper or m.publication)
                and not set(row.flags) - {"short", "no_terminal", "link_heavy"}
                and not (opening_prompt(b.text) or _GUIDE_APPEAL.search(b.text) or mask(b.text)[1]))


def _mirrored_credit(rows: list[_Observed], ds: list[Decision], title: int, first: int) -> bool:
    """Two copies of the same linked credit and date can bridge the outer headline and article."""
    if first - title != 6 or rows[title].block.region != "body":
        return False
    i = title + 3
    b = rows[i].block
    m = b.article
    if (not m or m.standfirst is None or m.hint or m.scope or m.main or b.region != "body"
            or ds[i].reasons not in {("outside_article",), ("detached_from_body",)} or rows[i].words < 18):
        return False
    for j in (i - 2, i - 1, i + 1, i + 2):
        x = rows[j].block
        a = x.article
        if not a or a.scope or not _credit_block(rows, ds, j):
            return False
        if j < i:
            if x.region != "body" or a.main:
                return False
        elif (x.region != "main" or not a.main or a.main != rows[i + 1].block.article.main
              or x.text != rows[j - 3].block.text or x.link_ratio != rows[j - 3].block.link_ratio):
            return False
    by, stamp = rows[i - 2], rows[i - 1].block
    return (by.block.link_ratio == 1 and 2 <= by.words <= 12 and not stamp.link_ratio
            and _date_in_credit(stamp.text))


def _share_after_photo(rows: list[_Observed], i: int, scope: int) -> bool:
    """Require an isolated label after a caption in the same article."""
    label, caption = rows[i].block, rows[i - 1].block
    a, b = label.article, caption.article
    return bool(a and b and a.scope == b.scope == scope and label.region == caption.region == "article"
                and label.kind == "paragraph" and label.text in {"SHARE", "PAYLAŞ"}
                and not (label.link_ratio or a.hint or a.figure or a.interactive)
                and b.hint == "article_caption" and b.figure)


_RELEASE_DATE = re.compile(
    r"(?:published|posted|yayınlandı|yayımlandı|yayın tarihi|publicado|publié|veröffentlicht)[ :：]+(.+)", re.I,
)


_PARTNER_LINE = re.compile(r"(?:in partnership with|in collaboration with|iş ?birliği (?:ile|içinde))[:：]?", re.I)
_INDEXED_DATE = re.compile(
    r"(?:date published|published|publication date|yayın tarihi|yayımlanma tarihi)[ :：]+"
    r"(.{6,56}) (?:categories|category|kategori|kategoriler)[:：]?", re.I,
)


def _partner_deck(rows: list[_Observed], ds: list[Decision], i: int, first: int) -> bool:
    """Keep substantial reporting together with both explicit partner labels."""
    start = i + 2
    if first != start + 4:
        return False
    row = rows[i]
    b = row.block
    title = rows[i - 1].block
    if (b.kind != "paragraph" or b.link_ratio or b.region not in {"body", "main", "article"}
            or not row.dense or row.words < 24 or b.text.endswith(("...", "…", "!", "?", ":", "："))
            or len(title.text) > 320 or title.literal_spans or title.notation or title.math_images
            or rows[i - 1].masks or mask(title.text)[1] or chapter_prompt(title.text, linked=True)
            or re.match(r"(?:cheap(?:er|est)?|best (?:deals?|price)|en ucuz|en uygun fiyat)\b", title.text, re.I)
            or any(_PITCH.search(t) or _PARTNER_PITCH.search(t) or _GUIDE_APPEAL.search(t) or "://" in t
                   for t in (b.text, title.text))
            or len(_deck_terms(b.text) & _deck_terms(title.text)) < 2):
        return False
    for j in range(i + 1, first):
        d = ds[j]
        x = d.block
        m = x.article
        if (not m or not b.article or (m.scope, m.main) != (b.article.scope, b.article.main)
                or x.region != b.region or m.hint or m.interactive or m.page_form or m.widget or m.figure
                or m.paper or m.box or m.publication or x.notation or x.math_images or x.literal_spans
                or len(x.text) > 100 or d.masks or d.review_spans or mask(x.text)[1]
                or "corrupt" in rows[j].flags or (j != start + 1 and opening_prompt(x.text))):
            return False
        if j in {start + 1, start + 3}:
            if d.reasons != ("link_collection",) or x.link_ratio != 1:
                return False
        elif (d.reasons != ("detached_from_body",) or x.kind != "paragraph" or x.link_ratio):
            return False
    label, author, stamp, category = (d.block for d in ds[start:first])
    match = _INDEXED_DATE.fullmatch(stamp.text)
    if (not re.fullmatch(r"(?:author|written by|yazar|yazan)[:：]?", label.text, re.I)
            or author.kind != "paragraph" or category.kind not in {"paragraph", "list"}
            or not 1 <= rows[first - 1].words <= 6 or not match or not _dateline(match[1])):
        return False
    name, _, notice = author.text.partition(" | ")
    if not re.fullmatch(r"(?:sponsored|sponsorlu|paid content|ücretli içerik)", notice, re.I):
        return False
    return (not chapter_prompt(name, linked=True) and not _PARTNER_PITCH.search(name)
            and _writer_name(name) and _deck_support(rows, ds, i, first, 5))


def _signed_deck(rows: list[_Observed], ds: list[Decision], i: int, first: int) -> bool:
    """Require a linked name, a validated publication date and independently supported prose."""
    if not 3 <= first - i <= 8:
        return False
    deck, author, published = rows[i:i + 3]
    b = deck.block
    owner = b.article
    name = author.block
    stamp = published.block
    if (not owner or not (owner.scope or owner.main) or b.kind != "paragraph" or b.link_ratio
            or b.region not in {"main", "article"} or not deck.dense or deck.words < 12
            or b.text.endswith(("...", "…", ":", "：")) or _OFFER.search(b.text)
            or name.kind != "paragraph" or name.link_ratio < 0.52 or not 2 <= author.words <= 7
            or ds[i + 1].kept_text or stamp.kind != "paragraph" or stamp.link_ratio
            or ds[i + 2].kept_text or len(stamp.text) > 80 or len(name.text) > 96):
        return False
    if (not all(word[0].isupper() for word in name.text.split())
            or re.search(r"[\d?!=/@]", name.text) or opening_prompt(name.text)):
        return False
    label = _RELEASE_DATE.fullmatch(stamp.text)
    if not label:
        return False
    if not _date_stamp(label[1]):
        day = _DATELINE.fullmatch(label[1])
        if not day or not calendar_day(day[2] or day[3], int(day[1] or day[4]), int(day[5]), short=True):
            return False
    for j in range(i + 1, first):
        row, d = rows[j], ds[j]
        x = row.block
        m = x.article
        if (not m or (m.scope, m.main) != (owner.scope, owner.main) or m.interactive or m.figure
                or m.publication or m.widget or m.paper or m.page_form or m.hint or x.literal_spans
                or row.masks or x.math_images or x.notation or d.review_spans or mask(x.text)[1]):
            return False
        if j > i + 2 and x.region == "nav" and d.reasons == ("navigation",) and row.words <= 5:
            continue
        if x.region != b.region:
            return False
        if j <= i + 2:
            continue
        if (d.reasons == ("article_widget",) and m.box == ("ad_slot", 1)
                or d.reasons == ("link_collection",) and x.link_ratio == 1 and row.words <= 12
                or j + 1 == first and d.reasons == ("prose",) and row.dense and row.flags == ("no_terminal",)):
            continue
        return False
    return _deck_support(rows, ds, i, first, 4)


def _dated_deck(rows: list[_Observed], ds: list[Decision], title: int, first: int) -> int | None:
    """Test the publication run as a unit. Never add intervening cards or controls."""
    body = rows[first].block
    owner = body.article
    if not owner or not owner.scope or body.region != "article" or not 3 <= first - title <= 18:
        return None
    mirrored = _mirrored_credit(rows, ds, title, first)
    i = title + (3 if mirrored else 1)
    b = rows[i].block
    m = b.article
    if (not m or b.kind != "paragraph" or b.link_ratio or rows[i].flags
            or not 12 <= rows[i].words <= 80 or b.text.endswith(("...", "…", "!", "?", ":"))
            or b.text.startswith(('"', "“", "‘", "«")) or _PITCH.search(b.text)
            or _GUIDE_APPEAL.search(b.text) or _PARTNER_PITCH.search(b.text)):
        return None
    if not mirrored:
        if (m.scope != owner.scope or b.region != body.region
                or (not m.paragraph_parent and m.standfirst is None)):
            return None
        author = dated = False
        j = i + 1
        while j < first and _credit_block(rows, ds, j):
            x = rows[j].block
            if (not x.article or x.region != body.region or x.article.scope != owner.scope
                    or j - i > 4):
                return None
            author |= ((x.link_ratio >= 0.8 and 2 <= rows[j].words <= 10
                        and not any(c.isdigit() for c in x.text))
                       or bool(re.match(r"^(?:by|written by|yazan|yazar:?) [^\W\d_]", x.text, re.I)))
            dated |= _date_in_credit(x.text)
            j += 1
        if not author or not dated:
            return None
        for k in range(j, first):
            x = rows[k].block
            a = x.article
            if (not a or x.literal_spans or x.notation or x.math_images or rows[k].masks
                    or a.paper or a.publication or a.box or a.widget
                    or (a.interactive and not (x.link_ratio == 1 and ds[k].action == "drop"))
                    or "corrupt" in rows[k].flags or mask(x.text)[1]):
                return None
            if k == first - 1 and _share_after_photo(rows, k, owner.scope):
                continue
            if ds[k].kept_text:
                return None
            if a.hint == "related_links" and (x.link_ratio == 1 or rows[k].words <= 6):
                continue
            if a.scope != owner.scope:
                return None
            if a.hint == "article_caption" and rows[k].words <= 48:
                continue
            if x.region == "aside" and rows[k].words <= 12:
                continue
            if (x.region != body.region or a.hint not in {"", "article_header"}
                    or x.kind not in {"paragraph", "list"}
                    or x.link_ratio < 0.8 or rows[k].words > 14):
                return None
    return i if _deck_support(rows, ds, i, first, 4, use_body=mirrored) else None


class Opening(NamedTuple):
    summary: int
    disclosures: tuple[int, ...]
    share: int | None
    credit: int | None = None
    lead: int | None = None


_CREDIT_END = re.compile(r"\b(?:file photo|photo credit|press photo|arşiv fotoğrafı|basın fotoğrafı)\.?$", re.I)
_SPLIT_AUTHOR = re.compile(r"^(?:by|written by|yazan|yazar|haber)(?:[:：]\s*|\s+)", re.I)
_COMMISSION = re.compile(r"\b(?:commission|komisyon)\b", re.I)


def _writer_line(text: str) -> bool:
    hit = _SPLIT_AUTHOR.match(text)
    if not hit or _ACTION.search(text) or _DISCLOSURE.search(text):
        return False
    name = text[hit.end():].partition(" | ")[0]
    if _date_in_credit(name):
        name = re.split(r"(?:published|updated|yayınlanma|yayımlanma|güncelleme)[:：]", name,
                        maxsplit=1, flags=re.I)[0]
        if stamp := _DATELINE.search(name) or _DATE_STAMP.search(name):
            name = name[:stamp.start()].rstrip(" ,")
    return _writer_name(name)


def _writer_name(name: str) -> bool:
    parts = name.split()
    return (2 <= len(parts) <= 5 and all(
        part[0].isupper() and 2 <= len(part) <= 48 and all(c.isalpha() or c in ".'’-" for c in part)
        and part.casefold() not in {"the", "these", "this", "that", "those", "our", "your", "bu", "şu"}
        for part in parts))


_REVISION = re.compile(
    r"(?:last updated|updated|revised|güncellendi|güncelleme(?: tarihi)?|son güncelleme)[ :：]+(.+)", re.I,
)


def _credit_day(label: re.Pattern, text: str) -> date | None:
    """Use only a complete, unambiguous date without guessing day versus month."""
    if len(text) > 72 or not (hit := label.fullmatch(text)):
        return None
    if s := _DATELINE.fullmatch(hit[1]):
        return calendar_date(s[2] or s[3], int(s[1] or s[4]), int(s[5]), short=True)
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", hit[1]) and _date_stamp(hit[1]):
        return date.fromisoformat(hit[1])
    return None


_CLOCK_LINE = re.compile(r"(?:(?:0?[1-9]|1[0-2]):[0-5]\d [ap]m|(?:[01]?\d|2[0-3]):[0-5]\d)", re.I)
_WIRE_START = re.compile(r"([^\W\d_][^\d,.:;!?\s]{1,31}(?: [^\W\d_]{2,16}){0,2}), "
                         r"([^()]{8,32}) \([A-ZÇĞİÖŞÜ]{2,8}\) [-–—] ")


def secondary_title(rows: list[_Observed], ds: list[Decision], span: tuple[int, int]) -> dict[int, str]:
    """Separate a supported alternate page heading from the text, keeping it in Markdown."""
    first, last = span
    if last <= first:
        return {}
    preceding = ds[first - 3].block.article if first >= 3 else None
    detached = bool(preceding and preceding.small_print == "signed_headline")
    i = first - 3 if detached else first + int(ds[first].block.kind == "list")
    d = ds[i]
    b = d.block
    m = b.article
    if (not m or m.small_print not in {"declared_headline", "signed_headline"} or b.kind != "heading"
            or b.link_ratio or set(rows[i].flags) - {"short", "no_terminal"}
            or (detached and d.reasons != ("detached_from_body",))
            or (not detached and (d.action != "keep" or d.reasons != ("structured",)))
            or any(x.kept_text for x in ds[:first]) or mask(b.text)[1]):
        return {}

    def clear(k: int) -> bool:
        row, choice = rows[k], ds[k]
        x, a = choice.block, choice.block.article
        return bool(a and (x.region, a.scope, a.main) == (b.region, m.scope, m.main)
                    and not (a.interactive or a.widget or a.publication or a.figure or a.page_form
                             or a.box or a.paper or a.component or row.masks or choice.masks
                             or choice.review_spans or x.literal_spans or x.math_images or x.notation))

    if not clear(i):
        return {}
    result = {i: "article_title"}
    if i > first:
        if first == 0 or not clear(first) or not clear(first - 1):
            return {}
        day, clock = ds[first - 1], ds[first]
        if (day.block.kind != "list" or day.block.link_ratio != 1 or day.action == "keep"
                or day.block.article.hint != "article_metadata" or clock.block.link_ratio
                or clock.reasons != ("structured",) or clock.action != "keep"
                or not _DATELINE.fullmatch(day.block.text) or not _date_in_credit(day.block.text)
                or not _CLOCK_LINE.fullmatch(clock.block.text)):
            return {}
        result[first] = "article_metadata"
    lead = i + 1
    if m.small_print == "signed_headline":
        lead += 2
        caption = ds[i + 1]
        expected = ("detached_from_body",) if detached else ("article_caption",)
        if (lead >= last or caption.reasons != expected or not clear(i + 1) or not clear(i + 2)
                or caption.block.article.hint != "article_caption" or caption.block.link_ratio):
            return {}
        author = ds[i + 2]
        name = author.block.text
        stamp = _WIRE_START.match(ds[lead].block.text)
        if (author.block.kind != "paragraph" or author.block.link_ratio or author.block.article.hint
                or author.reasons != (("detached_from_body",) if detached else ("context",))
                or "|" in name or not _writer_line(name)
                or has_number_or_negation(name) or not stamp or not stamp[1].isupper()
                or not _DATELINE.fullmatch(stamp[2]) or not _date_in_credit(stamp[2])):
            return {}
        result[i + 2] = "article_metadata"
    if lead >= last or ds[lead].block.link_ratio:
        return {}
    paragraphs = set()
    for j in range(lead, min(last + 1, lead + 8)):
        x = ds[j]
        if j != lead and not x.kept_text:
            continue
        if (x.action != "keep" or x.reasons != ("prose",) or not clear(j)
                or x.block.article.hint or not rows[j].dense or rows[j].flags or x.block.kind != "paragraph"):
            return {}
        paragraphs.add(x.block.text)
        if len(paragraphs) == 2:
            return result
    return {}


def edition_dates(rows: list[_Observed], ds: list[Decision], span: tuple[int, int]) -> tuple[int, ...]:
    """A pair of labeled edition dates under a linked byline and distinct introduction."""
    i, last = span
    if last - i < 8 or ds[i].reasons != ("article_title",) or ds[i + 2].reasons != ("link_collection",):
        return ()
    title, intro, author, divider, published, again, revised = (x.block for x in ds[i:i + 7])
    m = title.article
    if (not m or not (m.scope or m.main) or title.kind != "heading" or title.link_ratio
            or title.region not in {"main", "article"} or intro.link_ratio or author.link_ratio < 0.52
            or not 4 <= len(author.text) <= 96 or "|" in author.text or not _writer_line(author.text)
            or divider.text != again.text or divider.text not in {"|", "•", "·", "–"}
            or published.link_ratio or revised.link_ratio or again.link_ratio or divider.link_ratio):
        return ()
    left = _credit_day(_RELEASE_DATE, published.text)
    right = _credit_day(_REVISION, revised.text)
    if not left or not right or right < left:
        return ()
    prose = set()
    for j in range(i + 1, i + 9):
        row, d = rows[j], ds[j]
        b = d.block
        a = b.article
        if (not a or (a.main, a.scope, b.region) != (m.main, m.scope, title.region)
                or b.kind != "paragraph" or a.hint or a.interactive or a.widget or a.box
                or a.publication or a.paper or a.figure or a.page_form or a.component
                or b.literal_spans or b.notation or b.math_images or d.review_spans or d.masks or row.masks):
            return ()
        if j in {i + 1, i + 7, i + 8}:
            if d.action != "keep" or d.reasons != ("prose",) or not row.dense or row.flags:
                return ()
            prose.add(b.text)
        elif j != i + 2 and d.reasons not in {("context",), ("block_copy",), ("ui_text",)}:
            return ()
    if len(prose) != 3 or mask(author.text)[1]:
        return ()
    return tuple(j for j in range(i + 3, i + 7) if ds[j].action == "keep")


def _archive_credit(row: _Observed) -> bool:
    b = row.block
    if row.words > 6 or b.link_ratio or has_number_or_negation(b.text):
        return False
    end = _CREDIT_END.search(b.text)
    if not end:
        return False
    source = b.text[:end.start()].strip().split()
    return all(part[0].isupper() and all(c.isalpha() or c in ".'’-" for c in part) for part in source)


def _document_deck(rows: list[_Observed], ds: list[Decision], i: int, first: int) -> bool:
    """Verify an outer introduction against a byline, photograph and separate article text."""
    b, body = rows[i].block, rows[first].block
    m, owner = b.article, body.article
    if (not m or m.page_summary is None or not owner or b.link_ratio or not 3 <= first - i <= 20
            or not 12 <= rows[i].words <= 45 or _PITCH.search(b.text) or _GUIDE_APPEAL.search(b.text)
            or _PARTNER_PITCH.search(b.text) or b.text.endswith(("...", "…", "!", "?", ":"))):
        return False
    nested = m.main and m.page_summary == owner.scope and owner.scope and body.region == "article"
    before_main = (not m.main and b.region == "body" and body.region == "main" and owner.main)
    if not (nested or before_main):
        return False
    author = dated = caption = False
    links = 0
    for j in range(i + 1, first):
        r, d = rows[j], ds[j]
        x, mark = r.block, r.block.article
        if (not mark or mark.scope or mark.main not in {m.main, owner.main} or mark.box or mark.widget
                or mark.page_form or mark.publication or x.region not in {b.region, "main"}
                or x.kind not in {"paragraph", "list"} or x.literal_spans or x.math_images or x.notation
                or r.masks or d.review_spans or mark.hint not in {"", "article_caption", "article_metadata"}):
            return False
        if (caption and j == first - 1 and _archive_credit(r)
                and d.reasons in {("context",), ("detached_from_body",)}):
            continue
        if d.kept_text:
            return False
        if (mark.hint == "article_caption"
                or (x.region == "main" and r.words <= 10 and _CREDIT.match(x.text.lstrip("(")))):
            if not author or caption or x.link_ratio >= 0.35 or mark.interactive:
                return False
            caption = True
        elif j <= i + 3 and not caption and r.words <= 18 and not mark.interactive and (
                _writer_line(x.text) or _date_in_credit(x.text)):
            author |= _writer_line(x.text)
            dated |= _date_in_credit(x.text)
        elif x.link_ratio == 1 and r.words <= 8:
            links += 1
        elif mark.interactive or mark.hint == "article_metadata":
            if r.words > 22:
                return False
        elif not (caption and d.reasons == ("outside_article",) and _COMMISSION.search(x.text)):
            return False
    return (caption and author and (dated or links >= 3)
            and _deck_support(rows, ds, i, first, 3, use_body=True))


def _paired_lead(rows: list[_Observed], ds: list[Decision], title: int, first: int) -> int | None:
    """Verify two full introductory paragraphs marked up as headings around a signed credit."""
    h = rows[title].block
    if (h.region not in {"body", "header"} or len(h.text) < 140 or not title + 3 <= first <= title + 22
            or not rows[first].block.article.scope or ds[title].action != "review"
            or ds[title].reasons not in {("detached_from_body",), ("article_title",), ("outside_article",)}):
        return None
    second = title + 1
    while second < first and second <= title + 5 and rows[second].block.kind == "paragraph":
        second += 1
    if not title + 2 <= second <= min(first - 1, title + 5):
        return None
    tail = rows[second].block
    present = ds[second].action == "keep" and ds[second].reasons == ("structured",)
    if (not tail.article or tail.article.small_print != "second_lead" or tail.article.hint
            or (not present and (ds[second].action != "review" or ds[second].reasons not in {
                ("outside_article",), ("article_header",), ("detached_from_body",),
            }))):
        return None
    for j in range(title, second + 1):
        b = rows[j].block
        m = b.article
        if (not m or m.scope or m.main or m.hint not in {"article_title", "article_metadata", ""}
                or b.region != h.region or m.interactive or m.figure or m.box or m.publication
                or m.widget or m.page_form or m.paper or b.literal_spans or b.notation or b.math_images
                or rows[j].masks or len(b.text) > 640 or (j != second and ds[j].kept_text) or ds[j].review_spans
                or _DISCLOSURE.search(b.text) or _PITCH.search(b.text) or opening_prompt(b.text)
                or mask(b.text)[1]):
            return None
        if j in (title, second):
            if (b.kind != "heading" or b.link_ratio or rows[j].words > 90 or len(b.text) < 140
                    or set(rows[j].flags) - {"peripheral"} or not b.text.endswith(".") or "..." in b.text
                    or sum(len(s) >= 36 and word_count(s) >= 6
                           for s in re.split(r"(?<=[.?!]) ", b.text)) < 2
                    or not _deck_support(rows, ds, j, first, 4, use_body=True)):
                return None
        elif (m.hint != "article_metadata" and j != title + 1) or b.kind != "paragraph":
            return None
    by = rows[title + 1].block
    if (by.link_ratio or by.article.hint == "article_title"
            or not _date_in_credit(by.text) or not _writer_line(by.text)):
        return None
    for i in range(title + 2, second):
        b = rows[i].block
        if b.link_ratio == 1 and rows[i].words <= 4:
            continue
        if b.link_ratio or not b.text.startswith(" ".join(by.text.split()[1:3]) + " "):
            return None
    # A control can interrupt this transition but must never supply topical support.
    anchor = rows[first].block.article
    start = second + 1
    choice = rows[start].block.article
    if (choice and choice.box == ("choice_panel", 6) and start + 6 <= first
            and choice.scope == anchor.scope and choice.main == anchor.main
            and all(not d.kept_text and d.reasons in {("detached_from_body",), ("article_widget",)}
                    for d in ds[start:start + 5]) and ds[start + 5].reasons == ("link_collection",)):
        start += 6
    for k in range(start, first):
        b, m = rows[k].block, rows[k].block.article
        if (not m or m.scope != anchor.scope or m.main != anchor.main or b.region != "article"
                or m.hint or m.widget or m.figure or m.paper or m.interactive or m.publication
                or rows[k].masks or b.literal_spans or b.notation or b.math_images):
            return None
        d = ds[k]
        if (d.action != "keep" or b.link_ratio >= 0.25 or opening_prompt(b.text)
                or (b.kind not in {"heading", "list"} and not (b.kind == "paragraph" and m.comparison))):
            return None
    if len(_deck_terms(h.text) & _deck_terms(tail.text)) < 3:
        return None
    front, back = set(word_sequences(h.text)), set(word_sequences(tail.text))
    if not front or not back or len(front & back) * 2 >= min(len(front), len(back)):
        return None
    phrases = front | back
    seen = {p for i, d in enumerate(ds) if i != second and d.kept_text
            for p in word_sequences(d.kept_text) if p in phrases}
    if any(2 * len(seen & keys) >= len(keys) for keys in (front, back)):
        return None
    return second


def standfirst(rows: list[_Observed], decisions: list[Decision],
               span: tuple[int, int]) -> Opening | None:
    """Locate a summary, any required disclosure and a confirmed share control."""
    first = _opening_body(rows, decisions, span)
    if first is None:
        return None
    body = rows[first].block
    owner = body.article
    titles = [i for i in range(max(0, first - 24), first)
              if rows[i].block.article and rows[i].block.article.hint == "article_title"]
    if not owner or len(titles) != 1:
        return None
    title = titles[0]
    h = rows[title].block
    if (h.link_ratio or h.kind != "heading" or rows[title].words < 3
            or not h.article or h.article.interactive or h.article.widget or h.article.figure
            or h.region not in {"main", "article", "body", "header"}):
        return None
    i = title + 1
    if i + 1 >= first:
        return None
    if (tail := _paired_lead(rows, decisions, title, first)) is not None:
        return Opening(tail, (), None, lead=title)
    dated = _dated_deck(rows, decisions, title, first)
    tagged = _before_tags(rows, decisions, title, first)
    if dated is not None:
        i = dated
    elif tagged is not None:
        i = tagged
    # Some articles put a short, all-caps section label between the two.
    if (i + 2 < first and rows[i].block.kind == "paragraph" and rows[i].words <= 4
            and rows[i].block.text.isupper() and not rows[i].block.link_ratio
            and not decisions[i].kept_text and rows[i + 1].block.article
            and rows[i + 1].block.article.standfirst is not None):
        tag = rows[i].block.article
        if (not tag or not h.article or tag.interactive or tag.hint or tag.figure or tag.widget or tag.box
                or (tag.main, tag.scope) != (h.article.main, h.article.scope) or rows[i].masks):
            return None
        i += 1
    row = rows[i]
    b = row.block
    m, label = b.article, h.article
    if (not m or not label or (m.scope, m.main, b.region) != (label.scope, label.main, h.region)
            or m.hint not in {"", "article_header"} or m.widget or m.interactive or m.figure or m.box
            or m.publication or m.paper or row.masks or b.literal_spans or b.math_images or b.notation
            or "\ufffd" in b.text or "\ufffd" in h.text
            or b.kind not in {"heading", "paragraph"} or b.link_ratio >= 0.12
            or not 9 <= row.words <= 90 or not 50 <= len(b.text) <= 640
            or (decisions[i].reasons not in {("detached_from_body",), ("article_header",)}
                and not (dated == i and decisions[i].reasons == ("outside_article",)))
            or set(row.flags) - {"no_terminal", "peripheral"} or opening_prompt(b.text)
            or _OPENING_CREDIT.search(b.text) or _CREDIT.search(b.text) or _DATE_STAMP.search(b.text)
            or _ARTIST.search(b.text) or _LICENSE.search(b.text) or mask(b.text)[1]):
        return None

    explicit = m.standfirst is not None
    header = (b.region == "header" and not (m.scope or m.main) and body.region == "main"
              and row.words >= 18 and not b.link_ratio and b.kind == "paragraph")
    plain = False
    same_article = (i == title + 1 and b.region == body.region and m.scope == owner.scope
                    and m.main == owner.main)
    disclosed = bool(_DISCLOSURE.fullmatch(rows[i + 1].block.text))
    partner = bool(_PARTNER_LINE.fullmatch(rows[i + 1].block.text))
    if partner and not (same_article and _partner_deck(rows, decisions, i, first)):
        return None
    # An explicit summary label must not bypass the checks for a disclosed introduction.
    if disclosed and not (same_article and _disclosed_deck(rows, decisions, i, first)):
        return None
    described = i == title + 1 and m.page_summary is not None and _document_deck(rows, decisions, i, first)
    corroborated = (described or dated == i or disclosed or partner or (same_article and (
        _captioned_deck(rows, decisions, i, first) or _signed_deck(rows, decisions, i, first))))
    if corroborated:
        # Repetition checks below also handle partial copies of the summary.
        plain = True
    elif b.kind == "heading":
        plain = not m.outline and _plain_summary(rows, decisions, i, first)
        if b.link_ratio or not (plain or (m.outline and m.outline[1] in {2, 3, 4})):
            return None
    elif "no_terminal" in row.flags or not (explicit or header):
        return None
    brief = (explicit and (m.hint or b.region == "header")
             and _brief_deck(rows, decisions, i, first))
    if m.hint and not corroborated and (not explicit or (row.words < 40 and not brief)):
        return None
    if (m.scope, m.main, b.region) != (owner.scope, owner.main, body.region):
        nested = owner.scope and m.standfirst == owner.scope
        before_main = not (m.scope or m.main) and b.region == "body" and body.region == "main"
        main_header = (brief and b.region == "header" and body.region == "main"
                       and not m.scope and m.main and m.main == owner.main)
        if not (described or dated == i or header or nested or main_header or (before_main and explicit)):
            return None

    if not plain and tagged is None and not _byline_gap(rows, decisions, i, first, header):
        return None

    # This is a single bounded candidate per page. Compare word content
    # across layout and punctuation changes, including split paragraphs.
    def words(text: str) -> str:
        return " ".join(folded_words(text, _SUMMARY_WORD)).replace("i\u0307", "i")

    key = words(b.text)
    parts = [d.kept_text for d in decisions if d.kept_text]
    if (not key or f" {key} " in f" {words(h.text)} "
            or f" {key} " in " " + " ".join(map(words, parts)) + " "):
        return None
    if corroborated:
        phrases = set(word_sequences(b.text))
        seen = {p for part in [h.text, *parts] for p in word_sequences(part) if p in phrases}
        if 5 * len(seen) >= 3 * len(phrases):
            return None
    # A publisher's generic uppercase conversion can map both Turkish i and
    # dotless ı to I. Only try this second comparison against an all-caps copy.
    upper = b.text.isupper() and "I" in b.text
    if upper or "ı" in key:
        alternate = key.replace("ı", "i")
        for part in [h.text, *parts]:
            if upper or ("I" in part and part.isupper()):
                normalized = words(part).replace("ı", "i")
                if f" {alternate} " in f" {normalized} ":
                    return None
    share = first - 1 if dated == i and _share_after_photo(rows, first - 1, owner.scope) else None
    credit = None
    if (described and decisions[first - 1].reasons in {("context",), ("detached_from_body",)}
            and _archive_credit(rows[first - 1])):
        credit = first - 1
    labels = (i + 1, i + 2, i + 3) if partner else (i + 1,) if disclosed else ()
    return Opening(i, labels, share, credit)


def short_opening(i: int, rows: list[_Observed], marks: list[ArticleMark],
                  reviews: dict[int, str], prompt: re.Pattern[str]) -> range:
    """Look for several short sentences before two substantial sibling paragraphs."""
    first = marks[i]
    length = first.lead_paragraphs
    region = rows[i].block.region
    if (region not in {"article", "main", "body"} or rows[i].dense
            or not 4 <= length <= 8 or i + length > len(rows)):
        return range(0)
    seen = set()
    words = anchors = 0
    for j in range(i, i + length):
        row, mark = rows[j], marks[j]
        b = row.block
        if row.words < 5 or len(b.text) > 2000:
            return range(0)
        key = b.text.casefold()
        if (j in reviews or b.kind != "paragraph" or b.region != region or b.link_ratio
                or mark.scope != first.scope or mark.main != first.main or mark.hint
                or mark.widget or mark.figure or mark.publication or mark.component or mark.after_picture
                or b.literal_spans or b.notation or b.math_images or row.masks or key in seen
                or mask(b.text)[1]
                or opening_prompt(b.text) or prompt.search(b.text)
                or reading_label(b.text) or preview_label(b.text)):
            return range(0)
        seen.add(key)
        if row.dense and not row.flags:
            anchors += 1
            if anchors == 2:
                if j - i >= 3 and words >= 12:
                    return range(i, j - 1)
                break
            continue
        lead = j == i and b.text.endswith((":", "："))
        if (anchors or row.dense or len(b.text) > 120 or _OPENING_CREDIT.search(b.text)
                or _CREDIT.search(b.text) or _DATE_STAMP.search(b.text)
                or set(row.flags) - {"short", "no_terminal"}
                or not (lead or b.text.endswith((".", "?", "!", "。", "？", "！")))):
            break
        words += row.words
    return range(0)


def _caption(row: _Observed) -> bool:
    b = row.block
    if len(b.text) > 320 or b.link_ratio >= 0.35:
        return False
    credit = _CREDIT.search(b.text)
    license = _LICENSE.search(b.text)
    return bool(credit and license and credit.end() < license.start()
                and b.text[credit.end():license.start()].strip(" ,;/–-")
                and not b.text[license.end():].strip(". )]") and not mask(b.text)[1])


def _credits(row: _Observed) -> bool:
    """A compact line naming both a medium and a license, with a visible link."""
    b = row.block
    return (0 < b.link_ratio < 0.52 and len(b.text) <= 650 and _LICENSE.search(b.text) is not None
            and _ARTIST.search(b.text[:100]) is not None and not mask(b.text)[1])


_MEDIA_AUTHOR = re.compile(
    r"(?:(?:video|photo(?:graph)?|illustration|image) by |"
    r"(?:video|fotoğraf|görüntü|görsel)(?: kaynağı)?[:：] )"
    r"([^\W\d_][\w'’-]*(?: [^\W\d_][\w'’-]*){1,4})\.?", re.I,
)
_SHARED_DATE = re.compile(r"(.{6,48}) (share (?:this )?link|bağlantıyı paylaş|linki paylaş)", re.I)


def _front_credit(rows: list[_Observed], marks: list[ArticleMark], title: int, i: int) -> str:
    """Require a real headline, a linked byline and an independently verified publication date."""
    if i - title not in {2, 3}:
        return ""
    owner = marks[title]
    author, b = rows[title + 1].block, rows[i].block
    if (author.kind != "paragraph" or not 0.52 <= author.link_ratio <= 1
            or not _LINK_CREDIT.match(author.text) or len(author.text) > 160
            or b.kind != "paragraph" or len(b.text) > 96 or marks[i].hint
            or set(rows[i].flags) - {"short", "no_terminal"}):
        return ""
    for j in range(title + 1, i + 1):
        m, row = marks[j], rows[j]
        x = row.block
        if ((m.scope, m.main, x.region) != (owner.scope, owner.main, rows[title].block.region)
                or m.box or m.interactive or m.page_form or m.widget or m.figure or m.publication
                or row.masks or x.literal_spans or x.notation or x.math_images or mask(x.text)[1]):
            return ""
    if i == title + 2:
        credit = _MEDIA_AUTHOR.fullmatch(b.text)
        if (not b.link_ratio and credit and marks[i - 1].hint == "article_metadata"
                and all(part[0].isupper() for part in credit[1].split())
                and not has_number_or_negation(b.text) and _date_in_credit(author.text)):
            return "article_caption"
    elif marks[i - 1].hint == "article_caption" and (stamp := _SHARED_DATE.fullmatch(b.text)):
        label = len("".join(stamp[2].split()))
        if _dateline(stamp[1]) and b.link_ratio == label / len("".join(b.text.split())):
            return "article_metadata"
    return ""


def editorial_plan(rows: list[_Observed], marks: list[ArticleMark],
                   reviews: dict[int, str]) -> tuple[dict[int, str], dict[int, str]]:
    """Keep evidence local to a single main landmark or explicit article."""
    scopes = defaultdict(list)
    for i, mark in enumerate(marks):
        if mark.scope or mark.main:
            scopes[mark.scope, mark.main].append(i)
    extra, supported = _small_print(rows, marks, reviews), {}
    for indices in scopes.values():
        region = "article" if marks[indices[0]].scope else "main"
        anchors = []
        prose = []
        leads = set()
        readings = []
        labels = []
        titles = []
        openings = defaultdict(list)
        adjacent = []
        credits = []
        for i in indices:
            row, mark = rows[i], marks[i]
            b = row.block
            if mark.suggestion and not mark.suggestion[1] and b.region == region:
                labels.append(i)
            if mark.opening:
                openings[mark.opening].append(i)
            if b.kind == "heading" and mark.hint == "article_title":
                titles.append(i)
            if (i in reviews or b.region != region or b.kind != "paragraph"
                    or mark.hint or mark.widget or mark.publication or mark.figure
                    or b.literal_spans or b.math_images or b.notation or row.masks):
                continue
            if mark.linked_lead:
                leads.add(i)
            if mark.reading and not mark.reading[1]:
                readings.append(i)
            if mark.after_picture and _caption(row):
                adjacent.append(i)
            elif _credits(row):
                credits.append(i)
            elif row.dense and not row.flags:
                anchors.append(i)
                prose.append(i)
            elif (row.dense and row.flags == ("no_terminal",) and b.text.endswith((":", "："))
                  and i + 1 < len(rows) and rows[i + 1].block.kind == "list"
                  and rows[i + 1].block.region == b.region and marks[i + 1].scope == mark.scope
                  and marks[i + 1].main == mark.main):
                prose.append(i)
        if len(anchors) >= 2 and len({rows[i].block.text for i in anchors}) >= 2:
            extra.update(dict.fromkeys(adjacent, "article_caption"))
            for i in labels:
                related = _suggestions(i, rows, marks, reviews, anchors[-1])
                extra.update(dict.fromkeys(related, "related_links"))
        else:
            anchors.clear()
        if (len(prose) < 2 or len(titles) != 1 or titles[0] >= prose[0]
                or len({rows[i].block.text for i in prose}) < 2):
            continue
        title = rows[titles[0]]
        if (title.block.region not in {region, "header"} or title.block.link_ratio
                or title.masks or title.block.literal_spans or title.block.notation
                or title.block.math_images or title.words == 0 or len(title.block.text) > 480):
            continue
        lead = prose[0] - 1
        if (len(anchors) >= 2 and anchors[0] == lead + 1 and lead not in reviews
                and (reason := _front_credit(rows, marks, titles[0], lead))):
            extra[lead] = reason
        if (lead in leads and lead > titles[0] and prose[1] == lead + 2
                and rows[prose[0]].block.text != rows[prose[1]].block.text
                and rows[lead].flags == ("link_heavy",) and not mask(rows[lead].block.text)[1]
                and not _ACTION.search(rows[lead].block.text) and not _OFFER.search(rows[lead].block.text)):
            supported[lead] = "linked_lead"
        for i in readings:
            group = _reading_group(i, rows, marks, reviews, prose[-1])
            supported.update(dict.fromkeys(group, "reading_list"))
        if not anchors:
            continue
        if len(openings) == 1:
            group, = openings.values()
            if titles[0] < group[0] and _intro(group, rows, marks, reviews, anchors[0]):
                supported.update(dict.fromkeys(group, "article_intro"))
        if (2 <= len(credits) <= 5 and credits[0] == anchors[-1] + 1
                and credits[-1] - credits[0] + 1 == len(credits)):
            tail = [i for i in indices if i > credits[-1] and rows[i].block.region == region]
            if not tail or (len(tail) == 1 and rows[tail[0]].words <= 6
                            and "no_terminal" in rows[tail[0]].flags):
                extra.update(dict.fromkeys(credits, "article_credits"))
    return extra, supported


def supported_near_body(i: int, supported: dict[int, str], span: tuple[int, int] | None) -> bool:
    """Use the edge nearest the article to locate a whole introductory or reading group."""
    if not span:
        return True
    if supported[i] in {"article_step", "section_heading"}:
        return span[0] <= i <= span[1]
    if supported[i] == "article_instruction":
        return span[0] - 1 <= i <= span[1]
    if supported[i] == "article_intro":
        while supported.get(i + 1) == "article_intro":
            i += 1
        return span[0] - 3 <= i < span[1]
    if supported[i] == "reading_list":
        while supported.get(i - 1) == "reading_list":
            i -= 1
        return span[0] <= i <= span[1] + 1
    return span[0] - 2 <= i <= span[1] + 2
