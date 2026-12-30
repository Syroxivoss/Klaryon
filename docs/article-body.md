# Keep the body of a saved article

Use `--article-body` on HTML when the target is the body of one article. Keep the default for pages where headlines, photo captions, comments or several independent stories are essential. The option also works in `english` mode. The fixed `baseline` does not accept it. Text records in a mixed file follow the usual text policy.

## Visibility before filtering

The reader ignores text area values and the alternate content of
`noembed` and `noframes` in all HTML modes. A visible text area between
two words separates them. A hidden control does not introduce a space.
These rules also apply to read-only fields. If a source uses a text area
to publish useful text, extract that text separately and supply it as
plain text after checking the source.

An escaped example in `pre` or `code` stays visible. The legacy `xmp`
element is read as literal code. The legacy `plaintext` element treats
everything after its start tag as literal text through the end of the
document, including any apparent closing tags. Do not put credentials
or private material in code examples. The reader also discards unfinished
markup at a cut-off tag or comment. Escape a literal less-than sign as
`&lt;` when it could start a tag.

All HTML modes skip explicitly hidden subtrees before collecting text and counting links. This includes `hidden`, `aria-hidden="true"`, and supported inline declarations of `display: none` or `content-visibility: hidden`. A descendant can reset inherited `visibility: hidden` or `visibility: collapse` with `visibility: visible`. It cannot reopen a suppressed subtree.

For supported inline keywords the last valid declaration wins at equal priority. For example, `display: none; display: block` keeps the text, while `display: none !important; display: block` suppresses it. Quoted text, comments and nested function arguments cannot introduce a declaration. Hidden line breaks do not split visible prose.

When a new cell, list item, definition, paragraph or heading implies the end of the previous element, the parser stops applying its local visibility and formatting. For example, `<table><tr><td hidden>Private<td>Level 12</table>` yields `Level 12`. An inner table or list stays inside its parent. Unexpected closing tags in skipped elements such as templates cannot close the surrounding article.

This is an offline approximation. The parser ignores stylesheets, selectors, scripts, CSS variables, escaped property names and layout. A browser with the complete page may show different content. HTML hidden before extraction has no review row. Keep the source file if you need to check omissions.

## Compare two runs

Save the following HTML as `survey.html`. These invented sentences exercise the software only.

```html
<article>
  <header><h1>River survey</h1></header>
  <p>Volunteers collected water samples at three locations near the old stone bridge.</p>
  <figure><figcaption>Sampling stations along the river.</figcaption></figure>
  <p>They recorded the temperature at each site before returning to the laboratory.</p>
</article>
```

```sh
python -m klaryon filter survey.html --out runs/survey-general
python -m klaryon filter survey.html --out runs/survey-body --article-body
```

The body run keeps both paragraphs. In `review.jsonl`, look for “River survey” at block 0 and “Sampling stations along the river.” at block 2. The general run keeps both of these blocks. The [comparison tool](source-review.md) can help trace changes between larger runs.

For one HTML string, call `filter_document(source, input_format="html", article_body=True)`. The lower-level equivalent passes the result of `extract_html(source, article_body=True)` to `filter_blocks(blocks, web=True)`.

## What to check in the audit

| Reason or signal | Meaning |
| --- | --- |
| `article_title`, `article_header` | A title or an article header may contain material outside the body. |
| `article_caption`, `article_metadata` | A caption, credit, date, byline or interface message has supporting evidence. |
| `article_credits` | Check acknowledgments, media credits or rights information at the end of an article. |
| `article_print` | A compact print-only component accompanies substantial article paragraphs. |
| `article_provenance` | A reporting notice and its sources heading appear at the end of the article. |
| `article_preview` | A titled article or a separate recommendation label accompanies a series of short previews. |
| `article_highlights`, `highlight_body` | Check a leading highlights box in review. The same statements appear in their original order in the article body. |
| `article_promotion` | Evidence identifies a preview, subscription prompt, bounded publisher panel or a standalone commission notice. |
| `publisher_notice` | Distinct story paragraphs support treating a publisher message as separate from the text. |
| `article_promotion_group` | A confirmed group of controls did not influence the search for the beginning and end of the body. |
| `article_widget` | A repeated ad label, a button shortcode or a marked JavaScript notice interrupts the article. |
| `article_comments` | A visitor discussion, comment prompt or moderation notice has supporting evidence. |
| `article_bio` | A marked biography or corroborated closing profile identifies an author or contributor. |
| `article_contact` | A request for news tips, a verified editorial mailbox or a named contact supported by an adjacent signed credit. |
| `article_share` | A short sharing toolbar or a standalone invitation to share a story. |
| `related_links` | A labeled group includes heavily linked blocks or a closing recommendation section. |
| `article_link_box` | While finding the body, the filter skipped the weight of a related-links box between supported blocks in the same scope. |
| `article_in_page_form` | The article was admitted from inside a page-wide form. The audit records the effective article region. |
| `story_in_header`, `story_in_aside` | A titled story inside a header or aside has independent paragraphs and section headings. The original region remains in the audit. |
| `article_intro_outline` | At least three destination headings with different explanations confirm the introduction before a directory on a page with no article landmark. |
| `article_across_links`, `article_across_tables` | Distinct paragraphs on both sides of a link interruption support reading beyond the original body. |
| `article_questions` | Visible questions share terms with distinct answers after a list of links. |
| `outside_article` | Review short surrounding text outside a substantial titled article. |
| `other_article` | Review text from a later story in a feed. |
| `article_footer` | Inspect navigation after a later story. |
| `story_summary` | Keep a sentence immediately below the first headline in a confirmed feed. |
| `story_feed` | Signal that several independently signed stories appeared together. |
| `story_start` | Mark the first block in a later story's review group. |
| `indexed_entry`, `indexed_title`, `indexed_label` | Read a full description with the title and optional qualifier confirmed by the same link in a compact index. |
| `directory_entry` | The article introduces a list of names and continues the same topic in the next section. |
| `indexed_intro` | An introduction precedes a substantial directory under a page title. |
| `numbered_heading` | A heading introduces an independently supported entry in an ordered series. Top-level chapter labels inside an article need at least three consecutive numbers starting at one, a shared prefix, distinct descriptive names and nearby paragraphs under the same parent. A linked top-level title cannot use this exception. |
| `section_value` | A comparison attribute or list value belongs to a particular numbered entry. In a sequence of at least three independently described entries, a repeated label may introduce distinct linked headings. The values must echo the entry titles across the series. Related news, purchase prompts, sponsored links and repeated menus do not supply that evidence. |
| `record_field` | Repeated measurements form a distinct combination of values under a different record title. The `verified_rate` signal identifies repeated comparisons with consistent counts, percentages and totals. |
| `list_field` | A repeated key and value or a common heading belongs to a separate named entry with its own explanation. |
| `schedule_item` | A repeated step belongs to a particular day in a complete weekly schedule. |
| `comparison_label` | The same pair of labels separates different explanations or lists in a comparison. |
| `comparison_detail` | Matching lists or their title appear with the full explanation linked from the overview. |
| `continuation_prompt` | Only the label of a local reading link following a complete sentence is held for review. |
| `linked_table_value` | A field is part of a structured table containing measurements and descriptions. |
| `before_contents`, `contents_heading` | A linked outline corroborates a leading paragraph or a recurring heading followed by a different explanation. |
| `catalog_intro`, `catalog_title`, `catalog_description` | Check the introduction and distinct summaries of a collection of interactive article cards. |
| `catalog_details`, `catalog_excerpt` | Review auxiliary fields and comments separately. A visibly truncated entry stays in review. |

The table includes reasons for keeping or reviewing text and signals that explain a decision. Existing exclusions, such as navigation and corruption, still apply. Check the action in the audit and the document's `written` field for the outcome.

Code, data tables and quotations retain their ordinary structural checks. An inline author or time tag cannot by itself split a sentence. If secondary material would be the only surviving text, the filter falls back to the general policy on the same masked observations.

Inline publication details can go to review as `article_metadata` when a separate substantial paragraph supports the same article. A short date must occupy the whole block directly after a marked title heading and carry a `datePublished` or `dateModified` property. A compact record of fields needs a hiding class such as `visually-hidden`, a visible web address, and marked media, credit and date fields. Unmarked words on either side, links, recognized contacts or inline literals prevent these checks. Class names alone never suppress text during parsing.

A short group marked `print-only`, `visible-print`, `show-for-print` or `d-none d-print-block` can go to review as `article_print`. This requires two distinct substantial paragraphs outside the group in the same article. The group can have up to three lightly linked paragraphs totaling at most 900 characters. A responsive display override such as `d-md-block` prevents this rule. Inspect the review text for details supplied only to readers of the printed edition.

For an inline image caption, every visible text fragment in the paragraph must be under a caption label and the same block must contain a visible image element. Ordinary words before or after the marked text prevent this rule from applying. The parser never loads the image.

An unmarked caption needs more evidence. A closed `figure` or `div` must contain one visible image followed by a single paragraph identical to its short `alt` description after whitespace folding. The image can be at most two levels below the container. Two distinct substantial paragraphs in the same article scope and region must support the body. The visible paragraph goes to review as `article_caption`. The filter never copies an image attribute into the text.

These unmarked labels normally lack sentence-ending punctuation and digits. The check skips headings, linked text, literal spans, recognized contacts and common English and Turkish negatives. It also skips a container if its closing tag would have to close an unfinished child. A short descriptive label can carry useful facts, particularly in a photo essay. Check those passages before using the clean output.

One exception covers the same short caption printed twice, once as an image description and once as a single visible sentence. The sentence must start with an uppercase photo credit or submission label in English or Turkish. It needs a substantial description and must match the image description exactly after whitespace folding. This check allows up to two short integers. It skips recognized measurements, prices with currency symbols, questions and multiple sentences. Keep the original credit and licensing terms with the source.

A separately signed photograph may also introduce a writer card.
The visible description must match the image text exactly before
the photographer's linked credit. A second linked name and editorial
role must agree with a one-sentence occupation line. Two independent
paragraphs must follow. The caption, byline and card stay in review.
This check runs before duplicate handling so a separate attribution
at the end of the article can still be retained. Counts, denials,
conflicting names or reported findings interrupt this check.

### Repeated photographs and credit lines

A separate rule covers small labels under successive photographs. It
requires one visible image in a labeled image container, a small-print
label, and at least three different descriptions matching the visible
labels in a set of sibling containers. An added phrase can qualify only
when it identifies another exactly matched subject in the same set. The
image attribute itself never becomes output text.

A run of these labels does not count against the surrounding article
when measuring its length. To review a label containing a number,
the filter must find the same numeric terms in retained prose in the
same area. It requires three independent paragraphs. A changed route
number, price, percentage or explicit negative statement can carry
information that needs to remain available. These checks are limited
to common formats and wordings. Inspect descriptive captions before
preparing a corpus of photographs or product specifications.

A short, parenthesized source name can accompany a caption. The filter
looks for an explicit credit label, a preceding reviewed caption inside
the same figure and at least two independent paragraphs. Ordinary text
in parentheses does not identify a credit on its own.

A short source credit can also accompany one visible image and one
paragraph inside a closed `div` or `figure`. The image must have a source
and a nonempty description. The check requires two distinct substantial
paragraphs in the same article or main region. It leaves links, formulas,
code, detected contact details, numbers and common negative statements
alone. A description followed by a credit needs a content word in common
with the image description, or two different matching examples under the
same parent. A standalone name needs an explicit image label or a source
and a full name separated by a slash after `Credit:`.

The article option sends the whole label to review as `article_caption`
with `signed_photo` evidence. It can include useful context or attribution.
Keep the original source and check the label before reusing any material.
No image is downloaded and no attribute is added to the extracted text.

