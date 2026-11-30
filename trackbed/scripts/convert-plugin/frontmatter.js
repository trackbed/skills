"use strict";

const YAML = require("yaml");

const CODEX_DESCRIPTION_MAX_LENGTH = 1024;
const YAML_STRINGIFY_OPTIONS = { lineWidth: 0 };

/** @param {unknown} value */
function stripWrappingQuotes(value) {
  const trimmed = String(value ?? "").trim();
  if (!trimmed) return "";
  if (
    (trimmed.startsWith('"') && trimmed.endsWith('"')) ||
    (trimmed.startsWith("'") && trimmed.endsWith("'")) ||
    (trimmed.startsWith("`") && trimmed.endsWith("`"))
  ) {
    return trimmed.slice(1, -1);
  }
  return trimmed;
}

/** @param {unknown} value */
function normalizeName(value) {
  const trimmed = String(value ?? "").trim();
  if (!trimmed) return "item";
  const normalized = trimmed
    .toLowerCase()
    .replace(/[\\/]+/g, "-")
    .replace(/[:\s]+/g, "-")
    .replace(/[^a-z0-9_-]+/g, "-")
    .replace(/-+/g, "-")
    .replace(/^-+|-+$/g, "");
  return normalized || "item";
}

/** @param {unknown} value */
function codexName(value) {
  const trimmed = String(value ?? "").trim();
  if (!trimmed) return "item";
  const normalized = trimmed
    .toLowerCase()
    .replace(/[\\/]+/g, "-")
    .replace(/\s+/g, "-")
    .replace(/[^a-z0-9_:-]+/g, "-")
    .replace(/-+/g, "-")
    .replace(/^-+|-+$/g, "");
  return normalized || "item";
}

/** @param {unknown} value @param {number} [maxLength] */
function sanitizeDescription(value, maxLength = CODEX_DESCRIPTION_MAX_LENGTH) {
  const normalized = String(value ?? "")
    .replace(/\s+/g, " ")
    .trim();
  if (normalized.length <= maxLength) return normalized;
  const ellipsis = "...";
  return (
    normalized.slice(0, Math.max(0, maxLength - ellipsis.length)).trimEnd() +
    ellipsis
  );
}

/** @param {string} base @param {Set<string>} used */
function uniqueName(base, used) {
  if (!used.has(base)) {
    used.add(base);
    return base;
  }
  let index = 2;
  while (used.has(`${base}-${index}`)) {
    index += 1;
  }
  const name = `${base}-${index}`;
  used.add(name);
  return name;
}

/**
 * Splits a component file into its frontmatter text and its body. The
 * frontmatter manifest supplies the decoded fields.
 *
 * @param {string} raw
 * @returns {{ frontmatter: string | null, body: string }}
 */
function splitFrontmatter(raw) {
  const lines = raw.split(/\r?\n/);
  if (lines[0].trim() !== "---") {
    return { frontmatter: null, body: raw };
  }

  const endIndex = findClosingFrontmatterDelimiter(lines);
  if (endIndex === -1) {
    return { frontmatter: null, body: raw };
  }

  return {
    frontmatter: lines.slice(1, endIndex).join("\n"),
    body: lines.slice(endIndex + 1).join("\n"),
  };
}

/** @param {string[]} lines */
function findClosingFrontmatterDelimiter(lines) {
  for (let i = 1; i < lines.length; i += 1) {
    if (lines[i].trim() === "---") return i;
  }
  return -1;
}

/** @param {Record<string, unknown>} data @param {string} body */
function formatFrontmatter(data, body) {
  const frontmatter = stripUndefinedEntries(data);
  const yaml = YAML.stringify(frontmatter, YAML_STRINGIFY_OPTIONS).trimEnd();

  if (yaml.trim().length === 0) {
    return body;
  }

  return ["---", yaml, "---", "", body].join("\n");
}

/** @param {Record<string, unknown>} data */
function stripUndefinedEntries(data) {
  /** @type {Record<string, unknown>} */
  const result = {};
  for (const [key, value] of Object.entries(data ?? {})) {
    if (value !== undefined) {
      result[key] = value;
    }
  }
  return result;
}

module.exports = {
  codexName,
  formatFrontmatter,
  normalizeName,
  sanitizeDescription,
  splitFrontmatter,
  stripWrappingQuotes,
  uniqueName,
};
