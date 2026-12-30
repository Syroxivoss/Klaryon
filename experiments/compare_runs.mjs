// Compare aligned Klaryon runs one document at a time. The report contains
// positions in the audit streams, never document IDs, passages or token values.

function requireRow(valid, message) {
  if (!valid) throw new Error(message);
}

async function reviewedText(review, row) {
  // Audit order supplies the exact number of entries, even for an empty
  // queue or when a document was later excluded by document matching.
  const entries = [];
  const error = "Review and audit records disagree";
  requireRow(Array.isArray(row.blocks), error);
  for (const [index, block] of row.blocks.entries()) {
    requireRow(block?.index === index && ["keep", "review", "partial", "drop"].includes(block.action),
      error);
    const spans = block.review_spans ?? [];
    requireRow(Array.isArray(spans) && spans.every(s => s && typeof s === "object") &&
      (block.action !== "partial" || spans.length) && (block.action !== "keep" || !spans.length), error);
    if (!spans.length && block.action !== "review") continue;
    let previousEnd = 0;
    for (const span of spans.length ? spans : [null]) {
      const { value, done } = await review.next();
      const rules = span ? span.rules : block.reason;
      requireRow(!done && value?.id === row.id && value.index === index &&
        typeof value.text === "string" && value.text.trim() &&
        Array.isArray(rules) && rules.length && Array.isArray(value.reason) && rules.length === value.reason.length &&
        rules.every((rule, i) => typeof rule === "string" && value.reason[i] === rule), error);
      for (const field of ["start", "end", "source_start", "source_end"]) {
        requireRow(value[field] === span?.[field], error);
      }
      if (span) {
        requireRow(Number.isSafeInteger(span.start) && span.start >= previousEnd && Number.isSafeInteger(span.end) &&
          span.end - span.start === [...value.text].length, error);
        if (span.source_start !== undefined || span.source_end !== undefined) {
          requireRow(Number.isSafeInteger(span.source_start) && span.source_start >= 0 &&
            Number.isSafeInteger(span.source_end) && span.source_start < span.source_end &&
            span.source_end <= span.start, error);
        }
        previousEnd = span.end;
      }
      entries.push(content(value.text));
    }
  }
  return entries;
}

async function* documents(run, trace) {
  const clean = run.clean[Symbol.asyncIterator]();
  const review = trace ? run.review[Symbol.asyncIterator]() : null;
  try {
    for await (const row of run.audit) {
      requireRow(row && typeof row.id === "string" && row.id.trim() &&
        typeof row.written === "boolean", "Invalid audit record");
      let text = "";
      if (row.written) {
        const next = await clean.next();
        requireRow(!next.done && next.value?.id === row.id &&
          typeof next.value.text === "string" && next.value.text.trim(),
          "Clean and audit records disagree");
        text = next.value.text;
      }
      const entries = review ? await reviewedText(review, row) : null;
      yield { id: row.id, text, written: row.written, entries };
    }
    requireRow((await clean.next()).done, "Unexpected extra clean records");
    if (review) requireRow((await review.next()).done, "Unexpected extra review records");
  } finally {
    await Promise.all([clean.return?.(), review?.return?.()]);
  }
}