### Compact credits

A compact byline can appear on a page without an explicit article landmark. The filter checks for a date, a labeled author name, a linked category and one to three linked tags in that order. All visible text in the row must use `small` markup. The preceding title must share its parent, and an independent paragraph of at least 20 words must follow. The date check accepts either day or month first when the year comes last. It does not infer a publication date or write it into the text.

A separate gallery credit needs at least two closed image paragraphs under one parent, followed by a short italic paragraph ending in a copyright symbol, name and year. Distinct substantial paragraphs must surround the gallery. Digits and several common negations before the copyright symbol prevent this check. Keep the original credits with the source.

### A credit next to a picture

A paragraph directly after a closed `figure` may go to review as `article_caption`. The figure must contain a single visible image and no visible text. The paragraph must share its parent, identify a credit such as “Photo” or “Fotoğraf” with a name, and end with a recognized license or public domain label. The filter looks for two other substantial paragraphs in the same article or main region. It skips protected text and detected contacts.

At the end of a titled article, a group of two to five consecutive linked media credits can go to review as `article_credits`. Each line needs a medium and a license indication. This is a text classification check. It cannot establish ownership, the applicable license or permission to reuse anything. Keep the original attribution and check the review text for descriptions that carry facts.

## Check a page with several complete stories

Some saved pages continue directly into the next article. In article body
mode, the filter can keep the first story and group the later body paragraphs
for review. Each consecutive article needs its own headline, byline, date,
substantial prose and matching sharing controls before and after the text.
The headlines and opening paragraphs must be distinct, and the dates must
vary. A missing footer, repeated article scope or incomplete story can stop
the separation. The filter cannot infer which story a reader intended to open.

A second heading directly after the first headline can supply a short summary
when it is a complete sentence. Check the retained summary and any related
links at the end of the first story. To inspect later groups in page order,
use the original decisions with the current masking settings.

```python
from klaryon import filter_document

result = filter_document(html, input_format="html", article_body=True)
for group in result.review_stories():
    paragraphs = [decision.block.text for decision in group]
    # Inspect one story at a time before selecting it for further use.
```

The groups include only blocks that would have been kept as body text.
Other review items such as credits, navigation and later headlines remain
in `result.decisions`. Check any attribution and disclosure there before
using an individual group.

## Keep the body copy of a highlighted statement

Some pages show a paragraph in a box above the article, then again where it belongs in the story. Keeping only the first occurrence can leave a gap in the body. With `--article-body`, the filter can send the box title and its entries to review as `article_highlights` and keep the corresponding paragraphs as `highlight_body`.

- The opening box needs a marked `div` or `section` in an article or main region, a visible title such as “Highlights” or “Key points” and one to five distinct statements. Recognized classes include `highlights`, `key-points` and `key-takeaways`. Each statement must be a complete paragraph or list item with at least seven words and 40 to 640 characters.
- Each statement must recur as an entire paragraph. The comparison uses extracted text with its capitalization, numbers and punctuation intact. The body can give the statements in a different order. The check needs two substantial paragraphs before the copies and another after them, all within the next 64 blocks in the same article or main region.
- An unmatched statement, a different number or a missing word prevents the entire change. The usual decisions then apply to each block, including review for material outside the body. The check skips marked controls, affected passages with masked contacts, linked statements and partial decisions.
- Open the review page with `--reason article_highlights` and compare it with the [preview](preview.md) for the same record. Check the text around each body copy. The rule cannot tell whether a repeated statement was intentionally emphasized.

A separate list of key points can sit immediately before a nested
article. Check `opening_highlights` for a labeled summary with two to
five bullets. Each point must share words with the two retained opening
paragraphs, and the group needs at least five distinct shared words of
five or more letters. If the article already contains a statement in
full, this check leaves the entire list out. Shared vocabulary does not
verify the claims in a summary. Check the statements against the story
before using them.

## Check a repeated opening

A list of short links can end with a plain copy of the headline. A nearby
table of contents label can also be empty. The reader requires an exact
title match, at least two distinct links and two paragraphs of the same
article after the path. An actual list under the contents heading prevents
this check. Look for `headline_trail` in the evidence.

A calendar sometimes repeats the same month in a labeled summary under the
headline and in the first paragraph. If the headline, a publication date
and at least three distinct event dates all indicate another month, the
repeated summary goes to review with `conflicting_month`. Both copies stay
available in the decisions. No dates or month names are rewritten.

This check covers explicit month phrases in English, French, Spanish and
Turkish. A short introductory paragraph can qualify. An introduction with
a number, a calendar containing several months or fewer than three full
event descriptions is insufficient. Inspect the source before deciding
which date to use.

## An opening headline below level one

Some articles use an H2, H3 or H4 as the page heading. The article
filter compares it with `og:title` and compares the visible opening
with `og:description`. These fields never supply missing words. An
exact introduction or a sufficiently long common prefix can support
the title if two distinct paragraphs of prose survive. A competing H1,
disagreement between fields or a heading inside a quotation stops this
check.

Look for `headline_and_lead` with `article_title`. A clock immediately
after a linked publication date, or a separate writer between a caption
and a datelined story, can accompany this decision as `article_metadata`.
The date, place and text in the first sentence remain intact. An
independent section title keeps its normal body decision.

## A short summary under the headline

A news article can open with a sentence or a second heading before
the byline. The article filter can restore one such summary as
`standfirst` when two substantial body paragraphs survive. It looks
for one nearby title, a 9 to 90 word summary and intervening author,
date or caption information. A secondary heading must be unlinked. A paragraph
normally needs an explicit editorial label and a complete sentence.
A short uppercase section label can precede a marked summary.

When the story is nested inside another article or main section,
only a single child story can be associated with the marked summary.
A separate page header before the main section needs a substantial
sentence and multiple linked sharing controls. A header inside an
article normally needs an explicitly marked introduction. For a short header
paragraph of 12 to 39 words, at least two distinct words of five letters
or more must also appear in the opening body paragraphs. This check
looks at up to 12 blocks. The marked paragraph must be unlinked and
complete. The same evidence can connect a header to the body within
one main section. Do not use the word overlap alone to infer relevance.

For example, a short summary can sit between the headline and a photo
credit in the same article. In this layout a complete second heading
can serve as the summary. A paragraph still needs an explicit summary
label. If the final punctuation is missing, the reader requires both
that label and separate author or publication metadata before the
caption. This check accepts 12 to 48 words, with a minimum of 100
characters for fewer than 16 words.

Each of two distinct opening paragraphs must share at least two words
of five or more letters with the summary, with at least three different
words shared in total. If 60% or more of its distinct four-word sequences
already occur in the headline or retained text, this check leaves the
summary out of the body. Inspect the original decision for qualifications
or details that appear in just one version.

A dated credit can also connect a detached summary to an article.
The reader looks for an unlinked paragraph just after the title, then a
byline and a valid publication date in a run of up to four metadata
blocks. The name and date may appear on the same line. Compact groups of
links, captions and short sidebar entries can intervene. The reader
does not bring those blocks back with the summary.

Some publications repeat both a linked byline and a date inside the main
section after showing them above it. An explicitly marked summary between
the two copies can belong to the article immediately after the second
credit. Both lines and link proportions must agree.

These paths require a complete paragraph of 12 to 80 words, or at least
18 for the repeated credit. Two distinct opening paragraphs each need
at least two terms from the summary. At least four different terms of five
or more letters must match in total. The same check for near copies applies.
Review the original when a summary and an unrelated story share vocabulary.
An isolated uppercase `SHARE` or `PAYLAŞ` after a figure caption and just
before the first paragraph can go to review as `article_share` when the
summary survives. Existing review decisions keep their original reasons.

The visible headline and the next text block can also match the
publisher's `og:title` and `og:description` fields. The reader checks
short fields directly in the document head and never inserts their
values. The headline must be unique, the summary unlinked and the
opening supported by two retained paragraphs. A named writer, a
caption and a date or group of separate links must intervene. Look
for this layout above a single article in the main landmark or just
before the start of the main landmark. A separate short archive
credit after the caption can stay in review as `article_caption`.
Repeated content, promotional markers and conflicting fields
disqualify the corresponding summary check.

A visible label such as “Partner Content” or “Sponsorlu İçerik” may
follow an introductory paragraph in an article header. In this layout
the reader can keep the original label as `content_disclosure` directly
after the `standfirst`. Both remain in source order. Check these labels
when selecting text for a collection. The wording comes from the publisher
and Klaryon cannot verify who paid for the story.

The unlinked introduction must follow the title, contain at least 24
words and share at least two terms of five or more letters with the title.
The opening paragraphs must share at least five such terms in total, with
at least two each in two different paragraphs. The label must be a separate
block, either unlinked or entirely linked, followed by a publication date.
An image caption or a retained section heading can connect it to the story.
Without either, the summary needs an explicit editorial label. The reader
skips detected pitches, partial links, contacts, code and repeated summaries.
An explicit summary label cannot override these checks.

In a second layout, a line such as “In partnership with” or “İş birliği ile”
is followed by an author label, a linked name with a separate sponsorship
mark, a calendar date and a linked category. Require both disclosures, an
unlinked introduction of at least 24 words and support from the headline and
two paragraphs as above. Keep the three original disclosure and credit
blocks together. Only the visible text enters the output. Neither the
publication date nor the category link is a reason to include a pitch.

The filter checks for publisher notices before inserting a summary.
A promotional prompt, contact information or a copy already present
in the selected text prevents recovery. An all-capitals copy can
collapse Turkish dotted and dotless letters into the same uppercase
letter. The extra comparison does not alter the selected words. Optional
sentence checks still apply. No title or byline is added by this step.

When checking the result, look at the first paragraph in context.
A clear summary can contain an important qualification. A teaser for
another story or a repeated sentence should stay out of the body.

Without an article or main container, a second heading immediately
under the title needs a complete sentence of at least 18 words. A
linked author, a labeled publication date, an optional update date
and a picture caption must follow in that order before the story.
Dates are layout clues. They do not verify the time of publication.

### Consent windows competing with short stories

A long cookie preferences window can outweigh a short article. In
article mode, `consent_window` indicates a closed group with dialog
semantics or matching window and privacy labels. It needs a substantial
cookie or data explanation, plus a matching button or two distinct
action labels. A pair of adjacent buttons may share one text block.
The group can contain 2 to 128 blocks and up to 65,536 characters.
A title, a code example or a change of article prevents detection.

Two different prose paragraphs outside the group must support the
story. Confirmed windows are skipped when choosing the main span.
Text that could otherwise enter the article is put in review as
`article_consent`. The generic and baseline policies remain unchanged.
This is an offline text check. It never interacts with a consent form.

Some short stories put a full introductory heading after the byline
and date, then show two to six short topic links. In the same article,
a heading of at least 18 words in this position can receive the
`standfirst` reason. The byline must be linked, the date must have a
year and each topic must be fully linked. The links stay outside the
article, and the usual duplicate and content checks still apply.

## Check introductory prose split across two headings

Some pages use consecutive H1 and H2 levels for two complete opening
paragraphs and put a dated byline between them. Look for siblings with
multiple sentences, a shared subject and support from two independently
retained paragraphs. Require a matching writer name for any profile
excerpt. Skip ambiguous, sponsored, duplicated or incomplete introductions.
Give accepted paragraphs the `standfirst` reason and preserve both original
levels in Markdown. They carry body text even in the body-only view.

A separate choice panel at the start can contain a prompt, question,
selected value, menu and action. Check the repeated selection inside a
closed menu and the final action link. Its controls can enter review as
`article_widget`. They do not count as evidence for the introduction.

## Keep short opening paragraphs

A story can open with several brief observations. The ordinary search for the body can stop at a colon or leave the earliest sentences outside the selected text. With the article option, `short_opening` can restore those missing paragraphs.

