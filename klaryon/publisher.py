"""Check publisher notices after selecting a story."""

from __future__ import annotations

from dataclasses import replace
import re
from typing import TYPE_CHECKING

from .contacts import mask
from .sentences import has_number_or_negation
from .types import AD_LABELS, Block
from .units import word_count

if TYPE_CHECKING:
    from .quality import Decision, _Observed


_FORM_LABEL = re.compile(
    r"(?:^|-)(?:news-?letter|subscription|subscribe|mailing-list|bülten|boletín)"
    r"-(?:form|signup|sign-up|registration|formu)(?:-|$)"
)
_CHECK_LABEL = re.compile(
    r"(?:^|-)(?:fact-check|factcheck|editorial-checks|verification|doğrulama)"
    r"-(?:popover|pop-over|popup|tooltip|modal|panel|box)(?:-|$)"
)
_SERVICE_LABEL = re.compile(
    r"(?:^|-)(?:(?P<embed>embed(?:ded)?|consent|message)-(?:container|banner|wrapper|notice)|"
    r"(?P<invite>news-?letter|mailing-list|bülten|boletín)-(?:description|intro|invitation|pitch)|"
    r"(?P<ad_slot>adv|advert|advertisement|advertising|reklam|ads?-(?:slot|unit|container|banner|wrapper|space))|"
    r"(?P<account>access|account|subscriber)-(?:login|sign-in|access|status))(?:-|$)"
)
_EMBED_TITLE = re.compile(
    r"(?:(?:embedded |external )?[\w’'-]{1,28}(?: [\w’'-]{1,28})? (?:content|post|video|içeriği)|"
    r"contenido de [\w’'-]{1,28})", re.I,
)
_EMBED_VIEW = re.compile(
    r"(?:(?:this|the) (?:content|post|video) can (?:also )?be viewed on "
    r"(?:the (?:site|website) it (?:originates|comes) from|(?:the|its) original (?:site|website|platform))|"
    r"(?:view|watch) (?:this|the) (?:content|post|video) on (?:the|its) original (?:site|website|platform)|"
    r"bu içerik (?:kaynak|orijinal) sitede (?:de )?görüntülenebilir|"
    r"este contenido también se puede ver en (?:el sitio original|su sitio de origen))[.!]?", re.I,
)
_LOGIN_PROMPT = re.compile(
    r"(?:(?:already (?:a )?(?:subscriber|member|registered)|have an account)\? (?:log|sign) in|"
    r"zaten (?:üye|abone) misiniz\? giriş yap(?:ın)?|¿ya eres suscriptor\? inicia sesión)[.!]?", re.I,
)
_LOGGED_IN = re.compile(
    r"(?:you(?: are|['’]re) (?:now )?(?:logged|signed) in|giriş yaptınız|has iniciado sesión)[.!]?", re.I,
)
_SWITCH = re.compile(
    r"(?:switch accounts?|use another account|hesap değiştir(?:in)?|cambiar de cuenta)[.!]?", re.I,
)
_MAIL_TITLE = re.compile(
    r"(?:(?:get|subscribe to|sign up for|join) (?:the |our )?(?:(?:daily|weekly|email) )?newsletter|"
    r"bültenimize (?:katılın|abone olun)|suscríbete a nuestro boletín)[!.]?", re.I,
)
_MAIL_REQUEST = re.compile(
    r"(?:(?:(?:(?:stay|keep) up to date (?:on|with)|get) [^.!?:\"“”]{0,128}"
    r"\b(?:news|updates|newsletter|offers)\b[^.!?:\"“”]{0,96}[.!] )?"
    r"(?:enter|add|submit) your e-?mail(?: address)?(?: below)? to "
    r"(?:(?:be added to|join) (?:our|the) mailing list|(?:receive|subscribe to) (?:our|the) newsletter)|"
    r"bültenimize katılmak için e-?posta adresinizi (?:aşağıya )?girin|"
    r"introduce tu correo electrónico para (?:recibir nuestro boletín|unirte a nuestra lista))[.!]", re.I,
)
_CONNECT = re.compile(r"(?:connect with us|stay connected|bize katılın|conecta con nosotros)[!.]?", re.I)
_MAIL_LINK = re.compile(
    r"(?:(?:want to (?:keep up with|stay up to date (?:with|on)) (?:the )?(?:(?:latest|breaking) )?news\? "
    r"(?:subscribe|sign up) (?:to|for) (?:our|the) (?:email |daily |weekly )?newsletter)|"
    r"(?:haberleri takip etmek ister misiniz\? bültenimize abone olun)|"
    r"¿quieres estar al día\? suscríbete a nuestro boletín)[.!]", re.I,
)
_WELCOME = re.compile(
    r"(?:(?:thank you|thanks)[!.] (?:please )?check your (?:inbox|e-?mail)(?: now)? "
    r"for (?:your|a) (?:welcome|confirmation) e-?mail|"
    r"teşekkürler[!.] onay mesajı için gelen kutunuzu kontrol edin|"
    r"gracias[!.] revisa tu bandeja de entrada para confirmar tu suscripción)[!.]", re.I,
)
_FORM_ERROR = re.compile(
    r"(?:(?:there was (?:an? (?:issue|error)|a problem) (?:with|submitting) the form|"
    r"(?:the )?form submission failed)[!.] (?:please )?try again|"
    r"form gönderilemedi[!.] lütfen tekrar deneyin|"
    r"error al enviar el formulario[!.] inténtalo de nuevo)[!.]", re.I,
)
SERVICE_BOXES = {"newsletter_form", "editorial_checks", "account", "invite", "embed", "ad_slot", "choice_panel"}


def service_label(fields: dict[str, str]) -> str:
    """Limit markup to a small group type. Labels alone never move prose."""
    if not ("class" in fields or "id" in fields):
        return ""
    if fields.get("role", "").strip().lower() not in {"", "dialog", "tooltip", "group", "region"}:
        return ""
    for name in (fields.get("class", ""), fields.get("id", "")):
        if len(name) > 1024:
            continue
        if not re.search(r"letter|subscri|mailing|bülten|boletín|check|verific|doğrulama|"
                         r"consent|embed|message|access|account|dropdown|select|açılır|"
                         r"adv|reklam|ads?[-_]", name, re.I):
            continue
        for raw in name.split():
            label = re.sub(r"[-_]+|(?<=[a-z])(?=[A-Z])", "-", raw).lower()
            if label in {"dropdown", "select-menu", "choice-dropdown", "açılır-menü"}:
                return "choice_menu"
            if _FORM_LABEL.search(label):
                return "newsletter_form"
            if _CHECK_LABEL.search(label):
                return "editorial_checks"
            if (slot := _SERVICE_LABEL.search(label)) and slot.lastgroup:
                return slot.lastgroup
    return ""


_NEXT_ACTION = re.compile(
    r"(?:get started|start now|continue|next|show (?:me )?(?:options|offers|plans)|get (?:my )?(?:quote|offer)|"
    r"(?:hemen )?başla(?:yın)?|devam et|ileri|teklif al(?:ın)?|seçenekleri gör)[!→›]*", re.I,
)
_DIRECT = re.compile(
    r"(?:get|find|discover|try|save|borrow|choose|compare|see|create|build|select|explore) |"
    r".{1,112}\b(?:bulun|seçin|keşfedin|karşılaştırın|edinin|oluşturun|inceleyin|deneyin)$", re.I,
)


def _choice_panel(parts: list[Block]) -> bool:
    """Require a visible default repeated in the menu and a final action link."""
    if len(parts) != 6:
        return False
    title, prompt, question, chosen, menu, button = parts
    m = title.article
    if (not m or not (m.scope or m.main) or m.small_print != "title"
            or not 8 <= len(title.text) <= 100 or not 15 <= len(prompt.text) <= 160
            or not 5 <= len(question.text) <= 80 or not question.text.endswith("?")
            or not 3 <= len(chosen.text) <= 64 or not len(chosen.text) + 4 <= len(menu.text) <= 400
            or not menu.text.startswith(chosen.text + " ") or not _DIRECT.match(prompt.text)
            or len(button.text) > 48 or button.link_ratio != 1 or not _NEXT_ACTION.fullmatch(button.text)):
        return False
    for b in parts:
        a = b.article
        if (not a or a.scope != m.scope or a.main != m.main or b.region != title.region
                or b.kind != "paragraph" or a.box or a.hint or a.paper or a.page_form or a.figure
                or a.widget or a.publication or a.interactive or b.literal_spans or b.math_images
                or b.notation or (b is not button and b.link_ratio) or mask(b.text)[1]
                or re.search(r'[“”"«»!]|[.?](?: |$)', b.text.rstrip("?") if b is question else b.text)
                or has_number_or_negation(re.sub(r"\d+", "", b.text) if b is prompt else b.text)):
            return False
    return True


