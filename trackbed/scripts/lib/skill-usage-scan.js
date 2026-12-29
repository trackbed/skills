// @ts-check
"use strict";

const fs = require("fs");
const path = require("path");
const {
  PLATFORM_CODEX,
  asRecord,
  createJsonlObjectReader,
  isRecord,
  openCodexRollout,
  parseJsonObject,
  stringValue,
} = require("./trackbed-runtime");
const {
  addUsageRecord,
  finishUsageSummary,
  renderResult,
} = require("./skill-usage-report");
const {
  createDiagnostics,
  readDiagnosedLines,
  recordReadFailure,
  recordSkippedLines,
} = require("./skill-usage-input");

const MAX_NON_JSONL_COMPAT_BYTES = 1024 * 1024;

const SCAN_PRUNED_DIRS = new Set([
  ".cache",
  ".git",
  ".hg",
  ".next",
  ".npm",
  ".pnpm-store",
  ".svn",
  ".turbo",
  ".yarn",
  "build",
  "coverage",
  "dist",
  "node_modules",
]);

/**
 * @typedef {import("./skill-usage-input").UsageRecord} UsageRecord
 * @typedef {import("./skill-usage-input").BoundedLine} BoundedLine
 * @typedef {import("./skill-usage-input").UsageDiagnostics} UsageDiagnostics
 * @typedef {import("./skill-usage-report").UsageAccumulator} UsageAccumulator
 * @typedef {Omit<UsageRecord, "source"> & { source: "scan", file: string }} ScannedUsageRecord
 * @typedef {Object} SkillMatchers
 * @property {(text: unknown) => string[]} extractSlashSkillNames
 * @property {(text: string) => string[]} extractCodexSkillNames
 * @typedef {Object} CodexRolloutScan
 * @property {boolean} skipFile
 * @property {(boundedLine: BoundedLine) => void} readLine
 * @property {(diagnostics: UsageDiagnostics) => void} finish
 */

/**
 * @param {{ paths: string[], since: Date | null, limit: number | null, json?: boolean }} options
 * @param {SkillMatchers} skills
 */
async function scan({ paths, since, limit, json }, skills) {
  const diagnostics = createDiagnostics();
  /** @type {UsageAccumulator} */
  const accumulator = new Map();
  const visited = { directories: new Set(), files: new Set() };
  for (const entry of paths) {
    for await (const file of scanPath(
      path.resolve(entry),
      diagnostics,
      visited,
    )) {
      await scanFile(file, diagnostics, skills, (record) => {
        if (since) {
          const recordedAt = Date.parse(record.recordedAt);
          if (!Number.isFinite(recordedAt) || recordedAt < since.getTime()) {
            return;
          }
        }
        addUsageRecord(accumulator, record);
      });
    }
  }

  const summary = finishUsageSummary(accumulator, limit);
  return {
    diagnostics,
    output: renderResult(
      summary,
      diagnostics,
      json,
      paths.join(","),
      since,
      "explicit",
      "all",
      "all",
    ),
  };
}

/**
 * @param {string} entry
 * @param {UsageDiagnostics} diagnostics
 * @param {{ directories: Set<string>, files: Set<string> }} visited
 * @returns {AsyncGenerator<string, void, void>}
 */
async function* scanPath(entry, diagnostics, visited) {
  let stat;
  try {
    stat = await fs.promises.stat(entry, { bigint: true });
  } catch (error) {
    recordReadFailure(diagnostics, entry, error);
    return;
  }

  const isDirectory = stat.isDirectory();
  if (!isDirectory && !stat.isFile()) return;
  if (isDirectory && SCAN_PRUNED_DIRS.has(path.basename(entry))) return;

  let identity;
  try {
    // Device/inode also joins hardlinks; realpath covers aliases when no inode is supplied.
    identity =
      stat.ino !== 0n
        ? `inode:${stat.dev}:${stat.ino}`
        : `path:${await fs.promises.realpath(entry)}`;
  } catch (error) {
    recordReadFailure(diagnostics, entry, error);
    return;
  }
  const seen = isDirectory ? visited.directories : visited.files;
  if (seen.has(identity)) return;
  // Mark before recursion or consumption, including attempts that report a read failure.
  seen.add(identity);

  if (isDirectory) {
    let children;
    try {
      children = await fs.promises.readdir(entry);
    } catch (error) {
      recordReadFailure(diagnostics, entry, error);
      return;
    }
    children.sort((left, right) => left.localeCompare(right));
    for (const child of children) {
      yield* scanPath(path.join(entry, child), diagnostics, visited);
    }
    return;
  }

  yield entry;
}

