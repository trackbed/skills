// @ts-check

/**
 * Which commands on a page the host switch rewrites for Codex. This file runs
 * in the build and in the browser, so it imports nothing.
 */

/**
 * One top-level block of a page, such as a paragraph, a table, or a code block.
 * @typedef {object} CommandBlock
 * @property {string | null} label A code block's title, or the text just above it.
 * @property {string[]} lines Its inline code spans and lines of code, in order.
 */

const COMMAND = /^\s*([/$])(trackbed:\S+)/;

/**
 * For each line, whether the comment above it says it is for Claude Code. A
 * comment covers the lines below it up to a blank line or the next comment.
 * @param {string[]} lines
 */
function claudeCodeOnly(lines) {
  let covered = false;
  return lines.map((line) => {
    const text = line.trim();
    if (text === "") covered = false;
    if (text.startsWith("#")) covered = text.includes("Claude Code");
    return covered;
  });
}

/**
 * For each line, whether it is a command Codex readers should see with `$`.
 *
 * Only a leading `/trackbed:<skill>` counts, so comments, paths, URLs, and the
 * host's own commands stay as written. So does a command the source already
 * shows for both hosts: a code block labeled "Claude Code", or a skill the same
 * block also writes with `$`. Swapping those would print the Codex form twice.
 * A command under a comment that names Claude Code also stays, because it may
 * not work in Codex.
 *
 * @param {CommandBlock} block
 * @param {ReadonlySet<string>} codexSkills
 * @returns {boolean[]}
 */
export function swappableLines({ label, lines }, codexSkills) {
  const commands = lines.map((line) => COMMAND.exec(line));
  const writtenForCodex = new Set(
    commands.flatMap((match) => (match?.[1] === "$" ? [match[2]] : [])),
  );
  const claudeOnly = claudeCodeOnly(lines);
  return commands.map(
    (match, index) =>
      match?.[1] === "/" &&
      label?.trim() !== "Claude Code" &&
      !claudeOnly[index] &&
      codexSkills.has(match[2]) &&
      !writtenForCodex.has(match[2]),
  );
}

/**
 * The Codex form of a line that `swappableLines` accepted.
 * @param {string} line
 */
export function toCodexCommand(line) {
  return line.replace("/", () => "$");
}
