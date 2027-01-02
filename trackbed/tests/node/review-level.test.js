"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { execFileSync, spawnSync } = require("node:child_process");
const scripts = path.resolve(__dirname, "../../skills/pr:code-review/scripts");
const helper = path.join(scripts, "review-execution.js");
const { jobsFor } = require(helper);
const { levelDisclosure } = require(path.join(scripts, "review-level.js"));

const CONDITIONAL = [
  "tests",
  "comments",
  "types",
  "architecture",
  "removal",
  "performance",
  "security",
];
/** @param {string[]} [active] */
const applicability = (active = CONDITIONAL) =>
  Object.fromEntries(
    CONDITIONAL.map((dimension) => [
      dimension,
      { applicable: active.includes(dimension), reason: "diff evidence" },
    ]),
  );
/** @param {string} name */
const level = (name) => ({
  level: name,
  floor: "low",
  signals: [],
  reason: "risk floor low",
});
/** @param {string} name @param {object} [options] */
function skipped(name, options = {}) {
  const plan = { aspects: ["all"], applicability: applicability(), ...options };
  const { coverage } = jobsFor(plan, level(name));
  return Object.keys(coverage).filter((key) => coverage[key].skippedByLevel);
}

test("each level leaves out only its advisory reviewers", () => {
  assert.deepEqual(skipped("full"), []);
  assert.deepEqual(skipped("balanced"), [
    "slop",
    "lean",
    "refactor",
    "simplify",
  ]);
  assert.deepEqual(skipped("light"), [
    "slop",
    "types",
    "architecture",
    "lean",
    "refactor",
    "simplify",
  ]);
  const { jobs } = jobsFor(
    { aspects: ["all"], applicability: applicability() },
    level("light"),
  );
  for (const reviewer of [
    "code-reviewer",
    "silent-failure-hunter",
    "pr-test-analyzer",
    "comment-analyzer",
    "performance-oracle",
    "cleanup-reviewer", // removal still applies
  ])
    assert.ok(jobs[reviewer], reviewer);
  assert.ok(jobs["security-reviewer"] ?? jobs["requirements-reviewer"]);
});

test("a level never drops what the user named or restates an inapplicable reviewer", () => {
  assert.ok(!skipped("light", { aspects: ["all", "slop"] }).includes("slop"));
  assert.ok(
    !skipped("light", { emphasizedDimensions: ["architecture"] }).includes(
      "architecture",
    ),
  );
  assert.deepEqual(skipped("light", { aspects: ["slop", "types"] }), []);
  assert.deepEqual(
    skipped("light", { noCleanup: true, applicability: applicability([]) }),
    ["slop"],
  );
  assert.throws(
    () =>
      jobsFor({
        aspects: ["all"],
        depth: "light",
        applicability: applicability(),
      }),
    /can only raise/,
  );
});

test("a ledger without a level keeps every applicable reviewer", () => {
  const { coverage } = jobsFor({
    aspects: ["all"],
    applicability: applicability(),
  });
  assert.ok(Object.values(coverage).every((entry) => entry.active));
  assert.equal(levelDisclosure(coverage, undefined), "");
});

test("a review stops if a named or emphasized dimension is inactive", () => {
  const docs = { applicability: applicability(["comments"]) };
  const levels = [undefined, level("light"), level("balanced"), level("full")];
  for (const request of [
    { aspects: ["types"] },
    { aspects: ["code", "types"] },
    { aspects: ["all", "types"] },
    { aspects: ["all"], emphasizedDimensions: ["types"] },
  ]) {
    const plan = { ...docs, ...request };
    for (const depth of levels)
      assert.throws(
        () => jobsFor(plan, depth),
        /Inactive requested dimensions: types/,
      );
    const applicable = { ...request, applicability: applicability(["types"]) };
    assert.ok(jobsFor(applicable, level("light")).jobs["type-design-analyzer"]);
  }
  const { jobs } = jobsFor({ ...docs, aspects: ["all"] }, level("light"));
  assert.ok(jobs["comment-analyzer"]);
  assert.equal(jobs["type-design-analyzer"], undefined);
});

test("the error lists every inactive request once, even for a shared reviewer", () => {
  const plan = {
    aspects: ["lean", "removal", "types"],
    emphasizedDimensions: ["types"],
    applicability: applicability([]),
  };
  assert.throws(
    () => jobsFor(plan),
    /Inactive requested dimensions: removal, types\./,
  );
});

/** @param {import("node:test").TestContext} t @param {{depth?: string, risky?: boolean, origin?: boolean}} options */
function fixture(t, { depth, risky = false, origin = true } = {}) {
  const temp = fs.mkdtempSync(path.join(os.tmpdir(), "review-level-test-"));
  t.after(() => fs.rmSync(temp, { recursive: true, force: true }));
  const root = path.join(temp, "repo");
  fs.mkdirSync(root);
  /** @param {...string} args */
  const git = (...args) =>
    execFileSync("git", ["-C", root, "-c", "commit.gpgsign=false", ...args], {
      stdio: "pipe",
    });
  git("init", "-b", "main");
  git("config", "user.name", "Review Test");
  git("config", "user.email", "test@example.invalid");
  fs.writeFileSync(path.join(root, "greet.py"), "print('hello')\n");
  git("add", ".");
  git("commit", "-m", "Initial source");
  if (origin) git("update-ref", "refs/remotes/origin/main", "HEAD");
  git("branch", "base");
  fs.writeFileSync(path.join(root, "greet.py"), "print('hello there')\n");
  if (risky) {
    fs.mkdirSync(path.join(root, "auth"));
    fs.writeFileSync(path.join(root, "auth", "session.py"), "ttl = 5\n");
  }
  const plan = path.join(temp, "plan.json");
  fs.writeFileSync(
    plan,
    JSON.stringify({
      aspects: ["all"],
      ...(depth ? { depth } : {}),
      context: "greet.py changed; no PR metadata; no previous findings",
      applicability: applicability(["tests"]),
    }),
  );
  const run = path.join(temp, "run");
  /** @param {string} action @param {...string} args */
  const command = (action, ...args) =>
    spawnSync(process.execPath, [helper, action, run, ...args], {
      cwd: root,
      encoding: "utf8",
      timeout: 60000,
    });
  const started = command("init", "--plan", plan, "--base", "base");
  assert.equal(started.status, 0, started.stderr);
  return { temp, run, command, state: JSON.parse(started.stdout) };
}