def mark_service(blocks: list[Block], start: int, kind: str) -> None:
    size = len(blocks) - start
    if kind == "ad_slot":
        if size != 1:
            return
        b = blocks[start]
        m = b.article
        if (m and not (m.small_print or m.hint or m.interactive or m.widget or m.figure or m.box
                       or m.page_form or m.publication or b.literal_spans or b.notation or b.math_images)
                and b.kind in {"heading", "paragraph"} and not b.link_ratio and len(b.text) <= 32
                and b.text.strip(" -–—:").casefold() in AD_LABELS):
            blocks[start] = replace(b, article=replace(m, box=(kind, size)))
        return
    if kind not in SERVICE_BOXES or not 2 <= size <= 10:
        return
    b = blocks[start]
    if kind == "choice_panel" and (size != 6 or not _choice_panel(blocks[start:])):
        return
    if kind in {"embed", "invite", "account"}:
        if size != (3 if kind == "account" else 2) or len(b.text) > 90:
            return
        second = blocks[start + 1]
        if second.kind != "paragraph" or len(second.text) > 340 or b.link_ratio:
            return
        if kind == "account":
            link = blocks[start + 2]
            if (b.kind != "paragraph" or second.link_ratio or link.kind != "paragraph"
                    or link.link_ratio != 1 or len(link.text) > 48 or not _SWITCH.fullmatch(link.text)
                    or not _LOGIN_PROMPT.fullmatch(b.text) or not _LOGGED_IN.fullmatch(second.text)):
                return
        elif b.kind != "heading" or has_number_or_negation(b.text) or has_number_or_negation(second.text):
            return
        elif kind == "embed":
            if (not 0 < second.link_ratio < 0.65 or not _EMBED_TITLE.fullmatch(b.text)
                    or not _EMBED_VIEW.fullmatch(second.text)):
                return
        elif second.link_ratio or not _MAIL_TITLE.fullmatch(b.text) or not _MAIL_REQUEST.fullmatch(second.text):
            return
    elif kind == "newsletter_form":
        pitch = blocks[start + 1]
        if (b.kind != "heading" or pitch.kind != "paragraph" or len(pitch.text) > 500
                or not (_DELIVERY.fullmatch(pitch.text) or _CONFIRM.fullmatch(pitch.text))):
            return
    if (b.article and not b.article.box and b.region in {"article", "main"}
            and (kind != "editorial_checks" or b.kind == "paragraph")):
        blocks[start] = replace(b, article=replace(b.article, box=(kind, size)))


_AFFILIATE = re.compile(
    r"(?:disclosure\s*:\s*(?:if|when) you (?:buy|shop|make a purchase) "
    r"(?:via|using|through) (?:our )?affiliate links,? (?:i|we) (?:may|can) (?:earn|receive) "
    r"a (?:small )?commission\.?(?: \(disclosures?\))?|"
    r"(?:[^\W\d_][\w’'-]{0,23} ){1,4}(?:has|have) affiliate partnerships?\. "
    r"we (?:may )?receive compensation (?:if|when) you (?:click on a link and )?make a purchase\.|"
    r"açıklama\s*:\s*(?:bu |ortaklık )?bağlantılar(?:ı kullanarak| üzerinden) "
    r"alışveriş yaparsanız,? (?:küçük bir )?komisyon (?:kazanabiliriz|alabiliriz)\.)"
    r"(?: (?:learn more|daha fazla bilgi)[.!]?)?", re.I,
)
_PUBLICATION = re.compile(
    r"this (?:article|story|piece) was (?:originally )?(?:published|featured) in "
    r"[^.!?]{3,88} newsletter\. (?:sign up|subscribe)(?: for it)? here[.!]", re.I,
)
_FOLLOW = re.compile(
    r"follow [^.!?]{1,56} on (?:instagram|facebook|twitter|linkedin|bluesky)\b"
    r"[^.!?]{0,88}\bsubscribe to [^.!?]{0,64}\bnewsletter\b[^.!?]{0,100}\binbox[.!]", re.I,
)
_FUNDS = re.compile(
    r"(?:this (?:story|article|report|coverage) is (?:funded|supported) by (?:our )?readers|"
    r"(?:enjoyed|like|liked) this (?:article|story|piece|report)\?|"
    r"bu (?:haber|yazı|makale) (?:okurlarımız|okuyucularımız) tarafından|"
    r"este (?:artículo|reportaje) (?:es|está) financiad[oa] por)", re.I,
)
_BUTTON = re.compile(
    r"(?:donate(?: now| today)?|support (?:[\w’'-]{1,24} ){0,4}[\w’'-]{1,24}|"
    r"(?:şimdi )?bağış yap(?:ın)?|(?:bize )?destek olun|donar(?: ahora)?)[!.]?", re.I,
)
_GIFT = re.compile(
    r"\b(?:donations?|donat(?:e|ing)|contribut(?:e|ing|ions?)|bağış\w*|donaci[oó]n\w*)\b", re.I,
)
_REPORTING = re.compile(
    r"\b(?:our (?:news|stories|newsroom|reporting|coverage|journalism)|newsroom|"
    r"journalis[mt]s?|publishing|paywalls?|reporting|habercili\w*|gazeteci\w*|periodismo)\b", re.I,
)


def _plain(d: Decision, *, service: bool = False, response: bool = False) -> bool:
    b = d.block
    m = b.article
    return bool(m and b.region in {"article", "main", "body"} and b.kind in {"paragraph", "heading"}
                and ((d.action == "keep" and d.reasons in {("prose",), ("structured",), ("context",)})
                     or (response and d.action == "review"
                         and d.reasons in {("web_ui",), ("detached_from_body",)}))
                and not d.review_spans
                and not (m.hint or (m.box and not service)
                         or m.figure or m.widget or m.interactive or m.paper or m.publication
                         or b.literal_spans or b.notation or b.math_images or d.masks)
                and len(b.text) <= 640 and not b.text.startswith(('"', '“', '«', '‘', '„'))
                and not mask(b.text)[1])


def _same(a: Decision, b: Decision) -> bool:
    x, y = a.block, b.block
    return bool(x.article and y.article and x.region == y.region and x.article.main == y.article.main
                and x.article.scope == y.article.scope)


def _notice(d: Decision, *, opening: bool) -> bool:
    b = d.block
    t = b.text
    if (not _plain(d) or b.kind != "paragraph" or len(t) > 360 or b.link_ratio >= 0.5
            or has_number_or_negation(t)):
        return False
    if b.link_ratio and (_PUBLICATION.fullmatch(t) if opening else _FOLLOW.fullmatch(t)):
        return True
    return _AFFILIATE.fullmatch(t) is not None


_SHOP_LABEL = re.compile(
    r"(?:affiliate |advertis(?:ing|er) )?disclosure|commission notice|"
    r"açıklama|komisyon bildirimi|ortaklık açıklaması", re.I,
)
_SHOP_LINK = re.compile(
    r"(?:(?:please note|(?:affiliate )?disclosure|note)\s*:\s*"
    r"(?:if|when) you (?:decide to )?(?:buy|shop|purchase|make a purchase)"
    r"(?: a product| something)? (?:through|via|using) (?:one of )?(?:a |the |our )?"
    r"(?:affiliate )?links?(?: on (?:our|this|the) (?:site|page|website))?,? "
    r"(?:i|we) (?:may|can) (?:earn|receive) a (?:small )?commission"
    r"(?: without (?:any )?(?:additional|extra) cost to you)?\."
    r"(?: (?:these commissions|this) helps? (?:to )?support (?:our|the|this) (?:site|work)\.)?"
    r" (?:learn|read) more(?: here)?[.!]?|"
    r"(?:not|açıklama)\s*:\s*(?:bu |ortaklık )?bağlantılar(?:ı kullanarak| üzerinden) "
    r"alışveriş yaparsanız,? (?:küçük bir )?komisyon (?:kazanabiliriz|alabiliriz)\. "
    r"(?:daha fazla (?:bilgi|oku)|ayrıntılar)[.!]?)", re.I,
)
_AFFILIATE_INTRO = re.compile(
    r"yazılarımızda (?:bazen )?ortaklık bağlantıları (?:bulunur|kullanıyoruz)\. "
    r"bu bağlantılar üzerinden alışveriş yaparsanız,? (?:küçük bir )?komisyon (?:alabiliriz|kazanabiliriz)\.|"
    r"(?:in our (?:articles|content),? )?we (?:sometimes |occasionally |may )?"
    r"(?:include|use) affiliate links\. "
    r"(?:should you|if you|when you) (?:click|buy|shop) (?:on|through|via) "
    r"(?:our|the|these) links,? we (?:may|can) (?:earn|receive) a (?:small )?commission"
    r"(?:,? (?:at|though this incurs) no (?:extra|additional) cost to you)?\."
    r"(?: (?:your use of this (?:website|site) (?:signifies|indicates) your acceptance of|"
    r"by using this (?:website|site),? you accept) our terms(?: and conditions)? "
    r"(?:and|as well as) (?:our )?privacy policy\.)?", re.I,
)
_LEARN = re.compile(r"(?:(?:learn|read) more|daha fazla (?:bilgi|oku)|ayrıntılar)[.!]?", re.I)
_SHARE = re.compile(r"share(?: this(?: article)?)?|paylaş|yazıyı paylaş", re.I)


