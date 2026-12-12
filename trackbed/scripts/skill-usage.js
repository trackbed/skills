#!/usr/bin/env node
// @ts-check
"use strict";

const fs = require("fs");
const os = require("os");
const path = require("path");
const {
  LEGACY_PLUGIN_PREFIX,
  PLATFORM_CODEX,
  asRecord,
  detectPlatform,
  escapeControlCharacters,
  isRecord,
  readPluginVersion,
  readSkillFolderResolver,
  stringValue,
  stripConductorInstructions,
  trackbedSetting,
  trackbedStatePath,
} = require("./lib/trackbed-runtime");

const DEFAULT_USAGE_FILE = trackbedStatePath("skill-usage.jsonl");

// Claude Code names plugin skills `trackbed:pr-create` (the plugin name plus
// the hyphenated skill folder) and records typed slash commands inside
// `<command-name>` tags, so accept hyphenated names and a `>` before the
// slash, then map every match to the `trackbed:<frontmatter name>` users type.
// Releases before 1.0.0 shipped as `kramme-cc-workflow` with `kramme:` names;
// those spellings map to the same `trackbed:` names so usage history carries
// over.
const PLUGIN_NAME = "trackbed";
const PLUGIN_SKILL_PREFIX = `${PLUGIN_NAME}:`;
const LEGACY_SKILL_PREFIX = "kramme:";
const LEGACY_HYPHENATED_SKILL_PREFIX = "kramme-";
const PLUGIN_ROOT = path.join(__dirname, "..");
const SKILLS_DIR = path.join(PLUGIN_ROOT, "skills");
const RETIRED_SKILL_ALIASES = new Map([
  ["code-optimize", "code:optimize"],
  ["docs-solution-note", "docs:solution-note"],
  ["learn-verify-understanding", "learn:verify-understanding"],
  ["product-design-critic", "product:design-critic"],
  ["workflow-wizard", "workflow:wizard"],
]);
const SKILL_NAME_PATTERN = `((?:${PLUGIN_SKILL_PREFIX}|(?:${LEGACY_PLUGIN_PREFIX})?kramme[:-])[A-Za-z0-9:_-]+)`;
const SLASH_SKILL_PATTERN = new RegExp(
  String.raw`(?:^|\s|>)/${SKILL_NAME_PATTERN}`,
  "g",
);
// Codex users invoke skills as `$trackbed:...`; the slash form also works there.
const CODEX_SKILL_PATTERN = new RegExp(
  String.raw`(?:^|\s|>)[$/]${SKILL_NAME_PATTERN}`,
  "g",
);
const DIRECT_SKILL_PATTERN = new RegExp(
  String.raw`^/?${SKILL_NAME_PATTERN}(?:\s|$)`,
);
/** @type {ReturnType<typeof readSkillFolderResolver> | undefined} */
let resolveSkillFolder;

