"""Language-independent text units.

Chinese and Japanese do not separate words with spaces, so a whitespace word
count reads a whole paragraph as one word. Here every Han and kana character
counts as one unit. Text without those characters gives exactly the same
units as a whitespace split, so English, Turkish and other spaced scripts are
measured as before.
"""
from __future__ import annotations

import re

CJK = "\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
_HAS_CJK = re.compile(f"[{CJK}]")
# Ideographic space and CJK or full-width punctuation separate units like spaces.
_MARKS = "\u3000-\u303f\uff01-\uff0f\uff1a-\uff20\uff3b-\uff40\uff5b-\uff65"
_UNIT = re.compile(f"[{CJK}]|[^\\s{CJK}{_MARKS}]+")
# Full-width sentence ends need no space after them.
CJK_STOPS = "。！？"


def units(text: str) -> list[str]:
    """Whitespace-separated words, with each Han or kana character as one unit."""
    return _UNIT.findall(text) if _HAS_CJK.search(text) else text.split()


def word_count(text: str) -> int:
    """Number of units: a whitespace word count that also works for CJK text."""
    return len(_UNIT.findall(text)) if _HAS_CJK.search(text) else len(text.split())


class WordPattern:
    """A word pattern that matches each Han or kana character as a word of its own.

    ``core`` uses ``W`` for the word character class. Text without CJK
    characters is matched by ``core`` with ``\\w``, exactly as before and at
    the same speed; other text by a pattern whose letters exclude CJK
    characters, which match one at a time.
    """

    def __init__(self, core: str) -> None:
        self.plain = re.compile(core.replace("W", r"\w"))
        self.cjk = re.compile(f"[{CJK}]|" + core.replace("W", f"[^\\W{CJK}]"))

    def _pick(self, text: str) -> re.Pattern[str]:
        return self.cjk if _HAS_CJK.search(text) else self.plain

    def findall(self, text: str) -> list[str]:
        return self._pick(text).findall(text)

    def finditer(self, text: str):
        return self._pick(text).finditer(text)

    def search(self, text: str):
        return self._pick(text).search(text)


def word_pattern(core: str) -> WordPattern:
    return WordPattern(core)
