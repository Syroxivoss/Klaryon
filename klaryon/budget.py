"""Compare local text or pre-tokenized outputs against the same references at equal sample sizes."""

from __future__ import annotations

from codecs import BOM_UTF8
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from hashlib import sha256
from itertools import chain, islice
import json
from pathlib import Path
from random import Random
from statistics import fmean
import unicodedata

from .records import _json_object, _reject_constant, _validate_id, input_stream


Unit = int | str
_UNITS = 32_768
_BYTES = 8 * 1024 * 1024


def _units(value: object, mode: str) -> list[Unit]:
    if mode == "words":
        if not isinstance(value, str):
            raise ValueError
        value.encode("utf-8")
        words = value.split(None, _UNITS)
        if len(words) > _UNITS:
            raise ValueError
        return [unicodedata.normalize("NFC", word) for word in words]
    if (not isinstance(value, list) or len(value) > _UNITS
            or any(type(v) is not int or not 0 <= v < 2**31 for v in value)):
        raise ValueError
    return value


def _rows(path: Path, mode: str, ids: set[bytes], topic: int) -> Iterator[
    tuple[int, list[Unit], list[list[Unit]]]
]:
    """Read one document at a time. Report row numbers without exposing any input."""
    line = 0
    found = False
    with input_stream(path) as stream:
        while raw := stream.readline(_BYTES + 1):
            line += 1
            if len(raw) > _BYTES:
                raise ValueError(f"Budget input exceeds 8 MiB in topic {topic} on line {line}")
            if line == 1:
                raw = raw.removeprefix(BOM_UTF8)
            if not raw.strip():
                continue
            try:
                row = json.loads(raw.decode("utf-8"), object_pairs_hook=_json_object,
                                 parse_constant=_reject_constant)
                if not isinstance(row, dict) or row.keys() != {"id", "reference", "outputs"}:
                    raise ValueError
                key = sha256(_validate_id(row["id"]).encode()).digest()
                values = row["outputs"]
                if not isinstance(values, list) or not 2 <= len(values) <= 8:
                    raise ValueError
                reference = _units(row["reference"], mode)
                if not reference:
                    raise ValueError
                outputs = [_units(value, mode) for value in values]
            except (ValueError, RecursionError):
                raise ValueError(f"Invalid {mode} record in topic {topic} on line {line}. Supply id, "
                                 "a nonempty reference and 2 to 8 outputs of at most 32768 units each.") from None
            if key in ids:
                raise ValueError(f"Duplicate id in topic {topic} on line {line}")
            ids.add(key)
            found = True
            yield line, reference, outputs
    if not found:
        raise ValueError(f"Expected at least one budget record in topic {topic}")


def _windows(items: Sequence[Unit]):
    return zip(items, islice(items, 1, None), islice(items, 2, None), islice(items, 3, None))


class _Reference:
    """Bit vectors for order, separate occurrence limits for consecutive matches."""

    def __init__(self, items: Sequence[Unit]):
        self.masks: dict[Unit, int] = {}
        for index, unit in enumerate(items):
            previous = self.masks.get(unit)
            # Store a single position as a negative integer. Only a repeat
            # needs a bit vector reaching all the way to its last position.
            if previous is None:
                self.masks[unit] = ~index
            else:
                bits = previous if previous >= 0 else 1 << ~previous
                self.masks[unit] = bits | (1 << index)
        self.counts = Counter(_windows(items))


def _advance(state: int, blocks: Iterable[Sequence[int]]) -> int:
    """Continue a longest common subsequence comparison from an earlier block boundary."""
    for block in blocks:
        for bits in block:
            if bits:
                possible = state | (bits if bits > 0 else 1 << ~bits)
                state = possible & ~(possible - ((state << 1) | 1))
    return state


def _ordered(blocks: Iterable[Sequence[int]]) -> int:
    """Each set bit is an increase along the longest common subsequence row."""
    return _advance(0, blocks).bit_count()


_Part = tuple[list[int], int, Counter]