/**
 * @param {string} file
 * @param {UsageDiagnostics} diagnostics
 * @param {SkillMatchers} skills
 * @param {(record: ScannedUsageRecord) => void} onRecord
 */
async function scanFile(file, diagnostics, skills, onRecord) {
  let parsedJsonLines = 0;
  let malformedLines = 0;
  let overlongLines = 0;
  let observedBytes = 0;
  let nonEmptyLines = 0;
  let rejectOversizedWholeDocument = false;
  let startsWithWholeDocumentArray = false;
  let streaming = false;
  /** @type {string[]} */
  let bufferedLines = [];
  /** @type {CodexRolloutScan | null} */
  let codexScan = null;

  /** @param {string} line */
  const processJsonLine = (line) => {
    let parsed;
    try {
      parsed = JSON.parse(line);
    } catch {
      malformedLines += 1;
      return;
    }
    parsedJsonLines += 1;
    for (const record of recordsFromScannedObject(parsed, file, skills)) {
      onRecord(record);
    }
  };

  const startStreamingJsonLines = () => {
    const linesToFlush = bufferedLines;
    streaming = true;
    bufferedLines = [];
    if (startsWithWholeDocumentArray) {
      rejectOversizedWholeDocument = true;
      return;
    }
    for (const line of linesToFlush) processJsonLine(line);
  };

  let readFailed = false;
  for await (const boundedLine of readDiagnosedLines(file, (error) => {
    readFailed = true;
    recordReadFailure(diagnostics, file, error);
  })) {
    if (codexScan) {
      codexScan.readLine(boundedLine);
      continue;
    }
    observedBytes += boundedLine.byteLength;
    const line = boundedLine.line || "";
    const isNonEmpty = boundedLine.overlong || line !== "";
    if (isNonEmpty) {
      nonEmptyLines += 1;
      if (nonEmptyLines === 1) {
        startsWithWholeDocumentArray =
          (boundedLine.overlong &&
            boundedLine.firstNonWhitespaceByte === 0x5b) ||
          line.trim() === "[";
        codexScan = boundedLine.overlong
          ? null
          : openCodexRolloutScan(line, file, skills, onRecord);
        // Leaving the loop closes the stream, so skipped threads are never parsed.
        if (codexScan?.skipFile) break;
        if (codexScan) continue;
      }
    }

    if (!streaming && observedBytes > MAX_NON_JSONL_COMPAT_BYTES) {
      startStreamingJsonLines();
    }
    if (!isNonEmpty || rejectOversizedWholeDocument) continue;

    if (boundedLine.overlong) {
      overlongLines += 1;
    } else if (!streaming) {
      bufferedLines.push(line);
    } else {
      processJsonLine(line);
    }
  }
  if (readFailed) {
    if (codexScan) {
      codexScan.finish(diagnostics);
      return;
    }
    if (!streaming) startStreamingJsonLines();
    if (parsedJsonLines > 0) {
      recordSkippedLines(diagnostics, file, overlongLines, "overlong JSONL");
      recordSkippedLines(diagnostics, file, malformedLines, "malformed JSONL");
    }
    return;
  }

  if (codexScan) {
    codexScan.finish(diagnostics);
    return;
  }

  if (streaming) {
    if (parsedJsonLines > 0 && !rejectOversizedWholeDocument) {
      recordSkippedLines(diagnostics, file, overlongLines, "overlong JSONL");
      recordSkippedLines(diagnostics, file, malformedLines, "malformed JSONL");
      return;
    }
    recordSkippedLines(
      diagnostics,
      file,
      nonEmptyLines,
      "non-JSONL input beyond the compatibility limit",
    );
    return;
  }

  const content = bufferedLines.join("\n");
  let parsed;
  let decoded = false;
  try {
    parsed = JSON.parse(content);
    decoded = true;
  } catch {
    // Fall through to JSONL or plaintext classification.
  }
  if (decoded) {
    for (const record of recordsFromScannedObject(parsed, file, skills)) {
      onRecord(record);
    }
    return;
  }

  for (const line of bufferedLines) processJsonLine(line);
  if (parsedJsonLines > 0) {
    recordSkippedLines(diagnostics, file, malformedLines, "malformed JSONL");
    return;
  }

  for (const skill of skills.extractSlashSkillNames(content)) {
    onRecord(scannedRecord({ skill, file }));
  }
}

/**
 * Returns a line reader when the first line opens a Codex rollout. Top-level
 * threads count explicit invocations in user messages, keyed by thread id.
 * @param {string} firstLine
 * @param {string} file
 * @param {SkillMatchers} skills
 * @param {(record: ScannedUsageRecord) => void} onRecord
 * @returns {CodexRolloutScan | null}
 */