def _notice_control(d: Decision, anchor: Decision) -> bool:
    b = d.block
    m = b.article
    return bool(m and _same(d, anchor) and b.kind == "paragraph" and len(b.text) <= 100
                and not (m.box or m.figure or m.hint or m.paper or m.publication or m.widget or m.interactive
                         or d.masks or d.review_spans or b.literal_spans or b.math_images or b.notation))


def _opening_disclosure(ds: list[Decision], first: int, last: int) -> bool:
    if first == 0 or first + 4 > last:
        return False
    label, note, share, links = ds[first - 1:first + 3]
    b = note.block
    if (b.kind != "paragraph" or b.region not in {"main", "article"} or b.link_ratio
            or label.reasons != ("detached_from_body",) or label.block.link_ratio
            or len(label.block.text) > 50 or len(links.block.text) > 100
            or not _SHOP_LABEL.fullmatch(label.block.text) or not _plain(note)
            or not _AFFILIATE_INTRO.fullmatch(b.text)):
        return False
    return (len(set(links.block.text.casefold().split())) >= 2
            and _plain(share) and not share.block.link_ratio and _SHARE.fullmatch(share.block.text) is not None
            and links.action != "keep" and links.reasons == ("link_collection",) and links.block.link_ratio == 1
            and all(_notice_control(d, note) for d in (label, share, links)))


_INDEPENDENT_PICKS = re.compile(
    r"(?:products are (?:chosen|selected) independently by our editors|"
    r"our editors (?:independently (?:select|choose) products|(?:select|choose) products independently))\. "
    r"(?:purchases (?:made )?(?:through|via) our links (?:may|can) earn us a (?:small )?commission|"
    r"we may earn a (?:small )?commission (?:if|when) you buy through our links)\.|"
    r"(?:ürünleri editörlerimiz|editörlerimiz ürünleri) bağımsız olarak seçer\. "
    r"bağlantılarımız üzerinden alışveriş yaparsanız,? (?:küçük bir )?komisyon kazanabiliriz\.", re.I,
)
_TRUST_HEADING = re.compile(
    r"(?:why (?:should you )?trust (?P<who>[\w ’'-]{2,48})|(?:bize neden|neden bize) güvenmelisiniz)\?", re.I,
)
_TESTING_LINK = re.compile(
    r"(?:(?:learn|read) more about our (?:product )?testing(?: process)?|"
    r"how we test(?: products)?|ürünleri nasıl test ediyoruz|test sürecimiz hakkında daha fazla bilgi)[.?]?", re.I,
)
_BUYING_GUIDE = re.compile(
    r"(?:our (?:mission|goal)|[\w ’'-]{2,48}['’]s mission) is to help you (?:buy|choose|find) [^.!?]{3,128}\. "
    r"our (?:team|experts|editors)\b[^.!?]{1,80}\b(?:test|review|vet|evaluate) [^.!?]{3,144}\.|"
    r"amacımız [^.!?]{3,104} yardımcı olmak(?:tır)?\. "
    r"(?:ekibimiz|uzmanlarımız|editörlerimiz) [^.!?]{3,160} (?:test eder|değerlendirir|inceler)\.", re.I,
)


def _testing_panel(ds: list[Decision], first: int, last: int) -> dict[int, str]:
    """Require both a separate disclosure and a linked testing policy before the story."""
    if not first or first + 5 > last or ds[first - 1].reasons != ("article_title",):
        return {}
    note = ds[first]
    b = note.block
    if (b.kind != "paragraph" or b.region not in {"main", "article"} or b.link_ratio
            or len(b.text) > 240 or not _same(note, ds[first - 1]) or not _plain(note)
            or not _INDEPENDENT_PICKS.fullmatch(b.text)):
        return {}
    start = first + 1
    credit = ds[start]
    if (credit.reasons == ("article_caption",) and _same(note, credit)
            and "signed_photo" in credit.evidence and not credit.kept_text):
        start += 1
    if start + 4 > last:
        return {}
    title, pitch, details = ds[start:start + 3]
    if (title.block.kind != "heading" or pitch.block.kind != "paragraph"
            or details.reasons != ("link_collection",) or details.block.link_ratio != 1
            or not _notice_control(details, note) or not _TESTING_LINK.fullmatch(details.block.text)):
        return {}
    for d in (title, pitch):
        text = d.block.text
        if (d.block.link_ratio or not _same(note, d) or not _plain(d) or has_number_or_negation(text)
                or re.search(r'["“”«»]', text)):
            return {}
    heading = _TRUST_HEADING.fullmatch(title.block.text)
    if not heading or not _BUYING_GUIDE.fullmatch(pitch.block.text):
        return {}
    who = (heading["who"] or "us").casefold()
    if who != "us" and not pitch.block.text.casefold().startswith((who + "'s ", who + "’s ")):
        return {}
    return dict.fromkeys((first, start, start + 1), "article_promotion")


def _purchase_note(rows: list[_Observed], ds: list[Decision], first: int, last: int) -> int | None:
    """Require a separate link button before the notice and a new section after it."""
    found = None
    for i in range(first + 2, last - 1):
        note = ds[i]
        b = note.block
        if (b.kind != "paragraph" or not 0 < b.link_ratio < 0.25 or not 60 <= len(b.text) <= 360
                or ds[i - 1].block.link_ratio != 1 or ds[i + 1].block.kind != "heading"
                or not _plain(note) or not _SHOP_LINK.fullmatch(b.text)):
            continue
        button, heading = ds[i - 1], ds[i + 1]
        if (button.reasons not in {("link_collection",), ("ui_text",)}
                or not _notice_control(button, note) or not _LEARN.fullmatch(button.block.text)
                or not _plain(heading) or heading.block.link_ratio or not _same(note, heading)):
            continue
        if found is not None:
            return None
        found = i
    if found is None:
        return None
    note = ds[found]
    after = found + 2
    if ds[after].block.kind == "heading":
        if not _same(note, ds[after]) or not _plain(ds[after]) or ds[after].block.link_ratio:
            return None
        after += 1
    if (after > last or ds[found - 2].block.text == ds[after].block.text
            or any(not rows[k].dense or rows[k].flags or not _same(note, ds[k])
                   or ds[k].reasons != ("prose",) or not _plain(ds[k]) for k in (found - 2, after))):
        return None
    return found


def _button(d: Decision, end: Decision) -> bool:
    b, m = d.block, d.block.article
    return bool(m and _same(end, d) and b.kind == "paragraph" and b.link_ratio == 1 and not d.kept_text
                and not (m.hint or m.interactive or m.figure or m.widget or b.literal_spans or d.masks
                         or b.notation or b.math_images) and _BUTTON.fullmatch(b.text))