The filter looks at the first eight visible blocks of a closed container. It needs two to six short paragraphs with at least five words each and at least twelve in total. Only the first can end in a colon. Two distinct substantial paragraphs in that same group must follow and fall inside the selected text.

The check skips links, marked credits, controls, detected contacts and repeated wording. Check for unlabeled announcements when a page places them in the same column as the article.

## Keep an introductory aside

Some publishers mark their opening paragraphs as an `aside`. The article option can retain a short group as `article_intro` when its class identifies an opening, its heading reads like “Introduction” or “Giriş” and it precedes two different substantial paragraphs. The group must follow the only marked title in the same article or main landmark. Up to two image captions or unlinked headings can separate the introduction from the first substantial paragraph.

The opening needs one or two complete paragraphs with at least 20 words each, a total of 200 to 4,500 characters and less than 25% linked text per paragraph. Sidebar labels, explicit roles on the aside, recognized prompts, detected contacts and literal spans can prevent recovery. The audit retains the original `aside` location. Check these introductions for editorial summaries that repeat the article. Normal duplicate checks and optional sentence review still apply.

## Author cards and interactive controls

A summary can sit above a short author profile. Look for a linked
invitation to read the full biography, a repeated name, a publication
date and a reading time. The role must agree with an editorial role
in the biography. Two distinct body paragraphs must follow. The
summary stays eligible, and the profile and publishing details go to
review as `article_bio` and `article_metadata`.

A closing “About the author” section also needs evidence of the
writer's identity. Examples include a link with the name repeated in
a biography, a matching editorial role or a matching byline above
the article. Contact masking still applies. A repeated separator around
a reporting credit can receive `orphan_heading` without changing the
decision on the credit itself.

An interactive paragraph or list item can contain an action such as
“Copy link” or “Play video”. Check `article_widget` in review. A
standalone copy button needs adjacent code. Saving and printing controls
need nearby publishing details. An embedded player's browser fallback
needs a playback caption in the same figure. Ordinary prose and section
headings discussing the actions remain eligible.

A last heading and short description immediately before a gallery
credit and linked source and category labels can be a separate gallery
preview. Review both as `article_preview` before using the result.

For a closed writer card, check `writer_card` in the evidence. The
reader requires three distinct, retained paragraphs outside the card.
A name alone is insufficient. Examples of supporting details include
a matching surname after an opening credit or a role and a biography
that repeats the name. An earlier review reason may already cover the
biography. In that case, only the remaining parts need to move.

A profile inside a separate article needs a matching byline in the
main story, a linked contact line and an adjacent original publication
date. Check `article_metadata` for the dated line, `article_credits`
for an optional contribution note and `article_bio` for the profile.
A date within the story cannot establish this pattern on its own.

## Inspect closing profiles and contact prompts

Some publications put writer biographies in plain paragraphs. After
three distinct body paragraphs survive, the article option can send a
closing profile to review. A linked name, a role and a paragraph opening
with the same name can identify the profile. A link back to the same
writer can corroborate an individual or a member of a credited team.
A personal greeting also needs a name heading, an editorial role and two
different social links.

A repeated job title can also confirm a closing profile. Look for a
linked name matching the opening credit in the same article, a short
role and a paragraph beginning with the name and that role. Another
layout uses an explicit byline heading, a matching name and editorial
role in the biography and two different links under a reading heading.
Both checks skip several common correction and disclosure labels,
detected numbers, negations and contacts. Review these decisions when
the story itself profiles the named author.

Two more layouts use the opening credit to confirm a writer profile.

- A publication can show the same biography twice, once near the
  title and again below the story. Both copies need the same linked
  biography label and author. The closing paragraph must repeat the
  byline and name. Compare the numbers with their units and check for
  at least six shared four-word sequences covering at least a third
  of the distinct sequences in the opening biography.
- A card can repeat the name and editorial role from a linked opening
  credit in two consecutive headings. The second heading must link the
  name. Two career paragraphs under a common parent and a link to all
  articles by that writer must follow. A short list of links can
  separate the card from the end of the main text.

Both checks send only the confirmed retained closing material to review
as `article_bio`. They skip common correction, disclosure and negation
patterns. A paired “not only … but also” construction can introduce a
second credential. Other negations in that sentence still count.
Review profiles that include career details relevant to the story.

Check `article_credits` for a closing list of at least three distinct
production roles or a signed dispatch naming a contributing reporter.
Both need a separate navigation or footer block, or a confirmed profile
after a linked name. The attribution remains intact in review. Keep the
credits with the source when using the article.

A closing affiliation can qualify when it matches the opening byline.
For several authors, the names must all match in the same order. Check
the review file for these credits when preparing an attributed excerpt.
The original characters and ordinary masking policy are preserved.

A linked name next to a profile can match a byline in the same article.
The short form of the name and a writing role must also appear in
the profile. When a publisher prints the first and last names on
separate lines, look for an explicit author heading and corroborating
career details. A heading listing a writer's recent stories needs
the same name in the credit and in a separate role heading, with at
least three distinct linked stories below. A social account alone
cannot establish a biography.

A closing invitation to send a news tip needs a real email match
and contact wording. The invitation also needs a social prompt or
a description of the credited writer's beat and a request for tips.
A separate team contact can also
appear under a short heading immediately after multiple verified
profiles, with an explicit contact link. A contact address in an
ordinary paragraph on its own is insufficient.

### A heading with no remaining content

An isolated label at the very end of an article may describe links
or credits which were already excluded. The `orphan_heading` reason
keeps this label available for review. It needs two distinct retained
paragraphs and a matching layout after the heading. Examples include a
source directory with at least three distinct linked entries, a photo
credit list, an author footer and instructions with multiple listening
links. The check applies only to a final ordinary heading in an article
or main region. It leaves the underlying decisions for the links alone.

The filter keeps headings with numbers or a recognized negation. It
also leaves questions and headings with any surviving content alone.
After a list of links, a paragraph can still be relevant even when it
fell outside the selected body. Check the end of the review for that
case before accepting an article.

## Check newsletter layouts

Article mode can move a mailing notice to review and mark it with
`mailing_notice`. A table must already have evidence of a presentation
layout, a title and a byline. The same cell must have at least three
distinct substantial paragraphs and a delivery footer with a linked
unsubscribe option. Data tables and generic offers have no such role.

- A linked forwarding question and invitation between paragraphs
  can be reviewed independently of the closing offer. A short,
  explicitly captioned illustration credit after the byline can
  be reviewed with it.
- A paid invitation must lead directly to a preview list, separate
  subscription and free trial links, a membership heading and a
  short list of benefits. Text continuing between that list and the
  delivery footer prevents the match.
- A short thank-you and invitation to receive new posts can also
  occur in an ordinary article. The check needs three substantial
  paragraphs and an adjacent subscription form in the same article.

The current forwarding and paid offer checks recognize English and
Turkish wording. A quoted letter can reproduce an entire offer and
its controls. Inspect the retained article and the review blocks
together when the publication format itself is relevant.

## Opening instructions

An opening question can introduce several short steps. A linked
sentence explaining the outcome may otherwise separate the whole
procedure from the rest of the article. Look for the signal
`opening_procedure`. The check uses a section heading, complete
unlinked instructions and topic words repeated in independent prose.
Controls, navigation, unrelated suggestions and incomplete steps
cannot supply that evidence. Ordinary body text omits layout markers.
The Markdown view supplies the ordered markers and can include the
unique title immediately above the section.

## Check the source of a quotation

In article mode, `quote_credit` keeps an attribution such as
`– El**** Re****` exactly as printed. No letters are inferred. A short
line of symbols alone is ambiguous. The check requires three different
quotations in sequence, each with its own distinct, partially obscured
name. Both neighboring names must already be in the article. The middle
quotation and at least one other must end in sentence punctuation.
A link, a change of article or a mismatched dash interrupts the pattern.

A marked speaker can follow a retained block quotation in the same
`figure`. The `figcaption` must contain an emphasized full name, a
separate role and a linked affiliation. The speaker and affiliation
stay with the quote even if the same person is quoted again. A short
run of leading profile controls or a final new-tab notice can be
separated without rewriting the name. English and Turkish notices
are supported.

Check the signal `quoted_speaker`. The action is `keep` with reason
`quote_credit` when no controls interrupt the caption. Otherwise
look for `partial` with reason `quote_control`. One review row per
edge preserves the original masked offsets. The count
`quote_controls_for_review` measures these ranges and is separate
from sentence totals. Uncertain captions retain their prior decisions.

A signature can also survive when the message above it consists of
links that have already gone to review. Inspect `orphaned_credit` under
`article_metadata`. The reader checks the bounds of a marked embedded
post, a handle, a valid written date and at least two separate prose
paragraphs in the same article. The signature follows its own post.
If the text of the post is kept, this check leaves its signature alone.
Ordinary dates outside the post cannot supply this evidence.

### Inspect a social feed separately

A report may include an uninterrupted feed of reactions. In article
mode, Klaryon can move a dedicated feed and its heading into review
as `embedded_post` and `post_heading`. The text of a reaction stays
with its author and date. The opening sentence that describes the
reactions stays with the article. A quotation that was already in
review keeps its original reason.

This check looks for four to twelve adjacent posts by at least four
authors, with distinct status links whose accounts match the visible
signatures. A dedicated heading or a closing paragraph about reactions
and at least three independent paragraphs must support the decision.
A short ad label can separate two posts. Intervening reporting breaks
the run. A matching pair of headings with direct prose can also keep
a feed from cutting off the next article section.

```python
from klaryon import filter_document

def post_sizes(html):
    result = filter_document(html, input_format="html", article_body=True)
    return [len(group) for group in result.review_posts()]
```

Use `post_start` and `post_feed` to trace the groups in the audit.

The signal `separate_media` marks a self-contained media teaser. A single
closed post needs a short media link, a dated signature and independent
article prose on both sides. The audit retains the complete group. Direct
quotations, private contact text and ambiguous embeds remain subject to
ordinary filtering.
The check recognizes a narrow form of embedded status link. It
cannot verify who wrote a post or whether it belongs in a training
sample. Inspect the separate groups before excluding primary evidence.

## Separate a visitor discussion from an article

A reply can quote another comment for several paragraphs. If the reader
treats this as part of the story, it can also pull nearby controls into
the text. In article mode, a closed discussion list needs at least three
different visitor names in short headers. Each contribution must contain
text and end with a reply link. The reader also requires two supporting
paragraphs earlier in the same article. A list class by itself has no
effect. Inspect `comment_thread` in the evidence and `article_comments`
on the separated messages. A header, link or duplicate can retain its
own decision. The original comments are still available for inspection.

## Keep publisher notices available for inspection

A donation request, sales pitch or subscription prompt can look like
part of the last paragraph. In article mode, check `publisher_notice`
in the evidence. The blocks remain available for review. Check
`article_promotion` for prompts, `article_comments` for discussion
policies and `article_credits` for attribution or rights information.
Keep the original publication, rights, funding and commission notices
with the source. These signals cannot establish permission to reuse it.

A pair of invitations for the same service can surround a useful
series of questions and answers. Look for a separate writer card
and estimate button after an unsigned linked invitation. The opening
pitch needs the same organization and an offer of assistance in the
same section. Only the two pitches go to review under this check.
A citation on the quotation, a linked section heading, a numerical
claim or a change of organization interrupts it.

A self-contained affiliate callout can sit between two sections.
Klaryon checks an action heading, an explicit commission disclosure
tied to a purchase, distinct emphasized price options and a closing
invitation for the same product. The links must agree within the
container. Targets never leave the reader. Independent paragraphs
must surround the group. Different destinations, reported findings
or a denial of compensation interrupt the check. All selected rows
remain in review as `article_promotion` with `article_promotion_group`
evidence, including the original disclosure.

