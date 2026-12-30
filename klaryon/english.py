"""Conservative English prose checks. No training, dictionary downloads or scoring API.

Each finding gives one reason to review a whole sentence.
Offsets are half-open Python string indices into the inspected, masked paragraph.
"""

from __future__ import annotations

from dataclasses import dataclass
import re

from .sentences import protect_literals, sentence_ranges


@dataclass(frozen=True, slots=True)
class Finding:
    rule: str
    start: int
    end: int


_TOKEN = re.compile(r"\w+(?:['’]\w+)*|[^\s\w]+")
_ASCII_WORD = re.compile(r"[A-Za-z]+(?:['’][A-Za-z]+)*\Z")

# A small closed set is intentional. Guessing part of speech from suffixes alone
# would turn nouns such as 'news' and 'series' into spurious agreement alerts.
_BASES = frozenset("""
    be become begin believe bring buy choose come decide depend do eat enjoy feel find
    get give go grow have hear help keep know learn leave like live look make mean
    need pay play put say see seem show speak spend start stay study take teach tell
    think try understand use want work write
""".split())
_THIRD = frozenset("""
    becomes begins believes brings buys chooses comes decides depends does eats enjoys
    feels finds gets gives goes grows has hears helps keeps knows learns leaves likes
    lives looks makes means needs pays plays puts says sees seems shows speaks spends
    starts stays studies takes teaches tells thinks tries understands uses wants works writes
""".split())
_PAST = frozenset("""
    became began brought bought came chose ate felt found gave got grew heard knew left
    made meant paid said saw spoke spent took taught told thought understood went wrote
""".split())
_PLURAL_NOUNS = frozenset("""
    adults books boys cars children cities countries days differences effects examples
    friends girls groups hours ideas jobs languages lives men months parents people
    places problems reasons rules schools students teachers things times ways weeks
    women words workers years
""".split())
_PRONOUNS = {"i", "he", "she", "it", "we", "they", "you"}
_MODALS = {"can", "could", "will", "would", "should", "must", "may", "might", "shall"}
_MANDATIVE = frozenset(
    verb + suffix
    for verb in ("suggest", "insist", "recommend", "request", "demand", "ask")
    for suffix in ("", "s", "ed")
)
_INVERSION = _MODALS | _MANDATIVE | {
    "does", "do", "did", "doesn't", "don't", "didn't", "has", "have", "had",
    "is", "are", "was", "were", "and", "or", "nor", "but", "that", "let", "make", "made",
    "help", "helps", "helped", "watch", "watched", "see", "saw", "hear", "heard",
    "can't", "couldn't", "shouldn't", "wouldn't", "won't", "mustn't",
    "propose", "proposes", "proposed",
}
_NEG_AUX = {"doesn't", "don't", "didn't", "can't", "couldn't", "shouldn't", "mustn't",
            "wouldn't", "won't", "cannot"}
_DETERMINERS = {"a", "an", "the", "my", "their", "our", "your", "his", "its"}
_REPEATS = _DETERMINERS | {"this", "these", "those", "she", "he", "they", "we", "you",
                          "are", "am", "was", "were", "of", "in", "for", "from", "to", "on"}
_BE = {"am", "is", "are", "was", "were"}
# Restrict to forms unlikely to be a predicate noun or a past participle.
_AFTER_BE = {"go", "goes", "think", "thinks", "have", "has", "want", "wants", "went",
             "knew", "took", "gave", "wrote", "spoke", "saw", "ate", "grew"}
