"""Local, streaming document processing. Publish only completed runs."""
from __future__ import annotations

from collections import Counter
from contextlib import ExitStack
from dataclasses import asdict
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
from typing import TextIO

from .boilerplate import Boilerplate
from .corpus import CorpusIndex
from .dedup import Deduplicator
from .density import inspect_density
from .integrity import OUTPUTS, manifest, stream_info, update_record
from .notation import MathImageAudit
from .parallel import MAX_WORKERS, DocumentFilter
from .quality import MODES
from .records import sourced_records


def _write(stream: TextIO, row: dict) -> None:
    stream.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")


def _publish(stage: Path, destination: Path) -> None:
    """Retry just the final rename if Windows temporarily blocks a closed run."""
    delays = iter((0.01, 0.02, 0.04, 0.08, 0.16))
    while True:
        # A second run may have finished while we were waiting. Never replace it.
        if destination.exists() or destination.is_symlink():
            raise FileExistsError(destination)
        try:
            stage.rename(destination)
            return
        except OSError as exc:
            # A reader can hold a file without allowing its parent to move.
            # Access denied can also be permanent. Bound the wait in both cases.
            delay = next(delays, None)
            if delay is None or getattr(exc, "winerror", None) not in {5, 32, 33}:
                raise
            sleep(delay)