The check runs after selecting the story. It needs two different,
substantial paragraphs of retained prose in the same region and article.
At the edges of the selected text, look for the following cases.

- A short standalone disclosure of a commission on affiliate purchases.
  A paragraph that also explains editorial independence does not match
  these templates.
- A linked invitation to join the newsletter that featured the story,
  or a closing email signup label and prompt next to a form.
- A newsletter invitation with an explicit delivery promise and a visible
  form control. A subscription confirmation can precede the adjacent
  form when it includes a newsletter label and a control. Hidden fields
  do not count as visible controls.
- An editorial checklist in a separate box between its interactive
  opener and the headline. A linked description of the checks and
  multiple distinct status labels must agree. Review the original
  `article_metadata` for the publisher's claims about verification.
- A funding request with a distinct donation link. A longer campaign
  must repeat its support heading on the last link and contain multiple
  requests for contributions. A campaign year or a suggested gift may
  remain in the review copy. Check these figures against the source.
- A brief sales pitch between a marked writer profile and a link
  explicitly offering a free estimate.

Two commission notices also require separate controls. A disclosure
label above an opening paragraph must be followed by a sharing prompt
and a group of links. The paragraph must describe affiliate links and
a possible commission. The review record preserves the complete notice,
including any standard reference to site terms and privacy. Check
the sharing prompt under `article_share`. The label and links retain
their earlier decisions.

Within the article, only one standalone purchase notice can qualify.
It needs a separate linked button, a disclosure of a possible commission
with a short link for details, and a new section. Different retained
paragraphs must surround this group. A rate, a quote, a statement of
editorial independence or an additional claim prevents a match. Other
uses of the word “commission” are insufficient. Keep these disclosures
with the original article for attribution and review.

A linked invitation to receive a daily or weekly newsletter can also
appear at the very end of an article. Check the paragraph for other
information before excluding it. An access restriction for comments
needs both a preceding link to view the comments and a separate statement
attributing opinions to their authors. A linked reminder to read the
comment policy can follow a linked reprint notice.

A closing rights notice must include a copyright mark or label, a year,
a short name and a rights or distribution statement. A standalone
rights notice or newsletter invitation also needs evidence of a boundary
after it in the same article, such as a sharing control, print information
or a labeled group of related links. A preceding sentence ending in a
colon can introduce the notice as an example and prevents this check.
If there is no supporting layout, the paragraph keeps its previous
decision. A confirmed notice remains in review in full.

Search the preview by the displayed description, for
example `Attribution, rights or acknowledgments`, or by the rule name.
When the preview hides the original text, search only uses the visible
categories, signals, rules and block properties.

Review the original ending if the subject of the article is itself a
fundraiser or newsletter. The filter cannot infer a publisher's intent.

## Notices about reporting

Some news articles place a short statement about original reporting below a sources heading. The article option can send the heading, icon caption and statement to review together as `article_provenance`. Keep these credits and check their text if you need to trace the origin of a claim.

The heading must follow two different substantial paragraphs in the same article or main region. The check looks for an explicitly closed, single-row presentation or screen-only table with two cells, one icon, a short caption and a linked note. The note needs both a reporting statement and a reference to a discussion page. At least two separate link targets must appear in the note. Digits, detected contacts, quoted text, table headers or a following paragraph of ordinary text prevent this rule. The filter does not open links or verify the accuracy of the story.

## Separate a price grid between two sections

A closed product list in an article may carry short item names, linked
categories, prices and requests for quotes. Mark an interruption only when
the same parent contains independent prose before the grid and another
heading and paragraph after it. Skip the grid while estimating the body
so links cannot cut off the next section. Retained grid fragments then
move to review as `article_promotion` with `product_grid` evidence.

A product catalog alone, an explanatory table, a preceding list
introduction or a nearby paragraph naming a product does not provide
the same evidence. Preserve measurements, negations and code. The
general mode and the simple baseline do not use this check.

## Inspect suggestions inside the story

Use `story_recommendations` in the evidence to find material sent to
review as `related_links`. Check the text on each side of the break.

- Two different invitations can introduce separate lists of suggested
  stories. Each item must be a distinct sentence with a link. The
  article must resume after each list with paragraphs under the same
  parent. A trial offer also needs a feed label and two topic links.
- A question about further reading can introduce at least three linked
  subheadings with short invitations to read other articles. Each
  destination must differ. Another heading at the original level and
  a substantial paragraph must follow.
- A final heading such as “Editors’ recommendations” can label a set
  of already excluded titles. A short “Explore further” label can also
  precede one separate story link and a publication reference. Keep
  that reference with the article.

Check the review file for useful examples and sources. A page can use
the same layout for reading suggestions and for structured evidence.

## Resume the article after a group of headlines

A short recommendation label can be left behind after all of its links
have been excluded. Check distinct linked titles in a closed container
and independent article prose around it. A bare reference such as “See”
requires a separate related-story box. Leave publication references and
links mixed with explanations alone.

When enough neighboring paragraphs share a parent, skip the headline
group while locating the body. This also protects the last paragraph
when a short article ends immediately afterwards. Review the label as
`related_links`. A final comments area in the main landmark can enter
`article_comments` review only after a separately titled article, with
independent paragraphs, an explicit comment container and a matching
visible heading. Preserve the primary discussion on standalone pages.

## Review repeated recommendations

In article mode, check `story_recommendations` on passages in review as
`related_links`. A publisher may repeat a label such as “Related” beside
a linked headline and a short preview. The filter checks for two to
sixteen such groups in one article or main region, different titles and
descriptions, and at least three independent paragraphs of article text.
The preview or headline must have a container separate from that prose.
A short comment count can accompany the preview when a linked byline
immediately follows. An isolated label supplies insufficient evidence.

At the end of a page the article option can also recognize a complete
list headed “Related resources”, “Suggested articles” or a similar
label. Each of the three to sixteen linked titles needs a short
description. The entries must follow a consistent pattern. One format
has a linked category under each heading. Another has a date, optional
reading time and an unlinked category after the description. At least
two entries in the dated format must include a reading time. The check
skips incomplete groups and looks for three prior paragraphs from the
same container. Inspect previews when a site uses similar lists to
present the main results of a study.

## Recommended stories with footers

A short preview sometimes includes a linked heading, a sentence about another story and a small footer. If the main title sits outside the article, the filter can use a separate recommendation label such as “Other stories” to recognize a group of these previews.

The label must immediately follow substantial prose in an article or main region with at least two distinct paragraphs. Each of the 2 to 12 previews needs its own article element, a marked preview component, a fully linked heading, a short unlinked description and a compact footer. Headings and descriptions must differ across the group. A description with digits or common English negations prevents this check. The ordinary navigation and body rules still apply. Look in the review file for summaries you want to retain.

## Inspect repeated text and lists

For a short index of numerical scores, check `scored_index`.
Independent sections can corroborate each named entry in order.
A second check considers a list between two headings at the same
level. A lead must introduce it, and every entry needs a matching
label on a visible linked logo and a separate score on the same
scale. All comparison cards must follow the same pattern. This
check restores only the index. It cannot restore the cards or
their controls. Explicit advertisements interrupt it.

A table can show the same ratings for different items. Check
`table_rating` against the named choices in its header, for example
`(Yes/No)`. Klaryon checks row width, distinct row labels and more
than one pattern of values. Every choice must occur. A hidden cell,
link, contact detail or missing value prevents this exception. Two
distinct passages of nearby prose must support the table.

A paragraph between passages of article text may contain a box drawn
with lines (`text_diagram`) or one extended letter inside a word
(`extended_letter`). These checks require varied words and exclude
literal code and masked text. The original characters stay intact.

Look for `article_list_context` in the evidence when a group of links
has interrupted a story. The reader can keep two to twelve distinct
list sentences between recovered parts of the same article. Check both
ends of the list and the links that remain outside the story.

The same evidence can also identify a shorter bulleted passage
between two recovered paragraphs from the same parent. This needs
a lead ending in a colon and three to twelve distinct unlinked
items of at least three words each, totaling at least eighteen words.
The lead can be a separate short line. One complete sentence about
the outcome may follow the list. A repeated item, link, contact,
marked literal or sales prompt can prevent recovery of the group.

A closing invitation may go to review as `article_promotion` with
`publisher_notice` evidence. A separate linked request can also be reviewed when several engagement actions occur together, with independent reporting nearby. Numbers, coded examples, quotation marks and ordinary mentions stop that rule. Examples include a signup prompt followed
by email fields, a reading suggestion followed by three different
linked titles, and a short newsletter pitch next to save and share
controls. The reader requires two other retained paragraphs and a
matching control beyond the invitation. A sentence in the middle of
an article does not qualify as a closing invitation.

## Repeated steps in a procedure

When two ordered lists describe different procedures, they may share an opening or closing step. For example, checking out a map and returning it can both begin with finding the map. The article option can retain a recurring item as `article_step` inside the selected body.

The lists must share a parent in one article or main region and have the same first and last steps. Each needs 3 to 10 short, distinct items, an introduction of at least 8 words and 70 characters ending in a colon and a complete paragraph after the list. The second list needs its own introduction and at least one new middle step. A qualifying introduction below the usual prose threshold can appear as `article_instruction`. The check skips links, inline literals, detected contacts, custom numbering, and steps containing digits or common English negations. Identical lists still use ordinary duplicate handling.

## Keep dates with the events they describe

A long linked event name can look like navigation. A sequence under month
headings can instead qualify as a schedule. Each item needs one emphasized
link, a separate date and location, then a distinct retained paragraph.
Require one parent, at least three different names and dates in chronological
order, and independently supported entries. Check Gregorian date ranges
without inferring a numeric date order. Reject sales prompts, sponsored
links, unsupported headings and controls.

Use `event_label` when restoring a supported item or a repeated month that
labels a different run. At the start of the body, require the year and month
as consecutive heading levels in agreement with the first item. Preserve
their original levels in Markdown.

## Keep repeated labels when the details change

Suppose two stations report under the same subheadings. The equipment may be identical but the observations differ. With `--article-body`, the second **Observations** label can return as `section_label` when a different explanation under it survives filtering. The original order stays intact. A repeated numeric line such as “Recorded from 7 to 11 each morning” can return with it as `section_value`. The audit marks these decisions with `distinct_section`.

- Two adjacent sections must have different retained headings, the same direct parent in an article or main region, and the same 3 to 16 distinct subheadings in order. Use heading levels 2 to 4 with subheadings one level deeper. Each subheading needs one to four adjacent paragraphs.
- At a corresponding paragraph position, the new section must have a different retained passage with at least six words including three alphabetic words. Capitalization and punctuation alone are insufficient. An extra closing paragraph cannot supply the difference.
- The optional value must immediately follow its label, have the same text as the first line for the earlier entry, contain a number and lack terminal punctuation. It may have up to eight words and 80 characters. Long shared explanations remain subject to ordinary duplicate filtering.
- The check only restores blocks previously marked `block_copy` within the selected text. It skips fields with masks, review spans, unusually long text or high link density. Controls and grouped recommendations can interrupt the pattern. Confirm that retained numeric lines belong to the right item in the [preview](preview.md).

### Check a pair of sourced estimates

Two short amounts can sit between a heading and its explanation after a
list of links. In article mode, check for a shared statistic, currency and
year, two different groups and a linked source in a separate caption.
The labels must agree with the retained title and explanation. Both figures
and their source must pass together. Look for `sourced_estimates` on the
retained `record_field` entries and their `annotated_reference`. These
checks identify attribution. They do not verify the reported values.

### Read a series of measurements

