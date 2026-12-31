"""Interpretable block selection with optional English sentence review."""
from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Container, Iterator
from dataclasses import dataclass, replace
from itertools import groupby, islice
import re
import unicodedata

from .article import article_plan, paper_text
from .boundaries import (
    after_listing, boundaries, closing_fields, closing_list, expanded_guide, guide_sections, misplaced_story,
    opening_procedure, section_notes, sourced_values,
)
from .contacts import mask
from .data_grid import rating_values, table_edges, table_labels
from .editorial import edition_dates, secondary_title, standfirst, supported_near_body
from .endmatter import closing_gallery, closing_heading, closing_profiles, opening_profile, photo_profile, writer_cards
from .directories import directory_items
from .english import inspect_english
from .enumeration import numbered_sections
from .field_lists import comparison_labels, linked_details, repeated_fields, weekly_items
from .html import extract_text, html_with_gaps
from .indexed import catalog, contents, indexed_entries, outline_lead, sidebar_lead
from .interrupted import interrupted
from .journal import closing_source, structured_headings
from .linked_fields import linked_fields
from .mailings import mailing_reviews
from .noise import separate_noise
from .opening import calendar_labels, opening_copies
from .photos import photo_reviews
from .publisher import publisher_reviews
from .recommendations import clipped_stories, closing_cards, recommended_stories, story_labels
from .references import closing_references
from .repetition import inspect_repetition, loop_review_reason
from .sections import (
    highlight_copies, measured_records, opening_highlights, quote_credit, rate_comparisons, scored_indices, section_context,
    speaker_credit,
)
from .sentences import folded_words, protect_literals, sentence_ranges
from .stories import story_feed
from .types import HEADING_MARKERS, NUMBERED_HEADING, SHARE_LABELS, ArticleMark, Block, JournalCounts
from .widgets import COPY_LABELS, box_label, guided_feedback, media_card, media_clips, orphaned_credits, post_runs, repeated_offers
from .units import word_count, word_pattern

# Each Han or kana character is a word of its own (see units.py).
_WORDS = word_pattern(r"W+(?:['’]W+)?")
_STOP = re.compile(r"""[.?!…。！？」।؟…]['"’”»)\]]*$""")
_REPEAT = re.compile(r"([^\s\d])\1{6,}", re.IGNORECASE)
_UI = re.compile(
    # A cookie link label stands alone or before a colon; a sentence that
    # starts with "Cookie policy changes ..." is ordinary prose.
    r"^(?:accept (?:all )?cookies|cookie (?:settings|policy|preferences)(?=\s*(?:$|[:|–-]))|"
    r"sign (?:up|in|out)|log (?:in|out)|skip to (?:content|main)|"
    r"advertisement|read (?:more|next)|related (?:articles|posts|stories)|"
    r"subscribe (?:to|now)|share (?:this|on|via)|all rights reserved|"
    r"(?:we|this site|this website) (?:use|uses) cookies|"
    # "Acme uses cookies to ensure ... the best experience": only with consent wording.
    r"(?:[\w&.'’-]+ ){1,3}uses cookies(?=[^.!?]{0,80}\b(?:best (?:possible )?experience|improve your experience))|"
    # "example.dev uses cookies from Google to deliver and enhance the quality of its services".
    r"(?:[\w&.'’-]+ ){1,3}uses cookies(?: from [\w&.'’-]+)? to (?:deliver|provide)(?: and (?:enhance|improve))? the quality of (?:its|our) services|"
    r"(?:tüm )?çerezleri kabul et|çerez (?:ayarları|politikası|tercihleri)(?=\s*(?:$|[:|–-]))|"
    r"(?:sitemizde|web sitemizde|bu sitede) çerez\w*|tüm hakları saklıdır|"
    # Turkish puts the verb last: "Bu site ... çerez kullanmaktadır."
    r"(?:bu (?:web )?site(?:miz)?|(?:web )?sitemiz)\b[^.!?]{0,80}\bçerez\w*\b[^.!?]{0,40}\bkullan\w*|"
    r"devamını oku(?:yun)?|haberin devamı|"
    # Shop controls read out for screen readers beside each product.
    r"add .{1,120}? to compare$|\d[\d,.]* reviews? with an average rating of [\d.]+ out of 5 stars$|"
    # Card buttons read out with the item's name: "Save this event: Title Share this event: Title".
    r"(?:save|share|like|follow) this (?:event|item|job|listing|product): .{1,200}?$|"
    r"view (?:company |seller |member |full )?profile$|"
    # Shopping buttons: "View On Amazon $29 View On Target $21".
    r"(?:view|buy|shop) (?:it )?(?:on|at) [^$]{2,30}?(?: \$[\d.,]+)?(?: (?:view|buy|shop) (?:it )?(?:on|at) .{2,40}?)*$|"
    # Site boilerplate printed under the content.
    r"cookies are small (?:data |text )?files (?:that|which)|"
    r"(?:except as otherwise noted, )?the content (?:of|on) this (?:page|site) is licensed under\b|"
    r"this (?:web ?)?site is (?:owned and operated|operated|owned) by|"
    # Newsletter prompts: "Acme news delivered to your inbox", "Get the free daily newsletter ...".
    r"(?:[\w&.'’-]+ ){1,4}delivered to your inbox$|get (?:the|our) free (?:daily |weekly )?newsletter|"
    r"your (?:version of )?(?:internet explorer|browser) is (?:no|not) longer supported|"
    # Star ratings read out for screen readers, "4Rated 4 stars out of 5(91)", and runs of skip links.
    r"(?:[\d.]+ ?)?rated [\d.]+ stars? out of 5(?: ?\(\d[\d,]*(?=\)$)|(?=$))|(?:skip to [a-z ]{3,30}?){2,}(?=$)|"
    # A forum post header: "30th March 2025, 16:26 #1 | Link".
    r"\d{1,2}(?:st|nd|rd|th)? \w+ \d{4}, \d{1,2}:\d{2}(?: ?[ap]m)? #\d{1,5}(?: \| link)?$|"
    # Member panels and board settings.
    r"join date: \w{3,9} \d{4}$|registered user$|posting rules$|"
    # The board notice above every thread.
    r"welcome to .{2,40}? forums?\b(?=.{0,120}$)|before you start posting,? please read the (?:forum )?rules|"
    r"captcha failed to load\b(?=.{0,100}$)|there was a problem [a-z]+ing\b[a-z ]{0,50}?(?=\. please try again\.?$)|"
    r"(?:\[img\] code|html code|bb code|smilies|trackbacks|pingbacks|refbacks) (?:is|are) (?:on|off)$|"
    # Forum footers: posting permissions and the board clock.
    r"you (?:may|may not) (?:post new threads|post replies|post attachments|edit your posts)$|"
    r"all times are (?:gmt|utc)\s?(?:[+-]\s?\d{1,2}(?::\d{2})?)?\.? the time now is \d{1,2}:\d{2}(?: ?[ap]m)?(?=\.?$))\b", re.I,
)
# A whole sentence that asks the reader to subscribe. Labels and linked
# notices are left to the promotion and widget rules, which know more.
_SUBSCRIBE = re.compile(
    r"^(?:abone ol(?:un)?|bülten(?:imiz)?e (?:abone|kaydol)\w*|"
    r"e-?posta (?:listemize|bültenimize) (?:katıl|kaydol|abone ol)\w*|"
    r"e-?posta adresinizi bırakın|"
    r"join (?:our|the) (?:mailing list|newsletter)|leave (?:us )?your e-?mail(?: address)?)\b", re.I,
)
# Only a review signal, even for convincing matches. Dialect and quoted
# dialogue make a grammar verdict based on a few words inappropriate.
_AGREEMENT = re.compile(
    r"^(?:(?:he|she|it) (?:are|have|do|go|were)|"
    r"(?:we|they) (?:is|has|does|goes|was)|i (?:is|are|has))\b", re.I,
)
_NOISE_REGIONS = {"nav", "form", "footer"}
_STRUCTURE = {"heading", "list", "quote", "table", "code"}
_MAIN = {"article", "main", "journal_body"}
_JOURNAL = {
    "title": "article_title", "caption": "article_caption", "reference": "article_references",
    "credits": "article_credits", "supplement": "article_attachment", "publication": "article_publication",
    "table": "journal_table", "note": "journal_note",
}
MODES = ("combined", "baseline", "english")


@dataclass(frozen=True, slots=True)
class ReviewSpan:
    start: int
    end: int
    rules: tuple[str, ...]
    source_start: int | None = None
    source_end: int | None = None


@dataclass(frozen=True, slots=True)
class Decision:
    block: Block
    action: str  # keep, review, drop, partial
    reasons: tuple[str, ...]
    evidence: tuple[str, ...]
    masks: int = 0
    review_spans: tuple[ReviewSpan, ...] = ()

    def retained_ranges(self) -> Iterator[tuple[int, int]]:
        """Yield nonempty runs in masked block coordinates, in clean output order."""
        text = self.block.text
        if self.action == "keep" and text:
            yield 0, len(text)
        elif self.action == "partial":
            offset = 0
            for span in self.review_spans:
                part = text[offset:span.start]
                if part and not part.isspace():
                    yield span.start - len(part.lstrip()), offset + len(part.rstrip())
                offset = span.end
            tail = text[offset:]
            if tail and not tail.isspace():
                yield len(text) - len(tail.lstrip()), offset + len(tail.rstrip())

    @property
    def kept_text(self) -> str:
        if self.action == "keep":
            return self.block.text
        if self.action != "partial":
            return ""
        # Separate surviving runs to avoid fusing words across a gap.
        return "\n\n".join(self.block.text[i:j] for i, j in self.retained_ranges())


@dataclass(frozen=True, slots=True)
class Result:
    decisions: tuple[Decision, ...]
    standalone_math_images: int = 0
    jats: JournalCounts | None = None

    @property
    def text(self) -> str:
        return "\n\n".join(part for d in self.decisions if (part := d.kept_text))

    def review_posts(self) -> Iterator[tuple[Decision, ...]]:
        """Yield each post in a separate reaction feed, including its credit."""
        group = []
        for d in self.decisions:
            if d.action != "review" or not ("post_start" in d.evidence or "post_feed" in d.evidence):
                continue
            if group and "post_start" in d.evidence:
                yield tuple(group)
                group = []
            group.append(d)
        if group:
            yield tuple(group)

    def review_stories(self) -> Iterator[tuple[Decision, ...]]:
        """Yield later stories separately for inspection, retaining reasons and masking."""
        group = []
        for d in self.decisions:
            if d.action != "review" or d.reasons != ("other_article",):
                continue
            if group and "story_start" in d.evidence:
                yield tuple(group)
                group = []
            group.append(d)
        if group:
            yield tuple(group)


@dataclass(frozen=True, slots=True)
class _Observed:
    block: Block
    words: int
    flags: tuple[str, ...]
    masks: int
    dense: bool

    def decide(self, action: str, *reasons: str) -> Decision:
        return Decision(self.block, action, tuple(reasons), self.flags, self.masks)


def _repetitive(words: list[str]) -> bool:
    length = len(words)
    if length < 6:
        return False
    # With d distinct words, at least d-2 distinct trigrams start in
    # the first n-2 positions. This bound also puts the largest possible
    # count (n-d+1) below 60%, avoiding both indexes for diverse prose.
    threshold = 0.42 * (length - 2)
    if len(set(words)) - 2 >= threshold:
        return False
    if max(Counter(words).values()) >= length * 0.6:
        return True
    if length < 12:
        return False
    triples = zip(words, islice(words, 1, None), islice(words, 2, None))
    if length <= 4096:
        return len(set(triples)) < threshold
    # Avoid copying two large slices or storing triples past the cutoff.
    seen = set()
    for triple in triples:
        seen.add(triple)
        if len(seen) >= threshold:
            return False
    return True


def _normalize_prose(raw: str, mask_contacts: bool) -> tuple[str, int]:
    raw = unicodedata.normalize("NFC", raw)
    text, n = mask(raw) if mask_contacts else (raw, 0)
    return text.replace("\u200b", ""), n


def _remap_literals(b: Block, text: str, mask_contacts: bool) -> tuple[tuple[int, int], ...]:
    """Rebase literal offsets after masking and normalization, never expose raw text."""
    if not b.literal_spans or b.text == text:
        return b.literal_spans
    start = position = 0
    spans, parts = [], []
    for left, right in b.literal_spans + ((len(b.text), len(b.text)),):
        for piece, literal in ((b.text[start:left], False), (b.text[left:right], True)):
            clean, _ = _normalize_prose(piece, mask_contacts)
            if literal and clean:
                spans.append((position, position + len(clean)))
            position += len(clean)
            parts.append(clean)
        start = right
    # A contact or combining mark can straddle a tag boundary. Abstain from
    # grammatical checks in this case rather than trust shifted positions.
    return tuple(spans) if "".join(parts) == text else ((0, len(text)),)


def _observe(b: Block, mask_contacts: bool, *, legacy_agreement: bool = True) -> _Observed:
    if b.kind == "code":
        text, n = mask(b.text) if mask_contacts else (b.text, 0)
    else:
        text, n = _normalize_prose(b.text, mask_contacts)
        text = text.strip()
    # An unchanged immutable block already contains the exact source
    # offsets. Only normalization or masking can invalidate them.
    if n or b.text != text:
        b = replace(b, text=text, literal_spans=_remap_literals(b, text, mask_contacts),
                    math_image_offsets=())
    words = folded_words(text, _WORDS)
    flags = list(b.notation)
    if b.region in _NOISE_REGIONS:
        flags.append("navigation")
    if b.region in {"aside", "header"}:
        flags.append("peripheral")
    if b.link_ratio >= 0.52:
        flags.append("link_heavy")
    if len(words) < 6:
        flags.append("short")
    if not _STOP.search(text):
        flags.append("no_terminal")
    if len(text) < 300 and (_UI.match(text) or (len(words) >= 5 and not b.link_ratio and _SUBSCRIBE.match(text))):
        flags.append("interface")
    if text.count("\ufffd") >= max(2, len(text) * 0.025) or "\x00" in text:
        flags.append("corrupt")
    if b.kind != "code":
        if _REPEAT.search(text) or _repetitive(words):
            flags.append("repetitive")
        if len(text) >= 8 and sum(map(str.isalnum, text)) < 0.32 * len(text):
            flags.append("symbol_heavy")
        if legacy_agreement and b.kind == "paragraph" and _AGREEMENT.match(text):
            flags.append("agreement_hint")
    dense = _is_dense(b, len(words), flags)
    return _Observed(b, len(words), tuple(flags), n, dense)


def _is_dense(b: Block, words: int, flags: tuple[str, ...] | list[str]) -> bool:
    return (
        b.kind in {"paragraph", "quote", "other"}
        and b.region in _MAIN | {"body"} and b.link_ratio < 0.35
        # Agglutinative languages such as Turkish say as much in fewer, longer
        # words; such a shorter block must still end as a sentence.
        and len(b.text) >= 70 and (words >= 12 or len(b.text) >= 120
                                   or (words >= 9 and len(b.text) >= 90 and "no_terminal" not in flags))
        and not {"corrupt", "repetitive", "interface", "unresolved_math"}.intersection(flags)
    )


def _sentence_item(r: _Observed) -> bool:
    """An unlinked list item that is one full sentence of fourteen words or more.

    Service pages often write their main text as lists of such sentences
    between short calls to action. Next to another such item they weigh for
    the main span like a short paragraph, so a section of customer reviews
    no longer outweighs them. A lone item between metadata lines, such as the
    description on a directory card, does not count.
    """
    b = r.block
    return (b.kind == "list" and b.region in _MAIN | {"body"} and not b.link_ratio and r.words >= 14
            and len(b.text) >= 90 and not {"no_terminal", "corrupt", "repetitive", "interface"}.intersection(r.flags))


def _inline_box(rows: list[_Observed], i: int, skip: Container[int] | None) -> bool:
    """A short linked paragraph inside a prose run: two dense paragraphs on each side."""
    b = rows[i].block
    if b.kind != "paragraph" or rows[i].words > 12:
        return False
    for step in (-1, 1):
        j, found = i + step, 0
        while found < 2:
            if not 0 <= j < len(rows):
                return False
            if not (skip and j in skip):
                n = rows[j]
                if not (n.dense and n.block.region == b.region and not n.block.link_ratio):
                    return False
                found += 1
            j += step
    return True


def _step_label(rows: list[_Observed], i: int, skip: Container[int] | None) -> bool:
    """A step number before a step heading, or a file name above a code block.

    Setup guides number their steps "01", "02" above each step heading and
    caption code blocks "Terminal" or "Location as of 2019-04-29". Such a
    short label belongs to the step or the code it opens.
    """
    r = rows[i]
    if r.block.kind != "paragraph" or r.words > 10 or r.block.link_ratio:
        return False
    j = i + 1
    while j < len(rows) and skip and j in skip:
        j += 1
    if j >= len(rows) or rows[j].block.region != r.block.region:
        return False
    after = rows[j].block.kind
    return after == "code" or (after == "heading" and bool(re.fullmatch(r"(?:step )?\d{1,2}[.):]?", r.block.text.strip(), re.I)))


def _section_anchor(rows: list[_Observed], i: int, skip: Container[int] | None) -> bool:
    """A section heading that links to itself, as documentation prints them.

    Documentation generators end each section title with a permalink mark,
    "Commands¶", or print the permalink as its own line after the heading,
    "Section titled “Commands”". Such a linked heading in the main column
    introduces the next section of the same text, so it and its permalink
    cost the span no more than an ordinary unrelated line.
    """
    r = rows[i]
    if r.block.region not in _MAIN or {"navigation", "interface"}.intersection(r.flags):
        return False
    if _PERMALINK_TEXT.fullmatch(r.block.text.strip()):
        # The permalink itself, printed as its own line after the heading.
        j = i - 1
        while j >= 0 and skip and j in skip:
            j -= 1
        return j >= 0 and rows[j].block.kind == "heading"
    if r.block.kind != "heading" or r.words > 10:
        return False
    if r.block.text.rstrip().endswith(_PERMALINKS):
        return True
    j = i + 1
    while j < len(rows) and skip and j in skip:
        j += 1
    return j < len(rows) and bool(_PERMALINK_TEXT.fullmatch(rows[j].block.text.strip()))


# A link that closes a feature paragraph on a product page.
_LEARN_MORE = re.compile(r"(?:learn|find out|read) more about \S", re.I)
# Marks that documentation generators append to a heading's link to itself.
_PERMALINKS = ("¶", "§", "🔗", "⁋")
# The same link written out for screen readers: "Section titled “Why Tauri?”".
_PERMALINK_TEXT = re.compile(
    r"#|(?:section titled|permalink to(?: this (?:heading|headline|section))?|link to (?:this )?(?:heading|section)"
    r"|direct link to(?: heading)?|anchor (?:link )?(?:for|to))\b.{0,80}", re.I)


def _linked_step(rows: list[_Observed], i: int, skip: Container[int] | None) -> bool:
    """A linked step of an instruction list.

    Setup steps such as "Install Python." link to the thing to install. A
    short linked list item with a code block or a plain written step on both
    sides, within four list rows each and in the same region, is one step of
    a procedure, not a link collection. It neither extends nor ends the span.
    """
    b = rows[i].block
    if b.kind != "list" or rows[i].words > 12 or "navigation" in rows[i].flags:
        return False
    for step in (-1, 1):
        j, seen = i + step, 0
        while True:
            if not 0 <= j < len(rows) or seen >= 4:
                return False
            if not (skip and j in skip):
                n = rows[j]
                if n.block.region != b.region or n.block.kind not in {"list", "code"} or "navigation" in n.flags:
                    return False
                if n.block.kind == "code" or (n.words >= 5 and n.block.link_ratio < 0.3 and not set(n.flags)
                                              & {"link_heavy", "interface", "short", "navigation"}):
                    break
                seen += 1
            j += step
    return True


def _card_links(rows: list[_Observed], skip: Container[int] | None) -> set[int]:
    """Linked card titles and calls-to-action beside their own descriptions.

    Documentation landing pages repeat a linked title, a heading or a short
    fully linked line, then an unlinked
    description sentence and often a short action link. A news index may
    print a byline and a date of up to six words each between a linked
    headline and its summary; they belong to the card. At least three such
    cards in one region, whose descriptions outweigh its other dense prose,
    make these links neutral for the span: they neither extend nor end it.
    The descriptions still have to earn the span as prose.
    """
    order = [i for i in range(len(rows)) if not (skip and i in skip)]

    def described(n: _Observed, region: str) -> bool:
        return (n.block.region == region and n.block.kind == "paragraph" and not n.block.link_ratio
                and n.words >= 8 and "no_terminal" not in n.flags)

    titles: dict[str, list[int]] = {}
    # Byline and date lines between a linked headline and its summary, by title position.
    meta: dict[int, list[int]] = {}
    for k in range(len(order) - 1):
        r = rows[order[k]]
        # Linked headings also serve as section anchors in articles, so they
        # count only inside a declared main or article container.
        title = ((r.block.kind == "heading" and r.block.link_ratio > 0.5 and r.block.region in _MAIN)
                 or (r.block.kind == "paragraph" and r.words <= 8 and r.block.link_ratio >= 0.9))
        if not title:
            continue
        m = k + 1
        if r.block.kind == "heading":
            # A story card may print "By Name" and a date of up to six words each; a fully
            # linked line there is a topic tag, which starts a card of its own kind.
            while (m < min(len(order) - 1, k + 3) and rows[order[m]].block.kind == "paragraph"
                   and rows[order[m]].block.region == r.block.region and 1 <= rows[order[m]].words <= 6
                   and rows[order[m]].block.link_ratio < 0.9):
                m += 1
        if described(rows[order[m]], r.block.region):
            titles.setdefault(r.block.region, []).append(k)
            meta[k] = [order[j] for j in range(k + 1, m)]
    found = set()
    for region, ks in titles.items():
        if len(ks) < 3:
            continue
        # The cards must be the page's content, not a teaser grid beside a
        # longer article: their descriptions outweigh the other dense prose
        # of the region.
        own = {order[k + 1 + len(meta[k])] for k in ks}
        described_words = sum(rows[i].words for i in own)
        other = sum(r.words for i, r in enumerate(rows) if i not in own and r.dense
                    and r.block.region == region and not (skip and i in skip))
        if described_words < other:
            continue
        for k in ks:
            found.add(order[k])
            found.update(meta[k])
            if meta[k]:
                continue
            # An optional short action link closes the card before the next title.
            if k + 3 < len(order) + 1 and k + 2 < len(order):
                cta, nxt = rows[order[k + 2]], (rows[order[k + 3]] if k + 3 < len(order) else None)
                if (cta.block.region == region and cta.block.kind == "paragraph" and cta.words <= 4
                        and cta.block.link_ratio > 0.5 and nxt is not None and nxt.block.kind == "heading"):
                    found.add(order[k + 2])
    return found


