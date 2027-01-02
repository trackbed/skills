"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { execFileSync, spawnSync } = require("node:child_process");
const helper = path.resolve(
  __dirname,
  "../../skills/pr:code-review/scripts/review-execution.js",
);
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
  /** @type {{aspects: string[], context: string, resume: Record<string,string>, applicability: Record<string, {applicable: boolean, reason: string}>}} */
  const plan = {
    aspects,
    ...options,
    resume: {
      prContext: "pr",
      previousReview: "none",
      requirements: "none",
      subagentModel: "inherit",
      arguments: "",
    },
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
    ok(
      "finish",
      "--job",
      id,
      "--status",
      status,
      "--output",
      output,
      ...(job.agent === "orchestrator" ? [] : ["--agent-id", "host-" + id]),
    );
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
    const proof = JSON.parse(ok("status").stdout).receipt;
    const fields = [
      "Review status: COMPLETE",
      "Review execution: " + run,
      "Review run: " + ledger().runId,
      ...proof.lines,
    ].join("\n");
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
      `# PR Review Summary\n${sections.map((title) => `## ${title}\n${title === "Coverage Status" ? fields : "(0 found)"}`).join("\n")}\n`,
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
    resume: () => ok("resume", "--plan", planFile, "--base", "base"),
    finish,
    filter,
    filterArgs,
    complete,
    draft,
    report,
    git,
  };
}

/** @param {ReturnType<typeof fixture>} f */
function status(f) {
  return JSON.parse(f.ok("status").stdout);
}
/** @param {ReturnType<typeof fixture>} f @param {string} name @param {string} text */
function saveOutput(f, name, text) {
  const file = path.join(f.temp, `${name}.txt`);
  fs.writeFileSync(file, text);
  return file;
}

module.exports = { fixture, helper, saveOutput, status };
