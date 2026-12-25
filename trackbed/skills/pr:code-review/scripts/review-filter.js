// Decision: trackbed/docs/decisions/2026-12-24-single-review-filter-step.md
/* Sorts findings by whether they cite a changed line, then checks the judgements made about the rest. */
"use strict";
const { execFileSync } = require("node:child_process");
const path = require("node:path");

/**
 * @typedef {{id: string, location: string | string[], reviewer: string, summary: string}} Finding
 * @typedef {{verdict: string, category?: string, reason?: string, evidence?: string}} Relevance
 * @typedef {{relevance: Record<string, Relevance>, slop: Record<string, string>}} Judgements
 * @typedef {{all: boolean, ranges: [number, number][]}} FileChange
 * @typedef {Finding & {why: string}} Sorted
 * @typedef {Finding & {why: string, category: string, evidence: string}} Filtered
 * @typedef {{passed: Sorted[], judge: Sorted[]}} Sorting
 * @typedef {{kept: (Sorted & {slop?: string})[], filtered: Filtered[],
 * counts: {passed: number, judged: number, filtered: number, slopWarnings: number}}} FilterResult
 */
// Findings about the change as a whole have no line to compare.
const WHOLE_CHANGE = ["PR description", "review-scope"];
const CATEGORIES = ["pre-existing", "out-of-scope"];
const NO_SLOP = "none";

/** @param {unknown} condition @param {string} message @returns {asserts condition} */
function requireValue(condition, message) {
  if (!condition) throw new Error(message);
}
/** @param {unknown} value @returns {value is string} */
const isText = (value) => typeof value === "string" && value.trim() !== "";
/** @param {unknown} value @returns {value is Record<string, unknown>} */
const isRecord = (value) =>
  typeof value === "object" && value !== null && !Array.isArray(value);

/** Undo Git's C-style quoting of unusual path names. @param {string} name */
function unquote(name) {
  if (!name.startsWith('"')) return name.replace(/\t$/, "");
  return JSON.parse(
    name.replace(/\\(\\|[0-7]{3}|[av])/g, (match, code) => {
      if (code === "\\") return match;
      const value =
        code === "a" ? 7 : code === "v" ? 11 : Number.parseInt(code, 8);
      return `\\u${value.toString(16).padStart(4, "0")}`;
    }),
  );
}

/**
 * New-side line ranges of a zero-context diff. Hunk bodies are skipped by count, so a changed line that looks like a
 * diff header is never read as one.
 * @param {string} diff @returns {Map<string, FileChange>}
 */
function changedLines(diff) {
  /** @type {Map<string, FileChange>} */
  const files = new Map();
  const lines = diff.split("\n");
  /** @type {FileChange | undefined} */
  let file;
  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    if (line.startsWith("diff --git ")) file = undefined;
    else if (line.startsWith("+++ ")) {
      const name = unquote(line.slice(4));
      if (name === "/dev/null") continue;
      file = { all: false, ranges: [] };
      files.set(name.slice(2), file);
    } else {
      const hunk = line.match(/^@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@/);
      if (!hunk) continue;
      const removed = Number(hunk[1] ?? 1);
      const start = Number(hunk[2]);
      const added = Number(hunk[3] ?? 1);
      if (file && added > 0) file.ranges.push([start, start + added - 1]);
      for (let left = removed + added; left > 0; i += 1)
        if (!lines[i + 1].startsWith("\\")) left -= 1;
    }
  }
  return files;
}

/**
 * The change under review: committed, staged, unstaged, and untracked. The three diffs a reviewer reads are collected
 * separately, because an edit undone by a later one is missing from the combined diff. The combined diff adds the
 * working-tree line numbers of earlier edits that later ones moved.
 * @param {string} root @param {string} base
 */
