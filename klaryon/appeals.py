"""Review bounded registration notices and publisher appeals in one article."""

from __future__ import annotations

from dataclasses import dataclass, replace
import re
from typing import TYPE_CHECKING

from .contacts import mask
from .sentences import has_number_or_negation
from .types import ArticleMark, Block
from .units import word_count

if TYPE_CHECKING:
    from .article import InlineLinks
    from .quality import _Observed


_ACTION = re.compile(
    r"(?:loading(?:\.{3}|…) )?(?:sign (?:me )?up|subscribe(?: now)?|join (?:now|us)|register(?: now)?|"
    r"abone ol(?:un)?|kaydol(?:un)?|üye ol(?:un)?|suscríbete|inscríbete|inscrivez-vous|abonnez-vous)[!.]?", re.I,
)
_AGREE = re.compile(
    r"(?:by (?:signing up|subscribing|registering|clicking|submitting)\b[^.?!]{0,80}?\byou "
    r"(?:(?:also|hereby) |confirm [^.?!]{1,60}? and )?agree\b|"
    r"(?:kaydolarak|abone olarak|üye olarak|kayıt olarak)\b.{0,320}?\bkabul ed(?:ersiniz|iyorsunuz|iyorum|erim)\b|"
    r"al (?:registrarte|suscribirte)\b.{0,100}?\baceptas\b|"
    r"en vous (?:inscrivant|abonnant)\b.{0,100}?\bvous acceptez\b)", re.I,
)
_PRIVACY = re.compile(
    r"\b(?:privacy policy|gizlilik (?:politikası\w*|ilkele\w*)|política de privacidad|"
    r"politique de confidentialité)\b", re.I,
)
_TERMS = re.compile(
    r"\b(?:terms (?:of (?:use|service)|and conditions)|kullanım (?:şartları|koşulları)\w*|"
    r"(?:términos|condiciones) de uso|conditions (?:générales |d[’']utilisation))\b", re.I,
)
_RECEIPT = re.compile(
    r"(?:(?:thanks|thank you) for (?:signing up|subscribing|registering)|"
    r"(?:kaydolduğunuz|abone olduğunuz) için teşekkürler|gracias por suscribirte|merci pour votre inscription)[.!]?",
    re.I,
)
_INVITE = re.compile(
    r"(?:(?:please )?(?:get|receive|sign up|subscribe|join|be the first to)\b|"
    r"(?:ücretsiz )?bültenimize\b|(?:suscríbete|inscríbete|inscrivez-vous|abonnez-vous)\b)", re.I,
)
_MESSAGE = re.compile(
    r"\b(?:newsletter|inbox|news|updates?|offers?|deals?|daily|weekly|messages?|e?mail|phone|alerts?|"
    r"bülten\w*|haber\w*|boletín|lettre)\b", re.I,
)
_ALTERNATE = re.compile(
    r"(?:use (?:this instead|(?:your )?(?:email|phone)(?: instead)?)|try another (?:method|way))[!.]?", re.I,
)
_ENJOY = re.compile(
    r"(?:if you(?:(?:['’]re| are) enjoying| enjoyed| liked| enjoy| like) this (?:article|story|post|report)\b|"
    r"bu (?:yazıyı|haberi|makaleyi) (?:beğendiyseniz|sevdiyseniz)\b|"
    r"si (?:te (?:gustó|ha gustado) este artículo|vous avez aimé cet article)\b)", re.I,
)
_SUPPORT = re.compile(r"\b(?:support(?:ing)?|destek\w*|apoy\w+|sout\w+)\b", re.I)
_SUBSCRIPTION = re.compile(
    r"\b(?:subscri(?:be|bing|ption)|abone|abonelik\w*|suscri\w+|abonn\w+)\b", re.I,
)


_PANEL_NAME = re.compile(r"(?:^|-)(?:cta[0-9]{0,3}|call-to-action|demo-form|form-demo)(?:-|$)")
_TRIAL_CHOICE = re.compile(
    r"(?:free (?:individual|personal|team|business|group) trial|"
    r"ücretsiz (?:bireysel|kişisel|ekip|kurumsal|takım) deneme)[!.]?", re.I,
)
_QUOTE_FORM = re.compile(
    r"^(?:(?:please )?(?:fill (?:in|out)|complete|submit) (?:the|this|our) form\b.{0,90}"
    r"\b(?:free|complimentary|quote|estimate)\b|"
    r"(?:ücretsiz |hemen )?(?:fiyat )?teklif\w* (?:almak )?için .{0,40}formu (?:doldur|gönder)\w*)", re.I,
)
_BOOKING = re.compile(
    r"^(?:(?:book|schedule|request|get) (?:your |a )?(?:free |live )?demo\b|"
    r"(?:ücretsiz )?demo (?:talep et|iste|planla)\b)", re.I,
)
_TRIAL = re.compile(r"(?:start (?:your |a )?free trial|try (?:it )?for free|ücretsiz dene)[!.]?", re.I)
_PROMPT = re.compile(
    r"(?:get started|sign[- ]up (?:now|for (?:free|[\w-]{2,24}))|check our listings|"
    r"claim (?:your |a )?free \w{3,24}|start (?:your |a )?free trial|try (?:it )?for free|"
    r"hemen başla|ücretsiz (?:dene|kaydol)|prueba gratis|essayer gratuitement)[!.]?", re.I,
)
_PITCH = re.compile(
    r"^(?:get|try|sign up|build|buy|start|save|join|drive|boost|use|grow|transfer|collect|create|"
    r"learn how|outsmart|report on your|hemen|başla|deneyin|ücretsiz|prueba|essayez)\b", re.I,
)
_INLINE = re.compile(
    r"(?:let us |looking for |want to |ready to |try our |need |ister misiniz|hemen )"
    r".{4,80} (?:book online|learn more|get started|try for free|hemen başla|ücretsiz dene) [›❯»→]", re.I,
)
_REPORT = re.compile(
    r"\d|\b(?:no (?:evidence|change|increase|growth)|never|cannot|(?:is|are|was|were|did|will|can) not|"
    r"(?:is|are|was|were|did|wo|ca)n['’]t|according to|reported|researchers|study|"
    r"değil\w*|araştırma\w*|yüzde|bulunmadı|olmadı|yok\w*|jamais|nunca)\b", re.I,
)
_NEGATIVE = re.compile(r"\b(?:do|does)(?: not|n['’]t)\b", re.I)


