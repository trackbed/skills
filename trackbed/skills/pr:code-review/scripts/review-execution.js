#!/usr/bin/env node
// Decision: trackbed/docs/decisions/2026-09-08-review-execution-evidence.md
/* Local execution evidence, not a trusted host attestation. No shell evaluation. */
"use strict";
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const { execFileSync, spawn } = require("node:child_process");
const { createInterface } = require("node:readline");
const { isDeepStrictEqual } = require("node:util");
const reports = require("./review-receipt.js");
const {
  chooseLevel,
  levelDisclosure,
  skippedAtLevel,
  validDepth,
} = require("./review-level.js");
const {
  applyJudgements,
  scopeChanges,
  sortFindings,
} = require("./review-filter.js");

/**
 * @typedef {import("./review-level.js").ReviewLevel} ReviewLevel
 * @typedef {{aspects: string[], noCleanup?: boolean, depth?: string, emphasizedDimensions?: string[],
 * applicability?: Record<string, {applicable: boolean, reason: string}>, context?: string, resume?: unknown}} Plan
 * @typedef {{kind: string, agent: string, status: string, agentId?: string, started?: number,
 * finished?: number, outputHash?: string, interrupted?: {agentId?: string, started?: number, reason: string}[]}} Job
 * @typedef {{head: string, baseOid: string, index: string, files: string}} Scope
 * @typedef {{version: number, runId: string, created: string, evidence: string, root: string,
 * base: string, scope: Scope, planHash: string, coverage: Record<string, import("./review-level.js").Coverage>, level?: ReviewLevel,
 * sequence: number, resumedAt?: number, jobs: Record<string, Job>, reportHash?: string}} Ledger
 */
