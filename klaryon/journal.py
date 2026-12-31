"""Conservative publication and attachment cues in an explicit HTML article."""

from __future__ import annotations

from collections import defaultdict
import re
from typing import TYPE_CHECKING

from .contacts import mask
from .sentences import has_number_or_negation
from .types import ArticleMark, Block
from .units import word_count

if TYPE_CHECKING:
    from .quality import Decision, _Observed


# Track only the kinds of visible fields in a paragraph. An ordinary text
# node vetoes the whole record, even when it occurs before the first field.
_HIDDEN, _DATE, _CREDIT, _MEDIA, _PAGE, _OTHER = (1 << i for i in range(6))
_INLINE_FIELDS = {
    "datepublished": _DATE, "datemodified": _DATE, "author": _CREDIT,
    "publisher": _CREDIT, "image": _MEDIA, "logo": _MEDIA, "mainentityofpage": _PAGE,
}
_DATE_LINE = re.compile(
    r"(?:[^\W\d_]+(?:-[^\W\d_]+)?,\s*)?"
    r"(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.]\d{4}|"
    r"\d{1,2}[\s.]+(?:de\s+)?[^\W\d_]+\.?,?\s+(?:de\s+)?\d{4}|"
    r"[^\W\d_]+\.?\s+\d{1,2},?\s+\d{4})"
    r"(?:[T, ]+\s*(?:(?:at|às|saat)\s+)?\d{1,2}:\d{2}(?::\d{2})?"
    r"(?:\s?(?:am|pm|Z|[+-]\d{2}:?\d{2}|UTC|GMT))?)?", re.I,
)


def inline_field(attrs: dict[str, str], parent: int) -> int:
    """Inherit nested properties such as the name of an author or publisher."""
    if "class" in attrs and {"hidden", "visually-hidden", "sr-only"}.intersection(
            attrs["class"].lower().split()):
        parent |= _HIDDEN
    if "itemprop" in attrs:
        for prop in attrs["itemprop"].lower().split():
            if prop in {"text", "description", "articlebody", "abstract", "caption"}:
                return _OTHER
            parent |= _INLINE_FIELDS.get(prop, 0)
    return parent


class InlineRecord:
    """Aggregate complete fields without storing attribute values or splitting prose."""

    def __init__(self) -> None:
        self.fields = 0
        self.hidden = True

    def observe(self, field: int) -> None:
        self.fields |= (field & ~_HIDDEN) or _OTHER
        self.hidden &= bool(field & _HIDDEN)

    def take(self) -> str:
        fields, hidden = self.fields, self.hidden
        self.fields = 0
        self.hidden = True
        if not fields or fields & _OTHER:
            return ""
        if fields == _DATE:
            return "inline_date"
        required = _CREDIT | _DATE | _MEDIA
        if hidden and fields in {required, required | _PAGE}:
            return "inline_record"
        return ""


def print_only(attrs: dict[str, str]) -> bool:
    """Recognize explicit print-only groups. A responsive display class can override d-none."""
    classes = set(attrs.get("class", "").lower().split())
    visible = {"d-print-block", "d-print-inline", "d-print-inline-block", "d-print-flex"}
    if any(c.startswith("d-") for c in classes - visible - {"d-none"}):
        return False
    return (bool(classes & {"print-only", "visible-print", "show-for-print"})
            or ("d-none" in classes and bool(classes & visible)))


# These labels identify possible containers. The visible blocks must still
# provide evidence for the corresponding role inside one article.
CONTAINERS = {
    "article-info": "publication", "articleinfo": "publication",
    "publication-info": "publication", "publication-information": "publication",
    "publication-history": "publication", "publication-details": "publication",
    "article-information": "publication", "publication-metadata": "publication",
    "figure-download": "download", "figure-inline-download": "download",
    "figure-tools": "download", "image-download": "download", "table-download": "download",
    "figure-carousel": "gallery", "figure-carousel-section": "gallery",
    "figure-gallery": "gallery", "figures-carousel": "gallery",
    "supplementary-material": "attachment", "supplementary-file": "attachment",
    "supplemental-material": "attachment", "supporting-file": "attachment",
    "references": "references", "reference-list": "references", "ref-list": "references",
    "bibliography": "references", "works-cited": "references",
}
_PRIMARY = {"citation", "received", "published", "accepted", "copyright", "doi", "license",
            "atıf", "gönderim tarihi", "yayın tarihi", "kabul tarihi", "telif hakkı", "lisans"}
