"""An ordered procedure can reuse another procedure's opening and closing steps."""

from dataclasses import replace
import unittest

from klaryon import filter_document
from klaryon.html import extract_html


FIRST = "<p>When one copy of the map is ready for the visitors, the guide takes these steps:</p>"
SECOND = "<p>When the visitors bring a map back to the front desk, the guide follows these steps:</p>"
AFTER = "<p>The visitors use their copies to find the path through the woods and across the valley.</p>"
END = "<p>The staff can then check the maps and replace the ones that were damaged in the rain.</p>"
LEND = ("Find the map", "Record the loan", "File the receipt")
RETURN = ("Find the map", "Record the return", "File the receipt")


def listing(items, tag="ol"):
    return f"<{tag}>" + "".join(f"<li>{step}</li>" for step in items) + f"</{tag}>"


def source(second=listing(RETURN), first=listing(LEND), tag="article"):
    return f"<{tag}>{FIRST}{first}{AFTER}{SECOND}{second}{END}</{tag}>"


def repeated(html, **options):
    result = filter_document(html, input_format="html", article_body=True, **options)
    return [d.kept_text for d in result.decisions if d.reasons == ("article_step",)]


class ArticleStepTests(unittest.TestCase):
    def test_different_procedures_keep_their_common_steps(self):
        for tag in ("article", "main"):
            for step in ("Record the return", "<strong>Record</strong> the return"):
                html = source(tag=tag).replace(RETURN[1], step)
                plain = extract_html(html)
                annotated = extract_html(html, article_body=True)
                self.assertEqual([replace(b, article=None) for b in annotated], plain)
                self.assertEqual(repeated(html), [RETURN[0], RETURN[2]])
                actual = filter_document(html, input_format="html", mode="english", article_body=True,
                                         review_repeats=True, review_noise=True)
                self.assertEqual([d.kept_text for d in actual.decisions if d.block.kind == "list"],
                                 list(LEND + RETURN))
                general = filter_document(html, input_format="html")
                self.assertEqual([d.reasons for d in general.decisions].count(("block_copy",)), 2)

    def test_long_words_in_a_procedure_introduction(self):
        first = "<p>Several experienced photographers recommend the following adjustments before recording:</p>"
        second = "<p>Experienced photographers suggest the following adjustments before editing:</p>"
        one, two = ("Prepare", "Record", "Save"), ("Prepare", "Edit", "Save")
        html = source(listing(two), listing(one)).replace(FIRST, first).replace(SECOND, second)
        result = filter_document(html, input_format="html", article_body=True)
        self.assertEqual([d.reasons for d in result.decisions].count(("article_instruction",)), 2)
        self.assertTrue(all(d.action == "keep" for d in result.decisions))
        self.assertEqual(repeated(html), ["Prepare", "Save"])

    def test_shared_middle_items_and_optional_end_tags(self):
        one = (LEND[0], "Check the cover", *LEND[1:])
        two = (RETURN[0], "Check the cover", *RETURN[1:])
        html = source(listing(two), listing(one)).replace("</li>", "")
        self.assertEqual(repeated(html), [one[0], one[1], one[-1]])

    def test_same_list_or_same_context_does_not_override_duplicates(self):
        for html in (
            source(listing(LEND)), source().replace(SECOND, FIRST),
            source(listing((LEND[0], LEND[1].upper(), LEND[-1]))),
            source(listing((*RETURN[:-1], RETURN[1], RETURN[-1]))),
            source(listing(("Check availability", *RETURN[1:]))),
            source(listing((*RETURN[:2], "Go back"))), source(listing(RETURN[:2])),
            source().replace(SECOND, "<p>Again:</p>"), source().replace(FIRST, FIRST.replace(":", ".")),
            source().replace(AFTER, ""), source().replace(END, "<p>That's all.</p>"),
            source(tag="div"), source(tag="aside"), source().replace(SECOND, "</article><article>" + SECOND),
            source().replace(SECOND, "<section>" + SECOND).replace(END, END + "</section>"),
            source().replace(END, "<aside>" + END + "</aside>"),
        ):
            with self.subTest(html=html):
                self.assertEqual(repeated(html), [])
        copy = source().replace("</article>", SECOND.replace("map", "book") + listing(RETURN) + END + "</article>")
        self.assertEqual(repeated(copy), [RETURN[0], RETURN[-1]])

    def test_skip_non_procedural_markup_and_mixed_content(self):
        menu = listing(RETURN)
        for second in (
            listing(RETURN, "ul"), menu.replace("<ol>", '<ol role="menu">'),
            menu.replace("<ol>", "<ol reversed>"), menu.replace("<ol>", '<ol start="4">'),
            menu.replace("<li>", '<li value="4">', 1), menu.replace("<li>", '<li role="button">', 1),
            menu.replace("<li>", '<li hidden>Extra</li><li>', 1),
            menu.replace("<li>", '<li class="newsletter">', 1),
            menu.replace("Record", "<button>Record</button>"), menu.replace("Record", "<q>Record</q>"),
            menu.replace("Record", '<a href="/desk">Record</a>'),
            menu.replace("Record", "Record<br><br>Confirm"), menu.replace("Record", "Record<ul><li>Fee</li></ul>"),
            menu.replace("Record", "<p>Record</p>"), menu.replace("</ol>", ""),
        ):
            with self.subTest(second=second):
                self.assertEqual(repeated(source(second)), [])

    def test_preserve_contact_checks_and_interface_rules(self):
        for mid in ("Send to desk@maps.example", "Take 12", "Do not proceed", "Subscribe now",
                    "Click here", "a b c d e f g h i", "See https://maps.example", "A" * 81):
            html = source().replace(RETURN[1], mid)
            for masking in (True, False):
                self.assertEqual(repeated(html, mask_contacts=masking), [])
        for html in (source().replace("front desk", "desk@maps.example"),
                     source().replace("visitors", "<q>visitors</q>"),
                     source().replace("map is ready", '<a href="/map">map is ready</a>')):
            self.assertEqual(repeated(html, mask_contacts=False), [])

    def test_do_not_recover_lists_outside_the_selected_body(self):
        barrier = "<nav><p>Pick a section</p></nav>" * 24
        body = "".join(f"<p>The village contains a small park with several tall trees around pond {i}.</p>"
                       for i in range(30))
        self.assertEqual(repeated(source() + barrier + "<article>" + body + "</article>"), [])
