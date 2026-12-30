"""Keep complete, explicitly quoted sentences separate from sharing controls."""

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


FIRST = "The local group examined the results of the annual count in the fields surrounding the old village."
LAST = "They collected the observations in a volume that is now kept in the archive at the school."
QUOTE = "The birds returned to the same corner of the valley every year."
TARGET = "https://twitter.com/intent/tweet?text=unseen-value"
PROMPT = "Click to Tweet"


def link(quote=QUOTE, prompt=PROMPT, href=TARGET, space="", prefix="ctt"):
    return (f'<a href="{href}" rel="nofollow" target="_blank"><span class="click-to-tweet">'
            f'<span class="{prefix}-text">{quote}</span>{space}'
            f'<span class="{prefix}-btn">{prompt}<i class="icon"></i></span></span></a>')


def page(body, first=FIRST, last=LAST, area="article"):
    return f"<{area}><p>{first}</p>{body}<p>{last}</p></{area}>"


def read(html, **opts):
    return filter_document(html, input_format="html", article_body=True, **opts)


def retained(result):
    return [d for d in result.decisions if d.reasons == ("share_prompt",)]


class QuotedLinkTests(unittest.TestCase):
    def test_visible_quote_is_stable_across_sharing_services(self):
        expected = read(page(link()))
        self.assertIn(QUOTE, expected.text)
        for target in ("https://river.example/compose?text=private", "https://example.com.tr/share?text=other"):
            self.assertEqual(read(page(link(href=target))).decisions, expected.decisions)
        for target in ("https://user@river.example/share?text=x", "https://river.example:88/share?text=x",
                       "https://river.example/read?text=x", "https://river.example/share?text=x#counter"):
            self.assertFalse(retained(read(page(link(href=target)))))

    def test_separate_visible_quote_and_label(self):
        for area in ("article", "main", "div"):
            for space in ("", "\n", "  \n  "):
                html = page(link(space=space), area=area)
                result = read(html)
                d, = retained(result)
                self.assertEqual((d.action, d.kept_text), ("partial", QUOTE))
                span, = d.review_spans
                self.assertEqual(span.start, len(QUOTE) + int(bool(space)))
                self.assertEqual(span.end, len(d.block.text))
                self.assertEqual(d.block.text[span.start:span.end], PROMPT)
                self.assertEqual(list(d.retained_ranges()), [(0, len(QUOTE))])
                self.assertEqual(result.text, "\n\n".join((FIRST, QUOTE, LAST)))
                self.assertNotIn("unseen-value", repr(result))
                base, general, article = comparison_decisions(html, "html")
                self.assertEqual(article, result.decisions)
                for rows in (base, general):
                    self.assertEqual(rows[1].action, "drop")
                    self.assertFalse(rows[1].review_spans)

    def test_localized_labels_and_numeric_rankings(self):
        for text, label in (
            ("Kasabanın ilk kütüphanesi bu caddenin başında tam yüz yıl önce açılmış.", "Bu sözü paylaş"),
            ("Station #1 had not recorded a single drop of rain that whole weekend.", "Share on X"),
            ("Les enfants ont appris à dessiner le trajet des oiseaux sur cette carte.", "Partager sur X"),
        ):
            body = link(text, label, "https://x.com/share?text=other", prefix="sample_ctt")
            d, = retained(read(page(body)))
            self.assertEqual(d.kept_text, text)

    def test_do_not_expose_other_links_or_unmarked_quotes(self):
        good = link()
        for sample in (
            link(href="https://example.org/news?text=other"), link(href="https://x.com/example"),
            link(href="https://x.com.evil.invalid/share?text=other"), link(href="https://x.com/share?text="),
            link(href="https://x.com/share?view=0"), link(href=TARGET + "a" * 2048),
            good.replace('rel="nofollow"', 'rel="sponsored"'), good.replace('rel="nofollow"', 'rel="ugc"'),
            good.replace("href=", "download href="), good.replace("href=", 'onclick="go()" href='),
            good.replace("href=", 'data-link="private" href='), good.replace('ctt-text', 'normal'),
            good.replace('ctt-btn', 'normal'), good.replace('ctt-text', 'ctt-btn'),
            good.replace('<i class="icon">', '<i class="icon">Plus'),
            good.replace(PROMPT, "Click to subscribe"), good.replace(QUOTE, "<code>" + QUOTE + "</code>"),
            good.replace("<span", "<span hidden", 1), good.replace("</a>", ""), good.replace("</span>", "", 1),
            good.replace("</a>", "More material.</a>"), good.replace(QUOTE, QUOTE + '<img role="math">'),
            f'<div class="advertisement">{good}</div>', f'<div role="menu">{good}</div>',
            f'<div class="newsletter">{good}</div>', f'<nav>{good}</nav>',
            "Prefix. " + good, good + " Extra material.", link(space="extra"),
        ):
            with self.subTest(sample=sample[:120]):
                self.assertFalse(retained(read(page(sample))))

    def test_decline_sensitive_promotional_or_ambiguous_content(self):
        for value in (
            QUOTE.rstrip("."), "A short label.", QUOTE + " #Birds.", QUOTE + " @reader.",
            QUOTE + " Follow us on the local news channel.", QUOTE + " Member coupon inside.",
            QUOTE + " At just $12.", QUOTE + " Email staff@example.org for a copy.",
            "They was crossing the valley on the same date every year for several years.",
            "Here is the description of our favourite station " + " next" * 18 + ".",
            "The group used " + " ".join(f"item{i}" for i in range(70)) + ".",
        ):
            for hide in (False, True):
                with self.subTest(text=value[:60]):
                    result = read(page(link(value)), mask_contacts=hide, mode="english", review_repeats=True)
                    self.assertFalse(retained(result))
                    if hide:
                        self.assertNotIn("staff@", repr(result))

    def test_keep_one_copy_and_respect_layout_boundaries(self):
        for body in (f"<p>{QUOTE}</p>" + link(), link() + f"<p>{QUOTE}</p>"):
            result = read(page(body))
            self.assertEqual(result.text.count(QUOTE), 1)
            self.assertNotIn(PROMPT, result.text)
            self.assertFalse(retained(result))
        for markup in (
            page(link() + "</article><article>"),
            page(link(), first="Short.", last="Short too."),
            page(link(), first=""), page(link(), last=""),
            page(link(), area="aside"), page(link(), area="nav"),
            page(link(), first=QUOTE.lower()),
            page(link() + "<p>" + LAST + " " + QUOTE + "</p>"),
            page(link() + f"<p>{LAST}</p>" + link()),
        ):
            with self.subTest(body=markup[:64]):
                self.assertFalse(retained(read(markup)))

    def test_bound_the_number_of_candidates(self):
        for count, expected in ((1, 1), (8, 8), (9, 0)):
            paragraphs = "".join(
                f"<p>{FIRST} This was observation {n}.</p>{link(f'Site {n}. ' + QUOTE)}"
                f"<p>{LAST} This was visit {n}.</p>" for n in range(count)
            )
            self.assertEqual(len(retained(read(f"<article>{paragraphs}</article>"))), expected)

    def test_review_queue_rejects_inconsistent_button_rows(self):
        span = dict(rules=["share_prompt"], start=len(QUOTE), end=len(QUOTE + PROMPT))
        block = dict(index=1, kind="paragraph", region="article", reason=span["rules"], action="partial",
                     masks=0, signals=["share_quote"], review_spans=[span])
        item = dict(index=1, text=PROMPT, reason=span["rules"], start=span["start"], end=span["end"])
        self.assertEqual(_entry(item, block, span, show_text=True)["text"], PROMPT)
        for change in (dict(kind="code"), dict(action="keep"), dict(masks=1), dict(signals=[]),
                       dict(review_spans=[span, span]), dict(reason=["article_title"])):
            with self.assertRaises(ValueError):
                _entry(item, block | change, span, show_text=False)
        with self.assertRaises(ValueError):
            _entry(item | dict(text="T" * len(PROMPT)), block, span, show_text=False)

    def test_gzip_files_reports_preview_and_worker_replay(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "records.jsonl.gz"
            title = '<h2 id="area">Test area <a class="headerlink" href="#area">¶</a></h2>'
            with gzip.open(src, "wt", encoding="utf8") as stream:
                html = page(title + f"<p>{LAST} Additional observations followed.</p>" + link())
                print(json.dumps(dict(id="local-identifier", html=html)), file=stream)
            for name in ("english", "combined"):
                dest = root / name
                options = dict(mode=name, article_body=True, audit_english=name == "combined", review_repeats=True)
                info = run(src, dest, workers=2, audit_coherence=True, audit_information=True, **options)
                self.assertEqual(info["share_prompts_for_review"], 1)
                self.assertEqual(info["heading_markers_for_review"], 1)
                self.assertEqual(info["sentences_for_review"], 0)
                self.assertEqual(info.get("english_rules", {}), {})
                self.assertEqual(info["repeat_rules"], {})
                self.assertTrue(verify_run(dest, source=src)["replayed"])
                text = json.loads((dest / "clean.jsonl").read_bytes())["text"]
                self.assertIn(QUOTE, text)
                self.assertNotIn(PROMPT, text)
                entries = list(map(json.loads, (dest / "review.jsonl").read_bytes().splitlines()))
                self.assertEqual([item["text"] for item in entries], ["¶", PROMPT])
                self.assertEqual(entries[1]["start"], len(QUOTE))
                self.assertEqual(summarize_decisions(dest)["by_reason"]["share_prompt"]["pending"], 1)
                report = build_report(dest, root / (name + "-report.html"))
                self.assertEqual(report["review_groups"], {"Article layout": 2})
                self.assertEqual(report["share_prompts_for_review"], 1)
                queue = build_review(dest, root / (name + "-review.html"), reason="share_prompt", hide_text=True)
                self.assertEqual(queue["matching_rows"], 1)
                sample = build_preview(src, root / (name + "-preview.html"), hide_text=True, **options)
                self.assertEqual(sample["reviewed_sentences"], 0)
                self.assertEqual(sample["share_prompts_for_review"], 1)
                self.assertEqual(sample["heading_markers_for_review"], 1)
                for path in root.glob(name + "-*.html"):
                    raw = path.read_text(encoding="utf8")
                    for private in ("unseen-value", "local-identifier", FIRST, LAST, QUOTE):
                        self.assertNotIn(private, raw)
                for path in dest.iterdir():
                    self.assertNotIn(b"unseen-value", path.read_bytes())