def _appeal(ds: list[Decision], last: int) -> range:
    """Use the independent link at the end as a hard boundary."""
    end = ds[last]
    b = end.block
    if not _plain(end) or b.kind != "paragraph" or not _GIFT.search(b.text) or b.link_ratio >= 0.35:
        return range(0)
    if (last >= 2 and last + 1 < len(ds) and b.region == "article"
            and ds[last + 1].block.region == "footer" and ds[last - 1].reasons == ("ui_text",)
            and ds[last - 2].reasons == ("article_metadata",)
            and _same(ds[last - 1], end) and _same(ds[last - 2], end)
            and b.link_ratio and re.match(r"support [^!.?]{2,48}! donate\b", b.text, re.I)
            and re.search(r"\b(?:buy|purchase)\b", b.text, re.I) and re.search(r"\blinks?\b", b.text, re.I)
            and not has_number_or_negation(b.text)):
        return range(last, last + 1)
    if last + 1 >= len(ds):
        return range(0)
    j = last + 1
    extra = ds[j]
    if (j + 1 < len(ds) and _same(end, extra) and not extra.kept_text and extra.block.link_ratio >= 0.85
            and "|" in extra.block.text and extra.block.kind == "paragraph"):
        j += 1
    if not _button(ds[j], end):
        return range(0)
    # A short closing paragraph may have been detached by the link.
    # It still counts against interpreting this as the end of a story.
    for item in ds[j + 1:j + 4]:
        after = item.block
        if not _same(end, item) or not after.article or after.article.hint:
            break
        if (after.kind in {"quote", "code", "table"}
                or (after.kind == "paragraph" and after.link_ratio < 0.35 and word_count(after.text) >= 4)):
            return range(0)
    button = ds[j].block.text.casefold()
    gifts = reporting = asks = 0
    for i in range(last, max(-1, last - 12), -1):
        d, x = ds[i], ds[i].block
        if not _plain(d) or not _same(end, d) or x.link_ratio >= 0.35:
            break
        # A donation request may name a campaign year and a suggested gift.
        # Percentages, measurements and unrelated numbers need closer review.
        digits = re.sub(r"\b(?:19|20)\d{2}\b", "", x.text)
        if _GIFT.search(x.text):
            digits = re.sub(r"[$£€₺]\s?\d{1,3}(?:[.,]\d\d)?\b", "", digits)
        if any(c.isdecimal() for c in digits):
            break
        if x.kind == "paragraph":
            gifts += bool(_GIFT.search(x.text))
            asks += bool(re.search(r"\b(?:your (?:gift|donation|contribution)|support our|"
                                   r"(?:please )?(?:donate|contribute) (?:now|today|as|to))\b", x.text, re.I))
            reporting += bool(_REPORTING.search(x.text))
        if i == last or x.link_ratio or len(x.text) > 128 or not reporting:
            continue
        if (i == last - 1 and _FUNDS.match(x.text) and not has_number_or_negation(x.text)
                and not has_number_or_negation(re.sub(r"\bno (?:ads|paywalls?)\b", "", b.text, flags=re.I))
                and re.search(r"\b(?:your|you|sizin|desteğiniz\w*|tu|su)\b", b.text, re.I)
                and (x.kind == "heading" or (i and ds[i - 1].block.article
                                            and ds[i - 1].block.article.hint == "article_metadata"))):
            return range(i, last + 1)
        if (x.kind == "heading" and x.text.casefold() == button and gifts >= 2
                and reporting >= 2 and asks >= 2
                and last - i >= 3 and all(a.block.kind == "paragraph" for a in ds[i + 2:last + 1])):
            return range(i, last + 1)
    return range(0)


_CITED_FACT = re.compile(
    r"\b(?:stud(?:y|ies)|report(?:ed|s)?|according to|interview|said|analysis|found|source|survey|data|"
    r"measured|explains?|speaking|araştırma\w*|veriler\w*|söyledi\w*|kaynak\w*|belirtti\w*)\b", re.I,
)
_AGENCY_CALL = re.compile(
    r"^(?:ready to|looking for|want to|need)\b[^?!]{5,115}\? (?:partner|work|collaborate) with\b|"
    r"^[^?!]{5,115}\bhazır mısınız\? [^?!]{3,75}\b(?:ile çalışın|ile iletişime geçin)\b", re.I,
)
_AGENCY_LINK = re.compile(
    r"\b(?:(?:explore|discover|browse|see) our|(?:hizmetlerimizi|çalışmalarımızı|örneklerimizi) "
    r"(?:inceleyin|keşfedin))\b", re.I,
)
_AGENCY_LEAD = re.compile(
    r"^(?:if (?:you(?: are|['’]re)|your team is) ready to|when you(?: are|['’]re) ready to|"
    r"[^?!]{0,90}\bhazırsanız)\b", re.I,
)
_ASSIST = re.compile(r"\b(?:can help|can assist|yardımcı olabilir\w*|destek olabilir\w*)\b", re.I)
_OUR_TEAM = re.compile(r"\b(?:our (?:team|experts|specialists)|ekibimiz\w*|uzmanlarımız\w*)\b", re.I)


def _proper_pairs(text: str) -> set[tuple[str, str]]:
    words = [w.strip(".,:") for w in text.split()]
    return {(a, b) for a, b in zip(words, words[1:])
            if a.isalpha() and b.isalpha() and a[0].isupper() and b[0].isupper()
            and len(a) >= 3 and len(b) >= 3 and a.casefold() not in {"our", "your", "the", "bizim"}}


def service_call(text: str) -> bool:
    return (70 <= len(text) <= 600 and bool(_AGENCY_CALL.match(text)) and bool(_AGENCY_LINK.search(text))
            and not _CITED_FACT.search(text) and text.count("?") == 1 and not re.search(r'["“”«»]', text))


def _sales_pair(ds: list[Decision], boxes: list[int], first: int, offer: range) -> dict[int, str]:
    """Require matching pitches around a section, a writer card and a separate estimate button."""
    if not offer:
        return {}
    card = next((i for i in boxes if i + 4 == offer.start and ds[i].block.article
                 and ds[i].block.article.box == ("writer_role", 4)), -1)
    if card < first + 6:
        return {}
    right = card - 1
    d = ds[right]
    b = d.block
    m = b.article
    if (not m or not m.paragraph_parent or b.kind != "quote" or m.figure or m.hint or m.page_form
            or m.widget or m.publication or m.interactive or m.box or m.paper or b.literal_spans or b.math_images
            or b.notation or d.masks or d.review_spans or d.action != "keep" or d.reasons != ("structured",)
            or not 0 < b.link_ratio < 0.25 or not _same(d, ds[card]) or not _same(d, ds[offer.start])
            or not service_call(b.text) or mask(b.text)[1] or has_number_or_negation(b.text)):
        return {}
    names = _proper_pairs(b.text)
    if not names:
        return {}
    headings = answers = 0
    for i in range(right - 1, max(first, right - 32), -1):
        part = ds[i]
        x, mark = part.block, part.block.article
        if (not mark or not _same(d, part) or not _plain(part) or mark.page_form
                or x.link_ratio >= 0.35 or mark.component):
            return {}
        if x.kind == "heading":
            if x.link_ratio or not mark.outline or mark.outline[0] != m.paragraph_parent:
                return {}
            headings += 1
        elif x.kind == "paragraph":
            if mark.paragraph_parent != m.paragraph_parent:
                return {}
            if (headings >= 2 and answers >= 2 and ds[i + 1].block.kind == "heading"
                    and _AGENCY_LEAD.match(x.text) and _ASSIST.search(x.text) and _OUR_TEAM.search(x.text)
                    and not _CITED_FACT.search(x.text) and not x.link_ratio
                    and names.intersection(_proper_pairs(x.text))
                    and not has_number_or_negation(x.text) and not re.search(r'["“”«»]', x.text)
                    and ds[i - 1].reasons == ("prose",) and not ds[i - 1].block.text.endswith((":", "："))):
                return {i: "article_promotion", right: "article_promotion"}
            answers += 1
    return {}


def _closing_offer(rows: list[_Observed], ds: list[Decision], last: int) -> range:
    """An explicit sales button follows a short promo after the author's biography."""
    if last < 2 or last + 1 >= len(ds):
        return range(0)
    bio, title, end, link = ds[last - 2:last + 2]
    if (bio.reasons != ("article_bio",) or not all(_same(end, d) for d in (bio, title, link))
            or not _plain(title) or not _plain(end) or title.block.kind != "heading"
            or end.block.kind != "paragraph" or rows[last - 1].words > 14 or rows[last].words > 36
            or title.block.link_ratio or end.block.link_ratio or link.block.link_ratio != 1
            or link.reasons != ("link_collection",) or link.masks or link.block.literal_spans
            or not link.block.article or link.block.article.interactive
            or has_number_or_negation(title.block.text + " " + end.block.text)):
        return range(0)
    if re.fullmatch(r"(?:(?:get|request) (?:a|your) free (?:quote|estimate)|"
                    r"ücretsiz teklif al(?:ın)?|obtener presupuesto gratis)[!.]?", link.block.text, re.I):
        return range(last - 1, last + 1)
    return range(0)


