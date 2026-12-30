"""Explicit SRT and WebVTT inputs, cue boundaries and failure safety."""

from contextlib import redirect_stderr
import gzip
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.cli import main
from klaryon.pipeline import run
from klaryon.records import records
from klaryon.report import build_report
from klaryon.review import build_review
from klaryon.verify import verify_run


SRT = """7
00:00:00,100 --> 00:00:02,050
Do not

9
00:00:02,080 --> 00:00:03,000
change the <i>signal</i>
above 77

11
00:00:03,000 --> 00:00:04,100 X1:1 X2:40 Y1:5 Y2:62
MHz until the measurement ends.

12
00:00:05,000 --> 00:00:06,000
No.

13
00:00:07,000 --> 00:00:08,000
No.
"""
VTT = """WEBVTT Local sample
Language: en

NOTE Contact someone@example.org

STYLE
::cue {color: yellow}

REGION
id:top

private-label
00:00.200 --> 00:02.000 align:start position:10%,line-left
<v.sky A>We did not

00:02.100 --> 00:03.000 line:90% size:60%
<v A>go below <b>12</b> &amp; <c.test>17</c> <00:02.800>°C.

00:03.000 --> 00:04.800 region:top
<v B>She go home. The readings were stable for a week.</v>
"""


def one(*lines, fmt="vtt"):
    header = "WEBVTT\n\n" if fmt == "vtt" else ""
    return filter_document(header + "\n\n".join(lines), input_format=fmt)


def texts(result, action):
    return [d.block.text for d in result.decisions if d.action == action]


