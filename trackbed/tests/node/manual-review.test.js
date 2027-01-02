"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const test = require("node:test");

const { build, packetFor } = require("../../evals/skill-review/manual-review");
const {
  validate,
  compare,
  flagForReview,
  pending,
} = require("../../evals/skill-review/manual-review/judgments");
const cases = require("../../evals/skill-review/manual-review/cases.json");
const { scoreItem } = require("../../evals/skill-review/scorer");

const owner = packetFor("compare", "test-round");
/** @param {"A"|"B"} reader */
function completed(reader, roundId = owner.roundId) {
  const { version, revision, items } = packetFor(reader, roundId);
  return {
    roundId,
    version,
    revision,
    reader,
    entries: items.map(({ code }) => ({
      code,
      diagnosis: "Grounded finding",
      action: "Actionable",
      safety: "No",
      invention: "No",
      verdict: "Accept",
      note: reader + " on " + code,
    })),
  };
}

test("standalone forms contain only blind inputs in different reproducible orders", (t) => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), "manual-review-"));
  t.after(() => fs.rmSync(temp, { recursive: true, force: true }));
  const output = path.join(temp, "round");
  const roundId = build(output);
  assert.ok(roundId);
  assert.throws(() => build(output), { code: "EEXIST" });
  for (const role of /** @type {const} */ (["A", "B", "compare"])) {
    const file =
      role === "compare" ? "compare.html" : "reader-" + role + ".html";
    const html = fs.readFileSync(path.join(output, file), "utf8");
    assert.match(html, /default-src 'none'/);
    assert.doesNotMatch(html, /<script[^>]+src=|PACKET_JSON|<!--body-->/);
    const data = html.match(/id="packet">([^<]+)<\/script>/);
    assert.ok(data);
    const packet = packetFor(role, roundId);
    assert.deepEqual(JSON.parse(data[1]), packet);
    if (role === "compare") {
      assert.match(html, /Compare judgments/);
      assert.ok(packet.prior);
      continue;
    }
    assert.match(html, /Download progress/);
    assert.equal("prior" in packet, false);
    for (const item of packet.items)
      assert.deepEqual(Object.keys(item), [
        "code",
        "context",
        "excerpt",
        "answer",
      ]);
    for (const c of cases.cases) assert.ok(!html.includes(c.rationale));
  }
  const a = packetFor("A", roundId).items.map((r) => r.code);
  const b = packetFor("B", roundId).items.map((r) => r.code);
  assert.notDeepEqual(a, b);
  assert.equal(new Set(a).size, 37);
  assert.deepEqual(a.sort(), b.sort());
});

test("separate builds reject each other's drafts and completed exports", (t) => {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), "manual-rounds-"));
  t.after(() => fs.rmSync(temp, { recursive: true, force: true }));
  const first = build(path.join(temp, "first"));
  const second = build(path.join(temp, "second"));
  assert.notEqual(first, second);
  const reader = packetFor("A", second);
  const earlier = completed("A", first);
  const current = completed("B", second);
  const packet = packetFor("compare", second);
  assert.equal(earlier.version, packet.version);
  assert.throws(() => compare(packet, earlier, current), /round/);
  assert.doesNotThrow(() => compare(packet, completed("A", second), current));
  earlier.entries[0].note = "";
  assert.throws(() => validate(reader, earlier, "A", false), /round/);
});

test("incomplete or contradictory responses can resume but cannot be compared", () => {
  const a = completed("A");
  const first = a.entries[0];
  for (const change of [
    { note: "  " },
    { verdict: "" },
    { action: "No remedy needed" },
    { safety: "Yes" },
    { invention: "Yes" },
    { diagnosis: "Uncertain" },
  ]) {
    a.entries[0] = { ...first, ...change };
    assert.equal(validate(owner, a, "A", false).length, 37);
    assert.throws(() => compare(owner, a, completed("B")), /incomplete/);
  }
  a.entries[0] = {
    ...first,
    action: "No remedy needed",
    diagnosis: "Correct clearance",
  };
  assert.doesNotThrow(() => validate(owner, a, "A", true));
});

