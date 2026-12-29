// @ts-check
"use strict";

const {
  PLATFORM_CLAUDE_CODE,
  PLATFORM_CODEX,
  escapeControlCharacters,
  stringValue,
  trackbedSetting,
} = require("./trackbed-runtime");
const {
  createDiagnostics,
  hasDiagnostics,
  readUsageRecords,
} = require("./skill-usage-input");

/**
 * @typedef {import("./skill-usage-input").UsageRecord} UsageRecord
 * @typedef {import("./skill-usage-input").UnrecognizedUsageRecord} UnrecognizedUsageRecord
 * @typedef {import("./skill-usage-input").UsageDiagnostics} UsageDiagnostics
 */

const WEEK_MS = 7 * 24 * 60 * 60 * 1000;
// `report` warns when the last 7 days hold under a quarter of the weekly
// median of the 8 weeks before them. Below a median of 20 records a week, a
// stopped recorder and a quiet stretch look the same.
const CAPTURE_BASELINE_WEEKS = 8;
const CAPTURE_DROP_RATIO = 0.25;
const CAPTURE_MIN_WEEKLY_MEDIAN = 20;

/**
 * @typedef {Object} UsageSummaryRow
 * @property {string} skill
 * @property {number} total
 * @property {number} explicit
 * @property {number} tool
 * @property {number} sessions
 * @property {string | null} firstUsedAt
 * @property {string | null} lastUsedAt
 *
 * @typedef {{ skill: string, total: string, explicit: string, tool: string, sessions: string, first: string, last: string }} PrintableUsageRow
 * @typedef {Map<string, Omit<UsageSummaryRow, "sessions"> & { sessions: Set<string> }>} UsageAccumulator
 */

/**
 * @param {{ since: Date | null, kind: string, platform: string, platforms: string[], pluginVersion: string, limit: number | null, json?: boolean }} options
 * @param {string} file
 * @param {boolean} ignoreMissing
 * @param {(skill: string) => string} recordedSkillName
 */
async function report(options, file, ignoreMissing, recordedSkillName) {
  const { since, kind, platform, platforms, pluginVersion, limit, json } =
    options;
  const recordedPlatform = platform === "unknown" ? "" : platform;
  const recordedPluginVersion =
    pluginVersion === "unknown" ? "" : pluginVersion;

  const knownPlatforms = [
    "all",
    "unknown",
    PLATFORM_CLAUDE_CODE,
    PLATFORM_CODEX,
    trackbedSetting(process.env, "TRACKBED_AGENT_PLATFORM"),
  ];
  const unseenPlatforms = new Set(
    platforms.filter((label) => !knownPlatforms.includes(label)),
  );

  /** @param {UsageRecord | UnrecognizedUsageRecord} record */
  const selected = (record) => {
    if (kind !== "all" && record.kind !== kind) return false;
    if (platform !== "all" && record.platform !== recordedPlatform) {
      return false;
    }
    if (
      pluginVersion !== "all" &&
      record.pluginVersion !== recordedPluginVersion
    ) {
      return false;
    }
    if (!since) return true;
    const recordedAt = Date.parse(record.recordedAt);
    return Number.isFinite(recordedAt) && recordedAt >= since.getTime();
  };

  const diagnostics = createDiagnostics();
  /** @type {UsageAccumulator} */
  const accumulator = new Map();
  const now = Date.now();
  const weeklyCounts = new Array(CAPTURE_BASELINE_WEEKS + 1).fill(0);
  let unrecognizedEvents = 0;
  let latestUnrecognizedSkill = "";
  await readUsageRecords(
    file,
    diagnostics,
    (record) => {
      unseenPlatforms.delete(record.platform);
      countRecordWeek(weeklyCounts, now, record.recordedAt);
      if (selected(record)) addUsageRecord(accumulator, record);
    },
    ignoreMissing,
    recordedSkillName,
    (record) => {
      unseenPlatforms.delete(record.platform);
      if (!selected(record)) return;
      unrecognizedEvents += 1;
      // The recorder appends in order, so the last match is the latest.
      latestUnrecognizedSkill = record.unrecognizedSkill;
    },
  );
  const unknownPlatform = unseenPlatforms.values().next().value;
  if (unknownPlatform !== undefined) {
    return { unknownPlatform };
  }
  recordUnrecognizedSkillEvents(
    diagnostics,
    file,
    unrecognizedEvents,
    latestUnrecognizedSkill,
  );

  const summary = finishUsageSummary(accumulator, limit);
  return {
    diagnostics,
    output: renderResult(
      summary,
      diagnostics,
      json,
      file,
      since,
      kind,
      platform,
      pluginVersion,
    ),
    captureWarning: captureGapWarning(weeklyCounts),
  };
}

/**
 * @param {UsageAccumulator} bySkill
 * @param {Pick<UsageRecord, "skill" | "kind" | "sessionId" | "recordedAt">} record
 */
function addUsageRecord(bySkill, record) {
  const key = record.skill;
  let entry = bySkill.get(key);
  if (!entry) {
    entry = {
      skill: key,
      total: 0,
      explicit: 0,
      tool: 0,
      firstUsedAt: null,
      lastUsedAt: null,
      sessions: new Set(),
    };
    bySkill.set(key, entry);
  }

  entry.total += 1;
  if (record.kind === "tool") entry.tool += 1;
  else entry.explicit += 1;
  if (record.sessionId) entry.sessions.add(record.sessionId);

  const timestamp = stringValue(record.recordedAt);
  if (timestamp) {
    if (!entry.firstUsedAt || timestamp < entry.firstUsedAt) {
      entry.firstUsedAt = timestamp;
    }
    if (!entry.lastUsedAt || timestamp > entry.lastUsedAt) {
      entry.lastUsedAt = timestamp;
    }
  }
}