A longer series can repeat a measurement even when the whole record
changes. Imagine four stations reporting lake levels at three times.
Two stations have the same morning reading but different totals at
noon. Omitting the morning reading from one of them changes the
meaning of that station's report.

In article mode, look for `record_field` and `varying_measurements`.
The check requires four to sixteen adjacent records with distinct
titles and identical sets of subheadings in the same order. At least
three fields must have a short numeric line paired with their label,
an observation of 8 to 64 words and a summary of 3 to 24 words.
Both the observation and the summary need numbers that vary across
the series. Each record must have a different combination of values
and an independently retained observation. An extra link at the end
of a field cannot supply a value.

Other fields in the same series can contain shorter observations of
six or seven words. Klaryon still needs four complete, unlinked
entries for that field. Both the readings and the totals must vary.
Each repeated part must already have passed at the same position
under the same label. One observation held for review because of a
link can occur if its entire entry matches a plain one. The linked
observation stays under review and supplies no evidence for recovery.

A block can return only if its text already passed the checks in the
same series. Fields that never change stay under the ordinary
duplicate rules. Check whether repeated values are useful for your
application before allocating training tokens. An article with more
complete records can still contain more repeated language.

### Repeated facts in lists

Two stations can have the same elevation. Keeping the value only for
the first station leaves the second record incomplete. In article
mode, Klaryon can restore a field when its exact text already passed
review in the same series. Look for `list_field` and the signal
`distinct_records`. A common field heading can also qualify after
the explanation of each entry.

The check looks for three to 128 distinct entries in one article or
main region. Each needs a retained title and a different explanatory
paragraph. Each list has four to twelve short, unlinked key and value
pairs, including at least one numeric value. A colon separates each
key from its value. The common keys must occur in the same order.
The lists can have extra fields at the end, which stay outside the
recovery. At least two common fields must vary, with a different
combination for every record. Each entry needs an independently
retained value in a varying field.

A price, contact address, link, button or literal in a field disqualifies
that entry. Identical columns and a new ordinal alone cannot justify
repeating facts. Check the entry boundaries in the review output when
a publisher mixes lists with editorial summaries.

### Repeated steps in weekly schedules

An instruction may be the same on several days. In article mode, check
`schedule_item` and the `weekly_schedule` signal. The reader requires
an introductory paragraph and a continuous list with 3 to 52 numbered
weeks, starting at one. Each week must name Monday through Sunday in
order, with separately retained measurements on at least two days.
The schedule must use one set of weekday names throughout. English,
French, German, Spanish and Turkish labels are recognized.

A repeated line can return only if it was already kept in this list.
A long instruction flagged for internal repetition also needs changing
measurements with a common unit. Exact cycles of those measurements
do not qualify. An incomplete week, price, link, detected contact,
duplicate step on one day or mixed content prevents recovery. Check
the schedule against the original if a per-day detail matters. These
checks do not establish the accuracy of a schedule.

## Check the paragraph after a code example

An expansion control such as “Read more” can separate the example from
a concluding subheading and paragraph. Look for `after_code_listing` in
article mode. This requires two substantial preceding paragraphs under
the same parent as the conclusion, a unique code block, an unlinked
control and heading, and a complete closing paragraph of at least 18
words and 96 characters. The code keeps its own decision. The control
does not become part of the output. Review the heading if the site
also uses expansion controls for unrelated material.

## Check explanatory notes

An `aside` may contain part of the explanation in a guide. Look for
`section_note` in the evidence on the heading and its paragraphs. The
heading needs a local link to its own identifier or to an anchor inside
the heading. At least two substantial paragraphs must follow inside
the note. Substantial prose on both sides must belong to the same
section and share terms with the explanation.

The check leaves ordinary sidebars, linked paragraphs and pull quotes
under the existing rules. When at least three fifths of the distinct
four-word sequences in any candidate paragraph already occur in the
kept text, the whole note stays out of the article. Check the original
`aside` for useful details when a note quotes another passage. A match
on common words cannot prove that the note is relevant.

## Inspect a guide with expandable chapters

A tutorial can put each chapter in a separate, initially open `details`
element. A sequence of headings linked to themselves can resemble a menu
and break the normal span of prose. The article option can use these
chapters to reconnect nearby lists, paragraphs and tables.

Look for `chapter_heading` and the evidence `expanded_heading`. The first
heading in each chapter belongs in a `summary` and uses `h2`. A direct
`h3` or `h4` can introduce a subsection. Each heading must have a single
visible link covering the title and pointing to its own unique fragment
within the group. The static reader ignores a link's click handler and
never retains the destination or handler as evidence.

The chapters must be adjacent siblings under one parent. The reader
tracks up to 32 chapters, 128 blocks per chapter, 512 blocks in the group
and 96 heading targets. It requires substantial paragraphs under at least
three distinct chapter titles, at least three distinct substantial
paragraphs overall and two within the original body. A list or table
chapter can join them with at least three eligible blocks and 24 words.

The evidence `expanded_guide` identifies recovered body text. Each
candidate still passes through normal duplicate, language and review
checks. Closed chapters, controls and menus cannot establish this
structure. Link collections and invitation lines may stay outside the
body. Inspect the last chapter and any skipped instructions, especially
on guides that mix product offers with technical steps.

## Check questions beyond an interruption

A block of interactive headings may contain genuine questions. After a
link interruption, look for two recovered paragraphs in the same article
followed by an explicit FAQ title. A short expand or collapse control can
appear before the first question. The control stays out. Require at least
two distinct question and answer pairs. Each question must have a term
of at least four letters in common with its own substantial, visible
answer. Check `article_questions` for restored blocks. Question headings
keep their original levels in Markdown.

## Inspect a guide interrupted by links

A credit or download link can separate an introduction from the steps
that follow it. In article mode, look for `guide_section` on the
recovered headings and items. This check uses the same article or main
region and at least two sibling headings at the same level. It requires
at least three distinct, sentence-like items per section, at least half
of its entries, and at least eight such items totaling 120 words across
the guide. An opening question can also qualify when its heading shares
the outline and only one short linked credit separates it from two
substantial paragraphs.

Inspect the links separately. A link between sections does not qualify
as an instruction. Only the supported blocks are added to the article
area. Their numbers and wording still pass through the usual text checks.
A different heading level, another article, a menu or a table cannot
supply the missing section.

A confirmed guide can also keep one item containing two instructions.
Look for `linked_item` together with `guide_section`. The first link
opens a sentence completed by at least six ordinary words. The next
sentence has a separate destination. Both links must have visible
labels. Sponsored links, repeated destinations and sales prompts
cannot establish this exception.

At the end of an article, `story_cards` identifies a group of 3 to 16
separate summaries after at least two distinct paragraphs of prose.
Each closed card needs its own linked heading, a distinct destination
and a separate, unlinked paragraph. The reader compares destinations
locally. The report contains no destination from that comparison.
Check the summaries under `article_preview` and the titles under
`linked_structure`. A single card or a page of cards without earlier
prose does not meet this condition.

## Closing lists and article buttons

An article sometimes ends with a short lead-in and a full list. The
`closing_list` signal requires an unlinked paragraph of 5 to 36 words
ending with a colon, after established prose and at most one heading.
In the same region, the list needs at least 24 words and two items with
terminal punctuation. A heading before each group is possible when
there are at least two groups. Each group needs 2 to 24 items. The
entire ending is limited to 12 groups and 48 items. Repeated entries,
strongly linked items, contact details and common invitations prevent
the extension. The list still passes through the usual text checks.
Inline code and numbers remain part of the original blocks.

A button can contain a nested block with only a number. In a supported
article, two to six separate numeric buttons immediately before a final
share button can qualify for `article_share` review. At least one
counter needs a reaction or comment label. The parser records only
its role and a local number. It does not copy the HTML attributes.
An ordinary number, a measurement with units and a set of numbers
inside one control cannot establish a reaction bar.

### The same two labels in a comparison

In an article comparing different field sites, removing every
`Before:` and `After:` after the first pair can reverse the apparent
meaning of a result. In article mode, look for `comparison_label`
and the evidence `contrasting_details`. Only an exact copy of an
already retained label can be recovered.

The check requires three to 128 comparisons in one article or main
region. Each pair must occur in the same order with different
surviving details on **both** sides. Changes to numbers or
punctuation alone do not establish a new description.

- A separate title can introduce two lower-level headings ending
  in colons, each followed by its own unlinked paragraph.
- A distinct paragraph can introduce two labels with a plain
  bulleted list below each one. Two to twelve items are allowed
  per list. At least two different items must survive in each.
  The labels can be headings or fully bold paragraphs.
- In a numbered series, a separate bold label on each side of
  the two lists can also qualify when the titles, introductions
  and both explanations vary.

This check never brings back the list items themselves, linked
labels, prices or prompts to subscribe.

### A short summary linking to a full section

A complete sentence can end with a separate link such as
`Read more` or `Devamını oku`. The article policy can keep the
sentence and send only that link label to review. The link must
point to a later, closed section or division on the same page
with two independently retained paragraphs. More than one
matching destination, a link inside a sentence, a command, a
contact mask or a code example prevents the split. The reader
does not fetch the link or put the target ID in the output.

Look for action `partial`, reason `continuation_prompt`, evidence
`local_continuation` and the summary count
`continuation_prompts_for_review`. These are layout checks.
They do not add to the number of sentences under review.

An overview can also repeat the same two lists under each full
description. With at least three distinct entries in the same
order, the reader checks each linked title and both complete
lists. If the text, kinds and item order match, the overview
copies go to `article_preview` with signal `comparison_preview`.
The full section keeps the lists in their original position with
reason `comparison_detail` and signal `matching_lists`. A shared
property can be recovered for another entry only if the same
text passed under the same label within that series. The short
summary stays in place, including its numbers and negations.

### Closing fields and slide numbers

After two distinct prose paragraphs, a short table or the last slide
counter can separate a heading and a list of fields from the rest of
an article. `closing_fields` reconnects the heading and a list of
6 to 64 entries in the same article. The list needs 32 words in total,
different labels, a colon after each label and at least half as many
different values as entries. A sequence of four-digit labels must run
in order, one year at a time, in either direction. A duplicate of an
earlier entry, contact details, links or controls prevent the extension.
The table itself is evaluated separately.

`slide_number` identifies an interactive position indicator such as
`2 / 5` in its own figure. The series must cover every position in
order, with a heading of the same level after each number and prose
between successive positions. It takes at least three positions and
two distinct paragraphs. A plain fraction or an isolated number does
not qualify. A counter already outside the article stays in review.

## Keep the conclusion after a list of recommendations

A recommendation box can separate the last paragraph from the rest of an
article. With `--article-body`, a closed, labelled box between two distinct
substantial paragraphs in the same region can be skipped while locating the
body. Each of its two to twelve list items must be almost entirely linked,
with separate titles and distinct eligible link targets. The comparison
ignores fragments. Targets are never fetched or retained in the result.

The filter checks the heading again after selecting the text. A recognized
recommendation label goes to review as `related_links` only when the links
have all been excluded. A heading above multiple separately identified
article previews can qualify too. An empty subscription label next to an
excluded linked prompt between retained paragraphs can go to review as
`article_promotion`. Ordinary section titles, retained details and code
do not qualify. Ambiguous groups stay subject to the other article rules.
Check the review rows alongside the original HTML if a genuine list of
references is presented as recommendations.

### A strip of headlines without a marked container

A short label such as “You may like” or “İlgili haberler” can introduce
two to eight distinct linked headlines between paragraphs of one story.
The links can appear in headings, paragraphs or list items. A plain
list requires a direct invitation naming the type of publication, such
as “More stories you might like”. General labels can belong to genuine
reading lists, so a generic heading alone is insufficient. Some sites
wrap each headline in its own article. A series of headings can also
include one linked byline per heading. The two surrounding paragraphs
must be distinct, substantial and in the same article and main region.

