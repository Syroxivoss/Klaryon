"""Editorial profiles and contact prompts following the retained article."""

from __future__ import annotations

from dataclasses import replace
import re
from typing import TYPE_CHECKING

from .contacts import mask
from .editorial import story_label
from .opening import calendar_day
from .sentences import has_number_or_negation, word_sequences
from .units import word_count

if TYPE_CHECKING:
    from .quality import Decision, _Observed
    from .types import Block


_ROLE = re.compile(
    r"\b(?:writer|reporter|editor|journalist|columnist|contributor|correspondent|reviewer|"
    r"yazar|editör|gazeteci|muhabir|redakteur(?:in)?|autor(?:in|a)?|rédact(?:eur|rice)|periodista)\b",
    re.I,
)
_TEAM = re.compile(
    r"(?:meet (?:our|the) (?:team|editors|testers|writers|reviewers|contributors|authors)|"
    r"about (?:the|our) (?:authors|contributors|writers|editors)|yazarlarımız|ekibimiz)[.:]?", re.I,
)
_BYLINE = re.compile(r"(?:by|written by|author|yazan|yazar|von|par|por)(?: *: *| +)", re.I)
_PROFESSION = re.compile(
    r"\b(?:author|co-?founder|lawyer|attorney|physician|researcher|professor|faculty|director|"
    r"lecturer|scientist|engineer|economist|analyst|fellow|president|columnist)\b", re.I,
)
_FIRST_PERSON = re.compile(
    r"(?:Hi|Hello|Welcome|Merhaba)\b.{0,70}?\b(?:I(?: am|[’']m)|Ben)\b.{0,32}?"
    r"\b(?:editor|founder|writer|blogger|editör|yazar|kurucusu)\b", re.I,
)
_SOCIAL = {"instagram", "facebook", "twitter", "linkedin", "threads", "youtube", "mastodon", "bluesky"}
_TIP = re.compile(
    r"(?:(?:have|got|send (?:us|me)|do you have) (?:a |a news )?tip|"
    r"(?:bir )?(?:ihbarınız mı|haberiniz mi) var)[?!.:]", re.I,
)


def _name(text: str) -> bool:
    parts = text.split()
    return (2 <= len(parts) <= 5 and len(text) <= 90 and parts[0][0].isupper() and parts[-1][0].isupper()
            and all(part[0].isalpha() and all(c.isalpha() or c in ".-'’" for c in part) for part in parts))


def _same_area(rows: list[_Observed], i: int, j: int) -> bool:
    a, b = rows[i].block, rows[j].block
    am, bm = a.article, b.article
    return bool(am and bm and a.region == b.region and (am.main, am.scope) == (bm.main, bm.scope))


def _ordinary(row: _Observed, *, final_email: bool = False, matched_email: bool = False) -> bool:
    b = row.block
    m = b.article
    return bool(m and b.kind in {"heading", "paragraph"} and not (
        m.interactive or m.widget or m.figure or m.hint or m.publication or m.box
        or b.notation or b.math_images or b.literal_spans
        or (row.masks and not matched_email and not (final_email and row.masks == 1 and b.text.endswith("[EMAIL]")))
    ) and not set(row.flags) - {"short", "no_terminal", "link_heavy"})


def _card(rows: list[_Observed], start: int, last: int) -> int:
    """A linked name or a link back to the same writer supplies a second source."""
    if start + 2 > last:
        return 0
    name, role = rows[start].block, rows[start + 1].block
    if (name.kind != "paragraph" or role.kind != "paragraph" or not _name(name.text)
            or not _ROLE.search(role.text) or role.link_ratio or rows[start + 1].words > 6
            or "no_terminal" not in rows[start + 1].flags):
        return 0
    i = start + 2
    account = rows[i].block
    if account.text.startswith("@") and account.link_ratio == 1 and len(account.text) <= 48:
        i += 1
    if i > last:
        return 0
    bio = rows[i]
    if (not bio.dense or bio.block.kind != "paragraph" or bio.block.link_ratio >= 0.25
            or not 12 <= bio.words <= 160 or bio.flags
            or not bio.block.text.startswith(name.text.split()[0] + " ")):
        return 0
    if (name.link_ratio == 1 and bio.block.text.startswith(name.text + " ")
            and _ROLE.search(bio.block.text[:160]) and not has_number_or_negation(bio.block.text[:100])):
        return i + 1
    if i + 1 < len(rows):
        link = rows[i + 1].block
        if (link.link_ratio == 1 and name.text in link.text and rows[i + 1].words <= 16
                and _ordinary(rows[i + 1]) and _same_area(rows, start, i + 1)):
            return i + 2
    return 0


def _signed(rows: list[_Observed], first: int, last: int) -> int | None:
    """Match short closing affiliations to the complete set of credited authors."""
    end = rows[last].block.text
    if len(end) > 700 or " is " not in end[:94]:
        return None
    for i in range(max(0, first - 12), first):
        b = rows[i].block
        if (not _same_area(rows, i, last) or b.kind != "paragraph" or rows[i].masks
                or b.literal_spans or b.notation or b.math_images or len(b.text) > 260 or not b.article):
            continue
        if b.article.hint != "article_metadata" and not _BYLINE.match(b.text):
            continue
        line = _BYLINE.sub("", b.text, count=1).partition("|")[0].strip()
        names = re.split(r" (?:and|&|ve|und|et|y) |, +", line)
        if not 1 <= len(names) <= 4 or len(set(names)) != len(names) or not all(map(_name, names)):
            continue
        start = last - len(names) + 1
        if start <= first:
            continue
        for j, name in enumerate(names, start):
            row = rows[j]
            block = row.block
            line = block.text.removeprefix("(").removesuffix(")")
            if (not _ordinary(row) or block.kind != "paragraph" or block.link_ratio >= 0.25
                    or not 10 <= row.words <= 90 or not line.startswith(name + " is ")
                    or has_number_or_negation(line)):
                break
            role = line[len(name) + 4:][:120]
            if not (_ROLE.search(role) or _PROFESSION.search(role)):
                break
            if not re.search(r"\b(?:at|for|with|of)\b", role, re.I):
                break
        else:
            return start
    return None


def _personal_profile(rows: list[_Observed], first: int, last: int) -> int | None:
    """Require an introductory greeting, an editorial role and two social links."""
    bio = rows[last]
    b = bio.block
    if (not _ordinary(bio) or not bio.dense or b.kind != "paragraph" or not 0 < b.link_ratio < 0.25
            or not 12 <= bio.words <= 140):
        return None
    if last > first and last + 2 < len(rows):
        heading = rows[last - 1].block
        links = [rows[i].block for i in (last + 1, last + 2)]
        if (all(_same_area(rows, last, j) for j in (last + 1, last + 2))
                and heading.kind == "heading" and _name(heading.text) and not heading.link_ratio
                and _FIRST_PERSON.match(b.text) and len({link.text.lower() for link in links}) == 2
                and all(link.link_ratio == 1 and link.text.lower() in _SOCIAL for link in links)):
            return last - 1
    return None


def _team_start(rows: list[_Observed], first: int, last: int) -> int | None:
    for i in range(max(first, last - 26), last - 5):
        h = rows[i].block
        if h.kind != "heading" or h.link_ratio or not _TEAM.fullmatch(h.text):
            continue
        j = i + 1
        names = set()
        while j < last and (end := _card(rows, j, last)):
            names.add(rows[j].block.text)
            j = end
        if len(names) >= 2 and j > last:
            return i
    return None