class _Column:
    """Compare one output to its reference. Reuse matching positions across draws."""

    def __init__(self, ref: _Reference, items: list[Unit]):
        self.items = items
        self.bits = [ref.masks.get(item, 0) for item in items]
        self.ordered = _ordered((self.bits,))
        self.limits = ref.counts
        counts = Counter(_windows(items))
        self.matches = sum(min(value, self.limits[key]) for key, value in counts.items())
        self.repeated = {key for key, n in counts.items() if 0 < self.limits[key] < n}

    def _blocks(self, start: int, size: int) -> list[_Part]:
        """Count unambiguous windows once. Repeated spans still share the document limit."""
        parts = []
        for i in range(start, len(self.items) - size + 1, size):
            matched = 0
            repeated = Counter()
            for key in _windows(self.items[i:i + size]):
                if key in self.repeated:
                    repeated[key] += 1
                elif key in self.limits:
                    matched += 1
            parts.append((self.bits[i:i + size], matched, repeated))
        return parts

    def _score(self, parts: list[_Part], indices: Sequence[int], size: int,
               prefix: list[int] | None = None) -> tuple[int, int]:
        # Ordered matches may span blocks. Consecutive matches never do.
        if self.ordered == len(self.items):
            ordered = len(indices) * size
        elif prefix is None or not indices or indices[0]:
            ordered = _ordered(parts[i][0] for i in indices)
        else:
            # Only a consecutive prefix starting at the first block has the
            # same state in different draws. Limit storage on very long rows.
            end = 0
            while end < min(len(indices), 64) and indices[end] == end:
                if end + 1 == len(prefix):
                    prefix.append(_advance(prefix[-1], (parts[end][0],)))
                end += 1
            rest = (parts[i][0] for i in islice(indices, end, None))
            ordered = _advance(prefix[end], rest).bit_count()
        spans = sum(parts[i][1] for i in indices)
        if self.repeated:
            repeats = Counter()
            for i in indices:
                repeats.update(parts[i][2])
            spans += sum(min(n, self.limits[key]) for key, n in repeats.items())
        return ordered, spans

    def draws(self, size: int, count: int, seed: int, rounds: int) -> Iterator[tuple[int, int]]:
        """Share the draw seed across columns. Sample complete blocks without replacement."""
        available, tail = divmod(len(self.items), size)
        layouts = {}
        complete = {}
        samples: dict[tuple[int, bytes], tuple[int, int]] = {}
        prefixes: dict[int, list[int]] = {}
        for turn in range(rounds):
            offset = tail if turn % 2 else 0
            if offset not in layouts:
                layouts[offset] = self._blocks(offset, size)
                prefixes[offset] = [0]
            if count == available:
                if offset not in complete:
                    complete[offset] = self._score(layouts[offset], range(count), size)
                yield complete[offset]
            else:
                chosen = sorted(Random(seed + turn).sample(range(available), count))
                # Small layouts frequently repeat the entire draw. Keep at
                # most one byte per selected block, and never reuse a result
                # across offsets, document rows or output columns.
                key = (offset, bytes(chosen)) if available <= 256 else None
                if key is not None and key in samples:
                    yield samples[key]
                    continue
                result = self._score(layouts[offset], chosen, size, prefixes[offset])
                if key is not None:
                    samples[key] = result
                yield result


def _rate(count: float, total: int) -> float | None:
    return 1000 * count / total if total else None


def _summary(values: list[int], total: int) -> dict:
    mean = fmean(values)
    return {"mean": mean, "min": min(values), "max": max(values), "per_1000": _rate(mean, total)}


class _Output:
    def __init__(self, rounds: int):
        self.units = self.windows = self.ordered = self.consecutive = 0
        self.empty = self.short = 0
        self.outcomes: Counter[tuple[str, str]] = Counter()
        self.sequence = [0] * rounds
        self.spans = [0] * rounds

    def add(self, ref: _Reference, items: list[Unit], size: int, count: int, seed: int) -> tuple[int, int]:
        """Return ordered matches summed over draws and matches in the entire output."""
        self.units += len(items)
        self.windows += max(len(items) - 3, 0)
        self.short += len(items) < size
        self.empty += not items
        column = _Column(ref, items)
        self.ordered += column.ordered
        self.consecutive += column.matches
        if not count:
            return 0, column.ordered
        total = 0
        for turn, (order, spans) in enumerate(column.draws(size, count, seed, len(self.sequence))):
            self.sequence[turn] += order
            self.spans[turn] += spans
            total += order
        return total, column.ordered

    def _documents(self) -> dict[str, dict[str, int]]:
        rows = {}
        for sampled in ("higher", "equal", "lower", "excluded"):
            retained = {label: self.outcomes[sampled, label]
                        for label in ("more_retained", "same_retained", "less_retained")}
            rows[sampled] = {"documents": sum(retained.values()), **retained}
        return rows

    def merge(self, other: _Output) -> None:
        self.units += other.units
        self.windows += other.windows
        self.ordered += other.ordered
        self.consecutive += other.consecutive
        self.empty += other.empty
        self.short += other.short
        self.outcomes.update(other.outcomes)
        for turn in range(len(self.sequence)):
            self.sequence[turn] += other.sequence[turn]
            self.spans[turn] += other.spans[turn]

    def report(self, first: _Output, units: int, windows: int, reference: int) -> dict:
        differences = [a - b for a, b in zip(self.sequence, first.sequence, strict=True)]
        span_differences = [a - b for a, b in zip(self.spans, first.spans, strict=True)]
        return {
            "empty_documents": self.empty,
            "short_documents": self.short,
            "ordered_documents_vs_first": self._documents(),
            "untrimmed": {
                "units": self.units, "ordered": self.ordered, "windows": self.windows,
                "matched_windows": self.consecutive,
                "ordered_per_1000_reference": _rate(self.ordered, reference),
            },
            "ordered": _summary(self.sequence, units),
            "matched_windows": _summary(self.spans, windows),
            "ordered_vs_first": _summary(differences, units),
            "matched_windows_vs_first": _summary(span_differences, windows),
        }