def _field_entries(rows: list[_Observed], skip: Container[int] | None) -> set[int]:
    """Field descriptions of an API reference, each under its own name and type line.

    A field line is a short unlinked paragraph without final punctuation, such as
    "amountinteger" or "customer nullable string", and its description is one or two
    unlinked list items that end with a full stop. A short control line, such as
    "Show child attributes", may close an entry. At least four such entries in a row in
    the main column count a little towards the span, as one sentence each is not dense.
    """
    order = [i for i in range(len(rows)) if not (skip and i in skip)]
    found: set[int] = set()

    def field(i: int) -> bool:
        r = rows[i]
        return (r.block.kind == "paragraph" and r.block.region in _MAIN and 1 <= r.words <= 4
                and not r.block.link_ratio and r.block.text.rstrip()[-1:] not in ".!?:")

    def described(i: int, region: str) -> bool:
        r = rows[i]
        return (r.block.kind == "list" and r.block.region == region and r.block.link_ratio < 0.5
                and r.words >= 3 and r.block.text.rstrip().endswith("."))

    k = 0
    while k < len(order):
        run: list[int] = []
        while k < len(order) and field(order[k]):
            region = rows[order[k]].block.region
            m = k + 1
            while m < len(order) and m - k <= 2 and described(order[m], region):
                m += 1
            if m == k + 1:
                break
            entry = order[k:m]
            if (m < len(order) and rows[order[m]].block.kind == "list" and rows[order[m]].words <= 3
                    and rows[order[m]].block.region == region and m + 1 < len(order) and field(order[m + 1])):
                m += 1
            run.extend(entry)
            k = m
        if sum(rows[i].block.kind == "paragraph" for i in run) >= 4:
            found.update(run)
        if not run:
            k += 1
    return found


def _feature_grid(rows: list[_Observed], skip: Container[int] | None) -> set[int]:
    """Descriptions in a grid of features, each under its own short heading.

    A landing page lists "Kanban board" over "The modern way to manage tasks
    ...", then "Subtasks" over its own line, and so on. At least five
    consecutive pairs of an unlinked heading of at most eight words and one
    unlinked line of six to sixty words, all in one region, count a little
    towards the span, like a feature list, so the grid can outweigh the
    signup buttons placed between the sections of the page.
    """
    order = [i for i in range(len(rows)) if not (skip and i in skip)]
    found: set[int] = set()
    k = 0
    while k + 1 < len(order):
        pairs: list[int] = []
        m = k
        while m + 1 < len(order):
            h, d = rows[order[m]], rows[order[m + 1]]
            # A feature is named, not told: a question or a sentence heading opens a FAQ or a pitch.
            if not (h.block.kind == "heading" and 1 <= h.words <= 8 and not h.block.link_ratio
                    and not h.block.text.rstrip().endswith(("?", "？", ".", "。"))
                    and d.block.kind in {"list", "paragraph"} and 6 <= d.words <= 60 and not d.block.link_ratio
                    and not d.masks and h.block.region == d.block.region
                    and (not pairs or rows[pairs[-1]].block.region == h.block.region)
                    and not {"navigation", "link_heavy", "interface"}.intersection((*h.flags, *d.flags))):
                break
            # A second line under the same heading ends the grid.
            if m + 2 < len(order) and rows[order[m + 2]].block.kind != "heading":
                pairs.append(order[m + 1])
                m += 2
                break
            pairs.append(order[m + 1])
            m += 2
        # Offers printed from one template, "3 free months of ...", are a promotion row.
        openings = Counter(" ".join(rows[i].block.text.casefold().split()[:3]) for i in pairs)
        if len(pairs) >= 5 and max(openings.values()) < 3:
            found.update(pairs)
        k = max(k + 1, m)
    return found


def _feature_list(rows: list[_Observed], skip: Container[int] | None) -> set[int]:
    """A run of unlinked list items right under a heading, such as product features.

    The items are fragments without final punctuation, so none of them is
    dense. At least five consecutive unlinked items, all but one without
    final punctuation and seven words long on average, must follow a
    heading directly or after one linked line, such as a review count.
    Full sentences in a list belong to other rules. Each counts a little
    towards the span, so a run of features outweighs one promotional sentence.
    """
    order = [i for i in range(len(rows)) if not (skip and i in skip)]
    found: set[int] = set()
    k = 0
    while k < len(order):
        r = rows[order[k]]
        if r.block.kind != "heading":
            k += 1
            continue
        # A product title followed by its subtitle heading, such as "Electric
        # Guitar", introduces a list of short key facts.
        # One linked line, such as a rating summary, may sit between them.
        back = k - 1
        if back > 0 and "link_heavy" in rows[order[back]].flags and rows[order[back]].words <= 12:
            back -= 1
        titled = (back >= 0 and back < k and rows[order[back]].block.kind == "heading"
                  and rows[order[back]].block.region == r.block.region and r.block.region in _MAIN)
        m = k + 1
        if m < len(order) and "link_heavy" in rows[order[m]].flags and rows[order[m]].words <= 8:
            m += 1
        run = []
        while m < len(order):
            x = rows[order[m]]
            if (x.block.kind != "list" or x.block.link_ratio or x.masks or x.dense
                    or not (2 if titled else 4) <= x.words <= 60 or x.block.region != r.block.region):
                break
            run.append(order[m])
            m += 1
        fragments = sum("no_terminal" in rows[i].flags for i in run)
        words = sum(rows[i].words for i in run)
        if fragments >= len(run) - 1 and (
                (len(run) >= 5 and words >= 7 * len(run)) or (titled and len(run) >= 8 and words >= 3 * len(run))):
            found.update(run)
        k = max(k + 1, m)
    return found


# Headings of sections that point elsewhere rather than continue the page.
_ELSEWHERE = re.compile(
    r"(?i)\b(?:related|similar|recommended|recommendations|suggested|you (?:may|might) also|more from|more stories"
    r"|popular|trending|latest (?:news|posts|articles)|read next|see also|other (?:articles|posts|stories)"
    r"|ilgili|benzer|öneril|önerilen|bunlar da|diğer (?:haber|yazı)|popüler|en çok okunan|son (?:haberler|yazılar))\b")


def _sibling_sections(rows: list[_Observed], skip: Container[int] | None,
                      span: tuple[int, int]) -> tuple[int, int]:
    """Add the sibling sections of the chosen block, one heading at a time.

    A landing page splits its text into sections under headings of one HTML
    level, with buttons and boxes between them, so the best run of prose holds
    only some of them. Only in the page body or a main container, never in an
    article, the next and then the previous sections under a heading of the
    span's level join the span while each holds at least two full sentences
    and a dense paragraph or sentence list item, is mostly sentences and at
    most a third linked, and has a heading that does not point elsewhere, such
    as "Related articles". A label such as "Related posts" ends a section, and
    six lines in a row without a sentence, such as an unmarked footer, end the
    part taken. The walk stops at the first section that fails, at navigation,
    sidebars and footers, and at a box between sections whose short lines,
    such as reviewer names and dates, outnumber its sentences. It runs only
    when the page has at least two such sections.
    """
    first, last = span
    region = rows[last].block.region
    if region not in {"body", "main"}:
        # An article ends where its author ends it; only landing pages are widened.
        return span
    order = [i for i in range(len(rows)) if not (skip and i in skip)]
    heads = [i for i in order if rows[i].block.kind == "heading" and rows[i].block.level >= 2
             and rows[i].block.region == region]
    inside = [i for i in heads if first <= i <= last]
    before = [i for i in heads if i < first and first - i <= 3]
    anchor = inside or before[-1:]
    if not anchor:
        return span
    level = min(rows[i].block.level for i in anchor)
    tops = [i for i in heads if rows[i].block.level <= level]

    def sentence(k: int) -> bool:
        r = rows[k]
        return (r.words >= 8 and r.block.link_ratio < 0.3 and "no_terminal" not in r.flags
                and r.block.kind != "heading")

    def whole(h: int) -> range:
        nxt = next((k for k in tops if k > h), None)
        end = nxt if nxt is not None else len(rows)
        # A section ends where its region does, or at a label such as "Related posts".
        k = h + 1
        while (k < end and rows[k].block.region == region
               and not (rows[k].words <= 6 and _ELSEWHERE.search(rows[k].block.text))):
            k += 1
        return range(h, k)

    def section(h: int) -> range:
        # Six lines in a row without a sentence, such as an unmarked footer, end the part taken.
        run, close = 0, h + 1
        for k in whole(h)[1:]:
            if sentence(k):
                run, close = 0, k + 1
            elif (run := run + 1) >= 6:
                return range(h, close)
        return whole(h)

    def button(k: int) -> bool:
        # A linked line right before the next heading closes its block, like "Book a call".
        return rows[k].block.link_ratio >= 0.5 and k + 1 < len(rows) and rows[k + 1].block.kind == "heading"

    def boxed(part: list[int]) -> bool:
        # Names and dates outnumber sentences, as in a box of reviews or logos.
        part = [k for k in part if not (skip and k in skip)]
        short = sum(rows[k].words < 6 and rows[k].block.kind != "heading" and not button(k) for k in part)
        return 2 * short > 3 * sum(sentence(k) for k in part)

    def content(h: int) -> bool:
        if rows[h].block.level != level or rows[h].block.link_ratio >= 0.5 or _ELSEWHERE.search(rows[h].block.text):
            return False
        part = [k for k in section(h)[1:] if not (skip and k in skip)]
        words = sum(rows[k].words for k in part)
        linked = sum(rows[k].words * rows[k].block.link_ratio for k in part)
        # Mostly sentences, at least two of them, as in a block of text or a FAQ.
        return (any(rows[k].dense or _sentence_item(rows[k]) for k in part) and 3 * linked <= words
                and sum(sentence(k) for k in part) >= 2 and not boxed(part)
                and 5 * sum(rows[k].words for k in part if sentence(k)) >= 3 * words)

    def stopped(h: int) -> bool:
        # The section ran into a label such as "Related posts".
        sec = section(h)
        return sec[-1] + 1 < len(rows) and _ELSEWHERE.search(rows[sec[-1] + 1].block.text) is not None

    peers = [i for i in tops if rows[i].block.level == level]
    if sum(content(h) for h in peers) < 2:
        return span
    # Forward from the last section the span reaches.
    for h in (h for h in peers if h > last):
        gap = list(range(last + 1, h))
        if (any(rows[k].block.region in {"nav", "aside", "footer", "header"} for k in gap)
                or (len(gap) > 3 and boxed(gap))):
            break
        if not content(h):
            break
        last = max(last, section(h)[-1])
        if stopped(h):
            break
    for h in reversed([h for h in peers if h < first and h not in before[-1:]]):
        sec = section(h)
        gap = list(range(sec[-1] + 1, first))
        if (not content(h) or any(rows[k].block.region in {"nav", "aside", "footer", "header"} for k in gap)
                or (len(gap) > 3 and boxed(gap))):
            break
        first = min(first, h)
    if first == span[0] and before and not any(sentence(k) or rows[k].dense for k in range(before[-1] + 1, first)):
        # The heading of the span's own section, above a photo credit or a button, opens it.
        first = before[-1]
    return first, last


# A publication date, such as "October 2, 2026", "2 Ekim 2026" or "2026-10-02".
_PUBLICATION_DATE = re.compile(
    r"(?i)\b(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.? \d{1,2},? \d{4}"
    r"|\d{1,2}\.? (?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|ocak|şubat|mart|nisan|mayıs|haziran"
    r"|temmuz|ağustos|eylül|ekim|kasım|aralık)[a-zçğıöşü]*\.? \d{4}|\d{4}-\d{2}-\d{2})\b")


# A date or a time of day on a line of its own: a post, a comment or a review.
_STAMP = re.compile(
    r"(?i)\b\d{1,2}:\d{2}\b|\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b|\b\d+ (?:minutes?|hours?|days?|weeks?|months?|years?) ago\b"
    r"|\b\d{1,2} (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? '?\d{2,4}\b"
    r"|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2},? \d{4}\b")
# A label that marks paid or promoted content.
_SPONSORED = re.compile(
    r"(?i)^\W*(?:sponsored(?: content| post| by\b.*)?|advertisement|advertorial|promoted|paid (?:post|partnership)"
    r"|partner content|sponsorlu(?: içerik)?|reklam|anzeige|publicité|publicidad)\W*$")
# An offer that sells rather than informs.
_PROMOTION = re.compile(
    r"(?i)\b(?:mention(?:ing)? this ad|\d+ ?% off|%\s?\d+ indirim|\d+ ?% indirim|coupon|promo code|limited time"
    r"|now open|special offer|new (?:clients|customers|patients) (?:receive|get)"
    r"|free (?:estimate|consultation|quote|trial)|ücretsiz (?:teklif|danışmanlık|keşif)|kampanya)\b")
# A telephone number written for calling, such as "(919) 277-0150" or "+1 423 555 0182".
_PHONE = re.compile(r"(?<![\w/.-])(?:\+\d{1,3}[\s.-]?)?\(?\d{3}\)?[\s.-]\d{3}[\s.-]\d{4}(?![\w/-])")
# Controls of a shop page that sells one item.
_SHOP_CONTROL = re.compile(
    r"(?i)\b(?:add to (?:cart|bag|basket)|buy now|sepete ekle|hemen al|in den warenkorb|ajouter au panier"
    r"|añadir al carrito|aggiungi al carrello|in stock|out of stock|stokta|quantity|qty|adet)\b")
_SENTENCE_END = re.compile(r"[.!?…][\"”’)\]]*(?=\s|$)|[。！？]+[」』）”’]*")


def _remainder(ds: list[Decision]) -> list[int]:
    """The rest of a page that is not a single article, once its furniture is gone.

    A landing or service page has no one body of prose: its text is many
    sections under headings, between buttons, card grids and boxes, and
    the best run of prose holds only some of them. When most kept words lie in
    the page body or a main container rather than an article, and that region
    holds at least three headings each followed within three blocks by a
    sentence of fifteen words or more, and neither article metadata, a
    publication date before its first kept prose nor two shop controls mark
    one article or one product, the page is read by removal instead of selection: the
    blocks of that region that were set aside only for lying outside the
    chosen run are kept, section by section. A section stays out when its
    heading is linked or points elsewhere, when it repeats a box printed
    elsewhere on the page, when at least half of its words are links, or when
    names, dates and buttons outnumber its sentences, as in a box of reviews
    or quoted testimonials, or when two of its lines are dates or times.
    A section that carries a sponsored label, two offers such as a discount
    or a free quote, or a telephone number is an advertisement or a contact
    box and stays out as well.
    Text printed more than once and the page title keep their own rules.
    When the chosen run already holds ten times the words that would be
    added, the page has one body and nothing is added. Navigation, footers, sidebars, link
    collections, controls, consent notices and copies stay removed by their
    own rules, and other regions are untouched.
    """
    words: dict[str, int] = {}
    for d in ds:
        if d.action == "keep":
            words[d.block.region] = words.get(d.block.region, 0) + word_count(d.block.text)
    if not words:
        return []
    region = max(words, key=words.get)
    if region not in {"body", "main"} or 2 * words.get("article", 0) >= sum(words.values()):
        return []
    # Shop controls mark one product, whose description is its body.
    if sum(word_count(d.block.text) <= 6 and _SHOP_CONTROL.search(d.block.text) is not None for d in ds) >= 2:
        return []
    # A byline or a date before the first kept prose marks one article, even without an article element.
    start = next((i for i, d in enumerate(ds) if d.action == "keep" and d.reasons == ("prose",)), len(ds))
    if (any(d.block.article and d.block.article.hint == "article_metadata" for d in ds)
            or any(word_count(d.block.text) <= 8 and _PUBLICATION_DATE.search(d.block.text) for d in ds[:start])):
        return []

    def sentence(d: Decision) -> bool:
        text = d.block.text.strip()
        # A quoted line, such as a customer's testimonial, is not the page's own prose.
        return (word_count(text) >= 15 and d.block.link_ratio < 0.3 and _STOP.search(text) is not None
                and not text.startswith(("“", '"', "«", "„", "”")))

    headings: dict[str, int] = {}
    for d in ds:
        if d.block.kind == "heading":
            key = " ".join(d.block.text.split()).casefold()
            headings[key] = headings.get(key, 0) + 1

    sections = sum(
        1 for i, d in enumerate(ds)
        if d.block.kind == "heading" and d.block.region == region and d.block.link_ratio < 0.5
        and any(ds[k].block.region == region and sentence(ds[k]) for k in range(i + 1, min(i + 4, len(ds)))))
    if sections < 3:
        return []
    texts: dict[str, int] = {}
    for d in ds:
        key = " ".join(d.block.text.split()).casefold()
        texts[key] = texts.get(key, 0) + 1

    def group_rows(rows: list[int]) -> list[Decision]:
        return [ds[k] for k in rows]

    def quoted(d: Decision) -> bool:
        return d.block.text.strip().startswith(("“", '"', "«", "„", "”"))

    # Keep every section that is not furniture; a page of this kind is mostly its sections.
    found: list[int] = []
    group: list[int] = []

    def close() -> None:
        rows = [k for k in group if ds[k].reasons == ("detached_from_body",)]
        if not rows:
            return
        head = ds[group[0]]
        if head.block.kind == "heading" and (
                head.block.link_ratio >= 0.5 or _ELSEWHERE.search(head.block.text)
                # A heading printed more than once over the same text, such as a repeated "Contact us" box.
                or headings.get(" ".join(head.block.text.split()).casefold(), 0) > 1
                and all(texts[" ".join(ds[k].block.text.split()).casefold()] > 1
                        for k in group[1:] if ds[k].block.kind != "heading")):
            return
        body = [ds[k] for k in group if ds[k].block.kind != "heading"]
        if sum(word_count(d.block.text) <= 6 and _STAMP.search(d.block.text) is not None for d in body) >= 2:
            return  # posts or reviews, each under its own date or time
        if (any(_SPONSORED.search(d.block.text) for d in group_rows(group))
                or sum(_PROMOTION.search(d.block.text) is not None for d in body) >= 2
                or any(_PHONE.search(d.block.text) for d in body)):
            return  # an advertisement, an offer or a contact box
        words = sum(word_count(d.block.text) for d in body)
        if 2 * sum(word_count(d.block.text) * d.block.link_ratio for d in body) >= max(words, 1):
            return  # a menu or a grid of links
        ends = sum(len(_SENTENCE_END.findall(d.block.text)) for d in body if not quoted(d) and sentence(d))
        short = sum(word_count(d.block.text) < 6 for d in body)
        if (ends or any(quoted(d) for d in body)) and 2 * short > 3 * ends:
            return  # names, dates and buttons around a few sentences make a box, such as reviews
        # The page title has its own rule.
        # Text printed more than once, such as an author box or a button, is furniture.
        found.extend(k for k in rows if not (ds[k].block.kind == "heading" and ds[k].block.level == 1)
                     and not (word_count(ds[k].block.text) >= 2
                              and texts[" ".join(ds[k].block.text.split()).casefold()] > 1))

    for i, d in enumerate(ds):
        if d.block.region != region:
            continue
        if d.block.kind == "heading" and any(ds[k].block.kind != "heading" for k in group):
            close()
            group = []
        group.append(i)
    close()
    # A page whose chosen run already holds ten times what is left has one body.
    kept = sum(word_count(d.block.text) for d in ds if d.action == "keep")
    if 10 * sum(word_count(ds[k].block.text) for k in found) < kept:
        return []
    return found


def _template_headings(ds: list[Decision]) -> list[int]:
    """Repeated subheadings of a template that each open different kept text.

    A profile, listing or news page may print the same short subheading,
    such as "About" or "Company overview", inside every entry. The copy rule
    drops every print after the first. When an unlinked heading of four words
    or fewer is printed at least three times in one region and every print is
    directly followed by a kept block of its region, and those blocks differ,
    the dropped prints are kept: each labels its own entry.
    """
    prints: dict[tuple[str, str], list[int]] = {}
    for i, d in enumerate(ds):
        b = d.block
        if b.kind == "heading" and b.link_ratio < 0.5 and word_count(b.text) <= 4:
            prints.setdefault((" ".join(b.text.split()).casefold(), b.region), []).append(i)
    found: list[int] = []
    for (text, region), where in prints.items():
        if len(where) < 3 or _ELSEWHERE.search(text):
            continue
        after = []
        for i in where:
            k = i + 1
            if k >= len(ds) or ds[k].action != "keep" or ds[k].block.region != region or ds[k].block.kind == "heading":
                break
            after.append(" ".join(ds[k].block.text.split()))
        else:
            if len(set(after)) == len(after):
                found.extend(i for i in where if ds[i].action == "drop" and ds[i].reasons == ("block_copy",))
    return sorted(found)


_SOFT_ROWS = {("detached_from_body",), ("web_ui",), ("linked_structure",)}