def _declared_profile(rows: list[_Observed], first: int, last: int) -> int | None:
    """A closing author heading needs a matching name elsewhere on the page."""
    bio = rows[last]
    b = bio.block
    if (not _ordinary(bio, final_email=True) or not bio.dense or not 12 <= bio.words <= 120
            or b.kind != "paragraph" or b.link_ratio >= 0.25 or len(b.text) > 900):
        return None
    for i in (last - 1, last - 3):
        if i <= first:
            break
        h = rows[i].block
        if (h.kind != "heading" or h.link_ratio or len(h.text) > 48
                or h.text.casefold().rstrip(":") not in _BIO_TITLE):
            continue
        if i == last - 3:
            link, role = rows[i + 1].block, rows[i + 2].block
            if (link.kind == role.kind == "paragraph" and link.link_ratio == 1
                    and not role.link_ratio and _name(link.text) and rows[i + 2].words <= 6
                    and _ROLE.search(role.text) and b.text.startswith(link.text + " ")):
                return i
            continue
        name, sep, about = b.text.partition(" is ")
        if (not sep or not _name(name) or not _ROLE.search(about[:96])
                or not re.search(r"\b(?:at|for|with|of)\b", about[:96])):
            continue
        for j in range(max(0, first - 16), first):
            credit = rows[j].block
            if (credit.article and credit.article.hint in {"article_header", "article_metadata"}
                    and _same_area(rows, i, j) and credit.kind == "paragraph" and rows[j].words <= 16
                    and _BYLINE.sub("", credit.text.rsplit(" / ", 1)[-1], count=1) == name):
                return i
    return None


def _credit(rows: list[_Observed], first: int, last: int, name: str, *, outlet: bool = False) -> bool:
    """Confirm the same full name near the start, before continuous reporting."""
    if (len(name) > 90 or not _name(name) or word_count(name) > 4
            or any(part.lower() in {"and", "ve", "und", "et", "y"} for part in name.split())):
        return False
    titled = False
    for i in range(max(0, first - 16), first):
        b = rows[i].block
        m = b.article
        if (not m or not _same_area(rows, last, i) or b.notation or b.literal_spans or b.math_images
                or m.figure or m.widget or m.box or m.interactive or m.publication or rows[i].masks):
            continue
        if m.hint == "article_title":
            titled = True
            continue
        if b.kind != "paragraph" or m.hint not in {"", "article_header", "article_metadata"}:
            continue
        if not 2 <= rows[i].words <= 20 or len(b.text) > 190 or mask(b.text)[1]:
            continue
        line = _BYLINE.sub("", b.text, count=1).partition("|")[0].strip()
        # A name can share a line with the outlet. Match the length of linked text as well.
        if (outlet and m.hint == "article_metadata" and line.startswith(name + " ")
                and not re.match(r"(?:and|&|ve|und|et|y) ", line[len(name) + 1:], re.I)
                and round(len("".join(b.text.split())) * b.link_ratio) == len("".join(name.split()))):
            return True
        if line != name:
            continue
        if m.hint == "article_metadata" or (titled and (b.link_ratio == 1 or _BYLINE.match(b.text))):
            return True
    return False


_FOLLOW = re.compile(
    r"(?:^|[.!?] )Follow ([^\s@]{2,42}) on (\w+) (?:at )?@[\w.-]{2,50}[.!]?$", re.I,
)
_BEAT = re.compile(r"(.{3,89}?) (?:writes about|reports on|covers) \w")
_PITCH = re.compile(
    r"\b(?:if you have (?:a|an) (?:story|tip|idea)|send (?:her|him|them) "
    r"(?:your )?(?:tips|stories|ideas))\b.{0,80}\b(?:email|contact|reach) (?:her|him|them) "
    r"(?:at )?\[EMAIL\][.!](?: (?:And )?[Ss]ubscribe [^.!?]{1,82}[.!])?$", re.I,
)


def _writer_contact(rows: list[_Observed], first: int, last: int) -> bool:
    """An author's beat followed by a direct invitation to send news tips."""
    row = rows[last]
    b = row.block
    if (b.region not in {"article", "main"} or not row.dense or b.kind != "paragraph"
            or b.link_ratio >= 0.25 or not 15 <= row.words <= 100 or len(b.text) > 750
            or not _ordinary(row, matched_email=True) or not (beat := _BEAT.match(b.text))):
        return False
    text, contacts = mask(b.text)
    return bool(contacts + row.masks == 1 and text.count("[EMAIL]") == 1 and _PITCH.search(text)
                and not has_number_or_negation(text) and _credit(rows, first, last, beat[1], outlet=True))


def _writer_social(rows: list[_Observed], first: int, last: int) -> int | None:
    """Tie a final social account to the byline and an editorial biography."""
    b = rows[last].block
    if (b.link_ratio >= 0.25 or len(b.text) > 900 or not (follow := _FOLLOW.search(b.text))
            or follow[2].lower() not in _SOCIAL):
        return None
    index = last if follow.start() else last - 1
    row = rows[index]
    bio = row.block
    if (not _ordinary(row) or not row.dense or bio.kind != "paragraph" or bio.link_ratio >= 0.25
            or not 12 <= row.words <= 120 or len(bio.text) > 900 or mask(bio.text)[1]):
        return None
    name = re.match(r"(.{3,89}?) (?:is |hails from |writes |covers |reports )", bio.text)
    if (not name or not _credit(rows, first, last, name[1])
            or has_number_or_negation(bio.text[:follow.start()] if index == last else bio.text)):
        return None
    given = name[1].split()[0]
    if index < last and follow[1] == given and re.search(
        r"\b(?:writing|reports?|column|journalism|stories|publishe[ds])\b", bio.text, re.I,
    ):
        return index
    if index == last and follow[1] in {given, "him", "her", "them"}:
        if _ROLE.search(bio.text[:100]) or _PROFESSION.search(bio.text[:100]):
            return index
    return None


def _writer_card(rows: list[_Observed], first: int, last: int) -> int | None:
    """Corroborate a separate closing card against an independent opening credit."""
    bio = rows[last]
    b = bio.block
    if (b.region not in {"article", "main"} or not _ordinary(bio)
            or len(b.text) > 1000 or mask(b.text)[1]):
        return None
    if b.kind == "heading" and not b.link_ratio and bio.words <= 10 and last + 3 < len(rows):
        label = re.fullmatch(r"(?:recent|latest|more) (?:stories|articles|posts) by (.+?):?", b.text, re.I)
        if not label or not _credit(rows, first, last, label[1]) or not _linked_tail(rows, last):
            return None
        name = label[1]
        for j in range(last - 1, max(first, last - 5), -1):
            row = rows[j]
            field = row.block
            if (not _ordinary(row) or not _same_area(rows, j, last) or len(field.text) > 700
                    or mask(field.text)[1]):
                break
            if field.kind == "heading":
                title, _, role = field.text.partition(",")
                linked = round(len("".join(field.text.split())) * field.link_ratio)
                if (j < last - 1 and linked >= len("".join(name.split())) and title == "Author: " + name
                        and len(role) <= 48 and _ROLE.search(role)):
                    return j
                break
            if (not row.dense or field.link_ratio >= 0.25 or not 12 <= row.words <= 90
                    or not re.search(rf"\b{re.escape(name.split()[0])}\b", field.text)):
                break
        return None
    if b.kind == "paragraph" and (start := _writer_social(rows, first, last)) is not None:
        return start
    if b.kind != "paragraph" or not bio.dense or b.link_ratio >= 0.25 or not 12 <= bio.words <= 130:
        return None
    link = rows[last - 1].block
    if (link.kind == "paragraph" and link.link_ratio == 1 and _credit(rows, first, last, link.text)
            and b.text.startswith(link.text.split()[0] + " ") and _ROLE.search(b.text[:100])
            and b.text.partition(" ")[2].startswith(("is ", "ist ", "es ", "est ", "é "))
            and not has_number_or_negation(b.text)
            and not re.search(r"\b(?:nie|nicht|keine?|nunca|pas|jamais|não)\b", b.text, re.I)):
        return last - 1
    if first + 6 <= last:
        heading, given, family = (r.block for r in rows[last - 3:last])
        if (heading.kind == "heading" and not heading.link_ratio
                and heading.text.casefold().rstrip(":") in _BIO_TITLE
                and given.kind == family.kind == "paragraph" and not (given.link_ratio or family.link_ratio)
                and len(given.text) + len(family.text) <= 89
                and _credit(rows, first, last, given.text + " " + family.text)
                and re.search(rf"\b{re.escape(given.text)}\b", b.text[:120])
                and (_ROLE.search(b.text) or re.search(
                    r"\b(?:reported|covered|edited|written|journalism|reporting|yazdı|yazıyor)\b", b.text, re.I,
                ))):
            return last - 3
    return None


