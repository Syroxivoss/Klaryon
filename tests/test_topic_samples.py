"""Uniform draws by input file with a separate, global disagreement sample."""

from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from klaryon.samples import _sample, build_sample, score_sample


def load_page(page):
    text = page.read_text(encoding="utf-8")
    return json.loads(text.split('<script type="application/json" id="data">')[1].split("</script>")[0])


def record(prefix, index):
    return {
        "id": f"hidden-{index}", "source": "hidden-label",
        "text": f"{prefix} {index} heading.\n\n{prefix} {index} includes several observations about rainfall.",
    }


class TopicSamples(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.paths = []
        for tag, count in zip("ABC", (1, 5, 12), strict=True):
            path = self.root / f"hidden-filename-{tag}.jsonl.gz"
            self.write(path, [record(tag, i) for i in range(count)])
            self.paths.append(path)
        self.first, *self.others = self.paths
        self.page = self.root / "page.html"
        self.file = self.root / "votes.json"
        self.options = dict(size=3, disagreements=6, seed=8)

    def write(self, path, records):
        with gzip.open(path, "wt", encoding="utf-8") as f:
            for row in records:
                print(json.dumps(row), file=f)

    def answer(self):
        report = build_sample(self.first, self.page, topics=self.others, **self.options)
        data = load_page(self.page)
        data["answers"] = [{"A": "keep", "B": "omit", "C": "unsure"}[c["text"][0]] for c in data.pop("cards")]
        self.file.write_text(json.dumps(data), encoding="utf-8")
        return report

    def test_one_random_draw_per_topic_and_a_pooled_extra_draw(self):
        groups = [{(i, j) for i in ids for j in (0, 1)} for ids in (range(1, 2), range(2, 7), range(7, 19))]
        differences = {(i, 0) for i in range(1, 19)}
        for size, extra in ((1, 0), (2, 11), (3, 6), (10, 80), (150, 50)):
            for seed in (0, 15, 2**32 - 1):
                def ordered(pool, stream):
                    return sorted(pool, key=lambda k: sha256(f"{seed}/{stream}/{k[0]}/{k[1]}".encode()).digest())

                random = {k for group in groups for k in ordered(group, "random")[:size]}
                additional = set(ordered(differences - random, "differences")[:extra])
                result = _sample(self.first, topics=iter(self.others), seed=seed, size=size, disagreements=extra)
                self.assertEqual(result.extra, additional)
                self.assertEqual([it.location for it in result.items], ordered(random | additional, "order"))
                self.assertEqual([r["random"] for r in result.summary()["topics"]],
                                 [min(size, len(group)) for group in groups])

    def test_answers_do_not_expose_topics_and_scores_keep_them_separate(self):
        report = self.answer()
        self.assertEqual(report["population"], dict(documents=18, blocks=36, disagreements=18))
        self.assertEqual((report["random"], report["disagreements"]), (8, 6))
        self.assertEqual([r["first_record"] for r in report["topics"]], [1, 2, 7])
        for data in (load_page(self.page), json.loads(self.file.read_bytes())):
            self.assertNotIn("topics", data)
            self.assertNotIn("hidden-", str(data))
        self.assertTrue(all(c.keys() == {"text", "clipped", "before", "after"}
                            for c in load_page(self.page)["cards"]))
        scored = score_sample(self.first, [self.file], topics=self.others, examples=3)
        self.assertNotIn("hidden-", str(scored))
        for name in ("random", "disagreements"):
            group = scored["results"][name]
            total = Counter()
            for tag, topic in zip(("keep", "omit", "unsure"), scored["topics"], strict=True):
                part = topic["results"][name]
                self.assertEqual(part["rows"], topic[name])
                self.assertEqual(part["labels"][tag], part["rows"])
                total.update(part["labels"])
            self.assertEqual(dict(total), group["labels"])
            for policy in ("baseline", "combined", "article"):
                for label in ("keep", "omit"):
                    total = Counter()
                    for topic in scored["topics"]:
                        total.update(topic["results"][name]["policies"][policy][label])
                    self.assertEqual(dict(total), group["policies"][policy][label])

    def test_replay_binds_topic_order_and_boundaries(self):
        self.options.update(size=20, disagreements=0)
        self.write(self.others[1], [record("C", i) for i in range(10, 19)])
        self.answer()
        for topics in ([], self.others[:1], reversed(self.others)):
            with self.assertRaises(ValueError):
                score_sample(self.first, [self.file], topics=topics)
        # Keep the exact same records, outcomes and cards. Only one boundary moves.
        old = load_page(self.page)
        self.write(self.others[0], [record("B", i) for i in range(4)])
        self.write(self.others[1], [record("B", 4)] + [record("C", i) for i in range(10, 19)])
        changed = self.root / "moved.html"
        build_sample(self.first, changed, topics=self.others, **self.options)
        self.assertEqual(load_page(changed)["cards"], old["cards"])
        with self.assertRaisesRegex(ValueError, "Wrong input"):
            score_sample(self.first, [self.file], topics=self.others)

    def test_repeated_files_or_ids_stop_publication(self):
        duplicate = self.root / "same.jsonl"
        duplicate.write_text(json.dumps(record("A", 0)), encoding="utf-8")
        for topics in ([self.first], [duplicate], [self.root / "missing.html"]):
            with self.assertRaises(ValueError):
                build_sample(self.first, self.page, topics=topics)
            self.assertFalse(self.page.exists())
        self.write(self.others[-1], [record("C", 0), record("D", 0)])
        with self.assertRaisesRegex(ValueError, "record 8"):
            build_sample(self.first, self.page, topics=self.others)
        self.assertFalse(self.page.exists())

    def test_global_capacity_and_empty_topic(self):
        for size, differences in ((167, 0), (150, 51)):
            with self.assertRaises(ValueError):
                build_sample(self.first, self.page, topics=self.others, size=size, disagreements=differences)
        self.write(self.others[0], [])
        self.answer()
        result = score_sample(self.first, [self.file], topics=self.others)
        empty = result["topics"][1]
        self.assertEqual((empty["random"], empty["disagreements"]), (0, 0))
        self.assertEqual(empty["results"]["random"]["rows"], 0)
        self.assertEqual(result["topics"][2]["first_record"], 2)

    def test_cli_repeatable_topic_option(self):
        self.answer()
        args = ["--topic", self.others[0], "--topic", self.others[1]]
        cmd = [sys.executable, "-B", "-m", "klaryon"]
        another = self.root / "other.html"
        data = subprocess.check_output(cmd + ["sample", self.first, "--out", another,
                                              "--size", "3", "--disagreements", "6", "--seed", "8"] + args)
        self.assertEqual(another.read_bytes(), self.page.read_bytes())
        report = subprocess.check_output(cmd + ["score-sample", self.first, self.file] + args)
        self.assertEqual(json.loads(data)["sample"], json.loads(report)["sample"])
        self.assertEqual(json.loads(report), score_sample(self.first, [self.file], topics=self.others))

    def test_previous_single_file_ballot_replays_without_topic_fields(self):
        previous = {
            "schema": "klaryon.sample.v1",
            "sample": "fa02991c08f8c491ad5797f434e8af1a8f3190732e846aae7865c0af346112b1",
            "settings": dict(size=3, disagreements=2, seed=74),
            "answers": ["keep", None, "omit", "mixed", "keep"],
        }
        self.file.write_text(json.dumps(previous), encoding="utf-8")
        result = score_sample(self.others[0], [self.file])
        self.assertNotIn("topics", result)
        self.assertEqual((result["random"], result["disagreements"]), (3, 2))

    def test_clipped_passages_and_blank_documents(self):
        self.write(self.others[0], [{"id": "blank", "html": "<div></div>"}])
        self.write(self.others[1], [{"id": "long", "text": "C illustrated observation. " * 450}])
        report = self.answer()
        self.assertEqual([t["clipped"] for t in report["topics"]], [0, 0, 1])
        data = json.loads(self.file.read_bytes())
        self.assertEqual(data["answers"].count("unsure"), 1)
        result = score_sample(self.first, [self.file], topics=self.others)
        self.assertEqual([t["random"] for t in result["topics"]], [2, 0, 1])
        self.assertEqual([t["first_record"] for t in result["topics"]], [1, 2, 3])
        data["answers"][data["answers"].index("unsure")] = "keep"
        self.file.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "clipped"):
            score_sample(self.first, [self.file], topics=self.others)

    def test_conflicts_stay_in_their_own_topic_and_draw(self):
        self.answer()
        data = json.loads(self.file.read_bytes())
        other = self.root / "second.json"
        data["answers"] = ["keep" if a == "omit" else None for a in data["answers"]]
        other.write_text(json.dumps(data), encoding="utf-8")
        scored = score_sample(self.first, [self.file, other], topics=iter(self.others), examples=20)
        for name in ("random", "disagreements"):
            summary = scored["results"][name]
            disputed = scored["topics"][1][name]
            self.assertEqual(summary["labels"]["conflict"], disputed)
            self.assertEqual([t["results"][name]["labels"]["conflict"] for t in scored["topics"]],
                             [0, disputed, 0])
            cases = summary["examples"]["unresolved"]
            self.assertEqual(sum(c["label"] == "conflict" for c in cases), disputed)
            for case in cases:
                self.assertEqual(case["label"], "conflict" if 2 <= case["record"] <= 6 else "unsure")