def _table_runs(ds: list[Decision]) -> list[int]:
    """The rows of a data table that continues the kept text.

    Results, rankings and statistics put their content in one long table
    whose rows hold linked names, so the rows were sent to review as
    interface text or as lying outside the chosen run. At least five
    consecutive table rows of one body or main region form a table; when one
    of its rows is kept, or it starts at most three blocks after a kept block
    of the same region, its rows sent to review for those reasons are kept,
    unless at least nine in ten of their words are links. Rows removed as
    navigation, link collections, copies or interface controls stay removed.
    """
    found = []
    n = len(ds)
    i = 0
    while i < n:
        b = ds[i].block
        if b.kind != "table" or b.region not in _MAIN | {"body"}:
            i += 1
            continue
        j = i
        while j < n and ds[j].block.kind == "table" and ds[j].block.region == b.region:
            j += 1
        if j - i >= 5:
            kept = any(ds[k].action == "keep" for k in range(i, j))
            lead = any(ds[k].action == "keep" and ds[k].block.region == b.region and ds[k].block.kind != "table"
                       for k in range(max(0, i - 3), i))
            if kept or lead:
                found.extend(k for k in range(i, j)
                             if ds[k].action == "review" and ds[k].reasons in _SOFT_ROWS
                             and ds[k].block.link_ratio < 0.9 and not _UI.match(ds[k].block.text))
        i = j
    return found


def _linked_titles(ds: list[Decision]) -> list[int]:
    """Linked titles of a list whose entries were kept without them.

    A listing of news, topics or events prints each entry as a linked title
    over its own summary, byline or counts. Selection keeps those unlinked
    lines and sets the linked titles aside as navigation. A linked heading
    of three words or more, below the page title in the page body, a main
    container or an article, is an entry's title when the next block after
    it that is not a dropped copy is a kept line of its region: a sentence,
    a subheading, or a byline or count of six words or fewer. With at least
    three such titles at one heading level the titles are kept. A grid of
    linked titles with nothing kept under them stays out, as does a title
    that points elsewhere, such as "Related: ...", or one under such a heading.
    """
    found: dict[int, list[int]] = {}
    elsewhere = 0  # level of an open heading that points elsewhere
    for i, d in enumerate(ds):
        b = d.block
        if b.kind != "heading":
            continue
        if b.link_ratio < 0.5:
            if _ELSEWHERE.search(b.text):
                elsewhere = b.level or 1
            elif elsewhere and b.level and b.level <= elsewhere:
                elsewhere = 0  # a heading of the same rank or above closes that section
            continue
        if (d.action == "keep" or elsewhere or _ELSEWHERE.search(b.text) or b.level < 2
                or b.region not in _MAIN | {"body"} or word_count(b.text) < 3):
            continue
        k = i + 1
        while k < len(ds) and ds[k].action == "drop" and ds[k].reasons == ("block_copy",):
            k += 1
        if k < len(ds) and ds[k].action == "keep" and ds[k].block.region == b.region:
            line = ds[k].block
            # A summary sentence, a subheading or a byline or count; a bare tagline is not enough.
            if (line.kind == "heading" or word_count(line.text) <= 6
                    or _STOP.search(line.text.rstrip()) is not None):
                found.setdefault(b.level, []).append(i)
    return sorted(i for titles in found.values() if len(titles) >= 3 for i in titles)


def _ranked_lists(ds: list[Decision]) -> list[int]:
    """Items of a list that repeat items of an earlier list in another order.

    A page of top ten lists, one per writer, names the same titles again and
    again, so later items are dropped as copies. A run of at least three
    unlinked list items in the main text, right after a kept heading or a kept
    short label line ending with a colon in the same region, keeps its
    repeated items when at least one of its items is kept, at least three
    and at least a third of its items are repeated, and the run as a whole,
    in order, differs from every earlier run. A menu or a tag list
    copied in full is the same run again and stays dropped.
    """
    runs, i = [], 0
    while i < len(ds):
        if ds[i].block.kind != "list":
            i += 1
            continue
        j = i
        while j < len(ds) and ds[j].block.kind == "list" and ds[j].block.region == ds[i].block.region:
            j += 1
        runs.append(range(i, j))
        i = j
    found, earlier = [], set()
    for run in runs:
        texts = tuple(" ".join(ds[k].block.text.split()).casefold() for k in run)
        head = ds[run[0] - 1] if run[0] else None
        opener = (head is not None and head.action == "keep" and head.block.region == ds[run[0]].block.region
                  and (head.block.kind == "heading"
                       or (head.block.kind == "paragraph" and word_count(head.block.text) <= 12
                           and head.block.text.rstrip().endswith((":", "：")))))
        if (len(run) >= 3 and opener and texts not in earlier and ds[run[0]].block.region in _MAIN | {"body"}
                and all(ds[k].block.link_ratio < 0.5 and len(ds[k].block.text) <= 240 for k in run)
                and all(ds[k].action == "keep" or ds[k].reasons == ("block_copy",) for k in run)
                and any(ds[k].action == "keep" for k in run)):
            copies = [k for k in run if ds[k].reasons == ("block_copy",)]
            # A ranking repeats many titles; one shared item between two lists stays a copy.
            if len(copies) >= 3 and 3 * len(copies) >= len(run):
                found.extend(copies)
        earlier.add(texts)
    return found


def _plain_page(rows: list[_Observed], skip: Container[int] | None,
                span: tuple[int, int]) -> tuple[int, int] | None:
    """The whole page, when it has no site furniture around its text.

    A hand-written page, such as a course page, puts every block in the body
    without navigation, header, sidebar or form, and at most two footer
    lines. When at least two thirds of its blocks lie outside the prose span,
    nearly all of them lists, tables and headings and at most a quarter of
    them mostly linked, those lists of readings
    and lectures are its content, so the span covers the body from its first
    to its last block. Link collections are still removed by their own rule.
    """
    order = [i for i in range(len(rows)) if not (skip and i in skip)]
    if len(order) < 20:
        return None
    body = [i for i in order if rows[i].block.region == "body"]
    other = [i for i in order if rows[i].block.region != "body"]
    if (len(other) > 2 or any(rows[i].block.region != "footer" for i in other)
            or any("navigation" in rows[i].flags for i in body)
            or sum(rows[i].dense for i in body) < 3):
        return None
    # Most of the body lies outside the prose span, in lists, tables and
    # their headings, as on a page of lectures and readings.
    outside = [i for i in body if not span[0] <= i <= span[1]]
    if (len(outside) < 2 * (len(body) - len(outside))
            or sum(rows[i].block.kind in {"list", "table", "heading"} for i in outside) < 0.85 * len(outside)
            # Readings and lectures, not a directory of links.
            or sum("link_heavy" in rows[i].flags for i in outside) > 0.25 * len(outside)):
        return None
    return body[0], body[-1]


def _lesson_lists(rows: list[_Observed], skip: Container[int] | None) -> set[int]:
    """Short link lists that sit between section headings of a tutorial index.

    A tutorial index follows each numbered topic heading with a short list of
    links to its lessons, and introduces some topics with a sentence. A run
    of at least two short linked list items counts when a heading, optionally
    with one mostly unlinked paragraph, or a short label ending with a colon,
    comes right before it and another such opener comes right after it, in
    the same region. One short unlinked line, such as an image label, may sit
    before the next opener. At least four such runs must share a
    region, and the region must also hold dense prose. The runs are then
    neutral for the span. The links themselves are still removed.
    """
    order = [i for i in range(len(rows)) if not (skip and i in skip)]
    runs: dict[str, list[list[int]]] = {}
    strict: dict[str, list[bool]] = {}

    def label(x: _Observed) -> bool:
        # A short unlinked label such as "Centroid-based methods:" opens a sublist.
        return (x.block.kind == "paragraph" and not x.block.link_ratio and x.words <= 6
                and x.block.text.rstrip().endswith((":", "：")))

    def opens(x: _Observed) -> bool:
        return (x.block.kind == "heading" and not x.block.link_ratio) or label(x)

    def lead(x: _Observed) -> bool:
        # A mostly unlinked sentence that introduces the next sublist.
        return x.block.kind == "paragraph" and x.dense and x.block.link_ratio < 0.5

    def caption(n: int, region: str) -> bool:
        x = rows[order[n]]
        return (x.block.kind == "paragraph" and not x.block.link_ratio and x.words <= 4
                and x.block.region == region and "interface" not in x.flags)

    k = 0
    while k < len(order):
        r = rows[order[k]]
        if not (opens(r) or lead(r)):
            k += 1
            continue
        m = k + 1
        if (opens(r) and m < len(order) and rows[order[m]].block.kind == "paragraph"
                and rows[order[m]].block.link_ratio < 0.5 and rows[order[m]].block.region == r.block.region):
            m += 1
        # One image label, such as "Semi Supervised Learning", may stand above the list.
        labelled = opens(r) and m < len(order) and caption(m, r.block.region)
        if labelled:
            m += 1
        run = []
        while m < len(order):
            x = rows[order[m]]
            if (x.block.kind != "list" or x.block.region != r.block.region or x.words > 12
                    or "link_heavy" not in x.flags):
                break
            run.append(order[m])
            m += 1
        end = rows[order[m]] if m < len(order) else None
        # One short unlinked line, such as an image label, may close the list
        # before the next heading.
        tail = (end is not None and end.block.kind == "paragraph" and not end.block.link_ratio
                and end.words <= 4 and m + 1 < len(order) and opens(rows[order[m + 1]]))
        if (len(run) >= 2 and end is not None and end.block.region == r.block.region
                and (opens(end) or tail or lead(end))):
            # Only runs between two headings or labels count towards the four a region needs.
            strict.setdefault(r.block.region, []).append(opens(r) and (opens(end) or tail))
            runs.setdefault(r.block.region, []).append(
                run + ([order[k]] if label(r) else []) + ([order[m]] if tail else [])
                + ([order[m - len(run) - 1]] if labelled else []))
            k = m + 1 if tail else m
        else:
            k += 1
    found: set[int] = set()
    for region, items in runs.items():
        if sum(strict[region]) >= 4 and sum(row.dense and row.block.region == region for row in rows) >= 3:
            found.update(i for run in items for i in run)
            # Short unlinked lines right before a heading, such as image labels.
            found.update(order[n] for n in range(2, len(order) - 1)
                         if rows[order[n]].block.region == region and rows[order[n]].block.kind == "paragraph"
                         and not rows[order[n]].block.link_ratio and rows[order[n]].words <= 4
                         and "interface" not in rows[order[n]].flags and opens(rows[order[n + 1]])
                         # It follows a lesson list or a section's opening sentence.
                         and (order[n - 1] in found or (rows[order[n - 1]].dense
                                                         and rows[order[n - 2]].block.kind == "heading")))
    return found


def _review_section(rows: list[_Observed], skip: Container[int] | None) -> set[int]:
    """Rows of a buyer review section, so buyer reviews never become the main text.

    The same evidence as _customer_reviews: an unlinked heading such as
    "10 Customer ratings", confirmed by a rating summary or two short dated
    reviewer lines within the next twelve rows of its region. The section
    runs from that heading to the end of the region.
    """
    for k, r in enumerate(rows):
        if (skip and k in skip) or r.block.kind != "heading" or r.block.link_ratio:
            continue
        if not _REVIEWS_HEADING.fullmatch(r.block.text.strip()):
            continue
        end = k + 1
        while end < len(rows) and rows[end].block.region == r.block.region:
            end += 1
        window = [x.block.text for x in rows[k + 1:min(end, k + 13)]]
        dated = sum(word_count(t) <= 6 and bool(_REVIEW_DATE.search(t)) for t in window)
        if any(_RATING.search(t) for t in window) or dated >= 2:
            return set(range(k, end))
    return set()


def _name_grid(rows: list[_Observed], skip: Container[int] | None = None) -> set[int]:
    """A grid of linked names, such as supported providers, under a section heading.

    At least three consecutive fully linked headings of one to three words in the main
    column must follow an unlinked heading of their region, as documentation lists the
    services it works with. Longer linked titles, such as related articles, do not qualify.
    """
    order = [i for i in range(len(rows)) if not (skip and i in skip)]
    found: set[int] = set()

    def name(i: int, region: str) -> bool:
        r = rows[i]
        return (r.block.kind == "heading" and r.block.region == region and 1 <= r.words <= 3
                and r.block.link_ratio >= 0.9)

    for k in range(1, len(order)):
        head = rows[order[k - 1]]
        if (head.block.kind != "heading" or head.block.region not in _MAIN or head.block.link_ratio >= 0.5
                or not name(order[k], head.block.region)):
            continue
        m = k
        while m < len(order) and name(order[m], head.block.region):
            m += 1
        if m - k >= 3:
            found.update(order[k:m])
    return found


def _tab_labels(rows: list[_Observed], skip: Container[int] | None = None) -> set[int]:
    """Linked tab labels, such as "npm", "Yarn" and "pnpm", directly above the code panels they switch."""
    found: set[int] = set()
    order = [i for i in range(len(rows)) if not (skip and i in skip)]
    k = 0
    while k < len(order):
        run = []
        while (k < len(order) and rows[order[k]].block.kind == "list" and 1 <= rows[order[k]].words <= 3
               and {"navigation", "link_heavy", "interface"}.intersection(rows[order[k]].flags)
               and (not run or rows[order[k]].block.region == rows[run[0]].block.region)):
            run.append(order[k])
            k += 1
        if len(run) < 2:
            k += 1 if not run else 0
            continue
        panels = 0
        while (k + panels < len(order) and rows[order[k + panels]].block.kind == "code"
               and rows[order[k + panels]].block.region == rows[run[0]].block.region):
            panels += 1
        if panels >= len(run):
            found.update(run)
    return found


def _ticker(rows: list[_Observed], skip: Container[int] | None) -> set[int]:
    """Runs of a few short words repeated as an animated banner.

    A marquee prints the same two or three words again and again, such as
    "talk play chat hang out" four times over. At least six unlinked
    paragraphs of at most three words in one region, each text appearing at
    least three times, neither extend nor end the main text around them.
    """
    found: set[int] = set()
    run: list[int] = []

    def close() -> None:
        texts = Counter(" ".join(rows[j].block.text.split()).casefold() for j in run)
        if len(run) >= 6 and min(texts.values()) >= 3:
            found.update(run)

    for i, r in enumerate(rows):
        if skip and i in skip:
            continue
        if (r.block.kind == "paragraph" and 1 <= r.words <= 3 and not r.block.link_ratio
                and r.block.region not in {"nav", "header", "footer", "aside"}
                and not {"navigation", "link_heavy", "interface"}.intersection(r.flags)
                and (not run or rows[run[-1]].block.region == r.block.region)):
            run.append(i)
            continue
        close()
        run = []
    close()
    return found


_TAIL_WORD = re.compile(r"\w+")


def _banner_variants(rows: list[_Observed], skip: Container[int] | None) -> set[int]:
    """Copies of one notice for different countries, printed one after another.

    A shop banner may hold a slide for every market, such as "Free standard
    shipping on orders 65€ or more. For more information on shipping rates
    and timelines, please visit our international page", once per currency.
    At least four paragraphs within a run of nearby rows outside a declared
    main or article container, with no heading between them, whose last
    eight words are the same are variants of one banner, and they are not
    the page's text.
    """
    order = [i for i in range(len(rows)) if not (skip and i in skip)]
    tails: dict[tuple[str, ...], list[int]] = {}
    found: set[int] = set()

    def close(group: list[int]) -> None:
        if len(group) >= 4:
            found.update(group)

    last: dict[tuple[str, ...], int] = {}
    for k, i in enumerate(order):
        r = rows[i]
        if r.block.kind != "paragraph" or r.block.region in _MAIN or r.words < 10:
            continue
        words = tuple(w.casefold() for w in _TAIL_WORD.findall(r.block.text))
        if len(words) < 10:
            continue
        tail = words[-8:]
        group = tails.get(tail)
        # Variants sit together: at most three other rows apart, in one region and with no
        # heading between them, so templated sections of a report are never variants.
        if group and (k - last[tail] > 4 or rows[group[-1]].block.region != r.block.region
                      or any(rows[order[j]].block.kind == "heading" for j in range(last[tail] + 1, k))):
            close(group)
            group = None
        if not group:
            group = tails[tail] = []
        group.append(i)
        last[tail] = k
    for group in tails.values():
        close(group)
    return found


