"""Blind local review of masked source blocks under three document-level policies."""
from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from contextlib import closing
from dataclasses import dataclass
from hashlib import sha256
from heapq import heappush, heapreplace
from itertools import combinations
import json
from pathlib import Path
import sqlite3

from .integrity import update_record
from .pages import check_destination, render_page, write_page
from .quality import Decision, comparison_decisions
from .records import _json_object, _reject_constant, sourced_records

_SCHEMA = "klaryon.sample.v1"
_POLICIES = ("baseline", "combined", "article")
_OUTCOMES = ("all", "part", "none")
_VOTES = ("keep", "omit", "mixed", "unsure")
_MAX = 500
_EXCERPT = 8192
_NEIGHBOR = 240
_LIMIT = 128 * 1024


@dataclass(slots=True)
class _Item:
    location: tuple[int, int]
    outcomes: tuple[str, ...]
    card: dict


@dataclass(slots=True)
class _Topic:
    offset: int
    population: dict

    def contains(self, item: _Item) -> bool:
        return self.offset < item.location[0] <= self.offset + self.population["documents"]

    def summary(self, index: int, items: list[_Item], extra: set[tuple[int, int]]) -> dict:
        chosen = [item for item in items if self.contains(item)]
        differences = sum(item.location in extra for item in chosen)
        return {
            "topic": index, "first_record": self.offset + 1, "population": self.population,
            "random": len(chosen) - differences, "disagreements": differences,
            "clipped": sum(item.card["clipped"] for item in chosen),
        }


@dataclass(slots=True)
class _Sample:
    settings: dict
    population: dict
    items: list[_Item]
    extra: set[tuple[int, int]]
    key: str
    topics: list[_Topic]

    def summary(self) -> dict:
        result = {
            "sample": self.key, "settings": self.settings, "population": self.population,
            "random": len(self.items) - len(self.extra), "disagreements": len(self.extra),
            "clipped": sum(item.card["clipped"] for item in self.items),
        }
        if self.topics:
            result["topics"] = [
                group.summary(i, self.items, self.extra) for i, group in enumerate(self.topics, 1)
            ]
        return result


def _settings(size: int, disagreements: int, seed: int) -> dict:
    if (type(size) is not int or type(disagreements) is not int
            or size < 1 or disagreements < 0 or size + disagreements > _MAX):
        raise ValueError("Choose a positive sample size, nonnegative disagreements and at most 500 total")
    if type(seed) is not int or not 0 <= seed < 2**32:
        raise ValueError("Choose an integer seed from 0 to 4294967295")
    return dict(size=size, disagreements=disagreements, seed=seed)


def _priority(seed: int, stream: str, location: tuple[int, int]) -> int:
    """Rank positions independently of their text, source labels and decisions."""
    position = f"{seed}/{stream}/{location[0]}/{location[1]}"
    return int.from_bytes(sha256(position.encode("ascii")).digest(), "big")


def _card(rows: tuple[Decision, ...], i: int) -> dict:
    text = rows[i].block.text
    before = rows[i - 1].block.text if i else ""
    after = rows[i + 1].block.text if i + 1 < len(rows) else ""
    return dict(text=text[:_EXCERPT], clipped=len(text) > _EXCERPT,
                before=("…" if len(before) > _NEIGHBOR else "") + before[-_NEIGHBOR:],
                after=after[:_NEIGHBOR] + ("…" if len(after) > _NEIGHBOR else ""))


class _Draw:
    """Keep the smallest priorities in a bounded heap. Invert keys for a max heap."""

    def __init__(self, limit: int, seed: int, stream: str):
        self.limit = limit
        self.seed = seed
        self.stream = stream
        self.heap = []

    def add(self, at: tuple[int, int], rows: tuple[Decision, ...], outcomes: tuple[str, ...]) -> None:
        key = (-_priority(self.seed, self.stream, at), -at[0], -at[1])
        full = len(self.heap) == self.limit
        if full and key <= self.heap[0][0]:
            return
        entry = (key, _Item(at, outcomes, _card(rows, at[1])))
        if full:
            heapreplace(self.heap, entry)
        else:
            heappush(self.heap, entry)

    def chosen(self) -> list[_Item]:
        return [item for _, item in sorted(self.heap, reverse=True)]


