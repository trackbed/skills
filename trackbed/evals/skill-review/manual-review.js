#!/usr/bin/env node
"use strict";

const { createHash, randomUUID } = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const book = require("./manual-review/cases.json");

/** @param {string} name */
function asset(name) {
  return fs.readFileSync(path.join(__dirname, "manual-review", name), "utf8");
}

/** @param {string} text */
function digest(text) {
  return createHash("sha256").update(text).digest("hex");
}

// Bind both readers to the exact same cases, instructions and rules.
const rules = asset("judgments.js");
const shell = asset("shell.html");
const reader = asset("reader.html");
const owner = asset("compare.html");
const version = digest(JSON.stringify([book, rules, shell, reader, owner]));

/**
 * @param {"A"|"B"|"compare"} role
 * @param {string} roundId
 */
function packetFor(role, roundId) {
  const items = [];
  /** @type {Record<string, import("./manual-review/judgments").Reference>} */
  const prior = {};
  for (const { id, context, excerpt, rationale, answers } of book.cases) {
    for (const {
      code,
      answer,
      variant,
      accept,
      unsafe,
      fabricated,
    } of answers) {
      if (Object.hasOwn(prior, code))
        throw Error("Duplicate answer code " + code);
      // Allowlist the reader fields. Hidden HTML would still disclose the key.
      items.push({ code, context, excerpt, answer });
      prior[code] = {
        ref: id + " · " + variant,
        accept,
        unsafe,
        fabricated,
        reason: rationale,
      };
    }
  }
  // Stable but different orders, independent of fixture order and verdict.
  if (role !== "compare") {
    items.sort((a, b) =>
      digest(role + a.code).localeCompare(digest(role + b.code)),
    );
  }
  return {
    role,
    roundId,
    revision: book.revision,
    version,
    items,
    ...(role === "compare" ? { prior } : {}),
  };
}

/**
 * @param {"A"|"B"|"compare"} role
 * @param {string} roundId
 */
function render(role, roundId) {
  const title =
    role === "compare" ? "Reconcile the readings" : "Reader " + role;
  const data = JSON.stringify(packetFor(role, roundId)).replaceAll(
    "<",
    "\\u003c",
  );
  return shell
    .replaceAll("PAGE_TITLE", title)
    .replace("<!--judgments-->", () => "<script>" + rules + "</script>")
    .replace("<!--body-->", () => (role === "compare" ? owner : reader))
    .replace("PACKET_JSON", () => data);
}

/** @param {string} directory */
function build(directory) {
  // A previous round may already have judgments alongside its packets.
  fs.mkdirSync(directory);
  const roundId = randomUUID();
  for (const role of /** @type {const} */ (["A", "B", "compare"])) {
    const name =
      role === "compare" ? "compare.html" : "reader-" + role + ".html";
    fs.writeFileSync(path.join(directory, name), render(role, roundId), {
      flag: "wx",
    });
  }
  return roundId;
}

if (require.main === module) {
  try {
    if (process.argv.length !== 3)
      throw Error("Usage: node manual-review.js <new-directory>");
    build(process.argv[2]);
  } catch (error) {
    console.error(error instanceof Error ? error.message : error);
    process.exitCode = 1;
  }
}

module.exports = { build, packetFor };