/**
 * @param {UsageAccumulator} bySkill
 * @param {number | null} limit
 * @returns {UsageSummaryRow[]}
 */
function finishUsageSummary(bySkill, limit) {
  const rows = [...bySkill.values()]
    .map((entry) => ({
      ...entry,
      sessions: entry.sessions.size,
    }))
    .sort((a, b) => b.total - a.total || a.skill.localeCompare(b.skill));

  return limit == null ? rows : rows.slice(0, limit);
}

/**
 * Counts selected Skill tool events that named this plugin but no shipped
 * skill. They stay out of the totals, so they count as skipped lines.
 * @param {UsageDiagnostics} diagnostics
 * @param {string} file
 * @param {number} count
 * @param {string} latest
 */
function recordUnrecognizedSkillEvents(diagnostics, file, count, latest) {
  if (count === 0) return;
  diagnostics.skippedLines += count;
  const noun = count === 1 ? "event" : "events";
  process.stderr.write(
    `skill-usage: skipped ${count} unrecognized skill ${noun} latest=${latest} file=${file}\n`,
  );
}

/**
 * Adds a record to `counts[n]`, the 7-day window ending `n` weeks before
 * `now`. Unparseable and future timestamps fall in no window.
 * @param {number[]} counts
 * @param {number} now
 * @param {string} recordedAt
 */
function countRecordWeek(counts, now, recordedAt) {
  const week = Math.floor((now - Date.parse(recordedAt)) / WEEK_MS);
  if (week >= 0 && week < counts.length) counts[week] += 1;
}

/**
 * Returns a warning when the last 7 days fall far below the weekly median before them,
 * which is how a recorder that stops matching skill names shows up.
 * @param {number[]} counts Weekly record counts, most recent first.
 */
function captureGapWarning([recent, ...baselineWeeks]) {
  const { median } = require("./skill-usage-cost");
  const baseline = median(baselineWeeks) ?? 0;
  if (
    baseline < CAPTURE_MIN_WEEKLY_MEDIAN ||
    recent >= baseline * CAPTURE_DROP_RATIO
  ) {
    return "";
  }
  return `skill-usage: warning: ${recent} records in the last 7 days against a weekly median of ${baseline} over the previous ${CAPTURE_BASELINE_WEEKS} weeks; recording may have stopped, or usage fell\n`;
}

/**
 * @param {UsageSummaryRow[]} summary
 * @param {UsageDiagnostics} diagnostics
 * @param {boolean | undefined} json
 * @param {string} file
 * @param {Date | null} since
 * @param {string} kind
 * @param {string} platform
 * @param {string} pluginVersion
 */
function renderResult(
  summary,
  diagnostics,
  json,
  file,
  since,
  kind,
  platform,
  pluginVersion,
) {
  if (json) {
    const result = hasDiagnostics(diagnostics)
      ? { summary, diagnostics }
      : summary;
    return JSON.stringify(result, null, 2) + "\n";
  }

  const table = renderTable(
    summary,
    file,
    since,
    kind,
    platform,
    pluginVersion,
  );
  const diagnosticLine = hasDiagnostics(diagnostics)
    ? `diagnostics skippedLines=${diagnostics.skippedLines} readFailures=${diagnostics.readFailures}\n`
    : "";
  return table + diagnosticLine;
}

/** @param {UsageSummaryRow[]} rows @param {string} file @param {Date | null} since @param {string} kind @param {string} platform @param {string} pluginVersion */
function renderTable(rows, file, since, kind, platform, pluginVersion) {
  if (rows.length === 0) {
    return "No skill usage records found.\n";
  }

  /** @type {PrintableUsageRow[]} */
  const printableRows = rows.map((row) => ({
    skill: row.skill,
    total: String(row.total),
    explicit: String(row.explicit),
    tool: String(row.tool),
    sessions: String(row.sessions),
    first: compactDate(row.firstUsedAt),
    last: compactDate(row.lastUsedAt),
  }));

  /** @type {Array<[string, keyof PrintableUsageRow]>} */
  const columns = [
    ["Skill", "skill"],
    ["Total", "total"],
    ["Explicit", "explicit"],
    ["Tool", "tool"],
    ["Sessions", "sessions"],
    ["First Used", "first"],
    ["Last Used", "last"],
  ];
  const widths = columns.map(([label, key]) =>
    Math.max(label.length, ...printableRows.map((row) => row[key].length)),
  );

  const header = columns
    .map(([label], index) => label.padEnd(widths[index]))
    .join("  ");
  const divider = widths.map((width) => "-".repeat(width)).join("  ");
  const body = printableRows
    .map((row) =>
      columns
        .map(([, key], index) => row[key].padEnd(widths[index]))
        .join("  "),
    )
    .join("\n");

  const filters = [
    `file=${file}`,
    since ? `since=${since.toISOString()}` : null,
    kind !== "all" ? `kind=${kind}` : null,
    platform !== "all" ? `platform=${escapeControlCharacters(platform)}` : null,
    pluginVersion !== "all" ? `pluginVersion=${pluginVersion}` : null,
  ].filter(Boolean);

  return `${filters.join(" ")}\n${header}\n${divider}\n${body}\n`;
}

/** @param {string | null} value */
function compactDate(value) {
  if (!value) return "-";
  return value.replace("T", " ").replace(/\.\d{3}Z$/, "Z");
}

module.exports = {
  addUsageRecord,
  finishUsageSummary,
  renderResult,
  report,
};