/** @type {Record<string, string[]>} */
const REVIEWERS = {
  code: ["code-reviewer"],
  errors: ["silent-failure-hunter"],
  slop: ["deslop-reviewer"],
  tests: ["pr-test-analyzer"],
  comments: ["comment-analyzer"],
  types: ["type-design-analyzer"],
  architecture: ["architecture-strategist"],
  removal: ["cleanup-reviewer"],
  lean: ["cleanup-reviewer"],
  refactor: ["cleanup-reviewer"],
  simplify: ["cleanup-reviewer"],
  performance: ["performance-oracle"],
  security: ["security-reviewer"],
};
const CONDITIONAL = [
  "tests",
  "comments",
  "types",
  "architecture",
  "removal",
  "performance",
  "security",
];
const ADVISORY_CLEANUP = ["lean", "refactor", "simplify"];
const STAGES = [
  "integrity",
  "filter",
  "previous-context",
  "aggregation",
  "final-check",
];
const FILTER = "filter";
const LEDGER_VERSION = 4;
// This review's untracked root report is its output, not its scope. So are the untracked root and siw/ visual pages in
// the plugin's protected-report list, which collect-review-diff.sh drops from the reviewed scope by default.
// Other untracked reports stay in that scope, so they stay in the snapshot too.
const OWN_REPORT = "REVIEW_OVERVIEW.md";
const REVIEW_ARTIFACT_PATTERNS = path.join(
  __dirname,
  "..",
  "..",
  "..",
  "scripts",
  "review-artifact-patterns.sh",
);
/** @param {import("node:crypto").BinaryLike} value */
const hash = (value) => crypto.createHash("sha256").update(value).digest("hex");
/** @param {unknown} value */
const jsonHash = (value) => hash(JSON.stringify(value));
/** @param {unknown} condition @param {string} message @returns {asserts condition} */
function requireValue(condition, message) {
  if (!condition) throw new Error(message);
}
/** @param {string} root @param {...string} args */
function git(root, ...args) {
  return execFileSync("git", ["-C", root, ...args], {
    maxBuffer: 64 * 1024 * 1024,
  });
}
/** @param {string} root @param {string} base */
function snapshot(root, base) {
  const head = git(root, "rev-parse", "HEAD").toString().trim();
  const baseOid = git(root, "rev-parse", "--verify", `${base}^{commit}`)
    .toString()
    .trim();
  const tracked = git(root, "ls-files", "-z")
    .toString()
    .split("\0")
    .filter(Boolean);
  const untracked = execFileSync(
    "bash",
    [REVIEW_ARTIFACT_PATTERNS, "--without-visual-pages"],
    {
      input: git(root, "ls-files", "--others", "--exclude-standard", "-z"),
      maxBuffer: 64 * 1024 * 1024,
    },
  )
    .toString()
    .split("\0")
    .filter((name) => name && name !== OWN_REPORT);
  const files = [...new Set([...tracked, ...untracked])].sort().map((name) => {
    const file = path.join(root, name);
    let state;
    try {
      const stat = fs.lstatSync(file);
      if (stat.isSymbolicLink()) state = `link:${fs.readlinkSync(file)}`;
      else if (stat.isFile())
        state = `${stat.mode & 0o111}:${hash(fs.readFileSync(file))}`;
      else if (stat.isDirectory()) {
        // Gitlinks need their own HEAD and dirty-state evidence.
        state = `gitlink:${git(file, "rev-parse", "HEAD")}:${git(file, "status", "--porcelain")}`;
        requireValue(
          !git(file, "status", "--porcelain").toString().trim(),
          `Dirty submodule: ${name}`,
        );
      } else throw new Error(`Unsupported review path: ${name}`);
    } catch (error) {
      if (
        !(error instanceof Error && "code" in error && error.code === "ENOENT")
      )
        throw error;
      state = "absent";
    }
    return [name, state];
  });
  requireValue(
    head === git(root, "rev-parse", "HEAD").toString().trim(),
    "HEAD changed during capture",
  );
  return {
    head,
    baseOid,
    index: hash(git(root, "ls-files", "--stage", "-z")),
    files: jsonHash(files),
  };
}
/** @param {Plan} plan @param {ReviewLevel} [level] */
function jobsFor(plan, level) {
  requireValue(
    Array.isArray(plan.aspects) && plan.aspects.length > 0,
    "Plan needs normalized aspects",
  );
  requireValue(
    plan.aspects.every((a) => a === "all" || Object.hasOwn(REVIEWERS, a)),
    "Unknown aspect",
  );
  requireValue(
    !Object.hasOwn(plan, "noCleanup") || typeof plan.noCleanup === "boolean",
    "Plan noCleanup must be a boolean",
  );
  requireValue(
    validDepth(plan.depth),
    "Plan depth must be balanced or full; it can only raise the level",
  );
  const emphasized = Object.hasOwn(plan, "emphasizedDimensions")
    ? plan.emphasizedDimensions
    : [];
  requireValue(
    Array.isArray(emphasized) &&
      emphasized.every(
        (dimension) =>
          typeof dimension === "string" && Object.hasOwn(REVIEWERS, dimension),
      ),
    "Plan emphasizedDimensions must be an array of recognized dimensions (not all)",
  );
  if (plan.noCleanup) {
    requireValue(
      !plan.aspects.some((dimension) => ADVISORY_CLEANUP.includes(dimension)),
      "--no-cleanup conflicts with explicitly requested cleanup aspects",
    );
    requireValue(
      !emphasized.some((dimension) => ADVISORY_CLEANUP.includes(dimension)),
      "--no-cleanup conflicts with emphasized cleanup dimensions",
    );
  }
  const all = plan.aspects.includes("all");
  requireValue(
    all || emphasized.every((dimension) => plan.aspects.includes(dimension)),
    "Emphasized dimension excluded by explicit aspect filter",
  );
  /** @type {Record<string, {kind: string, agent: string}>} */
  const jobs = {};
  /** @type {Ledger["coverage"]} */
  const coverage = {};
  for (const [dimension, defaults] of Object.entries(REVIEWERS)) {
    const selected = all || plan.aspects.includes(dimension);
    let active = selected;
    let reason = selected
      ? "required by selected scope"
      : "excluded by explicit aspect filter";
    if (selected && plan.noCleanup && ADVISORY_CLEANUP.includes(dimension)) {
      active = false;
      reason = "excluded by --no-cleanup";
    }
    if (selected && CONDITIONAL.includes(dimension)) {
      const decision = plan.applicability?.[dimension];
      requireValue(
        typeof decision?.applicable === "boolean" &&
          typeof decision.reason === "string" &&
          decision.reason.trim(),
        `Missing applicability evidence: ${dimension}`,
      );
      active = decision.applicable;
      reason = decision.reason;
    }
    // Re-derive the host choice on reload so evidence cannot cross review policies.
    const reviewers =
      active &&
      dimension === "security" &&
      process.env.CONDUCTOR_IS_LOCAL === "0"
        ? [reports.CLOUD_REVIEWER]
        : defaults;
    coverage[dimension] = { active, reason, reviewers };
    if (active && skippedAtLevel(dimension, plan, level)) {
      active = false;
      coverage[dimension] = {
        active,
        reason: `skipped at ${level?.level} level (${level?.reason}): ${reason}`,
        reviewers,
        skippedByLevel: true,
      };
    }
    if (active)
      for (const reviewer of reviewers)
        jobs[reviewer] = { kind: "reviewer", agent: `trackbed:${reviewer}` };
  }
  const inactive = [...new Set([...plan.aspects, ...emphasized])].filter(
    (dimension) => dimension !== "all" && !coverage[dimension].active,
  );
  requireValue(
    inactive.length === 0,
    `Inactive requested dimensions: ${inactive.join(", ")}. Clarify the review scope before launching.`,
  );
  requireValue(Object.keys(jobs).length > 0, "No applicable reviewers");
  for (const stage of STAGES)
    jobs[stage] = { kind: "stage", agent: "orchestrator" };
  return { jobs, coverage };
}
/** @param {string} id @param {Record<string, Job>} jobs */
function dependencies(id, jobs) {
  if (!STAGES.includes(id)) return [];
  const index = STAGES.indexOf(id);
  return index === 0
    ? Object.keys(jobs).filter((key) => !STAGES.includes(key))
    : [STAGES[index - 1]];
}
/** @param {string} file */
function readJson(file) {
  return JSON.parse(fs.readFileSync(file, "utf8"));
}
/** @param {Plan} plan @param {Ledger} ledger @param {string} root */
function validatePlan(plan, ledger, root) {
  requireValue(
    ledger.root === root,
    "Evidence belongs to a different repository",
  );
  requireValue(
    ledger.version === LEDGER_VERSION,
    "Ledger from another plugin version; start a fresh full review",
  );
  requireValue(ledger.planHash === jsonHash(plan), "Plan changed");
  if (ledger.resumedAt !== undefined)
    requireValue(
      Number.isSafeInteger(ledger.resumedAt) &&
        ledger.resumedAt >= 0 &&
        ledger.resumedAt <= ledger.sequence,
      "Invalid resume boundary",
    );
  const derived = jobsFor(plan, ledger.level);
  requireValue(
    JSON.stringify(ledger.coverage) === JSON.stringify(derived.coverage),
    "Coverage changed",
  );
  requireValue(
    JSON.stringify(Object.keys(ledger.jobs)) ===
      JSON.stringify(Object.keys(derived.jobs)),
    "Job inventory changed",
  );
  for (const [id, job] of Object.entries(derived.jobs)) {
    requireValue(
      job.agent === ledger.jobs[id].agent && job.kind === ledger.jobs[id].kind,
      `Job changed: ${id}`,
    );
  }
}
class StaleScopeError extends Error {}
/** @param {Ledger} ledger */
function fresh(ledger) {
  if (jsonHash(snapshot(ledger.root, ledger.base)) !== jsonHash(ledger.scope))
    throw new StaleScopeError("Review scope is stale; start a fresh full run");
}
/** @typedef {Record<string, string>} Outputs */