def _main_span(rows: list[_Observed], skip: Container[int] | None = None) -> tuple[int, int] | None:
    """Maximum-sum contiguous span of prose anchors, in one linear pass."""
    score = peak = 0
    start = 0
    span = None
    lessons = _lesson_lists(rows, skip)
    cards = _card_links(rows, skip) | lessons | _tab_labels(rows, skip) | _name_grid(rows, skip)
    features = (_feature_list(rows, skip) | {i for i in _field_entries(rows, skip) if not rows[i].dense}
                | {i for i in _feature_grid(rows, skip) if not rows[i].dense})
    reviews = _review_section(rows, skip)
    ticker = _ticker(rows, skip)
    banners = _banner_variants(rows, skip)
    # Sentence items count only in runs: a lone description between metadata lines is a card.
    sentence_items = {i for i in range(len(rows)) if _sentence_item(rows[i]) and not (skip and i in skip)
                      and any(0 <= j < len(rows) and _sentence_item(rows[j])
                              and rows[j].block.region == rows[i].block.region for j in (i - 1, i + 1))}
    # A run right after a short fully linked line, such as a photo credit under a section
    # heading, is a guide section; guide recovery continues the text into it instead.
    for i in sorted(sentence_items):
        if i - 1 not in sentence_items:
            run = range(i, next(k for k in range(i, len(rows) + 1) if k not in sentence_items))
            before = rows[i - 1] if i else None
            if (before is not None and before.block.kind == "paragraph" and before.block.link_ratio >= 0.9
                    and before.words <= 12):
                sentence_items.difference_update(run)
    # A page's own table of contents names its linked section headings.
    contents = {r.block.text.strip().casefold() for r in rows
                if "navigation" in r.flags and r.block.kind == "list" and 1 <= r.words <= 10}
    for i, r in enumerate(rows):
        if skip and i in skip:
            continue
        if i in reviews:
            # Buyer reviews are never the main text of a product page.
            weight = -4
        elif i in banners:
            # Market copies of one banner interrupt the page like a box.
            weight = -2
        elif i in ticker:
            weight = 0
        elif i in features:
            weight = 1
        elif i in sentence_items:
            # A list of full sentences, such as the steps of a service, is prose in list form.
            weight = 2
        elif r.dense:
            weight = min(8, 2 + len(r.block.text) // 65)
            if r.block.region in _MAIN:
                weight += 3
        elif any(k in r.flags for k in ("navigation", "link_heavy", "interface")):
            # One short inline box between two prose paragraphs, such as a
            # single related link, interrupts the article without ending it.
            # Linked code, such as a class name heading its own entry, is still code.
            weight = (0 if i in cards or r.block.kind == "code" or _inline_box(rows, i, skip)
                      or _linked_step(rows, i, skip) else -4)
            if weight and (_section_anchor(rows, i, skip) or (r.block.kind == "heading" and r.block.region in _MAIN
                                                                and r.block.text.strip().casefold() in contents)):
                weight = -1
            elif (weight and r.block.region in _MAIN and r.block.kind == "paragraph" and r.words <= 10
                  and _LEARN_MORE.match(r.block.text.strip()) and i > 0 and rows[i - 1].dense
                  and rows[i - 1].block.region == r.block.region):
                # "Learn more about Git in Visual Studio" closes the feature paragraph above it.
                weight = -1
        elif (r.block.region in _MAIN or r.block.kind in _STRUCTURE
              or (r.block.article and r.block.article.small_print == "photo")):
            # A run of corroborated image labels should not split surrounding prose.
            weight = 0
        elif _step_label(rows, i, skip):
            weight = 0
        else:
            weight = -1
        if score <= 0:
            score, start = 0, i
        score += weight
        if score > peak:
            peak, span = score, (start, i)
    if span is None or span[0] == span[1]:
        return None
    if (whole := _plain_page(rows, skip, span)) is not None:
        return whole
    # Keep short lead-ins, captions and contiguous lists attached to the
    # article. Do not let unrelated widgets extend its boundary indefinitely.
    first, last = span
    for step, edge in ((-1, first), (1, last)):
        i = edge + step
        distance = 0
        crossed = False
        while 0 <= i < len(rows):
            if skip and i in skip:
                i += step
                continue
            distance += 1
            row = rows[i]
            if row.block.region != rows[edge].block.region or (i in reviews and edge not in reviews):
                break
            anchor = step == 1 and row.block.kind == "heading" and (
                _section_anchor(rows, i, skip) or row.block.text.strip().casefold() in contents)
            if ({"interface", "link_heavy", "corrupt"}.intersection(row.flags) and i not in cards and not anchor
                    and row.block.kind != "code"
                    and not ("link_heavy" in row.flags and "interface" not in row.flags and _linked_step(rows, i, skip))):
                break
            if i in cards or anchor:
                # A card title continues the run of cards it belongs to.
                distance = 0
            if i in ticker:
                i += step
                continue
            if row.block.kind not in _STRUCTURE and i not in lessons and not (step == 1 and _step_label(rows, i, skip)):
                # Lesson group labels and image labels of a tutorial index do not end it.
                if step == 1 and not crossed and _labels_steps(rows, i, skip):
                    # One short label line, such as recipe times, before unlinked steps.
                    crossed = True
                    distance = 0
                elif step == 1 and _colon_lead(rows, i, skip):
                    # "Our primary goals are:" introduces the list that follows it.
                    distance = 0
                elif "no_terminal" in row.flags or distance > 2:
                    break
            if step == 1:
                last = i
            else:
                first = i
            i += step
    return _sibling_sections(rows, skip, (first, _repeated_items(rows, first, last, skip)))


def _colon_lead(rows: list[_Observed], i: int, skip: Container[int] | None) -> bool:
    """An unlinked paragraph of at most twenty words ending with a colon, right before two list sentences."""
    row = rows[i]
    if (row.block.kind != "paragraph" or not 2 <= row.words <= 20 or row.block.link_ratio or row.masks
            or not row.block.text.rstrip().endswith((":", "："))):
        return False
    items = []
    for j in range(i + 1, len(rows)):
        if skip and j in skip:
            continue
        r = rows[j]
        if r.block.kind != "list" or r.block.region != row.block.region:
            break
        items.append(r)
        if len(items) == 2:
            break
    return len(items) == 2 and all(
        r.words >= 6 and not r.block.link_ratio and not {"interface", "link_heavy"}.intersection(r.flags)
        for r in items)


def _labels_steps(rows: list[_Observed], i: int, skip: Container[int] | None) -> bool:
    """A short paragraph followed by at least three unlinked list items, two of them sentences."""
    row = rows[i]
    if (row.block.kind != "paragraph" or row.words > 12 or row.block.link_ratio or row.masks
            or row.block.text.rstrip().endswith((":", "："))):
        # A lead-in ending with a colon belongs to the closing list rule.
        return False
    items = sentences = 0
    for j in range(i + 1, len(rows)):
        if skip and j in skip:
            continue
        r = rows[j]
        if r.block.region != row.block.region or r.block.kind not in {"heading", "list", "code"}:
            break
        if r.block.kind == "code":
            # A code sample between steps, as in a programming quickstart.
            continue
        if r.block.link_ratio or {"interface", "link_heavy", "corrupt"}.intersection(r.flags):
            break
        if r.block.kind == "list":
            items += 1
            # A step that introduces its code sample ends with a colon.
            sentences += r.words >= 4 and ("no_terminal" not in r.flags
                                           or (r.words >= 6 and r.block.text.rstrip().endswith((":", "："))))
    return items >= 3 and sentences >= 2


def _delimiter_key(r: _Observed) -> str | None:
    b = r.block
    if (b.kind == "paragraph" and 2 <= r.words <= 6
            and ("link_heavy" in r.flags or "interface" in r.flags or (b.article and b.article.controls))):
        return f"{b.region}\0{' '.join(b.text.split()).casefold()}"
    return None


def _sentence(r: _Observed, region: str) -> bool:
    return (r.block.region == region and r.words >= 4 and "no_terminal" not in r.flags
            and not r.block.link_ratio and r.block.kind in {"paragraph", "quote"})


def _repeated_items(rows: list[_Observed], first: int, last: int, skip: Container[int] | None) -> int:
    """Extend a span across sibling items, such as forum posts, that end with the same controls.

    The same short control row repeats at least three times in one region, and
    every item before each occurrence has a complete sentence in that region.
    The span must already hold one occurrence with a sentence on both sides.
    """
    keys = [None if skip and i in skip else _delimiter_key(r) for i, r in enumerate(rows)]
    seen: dict[str, list[int]] = {}
    for i, k in enumerate(keys):
        if k is not None:
            seen.setdefault(k, []).append(i)
    for positions in seen.values():
        if len(positions) < 3:
            continue
        region = rows[positions[0]].block.region
        bounds = [-1, *positions]
        items = [[rows[j] for j in range(bounds[n] + 1, bounds[n + 1]) if not (skip and j in skip)]
                 for n in range(len(positions))]
        # Only the first item may begin before the region, for example after a title.
        if not all(any(_sentence(r, region) for r in item) for item in items):
            continue
        if not all(r.block.region == region for item in items[1:] for r in item):
            continue
        inside = [n for n, p in enumerate(positions) if first <= p < last and n + 1 < len(positions)
                  and any(_sentence(rows[j], region) for j in range(p + 1, min(last, positions[n + 1]) + 1))
                  and any(_sentence(rows[j], region) for j in range(max(first, bounds[n] + 1), p))]
        if inside:
            last = max(last, positions[-1])
    return last


def _baseline(r: _Observed) -> Decision:
    """Fixed, sequential filter. A transparent control, not an industry clone."""
    for flag in ("peripheral", "link_heavy", "interface", "repetitive",
                 "symbol_heavy", "short", "no_terminal"):
        if flag in r.flags:
            return r.decide("drop", flag)
    return r.decide("keep", "passes_rules")


def _combined(r: _Observed, *, inside: bool, outside: bool) -> Decision:
    b, f = r.block, set(r.flags)
    # Multiple symptoms of the same issue count once. Evidence context is
    # explicit so alternative policies can be compared without relabelling.
    if b.kind == "code":
        if b.region in {"aside", "header"}:
            return r.decide("review", "peripheral_code")
        return r.decide("keep", "code_block")
    if "interface" in f and (r.words <= 6 or "link_heavy" in f or "peripheral" in f):
        return r.decide("drop", "ui_text")
    if "link_heavy" in f and ("peripheral" in f or b.link_ratio > 0.9 or outside):
        if b.region in _MAIN and b.kind in _STRUCTURE:
            return r.decide("review", "linked_structure")
        return r.decide("drop", "link_collection")
    if ("mathml" in f and b.literal_spans == ((0, len(b.text)),) and not outside
            and not f.intersection({"interface", "link_heavy", "peripheral"})):
        return r.decide("keep", "math_expression")
    if "repetitive" in f and b.notation:
        return r.decide("review", "math_repetition")
    if "repetitive" in f and "short" not in f:
        return r.decide("review" if b.kind in _STRUCTURE else "drop", "loop")
    if "agreement_hint" in f:
        return r.decide("review", "check_english")
    if "symbol_heavy" in f and b.kind not in _STRUCTURE:
        return r.decide("review", "check_symbols")
    if outside:
        return r.decide("review", "detached_from_body")
    supported = inside or b.region in _MAIN
    groups = []
    if "peripheral" in f:
        groups.append("position")
    if "link_heavy" in f or "interface" in f:
        groups.append("web_ui")
    if b.kind not in _STRUCTURE and "short" in f and "no_terminal" in f:
        groups.append("fragment")
    if {"symbol_heavy", "repetitive"} & f:
        groups.append("noise")
    if len(groups) >= 2:
        return r.decide("drop", *groups)
    if "web_ui" in groups or "peripheral" in f:
        return r.decide("review", *groups)
    if b.kind in _STRUCTURE:
        return r.decide("keep", "structured")
    if "fragment" in groups and not supported:
        return r.decide("review", "isolated_fragment")
    return r.decide("keep", "prose" if r.dense else "context")


def _local_repetition(rows: list[_Observed], i: int, span: tuple[int, int],
                      blocked: set[int]) -> str:
    """A box rule or one extended letter should not cost an entire paragraph."""
    row = rows[i]
    b, t = row.block, row.block.text
    m = b.article
    if (not m or not (m.main or m.scope) or b.region not in {"article", "main"} or b.kind != "paragraph"
            or b.literal_spans or b.math_images or b.notation or m.hint or m.figure or m.widget or m.interactive
            or m.paper or m.publication or m.box or b.link_ratio >= 0.2 or i in blocked
            or row.masks or len(t) > 4096 or row.words < 20 or set(row.flags) - {"repetitive", "no_terminal"}
            or mask(t)[1]):
        return ""
    for step in (-1, 1):
        for offset in range(1, 4):
            j = i + step * offset
            if not span[0] <= j <= span[1] or j in blocked:
                return ""
            x, other = rows[j].block, rows[j].block.article
            if (not other or (x.region, other.main, other.scope) != (b.region, m.main, m.scope)
                    or x.kind not in {"heading", "paragraph"} or x.link_ratio >= 0.25 or other.hint
                    or other.interactive or other.widget or other.figure or rows[j].masks):
                return ""
            if rows[j].dense and (not rows[j].flags or (
                rows[j].flags == ("no_terminal",) and rows[j].words >= 25
            )):
                break
            if rows[j].words > 18 or set(rows[j].flags) - {"short", "no_terminal"}:
                return ""
        else:
            return ""
    words = folded_words(t, _WORDS)
    if len(set(words)) < len(words) * 0.6:
        return ""
    if (t.startswith("┌─") and t.endswith("─┘") and "┐" in t and "└" in t and t.count("│") >= 4
            and not b.link_ratio and t.count("─") >= 16):
        if "───────" in t and all(match[1] == "─" for match in _REPEAT.finditer(t)):
            return "text_diagram"
    if row.flags != ("repetitive",) or row.words < 25:
        return ""
    match = _REPEAT.search(t)
    if (not match or not match[1].isalpha() or len(match[0]) > 10
            or match.start() == 0 or match.end() == len(t) or not t[match.start() - 1].isalpha()
            or not t[match.end()].isalpha() or _REPEAT.search(t, match.end())):
        return ""
    return "extended_letter"


def _unresolved_loop(d: Decision) -> Decision:
    """Keep uncertain evidence together when the structural gate still rejects it."""
    if (d.block.literal_spans or any(c in d.block.text for c in '"“”\x60')
            or protect_literals(d.block.text, ()) != d.block.text):
        reason = "protected_loop"
    elif d.masks:
        reason = "masked_loop"
    else:
        reason = loop_review_reason(d.block.text)
        if reason is None:
            return d
    return replace(d, action="review", reasons=(reason,))


def english_spans(block: Block) -> Iterator[ReviewSpan]:
    """Group all English rule hits for a sentence before deciding how to use them."""
    findings = inspect_english(block.text, literal_spans=block.literal_spans)
    for (left, right), group in groupby(findings, key=lambda x: (x.start, x.end)):
        yield ReviewSpan(left, right, tuple(hit.rule for hit in group))


def _review_prose(d: Decision, *, english: bool, repeats: bool,
                  inside: bool, outside: bool) -> Decision:
    # Only the repetition gate can be reconsidered. Never restore invalid text,
    # navigation, duplicate blocks, or material already sent to structural review.
    recover = repeats and d.reasons == ("loop",)
    if d.block.kind != "paragraph" or (d.action != "keep" and not recover):
        return d
    block = d.block
    regions = list(english_spans(block)) if english else []
    reasons = ["english_review"] if regions else []
    if repeats:
        copies = inspect_repetition(
            block.text, literal_spans=block.literal_spans,
            excluded=frozenset((s.start, s.end) for s in regions),
        )
        if recover and not copies:
            return _unresolved_loop(d)
        if copies:
            reasons.append("repeat_review")
            regions.extend(ReviewSpan(c.start, c.end, (c.rule,), c.source_start, c.source_end)
                           for c in copies)
            regions.sort(key=lambda s: s.start)
    if not regions:
        return d
    signals = tuple(dict.fromkeys(rule for span in regions for rule in span.rules))
    partial = replace(d, action="partial", reasons=tuple(reasons),
                      evidence=d.evidence + signals, review_spans=tuple(regions))
    if recover:
        # Recheck the residual prose. Keep the original masked block and offsets
        # for auditing. The temporary view is only used for structural signals.
        view = replace(block, text=partial.kept_text, literal_spans=())
        row = _observe(view, False, legacy_agreement=not english)
        if _combined(row, inside=inside, outside=outside).action != "keep":
            return _unresolved_loop(d)
        partial = replace(partial, reasons=partial.reasons + ("recovered_loop",))
    return partial if partial.kept_text else replace(partial, action="review")


def _page_article(blocks: list[Block], mask_contacts: bool, english: bool) -> list[Block]:
    """Require two distinct prose anchors after masking, before admitting a wrapper."""
    anchors = set()
    for block in blocks:
        mark = block.article
        if (not mark or not mark.page_form or mark.hint or block.kind != "paragraph"
                or block.region != "form"):
            continue
        row = _observe(replace(block, region="article"), mask_contacts, legacy_agreement=not english)
        if row.dense and _combined(row, inside=True, outside=False).action == "keep":
            anchors.add(row.block.text)
            if len(anchors) == 2:
                return [
                    replace(b, region="article")
                    if b.region == "form" and b.article and b.article.page_form else b
                    for b in blocks
                ]
    return blocks


_MATH_ABBREVIATION = re.compile(r"\b(?:eqs?|figs?|refs?|nos?|vols?|pp|approx|cf|resp|incl|excl|et al)\.$", re.I)


def _formula_review(d: Decision, sentences: bool) -> Decision:
    """Exclude every detected gap. Only narrow a hold when all positions are reliable."""
    b = d.block
    if not b.math_images or d.action not in {"keep", "partial"}:
        return d
    whole = replace(d, action="review", reasons=("math_image_gap",), review_spans=())
    offsets = b.math_image_offsets
    if (not sentences or d.action != "keep" or b.kind != "paragraph" or d.masks
            or b.region not in {"body", "main", "article"} or b.link_ratio >= 0.35
            or not 1 <= len(offsets) == b.math_images <= 64 or len(b.text) > 32768
            or any(type(x) is not int or not 0 <= x <= len(b.text) for x in offsets)
            or tuple(sorted(offsets)) != offsets):
        return whole
    text = protect_literals(b.text, b.literal_spans)
    spans = []
    pos = 0
    for start, end in sentence_ranges(text, include_closing_quotes=True):
        if offsets[pos] > end:
            continue
        if offsets[pos] < start or (offsets[pos] == end and end < len(text)):
            return whole  # Between sentences, either neighbor could be incomplete.
        if ((start and _MATH_ABBREVIATION.search(text[max(0, start-20):start].rstrip()))
                or (end < len(text) and _MATH_ABBREVIATION.search(text[max(0, end-20):end]))):
            return whole  # A scientific abbreviation can resemble a sentence boundary.
        spans.append(ReviewSpan(start, end, ("math_image_sentence",)))
        while pos < len(offsets) and offsets[pos] < end:
            pos += 1
        if pos < len(offsets) and offsets[pos] == end:
            if end < len(text):
                return whole
            pos = len(offsets)
        if pos == len(offsets):
            break
    if pos != len(offsets):
        return whole
    partial = replace(d, action="partial", reasons=("math_image_sentence",), review_spans=tuple(spans))
    runs = list(partial.retained_ranges())
    if not runs or any(len(_WORDS.findall(b.text[a:z])) < 6 for a, z in runs):
        return whole
    return partial


def filter_blocks(blocks: list[Block], *, mode: str = "combined",
                  mask_contacts: bool = True, web: bool = False,
                  review_repeats: bool = False, review_noise: bool = False,
                  wrapped_prose: bool = False, review_math_images: bool = False,
                  review_math_sentences: bool = False) -> Result:
    """Return decisions in input order. Only kept text reaches Result.text."""
    if mode not in MODES:
        raise ValueError(f"mode must be one of {', '.join(MODES)}")
    if review_math_images and review_math_sentences:
        raise ValueError("Choose whole blocks or individual sentences for math image review")
    if (review_math_images or review_math_sentences) and mode == "baseline":
        raise ValueError("Math image review requires combined or english mode")
    article = web and mode != "baseline" and any(b.article for b in blocks)
    if article:
        blocks = _page_article(blocks, mask_contacts, mode == "english")
    noise = {}
    if review_noise:
        blocks, noise = separate_noise(blocks, wrapped_prose=wrapped_prose and not web)
    rows = [_observe(b, mask_contacts, legacy_agreement=mode != "english") for b in blocks]
    for index in noise:
        rows[index] = replace(rows[index], dense=False)
    result = _decide(rows, noise, mode, web, review_repeats, article)
    if article:
        result = _drop_controls(result)
    if not (review_math_images or review_math_sentences):
        return result
    # Apply this hold after selection. Removing the last body paragraph
    # must not trigger fallback selection or restore an unrelated copy.
    decisions = tuple(_formula_review(d, review_math_sentences) for d in result.decisions)
    return replace(result, decisions=decisions)


# Question and answer sites sign each post with its action, time and a linked user.
_POST_SIGNATURE = re.compile(
    r"(?:asked|answered|edited|modified|sordu|yanıtladı|düzenlendi) "
    r"(?:\w{3,9}\.? \d{1,2}(?:, \d{4})?|\d{1,2} \w{3,9}\.?(?: \d{4})?|\d+ (?:\w+ )?ago|yesterday|dün)\b", re.I,
)
# Single action words that never carry article text when they are a button.
_BUTTON_WORDS = frozenset({
    "share", "tweet", "print", "subscribe", "comment", "comments", "email",
    "paylaş", "yazdır", "abone ol", "yorum yap", "yorumlar",
    "compartir", "imprimir", "partager", "imprimer", "teilen", "drucken",
})


# Buttons and badges printed on every card of a shop or job grid.
_CARD_BUTTONS = frozenset({
    "quick view", "quickview", "quick view compare", "add to cart", "add to bag", "add to basket",
    "select options", "choose options", "apply now", "sponsored", "qty", "quantity",
    "sepete ekle", "hızlı bakış", "hemen başvur", "sponsorlu", "shop now", "view wishlist", "hemen al",
})
# A social media handle, alone or behind "Follow".
_HANDLE = re.compile(r"(?:follow (?:us )?(?:on \w+ )?)?@[\w.]{2,30}", re.I)


def _drop_controls(result: Result) -> Result:
    """Remove kept interface clusters after every structural rule has run.

    A kept paragraph goes when at least two of its words and all of them come
    from buttons, options or labels, when it is a short control cluster with
    other words and no sentence, or when it is a short question answered only by
    an adjacent row of buttons. A single button word needs other evidence.
    Earlier rules never see these changes, so their evidence is unchanged.
    """
    ds = list(result.decisions)
    n = len(ds)

    def mark(d: Decision) -> ArticleMark | None:
        return d.block.article

    def kept_paragraph(d: Decision) -> bool:
        return d.action == "keep" and d.block.kind == "paragraph" and d.reasons in {("context",), ("prose",)}

    def drop(i: int, evidence: str) -> None:
        ds[i] = replace(ds[i], action="drop", reasons=("ui_text",), evidence=(*ds[i].evidence, evidence))

    changed = False
    for i, d in enumerate(ds):
        m = mark(d)
        if not m or not m.interactive or not kept_paragraph(d):
            continue
        words = word_count(d.block.text)
        if m.controls and words >= 2:
            # A single button word, such as a lone copy action, needs other evidence.
            drop(i, "controls_only")
        elif m.controls and d.block.text.replace("İ", "i").casefold().strip(" :") in _BUTTON_WORDS:
            drop(i, "button_label")
        elif m.controls and d.block.text.replace("İ", "i").casefold() in COPY_LABELS and any(
                0 <= j < n and ds[j].block.kind == "code" and ds[j].action == "keep" for j in (i - 1, i + 1)):
            drop(i, "copy_beside_code")
        elif not m.controls and 2 <= words <= 12 and not _STOP.search(d.block.text):
            drop(i, "control_cluster")
        else:
            continue
        changed = True
    for i, d in enumerate(ds):
        if (kept_paragraph(d) and 0 < d.block.link_ratio < 1 and word_count(d.block.text) <= 12
                and not _STOP.search(d.block.text) and _POST_SIGNATURE.match(d.block.text)):
            drop(i, "post_signature")
            changed = True
    for i in range(n - 1):
        d, after = ds[i], ds[i + 1]
        m = mark(after)
        if (kept_paragraph(d) and d.block.text.rstrip().endswith("?") and word_count(d.block.text) <= 8
                and m and m.controls and word_count(after.block.text) <= 4
                and after.block.region == d.block.region):
            drop(i, "feedback_prompt")
            changed = True
    for i in _item_headers(ds):
        ds[i] = replace(ds[i], action="review", reasons=("item_header",))
        changed = True
    for i in _reading_list(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "reading_list"))
        changed = True
    for i in _card_titles(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "card_title"))
        changed = True
    for i in _teaser_cards(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "teaser_card"))
        changed = True
    for i in _customer_reviews(ds):
        ds[i] = replace(ds[i], action="review", reasons=("customer_reviews",))
        changed = True
    for i in _linked_tables(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "linked_table"))
        changed = True
    for i in _toc_headings(ds) + _linked_entries(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "named_section"))
        changed = True
    for i in _resource_links(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "resource_link"))
        changed = True
    for i in _grid_names(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "grid_name"))
        changed = True
    for i in _linked_terms(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "linked_term"))
        changed = True
    for i in _category_index(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "category_index"))
        changed = True
    for i in _cited_items(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "cited_item"))
        changed = True
    for i in _lesson_links(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "lesson_link"))
        changed = True
    for i in _card_bylines(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "card_byline"))
        changed = True
    for i in _headline_paragraphs(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "headline"))
        changed = True
    for i in _linked_cards(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "linked_card"))
        changed = True
    for i in _card_subtitles(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "card_subtitle"))
        changed = True
    for i in _ranked_lists(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "ranked_list"))
        changed = True
    for i in _pattern_continuation(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("prose",), evidence=(*ds[i].evidence, "pattern_continuation"))
        changed = True
    for i in _repeated_titles(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "section_title"))
        changed = True
    for i in _headed_lists(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "headed_list"))
        changed = True
    for i in _list_continuation(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("prose",), evidence=(*ds[i].evidence, "list_continuation"))
        changed = True
    for i in _repeated_labels(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "repeated_label"))
        changed = True
    for i in _priced_items(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "priced_item"))
        changed = True
    for i in _thread_posts(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("prose",), evidence=(*ds[i].evidence, "thread_post"))
        changed = True
    for i in _sibling_posts(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("prose",), evidence=(*ds[i].evidence, "sibling_post"))
        changed = True
    for i in _sibling_cards(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "sibling_card"))
        changed = True
    for i in _listing_body(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "listing_body"))
        changed = True
    for i in _category_paths(ds):
        drop(i, "category_path")
        changed = True
    # An ownership notice can run past the length the interface patterns check.
    for i, d in enumerate(ds):
        if d.action == "keep" and d.block.kind == "paragraph" and _OWNER.match(d.block.text):
            drop(i, "ownership_notice")
            changed = True
    # Post headers go last: the thread rules above read them as post boundaries.
    for i, d in enumerate(ds):
        if d.action == "keep" and (_POST_HEADER.fullmatch(d.block.text.strip())
                                   or _MEMBER_FIELD.fullmatch(d.block.text.strip())):
            drop(i, "post_header")
            changed = True
    for i in _remainder(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "remainder"))
        changed = True
    for i in _template_headings(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "template_heading"))
        changed = True
    for i in _linked_titles(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "linked_title"))
        changed = True
    for i in _table_runs(ds):
        ds[i] = replace(ds[i], action="keep", reasons=("structured",), evidence=(*ds[i].evidence, "table_run"))
        changed = True
    return replace(result, decisions=tuple(ds)) if changed else result


