"""Keep short summaries and associate repeated comparisons with the full section."""

import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.decisions import summarize_decisions
from klaryon.pipeline import run
from klaryon.preview import build_preview
from klaryon.quality import comparison_decisions
from klaryon.report import build_report
from klaryon.review import _entry, build_review
from klaryon.verify import verify_run


SITES = ("Cedar", "Pine", "Maple")
LEAD = "<p>Biologists compared several forest sites after a sudden change in rainfall across the valley.</p>"
END = "<p>The researchers will return in the spring to assess the effects of the snowfall on the forest.</p>"


def summary(site):
    return f"The {site} crews did not count the 15 young seedlings planted in the nursery last October."


def facts(site):
    return (f"<h4>Rising</h4><ul><li>{site} root length</li><li>{site} nest counts</li>"
            f"<li>Surface moisture</li></ul><h4>Falling</h4>"
            f"<ul><li>{site} soil acidity</li><li>{site} winter losses</li></ul>")


def card(site, label="Read More"):
    return (f"<section><h2>{site} forest</h2><p>{summary(site)} "
            f'<a href="#local-{site}">{label}</a></p>{facts(site)}</section>')


def section(site):
    return (f'<section id="local-{site}"><h2>{site} forest</h2>'
            f"<p>The observations of {site} wildlife show how rain affects the availability of food in autumn.</p>"
            f"<p>The crew at {site} recorded unusual changes in soil moisture near the river during the summer.</p>"
            + facts(site) + "</section>")


def page(sites=SITES, *, top=card, bottom=section, area="article"):
    return (f"<{area}>{LEAD}" + "".join(map(top, sites)) + "".join(map(bottom, sites)) + f"{END}</{area}>")


def read(source, **kwargs):
    return filter_document(source, input_format="html", article_body=True, **kwargs)


def matches(doc, reason):
    return [d for d in doc.decisions if d.reasons == (reason,)]