The filter checks the link destinations within the parser. Repeated
destinations, promotion text, different layouts or a single headline
prevent this shortcut. The group receives `article_link_box` evidence
while the normal link rules still apply. A label that would have been
retained goes to review as `related_links`. Inspect nearby paragraphs
if the page uses story labels to organize its own bibliography.

## Check quotations inside sharing links

Some pages put a complete statement and a short button label inside one
link. With `--article-body`, Klaryon can preserve the visible statement in
place and send only the label to review. The two parts need separately
marked sibling spans in a recognized sharing link. No publisher allowlist is used. The query
can contain different wording. Klaryon never copies it into the article
and never opens the link.

The statement must occur only once, end as a sentence and have retained
prose on both sides. Competing copies, offers, contact details, marked
code and uncertain boundaries stay subject to ordinary selection. More
than eight candidates disable this recovery for the page. The rule
does not convert ordinary social links or link lists into quotations.

A qualifying paragraph has action `partial`, reason `share_prompt` and
signal `share_quote`. The review row contains the visible button label
and its half-open offsets in the normalized block. Check
`share_prompts_for_review` in the summary. These labels do not count as
reviewed sentences.

## Check page controls

The article policy can send a visible interface message to review. The checks below require two other distinct, substantial paragraphs in the same article scope and region. They skip marked literals, mathematical notation, detected contacts and structured text such as tables and quotations.

- The filter looks for repeated standalone ad labels such as “Advertisement” or “Reklam”. A lone label or a sentence discussing advertising stays subject to ordinary selection.
- A visible button shortcode needs a complete pair of matching brackets and tags with a web address in a link field. A JavaScript notice needs a matching container label and a short message that asks the reader to enable scripts or describes a player that needs them.
- A newsletter request needs a link and a complete prompt. A priced offer needs a link, an opening call to action, a term and a price followed by a click request. Prices in ordinary reporting do not qualify on their own.
- Compact sharing controls can include a labeled toolbar or a request to share an article. A standalone credit with a copyright symbol in a marked media footer can go to review as `article_caption`.

A marked promo, teaser or preview box may show a discount between
paragraphs of one article. The filter looks for four consecutive blocks
in the same box. These must contain a visible promotion label, a named
percentage discount, a short sales pitch and a fully linked invitation
naming the same product. The surrounding paragraphs must be substantial,
distinct and under the same parent. A short section heading can follow
the box before the next paragraph.

The label, price and sales copy can go to review as `article_promotion`.
A linked button can still receive `link_collection`. The source blocks
keep the original numbers. Inspect the review records for useful product
details. A price alone is insufficient. Reported measurements, recognized
negations, code, quotations, extra table rows and mismatched product names
can prevent this check.

The parser also recognizes double separators in class names such as `article__date`. A compact `single-header` follows the existing checks for article headers. Check review rows for substantive introductory text, photo credits and dates. Keep the original attribution and licensing terms with your source.

A closing invitation such as “Leave a reply” or “Siz ne düşünüyorsunuz?” needs a separate comment label or counter immediately after it. Both blocks must be unlinked and finish the explicit article. A question inside the body or an ordinary discussion heading cannot qualify on its own.

A separate closing comment policy needs a linked sharing button up to three blocks earlier. Intervening text must be heavily linked. The filter looks for comment, moderator and moderation action wording together. A policy containing digits, a detected contact or literal text does not qualify. This check requires a single title and either two distinct substantial paragraphs or one substantial paragraph with at least 40 words in the explicit article.

Two other closing notices have narrower requirements.

- A single unlinked paragraph in a marked disclosure can go to review as `article_promotion`. It must end the explicit article, describe a possible commission on a purchase through links in the article, and follow at least two different substantial paragraphs. Keep the original notice with the source.
- A short announcement about temporary comment moderation due to spam can go to review as `article_comments`. It must end a titled article directly after a marked credit and have the same paragraph support as the closing comment policy. A general discussion of moderation or an unmarked credit is insufficient.

These checks use whole messages, skip quoted or linked examples, and do not remove the notice from the review output.

A group of two to eight different sharing labels can go to review as `article_share` when they occupy a single list marked with social icon classes. A separate request to follow multiple social accounts needs a link and must follow the last substantial prose. Both rules require two distinct substantial paragraphs in the same article or main region. An existing interface exclusion can still take priority. In the audit, use the action and the reason together to see the result.

### Registration forms and publisher messages

A form can be shorter than its surrounding invitation and consent
notice. The article option checks the closed group, including the
visible control, the invitation, linked policy and terms wording,
and an optional receipt. When there are two forms, each needs its own
evidence. The reader never treats an input value as a label.

A support request between paragraphs needs a short heading, a direct
appeal to readers of this article and a linked subscription reference.
A longer message after the article footer needs a final subscribe
link in the same section. Both cases require at least two distinct
substantial paragraphs outside the group. A short invitation or mention
of a subscription in ordinary reporting is insufficient.

The article option also checks for short interface messages in English,
Spanish and Turkish. A linked fallback for embedded media needs its own
heading and panel. A sign-in panel needs both account states and an
account switch link. A newsletter description needs a matching heading
and an explicit mailing list request at the end. An ordinary section
on subscriptions or a quotation can contain similar words.

An email form may display both the confirmation and the error message
in a saved page. The reader checks the visible email label and both
messages together. Between substantial paragraphs in the same article
or main region, a confirmed form no longer splits the story. The form
controls retain their navigation decisions. Check `publisher_notice` in
the evidence and inspect the review text under `article_metadata` or
`article_promotion`. A visible sign-in panel can occur in a partial
article. Removing it from the body cannot recover unavailable paragraphs.

Some sites append a contact section after the main text. This check
requires at least four distinct substantial paragraphs in one landmark,
a bounded contact panel, an interactive form and several contact links.
A neighboring call to action or testimonial section needs its own label
and structure. An adjacent sidebar coupon needs a pair of headings and
a form field. Ordinary paragraphs after these panels prevent this final
boundary check.

Inline offers need a closed section or div with a call-to-action or demo
label and at least two other substantial paragraphs in the same article
or main landmark. A short pitch needs a matching action on a distinct
link or button. A single-line invitation needs a final linked action
and an arrow. An ordinary sentence followed by a link is insufficient.

A trial form needs a visible text field, a trial button and a separate
line linking the terms and privacy policy. A booking form needs multiple
fields, a demo button and a list of benefits. A short attribution and
one quoted customer statement inside that panel can travel with it to
review. Check that quotation in the source if the statement matters to
your analysis. A code example, a disabled control, an unclosed wrapper
or a preceding introduction ending in a colon can prevent selection.
The check reads visible button text and counts controls. It does not
submit forms or store their input values.

The audit records `article_promotion_group` on these blocks. The reader
skips their weight when finding the article, so a long advertisement
cannot turn nearby standalone headings into part of the story. Existing
navigation and link rules still apply. Inspect the group in the original
source if your task needs the publisher's message or contact details.

## Preserve short rows of facts

A lead paragraph such as `<p><strong>Distance:</strong> 12 km <strong>Duration:</strong> 3 hours</p>` may carry important context even without a final period. The article policy can keep it as `article_facts` when it immediately precedes the first substantial paragraph and two distinct nearby paragraphs support it. A single confirmed page control can sit between the two supporting paragraphs.

This rule requires two to five distinct bold labels ending in colons, nonempty values and a decimal digit in an unlinked value. The parser limits the candidate to 64 text chunks and 512 characters before whitespace folding. It skips common credit fields, known calls to action, marked literals and detected contacts. With at least three fields, the last one may be a short linked site name when the visible host matches the link destination. The link must occupy less than 35% of the text. The check never visits the site or verifies the claims.

## Inspect linked prose

A paragraph with many links can still contain useful observations. In an explicit article, the article option can keep that paragraph with reason `linked_prose` and signal `link_heavy`. It needs two distinct substantial paragraphs in the same article scope. At least one must be adjacent, allowing a single unlinked section heading between them. The candidate must be inside the main span or within two blocks of it if a span exists.

The check accepts 2 to 4 different link targets and a linked character share from 52% to 80%. The paragraph needs at least two complete sentences of six or more words with links following ordinary words, plus an independent sentence of eight or more words with no links. The rule uses a conservative sentence splitter and only considers paragraphs up to 8,192 characters before whitespace folding. It skips known promotional labels, flagged contacts, marked literals, sponsored links, button roles and common calls to action. A single long link cannot trigger recovery.

For these multi-sentence paragraphs, the parser compares target strings locally and ignores fragments. It never visits a target or includes an address from an attribute in the audit. These checks cannot establish that linked claims are correct, that two addresses point to different resources or that a paragraph is free of advertising. Inspect samples of retained paragraphs. Normal duplicate checks and optional sentence review still apply.

A technical sentence may cite several sections of each manual. The same `linked_prose` reason can keep this sentence in an article or main region with the paragraph support described above. It needs six to twelve links and two or three distinct relative HTML documents. Each document link needs a multiword title, followed by at least two links to different sections of that document. The text between links must also describe each group. There must be at least seven unlinked words and a final period outside the links.

This check skips controls, advertising labels, download links, external addresses and repeated destinations. It compares the written paths locally. It never requests a destination or verifies its contents. Check the final paragraph for manual indexes that read like prose.

### A sentence citing a source

Look for `cited_prose` when a linked work has a long title. This
separate check requires three consecutive, distinct paragraphs on one
side in the same part of the page. At least two must be substantial
enough to establish the article. It can also recognize citations on a
page with ordinary paragraphs and no explicit article element.

- A single linked title needs a reference to a source in the surrounding
  words, with at least four words on each side.
- Two linked titles need at least twelve intervening words and a sentence
  ending outside the links.
- Several works in parentheses need explicit `cite` elements, at least
  two separate groups and prose between them.

The reader compares the destinations locally, keeping only structural
evidence. It does not open any link. A repeated destination, a control,
an invitation to follow an account or a sponsored link can disqualify
the paragraph. Check the original spelling of names and titles in
retained text, especially when comparing editions.

### A linked opening sentence

A titled article or main landmark can begin with a single sentence containing two linked phrases. The filter can retain that paragraph as `linked_lead` when it immediately precedes the first two distinct substantial paragraphs. A substantial paragraph that introduces a list can end in a colon.

This check requires 16 to 80 words, two distinct destinations, at least two words before the first link and at least four between the links. Each linked phrase must have at least two words. The final punctuation must sit outside the second link. The links must account for at least 52% and less than 75% of the visible characters, excluding spaces.

### One reference within a list

An item can keep its full sentence with the reason `linked_item`. The signal `sentence_list` shows that a link in that item did not count against the rest of the list when locating the body. This check also works on pages without an explicit article landmark.

An unlinked paragraph ending in a colon must introduce a single closed list of 4 to 12 different items. Each item needs at least six words. Just one can have a link, with at least three words in its label and an ordinary word outside it. The link must cover 52% to 90% of the visible characters, excluding spaces. An unlinked paragraph must follow the list. Distinct substantial paragraphs must support both sides, including at least one directly next to the list.

Controls, marked promotions, common shopping prompts, detected contacts, inline literals and nested lists prevent this check. Duplicate handling still applies. Inspect the lead and the following paragraph when a directory uses descriptive sentences as entries.

### Lists of research findings

A long citation in a study summary can also qualify as `linked_item`. An unlinked introduction ending in a colon, a list of 3 to 12 findings, a section heading and a following paragraph must share their parent in the article. Each finding needs a full sentence with its own distinct reference. At least two findings must mention a source such as a study or report. Only one entry can be link-heavy.

