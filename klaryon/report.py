"""Reconcile the three run streams and produce an offline overview without document text."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Iterator
from contextlib import closing
from dataclasses import asdict
from hashlib import sha256
from html import escape
from importlib.resources import files as resources
from pathlib import Path
import sqlite3
from string import Template

from .decisions import _summarize
from .notation import MathImageAudit
from .pages import check_destination, resource_hash, write_page
from .records import _validate_id
from .review import _label, _quote_controls
from .types import JournalCounts
from .verify import checked_rows, checked_run

_SAMPLE = 6
_ACTIONS = ("keep", "partial", "review", "drop")
_REVIEW_GROUPS = {
    "Article layout": {"article_title", "article_header", "article_metadata", "article_caption",
                       "article_bio", "article_preview", "article_promotion", "article_share",
                       "article_widget", "article_comments", "article_provenance",
                       "article_highlights", "article_contact", "outside_article", "orphan_heading",
                       "other_article", "article_footer", "catalog_details", "catalog_excerpt",
                       "article_print", "article_publication", "article_figure_tools", "article_attachment",
                       "article_references", "article_credits", "journal_table", "journal_note",
                       "related_links", "detached_from_body"},
    "Math notation": {"unresolved_math", "math_repetition", "math_image_label", "math_image_gap"},
    "Repetition": {"protected_loop", "masked_loop", "varying_loop", "numeric_loop", "loop",
                   "sentence_copy", "sentence_variant", "subtitle_preview"},
    "Subtitle cues and notes": {"subtitle_timecode", "subtitle_metadata", "subtitle_check"},
    "Extraction noise": {"page_counter", "navigation_line", "link_list",
                         "spaced_letters", "encoding_damage"},
    "Interface or position": {"position", "linked_structure", "web_ui", "peripheral_code",
                              "source_boilerplate"},
    "Short or unusual text": {"isolated_fragment", "check_symbols", "fragment", "noise"},
}
_DROP_GROUPS = {
    "Page navigation": {"navigation"},
    "Links and controls": {"ui_text", "web_ui", "link_collection", "link_heavy", "interface"},
    "Repeated blocks": {"block_copy"},
    "Repetitive text": {"loop", "repetitive"},
    "Invalid text": {"invalid_text"},
    "Position or structure": {"position", "peripheral", "short", "no_terminal", "symbol_heavy",
                              "fragment", "noise"},
}
_OPTIONS = {
    "article_body": "Article body", "review_repeats": "Sentence repeats",
    "review_noise": "Extraction noise", "wrapped_prose": "Wrapped prose",
    "boilerplate": "Source prompts", "corpus": "Corpus audit",
    "near_audit": "Near matches", "density": "Density", "information": "Information",
    "coherence": "Sentence order", "english_audit": "English warnings",
    "preserve_math": "Math notation", "review_math_images": "Review formula images",
    "review_math_sentences": "Review sentences with formula images",
}


def _group(reason: str, groups: dict[str, set[str]]) -> str:
    return next((title for title, reasons in groups.items() if reason in reasons), "Other")


def _key(value: object) -> bytes:
    return sha256(_validate_id(value).encode("utf-8")).digest()


def _count(value: object) -> bool:
    return type(value) is int and value >= 0


class _Inspection:
    """Stream in input order. The temporary ID index retains fingerprints only."""

    def __init__(self, clean: Iterator[tuple[int, dict]], db: sqlite3.Connection,
                 policy: str, audit_english: bool):
        self.clean = clean
        self.db = db
        self.db.execute("CREATE TABLE ids (key BLOB PRIMARY KEY, written INTEGER) WITHOUT ROWID")
        self.policy = policy
        self.actions, self.reasons, self.duplicates = Counter(), Counter(), Counter()
        self.drops, self.holds = Counter(), Counter()
        self.masks = self.characters = self.written = self.sentences = self.markers = 0
        self.prompts = 0
        self.continuations = 0
        self.quote_controls = 0
        self.no_blocks = self.unreviewed = self.held_only = self.with_review = 0
        self.empty_inputs: list[int] = []
        self.audit_english = audit_english
        self.english = Counter(documents=0, documents_with_warnings=0, paragraphs=0,
                               partial_paragraphs=0, paragraphs_with_warnings=0,
                               sentences=0, characters=0)
        self.english_rules = Counter()
        self.warning_inputs: list[int] = []
        self.images = MathImageAudit()
        self.retained_image_text = False
        self.math_sentences = 0
        self.image_inputs: list[int] = []
        self.journals = Counter()

    def _blocks(self, blocks: list[dict]) -> tuple[bool, bool]:
        retained = held = False
        for block in blocks:
            action = block["action"]
            reasons = block["reason"]
            if (not _count(block["index"]) or action not in _ACTIONS or not _count(block["masks"])
                    or not isinstance(reasons, list) or not reasons or not all(map(_label, reasons))):
                raise ValueError
            self.masks += block["masks"]
            self.actions[action] += 1
            self.reasons.update(reasons)
            spans = block.get("review_spans", [])
            if (action == "keep" and spans) or (action == "partial" and not spans):
                raise ValueError
            if action in {"keep", "partial"}:
                retained = True
                if block.get("math_images") and reasons != ["math_image_sentence"]:
                    self.retained_image_text = True
            if "math_image_gap" in reasons and (
                not block.get("math_images") or action != "review" or spans or reasons != ["math_image_gap"]
            ):
                raise ValueError
            if "share_prompt" in reasons and (
                reasons != ["share_prompt"] or action != "partial" or block["kind"] != "paragraph"
                or len(spans) != 1 or spans[0]["rules"] != reasons or "source_start" in spans[0]
                or block["masks"] or block.get("math_images") or "share_quote" not in block["signals"]
            ):
                raise ValueError
            if "continuation_prompt" in reasons and (
                reasons != ["continuation_prompt"] or action != "partial" or block["kind"] != "paragraph"
                or len(spans) != 1 or spans[0]["rules"] != reasons or "source_start" in spans[0]
                or block["masks"] or block.get("math_images") or "local_continuation" not in block["signals"]
                or block["region"] not in {"article", "main"} or spans[0]["start"] < 49
            ):
                raise ValueError
            if "quote_control" in reasons:
                _quote_controls(block)
            if "math_image_sentence" in reasons and (
                reasons != ["math_image_sentence"] or action != "partial" or block["kind"] != "paragraph"
                or len(spans) > block.get("math_images", 0)
                or any(s["rules"] != reasons or "source_start" in s for s in spans)
            ):
                raise ValueError
            if action == "drop":
                primary = "block_copy" if "block_copy" in reasons else reasons[0]
                self.drops[_group(primary, _DROP_GROUPS)] += 1
            if spans:
                held = True
                for span in spans:
                    if span["rules"] == ["heading_marker"]:
                        self.markers += 1
                        self.holds["Article layout"] += 1
                    elif span["rules"] == ["share_prompt"]:
                        self.prompts += 1
                        self.holds["Article layout"] += 1
                    elif span["rules"] == ["continuation_prompt"]:
                        if reasons != span["rules"]:
                            raise ValueError
                        self.continuations += 1
                        self.holds["Article layout"] += 1
                    elif span["rules"] == ["quote_control"]:
                        if reasons != span["rules"]:
                            raise ValueError
                        self.quote_controls += 1
                        self.holds["Article layout"] += 1
                    elif span["rules"] == ["math_image_sentence"]:
                        self.sentences += 1
                        self.math_sentences += 1
                        self.holds["Math notation"] += 1
                    else:
                        self.sentences += 1
                        group = "Repetition" if "source_start" in span else "English sentences"
                        self.holds[group] += 1
            elif action == "review":
                held = True
                group = ("English sentences" if reasons[0] == "check_english"
                         else _group(reasons[0], _REVIEW_GROUPS))
                self.holds[group] += 1
        return retained, held

    def _english(self, number: int, blocks: list[dict], text: str) -> None:
        """Reconcile counts and ranges. Never copy stored rule labels to the page."""
        counts = self.english
        counts["documents"] += 1
        last_clean = 0
        for block in blocks:
            if block["kind"] != "paragraph" or block["action"] not in {"keep", "partial"}:
                if "english_warnings" in block:
                    raise ValueError
                continue
            counts["paragraphs"] += 1
            counts["partial_paragraphs"] += block["action"] == "partial"
            if "english_warnings" not in block:
                continue
            warnings = block["english_warnings"]
            if not isinstance(warnings, list) or not warnings:
                raise ValueError
            counts["paragraphs_with_warnings"] += 1
            last_block = 0
            gaps = iter(block.get("review_spans", []))
            gap = next(gaps, None)
            for warning in warnings:
                left, right = warning["start"], warning["end"]
                start, end = warning["clean_start"], warning["clean_end"]
                rules = warning["rules"]
                if (not all(map(_count, (left, right, start, end)))
                        or not last_block <= left < right or not last_clean <= start < end <= len(text)
                        or right - left != end - start or not isinstance(rules, list)
                        or not rules or not all(map(_label, rules)) or len(set(rules)) != len(rules)):
                    raise ValueError
                while gap and gap["end"] <= left:
                    gap = next(gaps, None)
                if gap and gap["start"] < right:
                    raise ValueError
                last_block, last_clean = right, end
                counts["sentences"] += 1
                counts["characters"] += end - start
                self.english_rules.update(rules)
        if last_clean:
            counts["documents_with_warnings"] += 1
            if len(self.warning_inputs) < _SAMPLE:
                self.warning_inputs.append(number)

    def observe(self, number: int, record: dict) -> None:
        try:
            doc_id = record["id"]
            written = record["written"]
            duplicate = record["duplicate"]
            retained, held = self._blocks(record["blocks"])
            if (type(written) is not bool or written and duplicate is not None
                    or retained != (written or duplicate is not None)):
                raise ValueError
            if "jats" in record:
                counts = record["jats"]
                if (not isinstance(counts, dict) or counts.keys() != asdict(JournalCounts()).keys()
                        or not all(map(_count, counts.values())) or counts["documents"] != 1
                        or counts["abstracts"] > 1 or counts["unresolved"] > counts["formulas"]):
                    raise ValueError
                self.journals.update(counts)
            if self.images.observe(record["blocks"], record.get("standalone_math_images", 0), written):
                if len(self.image_inputs) < _SAMPLE:
                    self.image_inputs.append(number)
            if (not written or not self.audit_english) and any(
                    "english_warnings" in b for b in record["blocks"]):
                raise ValueError
            if written:
                item = next(self.clean, None)
                if not item or item[1]["id"] != doc_id or not isinstance(item[1]["text"], str):
                    raise ValueError
                text = item[1]["text"]
                if not text.strip():
                    raise ValueError
                if self.audit_english:
                    self._english(number, record["blocks"], text)
                self.characters += len(text)
                self.written += 1
            elif duplicate is not None:
                kind = duplicate["kind"]
                if (kind not in {"exact", "near"} or self.policy == "none"
                        or kind == "near" and self.policy != "near"):
                    raise ValueError
                match = self.db.execute("SELECT written FROM ids WHERE key=?", (_key(duplicate["of"]),))
                if match.fetchone() != (1,):
                    raise ValueError
                self.duplicates[kind] += 1
            elif held:
                self.held_only += 1
            else:
                self.unreviewed += 1
                self.no_blocks += not record["blocks"]
                if len(self.empty_inputs) < _SAMPLE:
                    self.empty_inputs.append(number)
            self.with_review += held
            self.db.execute("INSERT INTO ids VALUES (?,?)", (_key(doc_id), written))
        except (KeyError, TypeError, ValueError, sqlite3.IntegrityError):
            raise ValueError(f"Inconsistent run data at input record {number}") from None

    def totals(self, summary: dict, queue: dict) -> dict:
        if next(self.clean, None) is not None:
            raise ValueError("Clean output has rows without matching decisions")
        for key, computed in (("blocks_before_dedup", self.actions), ("reasons", self.reasons),
                              ("duplicates", self.duplicates)):
            recorded = summary.get(key)
            if (not isinstance(recorded, dict) or not all(map(_count, recorded.values()))
                    or dict(computed) != recorded):
                raise ValueError(f"Inconsistent {key} totals")
        for key, value in (("written", self.written), ("clean_characters", self.characters),
                           ("masked_occurrences", self.masks),
                           ("empty_after_filter", self.unreviewed + self.held_only),
                           ("sentences_for_review", self.sentences),
                           ("heading_markers_for_review", self.markers),
                           ("share_prompts_for_review", self.prompts),
                           ("continuation_prompts_for_review", self.continuations),
                           ("quote_controls_for_review", self.quote_controls)):
            saved = summary.get(key, 0 if key.endswith("_for_review") else None)
            if not _count(saved) or saved != value:
                raise ValueError(f"Inconsistent {key} total")
        if self.audit_english:
            saved = summary["english_audit"]
            rules = saved.get("by_rule")
            if (any(not _count(saved.get(k)) or saved[k] != n for k, n in self.english.items())
                    or not isinstance(rules, dict) or not all(map(_count, rules.values()))
                    or rules != dict(self.english_rules)):
                raise ValueError("Inconsistent English audit totals")
        if self.journals or "jats" in summary:
            saved = summary.get("jats")
            if not self.journals or saved != dict(self.journals) or not all(map(_count, saved.values())):
                raise ValueError("Inconsistent JATS totals")
        checking = "review_math_images" in summary or "review_math_sentences" in summary
        if (checking and self.retained_image_text
                or not checking and self.reasons["math_image_gap"]
                or self.math_sentences != summary.get("math_sentences_for_review", 0)):
            raise ValueError("Inconsistent formula image review policy")
        if self.images.images or "math_images" in summary:
            counts = summary.get("math_images")
            if (not self.images.images or not (summary.get("preserve_math") or self.journals)
                    or counts != asdict(self.images) or not all(map(_count, counts.values()))):
                raise ValueError("Inconsistent formula image totals")
        if self.holds.total() != queue["totals"]["rows"]:
            raise ValueError("Inconsistent review totals")
        return {
            "documents": summary["documents"], "written": self.written,
            "duplicates": dict(self.duplicates), "empty_after_filter": self.held_only + self.unreviewed,
            "empty_with_review": self.held_only, "empty_without_review": self.unreviewed,
            "no_extracted_blocks": self.no_blocks, "empty_without_review_inputs": self.empty_inputs,
            "documents_with_review": self.with_review, "masked_occurrences": self.masks,
            "clean_characters": self.characters, "blocks": dict(self.actions),
            "drop_groups": dict(self.drops), "review_groups": dict(self.holds),
            "choices": queue["totals"], "next_pending": queue["next_pending"],
            "decision_files": queue["files"], "repeated_decisions": queue["repeated_decisions"],
            "reconsider_rows": [x["row"] for x in queue["examples"]["reconsider"]],
            "later_rows": [x["row"] for x in queue["examples"]["later"]],
            **({"heading_markers_for_review": self.markers} if self.markers else {}),
            **({"share_prompts_for_review": self.prompts} if self.prompts else {}),
            **({"continuation_prompts_for_review": self.continuations} if self.continuations else {}),
            **({"quote_controls_for_review": self.quote_controls} if self.quote_controls else {}),
            **({"math_sentences_for_review": self.math_sentences} if "review_math_sentences" in summary else {}),
            **({"jats": dict(self.journals)} if self.journals else {}),
            **({"math_images": {**asdict(self.images), "inputs": self.image_inputs}}
               if self.images.images else {}),
            **({"english_audit": {**self.english, "inputs": self.warning_inputs}}
               if self.audit_english else {}),
        }



def _list(counts: dict[str, int], empty: str) -> str:
    items = "".join(f"<li><span>{escape(label)}</span><b>{n:,}</b></li>"
                    for label, n in sorted(counts.items(), key=lambda item: (-item[1], item[0])))
    if not items:
        return f'<p class="quiet">{escape(empty)}</p>'
    return f'<ul class="counts">{items}</ul>'


def _chart(series: tuple[tuple[str, int], ...]) -> str:
    total = sum(n for _, n in series)
    left = 0
    shapes, items = [], []
    for i, (label, n) in enumerate(series):
        if n:
            shapes.append(f'<rect x="{left}" y="0" width="{n}" height="1" class="c{i}"/>')
        left += n
        items.append(f'<li><i class="c{i}"></i><span>{escape(label)}</span><b>{n:,}</b></li>')
    return (f'<svg viewBox="0 0 {max(total, 1)} 1" preserveAspectRatio="none" aria-hidden="true">'
            + "".join(shapes) + '</svg><ul class="legend">' + "".join(items) + "</ul>")


def _rows(numbers: list[int]) -> str:
    return ", ".join(f"{n:,}" for n in numbers) or "None"


def _warnings(audit: dict | None) -> str:
    if audit is None:
        return ""
    return (
        '<details open><summary>English warnings in clean text</summary>'
        f'<p>{audit["sentences"]:,} flagged sentences remain in the output. '
        f'They occur in {audit["paragraphs_with_warnings"]:,} of {audit["paragraphs"]:,} '
        f'prose blocks across {audit["documents_with_warnings"]:,} documents.</p>'
        f'<p>First flagged input records &middot; {_rows(audit["inputs"])}</p>'
        '<p class="note">These suggestions add no review rows. Check the highlighted sentences '
        'with <code>preview --audit-english --record</code> and the same document settings. '
        'Positions start at 1. The list shows up to six records.</p></details>'
    )


def _image_warnings(audit: dict | None, sentences: int | None = None) -> str:
    if audit is None:
        return ""
    note = "" if sentences is None else (
        f'<p>Sent {sentences:,} sentences with formula gaps to review. '
        'Other text in those paragraphs can still appear in the output.</p>'
    )
    return (
        '<details open><summary>Check formula images</summary>'
        f'<p>Found {audit["images"]:,} possible formula images across {audit["documents"]:,} inputs. '
        f'{audit["standalone"]:,} images had no surrounding text. '
        f'{audit["retained_blocks"]:,} of {audit["blocks"]:,} affected blocks contributed text '
        'to the clean output.</p>'
        f'{note}'
        f'<p>First affected input records &middot; {_rows(audit["inputs"])}</p>'
        '<p class="note">Images were never read. Check the original source for missing expressions. '
        'Use the same math settings with <code>preview --record</code> and select Math images. '
        'Positions start at 1. The list shows up to six records.</p></details>'
    )


def _journals(stats: dict | None) -> str:
    if not stats:
        return ""
    return (
        '<details open><summary>Journal articles</summary>'
        f'<p>Read {stats["documents"]:,} JATS records with {stats["abstracts"]:,} primary abstracts '
        f'and {stats["sections"]:,} sections. Encountered {stats["formulas"]:,} formulas, '
        f'including {stats["unresolved"]:,} unresolved expressions.</p>'
        f'<p>Figures · {stats["figures"]:,} · Tables · {stats["tables"]:,} · '
        f'Supplements · {stats["supplements"]:,} · References · {stats["references"]:,}</p>'
        f'<p class="note">Counts precede filtering and duplicate checks. '
        f'Skipped {stats["sub_articles"]:,} separate sub-articles and responses. '
        'Check the source for missing formula text and table structure.</p></details>'
    )


def _render(summary: dict, result: dict) -> str:
    template = resources("klaryon").joinpath("report.html").read_text(encoding="utf-8")
    duplicates = result["duplicates"]
    choices = result["choices"]
    blocks = result["blocks"]
    options = [name for key, name in _OPTIONS.items() if key in summary]
    document_series = (("Written", result["written"]), ("Duplicate", sum(duplicates.values())),
                       ("Empty with review", result["empty_with_review"]),
                       ("Empty without review", result["empty_without_review"]))
    review_series = (("Keep excluded", choices["excluded"]), ("Reconsider", choices["reconsider"]),
                     ("Later", choices["later"]), ("Unmarked", choices["pending"]))
    block_names = ("Kept", "Partly kept", "Sent to review", "Dropped")
    return Template(template).substitute(
        hash=resource_hash(template, "style"),
        documents=f'{result["documents"]:,}', written=f'{result["written"]:,}',
        characters=f'{result["clean_characters"]:,}', masks=f'{result["masked_occurrences"]:,}',
        outcomes=_chart(document_series), progress=_chart(review_series),
        exact=f'{duplicates.get("exact", 0):,}', near=f'{duplicates.get("near", 0):,}',
        no_blocks=f'{result["no_extracted_blocks"]:,}', empty=_rows(result["empty_without_review_inputs"]),
        queue=f'{choices["rows"]:,}', held=f'{result["documents_with_review"]:,}',
        files=f'{result["decision_files"]:,}', repeated=f'{result["repeated_decisions"]:,}',
        pending=_rows([result["next_pending"]] if result["next_pending"] else []),
        reconsider=_rows(result["reconsider_rows"]), later=_rows(result["later_rows"]),
        blocks=_chart(tuple((name, blocks.get(key, 0)) for name, key in zip(block_names, _ACTIONS))),
        block_count=f'{sum(blocks.values()):,}',
        drops=_list(result["drop_groups"], "No blocks dropped."),
        reviews=_list(result["review_groups"], "No rows to review."),
        mode=escape(summary["mode"].title()), dedup=escape(summary["dedup"].title()),
        options=", ".join(options) or "None",
        warnings=(_journals(result.get("jats"))
                  + _image_warnings(result.get("math_images"), result.get("math_sentences_for_review"))
                  + _warnings(result.get("english_audit"))),
    )


def build_report(directory: Path, destination: Path, *, decisions: Iterable[Path] = ()) -> dict:
    """Check a completed run, reconcile optional choices and write a new local HTML file."""
    directory, destination = Path(directory), Path(destination)
    check_destination(directory, destination, "report")
    summary, files = checked_run(directory)
    rows = checked_rows(directory / "clean.jsonl", files["clean.jsonl"])
    with closing(rows), closing(sqlite3.connect("")) as db:
        inspection = _Inspection(rows, db, summary["dedup"], "english_audit" in summary)
        queue = _summarize(directory, decisions, summary, files,
                           examples=_SAMPLE, observe=inspection.observe)
        result = inspection.totals(summary, queue)
    write_page(destination, _render(summary, result))
    return result
