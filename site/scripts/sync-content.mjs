#!/usr/bin/env node
// @ts-check

/**
 * Write the site's content from the repository's own sources: README sections,
 * the user-facing guides under trackbed/docs/, and one page per skill and
 * agent. It also writes public/llms.txt, an index of those pages for agents.
 * The output is git-ignored and rebuilt on every run.
 */
import { writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { buildSite } from "./lib/build-site.mjs";
import { SITE_URL } from "./lib/config.mjs";
import { renderLlmsTxt } from "./lib/llms.mjs";
import { writeSite } from "./lib/write-site.mjs";

const siteRoot = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  "..",
);

const site = buildSite(path.resolve(siteRoot, ".."), {
  // On Vercel, link to the sources as they are in the commit being built, so
  // a page's links keep working after `main` moves on.
  sourceRef: process.env.VERCEL_GIT_COMMIT_SHA || undefined,
});
writeSite(site, {
  contentDir: path.join(siteRoot, "src/content/docs"),
  generatedDir: path.join(siteRoot, "src/generated"),
});
const productionHost = process.env.VERCEL_PROJECT_PRODUCTION_URL;
writeFileSync(
  path.join(siteRoot, "public/llms.txt"),
  renderLlmsTxt(site, productionHost ? `https://${productionHost}` : SITE_URL),
);
console.log(`Synced ${site.pages.length} pages for trackbed v${site.version}.`);