_LABELS = _PRIMARY | {
    "editor", "academic editor", "funding", "competing interests", "conflict of interest",
    "conflicts of interest", "data availability", "availability of data and materials",
    "revised", "publisher", "published online", "correspondence", "handling editor",
    "editör", "finansman", "çıkar çatışması", "veri erişimi", "yayıncı",
}
_DOWNLOAD = {"download", "download figure", "download image", "download table", "indir",
             "şekli indir", "görseli indir", "tabloyu indir"}
_GALLERY = {"figures", "tables", "figures and tables", "şekiller", "tablolar", "şekiller ve tablolar"}
_SUPPLEMENT = {"supporting information", "supplementary information", "supplementary material",
               "supplementary materials", "supplementary files", "supplemental material",
               "ek bilgiler", "ek materyaller", "ek dosyalar"}
_FORMAT = re.compile(r"\((?:docx?|pdf|xlsx?|csv|tsv|zip|png|jpe?g|tiff?|pptx?)\)", re.I)


_REFERENCES = {"references", "bibliography", "works cited", "literature cited",
               "kaynakça", "kaynaklar", "références", "referencias"}
_CITATION = re.compile(
    r"(?:\bdoi:\s*10\.\d{4,9}/|doi\.org/10\.\d{4,9}/|"
    r"\b(?:1[5-9]|20)\d{2}[a-z]?\b(?=[).,;:]))", re.I,
)
_SPECIFIC = re.compile(
    r"(?:\bdoi:\s*10\.\d{4,9}/|doi\.org/10\.\d{4,9}/|"
    r"\((?:1[5-9]|20)\d{2}[a-z]?\)|\b(?:1[5-9]|20)\d{2}[a-z]?;)", re.I,
)
_THANKS = {"acknowledgments", "acknowledgements", "teşekkür", "teşekkürler"}
_GRATITUDE = re.compile(
    r"\b(?:(?:we|the authors?) (?:would like to |wish to )?(?:thank|acknowledge)|"
    r"(?:are|am|is) (?:also )?grateful|(?:special|our) thanks|teşekkür (?:eder|ediy))", re.I,
)


def _bibliography(group: list[int], rows: list[_Observed], marks: list[ArticleMark],
                  reviews: dict[int, str]) -> int | None:
    """Require a named list, a matching heading and multiple distinct citations."""
    start = group[0]
    title = start if rows[start].block.kind == "heading" else start - 1
    if title < 0 or title in reviews or marks[title].scope != marks[start].scope:
        return None
    lead = rows[title].block
    if (lead.region != "article" or lead.kind != "heading" or lead.link_ratio
            or lead.literal_spans or _label(lead.text) not in _REFERENCES):
        return None
    support, specific = set(), set()
    prose = citations = 0
    for i in group:
        if i == title:
            continue
        block = rows[i].block
        if block.kind != "list":
            return None
        if block.link_ratio >= 0.8:
            continue
        prose += 1
        if rows[i].words >= 7 and _CITATION.search(block.text):
            citations += 1
            if len(support) < 3:
                support.add(block.text)
            if len(specific) < 2 and _SPECIFIC.search(block.text):
                specific.add(block.text)
    if len(support) >= 3 and len(specific) >= 2 and citations * 2 > prose:
        return title
    return None