def _assertion(text: str) -> bool:
    if _REPORT.search(text):
        return True
    # A question or a conditional sales pitch can still contain "don't".
    for match in _NEGATIVE.finditer(text):
        if not (_INLINE.fullmatch(text) and "?" in text
                or re.search(r"\bif (?:you|they|we|it) $", text[:match.start()], re.I)):
            return True
    return False


_AD_LABEL = re.compile(r"promotion|advertisement|special offer|reklam|kampanya|özel teklif", re.I)
_PRICE_OFFER = re.compile(
    r"(?P<name>[\w][\w .&+'’-]{1,53}?)\s*[:–—]\s*"
    r"(?:(?:up to )?(?:[1-9]\d?|100)% off(?: (?:\+|and) [1-9]\d? free (?:days|months))?|"
    r"%(?:[1-9]\d?|100) indirim(?: (?:\+|ve) [1-9]\d? (?:gün|ay) ücretsiz)?)[!.]?", re.I,
)
_COMMERCIAL = re.compile(
    r"(?:unlock|enjoy|get|claim|discover|start|save|try|choose|take advantage of|"
    r"hemen|şimdi|fırsatı|keşfedin|deneyin)\b", re.I,
)
_SALES = re.compile(
    r"\b(?:now|your|limited time|premium|free trial|money[- ]back guarantee|"
    r"bugün|ücretsiz|avantaj\w*|indirim\w*|sınırlı süre\w*)\b", re.I,
)
_REPORTING = re.compile(
    r"\b(?:we (?:found|tested|measured|observed)|in our tests?|our (?:results|tests?)|"
    r"measured|evidence|compared (?:to|with)|ölçtük|bulduk|sonuçları|testimiz\w*)\b", re.I,
)


_COMMISSION = re.compile(
    r"\b(?:(?:we|i) (?:may |can |will |also )?(?:earn|receive|get)\b.{0,48}?\bcommissions?\b|"
    r"komisyon(?:u)? (?:kazan|al|elde ed)\w*)", re.I,
)
_PURCHASE = re.compile(
    r"\b(?:purchas\w*|buy\w*|book\w*|sign up|subscribe|satın al\w*|rezervasyon\w*|aboneli\w*)\b", re.I,
)
_REFERRAL = re.compile(r"\b(?:affiliate|referral|(?:our|my) links?|bağlantı\w*|ortaklı\w*|linkimiz\w*)\b", re.I)
_AMOUNT = re.compile(r"[$€£₺]\s?\d|\d\s?(?:(?:TL|USD|EUR|GBP|lira)\b|[₺€$£])", re.I)
_PRODUCT_ACTION = re.compile(r"^(?:check out|try|get|buy|book|sign up for|discover)\b|\b(?:inceleyin|keşfedin|satın alın)\b", re.I)


def pitch_title(text: str) -> bool:
    return bool(6 <= len(text) <= 110 and (_COMMERCIAL.match(text) or _PRODUCT_ACTION.search(text)))


