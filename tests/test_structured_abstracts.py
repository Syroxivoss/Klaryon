"""Structured abstracts and duplicate headings in the body of an article."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.pipeline import run
from klaryon.preview import build_preview
from klaryon.quality import comparison_decisions
from klaryon.verify import verify_run


FIRST = "The research team observed two valleys over six summers to learn how rainfall affects the local plants."
SECOND = "Local students measured the height of every plant in each valley at the beginning of every month."
THIRD = "The plants in the western valley received more water and grew considerably taller during the last summer."
FOURTH = "Each team kept a separate log of rainfall over the same six years and reported once every two weeks."
FIFTH = "Comparing the final entries showed that the wetter valley was also the one with the longest flowering period."


def abstract(label="Abstract", tag='class="abstract"', method="Methods", result="Results"):
    return (
        f"<section {tag}><h2>{label}</h2>"
        f"<section><h3>{method}</h3><p>{FIRST}</p></section>"
        f"<section><h3>{result}</h3><p>{SECOND}</p></section></section>"
    )


def paper(summary=None, body=None):
    if summary is None:
        summary = abstract()
    if body is None:
        body = f"<h2>Methods</h2><p>{FOURTH}</p><h2>Results</h2><p>{FIFTH}</p>"
    return f"<article>{summary}<h2>Introduction</h2><p>{THIRD}</p>{body}</article>"


def read(page, **options):
    return filter_document(page, input_format="html", article_body=True, **options)


def restored(page, **options):
    return [d.block.text for d in read(page, **options).decisions if d.reasons == ("structured_heading",)]


class StructuredAbstracts(unittest.TestCase):
    def test_preserves_both_sections_with_distinct_prose_only_in_article_mode(self):
        page = paper()
        text = read(page).text
        self.assertEqual(text.split("\n\n"), [
            "Abstract", "Methods", FIRST, "Results", SECOND, "Introduction", THIRD,
            "Methods", FOURTH, "Results", FIFTH,
        ])
        for mode in ("combined", "english"):
            selected = read(page, mode=mode, review_repeats=True, review_noise=True, preserve_math=True)
            self.assertEqual(selected.text, text)
            for i in (7, 9):
                self.assertEqual(selected.decisions[i].reasons, ("structured_heading",))
                self.assertIn("abstract_and_body", selected.decisions[i].evidence)
        for mode in ("baseline", "combined", "english"):
            plain = filter_document(page, input_format="html", mode=mode)
            self.assertLessEqual(plain.text.count("Methods"), 1)
            self.assertNotIn("structured_heading", [d.reasons[0] for d in plain.decisions])
        self.assertEqual(comparison_decisions(page, "html")[2], read(page).decisions)

    def test_turkish_abstract_and_role_marker(self):
        for tag in ('role="doc-abstract"', 'class="summary Abstract extra"'):
            summary = abstract("Özet", tag, "Yöntemler", "Bulgular")
            body = f"<section><h2>Yöntemler</h2><p>{FOURTH}</p></section><h2>Bulgular</h2><p>{FIFTH}</p>"
            self.assertEqual(restored(paper(summary, body)), ["Yöntemler", "Bulgular"])

    def test_summary_requires_one_complete_named_group(self):
        part = f"<section><h3>Results</h3><p>{SECOND}</p></section>"
        for summary in (
            abstract("Menu"), abstract(tag=""), abstract(tag='class="abstracts"'),
            abstract(tag='class="abstract promo"'), abstract(result="Methods"),
            abstract().replace(part, ""), abstract().replace(FIRST, "Short."),
            abstract().replace("h3", "h4"), abstract().replace("h2", "h3"),
            abstract().replace("<h3>Results", "<h3><a href='/'>Results</a>"),
            abstract().replace(f"<p>{FIRST}</p>", f"<div><p>{FIRST}</p></div>"),
            abstract().replace("<p>", "<p role='button'>"),
            abstract().replace(SECOND, FIRST), abstract() + abstract(),
            abstract().replace("<h2>", "<div>Extra text</div><h2>"),
            abstract().replace(part, part + "<p>Extra text</p>"),
        ):
            with self.subTest(summary=summary[:80]):
                self.assertEqual(restored(paper(summary)), [])

    def test_only_the_unlinked_top_level_copy_with_its_own_paragraph(self):
        for heading in (
            "<h3>Methods</h3>", "<h2><a href='/topics'>Methods</a></h2>",
            '<h2><input type="button">Methods</h2>', "<h2><input>Methods</h2>",
            "<h2><button>Methods</button></h2>", "<h2 role='button'>Methods</h2>",
            "<h2><code>Methods</code></h2>", "<h2 class='ad'>Methods</h2>",
            "<div><h2>Methods</h2></div>", "<h2>Methods</h2><h2>Methods</h2>",
        ):
            with self.subTest(heading=heading):
                self.assertEqual(restored(paper(body=heading + f"<p>{FOURTH}</p>")), [])
        for follow in (
            "", "<p>Short.</p>", f"<p>{FIRST}</p>", f"<p>{THIRD}</p>",
            f"<p class='advertisement'>{FOURTH}</p>", f"<section><p>{FOURTH}</p></section>",
            f"<p><a href='/link'>{FOURTH}</a></p>", f"<aside><p>{FOURTH}</p></aside>",
            f"<p>She go home. {FOURTH}</p>",
        ):
            with self.subTest(follow=follow):
                self.assertEqual(restored(paper(body="<h2>Methods</h2>" + follow)), [])

    def test_separate_scopes_controls_and_paragraph_duplicates_stay_separate(self):
        b = f"<h2>Methods</h2><p>{FOURTH}</p>"
        for fragment in ("<nav>", "<aside>", "<article>", "<figure>", "<form>",
                         "<div class='sponsored'>", "<div role='toolbar'>", "<section class='references'>"):
            close = fragment.split()[0].strip("<>")
            self.assertEqual(restored(paper(body=fragment + b + f"</{close}>")), [])
        self.assertEqual(restored(paper(body="") + f"<article>{b}</article>"), [])
        self.assertEqual(restored(paper().replace("article>", "main>")), [])
        page = paper(body=b + f"<p>{FIRST}</p><p>{FOURTH}</p>")
        self.assertEqual(restored(page), ["Methods"])
        self.assertEqual(read(page).text.count(FOURTH), 1)
        self.assertEqual(read(page).text.count(FIRST), 1)

    def test_prompts_do_not_establish_scientific_sections(self):
        for name in ("Buy now", "Sign in", "Sponsor", "Subscribe", "Join us", "Kaydolun",
                     "Giriş yap", "Abone ol", "İndirim", "Download now", "Sponsored"):
            with self.subTest(label=name):
                page = paper(abstract(method=name), f"<h2>{name}</h2><p>{FOURTH}</p>")
                self.assertEqual(restored(page), [])
        for prompt in ("Abone ol. ", "Subscribe today. ", "Download now. "):
            self.assertEqual(restored(paper(body=f"<h2>Methods</h2><p>{prompt}{FOURTH}</p>")), [])
        private = "person@example.org"
        for extra in (private, "Unresolved <math><mfrac><mn>3</mn></mfrac></math>"):
            page = paper(body=f"<h2>Methods</h2><p>{extra} {FOURTH}</p>")
            self.assertEqual(restored(page, preserve_math=True), [])

    def test_audit_replay_and_private_preview(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "test.html"
            source.write_text(paper(), encoding="utf-8")
            dest = root / "out"
            run(source, dest, article_body=True, review_repeats=True)
            verify_run(dest, source=source)
            audit = (dest / "audit.jsonl").read_text(encoding="utf-8")
            self.assertEqual(audit.count("structured_heading"), 2)
            self.assertEqual(audit.count("abstract_and_body"), 2)
            result = json.loads((dest / "clean.jsonl").read_bytes())
            self.assertEqual(result["text"], read(paper()).text)
            self.assertEqual((dest / "review.jsonl").read_bytes(), b"")
            preview = root / "preview.html"
            build_preview(source, preview, article_body=True, hide_text=True)
            page = preview.read_text(encoding="utf-8")
            self.assertNotIn(FOURTH, page)
            self.assertIn("structured_heading", page)