def _thanks(before: int, rows: list[_Observed], marks: list[ArticleMark],
            reviews: dict[int, str]) -> range:
    """Limit the optional credit section to the immediate lead-in to a bibliography."""
    size = 0
    for i in range(before - 1, max(-1, before - 5), -1):
        b, mark = rows[i].block, marks[i]
        if (b.region != "article" or mark.scope != marks[before].scope or mark.hint
                or mark.publication or mark.figure or i in reviews or b.literal_spans
                or b.link_ratio >= 0.25 or rows[i].masks):
            break
        if b.kind == "heading":
            if (i < before - 1 and not b.link_ratio and _label(b.text) in _THANKS
                    and _GRATITUDE.search(rows[i + 1].block.text)):
                return range(i, before)
            break
        size += len(b.text)
        if b.kind != "paragraph" or size > 1600:
            break
    return range(0)


def _label(text: str) -> str:
    return text.replace("İ", "i").casefold().rstrip(" :：")


def structured_headings(decisions: list[Decision], span: tuple[int, int],
                        reviews: dict[int, str]) -> set[int]:
    """A structured abstract can name the same sections as the main article."""
    start, end = span
    abstracts = defaultdict(list)
    headings = defaultdict(list)
    for i, decision in enumerate(decisions):
        block = decision.block
        mark = block.article
        if not mark or not mark.scope:
            continue
        if mark.paper and mark.paper[0]:
            abstracts[mark.scope].append(i)
        if block.kind == "heading":
            headings[mark.scope, block.text].append(i)

    def labelled(i: int, container: int, tag: str) -> bool:
        d = decisions[i]
        mark = d.block.article
        return bool(mark and mark.paper and mark.paper[:2] == (container, tag)
                    and i not in reviews and d.block.kind == "heading" and not d.masks
                    and not set(d.evidence) - {"short", "no_terminal"}
                    and any(c.isalpha() for c in d.block.text))

    def section(i: int, container: int, tag: str) -> bool:
        if i >= end or not labelled(i, container, tag):
            return False
        d, prose = decisions[i], decisions[i + 1]
        mark, following = d.block.article, prose.block.article
        return bool(mark and mark.paper and following and following.scope == mark.scope
                    and following.paper == (container, "p", mark.paper[2])
                    and prose.action == "keep" and prose.reasons == ("prose",)
                    and not prose.masks and i + 1 not in reviews)

    restored = set()
    for scope, indices in abstracts.items():
        # Accept a single compact run of two to twelve heading/paragraph pairs.
        first = indices[0]
        if (not 5 <= len(indices) <= 25 or len(indices) % 2 != 1 or first < start
                or indices[-1] - first + 1 != len(indices)):
            continue
        title = decisions[first]
        mark = title.block.article
        if not mark or not mark.paper:
            continue
        abstract = mark.paper[0]
        if (not labelled(first, abstract, "h2") or title.action != "keep"
                or _label(title.block.text) not in {"abstract", "özet"}):
            continue
        labels = indices[1::2]
        if (not all(decisions[i].action == "keep" and section(i, abstract, "h3") for i in labels)
                or len({decisions[i].block.text for i in labels}) != len(labels)):
            continue
        for i in labels:
            pair = headings[scope, decisions[i].block.text]
            if len(pair) != 2 or pair[0] != i:
                continue
            later = pair[1]
            if (later > indices[-1] and decisions[later].reasons == ("block_copy",)
                    and section(later, 0, "h2")
                    and decisions[i + 1].block.text != decisions[later + 1].block.text):
                restored.add(later)
    return restored


def _publication(group: list[int], rows: list[_Observed]) -> list[int]:
    labels = {}
    long_fields = []
    for i in group:
        block = rows[i].block
        if block.kind != "paragraph" or block.link_ratio >= 0.5 or len(block.text) > 4096:
            continue
        prefix, _, value = block.text.replace("：", ":").partition(":")
        key = _label(prefix)
        if key not in _LABELS:
            # Turkish uppercase I can stand for dotless ı, as in HAKKI.
            key = _label(prefix.replace("I", "ı"))
        if key in _LABELS and value.strip():
            if len(block.text) <= 1400:
                labels[i] = key
            elif (key in {"data availability", "availability of data and materials", "veri erişimi"}
                  and block.link_ratio >= 0.15):
                long_fields.append(i)
    distinct = set(labels.values())
    if len(distinct) < 3 or not distinct & _PRIMARY:
        return []
    # Long repository disclosures cannot help establish the publication group.
    return [*labels, *long_fields] if len(distinct & _PRIMARY) >= 2 else list(labels)


