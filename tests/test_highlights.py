"""Keep the body occurrence of a statement repeated in a leading highlights box."""

import gzip
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.pipeline import run
from klaryon.preview import build_preview
from klaryon.report import build_report
from klaryon.review import build_review
from klaryon.verify import verify_run


OPEN = "The group began measuring the temperature at the same time every day throughout the summer."
LEAD = "Two observers compared their readings and checked every instrument with an independent gauge."
FIRST = "The northern station recorded 17 days of light rain."
SECOND = "Water did not enter the underground storage rooms."
THIRD = "Volunteers return to check every site in the third week of September."
AFTER = "A team from the coastal office sent all the records to the library for further study in the autumn."
ITEMS = (FIRST, SECOND, THIRD)


def paragraphs(parts):
    return "".join(f"<p>{text}</p>" for text in parts)


def box(items=ITEMS, *, title="Highlights", classes="highlights", listed=False):
    lines = paragraphs(items)
    if listed:
        lines = "<ul>" + "".join(f"<li>{text}</li>" for text in items) + "</ul>"
    return f'<section class="{classes}"><h2>{title}</h2>{lines}</section>'


def page(summary, body=ITEMS, *, prefix="", lead=(OPEN, LEAD), end=(AFTER,), tag="article"):
    return f"<{tag}>{prefix}{summary}{paragraphs((*lead, *body, *end))}</{tag}>"


def read(html, **opts):
    return filter_document(html, input_format="html", article_body=True, **opts)


def moves(result):
    return [d for d in result.decisions if d.reasons in {("article_highlights",), ("highlight_body",)}]


