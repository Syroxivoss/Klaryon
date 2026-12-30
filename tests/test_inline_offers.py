"""Check explicit promotion panels with separate links, buttons and visible forms."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


LEAD = (
    "<p>The team checked water levels for six months before asking local residents to share their observations.</p>"
    "<p>Engineers did not raise the height of the dam because the expected increase was less than two metres.</p>"
)
END = (
    "<h2>What happens next</h2>"
    "<p>Several footpaths will reopen when the surveyors complete the last section along the southern bank.</p>"
)
PITCH = "<h3>Build your first map</h3><p>Use our templates to finish your report before the meeting.</p>"
LINK = '<a href="/private-example">Sign up for free</a>'
CARD = '<div class="inline-cta">' + PITCH + LINK + "</div>"
TRIAL = (
    '<section class="CallToActionBox_content">'
    '<p>Try our reporting tool to compare your daily measurements with all previous months.</p>'
    '<form><input type="text"><button type="submit">Start free trial</button>'
    '<p>By using our site you agree to the <a href="/t">Terms of use</a> and '
    '<a href="/p">Privacy policy</a>.</p></form></section>'
)
DEMO = (
    '<div class="demo-form"><h3>Get your team started</h3>'
    '<ul><li>Save time</li><li>Use your own records</li><li>Create charts together</li></ul>'
    '<h3>Project lead</h3><p><q>We have saved 15 days of work since we started using this tool.</q></p>'
    '<form><p>Reach us</p><input type="text"><input type="email">'
    '<button type="submit">Book your free demo</button><a href="/faq">More details</a></form>'
    '<footer>Service terms apply</footer></div>'
)


def doc(box, *, lead=LEAD):
    return "<article>" + lead + box + END + "</article>"


def read(box, **options):
    return filter_document(doc(box), input_format="html", article_body=True, **options)


def offers(result):
    return [d for d in result.decisions if d.reasons == ("article_promotion",)
            and "article_promotion_group" in d.evidence]



class InlineOfferTests(unittest.TestCase):
    def test_bounded_cards_never_swallow_the_conclusion(self):
        for box in (CARD, CARD.replace(LINK, "<button>Get <b>Started</b></button>")):
            with self.subTest(box=box):
                result = read(box)
                self.assertEqual(result.decisions[2].block.article.box, ("inline_offer", 3))
                self.assertEqual([d.action for d in offers(result)[:2]], ["review", "review"])
                self.assertNotIn("Build your", result.text)
                self.assertIn("did not raise", result.text)
                self.assertIn("What happens next", result.text)
                self.assertIn("footpaths", result.text)
                self.assertNotIn("private-example", repr(result))
                self.assertEqual(comparison_decisions(doc(box), "html")[2], result.decisions)

    def test_single_line_needs_the_final_action_inside_the_link(self):
        line = '<div class="cta"><p>Looking for a faster way to publish? <a href="/go">Learn more ❯</a></p></div>'
        self.assertEqual(len(offers(read(line))), 1)
        for other in (
            line.replace(" ❯", ""),
            line.replace("Looking", "Our team is looking"),
            line.replace("Looking", '<a href="/other">Looking</a>'),
            line.replace('publish? <a href="/go">Learn more', '<a href="/go">publish?</a> Learn more'),
            line.replace('</a>', '</a> Learn more ❯'),
        ):
            with self.subTest(line=other):
                self.assertFalse(offers(read(other)))

    def test_labeled_trial_requires_both_terms_and_privacy(self):
        r = read(TRIAL)
        self.assertEqual([d.block.text[:3] for d in offers(r)], ["Try"])
        self.assertEqual([d.reasons for d in r.decisions[3:5]], [("navigation",)] * 2)
        self.assertIn("footpaths", r.text)
        for bad in ("Terms of use", "Privacy policy", "Start free trial", '<input type="text">'):
            self.assertFalse(offers(read(TRIAL.replace(bad, ""))))

    def test_form_controls_belong_to_the_same_visible_form(self):
        for box in (
            TRIAL.replace("<form>", "<form hidden>"),
            TRIAL.replace('<input type="text">', '<input type="hidden">'),
            TRIAL.replace('<input type="text">', '<input type="checkbox">'),
            TRIAL.replace('<form><input type="text">', '<input type="text"><form>'),
            TRIAL.replace("<input", '<input form="unrelated"'),
            TRIAL.replace("<button", "<button disabled"),
            TRIAL.replace("</form>", "</form><form></form>"),
            TRIAL.replace("<form>", "<form><fieldset disabled>").replace("</form>", "</fieldset></form>"),
            TRIAL.replace("</button>", ""),
            TRIAL.replace("Start free trial", "Why Start free trial is ambiguous"),
            TRIAL.replace("Start free trial", "Start free trial<span> is an example</span>"),
        ):
            with self.subTest(box=box):
                self.assertFalse(offers(read(box)))

    def test_demo_keeps_the_whole_attributed_testimonial_for_review(self):
        for label in ("Book your free demo", "Book <em>your</em> free demo", "Ücretsiz demo talep et"):
            source = doc(DEMO.replace("Book your free demo", label).replace("<input", '<input value="test-only"'))
            r = filter_document(source, input_format="html", article_body=True)
            self.assertEqual(len(offers(r)), 6)
            self.assertEqual(offers(r)[-2].block.text, "Project lead")
            self.assertIn("15 days", offers(r)[-1].block.text)
            self.assertIn("footpaths", r.text)
            self.assertNotIn("test-only", repr(r))
            self.assertNotIn("More details", r.text)
            self.assertEqual(comparison_decisions(source, "html")[2], r.decisions)

    def test_demo_requires_benefits_and_booking_control(self):
        for box in (
            DEMO.replace("Book your free demo", "Download a sample"),
            DEMO.replace("Book your free demo", "About <em>Book your free demo</em>"),
            DEMO.replace("Book your free demo", "Book your free demo" + " " * 100),
            DEMO.replace('<input type="email">', ""),
            DEMO.replace("<li>Use your own records</li><li>Create charts together</li>", ""),
            DEMO.replace("<q>", "<code>").replace("</q>", "</code>"),
            DEMO.replace("<q>", "").replace("</q>", ""),
            DEMO.replace("We have", "<q>We</q> have"),
            DEMO.replace("<q>", "<q></q>").replace("tool.</q>", "tool."),
            DEMO.replace("Project lead", "About the project " * 6),
            DEMO.replace("<h3>Project lead</h3>", ""),
            DEMO.replace("<form>", "<p>More detail</p><p>What happened next</p><form>"),
        ):
            with self.subTest(box=box):
                self.assertFalse(offers(read(box)))

    def test_reject_unavailable_or_multiple_actions(self):
        for alt in (
            '<a href="#here">', '<a href="">', '<a>', '<a href="mailto:office@example.org">',
            '<a download href="/path">', '<a aria-hidden="true" href="/path">',
            '<a onclick="return false" href="/path">', '<a href="not a url">',
            '<a href="/path" aria-disabled="true">', '<a href="/path" rel="sponsored">',
        ):
            with self.subTest(tag=alt):
                self.assertFalse(offers(read(CARD.replace('<a href="/private-example">', alt))))
        self.assertFalse(offers(read(CARD.replace(LINK, LINK * 2))))
        self.assertFalse(offers(read(CARD.replace(LINK, LINK + "<button>Get Started</button>"))))

    def test_an_article_must_have_independent_support(self):
        for first in ("", LEAD.split("</p>")[0] + "</p>"):
            source = "<article>" + first + CARD + "</article>"
            self.assertFalse(offers(filter_document(source, input_format="html", article_body=True)))
        lead = LEAD.replace("metres.", "metres:")
        self.assertFalse(offers(filter_document(doc(CARD, lead=lead), input_format="html", article_body=True)))

    def test_no_action_on_ordinary_examples_or_measured_findings(self):
        for sentence in (
            "The claim is a quotation from the first chapter of the quarterly report.",
            "Use this with care. The trial did not have the expected effect on the local river.",
            "Use durable parts. Only 15 of them were replaced during the winter months.",
            "Use <kbd>enter</kbd> after confirming the format of the previous entry.",
            "Use <q>Get started</q> only as a label in this example.",
            "Use the contact address team@example.org to comment on the proposal.",
            "Hemen başlayın. Son araştırmada artış olmadı.",
        ):
            with self.subTest(sentence=sentence):
                source = CARD.replace(PITCH, "<h3>Methods</h3><p>" + sentence + "</p>")
                self.assertFalse(offers(read(source)))

    def test_unmarked_and_malformed_boxes_do_not_qualify(self):
        for box in (
            CARD.replace("inline-cta", "article"),
            CARD.replace("inline-cta", "tacta"),
            CARD.replace("inline-cta", "cta" + "-x" * 520),
            CARD.replace("<div ", "<div inert "),
            CARD.replace("<div ", '<div role="note" '),
            CARD.replace("</div>", ""),
            CARD.replace(LINK, "<section>" + LINK),
            CARD.replace(LINK, "<p>Another paragraph here.</p>" + LINK),
            CARD.replace("Sign up for free", "Chapter one"),
            CARD.replace("Sign up for free", "Learn more").replace("Build your first map", "Chapter two"),
        ):
            with self.subTest(box=box):
                self.assertFalse(offers(read(box)))

    def test_real_action_in_several_languages(self):
        for pitch, label in (
            ("Ücretsiz haritanızı oluşturun", "Hemen başla"),
            ("Prueba nuestro servicio", "Prueba gratis"),
            ("Essayez notre service", "Essayer gratuitement"),
        ):
            box = CARD.replace(PITCH, "<h3>" + pitch + "</h3>").replace("Sign up for free", label)
            self.assertEqual(offers(read(box))[0].block.text, pitch)

    def test_default_reader_does_not_apply_article_rules(self):
        for box in (CARD, DEMO, TRIAL):
            result = filter_document(doc(box), input_format="html")
            self.assertFalse(offers(result))
            self.assertTrue(all(d.block.article is None for d in result.decisions))

    def test_independent_neighbors_and_overlapping_labels(self):
        nested = '<div class="call-to-action">' + CARD + "</div>"
        self.assertEqual(len(offers(read(nested))), 2)
        r = read(CARD + TRIAL + DEMO)
        self.assertEqual(len(offers(r)), 9)
        self.assertIn("footpaths", r.text)