def _draw_topic(source: Path, offset: int, random: _Draw, extra: _Draw | None) -> tuple[_Topic, str]:
    source_hash = sha256()
    documents = blocks = differences = 0
    with closing(sqlite3.connect("")) as db, closing(sourced_records(source)) as records:
        db.execute("CREATE TABLE ids (id TEXT PRIMARY KEY) WITHOUT ROWID")
        for documents, record in enumerate(records, 1):
            doc_id, kind, content, _ = record
            try:
                db.execute("INSERT INTO ids VALUES (?)", (doc_id,))
            except sqlite3.IntegrityError:
                raise ValueError(f"Duplicate document ID at record {offset + documents}") from None
            update_record(source_hash, record)
            base, general, article = comparison_decisions(content, kind)
            if len(base) != len(general) or len(base) != len(article):
                raise ValueError(f"Different block counts at record {offset + documents}")
            for i, triple in enumerate(zip(base, general, article, strict=True)):
                text = triple[0].block.text
                if text != triple[1].block.text or text != triple[2].block.text:
                    raise ValueError(f"Different block text at record {offset + documents}, block {i}")
                if not text.strip():
                    continue
                blocks += 1
                kept = tuple(d.kept_text for d in triple)
                outcomes = tuple("all" if s == text else "part" if s else "none" for s in kept)
                location = offset + documents, i
                random.add(location, base, outcomes)
                if kept[0] != kept[1] or kept[0] != kept[2]:
                    differences += 1
                    if extra:
                        extra.add(location, base, outcomes)

    totals = dict(documents=documents, blocks=blocks, disagreements=differences)
    return _Topic(offset, totals), source_hash.hexdigest()


def _sample(source: Path, *, size: int, disagreements: int, seed: int,
            topics: Iterable[Path] = ()) -> _Sample:
    settings = _settings(size, disagreements, seed)
    sources = [source]
    for topic in topics:
        if (len(sources) + 1) * size + disagreements > _MAX:
            raise ValueError("Choose at most 500 cards across all topics and extra disagreements")
        sources.append(Path(topic))
    if any(not path.is_file() for path in sources):
        raise ValueError("Expected a local input file")

    # A difference may already be in a topic's random sample. Reserve
    # enough candidates to replace every possible overlap across topics.
    capacity = len(sources) * size + disagreements
    extra = _Draw(capacity, seed, "differences") if disagreements else None
    population = dict(documents=0, blocks=0, disagreements=0)
    groups = []
    hashes = []
    items = []
    for path in sources:
        random = _Draw(size, seed, "random")
        group, digest = _draw_topic(path, population["documents"], random, extra)
        if digest in hashes:
            raise ValueError("Two topics contain identical input records")
        groups.append(group)
        hashes.append(digest)
        for field in population:
            population[field] += group.population[field]
        items.extend(random.chosen())
    taken = {item.location for item in items}
    extras = [item for item in extra.chosen() if item.location not in taken][:disagreements] if extra else []
    items.extend(extras)
    items.sort(key=lambda r: (_priority(seed, "order", r.location), r.location))
    # Preserve single-file keys. For multiple topics bind the file boundaries
    # and order without exposing paths, labels or outcomes in the questionnaire.
    identity = [_SCHEMA, settings, population, hashes[0] if len(hashes) == 1 else hashes]
    checksum = sha256(json.dumps(identity, sort_keys=True).encode())
    for item in items:
        data = [item.location, item.outcomes, item.location in taken, item.card]
        checksum.update(json.dumps(data, sort_keys=True).encode())
    return _Sample(settings, population, items, {item.location for item in extras},
                   checksum.hexdigest(), groups if len(groups) > 1 else [])


def build_sample(source: Path, destination: Path, *, size: int = 75, disagreements: int = 0,
                 seed: int = 0, topics: Iterable[Path] = ()) -> dict:
    """Build a private HTML questionnaire. Return counts without text or source identifiers."""
    destination = Path(destination)
    check_destination(None, destination, "sample")
    sample = _sample(Path(source), size=size, disagreements=disagreements, seed=seed, topics=topics)
    payload = dict(schema=_SCHEMA, sample=sample.key, settings=sample.settings,
                   cards=[item.card for item in sample.items])
    write_page(destination, render_page("sample.html", payload))
    return sample.summary()


def _ballot(path: Path) -> dict:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Expected a regular sample answer file")
    with path.open("rb") as stream:
        raw = stream.read(_LIMIT + 1)
    if len(raw) > _LIMIT:
        raise ValueError("Sample answer file exceeds 128 KiB")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_json_object, parse_constant=_reject_constant)
        if (not isinstance(data, dict) or data.keys() != {"schema", "sample", "settings", "answers"}
                or data["schema"] != _SCHEMA or not isinstance(data["sample"], str)
                or not isinstance(data["settings"], dict)
                or data["settings"].keys() != {"size", "disagreements", "seed"}
                or not isinstance(data["answers"], list) or len(data["answers"]) > _MAX
                or any(v is not None and v not in _VOTES for v in data["answers"])):
            raise ValueError
        _settings(**data["settings"])
    except (ValueError, TypeError, RecursionError):
        raise ValueError("Invalid sample answers") from None
    return data