_BARE = _BASES - {"be", "put", "come"}
_WRONG_THIRD = _BARE | {"are", "am", "don't", "haven't", "aren't"}
_INFLECTED = _THIRD | _PAST | {"did", "is", "are", "was", "were", "had"}
_AUX_BEFORE_NOT = _MODALS | {"did", "does", "do"}
_PREDICATES = frozenset("""
    afraid able aware beautiful busy certain difficult different easy expensive familiar
    glad happy important impossible interested necessary possible proud responsible sad
    satisfied similar sure unable useful wrong
""".split())
_PLURAL_HEADS = {"many", "several", "these", "those", "both"}
_SINGULAR_COUNT = frozenset("""
    adult book boy car child city country day difference example friend girl group hour
    idea job man month parent person problem reason school student teacher thing week
    woman worker year
""".split())
_UNFINISHED = re.compile(r"\s(?:the|an|my|their|your|our|although)\.$", re.I)
_BAD_SEQUENCE = {
    ("is", "are"), ("are", "is"), ("am", "is"), ("is", "be"), ("are", "be"),
    ("did", "were"), ("to", "went"), ("should", "must"), ("must", "should"),
}
_MID_PUNCT = re.compile(r"\b[a-z]{2,}[,;][A-Za-z]{2,}\b|\w\s+[,;](?!\d)")
_LOWER_I = re.compile(r"\bi(?:\b|['’])")
_NONSTANDARD = re.compile(
    r"\b(?:alot|becouse|becase|beacause|thier|peopel|freind|wich|writting|"
    r"somethink|studing|usefull|everytime|informations|childrens|"
    r"doesnt|dont|isnt|didnt|couldnt|shouldnt|wouldnt|havent|im)\b", re.I,
)
_DEPENDENT = re.compile(r"\s+(?:because|although|unless|whereas|while)\s+", re.I)
_FINITE = _BASES | _THIRD | _PAST | _MODALS | _BE | {
    "did", "had", "let", "found", "kept", "stop", "enjoy", "love", "prefer", "begin",
}


# A clause beginning at the sentence boundary avoids object pronouns, reported
# requests and inversions such as "I suggest she often go" or "Did she go?".
_REFLEXIVE = re.compile(r"\s+(?:myself|yourself|yourselves|ourselves|themselves)\b", re.I)
_FREQUENCY = {"often", "always", "usually", "never", "sometimes", "really", "still",
              "rarely", "frequently", "generally", "normally"}
_DEGREE = {"very", "really", "quite", "so"}
_DEGREE_PREDICATES = _PREDICATES | {"tired", "ready"}
_OPENING_MODALS = _MODALS | _NEG_AUX
_QUESTION_AUX = _AUX_BEFORE_NOT | _NEG_AUX
_OPENING_BASE = _WRONG_THIRD | {"walk", "love", "run", "prefer"}
_OPENING_THIRD = _THIRD | {"walks", "loves", "runs", "prefers", "reads"}
# "Did she saw the log?" and "Did he found the school?" both use base forms.
_AUX_ERRORS = _OPENING_THIRD | (_PAST - {"saw", "found", "felt", "left", "paid", "heard"})
_PROGRESSIVES = frozenset("""
    buying doing drinking eating finding getting giving going having helping learning
    leaving listening living looking making playing reading running saying seeing
    sitting sleeping speaking standing studying taking talking teaching thinking
    trying using waiting walking watching working writing
""".split())
_IRREGULAR_ERRORS = frozenset("""
    buyed choosed comed eated finded gived goed growed haved knowed maked
    speaked taked teached thinked writed
""".split())
# Avoid collectives, measures, organizational names and invariant plurals.
_SINGLE_HEADS = frozenset("""
    adult boy brother car child daughter father friend girl husband man mother
    parent person sister son student teacher wife woman worker
""".split())
_PLURAL_SUBJECTS = frozenset("""
    adults boys brothers cars children daughters fathers friends girls husbands men
    mothers parents people sisters sons students teachers wives women workers
""".split())
_POSSESSIVE_OR_THE = {"the", "my", "their", "our", "your", "his", "her", "its"}
_SINGULAR_START = _POSSESSIVE_OR_THE | {"a", "an", "this", "that"}
_PLURAL_AMOUNTS = {"many", "several", "two", "three", "four", "five", "six", "seven",
                   "eight", "nine", "ten"}


