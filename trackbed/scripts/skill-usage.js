#!/usr/bin/env node
// @ts-check
"use strict";

const os = require("os");
const path = require("path");
const {
  PLATFORM_CODEX,
  asRecord,
  escapeControlCharacters,
  readSkillFolderResolver,
  stripConductorInstructions,
  trackbedSetting,
  trackbedStatePath,
} = require("./lib/trackbed-runtime");
const { prefixes: SKILL_PREFIXES } = require("./lib/skill-name-spellings.json");

const DEFAULT_USAGE_FILE = trackbedStatePath("skill-usage.jsonl");

// Claude Code names plugin skills `trackbed:pr-create` (the plugin name plus
// the hyphenated skill folder) and records typed slash commands inside
// `<command-name>` tags, so accept hyphenated names and a `>` before the
// slash, then map every match to the `trackbed:<frontmatter name>` users type.
// The spellings, including the `kramme:` names from before 1.0.0, are in
// lib/skill-name-spellings.json, which the `skill-usage-stats` hook also reads.
const PLUGIN_SKILL_PREFIX = "trackbed:";
const LEGACY_SKILL_PREFIX = "kramme:";
const SKILLS_DIR = path.join(__dirname, "..", "skills");
const RETIRED_SKILL_ALIASES = new Map([
  ["code-optimize", "code:optimize"],
  ["docs-solution-note", "docs:solution-note"],
  ["learn-verify-understanding", "learn:verify-understanding"],
  ["product-design-critic", "product:design-critic"],
  ["workflow-wizard", "workflow:wizard"],
]);
const SKILL_NAME_PATTERN = `((?:${SKILL_PREFIXES.map(({ prefix }) => prefix).join("|")})[A-Za-z0-9:_-]+)`;
const SLASH_SKILL_PATTERN = new RegExp(
  String.raw`(?:^|\s|>)/${SKILL_NAME_PATTERN}`,
  "g",
);
// Codex users invoke skills as `$trackbed:...`; the slash form also works there.
const CODEX_SKILL_PATTERN = new RegExp(
  String.raw`(?:^|\s|>)[$/]${SKILL_NAME_PATTERN}`,
  "g",
);
/** @type {ReturnType<typeof readSkillFolderResolver> | undefined} */
let resolveSkillFolder;

/** @satisfies {Record<string, {options: Exclude<keyof ParsedArgs, "paths">[], run: (args: ParsedArgs) => void | Promise<void>}>} */
const COMMANDS = {
  report: {
    options: [
      "file",
      "since",
      "kind",
      "platform",
      "plugin-version",
      "json",
      "limit",
      "strict",
    ],
    run: report,
  },
  scan: { options: ["since", "json", "limit", "strict"], run: scan },
  cost: {
    options: ["file", "projects", "since", "json", "limit", "strict"],
    run: cost,
  },
  decisions: {
    options: [
      "file",
      "projects",
      "since",
      "until",
      "plugin-version",
      "json",
      "strict",
    ],
    run: decisions,
  },
};

/**
 * @typedef {Object} ParsedArgs
 * @property {string[]} paths
 * @property {boolean} [json]
 * @property {string} [file]
 * @property {string} [since]
 * @property {string} [until]
 * @property {string} [kind]
 * @property {string[]} [platform]
 * @property {string} [plugin-version]
 * @property {string} [limit]
 * @property {string} [projects]
 * @property {boolean} [strict]
 *
 * @typedef {Object} UsageRecord
 * @property {1} schemaVersion
 * @property {string} recordedAt
 * @property {string} sessionId
 * @property {string} cwd
 * @property {string} platform
 * @property {string} pluginVersion
 * @property {string} event
 * @property {string} skill
 * @property {"explicit" | "tool"} kind
 * @property {"prompt" | "tool_input"} source
 *
 * @typedef {Omit<UsageRecord, "skill"> & { unrecognizedSkill: string }} UnrecognizedUsageRecord
 */