/** @param {Outputs} outputs @param {Ledger} ledger @param {string} [root] */
function validate(outputs, ledger, root = repositoryRoot()) {
  requireValue(
    ledger.root === root,
    "Evidence belongs to a different repository",
  );
  fresh(ledger);
  const ids = new Set();
  const abandoned = interruptedIds(ledger);
  for (const [id, job] of Object.entries(ledger.jobs)) {
    requireValue(
      job.status === "succeeded",
      `Incomplete job: ${id} (${job.status})`,
    );
    requireValue(
      Number.isInteger(job.started) &&
        Number.isInteger(job.finished) &&
        typeof job.started === "number" &&
        typeof job.finished === "number" &&
        job.started < job.finished,
      `Invalid execution order: ${id}`,
    );
    if (job.agent !== "orchestrator") {
      requireValue(
        typeof job.agentId === "string" &&
          job.agentId.trim() &&
          !ids.has(job.agentId) &&
          !abandoned.has(job.agentId),
        `Missing or reused agent ID: ${id}`,
      );
      ids.add(job.agentId);
    }
    for (const dependency of dependencies(id, ledger.jobs)) {
      requireValue(
        (ledger.jobs[dependency].finished ?? Infinity) < job.started,
        `Stage started too early: ${id}`,
      );
    }
    verifiedOutput(outputs, job, id);
  }
}

