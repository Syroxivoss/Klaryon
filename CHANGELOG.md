# Changelog

## Unreleased

### Documentation

- The README reports an outside check of v0.2.0 on the DAnIEL news corpus (1,689 pages in English, Chinese, Polish, Greek and Russian; not pre-registered): highest F1 of four tools, significantly ahead of rs-trafilatura, go-trafilatura and trafilatura.
- The README reports the one-time blind run of v0.2.0 on the sealed WebMainBench part (5,809 pages, 4,049 websites): highest F1 of four tools, tied with rs-trafilatura, significantly ahead of go-trafilatura and trafilatura.

## 0.2.0 (2026-12-31)

### Release

- Frozen and tagged v0.2.0 before the one-time blind run on the sealed WebMainBench part (protocol-wmb-blind.md). `klaryon --version` and the package metadata report 0.2.0.

### Mark and provenance

- Read linked post numbers that count on from a previous page, such as "31", "32" and "33", as forum post markers: a run of linked bare numbers, each one more than the last and at least two blocks apart, of which at least three are followed by an unlinked block of eight words or more. Later pages of a thread keep their replies (three WebMainBench development pages 0.47 to 0.58 word F1 higher, none lower; check part and the other development sets unchanged). Pagination links stand side by side and do not count.
- Keep the rows of a data table that continues the kept text: at least five consecutive table rows of one body or main region, with a kept row or starting at most three blocks after kept text, keep the rows sent to review as interface text or as lying outside the chosen run unless nine in ten of their words are links. Results, rankings and statistics tables with linked names are read again (WebMainBench development pages with tables 76.00 to 77.84 word F1, check part 80.98 to 81.68; development5 tune 78.76 to 79.25). Rows removed as navigation, link collections or copies stay removed.
- Length, density and sentence measures work for Chinese and Japanese: every Han or kana character counts as one word, CJK punctuation separates words, and 。！？ end sentences without a following space. Text without those characters is measured exactly as before, so English, Turkish and other spaced scripts are unchanged (the 385 page set and development2 to development5 give identical results). A Chinese article is no longer read as a page without prose whose menus are its content (WebMainBench development pages not in English 74.95 to 77.93 word F1, precision 70.5 to 77.5). Known loss: two shop pages that mix CJK text into an English product page lose their product text that the no-prose fallback used to keep.
- A form that holds most of the page is read as an ordinary container: the form with the most visible words, at least 100 words and half of the body, not hidden, with no nested form and no editable element. Shops, result services and server framework pages that put the page in one form beside a search box, a basket or a comment box keep their tables and text (WebMainBench development pages with tables 73.06 to 75.65 word F1, check part 79.64 to 80.68; development5 check 76.57 to 80.04). Text areas, input values and option labels stay unread. Known loss: a collection page whose catalogue sits in a search form that its reference leaves out (development3, 0.70 to 0.36).

## 0.1.0 (2026-12-31)

### Mark and provenance

- Keep the repeated subheadings of a template, such as "About" or "Company overview" inside every entry of a profile list: an unlinked heading of four words or fewer printed at least three times in one region, each print directly over a different kept block, is no longer dropped as a copy after its first print.
- Sections added back by the removal reading of non-article pages stay out when they are an advertisement or a contact box: a sponsored label, two offers such as a discount, "now open" or a free quote, or a telephone number. A single call to action is still kept. An article followed by a clinic advertisement in the page body is read without it again.
- Keep the linked titles of a listing whose entries were kept without them: at least three linked headings of three words or more at one level, each directly over a kept summary sentence, subheading, or byline or count line of six words or fewer, are the entries' titles, such as news stories or forum topics. Grids of linked titles with nothing kept under them and titles that point elsewhere, such as "Related: ...", stay out.
- Pages that are not one article are read by removal instead of selection: when the page body or a main container holds at least three headed sections of prose, and no article metadata, publication date before the text or pair of shop controls marks one article or product, the sections set aside only for lying outside the chosen run are kept. Navigation, footers, link collections, consent notices and copies stay removed by their own rules; sections under linked or "related" headings, link grids, review and testimonial boxes, dated posts and text printed twice stay out, and a page whose chosen run already holds ten times what would be added keeps its one body. Known loss: an article followed by a clinic advertisement in the page body (word F1 0.998 to 0.912 in the 385 page set).
- A list that names titles of an earlier list in another order, such as one writer's top ten after another's, keeps its repeated titles; a list copied in the same order is still dropped.
- Landing pages keep the sibling sections of their main text: sections under headings of the same HTML level join it while they hold full sentences, up to a box of reviews, a related list, navigation or the footer. HTML heading blocks now record their level.
- Count runs of unlinked list items that are full sentences of fourteen words or more towards the main span, so a service page written as sentence lists between calls to action is no longer replaced by its customer reviews. Known loss: a shop page whose only text is FAQ answers written as list items (an Apple store buy page in development3) used to keep its whole main container because no main text was found; it now gets a main span that covers only part of the FAQ and drops the rest (word F1 0.78 to 0.49). A fix that allowed one-answer FAQ sections recovered it but lowered the development4 check set and was not kept.
- Keep catalogue cards that are one link each: at least four fully linked titles of three words or more, each followed by a fully linked description sentence of twelve words or more inside the main container, are the page's list rather than navigation.
- Keep the partly linked subtitles of listing cards, such as "Tech conference in Chicago, Illinois" under each linked event title, with their titles: at least five such lines directly under linked headings that open with the same two words describe the cards.
- Leave out shop banners that print one copy of a notice per market: at least four nearby paragraphs outside the main container that end with the same eight words weigh against the main text, so a custom set page is read instead of its shipping slides.
- Read news index cards that print a byline and a date between the linked headline and its summary as cards, so the first group of stories is no longer left out of the main text. A fully linked topic tag line does not join a card.
- Read a page form that holds a site search or a newsletter box: a field group of one-line boxes no longer counts as a field a visitor may have typed. Text areas, lists, password boxes and editable elements still keep the form out.
- Recognize the cookie line "example.dev uses cookies from Google to deliver and enhance the quality of its services" as a notice.
- Carry the main text across an unlinked lead-in of up to twenty words that ends with a colon, such as "Our primary goals are:", when two unlinked list items of at least six words follow it in the same region.
- Count the descriptions of a landing page feature grid towards the main text: at least five consecutive pairs of a short unlinked heading that names a feature, not a question or a sentence, and one unlinked line of six to sixty words in the same region. Offers printed from one template, three or more lines with the same opening words, do not count. The sections of a service page around its signup buttons are read together.
- Let an animated banner of a few repeated words, at least six unlinked lines of up to three words with each text printed three times or more, neither extend nor end the main text. A landing page no longer loses its later sections after a marquee.
- Recognize a cookie window whose buttons share one line, such as "Accept Deny View preferences Save preferences": a line that reads as two or more distinct consent choices counts as the window's controls. "Deny" and "View preferences" join the known choices.
- End an unclosed inline SVG at the first HTML block or phrase element outside an integration point (foreignObject, desc, title), as browsers do. A header icon left open no longer hides the whole page.
- Add `klaryon about`, which prints the Klaryon mark (a prism that turns noisy markup into clean lines of text), the version and a source fingerprint. The fingerprint is a SHA-256 digest over the package's own source files, independent of line endings and install location, so a fingerprint published with a release shows whether a copy is unmodified.
- Add a NOTICE file with the attribution that the Apache License, Version 2.0 asks redistributions and derivative works to keep, and ship it with the package.

