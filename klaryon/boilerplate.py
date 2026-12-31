"""Learn recurring prompts at the edges of documents from one local source."""

from dataclasses import replace
from hashlib import blake2b
import re
import sqlite3

from .quality import Result
from .units import word_count

# Match the entire prompt. A word in the lead-in cannot supply the object
# of an unrelated action, and a trailing fact must stay with its paragraph.
_PROMPT = re.compile(
    r"(?:for (?:more|the latest) (?:news|stories|updates|articles|posts|tips|information),? |please )?"
    r"(?:"
    r"(?:subscribe (?:to|for)|sign up for) (?:(?:our|the) )?"
    r"(?:(?:daily|weekly|monthly|email|free) )?(?:newsletter|mailing list|updates|feed|bulletin)"
    r"|join (?:our|the) (?:mailing list|newsletter)"
    r"|follow us on (?:social media|instagram|facebook|linkedin|youtube)"
    r"|share (?:this|the) (?:article|story|post)"
    r"|download (?:our|the) app"
    r")(?: today| now| here)?[.!]?"
)


def _key(text: str) -> bytes:
    return blake2b(text.encode("utf-8"), digest_size=16).digest()


def _fold(text: str) -> str:
    return " ".join(text.casefold().split())


def _paragraphs(result: Result):
    return [(i, d) for i, d in enumerate(result.decisions)
            if d.block.kind == "paragraph" and d.action in {"keep", "partial"}]


def _candidates(rows):
    if len(rows) < 2:
        return
    for edge, (index, decision) in enumerate((rows[0], rows[-1])):
        block = decision.block
        if (decision.action != "keep" or decision.masks or block.literal_spans
                or len(block.text) > 240 or block.region not in {"body", "article", "main", "journal_body"}):
            continue
        text = _fold(block.text)
        if 4 <= word_count(text) <= 32 and _PROMPT.fullmatch(text):
            yield index, edge, _key(text)


class Boilerplate:
    """An index scoped to one input file. The caller owns the scratch database."""

    def __init__(self, db: sqlite3.Connection):
        self.db = db
        self.db.executescript("""
            CREATE TABLE bp_docs (
                source BLOB, doc BLOB, PRIMARY KEY(source, doc)
            ) WITHOUT ROWID;
            CREATE TABLE bp_votes (
                source BLOB, edge INTEGER, phrase BLOB, doc BLOB,
                PRIMARY KEY(source, edge, phrase, doc)
            ) WITHOUT ROWID;
        """)
        self.missing = self.distinct = self.reviewed = 0

    def observe(self, source: str, result: Result) -> None:
        rows = _paragraphs(result)
        if not rows:
            return
        group = _key(source)
        doc = blake2b(digest_size=16)
        for _, decision in rows:
            doc.update(_key(_fold(decision.kept_text)))
        digest = doc.digest()
        self.distinct += self.db.execute("INSERT OR IGNORE INTO bp_docs VALUES (?, ?)",
                                         (group, digest)).rowcount
        # A quoted copy can precede an eligible one with the same prose.
        # Count the document once and each eligible edge once, independently.
        for _, edge, phrase in _candidates(rows):
            self.db.execute("INSERT OR IGNORE INTO bp_votes VALUES (?, ?, ?, ?)",
                            (group, edge, phrase, digest))

    def freeze(self) -> None:
        # 3 distinct documents and 60% of the source, counted separately by edge.
        self.db.executescript("""
            CREATE TABLE bp_hits (
                source BLOB, edge INTEGER, phrase BLOB,
                PRIMARY KEY(source, edge, phrase)
            ) WITHOUT ROWID;
            WITH totals AS (SELECT source, count(*) AS total FROM bp_docs GROUP BY source)
            INSERT INTO bp_hits
                SELECT source, edge, phrase FROM bp_votes JOIN totals USING (source)
                GROUP BY source, edge, phrase, total
                HAVING count(*) >= 3 AND 5 * count(*) >= 3 * total;
        """)

    def apply(self, source: str, result: Result) -> Result:
        if not source:
            self.missing += 1
            return result
        rows = _paragraphs(result)
        group = _key(source)
        selected = []
        for index, edge, phrase in _candidates(rows):
            found = self.db.execute(
                "SELECT 1 FROM bp_hits WHERE source=? AND edge=? AND phrase=?",
                (group, edge, phrase),
            ).fetchone()
            if found:
                selected.append(index)
        if not selected or len(selected) == len(rows):
            return result
        decisions = list(result.decisions)
        for index in selected:
            decisions[index] = replace(decisions[index], action="review",
                                       reasons=("source_boilerplate",))
        self.reviewed += len(selected)
        return replace(result, decisions=tuple(decisions))

    def summary(self) -> dict:
        return {
            "missing_source": self.missing,
            "distinct_prose_documents": self.distinct,
            "templates": self.db.execute("SELECT count(*) FROM bp_hits").fetchone()[0],
            "blocks_for_review": self.reviewed,
        }
