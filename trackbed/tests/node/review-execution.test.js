"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { execFile, execFileSync, spawnSync } = require("node:child_process");
const { promisify } = require("node:util");
const execFileAsync = promisify(execFile);
const helper = path.resolve(
  __dirname,
  "../../skills/pr:code-review/scripts/review-execution.js",
);
const { jobsFor } = require(helper);

/** @param {import('node:test').TestContext} t @param {string[]} aspects @param {string[]} active @param {{noCleanup?: boolean, emphasizedDimensions?: string[]}} options @param {NodeJS.ProcessEnv} env */
function fixture(
  t,
  aspects = ["all"],
  active = [],
  options = {},
  env = process.env,
) {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), "review-execution-test-"));
  t.after(() => fs.rmSync(temp, { recursive: true, force: true }));
  const root = path.join(temp, "repo");
  fs.mkdirSync(root);
  /** @param {...string} args */
  const git = (...args) =>
    execFileSync(
      "git",
      [
        "-C",
        root,
        "-c",
        "commit.gpgsign=false",
        "-c",
        "core.hooksPath=/dev/null",
        ...args,
      ],
      { stdio: "pipe", timeout: 10000 },
    )
      .toString()
      .trim();
  git("init", "-b", "main");
  git("config", "user.name", "Review Test");
  git("config", "user.email", "test@example.invalid");
  fs.writeFileSync(path.join(root, "source.txt"), "original\n");
  git("add", ".");
  git("commit", "-m", "Initial source");
  git("branch", "base");
  fs.writeFileSync(path.join(root, "source.txt"), "changed\n");
  /** @type {{aspects: string[], context: string, applicability: Record<string, {applicable: boolean, reason: string}>}} */
  const plan = {
    aspects,
    ...options,
    context:
      "Révision: source.txt changed; no PR metadata; no previous findings",
    applicability: {},
  };
  for (const dimension of [
    "tests",
    "comments",
    "types",
    "architecture",
    "removal",
    "performance",
    "security",
  ]) {
    plan.applicability[dimension] = {
      applicable: active.includes(dimension),
      reason: `${dimension} inspected in source.txt`,
    };
  }
  const planFile = path.join(temp, "input.json");
  fs.writeFileSync(planFile, JSON.stringify(plan));
  const run = path.join(temp, "run");
  /** @param {string} action @param {...string} args */
  function command(action, ...args) {
    return spawnSync(process.execPath, [helper, action, run, ...args], {
      cwd: root,
      env,
      encoding: "utf8",
      // The convergence check can exceed ten seconds on shared macOS runners.
      timeout: 30000,
    });
  }
  /** @param {string} action @param {...string} args */
  function ok(action, ...args) {
    const result = command(action, ...args);
    assert.equal(result.status, 0, result.stderr);
    return result;
  }
  ok("init", "--plan", planFile, "--base", "base");
  /** @param {string} sql @param {...string} params */
  function database(sql, ...params) {
    return execFileSync(
      "python3",
      [
        "-I",
        "-c",
        `import json, sqlite3, sys
with sqlite3.connect(sys.argv[1], timeout=30) as connection:
    rows = connection.execute(sys.argv[2], sys.argv[3:]).fetchall()
    print(json.dumps(rows))`,
        path.join(run, "ledger.sqlite3"),
        sql,
        ...params,
      ],
      { encoding: "utf8", timeout: 30000 },
    );
  }
  const ledger = () =>
    JSON.parse(JSON.parse(database("SELECT ledger FROM run"))[0][0]);
  /** @param {string} id */
  const outputFor = (id) =>
    JSON.parse(
      database("SELECT hex(content) FROM outputs WHERE job = ?", id),
    ).map((/** @type {string[]} */ [hex]) =>
      Buffer.from(hex, "hex").toString(),
    )[0];
  /** @param {string} id */
  function finish(id, status = "succeeded") {
    if (id === "filter" && status === "succeeded") {
      filter([], { relevance: {}, slop: {} });
      return;
    }
    const job = ledger().jobs[id];
    ok(
      "start",
      "--job",
      id,
      ...(job.agent === "orchestrator" ? [] : ["--agent-id", `host-${id}`]),
    );
    const output = path.join(temp, "result.txt");
    fs.writeFileSync(
      output,
      status === "succeeded"
        ? `Completed ${id}: zero findings after full inspection\n`
        : "Host timeout after attempted review\n",
    );
    ok("finish", "--job", id, "--status", status, "--output", output);
  }
  /** @param {unknown} findings @param {unknown} judgements */
  function filterArgs(findings, judgements) {
    const files = ["findings", "judgements"].map((name) =>
      path.join(temp, `${name}.json`),
    );
    fs.writeFileSync(files[0], JSON.stringify(findings));
    fs.writeFileSync(files[1], JSON.stringify(judgements));
    return ["--findings", files[0], "--judgements", files[1]];
  }
  /** @param {unknown} findings @param {unknown} judgements */
  const filter = (findings, judgements) =>
    ok("filter", ...filterArgs(findings, judgements));
  function complete() {
    for (const id of Object.keys(ledger().jobs)) finish(id);
  }
  const report = path.join(temp, "report.md");
  function draft() {
    const sections = [
      "Relevance Filter",
      "Previous Review Context",
      "Auto-resolution Readiness",
      "Coverage Status",
      "Critical Issues",
      "Important Issues",
      "Suggestions",
      "Slop Warnings",
      "Filtered (Pre-existing/Out-of-scope)",
      "Filtered (Previously Addressed)",
      "Strengths",
      "Approval Standard",
      "Recommended Action",
    ];
    fs.writeFileSync(
      report,
      `# PR Review Summary\nReview status: COMPLETE\nReview execution: ${run}\nReview run: ${ledger().runId}\n${sections.map((title) => `## ${title}\n(0 found)`).join("\n")}\n`,
    );
    return report;
  }
  return {
    temp,
    root,
    run,
    command,
    ok,
    ledger,
    database,
    outputFor,
    planFile,
    finish,
    filter,
    filterArgs,
    complete,
    draft,
    report,
    git,
  };
}

