// Decision: trackbed/docs/decisions/2026-09-08-review-execution-evidence.md
"use strict";
const { LEVELS, levelDisclosure } = require("./review-level.js");
const { requireFilteredListed } = require("./review-filter.js");
/**
 * @typedef {import("./review-execution.js").Ledger} Ledger
 * @typedef {import("./review-execution.js").Plan} Plan
 * @typedef {import("./review-execution.js").Transaction} Transaction
 * @typedef {import("./review-filter.js").FilterResult} FilterResult
 */
const CLOUD_REVIEWER = "requirements-reviewer";
const CLOUD_COVERAGE =
  "Security aspect: documented requirements only (Conductor Cloud). No security assessment performed.";

/** @param {Plan} plan @param {Ledger} ledger */
function receipt(plan, ledger) {
  const jobs = Object.values(ledger.jobs);
  const reviewers = jobs.filter((job) => job.kind === "reviewer");
  const stages = jobs.filter((job) => job.kind === "stage");
  const saved = reviewers.filter((job) => job.status === "succeeded").length;
  const completedStages = stages.filter(
    (job) => job.status === "succeeded",
  ).length;
  const boundary = ledger.resumedAt ?? 0;
  const launched = reviewers.filter(
    (job) => job.agentId && (job.started ?? 0) > boundary,
  ).length;
  const reused = reviewers.filter(
    (job) =>
      job.status === "succeeded" && (job.finished ?? Infinity) <= boundary,
  ).length;
  const resumed = ledger.resumedAt !== undefined;
  const cloud = Boolean(ledger.jobs[CLOUD_REVIEWER]);
  const security = cloud
    ? "requirements only (no security assessment)"
    : ledger.jobs["security-reviewer"]
      ? "security reviewer"
      : "security inactive";
  const scope =
    plan.aspects.join(",") + (plan.noCleanup ? " --no-cleanup" : "");
  const lines = [
    "Execution evidence: self-attested; validated locally",
    `Review coverage: ${ledger.level?.level ?? "full"} | ${scope} | ${security} | ${launched} launched, ${reused} reused | ${saved}/${reviewers.length} results, ${completedStages}/${stages.length} stages`,
  ];
  if (cloud) lines.push(CLOUD_COVERAGE);
  if (resumed)
    lines.push(
      `Review resumed: ${reused} of ${reviewers.length} agent results reused from run ${ledger.runId}`,
    );
  return {
    launched,
    reused,
    required: reviewers.length,
    saved,
    completedStages,
    resumed,
    lines: jobs.every((job) => job.status === "succeeded") ? lines : [],
  };
}

/** Inside a code span even a backslash before the closing run is literal.
 * @param {string[]} source @param {number} row @param {number} offset @param {string} ticks */
function spanEnd(source, row, offset, ticks) {
  const runs = /`+/g;
  runs.lastIndex = offset;
  for (let i = row; i < source.length; i++) {
    const line = source[i];
    if (
      i !== row &&
      /^(?:\s*$| {0,3}(?:#{1,6}(?:\s|$)|`{3,}|~{3,}))/.test(line)
    )
      break;
    let match;
    while ((match = runs.exec(line))) {
      if (match[0] === ticks) return { row: i, offset: runs.lastIndex };
    }
  }
  return null;
}

/** Ignore examples and hidden comments when validating report fields.
 * @param {string} report */