_FILE_TITLE = re.compile(r"(?:S\d{1,3}\s+\w|(?:Fig(?:ure)?|Table|File|Appendix|Ek)\.?\s+S?\d{1,3}\b)", re.I)
_FILE_DOI = re.compile(r"https?://(?:dx\.)?doi\.org/10\.\d{4,9}/\S+", re.I)


def _attachment(blocks: list[Block], *, following: bool) -> bool:
    """Require a numbered file and a visible DOI for continuations or descriptions."""
    if len(blocks) not in {3, 4}:
        return False
    title, link, extension = blocks[0], blocks[-2], blocks[-1]
    if (title.kind != "heading" or not title.link_ratio or len(title.text) > 480
            or link.kind != "paragraph" or link.link_ratio < 0.9 or len(link.text) > 512
            or extension.kind != "paragraph" or not _FORMAT.fullmatch(extension.text)):
        return False
    if not following and len(blocks) == 3 and len(title.text) <= 240:
        return True
    if not _FILE_TITLE.match(title.text) or not _FILE_DOI.fullmatch(link.text):
        return False
    if len(blocks) == 4:
        note = blocks[1]
        if note.kind != "paragraph" or note.link_ratio >= 0.25 or len(note.text) > 512:
            return False
    return True


def _caption_start(group: list[int], rows: list[_Observed], marks: list[ArticleMark],
                   reviews: dict[int, str]) -> int | None:
    """Recognize one download menu followed by a caption and its source link."""
    start = group[0]
    first = marks[start]
    if (not first.scope or not first.publication or first.publication[0] != "download"
            or reviews.get(start) != "article_figure_tools" or len(group) > 23
            or group[-1] - start + 1 != len(group)):
        return None
    if any(marks[i].scope != first.scope or rows[i].block.region != "article" for i in group):
        return None
    pos = 1
    while pos < len(group) and marks[group[pos]].publication == first.publication:
        pos += 1
    if pos < 3 or len(group) - pos not in {2, 3}:
        return None
    title, source = group[pos], group[-1]
    if reviews.get(title) != "article_caption" or reviews.get(source) != "article_caption":
        return None
    head, link = rows[title].block, rows[source].block
    if (head.kind not in {"heading", "paragraph"} or head.link_ratio >= 0.5
            or head.literal_spans or link.literal_spans or rows[title].masks or rows[source].masks
            or link.kind != "paragraph" or link.link_ratio < 0.9 or len(link.text) > 256):
        return None
    if source == title + 2:
        index = title + 1
        body = rows[index].block
        if (index in reviews or marks[index].publication or marks[index].hint
                or body.kind != "paragraph" or body.link_ratio >= 0.35
                or len(body.text) > 1600 or body.literal_spans or rows[index].masks):
            return None
    return title


def figure_plan(rows: list[_Observed], marks: list[ArticleMark],
                reviews: dict[int, str]) -> tuple[set[int], set[int]]:
    """Identify caption continuations and figure runs surrounded by prose."""
    groups = defaultdict(list)
    for i, mark in enumerate(marks):
        if mark.figure:
            groups[mark.figure].append(i)
    captions, skip = set(), set()
    runs = []
    for group in groups.values():
        title = _caption_start(group, rows, marks, reviews)
        if title is None:
            continue
        start, end = group[0], group[-1] + 1
        captions.update(range(title + 1, end - 1))
        scope = marks[start].scope
        if runs and runs[-1][1] == start and runs[-1][2] == scope:
            earlier, _, _, count = runs.pop()
            runs.append((earlier, end, scope, count + 1))
        else:
            runs.append((start, end, scope, 1))

    def anchor(i: int, step: int, scope: int) -> bool:
        # A section and a subsection heading can follow the previous figure.
        for _ in range(3):
            if not 0 <= i < len(rows) or i in reviews:
                return False
            row, mark = rows[i], marks[i]
            block = row.block
            if (mark.scope != scope or mark.figure or mark.publication or mark.hint
                    or block.region != "article" or block.link_ratio >= 0.35):
                return False
            if block.kind == "paragraph":
                return row.dense
            if block.kind != "heading" or block.link_ratio or block.literal_spans:
                return False
            i += step
        return False

    for start, end, scope, count in runs:
        if count <= 4 and anchor(start - 1, -1, scope) and anchor(end, 1, scope):
            skip.update(range(start, end))
    return captions, skip