test("default inventory cannot omit always-on and cleanup reviewers; one job per merged reviewer", () => {
  /** @type {{aspects: string[], applicability: Record<string, {applicable: boolean, reason: string}>}} */
  const plan = { aspects: ["all"], applicability: {} };
  assert.throws(() => jobsFor(plan), /applicability/);
  for (const dimension of [
    "tests",
    "comments",
    "types",
    "architecture",
    "removal",
    "performance",
    "security",
  ])
    plan.applicability[dimension] = {
      applicable: dimension === "security",
      reason: "diff evidence",
    };
  const { jobs } = jobsFor(plan);
  for (const noCleanup of [undefined, false]) {
    const { coverage } = jobsFor({
      ...plan,
      ...(noCleanup === undefined ? {} : { noCleanup }),
    });
    for (const dimension of ["lean", "refactor", "simplify"])
      assert.equal(coverage[dimension].active, true);
  }
  for (const id of [
    "code-reviewer",
    "silent-failure-hunter",
    "deslop-reviewer",
    "cleanup-reviewer",
    process.env.CONDUCTOR_IS_LOCAL === "0"
      ? "requirements-reviewer"
      : "security-reviewer",
    "filter",
  ])
    assert.ok(jobs[id]);
  assert.throws(() => jobsFor({ aspects: ["quick"] }), /Unknown/);
  assert.deepEqual(
    Object.keys(
      jobsFor({
        aspects: ["lean", "refactor", "simplify", "removal"],
        applicability: { removal: { applicable: true, reason: "deletion" } },
      }).jobs,
    ).filter((id) => id === "cleanup-reviewer"),
    ["cleanup-reviewer"],
  );
});

test("Cloud requirements review seals and passes convergence only with its disclosure", (t) => {
  const env = { ...process.env, CONDUCTOR_IS_LOCAL: "0" };
  const f = fixture(t, ["all"], ["security", "types", "tests"], {}, env);
  const status = JSON.parse(f.ok("status").stdout);
  assert.deepEqual(status.coverage.security.reviewers, [
    "requirements-reviewer",
  ]);
  assert.equal(status.jobs["requirements-reviewer"].status, "pending");
  assert.equal(status.jobs["security-reviewer"], undefined);
  assert.ok(
    status.jobs["type-design-analyzer"] && status.jobs["pr-test-analyzer"],
  );
  f.complete();
  f.draft();
  const disclosure =
    "Security aspect: documented requirements only (Conductor Cloud). No security assessment performed.";
  assert.ok(
    f.command("seal", "--report", f.report).stderr.includes(disclosure),
  );
  const draft = fs.readFileSync(f.report, "utf8");
  const withCoverage = (/** @type {string} */ text) =>
    draft.replace("## Coverage Status", "## Coverage Status\n" + text);
  for (const invalid of [
    draft + disclosure,
    draft + `<!--\n${disclosure}\n-->\n`,
    withCoverage(`<!--\n${disclosure}\n-->`),
    withCoverage(`~~~text\n${disclosure}\n~~~`),
    withCoverage("    " + disclosure),
  ]) {
    fs.writeFileSync(f.report, invalid);
    assert.ok(
      f.command("seal", "--report", f.report).stderr.includes(disclosure),
    );
  }
  fs.writeFileSync(f.report, withCoverage(disclosure));
  f.ok("seal", "--report", f.report);
  const check = ["--report", f.report, "--aspects", "all"];
  const receipt = JSON.parse(f.ok("check", ...check).stdout);
  assert.equal(receipt.status, "COMPLETE");
  assert.equal(
    receipt.jobs["requirements-reviewer"].agent,
    "trackbed:requirements-reviewer",
  );
  env.CONDUCTOR_IS_LOCAL = "1";
  assert.match(f.command("check", ...check).stderr, /Coverage changed/);
});

test("explicit security in Cloud still requires a successful reviewer even without cleanup", (t) => {
  const env = { ...process.env, CONDUCTOR_IS_LOCAL: "0" };
  const f = fixture(
    t,
    ["security"],
    ["security"],
    { noCleanup: true, emphasizedDimensions: ["security"] },
    env,
  );
  f.draft();
  const check = () => f.command("seal", "--report", f.report).stderr;
  assert.match(check(), /requirements-reviewer \(pending\)/);
  env.CONDUCTOR_IS_LOCAL = "1";
  assert.match(f.command("status").stderr, /Coverage changed/);
  env.CONDUCTOR_IS_LOCAL = "0";
  f.finish("requirements-reviewer", "failed");
  assert.match(check(), /requirements-reviewer \(failed\)/);
});

test("local, absent and unrecognized Cloud signals keep the original reviewer", (t) => {
  for (const value of ["1", undefined, "", "false", "00"]) {
    const env = { ...process.env, CONDUCTOR_IS_LOCAL: value };
    const f = fixture(t, ["security"], ["security"], {}, env);
    assert.deepEqual(f.ledger().coverage.security.reviewers, [
      "security-reviewer",
    ]);
    assert.equal(f.ledger().jobs["requirements-reviewer"], undefined);
  }
});

test("Cloud leaves inapplicable and filtered security reviews inactive", (t) => {
  const env = { ...process.env, CONDUCTOR_IS_LOCAL: "0" };
  for (const f of [
    fixture(t, ["all"], [], {}, env),
    fixture(t, ["types"], ["types", "security"], {}, env),
  ]) {
    const { coverage, jobs } = f.ledger();
    assert.equal(coverage.security.active, false);
    assert.equal(jobs["requirements-reviewer"], undefined);
    assert.equal(jobs["security-reviewer"], undefined);
  }
});

test("architecture is a conditional dimension owned by architecture-strategist", () => {
  const applicability = Object.fromEntries(
    ["tests", "comments", "types", "removal", "performance", "security"].map(
      (dimension) => [dimension, { applicable: false, reason: "not touched" }],
    ),
  );
  assert.throws(
    () => jobsFor({ aspects: ["all"], applicability }),
    /Missing applicability evidence: architecture/,
  );
  const { jobs, coverage } = jobsFor({
    aspects: ["all"],
    applicability: {
      ...applicability,
      architecture: {
        applicable: true,
        reason: "src/billing/index.ts exports changed",
      },
    },
  });
  assert.equal(
    jobs["architecture-strategist"].agent,
    "trackbed:architecture-strategist",
  );
  assert.deepEqual(coverage.architecture.reviewers, [
    "architecture-strategist",
  ]);
  const { jobs: filtered } = jobsFor({
    aspects: ["architecture"],
    applicability: {
      architecture: { applicable: true, reason: "new cross-module import" },
    },
  });
  assert.deepEqual(
    Object.keys(filtered).filter((id) => filtered[id].kind === "reviewer"),
    ["architecture-strategist"],
  );
});

