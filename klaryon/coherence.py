"""Order-sensitive English paragraph diagnostics. No text leaves the inspector."""

from collections import Counter
from dataclasses import dataclass
from math import fsum
import re

from .sentences import folded_words, protect_literals, sentence_ranges
from .units import word_count


@dataclass(frozen=True, slots=True)
class Coherence:
    status: str
    sentences: int
    score: float | None = None
    shared_terms: int = 0
    linked_neighbors: int = 0
    order_cues: int = 0
    better_swaps: int = 0
    tied_swaps: int = 0
    best_swap: tuple[int, int] | None = None


_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*")
_ENGLISH = set("the a an and that in of to with for from on is are was were this by it as".split())
_STOP = _ENGLISH | set("""
    about above after again against all also am any around at back be been before being
    below between both but can could did do does doing down during each even every few
    first for further get got had has have having he her here hers herself him himself
    his how however i if into its itself just last like many may me might more most much
    must my myself never next no nor not now off once one only or other our ours out over
    own same she should so some still such than their theirs them themselves then there
    these they those through too two under until up us very we what when where which
    while who whom why will would you your yours also finally therefore thus later
    another yet something because make made said say well new
""".split())
_REFERENCE = set("""
    this these those such its his her their he she it they them however therefore thus
    consequently nevertheless instead meanwhile moreover furthermore also otherwise
    but and yet so still indeed similarly conversely hence
""".split())
_TRANSITIONS = ("for example ", "for instance ", "in contrast ", "as a result ",
                "in addition ", "in other words ", "on the other hand ", "in fact ")
_STAGE = {"first": 1, "firstly": 1, "initially": 1, "next": 2, "then": 2,
          "subsequently": 2, "afterwards": 2, "finally": 3, "lastly": 3}
_GIVEN = {"the", "this", "these", "those", "that", "its", "their", "his", "her", "such"}
_CONTACT = re.compile(r"@|\[(?:EMAIL|IP)\]|\b(?:\d{1,3}\.){3}\d{1,3}\b", re.I)


@dataclass(frozen=True, slots=True)
class _Sentence:
    terms: frozenset[str]
    head: frozenset[str]
    tail: frozenset[str]
    introduced: frozenset[str]
    given: frozenset[str]
    reference: bool
    stage: int


def _describe(words: list[str]) -> _Sentence:
    """Approximate noun mentions by the first two content words after a determiner."""
    terms, introduced, given = [], set(), set()
    for i, term in enumerate(words):
        if term in _STOP or len(term) < 3:
            continue
        term = term.removesuffix("'s")
        terms.append(term)
        j = i - 1
        if j >= 0 and words[j] not in _STOP:
            j -= 1
        if j >= 0:
            if words[j] in {"a", "an"}:
                introduced.add(term)
            elif words[j] in _GIVEN:
                given.add(term)
    first = words[0] if words else ""
    stage = _STAGE.get(first, 0)
    if words[:2] in (["in", "conclusion"], ["in", "summary"]):
        stage = 3
    reference = first in _REFERENCE or " ".join(words[:5]).startswith(_TRANSITIONS)
    return _Sentence(frozenset(terms), frozenset(terms[:2]), frozenset(terms[-2:]),
                     frozenset(introduced), frozenset(given), reference, stage)


def _first_mentions(rows: list[_Sentence], frequency: Counter) -> dict[str, dict[int, int]]:
    """Track changing mention types, even when sentences are far apart.

    Prefer introductions ('a bridge'), then bare uses, then references
    ('the bridge'). Terms used the same way every time supply no direction.
    """
    mentions = {}
    for i, row in enumerate(rows):
        for word in row.terms:
            if frequency[word] > 1:
                rank = 0 if word in row.introduced else 2 if word in row.given else 1
                mentions.setdefault(word, {})[i] = rank
    return {word: ranks for word, ranks in mentions.items() if len(set(ranks.values())) > 1}


def _edge(left: _Sentence, right: _Sentence, frequency: Counter) -> tuple[float, float]:
    shared = left.terms & right.terms
    if not shared:
        return 0.0, 0.0
    overlap = len(shared) / len(left.terms | right.terms)
    # A term present in k sentences has at most k-1 adjacent links. Cap its
    # total influence, even when a topic word occurs throughout a paragraph.
    links = fsum((1 + (word in left.tail and word in right.head)
                  + (word in left.introduced) + (word in right.given))
                 / (frequency[word] - 1) for word in shared)
    return overlap, links