/** @param {Outputs} outputs @param {Job} job @param {string} id */
function verifiedOutput(outputs, job, id) {
  const output = Buffer.from(
    Object.hasOwn(outputs, id) ? outputs[id] : "",
    "base64",
  );
  requireValue(
    output.toString().trim() && hash(output) === job.outputHash,
    `Missing or changed output: ${id}`,
  );
  return output;
}
/** @param {Ledger} ledger @param {string} id */
function requireDependencies(ledger, id) {
  for (const dependency of dependencies(id, ledger.jobs))
    requireValue(
      ledger.jobs[dependency].status === "succeeded" ||
        (id === "integrity" && ledger.jobs[dependency].status === "failed"),
      `Incomplete dependency: ${dependency}`,
    );
  if (id === "integrity")
    requireValue(
      Object.values(ledger.jobs).some(
        (item) => item.kind === "reviewer" && item.status === "succeeded",
      ),
      "All primary reviewers failed",
    );
}
/** @param {Ledger} ledger */
function interruptedIds(ledger) {
  return new Set(
    Object.values(ledger.jobs).flatMap((job) =>
      (job.interrupted ?? []).map((entry) => entry.agentId).filter(Boolean),
    ),
  );
}
// An interrupted job returns to pending; its abandoned invocation ID stays as evidence and can never be reused.
/** @param {Ledger} ledger @param {string} id @param {string} reason */
function applyRequeue(ledger, id, reason) {
  const job = ledger.jobs[id];
  requireValue(Object.hasOwn(ledger.jobs, id), `Unknown job: ${id}`);
  requireValue(
    job.status === "running",
    "Only a running job can be requeued; failed jobs need a fresh run",
  );
  requireValue(reason?.trim(), "requeue needs --reason");
  requireValue(
    (job.started ?? Infinity) <= (ledger.resumedAt ?? 0),
    "Run resume with the current plan before requeue",
  );
  job.interrupted = [
    ...(job.interrupted ?? []),
    { agentId: job.agentId, started: job.started, reason },
  ];
  delete job.agentId;
  delete job.started;
  job.status = "pending";
}
/** @param {Ledger} ledger @param {string} id @param {string | undefined} agentId */
function applyStart(ledger, id, agentId) {
  const job = ledger.jobs[id];
  requireValue(Object.hasOwn(ledger.jobs, id), `Unknown job: ${id}`);
  requireValue(
    job.status === "pending",
    "Job already started; requeue an interrupted job, or retain failed evidence and start a fresh run for retries",
  );
  requireDependencies(ledger, id);
  if (job.agent !== "orchestrator") {
    requireValue(agentId?.trim(), "Actual host agent ID required");
    requireValue(
      !Object.values(ledger.jobs).some((other) => other.agentId === agentId) &&
        !interruptedIds(ledger).has(agentId),
      "Use a distinct invocation ID per delegated job",
    );
    job.agentId = agentId;
  }
  job.status = "running";
  job.started = ++ledger.sequence;
}
/** @param {Ledger} ledger @param {string} id @param {string} status @param {Buffer} output @param {string} [agentId] */
function applyFinish(ledger, id, status, output, agentId) {
  const job = ledger.jobs[id];
  requireValue(Object.hasOwn(ledger.jobs, id), `Unknown job: ${id}`);
  requireValue(
    (job.status === "running" && ["succeeded", "failed"].includes(status)) ||
      (job.status === "pending" && status === "failed"),
    "finish needs running job, --status succeeded|failed and --output (or a pending job with --status failed)",
  );
  if (job.status === "running") {
    requireValue(
      (job.started ?? 0) > (ledger.resumedAt ?? 0),
      "Requeue the interrupted job before recording a result",
    );
    if (job.kind === "reviewer")
      requireValue(
        agentId && agentId === job.agentId,
        "Return ID must match the running invocation for " + id,
      );
  } else
    requireValue(agentId === undefined, "A failed launch has no invocation ID");
  requireValue(
    output.toString().trim(),
    "Empty output is not evidence; save an explicit zero-findings result",
  );
  if (job.status === "pending") job.started = ++ledger.sequence;
  job.status = status;
  job.outputHash = hash(output);
  job.finished = ++ledger.sequence;
}
/** @param {string} file @returns {{job: string, status: string, output: string, agentId?: string, data: Buffer}[]} */
function readManifest(file) {
  const manifest = readJson(file);
  requireValue(
    Array.isArray(manifest) && manifest.length > 0,
    "Manifest must be a non-empty JSON array",
  );
  return manifest.map(
    (
      /** @type {{job: string, status: string, output: string, agentId?: string}} */ entry,
      /** @type {number} */ index,
    ) => {
      requireValue(
        entry &&
          typeof entry === "object" &&
          typeof entry.job === "string" &&
          typeof entry.status === "string" &&
          typeof entry.output === "string" &&
          (entry.agentId === undefined || typeof entry.agentId === "string") &&
          Object.keys(entry).every((key) =>
            ["job", "status", "output", "agentId"].includes(key),
          ),
        `Manifest entry ${index} needs job, status, output, and optional agentId`,
      );
      return { ...entry, data: fs.readFileSync(entry.output) };
    },
  );
}
/** @typedef {Record<string, string>} Options */
/** @typedef {{requestedDirectory: string, root: string, options: Options, plan: Plan, ledger: Ledger, outputs: Outputs}} Transaction */
/** @param {Options} options @param {string} root */
function init(options, root) {
  requireValue(
    options.plan && options.base && !options.base.startsWith("-"),
    "init needs --plan and --base",
  );
  const plan = readJson(options.plan);
  jobsFor(plan); // Reject an invalid plan before measuring risk.
  requireValue(
    typeof plan.context === "string" && plan.context.trim(),
    "Plan needs scope, PR metadata and previous-review context evidence",
  );
  // Capture the scope first, so a change during the measurement makes the run stale.
  const scope = snapshot(root, options.base);
  const level = chooseLevel(plan, root, options.base);
  const { jobs, coverage } = jobsFor(plan, level);
  /** @type {Ledger} */
  const ledger = {
    version: LEDGER_VERSION,
    runId: crypto.randomUUID(),
    created: new Date().toISOString(),
    evidence: "self-attested",
    root,
    base: options.base,
    scope,
    planHash: jsonHash(plan),
    coverage,
    level,
    sequence: 0,
    jobs: Object.fromEntries(
      Object.entries(jobs).map(([id, job]) => [
        id,
        { ...job, status: "pending" },
      ]),
    ),
  };
  return {
    plan,
    ledger,
    levelDisclosure: levelDisclosure(coverage, level),
  };
}