def run(source: Path, destination: Path, *, mode: str = "combined",
        dedup: str = "exact", review_repeats: bool = False,
        audit_coherence: bool = False, audit_density: bool = False,
        audit_corpus: bool = False, review_noise: bool = False,
        review_boilerplate: bool = False, wrapped_prose: bool = False,
        audit_near: bool = False, audit_information: bool = False,
        article_body: bool = False, workers: int = 1, audit_english: bool = False,
        preserve_math: bool = False, review_math_images: bool = False,
        review_math_sentences: bool = False) -> dict:
    """Process a file into a new folder. Deduplication applies to cleaned text."""
    if mode not in MODES or dedup not in {"none", "exact", "near"}:
        raise ValueError("Unknown filter mode or deduplication strategy")
    if article_body and mode == "baseline":
        raise ValueError("Article body selection requires combined or english mode")
    if review_math_images and review_math_sentences:
        raise ValueError("Choose whole blocks or individual sentences for math image review")
    preserve_math = preserve_math or review_math_images or review_math_sentences
    if preserve_math and mode == "baseline":
        raise ValueError("Math notation requires combined or english mode")
    if audit_english:
        from .english_audit import EnglishAudit
        english = EnglishAudit(mode)
    if type(workers) is not int or not 1 <= workers <= MAX_WORKERS:
        raise ValueError(f"Choose between 1 and {MAX_WORKERS} workers")
    source, destination = Path(source), Path(destination)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(f"Choose a new output directory: {destination}")
    if not source.is_file():
        raise FileNotFoundError(f"Input file not found: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    start = perf_counter()
    actions, reasons, copies = Counter(), Counter(), Counter()
    language_rules, repeat_rules = Counter(), Counter()
    density_status = Counter()
    near_reasons = Counter()
    if audit_information:
        from .information import InformationAudit
        information = InformationAudit()
    if audit_coherence:
        from .coherence import inspect_coherence
        coherence_status = Counter()
        skipped_partial = 0
    sentence_count = math_sentences = whole_reviews = 0
    heading_markers = share_prompts = continuation_prompts = 0
    quote_controls = 0
    images = MathImageAudit()
    journals = Counter()
    documents = accepted = masked = input_chars = output_chars = 0
    with TemporaryDirectory(dir=destination.parent, prefix=".klaryon-") as scratch:
        stage = Path(scratch) / "result"
        stage.mkdir()
        with ExitStack() as stack:
            outputs = {name: stack.enter_context(
                (stage / name).open("x+", encoding="utf-8", newline="\n")
            ) for name in OUTPUTS}
            clean, review = outputs["clean.jsonl"], outputs["review.jsonl"]
            corpus = None
            if audit_corpus:
                corpus = stack.enter_context(CorpusIndex(Path(scratch) / "corpus.sqlite"))
                pending = Path(scratch) / "pending.jsonl"
                audit = stack.enter_context(pending.open("x+", encoding="utf-8", newline="\n"))
            else:
                audit = outputs["audit.jsonl"]
            ids = sqlite3.connect(str(Path(scratch) / "ids.sqlite"))
            stack.callback(ids.close)
            ids.execute("CREATE TABLE seen (id TEXT PRIMARY KEY) WITHOUT ROWID")
            index = None
            if dedup != "none" or audit_near:
                index = stack.enter_context(Deduplicator(
                    near=dedup == "near", path=str(Path(scratch) / "copies.sqlite"),
                    audit_near=audit_near,
                ))

            parser = stack.enter_context(DocumentFilter(workers, {
                "mode": mode, "review_repeats": review_repeats, "review_noise": review_noise,
                "wrapped_prose": wrapped_prose, "article_body": article_body, "preserve_math": preserve_math,
                "review_math_images": review_math_images,
                "review_math_sentences": review_math_sentences,
            }))

            def inputs(digest, *, grouped_only=False):
                for number, row in enumerate(sourced_records(source), 1):
                    update_record(digest, row)
                    if grouped_only:
                        if not row[3]:
                            continue
                    else:
                        try:
                            ids.execute("INSERT INTO seen VALUES (?)", (row[0],))
                        except sqlite3.IntegrityError as exc:
                            raise ValueError(f"Duplicate id at document {number}") from exc
                    yield row

            templates = Boilerplate(ids) if review_boilerplate else None
            if templates is not None:
                first_pass = sha256()
                for _, group, _, result in parser.process(inputs(first_pass, grouped_only=True)):
                    templates.observe(group, result)
                templates.freeze()

            source_hash = sha256()
            for doc_id, group, characters, result in parser.process(inputs(source_hash)):
                documents += 1
                input_chars += characters
                if templates is not None:
                    result = templates.apply(group, result)
                decisions = []
                previews = []
                has_code = False
                has_math = bool(result.standalone_math_images)
                for n, d in enumerate(result.decisions):
                    if d.action in {"keep", "partial"}:
                        has_code |= d.block.kind == "code"
                        has_math |= bool(d.block.notation or d.block.math_images)
                    actions[d.action] += 1
                    reasons.update(d.reasons)
                    masked += d.masks
                    decisions.append({
                        "index": n, "kind": d.block.kind, "region": d.block.region,
                        "action": d.action, "reason": d.reasons,
                        "signals": d.evidence, "masks": d.masks,
                    })
                    if d.block.math_images:
                        decisions[-1]["math_images"] = d.block.math_images
                    if d.block.cues:
                        decisions[-1]["cues"] = d.block.cues
                        if d.block.kind == "preview":
                            previews.append(decisions[-1])
                        elif previews and d.block.kind == "paragraph":
                            for earlier in previews:
                                earlier["covered_by_cue"] = d.block.cues[0]
                            previews.clear()
                    # Count before document matching. A review gap can break
                    # the connections between sentences in a partial block.
                    if audit_coherence and d.block.kind == "paragraph":
                        if d.action == "keep":
                            report = inspect_coherence(d.block.text, literal_spans=d.block.literal_spans)
                            decisions[-1]["coherence"] = asdict(report)
                            coherence_status[report.status] += 1
                        elif d.action == "partial":
                            skipped_partial += 1
                    if d.review_spans:
                        spans = []
                        decisions[-1]["review_spans"] = spans
                        for span in d.review_spans:
                            source_range = {}
                            if span.rules == ("heading_marker",):
                                heading_markers += 1
                            elif span.rules == ("share_prompt",):
                                share_prompts += 1
                            elif span.rules == ("continuation_prompt",):
                                continuation_prompts += 1
                            elif span.rules == ("quote_control",):
                                quote_controls += 1
                            elif span.rules == ("math_image_sentence",):
                                sentence_count += 1
                                math_sentences += 1
                            elif span.source_start is not None:
                                sentence_count += 1
                                source_range = {"source_start": span.source_start,
                                                "source_end": span.source_end}
                                repeat_rules.update(span.rules)
                            else:
                                sentence_count += 1
                                language_rules.update(span.rules)
                            spans.append({"start": span.start, "end": span.end,
                                          "rules": span.rules, **source_range})
                            _write(review, {"id": doc_id, "index": n,
                                            "text": d.block.text[span.start:span.end],
                                            "reason": span.rules, "start": span.start,
                                            "end": span.end, **source_range})
                    elif d.action == "review":
                        whole_reviews += 1
                        _write(review, {"id": doc_id, "index": n, "text": d.block.text,
                                        "reason": d.reasons})
                text = result.text
                match = candidate = None
                if index:
                    match, candidate = index.assess(doc_id, text, has_code=has_code, has_math=has_math)
                    if dedup == "none":
                        match = None
                if match:
                    copies[match.kind] += 1
                elif text:
                    _write(clean, {"id": doc_id, "text": text})
                    accepted += 1
                    output_chars += len(text)
                record = {"id": doc_id, "blocks": decisions,
                          "duplicate": asdict(match) if match else None,
                          "written": bool(text and not match)}
                if result.standalone_math_images:
                    record["standalone_math_images"] = result.standalone_math_images
                if result.jats:
                    record["jats"] = asdict(result.jats)
                    journals.update(record["jats"])
                if preserve_math or result.jats:
                    images.observe(decisions, result.standalone_math_images, record["written"])
                if candidate:
                    record["near_candidate"] = asdict(candidate)
                    near_reasons[candidate.reason] += 1
                if audit_information and record["written"]:
                    information.observe(result.decisions, decisions)
                if audit_english and record["written"]:
                    english.observe(result.decisions, decisions)
                if audit_density or corpus is not None:
                    # Offsets refer to the written text, including any intervening
                    # non-prose blocks and blank lines left by sentence review.
                    prose, starts = [], []
                    position = 0
                    for decision in result.decisions:
                        if part := decision.kept_text:
                            if decision.block.kind == "paragraph":
                                prose.append(part)
                                starts.append(position)
                            position += len(part) + 2
                    if audit_density:
                        density = inspect_density("\n\n".join(prose))
                        record["density"] = asdict(density)
                        density_status[density.status] += 1
                    if corpus is not None and record["written"]:
                        record["corpus"] = corpus.observe(prose, starts=starts)
                _write(audit, record)
            if not documents:
                raise ValueError("Input contains no records")
            if templates is not None:
                if first_pass.digest() != source_hash.digest():
                    raise ValueError("Input changed between boilerplate passes")
                template_summary = templates.summary()
            if corpus is not None:
                audit.seek(0)
                corpus_summary = corpus.finish_streams(audit, outputs["audit.jsonl"])
            files = {}
            for name, output in outputs.items():
                # Seek flushes the text writer. Read the bytes back from the
                # same file handle before closing all files for publication.
                output.seek(0)
                files[name] = stream_info(output.buffer)
        layout_reviews = heading_markers + share_prompts + continuation_prompts + quote_controls
        if files["review.jsonl"]["rows"] != whole_reviews + sentence_count + layout_reviews:
            raise ValueError("Review row count disagrees with decisions")
        elapsed = perf_counter() - start
        summary = {
            "mode": mode, "dedup": dedup, "documents": documents,
            "written": accepted, "duplicates": dict(copies),
            "empty_after_filter": documents - accepted - sum(copies.values()),
            "blocks_before_dedup": dict(actions), "reasons": dict(sorted(reasons.items())),
            "masked_occurrences": masked, "source_characters": input_chars,
            "clean_characters": output_chars, "processing_seconds": round(elapsed, 6),
        }
        if review_boilerplate:
            summary["boilerplate"] = template_summary
        if review_noise:
            summary["review_noise"] = True
        if article_body:
            summary["article_body"] = True
        if heading_markers:
            summary["heading_markers_for_review"] = heading_markers
        if share_prompts:
            summary["share_prompts_for_review"] = share_prompts
        if continuation_prompts:
            summary["continuation_prompts_for_review"] = continuation_prompts
        if quote_controls:
            summary["quote_controls_for_review"] = quote_controls
        if wrapped_prose:
            summary["wrapped_prose"] = True
        if preserve_math:
            summary["preserve_math"] = True
        if review_math_images:
            summary["review_math_images"] = True
        if review_math_sentences:
            summary["review_math_sentences"] = True
            summary["math_sentences_for_review"] = math_sentences
        if images.images:
            summary["math_images"] = asdict(images)
        if journals:
            summary["jats"] = dict(journals)
        if audit_near:
            summary["near_audit"] = {"candidates": near_reasons.total(),
                                     "by_status": dict(sorted(index.coverage.items())),
                                     "by_reason": dict(sorted(near_reasons.items()))}
        if mode == "english" or review_repeats or review_math_sentences:
            summary["sentences_for_review"] = sentence_count
        if review_repeats:
            summary["review_repeats"] = True
            summary["repeat_rules"] = dict(sorted(repeat_rules.items()))
        if mode == "english":
            summary["english_rules"] = dict(sorted(language_rules.items()))
        if audit_english:
            summary["english_audit"] = english.summary()
        if audit_corpus:
            summary["corpus"] = corpus_summary
        if audit_density:
            summary["density"] = {"documents": density_status.total(),
                                  "by_status": dict(sorted(density_status.items()))}
        if audit_information:
            summary["information"] = information.summary()
        if audit_coherence:
            summary["coherence"] = {
                "paragraphs": coherence_status.total(), "scored": coherence_status["scored"],
                "by_status": dict(sorted(coherence_status.items())),
                "skipped_partial": skipped_partial,
            }
        summary["integrity"] = manifest(summary, source_hash.hexdigest(), files)
        (stage / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        _publish(stage, destination)
    return summary