_PROFILE_CAVEAT = re.compile(
    r"\b(?:erratum|correction|clarification|corrected|revised|update[ds]?|amended|"
    r"conflicts? of interest|owns? shares|shareholder|disclosures?|disclaimer|paid for|sponsored|"
    r"düzeltme|güncelleme|rectification|corrección|korrektur)\b", re.I,
)


def _named_bio(rows: list[_Observed], first: int, last: int) -> int | None:
    """Use a repeated name and role or a final byline backed by a reading list."""
    r = rows[last]
    b = r.block
    if (not r.dense or b.kind != "paragraph" or b.link_ratio or not 18 <= r.words <= 95
            or len(b.text) > 720 or not _ordinary(r) or has_number_or_negation(b.text)
            or mask(b.text)[1] or _PROFILE_CAVEAT.search(b.text) or any(c in b.text for c in '"“”«»')
            or last < first + 4):
        return None
    name, sep, description = b.text.partition(" is ")
    if not sep or not _name(name) or not description.startswith(("a ", "an ", "the ")):
        return None
    field = rows[last - 1].block
    if (field.link_ratio or len(field.text) > 90 or mask(field.text)[1]
            or _PROFILE_CAVEAT.search(field.text) or has_number_or_negation(field.text)):
        return None
    if field.kind == "paragraph" and rows[last - 1].words <= 6:
        link = rows[last - 2].block
        if (link.kind == "paragraph" and link.link_ratio == 1 and link.text == name
                and (_ROLE.search(field.text) or _PROFESSION.search(field.text))
                and all(word.replace("-", "").isalpha() for word in field.text.split())
                and description.startswith(("a " + field.text + " ", "an " + field.text + " ",
                                            "the " + field.text + " "))
                and not rows[last - 3].block.text.endswith((":", "："))
                and _credit(rows, first, last, name)):
            return last - 2
    if (field.kind != "heading" or not _BYLINE.match(field.text)
            or _BYLINE.sub("", field.text, count=1) != name
            or not _ROLE.search(description.split(".", 1)[0][:56])
            or last + 3 >= len(rows) or rows[last - 2].block.text.endswith((":", "："))
            or any(not _same_area(rows, last, j) for j in range(last + 1, last + 4))):
        return None
    label = rows[last + 1].block
    if (label.kind != "heading" or label.link_ratio or not label.article or label.article.interactive
            or label.literal_spans or label.math_images or rows[last + 1].masks
            or label.text.casefold().rstrip(":") not in {
                "read more", "more articles", "daha fazla oku", "weitere artikel", "leer más"}):
        return None
    links = rows[last + 2:last + 4]
    if (all(r.block.kind == "list" and r.block.link_ratio == 1 and not r.masks for r in links)
            and links[0].block.text != links[1].block.text):
        return last - 1
    return None


def _profile_start(rows: list[_Observed], first: int, last: int) -> int | None:
    if (start := _declared_profile(rows, first, last)) is not None:
        return start
    if (start := _named_bio(rows, first, last)) is not None:
        return start
    if (start := _signed(rows, first, last)) is not None:
        return start
    if (start := _writer_card(rows, first, last)) is not None:
        return start
    if (team := _team_start(rows, first, last)) is not None:
        return team
    if (start := _personal_profile(rows, first, last)) is not None:
        return start
    for i in range(max(first, last - 3), last - 1):
        if _card(rows, i, last) > last:
            return i
    return None


_BIO_TITLE = {"about the author", "about the authors", "about the writer", "yazar hakkında",
              "sobre el autor", "sobre o autor", "über den autor", "à propos de l’auteur"}
_PHOTO_TITLE = {"photo credits", "photography credits", "image credits", "fotoğraf kaynakları",
                "créditos fotográficos", "crédits photo", "bildnachweise"}
_DIRECTORY = re.compile(
    r"(?:^|\s)(?:sources|references|bibliography|links|resources|guides|related (?:stories|articles)|"
    r"kaynak(?:lar|ça)|bağlantılar|rehberler|ilgili yazılar|fuentes|referencias|referências|"
    r"enlaces|liens|références|quellen|weitere artikel)$",
)
# Product and thread suggestions. Their entries may show a price or a reply count
# beside the link, so most rather than nearly all of each entry is linked.
_SUGGESTIONS = re.compile(
    r"(?:similar (?:threads|topics|discussions)|related (?:threads|products|items)|"
    r"customers (?:also|who bought this(?: item)? also) (?:bought|viewed)|frequently bought together|"
    r"benzer (?:konular|başlıklar|ürünler|tarifler)|ilgili ürünler|bunu alanlar bunları da aldı|"
    r"you (?:may|might) also like|more recipes|bunları da beğenebilirsiniz|diğer tarifler)$"
)
_LISTEN = re.compile(
    r"^(?:how to (?:listen|subscribe|watch)|listen to|watch on|subscribe to|"
    r"nasıl dinlenir|cómo escuchar|comment écouter)\b", re.I,
)
_POPULAR = re.compile(
    r"^(?:popular (?:on|at)|more (?:from|on)|trending (?:on|at)|most popular|"
    r"en çok okunanlar|lo más leído|mais lidas|les plus lus)\b", re.I,
)


def _linked_tail(rows: list[_Observed], i: int, *, headlines: bool = False, linked: float = 0.9) -> bool:
    """Check distinct directory entries or a row of linked article headlines."""
    kind = "heading" if headlines else "list"
    j = i + 1
    if (rows[j].block.kind == "paragraph" and _ordinary(rows[j]) and _same_area(rows, i, j)
            and not rows[j].block.link_ratio and rows[j].words <= 3 and "no_terminal" in rows[j].flags):
        j += 1
    if j + 2 >= len(rows):
        return False
    titles = set()
    for k in range(j, len(rows)):
        row = rows[k]
        b = row.block
        m = b.article
        if not _same_area(rows, i, k):
            break
        if b.kind != kind:
            # The link run can detach real continuation text from the span.
            if row.dense or b.kind in {"quote", "code", "table"}:
                return False
            break
        if (not m or m.publication or m.figure or m.interactive or b.notation or b.math_images
                or b.literal_spans or b.link_ratio < linked or row.masks or row.words > 40):
            return False
        if headlines and (row.words < 3 or len(b.text) > 240 or m.box or m.widget
                          or m.hint not in {"", "article_title"} or b.link_ratio != 1 or mask(b.text)[1]):
            return False
        if len(titles) < 3:
            titles.add(b.text.casefold() if headlines else b.text)
    return len(titles) >= 3


