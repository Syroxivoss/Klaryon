"""Recovery of short paired labels in separate, supported comparisons."""

import unittest

from klaryon import filter_document
from klaryon.quality import comparison_decisions


SITES = ("Cedar", "Pine", "Maple")
LEAD = "<p>Biologists examined how three different forest sites responded to a sudden change in rainfall.</p>"
END = "<p>The team will repeat its field surveys after the spring rains have replenished the water table.</p>"


def page(parts, area="article"):
    return f"<{area}><h1>Comparing forest soils</h1>{LEAD}{''.join(parts)}{END}</{area}>"


def methods(site):
    return (f"<h2>{site} valley</h2>"
            f"<h4>Before:</h4><p>The {site} soil was too dry for germination.</p>"
            f"<h4>After:</h4><p>Seedlings now grow freely in the {site} test plot.</p>")


def lists(site, label="<h4>{}</h4>"):
    return (f"<p>The new samples from {site} valley revealed changes in the balance of nutrients below the trees.</p>"
            f"{label.format('Increases')}<ul><li>{site} leaf litter</li><li>{site} root length</li></ul>"
            f"{label.format('Decreases')}<ul><li>{site} soil acidity</li><li>{site} seed loss</li></ul>")


def survey(site, number):
    return (f"<h2>{number}. {site} forest</h2>"
            f"<p>The {site} field station has collected rainfall records every day since the local park opened.</p>"
            "<p><strong>Sample results</strong></p>" + lists(site, "<p><strong>{}</strong></p>")
            + f"<p><strong>Outlook</strong></p><p>Older trees near the {site} river should recover in time for the first hard frost of the winter.</p>")


def recovered(source):
    doc = filter_document(source, input_format="html", article_body=True)
    return [d.block.text for d in doc.decisions if d.reasons == ("comparison_label",)]