@dataclass(slots=True)
class AffiliatePanel:
    """A commission disclosure, priced choices and a final call in one container."""

    first: int
    destination: str = ""
    product: str = ""
    pending: bool = False
    links: int = 0
    choices: tuple[str, ...] = ()
    intro: bool = False
    done: bool = False

    def accept(self, tag: str, fields: dict[str, str]) -> bool:
        if (self.done or tag not in {"p", "span", "strong", "b", "em", "i", "small", "br", "a"}
                or fields.keys() & {"role", "onclick", "tabindex", "aria-disabled", "inert", "disabled"}):
            return False
        if tag == "a":
            # Identity within a single panel only. Discard the value at its closing tag.
            target = fields.get("href", "").strip()
            if (self.pending or not target or len(target) > 512 or target.startswith("#")
                    or not target.isprintable() or any(c.isspace() for c in target)
                    or (self.destination and self.destination != target)):
                return False
            self.destination = target
            self.pending = True
            self.links += 1
        return True

    def paragraph(self, b: Block, chunks: list[str], links: InlineLinks) -> bool:
        if (self.done or b.kind != "paragraph" or len(b.text) > 620 or len(chunks) > 40
                or len(links.spans) != int(self.pending) or len(links.labels) > 1):
            return False
        self.pending = False
        text = b.text
        if not self.product:
            if (not 0 < b.link_ratio < 0.25 or not links.spans or not _COMMISSION.search(text)
                    or not _PURCHASE.search(text) or not _REFERRAL.search(text)):
                return False
            a, z = links.spans[0]
            name = " ".join("".join(chunks[a:z]).split())
            if not 3 <= len(name) <= 48 or not name[0].isupper() or word_count(name) > 5:
                return False
            self.product = name.casefold()
            return True
        if not links.labels:
            if (self.intro or self.choices or b.link_ratio or len(text) > 150
                    or not text.casefold().startswith(self.product + " ")):
                return False
            self.intro = True
            return True
        a, z = links.labels[0]
        if _AMOUNT.search(text):
            tier = " ".join("".join(chunks[a:z]).casefold().split())
            if (len(self.choices) >= 4 or b.link_ratio >= 0.25 or len(text) < 60
                    or not 3 <= len(tier) <= 72 or tier in self.choices or not any(c.isalpha() for c in tier)):
                return False
            self.choices += (tier,)
            return True
        if (len(self.choices) < 2 or self.links < 3 or not 0.15 <= b.link_ratio <= 0.8
                or not links.spans or not _PRODUCT_ACTION.search(text) or len(text) > 170
                or a != 0 or links.spans[0] != (z, len(chunks))):
            return False
        call = "".join(chunks[:z]).casefold()
        action = "".join(chunks[z:]).casefold()
        product = re.compile(r"(?<!\w)" + re.escape(self.product) + r"(?!\w)")
        self.done = bool(product.search(call) and product.search(action))
        return self.done

    def finish(self, blocks: list[Block]) -> None:
        if not self.done or self.pending:
            return
        start = self.first
        owner = blocks[start].article
        if not owner or not (owner.scope or owner.main) or not 5 <= len(blocks) - start <= 8:
            return
        for b in blocks[start:]:
            m = b.article
            if (not m or m.box or m.interactive or m.paper or b.region != blocks[start].region
                    or not _simple(b, (owner.scope, owner.main)) or _REPORTING.search(b.text)
                    or "?" in b.text or b.text.endswith(("…", "..."))):
                return
            # Amounts may describe the options. A denial or reported finding is a veto.
            words = re.sub(r"\d+", " ", b.text)
            if _assertion(words) or has_number_or_negation(words):
                return
        mark = replace(owner, box=("affiliate_panel", len(blocks) - start))
        blocks[start] = replace(blocks[start], article=mark)


def _between_sections(rows: list[_Observed], marks: list[ArticleMark], reviews: dict[int, str],
                      first: int, stop: int) -> bool:
    """Independent prose on both sides must survive this complete callout."""
    if (not 0 < first < stop < len(rows) - 1 or rows[stop].block.kind != "heading"
            or rows[first - 1].block.text.endswith((":", "："))):
        return False
    after = stop + 1
    if rows[after].block.kind == "heading":
        after += 1
    if after >= len(rows):
        return False
    owner, region = marks[first], rows[first].block.region
    for i in range(first - 1, after + 1):
        m, b = marks[i], rows[i].block
        if (i in reviews or rows[i].masks or b.region != region
                or (m.scope, m.main) != (owner.scope, owner.main)
                or m.hint or m.widget or m.publication or m.interactive or m.figure or m.page_form
                or (i != first and m.box) or (b.kind == "heading" and b.link_ratio)):
            return False
    return all(rows[i].dense and not rows[i].flags and rows[i].block.kind == "paragraph"
               for i in (first - 1, after))


def discount_panel(rows: list[_Observed], marks: list[ArticleMark], indices: list[int]) -> bool:
    """A labeled offer ends with a link naming the same product as the discount."""
    if len(indices) != 4 or indices[-1] - indices[0] != 3:
        return False
    start, end = indices[0], indices[-1]
    owner = marks[start]
    if not owner.scope or not start or end + 1 >= len(rows):
        return False
    left, right = start - 1, end + 1
    if rows[right].block.kind == "heading":
        h = rows[right].block
        if (right + 1 >= len(rows) or h.link_ratio or not marks[right].outline
                or marks[right].outline[1] not in {2, 3, 4} or rows[right].words > 20):
            return False
        right += 1
    # Neither a preceding list introduction nor a quoted example is an ad break.
    if (not marks[left].paragraph_parent or marks[left].paragraph_parent != marks[right].paragraph_parent
            or rows[left].block.text.endswith((":", "：")) or rows[left].block.text == rows[right].block.text
            or any(not rows[j].dense or rows[j].block.kind != "paragraph" or rows[j].flags
                   for j in (left, right))):
        return False
    for i in range(left, right + 1):
        b = rows[i].block
        mark = marks[i]
        if (b.region != "article" or (mark.scope, mark.main) != (owner.scope, owner.main)
                or mark.figure or mark.widget or mark.box or mark.publication or mark.paper
                or mark.page_form or mark.interactive or b.literal_spans or b.notation or b.math_images
                or rows[i].masks or (i not in indices and mark.hint)
                or "\ufffd" in b.text or "\x00" in b.text):
            return False
        if i in indices and (b.kind not in {"heading", "paragraph"} or len(b.text) > 650
                             or b.link_ratio != (1 if i == end else 0) or "corrupt" in rows[i].flags
                             or mask(b.text)[1] or b.text.startswith(('"', "“", "‘", "«"))):
            return False
    label, title, copy, link = (rows[i].block for i in indices)
    if (not _AD_LABEL.fullmatch(label.text) or link.kind != "paragraph" or copy.kind != "paragraph"
            or not 12 <= rows[start + 2].words <= 100 or not _COMMERCIAL.match(copy.text)
            or not _SALES.search(copy.text) or _REPORTING.search(copy.text)
            or "://" in copy.text or any(ch in copy.text for ch in ('"', "«", "“", "”"))):
        return False
    offer = _PRICE_OFFER.fullmatch(title.text)
    if not offer:
        return False
    product = offer["name"].casefold().replace("i\u0307", "i").strip()
    if not any(ch.isalpha() for ch in product) or word_count(product) > 6:
        return False
    action = link.text.casefold().replace("i\u0307", "i").rstrip("!»›→ ")
    if action not in {f"get {product}", f"try {product}", f"buy {product}", f"{product} satın al",
                      f"{product} dene", f"{product} edin"}:
        return False
    # Numbers can describe the advertised plan. Leave the complete original
    # copy in review, and abstain on reported findings and negated statements.
    prose = re.sub(r"\d+", " ", copy.text + " " + product)
    return not _assertion(prose) and not has_number_or_negation(prose)