def _heading_target(rows: list[_Observed], i: int) -> bool:
    b = rows[i].block
    title = b.text.replace("İ", "i").casefold().rstrip(" :：")
    j = i + 1
    following = rows[j].block
    if title in _BIO_TITLE and following.region == "footer":
        return bool(_name(following.text) and j + 1 < len(rows) and following.article and b.article
                    and (b.article.scope, b.article.main) == (following.article.scope, following.article.main)
                    and _same_area(rows, j, j + 1))
    if not _same_area(rows, i, j):
        return False
    if (title in _BIO_TITLE and j + 1 < len(rows) and following.link_ratio == 1
            and following.article and following.article.hint == "article_metadata" and _name(following.text)):
        bio = rows[j + 1].block
        return bool(bio.article and bio.article.hint in {"article_metadata", "article_bio"}
                    and _same_area(rows, i, j + 1) and bio.kind == "paragraph" and rows[j + 1].dense
                    and bio.text.startswith(following.text + " ") and not bio.literal_spans)
    if re.fullmatch(r"_{3,12}", b.text) and j + 1 < len(rows):
        return (rows[j + 1].block.kind == "heading" and rows[j + 1].block.text == b.text
                and _same_area(rows, i, j + 1) and _ordinary(rows[j]) and _ordinary(rows[j + 1])
                and following.kind == "paragraph" and not following.link_ratio and 4 <= rows[j].words <= 14
                and bool(re.fullmatch(r"[\w’'.-]+(?: [\w’'.-]+){0,3} reported from [^.!?]{2,72}\.", following.text)))
    if title in _PHOTO_TITLE:
        return j + 1 < len(rows) and all(
            _same_area(rows, i, k) and _ordinary(rows[k]) and rows[k].block.kind == "paragraph"
            and 0 < rows[k].block.text.find(":") < 40 and 2 <= rows[k].words <= 12
            for k in (j, j + 1)
        )
    if following.kind == "heading" and story_label(title) and _linked_tail(rows, i, headlines=True):
        return True
    if _DIRECTORY.search(title) and _linked_tail(rows, i):
        return True
    if _SUGGESTIONS.fullmatch(title) and _linked_tail(rows, i, linked=0.6):
        return True
    if following.kind != "paragraph" or following.link_ratio < 0.52:
        return False
    if _LISTEN.match(title):
        return len(re.findall(r"\bhttps?://", following.text, re.I)) >= 2
    if _POPULAR.match(title):
        return "interface" in rows[j].flags or (
            j + 1 < len(rows) and _same_area(rows, i, j + 1) and rows[j + 1].block.link_ratio >= 0.8
        )
    return bool(re.match(r"(?:explore|browse|discover) (?:our|other|more)\b", title)
                and following.link_ratio == 1 and rows[j].words <= 6
                and j + 1 < len(rows) and _same_area(rows, i, j + 1)
                and rows[j + 1].block.article and rows[j + 1].block.article.hint == "related_links")


def closing_heading(rows: list[_Observed], decisions: list[Decision],
                    span: tuple[int, int]) -> int | None:
    """Review a last heading only when the material it labels was excluded."""
    last = next((i for i in reversed(range(len(rows))) if decisions[i].kept_text), None)
    if (last is not None and last > 0 and rows[last].block.kind == "paragraph"
            and re.fullmatch(r"_{3,12}", rows[last - 1].block.text)):
        # A retained reporting credit can sit between the two rules.
        # Check the separator itself, leaving the credit's decision intact.
        last -= 1
    if last is None or last + 1 == len(rows) or not span[0] < last <= span[1]:
        return None
    row = rows[last]
    b = row.block
    m = b.article
    if (not m or not (m.scope or m.main) or b.region not in {"article", "main"}
            or b.kind != "heading" or b.link_ratio or not _ordinary(row)
            or decisions[last].reasons != ("structured",)
            or not 1 <= row.words <= 12 or len(b.text) > 100 or has_number_or_negation(b.text)
            or re.search(r"\b(?:değil|yok|asla|nunca|não|sans|pas|nicht|keine?)\b", b.text, re.I)
            or b.text.endswith(("?", "？", "؟", "!", "！")) or mask(b.text)[1]
            or not _heading_target(rows, last)):
        return None
    anchors = set()
    for i in range(last - 1, span[0] - 1, -1):
        if (_same_area(rows, i, last) and rows[i].dense and rows[i].block.kind == "paragraph"
                and not rows[i].flags and decisions[i].action == "keep"):
            anchors.add(rows[i].block.text)
            if len(anchors) >= 2:
                return last
    return None


def closing_gallery(rows: list[_Observed], decisions: list[Decision], span: tuple[int, int]) -> range:
    """A trailing gallery teaser can have its own heading, description, credit and source link."""
    last = span[1]
    if last < span[0] + 3 or last + 3 >= len(rows):
        return range(0)
    label, story, credit, source, tags = [r.block for r in rows[last - 1:last + 4]]
    if (label.region != "article" or label.kind != "heading" or label.link_ratio
            or story.kind != "paragraph" or not rows[last].dense or story.link_ratio
            or decisions[last - 1].reasons != ("structured",) or decisions[last].reasons != ("prose",)
            or not 4 <= rows[last - 1].words <= 32 or not 10 <= rows[last].words <= 70
            or not re.match(r"(?:gallery credits?|galeri kredisi|créditos de la galería)\s*:\s+\w", credit.text, re.I)
            or credit.link_ratio or rows[last + 1].words > 12
            or source.link_ratio < 0.65 or tags.link_ratio < 0.4
            or not re.match(r"(?:source|kaynak|fuente)\s*:", source.text, re.I)
            or not re.match(r"(?:filed under|tags|categories|etiketler|categorías)\s*:", tags.text, re.I)):
        return range(0)
    if (any(not _same_area(rows, last, k) or not _ordinary(rows[k]) for k in range(last - 1, last + 4))
            or any(d.kept_text for d in decisions[last + 1:])):
        return range(0)
    prose = {rows[k].block.text for k in range(max(span[0], last - 14), last - 1)
             if _same_area(rows, last, k) and decisions[k].reasons == ("prose",)
             and rows[k].dense and not rows[k].flags}
    return range(last - 1, last + 1) if len(prose) >= 2 else range(0)


_PROFILE_LINK = re.compile(
    r"(?:(?:see|read|view) (?:full )?(?:bio|biography|profile)|"
    r"(?:tam )?profili (?:gör|görüntüle)|ver perfil completo|voir le profil)[.→]?", re.I,
)
_READ_TIME = re.compile(r"[1-9]\d? (?:min(?:ute)?s? read|dakika okuma|min de lectura)", re.I)


_PHOTO_MARKER = re.compile(r"(?:by|photo(?: by)?[:：]?|fotoğraf[:：]|görsel[:：])", re.I)
_SIGNED_ROLE = re.compile(
    r"(?:(?:contributing|opinion|guest|senior|staff|associate|news|science|features|freelance) ){0,3}"
    r"(?:writer|reporter|editor|columnist|correspondent|contributor)|"
    r"(?:(?:konuk|köşe|haber|bilim|katkıda bulunan|serbest) )?(?:yazar[ıi]?|editör[üu]?|muhabir[iı]?)", re.I,
)
_BIO_COPULA = re.compile(r"is (?:a|an|the) ([\w'’-]+(?: [\w'’-]+){1,16})\.", re.I)
_REPORTED = re.compile(
    r"\b(?:who|which|whose|that|because|but|despite|after|since|before|during|found|says?|reports?|"
    r"evidence|results?|findings?|believes?|said|shows?|according|belirten|söyleyen|açıklayan|bildiren|"
    r"göre|bulgular\w*|sonuçlar\w*|ancak|rağmen)\b", re.I,
)
_TR_POSITION = re.compile(r"(?:öğretim üyesi|profesör[üu]|araştırmacı(?:sı)?|mühendis[iı]|yazar[ıi]|gazeteci)(?:d[ıiuü]r)?\.$", re.I)