_DELIVERY = re.compile(
    r"(?:(?:join|get|receive|subscribe|sign up)\b.{8,255}\b(?:in|to|into) your inbox|"
    r"(?:günlük |haftalık )?bültenimize abone olun.{0,128}gelen kutunuza gelsin|"
    r"(?:suscríbete|recibe|únete)\b.{8,180}\ben tu bandeja de entrada)[.!]", re.I,
)
_CONFIRM = re.compile(
    r"(?:you(?: have|['’]ve) (?:successfully )?subscribed|you['’]re (?:now )?subscribed|"
    r"(?:başarıyla )?abone oldunuz|te has suscrito(?: correctamente)?)[.!]?", re.I,
)
_CHECKS = re.compile(
    r"(?:fact[- ]checked|proofread|peer[- ]reviewed(?: publication)?|"
    r"reputable (?:source|news agency)|trusted source|verified|edited|"
    r"doğrulandı|düzeltildi|hakemli yayın|güvenilir kaynak|verificado|revisado)", re.I,
)


def _subscriber_box(rows: list[_Observed], ds: list[Decision], last: int) -> range:
    if last < 3 or last + 1 >= len(rows):
        return range(0)
    before, title, pitch = ds[last - 2:last + 1]
    m = title.block.article
    if not m or not m.box or m.box[0] != "newsletter_form":
        return range(0)
    size = m.box[1]
    if len(pitch.block.text) > 500:
        return range(0)
    message = pitch.block.text
    # The invitation may describe how long readers have subscribed. A
    # delivery promise and an embedded form must corroborate this use.
    if (size > 2 and re.match(r"join\b", message, re.I)
            and re.search(r"\bwe(?:['’]ll| will) send\b", message, re.I)):
        message = re.sub(r"\bfor (?:over |more than )?[1-9]\d? years\b", "", message, count=1, flags=re.I)
    if (not 2 <= size <= 8 or last + size - 1 > len(rows) or title.block.kind != "heading"
            or pitch.block.kind != "paragraph" or before.reasons != ("prose",)
            or before.action != "keep" or before.block.text.endswith((":", "："))
            or not _same(before, title) or not _same(title, pitch)
            or not _plain(title, service=True) or not _plain(pitch)
            or rows[last - 1].words > 10 or rows[last].words > 60
            or title.block.link_ratio or pitch.block.link_ratio
            or has_number_or_negation(title.block.text + " " + message)):
        return range(0)
    success = (re.fullmatch(r"(?:thank you|thanks|teşekkürler|gracias)[!.]?", title.block.text, re.I)
               and _CONFIRM.fullmatch(pitch.block.text))
    if not success and not _DELIVERY.fullmatch(pitch.block.text):
        return range(0)
    # A confirmation can be the form's sibling. In this case the actual
    # subscription heading and control must both be inside the next form.
    if size == 2 and (not success or last + 2 >= len(rows)
                      or not re.search(r"\b(?:newsletters?|bülten\w*|boletín)\b",
                                       ds[last + 1].block.text, re.I)):
        return range(0)
    count = 2 if size == 2 else size - 2
    controls = ds[last + 1:last + 1 + count]
    submit = False
    for index, d in enumerate(controls):
        b = d.block
        if (not b.article or (b.article.scope, b.article.main) != (m.scope, m.main)
                or d.reasons != ("navigation",) or b.kind not in {"paragraph", "heading"}
                or b.literal_spans or b.notation or b.math_images or len(b.text) > 320):
            return range(0)
        if b.region == "form":
            submit |= b.article.interactive
        elif not (size > 2 and index == len(controls) - 1 and b.region == "footer" and b.link_ratio
                  and re.match(r"(?:by (?:submitting|signing up)|kaydolarak|al suscribirte)\b", b.text, re.I)):
            return range(0)
    return range(last - 1, last + 1) if submit else range(0)


def _verification_box(rows: list[_Observed], ds: list[Decision], first: int) -> range:
    intro = ds[first]
    m = intro.block.article
    if not first or not m or not m.box or m.box[0] != "editorial_checks":
        return range(0)
    end = first + m.box[1]
    opener = ds[first - 1]
    if (not 3 <= end - first <= 8 or end >= len(ds)
            or not _same(opener, intro) or not _same(intro, ds[end])
            or opener.kept_text or opener.block.link_ratio != 1
            or not opener.block.article or not opener.block.article.interactive
            or rows[first - 1].words > 5
            or ds[end].reasons != ("article_title",)
            or not _plain(intro, service=True) or intro.reasons != ("prose",)
            or not 0 < intro.block.link_ratio < 0.4 or not intro.block.text.endswith((":", "："))
            or not re.search(r"\b(?:reviewed|checked|verified|incelendi|kontrol edildi|revisado)\b",
                             intro.block.text, re.I)
            or has_number_or_negation(intro.block.text)):
        return range(0)
    labels = set()
    for d in ds[first + 1:end]:
        if (not _plain(d) or d.block.kind != "paragraph" or d.block.link_ratio
                or not _same(intro, d) or not _CHECKS.fullmatch(d.block.text)):
            return range(0)
        labels.add(d.block.text.casefold())
    return range(first, end) if len(labels) == end - first - 1 else range(0)


def _newsletter(rows: list[_Observed], ds: list[Decision], last: int) -> range:
    if not last or last + 1 >= len(ds):
        return range(0)
    head, end, field = ds[last - 1:last + 2]
    a, b = head.block, end.block
    if (b.kind == "paragraph" and _plain(end) and 0 < b.link_ratio < 0.35
            and not has_number_or_negation(b.text) and rows[last].words <= 52
            and re.match(r"unlock [^.!?]{1,60}\bbenefits\b", b.text, re.I)
            and re.search(r"\bnewsletters?\b.{1,48}\balerts?\b.{1,100}\bclick\b", b.text, re.I)
            and _same(end, field) and field.reasons == ("ui_text",)
            and re.fullmatch(r"share this (?:article|story|post)(?: on)?[:!]*", field.block.text, re.I)):
        return range(last, last + 1)
    if (a.kind == "heading" and b.kind == "paragraph" and b.region in {"main", "article"}
            and _plain(head) and _plain(end) and _same(head, end) and not (a.link_ratio or b.link_ratio)
            and field.block.region == "form" and rows[last + 1].words <= 5 and rows[last - 1].words <= 6
            and not has_number_or_negation(a.text + " " + b.text)
            and re.search(r"\bnewsletter\b", a.text, re.I)
            and re.fullmatch(r"(?:get|receive) [^.!?]{1,120}\b(?:to|in) your inbox[.!]", b.text, re.I)
            and re.search(r"\be-?mail\b", field.block.text, re.I)):
        return range(last - 1, last + 1)
    return range(0)


_JOIN = re.compile(
    r"(?:(?:(?:want|looking for) more [^.!?]{1,45}\? )?(?:please )?"
    r"(?:sign up for|subscribe to) [^.!?]{1,74}\bnewsletters? "
    r"(?:(?:to (?:get|receive)|for) (?:the latest|daily|weekly|more) [^.!?]{1,120}|"
    r"and download (?:the |our )?[^.!?]{0,40}\bapp(?: to [^.!?]{1,96})?)|"
    r"(?:günlük|haftalık|son) haberleri (?:almak|okumak) için (?:ücretsiz )?bültenimize abone olun|"
    r"suscríbete a nuestro boletín (?:diario|semanal) para recibir (?:las )?últimas noticias)[.!]", re.I,
)
_READ_GUIDE = re.compile(
    r"(?:please )?(?:read|review) our comment(?:ing)? (?:policy|rules|guidelines) before "
    r"(?:posting|commenting)|yorum yapmadan önce (?:lütfen )?yorum kurallarımızı okuyun", re.I,
)
_RIGHTS = re.compile(
    r"(?:copyright(?: ©)? |© ?)(?:19|20)\d{2} ([^.!?]{2,82})\. "
    r"(all rights reserved|distributed by (?P<agency>[^.!?]{2,68})|click here for reprint permission|"
    r"tüm hakları saklıdır|todos los derechos reservados|tous droits réservés|alle rechte vorbehalten)\.", re.I,
)
_COMMENTS = re.compile(r"(?:view|show|read|see)(?: all)? comments", re.I)
_ACCESS = re.compile(
    r"(?:posting comments|commenting) is (?:now )?(?:limited|restricted) to subscribers(?: only)?\. "
    r"(?:see|view) subscription (?:offers|options)(?: here)?\."
    r"(?: for more information,? (?:visit|see) our faq['’]?s?\.)?", re.I,
)
_OPINION = re.compile(
    r"(?:the )?(?:views|opinions) expressed in (?:reader )?comments are those of "
    r"(?:the |their )?authors?(?: only)? and do not (?:necessarily )?reflect "
    r"(?:the )?(?:views|opinions) of ([^.!?]{2,72})\.", re.I,
)


