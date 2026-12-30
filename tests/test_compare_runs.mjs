import { compareRuns } from "../experiments/compare_runs.mjs";

async function* stream(rows) {
  yield* rows;
}

function run(texts) {
  const audit = texts.map((text, i) => ({ id: "secret-" + i, written: text !== null }));
  const clean = texts.flatMap((text, i) => text === null ? [] : [{ id: audit[i].id, text }]);
  return { audit: stream(audit), clean: stream(clean) };
}

function queued(texts, reviews) {
  const input = run(texts);
  const audit = [], review = [];
  for (const [i, text] of texts.entries()) {
    const id = "secret-" + i;
    const blocks = (reviews[i] ?? []).map((part, index) => {
      const reason = ["check"];
      review.push({ id, index, text: part, reason });
      return { index, action: "review", reason };
    });
    audit.push({ id, written: text !== null, blocks });
  }
  return { ...input, audit: stream(audit), review: stream(review) };
}

// Independently try every legal placement of short review entries.
function canRestore(source, retained, entries, i = 0, j = 0, k = 0) {
  if (i === source.length) return j === retained.length && k === entries.length;
  if (source[i] === retained[j] && canRestore(source, retained, entries, i + 1, j + 1, k)) return true;
  const part = entries[k];
  return Boolean(part && part.every((word, n) => source[i + n] === word) &&
    canRestore(source, retained, entries, i + part.length, j, k + 1));
}

async function checkPlacements(compare) {
  let state = 41585, valid = 0;
  function random(n) {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return Math.floor(state / 2 ** 32 * n);
  }
  const names = ["A", "A", "B", "B", "C", "10", "İ", "\u{1f5c2}"];
  for (let trial = 0; trial < 5000; trial++) {
    const source = Array.from({ length: 4 + random(20) }, () => names[random(names.length)]);
    const retained = [], entries = [];
    for (let i = 0; i < source.length;) {
      if (random(3)) {
        retained.push(source[i++]);
      } else {
        const n = random(3) + 1;
        entries.push(source.slice(i, i + n));
        i += n;
      }
    }
    if (!entries.length) entries.push([retained.pop()]);
    if (trial % 4 === 1) entries.reverse();
    if (trial % 4 === 2) entries[random(entries.length)][0] = "extra";
    if (trial % 4 === 3 && retained.length) retained[random(retained.length)] = "changed";
    const expected = canRestore(source, retained, entries);
    const actual = await compare(queued([source.join(" ")], []),
      queued([retained.join(" ") || null], [entries.map(e => e.join(" "))]), { traceReview: true });
    if (actual.review_trace.explained !== Number(expected)) return false;
    valid += Number(expected);
  }
  return valid === 1495;
}

