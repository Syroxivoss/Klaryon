"""Command line for filtering a local file."""
import argparse
import json
from pathlib import Path
import sqlite3
import sys

from . import __version__
from .parallel import MAX_WORKERS
from .pipeline import run
from .quality import MODES


def _document_options(cmd: argparse.ArgumentParser) -> None:
    cmd.add_argument("--mode", choices=MODES, default="combined",
                     help="Use english for sentence-level review of English prose")
    cmd.add_argument("--audit-english", action="store_true",
                     help="Locate English sentence warnings in retained prose without removing text")
    cmd.add_argument("--review-repeats", action="store_true",
                     help="Review repeated sentences and unresolved variations within prose paragraphs")
    cmd.add_argument("--review-noise", action="store_true",
                     help="Isolate suspected page labels, timecodes, menus and damaged prose")
    cmd.add_argument("--wrapped-prose", action="store_true",
                     help="Treat text lines as soft wraps and preserve Markdown prefixes literally")
    cmd.add_argument("--preserve-math", action="store_true",
                     help="Keep simple HTML math notation and review uncertain expressions")
    cmd.add_argument("--review-math-images", action="store_true",
                     help="Review text with image-only formulas. Enables --preserve-math.")
    cmd.add_argument("--review-math-sentences", action="store_true",
                     help="Review sentences with missing formulas where possible. Enables --preserve-math.")
    cmd.add_argument("--article-body", action="store_true",
                     help="Use HTML article structure to review captions, credits and previews")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="klaryon", description="Filter local web text with auditable, offline rules."
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    markdown = sub.add_parser("markdown", help="Write one local HTML page as clean Markdown")
    markdown.add_argument("input", type=Path, help="UTF-8 HTML, optionally gzipped")
    markdown.add_argument("--out", type=Path, help="New file (default: standard output)")
    markdown.add_argument("--general", action="store_true", help="Use general web selection for documents")
    markdown.add_argument("--body-only", action="store_true", help="Leave reviewed article titles out")
    cmd = sub.add_parser("filter", help="Process a file into a new directory")
    cmd.add_argument("input", type=Path,
                     help="UTF-8 HTML, text, Markdown, JATS XML, SRT, WebVTT, JSONL, NDJSON, CSV or TSV, "
                          "optionally gzipped")
    cmd.add_argument("--out", type=Path, required=True, help="New output directory")
    _document_options(cmd)
    cmd.add_argument("--workers", type=int, default=1,
                     help=f"Local processes for document filtering (1 to {MAX_WORKERS}, default: 1)")
    cmd.add_argument("--dedup", choices=["none", "exact", "near"], default="exact",
                     help="Document matching after filtering (default: exact)")
    cmd.add_argument("--audit-near", action="store_true",
                     help="Record similar document pairs without changing the deduplication policy")
    cmd.add_argument("--review-boilerplate", action="store_true",
                     help="Use two passes to review recurring prompts within each source group")
    cmd.add_argument("--audit-coherence", action="store_true",
                     help="Record sentence order signals for intact English paragraphs without changing output")
    cmd.add_argument("--audit-density", action="store_true",
                     help="Measure repetition, vocabulary diversity and compression in retained prose")
    cmd.add_argument("--audit-information", action="store_true",
                     help="Locate repeated wording, changed details and added clauses in written prose")
    cmd.add_argument("--audit-corpus", action="store_true",
                     help="Compare vocabulary, five-word phrases and whole sentences across written documents")
    preview = sub.add_parser("preview", help="Explain a single local document in an offline page")
    preview.add_argument("input", type=Path, help="Local input file as accepted by filter")
    preview.add_argument("--out", type=Path, required=True, help="New HTML file")
    preview.add_argument("--record", type=int, default=1, help="One-based input position (default: 1)")
    preview.add_argument("--hide-text", action="store_true", help="Omit all document text from the page")
    _document_options(preview)
    sample = sub.add_parser("sample", help="Build a blind local questionnaire from masked source passages")
    sample.add_argument("input", type=Path, help="Local input file as accepted by filter")
    sample.add_argument("--out", type=Path, required=True, help="New private HTML file")
    sample.add_argument("--size", type=int, default=75, help="Random blocks per input topic (1 to 500)")
    sample.add_argument("--disagreements", type=int, default=0,
                        help="Extra blocks where policies disagree (at most 500 blocks in total)")
    sample.add_argument("--seed", type=int, default=0, help="Repeatable draw seed from 0 to 4294967295")
    score = sub.add_parser("score-sample", help="Compare local filtering decisions with blind answers")
    score.add_argument("input", type=Path, help="The same source used to build the sample")
    score.add_argument("files", type=Path, nargs="+", help="Saved sample answers in JSON format")
    for command in (sample, score):
        command.add_argument("--topic", type=Path, action="append", default=[], metavar="FILE",
                             help="Another topic file. Repeat in the same order when scoring.")
    score.add_argument("--paired", action="store_true",
                       help="Compare each pair of settings on the same resolved passages")
    score.add_argument("--examples", type=int, default=0,
                       help="Show up to this many numeric locations per follow-up category (0 to 100)")
    budget = sub.add_parser("compare-budget", help="Measure reference matches in equal-sized samples")
    budget.add_argument("input", type=Path, help="Local JSONL with id, reference and outputs, optionally gzipped")
    budget.add_argument("--topic", type=Path, action="append", default=[], metavar="FILE",
                        help="Another input group for a pooled and equal-weight comparison")
    budget.add_argument("--unit", choices=("tokens", "words"), default="tokens",
                        help="Use integer token IDs or split text at whitespace")
    budget.add_argument("--block-size", type=int, default=256, help="Units per complete block (4 to 32768)")
    budget.add_argument("--rounds", type=int, default=100, help="Number of draws (1 to 200)")
    budget.add_argument("--seed", type=int, default=4831, help="Draw seed from 0 to 4294967295")
    budget.add_argument("--examples", type=int, default=0, help="Include the first 0 to 100 rows by number")
    verify = sub.add_parser("verify", help="Check a completed run and optionally replay it")
    verify.add_argument("directory", type=Path, help="Existing run directory")
    verify.add_argument("--source", type=Path, help="Replay the saved policy on this input file")
    overlap = sub.add_parser("overlap", help="Check two filtered splits for shared text")
    overlap.add_argument("left", type=Path, help="First verified run directory")
    overlap.add_argument("right", type=Path, help="Second verified run directory")
    overlap.add_argument("--examples", type=int, default=0,
                         help="Show up to this many row locations per match type (0 to 100)")
    overlap.add_argument("--passage-words", type=int,
                         help="Also compare spans of this many words within a line (8 to 64)")
    overlap.add_argument("--passage-mode", choices=("exact", "folded", "turkish"), default="exact",
                         help="Match passages exactly or ignore word case and outer punctuation, "
                              "optionally using Turkish casing")
    overlap.add_argument("--source-groups", nargs=2, type=Path, metavar=("LEFT_INPUT", "RIGHT_INPUT"),
                         help="Also compare source keys from every verified original record")
    overlap.add_argument("--originals", nargs=2, type=Path, metavar=("LEFT_INPUT", "RIGHT_INPUT"),
                         help="Also compare nonblank content before filtering or deduplication")
    overlap.add_argument("--match-ids", action="store_true",
                         help="With --originals, also check exact document IDs across inputs")
    overlap.add_argument("--fail-on-match", action="store_true",
                         help="Return exit status 3 for any requested overlap")
    report = sub.add_parser("report", help="Check output alignment and build a text-free run overview")
    report.add_argument("directory", type=Path, help="Existing run with stored checksums")
    report.add_argument("--out", required=True, type=Path, help="New HTML file outside the run")
    report.add_argument("--decisions", type=Path, nargs="+", default=[],
                        help="Include progress from saved review decisions")
    review = sub.add_parser("review", help="Build a private, offline review page")
    review.add_argument("directory", type=Path, help="Existing run with stored checksums")
    review.add_argument("--out", type=Path, required=True, help="New HTML file outside the run")
    review.add_argument("--limit", type=int, default=100, help="Rows to include (1 to 500)")
    review.add_argument("--start", type=int, default=1, help="First review row to consider, from 1")
    review.add_argument("--reason", help="Include only rows with this exact rule name")
    review.add_argument("--hide-text", action="store_true",
                        help="Omit all text excerpts, including from the HTML source")
    decisions = sub.add_parser("decisions", help="Summarize a review queue and saved choices")
    decisions.add_argument("directory", type=Path, help="Existing run with stored checksums")
    decisions.add_argument("files", type=Path, nargs="*", help="JSON files saved from review pages")
    decisions.add_argument("--examples", type=int, default=0,
                           help="Show row locations per follow-up category (0 to 100)")
    decisions.add_argument("--fail-on-reconsider", action="store_true",
                           help="Return exit status 3 if any passage was marked Reconsider")
    sub.add_parser("about", help="Show the Klaryon mark, version and source fingerprint")
    args = parser.parse_args(argv)
    try:
        if args.command == "about":
            from .signature import about
            sys.stdout.write(about())
            return 0
        if args.command == "markdown":
            from .markdown import convert_file
            convert_file(args.input, args.out, article_body=not args.general, include_title=not args.body_only)
            return 0
        if args.command == "sample":
            from .samples import build_sample
            summary = build_sample(args.input, args.out, size=args.size,
                                   disagreements=args.disagreements, seed=args.seed, topics=args.topic)
        elif args.command == "score-sample":
            from .samples import score_sample
            summary = score_sample(args.input, args.files, examples=args.examples,
                                   topics=args.topic, paired=args.paired)
        elif args.command == "compare-budget":
            from .budget import compare_budget
            summary = compare_budget(args.input, unit=args.unit, block_size=args.block_size,
                                     rounds=args.rounds, seed=args.seed, examples=args.examples, topics=args.topic)
        elif args.command == "verify":
            from .verify import verify_run
            summary = verify_run(args.directory, source=args.source)
        elif args.command == "overlap":
            from .overlap import compare_runs
            summary = compare_runs(args.left, args.right, examples=args.examples,
                                   passage_words=args.passage_words, passage_mode=args.passage_mode,
                                   source_groups=tuple(args.source_groups) if args.source_groups else None,
                                   originals=tuple(args.originals) if args.originals else None,
                                   match_ids=args.match_ids)
        elif args.command == "report":
            from .report import build_report
            summary = build_report(args.directory, args.out, decisions=args.decisions)
        elif args.command == "review":
            from .review import build_review
            summary = build_review(args.directory, args.out, limit=args.limit,
                                   start=args.start, reason=args.reason, hide_text=args.hide_text)
        elif args.command == "decisions":
            from .decisions import summarize_decisions
            summary = summarize_decisions(args.directory, args.files, examples=args.examples)
        else:
            options = dict(mode=args.mode, review_repeats=args.review_repeats,
                           review_noise=args.review_noise, wrapped_prose=args.wrapped_prose,
                           article_body=args.article_body, audit_english=args.audit_english,
                           preserve_math=args.preserve_math, review_math_images=args.review_math_images,
                           review_math_sentences=args.review_math_sentences)
            if args.command == "preview":
                from .preview import build_preview
                summary = build_preview(args.input, args.out, record=args.record,
                                        hide_text=args.hide_text, **options)
            else:
                summary = run(args.input, args.out, workers=args.workers, dedup=args.dedup,
                              audit_coherence=args.audit_coherence, audit_density=args.audit_density,
                              audit_corpus=args.audit_corpus, review_boilerplate=args.review_boilerplate,
                              audit_near=args.audit_near, audit_information=args.audit_information, **options)
    except (OSError, ValueError, sqlite3.Error) as exc:
        print(f"klaryon: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(summary, indent=2))
    if args.command == "overlap" and args.fail_on_match and summary["overlap"]:
        return 3
    if args.command == "decisions" and args.fail_on_reconsider and summary["totals"]["reconsider"]:
        return 3
    return 0
