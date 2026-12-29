// @ts-check
"use strict";

const fs = require("fs");
const {
  asRecord,
  createJsonlObjectReader,
  stringValue,
} = require("./trackbed-runtime");

const MAX_JSONL_LINE_BYTES = 1024 * 1024;

/**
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
 *
 * @typedef {{ line: string | null, byteLength: number, overlong: boolean, firstNonWhitespaceByte: number | null }} BoundedLine
 * @typedef {{ skippedLines: number, readFailures: number }} UsageDiagnostics
 * @typedef {Object} TranscriptDeps
 * @property {(file: string) => AsyncIterable<Pick<BoundedLine, "line" | "overlong">>} readLines
 * @property {(file: string, count: number, reason: string) => void} skipped
 * @property {(file: string, error: unknown) => void} readFailure
 */

/**
 * @param {string} file
 * @returns {AsyncGenerator<BoundedLine, void, void>}
 */
async function* readBoundedLines(file) {
  const input = fs.createReadStream(file);
  /** @type {Buffer[]} */
  let chunks = [];
  let bufferedBytes = 0;
  let byteLength = 0;
  let overlong = false;
  /** @type {number | null} */
  let firstNonWhitespaceByte = null;

  /** @param {Buffer} segment */
  const appendSegment = (segment) => {
    byteLength += segment.length;
    if (firstNonWhitespaceByte == null) {
      for (const byte of segment) {
        if (byte !== 0x09 && byte !== 0x0d && byte !== 0x20) {
          firstNonWhitespaceByte = byte;
          break;
        }
      }
    }
    if (overlong || segment.length === 0) return;
    if (bufferedBytes + segment.length > MAX_JSONL_LINE_BYTES) {
      chunks = [];
      bufferedBytes = 0;
      overlong = true;
      return;
    }
    chunks.push(segment);
    bufferedBytes += segment.length;
  };

  /** @param {boolean} hasNewline @returns {BoundedLine} */
  const finishLine = (hasNewline) => {
    if (hasNewline) byteLength += 1;
    let line = null;
    if (!overlong) {
      /** @type {Buffer<ArrayBufferLike>} */
      let buffer = Buffer.alloc(0);
      if (chunks.length === 1) {
        buffer = chunks[0];
      } else if (chunks.length > 1) {
        buffer = Buffer.concat(chunks, bufferedBytes);
      }
      if (buffer.at(-1) === 0x0d) buffer = buffer.subarray(0, -1);
      line = buffer.toString("utf8");
    }
    const result = {
      line,
      byteLength,
      overlong,
      firstNonWhitespaceByte,
    };
    chunks = [];
    bufferedBytes = 0;
    byteLength = 0;
    overlong = false;
    firstNonWhitespaceByte = null;
    return result;
  };

  try {
    for await (const value of input) {
      const chunk = Buffer.isBuffer(value) ? value : Buffer.from(value);
      let start = 0;
      while (start < chunk.length) {
        const newline = chunk.indexOf(0x0a, start);
        const end = newline === -1 ? chunk.length : newline;
        appendSegment(chunk.subarray(start, end));
        if (newline === -1) break;
        yield finishLine(true);
        start = newline + 1;
      }
    }
    if (byteLength > 0 || overlong) yield finishLine(false);
  } finally {
    input.destroy();
  }
}

/**
 * @param {string} file
 * @param {(error: unknown) => void} onReadFailure
 * @returns {AsyncGenerator<BoundedLine, void, void>}
 */
function readDiagnosedLines(file, onReadFailure) {
  return diagnosedLines(() => readBoundedLines(file), onReadFailure);
}

/**
 * Only opening or advancing the input can fail a read. Leave errors from
 * the consumer alone and close the iterator if the consumer stops early.
 * @template T
 * @param {() => AsyncIterable<T>} open
 * @param {(error: unknown) => void} onReadFailure
 * @returns {AsyncGenerator<T, void, void>}
 */
async function* diagnosedLines(open, onReadFailure) {
  let lines;
  try {
    lines = open()[Symbol.asyncIterator]();
  } catch (error) {
    onReadFailure(error);
    return;
  }
  try {
    while (true) {
      let next;
      try {
        next = await lines.next();
      } catch (error) {
        onReadFailure(error);
        return;
      }
      if (next.done) return;
      yield next.value;
    }
  } finally {
    await lines.return?.();
  }
}

/** @param {UsageDiagnostics} diagnostics @returns {TranscriptDeps} */
function transcriptInputs(diagnostics) {
  return {
    readLines: readBoundedLines,
    skipped: (file, count, reason) =>
      recordSkippedLines(diagnostics, file, count, reason),
    readFailure: (file, error) => recordReadFailure(diagnostics, file, error),
  };
}