test("no-cleanup excludes advisory dimensions and preserves independent removal", () => {
  for (const removal of [false, true]) {
    const plan = {
      aspects: ["all"],
      noCleanup: true,
      emphasizedDimensions: ["code"],
      applicability: Object.fromEntries(
        [
          "tests",
          "comments",
          "types",
          "architecture",
          "removal",
          "performance",
          "security",
        ].map((dimension) => [
          dimension,
          {
            applicable: dimension === "removal" && removal,
            reason: `${dimension} inspected in diff`,
          },
        ]),
      ),
    };
    const { jobs, coverage } = jobsFor(plan);
    assert.deepEqual(plan.aspects, ["all"]);
    for (const dimension of ["lean", "refactor", "simplify"]) {
      assert.equal(coverage[dimension].active, false);
      assert.match(coverage[dimension].reason, /--no-cleanup/);
    }
    assert.equal(coverage.removal.active, removal);
    assert.equal(Object.hasOwn(jobs, "cleanup-reviewer"), removal);
    for (const id of [
      "code-reviewer",
      "silent-failure-hunter",
      "deslop-reviewer",
    ])
      assert.ok(jobs[id]);
  }
  const { coverage } = jobsFor({ aspects: ["code"], noCleanup: true });
  assert.equal(coverage.lean.reason, "excluded by explicit aspect filter");
});

test("no-cleanup rejects explicitly requested cleanup aspects and emphasis", () => {
  for (const dimension of ["lean", "refactor", "simplify"]) {
    for (const aspects of [[dimension], ["all", dimension]])
      assert.throws(
        () => jobsFor({ aspects, noCleanup: true }),
        /--no-cleanup.*explicit/i,
      );
    assert.throws(
      () =>
        jobsFor({
          aspects: ["all"],
          noCleanup: true,
          emphasizedDimensions: [dimension],
        }),
      /--no-cleanup.*emphas/i,
    );
  }
  const { jobs } = jobsFor({
    aspects: ["removal"],
    noCleanup: true,
    emphasizedDimensions: ["removal"],
    applicability: { removal: { applicable: true, reason: "deletion" } },
  });
  assert.ok(jobs["cleanup-reviewer"]);
});

test("normalized cleanup and emphasis options reject malformed values", () => {
  for (const noCleanup of ["true", "false", 0, null])
    assert.throws(
      () => jobsFor({ aspects: ["code"], noCleanup }),
      /noCleanup.*boolean/,
    );
  for (const emphasizedDimensions of [
    "code",
    null,
    ["all"],
    ["quick"],
    [["code"]],
  ])
    assert.throws(
      () => jobsFor({ aspects: ["code"], emphasizedDimensions }),
      /emphasizedDimensions/,
    );
  assert.throws(
    () => jobsFor({ aspects: ["code"], emphasizedDimensions: ["lean"] }),
    /emphasized.*aspect filter/i,
  );
});

for (const removal of [false, true]) {
  test(`no-cleanup all run reloads, seals and passes convergence check (removal=${removal})`, (t) => {
    const f = fixture(t, ["all"], removal ? ["removal"] : [], {
      noCleanup: true,
      emphasizedDimensions: [],
    });
    f.complete();
    f.draft();
    f.ok("seal", "--report", f.report);
    const receipt = JSON.parse(
      f.ok("check", "--report", f.report, "--aspects", "all").stdout,
    );
    assert.equal(receipt.status, "COMPLETE");
    assert.equal(Object.hasOwn(receipt.jobs, "cleanup-reviewer"), removal);
    assert.equal(receipt.coverage.removal.active, removal);
    for (const dimension of ["lean", "refactor", "simplify"]) {
      assert.equal(receipt.coverage[dimension].active, false);
      assert.match(receipt.coverage[dimension].reason, /--no-cleanup/);
    }
  });
}

test("complete zero-findings run seals and independently rechecks", (t) => {
  const f = fixture(t);
  f.complete();
  f.draft();
  f.ok("seal", "--report", f.report);
  const receipt = JSON.parse(
    f.ok("check", "--report", f.report, "--aspects", "all").stdout,
  );
  assert.equal(receipt.evidence, "self-attested");
  assert.equal(receipt.status, "COMPLETE");
  assert.notEqual(
    f.command("start", "--job", "code-reviewer", "--agent-id", "again").status,
    0,
  );
});

test("shipped report template seals and passes consumer validation", (t) => {
  const f = fixture(t);
  f.complete();
  const template = fs.readFileSync(
    path.resolve(
      __dirname,
      "../../skills/pr:code-review/references/output-template.md",
    ),
    "utf8",
  );
  const block = template.match(/^```markdown\n([\s\S]*?)\n```/m);
  assert.ok(block, "Shipped report template must contain a Markdown block");
  const report = block[1]
    .replace("COMPLETE | INCOMPLETE", "COMPLETE")
    .replace("{absolute run directory}", f.run)
    .replace("{run ID}", f.ledger().runId);
  fs.writeFileSync(f.report, report);
  f.ok("seal", "--report", f.report);
  f.ok("check", "--report", f.report, "--aspects", "all");
});

test("unfinished downstream stages block sealing", (t) => {
  const f = fixture(t);
  f.finish("code-reviewer");
  f.draft();
  assert.match(
    f.command("seal", "--report", f.report).stderr,
    /Incomplete job/,
  );
  assert.match(
    f.command("filter", ...f.filterArgs([], { relevance: {}, slop: {} }))
      .stderr,
    /Incomplete dependency/,
  );
  for (const [id, job] of Object.entries(f.ledger().jobs))
    if (job.kind === "reviewer" && id !== "code-reviewer") f.finish(id);
  f.finish("integrity");
  assert.match(
    f.command("seal", "--report", f.report).stderr,
    /Incomplete job: filter/,
  );
});

/** @param {ReturnType<typeof fixture>} f @param {string} name @param {string} text */
function saveOutput(f, name, text) {
  const file = path.join(f.temp, `${name}.txt`);
  fs.writeFileSync(file, text);
  return file;
}

/** @param {ReturnType<typeof fixture>} f */
function finishPrimaryAndIntegrity(f) {
  for (const [id, job] of Object.entries(f.ledger().jobs))
    if (job.kind === "reviewer" || id === "integrity") f.finish(id);
}

const FINDINGS = [
  {
    id: "F1",
    location: "source.txt:1",
    reviewer: "code-reviewer",
    summary: "The changed line drops the original value",
  },
  {
    id: "F2",
    location: "other.txt:4",
    reviewer: "code-reviewer",
    summary: "An older line has the same problem",
  },
];
const FILTER_F2 = {
  F2: {
    verdict: "filter",
    category: "pre-existing",
    reason: "The change never reaches it",
    evidence: "base:other.txt:4",
  },
};