async function main() {
  const [command, ...args] = process.argv.slice(2);

  if (
    !command ||
    command === "help" ||
    command === "--help" ||
    command === "-h"
  ) {
    if (args.length > 0) {
      printUsageError(`Unexpected argument for ${command}: ${args[0]}`);
      return;
    }
    printHelp(0);
    return;
  }

  const selected = Object.entries(COMMANDS).find(
    ([name]) => name === command,
  )?.[1];
  if (!selected) {
    printUsageError(`Unknown command: ${command}`);
    return;
  }

  let parsed;
  try {
    parsed = parseArgs(command, args, selected.options);
  } catch (error) {
    printUsageError(error instanceof Error ? error.message : String(error));
    return;
  }
  await selected.run(parsed);
}

/** @param {string} message */
function printUsageError(message) {
  console.error(escapeControlCharacters(message));
  printHelp(1);
}

/** @param {number} exitCode */
function printHelp(exitCode) {
  const help = `Usage:
  scripts/skill-usage.js report [--file <path>] [--since <duration|date>] [--kind <explicit|tool|all>] [--platform <label>] [--plugin-version <version|unknown|all>] [--json] [--limit <n>] [--strict]
  scripts/skill-usage.js scan [--since <duration|date>] [--json] [--limit <n>] [--strict] [--] <file-or-dir...>
  scripts/skill-usage.js cost [--file <path>] [--projects <dir>] [--since <duration|date>] [--json] [--limit <n>] [--strict]
  scripts/skill-usage.js decisions [--file <path>] [--projects <dir>] [--since <duration|date>] [--until <duration|date>] [--plugin-version <version|unknown|all>] [--json] [--strict]

The skill-usage-stats hook stores records in:
  ${DEFAULT_USAGE_FILE ?? "(unavailable without XDG_STATE_HOME or HOME)"}

Report and scan tolerate degraded input by default and expose diagnostic
counters. Use --strict to return a non-zero status when diagnostics occur.
JSONL inputs stream incrementally with individual records limited to 1 MiB.
Whole-document JSON and plaintext compatibility input is limited to 1 MiB
per file.

Pass -- before scan paths that start with a dash.

Report platform labels include claude-code, codex, unknown, all, and labels
from TRACKBED_AGENT_PLATFORM or records in the selected usage file.

Report warns on stderr when the last 7 days hold under a quarter of the
weekly median of the 8 weeks before them: recording may have stopped.

Cost groups Claude Code sessions in the usage file by entry skill and reads
their transcripts under --projects (default: $CLAUDE_CONFIG_DIR/projects or
~/.claude/projects). Costs are API-equivalent estimates from Claude Code
cost-state records, not billed spend. Codex sessions are excluded.

Decisions counts how often trackbed:linear:issue-to-pr and
trackbed:code:plan-to-pr runs in the usage file stopped for the user, from
the same transcripts. It prints counts and skill names only. --until is
exclusive. Codex sessions are excluded.

Environment:
  TRACKBED_SKILL_USAGE_FILE  Override the usage JSONL file path.
  TRACKBED_AGENT_PLATFORM    Override the detected platform of recorded events.

Examples:
  scripts/skill-usage.js report --since 30d
  scripts/skill-usage.js report --kind explicit --json
  scripts/skill-usage.js scan ~/.claude/projects --json
  scripts/skill-usage.js scan ~/.codex/sessions --since 30d --json
  scripts/skill-usage.js cost --since 30d
  scripts/skill-usage.js decisions --since 2026-10-14 --until 2026-11-12
`;
  const stream = exitCode === 0 ? process.stdout : process.stderr;
  stream.write(help);
  process.exitCode = exitCode;
}

/**
 * @param {string} command
 * @param {string[]} args
 * @param {Exclude<keyof ParsedArgs, "paths">[]} options
 * @returns {ParsedArgs}
 */