def _credit_name(text: str) -> bool:
    """Only a short name can occupy the free part of a closing rights statement."""
    words = text.split()
    return (1 <= len(words) <= 8 and words[0][0].isupper() and not has_number_or_negation(text)
            and all(w in {"of", "the", "and", "de", "la", "du", "ve", "&"}
                    or (w[0].isupper() and re.fullmatch(r"(?:[^\W\d_]|['’-])+,?", w))
                    for w in words))


def _following_control(ds: list[Decision], last: int) -> bool:
    """A final paragraph alone cannot establish where a story ends."""
    if last + 1 == len(ds):
        return False
    end, item = ds[last:last + 2]
    b = item.block
    if (not _same(end, item) or item.kept_text or item.masks or b.literal_spans
            or b.math_images or b.notation or len(b.text) > 640):
        return False
    if item.reasons in {("article_print",), ("article_publication",), ("article_share",), ("article_bio",)}:
        return True
    if (item.reasons == ("ui_text",) and b.kind in {"paragraph", "heading"}
            and re.fullmatch(r"share (?:this|the) (?:article|post|story)|(?:yazıyı|haberi) paylaş|"
                             r"compartir (?:este artículo|esta historia)", b.text.rstrip("!:"), re.I)):
        return True
    if (b.kind not in {"heading", "paragraph"} or b.link_ratio or len(b.text) > 90
            or not re.fullmatch(r"related (?:articles|content|stories)|more (?:from|on) [^.!?]{2,55}|"
                                r"ilgili (?:haberler|yazılar)|artículos relacionados", b.text.rstrip(":"), re.I)):
        return False
    links = ds[last + 2:last + 4]
    return (len(links) == 2 and links[0].block.text != links[1].block.text
            and all(_same(end, x) and not x.kept_text and x.block.link_ratio == 1 and not x.masks
                    and x.block.kind in {"list", "heading"} and not x.block.literal_spans for x in links))


_INVITE = re.compile(
    r"(?:(?:interested in|looking for|want|need|if you(?:['’]re| are) looking for)\b[^.!?]{0,78}\bmore\b"
    r"[^.!?]{0,72}[,?] (?:check out|explore|read|see) (?:these|our|the following) "
    r"(?:other |related )?(?:articles|posts|stories|guides)|"
    r"daha fazla [^.!?]{0,60}(?:istiyorsanız|için),? (?:şu|bu|aşağıdaki) yazılara göz atın)[!.]?", re.I,
)
_CHANNEL = re.compile(
    r"\b(?:instagram|facebook|twitter|linkedin|bluesky|youtube|flipboard|tiktok|mastodon|pinterest)\b", re.I,
)
_FOLLOW_US = re.compile(
    r"(?:(?:the [\w-]+ experts at|our (?:editors|team|writers) (?:at|have|can)) [^.!?]{1,94}[!.] )?"
    r"follow [^.!?]{1,56} on [^.!?]{4,128} for (?:the )?(?:latest|more|daily|weekly) [^.!?]{2,90}[!.]", re.I,
)
_BULLETIN = re.compile(
    r"(?:(?:the |our )?[^.!?]{2,64} is (?:a|our) (?:free |new )?(?:daily|weekly|monthly) newsletter"
    r"[^.!?]{0,110}\. (?:get it delivered|sign up|subscribe|join us)\b[^.!?]{0,64}|"
    r"haftalık bültenimiz [^.!?]{2,108}\. (?:ücretsiz )?abone olun)[.!]", re.I,
)
_BOOK_DEMO = re.compile(
    r"(?:(?:power up|grow|boost|build|expand|transform|take) your [^.!?]{2,78}! )?"
    r"(?:book|request|schedule) (?:your|a) (?:free|live|personalized) (?:[\w’-]{2,24} ){0,3}demo"
    r"(?: (?:and|to) [^.!?]{6,110})?[.!]", re.I,
)
_MAIL_FORM = re.compile(
    r"(?:(?:need|want|ready|looking) [^.!?]{0,96}\b(?:subscribe|resubscribe|updates|newsletter)\b[^.!?]{0,60}\? )?"
    r"(?:use|complete|fill (?:in|out)) the form below to (?:sign ?up|subscribe|join)\b"
    r"[^.!?]{0,60}\b(?:newsletter|e-?mail|updates)\b(?P<ending> so (?:that )?you (?:don['’]t|never) miss out)?[!.]",
    re.I,
)
_FEEDBACK = re.compile(
    r"(?:thanks|thank you) for reading[.!] (?:if you have )?(?:any )?(?:comments|feedback|questions)\b"
    r"[^.!?]{0,70}\b(?:send|email|contact|write to)\b[^.!?]{0,120}\[email protected\][.!]", re.I,
)


def _closing_invitation(ds: list[Decision], last: int) -> bool:
    """Require a matching page control beyond the last kept paragraph."""
    d = ds[last]
    b = d.block
    t = b.text
    if (last + 1 >= len(ds) or b.kind != "paragraph" or not _plain(d) or len(t) > 275
            or ds[last - 1].block.text.rstrip().endswith((":", "："))):
        return False
    following = ds[last + 1:last + 4]
    after = following[0].block
    if (not b.link_ratio and after.region == "form" and (form := _MAIL_FORM.fullmatch(t))
            and not has_number_or_negation(t[:form.start("ending")] if form["ending"] else t)):
        fields = [x for x in following if x.block.region == "form" and x.reasons == ("navigation",)]
        return len(fields) >= 2 and any(re.search(r"\be-?mail\b", x.block.text, re.I) for x in fields)
    if has_number_or_negation(t):
        return False
    if not b.link_ratio:
        return bool(_INVITE.fullmatch(t) and len({x.block.text for x in following}) == 3
                    and all(_same(d, x) and x.block.link_ratio == 1 and x.block.kind in {"heading", "paragraph"}
                            and x.reasons in {("link_collection",), ("linked_structure",)}
                            and not (x.masks or x.block.literal_spans or x.block.math_images or x.block.notation)
                            for x in following))
    if b.link_ratio >= 0.35:
        return False
    if after.region == "footer" and _FEEDBACK.fullmatch(t):
        return True
    if b.region not in {"main", "article"}:
        return False
    if _FOLLOW_US.fullmatch(t) and len({m[0].casefold() for m in _CHANNEL.finditer(t)}) >= 2:
        return _following_control(ds, last)
    if _BOOK_DEMO.fullmatch(t):
        return bool(_following_control(ds, last) or (
            _same(d, following[0]) and following[0].reasons == ("link_collection",)
            and after.link_ratio >= 0.52 and re.match(r"(?:related|read more|see also)\s*:", after.text, re.I)))
    if _BULLETIN.fullmatch(t):
        return _following_control(ds, last) or (
            _same(d, following[0]) and after.text.casefold() in {"save", "bookmark", "kaydet"}
            and len(following) > 1 and _same(d, following[1]) and following[1].block.link_ratio == 1
            and re.fullmatch(r"(?:license|print|share) (?:this|the) (?:story|article)",
                             following[1].block.text, re.I) is not None)
    return False


def _role_key(text: str) -> str:
    # Dotted and dotless I can both occur in Turkish job titles set in capitals.
    return text.casefold().replace("i\u0307", "i").replace("ı", "i")


_PRODUCTION_ROLES = frozenset(_role_key(role) for role in {
    "photography", "photographs", "photo editing", "styling", "styling assistance", "prop styling",
    "hair", "makeup", "grooming", "creative direction", "art direction", "production", "set design",
    "illustration", "lighting", "casting", "sound", "sound design", "editing", "camera", "animation",
    "fotoğraf", "yapım", "kurgu", "ses", "ışık", "makyaj", "sanat yönetimi",
})
_REPORTER = re.compile(r" (?:reporter|writer|journalist|correspondent|photographer|editor) ")


def _team_credit(text: str) -> bool:
    """Require distinct roles followed only by names, optionally including a studio."""
    if not text.endswith(".") or text.count(":") < 3:
        return False
    fields = re.split(r"\. (?=[^.:]{1,28}: )", text[:-1])
    if not 3 <= len(fields) <= 8:
        return False
    if re.search(r"\b(?:correction|revised|update|clarification|düzeltme|güncelleme)\b", text, re.I):
        return False
    roles, names = set(), set()
    for field in fields:
        role, _, credit = field.partition(": ")
        name, slash, studio = credit.partition("/")
        role = _role_key(role)
        if (role not in _PRODUCTION_ROLES or not _credit_name(name)
                or (slash and not _credit_name(studio))):
            return False
        roles.add(role)
        names.add(name.casefold())
    return len(roles) == len(fields) and len(names) >= 2