def image_signature(chunks: list[str], spans: list[tuple[int, int]], alt: str) -> bool:
    """An exact visible copy of an image description with just a signed credit added."""
    if (not 60 <= len(alt) <= 240 or not alt.endswith(".") or len(spans) != 1
            or not 3 <= len(chunks) <= 24 or sum(map(len, chunks)) > 400):
        return False
    a, b = spans[0]
    if b != len(chunks) or not 0 < a < b:
        return False
    before = " ".join("".join(chunks[:a]).split())
    name = " ".join("".join(chunks[a:b]).split())
    return bool(before.startswith(alt + " ") and _PHOTO_MARKER.fullmatch(before[len(alt) + 1:])
                and _name(name) and not has_number_or_negation(before)
                and not re.search(r'[?!"“”«»]', alt))


def signed_writer(chunks: list[str], spans: list[tuple[int, int]]) -> bool:
    if len(spans) != 1 or len(chunks) > 16 or sum(map(len, chunks)) > 240:
        return False
    a, b = spans[0]
    prefix, name, tail = "".join(chunks[:a]), "".join(chunks[a:b]).strip(), "".join(chunks[b:]).strip()
    return bool(_BYLINE.fullmatch(prefix.strip() + " ") and _name(name) and tail.startswith(", ")
                and _SIGNED_ROLE.fullmatch(tail[2:]))


def photo_profile(rows: list[_Observed], span: tuple[int, int], blocked: set[int]) -> dict[int, str]:
    """Require independent photographer and writer signatures, then a one-line professional role."""
    first, end = span
    if first + 5 > end or first + 5 >= len(rows):
        return {}
    title, photo, writer, bio = (r.block for r in rows[first:first + 4])
    if (title.kind != "heading" or title.link_ratio or not title.article or title.article.hint != "article_title"
            or not photo.article or photo.article.small_print != "opening_photo"
            or not writer.article or writer.article.small_print != "linked_writer"
            or not bio.article or bio.article.small_print or bio.link_ratio or not 6 <= rows[first + 3].words <= 22):
        return {}
    for i in range(first + 1, first + 6):
        b = rows[i].block
        if (i in blocked or not _same_area(rows, first, i) or not _ordinary(rows[i])
                or b.kind != "paragraph" or b.article.page_form
                or (i <= first + 3 and (has_number_or_negation(b.text) or mask(b.text)[1]))):
            return {}
        if i >= first + 4 and (not rows[i].dense or rows[i].flags or len(b.text) < 80
                               or b.link_ratio >= 0.35 or b.text == rows[i - 1].block.text):
            return {}
    name = _BYLINE.sub("", writer.text, count=1).partition(",")[0].strip()
    if (not _name(name) or photo.text.endswith(" " + name) or not bio.text.startswith(name + " ")
            or bio.text.count(".") != 1 or len(bio.text) > 200):
        return {}
    role = bio.text[len(name) + 1:]
    if _REPORTED.search(role):
        return {}
    if not ((_BIO_COPULA.fullmatch(role) and re.search(r"\b(?:at|for|of|in|with)\b", role, re.I)
             and (_PROFESSION.search(role) or _ROLE.search(role)))
            or (re.fullmatch(r"[\w'’-]+(?: [\w'’-]+){1,16}\.", role) and _TR_POSITION.search(role))):
        return {}
    return {first + 1: "article_caption", first + 2: "article_metadata", first + 3: "article_bio"}


def opening_profile(rows: list[_Observed], decisions: list[Decision],
                    span: tuple[int, int]) -> dict[int, str]:
    """Keep the summary above a writer card. Require a repeated name and a full bio link."""
    start, end = span
    for i in range(start + 2, min(start + 16, end - 4)):
        link, author, stamp, timer = [r.block for r in rows[i:i + 4]]
        if (link.link_ratio != 1 or link.kind != "paragraph" or not _PROFILE_LINK.fullmatch(link.text)
                or author.kind != "paragraph" or not _name(author.text) or author.link_ratio
                or stamp.kind != "paragraph" or stamp.link_ratio or not 3 <= rows[i + 2].words <= 12
                or not re.search(r"\b(?:19|20)\d\d\b", stamp.text)
                or not re.search(r"\b(?:0?[1-9]|[12]\d|3[01])\b", stamp.text)
                or timer.kind != "paragraph" or timer.link_ratio or not _READ_TIME.fullmatch(timer.text)):
            continue
        a = next((j for j in range(i - 2, max(start - 1, i - 8), -1)
                  if rows[j].block.text.startswith(author.text + " ")), None)
        if a is None or a < 1:
            continue
        card, bio = rows[a].block, rows[a + 1].block
        if (card.kind != "paragraph" or card.link_ratio or rows[a].words > 10
                or not _ROLE.search(card.text[len(author.text):]) or not 12 <= rows[a + 1].words <= 90
                or bio.kind != "paragraph" or not bio.text.startswith(author.text.split()[0] + " ")
                or not _ROLE.search(bio.text[:120]) or bio.link_ratio >= 0.25):
            continue
        if i > a + 2 and not re.match(r"(?:expertise|credentials|specialties|uzmanlık)\b",
                                     rows[a + 2].block.text, re.I):
            continue
        if any(rows[k].words > 32 or rows[k].block.link_ratio for k in range(a + 2, i)):
            continue
        if not any(rows[k].block.article and rows[k].block.article.hint == "article_title"
                   and _same_area(rows, i, k) for k in range(max(0, a - 5), a)):
            continue
        if any(not _same_area(rows, i, k) or not _profile_detail(rows[k])
               or (k != i and decisions[k].action != "keep") for k in range(a, i + 4)):
            continue
        anchors = {rows[k].block.text for k in range(i + 4, min(end + 1, i + 14))
                   if _same_area(rows, k, i) and rows[k].dense and not rows[k].flags
                   and decisions[k].reasons == ("prose",) and decisions[k].action == "keep"}
        if len(anchors) >= 2:
            return {j: "article_bio" if j < i else "article_metadata" for j in range(a, i + 4) if j != i}
    return {}


def _profile_detail(row: _Observed) -> bool:
    b, m = row.block, row.block.article
    return bool(m and b.region in {"article", "main"} and b.kind in {"paragraph", "list"}
                and not (m.hint or m.widget or m.figure or m.publication or m.interactive or m.box
                         or b.literal_spans or b.math_images or b.notation or row.masks)
                and len(b.text) <= 620 and not mask(b.text)[1])


_CARD_CLASS = re.compile(
    r"(?:^|[-\s])(?:author|writer|contributor|journalist)-(?:card|box|details)(?=\s|$|-)", re.I,
)
_CARD_LEAD = re.compile(
    r"(?:commentary by|written by|opinion by|analysis by|by|yazan|yazar|yazı|por|par|von)[:：]?", re.I,
)
_SPECIALTY = re.compile(
    r"(?:speciali[sz]es in|covers|writes about|reports on|is an?|se especializa en|écrit sur)\b", re.I,
)
_FIRST_PUBLISHED = re.compile(
    r"this (?:story|article) was originally published ([a-z]{3,12}) ([0-9]{1,2}), ((?:19|20)[0-9]{2})"
    r"(?:, (?:0?[1-9]|1[0-2]):[0-5][0-9] [ap]m)?[.]?", re.I,
)