def offer_label(attrs: dict[str, str]) -> bool:
    if ("onclick" in attrs or "inert" in attrs or attrs.get("aria-disabled", "").strip().lower() == "true"
            or attrs.get("role", "").strip().lower() not in {"", "group", "region"}):
        return False
    for s in (attrs.get("class", ""), attrs.get("id", "")):
        if len(s) <= 1024 and re.search(r"cta|action|demo", s, re.I):
            for part in s.split():
                name = re.sub(r"[-_]+|(?<=[a-z])(?=[A-Z])", "-", part).lower()
                if _PANEL_NAME.search(name):
                    return True
    return False


@dataclass(slots=True)
class OfferPanel:
    """Count visible controls inside one named wrapper. No URLs or form values survive."""

    first: int
    links: int = 0
    buttons: int = 0
    fields: int = 0
    text_entry: bool = False
    forms: int = 0
    invalid: bool = False
    button_label: str = ""
    quote_at: int = -1
    final_link: bool = False

    def button(self, text: str) -> None:
        if len(text) + len(self.button_label) > 80:
            self.invalid = True
        elif not self.invalid:
            self.button_label += text

    def inline_link(self, chunks: list[str], spans: list[tuple[int, int]]) -> None:
        if len(spans) == 1 and len(chunks) <= 24 and sum(map(len, chunks)) <= 160:
            start, end = spans[0]
            label = " ".join("".join(chunks[start:end]).split()).casefold()
            self.final_link = (not "".join(chunks[end:]).strip()
                               and label.rstrip(" ›❯»→") in {"book online", "learn more", "get started",
                                                           "try for free", "hemen başla", "ücretsiz dene"})

    def observe(self, tag: str, attrs: dict[str, str], available: bool, in_form: bool) -> None:
        if self.invalid:
            return
        kind = attrs.get("type", "").strip().lower()
        if tag == "input" and kind == "hidden":
            return
        if (not available or "onclick" in attrs or "form" in attrs
                or (tag == "input" and not in_form) or (tag == "button" and in_form != bool(self.forms))
                or (tag == "form" and self.buttons)):
            self.invalid = True
        elif tag == "form":
            self.forms += 1
        elif tag == "a":
            self.links += 1
        elif tag == "button" and kind in {"", "submit", "button"}:
            self.buttons += 1
        elif tag == "input" and kind in {"", "text", "email", "tel", "checkbox"}:
            self.fields += 1
            self.text_entry |= kind != "checkbox"
        else:
            self.invalid = True

    def _form(self, items: list[Block]) -> int:
        """Recognize a trial with separate consent, or a demo with listed benefits."""
        if self.forms != 1 or self.buttons != 1 or not self.text_entry or self.fields > 12:
            return 0
        pos = next((i for i, b in enumerate(items) if b.region == "form"), 0)
        end = len(items) - int(items[-1].region == "footer")
        if not pos or pos >= end or any(b.region != "form" or b.kind != "paragraph" for b in items[pos:end]):
            return 0
        label = " ".join(self.button_label.split())
        if (pos == 1 and end == 3 and self.links == 2 and items[0].kind == "paragraph"
                and _PITCH.match(items[0].text) and _TRIAL.fullmatch(label) and items[1].text == label
                and items[1].article and items[1].article.interactive
                and items[2].link_ratio and _TERMS.search(items[2].text) and _PRIVACY.search(items[2].text)):
            return 1
        if (items[0].kind != "heading" or not 2 <= end - pos <= 6 or self.fields < 2 or self.links > 2
                or not _BOOKING.fullmatch(label.rstrip("!."))
                or not any(b.article and b.article.interactive for b in items[pos:end])):
            return 0
        last = 1
        while last < pos and items[last].kind == "list":
            last += 1
        if (not 3 <= last <= 7 or len(items[0].text) > 100
                or not any(_PITCH.match(b.text) for b in items[1:last])):
            return 0
        if pos > last:
            # Between benefits and booking, only allow a short attribution,
            # one complete q element and at most one line about the customer.
            q = self.quote_at - self.first
            if (not last < q < pos <= q + 2 or pos - last > 5
                    or not 1 <= sum(b.kind == "heading" for b in items[last:q]) <= 2
                    or any(b.kind not in {"heading", "paragraph"} or len(b.text) > 80 for b in items[last:q])
                    or items[q].literal_spans != ((0, len(items[q].text)),)
                    or any(b.kind != "paragraph" for b in items[q:pos])
                    or (q + 1 < pos and len(items[q + 1].text) > 120)):
                return 0
        return pos

    def _sales_panel(self, items: list[Block], area: tuple[int, int]) -> bool:
        """Recognize explicit lead collection within a closed, labeled action container."""
        if (self.forms or self.fields or self.buttons or self.quote_at != -1 or len(items) not in {3, 4}
                or self.links > 2 or len(items[0].text) > 100 or items[0].link_ratio or items[1].link_ratio
                or items[1].kind != "paragraph" or not 25 <= len(items[1].text) <= 480
                or any(not _simple(b, area) or b.region != items[0].region or not b.article
                       or b.article.interactive or b.article.box or _assertion(b.text)
                       or has_number_or_negation(b.text) or _REPORTING.search(b.text) for b in items)):
            return False
        if self.links == 1 and len(items) == 3:
            return (len(items[1].text) >= 100 and items[2].kind == "paragraph" and items[2].link_ratio == 1
                    and bool(_BOOKING.fullmatch(items[2].text.rstrip("!."))))
        if items[0].kind != "heading":
            return False
        if not self.links and len(items) == 3:
            action = items[2]
            return (len(items[1].text) <= 96 and action.kind == "paragraph" and not action.link_ratio
                    and len(action.text) <= 280 and bool(_QUOTE_FORM.match(action.text)))
        return (self.links == 2 and len(items) == 4 and items[2].text.casefold() != items[3].text.casefold()
                and all(b.kind == "paragraph" and b.link_ratio == 1 and _TRIAL_CHOICE.fullmatch(b.text)
                        for b in items[2:]))

    def _card(self, items: list[Block]) -> int:
        if self.fields or len(items) > 3 or self.links + self.buttons != 1:
            return 0
        action = items[-1]
        if not action.article or action.kind != "paragraph":
            return 0
        if len(items) == 1:
            return int(self.final_link and self.links == 1 and 0 < action.link_ratio < 0.5
                       and bool(_INLINE.fullmatch(action.text)))
        if not ((self.links and action.link_ratio == 1)
                or (self.buttons and action.article.interactive and action.text == " ".join(self.button_label.split()))):
            return 0
        if items[0].kind not in {"heading", "paragraph"} or len(items[0].text) > 100:
            return 0
        if len(items) == 3 and items[1].kind != "paragraph":
            return 0
        label = action.text.casefold()
        if _PROMPT.fullmatch(label) and any(_PITCH.match(b.text) for b in items[:-1]):
            return len(items)
        if label == "learn more" and len(items) == 3 and all(_PITCH.match(b.text) for b in items[:-1]):
            return len(items)
        if (label == "find out" and len(items) == 2 and items[0].text.endswith("?")
                and re.search(r"\byour\b", items[0].text, re.I) and not has_number_or_negation(items[0].text)):
            return len(items)
        return 0

    def finish(self, blocks: list[Block]) -> None:
        if self.invalid or not 1 <= len(blocks) - self.first <= 20:
            return
        items = blocks[self.first:]
        title = items[0]
        m = title.article
        if not m or not (m.scope or m.main) or title.region not in {"article", "main"} or m.box:
            return
        if self._sales_panel(items, (m.scope, m.main)):
            blocks[self.first] = replace(title, article=replace(m, box=("inline_offer", len(items))))
            return
        size = self._form(items) if self.forms else self._card(items)
        if not size:
            return
        if self.quote_at != -1 and not (self.forms and size > 1 and self.first < self.quote_at < self.first + size):
            return
        if any(not b.article or (b.article.scope, b.article.main) != (m.scope, m.main)
               or b.article.box or b.math_images or b.notation or b.literal_spans for b in items[size:]):
            return
        for i, b in enumerate(items[:size]):
            mark = b.article
            quote = self.forms and self.quote_at == i + self.first and b.kind == "paragraph"
            testimonial = self.forms and self.quote_at != -1 and i + self.first >= self.quote_at
            if (len(b.text) > 280 or not mark or b.region != title.region
                    or (mark.scope, mark.main) != (m.scope, m.main)
                    or mark.hint not in {"", "article_promotion"} or mark.figure or mark.publication
                    or mark.widget or mark.page_form or mark.box
                    or b.math_images or b.notation or mask(b.text)[1]
                    or (b.literal_spans and not (quote and b.literal_spans == ((0, len(b.text)),)))
                    or (not testimonial and _assertion(b.text))
                    or b.text.startswith(('"', '“', '«', '‘', '„'))
                    or ((self.forms or i + 1 < size) and (mark.interactive or b.link_ratio))):
                return
        # Form rows still get their normal navigation decision. Include them
        # in the interruption so they do not strand a short final paragraph.
        blocks[self.first] = replace(title, article=replace(m, box=("inline_offer", len(items))))


