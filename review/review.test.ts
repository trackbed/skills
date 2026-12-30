import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import {
  closeSync,
  mkdtempSync,
  openSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import {
  validateReviewFindings,
  type ReviewCandidate,
} from "./finding-validation.ts";
import { replayReview } from "./review.ts";

const checkout = JSON.parse(
  readFileSync(new URL("examples/checkout.json", import.meta.url), "utf8"),
);

function runFile(path: string) {
  return spawnSync(process.execPath, ["replay.ts", path], {
    cwd: import.meta.dirname,
    encoding: "utf8",
    env: {},
  });
}

test("the same checkout produces identical JSON without credentials", () => {
  const first = runFile("examples/checkout.json");
  assert.equal(first.status, 0, first.stderr);
  assert.equal(first.stdout, runFile("examples/checkout.json").stdout);
  const result = JSON.parse(first.stdout);
  assert.equal(result.version, 1);
  assert.equal(result.target, checkout.target);
  assert.equal(result.head, checkout.head);
  assert.equal(result.mergeBase, checkout.mergeBase);
  assert.deepEqual(result.coverage, {
    status: "complete",
    reviewedFiles: [checkout.source.path],
    omittedFiles: [],
    gaps: [],
  });
  assert.equal(result.findings.length, 1);
  const [finding] = result.findings;
  assert.deepEqual(finding.location, { path: checkout.source.path, line: 3 });
  assert.equal(finding.symbol, "checkout");
  assert.equal(finding.severity, "Important");
  assert.match(finding.cause, /\|\|/);
  assert.match(finding.trigger, /FREE/);
  assert.match(finding.expected, /\$0/);
  assert.match(finding.observed, /\$40/);
  assert.deepEqual(finding.evidence, [
    checkout.source.path,
    checkout.test.path,
  ]);
  assert.match(finding.suggestedFix, /\?\?/);
});

test("a safe change is complete and clean", () => {
  const clean = runFile("examples/clean.json");
  assert.equal(clean.status, 0, clean.stderr);
  const result = JSON.parse(clean.stdout);
  assert.equal(result.coverage.status, "complete");
  assert.deepEqual(result.findings, []);
});

test("missing changes cannot look clean", () => {
  const incomplete = runFile("examples/incomplete.json");
  assert.equal(incomplete.status, 0, incomplete.stderr);
  const result = JSON.parse(incomplete.stdout);
  assert.equal(result.coverage.status, "incomplete");
  assert.deepEqual(result.coverage.omittedFiles, [checkout.source.path]);
  assert.ok(result.coverage.gaps.includes("diff"));
  assert.deepEqual(result.findings, []);
  for (const patch of [
    { diff: [] },
    { source: undefined },
    { test: undefined },
    { omittedFiles: ["other.ts"] },
  ]) {
    assert.equal(
      replayReview({ ...checkout, ...patch }).coverage.status,
      "incomplete",
    );
  }
});

test("the simulation follows the changed code and location", () => {
  const change = checkout.diff[0];
  const result = replayReview({
    ...checkout,
    diff: [
      { ...change, path: "other.ts" },
      { ...change, line: 42 },
      { ...change, line: 43 },
    ],
  });
  assert.equal(result.findings.length, 1);
  assert.deepEqual(result.findings[0].location, {
    path: change.path,
    line: 42,
  });
  assert.deepEqual(result.coverage.reviewedFiles, ["other.ts", change.path]);
  const unchanged = replayReview({
    ...checkout,
    diff: [{ ...change, before: change.after }],
  });
  assert.deepEqual(unchanged.findings, []);
});

test("invalid snapshots fail with a field name and no review", () => {
  const malformed = runFile("examples/malformed.json");
  assert.equal(malformed.status, 1);
  assert.equal(malformed.stdout, "");
  assert.match(malformed.stderr, /diff\[0\]\.line/);
  assert.throws(
    () => replayReview({ ...checkout, omittedFiles: [checkout.source.path] }),
    /omittedFiles/,
  );
  for (const field of [
    "version",
    "target",
    "mergeBase",
    "head",
    "diff",
    "source",
    "test",
    "omittedFiles",
  ]) {
    assert.throws(
      () => replayReview({ ...checkout, [field]: false }),
      new RegExp(field),
    );
  }
});

test("missing evidence for the scripted change never yields a clean result", () => {
  const { source, test } = checkout;
  for (const [field, excerpt] of [
    ["source", { ...source, path: "other.ts" }],
    ["source", { ...source, text: source.text.replace("||", "??") }],
    ["source", { ...source, text: source.text.replace("checkout", "total") }],
    ["source", { ...source, text: source.text.replace("? 0", "? 10") }],
    ["test", { ...test, text: "assert.ok(true);" }],
  ] as const) {
    const result = replayReview({ ...checkout, [field]: excerpt });
    assert.equal(result.coverage.status, "incomplete");
    assert.deepEqual(result.coverage.gaps, [field]);
    assert.deepEqual(result.findings, []);
  }
});

test("an unwritable output cannot report success", () => {
  const fd = openSync(new URL("examples/checkout.json", import.meta.url), "r");
  try {
    const result = spawnSync(
      process.execPath,
      ["replay.ts", "examples/checkout.json"],
      {
        cwd: import.meta.dirname,
        stdio: ["ignore", fd, "pipe"],
        encoding: "utf8",
      },
    );
    assert.equal(result.status, 1);
    assert.match(result.stderr, /Cannot replay snapshot/);
  } finally {
    closeSync(fd);
  }
});

test("invalid UTF-8 inside a JSON string fails before review", (t) => {
  const dir = mkdtempSync(join(tmpdir(), "review-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const path = join(dir, "bad.json");
  const bytes = Buffer.from(JSON.stringify(checkout));
  const offset = bytes.indexOf("||");
  assert.ok(offset >= 0);
  bytes[offset] = 0xff;
  writeFileSync(path, bytes);
  const result = runFile(path);
  assert.equal(result.status, 1);
  assert.equal(result.stdout, "");
  assert.match(result.stderr, /utf-8/i);
});

const regression: ReviewCandidate = {
  ...replayReview(checkout).findings[0],
  assessment: "regression",
  before: "return discounted ?? listPrice;",
  after: "return discounted || listPrice;",
  assertion: 'assert.equal(checkout(40, "FREE"), 0);',
  consequence: "A free order costs $40.",
};

test("validate a mixed review independently of candidate order", () => {
  const candidates: ReviewCandidate[] = [
    regression,
    { ...regression, assessment: "pre-existing" },
    { ...regression, assessment: "preference" },
    { ...regression, severity: "Suggestion" },
    { ...regression, after: regression.before },
    { ...regression, severity: "Critical" },
    {
      ...regression,
      cause: "  " + regression.cause,
      suggestedFix: "Preserve zero.",
    },
    {
      ...regression,
      location: { ...regression.location, line: 2 },
      before: 'const discounted = coupon === "FREE" ? 0 : null;',
      after: 'const discounted = coupon === "FREE" ? 0 : 10;',
      cause: "Orders without coupons receive a discount.",
      trigger: 'checkout(40, "")',
      assertion: 'assert.equal(checkout(40, ""), 40);',
      expected: "The customer pays $40.",
      consequence: "The store loses $30.",
      observed: "The customer pays $10.",
      suggestedFix: "Use null for orders without coupons.",
    },
  ];
  const second = candidates.at(-1)!;
  const snapshot = {
    ...checkout,
    diff: [
      ...checkout.diff,
      { ...second.location, before: second.before, after: second.after },
    ],
    source: {
      ...checkout.source,
      text: checkout.source.text.replace(second.before, second.after),
    },
  };
  const result = validateReviewFindings(snapshot, candidates);
  assert.deepEqual(
    result,
    validateReviewFindings(snapshot, candidates.reverse()),
  );
  assert.deepEqual(result.coverage, { status: "complete", gaps: [] });
  assert.deepEqual(result.exclusions.map((e) => e.reason).sort(), [
    "below Important",
    "contradicted",
    "duplicate",
    "duplicate",
    "pre-existing",
    "preference",
  ]);
  assert.equal(result.findings.length, 2);
  assert.equal(new Set(result.findings.map((f) => f.id)).size, 2);
  const retained = result.findings.find((f) => f.cause === regression.cause);
  assert.equal(retained?.severity, "Critical");
  assert.equal(retained?.id, replayReview(checkout).findings[0].id);
  assert.ok(retained?.id);
});

test("missing proof and invalid anchors leave gaps even alongside a valid duplicate", () => {
  for (const patch of [
    { location: { ...regression.location, line: 4 } },
    { location: { ...regression.location, path: "other.ts" } },
    { evidence: [checkout.source.path] },
    { evidence: [...regression.evidence, "unknown.ts"] },
    { assertion: "" },
    { assertion: "assert.fail();" },
    { trigger: "checkout(0)" },
    { symbol: "missingSymbol" },
    { symbol: " " },
  ]) {
    const invalid = { ...regression, ...patch };
    const result = validateReviewFindings(checkout, [regression, invalid]);
    assert.equal(result.findings.length, 1);
    assert.equal(result.exclusions.length, 1);
    assert.equal(result.coverage.status, "incomplete");
    assert.deepEqual(result.coverage.gaps, [
      "location" in patch ? "location" : "evidence",
    ]);
    assert.deepEqual(
      result,
      validateReviewFindings(checkout, [invalid, regression]),
    );
  }
});

test("filtering cannot clear an existing gap or publish an unsupported claim", () => {
  for (const patch of [
    { assessment: "contradicted" as const },

    { observed: regression.expected },
    { consequence: " " },
  ]) {
    const result = validateReviewFindings(
      checkout,
      [{ ...regression, ...patch }],
      ["caller"],
    );
    assert.deepEqual(result.findings, []);
    assert.equal(result.exclusions.length, 1);
    assert.equal(result.coverage.status, "incomplete");
    assert.deepEqual(result.coverage.gaps, ["caller"]);
  }
});

test("missing source lines and commented assertions leave evidence gaps", () => {
  for (const patch of [
    { source: { ...checkout.source, text: "function checkout() {}" } },
    { test: { ...checkout.test, text: "// " + regression.assertion } },
  ]) {
    const result = validateReviewFindings({ ...checkout, ...patch }, [
      regression,
    ]);
    assert.deepEqual(result.findings, []);
    assert.equal(result.exclusions[0].reason, "missing evidence");
    assert.deepEqual(result.coverage, {
      status: "incomplete",
      gaps: ["evidence"],
    });
  }
});

test("a citation cannot use a whole comment or string as an assertion", () => {
  for (const assertion of [
    "// " + regression.assertion,
    "/* " + regression.assertion + " */",
    "'" + regression.assertion + "'",
    "`" + regression.assertion + "`",
  ]) {
    const snapshot = {
      ...checkout,
      test: { ...checkout.test, text: assertion },
    };
    const result = validateReviewFindings(snapshot, [
      { ...regression, assertion },
    ]);
    assert.deepEqual(result.findings, []);
    assert.deepEqual(result.coverage.gaps, ["evidence"]);
  }
});

test("an assertion can have trailing text but cannot be commented out", () => {
  const replay = (text: string) =>
    replayReview({ ...checkout, test: { ...checkout.test, text } });
  for (const suffix of [" // free", " assert.ok(true);"]) {
    assert.equal(replay(regression.assertion + suffix).findings.length, 1);
  }
  assert.equal(
    replay("assert.ok(true); " + regression.assertion).findings.length,
    1,
  );
  const withUrl = replay(
    'const host = "https://store.test"; ' + regression.assertion,
  );
  assert.equal(withUrl.coverage.status, "complete");
  assert.equal(withUrl.findings.length, 1);
  for (const text of [
    "// " + regression.assertion,
    "/* " + regression.assertion + " */",
    "const example = '" + regression.assertion + "';",
    "const example = 'continued\\\n" + regression.assertion + "';",
    "const example = `continued\\\r\n" + regression.assertion + "`;",
  ]) {
    const result = replay(text);
    assert.deepEqual(result.findings, []);
    assert.equal(result.coverage.status, "incomplete");
    assert.deepEqual(result.coverage.gaps, ["test"]);
  }
});

test("conflicting replacements at one location cannot produce a clean result", () => {
  const change = checkout.diff[0];
  const diff = [change, { ...change, after: "return 1;" }];
  const review = replayReview({ ...checkout, diff });
  assert.equal(review.coverage.status, "incomplete");
  assert.deepEqual(review.coverage.gaps, ["location"]);
  assert.deepEqual(review.findings, []);
  assert.deepEqual(review, replayReview({ ...checkout, diff: diff.reverse() }));
});

test("one cause on two lines retains one stable identity", () => {
  const other = {
    ...regression,
    location: { ...regression.location, line: 42 },
  };
  const snapshot = {
    ...checkout,
    diff: [...checkout.diff, { ...checkout.diff[0], line: 42 }],
  };
  const result = validateReviewFindings(snapshot, [regression, other]);
  assert.equal(result.findings.length, 1);
  assert.equal(
    result.findings[0].id,
    validateReviewFindings(snapshot, [other]).findings[0].id,
  );
  assert.deepEqual(
    result.exclusions.map((e) => e.reason),
    ["duplicate"],
  );
});

test("a setup citation must assign the asserted variable immediately before use", () => {
  const setup = 'const total = checkout(40, "FREE");';
  for (const text of [
    setup + "\nassert.equal(other, 0);",
    "// " + setup + "\nassert.equal(total, 0);",
    setup + "\nother();\nassert.equal(total, 0);",
  ]) {
    const result = validateReviewFindings(
      { ...checkout, test: { ...checkout.test, text } },
      [{ ...regression, setup, assertion: text.split("\n").at(-1)! }],
    );
    assert.deepEqual(result.coverage.gaps, ["evidence"]);
    assert.equal(result.findings.length, 0);
  }
});