_OWNER = re.compile(r"this (?:web ?)?site is (?:owned and operated|operated|owned) by\b", re.I)
# A forum post header: author, date and post number, "Brian October 9, 2025, 2:18pm 6".
# A member's post count beside each post: "Posts: 1,077".
_MEMBER_FIELD = re.compile(r"posts: \d[\d,.]*", re.I)
_POST_HEADER = re.compile(
    r"[\w.-]{1,40} (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w* \d{1,2}, \d{4}, "
    r"\d{1,2}:\d{2} ?[ap]m(?: \d{1,5})?", re.I)
# "Travel Gear / On Sale / Outdoor Gear": linked labels joined by slashes.
_PATH = re.compile(r"[^/]{1,30}(?: / [^/]{1,30}){2,}")


def _category_paths(ds: list[Decision]) -> list[int]:
    """Linked category paths repeated on the cards of a grid.

    A shop grid can print each item's categories as "Gear / On Sale /
    Outdoor". At least three kept, mostly linked lines of three or more short
    labels joined by slashes are tags of the cards, not their text.
    """
    found = [i for i, d in enumerate(ds)
             if d.action == "keep" and d.block.kind in {"list", "paragraph"} and d.block.link_ratio > 0.8
             and _PATH.fullmatch(d.block.text.strip())
             and all(1 <= word_count(part) <= 4 for part in d.block.text.split(" / "))]
    return found if len(found) >= 3 else []


_BARE_NUMBER = re.compile(r"#\s?\d{1,5}")
_POST_BY = re.compile(r"(?:post|posted|by)\s+(?:by\s+)?\S.{0,40}?\s+»\s+\S.{3,40}", re.I)
# "#3", or "#3 · Aug 7, 2023" where the permalink carries the post date.
_POST_NUMBER = re.compile(r"#\s?(\d{1,5})(?:\s*[·•|–-]\s*[^#]{1,40})?")


def _toc_headings(ds: list[Decision]) -> list[int]:
    """Linked section headings that the page's own table of contents names.

    A guide links each section heading to itself and lists the same titles
    in a table of contents beside the text. A linked heading in the main
    column whose title is such an entry, with a kept block right after it,
    is the section's heading.
    """
    contents = {d.block.text.strip().casefold() for d in ds
                if d.reasons == ("navigation",) and d.block.kind == "list" and 1 <= word_count(d.block.text) <= 10}
    return [i for i, d in enumerate(ds[:-1])
            if d.action == "review" and d.reasons == ("linked_structure",) and d.block.kind == "heading"
            and d.block.region in _MAIN and d.block.text.strip().rstrip("¶§#").strip().casefold() in contents
            and ds[i + 1].action == "keep" and ds[i + 1].block.region == d.block.region]


def _linked_entries(ds: list[Decision]) -> list[int]:
    """Linked entry titles, each with its own description, after kept text.

    A module list prints "Get Docker Desktop" as a link and "This concept
    page will teach you ..." below it. At least three such pairs in a row in
    the main column, opened by a kept block or a heading, are kept together.
    """
    found = []
    i = 0
    while i < len(ds):
        pairs = []
        j = i
        while j + 1 < len(ds):
            title, text = ds[j], ds[j + 1]
            if not (title.action == "review" and title.reasons == ("linked_structure",) and title.block.kind == "list"
                    and title.block.region in _MAIN and word_count(title.block.text) <= 8
                    and text.action == "review" and text.reasons == ("detached_from_body",)
                    and text.block.kind == "list" and text.block.region == title.block.region
                    and not text.block.link_ratio and word_count(text.block.text) >= 6
                    # A quoted customer comment under each link is a review, not a description.
                    and not text.block.text.lstrip().startswith(('"', "“", "‘", "'", "«"))):
                break
            pairs += [j, j + 1]
            j += 2
        opened = i > 0 and (ds[i - 1].action == "keep" or ds[i - 1].block.kind == "heading")
        if len(pairs) >= 6 and opened:
            found += pairs
            i = j
        else:
            i += 1
    return found


def _resource_links(ds: list[Decision]) -> list[int]:
    """Bare links inside a kept list of linked resources.

    A wiki resource page lists articles as "Performance Tuning by Frank
    Wiles", partly linked and kept, with some entries that are nothing but a
    link, "Using EXPLAIN". A run of such bare linked items between kept list
    items or headings of the same region, with a kept partly linked item on
    at least one side, belongs to the list. The page needs at least five
    kept partly linked items.
    """
    def resource(d: Decision) -> bool:
        return d.action == "keep" and d.block.kind == "list" and d.block.link_ratio > 0.3

    if sum(resource(d) for d in ds) < 5:
        return []
    found = []
    i = 0
    while i < len(ds):
        d = ds[i]
        if not (d.action == "review" and d.reasons == ("linked_structure",) and d.block.kind == "list"
                and word_count(d.block.text) <= 8):
            i += 1
            continue
        j = i
        while (j < len(ds) and ds[j].action == "review" and ds[j].reasons == ("linked_structure",)
               and ds[j].block.kind == "list" and ds[j].block.region == d.block.region
               and word_count(ds[j].block.text) <= 8):
            j += 1
        before, after = (ds[i - 1] if i else None), (ds[j] if j < len(ds) else None)
        sides = [x for x in (before, after) if x is not None and x.block.region == d.block.region
                 and x.action == "keep" and x.block.kind in {"list", "heading"}]
        if len(sides) == 2 and any(resource(x) for x in sides):
            found.extend(range(i, j))
        i = j
    return found


def _linked_terms(ds: list[Decision]) -> list[int]:
    """Linked chapter titles and glossary terms set between kept text.

    A guide names each chapter or glossary term in a short link, "Keyword
    Research" below its chapter number "/03", or "Backlinks:", with its kept
    description right below. At least four such links in one region are the
    guide's own titles.
    """
    found: dict[str, list[int]] = {}
    for i in range(1, len(ds) - 1):
        d, before, after = ds[i], ds[i - 1], ds[i + 1]
        b = d.block
        if (d.action == "drop" and d.reasons == ("link_collection",) and b.kind == "paragraph"
                and 1 <= word_count(b.text) <= 6 and b.link_ratio >= 0.9
                and not b.text.rstrip().endswith(("→", "»", "›", ">", "↗"))
                and not _UI.match(b.text) and b.text.replace("İ", "i").casefold().strip(" :") not in _CARD_BUTTONS
                and before.action == "keep" and before.block.region == b.region
                and after.action == "keep" and after.block.region == b.region and after.block.kind == "paragraph"
                and not after.block.link_ratio and word_count(after.block.text) >= 5
                and (b.text.rstrip().endswith((":", "：")) or _CHAPTER.fullmatch(before.block.text.strip()))):
            found.setdefault(b.region, []).append(i)
    return [i for items in found.values() if len(items) >= 4 for i in items]


# A chapter number printed above its title: "/01", "02", "Chapter 3".
_CHAPTER = re.compile(r"(?:/|#|chapter |part |bölüm )?\d{1,2}[.):]?", re.I)


def _category_index(ds: list[Decision]) -> list[int]:
    """The category tiles of a page that keeps nothing else.

    A shop's top category page can hold only tiles that link to its
    subcategories, "Power Banks (158)", while the products load later. When
    no block of the page is kept, a run of at least three linked headings in
    the main column is all the page has to say.
    """
    if any(d.action == "keep" for d in ds):
        return _named_tiles(ds)
    runs, run = [], []
    for i, d in enumerate(ds):
        if (d.action == "review" and d.reasons == ("linked_structure",) and d.block.kind == "heading"
                and d.block.region in _MAIN and word_count(d.block.text) <= 8):
            run.append(i)
            continue
        if len(run) >= 3:
            runs.append(run)
        run = []
    if len(run) >= 3:
        runs.append(run)
    return [i for run in runs for i in run]


def _named_tiles(ds: list[Decision]) -> list[int]:
    """A long run of category tiles that all share one naming pattern.

    A parts shop lists "iPhone 16 Parts", "iPhone 15 Parts" and so on as
    linked tiles below its introduction. At least six consecutive linked
    headings in the main column, all of up to six words and all beginning
    and ending with the same word, name the categories the page is about.
    Headlines and card titles do not repeat their first and last words.
    """
    found, run = [], []

    def close() -> None:
        words = [ds[i].block.text.split() for i in run]
        if len(run) >= 6 and len({w[0].casefold() for w in words}) == 1 and len({w[-1].casefold() for w in words}) == 1:
            found.extend(run)

    for i, d in enumerate(ds):
        if (d.action == "review" and d.reasons == ("linked_structure",) and d.block.kind == "heading"
                and d.block.region in _MAIN and 2 <= word_count(d.block.text) <= 6):
            run.append(i)
            continue
        close()
        run = []
    close()
    return found


def _cited_items(ds: list[Decision]) -> list[int]:
    """Reading list entries that name their authors beside the linked title.

    A course page lists papers and projects as "Ankur Moitra. Algorithmic
    Aspects of Machine Learning" or "Filtered PCA: [Chen-Meka '20]", with the
    title or the citations linked. Such a partly linked list item that
    follows a kept list item or heading, directly or through other such
    items, belongs to the kept list. A page needs at least six of them.
    """
    def cited(d: Decision) -> bool:
        b = d.block
        return (d.action == "review" and d.reasons == ("web_ui",) and b.kind == "list" and 0.4 <= b.link_ratio < 0.9
                and word_count(b.text) >= 5 and bool(_CITED.search(b.text)) and not _UI.match(b.text))

    found = []
    for i, d in enumerate(ds):
        if not cited(d):
            continue
        j = i - 1
        while j >= 0 and cited(ds[j]):
            j -= 1
        if j >= 0 and ds[j].action == "keep" and ds[j].block.kind in {"list", "heading"}:
            found.append(i)
    return found if len(found) >= 6 else []


# An author or label set off from a title: "Ankur Moitra. Algorithmic ...", "Filtered PCA: [".
_CITED = re.compile(r"^[^:.\[\]]{2,80}?(?:[.:] |: \[)\S")


def _grid_names(ds: list[Decision]) -> list[int]:
    """Linked names of a grid, such as supported providers, between two kept blocks of its section.

    At least three consecutive fully linked headings of one to three words in the main column
    must follow a kept, mostly unlinked heading of their region, and the next block of the
    region must be kept too, so the names sit inside the text rather than after it.
    """
    found: list[int] = []
    i = 1
    while i < len(ds):
        head = ds[i - 1]
        region = head.block.region
        j = i
        while (j < len(ds) and ds[j].action != "keep" and ds[j].reasons == ("linked_structure",)
               and ds[j].block.kind == "heading" and ds[j].block.region == region
               and 1 <= word_count(ds[j].block.text) <= 3 and ds[j].block.link_ratio >= 0.9):
            j += 1
        if (j - i >= 3 and head.action == "keep" and head.block.kind == "heading" and region in _MAIN
                and head.block.link_ratio < 0.5 and j < len(ds) and ds[j].action == "keep"
                and ds[j].block.region == region):
            found.extend(range(i, j))
        i = max(j, i + 1)
    return found


def _lesson_links(ds: list[Decision]) -> list[int]:
    """Lesson links listed under the kept topic headings of a tutorial index.

    A tutorial index names each topic in a kept heading and lists its
    lessons as links right below. When at least four kept headings in one
    region are each followed by a run of two or more short linked list items
    that ends at the next kept heading, and the region also keeps two prose
    paragraphs, the lists are the index itself. A shop's category blocks
    carry no such prose. In such a region, a run that a kept prose sentence
    opens or closes, such as the lessons of one subtopic, belongs to it too.
    """
    found: dict[str, list[int]] = {}
    strict: Counter = Counter()

    def opener(d: Decision) -> bool:
        return d.action == "keep" and (d.block.kind == "heading" or d.reasons == ("prose",))

    for i, d in enumerate(ds):
        if not opener(d):
            continue
        j = i + 1
        if d.block.kind == "heading" and j < len(ds) and ds[j].action == "keep" and ds[j].block.kind == "paragraph":
            j += 1
        run = []
        # One lesson title that reads like a control, such as "Precision, Recall and F1-Score",
        # may sit among the others.
        while (j < len(ds) and (ds[j].action, ds[j].reasons) in {("drop", ("link_collection",)),
                                                                 ("review", ("linked_structure",)),
                                                                 ("review", ("web_ui",))}
               and ds[j].block.kind == "list" and ds[j].block.region == d.block.region
               and word_count(ds[j].block.text) <= 12):
            run.append(j)
            j += 1
        controls = sum(ds[k].reasons == ("web_ui",) for k in run)
        if (len(run) - controls >= 2 and controls <= 1 and j < len(ds) and opener(ds[j])
                and ds[j].block.region == d.block.region):
            found.setdefault(d.block.region, []).extend(run)
            strict[d.block.region] += d.block.kind == "heading" and ds[j].block.kind == "heading"
    prose = Counter(d.block.region for d in ds if d.action == "keep" and d.reasons == ("prose",))
    return [i for region, items in found.items() if strict[region] >= 4 and prose[region] >= 2 for i in items]


def _linked_tables(ds: list[Decision]) -> list[int]:
    """Rows of a data table whose cells link to the things they name.

    A list article such as a table of prize winners by year links nearly
    every name. A run of at least ten consecutive table rows in the main
    column, each holding some plain text such as the year, whose nearest main
    block above was kept, is the article's table, not a link collection.
    """
    found = []
    i = 0
    while i < len(ds):
        if not (ds[i].block.kind == "table" and ds[i].block.region in _MAIN):
            i += 1
            continue
        j = i
        while j < len(ds) and ds[j].block.kind == "table" and ds[j].block.region == ds[i].block.region:
            j += 1
        run = [k for k in range(i, j) if ds[k].action != "keep" and ds[k].reasons == ("linked_structure",)
               and ds[k].block.link_ratio < 0.99]
        # Skip a jump menu or a caption between the kept heading and the table.
        k = i - 1
        while k >= 0 and (ds[k].block.region not in _MAIN or ds[k].block.kind == "table"):
            k -= 1
        opened = k >= 0 and ds[k].action == "keep"
        if opened and len(run) >= 10 and len(run) * 2 >= j - i:
            found += run
        i = j
    return found


_BYLINE = re.compile(r"(?:by|yazan|yazar:?)\s+\S.{1,80}", re.I)


def _card_bylines(ds: list[Decision]) -> list[int]:
    """Linked bylines between the kept cards of a story list.

    A story list closes each card with "By Name, Outlet" or "Name, Outlet
    role". When at least three such short lines without a sentence sit
    between a kept summary and the next kept card heading, they belong to the
    cards.
    """
    found = []
    for i in range(1, len(ds) - 1):
        d, before, after = ds[i], ds[i - 1], ds[i + 1]
        b = d.block
        if (d.action != "keep" and d.reasons in {("link_collection",), ("linked_structure",)}
                and b.kind == "paragraph" and word_count(b.text) <= 12
                and (_BYLINE.fullmatch(b.text.strip()) or "," in b.text) and not _STOP.search(b.text)
                and before.action == "keep" and before.block.kind == "paragraph" and before.block.region == b.region
                and after.action == "keep" and after.block.kind == "heading" and after.block.region == b.region
                and {"teaser_card", "card_title"} & set(after.evidence)):
            found.append(i)
    return found if len(found) >= 3 else []


def _card_subtitles(ds: list[Decision]) -> list[int]:
    """Partly linked subtitles under the kept titles of a listing.

    An event or place listing prints a line such as "Tech conference in
    Chicago, Illinois, United States" under each linked title, with the
    places linked. At least five such lines of up to fourteen words, each
    directly under a linked heading in its region that is kept or held as a
    linked title, and all opening with
    the same two unlinked words, describe the cards rather than navigate;
    the titles above them are kept with them.
    """
    found: dict[tuple[str, ...], list[int]] = {}
    for i in range(1, len(ds)):
        d, before = ds[i], ds[i - 1]
        b = d.block
        words = b.text.split()
        if (d.action == "review" and d.reasons == ("web_ui",) and b.kind in {"heading", "paragraph"}
                and 0.4 <= b.link_ratio < 0.95 and 3 <= len(words) <= 14 and not _STOP.search(b.text)
                and (before.action == "keep" or before.reasons == ("linked_structure",))
                and before.block.kind == "heading" and before.block.link_ratio > 0.5
                and before.block.region == b.region):
            found.setdefault(tuple(w.casefold() for w in words[:2]), []).append(i)
    # The title above each subtitle belongs to the same card.
    return sorted({j for group in found.values() if len(group) >= 5 for i in group for j in (i - 1, i)})


def _linked_cards(ds: list[Decision]) -> list[int]:
    """Cards whose whole body is one link: a title, then a description sentence.

    A course or program catalogue may wrap each card, picture, title and
    description, in a single link, so every line is fully linked. Navigation
    never links whole sentences, so a run of at least four cards in one
    declared main or article container, each a fully linked title of three to
    fourteen words without a sentence end directly followed by a fully linked
    description of twelve words or more that ends a sentence, is the
    catalogue. A fully linked note sentence right after a description, such
    as "Also available in Spanish.", belongs to its card. Titles of one or
    two words, such as a class name or a person's name over a bio, and
    lines that open with a number, such as "6 min read", are left to the
    other rules.
    """
    def linked(i: int) -> bool:
        b = ds[i].block
        return ds[i].action != "keep" and b.kind == "paragraph" and b.link_ratio >= 0.95 and b.region in _MAIN

    cards: list[list[int]] = []
    i = 0
    while i < len(ds) - 1:
        t, d = ds[i].block, ds[i + 1].block
        if (linked(i) and linked(i + 1) and t.region == d.region and 3 <= word_count(t.text) <= 14
                and t.text.lstrip()[:1].isalpha() and not _STOP.search(t.text)
                and word_count(d.text) >= 12 and _STOP.search(d.text)):
            card = [i, i + 1]
            j = i + 2
            if (j < len(ds) and linked(j) and ds[j].block.region == t.region and _STOP.search(ds[j].block.text)
                    and word_count(ds[j].block.text) <= 14):
                card.append(j)
                j += 1
            cards.append(card)
            i = j
            continue
        i += 1
    found: list[int] = []
    run: list[list[int]] = []
    for card in cards + [[len(ds) + 9]]:
        # Cards of one catalogue follow each other with at most two other rows between them.
        if run and (card[0] - run[-1][-1] > 3 or ds[min(card[0], len(ds) - 1)].block.region != ds[run[-1][0]].block.region):
            if len(run) >= 4:
                found.extend(k for c in run for k in c)
            run = []
        run.append(card)
    return found


def _headline_paragraphs(ds: list[Decision]) -> list[int]:
    """Linked headlines set as paragraphs over the summaries the page keeps.

    A news front page can print each headline as a fully linked paragraph,
    then a dateline, then a summary. At least four such headlines in one
    region, each followed by a dateline without a sentence and then a kept
    summary of fifteen words or more, are the page's story list. Related
    links inside a story have no dateline.
    """
    found: dict[str, list[int]] = {}
    for i, d in enumerate(ds):
        b = d.block
        if not (d.action != "keep" and d.reasons == ("link_collection",) and b.kind == "paragraph"
                and b.link_ratio >= 0.95 and 5 <= word_count(b.text) <= 25 and b.region in _MAIN
                and not _UI.match(b.text)):
            continue
        if i + 2 >= len(ds):
            continue
        line, e = ds[i + 1].block, ds[i + 2]
        # The dateline sets a front page apart from related links inside a story.
        if (line.region == b.region and line.kind == "paragraph" and word_count(line.text) <= 20
                and not _STOP.search(line.text) and ds[i + 1].reasons != ("prose",)
                and e.block.region == b.region and e.action == "keep" and e.reasons == ("prose",)
                and e.block.kind == "paragraph" and word_count(e.block.text) >= 15):
            found.setdefault(b.region, []).append(i)
    return [i for items in found.values() if len(items) >= 4 for i in items]


def _pattern_continuation(ds: list[Decision]) -> list[int]:
    """Descriptions cut off from a run of entries the page already keeps.

    A directory page repeats a linked title over a description paragraph.
    When at least five descriptions under linked titles were kept, a link
    block later in the run can make the body end early. The descriptions
    after it, under the same kind of title, are part of the same run.
    """
    def title(d: Decision) -> bool:
        return (d.action == "review" and d.reasons == ("linked_structure",) and d.block.kind == "heading"
                and d.block.link_ratio > 0.5 and word_count(d.block.text) <= 25)

    pairs = [i for i in range(len(ds) - 1) if title(ds[i]) and ds[i + 1].block.kind == "paragraph"
             and ds[i + 1].block.region in _MAIN and word_count(ds[i + 1].block.text) >= 8]
    kept = [i for i in pairs if ds[i + 1].action == "keep" and ds[i + 1].reasons == ("prose",)]
    if len(kept) < 5:
        return []
    return [i + 1 for i in pairs if i > kept[0] and ds[i + 1].action != "keep"
            and ds[i + 1].reasons == ("detached_from_body",) and _STOP.search(ds[i + 1].block.text)
            and not _UI.match(ds[i + 1].block.text)]


def _repeated_titles(ds: list[Decision]) -> list[int]:
    """Numbered "title" headings of one article that open kept sections.

    A page has one title. When three or more headings of one article were
    each taken for it, they are numbered 1, 2, 3 in order and each is followed
    by kept text, they head the sections of a ranked guide.
    """
    by_scope: dict[object, list[int]] = {}
    for i, d in enumerate(ds):
        b = d.block
        if d.action == "review" and d.reasons == ("article_title",) and b.kind == "heading" and b.article:
            by_scope.setdefault(b.article.scope, []).append(i)
    found = []
    for heads in by_scope.values():
        numbers = [m and int(m.group(1)) for i in heads if (m := _RANK.match(ds[i].block.text)) or True]
        if len(heads) < 3 or numbers != list(range(1, len(heads) + 1)):
            continue
        if all(any(ds[j].action == "keep" and ds[j].block.kind != "heading" for j in range(i + 1, min(i + 6, len(ds))))
               for i in heads):
            found += heads
    return found


_RANK = re.compile(r"(\d{1,2})[.)]\s")


