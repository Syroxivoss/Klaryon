"""A structural speaker credit may sit between profile and new-tab controls."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document, filter_markdown
from klaryon.decisions import summarize_decisions
from klaryon.pipeline import run
from klaryon.preview import build_preview
from klaryon.report import build_report
from klaryon.review import _entry, build_review
from klaryon.verify import verify_run

FIRST = "The local team examined a decade of bird migration records before publishing their findings in early spring."
QUOTE = "Every winter the birds returned to the same corner of the valley."
LAST = "Two further observations confirmed this pattern and extended the area covered by the original study."
NOTICE = " (opens in a new tab)"


def page(name="Robin West", title="Research Lead", org="River Institute", *,
         links="Profile", suffix=NOTICE, quote=QUOTE):
    buttons = "".join(f'<a href="/profile"><span>{value}</span></a>' for value in links.split())
    return (
        f"<article><p>{FIRST}</p><figure><blockquote>{quote}</blockquote>"
        f"<figcaption>{buttons}<strong>{name}, </strong><span>{title}, </span>"
        f'<a href="/employer">{org}<span>{suffix}</span></a></figcaption>'
        f"</figure><p>{LAST}</p></article>"
    )


def read(source, **opts):
    return filter_document(source, input_format="html", article_body=True, **opts)


def credits(source):
    return [d for d in read(source).decisions if "quoted_speaker" in d.evidence]


class SpeakerTests(unittest.TestCase):
    def test_only_profile_and_tab_notices_are_held_in_original_coordinates(self):
        for prefix in ("", "Profile", "Profile Bio"):
            for suffix in ("", NOTICE):
                source = page(links=prefix, suffix=suffix)
                d, = credits(source)
                label = prefix.replace(" ", "")
                expected = "Robin West, Research Lead, River Institute"
                self.assertEqual(d.block.text, label + expected + suffix)
                self.assertEqual(d.kept_text, expected)
                self.assertEqual(d.action, "partial" if prefix or suffix else "keep")
                self.assertEqual([d.block.text[s.start:s.end] for s in d.review_spans],
                                 [text for text in (label, suffix) if text])
                self.assertEqual(list(d.retained_ranges()), [(len(label), len(label) + len(expected))])
                self.assertIn(f"> {QUOTE}\n\n{expected}", filter_markdown(source).markdown)

    def test_turkish_caption_and_quote_retain_unicode(self):
        source = page("Çağla Ünal", "Araştırma Direktörü", "Doğa Merkezi", links="Profil",
                      suffix=" (yeni sekmede açılır)", quote="Kuşlar her yıl aynı küçük vadiye geri dönüyor.")
        d, = credits(source)
        self.assertEqual(d.kept_text, "Çağla Ünal, Araştırma Direktörü, Doğa Merkezi")
        self.assertEqual([s.rules for s in d.review_spans], [("quote_control",)] * 2)
        self.assertIn(d.kept_text, read(source, mode="english", review_repeats=True).text)

    def test_decline_weak_names_controls_and_ambiguous_suffixes(self):
        for source in (
                page("Editor"), page("Robin We\u200bst"), page(links="\u1100\u1161"), page("Robin West 2"), page("Robin West", "Click here"),
                page("Robin West", org="Buy now"), page(links="Subscribe"), page(links="X1"),
                page(org="West contact@example.test"), page(suffix=" (formerly independent)"),
                page(quote="Too short."), page(quote="Contact the editor at contact@example.test today."),
                page().replace("<strong>", "<i>").replace("</strong>", "</i>"),
                page().replace("<blockquote>", "<p>").replace("</blockquote>", "</p>"),
                page().replace("figcaption", "footer"), page().replace("figure", "section"),
                page().replace("</blockquote>", "</blockquote></figure><figure>"),
                page().replace("<strong>", "<button>Send</button><strong>"),
                page().replace("<figcaption>", "<figcaption>Photo by "),
                page().replace("<figcaption>", "<figcaption><img src='portrait'>"),
                page().replace("Research Lead", "<code>Research Lead</code>")):
            self.assertFalse(credits(source), source)

    def test_control_rows_cannot_be_forged_as_body_text(self):
        span = dict(start=0, end=7, rules=["quote_control"])
        item = dict(reason=span["rules"], index=2, start=0, end=7, text="Profile")
        block = dict(index=2, reason=span["rules"], review_spans=[span], signals=["quoted_speaker"],
                     masks=0, action="partial", kind="paragraph", region="article")
        self.assertNotIn("text", _entry(item, block, span, show_text=False))
        for change in (dict(kind="code"), dict(masks=1), dict(action="keep"), dict(signals=[]),
                       dict(region="footer"), dict(review_spans=[span] * 2), dict(math_images=1)):
            with self.assertRaises(ValueError):
                _entry(item, block | change, span, show_text=True)
        for change in (dict(text="1 thing"), dict(text="profile"), dict(text="Current status")):
            with self.assertRaises(ValueError):
                _entry(item | change, block, span, show_text=False)

    def test_review_totals_replay_preview_and_reports(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            src = base / "sample.jsonl"
            src.write_text(json.dumps(dict(id="local-sample", html=page())) + "\n", encoding="utf8")
            for mode in ("combined", "english"):
                dest = base / mode
                opts = dict(mode=mode, article_body=True, review_repeats=True)
                info = run(src, dest, **opts)
                self.assertEqual(info["quote_controls_for_review"], 2)
                self.assertEqual(info["sentences_for_review"], 0)
                self.assertTrue(verify_run(dest, source=src)["replayed"])
                entries = list(map(json.loads, (dest / "review.jsonl").read_bytes().splitlines()))
                self.assertEqual([item["text"] for item in entries], ["Profile", NOTICE])
                self.assertEqual(summarize_decisions(dest)["by_reason"]["quote_control"]["pending"], 2)
                report = build_report(dest, base / (mode + "-report.html"))
                self.assertEqual(report["review_groups"], {"Article layout": 2})
                self.assertEqual(report["quote_controls_for_review"], 2)
                queue = build_review(dest, base / (mode + "-review.html"), reason="quote_control", hide_text=True)
                self.assertEqual(queue["matching_rows"], 2)
                sample = build_preview(src, base / (mode + "-preview.html"), hide_text=True, **opts)
                self.assertEqual(sample["reviewed_sentences"], 0)
                self.assertEqual(sample["quote_controls_for_review"], 2)
                for path in base.glob(mode + "-*.html"):
                    text = path.read_text(encoding="utf8")
                    for private in ("local-sample", "Robin West", QUOTE, "River Institute"):
                        self.assertNotIn(private, text)