function scopeChanges(root, base) {
  /** @param {...string} args */
  const git = (...args) =>
    execFileSync("git", ["-C", root, ...args], {
      encoding: "utf8",
      maxBuffer: 256 * 1024 * 1024,
      env: { ...process.env, GIT_OPTIONAL_LOCKS: "0" },
    });
  const mergeBase = git("merge-base", base, "HEAD").trim();
  /** @type {Map<string, FileChange>} */
  const files = new Map();
  /** @param {string} names */
  const addNew = (names) => {
    for (const name of names.split("\0"))
      if (name) files.set(name, { all: true, ranges: [] });
  };
  for (const scope of [
    [mergeBase, "HEAD"],
    ["--cached", "HEAD"],
    [],
    [mergeBase],
  ]) {
    // --text gives line ranges for files Git treats as binary, such as a lockfile marked `-diff`.
    const changed = changedLines(
      git(
        "-c",
        "core.quotePath=false",
        "diff",
        "--diff-filter=a",
        "--text",
        "--unified=0",
        "--inter-hunk-context=0",
        "--find-renames",
        "--ignore-submodules=none",
        "--submodule=short",
        "--no-color",
        "--no-ext-diff",
        "--no-textconv",
        "--src-prefix=a/",
        "--dst-prefix=b/",
        ...scope,
        "--",
      ),
    );
    for (const [name, { ranges }] of changed) {
      const file = files.get(name);
      if (file) file.ranges.push(...ranges);
      else files.set(name, { all: false, ranges });
    }
    // New files are listed by name, because an empty one has no lines in the diff.
    addNew(
      git(
        "diff",
        "--diff-filter=A",
        "--name-only",
        "--find-renames",
        "--ignore-submodules=none",
        "-z",
        ...scope,
        "--",
      ),
    );
  }
  addNew(git("ls-files", "--others", "--exclude-standard", "-z"));
  return files;
}

/** @param {string} location @param {string} root */
function parseLocation(location, root) {
  const text = location.trim().replace(/^`(.*)`$/, "$1");
  const cited = text.match(/^(.+?):(\d+)(?:-(\d+))?$/);
  const name = cited ? cited[1] : text;
  const first = cited ? Number(cited[2]) : undefined;
  return {
    name: path.isAbsolute(name)
      ? path.relative(root, name)
      : path.posix.normalize(name),
    first,
    last: cited?.[3] ? Number(cited[3]) : first,
  };
}

/**
 * Whether one location is on a changed line, and why.
 * @param {string} location @param {Map<string, FileChange>} files @param {string} root
 */
function place(location, files, root) {
  if (WHOLE_CHANGE.includes(location.trim()))
    return { changed: true, why: "about the change as a whole" };
  const { name, first, last } = parseLocation(location, root);
  const file = files.get(name);
  if (!file) return { changed: false, why: `${name} has no added lines` };
  if (file.all) return { changed: true, why: "new file" };
  if (first === undefined || last === undefined)
    return { changed: false, why: "no line number" };
  return file.ranges.some(([start, end]) => first <= end && last >= start)
    ? { changed: true, why: "changed line" }
    : { changed: false, why: "unchanged line" };
}

/** @param {unknown} findings @returns {asserts findings is Finding[]} */
function requireFindings(findings) {
  requireValue(
    Array.isArray(findings),
    "Findings must be a JSON array; use [] when no reviewer reported one",
  );
  const ids = new Set();
  findings.forEach((finding, index) => {
    requireValue(
      isRecord(finding) &&
        isText(finding.id) &&
        isText(finding.reviewer) &&
        isText(finding.summary) &&
        (isText(finding.location) ||
          (Array.isArray(finding.location) &&
            finding.location.length > 0 &&
            finding.location.every(isText))),
      `Finding ${index} needs id, reviewer, summary, and location`,
    );
    requireValue(!ids.has(finding.id), `Duplicate finding: ${finding.id}`);
    ids.add(finding.id);
  });
}

/**
 * One changed location is enough to pass.
 * @param {unknown} findings @param {Map<string, FileChange>} files @param {string} root @returns {Sorting}
 */