_REPORTING = re.compile(
    r"\b(?:(?:original|first[- ]?hand) reporting|original interviews?|"
    r"(?:birinci[- ]el|ilk elden|özgün) (?:haber\w*|röportaj\w*)|reportaje original)\b", re.I,
)
_DISCUSSION = re.compile(
    r"\b(?:(?:discussion|talk) page|tartışma sayfası\w*|página de discusión)\b", re.I,
)


def _source_note(end: int, rows: list[_Observed], marks: list[ArticleMark],
                 reviews: dict[int, str]) -> bool:
    """Look for a reporting notice immediately after the sources heading."""
    if end < 4:
        return False
    title, caption, text = rows[end - 2:end + 1]
    mark = marks[end]
    region = text.block.region
    if (not (mark.main or mark.scope) or region not in {"article", "main"}
            or title.block.kind != "heading" or title.block.link_ratio
            or _label(title.block.text) not in _REFERENCES | {"sources", "fuentes"}
            or caption.block.kind != "table" or marks[end - 1].hint != "article_caption"
            or not 1 <= caption.words <= 3 or caption.block.link_ratio
            or text.block.kind != "table" or not 0.15 <= text.block.link_ratio < 0.52
            or text.flags or not 10 <= text.words <= 44 or len(text.block.text) > 360
            or not _REPORTING.search(text.block.text) or not _DISCUSSION.search(text.block.text)):
        return False
    for i in range(end - 4, end + 1):
        row, other = rows[i], marks[i]
        b = row.block
        if (i in reviews or other.main != mark.main or other.scope != mark.scope or b.region != region
                or (other.hint and i != end - 1) or (other.publication and i != end)):
            return False
        if i < end - 2:
            if not row.dense or row.flags or b.kind != "paragraph":
                return False
        elif (b.literal_spans or b.math_images or b.notation or row.masks or mask(b.text)[1]
              or has_number_or_negation(b.text) or re.search(r'["«»“”]|\b(?:değil|yok|hayır)\b', b.text, re.I)):
            return False
    if rows[end - 4].block.text == rows[end - 3].block.text:
        return False
    if end + 1 < len(rows):
        following = rows[end + 1]
        if following.block.region not in {"footer", "nav"} and following.block.link_ratio < 0.7:
            return False
    return True


_END_DOI = re.compile(r"\bdoi\s*[:：]\s*10\.\d{4,9}/[-A-Z0-9._;()/:%]{3,140}\Z", re.I)
_CITATION_AUTHOR = re.compile(
    r"(?:[^\W\d_][\w.'’\-]{0,31} ){1,7}(?:et al|ve ark)(?:\.,?|,) ", re.I,
)
_RECORD_TITLE = re.compile(r"(?:(?:more|further) information|ayrıntılı bilgi|daha fazla bilgi)[:：] ", re.I)
_OUTLET = re.compile(r"(?:journal information|journal|dergi bilgisi|dergi)[:：] [\w &.’'-]{2,100}", re.I)
_SUPPLIER = re.compile(r"(?:provided by |kaynak[:：] |sağlayan[:：] )[\w &.'’\-()]{2,104}", re.I)
_MORE_ABOUT = re.compile(
    r"(?:[\w .’'&-]{2,96} (?:has|offers|provides) more (?:information )?(?:about|on) [\w ’'-]{2,90}|"
    r"[\w ’'-]{2,90} hakkında daha fazla bilgi(?: için [\w ’'-]{2,75})?)\.", re.I,
)