/**
 * A transcript yields facts only after a complete read. Bad lines can be
 * skipped, and still count toward diagnostics if a later read fails.
 * @template T
 * @param {string} file
 * @param {TranscriptDeps} deps
 * @param {{acceptLine?: (line: string) => boolean, read: (record: Record<string, unknown>) => void, finish: () => T}} scanner
 * @returns {Promise<T | null>}
 */
async function readTranscript(file, deps, scanner) {
  const reader = createJsonlObjectReader(scanner.acceptLine);
  let failed = false;
  const lines = diagnosedLines(
    () => deps.readLines(file),
    (error) => {
      failed = true;
      deps.readFailure(file, error);
    },
  );
  for await (const line of lines) {
    const record = reader.readLine(line);
    if (record) scanner.read(record);
  }
  reader.reportSkipped((count, reason) => deps.skipped(file, count, reason));
  return failed ? null : scanner.finish();
}

/**
 * @param {string} file
 * @param {UsageDiagnostics} diagnostics
 * @param {(record: UsageRecord) => void} onRecord
 * @param {boolean} ignoreMissing
 * @param {(skill: string) => string} recordedSkillName
 * @param {(record: UnrecognizedUsageRecord) => void} [onUnrecognized] Without it, unrecognized-skill records are ignored.
 */
async function readUsageRecords(
  file,
  diagnostics,
  onRecord,
  ignoreMissing,
  recordedSkillName,
  onUnrecognized,
) {
  let invalidLines = 0;
  const reader = createJsonlObjectReader();

  for await (const boundedLine of readDiagnosedLines(file, (error) => {
    if (!(ignoreMissing && asRecord(error).code === "ENOENT")) {
      recordReadFailure(diagnostics, file, error);
    }
  })) {
    const json = reader.readLine(boundedLine);
    if (!json) continue;
    const record = normalizeUsageRecord(json, recordedSkillName);
    if (!record) invalidLines += 1;
    else if ("unrecognizedSkill" in record) onUnrecognized?.(record);
    else onRecord(record);
  }

  reader.reportSkipped((count, reason) =>
    recordSkippedLines(diagnostics, file, count, reason),
  );
  recordSkippedLines(diagnostics, file, invalidLines, "invalid usage record");
}

/**
 * @param {Record<string, unknown>} record
 * @param {(skill: string) => string} recordedSkillName
 * @returns {UsageRecord | UnrecognizedUsageRecord | null}
 */
function normalizeUsageRecord(record, recordedSkillName) {
  const kind = record.kind === "tool" ? "tool" : "explicit";
  /** @type {Omit<UsageRecord, "skill">} */
  const fields = {
    schemaVersion: 1,
    recordedAt: stringValue(record.recordedAt),
    sessionId: stringValue(record.sessionId),
    cwd: stringValue(record.cwd),
    platform: stringValue(record.platform),
    pluginVersion: stringValue(record.pluginVersion),
    event: stringValue(record.event),
    kind,
    source: kind === "tool" ? "tool_input" : "prompt",
  };
  if (typeof record.skill === "string") {
    return { ...fields, skill: recordedSkillName(record.skill) };
  }
  if (typeof record.unrecognizedSkill === "string") {
    return { ...fields, unrecognizedSkill: record.unrecognizedSkill };
  }
  return null;
}

/** @returns {UsageDiagnostics} */
function createDiagnostics() {
  return {
    skippedLines: 0,
    readFailures: 0,
  };
}

/** @param {UsageDiagnostics} diagnostics */
function hasDiagnostics(diagnostics) {
  return diagnostics.skippedLines > 0 || diagnostics.readFailures > 0;
}

/**
 * @param {UsageDiagnostics} diagnostics
 * @param {string} file
 * @param {number} count
 * @param {string} reason
 */
function recordSkippedLines(diagnostics, file, count, reason) {
  if (count === 0) return;
  diagnostics.skippedLines += count;
  const noun = count === 1 ? "line" : "lines";
  process.stderr.write(
    `skill-usage: skipped ${count} ${reason} ${noun} file=${file}\n`,
  );
}

/**
 * @param {UsageDiagnostics} diagnostics
 * @param {string} file
 * @param {unknown} error
 */
function recordReadFailure(diagnostics, file, error) {
  diagnostics.readFailures += 1;
  const reason =
    typeof asRecord(error).code === "string"
      ? String(asRecord(error).code)
      : "UNKNOWN";
  process.stderr.write(
    `skill-usage: read failure file=${file} reason=${reason}\n`,
  );
}

module.exports = {
  createDiagnostics,
  hasDiagnostics,
  readBoundedLines,
  readDiagnosedLines,
  readTranscript,
  transcriptInputs,
  readUsageRecords,
  recordReadFailure,
  recordSkippedLines,
};