def _headed_lists(ds: list[Decision]) -> list[int]:
    """Lists set under the kept section headings of one article.

    A resource page groups its links under headings, often with a line of
    description under each link. When one article keeps at least three prose
    paragraphs and five of its kept headings are each followed by a list the
    page left out, the lists are the sections' content, provided at least half
    of them hold an entry of eight words or more and the entries average six
    words, so bare label lists stay out.
    """
    by_scope: dict[object, list[list[int]]] = {}
    prose: dict[object, int] = {}
    for i, d in enumerate(ds):
        b = d.block
        if not b.article or b.region not in _MAIN:
            continue
        scope = b.article.scope
        if d.action == "keep" and b.kind == "paragraph" and d.reasons == ("prose",):
            prose[scope] = prose.get(scope, 0) + 1
        if not (d.action == "keep" and b.kind == "heading"):
            continue
        run = []
        for j in range(i + 1, len(ds)):
            e = ds[j]
            if e.block.kind != "list" or e.block.region != b.region or not e.block.article \
                    or e.block.article.scope != scope:
                break
            if e.action == "keep":
                continue
            if e.reasons not in {("linked_structure",), ("detached_from_body",)} or _UI.match(e.block.text):
                break
            run.append(j)
        if run:
            by_scope.setdefault(scope, []).append(run)
    def described(runs: list[list[int]]) -> bool:
        # Sections of a resource page carry described entries, not bare labels.
        long = sum(1 for run in runs if any(word_count(ds[j].block.text) >= 8 for j in run))
        items = [word_count(ds[j].block.text) for run in runs for j in run]
        return long * 2 >= len(runs) and sum(items) >= 6 * len(items)

    return sorted(j for scope, runs in by_scope.items()
                  if len(runs) >= 5 and prose.get(scope, 0) >= 3 and described(runs)
                  for run in runs for j in run)


def _list_continuation(ds: list[Decision]) -> list[int]:
    """Sentence items that continue a list the page keeps.

    When a kept list item of at least eight words is followed directly by
    further list items in the same region, those that are full sentences of
    at least eight words with a link ratio below 0.8 belong to the same list,
    even when a link inside them made them look like a link collection.
    """
    generic = {("link_collection",), ("detached_from_body",)}
    found = []
    for i, d in enumerate(ds):
        b = d.block
        # A list another rule verified, such as a reference section, keeps its own end.
        if not (d.action == "keep" and d.reasons in {("structured",), ("prose",)} and b.kind == "list"
                and word_count(b.text) >= 8 and _STOP.search(b.text)):
            continue
        for j in range(i + 1, len(ds)):
            e, c = ds[j], ds[j].block
            if c.kind != "list" or c.region != b.region:
                break
            if e.action == "keep":
                if e.reasons not in {("structured",), ("prose",)}:
                    break
                continue
            if e.reasons in generic and word_count(c.text) >= 8 and _STOP.search(c.text) \
                    and c.link_ratio < 0.8 and not _UI.match(c.text):
                found.append(j)
            elif word_count(c.text) < 6:
                # A short label ends the list; a longer unpunctuated item is skipped.
                break
    return sorted(set(found))


def _repeated_labels(ds: list[Decision]) -> list[int]:
    """Field labels that repeat across cards, each beside its kept value.

    A product grid prints "Cap Type:" on every card. Repetition makes the
    label a block copy, yet each one names the value right after it, kept or
    itself a copy such as "Screw Cap". At least three such labels in one
    region are kept with their values.
    """
    found: dict[str, list[int]] = {}
    for i in range(len(ds) - 1):
        d, after = ds[i], ds[i + 1]
        text = d.block.text.strip()
        value = after.action == "keep" or (after.action == "drop" and after.reasons == ("block_copy",)
                                           and after.block.link_ratio == 0)
        if (d.action == "drop" and d.reasons == ("block_copy",) and text.endswith(":")
                and 1 <= word_count(text) <= 4 and d.block.link_ratio == 0
                and value and after.block.region == d.block.region
                and after.block.kind == d.block.kind and 1 <= word_count(after.block.text) <= 8
                and not after.block.text.strip().endswith(":")):
            found.setdefault(d.block.region, []).append(i)
            if after.action != "keep":
                # A value repeated on many cards, such as "Screw Cap", is a copy as well.
                found[d.block.region].append(i + 1)
    # Each region needs three labels; a restored value rides along with its label.
    return sorted(i for items in found.values() if sum(ds[j].block.text.strip().endswith(":") for j in items) >= 3
                  for i in items)


# A price line: "$38.00", "$49.00 $24.50", "From $29.00", "$7.95 - $179.95", "1.299 TL".
_PRICE = re.compile(
    r"(?:from |starting at |on sale:? )?(?:[$€£₺]\s?\d[\d.,]*|\d[\d.,]*\s?(?:TL|€|USD|EUR))"
    r"(?:\s*[-–]?\s*(?:[$€£₺]\s?\d[\d.,]*|\d[\d.,]*\s?(?:TL|€|USD|EUR)))?", re.I)


def _priced_items(ds: list[Decision]) -> list[int]:
    """Linked item names whose price line the page keeps.

    A shop grid shows each item as a linked name followed by its price. When
    at least four names in one region are each followed directly by a kept
    price line, the grid is the page's content and the names belong to it.
    """
    found: dict[str, list[int]] = {}
    for i in range(len(ds) - 1):
        d, after = ds[i], ds[i + 1]
        b = d.block
        if (d.action != "keep" and d.reasons and d.reasons[0] in {"web_ui", "link_collection", "linked_structure"}
                and set(d.reasons[1:]) <= {"fragment"}
                and b.link_ratio > 0.5 and 2 <= word_count(b.text) <= 15 and b.region in _MAIN | {"body"}
                and after.action == "keep" and after.block.region == b.region
                and _PRICE.fullmatch(after.block.text.strip()) and not _PRICE.fullmatch(b.text.strip())):
            found.setdefault(b.region, []).append(i)
    return [i for items in found.values() if len(items) >= 4 for i in items]


_FLOOR = re.compile(r"\d{1,5}")


def _floor_numbers(ds: list[Decision]) -> list[int]:
    """Linked bare post numbers that count on from any number.

    A later page of a thread numbers its posts on from the previous page,
    such as "31", "32" and "33", with each number a link to its post. A
    run of such linked numbers counts as post markers when each is one more
    than the one before and they are at least two blocks apart, when at
    least three of them are directly followed by an unlinked block of eight
    words or more. Pagination links stand side by side and are not
    followed by text.
    """
    def body(j: int) -> int:
        if j >= len(ds):
            return 0
        b = ds[j].block
        if b.kind not in {"paragraph", "quote", "list"} or b.link_ratio >= 0.5 or b.region not in _MAIN | {"body"}:
            return 0
        return word_count(b.text)

    best: list[int] = []
    run: list[int] = []
    for i, d in enumerate(ds):
        text = d.block.text.strip()
        if not (_FLOOR.fullmatch(text) and d.block.link_ratio > 0.5):
            continue
        if run and int(text) == int(ds[run[-1]].block.text.strip()) + 1 and i - run[-1] >= 2:
            run.append(i)
        else:
            run = [i]
        if len(run) > len(best):
            best = list(run)
    return best if sum(body(i + 1) >= 8 for i in best) >= 3 else []


def _thread_posts(ds: list[Decision]) -> list[int]:
    """The bodies of later posts in a forum thread.

    Forum software numbers each post with a permalink "#1", "#2" and so on,
    sometimes followed by the post date, or heads it with "Post by name »
    date" as phpBB does, or counts on from a previous page with linked
    numbers such as "31", "32" and "33". When at least three distinct
    markers start at one, with at most as many gaps as markers, and the page
    already keeps text before the last, the plain paragraphs, quotes and
    list items that directly follow each marker are that post's body. The
    body ends at the first other block, such as a reaction line or the next
    author's name.
    """
    def number(d: Decision) -> int | None:
        text = d.block.text.strip()
        m = _POST_NUMBER.fullmatch(text)
        # An unlinked marker counts only on its own, never "#1 - Title".
        if not m or (d.block.link_ratio <= 0.5 and not _BARE_NUMBER.fullmatch(text)):
            return None
        return int(m.group(1))

    markers = [i for i, d in enumerate(ds) if number(ds[i]) is not None]
    numbers = [number(ds[i]) for i in markers]
    # Edited or moved posts can appear out of order or leave gaps.
    if (len(markers) < 3 or numbers[0] != 1 or len(set(numbers)) != len(numbers)
            or max(numbers) > 2 * len(numbers)):
        # phpBB heads each post with "Post by name » date" instead.
        markers = [i for i, d in enumerate(ds) if _POST_BY.fullmatch(d.block.text.strip())]
        if len(markers) < 3:
            markers = _floor_numbers(ds)
        if len(markers) < 3:
            return []
    # The thread is the page's content: it already keeps text, which some
    # themes place above the first marker.
    if not any(d.action == "keep" for d in ds[:markers[-1]]):
        return []
    found = []
    for k in markers:
        for j in range(k + 1, len(ds)):
            d, b = ds[j], ds[j].block
            if (b.kind not in {"paragraph", "quote", "list"} or b.link_ratio >= 0.5
                    or b.region not in _MAIN | {"body"} or _UI.match(b.text)):
                break
            if d.action != "keep" and d.reasons == ("detached_from_body",):
                found.append(j)
    return found


def _sibling_cards(ds: list[Decision]) -> list[int]:
    """The other cards of a grid in which at least three cards were kept.

    When each card of a grid is its own article holding one linked heading,
    and the card rules kept at least three of them, the remaining cards are
    items of the same grid even when their description is too short to be
    recognised. Plain lines inside every card, such as a short description or
    a line of counts, belong to it as well.
    """
    scopes: dict[int, list[int]] = {}
    for i, d in enumerate(ds):
        a = d.block.article
        if a is not None and a.scope and d.block.region in _MAIN:
            scopes.setdefault(a.scope, []).append(i)

    def head(rows: list[int]) -> int | None:
        heads = [i for i in rows if ds[i].block.kind == "heading" and ds[i].block.link_ratio > 0.5]
        return heads[0] if len(heads) == 1 else None

    cards = {s: h for s, rows in scopes.items() if (h := head(rows)) is not None}
    kept = [s for s, h in cards.items() if ds[h].action == "keep"
            and {"card_title", "teaser_card"} & set(ds[h].evidence)]
    if len(kept) < 3 or len(cards) < 5:
        return []
    found = []
    for s, h in cards.items():
        if ds[h].action != "keep" and ds[h].reasons == ("linked_structure",) and word_count(ds[h].block.text) <= 15:
            found.append(h)
        for i in scopes[s]:
            d, b = ds[i], ds[i].block
            if (i > h and d.action != "keep" and d.reasons == ("detached_from_body",) and b.kind == "paragraph"
                    and b.link_ratio < 0.5 and word_count(b.text) <= 40 and not _UI.match(b.text)):
                found.append(i)
    return sorted(found)


def _sibling_posts(ds: list[Decision]) -> list[int]:
    """The bodies of the other posts beside the one the page keeps.

    Forum software such as Invision renders each post as its own article
    that closes with the same short control, such as "Quote" or "Reply".
    When the article holding the page's kept text closes with a control that
    at least three other articles also close with, the plain paragraphs,
    quotes and list items inside those articles are posts of the same
    thread. Text in their asides, such as author cards, stays removed.
    """
    scopes: dict[int, list[int]] = {}
    for i, d in enumerate(ds):
        a = d.block.article
        if a is not None and a.scope:
            scopes.setdefault(a.scope, []).append(i)
    if len(scopes) < 4:
        return []

    def closing(rows: list[int]) -> str | None:
        b = ds[rows[-1]].block
        text = b.text.strip()
        return text.casefold() if b.region == "article" and 1 <= word_count(text) <= 3 else None

    home = [scope for scope, rows in scopes.items()
            if sum(1 for j in rows if ds[j].action == "keep" and ds[j].block.region == "article") >= 3]
    if len(home) != 1 or (control := closing(scopes[home[0]])) is None:
        return []
    siblings = [scope for scope, rows in scopes.items() if scope != home[0] and closing(rows) == control]
    if len(siblings) < 3:
        return []
    found = []
    for scope in siblings:
        for j in scopes[scope]:
            d, b = ds[j], ds[j].block
            if (b.region == "article" and b.kind in {"paragraph", "quote", "list"} and b.link_ratio < 0.5
                    and d.action != "keep" and d.reasons == ("detached_from_body",) and not _UI.match(b.text)):
                found.append(j)
    return found


def _listing_body(ds: list[Decision]) -> list[int]:
    """The item list of a page that has no prose of its own.

    A catalogue, job board or gallery page is a list of linked items. When
    the page keeps fewer than forty words in blocks of at least eight words,
    or fewer than eighty words while the items hold six times as many, or
    fewer than 250 words in at most two sentence paragraphs while the items
    hold twenty times as many, the linked blocks of its body and
    main regions are its content: they are kept if they hold at least a
    hundred words, or eighty when all of them are links, in at least eight
    blocks. Navigation, headers, footers,
    asides and interface text stay removed.
    """
    # Short labels such as "Showing 1-16 of 29 results" or "Sort by:" are
    # not prose of the page's own.
    # Card titles kept beside their own line are items of the list itself.
    kept = sum(n for d in ds if d.action == "keep" and "card_title" not in d.evidence
               and (n := word_count(d.block.text)) >= 8)
    generic = {("link_collection",), ("linked_structure",), ("detached_from_body",), ("article_caption",)}
    found = [i for i, d in enumerate(ds)
             if d.action != "keep" and d.reasons in generic and d.block.region in _MAIN | {"body"}
             and d.block.kind != "code" and not _UI.match(d.block.text)
             and not _HANDLE.fullmatch(d.block.text.strip())
             and d.block.text.replace("İ", "i").casefold().strip(" :") not in _CARD_BUTTONS]
    words = sum(word_count(ds[i].block.text) for i in found)
    # A short popup or notice beside a long item list does not make an article.
    # A page with three or more kept sentence paragraphs has an article of
    # its own, however long the link lists beside it are.
    article = sum(1 for d in ds if d.action == "keep" and d.block.kind == "paragraph"
                  and word_count(d.block.text) >= 8 and _STOP.search(d.block.text)) >= 3
    if kept >= 40 and (kept >= 80 or words < 6 * kept) and (article or kept >= 250 or words < 20 * kept):
        return []
    # A short index of links, such as categories under letter headings, is
    # enough; loose text needs more to count as a list.
    linked = all(ds[i].block.link_ratio > 0.5 for i in found)
    return found if len(found) >= 8 and words >= (80 if linked else 100) else []


# A linked title followed by its unlinked author credit, as in a reading list.
_CREDITED = re.compile(
    r".{6,160}? (?:by|von|par|yazan:?) [A-ZÇĞİÖŞÜ][\w.'’-]+(?: [A-ZÇĞİÖŞÜ][\w.'’-]+){0,3}"
    r"(?:(?:,| and| und| et| ve) [A-ZÇĞİÖŞÜ][\w.'’-]+(?: [A-ZÇĞİÖŞÜ][\w.'’-]+){0,3}){0,3}\.?"
)


def _reading_list(ds: list[Decision]) -> list[int]:
    """Partly linked list items of a reading list inside a main container.

    Each item is a linked title followed by an unlinked author credit, such
    as "Tuning the server by Jane Smith". At least three such items sent to
    review in one region, where another list item is already kept, are kept.
    """
    found: dict[str, list[int]] = {}
    kept = {d.block.region for d in ds if d.action == "keep" and d.block.kind == "list"}
    for i, d in enumerate(ds):
        b = d.block
        if (b.kind == "list" and b.region in _MAIN and 0.3 <= b.link_ratio < 0.95
                and d.action == "review" and d.reasons in {("web_ui",), ("linked_structure",)}
                and word_count(b.text) <= 30 and _CREDITED.fullmatch(b.text.strip())):
            found.setdefault(b.region, []).append(i)
    return [i for region, items in found.items() if region in kept and len(items) >= 3 for i in items]


def _card_titles(ds: list[Decision]) -> list[int]:
    """Linked headings sent to review whose own description line was kept.

    A product tile's linked name can also be a list line followed by a kept
    property line. At least three such headings of up to 25 words must share a region, as
    on a documentation landing page where each card title links to the page
    it describes, or a news listing whose headline may be followed by a
    short linked topic tag before its summary.
    """
    found: dict[str, list[int]] = {}
    strict: dict[str, list[int]] = {}
    for i in range(len(ds) - 1):
        d, after = ds[i], ds[i + 1]
        # A news card can put a short linked topic tag between title and summary.
        tag = after.block
        if (i + 2 < len(ds) and tag.kind == "paragraph" and tag.link_ratio > 0.5 and word_count(tag.text) <= 3
                and after.action != "keep" and tag.region == d.block.region):
            after = ds[i + 2]
        title = d.block.kind == "heading" or (d.block.kind == "list" and after.block.kind == "list"
                                              and after.reasons == ("structured",))
        # A heading taken for a link collection still names the card under it.
        if ((d.action == "review" and d.reasons == ("linked_structure",)
             or d.action == "drop" and d.reasons == ("link_collection",) and d.block.kind == "heading") and title
                and d.block.link_ratio > 0.5 and word_count(d.block.text) <= 25
                and after.action == "keep" and not after.block.link_ratio and after.block.region == d.block.region
                and ((after.reasons in {("prose",), ("context",)} and after.block.kind == "paragraph")
                     # An award or project card names its maker in a kept list line.
                     or (after.reasons == ("structured",) and after.block.kind == "list"))):
            found.setdefault(d.block.region, []).append(i)
            strict.setdefault(d.block.region, []).append(i)
        elif (d.action == "drop" and d.reasons == ("link_collection",) and d.block.kind == "heading"
              and d.block.link_ratio > 0.5 and 2 <= word_count(d.block.text) <= 25
              and after.action == "drop" and after.reasons == ("block_copy",) and not after.block.link_ratio
              and after.block.kind in {"paragraph", "list"} and after.block.region == d.block.region):
            # Coupon cards repeat the same fine print under each title; the copy is removed, the title stays.
            found.setdefault(d.block.region, []).append(i)
    return [i for region, items in found.items()
            if len(items) >= 3 and len(strict.get(region, ())) >= 2 for i in items]


def _teaser_cards(ds: list[Decision]) -> list[int]:
    """Linked teaser cards that are the whole content of a listing page.

    A topic or archive page repeats a linked headline followed by a summary
    sentence, often linked as well or set as one list item; a product grid repeats a linked product
    name followed by a list of at least two features. In a grid of at least
    eight cards a short tagline of seven words without end punctuation, even
    one the page already keeps, also counts. At least four such
    cards in one region
    are kept when their summaries outweigh all text the page already keeps,
    so a teaser grid beside an article or a checklist is still removed.
    """
    # Only generic removals: a block another rule recognised, such as a
    # recommendation strip inside a story, keeps that verdict.
    generic = {("link_collection",), ("linked_structure",), ("detached_from_body",)}

    def plain(d: Decision) -> bool:
        return d.action != "keep" and d.reasons in generic and "story_recommendations" not in d.evidence

    def summary(i: int, strict: bool = True) -> list[int]:
        """The summary paragraph, or the feature list, that follows heading i."""
        b = ds[i].block
        a = ds[i + 1].block
        # Outside strict mode a short tagline without end punctuation counts.
        sentence = (word_count(a.text) >= 10 and _STOP.search(a.text)) or (
            not strict and word_count(a.text) >= 7 and a.link_ratio < 0.5)
        taken = plain(ds[i + 1]) or (not strict and ds[i + 1].action == "keep"
                                     and ds[i + 1].reasons in {("context",), ("prose",)})
        if (a.kind in {"paragraph", "list"} and a.region == b.region and taken
                and sentence and not _UI.match(a.text)
                and (a.kind == "paragraph" or a.link_ratio < 0.5)):
            return [i + 1]
        features = []
        for j in range(i + 1, min(len(ds), i + 7)):
            f = ds[j].block
            if f.kind == "heading" or f.region != b.region:
                break
            # A feature bullet is short; a reply in a comment list is not.
            if (f.kind == "list" and f.link_ratio < 0.5 and 5 <= word_count(f.text) <= 20
                    and (plain(ds[j]) or ds[j].action == "keep")
                    and not _UI.match(f.text)):
                features.append(j)
            elif f.kind == "list" and word_count(f.text) > 20:
                return []
        return features if len(features) >= 2 else []

    def collect(strict: bool) -> dict[str, list[tuple[int, list[int]]]]:
        cards: dict[str, list[tuple[int, list[int]]]] = {}
        for i in range(len(ds) - 1):
            d, b = ds[i], ds[i].block
            if (b.kind == "heading" and b.link_ratio > 0.5 and word_count(b.text) <= 20
                    and b.region in _MAIN | {"body"} and plain(d) and (parts := summary(i, strict))):
                cards.setdefault(b.region, []).append((i, parts))
        return cards

    cards = collect(True)
    # A grid of at least eight cards is clear enough for short taglines.
    for region, items in collect(False).items():
        if len(items) >= 8 and len(items) > len(cards.get(region, [])):
            cards[region] = items
    kept = sum(word_count(d.block.text) for d in ds if d.action == "keep" and d.block.kind != "heading")
    found = []
    for items in cards.values():
        summaries = sum(word_count(ds[j].block.text) for _, parts in items for j in parts)
        # Features the page already keeps belong to the cards, not to other text.
        own = sum(word_count(ds[j].block.text) for _, parts in items for j in parts if ds[j].action == "keep")
        if len(items) >= 4 and summaries > kept - own:
            found.extend(j for i, parts in items for j in (i, *parts))
    return found