def _agency_credit(text: str) -> bool:
    """A signed dispatch and a second named reporter's contribution share one line."""
    if not text.startswith(("—By ", "— By ", "–By ", "– By ")):
        return False
    byline, sep, rest = text[1:].strip().removeprefix("By ").partition(". ")
    if not sep or not re.fullmatch(r"[^.!?]+ contributed to this (?:report|article|story)\.", rest):
        return False
    # A dispatch can end its dateline with a short state abbreviation.
    location = byline.rpartition(", ")
    name = byline
    if location[1] and re.fullmatch(r"(?:[A-Z]\.){0,3}[A-Z]", location[2]):
        name = location[0]
    role = _REPORTER.search(rest)
    if not role or not _credit_name(rest[:role.start()]):
        return False
    credit = rest[role.end():].partition(" contributed to this ")[0]
    writer, marker, city = credit.partition(" in ")
    return (2 <= word_count(name) <= 6 and 2 <= word_count(writer) <= 5
            and name != writer and not name.startswith(writer + " ")
            and _credit_name(name) and _credit_name(writer) and (not marker or _credit_name(city.rstrip(","))))


def _closing_credit(ds: list[Decision], last: int) -> bool:
    end = ds[last]
    b = end.block
    if (last + 1 == len(ds) or b.kind != "paragraph" or b.link_ratio
            or has_number_or_negation(b.text) or not (_team_credit(b.text) or _agency_credit(b.text))):
        return False
    after = ds[last + 1]
    if after.block.region in {"nav", "footer"} and after.reasons == ("navigation",):
        return True
    return (last + 2 < len(ds) and _same(end, after) and _same(end, ds[last + 2])
            and not after.kept_text and after.block.kind == "paragraph" and after.block.link_ratio == 1
            and not after.masks and _credit_name(after.block.text)
            and ds[last + 2].reasons == ("article_bio",))


def _service_notes(ds: list[Decision], last: int) -> dict[int, str]:
    """Separate linked signup or discussion controls and intact attribution at a story boundary."""
    end = ds[last]
    b = end.block
    if not _plain(end) or b.region not in {"article", "main"} or len(b.text) > 320:
        return {}
    previous = ds[last - 1]
    # Preserve an example introduced by the preceding sentence, even before a control.
    if previous.kept_text.rstrip().endswith((":", "：")):
        return {}
    if _closing_credit(ds, last):
        return {last: "article_credits"}
    if b.kind == "paragraph" and _following_control(ds, last):
        text = b.text
        if text.startswith("***") and text.endswith("***"):
            text = text[3:-3].strip()
        if 0 < b.link_ratio < 0.5 and not has_number_or_negation(text) and _JOIN.fullmatch(text):
            return {last: "article_promotion"}
        if (b.link_ratio < 0.35 and (rights := _RIGHTS.fullmatch(text))
                and not rights[2].lower().startswith("click ") and _credit_name(rights[1])
                and (not rights["agency"] or _credit_name(rights["agency"]))):
            return {last: "article_credits"}

    a = previous.block
    if (not _plain(previous) or a.kind != "paragraph" or not _same(previous, end)
            or not 0 < a.link_ratio < 0.6):
        return {}
    if (0 < b.link_ratio < 0.6 and _READ_GUIDE.fullmatch(b.text.rstrip(".!"))
            and (rights := _RIGHTS.fullmatch(a.text)) and rights[2].lower().startswith("click ")
            and _credit_name(rights[1])):
        return {last - 1: "article_credits", last: "article_comments"}
    if b.kind == "paragraph" and not b.link_ratio and _ACCESS.fullmatch(a.text):
        control = ds[last - 2]
        c = control.block
        if (not control.kept_text and c.link_ratio == 1 and c.kind == "paragraph"
                and not (control.masks or c.literal_spans or c.notation or c.math_images)
                and _same(end, control) and _COMMENTS.fullmatch(c.text)
                and (notice := _OPINION.fullmatch(b.text)) and _credit_name(notice[1])):
            return {last - 1: "article_comments", last: "article_comments"}
    return {}


def _mail_form_start(rows: list[_Observed], first: int) -> int | None:
    """Match a visible email field, a receipt and an incompatible failure state."""
    if first < 1 or first + 2 >= len(rows):
        return None
    b = rows[first - 1].block
    if not (b.region == "form" and b.article and b.article.interactive and len(b.text) <= 320
            and re.search(r"\b(?:e-?mail|e-?posta|correo)\b", b.text, re.I)):
        return None
    success, error, after = rows[first:first + 3]
    region = after.block.region
    if (region not in {"body", "main", "article"} or not after.dense or after.block.kind != "paragraph"
            or not _WELCOME.fullmatch(success.block.text) or not _FORM_ERROR.fullmatch(error.block.text)):
        return None
    for item in (success, error, after):
        text = item.block
        mark = text.article
        if (not mark or (mark.scope, mark.main) != (b.article.scope, b.article.main)
                or text.region != region or text.kind != "paragraph" or mark.hint or mark.box
                or mark.figure or mark.paper or mark.widget or mark.interactive or mark.publication
                or text.literal_spans or text.math_images or text.notation or item.masks):
            return None
    if success.block.link_ratio or error.block.link_ratio:
        return None
    # The form description and email field may occupy adjacent blocks.
    for j in (first - 1, first - 2):
        if j < 0:
            break
        item = rows[j]
        field = item.block
        mark = field.article
        if (not mark or (mark.scope, mark.main) != (b.article.scope, b.article.main)
                or field.region != "form" or "navigation" not in item.flags or field.kind != "paragraph"
                or len(field.text) > 320 or item.masks or field.notation or field.literal_spans
                or field.math_images or field.link_ratio):
            break
        if re.search(r"\b(?:inbox|newsletters?|bülten\w*|boletín)\b", field.text, re.I):
            return j
    return None


def form_interruption(rows: list[_Observed], first: int, reviews: dict[int, str]) -> range:
    """Do not split two substantial paragraphs around a confirmed form."""
    start = _mail_form_start(rows, first)
    if start is None or not start or any(i in reviews for i in range(start - 1, first + 3)):
        return range(0)
    left, right = rows[start - 1], rows[first + 2]
    a, b = left.block, right.block
    x, y = a.article, b.article
    if (not x or not y or (x.scope, x.main) != (y.scope, y.main) or not (x.scope or x.main)
            or a.region != b.region or a.kind != "paragraph" or not left.dense or left.flags or right.flags
            or left.masks or a.literal_spans or a.math_images or x.box or x.hint or x.figure or x.interactive
            or x.widget or x.publication or x.paper or a.text == b.text or a.text.endswith((":", "："))):
        return range(0)
    return range(start, first + 2)


def _message_pairs(rows: list[_Observed], ds: list[Decision], boxes: list[int],
                   first: int, last: int) -> dict[int, str]:
    """Require a complete panel or two mutually exclusive states of a form."""
    found = {}
    for i in boxes:
        if not first < i <= last or i + 1 >= len(ds) or ds[i - 1].block.text.rstrip().endswith((":", "：")):
            continue
        title, message = ds[i:i + 2]
        mark = title.block.article
        if not mark or not mark.box or mark.box[0] not in {"embed", "account", "invite"}:
            continue
        role = mark.box[0]
        if not _plain(title, service=True) or not _plain(message, response=True) or not _same(title, message):
            continue
        if role == "embed":
            if i + 2 > last or not _same(title, ds[i + 2]) or ds[i + 2].reasons != ("prose",):
                continue
        elif role == "account":
            if i + 2 >= len(ds):
                continue
            link = ds[i + 2]
            if (not _notice_control(link, title) or link.reasons != ("link_collection",)
                    or ds[i - 1].reasons != ("prose",) or not _same(title, ds[i - 1])):
                continue
        else:
            # A short invitation may already be in review, leaving just its title.
            if last != (i + 1 if message.kept_text else i):
                continue
            j = i - 1
            before = ds[j]
            if (before.block.kind == "heading" and _same(title, before) and _plain(before)
                    and not before.block.link_ratio and _CONNECT.fullmatch(before.block.text)):
                j -= 1
            if (j < first or ds[j].reasons != ("prose",) or not _same(title, ds[j])
                    or ds[j].block.text.rstrip().endswith((":", "："))):
                continue
            found.update(dict.fromkeys(range(j + 1, i + 2), "article_promotion"))
            continue
        found.update(dict.fromkeys((i, i + 1), "article_metadata"))

    if 0 < first <= last - 2:
        success, error, paragraph = ds[first:first + 3]
        if (_mail_form_start(rows, first) is not None and _plain(success) and _plain(error)
                and paragraph.reasons == ("prose",)):
            found.update(dict.fromkeys((first, first + 1), "article_metadata"))

    end = ds[last]
    b = end.block
    if (b.kind == "paragraph" and 0.3 <= b.link_ratio < 0.8 and _plain(end) and _MAIL_LINK.fullmatch(b.text)):
        j = last - (2 if ds[last - 1].reasons == ("block_copy",) else 1)
        prior = ds[j]
        if (prior.reasons == ("prose",) and _same(end, prior)
                and not prior.block.text.rstrip().endswith((":", "："))):
            found[last] = "article_promotion"
    return found


