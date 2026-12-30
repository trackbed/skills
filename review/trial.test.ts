import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import {
  mkdtempSync,
  readFileSync,
  rmSync,
  statSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { replayTrial, scoreTrial } from "./trial.ts";

function example(name: string) {
  return JSON.parse(
    readFileSync(new URL(`examples/${name}.json`, import.meta.url), "utf8"),
  );
}

function snapshots() {
  return Array.from({ length: 20 }, (_, i) => ({
    ...example(
      i < 7 || (i >= 10 && i < 13)
        ? "checkout"
        : i === 9
          ? "incomplete"
          : "clean",
    ),
    head: `revision-${i}`,
  }));
}

function grades(runs: Awaited<ReturnType<typeof replayTrial>>) {
  return runs.map(({ head, findings, gradeKey }, i) => ({
    gradeKey,
    head,
    kind: i < 10 ? "regression" : "control",
    ...(i < 10 && { caughtBy: findings.at(0)?.id ?? null }),
    ...(i === 0 || i === 9 ? { priorCaught: false } : {}),
    ratings: Object.fromEntries(
      findings.map(({ id }) => [id, i < 7 || i === 10]),
    ),
  }));
}

test("two fixed replays agree with hand totals, including uncovered cases", async () => {
  const runs = await replayTrial(snapshots());
  const key = { cases: grades(runs).reverse() };
  for (const batch of [runs, await replayTrial(snapshots())]) {
    const report = scoreTrial(batch, key);
    assert.equal(report.detection, "7/10");
    assert.equal(report.missed, 3);
    assert.equal(report.falseReports, 3);
    assert.equal(report.proposed, 10);
    assert.equal(report.useful, 8);
    assert.equal(report.usefulness, "80%");
    assert.equal(report.costPerUsefulUsd, "unknown");
    assert.equal(report.incomplete, 1);
    assert.equal(report.meetsTargets, false);
    assert.deepEqual(report.priorMisses, ["revision-0", "revision-9"]);
    assert.equal(report.cases[9].outcome, "missed");
    assert.ok(report.cases[9].gaps.includes("source"));
    assert.equal(report.cases[0].model, "checkout-simulator-v1");
    assert.ok(report.cases[0].guidance);
    assert.equal(
      report.durationMs,
      batch.reduce((n, r) => n + r.run.durationMs, 0),
    );
    assert.equal(
      scoreTrial(batch, { ...key, costUsd: 4 }).costPerUsefulUsd,
      0.5,
    );
  }
});

test("a finding must match the defect, and missing ratings never pass", async () => {
  const inputs = snapshots();
  inputs[9] = { ...example("clean"), head: inputs[9].head };
  const runs = await replayTrial(inputs);
  const cases = grades(runs);
  assert.equal(scoreTrial(runs, { cases }).meetsTargets, true);
  const id = runs[0].findings[0].id;
  cases[0].ratings[id] = false;
  assert.equal(scoreTrial(runs, { cases }).meetsTargets, false);
  cases[0].ratings[id] = true;
  cases[0].caughtBy = null;
  assert.equal(scoreTrial(runs, { cases }).meetsTargets, false);
  assert.equal(scoreTrial(runs, { cases }).detection, "6/10");
  cases[0].caughtBy = runs[0].findings[0].id;
  cases[11].ratings = {};
  const report = scoreTrial(runs, { cases, costUsd: 5 });
  assert.equal(report.unrated, 1);
  assert.equal(report.proposed, 10);
  assert.equal(report.usefulness, "unknown");
  assert.equal(report.meetsTargets, false);
  assert.equal(report.costPerUsefulUsd, "unknown");
  const empty = await replayTrial(
    snapshots().map(({ head }) => ({ ...example("clean"), head })),
  );
  const none = scoreTrial(empty, { cases: grades(empty), costUsd: 0 });
  assert.equal(none.usefulness, "unknown");
  assert.equal(none.costPerUsefulUsd, "unknown");
  assert.equal(none.meetsTargets, false);
});

test("reject mismatched trials, stale grades and malformed measurements", async () => {
  const inputs = snapshots();
  const runs = await replayTrial(inputs);
  const cases = grades(runs);
  await assert.rejects(replayTrial(inputs.slice(1)), /20/);
  await assert.rejects(replayTrial(inputs.fill(inputs[0])), /duplicate/i);
  assert.throws(() => scoreTrial(runs, { cases: cases.slice(1) }));
  assert.throws(() => scoreTrial(runs, { cases, costUsd: -1 }));
  assert.throws(() =>
    scoreTrial(runs, {
      cases: cases.map((c) => ({ ...c, kind: "regression", caughtBy: null })),
    }),
  );
  assert.throws(() =>
    scoreTrial(runs, {
      cases: cases.map((c) => ({ ...c, ratings: { stale: true } })),
    }),
  );
  assert.throws(() => scoreTrial([...runs.slice(1), runs[1]], { cases }));
  cases[0].caughtBy = "stale";
  assert.throws(
    () => scoreTrial(runs, { cases }),
    /Case 1: Expected a matched finding/,
  );
});

test("score the saved CLI output without rerunning the reviewer", (t) => {
  const dir = mkdtempSync(join(tmpdir(), "review-trial-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const cli = fileURLToPath(new URL("trial.ts", import.meta.url));
  function run(...args: string[]) {
    return execFileSync(process.execPath, [cli, ...args], {
      cwd: dir,
      env: {},
      encoding: "utf8",
    });
  }
  writeFileSync(join(dir, "changes.json"), JSON.stringify(snapshots()));
  const results = run("replay", "changes.json");
  writeFileSync(join(dir, "runs.json"), results);
  writeFileSync(
    join(dir, "grades.json"),
    JSON.stringify({ cases: grades(JSON.parse(results)) }),
  );
  const report = JSON.parse(run("score", "runs.json", "grades.json"));
  assert.equal(report.detection, "7/10");
  assert.equal(report.usefulness, "80%");
  assert.equal(report.costUsd, "unknown");
});

test("grades cannot follow a stable finding ID to a different change or fix", async () => {
  const runs = await replayTrial(snapshots());
  const key = { cases: grades(runs) };
  for (const field of ["mergeBase", "target"] as const) {
    const changed = structuredClone(runs);
    changed[0][field] += "-changed";
    assert.throws(() => scoreTrial(changed, key), /Grade does not match/);
  }
  runs[0].findings[0].suggestedFix += " changed";
  assert.throws(() => scoreTrial(runs, key), /Grade does not match/);
});

test("paid CLI resumes only the unsaved suffix of a matching private checkpoint", (t) => {
  const cwd = mkdtempSync(join(tmpdir(), "trial-resume-"));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  const inputs = snapshots().map(({ head }) => ({ ...example("clean"), head }));
  const file = join(cwd, "snapshots.json");
  writeFileSync(file, JSON.stringify(inputs));
  // Stop the process during the second review. A mocked provider error
  // still counts as a saved, incomplete result.
  writeFileSync(
    join(cwd, "mock.mjs"),
    `
    let calls = 0;
    globalThis.fetch = async () => {
      if (++calls > Number(process.env.LIMIT)) process.exit(17);
      return new Response("", {status:503});
    };
  `,
  );
  const cli = fileURLToPath(new URL("trial.ts", import.meta.url));
  function run(limit: number, ...flags: string[]) {
    return execFileSync(
      process.execPath,
      ["--import", "./mock.mjs", cli, "replay", file, "--openai", ...flags],
      {
        cwd,
        env: { OPENAI_API_KEY: "fake", LIMIT: String(limit) },
        encoding: "utf8",
        stdio: "pipe",
      },
    );
  }
  assert.throws(() => run(1), { status: 17 });
  const path = file + ".checkpoint";
  assert.equal(statSync(path).mode & 0o077, 0);
  const saved = JSON.parse(readFileSync(path, "utf8")).results;
  assert.equal(saved.length, 1);
  assert.throws(() => run(0), /EEXIST/);
  const results = JSON.parse(run(19, "--resume"));
  assert.equal(results.length, 20);
  assert.deepEqual(results[0], saved[0]);
  assert.deepEqual(results[0].coverage.gaps, ["provider"]);
  assert.deepEqual(JSON.parse(run(0, "--resume")), results);
  writeFileSync(file, JSON.stringify(inputs.reverse()));
  assert.throws(() => run(0, "--resume"), /Checkpoint does not match/);
});