class _Group:
    def __init__(self, columns: int, rounds: int, size: int):
        self.outputs = [_Output(rounds) for _ in range(columns)]
        self.rounds = rounds
        self.size = size
        self.documents = self.eligible = self.blocks = self.source_units = 0

    def add(self, reference: list[Unit], outputs: list[list[Unit]], seed: int) -> tuple[int, list[float | None]]:
        count = min(map(len, outputs)) // self.size
        ref = _Reference(reference)
        scores = [col.add(ref, items, self.size, count, seed + 1000 * self.documents)
                  for col, items in zip(self.outputs, outputs, strict=True)]
        # All columns share a draw count and sampled size within this document.
        # Compare the integer sums once, before pooling or rounding any rates.
        base, full = scores[0]
        rates = []
        for col, (sampled, retained) in zip(self.outputs, scores, strict=True):
            outcome = "excluded"
            if count:
                outcome = "higher" if sampled > base else "lower" if sampled < base else "equal"
            coverage = "more_retained" if retained > full else "less_retained" if retained < full else "same_retained"
            col.outcomes[outcome, coverage] += 1
            rates.append(_rate(sampled, self.rounds * count * self.size))
        self.source_units += len(reference)
        self.blocks += count
        self.documents += 1
        self.eligible += count > 0
        return count, rates

    def merge(self, other: _Group) -> None:
        self.source_units += other.source_units
        self.blocks += other.blocks
        self.documents += other.documents
        self.eligible += other.eligible
        for output, source in zip(self.outputs, other.outputs, strict=True):
            output.merge(source)

    def report(self) -> dict:
        units = self.blocks * self.size
        windows = self.blocks * (self.size - 3)
        return {
            "documents": self.documents, "eligible_documents": self.eligible,
            "excluded_documents": self.documents - self.eligible, "reference_units": self.source_units,
            "blocks_per_output": self.blocks, "units_per_output": units, "windows_per_output": windows,
            "outputs": [col.report(self.outputs[0], units, windows, self.source_units) for col in self.outputs],
        }


def _balanced(groups: list[dict], columns: int) -> dict:
    """Give each topic with at least one eligible document the same weight."""
    supported = [group for group in groups if group["eligible_documents"]]
    metrics = ("ordered", "matched_windows", "ordered_vs_first", "matched_windows_vs_first")
    return {
        "eligible_topics": len(supported),
        "excluded_topics": len(groups) - len(supported),
        "outputs": [
            {name + "_per_1000": fmean(group["outputs"][i][name]["per_1000"] for group in supported)
             if supported else None for name in metrics}
            for i in range(columns)
        ],
    }


def compare_budget(source: Path | str, *, unit: str = "tokens", block_size: int = 256, rounds: int = 100,
                   seed: int = 4831, examples: int = 0, topics: Iterable[Path | str] = ()) -> dict:
    """Compare columns in their original order, using the first as the control."""
    if isinstance(topics, (str, bytes, Path)):
        raise ValueError("Pass additional topic paths as a sequence")
    if unit not in ("tokens", "words"):
        raise ValueError("Choose tokens or words as the unit")
    for name, value, low, high in (("block size", block_size, 4, _UNITS), ("rounds", rounds, 1, 200),
                                   ("seed", seed, 0, 2**32 - 1), ("examples", examples, 0, 100)):
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"Expected {name} from {low} to {high}")
    ids: set[bytes] = set()
    total: _Group | None = None
    rows = []
    groups = []
    for topic, path in enumerate(chain((source,), topics), 1):
        group = None
        for line, reference, outputs in _rows(Path(path), unit, ids, topic):
            if total is None:
                total = _Group(len(outputs), rounds, block_size)
            if len(outputs) != len(total.outputs):
                raise ValueError(f"Output count changed in topic {topic} on line {line}")
            if group is None:
                group = _Group(len(outputs), rounds, block_size)
            count, rates = group.add(reference, outputs, seed)
            if len(rows) < examples:
                rows.append({"topic": topic, "line": line, "reference_units": len(reference),
                             "output_units": list(map(len, outputs)), "blocks_per_output": count,
                             "ordered_per_1000": rates})
        # Each stream either yields a record or raises a validation error.
        assert total is not None and group is not None
        total.merge(group)
        groups.append({"topic": topic, **group.report()})
    assert total is not None
    report = {"unit": unit, "block_size": block_size, "seed": seed, "rounds": rounds,
              **total.report(), "examples": rows}
    if len(groups) > 1:
        report["topics"] = groups
        report["equal_topic_weight"] = _balanced(groups, len(total.outputs))
    return report
