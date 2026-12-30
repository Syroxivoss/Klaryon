"""Check repeated facts in separately titled, independently described lists."""

from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from klaryon import filter_document
from klaryon.pipeline import run
from klaryon.quality import comparison_decisions
from klaryon.verify import verify_run


NAMES = ("North ridge", "Beacon hill", "River junction")
READINGS = (
    ("Granite", "310 m", "Open", "Three", "4"),
    ("Shale", "485 m", "Closed", "Two", "4"),
    ("Granite", "390 m", "Open", "One", "4"),
)
KEYS = ("Surface", "Elevation", "Access", "Route count", "Station class")
NOTES = (
    "The path climbs through the pine forest before reaching a sheltered rest area beside the smaller bridge.",
    "The upper trail is still closed after a sudden rock fall during the early hours of Monday morning.",
    "Visitors can reach this site from the old railway station by following the path alongside the river.",
)
LEAD = "Each survey records conditions on the day of the visit and includes a short note from a local guide."


def facts(values, keys=KEYS):
    return "<ul>" + "".join(f"<li>{key}: {value}</li>" for key, value in zip(keys, values)) + "</ul>"


def entry(i, *, name=None, note=None, values=None, keys=KEYS, after=False):
    title = name or NAMES[i]
    explanation = f"<p>{note or NOTES[i]}</p>"
    data = facts(values or READINGS[i], keys)
    if after:
        return f"<h2>{title}</h2>{explanation}<h3>Field observations</h3>{data}"
    return f"<p>{i + 1}. {title}</p>{data}{explanation}"


def page(*records, tag="article"):
    return f"<{tag}><h1>Trail guide</h1><p>{LEAD}</p>" + "".join(records) + f"</{tag}>"


def read(html, **options):
    return filter_document(html, input_format="html", article_body=True, **options)


def restored(result):
    return [d for d in result.decisions if "distinct_records" in d.evidence]


class FieldListTests(unittest.TestCase):
    def test_repeated_values_keep_their_distinct_owners(self):
        for tag in ("article", "main"):
            raw = page(*(entry(i) for i in range(3)), tag=tag)
            result = read(raw)
            self.assertEqual([d.kept_text for d in restored(result)], ["Surface: Granite", "Access: Open"])
            self.assertTrue(all(d.reasons == ("list_field",) for d in restored(result)))
            self.assertEqual(result.text.count("Station class: 4"), 1)
            self.assertEqual(result.text.count("Access: Open"), 2)
            self.assertIn("River junction\n\nSurface: Granite\n\nElevation: 390 m", result.text)
            self.assertEqual(read(raw, review_repeats=True).text, result.text)
            self.assertEqual(comparison_decisions(raw, "html")[2], result.decisions)
            self.assertFalse(restored(filter_document(raw, input_format="html")))
            self.assertFalse(restored(filter_document(raw, input_format="html", mode="baseline")))

    def test_repeated_subheading_after_explanation(self):
        raw = page(*(entry(i, after=True) for i in range(3)))
        result = read(raw)
        self.assertEqual([d.kept_text for d in restored(result)],
                         ["Field observations", "Field observations", "Surface: Granite", "Access: Open"])
        self.assertIn(NOTES[2] + "\n\nField observations\n\nSurface: Granite", result.text)
        for changed in (
            raw.replace("River junction", "North ridge"),
            raw.replace(NOTES[1], NOTES[2]),
            raw.replace("Beacon hill", '<a href="/item">Beacon hill</a>'),
            raw.replace("Field observations", "<button>Field observations</button>"),
        ):
            self.assertFalse(restored(read(changed)))

    def test_a_number_or_a_new_title_cannot_make_a_record_independent(self):
        for last in (
            entry(2, name=NAMES[0]), entry(2, note=NOTES[1]), entry(2, values=READINGS[0]),
            entry(2, note="A fragment only."), entry(2, name="4. 123"),
            entry(2, keys=KEYS[::-1]), entry(2, keys=KEYS[:3]), entry(2, keys=KEYS[:4] + ("Route count",)),
            entry(2, keys=KEYS[:4] + ("Category",)), entry(2, values=("Granite", "310 m", "Open", "Two", "4")),
        ):
            with self.subTest(tail=last[:130]):
                self.assertFalse(restored(read(page(entry(0), entry(1), last))))
        self.assertFalse(restored(read(page(entry(0), entry(2)))))
        self.assertFalse(restored(read(page(entry(0), entry(1)) + page(entry(2)))))
        self.assertFalse(restored(read(page(*(entry(i) for i in range(3)), tag="div"))))

    def test_do_not_recover_interactive_or_sensitive_fields(self):
        original = entry(2)
        for value in (
            '<a href="/material">Granite</a>', "<button>Granite</button>", "<code>Granite</code>",
            "<q>Granite</q>", "Granite desk@example.org", "https://example.org", "Granite $20",
            " ", "a" * 160, "Subscribe now",
        ):
            raw = page(entry(0), entry(1), original.replace("Granite", value))
            for masked in (True, False):
                result = read(raw, mask_contacts=masked)
                self.assertFalse(restored(result))
                if masked:
                    self.assertNotIn("desk@example.org", json.dumps(asdict(result)))

    def test_only_reuse_values_already_accepted_in_the_same_series(self):
        earlier = "<ul><li>Surface: Granite</li></ul>"
        raw = page(earlier, *(entry(i) for i in range(3)))
        self.assertEqual([d.kept_text for d in restored(read(raw))], ["Access: Open"])
        first = entry(0).replace("</ul>", "<li>Map revision: 20</li></ul>")
        self.assertEqual(len(restored(read(page(first, entry(1), entry(2))))), 2)

    def test_replay_and_saved_decisions(self):
        with TemporaryDirectory() as folder:
            src = Path(folder) / "stations.html"
            src.write_text(page(*(entry(i) for i in range(3))), encoding="utf-8")
            output = Path(folder) / "result"
            run(src, output, article_body=True)
            self.assertTrue(verify_run(output, source=src)["replayed"])
            audit = json.loads((output / "audit.jsonl").read_text(encoding="utf-8"))
            self.assertEqual(sum("distinct_records" in b["signals"] for b in audit["blocks"]), 2)