test("the filter stage passes changed lines, records judgements, and keeps filtered findings visible", (t) => {
  const f = fixture(t);
  finishPrimaryAndIntegrity(f);
  const args = f.filterArgs(FINDINGS, {
    relevance: FILTER_F2,
    slop: { F1: "Defensive overkill: the value is already checked" },
  });
  const sorting = JSON.parse(f.ok("sort", ...args.slice(0, 2)).stdout);
  assert.deepEqual(
    [sorting.passed, sorting.judge].map((list) =>
      list.map((/** @type {{id: string}} */ { id }) => id),
    ),
    [["F1"], ["F2"]],
  );
  assert.equal(f.ledger().jobs.filter.status, "pending");
  f.ok("filter", ...args);
  assert.equal(f.ledger().jobs.filter.agentId, undefined);
  assert.deepEqual(JSON.parse(f.outputFor("filter")).counts, {
    passed: 1,
    judged: 1,
    filtered: 1,
    slopWarnings: 1,
  });
  for (const id of ["previous-context", "aggregation", "final-check"])
    f.finish(id);
  f.draft();
  fs.appendFileSync(f.report, "other.txt:4 is mentioned in another section\n");
  assert.match(
    f.command("seal", "--report", f.report).stderr,
    /Report must list the filtered finding at other\.txt:4/,
  );
  fs.writeFileSync(
    f.report,
    fs
      .readFileSync(f.report, "utf8")
      .replace(
        "## Filtered (Pre-existing/Out-of-scope)\n",
        "$&- NOTICED BUT NOT TOUCHING: other.txt:4: older problem [F2]\n",
      ),
  );
  f.ok("seal", "--report", f.report);
  f.ok("check", "--report", f.report, "--aspects", "all");
});

test("the filter stage cannot be skipped or recorded as free-form output", (t) => {
  const f = fixture(t);
  finishPrimaryAndIntegrity(f);
  const skip = saveOutput(f, "skip", "Skipped: nothing to process\n");
  const manifest = path.join(f.temp, "manifest.json");
  for (const status of ["skipped", "succeeded"]) {
    assert.match(
      f.command(
        "finish",
        "--job",
        "filter",
        "--status",
        status,
        "--output",
        skip,
      ).stderr,
      /with the filter command/,
    );
    fs.writeFileSync(
      manifest,
      JSON.stringify([{ job: "filter", status, output: skip }]),
    );
    assert.match(
      f.command("record", "--manifest", manifest).stderr,
      /with the filter command/,
    );
  }
  assert.match(
    f.command("start", "--job", "filter").stderr,
    /with the filter command/,
  );
  assert.equal(f.ledger().jobs.filter.status, "pending");
});

test("a rejected judgement records nothing and can be corrected", (t) => {
  const f = fixture(t);
  finishPrimaryAndIntegrity(f);
  assert.match(
    f.command(
      "filter",
      ...f.filterArgs(FINDINGS, { relevance: {}, slop: { F1: "none" } }),
    ).stderr,
    /Missing relevance judgement: F2/,
  );
  assert.equal(f.ledger().jobs.filter.status, "pending");
  f.filter(FINDINGS, { relevance: FILTER_F2, slop: { F1: "none" } });
  assert.equal(f.ledger().jobs.filter.status, "succeeded");
});

test("a ledger from another plugin version needs a fresh review", (t) => {
  const f = fixture(t);
  f.database(
    "UPDATE run SET ledger = ?",
    JSON.stringify({ ...f.ledger(), version: 2 }),
  );
  assert.match(f.command("status").stderr, /another plugin version/);
});

test("record applies whole manifests around the filter stage and seals", (t) => {
  const f = fixture(t);
  const done = saveOutput(
    f,
    "done",
    "Completed: zero findings after full inspection\n",
  );
  const reviewers = Object.entries(f.ledger().jobs)
    .filter(([, job]) => job.kind === "reviewer")
    .map(([id]) => ({
      job: id,
      status: "succeeded",
      output: done,
      agentId: `host-${id}`,
    }));
  const manifest = path.join(f.temp, "manifest.json");
  fs.writeFileSync(
    manifest,
    JSON.stringify([
      ...reviewers,
      { job: "integrity", status: "succeeded", output: done },
    ]),
  );
  f.ok("record", "--manifest", manifest);
  f.finish("filter");
  f.ok("start", "--job", "previous-context");
  fs.writeFileSync(
    manifest,
    JSON.stringify([
      { job: "previous-context", status: "succeeded", output: done },
      { job: "aggregation", status: "succeeded", output: done },
      { job: "final-check", status: "succeeded", output: done },
    ]),
  );
  f.ok("record", "--manifest", manifest);
  f.draft();
  f.ok("seal", "--report", f.report);
  f.ok("check", "--report", f.report, "--aspects", "all");
});

test("record writes nothing when any manifest entry is invalid", (t) => {
  const f = fixture(t);
  const done = saveOutput(f, "done", "Completed: zero findings\n");
  const manifest = path.join(f.temp, "manifest.json");
  fs.writeFileSync(
    manifest,
    JSON.stringify([
      {
        job: "code-reviewer",
        status: "succeeded",
        output: done,
        agentId: "host-1",
      },
      { job: "silent-failure-hunter", status: "succeeded", output: done },
    ]),
  );
  assert.match(
    f.command("record", "--manifest", manifest).stderr,
    /Actual host agent ID required/,
  );
  assert.equal(f.ledger().jobs["code-reviewer"].status, "pending");
  assert.equal(f.outputFor("code-reviewer"), undefined);
  fs.writeFileSync(
    manifest,
    JSON.stringify([
      { job: "code-reviewer", status: "succeeded", output: done, extra: 1 },
    ]),
  );
  assert.match(
    f.command("record", "--manifest", manifest).stderr,
    /optional agentId/,
  );
  fs.writeFileSync(manifest, "[]");
  assert.match(
    f.command("record", "--manifest", manifest).stderr,
    /non-empty JSON array/,
  );
});