function openCodexRolloutScan(firstLine, file, skills, onRecord) {
  const rollout = openCodexRollout(parseJsonObject(firstLine));
  if (!rollout) return null;
  const { skipFile, sessionId, prompts } = rollout;
  const reader = createJsonlObjectReader();
  return {
    skipFile,
    readLine(boundedLine) {
      const record = reader.readLine(boundedLine);
      if (!record) return;
      for (const { text, recordedAt } of prompts(record)) {
        for (const skill of new Set(skills.extractCodexSkillNames(text))) {
          onRecord(
            scannedRecord({
              skill,
              file,
              recordedAt,
              sessionId,
              platform: PLATFORM_CODEX,
            }),
          );
        }
      }
    },
    finish(diagnostics) {
      reader.reportSkipped((count, reason) =>
        recordSkippedLines(diagnostics, file, count, reason),
      );
    },
  };
}

/**
 * @param {unknown} input
 * @param {string} file
 * @param {SkillMatchers} skills
 * @returns {ScannedUsageRecord[]}
 */
function recordsFromScannedObject(input, file, skills) {
  if (Array.isArray(input)) {
    return input.flatMap((entry) =>
      recordsFromScannedObject(entry, file, skills),
    );
  }
  if (!isRecord(input)) return [];
  const record = input;
  const payload = asRecord(record.payload);

  const messages = Array.isArray(record.messages)
    ? record.messages
    : Array.isArray(payload.messages)
      ? payload.messages
      : null;
  if (messages) {
    return messages.flatMap((message) => {
      const messageRecord = asRecord(message);
      return recordsFromScannedObject(
        {
          ...messageRecord,
          session_id: messageRecord.session_id ?? record.session_id,
          sessionId: messageRecord.sessionId ?? record.sessionId,
        },
        file,
        skills,
      );
    });
  }

  if (!isUserMessage(record)) return [];
  const message = asRecord(record.message);
  const recordedAt = firstString(
    record.recordedAt,
    record.timestamp,
    record.created_at,
    record.createdAt,
    message.createdAt,
    message.timestamp,
  );
  return extractScannedPromptSkills(record, skills).map((skill) =>
    scannedRecord({
      skill,
      file,
      recordedAt,
      sessionId: firstString(
        record.session_id,
        record.sessionId,
        record.conversation_id,
        record.conversationId,
      ),
    }),
  );
}

/** @param {{ skill: string, file: string, recordedAt?: string, sessionId?: string, platform?: string }} input @returns {ScannedUsageRecord} */
function scannedRecord({
  skill,
  file,
  recordedAt = "",
  sessionId = "",
  platform = "",
}) {
  return {
    schemaVersion: 1,
    recordedAt,
    sessionId,
    cwd: "",
    platform,
    pluginVersion: "",
    event: "scan",
    skill,
    kind: "explicit",
    source: "scan",
    file,
  };
}

/** @param {Record<string, unknown>} input */
function isUserMessage(input) {
  const role = firstString(
    input.role,
    input.type,
    asRecord(input.message).role,
  );
  return !role || ["user", "human"].includes(role.toLowerCase());
}

/** @param {Record<string, unknown>} input @param {SkillMatchers} skills @returns {string[]} */
function extractScannedPromptSkills(input, skills) {
  const payload = asRecord(input.payload);
  const message = input.message;
  const messageRecord = asRecord(message);
  const payloadMessage = payload.message;
  const payloadMessageRecord = asRecord(payloadMessage);
  const roots = [
    input.prompt,
    typeof message === "string"
      ? message
      : [messageRecord.content, messageRecord.text],
    input.body,
    input.text,
    input.content,
    payload.prompt,
    typeof payloadMessage === "string"
      ? payloadMessage
      : [payloadMessageRecord.content, payloadMessageRecord.text],
    payload.body,
    payload.text,
    payload.content,
  ];

  return [
    ...new Set(
      roots
        .flatMap((root) => collectPromptText(root))
        .flatMap((text) => skills.extractSlashSkillNames(text)),
    ),
  ];
}

/** @param {unknown} value @param {number} [depth] @returns {string[]} */
function collectPromptText(value, depth = 0) {
  if (depth > 8) return [];
  if (typeof value === "string") return [value];
  if (Array.isArray(value)) {
    return value.flatMap((entry) => collectPromptText(entry, depth + 1));
  }
  if (!isRecord(value)) return [];

  const blockType = stringValue(value.type).toLowerCase();
  if (blockType && blockType !== "text" && blockType !== "input_text")
    return [];
  return [value.text, value.content].flatMap((entry) =>
    collectPromptText(entry, depth + 1),
  );
}

/** @param {...unknown} values */
function firstString(...values) {
  return values.find((value) => typeof value === "string") || "";
}

module.exports = { scan, scanFile };
