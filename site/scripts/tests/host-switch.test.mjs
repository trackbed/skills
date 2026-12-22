import assert from "node:assert/strict";
import { test } from "node:test";
import { swappableLines, toCodexCommand } from "../lib/host-commands.mjs";
import { commandBlocks, needsHostSwitch } from "../lib/host-switch.mjs";

const codexSkills = new Set(["trackbed:setup", "trackbed:pr:create"]);

/**
 * The commands in `markdown` as a Codex reader sees them.
 * @param {string} markdown
 */
function codexLines(markdown) {
  return commandBlocks(markdown).flatMap((block) => {
    const swappable = swappableLines(block, codexSkills);
    return block.lines.map((line, index) =>
      swappable[index] ? toCodexCommand(line) : line,
    );
  });
}

test("swaps the commands in an example block and leaves its comments", () => {
  const lines = [
    "# Not for /trackbed:setup",
    "/trackbed:pr:create --attach ~/a/b.png   # see /trackbed:setup",
    "",
    "  /trackbed:setup",
  ];

  assert.deepEqual(codexLines(["```slash", ...lines, "```"].join("\n")), [
    "# Not for /trackbed:setup",
    "$trackbed:pr:create --attach ~/a/b.png   # see /trackbed:setup",
    "",
    "  $trackbed:setup",
  ]);
});

test("swaps inline commands in tables, lists, and links", () => {
  const markdown = [
    "| Skill | Use |",
    "| --- | --- |",
    "| [`/trackbed:setup`](/skills/setup/) | Then `/trackbed:pr:create --draft` |",
    "",
    "- Run `/trackbed:setup`.",
  ].join("\n");

  assert.deepEqual(codexLines(markdown), [
    "$trackbed:setup",
    "$trackbed:pr:create --draft",
    "$trackbed:setup",
  ]);
});

test("leaves everything that is not a command for a Codex skill", () => {
  const spans = [
    "/plugin install trackbed@trackbed",
    "/reload-plugins",
    "/trackbed:claude:only",
    "/trackbed:<name>",
    "/trackbed:setup/SKILL.md",
    "trackbed:setup",
    "https://trackbed.dev/trackbed:setup",
  ];
  const markdown = spans.map((span) => `\`${span}\``).join(" and ");

  assert.deepEqual(codexLines(markdown), spans);
  assert.equal(needsHostSwitch(markdown, codexSkills), false);
});

test("leaves commands the source already shows for both hosts", () => {
  const pairs = [
    "Run `/trackbed:setup` or `$trackbed:setup`.",
    '```slash title="Claude Code"\n/trackbed:pr:create\n```',
    '```slash title="Codex"\n$trackbed:pr:create\n```',
    "**Claude Code**\n\n```slash\n/trackbed:setup\n```",
    "**Codex**\n\n```slash\n$trackbed:setup\n```",
  ].join("\n\n");
  assert.equal(needsHostSwitch(pairs, codexSkills), false);

  // Only the skill written both ways stays; its neighbor still swaps.
  assert.deepEqual(
    codexLines(
      "```slash\n/trackbed:setup\n$trackbed:setup\n/trackbed:pr:create\n```",
    ),
    ["/trackbed:setup", "$trackbed:setup", "$trackbed:pr:create"],
  );
});

test("leaves commands under a comment that names Claude Code", () => {
  const lines = [
    "# From Claude Code, use the other provider",
    "/trackbed:pr:create --provider codex",
    "",
    "/trackbed:setup",
    "# On Claude Code",
    "/trackbed:setup",
    "# On either host",
    "/trackbed:setup",
  ];

  assert.deepEqual(codexLines(["```slash", ...lines, "```"].join("\n")), [
    "# From Claude Code, use the other provider",
    "/trackbed:pr:create --provider codex",
    "",
    "$trackbed:setup",
    "# On Claude Code",
    "/trackbed:setup",
    "# On either host",
    "$trackbed:setup",
  ]);
});
