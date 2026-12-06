// @ts-check
"use strict";

const fs = require("fs/promises");
const path = require("path");
const { pathExists, readText, writeText } = require("./filesystem");

/**
 * Apply the bundle's Markdown rewrite to copied resource files.
 *
 * @param {string} sourceDir @param {string} targetDir @param {(markdown: string) => string} rewriteMarkdown
 */
async function rewriteCodexMarkdownResourcesFromSource(
  sourceDir,
  targetDir,
  rewriteMarkdown,
) {
  const entries = await fs.readdir(sourceDir, { withFileTypes: true });
  for (const entry of entries) {
    const sourcePath = path.join(sourceDir, entry.name);
    const targetPath = path.join(targetDir, entry.name);
    if (entry.isDirectory()) {
      if (!(await pathExists(targetPath))) {
        continue;
      }
      await rewriteCodexMarkdownResourcesFromSource(
        sourcePath,
        targetPath,
        rewriteMarkdown,
      );
      continue;
    }
    if (
      !entry.isFile() ||
      path.extname(entry.name) !== ".md" ||
      entry.name === "SKILL.md"
    ) {
      continue;
    }
    const source = await readText(targetPath);
    const transformed = rewriteMarkdown(source);
    if (transformed !== source) {
      await writeText(targetPath, transformed);
    }
  }
}

module.exports = {
  rewriteCodexMarkdownResourcesFromSource,
};
