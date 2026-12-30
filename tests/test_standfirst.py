"""Test editorial summaries separated from a body by credits and interface controls."""
import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


TITLE = "<h1>Winter counts in the marsh</h1>"
INTRO = "The new survey found no signs of nesting along the first 12 metres of the shore."
DECK = f'<p class="entry-summary">{INTRO}</p>'
DATE = "<p>January 8, 2024</p>"
CREDIT = (
    '<p class="byline"><a href="/team">By Field Unit</a></p>'
    '<p class="byline"><a href="/station">Riverside station</a></p>'
)
BODY = (
    "<p>The team checked the northern bank for tracks when the ice had melted away from the reeds.</p>"
    "<p>At the other end of the lake the same pair of birds was observed on three different mornings.</p>"
)


def read(source, **opts):
    return filter_document(source, input_format="html", article_body=True, **opts)


def summaries(result):
    return [d.block.text for d in result.decisions if d.reasons == ("standfirst",)]


class EditorialSummaryTests(unittest.TestCase):
    def test_heading_before_a_publication_date(self):
        for level in (2, 3, 4):
            node = f"<h{level}>{INTRO}</h{level}>"
            source = f"<article>{TITLE}{node}{DATE}{BODY}</article>"
            result = read(source)
            self.assertEqual(summaries(result), [INTRO])
            self.assertTrue(result.text.startswith(INTRO))
            self.assertNotIn("2024", result.text)
            self.assertEqual(result.decisions, comparison_decisions(source, "html")[2])
            self.assertFalse(summaries(filter_document(source, input_format="html")))

    def test_only_child_article_can_supply_the_body(self):
        body = f"<article>{BODY}</article>"
        for label in ("", "<p>WINTER WATCH</p>"):
            opener = TITLE + label + DECK + CREDIT
            self.assertEqual(summaries(read(f"<article>{opener}{body}</article>")), [INTRO])
            self.assertFalse(summaries(read(f"<article>{opener}</article>{body}")))
            other = "<article><p>Another note.</p></article>"
            self.assertFalse(summaries(read(f"<article>{opener}{body}{other}</article>")))

    def test_rejects_copies_even_with_different_layout_or_punctuation(self):
        copy = "<p>" + INTRO.upper().replace("NO", "NO,").replace("12", "12</p><p>") + "</p>"
        for repeat in (copy, f"<h3>{INTRO}</h3>", f"<p>{INTRO}</p>"):
            source = f"<article>{TITLE}{DECK}{CREDIT}{BODY}{repeat}{BODY}</article>"
            self.assertFalse(summaries(read(source)))

    def test_no_recovery_from_prompts_or_distinct_sources(self):
        for candidate in [DECK.replace("new", "sponsored"), DECK.replace("new", "photo by team@example.org"),
                          DECK.replace("new", "<button>new</button>"), DECK.replace("new", "<code>new</code>"),
                          DECK.replace("entry-summary", "article-footer"), DECK.replace("new", "new\ufffd\ufffd"),
                          DECK.replace("entry-summary", "ad story-description"),
                          f'<aside>{DECK}</aside>', f'<figure>{DECK}</figure>']:
            for masking in (False, True):
                src = f"<article>{TITLE}{candidate}{CREDIT}{BODY}</article>"
                self.assertFalse(summaries(read(src, mask_contacts=masking)), candidate)

    def test_an_external_header_needs_multiple_share_controls(self):
        summary = INTRO + " The view changed after a second night of frost."
        intro = TITLE + f"<p>{summary}</p>" + DATE
        shares = "".join(f"<li><a href='/post'>Share on service {n}</a></li>" for n in range(3))
        for links, expected in [("", []), (shares, [summary])]:
            src = f"<header>{intro}<ul>{links}</ul></header><main>{BODY}</main>"
            self.assertEqual(summaries(read(src)), expected)

    def test_insufficient_body_or_byline(self):
        for gap, body in [(DATE, "<p>Only a note.</p>"), ("<p>Unknown</p>", BODY),
                          (DATE + "<aside>Unrelated</aside>", BODY), (CREDIT + TITLE, BODY)]:
            self.assertFalse(summaries(read(f"<article>{TITLE}{DECK}{gap}{body}</article>")))

    def test_a_substantial_header_paragraph_still_needs_an_explicit_label(self):
        extended = INTRO + (
            " The first report covered only the northern bank of the lake."
            " In spring the team revisited three islands and looked at the previous records once more."
        )
        for label in ["article-dek", "lede-card"]:
            lead = f'<p class="{label}">{extended}</p>'
            result = read(f"<article><header>{TITLE}{lead}{CREDIT}</header>{BODY}</article>",
                          review_repeats=True, preserve_math=True)
            self.assertEqual(summaries(result), [extended] if label == "article-dek" else [])