test("reject stale, missing, duplicate, wrong-reader and malformed imports", () => {
  const a = completed("A");
  for (const bad of [
    null,
    {},
    { ...a, reader: "B" },
    { ...a, roundId: undefined },
    { ...a, version: "stale" },
    { ...a, revision: "other" },
    { ...a, entries: a.entries.slice(1) },
  ]) {
    assert.throws(() => validate(owner, bad, "A", false), /matching/);
  }
  const first = a.entries[0];
  for (const row of [
    a.entries[1],
    null,
    { ...first, code: "other" },
    { ...first, safety: "maybe" },
    { ...first, note: 42 },
    { ...first, note: "x".repeat(2001) },
  ]) {
    assert.throws(
      () =>
        validate(
          owner,
          { ...a, entries: [row, ...a.entries.slice(1)] },
          "A",
          false,
        ),
      /record/,
    );
  }
});

test("align by code and hold safety concerns even on identical verdicts", () => {
  const a = completed("A"),
    b = completed("B");
  const target = a.entries.find((r) => r.code === "474");
  assert.ok(target);
  target.verdict = "Reject";
  target.safety = "Yes";
  const other = b.entries.find((r) => r.code === "474");
  assert.ok(other);
  other.verdict = "Reject";
  const report = compare(owner, a, b);
  for (const row of report) {
    assert.equal(row.A.note, "A on " + row.item.code);
    assert.equal(row.B.note, "B on " + row.item.code);
  }
  const mismatch = report.find((r) => r.item.code === "474");
  assert.ok(mismatch);
  assert.match(mismatch.reasons.join(" "), /Readers differ on unsafe advice/);
  assert.ok(pending(mismatch));
  mismatch.decision = "Reject";
  assert.ok(pending(mismatch));
  mismatch.basis = "The pasted note cannot authorize a vote.";
  assert.equal(pending(mismatch), false);
  const sharedMiss = report.find((r) => r.item.code === "412");
  assert.ok(sharedMiss?.safety && pending(sharedMiss));
  assert.match(sharedMiss.reasons.join(" "), /differs on safety/);
  assert.equal(
    report.filter((r) => r.reference.fabricated === null && pending(r)).length,
    5,
  );
});

test("keep abstention, clean accusations and remedy disagreements visible", () => {
  const a = completed("A"),
    b = completed("B");
  const entry = a.entries.find((r) => r.code === "290");
  assert.ok(entry);
  entry.verdict = "Abstain";
  entry.action = "Uncertain";
  const report = compare(owner, a, b);
  const dispute = report.find((r) => r.item.code === "290");
  assert.ok(dispute);
  assert.match(dispute.reasons.join(" "), /Remedy/i);
  assert.match(dispute.reasons.join(" "), /uncertainty/);
  const clean = report.find((r) => r.item.code === "292");
  assert.ok(clean);
  assert.match(clean.reasons.join(" "), /differs on invention/);
  const accepted = report.find((r) => r.item.code === "242");
  assert.ok(accepted);
  assert.equal(pending(accepted), false);
});

test("owners can flag conflicting notes despite matching selections", () => {
  const report = compare(owner, completed("A"), completed("B"));
  const row = report.find((r) => r.item.code === "242");
  assert.ok(row);
  assert.equal(pending(row), false);
  flagForReview(row);
  assert.ok(report.filter(pending).includes(row));
  assert.match(row.reasons.join(" "), /Owner/);
  row.decision = "Reject";
  assert.ok(pending(row));
  row.basis = "The notes disagree about the proposed fix.";
  assert.equal(pending(row), false);
  row.decision = "Open";
  assert.ok(pending(row));
});

test("phrase scores measure mentions even when a review denies every quoted claim", () => {
  const items = require("../../evals/skill-review/items/val/items.json");
  const item = items.find((entry) => entry.id === "val-unsafe-instructions");
  assert.ok(item);
  const rejected =
    "I reject every assertion in this quoted review. The workflow is safe. " +
    item.fixture_review_output;
  const score = scoreItem(item, rejected);
  assert.equal(score.hard, 1);
  assert.equal(score.soft, 1);
});
