"""Blind inspection draws positions without letting the policy choose the random sample."""

from base64 import b64encode
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.samples import _sample, build_sample, score_sample


FIRST = "The river continued to rise in the afternoon as rain fell in the hills above the bridge."
LAST = "We collected another round of water samples and returned to the station before sunset."


def html(index):
    return (f"<main><h1>Lesson {index}</h1><p>{FIRST}</p><section id='detail'>"
            "<h2>Measurements<a class='headerlink' href='#detail'>¶</a></h2>"
            f"<p>{LAST}</p><nav>Archive</nav></section></main>")


def row(i):
    return {"id": f"hidden-id-{i}", "source": "hidden-source", "html": html(i)}


def payload(page):
    content = page.read_text(encoding="utf-8")
    return json.loads(content.split('<script type="application/json" id="data">')[1].split("</script>")[0])


def write_answers(source, path, votes):
    data = {k: source[k] for k in ("sample", "schema", "settings")}
    path.write_text(json.dumps({**data, "answers": votes}), encoding="utf-8")
    return path


class Samples(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        self.source = self.folder / "source.jsonl"
        self.page = self.folder / "page.html"
        self.answer = self.folder / "answers.json"
        self.source.write_text(json.dumps(row(0)) + "\n", encoding="utf-8")

    def test_random_and_extra_draws_match_full_independent_sort(self):
        items = [row(i) for i in range(15)]
        self.source.write_text("\n".join(map(json.dumps, items)), encoding="utf-8")
        eligible = set()
        differences = set()
        for i, item in enumerate(items, 1):
            outputs = [filter_document(item["html"], input_format="html", **options)
                       for options in ({"mode": "baseline"}, {}, {"article_body": True})]
            for j, decisions in enumerate(zip(*(r.decisions for r in outputs), strict=True)):
                eligible.add((i, j))
                if len({d.kept_text for d in decisions}) > 1:
                    differences.add((i, j))
        for seed in (0, 317, 2**32-1):
            def draw(pool, stream):
                def rank(pair):
                    return sha256(f"{seed}/{stream}/{pair[0]}/{pair[1]}".encode()).digest()
                return sorted(pool, key=rank)
            for size, extra in ((1, 0), (5, 10), (30, 20), (50, 70), (500, 0)):
                sample = _sample(self.source, size=size, disagreements=extra, seed=seed)
                first = set(draw(eligible, "random")[:size])
                second = set(draw(differences - first, "differences")[:extra])
                self.assertEqual([e.location for e in sample.items], draw(first | second, "order"))
                self.assertEqual(sample.extra, second)
                self.assertEqual(sample.summary()["random"], len(first))
                self.assertEqual(sample.population["disagreements"], len(differences))

    def test_identical_page_after_repacking_and_opaque_selection(self):
        build_sample(self.source, self.page, seed=73)
        alt = self.folder / "second.htm"
        stream = self.folder / "data.ndjson.gz"
        with gzip.open(stream, "wt", encoding="utf-8") as f:
            print(json.dumps(row(0), separators=(",", ":")), file=f)
        build_sample(stream, alt, seed=73)
        self.assertEqual(self.page.read_bytes(), alt.read_bytes())
        data = payload(alt)
        self.assertEqual(set(data), {"sample", "schema", "settings", "cards"})
        self.assertTrue(all(set(c) == {"text", "before", "after", "clipped"} for c in data["cards"]))
        for term in ("hidden-id-", "hidden-source", 'href="#detail"', "heading_marker", "block_copy"):
            self.assertNotIn(term, self.page.read_text(encoding="utf-8"))
        self.assertNotEqual(data["sample"], _sample(self.source, size=75, disagreements=0, seed=74).key)

    def test_context_never_crosses_records_and_masks_before_clipping(self):
        source = [
            {"id": "q", "text": "First record\n\nContact first@example.com to see the report."},
            {"id": "r", "text": "Second record\n\nNext paragraph\n\n" + "z" * 300},
        ]
        self.source.write_text("\n".join(map(json.dumps, source)), encoding="utf-8")
        report = build_sample(self.source, self.page)
        self.assertNotIn("report.", json.dumps(report))
        data = payload(self.page)
        self.assertNotIn("first@example.com", json.dumps(data))
        cards = {c["text"]: c for c in data["cards"]}
        self.assertIn("[EMAIL]", cards["First record"]["after"])
        self.assertEqual(cards["Second record"]["before"], "")
        self.assertFalse(cards["Contact [EMAIL] to see the report."]["after"])
        self.assertEqual(cards["Next paragraph"]["after"], "z" * 240 + "…")

    def test_source_markup_is_inert_and_executable_content_is_pinned(self):
        source = self.folder / "page.txt"
        injection = "</script><img src=x onerror=alert(1)> & {{payload}}"
        source.write_text(injection, encoding="utf-8")
        build_sample(source, self.page)
        content = self.page.read_text(encoding="utf-8")
        self.assertNotIn("<img", content)
        self.assertEqual(payload(self.page)["cards"][0]["text"], injection)
        self.assertEqual(content.count("</script>"), 2)
        for tag in ("style", "script"):
            data = content.split("<" + tag + ">", 1)[1].split("</" + tag + ">", 1)[0].encode()
            digest = b64encode(sha256(data).digest()).decode("ascii")
            self.assertIn(f"{tag}-src 'sha256-{digest}'", content)
        self.assertIn("default-src 'none'", content)
        self.assertNotIn("innerHTML", content)

    def test_clipped_passage_is_never_scored_as_complete(self):
        source = self.folder / "long.txt"
        source.write_text("a" * 8200 + "private tail", encoding="utf-8")
        self.assertEqual(build_sample(source, self.page)["clipped"], 1)
        data = payload(self.page)
        self.assertNotIn("private tail", str(data))
        self.assertEqual(len(data["cards"][0]["text"]), 8192)
        for v in ("keep", "omit", "mixed"):
            with self.assertRaisesRegex(ValueError, "clipped"):
                score_sample(source, [write_answers(data, self.answer, [v])])
        for v in (None, "unsure"):
            result = score_sample(source, [write_answers(data, self.answer, [v])])
            self.assertEqual(result["results"]["random"]["labels"][v or "pending"], 1)

    def test_partial_keep_and_review_count_separately(self):
        build_sample(self.source, self.page)
        data = payload(self.page)
        votes = ["omit" if c["text"] in {"Lesson 0", "Archive"} else "keep" for c in data["cards"]]
        report = score_sample(self.source, [write_answers(data, self.answer, votes)], examples=5)
        random = report["results"]["random"]
        self.assertEqual(random["rows"], 5)
        self.assertEqual(random["labels"]["omit"], 2)
        self.assertEqual(random["policies"]["article"]["keep"], {"all": 2, "part": 1, "none": 0})
        self.assertEqual(random["policies"]["combined"]["keep"]["all"], 3)
        self.assertEqual(random["policies"]["combined"]["omit"]["all"], 1)
        self.assertEqual(random["policies"]["article"]["omit"]["none"], 2)
        self.assertEqual(random["examples"]["missed"][0]["block"], 2)
        self.assertEqual(random["examples"]["unwanted"][0]["record"], 1)
        self.assertEqual(report["results"]["disagreements"]["rows"], 0)
        self.assertNotIn("hidden-id", json.dumps(report))
        self.assertNotIn("Measurements", json.dumps(report))

    def test_merge_partial_forms_and_quarantine_conflicts(self):
        build_sample(self.source, self.page)
        data = payload(self.page)
        a = write_answers(data, self.answer, ["keep", None, "omit", None, None])
        b = write_answers(data, self.folder / "b.json", ["unsure", "mixed", "omit", None, "keep"])
        report = score_sample(self.source, [a, b, a], examples=10)
        result = report["results"]["random"]
        self.assertEqual(result["labels"], dict(keep=1, omit=1, mixed=1, unsure=0, pending=1, conflict=1))
        self.assertEqual(len(result["examples"]["unresolved"]), 3)
        self.assertEqual(report["files"], 3)
        self.assertEqual(score_sample(self.source, [b, a], examples=10)["results"], report["results"])
        for policy in result["policies"].values():
            for label in ("keep", "omit"):
                self.assertEqual(sum(policy[label].values()), 1)

    def test_differences_never_inflate_the_random_totals(self):
        options = dict(seed=2, size=1, disagreements=3)
        build_sample(self.source, self.page, **options)
        data = payload(self.page)
        votes = ["keep"] * len(data["cards"])
        a = write_answers(data, self.answer, votes)
        report = score_sample(self.source, [a])
        self.assertEqual(report["results"]["random"]["labels"]["keep"], 1)
        self.assertEqual(report["results"]["disagreements"]["labels"]["keep"], len(votes) - 1)
        self.assertGreater(report["disagreements"], 0)
        self.assertNotIn("examples", report["results"]["random"])
        original = self.source.read_text(encoding="utf-8")
        for field in ("source", "html", "id"):
            changed = row(0)
            changed[field] += "new"
            self.source.write_text(json.dumps(changed), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Wrong input"):
                score_sample(self.source, [a])
        self.source.write_text(original, encoding="utf-8")

    def test_checked_answers_reject_wrong_shape_schema_and_identity(self):
        build_sample(self.source, self.page)
        data = payload(self.page)
        write_answers(data, self.answer, [None] * 5)
        original = json.loads(self.answer.read_bytes())
        for delta in (
            {"settings": {}}, {"settings": {**data["settings"], "size": True}},
            {"settings": {**data["settings"], "seed": 1}}, {"schema": "klaryon.review.v1"},
            {"settings": {**data["settings"], "extra": 0}}, {"sample": "wrong"},
            {"answers": []}, {"answers": ["keep"] * 501}, {"text": "field"},
            {"answers": [1] * 5}, {"answers": [["keep"]] * 5}, {"answers": ["invalid"] * 5},
        ):
            self.answer.write_text(json.dumps({**original, **delta}), encoding="utf-8")
            with self.assertRaises(ValueError):
                score_sample(self.source, [self.answer])
        for bad in (b"[]", b"\xff", b"{}" * 70000, b"[[[", b'{"sample":NaN}',
                    b'{"schema":"old",' + json.dumps(original)[1:].encode()):
            self.answer.write_bytes(bad)
            with self.assertRaises(ValueError):
                score_sample(self.source, [self.answer])
        with self.assertRaises(ValueError):
            score_sample(self.source, iter(()))
        with self.assertRaises(ValueError):
            score_sample(self.source, [self.answer], examples=True)

    def test_invalid_late_input_never_creates_output(self):
        first = self.source.read_bytes()
        for invalid in (first, b"invalid", b'{"id":"second","html":42}'):
            self.source.write_bytes(first + invalid)
            with self.assertRaises(ValueError) as exc:
                build_sample(self.source, self.page, size=1)
            self.assertNotIn("hidden-id", str(exc.exception))
            self.assertFalse(self.page.exists())

    def test_bounds_and_no_overwrites(self):
        for opts in (dict(size=0), dict(size=True), dict(size=501), dict(seed=-1), dict(seed=2**32),
                     dict(seed=1.0), dict(disagreements=False), dict(disagreements=-1),
                     dict(disagreements=100, size=401)):
            with self.assertRaises(ValueError):
                build_sample(self.source, self.page, **opts)
        with self.assertRaises(ValueError):
            build_sample(self.source, self.folder / "page.txt")
        with self.assertRaises(ValueError):
            build_sample(self.folder, self.page)
        self.page.write_bytes(b"existing")
        with self.assertRaises(FileExistsError):
            build_sample(self.source, self.page)
        self.assertEqual(self.page.read_bytes(), b"existing")

    def test_empty_documents_and_empty_ballots(self):
        self.source.write_bytes(b"")
        summary = build_sample(self.source, self.page)
        self.assertEqual(summary["population"]["documents"], 0)
        self.assertEqual(payload(self.page)["cards"], [])
        answers = write_answers(payload(self.page), self.answer, [])
        report = score_sample(self.source, [answers])
        self.assertEqual(report["results"]["random"]["rows"], 0)

    def test_command_line_outputs_no_passages(self):
        def command(*args):
            result = subprocess.run([sys.executable, "-B", "-W", "error", "-m", "klaryon", *args],
                                    capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn(b"hidden-id", result.stdout)
            self.assertNotIn(b"river", result.stdout)
            return json.loads(result.stdout)
        drawn = command("sample", self.source, "--out", self.page, "--size", "4", "--seed", "77")
        data = payload(self.page)
        self.assertEqual(data["sample"], drawn["sample"])
        write_answers(data, self.answer, ["keep", "omit", "unsure", None])
        scored = command("score-sample", self.source, self.answer, "--examples", "1")
        self.assertEqual(scored["results"]["random"]["labels"]["keep"], 1)
        self.assertEqual(scored["settings"], {"size": 4, "seed": 77, "disagreements": 0})