test("record rolls back a mixed manifest until the running reviewer ID matches", (t) => {
  const f = fixture(t, ["code", "errors"]);
  const job = "code-reviewer";
  f.ok("start", "--job", job, "--agent-id", "retired");
  f.ok("requeue", "--job", job, "--reason", "host restart");
  f.ok("start", "--job", job, "--agent-id", "replacement");
  const before = f.ledger();
  const manifest = path.join(f.temp, "manifest.json");
  const first = {
    job: "silent-failure-hunter",
    agentId: "hunter",
    status: "succeeded",
    output: saveOutput(f, "hunter", "No silent failures\n"),
  };
  const stale = saveOutput(f, "stale", "Retired findings\n");
  for (const [agentId, status] of [
    ["retired", "succeeded"],
    [undefined, "succeeded"],
    ["other", "failed"],
  ]) {
    fs.writeFileSync(
      manifest,
      JSON.stringify([first, { job, agentId, status, output: stale }]),
    );
    assert.match(
      f.command("record", "--manifest", manifest).stderr,
      /running invocation.*code-reviewer/,
    );
    assert.deepEqual(f.ledger(), before);
    assert.equal(f.outputFor(first.job), undefined);
    assert.equal(f.outputFor(job), undefined);
  }
  f.draft();
  assert.match(
    f.command("seal", "--report", f.report).stderr,
    /Incomplete job/,
  );

  const output = saveOutput(f, "current", "Replacement findings\n");
  fs.writeFileSync(
    manifest,
    JSON.stringify([
      first,
      { job, agentId: "replacement", status: "succeeded", output },
    ]),
  );
  f.ok("record", "--manifest", manifest);
  assert.equal(f.ledger().jobs[job].status, "succeeded");
  assert.equal(f.outputFor(job), "Replacement findings\n");
  assert.equal(f.outputFor(first.job), "No silent failures\n");
  for (const [id, stage] of Object.entries(f.ledger().jobs))
    if (stage.status === "pending") f.finish(id);
  f.ok("seal", "--report", f.report);
});

test("record preserves a failed launch without an invocation ID", (t) => {
  const f = fixture(t, ["code"]);
  const job = "code-reviewer";
  const output = saveOutput(f, "failure", "Host could not launch reviewer\n");
  const manifest = path.join(f.temp, "manifest.json");
  fs.writeFileSync(
    manifest,
    JSON.stringify([{ job, status: "failed", output }]),
  );
  f.ok("record", "--manifest", manifest);
  assert.equal(f.ledger().jobs[job].status, "failed");
  assert.equal(f.ledger().jobs[job].agentId, undefined);
  assert.equal(f.outputFor(job), "Host could not launch reviewer\n");
});

test("timeout leaves partial findings but blocks certification", (t) => {
  const f = fixture(t);
  f.finish("code-reviewer");
  f.finish("silent-failure-hunter", "failed");
  f.draft();
  assert.match(f.command("seal", "--report", f.report).stderr, /failed/);
  assert.ok(f.outputFor("code-reviewer"));
});

test("filter can complete only its declared scope", (t) => {
  const f = fixture(t, ["code"]);
  f.complete();
  f.draft();
  f.ok("seal", "--report", f.report);
  f.ok("check", "--report", f.report, "--aspects", "code");
  assert.match(
    f.command("check", "--report", f.report, "--aspects", "all").stderr,
    /aspect scope/,
  );
});

test("unavailable reviewer preserves failure evidence and partial validation without sealing", (t) => {
  const f = fixture(t, ["code", "errors"]);
  f.finish("code-reviewer");
  const failure = path.join(f.temp, "unavailable.txt");
  fs.writeFileSync(
    failure,
    "Host could not launch silent-failure-hunter; tool unavailable\n",
  );
  f.ok(
    "finish",
    "--job",
    "silent-failure-hunter",
    "--status",
    "failed",
    "--output",
    failure,
  );
  assert.equal(f.ledger().jobs["silent-failure-hunter"].agentId, undefined);
  for (const id of [
    "integrity",
    "filter",
    "previous-context",
    "aggregation",
    "final-check",
  ])
    f.finish(id);
  f.draft();
  assert.match(f.command("seal", "--report", f.report).stderr, /failed/);
});

test("missing ID, duplicate ID and empty results do not count as execution", (t) => {
  const f = fixture(t);
  assert.match(f.command("start", "--job", "code-reviewer").stderr, /agent ID/);
  f.finish("code-reviewer");
  assert.match(
    f.command(
      "start",
      "--job",
      "silent-failure-hunter",
      "--agent-id",
      "host-code-reviewer",
    ).stderr,
    /distinct invocation/,
  );
  f.ok("start", "--job", "silent-failure-hunter", "--agent-id", "unique");
  const empty = path.join(f.temp, "empty.txt");
  fs.writeFileSync(empty, "\n");
  assert.match(
    f.command(
      "finish",
      "--job",
      "silent-failure-hunter",
      "--status",
      "succeeded",
      "--output",
      empty,
    ).stderr,
    /Empty output/,
  );
});

for (const change of [
  "worktree",
  "index",
  "untracked",
  "head",
  "base",
  "output",
  "report",
  "plan",
  "inventory",
]) {
  test(`completion rejects changed ${change}`, (t) => {
    const f = fixture(t);
    f.complete();
    f.draft();
    f.ok("seal", "--report", f.report);
    if (change === "worktree")
      fs.writeFileSync(path.join(f.root, "source.txt"), "later\n");
    if (change === "index") f.git("add", "source.txt");
    if (change === "untracked")
      fs.writeFileSync(path.join(f.root, "new.txt"), "later\n");
    if (change === "head" || change === "base") {
      f.git("add", ".");
      f.git("commit", "-m", "Later source");
      if (change === "base") {
        f.git("branch", "-f", "base", "HEAD");
        f.git("reset", "--soft", "HEAD~1");
      }
    }
    if (change === "output")
      f.database(
        "UPDATE outputs SET content = X'656469746564' WHERE job = ?",
        "code-reviewer",
      );
    if (change === "report") fs.appendFileSync(f.report, "edited");
    if (change === "plan")
      f.database(
        "UPDATE run SET plan = ?",
        JSON.stringify({ aspects: ["code"] }),
      );
    if (change === "inventory") {
      const ledger = f.ledger();
      delete ledger.jobs["filter"];
      f.database("UPDATE run SET ledger = ?", JSON.stringify(ledger));
    }
    assert.notEqual(
      f.command("check", "--report", f.report, "--aspects", "all").status,
      0,
    );
  });
}

test("untracked root report publication does not stale evidence", (t) => {
  const f = fixture(t);
  f.complete();
  f.draft();
  f.ok("seal", "--report", f.report);
  fs.copyFileSync(f.report, path.join(f.root, "REVIEW_OVERVIEW.md"));
  f.ok(
    "check",
    "--report",
    path.join(f.root, "REVIEW_OVERVIEW.md"),
    "--aspects",
    "all",
  );
});