BRIEF = "Water levels did not change near the northern marsh after the second storm."
STUDY = (
    "<p>Teams returned to the northern marsh with new instruments to measure water levels during the last week of the survey.</p>"
    "<p>After the storm passed they collected another set of records from several stations on the far shore.</p>"
)
NOTICE = (
    '<p>This article was featured in our weekly regional newsletter. '
    '<a href="/signup">Sign up here!</a></p>'
)


def opening(summary, gap=CREDIT, body=STUDY, scope="article", title=TITLE):
    return f"<{scope}><header>{title}{summary}{gap}</header>{body}</{scope}>"


class HeaderSummaryTests(unittest.TestCase):
    def test_label_and_independent_support_from_the_opening_paragraphs(self):
        for scope in ("article", "main"):
            for label in ("dek", "article-subheading", "post__sub-title", "Article__Headline__Desc",
                          "contentHeader__deck"):
                with self.subTest(scope=scope, label=label):
                    raw = opening(f'<div class="{label}"><p>{BRIEF}</p></div>', scope=scope)
                    r = read(raw)
                    self.assertEqual(summaries(r), [BRIEF])
                    self.assertTrue(r.text.startswith(BRIEF))
                    self.assertIn("did not change", r.text)
                    self.assertEqual(r.decisions, comparison_decisions(raw, "html")[2])
                    self.assertFalse(summaries(filter_document(raw, input_format="html")))
                    self.assertFalse(summaries(filter_document(raw, input_format="html", mode="baseline")))

    def test_skip_unrelated_or_unverified_introductory_copy(self):
        deck = f'<p class="post-deck">{BRIEF}</p>'
        for raw in (
            opening(deck.replace("post-deck", "preview-deck")),
            opening(deck.replace("post-deck", "unmarked")),
            opening(deck.replace(BRIEF, "We studied a number of different plants at the edge of the forest this year.")),
            opening(deck.replace(BRIEF, BRIEF.rstrip("."))),
            opening(deck.replace(BRIEF, BRIEF + "..")),
            opening(deck.replace("marsh", '<a href="/field">marsh</a>')),
            opening(deck.replace("storm", "storm at https://field.example")),
            opening(deck.replace("marsh", "marsh and get 20% off")),
            opening(deck.replace("marsh", "marsh, use code SPRING")),
            opening(deck.replace("marsh", "marsh and subscribe")),
            opening(deck.replace("marsh", "marsh at team@example.org")),
            opening(deck, gap=""),
            opening(deck, gap=CREDIT + "<p>New opening hours were published for the central branch this morning.</p>"),
            opening(deck, body=STUDY + f"<p>{BRIEF.upper()}</p>"),
            opening(deck, body="<article>" + STUDY + "</article><article>" + STUDY + "</article>", scope="main"),
        ):
            for masking in (True, False):
                with self.subTest(raw=raw[:150], masking=masking):
                    self.assertFalse(summaries(read(raw, mask_contacts=masking)))

    def test_keep_newsletter_out_when_a_summary_precedes_it(self):
        extended = BRIEF + (
            " The second group walked along the bank and looked for the markers left in the reeds last month."
            " The results give the local team a better idea of how far the water reached."
        )
        raw = opening(f'<p class="dek">{extended}</p>', body=NOTICE + STUDY)
        result = read(raw, review_repeats=True)
        self.assertEqual(summaries(result), [extended])
        self.assertNotIn("newsletter", result.text)
        notice, = [d for d in result.decisions if "newsletter" in d.block.text]
        self.assertEqual(notice.action, "review")
        self.assertIn("publisher_notice", notice.evidence)
        short = read(raw.replace(extended, BRIEF))
        self.assertFalse(summaries(short))
        self.assertNotIn("newsletter", short.text)

    def test_all_capitals_do_not_repeat_a_turkish_summary(self):
        sentence = "Kuzey gölünde ilk sayım sırasında araştırmacılar kıyı boyunca yirmi farklı kuş türü kaydetti."
        study = (
            "<p>Kuzey gölünde ilk ölçümler için sabah erken saatlerde yola çıkan araştırmacılar birkaç hafta boyunca kıyıda kaldı.</p>"
            "<p>İkinci grup bütün notları toplayıp köydeki okulun toplantı odasına getirdi ve kayıtların bir örneğini de burada bıraktı.</p>"
        )
        caps = sentence.upper()
        local = sentence.replace("i", "İ").upper()
        for summary, other in ((sentence, caps), (sentence, local), (caps, sentence), (local, sentence)):
            with self.subTest(summary=summary, other=other):
                deck = f'<p class="article-subheading">{summary}</p>'
                r = read(opening(deck, body=study + f"<p>{other}</p>"))
                self.assertFalse(summaries(r))
                self.assertIn(other, r.text)
        for changed in (sentence.replace("sayım", "sayim"), sentence.replace("yirmi", "21"),
                        sentence.replace("kaydetti", "kaydetmedi")):
            deck = f'<p class="article-subheading">{sentence}</p>'
            r = read(opening(deck, body=study + f"<p>{changed}</p>"))
            self.assertEqual(summaries(r), [sentence])
            self.assertIn(changed, r.text)