test("init takes the level from the diff and only --depth raises it", (t) => {
  const light = fixture(t).state;
  assert.equal(light.level.level, "light");
  assert.equal(light.jobs["deslop-reviewer"], undefined);
  assert.equal(light.jobs["cleanup-reviewer"], undefined);
  assert.match(
    light.levelDisclosure,
    /^Review level: light, not a full review \(risk floor low\)\. Skipped: slop \(deslop-reviewer\), lean \(cleanup-reviewer\)/,
  );
  assert.match(
    fixture(t, { depth: "balanced" }).state.levelDisclosure,
    /balanced, not a full review \(risk floor low, raised by --depth balanced\)/,
  );
  for (const [options, reason] of /** @type {const} */ ([
    [{ depth: "full" }, /^--depth full$/],
    [{ risky: true }, /^risk floor high$/],
    [{ risky: true, depth: "balanced" }, /^risk floor high$/],
    [{ origin: false }, /^risk signals unavailable: .*risk policy/],
  ])) {
    const { state } = fixture(t, options);
    assert.equal(state.level.level, "full");
    assert.match(state.level.reason, reason);
    assert.equal(state.levelDisclosure, "");
    assert.ok(state.jobs["deslop-reviewer"] && state.jobs["cleanup-reviewer"]);
  }
});

test("a light report must disclose its level and cannot stand in for a full review", (t) => {
  const { temp, run, command, state } = fixture(t);
  const output = path.join(temp, "output.txt");
  fs.writeFileSync(output, "Completed: zero findings\n");
  const manifest = path.join(temp, "manifest.json");
  const jobs = Object.entries(state.jobs).map(([job, { agent }]) => ({
    job,
    status: "succeeded",
    output,
    ...(agent === "orchestrator" ? {} : { agentId: `host-${job}` }),
  }));
  /** @param {unknown} steps */
  const record = (steps) => {
    fs.writeFileSync(manifest, JSON.stringify(steps));
    assert.equal(command("record", "--manifest", manifest).status, 0);
  };
  const filterAt = jobs.findIndex(({ job }) => job === "filter");
  record(jobs.slice(0, filterAt));
  const findings = path.join(temp, "findings.json");
  const judgements = path.join(temp, "judgements.json");
  fs.writeFileSync(findings, "[]");
  fs.writeFileSync(judgements, '{"relevance": {}, "slop": {}}');
  const filter = command(
    "filter",
    "--findings",
    findings,
    "--judgements",
    judgements,
  );
  assert.equal(filter.status, 0, filter.stderr);
  record(jobs.slice(filterAt + 1));
  const status = JSON.parse(command("status").stdout);
  assert.equal(status.level.level, "light");
  assert.equal(status.levelDisclosure, state.levelDisclosure);

  const report = path.join(temp, "report.md");
  /** @param {string} top @param {string} [bottom] @param {string} [before] */
  const draft = (top, bottom = "", before = "") =>
    fs.writeFileSync(
      report,
      `${before}# PR Review Summary\n${top}\n${[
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
      ]
        .map((title) =>
          title === "Coverage Status"
            ? `## Coverage Status\nReview status: COMPLETE\nReview execution: ${run}\nReview run: ${state.runId}\n${status.receipt.lines.join("\n")}`
            : `## ${title}\n(0 found)`,
        )
        .join("\n")}\n${bottom}\n`,
    );
  const line = state.levelDisclosure;
  for (const [top, bottom, before] of [
    ["", ""],
    ["", line],
    ["", `# PR Review Summary\n${line}`],
    [`<!--\n${line}\n-->`, ""],
    [`<details>\n\n${line}\n\n</details>`, ""],
    [`Everything looks fine.\n${line}`, ""],
    [line, "", "Everything looks fine.\n\n"],
  ]) {
    draft(top, bottom, before);
    assert.match(
      command("seal", "--report", report).stderr,
      /must open with # PR Review Summary and state directly under it/,
    );
  }
  draft(`\n${line}\n`);
  assert.equal(command("seal", "--report", report).status, 0);
  /** @param {...string} args */
  const check = (...args) => command("check", "--report", report, ...args);
  assert.equal(check().status, 0);
  assert.equal(check("--aspects", "all", "--depth", "light").status, 0);
  assert.match(
    check("--aspects", "all").stderr,
    /Consumer requires level full/,
  );
  assert.match(
    check("--aspects", "all", "--depth", "balanced").stderr,
    /Consumer requires level balanced/,
  );
  assert.match(check("--depth", "none").stderr, /must be light, balanced/);
});