class LinkedComparisonTests(unittest.TestCase):
    def test_keep_summary_and_put_shared_properties_in_each_full_section(self):
        for region in ("main", "article"):
            html = page(area=region)
            doc = read(html)
            self.assertEqual(len(matches(doc, "comparison_detail")), 24)
            self.assertEqual(len(matches(doc, "article_preview")), 19)
            self.assertNotIn("Read More", doc.text)
            self.assertEqual(doc.text.count("Surface moisture"), 3)
            self.assertEqual(doc.text.count("Rising"), 3)
            for name in SITES:
                self.assertEqual(doc.text.count(summary(name)), 1)
                self.assertEqual(doc.text.count(name + " root length"), 1)
                self.assertEqual(doc.text.count(name + " forest"), 2)
                self.assertLess(doc.text.index("crew at " + name), doc.text.index(name + " root length"))
            self.assertLess(doc.text.index(summary("Maple")), doc.text.index("Rising"))
            base, ordinary, article = comparison_decisions(html, "html")
            self.assertEqual(article, doc.decisions)
            self.assertEqual(filter_document(html, input_format="html").decisions, ordinary)
            for other in (base, ordinary):
                self.assertFalse(any("matching_lists" in d.evidence or d.review_spans for d in other))

    def test_reading_link_offsets_refer_to_the_normalized_text(self):
        for label in ("Read More", "Continue reading", "Devamını oku", "Leer más",
                      "Lire la suite", "Weiterlesen", "Leggi di più", "Leia mais"):
            doc = read(page(top=lambda s: card(s, "  " + label.replace(" ", " \n ") + "  ")))
            cropped = matches(doc, "continuation_prompt")
            self.assertEqual(len(cropped), 3, label)
            for d, site in zip(cropped, SITES, strict=True):
                span, = d.review_spans
                self.assertEqual((span.start, span.end), (len(summary(site)) + 1, len(d.block.text)))
                self.assertEqual(d.block.text[span.start:span.end], label)
                self.assertEqual(d.kept_text, summary(site))
                self.assertEqual(list(d.retained_ranges()), [(0, len(summary(site)))])
                self.assertIn("local_continuation", d.evidence)

    def test_standalone_reading_button_and_short_turkish_article(self):
        intro = "Soğuk havaya rağmen ilkbaharda köydeki meyve ağaçlarının hiçbiri çiçeklerini kaybetmedi."
        a = "Araştırmacılar bahçenin farklı noktalarındaki toprak sıcaklığını iki ay boyunca her sabah aynı saatte ölçtü."
        b = "Kayıtlara göre nehir kıyısına yakın elma ağaçları bu süre boyunca daha fazla suya erişebildi."
        link = f'<p>{intro} <a href="#veriler">Devamını oku</a></p>'
        end = f'<section id="veriler"><p>{a}</p><p>{b}</p></section>'
        doc = read(f"<article>{LEAD}{link}{end}{END}</article>")
        button, = matches(doc, "continuation_prompt")
        self.assertEqual(button.kept_text, intro)
        self.assertIn("\n\n".join((intro, a, b)), doc.text)
        for html in (end + link, link + link + end, link + end.replace(f"<p>{b}</p>", "")):
            self.assertFalse(matches(read(f"<article>{LEAD}{html}{END}</article>"), "continuation_prompt"))

    def test_one_complete_link_is_enough_for_a_button_but_not_for_relocating_lists(self):
        for n in (1, 2):
            result = read(page(SITES[:n]))
            self.assertEqual(len(matches(result, "continuation_prompt")), n)
            self.assertFalse(matches(result, "comparison_detail"))
            self.assertLess(result.text.index("Rising"), result.text.index("crew at Cedar"))

    def test_no_link_removal_in_running_prose_or_other_ambiguous_contexts(self):
        for old, new in (
            ("October. ", "October to "), ("October. ", "October."),
            ("Read More", "Read More About Forests"), ("Read More", "See the table"),
            ("Read More", "<code>Read More</code>"), ("</a>", "</a> before moving on."),
            ("<a ", "<a role='button' "), ("<a ", "<a download "), ("<a ", "<a onclick='go()' "),
            ("<a ", "<a rel='sponsored' "), ("<a ", "<a target='_blank' "),
            ('href="#', 'href="https://example.org/#'), ('href="#local-', 'href="#unknown-'),
            ("<p>The ", "<p><a href='/x'>The</a> "), ("15 young", "<code>15</code> young"),
            ("young", "young <input>"), ("young", "young person@example.com"),
        ):
            with self.subTest(old=old, new=new):
                doc = read(page(top=lambda s: card(s).replace(old, new)))
                self.assertFalse(matches(doc, "continuation_prompt"))
                self.assertFalse(matches(doc, "comparison_detail"))

    def test_require_visible_unambiguous_sections_and_independent_prose(self):
        for change in (
            lambda s: section(s).replace("<section ", "<section hidden "),
            lambda s: section(s).replace("<section ", "<section class='advertisement' "),
            lambda s: section(s).replace("<section ", "<section role='button' "),
            lambda s: section(s).replace("<section ", "<section onclick='go()' "),
            lambda s: section(s).replace("<section ", "<aside ").replace("</section>", "</aside>"),
            lambda s: section(s).replace("</section>", ""),
            lambda s: section(s) + f'<div id="local-{s}">Another plot.</div>',
            lambda s: section(s).replace("<p>The crew", "<p><input>The crew"),
        ):
            doc = read(page(bottom=change))
            self.assertFalse(matches(doc, "continuation_prompt"))
            self.assertFalse(matches(doc, "comparison_detail"))
        result = read(page(area="div"))
        self.assertFalse(matches(result, "continuation_prompt"))
        self.assertFalse(matches(result, "comparison_detail"))

    def test_never_exchange_different_data(self):
        for old, new in (
            ("Maple forest", "River valley"), ("Maple root length", "Maple root weight"),
            ("Maple soil acidity", "No increase in soil acidity"),
            ("Maple nest counts", "<a href='/x'>Maple nest counts</a>"),
            ("Maple winter losses", "<code>Maple winter losses</code>"),
        ):
            with self.subTest(old=old):
                doc = read(page(bottom=lambda s: section(s).replace(old, new)))
                self.assertFalse(matches(doc, "comparison_detail"))
                self.assertLess(doc.text.index("Rising"), doc.text.index("crew at Cedar"))
        result = read(page(bottom=lambda s: section(SITES[(SITES.index(s) + 1) % 3])))
        self.assertFalse(matches(result, "comparison_detail"))

    def test_do_not_repeat_a_plain_paragraph_by_shortening_a_linked_one(self):
        source = page().replace(LEAD, LEAD + "<p>" + summary("Pine") + "</p>")
        doc = read(source)
        self.assertEqual(doc.text.split("\n\n").count(summary("Pine")), 1)
        self.assertEqual(len(matches(doc, "continuation_prompt")), 2)

    def test_reject_wrong_text_mismatched_evidence_and_extra_spans(self):
        length = len(summary("Pine")) + 1
        span = dict(rules=["continuation_prompt"], start=length, end=length + 9)
        block = dict(index=1, kind="paragraph", region="main", reason=span["rules"], action="partial",
                     masks=0, signals=["local_continuation"], review_spans=[span])
        item = dict(index=1, text="Read More", reason=span["rules"], start=length, end=length + 9)
        self.assertEqual(_entry(item, block, span, show_text=True)["text"], "Read More")
        for change in (dict(kind="code"), dict(action="keep"), dict(masks=1), dict(signals=[]),
                       dict(review_spans=[span, span]), dict(reason=["share_prompt"]), dict(region="aside")):
            with self.assertRaises(ValueError):
                _entry(item, block | change, span, show_text=False)
        with self.assertRaises(ValueError):
            _entry(item | dict(text="Other one"), block, span, show_text=False)

    def test_reports_and_replay_do_not_count_buttons_as_sentences(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "records.jsonl.gz"
            with gzip.open(src, "wt", encoding="utf8") as stream:
                print(json.dumps(dict(id="local-identifier", html=page())), file=stream)
            for mode in ("english", "combined"):
                dest = root / mode
                options = dict(mode=mode, article_body=True, audit_english=mode == "combined", review_repeats=True)
                info = run(src, dest, workers=2, audit_coherence=True, audit_information=True, **options)
                self.assertEqual(info["continuation_prompts_for_review"], 3)
                self.assertEqual(info["sentences_for_review"], 0)
                self.assertEqual(info.get("english_rules", {}), {})
                self.assertEqual(info["repeat_rules"], {})
                self.assertTrue(verify_run(dest, source=src)["replayed"])
                text = json.loads((dest / "clean.jsonl").read_bytes())["text"]
                self.assertEqual(text, read(page(), mode=mode, review_repeats=True).text)
                self.assertNotIn("Read More", text)
                self.assertIn(summary("Pine"), text)
                rows = list(map(json.loads, (dest / "review.jsonl").read_bytes().splitlines()))
                buttons = [row for row in rows if row["reason"] == ["continuation_prompt"]]
                self.assertEqual([row["text"] for row in buttons], ["Read More"] * 3)
                self.assertEqual(summarize_decisions(dest)["by_reason"]["continuation_prompt"]["pending"], 3)
                report = build_report(dest, root / (mode + "-report.html"))
                self.assertEqual(report["review_groups"], {"Article layout": 22})
                self.assertEqual(report["continuation_prompts_for_review"], 3)
                queue = build_review(dest, root / (mode + "-review.html"), reason="continuation_prompt",
                                     hide_text=True)
                self.assertEqual(queue["matching_rows"], 3)
                sample = build_preview(src, root / (mode + "-preview.html"), hide_text=True, **options)
                self.assertEqual(sample["reviewed_sentences"], 0)
                self.assertEqual(sample["continuation_prompts_for_review"], 3)
                for path in root.glob(mode + "-*.html"):
                    raw = path.read_text(encoding="utf8")
                    for private in ("local-identifier", "local-Maple", summary("Cedar")):
                        self.assertNotIn(private, raw)
                for path in dest.iterdir():
                    self.assertNotIn(b"local-Maple", path.read_bytes())