function sortFindings(findings, files, root) {
  requireFindings(findings);
  /** @type {Sorting} */
  const sorting = { passed: [], judge: [] };
  for (const finding of findings) {
    const places = [finding.location]
      .flat()
      .map((location) => place(location, files, root));
    const changed = places.find((item) => item.changed);
    sorting[changed ? "passed" : "judge"].push({
      ...finding,
      why: (changed ?? places[0]).why,
    });
  }
  return sorting;
}

/** @param {Record<string, unknown>} given @param {Finding[]} expected @param {string} name */
function requireExactIds(given, expected, name) {
  const ids = expected.map((finding) => finding.id);
  const missing = ids.filter((id) => !Object.hasOwn(given, id));
  const extra = Object.keys(given).filter((id) => !ids.includes(id));
  requireValue(
    missing.length === 0,
    `Missing ${name} judgement: ${missing.join(", ")}`,
  );
  requireValue(
    extra.length === 0,
    `Unexpected ${name} judgement: ${extra.join(", ")}`,
  );
}

/** @param {Sorting} sorting @param {unknown} judgements @returns {FilterResult} */
function applyJudgements({ passed, judge }, judgements) {
  requireValue(
    isRecord(judgements) &&
      isRecord(judgements.relevance) &&
      isRecord(judgements.slop),
    "Judgements need relevance and slop objects",
  );
  const { relevance, slop } = /** @type {Judgements} */ (
    /** @type {unknown} */ (judgements)
  );
  requireExactIds(relevance, judge, "relevance");
  /** @type {FilterResult["kept"]} */
  const kept = [...passed];
  /** @type {Filtered[]} */
  const filtered = [];
  for (const finding of judge) {
    const { verdict, category, reason, evidence } = relevance[finding.id] ?? {};
    if (verdict === "keep") {
      kept.push({ ...finding, why: isText(reason) ? reason : finding.why });
      continue;
    }
    requireValue(
      verdict === "filter",
      `Verdict must be keep or filter: ${finding.id}`,
    );
    requireValue(
      category !== undefined &&
        CATEGORIES.includes(category) &&
        isText(reason) &&
        isText(evidence),
      `Filtering ${finding.id} needs category ${CATEGORIES.join("|")}, reason, and evidence; keep it when unsure`,
    );
    filtered.push({ ...finding, why: reason, category, evidence });
  }
  requireExactIds(slop, kept, "slop");
  let slopWarnings = 0;
  for (const [index, finding] of kept.entries()) {
    const warning = slop[finding.id];
    requireValue(
      isText(warning),
      `Slop judgement must be "${NO_SLOP}" or a warning: ${finding.id}`,
    );
    if (warning.trim() === NO_SLOP) continue;
    kept[index] = { ...finding, slop: warning };
    slopWarnings += 1;
  }
  return {
    kept,
    filtered,
    counts: {
      passed: passed.length,
      judged: judge.length,
      filtered: filtered.length,
      slopWarnings,
    },
  };
}

/**
 * Findings the filter removed must stay visible, each on its own line that ends with its ID.
 * @param {string} report @param {Pick<FilterResult, "filtered">} result
 */
function requireFilteredListed(report, { filtered }) {
  /** @param {string} text */
  const plain = (text) => text.trim().replaceAll("`", "");
  const section =
    report
      .split(/^## /m)
      .find((text) =>
        text.startsWith("Filtered (Pre-existing/Out-of-scope)"),
      ) ?? "";
  const lines = section.split("\n").map(plain);
  for (const { id, location } of filtered) {
    const places = [location].flat().join(", ");
    const start = plain(`- NOTICED BUT NOT TOUCHING: ${places}:`);
    const end = plain(`[${id}]`);
    requireValue(
      lines.filter((line) => line.startsWith(start) && line.endsWith(end))
        .length === 1,
      `Report must list the filtered finding at ${places} (${id}) once, on its own line starting with "${start}" and ending with "${end}"`,
    );
  }
}

module.exports = {
  applyJudgements,
  changedLines,
  requireFilteredListed,
  scopeChanges,
  sortFindings,
};