test("the untracked visual page beside the root report does not stale evidence", (t) => {
  const f = fixture(t);
  f.complete();
  f.draft();
  f.ok("seal", "--report", f.report);
  fs.copyFileSync(f.report, path.join(f.root, "REVIEW_OVERVIEW.md"));
  fs.writeFileSync(
    path.join(f.root, "REVIEW_OVERVIEW.html"),
    "<!doctype html>",
  );
  f.ok(
    "check",
    "--report",
    path.join(f.root, "REVIEW_OVERVIEW.md"),
    "--aspects",
    "all",
  );
  fs.writeFileSync(path.join(f.root, "OTHER.html"), "<!doctype html>");
  assert.notEqual(
    f.command(
      "check",
      "--report",
      path.join(f.root, "REVIEW_OVERVIEW.md"),
      "--aspects",
      "all",
    ).status,
    0,
  );
});

test("other untracked root visual pages do not stale evidence", (t) => {
  const f = fixture(t);
  f.complete();
  f.draft();
  f.ok("seal", "--report", f.report);
  fs.copyFileSync(f.report, path.join(f.root, "REVIEW_OVERVIEW.md"));
  const check = () =>
    f.command(
      "check",
      "--report",
      path.join(f.root, "REVIEW_OVERVIEW.md"),
      "--aspects",
      "all",
    ).status;
  fs.writeFileSync(path.join(f.root, "QA_REPORT.html"), "<!doctype html>");
  fs.writeFileSync(
    path.join(f.root, "DEPRECATION_PLAN_old-api.html"),
    "<!doctype html>",
  );
  assert.equal(check(), 0);
  fs.mkdirSync(path.join(f.root, "nested"));
  fs.writeFileSync(
    path.join(f.root, "nested", "QA_REPORT.html"),
    "<!doctype html>",
  );
  assert.notEqual(check(), 0);
});

test("other untracked root Markdown reports stay in the reviewed scope and stale evidence", (t) => {
  for (const name of ["CONVENTION_REVIEW_OVERVIEW.md", "PR_PLAN_01_first.md"]) {
    const f = fixture(t);
    f.complete();
    f.draft();
    f.ok("seal", "--report", f.report);
    fs.copyFileSync(f.report, path.join(f.root, "REVIEW_OVERVIEW.md"));
    fs.writeFileSync(path.join(f.root, name), "# x");
    assert.notEqual(
      f.command(
        "check",
        "--report",
        path.join(f.root, "REVIEW_OVERVIEW.md"),
        "--aspects",
        "all",
      ).status,
      0,
      name,
    );
  }
});

test("report fields, required sections and consumer repository must match", (t) => {
  const f = fixture(t, ["code"]);
  f.complete();
  f.draft();
  const original = fs.readFileSync(f.report, "utf8");
  for (const changed of [
    original.replace(
      "Review status: COMPLETE",
      "Review status: COMPLETE | INCOMPLETE",
    ),
    original.replace("## Coverage Status", "## Omitted coverage"),
    original + "Review status: COMPLETE\n",
  ]) {
    fs.writeFileSync(f.report, changed);
    assert.notEqual(f.command("seal", "--report", f.report).status, 0);
  }
  fs.writeFileSync(f.report, original);
  f.ok("seal", "--report", f.report);
  const result = spawnSync(
    process.execPath,
    [helper, "check", f.run, "--report", f.report],
    { cwd: __dirname, encoding: "utf8" },
  );
  assert.match(result.stderr, /different repository/);
  f.database("DELETE FROM outputs WHERE job = ?", "filter");
  assert.notEqual(f.command("check", "--report", f.report).status, 0);
});

/** @param {ReturnType<typeof fixture>} f */
function status(f) {
  return JSON.parse(f.ok("status").stdout);
}

test("status reports pending jobs and scope freshness without writing", (t) => {
  const f = fixture(t);
  const before = fs.readFileSync(path.join(f.run, "ledger.sqlite3"));
  const fresh = status(f);
  assert.equal(fresh.sealed, false);
  assert.equal(fresh.scopeFresh, true);
  assert.deepEqual(fresh.aspects, ["all"]);
  assert.deepEqual(fresh.coverage, f.ledger().coverage);
  assert.equal(fresh.root, fs.realpathSync(f.root));
  assert.match(fresh.created, /^\d{4}-\d{2}-\d{2}T/);
  assert.deepEqual(fresh.jobs["code-reviewer"], {
    status: "pending",
    interrupted: 0,
  });
  fs.writeFileSync(path.join(f.root, "source.txt"), "later\n");
  assert.equal(status(f).scopeFresh, false);
  assert.deepEqual(fs.readFileSync(path.join(f.run, "ledger.sqlite3")), before);
});

test("status reports a sealed run", (t) => {
  const f = fixture(t);
  f.complete();
  f.draft();
  f.ok("seal", "--report", f.report);
  assert.equal(status(f).sealed, true);
});

test("requeued interrupted reviewer relaunches with a new ID, seals and passes check", (t) => {
  const f = fixture(t);
  f.ok("start", "--job", "code-reviewer", "--agent-id", "host-old");
  f.ok("requeue", "--job", "code-reviewer", "--reason", "session limit");
  const job = f.ledger().jobs["code-reviewer"];
  assert.equal(job.status, "pending");
  assert.equal(job.agentId, undefined);
  assert.equal(job.interrupted[0].agentId, "host-old");
  assert.deepEqual(status(f).jobs["code-reviewer"], {
    status: "pending",
    interrupted: 1,
  });
  assert.match(
    f.command("start", "--job", "code-reviewer", "--agent-id", "host-old")
      .stderr,
    /distinct invocation ID/,
  );
  f.complete();
  f.draft();
  f.ok("seal", "--report", f.report);
  f.ok("check", "--report", f.report, "--aspects", "all");
});

test("completion rejects a final agent ID equal to an interrupted one", (t) => {
  const f = fixture(t);
  f.ok("start", "--job", "code-reviewer", "--agent-id", "host-old");
  f.ok("requeue", "--job", "code-reviewer", "--reason", "host restart");
  f.complete();
  const ledger = f.ledger();
  ledger.jobs["code-reviewer"].agentId = "host-old";
  f.database("UPDATE run SET ledger = ?", JSON.stringify(ledger));
  f.draft();
  assert.match(
    f.command("seal", "--report", f.report).stderr,
    /reused agent ID: code-reviewer/,
  );
});