/** @param {Transaction} transaction */
function status({ plan, ledger, options, outputs }) {
  if (options.job !== undefined) {
    requireValue(
      Object.hasOwn(ledger.jobs, options.job),
      `Unknown job: ${options.job}`,
    );
    return {
      result: verifiedOutput(outputs, ledger.jobs[options.job], options.job),
    };
  }
  let scopeFresh = true;
  try {
    fresh(ledger);
  } catch (error) {
    if (!(error instanceof StaleScopeError)) throw error;
    scopeFresh = false;
  }
  return {
    result: JSON.stringify(reports.statusSummary(plan, ledger, scopeFresh)),
  };
}

/** Mark the last sequence of the interrupted invocation before any requeues.
 * @param {Transaction} transaction */
function resume({ plan, ledger, outputs, options }) {
  const age = Date.now() - Date.parse(ledger.created);
  requireValue(
    age >= 0 && age < 24 * 60 * 60 * 1000,
    "Resume requires a run under 24 hours old",
  );
  requireValue(
    options.plan &&
      options.base === ledger.base &&
      isDeepStrictEqual(
        reports.resumeInputs(plan),
        reports.resumeInputs(readJson(options.plan)),
      ),
    "Resume inputs or base changed",
  );
  for (const [id, job] of Object.entries(ledger.jobs)) {
    requireValue(
      job.status !== "failed",
      "Failed job requires a fresh review: " + id,
    );
    if (job.status === "succeeded") verifiedOutput(outputs, job, id);
  }
  ledger.resumedAt = ledger.sequence;
  return { result: JSON.stringify(reports.receipt(plan, ledger)) };
}

