"""Word matching, English sentence boundaries and offset-preserving literal protection."""

from collections import deque
from collections.abc import Iterator
import re
import unicodedata

# Do not match across a quote, a piece of code or punctuation. A marker occupies
# exactly one character so that offsets also work with non-ASCII input.
_LITERAL = re.compile(
    r'(?<!\x60)\x60++[^\x60\n]++\x60++|“[^“”\n]+”|"[^"\n]+"|'
    r"(?<!\w)'[^'\n]+'(?!\w)|‘[^‘’\n]+’|https?://[^\s]+"
)
_END = re.compile(r"""(?<![.!?])[.!?]++[)\]}]*+(?=\s|$)|[。！？]++[」』）]*+""")
_QUOTED_END = re.compile(r"""(?<![.!?])[.!?]++[)\]}"'’”»]*+(?=\s|$)|[。！？]++[」』）”’]*+""")
_ABBR = re.compile(
    r"(?:\b(?:mr|mrs|ms|dr|prof|sr|jr|st|fig|vs|etc|e\.g|i\.e)|\b[a-z]|\b(?:[a-z]\.)+[a-z])\.$",
    re.I,
)
_NEW_CLAUSE = re.compile(r"\s+(?:She|He|I|We|They|It|You|This|These|Those|The)\b")
_NUMBER_OR_NEGATION = re.compile(
    r"\d|\b(?:no|not|never|cannot|[a-z]+n['’]t|hayır|asla|hiç|hiçbir(?:i|isi)?|"
    r"değil\w*|yok(?:tu|tur|muş|uz|sun|um)?|olmadı|olmayan|bulunmadı|görülmedi|"
    r"[^\W\d_]{1,40}m[ıiuü]yor(?:um|sun|uz|lar|du|muş)?|[^\W\d_]{1,40}m[ae]y[ıi]n)\b",
    re.I,
)


def word_sequences(text: str) -> Iterator[tuple[str, ...]]:
    """Yield adjacent groups of four words without retaining a copy of the text."""
    window: deque[str] = deque(maxlen=4)
    for word in re.finditer(r"[^\W_]+", text):
        window.append(word[0].casefold())
        if len(window) == 4:
            yield tuple(window)


def folded_words(text: str, pattern: re.Pattern[str]) -> list[str]:
    """Find whole words before a case fold can introduce a combining mark."""
    if text.isascii():
        return pattern.findall(text.lower())
    # U+0130 folds to 'i' plus a combining dot. A regex applied after that
    # expansion can split a single word into two. Never edit the source text.
    normalized = unicodedata.normalize("NFC", text)
    if len(normalized) <= 32768:
        return list(map(str.casefold, pattern.findall(normalized)))
    # Avoid holding two full lists of words from a large prose block.
    words = pattern.findall(normalized)
    for index, word in enumerate(words):
        folded = word.casefold()
        if folded != word:
            words[index] = folded
    return words


def has_number_or_negation(text: str) -> bool:
    """Keep digits and common English and Turkish negatives out of weak layout inferences."""
    return _NUMBER_OR_NEGATION.search(text) is not None


def protect_literals(text: str, spans: tuple[tuple[int, int], ...]) -> str:
    if not spans and not _LITERAL.search(text):
        return text
    chars = list(text)
    last = 0
    for left, right in spans:
        if not last <= left <= right <= len(text):
            raise ValueError("Literal span outside the supplied text")
        chars[left:right] = "\x00" * (right - left)
        last = right
    hidden = _LITERAL.sub(lambda m: "\x00" * len(m[0]), "".join(chars))
    # A closing quote can double as the end of the containing sentence.
    # Transfer only the boundary to its final position, keeping all offsets.
    def protect_run(match: re.Match[str]) -> str:
        end = match.end()
        if _NEW_CLAUSE.match(text, end) and text[match.start():end].rstrip(
                "\"'’”").endswith((".", "!", "?")):
            return "\x00" * (len(match[0]) - 1) + "."
        return match[0]
    return re.sub(r"\x00+", protect_run, hidden)


def ends_in_abbreviation(text: str) -> bool:
    """Use the sentence splitter's abbreviation list at an interrupted line."""
    return _ABBR.search(text[-12:]) is not None


def sentence_ranges(text: str, *, include_closing_quotes: bool = False,
                    split_abbreviations: bool = False):
    start = 0
    pattern = _QUOTED_END if include_closing_quotes else _END
    for boundary in pattern.finditer(text):
        end = boundary.end()
        if not split_abbreviations and boundary[0] == "." and end != len(text):
            abbreviation = _ABBR.search(text[max(start, end-12):end])
            if abbreviation and not (abbreviation[0].count(".") > 1 and _NEW_CLAUSE.match(text, end)):
                continue
        if end > start:
            yield start, end
        start = end
        while start < len(text) and text[start].isspace():
            start += 1
    if start < len(text):
        yield start, len(text)