For links covering 70% to less than 80% of a sentence, at least four words must appear outside the link, including an attribution. The filter rejects repeated targets, links marked as sponsored, shopping invitations and related-news prompts in this check. Keeping a citation preserves what the page says. It does not verify the cited work.

### Suggested reading

A labeled list of three to six references can follow the last substantial paragraph or its short unlinked list. The reason `reading_list` identifies the label and all its items. It requires a short label such as “Further reading” or “Ek okumalar” ending in a colon and a single sibling list. Each entry needs ordinary words introducing one distinct multiword link. A missing or repeated target, marked promotion or known signup prompt can prevent the whole group from qualifying.

The filter uses local numbers for up to 512 distinct reference targets. This check also needs a marked title and at least two distinct substantial paragraphs. Lists with weak evidence follow the usual rules. Suggested reading sometimes points to material outside your intended scope. Inspect these blocks before including them in a training corpus.

### Annotated references

The reason `annotated_reference` means that linked sources belong to
a section at the end of the article. The parser checks the closing tag
of the container and the exact number of blocks. A later sibling cannot
extend the section.

- Two substantial paragraphs and a subheading ending in a colon come
  before the references. The heading can introduce a row of two to
  eight linked document titles with matching visible file types.
- Two to four captions each introduce a list of two to sixteen items.
  The captions share a topic with each other and the article. At least
  one explicitly identifies sources or references.
- Each item has one distinct link with a multiword title. Every group
  needs explanatory prose. Repeated links, prompts, contacts, controls
  and incomplete lists can disqualify the entire section.

The parser compares destinations within this section and discards the
addresses. It does not fetch the linked files or verify their contents.
Inspect the retained descriptions when attribution or subject scope
matters. Other lists continue through ordinary selection.

### Other stories at the end of a page

A closing recommendation section can look like a reading list. To send it to review as `related_links`, the filter looks for a heading such as “More local stories” or “Diğer haberler” followed by a single sibling list of three to twelve items. Each item needs a different visible title, one or two eligible links and at least 25% linked characters. Even one repeated destination or an unlinked item prevents this check. At least two independent substantial paragraphs must support the article.

A short heading like “More from” followed by a linked category can also qualify when an adjacent sidebar starts with a heavily linked heading and two heavily linked list items. Existing exclusions still apply. Inspect the closing paragraphs when a publisher lists further reading under a generic heading. The words alone cannot establish the editor’s intent.

### Linked section headings

Some articles link each section heading to a different document. `linked_heading` keeps a sequence of at least three fully linked sibling headings in one article. Each needs the same heading level from `h2` to `h4`, a distinct title, one distinct eligible destination and a different opening paragraph. Substantial prose must come immediately before each heading and fill at least the two blocks that follow. Lists, ads, captions and other interruptions break the sequence.

This check covers headings with 2 to 24 words and at most 160 characters. The parser assigns local numbers to at most 512 distinct candidate targets per page. A contents list with no prose between links stays subject to the ordinary checks. A long directory with detailed descriptions can still resemble an article. Inspect the sections and their surrounding prose before using the output.

A heading can also link to its **own** location in the page. For example, `<h3 id="timing"><a href="#timing">Timing the trip</a></h3>` can survive as `section_heading`. The link must cover the whole heading and point directly to its exact ID. Only levels two through six inside an article or main landmark qualify. The ID stays in the parser.

The heading needs different substantial paragraphs before and after it in that same body. Up to eight unlinked list items can finish the preceding paragraph. The heading may contain an inline code term. The check skips detected contacts, common prompts, interactive links and headings in related content. A top title, a table of contents or a link to another section cannot qualify this way.

Some manuals also place a short symbol at the end of a heading to link to that section. Inside the selected body, the article option can send the symbol alone to review as `heading_marker`. It needs a single local link marked `headerlink`, `header-anchor` or `anchor-link`. The destination must match the heading ID or, for a heading without an ID, its immediate parent section. This check covers ¶, a link symbol (🔗) and a space-separated #. An attached # in C# stays in place.

The same review can show a numbered self-link, such as `#section3`,
as `numbered_heading_link`. The visible label, link destination and
heading ID must agree. Three or more sibling headings must have
different titles with consecutive numbers and the same prefix. The
reader accepts the classes above along with `heading-anchor`,
`subhead-anchor` and `permalink` for these numbered links. It skips
literal spans, other destinations and headings without a marked link.
More than 128 candidates on one page disable this check. Numbers in
the title itself remain part of the text.

The audit keeps the heading as a single block with its original masked offsets. `heading_markers_for_review` counts these markers separately from sentence reviews. The overview groups them under Article layout. Check for intentionally linked symbols in discussions of punctuation.

### Numbered code examples

A manual may put an explanation in a figure caption directly below a code example. The article option can keep that explanation as `code_caption` when the figure has a listing class (`listing`, `code-listing` or `code-example`), one `pre` with a `code` child and one caption. Its opening link must point to that figure’s own ID, with a label like “Example 2-3” followed by a colon and explanatory text. The code itself must survive selection.

Distinct substantial paragraphs must surround the example in the same article or main region. A short paragraph or list can intervene. An optional `span` labeled `file-name` or `filename` before the code can keep a repeated, simple relative source filename as `code_filename` for a different example. The check skips images, controls, extra links and detected contacts. Other captions keep their usual review rules. Klaryon reads code as text and never executes it.

### Linked glossary terms

The article option can keep a linked term immediately before its definition as `definition_term`. The signal `definition_group` means that the term’s links did not count against the surrounding prose when locating the main body.

This check looks for a closed `dl` with 3 to 12 alternating `dt` and `dd` elements. Each term must link to a different internal section. The list has to identify itself as a glossary or definitions, or each term link needs a cross-reference class. Definitions need complete, distinct descriptions, with at least two substantial ones. A paragraph inside a definition can contain inline code. Distinct paragraphs must also support the surrounding article.

Duplicate explanations, short directory entries, controls and promotions can prevent a term from qualifying. Check the retained explanations against the source when the list includes related topics.

## Check a numbered comparison

In a comparison article, the reader can recover a linked heading after
the description it introduces has survived filtering. Look for a series
beginning at one, with at least three consecutive entries. The heading
numbers, descriptions, distinct targets and structure are checked
together. A menu of numbered links by itself is insufficient. Changing
only a name in otherwise identical descriptions is also insufficient.

- For ordinary subsections, the headings share a parent and level. Each
  is followed by substantial prose.
- For attribute lists, the entries share at least three ordered field
  names and the sets of values must differ. A repeated negative answer
  can belong to several entries. Links between a list and its description
  stay subject to the usual filtering rules.
- A short label such as “Observations:” can introduce a different list
  in each entry. The label and shared list items can be kept again when
  there are at least three different lists with the same label.
- Inside a table, each heading must introduce the value and description
  in its own row. When the article has no clear main span, two independent
  paragraphs must surround this series.

A separate rule covers data tables under an editorial heading. It looks
for an explicit header, at least three rows of the same width, numeric
values and descriptive text. A small number of linked fields can be kept
when ordinary paragraphs support the table. Nested grids, merged cells,
form controls and presentation tables do not qualify. The reader preserves
the input order and does not attempt to reconstruct spreadsheet columns.

These checks apply to the article option. Review any restored terms
against their neighboring headings. They do not verify claims in a
comparison or the content of a link.

## Check tables at an article boundary

Some publications put a short summary in a table cell below the title.
Look for `table_summary` on the summary label and two to five complete
paragraphs. A separate sharing control and author credit stay outside
the restored text. Check the opening for differences between the
summary and the reporting that follows it.

A list of resources can separate a discussion from its final data table.
Look for `ranked_table` when a sentence introduces the data and a
numbered label identifies the table. The first row must span the table
and name the data. The next row needs distinct column headings.
At least four numbered rows must follow in order, each with a distinct
label and one or more numeric fields. The check requires one visible
block per cell. A missing field prevents recovery of the group. Equal
measurements at different positions remain separate.

Check `table_resources` for reading titles that share topic words with
both the table caption and multiple paragraphs. This check uses
distinct link destinations within a single list. It does not fetch the
links. If the entries cannot be confirmed, the unused heading goes to
review as `orphan_heading` with `unconfirmed_resources` in its evidence.
Review the original table before using its figures. The check cannot
establish their accuracy or identify every missing row.

## Read a structured abstract and its full sections

A paper can have a short Methods section in its abstract and a longer Methods section in the main text. With `--article-body`, Klaryon can keep both headings. The second one has the reason `structured_heading` and the evidence `abstract_and_body`.

This check looks for a `div` or `section` marked with the class `abstract` or the role `doc-abstract` inside one article. Its visible text must begin with an unlinked `h2` titled Abstract or Özet. It needs two to twelve distinct `h3` headings, each followed by a substantial paragraph under the same parent.

A matching `h2` later in that article must have a different substantial paragraph of its own. Both paragraphs must survive filtering and the heading must occur exactly twice in the article. Links on a heading, promotional prompts, controls or a missing paragraph can prevent the exception. The ordinary rules still apply to repeated prose. For journal XML, see the [JATS reader](jats.md).

## Separate publication details from scholarly prose

The article option can move a group of labeled publication details to review. The container needs an explicit role such as a class of `article-info` or `publication-history`. At least two distinct substantial paragraphs elsewhere in the same article must support a body. A generic paragraph containing the word “funding” does not meet the rule.

- `article_publication` identifies paragraphs that start with recognized English or Turkish labels. The same group must contain three distinct fields including a primary field such as a citation, license, DOI or publication date. An unlabeled paragraph stays subject to normal selection.
- `article_figure_tools` identifies a standalone gallery heading in a labeled carousel or a download prompt with at least two short links in a figure or table download container. An ordinary section heading about figures is insufficient.
- `article_attachment` identifies a supporting information heading with a neighboring attachment container that holds a linked title, link and recognized file format. The format label follows the file into review. A substantive methods appendix does not qualify merely by its name. Existing decisions on heavily linked blocks can take priority.

A short description or consecutive files require extra evidence. Each such file needs a numbered title and a visible DOI link in the same container. A description must be a single lightly linked paragraph up to 512 characters. A sequence ends at a gap, a change of article or the twentieth file. Check the review stream for study details in these notes.

Most publication fields have a 1,400 character limit. A linked data availability statement up to 4,096 characters can also qualify if at least three other distinct fields include two primary fields. A long disclosure cannot establish the publication group on its own.

These checks decline interrupted groups and groups containing literal spans, code, tables or quotations. Publication fields and tool menus have a limit of 20 blocks per group. Keep publication, attribution, funding, license and conflict disclosures with the original material and the review records. Their absence from clean prose does not remove any conditions on reuse. Check the reading text against the source, especially figures and supplements that carry findings.

### Figures between paragraphs

A group of figures with many download links can separate two parts of an article. The signal `article_figure_group` means that these figures had no weight when locating the main prose. The article option requires substantial paragraphs on both sides in the same article, allowing up to two unlinked headings on each side. It skips at most four consecutive figures. The ordinary filtering and review rules still decide what to keep.

Each figure needs a recognized download menu, a marked caption and a marked source link inside the same figure container. A single intervening paragraph of up to 1,600 characters may also go to review as `article_caption`. Check the queue for measurements and conclusions reported only in figures. A caption can qualify for review even at the end of an article where there is no prose to reconnect.

### Bibliographies and acknowledgments

A bibliography sent to `article_references` requires a named container such as `class="references"`, a matching heading and a list. At least three distinct entries and more than half of the lightly linked entries must show evidence of a citation. At least two distinct entries need a more specific pattern such as a DOI, a parenthesized year or a year followed by a semicolon. Separate paragraphs, tables or code within the list interrupt this check.