class _Order:
    """Cache edges locally so adjacent swaps reuse the same sentence features."""

    def __init__(self, words: list[list[str]]):
        self.rows = [_describe(row) for row in words]
        self.frequency = Counter(t for row in self.rows for t in row.terms)
        self.shared = sum(n > 1 for n in self.frequency.values())
        self.mentions = _first_mentions(self.rows, self.frequency)
        self.cues = sum(row.reference or bool(row.stage) for row in self.rows) + len(self.mentions)
        self.edges = {}

    def compare(self, order: list[int]) -> dict[str, float | None]:
        overlap, links = [], []
        for pair in zip(order, order[1:]):
            if pair not in self.edges:
                a, b = pair
                self.edges[pair] = _edge(self.rows[a], self.rows[b], self.frequency)
            similarity, weight = self.edges[pair]
            overlap.append(similarity)
            links.append(weight)

        # A referential opener usually depends on preceding context. Ordered
        # steps can also signal direction without sharing a single noun.
        positions = {index: position for position, index in enumerate(order)}
        points = sum(ranks[min(ranks, key=positions.__getitem__)] == min(ranks.values())
                     for ranks in self.mentions.values())
        prior_stage = 0
        for position, index in enumerate(order):
            row = self.rows[index]
            if row.reference:
                points += int(position > 0)
            if row.stage:
                fits = (row.stage == 1 and position == 0
                        or row.stage == 2 and position > 0
                        or row.stage == 3 and position == len(order) - 1)
                points += int(fits and row.stage >= prior_stage)
                prior_stage = max(prior_stage, row.stage)
        weight = fsum(links)
        capacity = 4 * self.shared + 2 * self.cues
        return {
            "overlap": fsum(overlap) / len(overlap),
            "links": weight / (4 * self.shared) if self.shared else None,
            "combined": (weight + 2 * points) / capacity if capacity else None,
        }


def _prepare(sentences: list[str]) -> _Order | str:
    if len(sentences) < 4:
        return "too_short"
    if len(sentences) > 32 or any(len(s) > 4096 for s in sentences):
        return "too_long"
    if any(not s.endswith((".", "!", "?")) or word_count(s) < 2 for s in sentences):
        return "fragment"
    if len({s.casefold() for s in sentences}) != len(sentences):
        return "repeated_sentence"
    words = [folded_words(s.replace("’", "'"), _WORD) for s in sentences]
    if len(_ENGLISH.intersection(w for row in words for w in row)) < 3:
        return "language_screen"
    return _Order(words)


def score_sentences(sentences: list[str]) -> dict[str, float | None]:
    """Diagnostic components for pre-segmented, unprotected evaluation examples."""
    model = _prepare(sentences)
    if isinstance(model, str):
        return {"overlap": None, "links": None, "combined": None}
    return model.compare(list(range(len(sentences))))


def inspect_coherence(text: str, *, literal_spans: tuple[tuple[int, int], ...] = ()) -> Coherence:
    """Compare one paragraph to adjacent swaps. Never rearrange or remove its text."""
    if len(text) > 32768:
        return Coherence("too_long", 0)
    if _CONTACT.search(text) or protect_literals(text, literal_spans) != text:
        return Coherence("protected", 0)
    if re.search(r"\n[^\S\n]*\n", text):
        return Coherence("multiple_paragraphs", 0)
    text = text.strip()
    sentences = [" ".join(text[a:b].split()) for a, b in sentence_ranges(text)]
    count = len(sentences)
    model = _prepare(sentences)
    if isinstance(model, str):
        return Coherence(model, count)
    order = list(range(count))
    score = model.compare(order)["combined"]
    if score is None:
        return Coherence("no_order_signal", count)

    neighbors = sum(bool(a.terms & b.terms) for a, b in zip(model.rows, model.rows[1:]))
    better = tied = 0
    best, pair = score, None
    for i in range(count - 1):
        swapped = order.copy()
        swapped[i], swapped[i + 1] = swapped[i + 1], swapped[i]
        alternative = model.compare(swapped)["combined"]
        # The available evidence and denominator are identical for every permutation.
        assert alternative is not None
        if alternative > score + 1e-12:
            better += 1
        elif abs(alternative - score) <= 1e-12:
            tied += 1
        if alternative > best + 1e-12:
            best, pair = alternative, (i, i + 1)
    return Coherence("scored", count, score, model.shared, neighbors, model.cues, better, tied, pair)
