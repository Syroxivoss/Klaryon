"""Keep the names of linked glossary terms next to their explanations."""

import unittest

from klaryon import filter_document
from klaryon.html import extract_html


INTRO = "<p>We can study the climate of an entire region by measuring conditions at regular intervals.</p>"
ENDING = "<p>In the next exercise we will decide which instruments to use at each sampling station.</p>"
ENTRIES = (
    ("Air temperature", "The temperature reading describes the thermal state of the air around the sensor."),
    ("Dew point", "Condensation starts at this temperature."),
    ("Relative humidity", "A percentage describes the ratio of water vapour pressure to saturation vapour pressure."),
)
LINK = 'class="reference internal"'


def glossary(entries=ENTRIES, *, linked=LINK, group="", paragraph=True):
    rows = []
    for n, (name, note) in enumerate(entries):
        rows.append(f'<dt><a {linked} href="../manual.html#private-key-{n}"><span>{name}</span></a></dt>')
        note = "<p>" + note + "</p>" if paragraph else note
        rows.append(f"<dd>{note}</dd>")
    return f"<dl{group}>" + "".join(rows) + "</dl>"


def page(value, tag="main"):
    return f"<{tag}>{INTRO}{value}{ENDING}</{tag}>"


def terms(source, **opts):
    result = filter_document(source, input_format="html", article_body=True, **opts)
    return [d.kept_text for d in result.decisions if d.reasons == ("definition_term",)]


class LinkedDefinitions(unittest.TestCase):
    def test_retain_each_term_directly_before_its_explanation(self):
        for tag in ("main", "article"):
            for paragraph in (True, False):
                for linked, group in ((LINK, ""), ('class="xref"', ""), ("", ' class="glossary"')):
                    source = page(glossary(paragraph=paragraph, linked=linked, group=group), tag)
                    self.assertEqual(terms(source), [k for k, _ in ENTRIES])
                    result = filter_document(source, input_format="html", article_body=True)
                    self.assertEqual([d.kept_text for d in result.decisions[1:-1]],
                                     [item for pair in ENTRIES for item in pair])
                    self.assertNotIn("private-key", repr(extract_html(source, article_body=True)))
                    self.assertEqual(sum("definition_group" in d.evidence for d in result.decisions), 3)

    def test_mixed_inline_markup_is_allowed(self):
        group = glossary().replace("Condensation", '<a href="terms#cooling"><code>Cooling</code></a>')
        value = "<pre><code>read()</code></pre><p>See also</p>" + group + "<h3>Preparation</h3>"
        for opts in ({}, {"mode": "english"}, {"review_noise": True}, {"review_repeats": True}):
            self.assertEqual(terms(page(value), **opts), [k for k, _ in ENTRIES])

    def test_no_obsolete_label_when_explanation_is_a_copy(self):
        page_with_copy = page(f"<ul><li>{ENTRIES[1][1]}</li></ul>" + glossary())
        self.assertEqual(terms(page_with_copy), [ENTRIES[0][0], ENTRIES[2][0]])

    def test_context_and_complete_group_required(self):
        group = glossary()
        for source in (INTRO + group + ENDING, page(group, "aside"), page(group, "nav"),
                       "<article>" + INTRO + group + INTRO + "</article>",
                       page("<aside>" + group + "</aside>"), page(f'<div class="promotion">{group}</div>'),
                       "<main>" + group + ENDING + "</main>", page(group.replace("</dl>", "")),
                       page(glossary(ENTRIES[:2])), page(glossary(ENTRIES * 2)),
                       page(group.replace("<dd>", "<dd><p>Extra paragraph.</p>", 1)),
                       page(group.replace("</dt>", "</dt><dt>Extra</dt>", 1))):
            with self.subTest(source=source):
                self.assertFalse(terms(source))

    def test_navigation_contacts_promotions_and_unmarked_links(self):
        group = glossary()
        for original, replacement in (
            (LINK, ""), (LINK, 'class="internal"'), ("<dl", '<dl role="menu"'),
            ("../manual.html#", "https://example.org/#"), ("#private-key-", "?id="),
            ("private-key-1", "private-key-0"), ("#private-key-1", "#"),
            (LINK, LINK + ' target="_blank"'), (LINK, LINK + ' rel="sponsored"'),
            ("<dd>", "<dd><img>"), ("<span>", "<span hidden>"),
            ("</span>", '</span></a><a href="#another" class="xref">item'),
            ("Dew point", "Read more"), ("Condensation", "Subscribe to our newsletter"),
            ("Dew point", "editor@example.org"), ("Condensation", "Email editor@example.org"),
            ("Condensation starts at this temperature.", "Unknown"),
        ):
            with self.subTest(replacement=replacement):
                self.assertFalse(terms(page(group.replace(original, replacement, 1))))
                self.assertFalse(terms(page(group.replace(original, replacement, 1)), mask_contacts=False))

    def test_maximum_number_of_pairs_and_ordinary_mode(self):
        entries = [(f"Reading {n}", f"The observation at position {n} comes from a different set of instruments.")
                   for n in range(13)]
        self.assertEqual(len(terms(page(glossary(entries[:12])))), 12)
        self.assertFalse(terms(page(glossary(entries))))
        general = filter_document(page(glossary()), input_format="html")
        self.assertEqual(sum(d.reasons == ("linked_structure",) for d in general.decisions), 3)
