import assert from "node:assert/strict";
import {
  existsSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  statSync,
  utimesSync,
} from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { buildSite } from "../lib/build-site.mjs";
import { loadComponents } from "../lib/components.mjs";
import {
  CATALOG_PATH,
  listsComponentMentions,
  PLUGIN_MANIFEST_PATH,
  TASKS_PAGE,
} from "../lib/config.mjs";
import { isAbsoluteUrl, parseMarkdown, walk } from "../lib/markdown.mjs";
import { flagsIn } from "../lib/usage.mjs";
import { writeSite } from "../lib/write-site.mjs";

const repoRoot = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "../../..",
);
/** @param {string} repoPath */
const readJson = (repoPath) =>
  JSON.parse(readFileSync(path.join(repoRoot, repoPath), "utf8"));

// These run against the repository itself: they fail when a README section, a
// guide, or a component stops fitting the site, which is what CI is for.
const site = buildSite(repoRoot);
const pagesBySlug = new Map(site.pages.map((page) => [page.slug, page]));

/** @typedef {import("../lib/build-site.mjs").SidebarGroup} SidebarGroup */

/**
 * @param {SidebarGroup["items"]} items
 * @returns {string[]}
 */
function sidebarSlugs(items) {
  return items.flatMap((item) =>
    "items" in item ? sidebarSlugs(item.items) : [item.slug],
  );
}

test("gives every shipped skill and agent a page", () => {
  const catalog = readJson(CATALOG_PATH);
  const titles = new Set(site.pages.map((page) => page.frontmatter.title));

  for (const component of [...catalog.skills, ...catalog.agents]) {
    assert.ok(titles.has(component.name), `no page for ${component.name}`);
  }
  assert.equal(site.pages.length, pagesBySlug.size, "two pages share a slug");
  assert.equal(site.version, readJson(PLUGIN_MANIFEST_PATH).version);
});

test("puts every page except the home page in the sidebar, once", () => {
  const slugs = sidebarSlugs(site.sidebar);

  assert.deepEqual(
    [...slugs].sort(),
    [...pagesBySlug.keys()].filter((slug) => slug !== "index").sort(),
  );
});

test("workflow examples use available skills and flags on the named host", () => {
  const { skills } = loadComponents(repoRoot);
  const byName = new Map(skills.map((skill) => [skill.name, skill]));
  for (const { slug, body } of site.pages) {
    if (!listsComponentMentions(slug)) continue;
    walk(parseMarkdown(body), (node, ancestors) => {
      if (node.type !== "code" && node.type !== "inlineCode") return;
      for (const line of node.value.split("\n")) {
        const command = line.trim().split(/\s+#/)[0];
        if (!/^[/$]trackbed:[a-z0-9]/i.test(command)) continue;
        const name = command.slice(1).split(/\s/)[0];
        const skill = byName.get(name);
        const context = `${slug}: ${command}`;
        assert.ok(skill?.userInvocable, `Not a user command: ${context}`);
        const host = command.startsWith("$") ? "codex" : "claude-code";
        assert.ok(skill.hosts.includes(host), `Not on ${host}: ${context}`);
        const flags = flagsIn(skill.argumentHint ?? "");
        for (const flag of flagsIn(command)) {
          assert.ok(flags.has(flag), `Unknown flag ${flag}: ${context}`);
        }
        if (slug === TASKS_PAGE && node.type === "inlineCode") {
          const link = ancestors.find((parent) => parent.type === "link");
          assert.equal(link?.url, `/${skill.slug}/`, context);
        }
      }
    });
  }
});

test("the task finder offers both the unpublished and shipping routes for an issue", () => {
  const routes = new Set();
  const page = pagesBySlug.get(TASKS_PAGE);
  assert.ok(page);
  walk(parseMarkdown(page.body), (node) => {
    if (node.type !== "inlineCode") return;
    if (!/^[/$]trackbed:linear:issue-to-pr\s+[^-\s]/.test(node.value)) return;
    routes.add(flagsIn(node.value).has("--ship"));
  });
  assert.deepEqual(routes, new Set([false, true]));
});

test("leaves no repository-relative link in any page", () => {
  for (const page of site.pages) {
    walk(parseMarkdown(page.body), (node) => {
      if (!("url" in node)) return;
      const onSite = node.url.startsWith("/") || node.url.startsWith("#");
      assert.ok(
        onSite || isAbsoluteUrl(node.url),
        `${page.slug} links to ${node.url}`,
      );
    });
  }
});

test("writes one Markdown file per page and the generated site data", (t) => {
  const out = mkdtempSync(path.join(tmpdir(), "trackbed-site-"));
  t.after(() => rmSync(out, { recursive: true, force: true }));
  const contentDir = path.join(out, "docs");
  const generatedDir = path.join(out, "generated");

  writeSite(site, { contentDir, generatedDir });
  // A second run replaces the output instead of adding to it.
  writeSite(
    { ...site, pages: site.pages.slice(0, 1) },
    { contentDir, generatedDir },
  );

  assert.match(
    readFileSync(path.join(contentDir, "index.md"), "utf8"),
    /^---\ntitle: /,
  );
  assert.equal(
    existsSync(path.join(contentDir, `${site.pages[1].slug}.md`)),
    false,
  );
  assert.deepEqual(
    Object.keys(
      JSON.parse(readFileSync(path.join(generatedDir, "site.json"), "utf8")),
    ),
    ["sidebar", "codexSkills"],
  );
});

test("leaves unchanged files alone, so the dev server reloads only what changed", (t) => {
  const out = mkdtempSync(path.join(tmpdir(), "trackbed-site-"));
  t.after(() => rmSync(out, { recursive: true, force: true }));
  const paths = {
    contentDir: path.join(out, "docs"),
    generatedDir: path.join(out, "generated"),
  };
  const [first, second] = site.pages;
  const files = [
    path.join(paths.contentDir, `${first.slug}.md`),
    path.join(paths.contentDir, `${second.slug}.md`),
    path.join(paths.generatedDir, "site.json"),
  ];

  writeSite(site, paths);
  for (const file of files) utimesSync(file, 0, 0);
  writeSite(
    { ...site, pages: [{ ...first, body: "Edited." }, ...site.pages.slice(1)] },
    paths,
  );

  assert.deepEqual(
    files.map((file) => statSync(file).mtimeMs === 0),
    [false, true, true],
  );
});