/** @satisfies {Record<string, {options: Exclude<keyof ParsedArgs, "paths">[], run: (args: ParsedArgs) => void | Promise<void>}>} */
const COMMANDS = {
  record: { options: ["file"], run: record },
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
  scripts/skill-usage.js record [--file <path>]
  scripts/skill-usage.js report [--file <path>] [--since <duration|date>] [--kind <explicit|tool|all>] [--platform <label>] [--plugin-version <version|unknown|all>] [--json] [--limit <n>] [--strict]
  scripts/skill-usage.js scan [--since <duration|date>] [--json] [--limit <n>] [--strict] [--] <file-or-dir...>
  scripts/skill-usage.js cost [--file <path>] [--projects <dir>] [--since <duration|date>] [--json] [--limit <n>] [--strict]
  scripts/skill-usage.js decisions [--file <path>] [--projects <dir>] [--since <duration|date>] [--until <duration|date>] [--plugin-version <version|unknown|all>] [--json] [--strict]

Records are stored in:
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

function readStdin() {
  return fs.readFileSync(0, "utf8");
}

/** @param {ParsedArgs} parsed */
function record(parsed) {
  let inputText;
  try {
    inputText = readStdin();
  } catch (error) {
    reportIoFailure("read stdin", error);
    process.exitCode = 1;
    return;
  }

  let input;
  try {
    input = inputText.trim() ? JSON.parse(inputText) : {};
  } catch {
    process.stdout.write("{}\n");
    return;
  }

  const records = buildUsageRecords(input);
  if (records.length === 0) {
    process.stdout.write("{}\n");
    return;
  }

  const file = usageFile(parsed);
  try {
    ensureUsageFile(file);
    appendJsonLines(file, records);
  } catch (error) {
    reportIoFailure("write usage file", error, file);
    process.exitCode = 1;
    return;
  }
  process.stdout.write("{}\n");
}

/**
 * Reports a filesystem failure with only the operation, errno class, and
 * path -- never event contents -- so the recorder's stderr is safe to log.
 * @param {string} operation
 * @param {unknown} error
 * @param {string} [file]
 */
function reportIoFailure(operation, error, file) {
  const code =
    typeof asRecord(error).code === "string"
      ? String(asRecord(error).code)
      : "UNKNOWN";
  const suffix = file ? ` file=${file}` : "";
  process.stderr.write(
    `skill-usage: ${operation} failed code=${code}${suffix}\n`,
  );
}

/**
 * @param {unknown} input
 * @returns {Array<UsageRecord | UnrecognizedUsageRecord>}
 */
function buildUsageRecords(input) {
  const value = asRecord(input);
  const platform = detectPlatform(value, process.env);
  const promptSkills = extractPromptSkills(value, platform);
  const toolSkills = extractToolSkills(value);
  const unrecognizedSkill =
    toolSkills.length === 0 ? unrecognizedToolSkill(value) : "";
  if (
    promptSkills.length === 0 &&
    toolSkills.length === 0 &&
    !unrecognizedSkill
  ) {
    return [];
  }

  /** @type {Omit<UsageRecord, "skill" | "kind" | "source">} */
  const base = {
    schemaVersion: 1,
    recordedAt: new Date().toISOString(),
    sessionId: stringValue(
      value.session_id ??
        value.sessionId ??
        value.conversation_id ??
        value.conversationId,
    ),
    cwd: stringValue(value.cwd ?? value.workspace ?? value.project_dir),
    platform,
    pluginVersion: readPluginVersion(PLUGIN_ROOT),
    event: stringValue(
      value.hook_event_name ?? value.hookEventName ?? value.event ?? value.type,
    ),
  };

  /** @type {UsageRecord[]} */
  const records = [];
  for (const skill of promptSkills) {
    records.push({
      ...base,
      skill,
      kind: "explicit",
      source: "prompt",
    });
  }

  for (const skill of toolSkills) {
    records.push({
      ...base,
      skill,
      kind: "tool",
      source: "tool_input",
    });
  }

  const recognized = dedupeRecords(records);
  if (!unrecognizedSkill) return recognized;
  return [
    ...recognized,
    { ...base, unrecognizedSkill, kind: "tool", source: "tool_input" },
  ];
}

/** @param {Record<string, unknown>} input @param {string} platform @returns {string[]} */
function extractPromptSkills(input, platform) {
  const payload = asRecord(input.payload);
  const messages = Array.isArray(input.messages)
    ? input.messages[input.messages.length - 1]
    : undefined;
  const payloadMessages = Array.isArray(payload.messages)
    ? payload.messages[payload.messages.length - 1]
    : undefined;
  const roots = [
    input.prompt,
    input.message,
    messages,
    input.body,
    input.text,
    input.content,
    payload.prompt,
    payload.message,
    payloadMessages,
  ];
  const texts = roots.flatMap((root) => collectStrings(root));
  return unique(
    platform === PLATFORM_CODEX
      ? texts.flatMap((text) =>
          extractCodexSkillNames(stripConductorInstructions(text)),
        )
      : texts.flatMap((text) => extractSlashSkillNames(text)),
  );
}

/** @param {Record<string, unknown>} input @returns {string[]} */
function extractToolSkills(input) {
  const toolInput = skillToolInput(input);
  if (!toolInput) return [];

  const candidates = [
    toolInput.name,
    toolInput.skill,
    toolInput.skill_name,
    toolInput.skillName,
    toolInput.command,
    toolInput.prompt,
    toolInput.text,
  ];

  return unique(
    candidates.flatMap((candidate) => {
      if (typeof candidate !== "string") return [];
      return [
        ...extractDirectSkillName(candidate),
        ...extractSlashSkillNames(candidate),
      ];
    }),
  );
}

/**
 * Returns the skill name of a Skill tool event that names this plugin but no
 * shipped skill, which is how a host renaming plugin skills first shows up.
 * Only skill-name fields count; `command`, `prompt`, and `text` can mention
 * the plugin without invoking anything.
 * @param {Record<string, unknown>} input
 * @returns {string}
 */
function unrecognizedToolSkill(input) {
  const toolInput = skillToolInput(input);
  if (!toolInput) return "";
  for (const name of [
    toolInput.name,
    toolInput.skill,
    toolInput.skill_name,
    toolInput.skillName,
  ]) {
    if (typeof name === "string" && name.includes(PLUGIN_NAME)) return name;
  }
  return "";
}

/**
 * @param {Record<string, unknown>} input
 * @returns {Record<string, unknown> | null} The tool input of a Skill tool event.
 */
function skillToolInput(input) {
  const toolName = stringValue(
    input.tool_name ?? input.toolName ?? input.tool ?? input.name,
  ).toLowerCase();
  const toolInput = asRecord(input.tool_input ?? input.toolInput);
  return toolName === "skill" || hasSkillToolShape(toolInput)
    ? toolInput
    : null;
}

/** @param {Record<string, unknown>} toolInput */
function hasSkillToolShape(toolInput) {
  return Boolean(
    toolInput &&
    typeof toolInput === "object" &&
    (toolInput.skill || toolInput.skill_name || toolInput.skillName),
  );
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

/** @param {unknown} text @returns {string[]} */
function extractDirectSkillName(text) {
  const match = String(text).match(DIRECT_SKILL_PATTERN);
  const name = match ? canonicalSkillName(match[1]) : null;
  return name ? [name] : [];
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
  let name;
  if (raw.startsWith(PLUGIN_SKILL_PREFIX)) {
    name = raw.slice(PLUGIN_SKILL_PREFIX.length);
  } else {
    const legacy = raw.startsWith(LEGACY_PLUGIN_PREFIX)
      ? raw.slice(LEGACY_PLUGIN_PREFIX.length)
      : raw;
    if (legacy.startsWith(LEGACY_SKILL_PREFIX)) {
      return `${PLUGIN_SKILL_PREFIX}${legacy.slice(LEGACY_SKILL_PREFIX.length)}`;
    }
    if (!legacy.startsWith(LEGACY_HYPHENATED_SKILL_PREFIX)) return null;
    name = legacy.slice(LEGACY_HYPHENATED_SKILL_PREFIX.length);
  }
  if (!name) return null;
  if (name.includes(":")) return `${PLUGIN_SKILL_PREFIX}${name}`;
  if (!resolveSkillFolder) {
    try {
      resolveSkillFolder = readSkillFolderResolver(SKILLS_DIR);
    } catch (error) {
      reportIoFailure("read skills directory", error, SKILLS_DIR);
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

/** @param {unknown} value @param {number} [depth] @returns {string[]} */
function collectStrings(value, depth = 0) {
  if (depth > 8) return [];
  if (typeof value === "string") return [value];
  if (Array.isArray(value)) {
    return value.flatMap((entry) => collectStrings(entry, depth + 1));
  }
  if (!isRecord(value)) return [];

  return Object.values(value).flatMap((entry) =>
    collectStrings(entry, depth + 1),
  );
}

/** @param {string[]} values @returns {string[]} */
function unique(values) {
  return [...new Set(values.filter(Boolean))];
}

/**
 * @param {UsageRecord[]} records
 * @returns {UsageRecord[]}
 */
function dedupeRecords(records) {
  const seen = new Set();
  const deduped = [];
  for (const record of records) {
    const key = `${record.kind}:${record.skill}`;
    if (seen.has(key)) continue;
    seen.add(key);
    deduped.push(record);
  }
  return deduped;
}

/** @param {string} file */
function ensureUsageFile(file) {
  fs.mkdirSync(path.dirname(file), { recursive: true, mode: 0o700 });
  if (!fs.existsSync(file)) {
    fs.closeSync(fs.openSync(file, "a", 0o600));
  }
}

/** @param {string} file @param {Array<UsageRecord | UnrecognizedUsageRecord>} records */
function appendJsonLines(file, records) {
  const lines =
    records.map((record) => JSON.stringify(record)).join("\n") + "\n";
  fs.appendFileSync(file, lines, { mode: 0o600 });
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
 * @param {(record: import("./lib/skill-usage-scan").ScannedUsageRecord) => void} onRecord
 */
async function scanFile(file, diagnostics, onRecord) {
  await require("./lib/skill-usage-scan").scanFile(
    file,
    diagnostics,
    scanSkillMatchers,
    onRecord,
  );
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
  // Loaded here so the per-prompt `record` hook path never pays for it.
  const costReport = require("./lib/skill-usage-cost");
  const {
    createDiagnostics,
    readBoundedLines,
    recordReadFailure,
    recordSkippedLines,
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

  /** @type {import("./lib/skill-usage-cost").CostDeps} */
  const deps = {
    readLines: readBoundedLines,
    skipped: (input, count, reason) =>
      recordSkippedLines(diagnostics, input, count, reason),
    readFailure: (input, error) => recordReadFailure(diagnostics, input, error),
  };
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
  // Loaded here so the per-prompt `record` hook path never pays for them.
  const decisionReport = require("./lib/skill-usage-decision-requests");
  const { indexTranscripts } = require("./lib/skill-usage-cost");
  const {
    createDiagnostics,
    readBoundedLines,
    recordReadFailure,
    recordSkippedLines,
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
    readLines: readBoundedLines,
    skipped: (input, count, reason) =>
      recordSkippedLines(diagnostics, input, count, reason),
    readFailure: (input, error) => recordReadFailure(diagnostics, input, error),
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
  scanFile,
  readUsageRecords,
  runCli,
};