### Documentation landing pages and hidden page shells

- Keep the descriptions of documentation cards, a repeated linked title with an unlinked description and an optional short action link. A title is a linked heading inside a main or article container, or a fully linked line of at most eight words anywhere, such as a chapter list. At least three cards must share a region, and their descriptions must outweigh the other dense prose there, so a teaser grid beside a longer article is unchanged. Action links are still removed. A card heading is kept when its description is kept and at least three such headings share a region. The span extension no longer stops at a card title.
- Show a page whose outermost wrappers are hidden with visibility:hidden until its scripts load. Only wrappers that open the body before any text qualify. Wrappers removed with display:none, everything below them and hidden elements deeper in the page stay hidden.
- In article mode, send a buyer review section on a product page to review. A kept heading such as "Customer reviews", "8 Reviews" or "Müşteri yorumları" opens it, and a rating summary such as "4.6 out of 5 stars" or two short dated reviewer lines within the next twelve blocks must confirm it. Press quotes under a bare "Reviews" heading and the baseline mode are unchanged.
- Show hidden tabbed code samples, the same example in several programming languages. A hidden role="tabpanel" element qualifies when it holds preformatted code and a role="tab" control names it with aria-controls or labels it through aria-labelledby. Tabs without code, such as warranty or specification panels, stay hidden.
- Treat paragraphs inside a definition description as prose, as in reference documentation that explains each function under its signature. A definition written as bare text, such as a summary field beside a date and a source, stays a list item. The linked glossary rule accepts such paragraphs as explanations.
- Keep an API field description repeated under a later heading of the main column, as a reference describes the same field again under each endpoint that takes it.
- Separate a line-number gutter that a highlighter rendered flush against the code, so "2import os" becomes "2 import os". Every line must open with its own number, counting from one, and at least a third of them must run straight into the code; numbered data such as "1 apple" is unchanged.
- In a tutorial index with at least four heading-led lesson lists, also keep a lesson list that a kept prose sentence opens or closes, such as the lessons of one subtopic.
- Keep a repeated version note, such as "Changed in version 3.2: ..." or "Added in version 3.5.", under every entry of reference documentation it applies to.
- Keep every copy of a note or field title that documentation repeats over its entries, such as "Warning", "Note", "Parameters:" or "Uyarı", when it stands alone as a short unlinked block above a longer block of its region.
- Keep a grid of linked names inside a documentation section, such as supported sign-in providers: at least three consecutive fully linked headings of one to three words in the main column, after an unlinked heading of their region. The grid is neutral for the main span, and its names are kept when the blocks on both sides are kept. Longer linked titles, such as related articles, are unchanged.
- Treat a page license notice, "Except as otherwise noted, the content of this page is licensed under ...", as interface text. A sentence about licensing inside the text is unchanged.
- Let one lesson link that reads like a control, such as two links joined by plain text in "Precision, Recall and F1-Score", stay in a tutorial index list when at least two other lessons of the run qualify.
- Keep a repeated instruction inside a run of distinct steps, such as a second "Press Enter to close that edge selection." in a tutorial. The copy must be a list item of at least four words that ends with a full stop, between a kept list item that is not a copy and another list item of the same region.
- Count API reference fields a little towards the main span: at least four entries in a row in the main column, each a short unlinked name and type line such as "amountinteger" over one or two list items that end with a full stop.
- Let a run of short linked tab labels directly above as many code panels, such as "npm", "Yarn" and "pnpm" over one install command each, count as neutral in the main span, so the introduction above tabbed commands stays attached to the guide.
- Keep a repeated table header row inside the main column when a later heading and an introducing sentence open its table, as in a specification with one attribute table per section. Other repeated table rows are still removed.
- Keep a repeated code block inside the main column, where a guide shows the same command again under a later heading.
- Keep coupon card titles whose repeated fine print is removed as a copy, once two cards of the region keep their own line.
- Treat "Captcha failed to load" and "There was a problem ... Please try again." notices as interface text.
- Recognise "Reviews for this item (76)" headings and "5.0 /5" rating summaries as a buyer review section.
- Leave "Shop now" buttons and social media handles out of a listing page's item list.
- Let a tutorial index's lesson lists also follow an image caption or close at the sentence that introduces the next sublist.
- Keep linked section headings named in the page's table of contents, and runs of three or more linked entry titles with their own descriptions.
- Keep bare links that sit inside a kept list of partly linked resources.
- Keep linked chapter titles under their chapter numbers and linked glossary terms ending in a colon when kept descriptions follow them.
- Charge a "Learn more about ..." link that closes a feature paragraph like an ordinary line in the main span.
- Keep six or more consecutive linked category tiles that begin and end with the same words, such as "iPhone 16 Parts".
- Keep a run of three or more linked category tiles when a page keeps nothing else.
- Treat the board notice above forum threads as interface text, and drop member post counts after the thread rules have read them.
- Treat star ratings read out for screen readers, such as "4Rated 4 stars out of 5(91)", and runs of skip links as interface text.
- Carry the main span on through a linked step of an instruction list after its last paragraph.
- Let step numbers above step headings and captions of up to ten words above code blocks sit inside the main span, and carry it on past them.
- Let linked code, such as a class name heading its own entry, sit inside the main span.
- Keep reading list entries inside a main container, a linked title followed by an unlinked author credit such as "Tuning the server by Jane Smith" or "yazan: Ayşe Yılmaz". At least three such entries must share a region in which another list item is already kept.
- Let a run of product feature bullets right under a heading count towards the main text, so it outweighs a single promotional sentence. The run needs at least five unlinked fragments without final punctuation, averaging seven words or more, which leaves short specification rows and sentence lists unchanged.
- Show a page's only article or main element when its wrapper is hidden with display:none until a deferred stylesheet loads, as some shops do with the whole product. The hidden content must hold at least three sentences.
- Keep the steps of a programming quickstart after a short label line, such as a bar of language names. Code samples between the steps no longer end the run, and a step of six or more words that ends with a colon, introducing its code, counts as a sentence.
- Keep the whole body of a hand-written page without site furniture, such as a course page: no navigation, header, sidebar or form, at most two footer lines, and at least two thirds of its blocks outside the prose span, nearly all of them lists, tables and headings and at most a quarter of them mostly linked. Link collections are still removed.
- On a tutorial index, let the short lists of lesson links between numbered topic headings no longer split the text. A run of at least two short linked items must sit between an opener, a heading with an optional mostly unlinked sentence or a short label ending with a colon, and the next opener, and at least four such runs must share a region with dense prose. A short image label before a heading, after a lesson list or a section's opening sentence, no longer ends the text either; a short line elsewhere, such as "See less" under a bare heading, still does. The links are still removed.
- Never let a confirmed buyer review section become the main text of a product page, so short key facts under the product title and its subtitle, at least eight unlinked fragments, win over long reviews. A rating such as "4.7 / 5" now confirms a review section too.
- Keep reading list entries that set an author or label off from a linked title when they follow a kept list.
- Keep the lesson links listed under four or more kept topic headings of a tutorial index whose region also keeps prose.
- Treat a linked heading named in the page's own table of contents as a section anchor, and let the main span run on past it into its list.
- Recognise a permalink printed as its own line after a heading, such as "Section titled “Why Tauri?”".
- Charge a linked section heading that ends in a permalink mark such as "¶" like an ordinary line in the main span.
- Let a short linked step of an instruction list, such as "Install Python.", sit inside the main span between code blocks or written steps.
- Restore a repeated field value such as "Screw Cap" together with its repeated label.
- Keep data tables of ten or more rows whose cells link the names they list, when the nearest main block above was kept.
- Treat newsletter prompts ("… delivered to your inbox", "Get the free daily newsletter …") as interface text, and drop site ownership notices of any length.
- Keep linked bylines ("By Name, Outlet", "Name, Outlet role") that sit between kept story cards.
- Let card headings taken for a link collection count as card titles when each stands over its kept description.
- Keep the other cards of a grid of single-heading articles once three of its cards were kept, with the plain lines inside each card.
- Keep linked headlines set as paragraphs when each stands over a dateline and a kept summary, as on news front pages; treat "View On Amazon $29" shopping buttons as interface text.
- Drop forum post headers ("Brian October 9, 2025, 2:18pm 6") after the thread rules have used them, and treat vBulletin member panels and board settings as interface text.
- Treat cookie explanations ("Cookies are small data files that …") and ownership notices ("This website is owned and operated by …") as interface text.
- Keep descriptions cut off by a link block from a run of at least five kept entries under linked titles.
- Keep card buttons and badges ("Quick view", "Add to cart", "Apply now", "Sponsored", "Sepete ekle") out of a kept catalogue.
- Treat "View Company Profile" and similar profile buttons on listing cards as interface text.
- Keep numbered headings (1., 2., 3. …) of a ranked guide that were each taken for the page title, when each opens kept text.
- Treat card buttons read out with the item name ("Save this event: Title Share this event: Title") and outdated-browser notices as interface text.
- Treat forum footers ("You may not post new threads", "All times are GMT +1. The time now is 14:01.") as interface text.
- Keep field labels such as "Cap Type:" that repeat across cards when each sits beside its kept value.
- Keep described lists set under five or more kept section headings of an article that keeps prose, as on resource pages.
- Drop linked category paths ("Gear / On Sale / Outdoor") repeated on at least three cards of a grid.
- Keep sentence items that continue a kept list, even when a link inside them made them look like a link collection. A short label ends the list.
- Recognise phpBB post headers ("Post by name » date") as thread post markers.
- Keep linked item names that are each followed by a kept price line, when a region holds at least four of them.
- Keep the linked names of a grid of at least eight category or product cards whose taglines are short and unpunctuated.
- Accept a teaser card's summary set as one unlinked list item, as on blog archive pages.
- Keep linked product names in list tiles beside kept property lines, and treat "Add … to Compare" and "N reviews with an average rating of … out of 5 stars" as shop controls.
- Keep news listing headlines of up to 25 words with their summaries, also when a short linked topic tag sits between them.
- Keep linked card titles whose maker or byline line is a kept list item, as on award and project pages, and do not count those titles as the page's own prose when deciding whether to recover a listing.
- Recognise named cookie notices ("Acme uses cookies to ensure … the best experience") as interface text, and recover a list of links of eighty words or more, so a short category index is read.
- Treat "Leave your email…" and "E-posta adresinizi bırakın…" prompts as subscription interface text.
- Keep the other posts of a forum thread whose posts are sibling articles (Invision) that close with the same short control, such as "Quote", as the article holding the kept post. Their author cards stay removed.
- Keep product grids whose cards are a linked product name followed by a list of at least two short features, under the same rules as teaser cards. A list item over twenty words, such as a comment reply, never makes a card.
- Move streamed async fragments (Marko's `<div id="app15" style="display:none">` beside a placeholder `appph15`) into their placeholders, as the page's own loader script does, so category pages that stream their listings are read.
- Read a page-wide form as a container also when a closed dialog hidden with display:none, such as a sponsor or survey prompt, sits before or after it.
- Recover a long product grid beside a shop introduction of up to 250 words in at most two sentence paragraphs, when the items hold twenty times as many words. A page with three or more kept sentence paragraphs keeps only its article.
- Recognise post markers that carry the post date ("#13 · Aug 7, 2023"), appear out of order after edits, or are not linked, and recover the thread also when the opening post sits above its marker. An unlinked "#1 - Title" never counts as a marker.
- Recover the item list of a catalogue page also when a short popup or notice of up to eighty words is kept beside it, as long as the items hold six times as many words.
- Keep every post of a forum thread whose posts carry linked permalinks numbered "#1", "#2" and so on: when at least three markers count up from one and the page keeps text after the first, the plain paragraphs, quotes and list items that directly follow each marker are kept.
- Remove a "<![CDATA[" marker that nothing closes before parsing, as browsers do, so a stray marker after <body> no longer hides the whole page.
- Count only kept blocks of at least eight words as prose of a catalogue page's own, so result counts, sort labels and compare-widget field names no longer hide its item list, and recover item descriptions held as captions.
- Remove a recognised cookie consent window also on a page without prose of its own, where it stood in for the main text, and treat a preference centre nested inside a consent window as part of it. A document that is nothing but the window still returns its text.
- Read a form whose only fields are hidden and which holds at least five sentences as an ordinary container, as forum software wraps the list of posts in a moderation form. Login, search and reply forms always have a field a visitor fills in and are unchanged.
- Keep the item list of a catalogue, job board or gallery page that has no prose of its own: when a page keeps fewer than forty words, the linked blocks of its body and main regions are kept if they hold at least a hundred words in at least eight blocks. Navigation, headers, footers, asides and interface text stay removed.
- Let a sort list sit inside a form that wraps the whole page; a select holds fixed options, not text a visitor typed.
- Keep the linked teaser cards of a listing page, a linked headline followed by a summary sentence of at least ten words, when at least four share a region and their summaries outweigh all text the page already keeps. A teaser grid beside an article or a checklist is still removed.
- Read a noscript fallback in the body as page content when it holds the whole page, as Discourse forums render a thread for crawlers and browsers without scripts. It must hold at least three sentences and at least twice as many words as the visible body text outside it, so a JavaScript notice or a tracking pixel stays hidden.
- Treat Turkish subscription and cookie notices ("Abone ol ...", "Bu site ... çerez kullanmaktadır.", "Bültenimize abone olun", "E-posta listemize katılın") and "Join our mailing list" as interface text. A cookie link label now matches only on its own or before a colon, so a sentence that begins "Cookie policy changes ..." stays prose.
- Count a Turkish sentence of nine or more words and 90 or more characters as dense prose when it ends as a sentence, so a short closing paragraph after a removed notice stays in the article.
- Read a form that wraps the whole page body, as ASP.NET Web Forms and some API documentation pages do, as an ordinary container, so the page is no longer removed as a form. The form must hold all visible text of the body and at least three sentences, and no field whose text a visitor may have typed: no text area, list, editable element, text box, password or nested form.
- Move streamed segments whose identifiers contain letters, such as "S:2e", and postponed segments that replace a "P:" placeholder template.

### Article text in page data and collapsed panels

- Restore article paragraphs that a page ships only in its embedded JSON, such as framework page data with a rich text tree or a structured data articleBody. The first two paragraphs of the sequence must be visible, every later paragraph absent, and at least three paragraphs and 150 words missing. The paragraphs are escaped and inserted after the last visible one. Pages whose visible text cannot be located are unchanged.
- Show the text of collapsed disclosure panels. A panel named by aria-controls on a control with aria-expanded="false", and an element that only wraps it, lose display:none or the hidden attribute. Other hidden content stays hidden.
- Show an article body that a page splits into many hidden blocks of one paragraph each, such as a body held back for subscribers. At least five prose paragraphs and 150 words must form the run, with no more than four visible words between blocks. Hidden answers separated by visible questions stay hidden.

### Recipes, questions and answers, wiki pages

- Carry the article span across one short label line, such as recipe times, when at least three unlinked list items follow and two of them are sentences. Ingredient lists and numbered steps were lost after such a line. A lead-in ending with a colon stays with the closing list rule.
- Remove linked wiki edit markers such as "[edit]", "[edit source]" and "[düzenle]" from section headings. The same words typed as plain heading text stay.
- In article mode, drop question and answer signatures such as "answered Mar 3, 2026" with a linked user name. A sentence that starts the same way stays.
- Treat "You may also like", "More recipes" and their Turkish forms as closing suggestion directories.

### Forum threads, product pages and documentation

- Separate the words of adjacent form controls. Buttons, options, labels and inputs render as their own boxes, so "Yes No" and "v2.4 v2.3" no longer fuse into invented words. Adjacent text spans still join, which keeps letter-styled openings intact.
- Keep the replies of a thread when the same short row of controls, such as reply and quote links, ends each post. The row must repeat at least three times in one region, every post before it must hold a complete sentence, and the article span must already contain one such boundary. A one-word control does not define posts, and comments below a regular article stay outside.
- In article mode, remove a kept paragraph made only of two or more control words, a short control cluster with no sentence such as a price and an add-to-cart button, and a short question answered only by an adjacent row of buttons. This runs after every structural rule. A single button word still needs the existing evidence, such as code beside a copy action.
- Review the user cards that open each post of a thread, such as a linked name beside a join date and post count, when at least three posts open with such lines. A partly linked author line is required, so listicle labels and prices between items stay.
- Treat "Customers also bought", "Similar threads", "Frequently bought together" and their Turkish forms as closing link directories. Their entries may show a price beside the link.
- Remove a copy button beside retained code outside article markup, single action buttons such as share, print and subscribe in several languages, and the Turkish "devamını oku" prompt.

### Inline boxes in line-broken prose

- Keep an article together when a single short linked box, such as one related-story link, interrupts prose separated only by line breaks. The box must sit between two unlinked dense paragraphs on each side in the same region, and it remains outside the clean text. Previously every paragraph after the box was sent to review on pages without article markup. A box followed by a single paragraph still ends the article, so a trailing newsletter prompt or biography stays out. A box followed by one real paragraph and then a prompt of similar length cannot be separated by structure alone. Development outputs were unchanged.
- Recognize common Turkish cookie notices and the Turkish copyright line as interface text, matching the existing English phrases, including suffixed forms such as "çerezler". Sentences that only mention advertising, subscriptions or sign-ins are unaffected. Bare and repeated advertising labels keep their existing evidence rules. Development outputs were unchanged.

### Streamed page segments

- Read pages rendered by streaming React servers the way a browser shows them. Such a page first sends a placeholder boundary and later delivers the finished markup in a hidden segment that an inline script moves into place. Without running scripts, Klaryon now moves a hidden `S:N` segment into the matching earlier `B:N` placeholder and drops the loading fallback. Nested segments resolve in order. Unmatched, unclosed or out-of-order segments stay hidden, and ordinary hidden elements are untouched. A streamed page and its static equivalent produce identical text, decisions and Markdown in both languages. One development page that previously produced no text now matches nearly all of its reference. No other page changed, and no matching sequence was lost. Added the module to the portable package.

### Extraction

- Retain short lists of linked values beneath repeated field labels in numbered articles. Each entry needs its own retained explanation and distinct values. A bilingual fixture now keeps all six values in order while the corresponding menu, related-news and promotional controls remain excluded. Added the runtime module to the portable package.
- Restore counts, repeated labels and denominators across at least three distinct comparisons. Recompute each percentage to its displayed precision using integer arithmetic. Both decimal comma and decimal point formats retain all six denominators in the bilingual examples. Inconsistent totals and linked controls stay outside this recovery.
- Validate signed feed items and share actions by their structure and visible text. A publisher allowlist is no longer required. The same markup produces identical decisions on unrelated hosts and country suffixes. Malformed links and conflicting bylines still fail the checks.
- Send a separate media preview, its short caption and signed date to review together. Preserve reporting, multi-post sources, private text controls and ordinary quotes. The preview now explains the additional review and measurement signals.
- Separate linked subscription, sharing and comment invitations with corroborating action cues and surrounding article prose. The bilingual tests preserve numerical findings, code, negations, quotations and ordinary reporting.
- Keep signed author mail prompts, editorial team contact panels and matching contributor cards before paged comments together in review. Check a short copyright line against its parent paragraph and leave a continuing article alone.

### Markdown

- Add local Markdown export and a Python view that returns both rendering and body decisions from one parse. Preserve heading levels, ordered and nested lists, quotes, bounded table grids, adaptive code fences and indentation. Never copy a reviewed fragment from a raw cell. Export only visible expressions from supported MathML or TeX.
- Added twelve paired English and Turkish layout contracts and an ordered line comparison. All twelve expected outputs match, including code indentation and blank lines. Plain selection remains unchanged. General tag shortcuts that failed to improve throughput were discarded. Ordinary non-math blocks can skip empty formula bookkeeping.

### Comparison indexes

- Keep numerical list entries when every linked label has a corresponding heading and a separate retained explanation in order. Check decimal commas, consistent scales, repeated subheadings and a single unobstructed list. English and Turkish advertising, related links and action controls cannot trigger this recovery.
- Match an opening summary across a sidebar of controls when the section title and two distinct paragraphs share a phrase in the same article. Sibling articles, promotional wrappers, repeated paragraphs, and the sidebar itself stay outside the recovery.
- Identify Turkish and English recommendation groups with partial title links. Keep dense paragraphs near references. Repeated linked headlines followed by short excerpts now stay in review without splitting the surrounding article.
- Send closed demo cards, parallel trial actions and quote-form invitations to review within supported articles. Require a marked container and the corresponding controls or explicit form request. Exclude numerical claims, negations, reporting and code from the new path.
- Keep repeated instructions once under the next numbered heading when an intervening choice control also displays an error message. Require a matching section level, control and status evidence, and complete retention of the instruction before moving the feedback to review.

### Character recovery

- Restore repeated, reversible UTF-8 sequences misread as Western single-byte text in visible article prose. Try a fresh parse only after multiple independent signals. This recovers punctuation, accented words and spacing before whitespace collapse. Navigation, controls, code, quotations marked as inline literals and math stay outside the repair. Ordinary pages still parse once.

### Page endings

- Protect common Turkish negative assertions in the same layout checks as English negations. The bilingual contracts exposed a lost negative sentence. This change alone left development text unchanged.
- Send bounded publisher panels and free-trial lists to review at the end of a supported article. Require a matching contact or action link, nearby copyright, independent prose and no later continuation. The combined change removed extraneous wording while preserving all previously matched sequences.

### Repeated comparison headings

- Recover numbered names, subheadings, repeated values and contrasting lists under different subjects. Require matching field labels, distinct descriptions and varying values across consecutive sections. A linked title must be explained by that section's retained prose. Preserve an attached final list even when the last paragraph previously ended the article. This raised development precision and recall without losing a previously correct sequence.
- Separate recurring calls to action, discount panels and linked image credits from comparison text. Check for matching subject names, repeated template wording and a matching price and currency in retained fields before suppressing a redundant advertised amount. Preserve distinct amounts, negations, substantive claims and descriptive captions. All formerly correct sequences survived.

### HTML throughput

- Keep bounded, per-document results for repeated layout classes. Check tag, scope, identity and property precedence, and use exact whole tokens for image holders and credits. Per-page decisions and article scores were identical. Three alternating single-core timings were faster.

### Paired evaluation

- Add a data-free [paired interval helper](docs/paired_metrics.md) for anonymous window counts. Resample pages or whole groups, recompute the benchmark F1 from its two means in every draw and report the paired difference. Include empty prediction counts and the zero-precision alternative. Both bootstrap paths agreed with an independent implementation. No extractor change.

### Labelled image descriptions

- Confirm paragraph-level photo captions that contain an integer only when the visible description exactly repeats the alternative text of a single nearby image. Retain measured values, negations and unmatched wording. This increased precision and recall with no page losses.

### Repeated media attachments

- Review short signed media links and their credits as separate units when two distinct attachments interrupt substantial independent paragraphs in the same article. Protect attributed quotations, numbers and negations. Keep ordinary reading modes and previously suppressed copies unchanged. Precision and recall improved.

### Restoring the first heading in a series

- Restore an opening numbered heading across a dropped source link when the next two section headings, independent descriptions and article boundaries agree. Both English and Turkish examples preserve the heading in Markdown and leave attribution links out. Recovered the full missing sequence without extra words.

### Byline and timestamp fields

- Confirm a linked credit with a valid publication date, local time and distinct article paragraphs before setting it aside. Mark independently signed photo text separately. Exclude the confirmed byline from the boundary calculation so a short caption cannot detach the lead. Protected measurements, negatives, headline and summary survived. Both scores improved.

### Advertisement headings

- Set a single unlinked advertising label aside only in a completed ad container with independent paragraphs. Preserve actual headings about advertising, multi-block discussions, quotations, tables and code. A small precision increase left recall unchanged.

### Signed introductory summaries

- Recover a detached introduction under the article title across a linked name, a validated local publication date and a short sequence of controls. Require topic overlap with distinct retained paragraphs and reject duplicates, offers and unrelated articles. Additional correct words raised recall and F1. A small precision cost came from the transition to an existing attribution.

### Markdown title alignment

- Keep the single top-level heading directly preceding a verified summary in the same scope and region. Respect the title switch and protect quoted, linked, ambiguous and masked titles. Format numbered headings without redundant escapes and protect literal trailing hashes. All body decisions and the body F1 were unchanged. The expanded bilingual files matched exactly. Counting restored titles against body-only labels lowers the raw formatted-text diagnostic.

### Closing related stories

- Keep the same level of evidence for an orphaned recommendation heading when related stories use linked headings instead of list items. Require three distinct article labels, no retained continuation and independent prose. Precision increased with no recall loss.

### Repeated names below images

- Review a short italic name beneath a single visible image only when both adjacent retained paragraphs in the same article contain the complete name. Preserve independent prose, partial names, headings, numbers and missing evidence. Both scores increased with near-identical paired throughput.

### Short opening credits

- Review a signed media line after a dated byline, or a publication date paired with an exact share-link label after a caption. Require a unique article title, matching scope and independent prose. Preserve general references, incomplete dates and regular sentences. Precision increased with stable recall.

### Wrapped HTML tags

- Use the short-tag reader for HTML whitespace between quoted attributes, trailing space and explicit self-closing syntax. Dispatch the ordinary start-end callback. Preserve attribute order, streaming behavior and the fallback for uncertain syntax. Article decisions were unchanged with a small paired speed gain.

### Closing comparison tables

- Retain a complete non-interactive table and its interpretation when column headers, rectangular rows, a nearby title and repeated terms tie them to the preceding article. Handle a column declaration and cells split into paragraphs. Leave ambiguous lists and controls out. Recall and F1 increased with a small precision cost where a resource list remains omitted.

### Resource labels before a comparison

- Restore a bounded set of labelled values before a confirmed table when the same technical terms occur in every linked value, the grid and surrounding prose. Require distinct fields, a verified label and a non-promotional shape. Keep unsupported links out. Precision and recall both rose and the incorrect joins disappeared.

### Speaker credits next to controls

- Recover the visible name, role and affiliation attached to a retained quotation in the same figure. Send leading profile links and a final new-tab hint to review in their original ranges. Keep those review rows separate from sentences in the preview, reports and audit totals. Precision and recall increased without changing unrelated article text.

### Procedures at the start of an article

- Preserve a short procedure when a linked explanation separates the steps from the first retained section. Require unlinked complete instructions, a prompt, a section title and independent topic evidence. Recover a single preceding main heading in Markdown. Recall and F1 increased with a small precision cost. A global change to add list numbers to plain text was rejected because some previously exact pages regressed.

### Disclosed affiliate callouts

- Separate a bounded, commission-funded sales section from surrounding editorial paragraphs. Require a purchase disclosure, repeated destination, distinct marked price options and a final invitation naming the same product. Retain ordinary comparisons, questions, denials and reported findings. Keep the entire callout in review. Both precision and recall increased.

### Service invitations around answers

- Move two matching service invitations to review when they surround a question series and end at a writer card and separate offer. Preserve the questions and answers. A cited quotation, factual results, two different names or a linked section heading block the change. Precision and F1 increased with unchanged recall.

### Numerical comparisons with separate controls

- Restore a scored index when every name and score is independently present on similarly structured cards, between retained section headings. Preserve Markdown list numbers. The cards and their controls gain no new eligibility. Reject mismatched, sponsored, hidden and out-of-order evidence. Recall and F1 increased slightly at a small precision cost.

### HTML reader state

- Store frequently accessed parser state in slots and bind common frame fields in declaration order. Reuse visible image class checks within a single page and stop consulting disqualified form trackers. The cache is bounded and excludes long labels. Article, baseline, general and mathematical extraction all produced identical decisions and text with higher measured throughput. Keep raw script and style transitions with the standard library.

### Signed opening photo and writer card

- Confirm visible image descriptions and two distinct linked credits before reviewing a short writer card. Classify the opening before duplicate removal so an independent closing attribution remains in place. Preserve the unique Markdown heading, reported findings, counts and denials. Precision, recall and F1 increased. One additional page matched all reference words.

### Visible summaries across article boundaries

- Cross-check one adjacent visible headline and lead against bounded document metadata. Require a matching writer, caption, separate publication or sharing details, and independent paragraphs under the appropriate landmark. Mark a corroborated archive credit for review. Never output metadata or accept conflicting and promotional wrappers as evidence. Precision and recall increased. No page F1 fell.

### Calendar headings and linked event names

- Reattach an emphasized name to its date, location and full description under dated headings. Require an ordered series with a common parent, independent retained entries and distinct paragraphs. Confirm a leading year before extending the opening. Check both English and Turkish date ranges, CTA and advertising exclusions, impossible dates and Markdown levels. Both precision and recall increased with no page regression.

### Price grids between article sections

- Check closed lists of repeated product names, linked categories, prices and quote buttons against independent sections in the same article. Bridge verified interruptions before choosing the body so a short conclusion still survives. Protect standalone catalogs, comparison prose, table data, list introductions and code. Precision and recall increased, with one additional exact page.

### Opening forms and paired introductions

- Check a closed choice menu, repeated selection and enabled action before reviewing a leading prompt. Recover multi-sentence sibling headings around a dated credit only when both are corroborated by independent article paragraphs. Preserve their heading levels and avoid duplicate text when the second heading already survived. Both precision and recall increased. No page regressed.

### News interruptions, duplicate recommendations and reader comments

- Recognize isolated labels above excluded story links and bridge a closed list between established sections. Protect publication references, a second copy of a real heading and the last paragraph after a short link interruption. Separate a marked reader discussion following the only titled article in its main landmark. Check original English and Turkish news pages with ads, comments, lists and alternate heading markup. Both precision and recall increased with no page regression. Four additional development pages matched all reference words.
- A pre-existing negative test exposed an ambiguous reading list. Keep labeled notes, citations and bibliographies out of the new story-panel rule and check both languages.

### Quoted HTML attributes

- Handle ordinary quoted ampersands and quotes in one pass, with a size limit and a fallback for other references. Extend the same reader to short, lowercase custom element names. Keep the raw tag available to the callback. Preserve decisions, formatting and article scores.

### License, packaging and reporting

- Add the Apache-2.0 license to the source tree and the portable archive. Specify it in the Python and Rust manifests. Check the license digest and package contents. Keep registry uploads disabled.
- Explain the article-mode results and paired confidence intervals in the README. Separate older measurements, development scores, and the scope of the training pilot. Switch two test contact domains to reserved examples. No extraction behavior changed.

### Independent Markdown tests

- Separate local evaluation files from portable unit tests. Check the same eight features in English and Turkish using short, in-memory examples. The optional structure scorer accepts an explicit directory and rejects empty or incomplete inputs.
- Keep a single closing paragraph after related headlines when the next section is a verified external reader discussion. Both new language cases now keep the conclusion. No development output changed.

### Edition metadata at the start of a story

- Send separated publication and revision dates to review when a linked writer, an introduction and two independent paragraphs establish an opening credit. Preserve ambiguous, reversed and invalid dates. Check both English and Turkish. One development output improved and no page lost matching text.

### Publisher testing panels

- Separate a promotional introduction from an independent review when an editorial commission notice, a question about the publisher, a self-description and a linked testing policy agree. Preserve standalone disclosures, quotations and numerical claims. One development page improved with all previous four-word matches retained.

### Linked findings in a list

- Preserve a long cited finding in a group of distinct references supported by an introduction and the next section. Require independent attribution outside especially long links. Related-news prompts and sponsored targets remain excluded. One development page gained 34 matching windows without losing any.

### Instructions interrupted by links

- Restore a pair of directions within a confirmed multi-section guide when two distinct links surround a complete statement. Retain the original text in the Markdown list. One page regained 19 matches, with three more unmatched windows overall and no individual F1 regression.

### Page titles below level one

- Use only visible text for article titles and retain H2, H3 or H4 in Markdown when a unique headline and the opening prose agree with both page fields. Keep the datelined first sentence intact. Three development pages improved and one became exact. No page lost a matching sequence.

### Empty line markers in prose

- Separate adjacent words around an empty, visible line-break span. Leave words inside ordinary emphasis, code, formulas and controls unchanged. One development page gained 25 matches with none lost.

### Repeated commercial labels

- Send repeated product names above linked prices to review when the same names occur in nearby prose. Require three different products with the same seller. Preserve price tables, heading text, numbers, unique names and model suffixes. One page improved without any loss of word or four-word overlap.

### Article sources and reporting

- Preserve reporting with embedded citations. Separate a final bibliographic record only when a divider or a complete publication panel also establishes the boundary. Keep the original citation, provider and suggested reading available for review. Two more development articles now match their reference words exactly.

### Introductions with publisher disclosures

- Recover a supported summary together with the publisher's visible partnership and signed sponsorship lines. Keep both labels, reject promotional controls posing as author links and validate the publication date. One development introduction returned with both notices.

### Interactive FAQ headings

- Restore clearly labeled FAQ questions and their answers after interrupted paragraphs. Require distinct, topical answers and leave the expand control out of the output. Four missing headings returned in development without any loss of matching text.

### Source labels for comparative figures

- Recover two distinct, comparable statistical amounts and their visible source together after a link interruption. Protect Turkish descriptions of purchase costs while keeping invitations to buy ineligible. One development page gained 24 words and all other pages were unchanged.

### Printed photograph credits

- Review the visible copy of a signed image description in English or Turkish when an article contains substantial independent text. A matching image description and a short uppercase credit are both required. Tests check ordinary prose, contact and article boundaries, links, quantities, inline code and negations. The check removed two repeated captions and kept the original body intact.

### Consecutive named chapters

- Recover numbered chapter titles within an article when at least three distinct named sections share a prefix and have nearby, independently selected prose under one parent. The check keeps the original heading level in Markdown. Consecutive English and Turkish examples pass. A missing section, copied paragraph, sales prompt or linked heading blocks recovery.