test("requeue rejects pending, finished, sealed and stale runs", (t) => {
  const f = fixture(t);
  /** @param {string} id */
  const requeue = (id) =>
    f.command("requeue", "--job", id, "--reason", "session limit");
  assert.match(requeue("code-reviewer").stderr, /Only a running job/);
  f.finish("code-reviewer");
  assert.match(requeue("code-reviewer").stderr, /Only a running job/);
  f.finish("silent-failure-hunter", "failed");
  assert.match(requeue("silent-failure-hunter").stderr, /Only a running job/);
  f.ok("start", "--job", "deslop-reviewer", "--agent-id", "host-slop");
  assert.match(
    f.command("requeue", "--job", "deslop-reviewer").stderr,
    /requeue needs --reason/,
  );
  fs.writeFileSync(path.join(f.root, "source.txt"), "later\n");
  assert.match(requeue("deslop-reviewer").stderr, /stale/);

  const sealed = fixture(t);
  sealed.complete();
  sealed.draft();
  sealed.ok("seal", "--report", sealed.report);
  assert.match(
    sealed.command("requeue", "--job", "code-reviewer", "--reason", "late")
      .stderr,
    /Sealed run cannot change/,
  );
});

test("a failed SQLite output insert rolls back the whole batch and permits retry", (t) => {
  const f = fixture(t, ["code", "errors", "slop"]);
  f.finish("deslop-reviewer");
  const priorOutput = f.outputFor("deslop-reviewer");
  const output = saveOutput(f, "output", "Valid review output\n");
  const jobs = ["code-reviewer", "silent-failure-hunter"];
  const manifest = path.join(f.temp, "manifest.json");
  fs.writeFileSync(
    manifest,
    JSON.stringify(
      jobs.map((job) => ({
        job,
        status: "succeeded",
        output,
        agentId: `host-${job}`,
      })),
    ),
  );
  f.database(`CREATE TRIGGER fail_output BEFORE INSERT ON outputs
    WHEN NEW.job = 'silent-failure-hunter'
    BEGIN SELECT RAISE(ABORT, 'injected insert failure'); END`);
  const before = f.ledger();
  assert.match(
    f.command("record", "--manifest", manifest).stderr,
    /injected insert failure/,
  );
  assert.deepEqual(f.ledger(), before);
  assert.deepEqual(JSON.parse(f.database("SELECT job FROM outputs")), [
    ["deslop-reviewer"],
  ]);
  assert.equal(f.outputFor("deslop-reviewer"), priorOutput);
  assert.deepEqual(fs.readdirSync(f.run), ["ledger.sqlite3"]);
  f.database("DROP TRIGGER fail_output");
  f.ok("record", "--manifest", manifest);
  for (const job of jobs) {
    assert.equal(f.ledger().jobs[job].status, "succeeded");
    assert.equal(f.outputFor(job), "Valid review output\n");
  }
});

test("status can read exact committed output and rejects tampered output", (t) => {
  const f = fixture(t, ["code"]);
  f.finish("code-reviewer");
  assert.equal(
    f.ok("status", "--job", "code-reviewer").stdout,
    f.outputFor("code-reviewer"),
  );
  f.database(
    "UPDATE outputs SET content = X'FF' WHERE job = ?",
    "code-reviewer",
  );
  assert.match(
    f.command("status", "--job", "code-reviewer").stderr,
    /Missing or changed output/,
  );
});

test("v1 ledger commands fail with restart instructions and preserve the run", (t) => {
  const f = fixture(t, ["code"]);
  const directory = path.join(f.temp, "legacy");
  fs.mkdirSync(directory);
  const ledger = path.join(directory, "ledger.json");
  fs.writeFileSync(ledger, '{"version":1}');
  for (const args of [
    ["status", directory],
    ["init", directory, "--plan", f.planFile, "--base", "base"],
  ]) {
    const result = spawnSync(process.execPath, [helper, ...args], {
      cwd: f.root,
      encoding: "utf8",
      timeout: 30000,
    });
    assert.equal(result.status, 1);
    assert.match(
      result.stderr,
      /Version 1 review ledger; start a fresh full review/,
    );
  }
  assert.deepEqual(fs.readdirSync(directory), ["ledger.json"]);
  assert.equal(fs.readFileSync(ledger, "utf8"), '{"version":1}');
});

test("seal and check default to the shared report path in a Conductor workspace", (t) => {
  const f = fixture(t, ["code"]);
  fs.writeFileSync(path.join(f.root, ".git", "info", "exclude"), ".context/\n");
  f.complete();
  f.draft();
  fs.mkdirSync(path.join(f.root, ".context"));
  const report = path.join(f.root, ".context", "REVIEW_OVERVIEW.md");
  fs.copyFileSync(f.report, report);
  fs.writeFileSync(path.join(f.root, "REVIEW_OVERVIEW.md"), "Older review\n");
  const command = (/** @type {string} */ action) =>
    spawnSync(process.execPath, [helper, action, f.run], {
      cwd: f.root,
      encoding: "utf8",
      env: { ...process.env, CONDUCTOR_WORKSPACE_PATH: f.root },
      timeout: 30000,
    });
  const seal = command("seal");
  assert.equal(seal.status, 0, seal.stderr);
  const check = command("check");
  assert.equal(check.status, 0, check.stderr);
  fs.appendFileSync(report, "Edited\n");
  assert.match(command("check").stderr, /changed report/);
});

test("status distinguishes stale content from Git operational errors", (t) => {
  const f = fixture(t, ["code"]);
  assert.equal(JSON.parse(f.ok("status").stdout).scopeFresh, true);
  fs.writeFileSync(path.join(f.root, "source.txt"), "new scope\n");
  assert.equal(JSON.parse(f.ok("status").stdout).scopeFresh, false);
  f.git("branch", "-D", "base");
  const result = f.command("status");
  assert.notEqual(result.status, 0);
  assert.match(result.stderr, /git.*rev-parse.*base/);
  assert.doesNotMatch(result.stdout, /"scopeFresh":false/);
});

test("the sealed fingerprint excludes an untracked siw visual report", (t) => {
  const f = fixture(t, ["code"]);
  f.complete();
  f.ok("seal", "--report", f.draft());
  fs.mkdirSync(path.join(f.root, "siw"));
  fs.writeFileSync(
    path.join(f.root, "siw", "REVIEW_OVERVIEW.html"),
    "<!doctype html>",
  );
  f.ok("check", "--report", f.report);
  f.git("add", "siw/REVIEW_OVERVIEW.html");
  assert.match(
    f.command("check", "--report", f.report).stderr,
    /scope is stale/,
  );
});