function parseArgs(command, args, options) {
  /** @type {ParsedArgs} */
  const parsed = { paths: [] };
  let pathsOnly = false;
  for (let i = 0; i < args.length; i += 1) {
    const arg = args[i];
    if (command === "scan" && arg === "--" && !pathsOnly) {
      pathsOnly = true;
      continue;
    }
    if (pathsOnly || !arg.startsWith("-")) {
      if (command !== "scan" || !arg) {
        throw new Error(`Unexpected argument for ${command}: ${arg}`);
      }
      parsed.paths.push(arg);
      continue;
    }

    const separator = arg.indexOf("=");
    const name = separator === -1 ? arg : arg.slice(0, separator);
    const option = options.find((key) => `--${key}` === name);
    const isSwitch = option === "json" || option === "strict";
    if (!option || (isSwitch && separator !== -1)) {
      throw new Error(`Unknown option for ${command}: ${name}`);
    }
    if (isSwitch) {
      parsed[option] = true;
      continue;
    }

    const value = separator === -1 ? args[++i] : arg.slice(separator + 1);
    const isPathOption = option === "file" || option === "projects";
    const optionPrefix = isPathOption ? "--" : "-";
    if (
      !value ||
      (separator === -1 && (value.startsWith(optionPrefix) || value === "-h"))
    ) {
      throw new Error(`Missing value for ${name}`);
    }
    if (option === "platform") {
      (parsed.platform ??= []).push(value);
      continue;
    }
    parsed[option] = value;
  }
  if (command === "scan" && parsed.paths.length === 0) {
    throw new Error("scan requires at least one file or directory path");
  }
  return parsed;
}

function configuredUsageFile() {
  return trackbedSetting(process.env, "TRACKBED_SKILL_USAGE_FILE");
}

/** @param {ParsedArgs} parsed */
function usageFile(parsed) {
  const file = parsed.file || configuredUsageFile() || DEFAULT_USAGE_FILE;
  if (!file) {
    throw new Error(
      "Set XDG_STATE_HOME, HOME, or TRACKBED_SKILL_USAGE_FILE, or pass --file.",
    );
  }
  return path.resolve(file);
}

/** @param {unknown} text @param {boolean} [includeRetired] @returns {string[]} */
function extractSlashSkillNames(text, includeRetired = false) {
  if (typeof text !== "string") return [];
  /** @type {string[]} */
  const names = [];
  for (const match of text.matchAll(SLASH_SKILL_PATTERN)) {
    const name = canonicalSkillName(match[1], includeRetired);
    if (name) names.push(name);
  }
  return names;
}

/** @param {string} text @param {boolean} [includeRetired] @returns {string[]} */
function extractCodexSkillNames(text, includeRetired = false) {
  /** @type {string[]} */
  const names = [];
  for (const match of text.matchAll(CODEX_SKILL_PATTERN)) {
    const name = canonicalSkillName(match[1], includeRetired);
    if (name) names.push(name);
  }
  return names;
}

/**
 * Maps a matched skill spelling to its `trackbed:<frontmatter name>` form.
 * Colon-separated names are recorded as typed. Hyphenated names resolve
 * against shipped skills, with retired aliases available for transcript scans.
 * @param {string} raw
 * @param {boolean} [includeRetired]
 * @returns {string | null}
 */
function canonicalSkillName(raw, includeRetired = false) {
  const row = SKILL_PREFIXES.find(({ prefix }) => raw.startsWith(prefix));
  if (!row || row.names === "none") return null;
  const name = raw.slice(row.prefix.length);
  if (row.names === "typed" || name.includes(":")) {
    return `${PLUGIN_SKILL_PREFIX}${name}`;
  }
  if (!resolveSkillFolder) {
    try {
      resolveSkillFolder = readSkillFolderResolver(SKILLS_DIR);
    } catch (error) {
      process.stderr.write(
        `skill-usage: read skills directory failed code=${asRecord(error).code ?? "UNKNOWN"} file=${SKILLS_DIR}\n`,
      );
      resolveSkillFolder = () => null;
    }
  }
  const owner =
    resolveSkillFolder(name)?.name ??
    (includeRetired ? RETIRED_SKILL_ALIASES.get(name) : undefined);
  return owner ? `${PLUGIN_SKILL_PREFIX}${owner}` : null;
}