/** @param {Transaction} transaction */
function requeue({ ledger, options }) {
  applyRequeue(ledger, options.job, options.reason);
}

/** The helper sorts findings itself, so free-form output cannot stand in for it. @param {string} id @param {string} [status] */
function requireFilterCommand(id, status) {
  requireValue(
    id !== FILTER || status === "failed",
    "Record the filter stage with the filter command",
  );
}

/** @param {Transaction} transaction */
function start({ ledger, options }) {
  requireFilterCommand(options.job);
  applyStart(ledger, options.job, options["agent-id"]);
}

/** @param {Transaction} transaction */
function finish({ ledger, options }) {
  requireValue(
    options.job && options.status && options.output,
    "finish needs --job, --status succeeded|failed and --output",
  );
  requireFilterCommand(options.job, options.status);
  const data = fs.readFileSync(options.output);
  applyFinish(ledger, options.job, options.status, data, options["agent-id"]);
  return { outputs: { [options.job]: data.toString("base64") } };
}

/** @param {Job} job @param {{status: string, agentId?: string}} step */
function shouldRecordStart(job, step) {
  return (
    job.status === "pending" &&
    (step.status !== "failed" ||
      Boolean(step.agentId) ||
      job.agent === "orchestrator")
  );
}

/** @param {Transaction} transaction */
function record({ ledger, options }) {
  requireValue(options.manifest, "record needs --manifest <file.json>");
  const steps = readManifest(options.manifest);
  for (const step of steps) {
    requireValue(
      Object.hasOwn(ledger.jobs, step.job),
      `Unknown job: ${step.job}`,
    );
    requireFilterCommand(step.job, step.status);
    const job = ledger.jobs[step.job];
    if (shouldRecordStart(job, step)) {
      applyStart(ledger, step.job, step.agentId);
    }
    applyFinish(ledger, step.job, step.status, step.data, step.agentId);
  }
  return {
    outputs: Object.fromEntries(
      steps.map(({ job, data }) => [job, data.toString("base64")]),
    ),
  };
}

/** @param {Transaction} transaction */
function sorted({ ledger, options, root }) {
  requireValue(options.findings, "Needs --findings <file.json>");
  return sortFindings(
    readJson(options.findings),
    scopeChanges(root, ledger.scope.baseOid),
    root,
  );
}

/** @param {Transaction} transaction */
function sort(transaction) {
  fresh(transaction.ledger);
  return { result: JSON.stringify(sorted(transaction), null, 2) };
}