for (const phase of ["before", "after"]) {
  test(`finish interrupted ${phase} the ledger commit can resume and seal`, (t) => {
    const f = fixture(t, ["code"]);
    const job = "code-reviewer";
    const output = saveOutput(f, "output", "Reviewer output\n");
    const args = ["--job", job, "--status", "succeeded", "--output", output];
    f.ok("start", "--job", job, "--agent-id", "first-attempt");

    const interruptWriter = `
import os, runpy, signal, sqlite3, sys

phase = sys.argv.pop(1)
connect = sqlite3.connect

class InterruptedConnection(sqlite3.Connection):
    def __exit__(self, exc_type, exc, traceback):
        if exc_type is not None:
            return super().__exit__(exc_type, exc, traceback)
        if phase == "after":
            super().__exit__(exc_type, exc, traceback)
        print(f"Interrupted {phase} SQLite commit", file=sys.stderr, flush=True)
        os.kill(os.getpid(), signal.SIGKILL)

sqlite3.connect = lambda *args, **kwargs: connect(*args, **kwargs, factory=InterruptedConnection)
script = sys.argv.pop(1)
runpy.run_path(script, run_name="__main__")
`;
    const driver = `
      const childProcess = require("node:child_process");
      const spawn = childProcess.spawn;
      childProcess.spawn = (command, [isolation, ...args]) =>
        spawn(command, [isolation, "-c", ${JSON.stringify(interruptWriter)}, ${JSON.stringify(phase)}, ...args]);
      require(${JSON.stringify(helper)}).main(${JSON.stringify(["finish", f.run, ...args])})
        .catch(error => { console.error(error.message); process.exitCode = 1; });
    `;
    const result = spawnSync(process.execPath, ["-e", driver], {
      cwd: f.root,
      encoding: "utf8",
      timeout: 30000,
    });
    assert.equal(result.status, 1, result.stderr);
    assert.match(
      result.stderr,
      new RegExp(`Interrupted ${phase} SQLite commit`),
    );
    assert.equal(
      status(f).jobs[job].status,
      phase === "before" ? "running" : "succeeded",
    );
    assert.equal(
      f.ledger().jobs[job].status,
      phase === "before" ? "running" : "succeeded",
    );
    assert.equal(
      f.outputFor(job),
      phase === "before" ? undefined : "Reviewer output\n",
    );
    if (phase === "before") {
      f.ok("requeue", "--job", job, "--reason", "process interrupted");
      f.ok("start", "--job", job, "--agent-id", "retry");
      f.ok("finish", ...args);
    }
    assert.deepEqual(fs.readdirSync(f.run), ["ledger.sqlite3"]);
    assert.equal(f.outputFor(job), "Reviewer output\n");
    for (const id of Object.keys(f.ledger().jobs).filter((id) => id !== job))
      f.finish(id);
    f.ok("seal", "--report", f.draft());
    f.ok("check", "--report", f.report);
  });
}

test("overlapping finish calls commit both reviewer outputs", async (t) => {
  const f = fixture(t, ["code", "errors"]);
  const jobs = ["code-reviewer", "silent-failure-hunter"];
  const output = saveOutput(f, "output", "Reviewer output\n");
  for (const job of jobs)
    f.ok("start", "--job", job, "--agent-id", `host-${job}`);
  const driver = `
    const fs = require("node:fs");
    const childProcess = require("node:child_process");
    const [role, ...args] = process.argv.slice(1);
    const ready = ${JSON.stringify(path.join(f.temp, "first-transaction"))};
    const overlap = ${JSON.stringify(path.join(f.temp, "second-command"))};
    function waitFor(marker) {
      const signal = new Int32Array(new SharedArrayBuffer(4));
      while (!fs.existsSync(marker)) Atomics.wait(signal, 0, 0, 10);
    }
    if (role === "second") waitFor(ready);
    const spawn = childProcess.spawn;
    childProcess.spawn = (...params) => {
      const child = spawn(...params);
      if (role === "second") {
        const probe = childProcess.spawnSync("python3", [
          "-I", "-c",
          "import sqlite3, sys; sqlite3.connect(sys.argv[1], timeout=0).execute('BEGIN IMMEDIATE')",
          require("node:path").join(args[1], "ledger.sqlite3"),
        ], { encoding: "utf8" });
        fs.writeFileSync(overlap, "");
        require("node:assert/strict").match(probe.stderr, /database is locked/);
      }
      if (role === "first") {
        const end = child.stdin.end.bind(child.stdin);
        child.stdin.end = (request) => {
          if (request) {
            fs.writeFileSync(ready, "");
            waitFor(overlap);
          }
          return end(request);
        };
      }
      return child;
    };
    require(${JSON.stringify(helper)}).main(args);
  `;
  await Promise.all(
    jobs.map((job, index) =>
      execFileAsync(
        process.execPath,
        [
          "-e",
          driver,
          index === 0 ? "first" : "second",
          "finish",
          f.run,
          "--job",
          job,
          "--status",
          "succeeded",
          "--output",
          output,
        ],
        { cwd: f.root, timeout: 30000 },
      ),
    ),
  );
  for (const job of jobs) {
    assert.equal(f.ledger().jobs[job].status, "succeeded");
    assert.equal(f.outputFor(job), "Reviewer output\n");
  }
  assert.deepEqual(fs.readdirSync(f.run), ["ledger.sqlite3"]);
});

test("init rejects a run below an alias for the worktree", (t) => {
  const f = fixture(t, ["code"]);
  const alias = path.join(f.temp, "worktree-alias");
  fs.symlinkSync(f.root, alias);
  const caseAlias = path.join(f.temp, "REPO");
  const aliases = fs.existsSync(caseAlias) ? [alias, caseAlias] : [alias];
  for (const location of aliases) {
    const result = spawnSync(
      process.execPath,
      [
        helper,
        "init",
        path.join(location, "nested", "run"),
        "--plan",
        f.planFile,
        "--base",
        "base",
      ],
      { cwd: f.root, encoding: "utf8", timeout: 30000 },
    );
    assert.match(result.stderr, /outside the working tree/);
    assert.equal(fs.existsSync(path.join(f.root, "nested")), false);
  }
});

test("finish rejects a stale scope without recording output", (t) => {
  const f = fixture(t, ["code"]);
  const job = "code-reviewer";
  f.ok("start", "--job", job, "--agent-id", "host-code");
  const output = path.join(f.temp, "output.txt");
  fs.writeFileSync(output, "Reviewer output\n");
  fs.writeFileSync(path.join(f.root, "source.txt"), "Changed after start\n");
  assert.match(
    f.command(
      "finish",
      "--job",
      job,
      "--status",
      "succeeded",
      "--output",
      output,
    ).stderr,
    /scope is stale/,
  );
  assert.equal(f.ledger().jobs[job].status, "running");
  assert.equal(f.outputFor(job), undefined);
});
