// @ts-check

import {
  existsSync,
  mkdirSync,
  readdirSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import path from "node:path";
import { stringify } from "yaml";

/** @import {SiteContent} from "./build-site.mjs" */

/**
 * Make `directory` hold exactly `files`, keyed by path inside it. A file that
 * already has the right content is left alone, so a running dev server reloads
 * only what changed.
 * @param {string} directory
 * @param {Map<string, string>} files
 */
function replaceFiles(directory, files) {
  mkdirSync(directory, { recursive: true });
  for (const [name, content] of files) {
    const file = path.join(directory, name);
    if (existsSync(file) && readFileSync(file, "utf8") === content) continue;
    mkdirSync(path.dirname(file), { recursive: true });
    writeFileSync(file, content);
  }
  for (const entry of readdirSync(directory, {
    recursive: true,
    withFileTypes: true,
  })) {
    if (entry.isDirectory()) continue;
    const file = path.join(entry.parentPath, entry.name);
    if (!files.has(path.relative(directory, file))) rmSync(file);
  }
}

/**
 * Replace the generated content: one Markdown file per page in `contentDir`,
 * and the sidebar and Codex skill names in `generatedDir`.
 * @param {Pick<SiteContent, "pages" | "sidebar" | "codexSkills">} site
 * @param {{contentDir: string, generatedDir: string}} paths
 */
export function writeSite(site, { contentDir, generatedDir }) {
  replaceFiles(
    contentDir,
    new Map(
      site.pages.map((page) => [
        path.normalize(`${page.slug}.md`),
        `---\n${stringify(page.frontmatter, { lineWidth: 0 })}---\n\n${page.body}\n`,
      ]),
    ),
  );
  replaceFiles(
    generatedDir,
    new Map([
      [
        "site.json",
        `${JSON.stringify({ sidebar: site.sidebar, codexSkills: site.codexSkills }, null, 2)}\n`,
      ],
    ]),
  );
}