def _publication_stamp(text: str) -> bool:
    stamp = _FIRST_PUBLISHED.fullmatch(text)
    return bool(stamp and calendar_day(stamp[1], int(stamp[2]), int(stamp[3])))


def _contribution(text: str) -> bool:
    role = _ROLE.search(text)
    if not role or has_number_or_negation(text):
        return False
    credit, sep, label = text.partition(" contributed to this ")
    return bool(sep and label in {"story.", "article."} and _name(credit[role.end():].strip())
                and all(word.istitle() for word in text[:role.start()].split()))


def author_container(classes: str) -> bool:
    return len(classes) <= 512 and bool(_CARD_CLASS.search(classes.replace("_", "-")))


def _writer_layout(group: list[Block]) -> str:
    """Verify the whole card before marking anything in a potentially ordinary div."""
    first, last = group[0], group[-1]
    owner = first.article
    if (not owner or not (owner.main or owner.scope) or first.region not in {"main", "article"}
            or last.kind != "paragraph" or last.link_ratio >= 0.2 or not 40 <= len(last.text) <= 1200
            or not last.text.endswith((".", "!", "?", "。"))):
        return ""
    for i, b in enumerate(group):
        m = b.article
        if (not m or (m.scope, m.main) != (owner.scope, owner.main) or b.region != first.region
                or b.kind not in {"heading", "paragraph"} or b.literal_spans or b.notation or b.math_images
                or m.interactive or m.paper or m.publication or m.widget or m.box or m.page_form
                or (m.figure and (i or m.hint != "article_caption"))
                or m.hint not in {"", "article_metadata", "article_caption", "article_bio"}
                or (b is not last and len(b.text) > 144) or mask(b.text)[1]):
            return ""

    if len(group) == 2 and not first.link_ratio and not owner.hint and _name(first.text):
        name = first.text.split()[0]
        if (_ROLE.search(last.text) and any(
                last.text.startswith(who + " ") and _SPECIALTY.match(last.text[len(who) + 1:])
                for who in (name, first.text))):
            return "named"
    if len(group) == 3:
        link = group[1]
        if (owner.hint == "article_metadata" and first.link_ratio == 1 and _name(first.text)
                and link.link_ratio == 1 and link.kind == "paragraph" and len(link.text) <= 32
                and re.fullmatch(r"[+()0-9 .-]+", link.text)
                and 7 <= sum(c.isdigit() for c in link.text) <= 15
                and last.text.startswith(first.text + " ")
                and _SPECIALTY.match(last.text[len(first.text) + 1:])):
            return "linked"
    if len(group) == 4:
        name, role = group[1:3]
        person = name.text.split(",", 1)[0]
        if (first.link_ratio or not _name(person) or role.link_ratio or role.kind != "paragraph"
                or not 1 <= word_count(role.text) <= 12
                or not (_ROLE.search(role.text) or _PROFESSION.search(role.text))):
            return ""
        if (owner.hint == "article_caption" and _CARD_LEAD.fullmatch(first.text)
                and name.link_ratio == 1 and last.text.startswith(person.split()[-1] + " ")
                and _SPECIALTY.match(last.text.split(" ", 1)[1])):
            return "opening"
        if (first.kind == "heading" and first.text.casefold().rstrip(":") in _BIO_TITLE | {
                "insights from", "contributor", "author", "yazar",
        } and not name.link_ratio and last.article
                and last.article.hint in {"article_bio", "article_metadata"}
                and re.search(rf"\b{re.escape(person.split()[0])}\b", last.text)):
            return "role"
    return ""


def mark_writer(blocks: list[Block], start: int) -> None:
    if not 2 <= len(blocks) - start <= 4:
        return
    first = blocks[start]
    if first.article and (kind := _writer_layout(blocks[start:])):
        box = ("writer_" + kind, len(blocks) - start)
        blocks[start] = replace(first, article=replace(first.article, box=box))


def writer_cards(rows: list[_Observed], ds: list[Decision], span: tuple[int, int],
                 boxes: list[int]) -> dict[int, str]:
    """Require a confirmed edge and three distinct paragraphs outside the marked card."""
    first, last = span
    cards = []
    for start in boxes:
        mark = rows[start].block.article
        if mark and mark.box and mark.box[0].startswith("writer_"):
            cards.append((start, mark.box[0], start + mark.box[1]))
    if not cards or len(cards) > 2:
        return {}
    end = next((i for i in range(len(ds) - 1, -1, -1) if ds[i].kept_text), -1)
    result = {}
    for start, kind, stop in cards:
        if (not start < stop <= len(rows) or any(ds[i].masks or ds[i].review_spans
                                                 for i in range(start, stop))):
            continue
        link = kind == "writer_linked"
        if kind == "writer_opening":
            if (first != stop - 1 or first < 4 or not any(
                    rows[i].block.article and rows[i].block.article.hint == "article_title"
                    and _same_area(rows, start, i) for i in range(max(0, start - 5), start))):
                continue
            body = range(stop, min(last + 1, stop + 16))
            anchor = start
        else:
            # The final bio may already be outside the selected article.
            # Its independent publication stamp can still be the last line.
            earliest = start - 1 if link else start
            if not earliest <= end < stop or start < first + 3:
                continue
            body = range(first, start)
            anchor = first if link else start
        anchors = set()
        for j in body:
            if (_same_area(rows, j, anchor) and rows[j].dense and not rows[j].flags and not ds[j].masks
                    and ds[j].action == "keep" and ds[j].reasons == ("prose",)
                    and len(rows[j].block.text) <= 8192 and not mask(rows[j].block.text)[1]):
                anchors.add(rows[j].block.text)
                if len(anchors) == 3:
                    break
        if len(anchors) < 3:
            continue
        if link:
            # A related writer in a separate article is ambiguous without an
            # independent byline in the selected story and a publication stamp.
            stamp = rows[start - 1].block
            name = rows[start].block.text
            if (not _same_area(rows, start - 1, first) or _same_area(rows, first, start)
                    or stamp.kind != "paragraph" or stamp.link_ratio or not _ordinary(rows[start - 1])
                    or not _publication_stamp(stamp.text)
                    or not any(_same_area(rows, first, j) and rows[j].block.article
                               and rows[j].block.article.hint == "article_metadata"
                               and _BYLINE.sub("", rows[j].block.text, count=1) == name
                               for j in range(max(0, first - 12), first))):
                continue
            if ds[start - 1].action == "keep":
                result[start - 1] = "article_metadata"
            credit = rows[start - 2]
            if (_same_area(rows, first, start - 2) and _ordinary(credit) and credit.block.kind == "paragraph"
                    and ds[start - 2].action == "keep" and not credit.block.link_ratio
                    and 6 <= credit.words <= 18 and _contribution(credit.block.text)):
                result[start - 2] = "article_credits"
        for j in range(start, stop):
            if ds[j].action == "keep":
                result[j] = "article_bio"
    return result