def closing_source(rows: list[_Observed], ds: list[Decision], span: tuple[int, int]) -> dict[int, str]:
    """Separate a final formatted source note, keeping the reporting and its attribution."""
    first, end = span
    last = next((j for j in range(end, first, -1) if ds[j].action in {"keep", "partial"}), first)
    if last - first < 3 or ds[last].action != "keep" or ds[last].block.kind != "paragraph":
        return {}
    tail = ds[last].block
    if tail.region != "article" or not tail.article or not tail.article.scope or len(tail.text) > 800:
        return {}
    group = not tail.link_ratio and _SUPPLIER.fullmatch(tail.text)
    item = last - 3 if group else last
    start = item if group else item - 1
    if start < first + 2:
        return {}
    record = ds[item].block
    if (len(record.text) > 800 or record.link_ratio >= 0.35 or ds[item].action != "keep"
            or ds[item].reasons != ("prose",)):
        return {}
    doi = _END_DOI.search(record.text)
    if not doi:
        return {}
    label = _RECORD_TITLE.match(record.text)
    author = _CITATION_AUTHOR.match(record.text, label.end() if label else 0)
    if bool(label) != bool(group) or not author:
        return {}
    details = record.text[author.end():doi.start()].strip()
    date = r"(?:1[5-9]|20)\d{2}"
    if (word_count(details) < 6 or has_number_or_negation(re.sub(r"\d+", " ", record.text[:doi.start()]))
            or (not group and (not re.match(date + r"\. ", details) or details.count(". ") < 2
                               or not details.endswith((".", ";"))))
            or (group and not re.search(r", [^.!?]{3,144} \(" + date + r"\)\.$", details))):
        return {}
    for j in range(start - 2, last + 1):
        d = ds[j]
        b = d.block
        m = b.article
        if (not m or (m.scope, m.main) != (tail.article.scope, tail.article.main)
                or b.region != "article" or b.kind != "paragraph" or m.hint or m.publication
                or m.widget or m.interactive or m.box or m.page_form or m.figure or m.component
                or m.paper or d.review_spans or d.masks or b.notation or b.math_images or b.literal_spans):
            return {}
        if j < start and (not rows[j].dense or rows[j].flags or d.action != "keep" or d.reasons != ("prose",)):
            return {}
    if ds[start - 2].block.text == ds[start - 1].block.text:
        return {}
    if not group:
        rule = ds[start]
        if (rule.action != "keep" or rule.reasons != ("context",) or rule.block.link_ratio
                or not re.fullmatch(r"_{3,32}|-{4,32}", rule.block.text)
                or not record.article.paragraph_parent or tail.link_ratio
                or ds[start - 1].block.article.paragraph_parent != record.article.paragraph_parent):
            return {}
        return {start: "article_references", item: "article_references"}
    more, journal = ds[item + 1:item + 3]
    if (last + 2 > end or ds[last + 1].reasons != ("article_credits",)
            or ds[last + 2].reasons != ("article_print",)
            or any(not d.block.article or d.block.article.scope != tail.article.scope
                   for d in ds[last + 1:last + 3])
            or not record.article.paragraph_parent or ds[last].reasons != ("context",)
            or record.article.paragraph_parent == ds[start - 1].block.article.paragraph_parent
            or more.block.article.paragraph_parent != record.article.paragraph_parent
            or not 0 < more.block.link_ratio < 0.5 or more.action != "keep"
            or more.reasons != ("prose",)
            or not _MORE_ABOUT.fullmatch(more.block.text) or has_number_or_negation(more.block.text)
            or journal.reasons != ("web_ui",) or not _OUTLET.fullmatch(journal.block.text)
            or journal.action == "keep" or not journal.block.link_ratio or has_number_or_negation(tail.text)):
        return {}
    return {item: "article_references", item + 1: "article_provenance", last: "article_provenance"}