def _simple(b: Block, area: tuple[int, int]) -> bool:
    m = b.article
    return bool(m and (m.scope, m.main) == area and b.kind in {"heading", "paragraph"}
                and not (m.hint or m.publication or m.figure or m.widget or m.page_form
                         or b.literal_spans or b.math_images or b.notation)
                and len(b.text) <= 620 and not b.text.startswith(('"', '“', '«', '‘', '„'))
                and not mask(b.text)[1])


def _consent(b: Block) -> bool:
    # Policy names can occupy most of a concise multilingual notice.
    agreement = _AGREE.match(b.text)
    if not agreement or has_number_or_negation(re.sub(r"\d+", "", agreement[0])):
        return False
    return bool(b.kind == "paragraph" and 0 < b.link_ratio < 0.82 and b.article and not b.article.interactive
                and _PRIVACY.search(b.text) and _TERMS.search(b.text)
                and not re.search(r'[?!"“”«»]|\.\s+\w+\s+(?:said|wrote|explained)\b', b.text, re.I)
                and re.search(r"(?:policy|use|service|conditions|kabul ed(?:i|e)\w+|privacidad|uso|confidentialité|"
                              r"utilisation)[. ]*$", b.text, re.I))


def _registration(items: list[Block]) -> bool:
    """Each form needs its own linked terms. Never expand across a free-standing paragraph."""
    i = 0
    while i < len(items):
        labels: list[str] = []
        while i < len(items) and items[i].region != "form":
            b = items[i]
            if (len(labels) == 4 or b.link_ratio or (b.article and b.article.interactive)
                    or len(b.text) > 100 or has_number_or_negation(b.text)):
                return False
            labels.append(b.text)
            i += 1
        if not labels or i == len(items) or not any(_INVITE.match(t) for t in labels):
            return False
        form = items[i]
        if (not form.article or not form.article.interactive or form.link_ratio
                or not _ACTION.fullmatch(form.text)):
            return False
        i += 1
        if i < len(items) and items[i].article and items[i].article.interactive:
            if items[i].region == "form" or items[i].link_ratio or not _ALTERNATE.fullmatch(items[i].text):
                return False
            i += 1
        if i == len(items) or items[i].region == "form" or not _consent(items[i]):
            return False
        # A plain brand label is eligible only when repeated by the notice or invitation.
        repeated = re.sub(r"[!.,;:]", " ", (items[i].text + " " + labels[-1]).casefold())
        for j, text in enumerate(labels):
            if _INVITE.match(text) and (not text.lower().startswith(("get ", "receive ")) or _MESSAGE.search(text)):
                continue
            if (j == 0 and len(labels) >= 2 and 3 <= len(text) <= 48
                    and f" {text.casefold()} " in f" {repeated} "):
                continue
            if not (j == 1 and len(labels) == 3 and _INVITE.match(labels[-1]) and _MESSAGE.search(text)
                    and text.endswith((".", "!"))):
                return False
        i += 1
        if (i < len(items) and items[i].region != "form" and not items[i].link_ratio
                and _RECEIPT.fullmatch(items[i].text)):
            i += 1
    return True