_READER_START = re.compile(
    r"(?:if you (?:found|enjoyed|liked)|did you (?:make|enjoy|like|try)|looking (?:for|to)|"
    r"enjoyed (?:this|the)|want (?:more|to)|don['’]t (?:miss|let)|never miss|"
    r"bu (?:yazıyı|haberi|tarifi|rehberi)|daha fazla|beğendiyseniz|"
    r"yeni (?:haberleri|yazıları|tarifleri)|bizi takip|tarifi denediniz mi)\b", re.I,
)
_READER_ACTIONS = (
    re.compile(r"\b(?:subscribe|sign up|join (?:our|my)|abone ol\w*|kaydol\w*|kayıt ol\w*)\b", re.I),
    re.compile(r"\b(?:follow (?:us|me|.{1,48} on)|like us on|takip (?:edin|etmeyi|et)|bizi izle\w*)\b", re.I),
    re.compile(r"\b(?:share (?:this|it|the|with)|pin (?:it|this)|paylaş(?:ın|mayı|abilirsiniz))\b", re.I),
    re.compile(r"\b(?:leave a (?:comment|review|star rating)|join the conversation|"
               r"yorum (?:yap|bırak|yaz)\w*|puan ver\w*|yıldız ver\w*)\b", re.I),
    re.compile(r"\b(?:(?:start|try) (?:a |your )?free trial|ücretsiz (?:dene\w*|üyeli\w*))\b", re.I),
)
_DIRECT_OFFER = re.compile(
    r"(?:don['’]t (?:let|miss)|never miss)[^.!?]{1,96}[.!] "
    r"sign up for (?:my|our|a) free [^.!?]{1,100}\b(?:course|list|newsletter|guide|updates?)\b[^.!?]{0,140}[.!]?",
    re.I,
)
_READER_RESPONSE = re.compile(
    r"\b(?:please (?:share|tell us|let us know)[^.!?]{0,65} in the comments(?: below)?|"
    r"yorumlar(?:da|a) [^.!?]{0,60}(?:paylaşın|yazın|belirtin))\b", re.I,
)


def _audience_prompts(ds: list[Decision], first: int, last: int) -> dict[int, str]:
    """Separate linked requests for engagement from independent reporting and advice."""
    found = {}
    for i in range(first + 3, last + 1):
        d = ds[i]
        b = d.block
        m = b.article
        if (d.action != "keep" or b.kind != "paragraph" or not 0 < b.link_ratio < 0.52
                or not 48 <= len(b.text) <= 480 or b.region not in {"article", "main"}
                or not m or not (m.scope or m.main) or m.hint or m.figure or m.box or m.publication
                or m.interactive or m.widget or m.page_form or b.literal_spans or b.notation or b.math_images
                or d.masks or d.review_spans or not _READER_START.match(b.text)
                or any(c.isdecimal() or c in '"“”«»' for c in b.text) or mask(b.text)[1]):
            continue
        direct = i == last and _DIRECT_OFFER.fullmatch(b.text)
        if not direct:
            if (has_number_or_negation(b.text) or re.search(r"\b(?:değil|sakın|takip etmeyin|asla)\b", b.text, re.I)
                    or sum(bool(p.search(b.text)) for p in _READER_ACTIONS) < 2):
                continue
            # Inside the story a dense paragraph on either side is evidence against a panel.
            if last - i > 3 and (ds[i - 1].action == "keep" or ds[i + 1].reasons == ("prose",)):
                continue
        found[i] = "article_promotion"
        if i == last or last - i > 2 or not m.paragraph_parent:
            continue
        reply = ds[i + 1]
        p = reply.block
        if (reply.action == "keep" and p.kind == "paragraph" and p.article
                and p.article.paragraph_parent == m.paragraph_parent and not p.link_ratio and not reply.masks
                and not reply.review_spans and not p.literal_spans and not p.notation and not p.math_images
                and not p.article.hint and not p.article.widget and not p.article.interactive
                and 24 <= len(p.text) <= 240 and "?" in p.text and _READER_RESPONSE.search(p.text)
                and not has_number_or_negation(p.text) and not re.search(r'["“”«»]', p.text)
                and not mask(p.text)[1]):
            found[i + 1] = "article_comments"
    return found


def publisher_reviews(rows: list[_Observed], ds: list[Decision], boxes: list[int]) -> dict[int, str]:
    """Verify separate controls and support from retained paragraphs."""
    first = next((i for i, d in enumerate(ds) if d.kept_text), None)
    if first is None:
        return {}
    last = next(i for i in range(len(ds) - 1, first - 1, -1) if ds[i].kept_text)
    if last - first < 2:
        return {}
    closing = _appeal(ds, last) or _newsletter(rows, ds, last) or _subscriber_box(rows, ds, last)
    offer = range(0) if closing else _closing_offer(rows, ds, last)
    closing = closing or offer
    if not closing and (_notice(ds[last], opening=False) or _closing_invitation(ds, last)):
        closing = range(last, last + 1)
    notes = dict.fromkeys(closing, "article_promotion") if closing else _service_notes(ds, last)
    opening = _notice(ds[first], opening=True)
    checks = _verification_box(rows, ds, first)
    disclosure = _opening_disclosure(ds, first, last)
    start = first + (3 if disclosure else int(opening) + len(checks))
    stop = min(notes, default=last + 1)
    purchase = _purchase_note(rows, ds, start, stop - 1)
    pairs = _message_pairs(rows, ds, boxes, first, last)
    for j in boxes:
        if (not j <= first < j + 5 or j + 7 > last or ds[j].block.article.box != ("choice_panel", 6)):
            continue
        # A short label can already be outside the body. Review the remaining
        # controls only when the following article has independent support.
        if (all(d.reasons == ("detached_from_body",) for d in ds[j:first])
                and all(_plain(d, service=True) for d in ds[first:j + 5])
                and ds[j + 5].reasons == ("link_collection",)
                and _same(ds[j], ds[j + 6]) and ds[j + 6].action == "keep"):
            pairs.update(dict.fromkeys(range(first, j + 5), "article_widget"))
    pairs.update(_testing_panel(ds, first, last))
    pairs.update(_audience_prompts(ds, first, last))
    if offer:
        pairs.update(_sales_pair(ds, boxes, first, offer))
    if not opening and not notes and not checks and not disclosure and purchase is None and not pairs:
        return {}

    def owner(d: Decision) -> tuple[str, int, int] | None:
        b = d.block
        return (b.region, b.article.scope, b.article.main) if b.article else None

    # Repeated notices should neither support one another nor trigger a
    # scan of the entire story for every embedded item.
    anchors = {}
    supported_areas = set()
    for j in range(start, stop):
        if j == purchase or j in pairs:
            continue
        d = ds[j]
        if (d.action != "keep" or d.reasons != ("prose",) or not rows[j].dense or rows[j].flags
                or d.masks or d.block.kind != "paragraph"):
            continue
        area = owner(d)
        if area and anchors.setdefault(area, d.block.text) != d.block.text:
            supported_areas.add(area)

    def supported(edge: int) -> bool:
        return owner(ds[edge]) in supported_areas

    found = {index: reason for index, reason in pairs.items() if supported(index)}
    if opening and supported(first):
        found[first] = "article_promotion"
    if checks and supported(first):
        found.update(dict.fromkeys(checks, "article_metadata"))
    if disclosure and supported(first):
        found[first] = "article_promotion"
        found[first + 1] = "article_share"
    if purchase is not None:
        found[purchase] = "article_promotion"
    if notes and supported(last):
        found.update(notes)
    return found