class SubtitleTests(unittest.TestCase):
    def test_timing_is_recoverable_and_short_turns_can_repeat(self):
        expected = "Do not change the signal above 77 MHz until the measurement ends.\n\nNo.\n\nNo."
        for eol in ("\n", "\r\n", "\r"):
            for mode in ("combined", "english"):
                with self.subTest(eol=eol, mode=mode):
                    result = filter_document("\ufeff" + SRT.replace("\n", eol), input_format="srt",
                                             mode=mode, review_noise=True, review_repeats=True)
                    self.assertEqual(result.text, expected)
                    kept = [d.block.cues for d in result.decisions if d.action == "keep"]
                    self.assertEqual(kept, [(1, 3), (4, 4), (5, 5)])
                    timings = texts(result, "review")
                    self.assertEqual(len(timings), 5)
                    self.assertTrue(timings[0].startswith("7\n00:00:00,100"))
                    self.assertIn("Y2:62", timings[2])
                    self.assertTrue(all("-->" in t for t in timings))

    def test_webvtt_header_speakers_and_review_offsets(self):
        result = filter_document(VTT, input_format="vtt", mode="english")
        self.assertEqual(result.text,
                         "We did not go below 12 & 17 °C.\n\nThe readings were stable for a week.")
        first, note, style, region, timing1, timing2, kept, timing3, part = result.decisions
        self.assertTrue(all(d.reasons == ("subtitle_metadata",) for d in (first, note, style, region)))
        self.assertEqual((note.block.text, note.masks), ("NOTE Contact [EMAIL]", 1))
        self.assertIn("private-label", timing1.block.text)
        self.assertIn("<v.sky A>", timing1.block.text)
        self.assertIn("<00:02.800>", timing2.block.text)
        self.assertEqual(kept.block.cues, (1, 2))
        self.assertEqual(part.block.cues, timing3.block.cues)
        self.assertEqual(part.action, "partial")
        span, = part.review_spans
        self.assertEqual(part.block.text[span.start:span.end], "She go home.")

    def test_distinct_speakers_breaks_and_overlaps(self):
        first = "00:00.000 --> 00:02.000\n<v A>before dawn"
        for cue in ("00:02.000 --> 00:04.000\n<v B>the team left",
                    "00:01.500 --> 00:04.000\n<v A>the team left",
                    "00:03.001 --> 00:04.000\n<v A>the team left",
                    "00:02.000 --> 00:04.000\nthe team left"):
            with self.subTest(cue=cue):
                self.assertEqual(one(first, cue).text, "before dawn\n\nthe team left")
        close = "00:03.000 --> 00:04.000\n<v A>the team left"
        self.assertEqual(one(first, close).text, "before dawn the team left")
        self.assertEqual(one(first, "NOTE Interrupted", close).text, "before dawn\n\nthe team left")
        result = one("00:00.000 --> 00:02.000\n<v A>First</v><v B>second</v>\n<v A>third")
        self.assertEqual(result.text, "First\n\nsecond\n\nthird")
        self.assertEqual([d.block.cues for d in result.decisions if d.action == "keep"], [(1, 1)] * 3)
        self.assertEqual(one("00:00.000 --> 00:00.800\n- Wait.\n- No.").text, "- Wait.\n\n- No.")

    def test_markup_and_numeric_prefixes_are_not_markdown(self):
        samples = [
            ("2021. The test began in May.", "2021. The test began in May."),
            ("#3 in the table", "#3 in the table"),
            ("- 5 degrees &lt; 12 degrees", "- 5 degrees < 12 degrees"),
            ("A --> B and 3 < 5 > 1.", "A --> B and 3 < 5 > 1."),
            ("The <b>new</b> value is <i>15</i>&nbsp;&#176;C.", "The new value is 15 °C."),
            ("A literal &lt;i&gt; followed by <unknown>.", "A literal <i> followed by <unknown>."),
            ("Email jo<i>in</i>@example.org today.", "Email [EMAIL] today."),
        ]
        for raw, expected in samples:
            with self.subTest(raw=raw):
                doc = "00:01:02.000 --> 00:01:03.000\n" + raw
                self.assertEqual(one(doc).text, expected)
                self.assertEqual(one(doc, fmt="srt").text, expected)

    def test_do_not_treat_plain_records_as_timed_text(self):
        plain = filter_document(SRT)
        self.assertIn("-->", plain.text)
        self.assertFalse(any(d.block.cues for d in plain.decisions))
        with self.assertRaises(ValueError):
            filter_document(VTT, input_format="sub")

    def test_abbreviations_units_and_turn_limits(self):
        for prefix, suffix in (("Dr.", "Morgan took the lead."), ("Do not", "SET the limit."),
                               ("The power was 21", "MW in December."), ("We recorded", "- 5 °C.")):
            with self.subTest(prefix=prefix):
                data = one("00:00.000 --> 00:01.000\n" + prefix,
                           "00:01.000 --> 00:02.000\n" + suffix)
                self.assertEqual(data.text, prefix + " " + suffix)
        cues = [f"00:{i:02d}.000 --> 00:{i+1:02d}.000\nword{i}" for i in range(25)]
        result = one(*cues)
        self.assertEqual([d.block.cues for d in result.decisions if d.action == "keep"],
                         [(1, 12), (13, 24), (25, 25)])
        self.assertEqual(result.text.split(), [f"word{i}" for i in range(25)])

    def test_suspicious_rows_stay_available_and_baseline_is_separate(self):
        result = one("00:00.000 --> 00:01.000\nPlease check the \ufffd\ufffd before continuing.",
                     "00:02.000 --> 00:03.000\nSubscribe to our newsletter.")
        self.assertFalse(result.text)
        self.assertEqual(sum(d.reasons == ("subtitle_check",) for d in result.decisions), 2)
        baseline = filter_document(SRT, input_format="srt", mode="baseline")
        self.assertNotIn("No.", baseline.text)
        self.assertIn("77 MHz", baseline.text)
        self.assertEqual(len(texts(baseline, "review")), 5)

    def test_malformed_input_fails_without_exposing_payloads(self):
        srt = [
            "", "1", "1\n00:00:01,000 --> 00:00:03,000",
            "00:60:00,000 --> 00:60:03,000\ninvalid",
            "00:00:00,000 --> 00:00:02,300 extra\ninvalid",
            "00:00:00,000 --> 00:00:02,300\n<i></i>",
            "00:01.000 --> 00:02.000\ninvalid",
            "00:00:00,000 --> 00:00:02,300\ninvalid\n00:00:03,000 --> 00:00:04,000\nsecond",
        ]
        vtt = [
            "WEBVTT", "WEBVTT\n\nNOTE Nothing here",
            "\nWEBVTT\n\n00:00.000 --> 00:01.000\ninvalid", "00:00.000 --> 00:01.000\ninvalid",
            "WEBVTT\n00:00.000 --> 00:01.000\ninvalid",
            "WEBVTT\n\n00:00.000 --> 00:00.000\ninvalid",
            "WEBVTT\n\n00:04.000 --> 00:03.000\ninvalid",
            "WEBVTT\n\n00:01,000 --> 00:02,000\ninvalid",
            "WEBVTT\n\nNOTE missing break\n00:00.000 --> 00:01.000\ninvalid",
            "WEBVTT\n\n00:00.000 --> 00:01.000 unknown:1\ninvalid",
        ]
        for kind, group in (("srt", srt), ("vtt", vtt)):
            for source in group:
                with self.subTest(kind=kind, source=source), self.assertRaises(ValueError) as cm:
                    filter_document(source, input_format=kind)
                self.assertNotIn("invalid", str(cm.exception))

    def test_gzip_and_plain_replay_report_and_review(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            for kind, raw in (("srt", SRT), ("vtt", VTT)):
                with self.subTest(kind=kind):
                    src, archive = root / ("sample." + kind), root / ("sample." + kind.upper() + ".GZ")
                    src.write_bytes(("\ufeff" + raw.replace("\n", "\r\n")).encode())
                    archive.write_bytes(gzip.compress(src.read_bytes()))
                    self.assertEqual(list(records(archive)), [("1", kind, raw.replace("\n", "\r\n"))])
                    folder = root / kind
                    options = dict(mode="english", review_repeats=True, review_noise=True,
                                   audit_corpus=True, audit_density=True, audit_information=True,
                                   audit_coherence=True, audit_near=True, review_boilerplate=True)
                    summary = run(archive, folder, **options)
                    plain = run(src, root / (kind + "-plain"), **options)
                    self.assertEqual(summary["integrity"], plain["integrity"])
                    self.assertTrue(verify_run(folder, source=src)["input_checksum_verified"])
                    clean = json.loads((folder / "clean.jsonl").read_bytes())["text"]
                    self.assertNotIn("-->", clean)
                    self.assertNotIn("private-label", clean)
                    audit = json.loads((folder / "audit.jsonl").read_bytes())
                    self.assertNotIn("private-label", str(audit))
                    timings = [b for b in audit["blocks"] if b["kind"] == "timing"]
                    self.assertEqual([b["cues"] for b in timings],
                                     [[i, i] for i in range(1, 6 if kind == "srt" else 4)])
                    report = build_report(folder, root / f"{kind}.html")
                    review_path = root / f"{kind}-review.html"
                    shown = build_review(folder, review_path, hide_text=True)
                    self.assertEqual(report["choices"]["rows"], shown["shown"])
                    page = review_path.read_text(encoding="utf-8")
                    self.assertIn('"cues":[1,1]', page)
                    self.assertNotIn("private-label", page)
                    self.assertNotIn("someone@", (folder / "review.jsonl").read_text(encoding="utf-8"))

    def test_failure_at_late_cue_is_atomic_and_private(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            src, folder = root / "broken.srt", root / "output"
            src.write_text(SRT + "\n55\nsecret-invalid-timestamp\nhidden payload\n", encoding="utf-8")
            errors = StringIO()
            with redirect_stderr(errors):
                status = main(["filter", str(src), "--out", str(folder)])
            self.assertEqual(status, 1)
            self.assertIn("subtitle cue starting at line", errors.getvalue())
            self.assertNotIn("secret", errors.getvalue())
            self.assertNotIn("hidden payload", errors.getvalue())
            self.assertEqual(list(root.iterdir()), [src])


class GrowingCaptionTests(unittest.TestCase):
    def captions(self, turns, voice="A"):
        return "WEBVTT\n\n" + "\n\n".join(
            f"00:{i:02d}.000 --> 00:{i + 1:02d}.000\n<v {voice}>{line}</v>"
            for i, line in enumerate(turns)
        )

    def test_review_exact_growth_and_retain_the_full_turn(self):
        lines = ["The team", "The team returned to the station",
                 "The team returned to the station before dark."]
        source = self.captions(lines)
        normal = filter_document(source, input_format="vtt")
        self.assertEqual(normal.text, "\n\n".join(lines))
        result = filter_document(source, input_format="vtt", review_repeats=True)
        self.assertEqual(result.text, lines[-1])
        previews = [d for d in result.decisions if d.reasons == ("subtitle_preview",)]
        self.assertEqual([d.block.text for d in previews], lines[:2])
        self.assertEqual([d.block.cues for d in previews], [(1, 1), (2, 2)])
        self.assertTrue(all(d.action == "review" for d in previews))
        self.assertEqual(result.decisions[-1].block.cues, (3, 3))

    def test_require_matching_words_speakers_times_and_an_ending(self):
        a = "They started"
        b = a + " working at the station"
        c = b + " before dawn."
        data = self.captions([a, b, c])
        cases = [self.captions(lines) for lines in (
            [a, c], [a, b, c[:-1]], [a, b, c.replace("the", "another")],
            [a, a, c], ["No.", "No.", "No."], ["One", "One day", "One day later."],
            [a, b, b + "ary."], [a, b, c[:-1] + " with a@example.org."],
            ["The water level", "The water level rose to 2", "The water level rose to 23 meters."],
        )]
        cases += [data.replace("<v A>", "<v B>", 1), data.replace("00:01.000", "00:00.200", 1),
                  data.replace("00:01.000 -->", "NOTE A timing break\n\n00:01.000 -->")]
        for case in cases:
            with self.subTest(case=case):
                result = filter_document(case, input_format="vtt", review_repeats=True)
                self.assertFalse(any(d.block.kind == "preview" for d in result.decisions))

    def test_excluded_and_masked_sources_do_not_cancel_other_groups(self):
        lines = [
            "The team", "The team checked every instrument", "The team checked every instrument twice.",
            "He go", "He go to the field", "He go to the field station.",
            "They tested", "They tested the new address", "They tested the new address 192.0.2.1.",
        ]
        result = filter_document(self.captions(lines), input_format="vtt", mode="english",
                                 review_noise=True, review_repeats=True)
        previews = [d.block.cues for d in result.decisions if d.block.kind == "preview"]
        self.assertEqual(previews, [(1, 1), (2, 2)])
        self.assertIn(lines[2], result.text)
        self.assertIn("They tested the new address [IP].", result.text)
        self.assertNotIn("192.0.2.1", repr(result))

    def test_source_cue_is_traceable_on_disk_and_in_review(self):
        with TemporaryDirectory() as scratch:
            root = Path(scratch)
            src, folder = root / "growth.vtt", root / "run"
            src.write_text(self.captions(["Do not", "Do not turn off the pump",
                                          "Do not turn off the pump until tomorrow."]), encoding="utf-8")
            run(src, folder, review_repeats=True)
            blocks = json.loads((folder / "audit.jsonl").read_bytes())["blocks"]
            self.assertEqual([b["covered_by_cue"] for b in blocks if b["kind"] == "preview"], [3, 3])
            self.assertEqual([b["cues"] for b in blocks if b["action"] == "keep"], [[3, 3]])
            report = build_report(folder, root / "report.html")
            self.assertEqual(report["review_groups"]["Repetition"], 2)
            dest = root / "see.html"
            build_review(folder, dest, reason="subtitle_preview", hide_text=True)
            self.assertEqual(dest.read_text(encoding="utf-8").count('"covered_by_cue":3'), 2)
            self.assertTrue(verify_run(folder, source=src)["replayed"])


if __name__ == "__main__":
    unittest.main()
