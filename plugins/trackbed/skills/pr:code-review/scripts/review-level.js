// Decision: trackbed/docs/decisions/2026-12-22-risk-scaled-code-review.md
/* Which reviewers a default review leaves out at each risk level. Only the risk floor or a request can set the level. */
"use strict";
const path = require("node:path");
const { spawnSync } = require("node:child_process");

/**
 * @typedef {{level: string, floor: string | null, signals: string[], reason: string}} ReviewLevel
 * @typedef {{active: boolean, reason: string, reviewers: string[], skippedByLevel?: true}} Coverage
 */
const LEVELS = ["light", "balanced", "full"];
const BALANCED_SKIPS = ["slop", "lean", "refactor", "simplify"];
/** @type {Record<string, string[]>} */
const SKIPS = {
  light: [...BALANCED_SKIPS, "types", "architecture"],
  balanced: BALANCED_SKIPS,
  full: [],
};

/** @param {string} reason @returns {ReviewLevel} */
const fullLevel = (reason) => ({
  level: "full",
  floor: null,
  signals: [],
  reason,
});

/** @param {unknown} depth */
function validDepth(depth) {
  return depth === undefined || depth === "balanced" || depth === "full";
}

/**
 * Choose the level once, at init. `depth` can only raise it, and a failed measurement means full.
 * @param {{aspects: string[], depth?: string}} plan @param {string} root @param {string} base @returns {ReviewLevel}
 */
function chooseLevel(plan, root, base) {
  if (!plan.aspects.includes("all")) return fullLevel("explicit aspect filter");
  if (plan.depth === "full") return fullLevel("--depth full");
  const result = spawnSync(
    "python3",
    ["-I", path.join(__dirname, "review-level.py"), "--base", base],
    { cwd: root, encoding: "utf8" },
  );
  if (result.status !== 0) {
    const detail = result.error?.message ?? result.stderr.trim();
    return fullLevel(`risk signals unavailable: ${detail}`);
  }
  const { level, floor, signals } = JSON.parse(result.stdout);
  if (!LEVELS.includes(level)) return fullLevel(`unknown level: ${level}`);
  if (plan.depth && LEVELS.indexOf(plan.depth) > LEVELS.indexOf(level))
    return {
      level: plan.depth,
      floor,
      signals,
      reason: `risk floor ${floor}, raised by --depth ${plan.depth}`,
    };
  return { level, floor, signals, reason: `risk floor ${floor}` };
}

/**
 * A ledger from before levels existed ran every applicable reviewer. A dimension the user named is never skipped.
 * @param {string} dimension
 * @param {{aspects: string[], emphasizedDimensions?: string[]}} plan @param {ReviewLevel | undefined} level
 */
function skippedAtLevel(dimension, plan, level) {
  return (
    level !== undefined &&
    plan.aspects.includes("all") &&
    SKIPS[level.level].includes(dimension) &&
    !plan.aspects.includes(dimension) &&
    !(plan.emphasizedDimensions ?? []).includes(dimension)
  );
}

/**
 * The line a report must carry when the level left out an applicable reviewer, or "" when nothing was left out.
 * @param {Record<string, Coverage>} coverage @param {ReviewLevel | undefined} level
 */
function levelDisclosure(coverage, level) {
  const skipped = Object.entries(coverage)
    .filter(([, entry]) => entry.skippedByLevel)
    .map(([dimension, entry]) => `${dimension} (${entry.reviewers[0]})`);
  if (!level || skipped.length === 0) return "";
  return `Review level: ${level.level}, not a full review (${level.reason}). Skipped: ${skipped.join(", ")}. Use --depth full to run every applicable reviewer.`;
}

module.exports = {
  LEVELS,
  chooseLevel,
  levelDisclosure,
  skippedAtLevel,
  validDepth,
};