def publication_reviews(rows: list[_Observed], marks: list[ArticleMark],
                        reviews: dict[int, str]) -> dict[int, str]:
    """Return only confirmed labels. Preserve all surrounding article prose."""
    groups = defaultdict(list)
    for i, mark in enumerate(marks):
        if mark.publication:
            groups[mark.publication].append(i)
    if not groups:
        return {}
    support = defaultdict(set)
    for i, (row, mark) in enumerate(zip(rows, marks, strict=True)):
        if (row.dense and not row.flags and not mark.hint and not mark.publication and not mark.figure
                and i not in reviews and row.block.region == "article"
                and row.block.kind == "paragraph" and len(support[mark.scope]) < 2):
            support[mark.scope].add(row.block.text)
    result = {}
    following_files = {}
    for (role, _), group in groups.items():
        start = group[0]
        scope = marks[start].scope
        if role == "source_note":
            if len(group) == 1 and _source_note(start, rows, marks, reviews):
                result.update(dict.fromkeys(range(start - 2, start + 1), "article_provenance"))
            continue
        needed = 1 if role in {"inline_date", "inline_record"} else 2
        if (not scope or len(support[scope]) < needed or group[-1] - start + 1 != len(group)
                or (role != "references" and len(group) > 20)):
            continue
        if any(marks[i].scope != scope or i in reviews or rows[i].block.region != "article"
               or rows[i].block.literal_spans or rows[i].block.kind not in {"paragraph", "list", "heading"}
               for i in group):
            continue
        if role == "references":
            title = _bibliography(group, rows, marks, reviews)
            if title is not None:
                result[title] = "article_references"
                result.update(dict.fromkeys(group, "article_references"))
                result.update(dict.fromkeys(_thanks(title, rows, marks, reviews), "article_credits"))
            continue
        blocks = [rows[i].block for i in group]
        first = blocks[0]
        if role == "inline_date" and start and len(group) == 1:
            title = start - 1
            if (marks[title].scope == scope and reviews.get(title) == "article_title"
                    and rows[title].block.kind == "heading" and not rows[start].masks
                    and len(first.text) <= 80 and _DATE_LINE.fullmatch(first.text)):
                result[start] = "article_metadata"
        elif role == "inline_record" and len(group) == 1:
            if (not rows[start].masks and len(first.text) <= 2048
                    and re.search(r"https?://", first.text, re.I)):
                result[start] = "article_metadata"
        elif role == "print" and len(group) <= 3:
            if (sum(len(b.text) for b in blocks) <= 900 and not any(rows[i].masks for i in group)
                    and all(b.kind == "paragraph" and b.link_ratio < 0.35 and not b.notation
                            and not b.math_images for b in blocks)):
                result.update(dict.fromkeys(group, "article_print"))
        elif role == "publication":
            for i in _publication(group, rows):
                result[i] = "article_publication"
        elif role == "gallery" and len(group) == 1:
            if first.kind == "heading" and not first.link_ratio and _label(first.text) in _GALLERY:
                result[start] = "article_figure_tools"
        elif role == "download":
            if (not first.link_ratio and _label(first.text) in _DOWNLOAD and len(group) >= 3
                    and all(b.link_ratio >= 0.8 and len(b.text) <= 96 for b in blocks[1:])):
                result[start] = "article_figure_tools"
        elif role == "attachment" and start and start - 1 not in reviews:
            lead = rows[start - 1].block
            count = following_files.get((scope, start), 0)
            if not count and (marks[start - 1].scope != scope or lead.region != "article"
                              or lead.kind != "heading" or lead.link_ratio or lead.literal_spans
                              or _label(lead.text) not in _SUPPLEMENT):
                continue
            if (count >= 20 or any(rows[i].masks for i in group)
                    or not _attachment(blocks, following=bool(count))):
                continue
            if not count:
                result[start - 1] = "article_attachment"
            result.update(dict.fromkeys(group, "article_attachment"))
            following_files[scope, group[-1] + 1] = count + 1
    return result