async function exercise(compare) {
  let checks = 0;
  function check(condition, label) {
    if (!condition) throw new Error("Failed: " + label);
    checks++;
  }
  async function mustReject(left, right, label, options) {
    let failed = false;
    try {
      await compare(left, right, options);
    } catch {
      failed = true;
    }
    check(failed, label);
  }

  const original = [
    "Café  test", "Rain fell.", "Keep 5.2% as written.", "They didn’t come.",
    "Page 1 of 7", "Secret passage", null, "A date in 2019.", "No charge.", null,
  ];
  const revised = [
    "Cafe\u0301 test", "Rain fell.", "Keep 5.3% as written.", "They came.",
    null, null, "A new chapter.", "A date in 2019, unchanged.", "No charge again.", null,
  ];
  const report = await compare(run(original), run(revised));
  check(report.documents === 10 && report.unchanged === 2, "aligned documents");
  check(report.whitespace_or_nfc_only === 1, "normalization");
  check(report.disappeared === 2 && report.appeared === 1 && report.modified === 4, "transitions");
  check(report.number_loss === 2 && report.negation_loss === 1, "risks");
  check(report.flagged === 4, "non-overlapping count");
  check(report.sample.map(x => x.row).join() === "3,4,5,6", "one-based references");
  check(!/secret|charge|2019|5\.2/i.test(JSON.stringify(report)), "no input text");

  const repeated = await compare(run(["No. No. 42 42"]), run(["No. 42"]));
  check(repeated.modified === 1 && !repeated.flagged, "distinct markers only");
  check(!("context" in repeated), "default schema unchanged");
  const pairs = [
    ["No. No. 42 42", "No. 42"],
    ["Output measured 5 mW.", "Output measured 5 MW."],
    ["Do not open. Close.", "Open. Do not close."],
    ["East 12 kg. West 23 kg.", "East 23 kg. West 12 kg."],
    ["The sample was -7°C.", "The sample was -7°F."],
    ["They didn’t come.", "They didn't leave."],
    ["Dose 5 mg. Dose 5 mg. Dose 5 g.", "Dose 5 mg. Dose 5 g. Dose 5 g."],
    ["No advance. Paid 18.50 euros twice.", "An advance. Paid 18.50 dollars twice."],
  ];
  const inputs = () => [run(pairs.map(x => x[0])), run(pairs.map(x => x[1]))];
  const regular = await compare(...inputs());
  check(regular.flagged === 1 && regular.negation_loss === 1, "ordinary comparison");
  const detailed = await compare(...inputs(), { context: true });
  check(detailed.flagged === 8 && detailed.context.additional_flagged === 7, "new warnings");
  check(detailed.context.negation_count_loss === 1 && detailed.context.number_count_loss === 1,
    "fewer occurrences");
  check(detailed.context.number_context_change === 5, "context and unit changes");
  check(detailed.context.negation_context_change === 2, "negation changes");
  check(detailed.sample[0].details.length === 2 && !detailed.sample[0].number,
    "retained markers with lower counts");
  check(detailed.sample[6].details.includes("number_context_change"), "context multiplicity");
  check(detailed.sample[7].negation && detailed.sample[7].details.includes("number_context_change"),
    "overlap counted once");
  check(!/secret|18\.50|euros|dollars|dose|east|come|open|MW/i.test(JSON.stringify(detailed)),
    "no context, marker values or IDs published");
  const safe = await compare(run([
    "Only 42kg.", "No reply. The bell rang.", "They didn't leave.", "Mass 12.5 kg.",
    "A mass of 5 kg.", "Café  100 ml.", "No.", "No charge. 10 euros.",
  ]), run([
    "Only 42 kg.", "No reply. A bell rang.", "They didn’t leave.", "Mass 12.5 kg. More data.",
    "A mass of 5 kg. A mass of 5 g.", "Cafe\u0301 100 ml.", "NO.", "10 euros. No charge.",
  ]), { context: true });
  check(!safe.flagged && safe.whitespace_or_nfc_only === 1, "unchanged neighborhoods");
  const bounded = await compare(run(Array(70).fill("One 5 mm strip.")),
    run(Array(70).fill("One 5 cm strip.")), { context: true });
  check(bounded.flagged === 70 && bounded.sample.length === 20 &&
    bounded.context.additional_flagged === 70, "bounded context report");
  const edges = await compare(run([null, "No 42.", "No 42.", "10%", "5 kg."]),
    run(["No 42.", null, "Yes 11.", "11%", "5 lb."]), { context: true });
  check(edges.appeared === 1 && edges.disappeared === 1 && edges.number_loss === 3 &&
    edges.flagged === 4 && edges.context.additional_flagged === 1, "stream edges");
  const sign = await compare(run(["A mass difference of -3 kg."]), run(["A mass difference of 3 kg."]));
  check(sign.number_loss === 1, "signed quantities");
  const many = await compare(run(Array(70).fill("Text")), run(Array(70).fill(null)));
  check(many.disappeared === 70 && many.sample.length === 20, "bounded report");

  await mustReject(run([]), run([]), "empty");
  await mustReject(run(["A"]), run(["A", "B"]), "extra audit");
  await mustReject(run(["A"]), { audit: stream([{ id: "x", written: false }]),
    clean: stream([]) }, "different IDs");
  await mustReject(run(["A"]), { audit: run(["A"]).audit, clean: stream([]) }, "missing text");
  await mustReject(run(["A"]), { audit: run([null]).audit, clean: run(["A"]).clean }, "extra text");
  await mustReject(run(["A"]), { audit: stream([{ id: "secret-0" }]),
    clean: stream([]) }, "invalid flags");

  const trace = { traceReview: true };
  const traced = await compare(
    queued(["Keep. Lost 8. Left.", "Only 17.", "A. B. A. C.", "Upper.", "Old evidence.",
      "Only 1 mm.", "A. B. C.", "A. B.", "A.", "Keep.", null, "No. No."],
      [[], [], [], [], ["Old evidence."], [], [], [], [], ["Keep."], [], ["No."]]),
    queued(["Keep. Left.", null, "A. B. C.", "Up", null, "Only 1 cm.", "B.", null, "New. A.",
      "Keep.", "Added.", "No."],
      [["Lost 8."], ["Only 17."], ["A."], ["per."], ["Old evidence."], [], ["A.", "C."],
        ["B.", "A."], [], [], [], ["No.", "No."]]), trace);
  const tally = traced.review_trace;
  check(tally.checked === 10 && tally.explained === 5 && tally.explained_entries === 6,
    "whole entries, duplicate counts, both ends and multiple removals");
  check(tally.additions_only === 1 && tally.unresolved === 4 &&
    tally.unresolved_rows.join() === "4,5,6,8", "word boundaries, changed units, prior and reordered reviews");
  check(traced.sample.map(s => s.review).join() === "explained,explained,unresolved,unresolved",
    "warnings retain their review status");
  check(!/secret|evidence|keep|lost|left/i.test(JSON.stringify(traced)), "trace omits private strings");
  const middle = await compare(
    queued(["A. Left. A. Right. A.", "A. Left. A. B. Right. B.", "A. B. C. A."], []),
    queued(["A. Left. Right. A.", "A. Left. Right. B.", "C. A."], [["A."], ["A.", "B."], ["B.", "A."]]),
    trace);
  check(middle.review_trace.explained === 2 && middle.review_trace.unresolved_rows.join() === "3",
    "resolve interior copies without accepting an out-of-order queue");
  const unresolved = await compare(queued(Array(41).fill("First."), []),
    queued(Array(41).fill("Second."), []), trace);
  check(unresolved.review_trace.unresolved === 41 && unresolved.review_trace.unresolved_rows.length === 20,
    "bounded unresolved samples");
  const good = () => queued(["Hello."], [["Review."]]);
  await mustReject(good(), { ...good(), review: stream([]) }, "missing review", trace);
  await mustReject(good(), { ...good(), review: stream([{ id: "x", index: 0, text: "Review.",
    reason: ["check"] }]) }, "unknown review ID", trace);
  await mustReject(good(), { ...good(), review: stream([{ id: "secret-0", index: 0, text: "Review.",
    reason: ["other"] }]) }, "review reasons disagree", trace);
  await mustReject(good(), { ...queued(["Hello."], []), review: good().review }, "extra review", trace);
  check(await checkPlacements(compare), "5,000 independent checks of review placement");
  return checks;
}

console.log((await exercise(compareRuns)) + " comparison checks passed");