def mark_panel(blocks: list[Block], first: int) -> None:
    """Record a closed, bounded panel without retaining any HTML field values."""
    if not 3 <= len(blocks) - first <= 14:
        return
    title = blocks[first]
    m = title.article
    if not m or m.box or not (m.scope or m.main) or title.region not in {"article", "main"}:
        return
    last = blocks[-1]
    appeal = (first and blocks[first - 1].region == "footer" and title.kind == "heading"
              and last.link_ratio == 1 and _ACTION.fullmatch(last.text))
    if not appeal and not any(b.region == "form" for b in blocks[-4:]):
        return
    items = blocks[first:]
    if not all(b.region in {title.region, "form"} and _simple(b, (m.scope, m.main)) for b in items):
        return
    if appeal:
        footer = blocks[first - 1].article
        if (not footer or not m.scope or footer.scope != m.scope or len(items) < 4
                or title.link_ratio or len(title.text) > 112 or has_number_or_negation(title.text)
                or not _ENJOY.match(items[1].text) or not _SUPPORT.search(items[1].text)
                or not any(0 < b.link_ratio < 0.52 and _SUBSCRIPTION.search(b.text) for b in items[1:-1])
                or any(b.region != "article" or b.kind != "paragraph" or b.link_ratio >= 0.52
                       or (b.article and b.article.interactive) for b in items[1:-1])):
            return
        kind = "appeal"
    elif _registration(items):
        kind = "registration"
    else:
        return
    blocks[first] = replace(title, article=replace(m, box=(kind, len(items))))


def panel_reviews(rows: list[_Observed], marks: list[ArticleMark],
                  reviews: dict[int, str]) -> set[int]:
    """Require independent reporting and protect any continuation after an apparent end."""
    found: dict[tuple[int, int, str], set[int]] = {}
    last: dict[int, int] | None = None
    for i, mark in enumerate(marks):
        b = rows[i].block
        key = mark.scope, mark.main, b.region
        if mark.box and mark.box[0] == "affiliate_panel":
            stop = i + mark.box[1]
            if _between_sections(rows, marks, reviews, i, stop):
                found.setdefault(key, set()).update(range(i, stop))
        if (mark.box and mark.box[0] == "footer_ad"
                and _terminal_promotion(rows, marks, i, mark.box[1])):
            found.setdefault(key, set()).update(range(i, i + mark.box[1]))
        if not i or not (mark.scope or mark.main):
            continue
        if mark.box and mark.box[0] == "inline_offer":
            stop = i + mark.box[1]
            if (i < stop <= min(i + 20, len(rows)) and i not in reviews
                    and not rows[i - 1].block.text.rstrip().endswith((":", "："))
                    and not any(j in reviews or rows[j].masks for j in range(i, stop))):
                found.setdefault(key, set()).update(range(i, stop))
        elif mark.box and mark.box[0] in {"registration", "appeal"}:
            kind, n = mark.box
            if not 3 <= n <= 14 or i + n > len(rows):
                continue
            if kind == "appeal":
                if last is None:
                    last = {m.scope: j for j, m in enumerate(marks)
                            if m.scope and rows[j].block.region == "article"}
                if last.get(mark.scope) != i + n - 1:
                    continue
            elif (not rows[i - 1].dense or marks[i - 1].scope != mark.scope
                  or marks[i - 1].main != mark.main or rows[i - 1].block.region != b.region):
                continue
            found.setdefault(key, set()).update(range(i, i + n))
        elif (mark.scope and b.kind == "heading" and i + 2 < len(rows)
              and 2 <= rows[i].words <= 7 and not b.link_ratio and _SUPPORT.search(b.text)
              and rows[i - 1].dense and rows[i + 2].dense):
            call = rows[i + 1].block
            if (call.kind == "paragraph" and 0 < call.link_ratio < 0.35 and len(call.text) <= 340
                    and _ENJOY.match(call.text) and _SUPPORT.search(call.text) and _SUBSCRIPTION.search(call.text)
                    and not has_number_or_negation(b.text + " " + call.text)
                    and all(rows[j].block.region == "article" and not marks[j].interactive
                            and marks[j].scope == mark.scope for j in range(i - 1, i + 3))
                    and _simple(b, (mark.scope, mark.main)) and _simple(call, (mark.scope, mark.main))):
                found.setdefault(key, set()).update((i, i + 1))
    if not found:
        return set()
    support = {key: set() for key in found}
    for i, (row, m) in enumerate(zip(rows, marks, strict=True)):
        b = row.block
        key = m.scope, m.main, b.region
        if (key in found and i not in found[key] and i not in reviews and len(support[key]) < 2
                and row.dense and not row.flags and not row.masks and b.kind == "paragraph"
                and not (m.hint or m.box or m.figure or m.interactive or m.widget or m.publication)):
            support[key].add(b.text)
    return {i for key, group in found.items() if len(support[key]) >= 2 for i in group}