/** @param {Transaction} transaction */
function filter(transaction) {
  const { ledger, options } = transaction;
  requireValue(options.judgements, "filter needs --judgements <file.json>");
  const result = JSON.stringify(
    applyJudgements(sorted(transaction), readJson(options.judgements)),
    null,
    2,
  );
  const data = Buffer.from(result);
  applyStart(ledger, FILTER, undefined);
  applyFinish(ledger, FILTER, "succeeded", data);
  return { outputs: { [FILTER]: data.toString("base64") }, result };
}

/** @param {string} root */
function defaultReport(root) {
  const directory = execFileSync(
    "bash",
    [path.join(path.dirname(REVIEW_ARTIFACT_PATTERNS), "report-dir.sh")],
    { cwd: root, encoding: "utf8" },
  ).trim();
  return path.join(directory, OWN_REPORT);
}

/** @param {Transaction} transaction */
function reportHash(transaction) {
  const { ledger, outputs, root, options } = transaction;
  validate(outputs, ledger, root);
  const report = fs.readFileSync(options.report ?? defaultReport(root));
  reports.checkReport(
    report.toString(),
    transaction,
    JSON.parse(verifiedOutput(outputs, ledger.jobs[FILTER], FILTER).toString()),
  );
  return hash(report);
}

/** @param {Transaction} transaction */
function seal(transaction) {
  const { ledger } = transaction;
  const report = reportHash(transaction);
  requireValue(!ledger.reportHash, "Run already sealed");
  ledger.reportHash = report;
  return { result: reports.complete(transaction) };
}

/** @param {Transaction} transaction */
function check(transaction) {
  const { ledger, options, plan } = transaction;
  requireValue(
    ledger.reportHash === reportHash(transaction),
    "Missing seal or changed report",
  );
  reports.checkConsumer(plan, ledger, options);
  return { result: reports.complete(transaction) };
}

const COMMANDS = /** @type {const} */ ({
  init: { options: ["plan", "base"], mode: "init" },
  status: { options: ["job"], mode: "read", run: status },
  resume: {
    options: ["plan", "base"],
    mode: "write",
    evidence: "all",
    run: resume,
    mutation: true,
  },
  requeue: {
    options: ["job", "reason"],
    mode: "write",
    run: requeue,
    mutation: true,
  },
  start: {
    options: ["job", "agent-id"],
    mode: "write",
    run: start,
    mutation: true,
  },
  finish: {
    options: ["job", "output", "status", "agent-id"],
    mode: "write",
    run: finish,
    mutation: true,
  },
  record: { options: ["manifest"], mode: "write", run: record, mutation: true },
  sort: { options: ["findings"], mode: "read", run: sort },
  filter: {
    options: ["findings", "judgements"],
    mode: "write",
    run: filter,
    mutation: true,
  },
  seal: { options: ["report"], mode: "write", evidence: "all", run: seal },
  check: {
    options: ["report", "aspects", "depth", "launched", "reused"],
    mode: "read",
    evidence: "all",
    run: check,
  },
});

function repositoryRoot() {
  return git(process.cwd(), "rev-parse", "--show-toplevel").toString().trim();
}

/** Resolve aliases before checking the location of a new run. @param {string} directory */
function resolveDirectory(directory) {
  let ancestor = directory;
  while (!fs.existsSync(ancestor)) ancestor = path.dirname(ancestor);
  return path.join(
    fs.realpathSync.native(ancestor),
    path.relative(ancestor, directory),
  );
}

/**
 * SQLite holds the transaction open until Node supplies the validated changes.
 * An EOF before a complete write request rolls the transaction back.
 * @param {string} directory
 * @param {"init" | "read" | "write"} mode
 * @param {string} evidence
 * @param {(state: {plan: Plan | null, ledger: Ledger | null, outputs: Outputs}) =>
 *   {write?: {plan?: Plan, ledger: Ledger, outputs?: Outputs}, result?: string | Buffer}} action
 */
