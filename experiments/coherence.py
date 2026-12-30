"""Compare original paragraph order with three deterministic sentence permutations."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import random
import re
from statistics import fmean
import unicodedata

from klaryon.benchmark import _read_page
from klaryon.html import extract_html
from klaryon.quality import mask
from klaryon.sentences import protect_literals, sentence_ranges
from klaryon.types import Block

from .compare import host_key, load_fixture, split_id
from .prepare import COMMIT, DEFAULT_FOLDER, DIGEST

Scorer = Callable[[list[str]], dict[str, float | None]]
_CONTROLS = ("reverse", "interior_swap", "shuffle")
_METHODS = ("overlap", "links", "combined")
_ENGLISH = set("the a an and that in of to with for from on is are was were this by it as".split())


def _select(block: Block) -> list[str] | str:
    """Return sentences or the first exclusion reason, independently of all scores."""
    if block.region not in {"body", "main", "article"}:
        return "peripheral"
    if len(block.text) > 32768:
        return "long_paragraph"
    text = " ".join(block.text.split())
    if mask(text)[1] or re.search(r"@|\[(?:EMAIL|IP)\]", text):
        return "contact"
    if block.literal_spans or protect_literals(text, ()) != text:
        return "literal"
    sentences = [text[a:b] for a, b in sentence_ranges(text)]
    if not 4 <= len(sentences) <= 12:
        return "sentence_count"
    if any(len(s) > 4096 for s in sentences):
        return "long_sentence"
    if any(not s.endswith((".", "!", "?")) or len(s.split()) < 2 for s in sentences):
        return "fragment"
    if len(_ENGLISH.intersection(re.findall(r"\b[a-z]+\b", text.lower()))) < 3:
        return "language_screen"
    if len({s.casefold() for s in sentences}) < len(sentences):
        return "repeated_sentence"
    return sentences


def _controls(sentences: list[str], seed: bytes) -> dict[str, list[str]]:
    rng = random.Random(seed)
    swap = sentences.copy()
    i = rng.randrange(1, len(swap) - 2)
    swap[i], swap[i + 1] = swap[i + 1], swap[i]
    reverse = sentences[::-1]
    shuffled = sentences.copy()
    while shuffled in (sentences, reverse, swap):
        rng.shuffle(shuffled)
    return {"reverse": reverse, "interior_swap": swap, "shuffle": shuffled}


def _outcome(a: float | None, b: float | None) -> str:
    if any(x is not None and not isfinite(x) for x in (a, b)):
        raise ValueError("Expected a finite score or None")
    if a is None or b is None:
        return "abstentions"
    if abs(a - b) <= 1e-12:
        return "ties"
    return "wins" if a > b else "losses"


def measure(paragraphs: Iterable[tuple[str, str | Block]], scorer: Scorer,
            *, hosts: Iterable[str] = ()) -> dict:
    """Score one split, grouping by host or book. Return only aggregate counts."""
    all_hosts, seen, skipped = set(hosts), set(), Counter()
    by_host = defaultdict(Counter)
    controls = {name: {m: Counter(wins=0, losses=0, ties=0, abstentions=0)
                       for m in _METHODS} for name in _CONTROLS}
    for host, value in paragraphs:
        all_hosts.add(host)
        selected = _select(Block(value) if isinstance(value, str) else value)
        if isinstance(selected, str):
            skipped[selected] += 1
            continue
        normalized = unicodedata.normalize("NFKC", " ".join(selected)).casefold()
        key = sha256(normalized.encode()).digest()
        if key in seen:
            skipped["duplicate"] += 1
            continue
        seen.add(key)
        by_host[host]["total"] += 1
        variants = _controls(selected, key)
        original = scorer(selected)
        for name, candidate in variants.items():
            scores = scorer(candidate)
            for method in _METHODS:
                outcome = _outcome(original[method], scores[method])
                controls[name][method][outcome] += 1
                if method == "combined":
                    by_host[host][name] += {"wins": 1, "losses": -1}.get(outcome, 0)

    for name, counts in controls.items():
        combined = counts["combined"]
        combined["host_macro"] = (fmean(0.5 + h[name] / (2 * h["total"]) for h in by_host.values())
                                  if by_host else None)
    return {
        "hosts": len(all_hosts), "eligible_hosts": len(by_host),
        "paragraphs": len(seen) + skipped.total(), "eligible": len(seen),
        "skipped": dict(sorted(skipped.items())), "controls": controls,
        "interpretation": "Wins favor original order. Scores within 1e-12 tie. "
                          "Either score missing counts as one abstention. Host macro averages "
                          "host means with one point per win, half per tie or abstention and "
                          "zero per loss. Original order is a proxy without coherence labels.",
    }


def evaluate(folder: Path, split: str, scorer: Scorer) -> dict:
    if split not in {"dev", "test"}:
        raise ValueError("Select dev or test")
    truth, _ = load_fixture(folder)
    pages = {k: host_key(row["url"]) for k, row in sorted(truth.items())}
    pages = {k: host for k, host in pages.items() if split_id(host) == split}
    paragraphs = ((host, block) for k, host in pages.items()
                  for block in extract_html(_read_page(folder, k)) if block.kind == "paragraph")
    return {
        "fixture_revision": COMMIT, "fixture_sha256": DIGEST, "split": split,
        "source": "Scrapinghub article extraction benchmark", "pages": len(pages),
        **measure(paragraphs, scorer, hosts=pages.values()),
    }


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=DEFAULT_FOLDER)
    parser.add_argument("--split", choices=("dev", "test"), default="dev")
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()
    from klaryon.coherence import score_sentences

    try:
        output = json.dumps(evaluate(args.data, args.split, score_sentences),
                            indent=2, allow_nan=False)
        if args.save:
            args.save.parent.mkdir(parents=True, exist_ok=True)
            with args.save.open("x", encoding="utf-8") as stream:
                stream.write(output + "\n")
        print(output)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Evaluation failed: {exc}\n")


if __name__ == "__main__":
    main()
