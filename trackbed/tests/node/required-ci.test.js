"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const test = require("node:test");
const YAML = require("yaml");

const workflow = YAML.parse(
  fs.readFileSync(
    path.resolve(__dirname, "../../../.github/workflows/tests.yml"),
    "utf8",
  ),
);
/** @type {{needs: string[], if: string, steps: {env?: Record<string, string>, run: string}[]}} */
const aggregate = workflow.jobs["hooks-required"];
const required = [
  "hooks",
  "walkthrough-browser-smoke",
  "lint",
  "python38-compatibility",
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

test("hook CI runs the full unit suites through coverage only", () => {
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
      ["make -C trackbed coverage", "matrix.bash != 'modern'"],
      ["make -C trackbed test-bats", undefined],
    ],
  );
});