# A heading that names a section of buyer reviews or ratings.
_REVIEWS_HEADING = re.compile(
    r"(?:[\d.,]+\s+)?(?:customer\s+|product\s+|user\s+|verified\s+)?(?:reviews|ratings(?:\s*(?:&|and)\s*reviews)?)"
    r"(?:\s+(?:for|of|on)\s+this\s+(?:item|product|listing))?(?:\s*\(\d[\d.,]*\))?|(?:ürün\s+|müşteri\s+)?(?:yorumları|değerlendirmeleri|değerlendirmeler)"
    r"(?:\s*\(\d[\d.,]*\))?|[\d.,]+\s+(?:yorum|değerlendirme)", re.I,
)
# A rating summary or a dated reviewer line confirms the section.
_RATING = re.compile(
    r"\b(?:[0-5](?:[.,]\d)? out of 5(?: stars)?|[0-5](?:[.,]\d)? / 5\b|[0-5][.,]\d ?/ ?5\b|5 üzerinden [0-5](?:[.,]\d)?|[\d.,]+ (?:global )?ratings|"
    r"based on [\d.,]+ reviews|[\d.,]+ [1-5] star reviews?|[\d.,]+ değerlendirme(?:ye göre)?)\b", re.I,
)
_REVIEW_DATE = re.compile(r"\b\d{1,2}[./]\d{1,2}[./](?:\d{2}|\d{4})\b")


def _customer_reviews(ds: list[Decision]) -> list[int]:
    """Kept blocks of a buyer review section on a product page.

    A kept heading such as "8 Reviews" or "Müşteri yorumları" opens the
    section. Within its next twelve blocks of the same region, a rating
    summary or at least two short lines with a calendar date must confirm it.
    A heading with neither, such as a book's press quotes under "Review", is
    left alone. Every kept block from the heading to the end of that region
    goes to review; earlier text is unchanged.
    """
    for k, d in enumerate(ds):
        if (d.action != "keep" or d.block.kind != "heading" or d.block.link_ratio
                or not _REVIEWS_HEADING.fullmatch(d.block.text.strip())):
            continue
        region = d.block.region
        end = k + 1
        while end < len(ds) and ds[end].block.region == region:
            end += 1
        window = [x.block.text for x in ds[k + 1:min(end, k + 13)]]
        dated = sum(word_count(t) <= 6 and bool(_REVIEW_DATE.search(t)) for t in window)
        if not (any(_RATING.search(t) for t in window) or dated >= 2):
            continue
        return [i for i in range(k, end) if ds[i].action == "keep"]
    return []


# Thread layouts put each post in paragraphs, list items or table cells.
_ITEM_KINDS = frozenset({"paragraph", "list", "table"})


def _item_headers(ds: list[Decision]) -> list[int]:
    """Short kept lines that open each post of a thread before its first sentence.

    Posts are the items between repeats of one short linked control row, as in
    _repeated_items. A user card or post date qualifies only when at least three
    posts open with such lines and each group holds a partly linked author
    line, so a single short reply or a listicle label is never affected.
    """
    series: dict[str, list[int]] = {}
    for i, d in enumerate(ds):
        b = d.block
        words = word_count(b.text)
        if b.kind in _ITEM_KINDS and 2 <= words <= 6 and (
                b.link_ratio >= 0.52 or (b.article and b.article.controls)):
            series.setdefault(f"{b.region}\0{' '.join(b.text.split()).casefold()}", []).append(i)

    def sentence(d: Decision) -> bool:
        return (d.action == "keep" and d.block.kind in _ITEM_KINDS | {"quote"} and not d.block.link_ratio
                and word_count(d.block.text) >= 4 and bool(_STOP.search(d.block.text)))

    found: list[int] = []
    for positions in series.values():
        if len(positions) < 3:
            continue
        starts = [positions[0] - 1, *positions[:-1]]
        headers = []
        for start, stop in zip(starts, positions):
            if start == positions[0] - 1:
                # The first post begins after the closest heading.
                start = next((j for j in range(stop - 1, -1, -1) if ds[j].block.kind == "heading"), -1)
            item = list(range(start + 1, stop))
            first = next((j for j in item if sentence(ds[j])), None)
            if first is None:
                headers.append([])
                continue
            headers.append([j for j in item if j < first and ds[j].action == "keep"
                            and ds[j].block.kind in _ITEM_KINDS and word_count(ds[j].block.text) <= 8
                            and not _STOP.search(ds[j].block.text)])
        # Each header group must name its author through a link beside plain
        # text, which separates user cards from listicle labels and prices.
        cards = [h for h in headers if any(0 < ds[j].block.link_ratio < 1 for j in h)]
        if len(cards) >= 3 and len(cards) * 4 >= len(headers) * 3:
            found.extend(j for h in cards for j in h)
    return found


def _decide(rows: list[_Observed], noise: dict[int, str], mode: str,
            web: bool, review_repeats: bool = False, article: bool = False) -> Result:
    if article and (area := misplaced_story(rows, noise)):
        # Re-evaluate position only. The original region and all masks stay
        # observable even when the enclosing landmark was misleading.
        local = rows.copy()
        for i in area:
            old = rows[i]
            owner = "article" if old.block.article and old.block.article.scope else "main"
            block = replace(old.block, region=owner)
            flags = tuple(flag for flag in old.flags if flag != "peripheral")
            local[i] = replace(old, block=block, flags=flags,
                               dense=i not in noise and _is_dense(block, old.words, flags))
        result = _select_article(local, noise, mode, web, review_repeats)
        decisions = list(result.decisions)
        for i in area:
            d = decisions[i]
            b = rows[i].block
            evidence = d.evidence + ("peripheral", "story_in_" + b.region)
            decisions[i] = replace(d, block=b, evidence=evidence)
        return replace(result, decisions=tuple(decisions))
    if article:
        return _select_article(rows, noise, mode, web, review_repeats)
    return _select(rows, noise, mode, web, review_repeats, {}, {})


def _select_article(rows: list[_Observed], noise: dict[int, str], mode: str,
                    web: bool, review_repeats: bool) -> Result:
    secondary, interruptions, supported = article_plan(rows)
    teasers = closing_cards(rows, set(secondary) | set(noise) | set(supported))
    if teasers:
        secondary.update(dict.fromkeys(teasers, "article_preview"))
        interruptions.update(dict.fromkeys(teasers, "story_cards"))
    if not supported and not interruptions:
        cards, descriptions = catalog(rows, set(secondary) | set(noise))
        if descriptions:
            secondary = cards | secondary
            supported = descriptions
    result = _select(rows, noise, mode, web, review_repeats, secondary, interruptions, supported)
    if any(d.action in {"keep", "partial"} for d in result.decisions):
        return result
    # Language or sentence review can leave no usable body. A consent
    # window stays out of the fallback unless it is the whole document.
    consent = {i: r for i, r in secondary.items() if r == "article_consent"}
    if consent:
        result = _select(rows, noise, mode, web, review_repeats, consent,
                         {i: interruptions[i] for i in consent if i in interruptions})
        if any(d.action in {"keep", "partial"} for d in result.decisions):
            return result
    return _select(rows, noise, mode, web, review_repeats, {}, {})


_MEASUREMENT = re.compile(
    r"[+±−-]?\s*[$€£₺%‰]?\s*\d+(?:\s*[.,:/]\s*\d+)*"
    r"(?:\s*(?:[%‰°$€£₺]|°?[^\W\d_]{1,8}(?:/[^\W\d_]{1,8})?))?\.?"
)


def _paired_value(row: _Observed, previous: Decision) -> bool:
    """A short HTML value can recur under a different retained label."""
    label, value = previous.block, row.block
    if (previous.action != "keep" or not value.pair or value.pair != label.pair
            or label.region != value.region or previous.masks or row.masks
            or label.link_ratio or value.link_ratio or label.literal_spans or value.literal_spans
            or value.kind not in {"list", "paragraph"} or label.kind not in {"list", "paragraph", "heading"}):
        return False
    if (label.text == value.text or len(label.text) > 192 or not any(c.isalpha() for c in label.text)
            or len(value.text) > 80 or not 1 <= row.words <= 8
            or set(row.flags) - {"short", "no_terminal"}):
        return False
    relation = value.pair[0]
    if relation == "measurement":
        return _MEASUREMENT.fullmatch(value.text) is not None
    if relation == "answer":
        return label.text.endswith(("?", "？", "؟"))
    return relation == "definition"


def _supported(i: int, rows: list[_Observed], span: tuple[int, int] | None,
               supports: dict[int, str], seen: set[tuple[str, str]], noise: dict[int, str]) -> bool:
    reason = supports[i]
    if reason == "short_opening":
        if not span or i >= span[0]:
            return False
        end = i + 1
        while supports.get(end) == reason:
            end += 1
        return (span[0] <= end and end + 1 <= span[1] and not any(
            j in noise or ("paragraph", rows[j].block.text) in seen for j in (end, end + 1)
        ))
    if reason == "linked_item":
        return span is not None and span[0] <= i <= span[1]
    if reason == "definition_term":
        # The explanation is a verified list block. Only the main span,
        # extraction noise or an earlier occurrence can still exclude it.
        return (span is not None and span[0] <= i < span[1] and i + 1 not in noise
                and ("list", rows[i + 1].block.text) not in seen)
    if reason in {"code_caption", "code_filename"}:
        return False  # These depend on the code decision and use their own checks.
    return supported_near_body(i, supports, span)


def _share_quote(rows: list[Decision], index: int, english: bool, repeats: bool) -> Decision:
    """Keep a unique, complete statement, leaving its sharing label in review."""
    d = rows[index]
    b = d.block
    mark = b.article
    if (not mark or not mark.share_label or d.action != "drop" or d.reasons != ("link_collection",)
            or b.kind != "paragraph" or b.region not in {"body", "article", "main"} or b.link_ratio != 1
            or d.masks or d.review_spans or b.literal_spans or b.notation or b.math_images
            or mark.interactive or mark.hint or mark.page_form or mark.widget or mark.figure or mark.publication
            or set(d.evidence) - {"link_heavy", "no_terminal", "short"}):
        return d
    start = len(b.text) - mark.share_label
    text = b.text[:start].rstrip()
    if (not 48 <= len(text) <= 400 or not 8 <= len(_WORDS.findall(text)) <= 70
            or b.text[start:].casefold() not in SHARE_LABELS or not _STOP.search(text)
            or not paper_text(text, heading=False) or mask(text)[1]
            or re.search(r"[@<>$€£₺]|#(?![1-9][0-9]{0,2}\b)", text)
            or re.search(r"\b(?:tweet|sponsored|advert|promo|coupon|reklam|kampanya)\b", text, re.I)):
        return d
    for other in (rows[index - 1], rows[index + 1]):
        edge = other.block
        if (other.action != "keep" or other.reasons not in {("context",), ("prose",)}
                or edge.kind != "paragraph" or edge.link_ratio >= 0.35 or len(edge.text) < 12
                or edge.region != b.region or not edge.article or edge.article.interactive
                or (edge.article.scope, edge.article.main) != (mark.scope, mark.main)):
            return d
    # A clickable copy can also occur verbatim later in ordinary body text.
    key = text.casefold()
    if any(key in other.block.text.casefold() for other in rows if other is not d):
        return d
    view = _observe(Block(text, region=b.region), False)
    if view.flags or (english and any(english_spans(view.block))) or (repeats and inspect_repetition(text)):
        return d
    prompt = ReviewSpan(start, len(b.text), ("share_prompt",))
    return replace(d, action="partial", reasons=prompt.rules, review_spans=(prompt,),
                   evidence=d.evidence + ("share_quote",))


# Titles that documentation repeats over each note box or field list of its entries.
_ADMONITION = re.compile(
    r"(?:note|notes|warning|tip|hint|important|caution|danger|attention|see also|deprecated|"
    r"parameters|returns|return type|raises|yields|example|examples|"
    r"not|uyarı|ipucu|önemli|dikkat|parametreler|örnek)\s*[:：]?", re.I)


def _admonition(rows, i: int) -> bool:
    """Whether row i is a repeated note or field title, such as "Warning" or "Parameters:".

    The title stands alone as a short unlinked block, and the next row of its region holds
    the note or the fields it introduces.
    """
    r = rows[i]
    if (r.block.kind not in {"heading", "paragraph", "quote", "list"} or r.block.link_ratio
            or not _ADMONITION.fullmatch(r.block.text.strip()) or i + 1 >= len(rows)):
        return False
    nxt = rows[i + 1]
    return nxt.block.region == r.block.region and nxt.words > r.words


# A version note that reference documentation prints under each entry it applies to.
_VERSION_NOTE = re.compile(r"(?:changed|added|new) in version \d|deprecated since version \d", re.I)


def _repeated_step(rows, i: int, decisions) -> bool:
    """Whether row i repeats an instruction inside a run of distinct steps, as in "Press Enter."

    The row must be a list item of at least four words that ends with a full stop, directly
    after a kept list item of its own region that is not itself a copy, and before another
    list item of that region. A tutorial repeats such steps on purpose.
    """
    r = rows[i]
    if (r.block.kind != "list" or r.words < 4 or not r.block.text.rstrip().endswith(".")
            or not decisions or i + 1 >= len(rows)):
        return False
    before, after = decisions[-1], rows[i + 1].block
    return (before.action == "keep" and before.block.kind == "list" and before.block.region == r.block.region
            and before.reasons != ("block_copy",) and after.kind == "list" and after.region == r.block.region)


def _table_head(rows, i: int) -> bool:
    """Whether row i heads a table that a sentence introduces: a table row of at least three
    words after a prose paragraph, with at least two more rows below."""
    return (0 < i < len(rows) - 2 and rows[i].block.kind == "table" and word_count(rows[i].block.text) >= 3
            and rows[i - 1].block.kind == "paragraph" and word_count(rows[i - 1].block.text) >= 8
            and rows[i + 1].block.kind == rows[i + 2].block.kind == "table")