def _opening_rules(sentence: str, head: list[str]):
    """Inspect at most four consecutive words starting at the sentence boundary."""
    if len(head) < 2:
        return
    first, second = head[:2]
    third = head[2] if len(head) > 2 else ""
    fourth = head[3] if len(head) > 3 else ""
    question = sentence.endswith("?")
    if first in _PRONOUNS:
        if second in _FREQUENCY and not (third == "need" and fourth == "not"):
            forms = _OPENING_BASE if first in {"he", "she", "it"} else _OPENING_THIRD
            if third in forms:
                yield "subject_agreement"
        if second in _DEGREE and not question:
            # "We really ready the boats" and "You busy yourself" use verbs.
            if third in _DEGREE_PREDICATES and not (
                second == "really" and third in {"ready", "busy"} and fourth
            ):
                yield "missing_copula"
        if second in _OPENING_MODALS and third in _PROGRESSIVES:
            yield "auxiliary_verb"
        if second in _IRREGULAR_ERRORS:
            yield "irregular_past"
        if second in _PROGRESSIVES and not question and _short_fragment(sentence):
            yield "progressive_fragment"
    if first in _QUESTION_AUX and second in _PRONOUNS and question:
        if third in _AUX_ERRORS or third in _PROGRESSIVES:
            yield "auxiliary_verb"
        if first in {"do", "does", "don't", "doesn't"} and third in _BASES:
            if (second in {"he", "she", "it"}) != (first in {"does", "doesn't"}):
                yield "subject_agreement"
    if first in _SINGULAR_START and second in _SINGLE_HEADS:
        if third in {"are", "were", "have", "do"} and fourth not in _PRONOUNS:
            yield "singular_agreement"
    if first in _POSSESSIVE_OR_THE and second in _PLURAL_SUBJECTS:
        if third in {"is", "was", "has", "does"}:
            yield "plural_agreement"
    if first in _PLURAL_SUBJECTS and second in {"is", "was", "has", "does"}:
        if third not in {"the", "a", "an"}:
            yield "plural_agreement"
    if first == "there":
        if second in {"is", "was"} and third in _PLURAL_AMOUNTS and fourth in _PLURAL_SUBJECTS:
            yield "existential_agreement"
        if second in {"are", "were"} and third in {"a", "an"} and fourth in _SINGLE_HEADS:
            if not re.search(r"[,;]|\b(?:and|or)\b", sentence, re.I):
                yield "existential_agreement"


def _short_fragment(sentence: str) -> bool:
    # Do not mistake a gerund subject for a fragment ("You running the show
    # was a surprise"). Require a short, simple complement and a full stop.
    if len(sentence) > 72 or not sentence.endswith("."):
        return False
    words = sentence[:-1].lower().split()
    if not 3 <= len(words) <= 6 or not all(w.isascii() and w.isalpha() for w in words):
        return False
    if words[2] not in {"a", "an", "the", "in", "on", "to", "for", "at", "about",
                        "with", "from", "home", "outside", "today", "here", "there"}:
        return False
    return not any(w in _FINITE or w.endswith(("s", "ed")) for w in words[2:])


def _progressive_fragment(sentence: str) -> bool:
    """Find short, subject-led -ing fragments before a dependent clause.

    This is a warning about the apparent absence of a finite verb. It cannot
    identify parts of speech reliably, so abstain on longer or complex leads.
    """
    match = _DEPENDENT.search(sentence)
    if not match or match.start() > 72 or sentence.endswith("?"):
        return False
    lead = sentence[:match.start()].lower().split()
    if not 2 <= len(lead) <= 5 or not all(w.isascii() and w.isalpha() for w in lead):
        return False
    if not lead[-1].endswith("ing") or len(lead[-1]) <= 4:
        return False
    if lead[0] not in _PRONOUNS and not (len(lead) >= 3 and lead[0] in _DETERMINERS):
        return False
    return not any(w in _FINITE or w.endswith(("s", "ed")) for w in lead[1:-1])


def _weak_evidence(sentence: str) -> bool:
    # Two independent families, never two symptoms of the same issue. Avoid
    # penalizing a lower-case heading or a typo by itself.
    if len(sentence.split(None, 5)) < 6 or "\x00" in sentence:
        return False
    unusual_case = sentence[0].islower() or bool(_LOWER_I.search(sentence))
    spacing = bool(_MID_PUNCT.search(sentence))
    spelling = bool(_NONSTANDARD.search(sentence))
    missing_end = sentence[-1].isalpha()
    return sum((unusual_case, spacing or missing_end, spelling)) >= 2


