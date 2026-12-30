"""Explain one document locally, without a corpus run or cross-record decisions."""

from collections import Counter
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from .notation import MathImageAudit
from .pages import check_destination, render_page, write_page
from .quality import Decision, filter_document
from .records import records


def _row(index: int, decision: Decision, hide_text: bool) -> dict:
    block = decision.block
    row = {
        "index": index, "kind": block.kind, "region": block.region,
        "action": decision.action, "reasons": decision.reasons, "signals": decision.evidence,
        "masks": decision.masks, "characters": len(block.text),
        "spans": [asdict(span) for span in decision.review_spans],
    }
    if block.math_images:
        row["math_images"] = block.math_images
    if block.cues:
        row["cues"] = block.cues
    if not hide_text:
        row["text"] = block.text
        if decision.action == "partial":
            row["retained"] = decision.kept_text
    return row


def build_preview(source: Path, destination: Path, *, record: int = 1,
                  mode: str = "combined", article_body: bool = False,
                  review_repeats: bool = False, review_noise: bool = False,
                  wrapped_prose: bool = False, hide_text: bool = False,
                  audit_english: bool = False, preserve_math: bool = False,
                  review_math_images: bool = False, review_math_sentences: bool = False) -> dict:
    """Read through the chosen record only. Return statistics without text or IDs."""
    source, destination = Path(source), Path(destination)
    if type(record) is not int or not 1 <= record <= 2**53 - 1:
        raise ValueError("Choose a positive input record number")
    if type(hide_text) is not bool:
        raise ValueError("Choose a boolean for hide_text")
    if audit_english:
        from .english_audit import EnglishAudit
        english = EnglishAudit(mode)
    check_destination(None, destination, "preview")
    if not source.is_file():
        raise ValueError("Expected a local input file")
    with closing(records(source)) as items:
        for position, (_, kind, content) in enumerate(items, 1):
            if position == record:
                break
        else:
            raise ValueError(f"Input record {record} was not found")

    options = {
        "mode": mode, "review_repeats": review_repeats, "review_noise": review_noise,
        "wrapped_prose": wrapped_prose, "article_body": article_body,
    }
    preserve_math = preserve_math or review_math_images or review_math_sentences
    if preserve_math:
        options["preserve_math"] = True
    if review_math_images:
        options["review_math_images"] = True
    if review_math_sentences:
        options["review_math_sentences"] = True
    result = filter_document(content, input_format=kind, **options)
    rows = [_row(i, d, hide_text) for i, d in enumerate(result.decisions)]
    counts = Counter(row["action"] for row in rows)
    totals = {
        "record": record, "format": kind, "options": options, "hide_text": hide_text,
        "blocks": len(rows),
        "actions": {key: counts[key] for key in ("keep", "partial", "review", "drop")},
        "clean_characters": len(result.text), "masked_occurrences": sum(r["masks"] for r in rows),
        "reviewed_sentences": sum(len(d.review_spans) for d in result.decisions
                                  if d.block.kind == "paragraph" and d.reasons not in {
                                      ("share_prompt",), ("continuation_prompt",),
                                      ("quote_control",),
                                  }),
    }
    markers = sum(len(r["spans"]) for r in rows if r["kind"] == "heading")
    if markers:
        totals["heading_markers_for_review"] = markers
    prompts = sum(d.reasons == ("share_prompt",) for d in result.decisions)
    if prompts:
        totals["share_prompts_for_review"] = prompts
    links = sum(d.reasons == ("continuation_prompt",) for d in result.decisions)
    if links:
        totals["continuation_prompts_for_review"] = links
    controls = sum(len(d.review_spans) for d in result.decisions if d.reasons == ("quote_control",))
    if controls:
        totals["quote_controls_for_review"] = controls
    if result.jats:
        totals["jats"] = asdict(result.jats)
    if review_math_sentences:
        totals["math_sentences_for_review"] = sum(
            len(d.review_spans) for d in result.decisions if d.reasons == ("math_image_sentence",)
        )
    if preserve_math or result.jats:
        images = MathImageAudit()
        if images.observe(rows, result.standalone_math_images, bool(totals["clean_characters"])):
            totals["math_images"] = asdict(images)
    if audit_english:
        options["audit_english"] = True
        if totals["clean_characters"]:
            english.observe(result.decisions, rows)
        totals["english_audit"] = english.summary()
    write_page(destination, render_page("preview.html", {"totals": totals, "rows": rows}))
    return totals
