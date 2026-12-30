"""Compare wording diagnostics on short constructed pairs and local article text."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from collections.abc import Iterable
import json
from pathlib import Path

from klaryon import filter_document, inspect_information
from klaryon.benchmark import _read_page

from .compare import host_key, load_fixture, split_id
from .prepare import COMMIT, DEFAULT_FOLDER, DIGEST
from .repeat_web import _first_sentence


_ACTIONS = (
    ("museum", "restored", "restored", "original portrait"),
    ("technician", "checked", "checked", "temperature gauge"),
    ("team", "repaired", "repaired", "old bridge"),
    ("caretaker", "opened", "opened", "reading room"),
    ("doctor", "examined", "examined", "patient"),
    ("student", "photographed", "photographed", "teacher"),
    ("committee", "selected", "selected", "new director"),
    ("curator", "catalogued", "catalogued", "last collection"),
    ("architect", "designed", "designed", "new house"),
    ("artist", "painted", "painted", "garden wall"),
    ("author", "wrote", "written", "final chapter"),
    ("explorer", "found", "found", "hidden valley"),
)
_UNITS = (
    ("kilograms", "kg", "g"), ("milligrams", "mg", "kg"),
    ("kilometres", "km", "m"), ("centimeters", "cm", "mm"),
    ("millimetres", "mm", "cm"), ("milliliters", "mL", "L"),
    ("milliwatts", "mW", "MW"), ("megawatts", "MW", "mW"),
    ("degrees Celsius", "°C", "°F"), ("milliseconds", "ms", "s"),
)
_FREE = (
    ("The museum closes its doors at six every evening.",
     "Visitors must leave the museum by six each evening."),
    ("The new bridge crosses the river beside the village.",
     "Near the village, a new bridge spans the river."),
    ("The final train leaves the station at midnight.",
     "At midnight the last train departs from the station."),
    ("Rain forced the organizers to cancel the outdoor concert.",
     "The organizers called off the open-air concert because of rain."),
    ("A weak battery prevented the camera from starting.",
     "The camera failed to turn on because its battery was low."),
    ("Only staff members may use the side entrance.",
     "The side door is reserved for employees."),
)


def constructed():
    """Emit intervention, expected class, source and comparison sentence."""
    for person, past, participle, obj in _ACTIONS:
        source = f"The {person} {past} the {obj} on Monday."
        passive = f"The {obj} was {participle} by the {person} on Monday."
        yield "copy", "copy", source, source
        yield "framing", "restatement", source, "In other words, t" + source[1:]
        yield "voice", "restatement", source, passive
        yield "day", "changed", source, source.replace("Monday", "Tuesday")
        yield "negation", "changed", passive, passive.replace("was ", "was not ")
        yield "modal", "changed", passive, passive.replace("was ", "might have been ")
        yield "reversal", "changed", source, f"The {obj} {past} the {person} on Monday."
        yield "question", "changed", source, source[:-1] + "?"
        yield "extension", "added_clause", source, source[:-1] + " before the storm arrived."
    for full, short, different in _UNITS:
        source = f"The final measurement was 12 {full} during the second trial."
        abbreviated = source.replace(full, short)
        yield "unit_spelling", "restatement", source, abbreviated
        yield "unit", "changed", abbreviated, source.replace(full, different)
        yield "sign", "changed", abbreviated, abbreviated.replace("12", "−12")
        yield "amount", "changed", abbreviated, abbreviated.replace("12", "21")
    for first, second in _FREE:
        yield "free_rewording", "restatement", first, second


def _observe(totals, family, expected, source, target):
    text = source + " " + target
    report = inspect_information(text)
    row = totals[family]
    row["total"] += 1
    if len(report.examples) != 1:
        row["unmatched"] += 1
        return
    pair, = report.examples
    if (pair.source_start, pair.source_end, pair.start, pair.end) != (
        0, len(source), len(source) + 1, len(text)
    ):
        row["wrong_offsets"] += 1
    elif pair.kind == expected:
        row["strict"] += 1
    else:
        row["other_class"] += 1
    if expected not in ("copy", "restatement") and pair.kind in ("copy", "restatement"):
        row["false_repeat"] += 1


def evaluate() -> dict:
    totals = defaultdict(Counter)
    for name, expected, first, second in constructed():
        _observe(totals, name, expected, first, second)
        _observe(totals, name, "shortened" if expected == "added_clause" else expected, second, first)
    return {"scope": "Constructed pairs in both directions. Free rewordings are approximate.",
            "cases": dict(totals)}


def measure_web(pages: Iterable[str]) -> dict:
    totals = defaultdict(Counter)
    natural = Counter()
    kinds = Counter()
    cues = Counter()
    for page in pages:
        natural["pages"] += 1
        result = filter_document(page, input_format="html")
        for d in result.decisions:
            if d.block.kind != "paragraph" or d.action != "keep":
                continue
            natural["retained_paragraphs"] += 1
            record = inspect_information(d.block.text, literal_spans=d.block.literal_spans)
            natural["measured"] += record.status == "measured"
            natural["pairs"] += record.pairs
            natural["framed"] += record.framed
            natural["eligible"] += record.eligible
            natural["sentences_with_cues"] += record.sentences_with_cues
            cues.update(record.by_cue)
            kinds.update(record.by_kind)
            if d.masks or not (first := _first_sentence(d.block)):
                continue
            # Use the independent leading segment rule from the repetition study.
            # A segment may end with an abbreviation. Keep it in the denominator.
            _observe(totals, "copy", "copy", first, first)
            _observe(totals, "framing", "restatement", first, "In other words, " + first)
            for category, new in (("amount", "14 mW"), ("unit", "12 MW"), ("sign", "−12 mW")):
                _observe(totals, category, "changed", "Reading 12 mW — " + first,
                         "Reading " + new + " — " + first)
    return {"natural": dict(natural), "natural_kinds": dict(kinds), "natural_cues": dict(cues),
            "cases": dict(totals)}


def web_report(folder: Path, split: str) -> dict:
    if split not in {"dev", "test"}:
        raise ValueError("Select dev or test")
    truth, _ = load_fixture(folder)
    keys = (k for k, row in sorted(truth.items()) if split_id(host_key(row["url"])) == split)
    return {
        "fixture_revision": COMMIT, "fixture_sha256": DIGEST, "split": split,
        "scope": "Natural counts have no labels. Pairs reuse retained leading segments in isolation.",
        **measure_web(_read_page(folder, key) for key in keys),
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--web", choices=("dev", "test"), help="Use a verified local split")
    parser.add_argument("--data", type=Path, default=DEFAULT_FOLDER)
    args = parser.parse_args()
    try:
        report = web_report(args.data, args.web) if args.web else evaluate()
        print(json.dumps(report, indent=2, allow_nan=False))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Evaluation failed: {exc}\n")


if __name__ == "__main__":
    main()
