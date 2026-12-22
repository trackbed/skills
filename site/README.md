# Documentation site

The trackbed documentation site, built with [Astro Starlight](https://starlight.astro.build/) and hosted on Vercel.

The site renders sources that already exist in this repository. No page content is written here: to change what a page says, change its source. The root [README](../README.md) stays the canonical entry point, and each skill's `SKILL.md` stays its contract.

## Where pages come from

| Pages | Source |
| --- | --- |
| Home, Start Here, Workflows, the Skills and Agents overviews, the hook table | `##` sections of the root `README.md` |
| Guides, tutorials, renamed and removed commands, attribution | The user-facing guides under `trackbed/docs/` |
| One page per skill and agent | `trackbed/docs/component-catalog.json` for the list, `trackbed/docs/frontmatter-manifest.json` for metadata, and the README summaries in `trackbed/scripts/synced-contracts.yaml` |
| The arguments, options, examples, and results on a skill's page | That skill's [usage guide](#usage-guides) under `trackbed/docs/usage/` |

`npm run sync` writes the pages to `src/content/docs/` and the sidebar to `src/generated/site.json`. Both are git-ignored and rebuilt on every run. On the way it:

- rewrites repository links to site pages (including usage guides to their skill pages), or to GitHub for files the site does not carry;
- links every `` `trackbed:<name>` `` code span to that skill's or agent's page;
- lists, on each component page, the guides and skills that mention it;
- puts the Quick Start on the home page, between the README's introduction and its notices;
- leaves the Arguments column off the skills overview, because each skill's page shows its arguments and four columns do not fit a narrow screen;
- tags a code block that holds only host commands, such as `/trackbed:setup`, so it is highlighted as a command and not drawn as a terminal;
- adds each component's short names to its page for search, so `pr:code-review` and `code-review` find `trackbed:pr:code-review`.

It also writes `public/llms.txt`, described [below](#llmstxt).

A link whose target no longer exists fails the sync, and the build validates every internal link and anchor. A skill missing from the README's skill tables, and a reference-style link or footnote in the README, fail it too: the README is split into pages, which would separate such a link from its definition.

Links to files on GitHub point at the commit Vercel is building, so they keep working on the live site after `main` moves on. Local and CI builds link to `main`, and "Edit page" links always do.

## Commands for Claude Code and Codex

Write commands once, with `/`. A page with commands to swap has a **Show commands for** switch above its text. Choosing Codex changes the leading `/` to `$` in code blocks, inline code, and copied text, and the browser remembers the choice for every page. The published HTML keeps the `/` form, so search does not depend on the choice. Pagefind cannot match a `$`, so the search box drops one typed before `trackbed`.

[scripts/lib/host-commands.mjs](scripts/lib/host-commands.mjs) decides what changes, for the build and the browser alike. It swaps a `/trackbed:<skill>` command only at the start of a code line or code span, and only when the component data says a person can start that skill in Codex. Comments, paths, URLs, and host commands such as `/plugin` stay as written. So does a command the source already shows for both hosts:

- a code block titled `Claude Code`, or directly below a line that says only that;
- a skill that the same paragraph, list, table, or code block also writes with `$`.

A command under a code comment that names Claude Code, such as `# From Claude Code, review with Codex`, also stays as written, because it may not work in Codex. The comment covers the lines below it up to a blank line or the next comment.

A page where nothing would change has no switch. Without JavaScript the switch is hidden, so tell readers that commands start with `/` in Claude Code and `$` in Codex, not to replace one with the other. That sentence is true on GitHub and with either choice on the site.

## llms.txt

`/llms.txt` is an [index for agents](https://llmstxt.org) of every page, with its address and a one-line description, grouped as in the sidebar. [scripts/lib/llms.mjs](scripts/lib/llms.mjs) builds it from the pages the sync writes, so a new page appears without a second list. A page without a description uses its first paragraph.

Addresses use the production domain on Vercel. Local and CI builds use `SITE_URL` from [scripts/lib/config.mjs](scripts/lib/config.mjs), so the file has the same form everywhere.

## Usage guides

This section describes the format of a usage guide. The [component checklist](../trackbed/docs/adding-components.md) lists the other steps for adding a skill.

Every shipped skill a person can start has a usage guide at `trackbed/docs/usage/<name>.md`, where `<name>` is the skill's name with `:` replaced by `-`. It is written for someone who has not read the skill: when to use it, what each argument and option does, a few examples, and what comes back. The site puts it on the skill's page, and it reads as a normal Markdown file on GitHub.

```markdown
# pr:create

When to use it and what you get.

**What this changes:** Commits outstanding work, can rewrite unpublished commits, pushes, and opens a Pull Request. Use `--manual` for prompts.

## Before you run it

## Arguments

## Options

| Option | Effect |
| --- | --- |
| `--draft` | Open the Pull Request as a draft. |
| `--manual` | Confirm before rewriting commits and publishing. |

## Examples

## What you get
```

Put a typical invocation first in `Examples`. The site displays that command above the options, with a copyable version for each supported host. Put a separate `**What this changes:**` paragraph before the first section so readers see it before copying a command. State the default, what requires confirmation, and any flags that change important effects. Distinguish writing a report, editing code, committing, rewriting history, publishing, and updating external services. For a read-only skill, say so explicitly.

The sync checks each guide against its skill, and fails when:

- a user-invocable skill has no guide, or a guide matches no such skill;
- the lead lacks a nonempty `**What this changes:**` paragraph;
- the title is not the skill's short name, or a heading is not one of the five above, in that order;
- `Examples` or `What you get` is missing;
- the flags in the first column of the Options table differ from the flags in the skill's `argument-hint`;
- an example is not a command for this skill, or uses a flag the `argument-hint` does not list.

So a flag added to or removed from a skill fails the Docs Site job until the guide says so too. The checks cannot tell whether an explanation is true; read the guide against the skill when you change either.

## Workflow examples

Use inline code or fenced command lines starting with `/trackbed:` or `$trackbed:` in Start Here, Workflows, tutorials, and guides. `npm test` checks these commands against host availability and the skill's flags, verifies that task links reach the right skill, and distinguishes implementing an issue from publishing it with `--ship`. It cannot infer intent from prose. Check side effects against the owning `SKILL.md` and show the consequences before each command. Label fictional outputs and use a separate block for each step or alternative.

## Images

An image under `site/public/` is served by the site, and the README or a guide can show it with an ordinary relative link, which also works on GitHub. Any other image is loaded from GitHub. `site/public/og.png` is the image shown when a link to the site is shared; its source is [scripts/og-card.html](scripts/og-card.html), which says how to render it again.

## Placing new material

[scripts/lib/config.mjs](scripts/lib/config.mjs) lists which README sections and guides become pages and which stay on GitHub. A new README `##` section or a new `trackbed/docs/*.md` file fails the sync until it is added to one of the two lists, so nothing lands on the site or is left off it by accident. New skills and agents appear automatically after you regenerate the frontmatter manifest and component catalog.

## Commands

Run these from `site/`. They need the Node.js version in `package.json`.

```bash
npm ci
npm run typecheck # every script, test, and configuration file
npm test         # content sync and link routing tests
npm run dev      # sync, then serve and reload on source changes
npm run build    # sync, build to dist/, and validate links
```

While `npm run dev` runs, saving the README, a guide, a component, or a file in `scripts/lib/` runs the sync again and reloads the page. A change to the sidebar, such as a new skill, also restarts the server in place, which takes a few seconds. If the sync fails, the error is printed and the site keeps serving the last good version until you save a fix. `npm run build` stops on the same errors.

Skill and agent names, descriptions, and arguments come from the generated component catalog and frontmatter manifest, so [regenerate those](../AGENTS.md#documentation-and-verification) after changing frontmatter.

"Edit page" on a skill's page opens its usage guide, or its `SKILL.md` if it has no guide.

## Deploying on Vercel

The site is deployed when a release Pull Request merges. The [Create Release Tag](../.github/workflows/release-tag.yml) workflow tags the release and then calls [Deploy Docs Site](../.github/workflows/deploy-docs-site.yml), which triggers a Vercel Deploy Hook, and Vercel builds `main` and publishes it. Nothing else deploys: [vercel.json](vercel.json) turns off Vercel's automatic Git deployments, so pushes and Pull Requests build nothing there. The [Docs Site](../.github/workflows/site.yml) workflow builds the site on every Pull Request instead.

The site is at <https://trackbed.dev>, served by the `trackbed-docs` Vercel project. `www.trackbed.dev` redirects there, and the project's own `trackbed-docs.vercel.app` address still serves the site. The domain is registered and has its DNS at Vercel, so adding it to the project needed no DNS records. The project holds settings that are not in this repository. To recreate it, apply all of them:

1. **Root Directory** is `site`, with "Include files outside the root directory in the Build Step" left on, because the build reads the repository's README, guides, and components.
2. Access to System Environment Variables is on. The sitemap, `llms.txt`, and the commit-pinned links read `VERCEL_PROJECT_PRODUCTION_URL` and `VERCEL_GIT_COMMIT_SHA`. The first is the project's shortest production domain, so after a domain change the canonical links and the sitemap keep the old address until the next deployment.
3. A Deploy Hook for the `main` branch exists, and its URL is the repository secret `VERCEL_DEPLOY_HOOK_URL`. Treat the URL as a password: anyone who has it can deploy the project. The hook's ID together with the project ID is enough to rebuild the URL, so keep both out of logs.
4. Preview deployments are disabled, and Vercel's Pull Request comments, commit statuses, and GitHub deployment events are off.

The fourth setting protects other Pull Requests. `vercel.json` only stops deployments for commits that contain it, so a branch cut before the site existed would otherwise get a failing preview build and a red Vercel status.

```bash
vercel project update trackbed-docs --root-directory site --framework astro --node-version 24.x
vercel project update trackbed-docs --no-git-pr-comments --no-git-commit-status --no-github-deployment-events
vercel git connect https://github.com/trackbed/skills --project trackbed-docs
vercel deploy-hooks create release-workflow --git-branch main --project trackbed-docs
vercel domains add trackbed.dev trackbed-docs
vercel domains add www.trackbed.dev trackbed-docs --redirect trackbed.dev --redirect-status-code 308
```

The CLI has no flag for disabling preview deployments; set `previewDeploymentsDisabled` to `true` with `PATCH /v9/projects/trackbed-docs` on the Vercel REST API. Connecting the repository needs the Vercel GitHub app installed on the organization, which only an organization owner can do.

To deploy outside a release, for the first deployment or for a fix to the site itself, run the Deploy Docs Site workflow from the Actions tab or with `gh workflow run deploy-docs-site.yml`.

Two things to know:

- **Without the secret, nothing deploys.** The workflow warns and succeeds, so a fork or a repository that has not set up Vercel still gets a green release.
- **The hook builds `main` as it is when it fires.** That is the release commit unless another Pull Request merges in the minute between the release merge and the hook.
- **A failed build is not reported on GitHub.** With commit statuses off, the workflow only confirms that Vercel accepted the request. Vercel emails the failure, and the project's deployment list shows it.