class ComparisonTests(unittest.TestCase):
    def test_two_methods_are_retained_in_order(self):
        for area in ("article", "main"):
            source = page(map(methods, SITES), area)
            self.assertEqual(recovered(source), ["Before:", "After:"] * 2)
            baseline, ordinary, article = comparison_decisions(source, "html")
            self.assertEqual(filter_document(source, input_format="html", article_body=True).decisions, article)
            for other in (baseline, ordinary):
                self.assertFalse(any("comparison_label" in d.reasons for d in other))
            self.assertEqual(filter_document(source, input_format="html").decisions, ordinary)
            for d in article:
                if "comparison_label" in d.reasons:
                    self.assertEqual(d.action, "keep")
                    self.assertIn("contrasting_details", d.evidence)
                    self.assertEqual(d.kept_text, d.block.text)

    def test_lists_can_be_in_separate_containers(self):
        for label in ("<h3>{}</h3>", "<h5>{}</h5>", "<p><strong>{}</strong></p>", "<p><b>{}</b></p>"):
            source = page(f"<section>{lists(s, label)}</section>" for s in SITES)
            with self.subTest(label=label):
                self.assertEqual(recovered(source), ["Increases", "Decreases"] * 2)

    def test_bold_comparison_with_own_context(self):
        source = page(survey(s, i) for i, s in enumerate(SITES, 1))
        self.assertEqual(recovered(source), ["Sample results", "Increases", "Decreases", "Outlook"] * 2)

    def test_titles_and_both_views_must_vary(self):
        for part in (methods, lists):
            with self.subTest(part=part.__name__):
                self.assertFalse(recovered(page(map(part, SITES[:2]))))
                self.assertFalse(recovered(page(part(str(i)) for i in range(3))))
                self.assertFalse(recovered(page(map(part, SITES), "body")))
        for transform in (
            lambda p, s: p.replace(s + " valley", "Open valley"),
            lambda p, s: p.replace(s + " soil", "open soil"),
            lambda p, s: p.replace(s + " test", "open test"),
            lambda p, s: p.replace("After:", "Before:"),
            lambda p, s: p.replace("<h4>After:</h4>", "<h5>After:</h5>"),
            lambda p, s: p.replace("<h4>After:</h4>", "<div><h4>After:</h4></div>"),
            lambda p, s: p + "<h4>Later:</h4><p>Rainfall increased again next week.</p>",
        ):
            self.assertFalse(recovered(page(transform(methods(s), s) for s in SITES)))

    def test_different_heading_depths_do_not_form_one_series(self):
        parts = [methods(s) for s in SITES]
        parts[-1] = parts[-1].replace("h4>", "h5>")
        self.assertFalse(recovered(page(parts)))

    def test_unrelated_content_and_calls_to_action_do_not_supply_labels(self):
        for label in ("<p>{}</p>", "<h3><a href='/x'>{}</a></h3>", "<p>Only <b>{}</b></p>",
                      "<p role='button'><strong>{}</strong></p>", "<h4>Subscribe {}</h4>",
                      "<h4>Click here {}</h4>", "<h4>Contact {}@example.com</h4>",
                      "<h4>Free trial {}</h4>", "<p><strong>{}</strong><input></p>"):
            with self.subTest(label=label):
                self.assertFalse(recovered(page(lists(s, label) for s in SITES)))
        for box in ("nav", "footer", "aside", "form"):
            self.assertFalse(recovered(page(f"<{box}>{lists(s)}</{box}>" for s in SITES)))

    def test_require_plain_closed_unlinked_lists(self):
        for old, new in (
            ("<ul>", "<ol>"), ("<ul>", "<ul role='menu'>"), ("<li>", "<li onclick='go()'>"),
            ("<li>", "<li role='option'>"), ("<li>", "<li><img src='map.jpg'>"),
            ("<li>", "<li><input>"), ("<li>", "<li><a href='/x'>Station</a>"),
            ("</li></ul>", "</li><li hidden>Old map</li></ul>"),
            ("</li></ul>", "</li><li><ul><li>More</li></ul></li></ul>"),
            ("<ul>", "<div><ul>"), ("</ul>", ""), ("<h4>", "<h4 role='button'>"),
        ):
            with self.subTest(change=(old, new)):
                self.assertFalse(recovered(page(lists(s).replace(old, new) for s in SITES)))

    def test_duplicate_list_items_stay_discarded(self):
        source = page(lists(s).replace(" leaf litter</li>", " leaf litter</li><li>Topsoil moisture</li>")
                      for s in SITES)
        self.assertEqual(recovered(source), ["Increases", "Decreases"] * 2)
        doc = filter_document(source, input_format="html", article_body=True)
        self.assertEqual(doc.text.count("Topsoil moisture"), 1)
        self.assertEqual(sum(d.reasons == ("block_copy",) for d in doc.decisions), 2)

    def test_context_and_both_lists_must_have_independent_evidence(self):
        for transform in (
            lambda p, s: p.replace("from " + s, "from another"),
            lambda p, s: p.replace(s + " soil", "Surface soil"),
            lambda p, s: p.replace(s + " root", "Total root"),
            lambda p, s: p.replace("Increases", "Decreases"),
            lambda p, s: p.replace("<h4>Increases</h4>", "<h5>Increases</h5>"),
            lambda p, s: p.replace("<h4>Decreases</h4>", "<p><b>Decreases</b></p>"),
            lambda p, s: p + f"<h4>Notes</h4><ul><li>{s} blossoms</li><li>{s} leaves</li></ul>",
        ):
            self.assertFalse(recovered(page(transform(lists(s), s) for s in SITES)))

    def test_extra_labels_depend_on_their_own_description(self):
        source = page(survey(s, i).replace(s + " river", str(i) + " river")
                      for i, s in enumerate(SITES, 1))
        self.assertEqual(recovered(source), ["Increases", "Decreases"] * 2)
        source = page(survey(s, i).replace(s + " forest", "Research plot")
                      for i, s in enumerate(SITES, 1))
        self.assertEqual(recovered(source), ["Increases", "Decreases"] * 2)