_EXTERNAL = {
    "contact": "contact", "contact-us": "contact", "contact-section": "contact", "get-in-touch": "contact",
    "contact-form": "contact", "contact-info": "contact", "contact-box": "contact",
    "call-to-action": "action", "cta": "action", "cta-section": "action",
    "testimonials": "testimonials", "testimonial": "testimonials", "customer-testimonials": "testimonials",
    "client-testimonials": "testimonials", "testimonials-section": "testimonials",
}
_CONTACT = re.compile(
    r"(?:get in touch(?: with us)?|(?:contact|connect with|reach|talk to) us|bize ulaşın|"
    r"bizimle iletişime geçin|iletişim|contáctenos|contactez-nous)[!.:]?", re.I,
)


_COUPON = re.compile(
    r"(?:(?:claim|activate|redeem|get) (?:your |a |our )?(?:coupon|voucher|discount code)|"
    r"(?:indirim )?kuponunuzu (?:alın|etkinleştirin))[.!]?", re.I,
)


def mark_offer(blocks: list[Block], first: int) -> None:
    """Two sidebar headings followed by a form field without a text label."""
    if len(blocks) != first + 2:
        return
    a, b = blocks[first:]
    m = a.article
    if (m and not m.box and (m.main or m.scope) and not a.link_ratio and not b.link_ratio
            and a.region == b.region and a.kind == b.kind == "heading"
            and len(a.text) <= 64 and _COUPON.fullmatch(a.text)
            and len(b.text) <= 160 and not has_number_or_negation(b.text)
            and _simple(a, (m.scope, m.main)) and _simple(b, (m.scope, m.main))):
        blocks[first] = replace(a, article=replace(m, box=("coupon", 2)))


def outside_kind(fields: dict[str, str]) -> str:
    """Only explicit names on body sections after a landmark can be useful."""
    classes = fields.get("class", "") + " " + fields.get("id", "")
    if len(classes) <= 512:
        for name in classes.lower().replace("_", "-").split():
            if name in _EXTERNAL:
                return _EXTERNAL[name]
            if name == "colophon" or ("footer" in name and "footer" in name.split("-")):
                return "footer"
    return ""


def _contact(items: list[Block]) -> bool:
    if (len(items) < 5 or items[0].kind != "heading" or not _CONTACT.fullmatch(items[0].text)
            or sum(b.region == "form" for b in items) != 1):
        return False
    button = next(i for i, b in enumerate(items) if b.region == "form")
    field = items[button]
    return bool(1 <= button <= 6 and field.article and field.article.interactive and len(field.text) <= 45
                and all(not has_number_or_negation(b.text) for b in items[:button] if b.kind == "heading")
                and all(b.kind in {"heading", "paragraph"} and not b.link_ratio for b in items[:button])
                and sum(b.link_ratio == 1 for b in items[button + 1:]) >= 2
                and all(b.kind == "heading" or b.link_ratio == 1 for b in items[button + 1:]))


def _testimonials(items: list[Block]) -> bool:
    """Three different short names with full paragraphs in a labeled section."""
    names = set()
    for i, b in enumerate(items):
        if b.kind == "heading":
            continue
        if not i or items[i - 1].kind != "heading" or b.kind != "paragraph" or b.link_ratio:
            return False
        heading = items[i - 1].text
        if len(heading) <= 72 and 1 <= word_count(heading) <= 4 and len(b.text) >= 70:
            names.add(heading)
        elif i > 3:
            return False
    return len(names) >= 3


_FREE_ACTION = re.compile(
    r"(?:get started (?:for )?free|start (?:your )?free trial|try (?:it )?for free|"
    r"sign up (?:for )?free|ücretsiz (?:dene(?:yin)?|başla(?:yın)?|(?:kaydol|üye ol)(?:un)?))[!.]?", re.I,
)
_CARD_NOTE = re.compile(
    r"(?:(?:no credit card|credit card not) (?:required|needed)|kredi kartı (?:gerekmez|gerekmiyor|gerekli değil))[.!]?",
    re.I,
)