def _rules(sentence: str):
    # Keep the last few words only. Reset on punctuation, literals and numbers.
    head: list[str] = []
    leading = True
    prior = before = prev = ""
    for match in _TOKEN.finditer(sentence):
        raw = match[0]
        if not _ASCII_WORD.fullmatch(raw):
            leading = False
            prior = before = prev = ""
            continue
        word = raw.lower().replace("’", "'")
        if leading:
            if len(head) < 4 and (not head or raw.islower() or raw == "I"):
                head.append(word)
            else:
                leading = False
        if (prev, word) in _BAD_SEQUENCE:
            yield "verb_sequence"
        if word == prev and word in _REPEATS:
            yield "repeated_function_word"
        if prev in _DETERMINERS and word in _DETERMINERS and prev != word:
            # 'the A train' and 'a US ...' are legitimate.
            if raw.islower() and not (prev == "the" and word == "a"):
                yield "stacked_determiners"
        if prev in {"a", "an"} and len(raw) > 1 and raw.islower():
            if word.startswith(("honest", "honor", "honour", "hour", "heir")):
                vowel = True
            elif word.startswith(("univ", "uniqu", "unit", "use", "user", "usual", "euro",
                                  "one", "once", "union", "uniform")):
                vowel = False
            elif word.startswith(("u", "eu", "herb", "histor", "x", "y")):
                vowel = None
            else:
                vowel = word[0] in "aeio"
            if vowel is not None and (prev == "an") != vowel:
                yield "article_sound"
        if prev in {"a", "an", "this", "each", "every", "another"} and word in _PLURAL_NOUNS:
            if word != "people" and before not in {"of", "as"}:
                yield "determiner_number"
        if prev in _PLURAL_HEADS and word in _SINGULAR_COUNT:
            if match.end() == len(sentence) or sentence[match.end()] in ".,;:!?":
                yield "determiner_number"
        preference = before == "rather" and (prior == "would" or prior.endswith("'d"))
        if prev in _PRONOUNS and before not in _INVERSION and not preference:
            if prev in {"he", "she", "it"}:
                if word in _WRONG_THIRD:
                    yield "subject_agreement"
            elif word in _THIRD or word in {"is", "doesn't", "hasn't", "isn't"}:
                yield "subject_agreement"
            elif (prev == "i" and word in {"are", "aren't"}) or (
                    prev != "i" and word in {"am", "was", "wasn't"}):
                yield "subject_agreement"
            if word in _PREDICATES and before in {"", "if", "because", "when", "while"}:
                if word != "busy" or not _REFLEXIVE.match(sentence, match.end()):
                    yield "missing_copula"
        if prev in _BE and word in _AFTER_BE and before in _PRONOUNS:
            yield "copula_verb"
        if prev in _PLURAL_NOUNS and word in {"is", "was", "has", "does"}:
            if not prior and before in {"the", "these", "those", "many", "several", "some", "all", "both"}:
                yield "plural_agreement"
        if prev == "not" and before in _PRONOUNS and word in _BARE:
            yield "missing_auxiliary"
        if prev in {"have", "has", "had"} and word in {
            "went", "saw", "ate", "wrote", "gave", "took", "became", "knew", "began", "spoke",
        }:
            yield "participle"
        ambiguous = (prev in {"can", "may", "will", "might"}
                     and before not in _PRONOUNS and before not in _PLURAL_NOUNS)
        if (prev in _MODALS and not ambiguous) or prev in _NEG_AUX or (
            prev == "not" and before in _AUX_BEFORE_NOT
        ):
            if word in _INFLECTED or word == "to":
                yield "auxiliary_verb"
        if prev in {"did", "does", "do"} and before in _PRONOUNS and word in _PAST:
            yield "auxiliary_verb"
        if prev == "to" and before in {"want", "wants", "wanted", "need", "needs",
                                       "needed", "going", "able", "try", "tries", "tried"}:
            if word in _INFLECTED:
                yield "infinitive"
        if prev == "more" and word in {"better", "worse", "easier", "faster", "harder",
                                      "cheaper", "bigger", "smaller"}:
            yield "double_comparative"
        prior, before, prev = before, prev, word
    yield from _opening_rules(sentence, head)
    if _UNFINISHED.search(sentence):
        yield "unfinished_phrase"
    if _progressive_fragment(sentence):
        yield "progressive_fragment"
    if _weak_evidence(sentence):
        yield "combined_surface"


def inspect_english(text: str, *, literal_spans: tuple[tuple[int, int], ...] = ()) -> tuple[Finding, ...]:
    """Return one finding per rule per sentence. No finding does not imply correctness."""
    visible = protect_literals(text, literal_spans)
    findings = []
    for start, end in sentence_ranges(visible):
        for rule in dict.fromkeys(_rules(visible[start:end])):
            findings.append(Finding(rule, start, end))
    return tuple(findings)