_FULL_BIO = re.compile(r"(?:read )?full bio(?:graphy)?|tüm biyografi", re.I)
_ALL_POSTS = re.compile(r"(?:view |see )?all (?:articles|posts) by (.{3,90})", re.I)
_EXPERIENCE = re.compile(r"\b\d{1,2}\+? years?(?: of experience)?\b", re.I)
_PROFILE_VALUE = re.compile(r"[+\-−$£€]?\d+(?:[.,]\d+)?[+%]?(?: ?[^\W\d_]+)?")
_CAREER = re.compile(
    r"\b(?:careers?|experience|expert(?:ise)?|worked|served|speciali[sz]es|previously|"
    r"degree|kariyer\w*|deneyim\w*|uzman\w*)\b", re.I,
)


def _profile_prose(row: _Observed, *, repeated: bool = False) -> bool:
    b = row.block
    if (b.kind != "paragraph" or not row.dense or not 15 <= row.words <= 120
            or b.link_ratio >= 0.25 or len(b.text) > 800 or row.masks or mask(b.text)[1]
            or b.notation or b.literal_spans or b.math_images or row.flags or "\ufffd" in b.text
            or _PROFILE_CAVEAT.search(b.text) or any(c in b.text for c in '"“”«»')
            or re.search(r"\b(?:said|says|argues|reported|found that|according to|explains|"
                         r"uyardı|belirtti|dedi|açıkladı)\b", b.text, re.I)):
        return False
    prose = re.sub(r"\d", " ", b.text) if repeated else _EXPERIENCE.sub(" ", b.text)
    # "Not only ... but also ..." adds a second credential. Preserve
    # every other negation, including ones inside the two clauses.
    prose = re.sub(r"\bnot only (?=[^.!?;]{1,160}\bbut (?:has |have |had |is |was |were )?also\b)",
                   "", prose, flags=re.I)
    return not has_number_or_negation(prose) and bool(_CAREER.search(b.text))


def _repeated_bio(rows: list[_Observed], ds: list[Decision], first: int, last: int) -> bool:
    """A pair of full-bio links and the same signed biography bracket a story."""
    link, closing = rows[last - 1].block, rows[last].block
    if (not closing.article or not _ordinary(rows[last - 1]) or not _same_area(rows, last - 1, last)
            or link.link_ratio != 1
            or link.kind != "paragraph" or not _FULL_BIO.fullmatch(link.text)
            or ds[last - 1].kept_text or not _BYLINE.match(closing.text)
            or not _ordinary(rows[last]) or closing.link_ratio or not _profile_prose(rows[last], repeated=True)):
        return False
    # A credit may be directly outside the article. Require the same title
    # group, writer, role in the text and numeric details on both copies.
    for i in range(max(3, first - 2), min(last - 3, first + 5)):
        bio = rows[i].block
        if not bio.article or bio.article.hint != "article_metadata" or bio.link_ratio:
            continue
        title, credit, earlier = (rows[j].block for j in range(i - 3, i))
        if (not title.article or title.article.hint != "article_title" or title.kind != "heading"
                or title.link_ratio or earlier.text != link.text or earlier.link_ratio != 1
                or not _profile_prose(rows[i], repeated=True) or credit.link_ratio or len(credit.text) > 160
                or not _BYLINE.match(credit.text) or len(title.text) > 360):
            continue
        for j in range(i - 3, i + 1):
            b = rows[j].block
            m = b.article
            if (not m or not _same_area(rows, j, i) or b.region not in {"main", "article", "body"}
                    or (j != i - 3 and (m.hint != "article_metadata" or b.kind != "paragraph"))
                    or (m.scope and m.scope != closing.article.scope)
                    or (m.main and m.main != closing.article.main) or ds[j].kept_text
                    or m.widget or m.box or m.publication or m.figure or m.interactive or rows[j].masks
                    or b.notation or b.math_images or b.literal_spans or mask(b.text)[1]):
                return False
        writer = _BYLINE.sub("", credit.text, count=1)
        name = re.split(r" (?:updated|published|posted)\b| [|•–—] ", writer, maxsplit=1, flags=re.I)[0]
        if (not _name(name) or name.casefold() in title.text.casefold() or not bio.text.startswith(name + " ")
                or not _BYLINE.sub("", closing.text, count=1).startswith(f"{name} {name} ")
                or _PROFILE_VALUE.findall(bio.text) != _PROFILE_VALUE.findall(closing.text)):
            return False
        phrases = set(word_sequences(bio.text))
        common = phrases.intersection(word_sequences(closing.text))
        return len(common) >= 6 and len(common) * 3 >= len(phrases)
    return False


def _archive_profile(rows: list[_Observed], ds: list[Decision], first: int, last: int) -> int | None:
    """Check a duplicated byline and two writer paragraphs against an archive link."""
    start = last - 3
    if start < first + 3 or last + 1 >= len(rows):
        return None
    link = rows[last + 1].block
    if (link.kind != "paragraph" or link.link_ratio != 1 or not _ordinary(rows[last + 1])
            or ds[last + 1].kept_text or not _same_area(rows, last, last + 1)):
        return None
    site = _ALL_POSTS.fullmatch(link.text)
    if not site or not _name(site[1]):
        return None
    name = site[1]
    title, repeat, lead, follow = (rows[i].block for i in range(start, last + 1))
    role = title.text.removeprefix(name + " ")
    if (title.kind != "heading" or title.link_ratio or repeat.kind != "heading" or role == title.text
            or title.text != repeat.text or not _ROLE.fullmatch(role) or ds[start].action != "keep"
            or ds[start + 1].reasons != ("block_copy",)
            or round(repeat.link_ratio * len("".join(title.text.split()))) != len("".join(name.split()))
            or not lead.article or not follow.article or not lead.article.paragraph_parent
            or lead.article.paragraph_parent != follow.article.paragraph_parent
            or not lead.text.startswith((name + " is ", name.split()[0] + " is "))
            or not _ROLE.search(follow.text) or follow.link_ratio):
        return None
    for i in (last - 1, last):
        if not _profile_prose(rows[i]) or ds[i].action != "keep" or ds[i].reasons != ("prose",):
            return None
    for i in range(max(1, first - 16), min(first + 1, start)):
        byline = rows[i].block
        head = rows[i - 1].block
        if (byline.kind == "paragraph" and byline.link_ratio == 1 and byline.text == title.text
                and not ds[i].kept_text and _ordinary(rows[i]) and _same_area(rows, i, last)
                and head.kind == "heading" and head.article and head.article.hint == "article_title"
                and not head.link_ratio and name.casefold() not in head.text.casefold()
                and _same_area(rows, i - 1, last)):
            return start
    return None


_DISCUSSION = re.compile(
    r"(?:[1-9][\d., ]{0,10} (?:thoughts|comments|responses) (?:on|to) .{4,180}|"
    r".{4,180} için [1-9][\d., ]{0,10} yorum|[1-9][\d., ]{0,10} yorum)", re.I,
)
_PAGING = re.compile(
    r"(?:newer comments|older comments|previous comments|next comments|"
    r"önceki yorumlar|sonraki yorumlar|yeni yorumlar|eski yorumlar)", re.I,
)
_CONTACT_NAME = re.compile(
    r"(?:you can (?:e-?mail|reach) (.{3,90}?) at \[EMAIL\]|"
    r"(.{3,90}?) (?:ile|için) \[EMAIL\] (?:üzerinden|adresinden))", re.I,
)
_BOARD = re.compile(r"^.{0,72}\b(?:editorial board|yayın kurulu|editörler kurulu)\b", re.I)
_BOARD_MAIL = re.compile(
    r"\b(?:to contact us,? (?:e-?mail|write)(?: us)?(?: at)?|"
    r"bize ulaşmak için|iletişim(?: için)?)\s*:? \[EMAIL\][.!]?$", re.I,
)