class HighlightsTests(unittest.TestCase):
    def test_keep_original_body_order_for_lists_and_paragraphs(self):
        for tag in ("article", "main"):
            for listed in (False, True):
                for size in (1, 2, 3):
                    with self.subTest(tag=tag, listed=listed, size=size):
                        entries = ITEMS[:size]
                        html = page(box(entries[::-1], listed=listed), entries, tag=tag)
                        result = read(html)
                        self.assertEqual(result.text.split("\n\n"), [OPEN, LEAD, *entries, AFTER])
                        held = [d for d in result.decisions if d.action == "review"]
                        self.assertEqual([d.block.text for d in held], ["Highlights", *reversed(entries)])
                        self.assertTrue(all(d.reasons == ("article_highlights",) for d in held))
                        self.assertEqual([d.kept_text for d in moves(result) if d.action == "keep"], list(entries))
                        for entry in entries:
                            self.assertEqual(result.text.count(entry), 1)
                        for mode in ("baseline", "combined", "english"):
                            basic = filter_document(html, input_format="html", mode=mode)
                            self.assertEqual(moves(basic), [])

    def test_field_layout_and_multilingual_labels(self):
        for label in ("ÖNE ÇIKANLAR", "Önemli noktalar", "ÖNEMLİ NOKTALAR", "HIGHLIGHTS",
                      "Key points:", "Puntos clave", "Points clés"):
            html = ('<div class="story-key-points"><div><b>' + label + "</b></div>"
                    '<div class="items"><div>' + FIRST + "</div></div></div>")
            result = read(page(html, (FIRST,)), mode="english", review_repeats=True, review_noise=True)
            self.assertEqual(len(moves(result)), 3)
            self.assertEqual(result.text.split("\n\n"), [OPEN, LEAD, FIRST, AFTER])

    def test_every_statement_must_be_present_without_edits(self):
        variants = (
            ITEMS[:2], (FIRST, THIRD), (FIRST, SECOND.replace("not ", ""), THIRD),
            (FIRST.replace("17", "18"), SECOND, THIRD), (FIRST, SECOND, THIRD.upper()),
            (FIRST, SECOND[:-1], THIRD), (FIRST, SECOND, THIRD.replace("third", "3rd")),
        )
        for text in variants:
            with self.subTest(text=text):
                result = read(page(box(), text))
                self.assertEqual(moves(result), [])
                ordinary = read(page(box(classes="plain"), text))
                self.assertEqual([(d.action, d.reasons) for d in result.decisions],
                                 [(d.action, d.reasons) for d in ordinary.decisions])
                available = [d.block.text for d in result.decisions if d.action in {"keep", "review"}]
                self.assertTrue(all(item in available for item in ITEMS))

    def test_no_move_for_unmarked_incomplete_or_interactive_boxes(self):
        for summary in (
            box(classes="navigation"), box(classes="highlighted-code"), box(classes=""),
            box(title="Abstract"), box(title="Our recent findings"), box(title=""),
            box().replace("</section>", ""), box().replace("Highlights", "<button>Highlights</button>"),
            box().replace(FIRST, f'<a href="/next">{FIRST}</a>'), box().replace(SECOND, f"<code>{SECOND}</code>"),
            box().replace("<h2>", "<h2><input>"), box().replace("<h2>", '<h2 role="button">'),
            box().replace("<h2>", "<h2 hidden>"), box((FIRST, FIRST)),
            box((FIRST, "Very short.", THIRD)),
        ):
            with self.subTest(summary=summary[:42]):
                self.assertEqual(moves(read(page(summary))), [])

    def test_require_surrounding_prose_in_the_same_article(self):
        for html in (
            page(box(), tag="div"), page(box(), tag="aside"), page(box(), prefix=paragraphs((OPEN + " Extra.",))),
            page(box(), lead=(OPEN,)), page(box(), lead=(OPEN, OPEN)), page(box(), end=()),
            page(box(), lead=(OPEN, "Small lead.")), page(box(), end=("A short note.",)),
            page(box(), body=(FIRST, "<button>Proceed</button>", SECOND, THIRD)),
            page(box(), body=(FIRST, f"<button>{SECOND}</button>", THIRD)),
            page(box(), body=(FIRST, "<input>" + SECOND, THIRD)),
            page(box(), body=(FIRST, '<a href="/next">' + SECOND + "</a>", THIRD)),
            "<article>" + box() + "</article>" + page(""),
            "<main>" + box() + page("") + "</main>",
        ):
            with self.subTest(html=html[:140]):
                self.assertEqual(moves(read(html)), [])

    def test_length_size_and_search_distance_limits(self):
        lines = tuple(f"Station {i} recorded the first spring rainfall on a different date." for i in range(6))
        for n in (1, 5, 6):
            result = read(page(box(lines[:n]), lines[:n]))
            self.assertEqual(len(moves(result)), 2 * n + 1 if n <= 5 else 0)
        for size in (39, 40, 640, 641):
            core = "The team surveyed five rivers by "
            sites = " ".join(f"site{i}" for i in range(120))
            line = (core + sites[:size - len(core) - 1]).rstrip().ljust(size - 1, "r") + "."
            self.assertEqual(len(line), size)
            result = read(page(box([line]), (line,)))
            self.assertEqual(len(moves(result)), 3 if 40 <= size <= 640 else 0)
        for distance in (62, 63):
            preceding = [f"Report {i} mentioned the same observation during a different visit to the coast."
                         for i in range(distance - 2)]
            result = read(page(box((FIRST,)), (*preceding, FIRST)))
            self.assertEqual(len(moves(result)), 3 if distance == 62 else 0)

    def test_no_unchecked_switch_from_reviewed_or_sensitive_text(self):
        for item in (
            "The survey team can be reached using county@example.org during the regular business day.",
            "They was counting each station again midway through the day.",
            "They inspected <code>the radio</code> on every visit before it got dark.",
            "They reported a rise of <img role='math'> metres in the last ten days.",
        ):
            with self.subTest(item=item[:25]):
                html = page(box((item,)), (item,))
                result = read(html, mode="english", review_repeats=True, review_math_images=True)
                self.assertEqual(moves(result), [])
                self.assertNotIn("county@", repr(result))

    def test_review_rows_report_preview_and_worker_replay(self):
        with TemporaryDirectory() as directory:
            parent = Path(directory)
            src, dest = parent / "test.jsonl.gz", parent / "run"
            with gzip.open(src, "wt", encoding="utf8") as stream:
                print(json.dumps(dict(id="secret-identifier", html=page(box(ITEMS[::-1])))), file=stream)
            stats = run(src, dest, article_body=True, workers=2, audit_english=True, audit_information=True,
                        audit_coherence=True, review_repeats=True)
            self.assertEqual(stats["reasons"]["article_highlights"], 4)
            self.assertEqual(stats["reasons"]["highlight_body"], 3)
            rows = list(map(json.loads, (dest / "review.jsonl").read_bytes().splitlines()))
            self.assertEqual([d["text"] for d in rows], ["Highlights", *reversed(ITEMS)])
            self.assertTrue(all(d["reason"] == ["article_highlights"] and "start" not in d for d in rows))
            self.assertTrue(verify_run(dest, source=src)["replayed"])
            queue = build_review(dest, parent / "review.html", reason="article_highlights", hide_text=True)
            self.assertEqual(queue["matching_rows"], 4)
            report = build_report(dest, parent / "summary.html")
            self.assertEqual(report["review_groups"], {"Article layout": 4})
            sample = build_preview(src, parent / "example.html", hide_text=True, article_body=True)
            self.assertEqual(sample["actions"], {"keep": 6, "drop": 0, "partial": 0, "review": 4})
            for file in parent.glob("*.html"):
                page_text = file.read_text(encoding="utf8")
                for raw in (*ITEMS, "secret-identifier", OPEN, AFTER):
                    self.assertNotIn(raw, page_text)