const numbers = /[+\-−]?\p{N}+(?:[.,:/]\p{N}+)*%?/gu;
const negatives = /\b(?:no|not|never|none|neither|nor|without|cannot|unless|except|[a-z]+n't)\b/gi;

function disappeared(before, after, pattern) {
  const remaining = new Set(after.match(pattern) ?? []);
  return (before.match(pattern) ?? []).some(value => !remaining.has(value));
}

function content(text) {
  return text.normalize("NFC").replace(/\s+/gu, " ").trim();
}

function newEntries(previous, current) {
  // A passage that was already in review cannot explain a new deletion.
  const counts = new Map();
  for (const text of previous) counts.set(text, (counts.get(text) ?? 0) + 1);
  return current.filter(text => {
    const n = counts.get(text);
    if (!n) return true;
    counts.set(text, n - 1);
    return false;
  });
}

function replay(before, after, entries, backward) {
  // Require complete entries on word boundaries, in order and without overlap.
  // Try both ends because sentence review often moves a later repeated copy.
  const padded = " " + before + " ";
  const kept = [];
  let cursor = backward ? padded.length - 1 : 0;
  for (let n = 0; n < entries.length; n++) {
    const entry = entries[backward ? entries.length - 1 - n : n];
    const needle = " " + entry + " ";
    const offset = backward ? padded.lastIndexOf(needle, cursor - entry.length - 1)
      : padded.indexOf(needle, cursor);
    if (offset < 0) return false;
    const end = offset + entry.length + 1;
    if (backward && end > cursor) return false;
    kept.push(backward ? padded.slice(end, cursor) : padded.slice(cursor, offset));
    cursor = backward ? offset : end;
  }
  kept.push(backward ? padded.slice(0, cursor) : padded.slice(cursor));
  if (backward) kept.reverse();
  return kept.join("").trim() === after;
}

function replayAmbiguous(before, after, entries) {
  // A middle copy may be the only valid removal. Each state says how many
  // review entries can precede the next retained word. The two prefixes
  // determine a unique position in the original, so no backtracking is needed.
  const budget = 2_000_000;
  if (!after || (after.length + 1) * (entries.length + 1) > budget) return false;
  const source = before + " ";
  const removed = [0];
  for (const entry of entries) removed.push(removed.at(-1) + entry.length + 1);
  if (removed.at(-1) + after.length !== before.length) return false;
  const words = after.split(" ");
  // Bound both the number of transitions and the characters compared.
  if ((words.length + 1) * removed.at(-1) > budget) return false;
  const possible = new Uint8Array(removed.length);
  possible[0] = 1;
  let kept = 0;
  for (let w = 0; w <= words.length; w++) {
    const word = w < words.length ? words[w] + " " : "";
    for (let k = 0; k < possible.length; k++) {
      if (!possible[k]) continue;
      const offset = kept + removed[k];
      if (k < entries.length && source.startsWith(entries[k] + " ", offset)) {
        possible[k + 1] = 1;
      }
      possible[k] = Number(source.startsWith(word, offset));
    }
    kept += word.length;
  }
  return Boolean(possible[entries.length]);
}

function traceChange(before, after, previous, current, stats, row) {
  stats.checked++;
  if (after.length > before.length) {
    const words = before.split(" ");
    let next = 0;
    for (const word of after.split(" ")) {
      if (word === words[next]) next++;
    }
    if (next === words.length) {
      stats.additions_only++;
      return "additions_only";
    }
  } else if (after.length < before.length) {
    const entries = newEntries(previous, current);
    if (entries.length && (replay(before, after, entries, false) ||
        replay(before, after, entries, true) || replayAmbiguous(before, after, entries))) {
      stats.explained++;
      stats.explained_entries += entries.length;
      return "explained";
    }
  }
  stats.unresolved++;
  if (stats.unresolved_rows.length < 20) stats.unresolved_rows.push(row);
  return "unresolved";
}

function polarity(text) {
  return text.toLowerCase().replaceAll("’", "'");
}

// Keep signs and decimal separators attached to numbers. Splitting digits
// from letters makes "5kg" and "5 kg" comparable while preserving unit case.
const parts = new RegExp(numbers.source +
  "|[\\p{L}\\p{M}_]+(?:['’][\\p{L}\\p{M}_]+)*|[^\\s]", "gu");
const isNumber = new RegExp("^(?:" + numbers.source + ")$", "u");
const isNegative = new RegExp("^(?:" + negatives.source + ")$", "i");

function neighborhoods(text) {
  const markers = new Map();
  const window = [null, null];
  function advance(token) {
    window.push(token);
    if (window.length < 5) return;
    const center = window[2];
    if (center !== null && (isNumber.test(center) || isNegative.test(center))) {
      const name = polarity(center);
      let entry = markers.get(name);
      if (!entry) {
        entry = { count: 0, contexts: new Map() };
        markers.set(name, entry);
      }
      const key = JSON.stringify([window[0], window[1], window[3], window[4]]);
      entry.count++;
      entry.contexts.set(key, (entry.contexts.get(key) ?? 0) + 1);
    }
    window.shift();
  }
  for (const [token] of text.matchAll(parts)) {
    if (/^[.!?。！？]$/u.test(token)) {
      advance(null);
      advance(null);
      window.splice(0, window.length, null, null);
    } else {
      advance(token.replaceAll("’", "'"));
    }
  }
  advance(null);
  advance(null);
  return markers;
}

function contextChanges(before, after) {
  const changes = new Set();
  const remaining = neighborhoods(after);
  for (const [value, original] of neighborhoods(before)) {
    const current = remaining.get(value);
    if (!current) continue; // Complete loss is covered by the default comparison.
    const kind = isNumber.test(value) ? "number" : "negation";
    if (current.count < original.count) {
      changes.add(kind + "_count_loss");
      continue;
    }
    for (const [key, count] of original.contexts) {
      if ((current.contexts.get(key) ?? 0) < count) {
        changes.add(kind + "_context_change");
        break;
      }
    }
  }
  return [...changes];
}

async function compareRuns(control, candidate, { context = false, traceReview = false } = {}) {
  const left = documents(control, traceReview);
  const right = documents(candidate, traceReview);
  const result = {
    documents: 0, unchanged: 0, whitespace_or_nfc_only: 0,
    disappeared: 0, appeared: 0, modified: 0,
    number_loss: 0, negation_loss: 0, flagged: 0, sample: [],
  };
  if (context) {
    result.context = { number_count_loss: 0, negation_count_loss: 0,
      number_context_change: 0, negation_context_change: 0, additional_flagged: 0 };
  }
  if (traceReview) {
    result.review_trace = { checked: 0, explained: 0, explained_entries: 0,
      additions_only: 0, unresolved: 0, unresolved_rows: [] };
  }
  try {
    for (;;) {
      const [a, b] = await Promise.all([left.next(), right.next()]);
      requireRow(a.done === b.done, "Different audit lengths");
      if (a.done) break;
      const first = a.value, second = b.value;
      requireRow(first.id === second.id, "Different input IDs or order");
      result.documents++;
      if (first.text === second.text) {
        result.unchanged++;
        continue;
      }
      const oldText = content(first.text), newText = content(second.text);
      if (oldText === newText) {
        result.whitespace_or_nfc_only++;
        continue;
      }
      const change = !first.written ? "appeared" : !second.written ? "disappeared" : "modified";
      result[change]++;
      const trace = traceReview && first.written
        ? traceChange(oldText, newText, first.entries, second.entries, result.review_trace, result.documents)
        : null;
      const number = disappeared(oldText, newText, numbers);
      const negation = disappeared(polarity(oldText), polarity(newText), negatives);
      if (number) result.number_loss++;
      if (negation) result.negation_loss++;
      const ordinary = number || negation || change === "disappeared";
      const details = context && change === "modified" ? contextChanges(oldText, newText) : [];
      for (const key of details) result.context[key]++;
      if (details.length && !ordinary) result.context.additional_flagged++;
      if (ordinary || details.length) {
        result.flagged++;
        if (result.sample.length < 20) {
          const sample = { row: result.documents, change, number, negation };
          if (context) sample.details = details;
          if (trace) sample.review = trace;
          result.sample.push(sample);
        }
      }
    }
  } finally {
    await Promise.all([left.return(), right.return()]);
  }
  requireRow(result.documents > 0, "Empty audit streams");
  return result;
}

import { createReadStream } from "node:fs";
import { createInterface } from "node:readline";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

async function* readRows(file) {
  // Readline replaces invalid UTF-8 with U+FFFD. Keep a one-to-one byte
  // mapping until each line is complete, then reject malformed input.
  const input = createReadStream(file, { encoding: "latin1" });
  const lines = createInterface({ input, crlfDelay: Infinity });
  const decoder = new TextDecoder("utf-8", { fatal: true, ignoreBOM: true });
  try {
    for await (const line of lines) {
      let row;
      try {
        row = JSON.parse(decoder.decode(Buffer.from(line, "latin1")));
      } catch {
        throw new Error("Invalid JSONL record");
      }
      yield row;
    }
  } finally {
    lines.close();
    input.destroy();
  }
}

function openRun(folder) {
  return {
    audit: readRows(join(folder, "audit.jsonl")),
    clean: readRows(join(folder, "clean.jsonl")),
    review: readRows(join(folder, "review.jsonl")),
  };
}

export { compareRuns };

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  try {
    const args = process.argv.slice(2);
    const options = new Set();
    const usage = "Usage: node experiments/compare_runs.mjs [--context] [--trace-review] CONTROL_FOLDER CANDIDATE_FOLDER";
    while (args[0]?.startsWith("--")) {
      const flag = args.shift();
      requireRow(["--context", "--trace-review"].includes(flag) && !options.has(flag), usage);
      options.add(flag);
    }
    requireRow(args.length === 2 && args.every(arg => !arg.startsWith("--")), usage);
    const report = await compareRuns(openRun(args[0]), openRun(args[1]), {
      context: options.has("--context"), traceReview: options.has("--trace-review"),
    });
    console.log(JSON.stringify(report, null, 2));
  } catch (error) {
    console.error(error.code ? "Cannot read a run file" : error.message);
    process.exitCode = 1;
  }
}
