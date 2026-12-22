// @ts-check

import { swappableLines } from "./host-commands.mjs";
import { nodeText, parseMarkdown, walk } from "./markdown.mjs";

/** @import {CommandBlock} from "./host-commands.mjs" */

/**
 * The parts of a generated page that `swappableLines` judges. The browser
 * reads the same parts from the rendered page (src/host-switch.mjs).
 * @param {string} markdown
 * @returns {CommandBlock[]}
 */
export function commandBlocks(markdown) {
  const nodes = parseMarkdown(markdown).children;
  return nodes.map((node, index) => {
    /** @type {string[]} */
    const lines = [];
    walk(node, (child) => {
      if (child.type === "inlineCode") lines.push(child.value);
      if (child.type === "code") lines.push(...child.value.split("\n"));
    });
    const previous = nodes[index - 1];
    const title =
      node.type === "code"
        ? /title="([^"]*)"/.exec(node.meta ?? "")?.[1]
        : null;
    return {
      label:
        node.type === "code"
          ? (title ?? (previous ? nodeText(previous) : null))
          : null,
      lines,
    };
  });
}

/**
 * Whether a page has a command the switch would change. Without one, the
 * switch would do nothing, so the page leaves it out.
 * @param {string} markdown
 * @param {ReadonlySet<string>} codexSkills
 */
export function needsHostSwitch(markdown, codexSkills) {
  return commandBlocks(markdown).some((block) =>
    swappableLines(block, codexSkills).includes(true),
  );
}