/**
 * Reads a stored record's skill name, mapping pre-1.0.0 `kramme:` names to
 * their `trackbed:` names so old and new records count together.
 * @param {string} skill
 * @returns {string}
 */
function recordedSkillName(skill) {
  return skill.startsWith(LEGACY_SKILL_PREFIX)
    ? `${PLUGIN_SKILL_PREFIX}${skill.slice(LEGACY_SKILL_PREFIX.length)}`
    : skill;
}

/** @param {string | undefined} value @param {string} [flag] @returns {Date | null} */
function parseSince(value, flag = "--since") {
  if (!value) return null;
  const match = String(value).match(/^(\d+)([mhdw])$/);
  if (match) {
    const amount = Number(match[1]);
    const unit = match[2];
    /** @type {Record<string, number>} */
    const multipliers = {
      m: 60 * 1000,
      h: 60 * 60 * 1000,
      d: 24 * 60 * 60 * 1000,
      w: 7 * 24 * 60 * 60 * 1000,
    };
    return new Date(Date.now() - amount * multipliers[unit]);
  }

  const parsed = new Date(value);
  if (Number.isNaN(parsed.getTime())) {
    throw new Error(`Invalid ${flag} value: ${value}`);
  }
  return parsed;
}

/** @param {string | undefined} value */
function parseLimit(value) {
  const limit = value == null ? null : Number(value);
  if (limit != null && (!Number.isInteger(limit) || limit < 1)) {
    throw new Error(`Invalid --limit value: ${value}`);
  }
  return limit;
}

/** @param {ParsedArgs} parsed */
async function report(parsed) {
  const file = usageFile(parsed);
  const since = parseSince(parsed.since);
  const kind = parsed.kind || "all";
  if (!["all", "explicit", "tool"].includes(kind)) {
    throw new Error(`Unknown kind: ${kind}`);
  }

  const platforms = parsed.platform ?? [];
  const options = {
    since,
    kind,
    platform: platforms.at(-1) ?? "all",
    platforms,
    pluginVersion: parsed["plugin-version"] || "all",
    limit: parseLimit(parsed.limit),
    json: parsed.json,
  };
  const result = await require("./lib/skill-usage-report").report(
    options,
    file,
    !parsed.file && !configuredUsageFile(),
    recordedSkillName,
  );
  if (result.unknownPlatform !== undefined) {
    printUsageError(`Unknown platform: ${result.unknownPlatform}`);
    return;
  }
  process.stdout.write(result.output);
  if (result.captureWarning) process.stderr.write(result.captureWarning);
  applyStrictMode(parsed.strict, result.diagnostics);
}

/** @type {import("./lib/skill-usage-scan").SkillMatchers} */
const scanSkillMatchers = {
  extractSlashSkillNames: (text) => extractSlashSkillNames(text, true),
  extractCodexSkillNames: (text) => extractCodexSkillNames(text, true),
};

/** @param {ParsedArgs} parsed */
async function scan(parsed) {
  const options = {
    paths: parsed.paths,
    since: parseSince(parsed.since),
    limit: parseLimit(parsed.limit),
    json: parsed.json,
  };
  const { output, diagnostics } = await require("./lib/skill-usage-scan").scan(
    options,
    scanSkillMatchers,
  );
  process.stdout.write(output);
  applyStrictMode(parsed.strict, diagnostics);
}

/**
 * @param {boolean | undefined} strict
 * @param {import("./lib/skill-usage-input").UsageDiagnostics} diagnostics
 */
function applyStrictMode(strict, diagnostics) {
  if (
    strict &&
    require("./lib/skill-usage-input").hasDiagnostics(diagnostics)
  ) {
    process.exitCode = 1;
  }
}

/**
 * @param {string} file
 * @param {import("./lib/skill-usage-input").UsageDiagnostics} diagnostics
 * @param {(record: UsageRecord) => void} onRecord
 * @param {boolean} ignoreMissing
 * @param {(record: UnrecognizedUsageRecord) => void} [onUnrecognized] Without it, unrecognized-skill records are ignored.
 */