function visibleLines(report) {
  const lines = [];
  let inComment = false;
  let fence = "";
  const source = report.split(/\r?\n/);
  for (let row = 0; row < source.length; row++) {
    let line = source[row];
    if (fence) {
      const marker = line.match(/^ {0,3}(`+|~+)\s*$/)?.[1];
      if (marker?.startsWith(fence)) fence = "";
      continue;
    }
    if (!inComment) {
      fence = line.match(/^ {0,3}(`{3,}|~{3,})/)?.[1] ?? "";
      if (fence) continue;
    }
    let visible = "";
    let start = 0;
    const tokens = /\\[\\`]|`+|<!--|-->/g;
    let match;
    while ((match = tokens.exec(line))) {
      const token = match[0];
      if (inComment) {
        if (token === "-->") {
          inComment = false;
          start = tokens.lastIndex;
        }
      } else if (token === "<!--") {
        visible += line.slice(start, match.index);
        inComment = true;
      } else if (token.startsWith("`")) {
        const end = spanEnd(source, row, tokens.lastIndex, token);
        if (!end) continue;
        // Keep inline formatting, but never emit a code example as separate fields.
        if (end.row !== row) {
          visible += line.slice(start, match.index) + "`…`";
          row = end.row;
          line = source[row];
          start = end.offset;
        }
        tokens.lastIndex = end.offset;
      }
    }
    if (!inComment) visible += line.slice(start);
    if (visible || !line) lines.push(visible.trimEnd());
  }
  return lines;
}

/** @param {string[]} lines @param {string} title */
function section(lines, title) {
  const start = lines.findIndex(
    (line) => line === "## " + title || line.startsWith("## " + title + " ("),
  );
  if (start < 0) throw new Error("Missing report section: " + title);
  const rest = lines.slice(start + 1);
  const end = rest.findIndex((line) => /^ {0,3}#{1,2}(?:\s|$)/.test(line));
  return end < 0 ? rest : rest.slice(0, end);
}

/** The template puts the ID directly below the finding's top-level bullet.
 * @param {string[]} lines */
function findingIds(lines) {
  const ids = [];
  for (const [index, line] of lines.entries()) {
    const id = line.match(/^ {2}- Finding ID: (\S+)$/)?.[1];
    if (!id) continue;
    if (!/^- (?!Finding ID:)\S/.test(lines[index - 1] ?? ""))
      throw new Error("Finding ID without a finding: " + id);
    ids.push(id);
  }
  return ids;
}

/** @param {string[]} lines @param {FilterResult} filter */
function checkDispositions(lines, filter) {
  requireFilteredListed(lines.join("\n"), filter);
  const active = ["Critical Issues", "Important Issues", "Suggestions"].flatMap(
    (title) => findingIds(section(lines, title)),
  );
  const pending = new Set(filter.kept.map((f) => f.id));
  for (const line of section(lines, "Relevance Filter")) {
    if (!line.startsWith("- Filter disposition:")) continue;
    const match = line.match(/^- Filter disposition: (.+?) -> (.+)$/);
    if (!match || !pending.delete(match[1]))
      throw new Error("Unknown or duplicate filter disposition: " + line);
    const target = match[2];
    if (
      !/^(addressed|settled|policy|refuted|redundant): \S/.test(target) &&
      active.filter((id) => id === target).length !== 1
    )
      throw new Error("Missing or ambiguous final finding for " + match[1]);
  }
  if (pending.size)
    throw new Error("Missing filter disposition: " + [...pending].join(", "));
}

/** @param {string} report @param {Transaction} transaction @param {FilterResult} filter */
function checkReport(report, { requestedDirectory, plan, ledger }, filter) {
  const lines = visibleLines(report);
  for (const title of [
    "Previous Review Context",
    "Auto-resolution Readiness",
    "Slop Warnings",
    "Filtered (Pre-existing/Out-of-scope)",
    "Filtered (Previously Addressed)",
    "Strengths",
    "Approval Standard",
    "Recommended Action",
  ])
    section(lines, title);
  const reduced = levelDisclosure(ledger.coverage, ledger.level);
  const [title, first] = report
    .split(/\r?\n/)
    .map((line) => line.trimEnd())
    .filter(Boolean);
  if (reduced && !(title === "# PR Review Summary" && first === reduced))
    throw new Error(
      `Report must open with # PR Review Summary and state directly under it as plain text: ${reduced}`,
    );
  const proof = receipt(plan, ledger);
  if (proof.launched + proof.reused !== proof.required)
    throw new Error("Reviewer counts do not cover the required roster");
  const coverage = section(lines, "Coverage Status");
  const fields = [
    "Review status: COMPLETE",
    `Review execution: ${requestedDirectory}`,
    `Review run: ${ledger.runId}`,
    ...proof.lines,
  ];
  const rawLines = report.split(/\r?\n/);
  for (const prefix of [
    "Review status:",
    "Review execution:",
    "Review run:",
    "Execution evidence:",
    "Review coverage:",
    "Security aspect:",
    "Review resumed:",
  ]) {
    const expected = fields.find((line) => line.startsWith(prefix));
    const count = rawLines.filter((line) => line.startsWith(prefix)).length;
    if (expected ? count !== 1 || !coverage.includes(expected) : count !== 0)
      throw new Error(
        expected
          ? "Report must state once under ## Coverage Status as plain text: " +
              expected
          : "Unexpected report field: " + prefix,
      );
  }
  checkDispositions(lines, filter);
}

/** @param {Plan} plan */
function planInputs(plan) {
  return {
    aspects: plan.aspects,
    noCleanup: plan.noCleanup ?? false,
    depth: plan.depth ?? null,
    emphasizedDimensions: plan.emphasizedDimensions ?? [],
    resume: plan.resume ?? null,
  };
}

/** @param {Plan} plan */
function resumeInputs(plan) {
  const key = plan.resume;
  const fields = [
    "prContext",
    "requirements",
    "previousReview",
    "subagentModel",
    "arguments",
  ];
  if (
    !key ||
    typeof key !== "object" ||
    !fields.every((field) => {
      const value = Reflect.get(key, field);
      return (
        typeof value === "string" && (field === "arguments" || value.trim())
      );
    })
  )
    throw new Error("Missing resume inputs");
  return planInputs(plan);
}

/** @param {Plan} plan @param {Ledger} ledger @param {boolean} scopeFresh */
function statusSummary(plan, ledger, scopeFresh) {
  return {
    runId: ledger.runId,
    root: ledger.root,
    base: ledger.base,
    created: ledger.created ?? null,
    sealed: Boolean(ledger.reportHash),
    scopeFresh,
    ...planInputs(plan),
    level: ledger.level ?? null,
    levelDisclosure: levelDisclosure(ledger.coverage, ledger.level),
    receipt: receipt(plan, ledger),
    coverage: ledger.coverage,
    jobs: Object.fromEntries(
      Object.entries(ledger.jobs).map(([id, job]) => [
        id,
        {
          status: job.status,
          ...(job.agentId ? { agentId: job.agentId } : {}),
          interrupted: job.interrupted?.length ?? 0,
        },
      ]),
    ),
  };
}

/** @param {Transaction} transaction */
function complete({ ledger, plan }) {
  return JSON.stringify({
    status: "COMPLETE",
    runId: ledger.runId,
    evidence: ledger.evidence,
    receipt: receipt(plan, ledger),
    base: ledger.base,
    noCleanup: plan.noCleanup ?? false,
    scope: ledger.scope,
    coverage: ledger.coverage,
    jobs: ledger.jobs,
  });
}

/** @param {Plan} plan @param {Ledger} ledger @param {Record<string,string>} options */
function checkConsumer(plan, ledger, options) {
  if (
    options.aspects !== undefined &&
    plan.aspects.join(",") !== options.aspects
  )
    throw new Error("Review aspect scope does not match consumer requirement");
  if (options.launched !== undefined || options.reused !== undefined) {
    const proof = receipt(plan, ledger);
    if (
      options.launched !== String(proof.launched) ||
      options.reused !== (proof.resumed ? String(proof.reused) : undefined)
    )
      throw new Error(
        "Producer launch or reuse summary does not match the receipt",
      );
  }
  const accepted = options.depth ?? (options.aspects ? "full" : "light");
  if (!LEVELS.includes(accepted))
    throw new Error("check --depth must be light, balanced, or full");
  const reduced = levelDisclosure(ledger.coverage, ledger.level);
  if (
    reduced &&
    LEVELS.indexOf(ledger.level?.level ?? "full") < LEVELS.indexOf(accepted)
  )
    throw new Error(`Consumer requires level ${accepted}. ${reduced}`);
}
module.exports = {
  CLOUD_REVIEWER,
  receipt,
  checkReport,
  complete,
  statusSummary,
  resumeInputs,
  checkConsumer,
};
