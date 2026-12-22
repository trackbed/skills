"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const test = require("node:test");
const YAML = require("yaml");

/** @param {string} name */
function readWorkflow(name) {
  return YAML.parse(
    fs.readFileSync(
      path.resolve(__dirname, "../../../.github/workflows", name),
      "utf8",
    ),
  );
}

const workflow = readWorkflow("tests.yml");
/** @type {{needs: string[], if: string, steps: {env?: Record<string, string>, run: string}[]}} */
const aggregate = workflow.jobs["hooks-required"];
const required = [
  "hooks",
  "walkthrough-browser-smoke",
  "lint",
  "python38-compatibility",
  "docs-site",
];
const statuses = ["failure", "cancelled", "skipped"];

/**
 * Runs the aggregate's shell with fake dependency results, passed the way
 * GitHub Actions passes `toJSON(needs)`.
 * @param {Record<string, string>} results
 */
function runAggregate(results) {
  const needs = Object.fromEntries(
    Object.entries(results).map(([job, result]) => [
      job,
      { result, outputs: {} },
    ]),
  );
  const env = { ...process.env };
  for (const step of aggregate.steps) {
    for (const [name, value] of Object.entries(step.env ?? {})) {
      assert.equal(value, "${{ toJSON(needs) }}");
      env[name] = JSON.stringify(needs, null, 2);
    }
  }
  const script = aggregate.steps.map((step) => step.run).join("\n");
  assert.ok(
    !script.includes("${{"),
    "dependency results must reach the shell through toJSON(needs)",
  );
  return spawnSync("bash", ["-e", "-c", script], { encoding: "utf8", env });
}

/**
 * @param {string[]} jobs
 * @param {Record<string, string>} [overrides]
 */
function resultsFor(jobs, overrides = {}) {
  return {
    ...Object.fromEntries(jobs.map((job) => [job, "success"])),
    ...overrides,
  };
}

test("required CI aggregate depends on the required jobs", () => {
  for (const job of required) {
    assert.ok(aggregate.needs.includes(job), `${job} must be in needs`);
  }
  assert.equal(aggregate.if, "${{ always() }}");
});

test("required CI aggregate accepts successful jobs", () => {
  const result = runAggregate(resultsFor(aggregate.needs));
  assert.equal(result.status, 0, result.stdout + result.stderr);
});

for (const job of required) {
  for (const status of statuses) {
    test(`required CI aggregate rejects ${job} ${status}`, () => {
      const result = runAggregate(
        resultsFor(aggregate.needs, { [job]: status }),
      );
      assert.equal(result.status, 1, result.stdout + result.stderr);
      assert.match(result.stdout, new RegExp(`^${job}: ${status}$`, "m"));
    });
  }
}

test("required CI aggregate checks a job added only to needs", () => {
  const jobs = [...aggregate.needs, "newly-added-job"];
  assert.equal(runAggregate(resultsFor(jobs)).status, 0);
  for (const status of statuses) {
    const result = runAggregate(
      resultsFor(jobs, { "newly-added-job": status }),
    );
    assert.equal(result.status, 1, result.stdout + result.stderr);
    assert.match(
      result.stdout,
      new RegExp(`^newly-added-job: ${status}$`, "m"),
    );
  }
});

test("CI reuses local browser and compatibility entry points", () => {
  assert.ok(
    workflow.jobs["walkthrough-browser-smoke"].steps.some(
      (/** @type {{run?: string}} */ step) =>
        step.run === "make -C trackbed test-walkthrough-browser",
    ),
  );
  assert.ok(
    workflow.jobs["python38-compatibility"].steps.some(
      (/** @type {{run?: string}} */ step) =>
        step.run ===
        "make -C trackbed test-python38-compatibility PYTHON38=python3",
    ),
  );
});

test("the docs site build runs only as a required job", () => {
  assert.equal(workflow.jobs["docs-site"].uses, "./.github/workflows/site.yml");
  // A second trigger would build the site twice and report an optional check.
  assert.deepEqual(readWorkflow("site.yml").on, { workflow_call: null });
});

test("a push to main runs the hook tests on Ubuntu only", () => {
  assert.deepEqual(workflow.on, {
    pull_request: null,
    push: { branches: ["main"] },
  });
  const matrices = [
    ...workflow.jobs.hooks.strategy.matrix.include.matchAll(/'(\[.*?\])'/gs),
  ].map((match) => JSON.parse(match[1]));
  assert.equal(matrices.length, 2);
  const [push, pullRequest] = matrices;
  const systems = (/** @type {{os: string, bash: string}[]} */ matrix) =>
    matrix.map((entry) => `${entry.os} ${entry.bash}`);
  assert.deepEqual(systems(push), ["ubuntu-latest system"]);
  assert.deepEqual(systems(pullRequest), [
    "ubuntu-latest system",
    "ubuntu-latest system",
    "macos-latest system",
    "macos-latest modern",
  ]);
});

test("hook CI runs the unit suites once per system, with coverage on Linux", () => {
  assert.deepEqual(
    workflow.jobs.hooks.steps
      .filter((/** @type {{run?: string}} */ step) =>
        /\bmake -C trackbed\b/.test(step.run ?? ""),
      )
      .map((/** @type {{run: string, if?: string}} */ step) => [
        step.run,
        step.if,
      ]),
    [
      ["time make -C trackbed test-smoke", "matrix.bash != 'modern'"],
      ["make -C trackbed coverage", "runner.os == 'Linux'"],
      [
        "make -C trackbed test-node test-python",
        "runner.os == 'macOS' && matrix.bash != 'modern'",
      ],
      ["make -C trackbed test-bats", undefined],
    ],
  );
});