def _footer_ad(items: list[Block]) -> bool:
    """Look for an about box with a contact link, or a list ending in a trial action."""
    if any(b.region != "body" or not b.article or b.article.main or b.article.scope
           or b.article.hint or b.article.publication or b.article.interactive or b.article.widget
           or b.article.figure or b.literal_spans or b.notation or b.math_images for b in items):
        return False
    title = items[0]
    if len(items) == 2:
        last = items[-1]
        return bool(title.kind == "paragraph" and 80 <= len(title.text) <= 520 and not title.link_ratio
                    and _simple(title, (0, 0)) and not has_number_or_negation(title.text)
                    and not _REPORTING.search(title.text) and not _assertion(title.text)
                    and last.kind == "paragraph" and last.link_ratio >= 0.25 and len(last.text) <= 100
                    and not has_number_or_negation(last.text)
                    and _CONTACT.fullmatch(last.text.partition(":")[0].strip()))
    if title.kind != "heading" or len(title.text) > 100:
        return False
    if _CARD_NOTE.fullmatch(items[-1].text) and not items[-1].link_ratio:
        items = items[:-1]
    return bool(5 <= len(items) <= 16 and items[-1].kind == "paragraph" and items[-1].link_ratio == 1
                and _FREE_ACTION.fullmatch(items[-1].text)
                and all(b.kind == "list" and len(b.text) <= 65 for b in items[1:-1])
                and all(not b.link_ratio and not has_number_or_negation(b.text)
                        and not _REPORTING.search(b.text) and not _assertion(b.text)
                        and not b.text.startswith(('"', '“', '«', '‘', '„'))
                        for b in items[:-1]))


def _terminal_promotion(rows: list[_Observed], marks: list[ArticleMark], start: int, size: int) -> bool:
    """A footer-like class alone is not evidence of the end of an article."""
    stop = start + size
    if (not 2 <= size <= 17 or not 1 <= len(rows) - stop <= 64
            or not start or rows[start - 1].block.text.rstrip().endswith((":", "："))):
        return False
    if not any(len(r.block.text) <= 160
               and r.block.text.casefold().startswith(("©", "copyright ", "telif hakkı "))
               for r in rows[stop:stop + 8]):
        return False
    for j in range(stop, len(rows)):
        row = rows[j]
        b = row.block
        if (marks[j].main or marks[j].scope or b.kind in {"code", "table"} or b.notation or b.literal_spans
                or (b.region == "body" and b.link_ratio < 0.4 and (row.dense or row.words > 14))):
            return False
    return True


def mark_outside(blocks: list[Block], first: int, kind: str) -> None:
    if not 2 <= len(blocks) - first <= 36:
        return
    items = blocks[first:]
    title = items[0]
    m = title.article
    if kind == "footer":
        if m and not m.box and len(items) <= 17 and _footer_ad(items):
            blocks[first] = replace(title, article=replace(m, box=("footer_ad", len(items))))
        return
    if (not m or m.box or title.kind != "heading" or title.link_ratio
            or any(b.region not in {"body", "form"} or not b.article or b.article.scope or b.article.main
                   or b.article.hint or b.article.publication or b.article.figure or b.article.widget
                   or b.kind not in {"heading", "paragraph", "list"} or len(b.text) > 400
                   or b.literal_spans or b.notation or b.math_images or b.text.startswith(('"', '“', '«', '‘', '„'))
                   or (b.link_ratio != 1 and mask(b.text)[1]) for b in items)):
        return
    if kind != "contact" and any(b.region != "body" or (b.article and b.article.interactive) for b in items):
        return
    if kind == "contact":
        if not _contact(items):
            return
    elif kind == "action":
        if (len(items) > 4 or items[-1].link_ratio != 1 or len(items[-1].text) > 52
                or any(b.region != "body" or len(b.text) > 160 for b in items)):
            return
    elif kind != "testimonials" or not _testimonials(items):
        return
    blocks[first] = replace(title, article=replace(m, box=(kind, len(items))))


def closing_panels(rows: list[_Observed], marks: list[ArticleMark], reviews: dict[int, str]) -> range:
    """Require a substantial final landmark and contiguous, bounded site panels."""
    if not any(m.box and m.box[0] == "contact" for m in marks):
        return range(0)
    end = max((i for i, m in enumerate(marks) if m.scope or m.main), default=-1)
    first = end + 1
    if end < 3 or first >= len(rows) or not marks[first].box or marks[first].box[0] != "contact":
        return range(0)
    b = rows[end].block
    if b.region not in {"main", "article"}:
        return range(0)
    key = marks[end].scope, marks[end].main
    anchors = {r.block.text for i, r in enumerate(rows)
               if i < first and r.dense and r.block.kind == "paragraph" and not r.flags and i not in reviews
               and not marks[i].hint and (marks[i].scope, marks[i].main) == key}
    if len(anchors) < 4 or sum(map(len, anchors)) < 680:
        return range(0)
    stop = first + marks[first].box[1]
    for kind in ("action", "testimonials"):
        if stop < len(rows) and marks[stop].box and marks[stop].box[0] == kind:
            stop += marks[stop].box[1]
    if stop > len(rows) or any(row.block.region == "body" and row.block.link_ratio < 0.52
                               and row.block.kind != "heading" for row in rows[stop:]):
        return range(0)
    if marks[end - 1].box == ("coupon", 2) and rows[end - 2].dense:
        first -= 2
    return range(first, stop)