async function transact(directory, mode, evidence, action) {
  const child = spawn("python3", [
    "-I",
    path.join(__dirname, "review-ledger.py"),
    directory,
    mode,
    evidence,
  ]);
  let error = "";
  child.stderr.setEncoding("utf8").on("data", (chunk) => {
    error += chunk;
  });
  child.stdin.on("error", (failure) => {
    error += failure.message;
  });
  const closed = new Promise((resolve) => {
    child.on("error", (failure) => {
      error += failure.message;
    });
    child.on("close", resolve);
  });
  const lines = createInterface({ input: child.stdout, crlfDelay: Infinity });
  try {
    const first = await lines[Symbol.asyncIterator]().next();
    if (first.done) {
      await closed;
      throw new Error(error.trim() || "SQLite ledger closed before loading");
    }
    const { write, result } = action(JSON.parse(first.value));
    child.stdin.end(write ? JSON.stringify(write) + "\n" : "");
    requireValue(
      (await closed) === 0,
      error.trim() || "SQLite ledger transaction failed",
    );
    if (Buffer.isBuffer(result)) process.stdout.write(result);
    else if (result !== undefined) console.log(result);
  } finally {
    lines.close();
    child.stdin.end();
    await closed;
  }
}

/** @param {string[]} argv */
async function main(argv) {
  const [command, directoryArg, ...rest] = argv;
  requireValue(
    Object.hasOwn(COMMANDS, command) && directoryArg,
    "Usage: review-execution.js init|start|finish|record|sort|filter|requeue|status|seal|check|resume RUN_DIR [--key value]",
  );
  const name = /** @type {keyof typeof COMMANDS} */ (command);
  requireValue(rest.length % 2 === 0, "Options require values");
  /** @type {Record<string, string>} */
  const options = {};
  const handler = COMMANDS[name];
  /** @type {readonly string[]} */
  const allowed = handler.options;
  for (let i = 0; i < rest.length; i += 2) {
    const key = rest[i].replace(/^--/, "");
    requireValue(
      rest[i].startsWith("--") &&
        allowed.includes(key) &&
        !Object.hasOwn(options, key),
      `Invalid option: ${rest[i]}`,
    );
    options[key] = rest[i + 1];
  }
  const requestedDirectory = path.resolve(directoryArg);
  const directory = resolveDirectory(requestedDirectory);
  const root = repositoryRoot();
  const relative = path.relative(fs.realpathSync.native(root), directory);
  requireValue(
    relative.startsWith(`..${path.sep}`) || path.isAbsolute(relative),
    "Keep execution artifacts outside the working tree (use mktemp -d)",
  );
  if (name === "init")
    fs.mkdirSync(directory, { recursive: true, mode: 0o700 });
  const evidence =
    "evidence" in handler
      ? handler.evidence
      : name === "status"
        ? (options.job ?? "")
        : "";
  await transact(
    directory,
    handler.mode,
    evidence,
    ({ plan, ledger, outputs }) => {
      if (handler.mode === "init") {
        requireValue(
          !ledger,
          "Run directory already initialized; use a fresh run directory",
        );
        const { levelDisclosure: disclosure, ...write } = init(options, root);
        return {
          write,
          result: JSON.stringify({
            ...write.ledger,
            levelDisclosure: disclosure,
          }),
        };
      }
      requireValue(plan && ledger, "Missing SQLite review state");
      validatePlan(plan, ledger, root);
      if ("mutation" in handler) {
        requireValue(
          !ledger.reportHash,
          "Sealed run cannot change; start a fresh run",
        );
        fresh(ledger);
      }
      /** @type {{outputs?: Outputs, result?: string | Buffer}} */
      const payload =
        handler.run({
          requestedDirectory,
          root,
          options,
          plan,
          ledger,
          outputs,
        }) ?? {};
      return {
        write:
          handler.mode === "write"
            ? { ledger, outputs: payload.outputs }
            : undefined,
        result: payload.result,
      };
    },
  );
}
if (require.main === module) {
  main(process.argv.slice(2)).catch((error) => {
    console.error(
      `INCOMPLETE: ${error instanceof Error ? error.message : String(error)}`,
    );
    process.exitCode = 1;
  });
}
module.exports = { main, jobsFor, snapshot, validate };