async function readUsageRecords(
  file,
  diagnostics,
  onRecord,
  ignoreMissing,
  onUnrecognized,
) {
  await require("./lib/skill-usage-input").readUsageRecords(
    file,
    diagnostics,
    onRecord,
    ignoreMissing,
    recordedSkillName,
    onUnrecognized,
  );
}

/** @param {ParsedArgs} parsed */
async function cost(parsed) {
  // Loaded here because only this command uses it.
  const costReport = require("./lib/skill-usage-cost");
  const {
    createDiagnostics,
    transcriptInputs,
  } = require("./lib/skill-usage-input");
  const file = usageFile(parsed);
  const since = parseSince(parsed.since);
  const limit = parseLimit(parsed.limit);
  const projectsDir = path.resolve(
    parsed.projects || path.join(claudeConfigDir(), "projects"),
  );

  const diagnostics = createDiagnostics();
  const sessions = costReport.createSessionGrouper();
  // Codex rollouts have no Claude Code cost-state records.
  await readUsageRecords(
    file,
    diagnostics,
    (record) => {
      if (record.platform !== PLATFORM_CODEX) sessions.add(record);
    },
    !parsed.file && !configuredUsageFile(),
  );

  const deps = transcriptInputs(diagnostics);
  const transcripts = await costReport.indexTranscripts(projectsDir, deps);
  const summaries = [];
  for (const { sessionId, entrySkill } of sessions.entries(since)) {
    const entry = transcripts.get(sessionId);
    summaries.push({
      entrySkill,
      summary: await costReport.summarizeSession(entry, deps),
    });
  }

  const rows = costReport.buildCostRows(summaries).slice(0, limit ?? undefined);
  process.stdout.write(
    costReport.renderCost(rows, diagnostics, parsed.json, since),
  );
  applyStrictMode(parsed.strict, diagnostics);
}

/** @param {ParsedArgs} parsed */
async function decisions(parsed) {
  // Loaded here because only this command uses them.
  const decisionReport = require("./lib/skill-usage-decision-requests");
  const { indexTranscripts } = require("./lib/skill-usage-cost");
  const {
    createDiagnostics,
    transcriptInputs,
  } = require("./lib/skill-usage-input");
  const file = usageFile(parsed);
  const filters = {
    since: parseSince(parsed.since),
    until: parseSince(parsed.until, "--until"),
    pluginVersion: parsed["plugin-version"] || "all",
  };
  const projectsDir = path.resolve(
    parsed.projects || path.join(claudeConfigDir(), "projects"),
  );

  const diagnostics = createDiagnostics();
  const selector = decisionReport.createWorkflowRunSelector();
  // Codex rollouts are not Claude Code transcripts.
  await readUsageRecords(
    file,
    diagnostics,
    (record) => {
      if (record.platform !== PLATFORM_CODEX) selector.add(record);
    },
    !parsed.file && !configuredUsageFile(),
  );

  /** @type {import("./lib/skill-usage-decision-requests").DecisionDeps} */
  const deps = {
    ...transcriptInputs(diagnostics),
    promptSkills: extractSlashSkillNames,
    stripHostInstructions: stripConductorInstructions,
  };
  const transcripts = await indexTranscripts(projectsDir, deps);
  const runs = [];
  for (const { sessionId, skill } of selector.select(filters)) {
    runs.push({
      skill,
      facts: await decisionReport.scanRunTranscript(
        transcripts.get(sessionId)?.transcript,
        skill,
        deps,
      ),
    });
  }

  process.stdout.write(
    decisionReport.renderDecisions(
      decisionReport.buildDecisionRows(runs),
      diagnostics,
      parsed.json,
      filters,
    ),
  );
  applyStrictMode(parsed.strict, diagnostics);
}

function claudeConfigDir() {
  return process.env.CLAUDE_CONFIG_DIR || path.join(os.homedir(), ".claude");
}

async function runCli() {
  try {
    await main();
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exitCode = 1;
  }
}

if (require.main === module) {
  void runCli();
}

module.exports = {
  readUsageRecords,
  runCli,
};
