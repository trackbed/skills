// @ts-check
"use strict";

// With fewer runs than this, one stray result decides a check.
const MIN_RUNS_FOR_VERDICT = 3;
// A check counts as changed when its pass rate moves by more than this.
const CHANGE_THRESHOLD = 0.5;

/**
 * @typedef {{ passes: number, runs: number }} Tally
 * @typedef {{ arm: string, caseName: string, run: number, error: string }} RunError
 *
 * @typedef {Object} PluginEvalRun
 * @property {number | null} [costUsd]
 * @property {number | null} [judgeCostUsd]
 * @property {number | null} [durationSeconds]
 * @property {string | null} [error]
 * @property {boolean} [skippedPaidGraders]
 * @property {{ name: string, passed: boolean }[]} graders
 *
 * @typedef {Object} PluginEvalResult
 * @property {{ name: string, arms: { with: PluginEvalRun[] } }[]} cases
 * @property {boolean} [partial]
 * @property {string | null} [partialReason]
 *
 * @typedef {Object} ArmSummary
 * @property {Map<string, Map<string, Tally>>} cases Check tallies by case name.
 * @property {number | null} costPerRun
 * @property {number | null} secondsPerRun
 * @property {number} runCount
 * @property {RunError[]} errors
 * @property {string | null} partialReason
 *
 * @typedef {"improved" | "regressed" | "unchanged" | "not-compared"} CheckStatus
 * @typedef {Object} CheckRow
 * @property {string} caseName
 * @property {string} check
 * @property {Tally | null} base
 * @property {Tally | null} candidate
 * @property {CheckStatus} status
 * @property {boolean} unstable
 *
 * @typedef {"better" | "worse" | "mixed" | "no-difference" | "incomplete"} Verdict
 * @typedef {Object} Comparison
 * @property {Verdict} verdict
 * @property {string | null} incompleteReason
 * @property {CheckRow[]} rows
 * @property {{ base: Tally, candidate: Tally }} totals Over compared checks only.
 * @property {ArmSummary} base
 * @property {ArmSummary} candidate
 */

/** @param {number[]} values */
function mean(values) {
  return values.length
    ? values.reduce((sum, value) => sum + value, 0) / values.length
    : null;
}

/**
 * Tallies every check of one version from a `claude plugin eval` result.
 * A run that ended on an API error has no grader results, and a run whose
 * judge graders were skipped at the cost ceiling is not comparable, so neither
 * counts toward a check.
 *
 * @param {string} arm
 * @param {PluginEvalResult} result
 * @returns {ArmSummary}
 */
function summarizeArm(arm, result) {
  /** @type {Map<string, Map<string, Tally>>} */
  const cases = new Map();
  /** @type {number[]} */
  const costs = [];
  /** @type {number[]} */
  const seconds = [];
  /** @type {RunError[]} */
  const errors = [];
  let runCount = 0;
  for (const entry of result.cases) {
    /** @type {Map<string, Tally>} */
    const checks = new Map();
    entry.arms.with.forEach((run, index) => {
      runCount += 1;
      if (typeof run.costUsd === "number")
        costs.push(run.costUsd + (run.judgeCostUsd || 0));
      if (typeof run.durationSeconds === "number")
        seconds.push(run.durationSeconds);
      if (run.error)
        errors.push({
          arm,
          caseName: entry.name,
          run: index + 1,
          error: run.error,
        });
      if (run.skippedPaidGraders) return;
      for (const grader of run.graders) {
        const tally = checks.get(grader.name) || { passes: 0, runs: 0 };
        tally.runs += 1;
        if (grader.passed) tally.passes += 1;
        checks.set(grader.name, tally);
      }
    });
    cases.set(entry.name, checks);
  }
  return {
    cases,
    costPerRun: mean(costs),
    secondsPerRun: mean(seconds),
    runCount,
    errors,
    partialReason: result.partial
      ? result.partialReason || "stopped early"
      : null,
  };
}

/** @param {Tally} tally */
function isUnstable(tally) {
  return tally.passes > 0 && tally.passes < tally.runs;
}

/**
 * @param {PluginEvalResult} baseResult
 * @param {PluginEvalResult} candidateResult
 * @returns {Comparison}
 */
function compareResults(baseResult, candidateResult) {
  const base = summarizeArm("base", baseResult);
  const candidate = summarizeArm("candidate", candidateResult);
  /** @type {CheckRow[]} */
  const rows = [];
  const totals = {
    base: { passes: 0, runs: 0 },
    candidate: { passes: 0, runs: 0 },
  };
  const caseNames = new Set([...candidate.cases.keys(), ...base.cases.keys()]);
  for (const caseName of caseNames) {
    const baseChecks = base.cases.get(caseName) || new Map();
    const candidateChecks = candidate.cases.get(caseName) || new Map();
    const checkNames = new Set([
      ...candidateChecks.keys(),
      ...baseChecks.keys(),
    ]);
    for (const check of checkNames) {
      const before = baseChecks.get(check) || null;
      const after = candidateChecks.get(check) || null;
      /** @type {CheckStatus} */
      let status = "not-compared";
      if (
        before &&
        after &&
        before.runs >= MIN_RUNS_FOR_VERDICT &&
        after.runs >= MIN_RUNS_FOR_VERDICT
      ) {
        const change = after.passes / after.runs - before.passes / before.runs;
        status =
          change > CHANGE_THRESHOLD
            ? "improved"
            : change < -CHANGE_THRESHOLD
              ? "regressed"
              : "unchanged";
        totals.base.passes += before.passes;
        totals.base.runs += before.runs;
        totals.candidate.passes += after.passes;
        totals.candidate.runs += after.runs;
      }
      rows.push({
        caseName,
        check,
        base: before,
        candidate: after,
        status,
        unstable:
          (before !== null && isUnstable(before)) ||
          (after !== null && isUnstable(after)),
      });
    }
  }
  const improved = rows.filter((row) => row.status === "improved").length;
  const regressed = rows.filter((row) => row.status === "regressed").length;
  const partial = base.partialReason || candidate.partialReason;
  /** @type {Verdict} */
  let verdict = "no-difference";
  /** @type {string | null} */
  let incompleteReason = null;
  if (partial) {
    verdict = "incomplete";
    incompleteReason = `a run stopped early (${partial})`;
  } else if (!totals.base.runs) {
    verdict = "incomplete";
    incompleteReason = `no check has ${MIN_RUNS_FOR_VERDICT} graded runs on both versions`;
  } else if (improved && regressed) verdict = "mixed";
  else if (improved) verdict = "better";
  else if (regressed) verdict = "worse";
  return { verdict, incompleteReason, rows, totals, base, candidate };
}

module.exports = { MIN_RUNS_FOR_VERDICT, compareResults, summarizeArm };