def _select(rows: list[_Observed], noise: dict[int, str], mode: str, web: bool,
            review_repeats: bool, secondary: dict[int, str], interruptions: dict[int, str],
            supported: dict[int, str] | None = None) -> Result:
    span = _main_span(rows, interruptions) if web else None
    recovered, fringe = {}, set()
    references = range(0)
    entries = []
    repeats = []
    if supported is not None:
        blocked = set(secondary) | set(noise)
        chapters = expanded_guide(rows, span, blocked, supported) if span else {}
        blocked.update(supported)
        if span:
            # Review the photo and its writer card before counting copies.
            # A separate attribution in the article can then stand on its own.
            if profile := photo_profile(rows, span, blocked):
                secondary = secondary | profile
                blocked.update(profile)
            recovered, fringe = boundaries(rows, span, blocked)
            recovered.update(chapters)
            recovered.update(interrupted(rows, span, blocked))
            intro, repeats = contents(rows, span, blocked)
            recovered.update(intro)
            recovered.update(sidebar_lead(rows, span, blocked))
            recovered.update(outline_lead(rows, span, blocked))
            recovered.update(guide_sections(rows, span, blocked))
            recovered.update(after_listing(rows, span, blocked))
            recovered.update(closing_list(rows, span, blocked))
            recovered.update(closing_fields(rows, span, blocked, secondary))
        entries, extra = indexed_entries(rows, blocked)
        if entries:
            recovered.update(extra)
            # Even a single selected anchor can have peers in other entries.
            if not span:
                first = entries[0].paragraphs[0]
                span = first, first
    paper_copy = False
    repeated_label = repeated_field = repeated_comparison = repeated_list = False
    highlights = []
    directories = []
    value_labels = []
    score_starts = []
    schedule = []
    boxes = []
    shares = []
    speakers = []
    continuations = []
    symbol_checks = []
    seen = set()
    # Where each kept code block last appeared.
    code_at: dict[tuple[str, str], int] = {}
    fields = _field_entries(rows, None)
    decisions = []
    for i, r in enumerate(rows):
        b = r.block
        key = (b.kind, b.text)
        if (span and supported is not None and i == span[1] + 1 and i >= 3
                and decisions[-1].action == "keep" and decisions[-1].block.kind == "heading"
                and all(d.action == "keep" and d.reasons == ("prose",) for d in decisions[-3:-1])):
            references = closing_references(rows, span, blocked, seen)
        inside = span is not None and (span[0] <= i <= span[1] or i in recovered or i in references)
        outside = span is not None and not inside
        paired = (web and mode != "baseline" and b.pair is not None and i > 0
                  and _paired_value(r, decisions[-1]))
        subtitle = b.region == "subtitle"
        # A structured abstract and a later section may both be titled Results.
        # Repeated list values can also occupy distinct, meaningful positions.
        journal_repeat = b.region == "journal_body" and b.kind in {"heading", "list"} and key in seen
        if subtitle and b.kind == "preview":
            decision = r.decide("review", "subtitle_preview")
        elif subtitle and b.kind in {"metadata", "timing"}:
            reason = "subtitle_metadata" if b.kind == "metadata" else "subtitle_timecode"
            decision = r.decide("review", reason)
        elif i in noise:
            decision = r.decide("review", noise[i])
        elif subtitle and mode != "baseline":
            # A brief or repeated answer can be a complete turn. Never silently
            # drop it just because the same speaker said it earlier.
            if (not b.text.strip()
                    or {"corrupt", "repetitive", "symbol_heavy", "interface"}.intersection(r.flags)):
                decision = r.decide("review", "subtitle_check")
            elif "agreement_hint" in r.flags:
                decision = r.decide("review", "check_english")
            else:
                decision = r.decide("keep", "subtitle_dialogue")
        elif not b.text.strip() or "corrupt" in r.flags:
            decision = r.decide("drop", "invalid_text")
        elif "navigation" in r.flags:
            decision = r.decide("drop", "navigation")
        elif "unresolved_math" in r.flags:
            decision = r.decide("review", "unresolved_math")
        elif b.math_images and len(b.text) <= 24 and re.fullmatch(r"\(\s*\d+[a-z]?\s*\)", b.text, re.I):
            decision = r.decide("review", "math_image_label")
        elif b.region == "journal":
            decision = r.decide("review", _JOURNAL.get(b.kind, "journal_note"))
        elif (span and supported and supported.get(i) == "code_filename"
              and span[0] <= i <= span[1] - 2 and i + 1 not in noise and i + 2 not in noise
              and ("code", rows[i + 1].block.text) not in seen
              and ("paragraph", rows[i + 2].block.text) not in seen):
            decision = r.decide("keep", "code_filename")
        # A guide may show the same command, or the same table header row, again under a later
        # heading; that copy belongs to its own step or table.
        elif key in seen and not _repeated_step(rows, i, decisions) and not _admonition(rows, i) and not (
                b.kind in {"list", "paragraph"} and _VERSION_NOTE.match(b.text.lstrip())) and not (
                (b.kind == "code" or _table_head(rows, i) or i in fields) and b.region in _MAIN and key in code_at
                                  and any(rows[j].block.kind == "heading" and rows[j].block.region == b.region
                                          for j in range(code_at[key] + 1, i))) and not paired and not journal_repeat and not (
            supported and supported.get(i) == "article_step" and not outside
        ):
            decision = r.decide("drop", "block_copy")
            if b.article and b.article.paper and b.kind == "heading":
                paper_copy = True
            if b.kind == "list":
                repeated_list = True
                if ":" in b.text or "：" in b.text:
                    repeated_field = True
            if b.article and b.article.comparison:
                repeated_comparison = True
            if b.article and b.article.outline and b.kind == "heading":
                repeated_label = True
        elif mode == "baseline":
            decision = _baseline(r)
        elif b.kind == "heading" and recovered.get(i) == "expanded_heading":
            decision = r.decide("keep", "chapter_heading")
        elif (recovered.get(i) == "guide_section" and b.kind == "list" and b.article
              and b.article.instruction_links and r.flags == ("link_heavy",)):
            decision = r.decide("keep", "linked_item")
        elif i in references:
            decision = r.decide("keep", "annotated_reference")
        elif supported and i in supported and _supported(i, rows, span, supported, seen, noise):
            decision = r.decide("keep", supported[i])
        else:
            decision = _combined(r, inside=inside, outside=outside)
        if supported is not None and span and inside and decision.reasons == ("loop",):
            if exception := _local_repetition(rows, i, span, blocked):
                decision = r.decide("keep", exception)
        if paired and ((decision.action == "keep" and key in seen)
                       or decision.reasons == ("isolated_fragment",)):
            decision = r.decide("keep", "paired_value")
        if (inside and supported and supported.get(i) == "code_caption" and decision.action == "keep"
                and secondary.get(i) == "article_caption" and decisions[-1].action == "keep"
                and decisions[-1].reasons == ("code_block",)):
            decision = r.decide("keep", "code_caption")
        elif i in secondary and (decision.action == "keep"
                                 or (decision.reasons == ("detached_from_body",)
                                     and (interruptions.get(i) in {"article_promotion_group",
                                                                   "consent_window", "comment_thread",
                                                                   "story_cards"}
                                          or (secondary[i] == "article_share" and b.article
                                              and b.article.interactive)))
                                 or (review_repeats and decision.reasons == ("loop",))):
            decision = r.decide("review", secondary[i])
        if (inside and mode != "baseline" and b.kind == "heading" and decision.action == "keep"
                and b.article and b.article.marker_length and (b.article.scope or b.article.main)
                and b.region in _MAIN and not r.masks and not set(r.flags) - {"short", "no_terminal"}):
            start = len(b.text) - b.article.marker_length
            numbered = (start >= 12 and b.article.outline and b.region in {"main", "article"}
                        and NUMBERED_HEADING.fullmatch(b.text[start:]))
            if (start > 0 and (b.text[start:] in HEADING_MARKERS or numbered)
                    and any(ch.isalpha() for ch in b.text[:start])):
                marker = ReviewSpan(start, len(b.text), ("heading_marker",))
                signals = ("numbered_heading_link",) if numbered else ()
                decision = replace(decision, action="partial", reasons=marker.rules, review_spans=(marker,),
                                   evidence=decision.evidence + signals)
        if journal_repeat:
            decision = replace(decision, evidence=decision.evidence + ("journal_context",))
        if b.article and decision.reasons == ("check_symbols",):
            symbol_checks.append(i)
        if b.article and b.article.highlights:
            highlights.append(i)
        if b.article and b.article.label_list and i and rows[i - 1].block.kind == "paragraph":
            score_starts.append(i)
        if b.article and b.article.event:
            schedule.append(i)
        if b.article and b.article.value_links:
            value_labels.append(i)
        if b.article and b.article.directory_size:
            directories.append((i, b.article.directory_size))
        if b.article and b.article.box:
            boxes.append(i)
        if b.article and b.article.continuation:
            continuations.append(i)
        if b.article and b.article.share_label and len(shares) <= 8:
            shares.append(i)
        if b.article and b.article.speaker:
            speakers.append(i)
        if b.math_images:
            decision = replace(decision, evidence=decision.evidence + ("math_image",))
        if i in interruptions:
            decision = replace(decision, evidence=decision.evidence + (interruptions[i],))
        if i in recovered and decision.action == "keep":
            decision = replace(decision, evidence=decision.evidence + (recovered[i],))
        if i in fringe and decision.action == "keep":
            decision = r.decide("review", "outside_article")
        if b.region == "article" and b.article and b.article.page_form:
            decision = replace(decision, evidence=decision.evidence + ("article_in_page_form",))
        if mode == "english" or review_repeats:
            decision = _review_prose(decision, english=mode == "english",
                                     repeats=review_repeats, inside=inside, outside=outside)
        if decision.action in {"keep", "partial"} and (not subtitle or mode == "baseline"):
            if decision.action == "partial" and (review_repeats or b.kind == "heading"):
                residual = (b.kind, decision.kept_text)
                if residual in seen:
                    decision = replace(decision, action="drop",
                                       reasons=decision.reasons + ("block_copy",))
                seen.add(residual)
            seen.add(key)
            if b.kind == "code" or _table_head(rows, i) or i in fields:
                code_at[key] = i
        decisions.append(decision)
    for first, later in repeats:
        if (decisions[first].action == "keep" and decisions[later].reasons == ("block_copy",)
                and decisions[first + 1].action == decisions[later + 1].action == "keep"):
            decisions[later] = replace(decisions[later], action="keep", reasons=("contents_heading",))
    for entry in entries:
        if not any(decisions[i].kept_text for i in entry.paragraphs):
            continue
        # Apply a label only after the actual description passed sentence review.
        for i, reason in ((entry.title, "indexed_title"), (entry.label, "indexed_label")):
            if i is not None and (decisions[i].action == "keep" or decisions[i].reasons in {
                ("linked_structure",), ("detached_from_body",), ("block_copy",),
            }):
                decisions[i] = replace(decisions[i], action="keep", reasons=(reason,))
    if paper_copy and span and mode != "baseline":
        # Confirm that the prose following both headings survived every check.
        for index in structured_headings(decisions, span, secondary):
            original = decisions[index]
            decisions[index] = replace(original, action="keep", reasons=("structured_heading",),
                                       evidence=original.evidence + ("abstract_and_body",))
    if span and supported is not None and len(schedule) >= 3:
        for index in calendar_labels(rows, decisions, span, blocked, schedule):
            decisions[index] = replace(decisions[index], action="keep", reasons=("event_label",))
    if repeated_label and span and mode != "baseline":
        # Read every adjacent pair before changing the evidence for the next pair.
        measurements = list(measured_records(decisions, span, secondary))
        for index, reason in list(section_context(decisions, span, secondary)):
            original = decisions[index]
            decisions[index] = replace(original, action="keep", reasons=(reason,),
                                       evidence=original.evidence + ("distinct_section",))
        for index in measurements:
            original = decisions[index]
            if original.reasons == ("block_copy",):
                decisions[index] = replace(original, action="keep", reasons=("record_field",),
                                           evidence=original.evidence + ("varying_measurements",))
    if span and supported is not None and (repeated_label or repeated_comparison):
        for i in comparison_labels(decisions, span, blocked):
            d = decisions[i]
            decisions[i] = replace(d, action="keep", reasons=("comparison_label",),
                                   evidence=d.evidence + ("contrasting_details",))
    if repeated_label and span and supported is not None:
        for index in rate_comparisons(decisions, blocked):
            d = decisions[index]
            decisions[index] = replace(d, action="keep", reasons=("record_field",),
                                       evidence=d.evidence + ("verified_rate",))
    if repeated_list and span and supported is not None:
        for i in weekly_items(decisions, span, blocked):
            d = decisions[i]
            decisions[i] = replace(d, action="keep", reasons=("schedule_item",),
                                   evidence=d.evidence + ("weekly_schedule",))
    if repeated_field and span and supported is not None:
        for i in repeated_fields(decisions, span, blocked):
            d = decisions[i]
            decisions[i] = replace(d, action="keep", reasons=("list_field",),
                                   evidence=d.evidence + ("distinct_records",))
    if highlights and span and mode != "baseline":
        for index in opening_highlights(decisions, span, blocked):
            d = decisions[index]
            decisions[index] = replace(d, action="keep", reasons=("structured",),
                                       evidence=d.evidence + ("opening_highlights",))
        for start in highlights:
            targets = highlight_copies(decisions, start, span, secondary)
            if not targets:
                continue
            # This is an all-or-nothing move. No extra prose is generated.
            for index in range(start, start + 1 + len(targets)):
                decisions[index] = replace(decisions[index], action="review", reasons=("article_highlights",))
            for index in targets:
                decisions[index] = replace(decisions[index], action="keep", reasons=("highlight_body",))
    if boxes and span and mode != "baseline":
        # Preserve a label when it is the only surviving copy of a real heading.
        copied = {(d.block.kind, d.block.text) for d in decisions
                  if d.reasons == ("block_copy",) and not (d.block.article and d.block.article.box)}
        for index in boxes:
            b = decisions[index].block
            if (b.kind, b.text) not in copied and (reason := box_label(decisions, index)):
                decisions[index] = replace(decisions[index], action="review", reasons=(reason,))
    if shares and len(shares) <= 8 and mode != "baseline":
        for index in shares:
            if index in secondary or not 0 < index < len(rows) - 1:
                continue
            # The link itself can break the span of a short article.
            if (span and span[0] < index < span[1]) or (
                not span and rows[index - 1].dense and rows[index + 1].dense
            ):
                decisions[index] = _share_quote(decisions, index, mode == "english", review_repeats)
    if supported is not None and boxes:
        for index in orphaned_credits(decisions, boxes):
            d = decisions[index]
            decisions[index] = replace(d, action="review", reasons=("article_metadata",),
                                       evidence=d.evidence + ("orphaned_credit",))
    if span and supported is not None:
        # Evaluate the whole run before any recovered credit can support another.
        credits = [i for i in symbol_checks if quote_credit(decisions, i, span, blocked)]
        for index in credits:
            decisions[index] = replace(decisions[index], action="keep", reasons=("quote_credit",))
        suggestions = recommended_stories(rows, decisions, span)
        if boxes:
            suggestions.update(story_labels(rows, decisions, boxes, span))
        for index in suggestions:
            d = decisions[index]
            decisions[index] = replace(d, action="review", reasons=("related_links",),
                                       evidence=d.evidence + ("story_recommendations",))
        for index in closing_gallery(rows, decisions, span):
            decisions[index] = replace(decisions[index], action="review", reasons=("article_preview",))
        for index, reason in opening_profile(rows, decisions, span).items():
            decisions[index] = replace(decisions[index], action="review", reasons=(reason,))
        for index, reason in closing_profiles(rows, decisions, span).items():
            decisions[index] = replace(decisions[index], action="review", reasons=(reason,))
        for index in photo_reviews(rows, decisions):
            d = decisions[index]
            mark = d.block.article
            signal = ("signed_photo",) if mark and mark.small_print == "signed_photo" else ()
            decisions[index] = replace(d, action="review", reasons=("article_caption",),
                                       evidence=d.evidence + signal)
    if supported is not None:
        for index, reason in mailing_reviews(rows, decisions).items():
            d = decisions[index]
            if d.action == "keep":
                decisions[index] = replace(d, action="review", reasons=(reason,),
                                           evidence=d.evidence + ("mailing_notice",))
    if supported is not None and (span or boxes):
        if boxes and span:
            for i in boxes:
                if rows[i].block.article.box[0] != "field_error":
                    continue
                if group := guided_feedback(rows, decisions, blocked, i):
                    controls, following = group
                    retained = []
                    for j in following:
                        d = decisions[j]
                        if d.action != "keep":
                            d = _combined(rows[j], inside=True, outside=False)
                            d = _review_prose(d, english=mode == "english", repeats=review_repeats,
                                              inside=True, outside=False)
                            d = replace(d, evidence=d.evidence + ("step_instruction",))
                        retained.append(d)
                    if any(d.action != "keep" for d in retained):
                        continue
                    decisions[following.start:following.stop] = retained
                    for j in controls:
                        d = decisions[j]
                        decisions[j] = replace(d, action="review", reasons=("article_widget",),
                                               evidence=d.evidence + ("field_feedback",))
            for index in rating_values(rows, decisions, span, blocked):
                decisions[index] = replace(decisions[index], action="keep", reasons=("table_rating",))
        if boxes:
            for index in table_labels(rows, decisions, span, blocked):
                decisions[index] = replace(decisions[index], action="keep", reasons=("linked_table_value",))
        kept, panels = numbered_sections(rows, decisions, span, blocked)
        for index, reason in kept.items():
            decisions[index] = replace(decisions[index], action="keep", reasons=(reason,))
        for index, reason in panels.items():
            d = decisions[index]
            decisions[index] = replace(d, action="review", reasons=(reason,),
                                       evidence=d.evidence + ("comparison_panel",))
    if span and supported is not None:
        # Review the opening notice before a recovered summary shifts the body boundary.
        for i, reason in publisher_reviews(rows, decisions, boxes).items():
            d = decisions[i]
            decisions[i] = replace(d, action="review", reasons=(reason,),
                                   evidence=d.evidence + ("publisher_notice",))
        for i in edition_dates(rows, decisions, span):
            d = decisions[i]
            decisions[i] = replace(d, action="review", reasons=("article_metadata",),
                                   evidence=d.evidence + ("publisher_notice",))
        opening = standfirst(rows, decisions, span)
        if opening is not None:
            index, disclosures, share, credit, lead = opening
            intro = replace(decisions[index], action="keep", reasons=("standfirst",))
            if mode == "english" or review_repeats:
                intro = _review_prose(intro, english=mode == "english", repeats=review_repeats,
                                      inside=True, outside=False)
            decisions[index] = intro
            if lead is not None and intro.kept_text:
                initial = replace(decisions[lead], action="keep", reasons=("standfirst",))
                if mode == "english" or review_repeats:
                    initial = _review_prose(initial, english=mode == "english", repeats=review_repeats,
                                            inside=True, outside=False)
                decisions[lead] = initial
            if credit is not None and intro.kept_text:
                decisions[credit] = replace(decisions[credit], action="review", reasons=("article_caption",))
            if intro.kept_text:
                for j in disclosures:
                    decisions[j] = replace(decisions[j], action="keep", reasons=("content_disclosure",))
            if share is not None and intro.kept_text and decisions[share].action == "keep":
                decisions[share] = replace(decisions[share], action="review", reasons=("article_share",))
        else:
            for index, signal in opening_copies(rows, decisions).items():
                d = decisions[index]
                decisions[index] = replace(d, action="review", reasons=("article_header",),
                                           evidence=d.evidence + (signal,))
        if boxes:
            for index, reason in writer_cards(rows, decisions, span, boxes).items():
                d = decisions[index]
                decisions[index] = replace(d, action="review", reasons=(reason,),
                                           evidence=d.evidence + ("writer_card",))
        last = closing_heading(rows, decisions, span)
        if last is not None:
            decisions[last] = replace(decisions[last], action="review", reasons=("orphan_heading",))
        if score_starts:
            for index in scored_indices(decisions, blocked, score_starts):
                decisions[index] = replace(decisions[index], action="keep", reasons=("scored_index",))
        if len(value_labels) >= 3:
            for index in linked_fields(rows, decisions, blocked, value_labels, span):
                decisions[index] = replace(decisions[index], action="keep", reasons=("section_value",))
        if directories:
            for first, end in directory_items(rows, decisions, blocked, directories):
                if decisions[end].action == "review":
                    closing = []
                    for row in rows[end:end + 2]:
                        d = _combined(row, inside=True, outside=False)
                        d = _review_prose(d, english=mode == "english", repeats=review_repeats,
                                          inside=True, outside=False)
                        closing.append(replace(d, evidence=d.evidence + ("after_directory",)))
                    if any(d.action != "keep" for d in closing):
                        continue
                    decisions[end:end + 2] = closing
                for i in range(first, end):
                    decisions[i] = replace(decisions[i], action="keep", reasons=("directory_entry",))
        if boxes:
            for card in [media_card(decisions, boxes), *media_clips(decisions, boxes)]:
                for i in card:
                    d = decisions[i]
                    signals = ("post_start" if i == card.start else "post_feed", "separate_media")
                    decisions[i] = replace(d, action="review", reasons=("embedded_post",),
                                           evidence=d.evidence + signals)
            for i, signal in post_runs(decisions, boxes).items():
                d = decisions[i]
                if signal == "post_heading":
                    decisions[i] = replace(d, action="review", reasons=(signal,))
                else:
                    reasons = d.reasons if d.action == "review" else ("embedded_post",)
                    decisions[i] = replace(d, action="review", reasons=reasons, evidence=d.evidence + (signal,))
        moves, summary = story_feed(rows, decisions, span, blocked)
        last_scope = 0
        for i, reason in moves.items():
            d = decisions[i]
            evidence = d.evidence + ("story_feed",)
            if reason == "other_article" and d.block.article and last_scope != d.block.article.scope:
                evidence += ("story_start",)
                last_scope = d.block.article.scope
            decisions[i] = replace(d, action="review", reasons=(reason,), evidence=evidence)
        if summary is not None and summary not in noise:
            d = decisions[summary]
            decisions[summary] = replace(d, action="keep", reasons=("story_summary",),
                                         evidence=d.evidence + ("story_feed",))
        # Apply clipped feeds after selection so the original article's final
        # source link keeps its own review decision.
        for i in clipped_stories(rows, decisions, blocked):
            d = decisions[i]
            if d.action == "keep" or d.reasons == ("detached_from_body",):
                d = replace(d, action="review", reasons=("article_preview",))
            decisions[i] = replace(d, evidence=d.evidence + ("story_cards",))
        if continuations:
            labels, copies = linked_details(decisions, continuations, span, blocked)
            for i, size in labels.items():
                d = decisions[i]
                end = len(d.block.text)
                residual = ("paragraph", d.block.text[:end - size].rstrip())
                if residual in seen:
                    continue
                seen.add(residual)
                prompt = ReviewSpan(end - size, end, ("continuation_prompt",))
                decisions[i] = replace(d, action="partial", reasons=prompt.rules, review_spans=(prompt,),
                                       evidence=d.evidence + ("local_continuation",))
            for pair in copies:
                title = decisions[pair.title]
                if title.reasons == ("block_copy",):
                    decisions[pair.title] = replace(title, action="keep", reasons=("comparison_detail",),
                                                     evidence=title.evidence + ("matching_lists",))
                for x, y in zip(pair.original, pair.detail, strict=True):
                    if decisions[x].action == "keep":
                        decisions[x] = replace(decisions[x], action="review", reasons=("article_preview",),
                                               evidence=decisions[x].evidence + ("comparison_preview",))
                    decisions[y] = replace(decisions[y], action="keep", reasons=("comparison_detail",),
                                           evidence=decisions[y].evidence + ("matching_lists",))
        if boxes:
            for i in section_notes(rows, decisions, span, blocked, boxes):
                d = decisions[i]
                reason = "prose" if d.block.kind == "paragraph" else "structured"
                item = replace(d, action="keep", reasons=(reason,), evidence=d.evidence + ("section_note",))
                if mode == "english" or review_repeats:
                    item = _review_prose(item, english=mode == "english", repeats=review_repeats,
                                         inside=True, outside=False)
                decisions[i] = item
            for i, signal in table_edges(rows, decisions, span, blocked, boxes).items():
                d = decisions[i]
                if signal == "unconfirmed_resources":
                    decisions[i] = replace(d, action="review", reasons=("orphan_heading",),
                                           evidence=d.evidence + (signal,))
                    continue
                reason = "context" if d.block.kind == "paragraph" else "structured"
                item = replace(d, action="keep", reasons=(reason,), evidence=d.evidence + (signal,))
                if mode == "english" or review_repeats:
                    item = _review_prose(item, english=mode == "english", repeats=review_repeats,
                                         inside=True, outside=False)
                decisions[i] = item
        for i in opening_procedure(rows, decisions, span, blocked):
            d = decisions[i]
            reason = "context" if d.block.kind == "paragraph" else "structured"
            item = replace(d, action="keep", reasons=(reason,), evidence=d.evidence + ("opening_procedure",))
            if mode == "english" or review_repeats:
                item = _review_prose(item, english=mode == "english", repeats=review_repeats,
                                     inside=True, outside=False)
            decisions[i] = item
        for i in speakers:
            if i in noise or not speaker_credit(decisions, i, span):
                continue
            d = decisions[i]
            start, end = d.block.article.speaker
            holds = []
            if start:
                holds.append(ReviewSpan(0, start, ("quote_control",)))
            if end < len(d.block.text):
                holds.append(ReviewSpan(end, len(d.block.text), ("quote_control",)))
            decisions[i] = replace(d, action="partial" if holds else "keep",
                                   reasons=("quote_control",) if holds else ("quote_credit",),
                                   review_spans=tuple(holds), evidence=d.evidence + ("quoted_speaker",))
        if recovered:
            for start in sourced_values(decisions, recovered, blocked, secondary):
                for j in range(start, start + 3):
                    d = decisions[j]
                    reason = "annotated_reference" if j == start + 2 else "record_field"
                    decisions[j] = replace(d, action="keep", reasons=(reason,),
                                           evidence=d.evidence + ("sourced_estimates",))
        for i, reason in closing_source(rows, decisions, span).items():
            d = decisions[i]
            decisions[i] = replace(d, action="review", reasons=(reason,),
                                   evidence=d.evidence + ("source_record",))
        for i in repeated_offers(decisions, span):
            d = decisions[i]
            decisions[i] = replace(d, action="review", reasons=("article_promotion",),
                                   evidence=d.evidence + ("repeated_offer",))
        for i, reason in secondary_title(rows, decisions, span).items():
            d = decisions[i]
            decisions[i] = replace(d, action="review", reasons=(reason,),
                                   evidence=d.evidence + ("headline_and_lead",))
    return Result(tuple(decisions))


def _read_document(source: str, kind: str, *, article_body: bool, preserve_math: bool = False,
                   review_noise: bool = False, wrapped_prose: bool = False,
                   retain: Callable[[str], bool] | None = None) -> tuple[list[Block], JournalCounts | None, int]:
    if kind in {"srt", "vtt"}:
        from .subtitles import extract_subtitles

        return extract_subtitles(source, vtt=kind == "vtt", retain=retain), None, 0
    if kind == "jats":
        from .jats import extract_jats

        return extract_jats(source)
    if kind == "html":
        blocks, missing = html_with_gaps(source, article_body=article_body, preserve_math=preserve_math)
        return blocks, None, missing
    if kind == "text":
        return extract_text(source, review_noise=review_noise, wrapped_prose=wrapped_prose), None, 0
    raise ValueError("input_format must be html, text, srt, vtt or jats")


def comparison_decisions(source: str, input_format: str) -> tuple[
    tuple[Decision, ...], tuple[Decision, ...], tuple[Decision, ...]
]:
    """Run the three masked sample policies on a single parse of a record."""
    blocks, _, _ = _read_document(source, input_format, article_body=True)
    web = input_format == "html"
    rows = [_observe(block, True) for block in blocks]
    # Only the article policy can see layout marks such as heading permalinks.
    ordinary = [replace(r, block=replace(r.block, article=None)) for r in rows] if web else rows
    base = _decide(ordinary, {}, "baseline", web).decisions
    general = _decide(ordinary, {}, "combined", web).decisions
    if not web:
        return base, general, general

    # A page-wide form can change a region and its derived signals. Recheck
    # those blocks from the original before applying article rules.
    del ordinary
    article = _page_article(blocks, mask_contacts=True, english=False)
    if article is not blocks:
        for i, (before, after) in enumerate(zip(blocks, article, strict=True)):
            if before is not after:
                rows[i] = _observe(after, True)
    del blocks, article
    selected = _decide(rows, {}, "combined", web=True, article=True)
    return base, general, selected.decisions


def filter_document(source: str, *, input_format: str = "text", mode: str = "combined",
                    mask_contacts: bool = True, review_repeats: bool = False,
                    review_noise: bool = False, wrapped_prose: bool = False,
                    article_body: bool = False, preserve_math: bool = False,
                    review_math_images: bool = False, review_math_sentences: bool = False) -> Result:
    """Filter one document. HTML is parsed, never fetched or rendered."""
    if article_body and mode == "baseline":
        raise ValueError("Article body selection requires combined or english mode")
    preserve_math = preserve_math or review_math_images or review_math_sentences
    if preserve_math and mode == "baseline":
        raise ValueError("Math notation requires combined or english mode")
    check = None
    if input_format in {"srt", "vtt"} and mode != "baseline" and review_repeats:
        def retain(text: str) -> bool:
            # A complete replacement is an isolated turn, so it can be checked
            # independently. A single rejected cue cannot affect other chains.
            result = filter_blocks([Block(text, region="subtitle")], mode=mode, mask_contacts=mask_contacts,
                                   review_repeats=review_repeats, review_noise=review_noise,
                                   wrapped_prose=wrapped_prose)
            return (len(result.decisions) == 1 and result.decisions[0].action == "keep"
                    and result.text == text)

        check = retain
    blocks, journal, standalone = _read_document(
        source, input_format, article_body=article_body, preserve_math=preserve_math,
        review_noise=review_noise, wrapped_prose=wrapped_prose, retain=check,
    )
    result = filter_blocks(blocks, mode=mode, mask_contacts=mask_contacts,
                           web=input_format == "html", review_repeats=review_repeats,
                           review_noise=review_noise, wrapped_prose=wrapped_prose,
                           review_math_images=review_math_images, review_math_sentences=review_math_sentences)
    if standalone or journal:
        return replace(result, standalone_math_images=standalone, jats=journal)
    return result
