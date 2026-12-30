"""Select one complete story and retain later stories for separate review."""

from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.pipeline import run
from klaryon.quality import comparison_decisions
from klaryon.verify import verify_run


SHARE = '<div class="share-bar">Share This Story</div>'
STORIES = (
    ("A new community garden", "The garden will remain open to the public through the winter."),
    ("A new reading room", "Visitors can borrow books at the main desk of the new library."),
    ("A bridge reopens", "The path across the river is once again available to local families."),
)
NOTES = (
    "The neighbors met at the community garden on Monday and spent most of the morning planting flowers along the path.",
    "Library staff helped several families choose from a selection of books contributed during the summer by their neighbors.",
    "A small crowd gathered just before noon on Sunday to watch volunteers remove the last barrier at the old wooden bridge.",
)


def story(i, *, stamp=None, credit=None, share=SHARE, more="", summary=True):
    title, deck = STORIES[i]
    when = stamp or f"May {20 + i}, 2024"
    writer = credit or ("Robin Jones", "Ari Smith", "Jean Bailey")[i]
    second = f"<h2>{deck}</h2>" if summary else ""
    return (
        f'<article><header><p class="byline"><a href="/staff">{writer}</a></p>'
        f'<p class="byline">{when}</p>{share}'
        f'<div class="article-title"><h1>{title}</h1>{second}</div></header>'
        f'<p>{NOTES[i]}</p>'
        f'<p>The planning group for district {i + 1} met again in the afternoon to review the feedback from the opening '
        f'and answer questions about the effects of the changes on the wider neighborhood.</p>'
        f'<p>People from all parts of the city are welcome to attend the next meeting on the evening of June {14 + i} '
        f'at the council offices near the train station on the east side of town.</p>'
        f'{share}{more}</article>'
    )


def read(raw, **opts):
    return filter_document(raw, input_format="html", article_body=True, **opts)


def groups(r):
    return list(r.review_stories())


class StoryFeedTests(unittest.TestCase):
    def test_separate_complete_stories_in_reading_order(self):
        raw = "".join(map(story, range(3)))
        r = read(raw)
        self.assertEqual(r.text, STORIES[0][1] + "\n\n" + read(story(0)).text)
        self.assertEqual(comparison_decisions(raw, "html")[2], r.decisions)
        self.assertEqual(len(groups(r)), 2)
        for i, group in enumerate(groups(r), 1):
            self.assertEqual(len({d.block.article.scope for d in group}), 1)
            self.assertEqual("\n\n".join(d.block.text for d in group), read(story(i)).text)
            self.assertTrue(all(d.action == "review" and d.reasons == ("other_article",) for d in group))
            self.assertEqual(sum("story_start" in d.evidence for d in group), 1)
        for mode in ("combined", "baseline"):
            general = filter_document(raw, input_format="html", mode=mode)
            self.assertIn(NOTES[1], general.text)
            self.assertFalse(groups(general))

    def test_require_independent_stories_and_a_complete_run(self):
        for raw in (
            story(0), story(0) + story(0), story(0) + story(1, stamp="May 20, 2024"),
            story(0) + story(1, stamp="June"), story(0) + story(1, share=""),
            story(0).replace(SHARE, "", 1) + story(1),
            story(0) + story(1).replace(STORIES[1][0], STORIES[0][0]),
            story(0) + story(1).replace(NOTES[1], NOTES[0]),
            story(0) + story(1).replace('class="byline"', 'class="caption"'),
            story(0) + story(1).replace("article-title", "chapters").replace("<h1>", "<p>").replace("</h1>", "</p>"),
            story(0) + story(1).replace("<article>", "<section>").replace("</article>", "</section>"),
            story(0) + story(1, more="<p>A correction was issued shortly after this story appeared.</p>"),
            story(0) + story(1).replace(f"<p>{NOTES[1]}</p>", ""),
            story(0) + story(1) + "<article><p>" + NOTES[2] + "</p></article>",
        ):
            with self.subTest(end=raw[-180:]):
                r = read(raw)
                self.assertFalse(groups(r))
                self.assertFalse(any("story_feed" in d.evidence for d in r.decisions))

    def test_summary_and_trailing_links(self):
        link = '<p>More on local news:</p><p><a href="/news">Other stories in the area</a></p>'
        r = read(story(0, more=link) + story(1))
        self.assertTrue(r.text.startswith(STORIES[0][1]))
        self.assertNotIn("More on local", r.text)
        self.assertEqual(len(groups(r)), 1)
        bare = read(story(0, summary=False) + story(1, summary=False))
        self.assertTrue(bare.text.startswith(NOTES[0]))
        self.assertEqual(len(groups(bare)), 1)
        # A standalone h1 identifies a headline without a publisher-specific class.
        native = read(story(0) + story(1).replace("article-title", "chapters"))
        self.assertEqual(len(groups(native)), 1)
        for summary in (NOTES[0], "Subscribe now to get the latest news and offers every week.", "Two words."):
            raw = story(0).replace(STORIES[0][1], summary) + story(1)
            selected = read(raw)
            self.assertFalse(any(d.reasons == ("story_summary",) for d in selected.decisions))

    def test_preserve_masks_and_replay(self):
        email = "editor@example.org"
        raw = story(0) + story(1).replace(NOTES[1], NOTES[1] + " Write to " + email + ".")
        for language in ("combined", "english"):
            out = read(raw, mode=language, review_repeats=True)
            group, = groups(out)
            self.assertEqual(sum(d.masks for d in group), 1)
            self.assertTrue(any("[EMAIL]" in d.block.text for d in group))
            self.assertNotIn(email, json.dumps(asdict(out)))
        with TemporaryDirectory() as folder:
            src = Path(folder) / "news.html"
            src.write_text(raw, encoding="utf-8")
            dest = Path(folder) / "out"
            run(src, dest, article_body=True, review_repeats=True)
            self.assertTrue(verify_run(dest, source=src)["replayed"])
            audit = json.loads((dest / "audit.jsonl").read_text(encoding="utf-8"))
            self.assertEqual(sum("story_start" in b["signals"] for b in audit["blocks"]), 1)
            review = [json.loads(line) for line in (dest / "review.jsonl").read_text(encoding="utf-8").splitlines()]
            self.assertEqual(sum(x["reason"] == ["other_article"] for x in review), 3)
            for path in dest.iterdir():
                self.assertNotIn(email.encode(), path.read_bytes())