A single formatted reference at the end of a news article can also go to review. A DOI alone is insufficient. With two retained paragraphs of reporting, check for a separate rule and an author group, year, title, publication and DOI. In a distinct source panel, require a labeled reference, a linked reading suggestion, journal link, supplier, rights line and print component together. Check `article_references` for the citation and `article_provenance` for the panel's other retained fields. Keep a copy of the review output when attribution is important. The source sentence in the article stays in the body.

A short section directly before a confirmed bibliography may go to review as `article_credits` if its heading identifies acknowledgments and its first paragraph expresses thanks. Check this section for contributions, provenance and funding. As with other article rules, an existing exclusion can take priority.

## Check an embedded preview

Consider a `section` with the class `teaser`, a linked heading and an unlinked paragraph. The paragraph may summarize a different story. The article option can send it to review while retaining the paragraphs on either side. It needs separate evidence of a body elsewhere on the page. An adjacent container cannot supply the link.

The preview check accepts at most ten blocks totaling 1,400 characters. It requires one or two lightly linked paragraphs, including one of at least 50 characters. A lone class name is insufficient. An explicit nested body marker takes priority. A component containing a code block, table or quotation fails this check.

Check the review queue for introductions, author profiles and other material that belongs to the article. Site labels vary, and a short profile can be the subject of the story.

## When a table holds the article

Some older pages use a single table row to arrange an article and a sidebar. The article option can send a short title and labeled credits from the story cell to review as `article_title` and `article_metadata`. The cell needs a single `h1`, a visible byline or author label and at least three distinct substantial prose paragraphs after masking. The paragraphs keep their original block type. This check does not reclassify table data as prose for language or corpus audits.

A temporary comment notice can also follow the marked credit in this cell. Three other substantial paragraphs must support the article. A short, fully linked heading may follow the notice as a return link. Additional body text after the cell's last marked paragraph or heading prevents this check.

A separate one-cell layout table directly before the title may contain a lead photograph and a single description ending in a parenthesized credit. The description can go to review as `article_caption` when the title and a marked credit follow in the same story cell. The image description and visible text must share at least two different words of three letters or more, including one of five or more letters. The filter reads only the markup and leaves image attributes out of the output. Additional rows, headers, links, detected contacts and multiple sentences prevent this check. Retain the original attribution when using the source.

The outer table needs a presentation role or layout attributes such as a width paired with cell spacing. The rule abstains on missing closing tags, multiple rows, column or row headers, spanning cells, grid roles, captions or another titled cell. Nested data tables do not supply prose evidence. As with any structural rule, inspect the queue when tables mix narrative text with measurements.

## Inspect a list of interactive records

When a page has no ordinary body paragraphs, a list can contain the
actual text. A collection of at least four article elements can qualify
if the cards have distinct linked titles, separate opening descriptions,
interactive controls and at least two field headings in common. A list
of links alone is insufficient. The filter can also keep a substantial
introductory paragraph in the header just under the page title.

Use the review file to check votes, catalog attributes and discussion
threads. They can provide useful information outside the main summaries.
A recognized sponsorship label puts the entire entry in review as
`article_promotion`. The filter also sets aside entries whose descriptions
end with an ellipsis. At least three complete records and half the
collection must remain. These decisions apply only with `--article-body`.

## Keep a named directory in its article

A paragraph ending in a colon can introduce an unordered list of places,
institutions or other names. The reader checks the preceding heading, the
introduction and the following section heading for a shared term that
recurs in the names. It also looks for a substantial paragraph in the
following section. A long list can separate the last heading and paragraph
from the main text. The reader may rejoin this final pair when both pass
the ordinary checks and an earlier paragraph supports the introduction.
The evidence for that pair includes `after_directory`.

A complete list needs 6 to 256 distinct names, each the visible text of
one link. Most names must have multiple words and start with a capital.
The links need distinct local paths under the same parent. The reader
checks these paths while parsing and retains only a count. It never visits
the links. Menus, sponsored links, tracking parameters and incomplete
lists fail this check. An unconfirmed list follows the usual link rules.

Look for `directory_entry` in the decisions to audit these names. A
useful directory for readers may contain little connected prose. Check
that balance before selecting text for a corpus.

## Follow an index to the complete text

Some guides show a compact index and then give each entry its own
article element. To connect them, Klaryon looks for at least six pairs
of distinct linked headings with matching text, heading levels and
destinations in the same order. It compares destinations only on the
current page. Each expanded entry needs a substantial, distinct
description. A separate long article prevents the match.

Check the expanded entries for the matching title, a short qualifier
shared with the index and the full description. A qualifier can occur
under several different titles. A title and its qualifier return only
when the associated description survives review. Fields seen only in
the index stay in their original positions and follow the usual rules.

A table of contents can also separate an opening paragraph from the
article. The filter can recognize three to 64 linked list items that
match the actual section headings in order. Each heading must lead to
substantial prose. This can preserve up to three paragraphs under the
article title and a repeated heading when both explanations survive
and differ. The links themselves stay out of the recovered passage.

A directory may omit subheadings. In that case the listed headings
must sit at the same level, with different explanations under one
parent element. The unlisted headings must have a deeper level under
that parent. A single opening paragraph can also follow a separate
page header if a title and the same section structure confirm it.
Only a short credit and a share control may separate the title from
this paragraph. The paragraph must begin the article, contain 16 to
200 words, and share the parent of the verified sections. The filter
keeps the wording of the visible page, including any dates.

On a page without an article or main landmark, a directory can mix
section links with other links. The first heading in the selected text
and at least two later headings must match distinct entries in order.
Each must introduce a different substantial paragraph. Under a nearby
page title, two to four unlinked sibling paragraphs totaling at least
280 characters can qualify as the introduction. A short byline and date
can intervene. The check skips recognized offers, contact details,
controls and copies of later paragraphs. It leaves the directory alone.
Check for introductions to unrelated collections that reuse the same
headings in the same order.

An index can use different wording for its links and headings. To
recover the opening in this case, the parser checks a single closed
list of 3 to 64 links to sections within the same container. Each link
must point to a distinct heading at one common level, in list order.
The first target must begin the selected body. Each heading must have
a different substantial explanation immediately after it. A short
contents label ending in a colon can separate the introduction from the
list. The label, link text and byline stay subject to their usual rules.

Look for `article_intro_outline` on the recovered paragraphs. The
parser records local positions for the links and discards the original
targets. Verify the introduction and its transition to the first heading
when the source includes a long summary in the table of contents.

For a grouped list inside an `aside`, check `before_contents` on the
recovered introduction. This layout needs a title, two to four sibling
paragraphs and at least two sections. Each section has a link to its
`h2` followed by two or more local links to subheadings. A list item can
identify a subheading when its text also matches. Every target must
resolve in order in the same article or main region. Each main heading
needs its own substantial opening paragraph.

Only the introduction returns to the text. Links and controls inside
the sidebar cannot provide evidence for including their own wording.
Check that the introduction describes the following sections, especially
on pages that open with a site announcement.

## Check the beginning and end of an article

A page can put a full article inside a header or sidebar, for example when
the author omits a closing tag. With `--article-body`, a single candidate
inside a main or article landmark can qualify if it has a title, two
different section headings and at least four distinct paragraphs totaling
600 characters or more. A competing body prevents recovery. Look for the
original `peripheral` signal alongside the new location signal.

A long list of links can divide a story in two. At least two distinct
paragraphs in the selected text and two new consecutive paragraphs on
the other side can connect the parts within the same article or main
landmark. Outside those landmarks, the filter also requires three
different substantial table descriptions between paragraphs. The links
and surrounding controls still go through the usual checks.

Inspect `outside_article` when an introduction or closing note appears
outside the article element. These passages stay available in review.
A standfirst can carry important context even when it sits next to an
unrelated newsletter or a repeated headline.

## Check a conclusion after suggested reading

A list of reading suggestions can appear just before the last paragraphs.
The `after_reading_list` signal requires a separate reading label,
3 to 8 different linked titles and 2 to 5 paragraphs totaling at least
60 words after the list. The first and last paragraphs of this ending
must share a parent and supply substantial text. A short sentence
between them can qualify too. The original article must already contain
at least two distinct paragraphs in the same container near the break.
The links cannot supply evidence for the conclusion.

A different pattern appears when an article is followed by other
articles clipped to a fixed length. Check `story_cards` for 3 to 16
short entries in separate article elements. Each needs a linked title,
an unfinished paragraph, and the same short link label at the end.
The lengths of the summaries may differ by at most three characters.
The reader checks the retained article before setting a group aside.
The last source link of the article keeps its original decision.

For labeled groups of 3 to 16 separate articles, check
`story_recommendations`. The article before the label must contain
three distinct retained paragraphs totaling at least 100 words.
Each entry needs a different linked title and a different short
excerpt in the same layout. A title in a plain paragraph also needs
a date and a clipped excerpt. The filter checks the entire group
before sending any retained text to review.

At the end of the page every excerpt must end in an ellipsis.
A separate contact invitation can follow the group when its heading,
message and link agree. Inside a story, two more distinct paragraphs
must resume in the original article. They stay in the output. A
standalone list of stories cannot supply its own supporting evidence.

## Check paragraphs separated by controls

When a player or advertisement breaks up a story, the article reader
compares the parent of the missing paragraph with the parent of two
distinct passages in the selected body. This number is local to a page.
It carries no URL or HTML identifier. Check `article_across_player` for
an opening before a playlist and `article_across_ad` for a paragraph
next to a short ad label. A set of links alone cannot establish a player.
A shorter opening of 16 to 24 words can return before the player when
it has at least 90 characters and no links. The playlist must end at
the next substantial paragraph under the same parent. A caption
control and separate sharing controls must both be present.

A publisher may also interrupt an opening with a notice such as
“Story continues below” and a sharing sidebar. Look for
`article_across_aside`. The reader checks the continuation label, a
sharing heading and three distinct fully linked items inside an aside.
The opening and the following paragraph must belong to the same
article or main region and have the same direct parent. Only the
opening can return. Check the first paragraph against the original.

When a strip of recommendations cuts off an opening or a conclusion,
look for `article_across_headlines`. The reader checks for a short
recommendation label and at least three different linked headlines.
The paragraph must return to the same container as at least two
paragraphs of the selected story. No linked headline is restored.
An explicit header can supply the label while remaining in review.

When links separate several lists, `article_list_series` identifies
their introductory sentences, list items and a concluding paragraph.
Look for a colon before each list and check that all the items belong
with the same conclusion.

A late section can contain more uninterrupted prose than the opening
of a guide. Look for `article_subsection` when a group of at least
three distinct descriptions sits between peer headings. Check the
heading level, introduction and final paragraphs. The reader skips
links after each description and can omit a promotional subsection.
Inspect those gaps for context before reusing the text.

## When a form covers the entire site

Some sites put their menu and main content inside one HTML form. The ordinary filter excludes form content. The article option can reconsider a single explicitly closed `article` inside one closed form when every visible block was in a form, navigation area or footer. It requires separate navigation with links and at least two distinct substantial paragraphs after masking. The paragraphs must also pass the ordinary combined structural checks.

The exception abstains for ambiguous structures, password fields, editable content and form controls inside the article. Other text in the form stays excluded. Active elements are never executed. This remains a heuristic. Check the source and the admitted blocks before using the text. Contact masking is incomplete.

## Reproduce a paired check

```sh
python -B -m experiments.article_body --split dev
```

The [evaluation fixture](evaluation.md) must already be available locally. The experiment compares the same pages and checks that the text, order, literal ranges and mask counts in corresponding extracted blocks agree. It allows the explicit change from form to article above. The aggregate transitions record which blocks entered or left clean text. A change in which copy of a repeated block survived can appear as two movements. Treat repeated evaluations as regression checks.
