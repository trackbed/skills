// @ts-check

import { nodeText, parseMarkdown } from "./markdown.mjs";
import { pageUrl } from "./routes.mjs";

/** @import {Page} from "./pages.mjs" */
/** @import {SidebarGroup, SiteContent} from "./build-site.mjs" */

/**
 * @param {SidebarGroup["items"]} items
 * @returns {string[]}
 */
function slugsIn(items) {
  return items.flatMap((item) =>
    "items" in item ? slugsIn(item.items) : [item.slug],
  );
}

/**
 * One line about a page: its description, or its first paragraph.
 * @param {Page} page
 */
function describe({ frontmatter, body }) {
  if (frontmatter.description) return frontmatter.description;
  const paragraph = parseMarkdown(body).children.find(
    (node) => node.type === "paragraph" && !nodeText(node).startsWith(":::"),
  );
  if (!paragraph) return null;
  return nodeText(paragraph).replace(/\s+/g, " ").trim();
}

/**
 * The site's index for agents (https://llmstxt.org): every page with a one-line
 * description, grouped as in the sidebar.
 * @param {Pick<SiteContent, "pages" | "sidebar">} site
 * @param {string} origin The site's address, without a trailing slash.
 */
export function renderLlmsTxt({ pages, sidebar }, origin) {
  const bySlug = new Map(pages.map((page) => [page.slug, page]));
  /** @param {string} slug */
  const entry = (slug) => {
    const page = bySlug.get(slug);
    if (!page) throw new Error(`The sidebar links to a missing page: ${slug}`);
    const description = describe(page);
    const link = `- [${page.frontmatter.title}](${origin}${pageUrl(slug)})`;
    return description ? `${link}: ${description}` : link;
  };

  const inSidebar = new Set(sidebar.flatMap((group) => slugsIn(group.items)));
  const others = pages.filter((page) => !inSidebar.has(page.slug));
  return [
    "# trackbed",
    "> Documentation for trackbed, a cross-host agent workflow plugin for Claude Code and Codex.",
    "Commands start with `/` in Claude Code and `$` in Codex: `/trackbed:setup` or `$trackbed:setup`.",
    others.map((page) => entry(page.slug)).join("\n"),
    ...sidebar.map(
      (group) =>
        `## ${group.label}\n\n${slugsIn(group.items).map(entry).join("\n")}`,
    ),
  ]
    .filter(Boolean)
    .join("\n\n")
    .concat("\n");
}
