"""Article edges can include publisher messages in the same style as the reporting."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.pipeline import run
from klaryon.preview import build_preview
from klaryon.quality import comparison_decisions
from klaryon.report import build_report
from klaryon.verify import verify_run


INTRO = (
    "<p>In November the university started a second series of workshops for younger students from the city.</p>"
)
BODY = (
    "<p>Students visited the museum together and met a local artist who had worked on the new exhibition.</p>"
    "<p>They returned the following week with notebooks and pencils to reproduce a detail from the mural.</p>"
)
REPORT = INTRO + BODY
COMMISSION = "<p>Disclosure: If you buy through affiliate links, we may earn a commission.</p>"
READER = "<h2>This article is supported by readers like you</h2>"
DONATION = (
    "<p>Your monthly donation helps our newsroom provide independent reporting to the whole community.</p>"
)
BUTTON = '<p><a href="/give">Donate now</a></p>'
REQUEST = (
    "<h2>Support The City Journal</h2>"
    "<h3>Help keep our stories free</h3>"
    "<p>Your contribution helps our journalists cover both sides of the river throughout the year.</p>"
    "<p>We hope to continue our reporting on the eastern side of the city next spring.</p>"
    "<p>Contribute today to keep our newsroom open to everyone for another year.</p>"
    '<p><a href="/give">Support The City Journal</a></p>'
)
SIGNUP = (
    "<h3>The Town Newsletter</h3><p>Get the latest local news sent directly to your inbox.</p>"
    "<form><label>Your email</label><input type=email></form>"
)
FOLLOW = (
    '<p>Follow the journal on <a href="/social">Bluesky</a> or subscribe to our '
    '<a href="/join">newsletter</a> for daily articles in your inbox.</p>'
)
OPENING = (
    '<p>This story was featured in the City Life newsletter. <a href="/mail">Sign up for it here.</a></p>'
)


def examine(body, tag="article", **options):
    return filter_document(f"<{tag}>{body}</{tag}>", input_format="html", article_body=True, **options)


def messages(report):
    return [d for d in report.decisions if "publisher_notice" in d.evidence]


OFFER = (
    '<p class="writer-bio">The author has taught design and architecture at the school for seven years.</p>'
    '<h2>Build your design project with our team</h2>'
    '<p>We can transform your plans into a finished space with help at every stage.</p>'
    '<p><a href="/pricing">Request a free estimate</a></p>'
)
QUIET = (
    '<p class="byline">Jordan Lee is a culture reporter who works in the western part of the city.</p>'
    '<p>Share this:</p><p>Support Local News! <a href="/save">Donate here</a> or make a purchase '
    'after following our links to help our writers produce new features.</p><footer>Topics</footer>'
)
PROMPT = (
    '<p>Unlock the benefits of local coverage! Weekly newsletters and alerts are available when you '
    '<a href="/register">click here</a> to sign up for updates.</p><p>Share this article on</p>'
)
class PublisherMessages(unittest.TestCase):
    def test_only_explicit_disclosures_on_the_edges(self):
        for notice in (COMMISSION, "<p>Açıklama: Bu bağlantılar üzerinden alışveriş yaparsanız "
                                   "küçük bir komisyon kazanabiliriz.</p>"):
            for contents in (notice + REPORT, REPORT + notice):
                with self.subTest(contents=contents):
                    result = examine(contents)
                    self.assertEqual(result.text, examine(REPORT).text)
                    self.assertEqual(len(messages(result)), 1)
                    self.assertEqual(messages(result)[0].reasons, ("article_promotion",))
                    self.assertEqual(messages(result)[0].action, "review")
        self.assertIn("affiliate", examine(INTRO + COMMISSION + BODY).text)

    def test_a_statement_of_independence_is_material(self):
        opening = (
            "<p>Products are independently selected by the editorial team. "
            "We may earn a small commission if you buy through our affiliate links.</p>"
        )
        for note in (opening, COMMISSION.replace("a commission", "a commission of 4%"),
                     COMMISSION.replace("may earn", "may not earn")):
            self.assertIn("commission", examine(note + REPORT).text)
            self.assertFalse(messages(examine(note + REPORT)))

    def test_donations_require_end_evidence(self):
        for panel, size in ((READER + DONATION + BUTTON, 2), (REQUEST, 5)):
            with self.subTest(panel=panel):
                result = examine(REPORT + panel)
                self.assertEqual(result.text, examine(REPORT).text)
                self.assertEqual(len(messages(result)), size)
                self.assertTrue(all(d.action == "review" for d in messages(result)))
                self.assertFalse(messages(examine(REPORT + panel + "<p>The mural is still open to visitors.</p>")))
        for panel in (READER + DONATION, DONATION + BUTTON,
                      READER + DONATION.replace("helps", "does not help") + BUTTON,
                      READER + DONATION.replace("helps", "covers 73 percent of costs at") + BUTTON,
                      REQUEST.replace("river", "river after the city cut spending by 35 percent"),
                      REQUEST.replace("Support The City Journal</a>", "Read the full report</a>"),
                      REQUEST.replace("Contribute today", "Our contribution"),
                      REQUEST.replace("our journalists", "<code>our journalists</code>")):
            self.assertFalse(messages(examine(REPORT + panel)))

    def test_a_label_and_email_field_corroborate_each_other(self):
        self.assertEqual(len(messages(examine(REPORT + SIGNUP))), 2)
        self.assertFalse(messages(examine(REPORT + SIGNUP.replace("email", "address"))))
        self.assertFalse(messages(examine(REPORT + SIGNUP.split("<form>")[0])))
        self.assertFalse(messages(examine(REPORT + SIGNUP.replace("Newsletter", "Exhibition"))))

    def test_two_independent_story_paragraphs_must_remain(self):
        self.assertFalse(messages(examine(OPENING + INTRO + FOLLOW)))
        result = examine(OPENING + REPORT + FOLLOW)
        self.assertEqual(len(messages(result)), 2)
        self.assertEqual(result.text, examine(REPORT).text)
        src = "<article>" + OPENING + REPORT + FOLLOW + "</article>"
        baseline, generic, article = comparison_decisions(src, "html")
        self.assertEqual(article, result.decisions)
        for alternate in (baseline, generic):
            self.assertFalse(any("publisher_notice" in d.evidence for d in alternate))

    def test_separate_appeals_after_the_byline_and_profile(self):
        for ad, size in ((OFFER, 2), (QUIET, 1), (PROMPT, 1)):
            with self.subTest(ad=ad):
                self.assertEqual(len(messages(examine(REPORT + ad))), size)
        for uncertain in (OFFER.replace("writer-bio", "description"), OFFER.replace("free", "written"),
                          QUIET.replace("byline", "quote"), QUIET.split("<footer>")[0],
                          PROMPT.replace("benefits", "history"), PROMPT.replace("Share", "Translate")):
            self.assertFalse(messages(examine(REPORT + uncertain)))

    def test_the_form_and_the_story_are_in_different_publications(self):
        joined = f"<article>{REPORT}</article><article>{SIGNUP}</article>"
        self.assertFalse(messages(examine(joined, "main")))


ALERT = (
    '<p>Want more local news? <a href="/join">Sign up for our free newsletter</a> '
    'to receive the latest reports and interviews.</p>'
)
SHARING = '<p class="share-bar">Share this article</p>'
READER_CONTROL = '<p><a href="/responses">View comments</a></p>'
ACCESS = (
    '<p>Posting comments is now limited to subscribers only. '
    '<a href="/offers">See subscription offers here.</a></p>'
)
OPINION = (
    "<p>The views expressed in reader comments are those of their authors and do not "
    "reflect the opinions of The Morning Press.</p>"
)
PERMISSION = (
    '<p>Copyright © 2025 Field Review, LLC. <a href="/permission">Click here for reprint permission.</a></p>'
)
POLICY = '<h2>Please read our <a href="/rules">comment policy</a> before commenting.</h2>'
RIGHTS = "<p>© 2025 The Field Review. All rights reserved.</p>"


class PublisherFooterTests(unittest.TestCase):
    def test_distinguish_the_credits_and_controls(self):
        for suffix, reasons in (
            (ALERT + SHARING, ["article_promotion"]),
            (RIGHTS + SHARING, ["article_credits"]),
            (PERMISSION + POLICY, ["article_credits", "article_comments"]),
            (READER_CONTROL + ACCESS + OPINION, ["article_comments"] * 2),
        ):
            for tag in ("article", "main"):
                with self.subTest(suffix=suffix, tag=tag):
                    result = examine(REPORT + suffix, tag)
                    self.assertEqual(result.text, examine(REPORT, tag).text)
                    notes = messages(result)
                    self.assertEqual([d.reasons[0] for d in notes], reasons)
                    self.assertTrue(all(d.action == "review" and d.block.text for d in notes))
                    html = f"<{tag}>{REPORT}{suffix}</{tag}>"
                    baseline, normal, article = comparison_decisions(html, "html")
                    self.assertEqual(result.decisions, article)
                    for sequence in (baseline, normal):
                        self.assertFalse(any("publisher_notice" in d.evidence for d in sequence))

    def test_keep_statement_of_rights_available_in_full(self):
        for rights in (RIGHTS, RIGHTS.replace("All rights reserved", "Distributed by Green River Agency"),
                       RIGHTS.replace("The Field Review. All rights reserved", "Vadi Dergisi. Tüm hakları saklıdır")):
            result = examine(REPORT + rights + SHARING)
            note, = messages(result)
            self.assertEqual(note.block.text, rights[3:-4])
            self.assertEqual(note.reasons, ("article_credits",))

    def test_require_the_complete_group_and_an_independent_story(self):
        for tail in (
            ACCESS + OPINION, READER_CONTROL + ACCESS, READER_CONTROL + OPINION,
            READER_CONTROL.replace("View comments", "Read the report") + ACCESS + OPINION,
            READER_CONTROL + ACCESS + OPINION.replace("do not", "do"),
            READER_CONTROL + ACCESS + OPINION.replace("The Morning Press", "the two people we interviewed"),
            POLICY, PERMISSION, PERMISSION + POLICY.replace("comment policy", "latest editorial"),
            PERMISSION.replace('href="/permission"', 'name="permission"') + POLICY,
            RIGHTS.replace("The Field Review", "a statement made by the editor"),
            RIGHTS.replace("The Field Review", "Field Review. The updated text is more detailed"),
            RIGHTS.replace("Review", "Review 452"),
            ALERT.replace("our free", "our 2025"), ALERT.replace("newsletter", "research program"),
            ALERT.replace("local news", "local news from team@field.example"),
            ALERT.replace("Sign up", "<code>Sign up</code>"),
        ):
            with self.subTest(tail=tail):
                self.assertFalse(messages(examine(REPORT + tail + SHARING, mask_contacts=False)))
        for tail in (RIGHTS + SHARING, ALERT + SHARING, PERMISSION + POLICY, READER_CONTROL + ACCESS + OPINION):
            with self.subTest(tail=tail):
                self.assertFalse(messages(examine(INTRO + tail)))
                self.assertFalse(messages(examine(INTRO + tail + BODY)))
                self.assertFalse(messages(examine(REPORT + "</article><article>" + tail)))

    def test_review_retains_the_full_credit_and_report_contains_no_source_text(self):
        raw = "<article>" + REPORT + PERMISSION + POLICY + "</article>"
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            source = base / "page.html"
            source.write_text(raw, encoding="utf-8")
            out = base / "result"
            run(source, out, article_body=True)
            self.assertTrue(verify_run(out, source=source)["replayed"])
            notes = (out / "review.jsonl").read_text(encoding="utf-8").splitlines()
            self.assertEqual([json.loads(line)["reason"] for line in notes],
                             [["article_credits"], ["article_comments"]])
            self.assertIn("Copyright © 2025 Field Review, LLC. Click here for reprint permission.",
                          json.dumps([json.loads(line) for line in notes], ensure_ascii=False))
            path = base / "report.html"
            report = build_report(out, path)
            self.assertEqual(report["review_groups"], {"Article layout": 2})
            preview = base / "preview.html"
            build_preview(source, preview, article_body=True, hide_text=True)
            for file in (preview, path):
                self.assertNotIn("Field Review", file.read_text(encoding="utf-8"))

    def test_quoted_notices_remain_when_the_article_uses_them_as_examples(self):
        lead = "<p>The editor gave the following example to show how the announcement was worded:</p>"
        for note in (ALERT, RIGHTS):
            for suffix in ("", SHARING):
                with self.subTest(note=note, suffix=suffix):
                    r = examine(REPORT + lead + note + suffix)
                    self.assertFalse(messages(r))
                    self.assertIn("newsletter" if note == ALERT else "Field Review", r.text)

    def test_a_notice_at_the_end_needs_separate_layout_evidence(self):
        related = (
            "<h2>Related stories</h2><ul>"
            '<li><a href="/rain">Rain on the northern bank</a></li>'
            '<li><a href="/summer">Summer at the river</a></li></ul>'
        )
        for note in (RIGHTS, ALERT):
            for footer in ("", related.split("<ul>")[0], related.replace("Related stories", "Two examples"),
                           related.replace("Summer at the river", "Rain on the northern bank"),
                           "</article><article>" + SHARING):
                with self.subTest(footer=footer):
                    r = examine(REPORT + note + footer)
                    self.assertFalse(messages(r))
                    self.assertIn("newsletter" if note == ALERT else "Field Review", r.text)
            self.assertEqual(len(messages(examine(REPORT + note + related))), 1)


DEAL_LINK = '<p><a href="/info">Read more</a></p>'
DEAL_NOTE = (
    '<p>Disclosure: When you shop via our links, we may earn a small commission. '
    '<a href="/about">Learn more</a></p>'
)
SECTION = "<h2>Inside the studio</h2>"
LABEL = "<p>Affiliate disclosure</p>"
LINK_INFO = (
    "<p>We use affiliate links. If you shop through our links, we may receive a commission.</p>"
)
SOCIAL = '<p>Share</p><p><a href="/a">First</a> <a href="/b">Second</a></p>'


class CommissionPanelTests(unittest.TestCase):
    def test_labeled_intro_and_sharing_controls_are_reviewed_together(self):
        for tag in ("main", "article"):
            html = LABEL + LINK_INFO + SOCIAL + REPORT
            result = examine(html, tag)
            self.assertEqual(result.text, examine(REPORT, tag).text)
            self.assertEqual([d.reasons for d in messages(result)], [("article_promotion",), ("article_share",)])
            self.assertEqual([d.action for d in messages(result)], ["review", "review"])
            self.assertEqual(result.decisions[0].reasons, ("detached_from_body",))
            self.assertEqual(result.decisions[3].reasons, ("link_collection",))
            markup = f"<{tag}>{html}</{tag}>"
            self.assertEqual(comparison_decisions(markup, "html")[2], result.decisions)
            self.assertFalse(messages(filter_document(markup, input_format="html")))

    def test_the_label_and_distinct_sharing_options_are_required(self):
        for before, after in [
            ("", SOCIAL), ("<p>Example</p>", SOCIAL), (LABEL, ""),
            (LABEL, SOCIAL.replace("Share", "Results")),
            (LABEL, SOCIAL.replace("Second", "First")),
            (LABEL, SOCIAL.replace('<a href="/a">First</a>', "First")),
            (LABEL, SOCIAL.replace("Share", "<code>Share</code>")),
            (LABEL, "</article><article>" + SOCIAL),
        ]:
            with self.subTest(before=before, after=after):
                self.assertFalse(messages(examine(before + LINK_INFO + after + REPORT)))
        self.assertFalse(messages(examine(LABEL + LINK_INFO + SOCIAL + INTRO)))

    def test_standalone_commission_before_a_new_section(self):
        for headings in (SECTION, SECTION + "<h3>At the table</h3>"):
            source = INTRO + DEAL_LINK + DEAL_NOTE + headings + BODY
            result = examine(source, preserve_math=True, review_noise=True, review_repeats=True)
            self.assertEqual(result.text, examine(INTRO + headings + BODY).text)
            d, = messages(result)
            self.assertEqual((d.action, d.reasons), ("review", ("article_promotion",)))
            self.assertIn("small commission", d.block.text)
            self.assertFalse(d.kept_text)
            self.assertFalse(messages(filter_document("<article>" + source + "</article>", input_format="html")))

    def test_button_and_section_must_agree_with_independent_prose(self):
        for left, right in [
            (INTRO, SECTION + BODY), (INTRO + DEAL_LINK, BODY),
            (DEAL_LINK, SECTION + BODY), (INTRO + DEAL_LINK, SECTION + INTRO),
            (INTRO + DEAL_LINK, SECTION + "<h3>Room</h3><h4>Desk</h4>" + BODY),
            (INTRO + DEAL_LINK.replace("Read more", "Read the paper"), SECTION + BODY),
            (INTRO + DEAL_LINK.replace("Read more", "<code>Read more</code>"), SECTION + BODY),
            (INTRO + DEAL_LINK, SECTION.replace("Inside the studio", '<a href="/">Topics</a>') + BODY),
            (INTRO + DEAL_LINK, "</article><article>" + SECTION + BODY),
        ]:
            with self.subTest(left=left, right=right):
                self.assertFalse(messages(examine(left + DEAL_NOTE + right)))

    def test_numerical_or_editorial_claims_are_not_promotional_text(self):
        for change in (
            "may not", "may never", "may independently", "may pay tax and", "may <code>also</code>",
            "may, if costs exceed 5%,", "may (see terms@example.org)",
        ):
            for mask in (True, False):
                for source in (LABEL + LINK_INFO + SOCIAL + REPORT,
                               INTRO + DEAL_LINK + DEAL_NOTE + SECTION + BODY):
                    with self.subTest(change=change, mask=mask):
                        result = examine(source.replace("may", change), mask_contacts=mask)
                        self.assertFalse(messages(result))
        for extra in (" We choose these products independently.", " The rate is 4%.", " There is no fee."):
            text = LINK_INFO.replace("</p>", extra + "</p>")
            self.assertFalse(messages(examine(LABEL + text + SOCIAL + REPORT)))

    def test_quotation_and_literal_markup_survive(self):
        for template in ("<blockquote>{}</blockquote>", "<p>“{}”</p>", "<p><code>{}</code></p>"):
            for note, left, right in ((LINK_INFO, LABEL, SOCIAL + REPORT),
                                      (DEAL_NOTE, INTRO + DEAL_LINK, SECTION + BODY)):
                source = left + template.format(note[3:-4]) + right
                self.assertFalse(messages(examine(source)))

    def test_turkish_notices_use_the_same_structural_checks(self):
        opening = (
            "<p>Komisyon bildirimi</p><p>Yazılarımızda ortaklık bağlantıları kullanıyoruz. "
            "Bu bağlantılar üzerinden alışveriş yaparsanız komisyon alabiliriz.</p>"
        )
        middle = (
            '<p>Not: Bu bağlantılar üzerinden alışveriş yaparsanız komisyon alabiliriz. '
            '<a href="/details">Ayrıntılar</a></p>'
        )
        share = SOCIAL.replace("Share", "Paylaş")
        # A shorter note is removed, as a promotion or as outside the selected body.
        original = examine(opening + share + REPORT)
        self.assertEqual(original.text, examine(REPORT).text)
        self.assertIn(original.decisions[1].reasons, {("detached_from_body",), ("article_promotion",)})
        extended = opening.replace("Yazılarımızda", "Yazılarımızda bazen").replace("komisyon", "küçük bir komisyon")
        self.assertEqual(len(messages(examine(extended + share + REPORT))), 2)
        source = INTRO + DEAL_LINK.replace("Read more", "Daha fazla bilgi") + middle + SECTION + BODY
        self.assertEqual(len(messages(examine(source))), 1)
        self.assertFalse(messages(examine(source.replace("alabiliriz", "alamayız"))))

    def test_record_the_complete_disclosure_with_its_conditions(self):
        notice = LINK_INFO.replace(
            "commission.",
            "commission at no extra cost to you. By using this site, you accept our terms and privacy policy.",
        )
        result = examine(LABEL + notice + SOCIAL + REPORT)
        message, _ = messages(result)
        self.assertEqual(message.block.text, notice[3:-4])
        self.assertNotIn("our terms", result.text)
        extra = notice.replace("our terms", "our revised terms from 2025")
        self.assertFalse(messages(examine(LABEL + extra + SOCIAL + REPORT)))

    def test_another_matching_button_does_not_hide_a_comparison(self):
        second = DEAL_LINK.replace("Read more", "Learn more") + DEAL_NOTE.replace("small ", "")
        example = INTRO + DEAL_LINK + DEAL_NOTE + SECTION + BODY + second
        example += "<h2>Details</h2><p>The artists visited the schools to show their tools and plans.</p>"
        self.assertFalse(messages(examine(example)))
