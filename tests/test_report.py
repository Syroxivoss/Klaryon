"""Output alignment, privacy and review summaries for a standalone report."""

from base64 import b64encode
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon.cli import main
from klaryon.integrity import OUTPUTS, file_info, manifest
from klaryon.pipeline import run
from klaryon.report import build_report
from klaryon.review import _page_key


class ReportTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.directory = self.root / "private-run"
        self.page = self.root / "nested" / "first.html"
        self.source = self.root / "private-source.jsonl"
        body = "The team collected three samples beside the old lighthouse on a windy morning."
        items = [
            {"id": "private-a", "html": f"<article><h1>Survey</h1><p>{body}</p>"
                                        "<figcaption>October at the lighthouse.</figcaption></article>"},
            {"id": "private-b", "text": "She go home. " + body},
            {"id": "private-c", "html": "<aside><p>Some notes about the spring expedition.</p></aside>"},
            {"id": "private-d", "text": "She go home. The library has reopened after two years. "
                                        "Please contact jane@example.org for further details."},
            {"id": "private-e", "html": "<script>hidden</script>"},
            {"id": "private-f", "html": "<nav>Please choose another section from this navigation list.</nav>"},
        ]
        self.source.write_text("".join(json.dumps(d) + "\n" for d in items), encoding="utf-8")
        self.summary = run(self.source, self.directory, mode="english", article_body=True)

    def choices(self, **votes):
        selected = list(range(1, 6))
        path = self.root / f"private-vote-{len(votes)}.json"
        data = {"schema": "klaryon.review.v1", "page": _page_key(self.summary, selected),
                "selection": selected, "decisions": [
                    {"row": int(key[1:]), "choice": choice} for key, choice in votes.items()]}
        path.write_text(json.dumps(data), encoding="utf-8")
        return str(path)

    def refresh(self, name=None, entries=None, **fields):
        if name:
            data = "".join(json.dumps(d) + "\n" for d in entries)
            (self.directory / name).write_text(data, encoding="utf-8")
        s = {**self.summary, **fields}
        files = {key: file_info(self.directory / key) for key in OUTPUTS}
        s["integrity"] = manifest(s, s["integrity"]["source_sha256"], files)
        (self.directory / "summary.json").write_text(json.dumps(s), encoding="utf-8")

    def test_mixed_run_with_votes_and_no_text_or_ids(self):
        before = {p: p.read_bytes() for p in self.directory.iterdir()}
        f = self.choices(r1="excluded", r3="reconsider", r4="later")
        output = StringIO()
        with redirect_stdout(output):
            code = main(["report", str(self.directory), "--out", str(self.page), "--decisions", f, f])
        self.assertEqual(code, 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result["documents"], 6)
        self.assertEqual(result["written"], 2)
        self.assertEqual(result["duplicates"], {"exact": 1})
        self.assertEqual(result["empty_with_review"], 1)
        self.assertEqual(result["empty_without_review"], 2)
        self.assertEqual(result["empty_without_review_inputs"], [5, 6])
        self.assertEqual(result["no_extracted_blocks"], 1)
        self.assertEqual(result["documents_with_review"], 4)
        self.assertEqual(result["masked_occurrences"], 1)
        self.assertEqual(result["clean_characters"], self.summary["clean_characters"])
        self.assertEqual(result["blocks"], dict(review=3, keep=1, partial=2, drop=1))
        self.assertEqual(result["drop_groups"], {"Page navigation": 1})
        self.assertEqual(result["review_groups"], {"Article layout": 2, "English sentences": 2,
                                                   "Interface or position": 1})
        self.assertEqual(result["choices"], dict(rows=5, pending=2, excluded=1, reconsider=1, later=1))
        self.assertEqual(result["decision_files"], 2)
        self.assertEqual(result["repeated_decisions"], 3)
        self.assertEqual(result["next_pending"], 2)
        self.assertEqual(result["reconsider_rows"], [3])
        self.assertEqual(result["later_rows"], [4])
        html = self.page.read_text(encoding="utf-8")
        for term in ("private-", "lighthouse", "expedition", "She go", "Survey", "jane", "@example",
                     self.summary["integrity"]["checksum"], str(self.root)):
            self.assertNotIn(term, html + output.getvalue())
        self.assertIn("Article body", html)
        self.assertIn("5, 6", html)
        self.assertNotIn("<script", html)
        self.assertNotIn("https://", html)
        style = html.split("<style>")[1].split("</style>")[0]
        digest = b64encode(sha256(style.encode()).digest()).decode("ascii")
        self.assertIn(f"default-src 'none'; style-src 'sha256-{digest}'", html)
        self.assertEqual(before, {p: p.read_bytes() for p in self.directory.iterdir()})

    def test_hidden_labels_are_grouped_without_disclosure(self):
        audit = self.entries("audit.jsonl")
        audit[-1]["blocks"][0]["reason"] = ["sensitive_token"]
        reasons = dict(self.summary["reasons"])
        del reasons["navigation"]
        self.refresh("audit.jsonl", audit, reasons=dict(reasons, sensitive_token=1))
        data = build_report(self.directory, self.page)
        self.assertEqual(data["drop_groups"], {"Other": 1})
        self.assertNotIn("sensitive_token", json.dumps(data) + self.page.read_text(encoding="utf-8"))

    def test_empty_queues_and_bounded_examples(self):
        for i, content in enumerate(("<script>hidden</script>", "<p>A traveler stopped to take a picture.</p>")):
            with self.subTest(i=i):
                self.source.write_text("".join(json.dumps({"id": str(j), "html": content}) + "\n"
                                               for j in range(15)), encoding="utf-8")
                folder = self.root / f"run-{i}"
                run(self.source, folder, dedup="none")
                data = build_report(folder, self.root / f"report-{i}.htm")
                self.assertEqual(data["written"], 15 * i)
                self.assertIsNone(data["next_pending"])
                self.assertFalse(data["choices"]["rows"])
                self.assertEqual(data["no_extracted_blocks"], 15 * (1 - i))
                self.assertEqual(data["empty_without_review_inputs"], [] if i else [1, 2, 3, 4, 5, 6])

    def test_near_and_exact_copies_all_flags(self):
        text = ("The town's library received an unusual donation last weekend. A local family found "
                "dozens of old photographs while preparing to move to a smaller apartment. Volunteers "
                "placed each picture in an envelope and recorded the names of any people they recognized. "
                "The librarians added dates wherever possible and arranged the collection by location.")
        data = [text, text, text.replace("'", "\u2019")]
        self.source.write_text("".join(json.dumps({"id": str(i), "text": s}) + "\n"
                                       for i, s in enumerate(data)), encoding="utf-8")
        folder = self.root / "near"
        run(self.source, folder, dedup="near", mode="english", audit_near=True, article_body=True,
            review_noise=True, review_repeats=True, wrapped_prose=True, review_boilerplate=True,
            audit_information=True, audit_coherence=True, audit_density=True, audit_corpus=True)
        result = build_report(folder, self.page)
        self.assertEqual(result["duplicates"], {"near": 1, "exact": 1})
        self.assertIn("Corpus audit", self.page.read_text(encoding="utf-8"))

    def test_destinations_and_inconsistent_votes_never_replace_files(self):
        with self.assertRaises(ValueError):
            build_report(self.directory, self.directory / "extra.html")
        with self.assertRaises(ValueError):
            build_report(self.directory, self.root / "other.json")
        first, second = self.choices(r1="excluded"), self.choices(r1="reconsider", r2="later")
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            build_report(self.directory, self.page, decisions=[first, second])
        self.assertFalse(self.page.parent.exists())
        build_report(self.directory, self.page)
        initial = self.page.read_bytes()
        with self.assertRaisesRegex(FileExistsError, "new report page"):
            build_report(self.directory, self.page, decisions=[first])
        self.assertEqual(self.page.read_bytes(), initial)

    def entries(self, name):
        return [json.loads(line) for line in (self.directory / name).read_bytes().splitlines()]

    def test_updated_checksums_cannot_hide_misaligned_records(self):
        originals = {name: self.entries(name) for name in OUTPUTS}
        changes = [
            ("clean.jsonl", lambda items: items.reverse()),
            ("clean.jsonl", lambda items: items[0].update(text=" ")),
            ("clean.jsonl", lambda items: items[0].update(text="different")),
            ("audit.jsonl", lambda items: items[-1].update(id=items[0]["id"])),
            ("audit.jsonl", lambda items: items[1]["duplicate"].update(of=items[3]["id"])),
            ("audit.jsonl", lambda items: items[1]["duplicate"].update(kind="near")),
            ("audit.jsonl", lambda items: items[1]["duplicate"].update(kind="unspecified")),
            ("audit.jsonl", lambda items: items[0].update(written=1)),
            ("audit.jsonl", lambda items: items[3].update(written=False)),
            ("audit.jsonl", lambda items: items[-1]["blocks"][0].update(action="other")),
            ("audit.jsonl", lambda items: items[-1]["blocks"][0].update(masks=False)),
            ("audit.jsonl", lambda items: items[-1]["blocks"][0].update(reason=[])),
            ("review.jsonl", lambda items: items[1].update(id=items[-1]["id"])),
        ]
        for i, (file, mutate) in enumerate(changes):
            with self.subTest(i=i):
                rows = self.entries(file)
                mutate(rows)
                self.refresh(file, rows)
                with self.assertRaisesRegex(ValueError, "Inconsistent"):
                    build_report(self.directory, self.page)
                self.assertFalse(self.page.parent.exists())
                self.refresh(file, originals[file])

    def test_recomputed_counts_and_stored_checksums(self):
        for name, value in (("masked_occurrences", 0), ("sentences_for_review", 1),
                            ("reasons", {}), ("blocks_before_dedup", {}), ("duplicates", {"near": 1})):
            with self.subTest(name=name):
                self.refresh(**{name: value})
                with self.assertRaisesRegex(ValueError, "Inconsistent"):
                    build_report(self.directory, self.page)
        self.refresh()
        with (self.directory / "audit.jsonl").open("ab") as stream:
            stream.write(b" ")
        errors = StringIO()
        with redirect_stderr(errors):
            code = main(["report", str(self.directory), "--out", str(self.page)])
        self.assertEqual(code, 1)
        self.assertIn("mismatch", errors.getvalue())
        self.assertNotIn("private-", errors.getvalue())
        self.assertFalse(self.page.parent.exists())


if __name__ == "__main__":
    unittest.main()