def _signoff(rows: list[_Observed], ds: list[Decision], first: int, last: int) -> dict[int, str]:
    """Confirm a team mailbox, an author contact next to a credit or an author card before comments."""
    if last < first + 3 or ds[last].action != "keep":
        return {}
    b = rows[last].block
    m = b.article
    if (not m or b.region not in {"article", "main"} or not (m.scope or m.main)
            or not _ordinary(rows[last], matched_email=True) or len(b.text) > 540 or b.link_ratio >= 0.52):
        return {}
    found = {}
    if b.kind == "heading" and not b.link_ratio and _DISCUSSION.fullmatch(b.text):
        if last + 1 >= len(rows):
            return {}
        nav = rows[last + 1].block
        if (nav.region != "nav" or not nav.article or nav.article.scope != m.scope
                or not _PAGING.fullmatch(nav.text.strip("←→‹›«» "))):
            return {}
        # A navigation strip can also split a continuing article. Check
        # the first non-navigation block even if its prose was detached.
        after = last + 2
        while after < len(rows) and rows[after].block.region == "nav":
            after += 1
        if (after < len(rows) and _same_area(rows, after, last)
                and rows[after].block.kind == "paragraph" and _ordinary(rows[after])):
            return {}
        found[last] = "article_comments"
        byline, bio = rows[last - 2:last]
        title, profile = byline.block, bio.block
        name, sep, role = title.text.partition(", ")
        if (title.kind == profile.kind == "paragraph" and sep and _name(name) and len(role) <= 80
                and (_ROLE.search(role) or _PROFESSION.search(role) or re.search(r"\b(?:founder|kurucu\w*)\b", role, re.I))
                and not title.link_ratio and profile.link_ratio < 0.25 and 16 <= bio.words <= 110
                and profile.text.startswith(name + " ") and len(profile.text) <= 720
                and re.match(r"(?:is (?:a|an|the) |has worked |.{1,55}\b(?:yazar|editör|kurucu)\w*\b)",
                             profile.text[len(name) + 1:], re.I)
                and title.article and profile.article and profile.article.paragraph_parent
                and title.article.comparison == (profile.article.paragraph_parent, 0)
                and all(_same_area(rows, i, last) and _ordinary(rows[i]) and ds[i].action == "keep"
                        and not mask(rows[i].block.text)[1] for i in (last - 2, last - 1))):
            found.update({last - 2: "article_bio", last - 1: "article_bio"})
    elif b.kind == "paragraph":
        index = last
        if b.text.startswith(("©", "Copyright ")) and len(b.text) <= 180:
            index -= 1
        row = rows[index]
        p = row.block
        if (ds[index].action != "keep" or not _same_area(rows, index, last) or not row.dense
                or p.kind != "paragraph" or not 0 < p.link_ratio < 0.52 or not 60 <= len(p.text) <= 540
                or not _ordinary(row, matched_email=True)):
            return {}
        text, count = mask(p.text)
        if count + row.masks != 1 or text.count("[EMAIL]") != 1 or re.search(r'["“”«»]', text):
            return {}
        if index < last:
            person = _CONTACT_NAME.match(text)
            if not person or not p.article or not m.paragraph_parent or m.paragraph_parent != p.article.paragraph_parent:
                return {}
            name = person[1] or person[2]
            if (_name(name) and re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", b.text)
                    and re.search(r"\b(?:follow|send a letter|takip|mektup)\b", text, re.I)):
                found[index] = "article_contact"
        elif (_BOARD.match(text) and _BOARD_MAIL.search(text) and len(_ROLE.findall(text)) >= 2
              and not has_number_or_negation(text)):
            found[last] = "article_contact"
    if found:
        start = min(found)
        support = {rows[i].block.text for i in range(max(first, start - 64), start)
                   if _same_area(rows, i, last) and ds[i].reasons == ("prose",)
                   and ds[i].action == "keep" and rows[i].dense and not rows[i].flags}
        if len(support) >= 3 and not any(d.kept_text for d in ds[last + 1:]):
            return found
    return {}


def closing_profiles(rows: list[_Observed], decisions: list[Decision],
                     span: tuple[int, int]) -> dict[int, str]:
    """Only inspect the end of one established body, after all ordinary reviews."""
    first, last = span
    end = next((i for i in range(last, max(first - 1, last - 3), -1) if decisions[i].kept_text), last)
    if closing := _signoff(rows, decisions, first, end):
        return closing
    anchor = rows[last].block
    mark = anchor.article
    if not mark or anchor.region not in {"article", "main", "body"} or last < first + 3:
        return {}

    if decisions[last].action != "keep":
        return {}
    # A continuation after a group of article links may extend the original
    # span. Only the verified archive card can use such a later endpoint.
    end = next((i for i in range(len(rows) - 1, last, -1) if decisions[i].kept_text), last)
    if end > last + 16:
        return {}
    archive = _archive_profile(rows, decisions, first, end)
    if end != last:
        if archive is None or not _same_area(rows, end, last):
            return {}
        last = end
        anchor = rows[last].block
    contact = archive is None and _writer_contact(rows, first, last)
    if (_TIP.match(anchor.text) and 0 < anchor.link_ratio < 0.52 and rows[last].words <= 60
            and anchor.kind == "paragraph" and not (anchor.literal_spans or anchor.notation or anchor.math_images)
            and not (mark.hint or mark.figure or mark.publication or mark.interactive or mark.widget)):
        text, contacts = mask(anchor.text)
        contact = bool((contacts or rows[last].masks) and "[EMAIL]" in text
                       and re.search(r"\b(?:reach(?:ed)?|contact|email|e-posta|ulaşabilirsiniz)\b", text, re.I)
                       and re.search(r"\b(?:follow|twitter|facebook|instagram|takip)\b", text, re.I))
    start = archive
    if start is None and _repeated_bio(rows, decisions, first, last):
        start = last
    if start is None:
        start = last if contact else _profile_start(rows, first, last)
    contact_from = last if contact else last + 1
    # Some team profiles end with an editorial contact paragraph and a mail link.
    if start is None and last >= first + 8 and last + 1 < len(rows):
        heading, link = rows[last - 1].block, rows[last + 1].block
        if (heading.kind == "heading" and not heading.link_ratio and rows[last - 1].words <= 6
                and anchor.kind == "paragraph" and rows[last].words <= 80 and not anchor.link_ratio
                and re.match(r"(?:our (?:team|editors|writers|experts)|ekibimiz)\b", anchor.text, re.I)
                and link.kind == "paragraph" and link.link_ratio == 1 and rows[last + 1].words <= 8
                and re.search(r"\b(?:email|e-mail|contact|e-posta)\b", link.text, re.I)
                and _ordinary(rows[last + 1]) and _same_area(rows, last, last + 1)):
            start = _team_start(rows, first, last - 2)
            contact_from = last - 1
    if start is None or start < first + 3:
        return {}
    signed = bool(rows[last].masks and _declared_profile(rows, first, last) == start)
    if any(not _same_area(rows, i, last)
           or (not contact and not _ordinary(rows[i], final_email=signed and i == last))
           for i in range(start, last + 1)):
        return {}
    anchors = set()
    for i in range(start - 1, first - 1, -1):
        if (_same_area(rows, i, last) and rows[i].dense and rows[i].block.kind == "paragraph" and not rows[i].flags
                and decisions[i].action == "keep"):
            anchors.add(rows[i].block.text)
            if len(anchors) >= 3:
                return {j: "article_contact" if j >= contact_from else "article_bio"
                        for j in range(start, last + 1) if decisions[j].action == "keep"}
    return {}
