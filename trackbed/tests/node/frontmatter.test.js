"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");

const {
  codexName,
  formatFrontmatter,
  sanitizeDescription,
  splitFrontmatter,
} = require("../../scripts/convert-plugin/frontmatter");
const { decodeFrontmatter } = require("./converter-test-helpers");

test("manifest frontmatter keeps YAML collections while quoting legacy string fields", async () => {
  const [data] = await decodeFrontmatter([
    `---
name: Example Skill
description: [draft]
allowed-tools: [Read, Bash]
user-invocable: true
---
Body text`,
  ]);

  assert.deepEqual(data, {
    name: "Example Skill",
    description: "[draft]",
    "allowed-tools": ["Read", "Bash"],
    "user-invocable": true,
  });
});

test("splitFrontmatter separates the frontmatter text from the body", () => {
  assert.deepEqual(splitFrontmatter("---\nname: demo\n---\nBody\n---\nMore"), {
    frontmatter: "name: demo",
    body: "Body\n---\nMore",
  });
  assert.deepEqual(splitFrontmatter("---\r\nname: demo\r\n---\r\nBody"), {
    frontmatter: "name: demo",
    body: "Body",
  });
  for (const raw of ["Body only", "---\nname: unterminated"]) {
    assert.deepEqual(splitFrontmatter(raw), { frontmatter: null, body: raw });
  }
});

test("formatFrontmatter omits undefined fields without dropping false values", () => {
  const formatted = formatFrontmatter(
    {
      name: "sample",
      "argument-hint": undefined,
      "disable-model-invocation": false,
      "user-invocable": true,
    },
    "Instructions.",
  );

  assert.equal(
    formatted,
    `---
name: sample
disable-model-invocation: false
user-invocable: true
---

Instructions.`,
  );
});

test("codexName and sanitizeDescription normalize generated metadata", () => {
  assert.equal(codexName("Kramme:Review Bot/One"), "kramme:review-bot-one");
  assert.equal(
    sanitizeDescription("  A\n\nlong\t description  "),
    "A long description",
  );
  assert.equal(sanitizeDescription("abcdef", 5), "ab...");
});

test("component scalar fixtures decode through the manifest as Python and site consumers read them", async () => {
  const cases = JSON.parse(
    require("node:fs").readFileSync(
      require("node:path").join(
        __dirname,
        "../fixtures/component-scalars.json",
      ),
      "utf8",
    ),
  );
  const decoded = await decodeFrontmatter(
    cases.map(
      (/** @type {{ source: string }} */ fixture) =>
        `---\ndescription: ${fixture.source}\n---\n`,
    ),
  );
  for (const [index, fixture] of cases.entries()) {
    assert.equal(decoded[index].description, fixture.expected, fixture.name);
  }
});
