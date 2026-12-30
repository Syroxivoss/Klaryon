"""Same-card comparisons separate complete answers, partial text and unresolved votes."""

from itertools import product
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from klaryon.samples import _Item, _scores, build_sample, score_sample


class PairedScores(unittest.TestCase):
    def test_all_outcomes_and_both_directions(self):
        options = ("none", "part", "all")
        triples = list(product(options, repeat=3))
        rows = [(_Item((i, 0), values, {}), vote)
                for i, (values, vote) in enumerate(product(triples, ("keep", "omit")), 1)]
        results = _scores(rows, 1, paired=True)
        self.assertEqual(set(results["pairs"]), {"baseline_vs_article", "baseline_vs_combined",
                                                "combined_vs_article"})
        for name, pair in results["pairs"].items():
            first, second = name.split("_vs_")
            for vote, target in (("keep", "all"), ("omit", "none")):
                sample = pair[vote]
                self.assertEqual(sample["outcomes"], {x: dict.fromkeys(options, 3) for x in options})
                self.assertEqual(sample["exact"], dict(both=3, first_only=6, second_only=6, neither=12))
                for direction, examples in sample["examples"].items():
                    case, = examples
                    self.assertEqual(case["label"], vote)
                    self.assertEqual(case["outcomes"][first] == target, direction == "first_only")
                    self.assertEqual(case["outcomes"][second] == target, direction == "second_only")

    def test_equal_totals_can_hide_opposite_errors(self):
        rows = [(_Item((1, 0), ("part", "all", "none"), {}), "keep"),
                (_Item((2, 1), ("all", "part", "all"), {}), "keep"),
                (_Item((3, 0), ("part", "part", "none"), {}), "keep")]
        scores = _scores(rows, 2, paired=True)
        self.assertEqual(scores["policies"]["baseline"], scores["policies"]["combined"])
        pair = scores["pairs"]["baseline_vs_combined"]["keep"]
        self.assertEqual(pair["exact"], dict(both=0, first_only=1, second_only=1, neither=1))
        self.assertEqual(pair["outcomes"]["part"]["part"], 1)
        self.assertEqual(pair["examples"]["first_only"][0]["record"], 2)
        self.assertEqual(pair["examples"]["second_only"][0]["record"], 1)

    def test_exclusion_examples_use_the_correct_policies(self):
        decisions = [("all", "part", "none"), ("none", "none", "part"), ("all", "none", "all")]
        rows = [(_Item((1, i), values, {}), "omit") for i, values in enumerate(decisions)]
        scores = _scores(rows, 1, paired=True)
        pair = scores["pairs"]["combined_vs_article"]["omit"]
        self.assertEqual(pair["exact"], dict(both=0, first_only=2, second_only=1, neither=0))
        self.assertEqual(pair["examples"]["first_only"][0]["block"], 1)
        self.assertEqual(pair["examples"]["second_only"][0]["block"], 0)
        self.assertEqual(pair["outcomes"]["none"]["part"], 1)
        self.assertEqual(pair["outcomes"]["part"]["none"], 1)

    def test_unresolved_votes_have_no_effect(self):
        rows = [(_Item((1, i), ("all", "none", "part"), {}), vote)
                for i, vote in enumerate(("mixed", "pending", "unsure", "conflict"))]
        expected = _scores([], 0, paired=True)["pairs"]
        self.assertEqual(_scores(rows, 0, paired=True)["pairs"], expected)
        for pair in expected.values():
            for data in pair.values():
                self.assertNotIn("examples", data)
                self.assertEqual(sum(data["exact"].values()), 0)
                self.assertEqual(sum(sum(row.values()) for row in data["outcomes"].values()), 0)

    def test_topics_and_random_draws_have_separate_totals(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            paths = [root / f"private-name-{x}.jsonl" for x in "AB"]
            for i, path in enumerate(paths):
                markup = (f"<main><h1>Private title {i}</h1>"
                          "<p>The rain stopped just before we arrived at the northern station.</p>"
                          "<h2>Measurements</h2><p>We sampled the river on three successive mornings.</p>"
                          "<nav>Archive</nav></main>")
                path.write_text(json.dumps(dict(id="private-id", html=markup)), encoding="utf-8")
            page = root / "sample.html"
            answers = root / "answers.json"
            second = root / "second.json"
            built = build_sample(paths[0], page, size=3, disagreements=4, topics=paths[1:])
            payload = page.read_text(encoding="utf-8").split('id="data">')[1].split("</script>")[0]
            self.assertNotIn("baseline", payload)
            ballot = json.loads(payload)
            cards = ballot.pop("cards")
            ballot["answers"] = ["omit" if c["text"].startswith(("Private", "Archive")) else "keep"
                                 for c in cards]
            answers.write_text(json.dumps(ballot), encoding="utf-8")
            conflict = "omit" if ballot["answers"][0] == "keep" else "keep"
            ballot["answers"] = [conflict] + [None] * (len(cards) - 1)
            second.write_text(json.dumps(ballot), encoding="utf-8")
            files = [answers, second, answers]
            ordinary = score_sample(paths[0], files, topics=paths[1:], examples=2)
            report = score_sample(paths[0], files, topics=iter(paths[1:]), paired=True, examples=2)
            self.assertEqual(report["sample"], built["sample"])
            self.assertGreater(report["disagreements"], 0)
            out = subprocess.check_output([sys.executable, "-B", "-m", "klaryon", "score-sample",
                                           paths[0], *files, "--topic", paths[1], "--paired", "--examples", "2"])
            self.assertEqual(json.loads(out), report)
            for private in ("Private title", "northern", "private-name", "private-id"):
                self.assertNotIn(private, out.decode())
            for group in ("random", "disagreements"):
                summary = report["results"][group]
                for key, pair in summary["pairs"].items():
                    for label in ("keep", "omit"):
                        joint = pair[label]
                        self.assertEqual(sum(joint["exact"].values()), summary["labels"][label])
                        parts = [t["results"][group]["pairs"][key][label] for t in report["topics"]]
                        for attr, total in joint["exact"].items():
                            self.assertEqual(sum(p["exact"][attr] for p in parts), total)
                        for p in parts:
                            self.assertNotIn("examples", p)
                self.assertEqual(sum(t["results"][group]["rows"] for t in report["topics"]), report[group])
            self.assertEqual(sum(g["labels"]["conflict"] for g in report["results"].values()), 1)
            for section in [report] + report["topics"]:
                for group in section["results"].values():
                    del group["pairs"]
            self.assertEqual(ordinary, report)

    def test_require_boolean_opt_in(self):
        for value in (0, 1, "true", None):
            with self.assertRaisesRegex(ValueError, "paired"):
                score_sample(Path("unused"), [], paired=value)