def _example(item: _Item, label: str) -> dict:
    record, block = item.location
    return dict(record=record, block=block, label=label,
                outcomes=dict(zip(_POLICIES, item.outcomes, strict=True)))


def _paired(rows: list[tuple[_Item, str]], examples: int) -> dict:
    """Count joint outcomes on the same resolved cards without ranking partial text."""
    pairs = {}
    for i, j in combinations(range(len(_POLICIES)), 2):
        pair = {}
        for label, target in (("keep", "all"), ("omit", "none")):
            matrix = {a: dict.fromkeys(_OUTCOMES, 0) for a in _OUTCOMES}
            exact = dict(both=0, first_only=0, second_only=0, neither=0)
            cases = {"first_only": [], "second_only": []}
            for item, vote in rows:
                if vote != label:
                    continue
                a, b = item.outcomes[i], item.outcomes[j]
                matrix[a][b] += 1
                if a == target:
                    key = "both" if b == target else "first_only"
                else:
                    key = "second_only" if b == target else "neither"
                exact[key] += 1
                if examples and key in cases and len(cases[key]) < examples:
                    cases[key].append(_example(item, label))
            pair[label] = dict(outcomes=matrix, exact=exact)
            if examples:
                pair[label]["examples"] = cases
        pairs[f"{_POLICIES[i]}_vs_{_POLICIES[j]}"] = pair
    return pairs


def _scores(rows: list[tuple[_Item, str]], examples: int, *, paired: bool = False) -> dict:
    counts = Counter(label for _, label in rows)
    labels = {label: counts[label] for label in (*_VOTES, "pending", "conflict")}
    scores = {}
    for index, name in enumerate(_POLICIES):
        scores[name] = {}
        for expected in ("keep", "omit"):
            observed = Counter(item.outcomes[index] for item, vote in rows if vote == expected)
            scores[name][expected] = {key: observed[key] for key in _OUTCOMES}
    report = dict(rows=len(rows), labels=labels, policies=scores)
    if paired:
        report["pairs"] = _paired(rows, examples)
    if examples:
        cases = {"missed": [], "unwanted": [], "unresolved": []}
        for item, vote in rows:
            if vote == "keep" and any(o != "all" for o in item.outcomes):
                selected = cases["missed"]
            elif vote == "omit" and any(o != "none" for o in item.outcomes):
                selected = cases["unwanted"]
            elif vote not in {"keep", "omit"}:
                selected = cases["unresolved"]
            else:
                continue
            if len(selected) < examples:
                selected.append(_example(item, vote))
        report["examples"] = cases
    return report


def score_sample(source: Path, files: Iterable[Path], *, examples: int = 0,
                 topics: Iterable[Path] = (), paired: bool = False) -> dict:
    """Replay the sample. Keep reviewer conflicts and deliberately selected rows separate."""
    if type(paired) is not bool:
        raise ValueError("Choose a boolean for paired comparisons")
    if type(examples) is not int or not 0 <= examples <= 100:
        raise ValueError("Choose 0 to 100 examples per category")
    sample = None
    count = 0
    votes = []
    for count, path in enumerate(files, 1):
        data = _ballot(Path(path))
        if sample is None:
            sample = _sample(Path(source), topics=topics, **data["settings"])
            votes = [set() for _ in sample.items]
        if (data["sample"] != sample.key or data["settings"] != sample.settings
                or len(data["answers"]) != len(sample.items)):
            raise ValueError("Wrong input, settings, decisions or answer count for this sample")
        for choices, item, answer in zip(votes, sample.items, data["answers"], strict=True):
            if answer is None:
                continue
            if item.card["clipped"] and answer != "unsure":
                raise ValueError("A clipped passage requires an unsure or pending answer")
            choices.add(answer)
    if sample is None:
        raise ValueError("Supply at least one sample answer file")
    random, extra = [], []
    for item, choices in zip(sample.items, votes, strict=True):
        label = "pending" if not choices else next(iter(choices)) if len(choices) == 1 else "conflict"
        target = extra if item.location in sample.extra else random
        target.append((item, label))
    report = sample.summary()
    for section, topic in zip(report.get("topics", []), sample.topics, strict=True):
        section["results"] = {
            "random": _scores([row for row in random if topic.contains(row[0])], 0, paired=paired),
            "disagreements": _scores([row for row in extra if topic.contains(row[0])], 0, paired=paired),
        }
    report["files"] = count
    report["results"] = {
        "random": _scores(random, examples, paired=paired),
        "disagreements": _scores(extra, examples, paired=paired),
    }
    return report
