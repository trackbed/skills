# trackbed

Give your coding agent a development workflow in Claude Code or Codex.

Turn a [rough idea into a specification](trackbed/docs/tutorial-plan.md), [review your branch](trackbed/docs/tutorial-review.md) with specialist agents, or take a [Linear issue to green CI](trackbed/docs/tutorial-ship.md). Run one step at a time or hand off the whole workflow.

<!-- prettier-ignore-start -->
> [!IMPORTANT]
> This is my personal workflow and a place to experiment in the open. I ship updates quickly, so skills may change or disappear. Questions and forks are welcome. [Attribution](trackbed/docs/attribution.md) credits the projects and practitioners whose work I adapted.
<!-- prettier-ignore-end -->

## Table of Contents

**[Quick Start](#quick-start) · [Browse documentation](https://trackbed.dev) · [Find a skill](#find-a-skill-by-task)**

- **Setup:** [Requirements](#requirements) · [Installation & Updating](#installation--updating) · [Configuration](#configuration)
- **Learn:** [Tutorials](#tutorials) · [Workflows](#workflows) · [Documentation](#documentation) · [Troubleshooting](trackbed/docs/troubleshooting.md)
- **Reference:** [Skills](#skills) · [Agents](#agents) · [Hooks](#hooks) · [Renamed and Removed Commands](trackbed/docs/renamed-and-removed-commands.md) · [Related Plugins](#related-plugins) · [Releases](#releases)
- **Maintain:** [Contributing](#contributing) · [Development](#development) · [Plugin Structure](#plugin-structure) · [Adding Components](#adding-components) · [Local Repository Maintenance](#local-repository-maintenance) · [Attribution](trackbed/docs/attribution.md) · [License](#license)

## Quick Start

**Your first five minutes: review a small change.** Open a Git project on a feature branch with a change you've committed but haven't published. You don't need Linear or a browser. You can stop after any step. Review and test times depend on your project.

### Install on one host

**Claude Code** — inside a session:

```bash
/plugin marketplace add trackbed/skills
/plugin install trackbed@trackbed
```

**Codex** — in a terminal:

```bash
codex plugin marketplace add trackbed/skills --ref codex-plugin
codex plugin add trackbed@trackbed
```

Restart your host (or run `/reload-plugins` in Claude Code). Enter the commands below **one at a time in chat**, not in a terminal. Use `/` in Claude Code and `$` in Codex.

### Get a review without editing code

1. **Check your setup.** `/trackbed:setup` or `$trackbed:setup` installs nothing. Expect `Ready`, `Ready with optional gaps` (check whether you need the missing tool), or `Blocked` (fix the first [required tool](#core-tools) and retry). [Command missing?](trackbed/docs/troubleshooting.md#a-command-is-missing)
2. **Review the branch.** `/trackbed:pr:code-review` or `$trackbed:pr:code-review` writes a report, not code. In Conductor it can also post diff comments; add `--no-diff-comments` to skip those.
3. **Read the evidence.** Open `REVIEW_OVERVIEW.md` in the project root, or in `.context/` in Conductor when Git ignores that folder. Check coverage first, then the most severe finding. Here's a sample from a saved-cart feature:

> **Important · CR-001** — Restoring a cart drops the quantity. Save three mugs, reload, and only one returns. The restore function copies the product ID but ignores `quantity`.

### Choose whether to fix it

4. **Optional: apply fixes.** This edits files and commits validated fixes on your branch. It does not push. Run `/trackbed:pr:resolve-review --source local` or `$trackbed:pr:resolve-review --source local`. Example result: `CR-001 addressed · review: preserve saved quantities`.
5. **Verify.** `/trackbed:verify:run` or `$trackbed:verify:run` runs your project's checks. Look for results like `Lint: PASS · Unit tests: PASS`. A required `SKIPPED` check is still unverified.

[Follow the saved-cart example](trackbed/docs/tutorial-review.md) · [Find another task](#find-a-skill-by-task) · [Other installation methods and updates](#installation--updating) · [Install both hosts with an agent](#install-or-upgrade-with-an-agent)

## Find a Skill by Task

Choose a task to see examples and **what the command changes**. Commands start with `/` in Claude Code and `$` in Codex.

- [I have an idea](#i-have-an-idea)
- [I have a task](#i-have-a-task)
- [I have code](#i-have-code)
- [I'm ready to ship](#ready-to-ship)
- [I want to improve my codebase](#improve-my-codebase)

### I have an idea

- Clarify a vague idea in an interview: [`/trackbed:discovery:interview`](trackbed/docs/usage/discovery-interview.md)
- Map an initiative too big to plan in one session: [`/trackbed:discovery:wayfinder`](trackbed/docs/usage/discovery-wayfinder.md)
- Get a cited answer from primary sources: [`/trackbed:research`](trackbed/docs/usage/research.md)
- Write a one-page feature spec: [`/trackbed:docs:feature-spec`](trackbed/docs/usage/docs-feature-spec.md)
- Plan a spec and a set of issues before transferring to Linear: [`/trackbed:siw:init`](trackbed/docs/usage/siw-init.md)
- Document which prototype to ship and why: [`/trackbed:product:prd`](trackbed/docs/usage/product-prd.md)
- Record an architecture decision: [`/trackbed:docs:adr`](trackbed/docs/usage/docs-adr.md)

### I have a task

- Create or refine a Linear issue: [`/trackbed:linear:issue-define`](trackbed/docs/usage/linear-issue-define.md)
- Pick the next Linear issue: [`/trackbed:linear:next`](trackbed/docs/usage/linear-next.md)
- Find started work that has stalled: [`/trackbed:linear:stalled-work`](trackbed/docs/usage/linear-stalled-work.md)
- See an implementation plan before coding: [`/trackbed:linear:issue-implement <ISSUE-ID>`](trackbed/docs/usage/linear-issue-implement.md)
- Start a Linear issue, implement and verify it, but stop before publishing: [`/trackbed:linear:issue-to-pr <ISSUE-ID>`](trackbed/docs/usage/linear-issue-to-pr.md)
- Execute a small checklist on this branch: [`/trackbed:code:work-from-plan`](trackbed/docs/usage/code-work-from-plan.md)
- Implement a plan file on a new branch with review and verification: [`/trackbed:code:plan-to-pr <plan>`](trackbed/docs/usage/code-plan-to-pr.md)

### I have code

**Which review should I run?** Start with code review for general feedback. Pick a narrower question when you already know what matters.

- How much review does this change need? [`/trackbed:pr:triage-risk`](trackbed/docs/usage/pr-triage-risk.md)
- What bugs or missing tests did I introduce? [`/trackbed:pr:code-review`](trackbed/docs/usage/pr-code-review.md)
- Is this more complex than the task needs? [`/trackbed:pr:overengineering-review`](trackbed/docs/usage/pr-overengineering-review.md)
- Does it follow this repository's conventions? [`/trackbed:pr:convention-review`](trackbed/docs/usage/pr-convention-review.md)
- Want an independent review? This sends tracked files and the diff to another model provider: [`/trackbed:pr:adversarial-review`](trackbed/docs/usage/pr-adversarial-review.md)
- Does this change work for users, including those using assistive technology? [`/trackbed:pr:product-review`](trackbed/docs/usage/pr-product-review.md)
- Which project checks pass? [`/trackbed:verify:run`](trackbed/docs/usage/verify-run.md)
- Can I reproduce a bug? [`/trackbed:debug:investigate`](trackbed/docs/usage/debug-investigate.md)
- What breaks in the running app? [`/trackbed:qa`](trackbed/docs/usage/qa.md)
- How do I review someone else's change? [`/trackbed:pr:github-review`](trackbed/docs/usage/pr-github-review.md)

### Ready to ship

**Before you publish:** The first two workflows can rewrite unpublished commits and push to GitHub. The Linear workflow with `--ship` also clears disposable project reports and plans. See [Review and ship a PR](#review-and-ship-a-pr) for the steps.

- Implement and ship a Linear issue through green CI: [`/trackbed:linear:issue-to-pr <ISSUE-ID> --ship`](trackbed/docs/usage/linear-issue-to-pr.md)
- Publish my branch with confirmation prompts: [`/trackbed:pr:create --manual`](trackbed/docs/usage/pr-create.md)
- Fix failing CI with pushes, keeping rebase and consolidation prompts: [`/trackbed:pr:fix-ci --manual`](trackbed/docs/usage/pr-fix-ci.md)
- Draft replies to review comments: [`/trackbed:pr:github-review-reply`](trackbed/docs/usage/pr-github-review-reply.md)
- See what's waiting on my review: [`/trackbed:pr:review-queue`](trackbed/docs/usage/pr-review-queue.md)
- See what my own open PRs need: [`/trackbed:pr:review-queue --mine`](trackbed/docs/usage/pr-review-queue.md)
- Rebase, push fixes and answer AI reviewers unattended: [`/trackbed:pr:shape-up`](trackbed/docs/usage/pr-shape-up.md)
- Preview actions across Conductor workspaces without starting them: [`/trackbed:conductor:showtime --dry-run`](trackbed/docs/usage/conductor-showtime.md)

### Improve my codebase

- Decide which audits and bug hunts are worth running here: [`/trackbed:workflow:plan-investigations`](trackbed/docs/usage/workflow-plan-investigations.md)
- Find refactoring candidates without editing code: [`/trackbed:code:refactor-opportunities`](trackbed/docs/usage/code-refactor-opportunities.md)
- Learn which design choices could have prevented recent bugs: [`/trackbed:code:learn-from-fixes`](trackbed/docs/usage/code-learn-from-fixes.md)
- Decide whether to keep, refactor, or rebuild a product: [`/trackbed:code:rebuild-assessment`](trackbed/docs/usage/code-rebuild-assessment.md)
- Find weak, duplicated, or obsolete tests without editing them: [`/trackbed:test:audit`](trackbed/docs/usage/test-audit.md)
- Rewrite a path's tests to a standard and prove each removal: [`/trackbed:test:refactor <path>`](trackbed/docs/usage/test-refactor.md)
- Turn a recurring mistake into an enforceable check: [`/trackbed:code:encode-constraint`](trackbed/docs/usage/code-encode-constraint.md)
- Shorten agent instructions and replace rules with checks: [`/trackbed:code:prune-instructions`](trackbed/docs/usage/code-prune-instructions.md)
- Plan a framework or library upgrade: [`/trackbed:code:migrate`](trackbed/docs/usage/code-migrate.md)
- Explain a system or change visually: [`/trackbed:visual:explain`](trackbed/docs/usage/visual-explain.md)
- Record decisions on findings or tradeoffs: [`/trackbed:visual:decisions`](trackbed/docs/usage/visual-decisions.md)
- Make a document easier to read: [`/trackbed:text:clarify`](trackbed/docs/usage/text-clarify.md)

Didn't find your task? [Browse every skill](#skills) or [follow a tutorial](#tutorials). For a suggestion without running the suggested commands, ask `/trackbed:workflow:suggest-next How do I review my branch without editing it?`.

## Requirements

The plugin needs no other plugin and no MCP server for basic use. Use a current release of [Claude Code](https://code.claude.com/docs/en/installation#system-requirements) or the Codex CLI; the plugin does not pin a minimum host version.

Trackbed supports macOS, Linux, and WSL. Native Windows is unsupported. On Windows, install and run your host inside WSL. See [Windows installation troubleshooting](trackbed/docs/troubleshooting.md#a-marketplace-install-fails-on-windows).

### Core Tools

| Tool | Used for | Install |
| --- | --- | --- |
| `bash` | Hook runtime | Pre-installed on macOS and most Linux distributions, including common WSL distributions. |
| `git` | Version control | Pre-installed on most systems |
| `jq` | JSON processing in workflow scripts | `brew install jq` (macOS) / `apt install jq` (Linux) |
| `python3` | The hook runtime, JSON base resolution, and `--visual` report finalization | System Python 3.8+ for hooks. Use Python 3.10+ for helpers that require it. |
| `node` | Code review completion, local skill-usage recording, and running commands typed at the start of a Conductor chat | Install Node.js 20+ |

Without Python, enabled safety hooks block Bash tool calls and informational hooks return an empty response. Without Node.js, the usage-recording hook records a diagnostic and otherwise stays silent, and `conductor-slash-command` does nothing. The `update-check` hook uses Python file locking and uses `curl` only to check for available updates. If hooks cannot run in your environment, disable them with `/trackbed:hooks:toggle`.

The `tool-check` hook warns you at the start of a session when one of these tools is missing or too old, at most once a day. In Conductor, which does not display hook messages, the agent adds the warning to its reply. See [tool-check](trackbed/docs/hooks.md#tool-check).

### Optional Tools by Capability

| Capability | Needs |
| --- | --- |
| GitHub Pull Request, review, CI, and changelog workflows | Authenticated GitHub CLI: `brew install gh` or [cli.github.com](https://cli.github.com/), then `gh auth login` |
| Linear workflows | Authenticated Linear MCP server |
| Browser QA and live product review | Claude in Chrome, Chrome DevTools, or Playwright MCP |
| Recoverable cleanup in autonomous workflows, and the `trash` alternative that `block-rm-rf` recommends | `brew install trash` (macOS) / `apt install trash-cli` (Linux) |
| Codex checkout installs | Node.js 20+, npm, and the Codex CLI (`npm install -g @openai/codex`). Python 3.10+ only when the plugin's committed frontmatter manifest is missing or out of date, such as after editing skill or agent frontmatter in a checkout |
| Project verification and formatting | The target project's own build, test, type-check, and formatter tools, such as `nx`, `dotnet`, `prettier`, `eslint`, or `tsc` |
| Nx workspace tools in `/trackbed:verify:run` | Nx MCP |
| Up-to-date library documentation | Context7 MCP |
| Magic Patterns designs and Granola meeting notes | Magic Patterns MCP, Granola MCP |
| Security scans of local skill directories | [SkillSpector](https://github.com/NVIDIA/SkillSpector) |
| AI-generated illustrations in visual diagrams | [surf-cli](https://github.com/nicobailon/surf-cli) |

The Claude Code marketplace install does not need Node.js, and Codex marketplace installs need no manual Git checkout. The [MCP server guide](trackbed/docs/mcp-servers.md) covers MCP server setup. After installing on either host, run `/trackbed:setup` for a read-only environment check. Contributors need the broader toolchain described in [Development](#development).

## Installation & Updating

Both hosts expose the same skills and workflows. Choose the install and update commands for the host where you work:

| Host | Install | Update |
| --- | --- | --- |
| Claude Code | `/plugin marketplace add` then `/plugin install` | Turn on auto-update, run `/plugin marketplace update`, or rerun the Git/local install |
| Codex | `codex plugin marketplace add` then `codex plugin add` | `codex plugin marketplace upgrade` then `codex plugin add` |

### Install or Upgrade with an Agent

To set up both hosts in one step, paste one of these prompts into a Claude Code or Codex session on your machine. The agent runs the terminal commands from the sections below for each host and skips a host whose CLI is not installed.

#### Install

```text
Install the trackbed plugin on this machine for both Claude Code and Codex.
Handle each host separately. If the host's CLI (`claude` or `codex`) is not
on PATH, skip that host and say so.

Claude Code:
1. Run `claude plugin marketplace add trackbed/skills`. If the trackbed
   marketplace is already added, continue.
2. Run `claude plugin install trackbed@trackbed`.
3. Run `claude plugin list` and confirm trackbed@trackbed is enabled.

Codex:
1. Run `codex plugin marketplace add trackbed/skills --ref codex-plugin`.
   If the trackbed marketplace is already added, continue.
2. Run `codex plugin add trackbed@trackbed`.
3. Run `codex plugin list` and confirm trackbed@trackbed is installed.

Do not edit plugin caches or config files by hand. End with one line per
host: the installed version, or why the host was skipped or failed. Then
remind me to restart both hosts and to turn on auto-update in Claude Code
under /plugin > Marketplaces > trackbed > Enable auto-update.
```

#### Upgrade

```text
Upgrade the trackbed plugin on this machine to the latest release for both
Claude Code and Codex. Handle each host separately. If the host's CLI is not
on PATH or trackbed@trackbed is not installed there, skip that host and say so.

First note the current version on each host from `claude plugin list` and
`codex plugin list`.

Claude Code:
1. Run `claude plugin marketplace update trackbed`.
2. Run `claude plugin update trackbed@trackbed`.

Codex:
1. Run `codex plugin marketplace upgrade trackbed`.
2. Run `codex plugin add trackbed@trackbed`.
If the upgrade fails because the trackbed marketplace is a local build rather
than a Git marketplace, re-run its original install instead:
`npx --yes github:trackbed/skills install trackbed`, or, in a checkout, `git
pull` then `node trackbed/scripts/convert-plugin.js install trackbed`.

Do not edit plugin caches or config files by hand. End with one line per
host: old version -> new version, already current, skipped, or failed with
the error. Then remind me to restart both hosts, or to run /reload-plugins
in Claude Code.
```

### Claude Code

Marketplace install (recommended) — run inside a Claude Code session:

```bash
/plugin marketplace add trackbed/skills
/plugin install trackbed@trackbed
```

Then turn on auto-update so new releases install themselves: run `/plugin`, open **Marketplaces**, select `trackbed`, and choose **Enable auto-update**. Claude Code leaves auto-update off for third-party marketplaces until you do.

Other installs — run from your terminal:

```bash
# Direct Git install
claude /plugin install git+https://github.com/trackbed/skills

# Local development
claude /plugin install /path/to/skills/trackbed
```

### Codex

The plugin ships to Codex as a native Codex plugin. A converter builds a Codex marketplace from the Claude plugin source, and Codex installs the plugin from that marketplace into its own plugin cache, where it also owns updates and removal.

Install the published plugin without a clone (requires the Codex CLI):

```bash
codex plugin marketplace add trackbed/skills --ref codex-plugin
codex plugin add trackbed@trackbed
```

Or build and install it yourself:

```bash
# From a checkout
npm install
node trackbed/scripts/convert-plugin.js install trackbed

# With npx, without a clone
npx --yes github:trackbed/skills install trackbed

# Local development from this repository
./trackbed/scripts/install-codex.sh
```

Checkout installs build the marketplace under the Codex home (`$CODEX_HOME` or `~/.codex`; override it with `--codex-home`). The [Agent Portability Matrix](trackbed/docs/agent-portability.md#installing-from-a-checkout) covers installer options, build output, and publishing.

To uninstall:

```bash
# Published install
codex plugin remove trackbed@trackbed
codex plugin marketplace remove trackbed

# Checkout install, including the generated marketplace
node trackbed/scripts/convert-plugin.js uninstall trackbed
```

### Updating

When a new release is out, the `update-check` hook tells you at the start of a session and gives the update commands for your host. It checks at most once a day, so the notice can arrive up to a day after the release. After you update, the next session names the new version and, in Claude Code, how many breaking changes it includes. To turn the hook off or keep it offline, see [update-check](trackbed/docs/hooks.md#update-check).

| Install | How to update |
| --- | --- |
| Claude Code marketplace | Auto-update, `/plugin marketplace update trackbed` in a session, or `claude plugin update trackbed@trackbed` from a terminal |
| Claude Code Git or local | Re-run the install command |
| Codex published | `codex plugin marketplace upgrade trackbed`, then `codex plugin add trackbed@trackbed` |
| Codex checkout | Re-run the install command; it rebuilds the marketplace and reinstalls the plugin into the Codex cache |

Codex update notices include both paths. `marketplace upgrade` requires a Git marketplace; local installs made from a checkout or through `npx` must re-run their original install command.

Restart the host you updated, or run `/reload-plugins` in Claude Code, for changes to take effect.

Claude Code auto-update needs v2.0.70 or later. When a release lands, Claude Code shows `Plugin updated` with a `/reload-plugins` prompt. `/trackbed:setup` reports the auto-update policy from local settings and the marketplace record, but it does not inspect session flags, remote or OS-managed policy, or workspace trust; confirm the effective policy under `/plugin`.

### Checking Your Installation

- **Claude Code:** open `/plugin` to see the marketplace registration and installed version.
- **Codex:** run `codex plugin list`; the plugin appears as `trackbed@trackbed` with its status, version, and marketplace source.
- **Either host:** run `/trackbed:setup` for a read-only report of missing tools, cached plugin versions, and update status. It never installs plugins or changes host configuration.

With a non-default Codex home, keep `CODEX_HOME` exported in shells Codex runs, because converted skills locate their files through it.

## Workflows

Start at the step you need. You can review code without a plan, implement a plan without Linear, or publish a branch you wrote yourself. Commands start with `/` in Claude Code and `$` in Codex.

When planning or checking a change, consider user experience (UX), developer experience (DX), and agent experience (AX). Any of the three can be unchanged or inapplicable. Preserve behavior and contracts outside the intended change, explain material tradeoffs, and back regression claims with checks.

### Tutorials

Follow one feature in **Market Basket**, a fictional shop, or jump in with the work you already have. Each tutorial shows the decisions, files, and a way to recover when something goes wrong.

| Start with | Follow along | Finish with |
| --- | --- | --- |
| “Can we save a shopping cart?” | [From idea to Linear project](trackbed/docs/tutorial-plan.md) | A reviewed spec and two issues, or a dry run without Linear |
| One ready issue | [From Linear issue to green CI](trackbed/docs/tutorial-ship.md) | A verified branch or a published change with passing checks |
| A branch with a bug | [From messy branch to verified code](trackbed/docs/tutorial-review.md) | A reproduced finding, a local fix, and test evidence |

### Prepare with SIW, implement with Linear

For one small task, start with a [feature spec](trackbed/docs/usage/docs-feature-spec.md) or a [Linear issue](trackbed/docs/usage/linear-issue-define.md). For larger work, the Structured Implementation Workflow (SIW) keeps the spec and initial issues in `siw/` until you approve a one-way transfer to Linear.

1. **Plan locally:** `/trackbed:siw:init` creates the spec and tracker. Review the spec with `/trackbed:siw:spec-audit`, then approve the issue breakdown in `/trackbed:siw:generate-phases`.
2. **Preview:** `/trackbed:siw:transfer-to-linear --dry-run` shows the migration without writing to Linear.
3. **Transfer:** `/trackbed:siw:transfer-to-linear` writes to Linear after confirmation. Verify the result before [retiring local planning files](trackbed/docs/siw.md#cleanup).

### Implement and ship a Linear issue

Both routes can move an issue to In Progress, create its branch, edit files, commit, review, and verify. Start with a clean tree, a connected Linear workspace, and authenticated `gh`. Replace `DISC-202` with your issue ID and **choose one**:

- **Stop before publishing:** `/trackbed:linear:issue-to-pr DISC-202`.
- **Publish and fix CI:** `--ship` also removes disposable reports and plans for this project, rewrites local commits with a backup, pushes the new branch, opens the PR, and pushes fixes. It does not merge. Run `/trackbed:linear:issue-to-pr DISC-202 --ship`.

See [options and examples](trackbed/docs/usage/linear-issue-to-pr.md), [resuming an unpublished branch](trackbed/docs/shipping.md#before-implementation), or [the equivalent workflow for a plan file](trackbed/docs/usage/code-plan-to-pr.md).

### Review and ship a PR

**Run one step at a time.** When you invoke `pr:create` and `pr:fix-ci` directly they run unattended by default. The examples keep their prompts. `--manual` does not mean dry run: CI fixes are still pushed. Check [unattended defaults](trackbed/docs/shipping.md#unattended-by-default) before omitting it.

| What happens | Command |
| --- | --- |
| Write a review report without editing code | `/trackbed:pr:code-review` |
| Apply fixes and commit locally; a finding about your own PR description can update it on GitHub | `/trackbed:pr:resolve-review` |
| Run the project's checks without fixing failures | `/trackbed:verify:run` |
| Confirm how to commit outstanding changes, rewrite unpublished commits, and publish | `/trackbed:pr:create --manual` |
| Push CI fixes and choose whether to rebase or consolidate commits | `/trackbed:pr:fix-ci --manual` |

Want one review that edits the working tree? `/trackbed:pr:code-review --loop` fixes and rechecks eligible findings. For reports only, [choose a review](#i-have-code). See [Review Workflows](trackbed/docs/review.md) for stacks, reviewer models, interrupted runs, and GitHub write rules.

Once published, [Shape Up](trackbed/docs/shipping.md#shaping-up-an-open-pull-request) can rebase, force-push with a lease, fix CI, and reply to AI reviewers unattended. [Conductor Showtime](trackbed/docs/shipping.md#driving-conductor-workspaces-to-merge) can start workflows across workspaces and merge eligible changes. Preview it with `/trackbed:conductor:showtime --dry-run`.

### Inspect and test a live app

```bash
/trackbed:browse http://localhost:3000         # navigate, screenshot, inspect
/trackbed:qa http://localhost:3000             # structured QA with evidence
/trackbed:product:review http://localhost:3000 # whole-product experience review
```

### Quick utilities

[Check the environment](trackbed/docs/usage/setup.md), [run project checks](trackbed/docs/usage/verify-run.md), or [explain a system visually](trackbed/docs/usage/visual-explain.md). To change code, [execute a small plan](trackbed/docs/usage/code-work-from-plan.md) or [simplify recent changes in separate commits](trackbed/docs/usage/code-refactor-pass.md).

### Read a report as an interactive page

![A sample code review report with the verdict, outline, and findings grouped by severity](site/public/images/visual-report.png)

```bash
/trackbed:pr:code-review --visual          # also writes REVIEW_OVERVIEW.html
/trackbed:code:breakdown-findings --visual # also writes PR_PLAN_INDEX.html
```

On supported skills, `--visual` adds a self-contained HTML page beside the Markdown report. It groups findings by severity, plans by wave, or QA results by what was tested.

An outline of every entry stays beside the text. Step through the entries, accept or dismiss each one, and copy a prompt that tells the agent which to act on. The Markdown file stays the record that other skills read. See [Visual Reports](trackbed/docs/visual-reports.md).

All skills are listed in the [reference below](#skills). Background skills, such as commit-message guidance, run automatically.

## Configuration

| Setting | Where | Effect |
| --- | --- | --- |
| `trackbed.baseBranch` | `git config --local`, per repository | The workbench branch new work starts from, when it differs from the remote default. `--base <branch>` overrides it for one run. See [Base Branch](trackbed/docs/shipping.md#base-branch). |
| `TRACKBED_REVIEW_SUBAGENT_LEVEL` | The `env` block of Claude Code's `settings.json`, or the shell environment Codex inherits | `same` (default) keeps review subagents on the orchestrator's model; `lower` steps them down one model class. See [Reviewer Models](trackbed/docs/review.md#reviewer-models). |
| `--subagent-model <model>` | Flag on review skills and codebase audits | Picks the reviewer model for one run and wins over `TRACKBED_REVIEW_SUBAGENT_LEVEL`. |
| Hook toggles | `/trackbed:hooks:toggle` | Enable, disable, or reset hooks. State lives in `${XDG_STATE_HOME:-$HOME/.local/state}/trackbed/hook-state.json` unless `TRACKBED_HOOK_STATE_FILE` points elsewhere. See [Toggling Hooks](trackbed/docs/hooks.md#toggling-hooks). |
| `TRACKBED_AUTOFORMAT_DEBUG=1` | Environment | Keeps the latest failed auto-format attempt's stderr in a private local file. Off by default. See [Failure Diagnostics](trackbed/docs/hooks.md#failure-diagnostics). |
| `CODEX_HOME` | Environment | A non-default Codex home. Keep it exported in shells Codex runs. |
| `.context/` in `.gitignore` | Your repository | Required to resume interrupted GitHub reviews and codebase audits, which save their progress there. |

### Auto Mode

Host permissions are separate from a skill's [unattended defaults](trackbed/docs/shipping.md#unattended-by-default). A skill can run without its own prompts and still need the host's approval to run a tool.

Instead of maintaining a static permission allowlist, use the host's built-in auto mode to reduce approval prompts while retaining its automatic safety checks:

- **Claude Code** — start a session with `claude --permission-mode auto`
- **Codex** — start a session with `codex --approve-for-me`

Enable auto mode only in repositories you trust, and review changes before publishing them.

## Skills

[Find a skill by task](#find-a-skill-by-task) or browse the full reference below. **Invocation tells you who can start a skill, not whether it edits, commits, or publishes.** Check **What this changes** on the [skill's usage page](trackbed/docs/usage) before running it.

- **User:** only you can start it, with `/` in Claude Code or `$` in Codex.
- **User, Auto:** you can start it, or the host can select it under the skill's rules. Some allow only specific [delegated calls](trackbed/docs/concepts.md#who-can-start-a-skill).
- **Background:** the host applies it automatically. It has no command.

The [component catalog](trackbed/docs/component-catalog.json) indexes every skill, agent, and hook by name and source path. The skill's `SKILL.md` defines its behavior.

<!-- BEGIN SOURCE-SYNCED SKILL ROWS -->

### User-Invocable Skills

#### Structured Implementation Workflow (SIW)

Local specification refinement and initial issue planning before a one-way Linear transfer. See the [SIW guide](trackbed/docs/siw.md).

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:siw:init` | User | `[spec-file(s) \| folder \| discover] [--auto]` | Initialize SIW documents in `siw/`: the spec, `LOG.md`, and issues. |
| `/trackbed:siw:generate-phases` | User | `[spec-file-path] [--auto]` | Break the spec into atomic, phase-based issues with tests and validation. |
| `/trackbed:siw:spec-audit` | User | `[spec-file-path(s) \| 'siw' \| audit-report-path] [--product] [--auto] [--apply [--dry-run] [--threshold 60-100] [--allow-dirty]] [--model opus\|sonnet\|haiku] [--inline] [--visual] [--team]` | Audit specs for implementation readiness; `--product` adds product checks and `--apply` fixes mechanical findings. |
| `/trackbed:siw:resolve-audit` | User | `[audit-report-path] [finding-id(s)] [--auto]` | Resolve spec-audit findings one by one with summaries, alternatives, a recommendation, and SIW issue creation. |
| `/trackbed:siw:transfer-to-linear` | User | `[siw-dir] [--project <name-or-id>] [--team <team>] [--dry-run] [--skip-done] [--skip-existing\|--retry]` | Move a planned SIW initiative into Linear for good: one project with its documents, milestones, and issues. One-way. |

#### Discovery & Research

Explore requirements, map open decisions, and research questions using primary sources.

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:research` | User, Auto | `[research question or topic] [--output <path>]` | Answer a question from primary sources, such as official docs, specs, or source code, and save one cited Markdown artifact. |
| `/trackbed:discovery:wayfinder` | User | `[initiative description \| map-path [ticket-id]]` | Chart a huge or foggy initiative as a local decision map and resolve one open question per session until it is ready for planning. |
| `/trackbed:discovery:interview` | User, Auto | `[topic \| file-path(s) \| siw] [--siw] [--apply] [--visual] [--ui] [--ideate] [--decision-tree] [--research]` | Interview you about a topic, proposal, or spec to uncover requirements, priorities, and non-goals, then write a plan; `--siw` feeds an SIW spec. |
| `/trackbed:discovery:strategic-inquiry` | User | `[focus, e.g. 'onboarding', src/auth, or omit for whole repo] [--max-questions N] [--output <path>] [--inline] [--visual]` | Generate ranked strategic questions about hidden assumptions, contradictions, and load-bearing decisions in a codebase or area. |

#### Product

Product direction, demand validation, post-prototype PRDs, behavior documentation, and live product reviews.

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:product:strategy` | User | `[optional: section or notes to revisit, e.g. 'metrics', 'active tracks']` | Create or update `STRATEGY.md`, a concise product anchor covering problem, users, metrics, active tracks, and non-goals. |
| `/trackbed:product:validate-demand` | User, Auto | `[idea or evidence] [--output <repo-relative-path>]` | Judge whether a product idea has enough demand evidence to justify more work: GO, PIVOT, KILL, or INSUFFICIENT EVIDENCE. |
| `/trackbed:product:prd` | User | `[feature name or path to an existing PRD]` | Write a PRD after prototyping that records which candidate ships and why, how success is measured, and when to roll back; log results after launch. |
| `/trackbed:product:describe-behavior` | User | `[product or surface] [--source <path>] [--output <path>] [--resume]` | Document how an existing product behaves from the user's perspective, grounded in code, tests, and the running app. |
| `/trackbed:product:review` | User | `<url\|auto> [--flows <flow1,flow2,...>] [--focus <dimension>] [--inline] [--visual]` | (experimental) Review a live product across flows for navigation, discoverability, onboarding, consistency, dead ends, and trust. |

#### Linear

Linear issue tracking. These skills need an authenticated Linear MCP server; `issue-to-pr`, `review-pr`, and `stalled-work` also use the GitHub CLI. See the [shipping guide](trackbed/docs/shipping.md#linear-issue-to-pull-request).

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:linear:backlog-refine` | User | `[team] [--project <name>] [--label <name>] [--stale-days <n>] [--limit <n>\|--all] [--apply]` | Grade a Linear team's open backlog and propose completing, cancelling, merging, splitting, or rewriting issues. Read-only unless `--apply`. |
| `/trackbed:linear:breakdown-findings` | User | `[--auto] [--ask] [--review-each] [--dry-run] [--resume <partial-report-path>] [--team <team>] [--project <project>] [--label <label>] [--] [source ...]` | Turn reviewed audit, review, scan, or QA findings into coordinated, PR-sized Linear issues. |
| `/trackbed:linear:issue-define` | User, Auto | `[--auto [--ask] [--no-draft-approval]] [--] [issue-id or description and/or file paths for context]` | Create or improve a Linear issue that fits one PR; larger work becomes a parent with sub-issues. `--auto` drafts from rough input. |
| `/trackbed:linear:issue-implement` | User, Auto | `<ISSUE-ID> [--auto] [--set-in-progress]` | Implement one Linear issue: branch setup, reference mapping, planning, coding, and fast verification. |
| `/trackbed:linear:issue-to-pr` | User | `<ISSUE-ID> [--continue] [--strict] [--cycles <1-5>] [--depth <balanced\|full>] [--adversarial-review] [--launch-confirmed] [--ship] [--rebase\|--no-rebase] [--implementation-model <model>] [--implementation-effort <level>] [--review-model <model>] [--review-effort <level>]` | Take one Linear issue through implementation, review convergence, and verification; `--ship` also opens the PR and fixes CI. |
| `/trackbed:linear:next` | User | `[team or selection query] [--state <name>] [--agent-ready] [--interest <preference>] [--mine\|--unassigned\|--both] [--project <name>] [--label <name>] [--count <n>] [--limit <n>\|--all]` | Find up to 10 valuable, unstarted Linear issues by default, with plain-language summaries, when deciding what to pick up next. |
| `/trackbed:linear:review-pr` | User, Auto | `[PR-number\|PR-url] [ISSUE-ID]` | Check that an existing PR implements its Linear issue, tracing each requirement to diff, code, and test evidence. Read-only. |
| `/trackbed:linear:stalled-work` | User, Auto | `[team] [--days <n>] [--mine]` | Find issues that left the backlog and open PRs that have stopped moving, with why each is stuck and whose move it is. Read-only. |

#### Pull Requests

PR creation, review, iteration, and resolution. See the [review guide](trackbed/docs/review.md) and the [shipping guide](trackbed/docs/shipping.md).

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:pr:create` | User, Auto | `[--manual] [--draft] [--rebase] [--base <branch>] [--linear-issue <ISSUE-ID>] [--attach <file[#alt]>]... [--no-capture] [--artifact <file[#name]>]... [--no-artifacts] [--independent-review-line <line>] [--require-generated-description] [--authorize-history-rewrite]` | Publish a new PR with narrative commits, a generated title and body, screenshots, preview artifact uploads, and a lease-protected push. |
| `/trackbed:pr:stack` | User | `[init [--base <trunk>] <branches...> \| submit \| sync \| merge <pr-number> \| adopt [--base <trunk>] <branches...> \| status]` | Create and manage GitHub stacked PRs with gh-stack when a change should land as a chain of small dependent PRs. |
| `/trackbed:pr:adversarial-review` | User, Auto | `[--provider claude\|codex] [--model <id>] [--base <branch>] [--requirements <authoritative requirements>]` | Get one read-only review of your branch from a different model provider than the host you are using. |
| `/trackbed:pr:code-review` | User, Auto | `[--subagent-model <model>] [aspects] [--emphasize <dim>...] [--base <branch>] [--previous-review <path>] [--depth balanced\|full] [--no-cleanup] [--parallel] [parallel] [--team] [--inline] [--visual] [--loop] [--no-diff-comments]` | Review branch changes, scaled to risk, and write `REVIEW_OVERVIEW.md`. In Conductor Cloud the security aspect checks documented requirements only. |
| `/trackbed:pr:review-convergence` | User, Auto | `[--subagent-model <model>] [--strict] [--rounds <1-5>] [--depth <balanced\|full>] [--adversarial-review [--adversarial-provider claude\|codex] [--adversarial-model <id>]] [--derive \| LINEAR-ISSUE \| --requirements <authoritative requirements>]` | Take a clean committed branch through ordered review gates, bounded fixes, and verification against frozen requirements. |
| `/trackbed:pr:resolve-review` | User, Auto | `[--team] [--implement-only] [--granular] [--severity ...] [--source local\|online\|conductor] [review\|url\|instructions]` | Fix review findings from any source, such as a report, Conductor's Review button, or this chat, as commits on the current branch. |
| `/trackbed:pr:github-review-reply` | User, Auto | `[--auto] [--implement\|--no-implement] [--post] [--resolve] [--inline] [--visual] [--humanize] [--human-only\|--bot-only\|--include-bots] [--all] [--only <login>] [pr-url\|instructions]` | Triage review comments on your own PR, make the needed changes, and draft or post replies. |
| `/trackbed:pr:github-review` | User, Auto | `[--subagent-model <model>] [pr-number\|pr-url] [--stack] [--auto] [--draft-review] [--no-clarity-check] [--base <ref>] [--categories a11y,ux,product,visual] [--code-only] [--sequential] [--fresh] [--full] [--since <commit>] [--include-bots] [--all-threads] [--inline] [--visual] [--keep-worktree]` | Review someone else's GitHub PR or its whole stack, including linked Linear issues. Report-only unless you ask for a pending review or use --auto to post. |
| `/trackbed:pr:review-queue` | User, Auto | `[--mine] [--repo OWNER/NAME \| --all-repos] [--since ISO-8601] [OWNER/NAME#N ...]` | See which PRs wait on your review and whether each looks ready, or with `--mine` what each of your own open PRs needs next. Read-only on GitHub. |
| `/trackbed:pr:fix-ci` | User, Auto | `[--fixup] [--manual] [--no-consolidate] [--rebase\|--no-rebase] [--shape-up] [--scope-plan <archived-plan>]` | Repair failing CI checks and reviewer feedback on an open PR with targeted pushes until checks pass; `--manual` keeps the prompts. |
| `/trackbed:pr:shape-up` | User | — | Get an open PR ready to merge: rebase when behind its target, fix CI until checks are green, and fix and answer AI reviewer comments. Does only what is needed. |
| `/trackbed:conductor:showtime` | User | `[--auto] [--dry-run] [--idle-minutes <n>]` | In Conductor, move every workspace of a repository toward a merged PR: nudge idle chats, merge PRs that pass the gate, archive, and sort the sidebar. |
| `/trackbed:pr:generate-description` | User, Auto | `[--manual] [--no-update] [--check [--strict]] [--no-capture] [--base <ref>] [--base-commit <oid>] [--linear-issue <ISSUE-ID>] [--evidence-manifest <path>] [--independent-review-line <line>]` | Write a PR title and body from the diff, commits, and Linear context, updating an open PR unless `--manual`; `--check` reports drift. |
| `/trackbed:pr:walkthrough` | User | `[--report [branch\|commit\|PR#\|range] \| --report --base <ref> \| --base <ref>] [--output <path>]` | Generate a visual HTML walkthrough of a branch or PR; `--report` produces a shareable before/after architecture report. |
| `/trackbed:pr:gut-check` | User, Auto | `[--base <branch>] [--intent <text>]` | Get a fast first-reader reaction: does anything on this branch look strange, unusual, or unnecessary? |
| `/trackbed:pr:hindsight` | User, Auto | `[--base <branch>] [--intent <text>]` | Ask what you would change if you built the branch's change from scratch: a fresh plan is compared with the diff, and each difference is priced. Read-only. |
| `/trackbed:pr:triage-risk` | User, Auto | `[--base <branch>]` | Decide how much review the branch needs: a low, medium, or high risk tier and the review commands to run. Read-only. |
| `/trackbed:pr:convention-review` | User, Auto | `[--subagent-model <model>] [--base <branch>] [--threshold 0-100] [--baseline <path>] [--inline] [--visual] [--no-diff-comments]` | Flag drift from documented rules and established codebase practice, plus overcautious code, with evidence for every finding. |
| `/trackbed:pr:overengineering-review` | User, Auto | `[--subagent-model <model>] [--base <branch>] [--inline] [--visual] [--no-diff-comments] [--requirements <text>]` | Flag speculative generality and unlikely edge-case handling that the requirements do not need. |
| `/trackbed:pr:product-review` | User, Auto | `[--subagent-model <model>] [app-url\|auto] [--categories a11y,ux,product,visual] [--threshold 0-100] [--base <branch>] [--parallel] [--team] [--inline] [--visual] [--no-diff-comments]` | Review the product value, UX, visual consistency, and accessibility of your changes with specialist agents. |
| `/trackbed:pr:rebase` | User, Auto | `[--manual] [--force-push] [--shape-up] [--fix-ci] [--base <branch>] [--all-open]` | Rebase onto the PR's target branch and force-push with a lease, unattended by default; `--force-push` or `--manual` keeps the gates. |

#### Code Changes

Plan-driven implementation, migrations, deprecations, design and security guidance, and cleanup.

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:code:plan-to-pr` | User | `<attached plan \| PR_PLAN_W##L_*.md> [--continue] [--strict] [--cycles <1-5>] [--depth <balanced\|full>] [--ship]` | Implement one self-contained `PR_PLAN_*.md` on a fresh branch, then review, verify, and optionally ship it as a PR. |
| `/trackbed:code:work-from-plan` | User, Auto | `[plan path \| inline plan]` | Execute one standalone implementation plan, such as a `PR_PLAN_*.md` file or a pasted checklist, as bounded work on the current branch. |
| `/trackbed:code:breakdown-findings` | User | `[--auto] [--resume\|--reconcile\|--split] [--visual] [--all \| plan-file ...] [--worktree <path>] [--source <ref>] [--base <ref>] [--] [source ...]` | Cluster validated review, audit, or QA findings into PR-sized `PR_PLAN_*.md` files; `--split` plans slices of a branch and `--reconcile` updates plan sets. |
| `/trackbed:code:api-design` | User, Auto | `[--design-twice]` | (experimental) Design stable APIs and module boundaries for endpoints, public modules, and SDKs; `--design-twice` compares alternative shapes first. |
| `/trackbed:code:harden-security` | User, Auto | — | Apply secure defaults when code handles untrusted input, authentication, sessions, dependencies, or personal data. |
| `/trackbed:code:migrate` | User | `<target e.g. 'Angular 19', 'React 19', 'Node 22'> [--auto]` | (experimental) Plan and run framework or library version upgrades, such as Angular, React, or Node, in phases with verification gates. |
| `/trackbed:code:deprecate` | User | `[deprecation target] [--visual]` | Plan and run the deprecation of code, features, APIs, or persistent data shapes: build the replacement, announce, migrate incrementally, then remove. |
| `/trackbed:code:refactor-pass` | User | `[scope ... \| --rewrite \| --dedupe [scope ...]]` | Simplify recent changes and clean up AI slop slice by slice without changing behavior; `--rewrite` redoes mediocre work; `--dedupe` extracts duplicated logic. |
| `/trackbed:test:refactor` | User | `[<file-or-folder>... \| <class-or-function> \| changed [--base <ref>]]` | Rewrite a file's, path's, or branch's tests to a standard per test type: move each to its fastest level, prove each removal, and keep within speed budgets. |
| `/trackbed:code:encode-constraint` | User | `[mistake description \| path:line example \| review comment]` | Turn an observed agent mistake or review nit into a type, lint rule, or check that rejects it, proven to fail on the mistake and pass on the repository. |
| `/trackbed:code:prune-instructions` | User | `[scope-path] [--no-eval] [--eval-dir <path>]` | Turn enforceable agent rules into checks, then delete instruction text that a pre-registered, blinded ablation eval shows does not help. |

#### Audits

Codebase, dependency, test-suite, bug-fix history, and agent-practice audits that report findings without changing code.

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:code:refactor-opportunities` | User, Auto | `[--subagent-model <model>] [full \| pr \| path <file-or-folder> \| feature <name>] [--for <spec-file \| description>] [--ranked [--solo] [--output <path>] [--max-findings N] [--base <ref>]] [--visual]` | Find refactoring candidates, tech debt, and implicit state machines in a repo, PR, path, or feature, or before a change (`--for`); `--ranked` ranks weaknesses. |
| `/trackbed:code:learn-from-fixes` | User, Auto | `[--since <duration\|date\|ref>] [--path <dir>]` | Read a window of merged bug fixes and name the from-scratch architecture decisions or feature adjustments that would have prevented them. Read-only. |
| `/trackbed:code:rebuild-assessment` | User | `[focus, e.g. 'billing', services/api, or omit for the whole product] [--output <path>]` | Ask whether the product would be built the same way today: research each implementation decision on the web and get a keep, refactor, or rebuild verdict. |
| `/trackbed:code:outside-view` | User | `[--subagent-model <model>] [--raters N] [--output <path>] [--visual] [--compare <report-path>] [--cross-model]` | Rate a codebase with unprimed raters to surface unknown-unknown quality problems, especially in AI-engineered code. |
| `/trackbed:code:agent-readiness` | User | `[--subagent-model <model>] [--auto] [--visual]` | Score how well a codebase suits AI coding agents across five dimensions and get a prioritized refactoring plan. |
| `/trackbed:code:audit-agent-config` | User, Auto | `[scope-path]` | Audit the repository's agent instructions, skills, hooks, MCP servers, and permissions for redundant, outdated, or conflicting entries. Read-only. |
| `/trackbed:code:audit-practice` | User | `[--recent N] [--no-sessions]` | Check how you work with coding agents against 18 common mistakes, from effort and alignment to review and steering, and get the fixes to make first. |
| `/trackbed:code:audit-security` | User | `[--output <repo-relative-path> [--visual]]` | Audit a repository's security posture and attack surfaces before remediation, producing an evidence-ranked report with coverage gaps. |
| `/trackbed:code:copy-review` | User, Auto | `[--pr] [--base <branch>] [--threshold 0-100] [--inline] [--visual] [--apply] [--url <url>] [--all \| <scope-path>] \| --revert <finding-ids>` | Find redundant or duplicated UI text in the codebase or the branch diff; --apply fixes it, and --visual then shows each change before and after. |
| `/trackbed:deps:audit` | User | `[--auto] [--visual]` | (experimental) Audit dependencies for outdated packages, vulnerabilities, and staleness, and get a prioritized upgrade plan. |
| `/trackbed:test:audit` | User, Auto | `[full \| path <file-or-folder> \| changed [--base <ref>]] [--max-findings N]` | Find low-value, brittle, obsolete, or duplicated tests and get a read-only report of what to remove, repair, or consolidate. |

#### Git

Git history management and commit operations. History rewrites are covered in the [shipping guide](trackbed/docs/shipping.md#rewriting-history).

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:git:fixup` | User | `[--skip-tests\|--skip-build\|--skip-lint\|--skip-all] [--no-confirm] [--base=<branch>] [instructions]` | Fold unstaged changes into the commits they belong to on the current branch, validate, and autosquash. |
| `/trackbed:git:recreate-commits` | User, Auto | `[--manual] [--coarse\|--granular] [--base <branch>] [--base-commit <oid>] [--backup-ref <branch>] [--after <commit>] [--force-backup] [--require-unstacked] [--no-push] [--authorize-history-rewrite]` | Rewrite unpublished branch history into narrative commits behind a backup ref, unattended unless `--manual`. Not for merged or shared branches. |

#### Debug

Bug investigation and root cause analysis.

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:debug:find-sibling-bugs` | User, Auto | `[--base <branch>] [--intent <text>]` | Use a bug-fix branch as a worked example and search the codebase for other places with the same flaw. |
| `/trackbed:debug:investigate` | User | `[bug description, error message, or issue reference] [--auto]` | Investigate a bug step by step: reproduce it, isolate it, trace the root cause, and fix it. |
| `/trackbed:debug:triage-to-issue` | User | `[bug description, error message, or Linear/SIW issue ref] [--yes \| --auto]` | (experimental) Turn a bug into an implementation-ready Linear or SIW issue with root-cause evidence and a red-green TDD fix plan. |

#### Browser & QA

Live product inspection and structured testing.

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:browse` | User, Auto | `<url\|auto> [--screenshot] [--console] [--network]` | (experimental) Drive a live app through whichever browser MCP is available: navigate, screenshot, interact, and capture evidence. |
| `/trackbed:qa` | User, Auto | `<url\|auto> [quick\|diff-aware\|targeted <route>] [--base <branch>] [--regression] [--inline] [--visual] [--legacy-console]` | Test a running app with smoke, diff-aware, or targeted checks and get `QA_REPORT.md` with screenshots, repro steps, and severity. |
| `/trackbed:qa:intake` | User | `[optional starting context]` | Log several bugs from a manual QA pass as Linear or SIW tickets through a light, quick conversation. |

#### Visual

Generate visual output: self-contained HTML pages, diagrams, and decision documents that record your choices.

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:visual:decisions` | User, Auto | `[report, plan, or topic] [--output <path>] [--choices <file>]` | Gather what needs your decision, from a report, a plan, or what it finds open itself, into an offline HTML walkthrough where you record your choices. |
| `/trackbed:visual:explain` | User, Auto | `[topic or description \| --onboarding [focus-area or audience]]` | Generate a self-contained HTML page that explains a system, change, plan, or data visually; `--onboarding` builds a codebase guide. |

#### Documentation & Writing

Decision records, specs, document review, and plain-language editing.

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:docs:adr` | User, Auto | `[decision title]` | Write an Architecture Decision Record for a significant, long-lived decision, following the project's existing ADR format. |
| `/trackbed:docs:feature-spec` | User | `[feature name, brief description, or origin plan path] [--synthesize\|--auto]` | Write a lightweight PRD-style feature spec before coding, for features that need written alignment but not the full SIW workflow. |
| `/trackbed:docs:track-rejected-enhancements` | User | `<record\|check\|append\|reconsider> <concept>` | (experimental) Record rejected enhancement ideas in `.out-of-scope/` and check new requests against them. |
| `/trackbed:docs:review` | User | `[markdown-path] [--trade-offs] [--inline\|--file\|--output <path>] [--visual]` | Review one Markdown document, such as a plan, proposal, or README draft, and get a verdict with severity-ordered findings. |
| `/trackbed:docs:ubiquitous-language` | User | — | Extract a DDD-style glossary of domain terms from the conversation into `UBIQUITOUS_LANGUAGE.md`, flagging ambiguous terms. |
| `/trackbed:text:clarify` | User, Auto | `[--humanize] [file-path or text]` | Rewrite prose so readers can understand and act on it quickly; `--humanize` removes AI-writing patterns instead. |

#### Skill Authoring

Create and review plugin skills.

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:skill:create` | User | `[skill-name or description]` | Scaffold a new plugin skill with best-practice structure, frontmatter, and progressive disclosure. |
| `/trackbed:skill:review` | User, Auto | `[skill-path \| skill-name \| proposed skill text]` | Review a skill for focused scope, progressive disclosure, portability, safety, and documentation quality. |

#### Workflow & Configuration

Environment checks, verification, next-skill suggestions, investigation planning, artifact cleanup, session review, and hook configuration.

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:setup` | User, Auto | `[--json\|--help]` | Run a read-only health check of the tools, repository context, plugin version, and workspace this plugin depends on. |
| `/trackbed:verify:run` | User, Auto | `[--fast \| --full] [--force] [--base <branch> [--base-commit <oid>]]` | Run the project's tests, linting, formatting, builds, and type checks for affected code; `--fast` runs the quick tier. |
| `/trackbed:workflow:cleanup-artifacts` | User, Auto | `[--auto \| --siw]` | Delete disposable workflow artifacts such as review, audit, and QA reports, plans, and diagrams; `--siw` retires the `siw/` workspace. |
| `/trackbed:workflow:plan-investigations` | User | `[focus or budget] \| --collect [<report-path> ...]` | Rank which audits and bug hunts fit your repo, start your picks in Conductor workspaces, and merge their findings with `--collect`. |
| `/trackbed:workflow:suggest-next` | User, Auto | `[question]` | Suggest at most three trackbed commands for a task or for the artifacts in your workspace, read from the installed skills. Read-only. |
| `/trackbed:hooks:toggle` | User | `<status\|reset\|hook-name> [enable\|disable]` | Enable, disable, list, or reset this plugin's hooks. |
| `/trackbed:session:automate-repeats` | User | `[session-paths or --recent N] [--effectiveness] [--create\|--auto]` | Review recent agent sessions for repeated work and friction, and suggest skill improvements or new automation. |

### Background Skills

Auto-triggered by the host based on context. These don't appear in the `/` menu.

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `trackbed:git:commit-message` | Background | — | Write commit messages that follow the repository's commit convention, with names-only secret and stray-file checks and AI-attribution rules. |

<!-- END SOURCE-SYNCED SKILL ROWS -->

## Agents

Specialized subagents for PR review and UX audit tasks. Review skills such as `/trackbed:pr:code-review` and `/trackbed:pr:product-review` invoke them, and you can also call them directly through the Task tool. Code review records completion evidence for every reviewer run; see [Completion Evidence](trackbed/docs/review.md#completion-evidence).

<!-- prettier-ignore-start -->
<!-- BEGIN SOURCE-SYNCED AGENT ROWS -->
| Agent | Description |
| --- | --- |
| `trackbed:a11y-auditor` | Audits UI code for WCAG 2.1 AA issues: semantics, ARIA, keyboard and focus handling, screen readers, and contrast. |
| `trackbed:architecture-strategist` | Reviews module design: deep modules, use of public interfaces, change locality, and whether new seams have real variation. |
| `trackbed:cleanup-reviewer` | Reviews changes for code to delete, replace with existing tools, reuse, or simplify, and checks that removals are safe. |
| `trackbed:code-reviewer` | Reviews recent code against project guidelines, CLAUDE.md conventions, and established patterns. |
| `trackbed:codebase-pattern-reviewer` | Checks a spec or design for new patterns or dependencies without rationale, and for statements about today's code that the code contradicts. |
| `trackbed:cold-reader` | Reads material as an outsider, without the conversation or project instructions, for cold reads, comprehension reads, and unprimed ratings. |
| `trackbed:comment-analyzer` | Reviews code comments for accuracy, necessity, completeness, and long-term maintainability. |
| `trackbed:convention-drift-reviewer` | Flags drift from the codebase's established practice and overly defensive code, citing peer-file evidence. |
| `trackbed:copy-reviewer` | Flags UI text that merely restates what the interface already communicates. |
| `trackbed:design-iterator` | Refines a design over several screenshot-review rounds when it still feels off. |
| `trackbed:deslop-reviewer` | Detects AI-generated slop in code changes, or in review suggestions that would introduce it. |
| `trackbed:overengineering-reviewer` | Asks whether a change is overdone, needlessly complex, or hedging against unlikely edge cases, then defends or confirms each finding. |
| `trackbed:performance-oracle` | Reviews code for performance and scalability risks: complexity, queries, memory, caching, and contention. |
| `trackbed:pr-relevance-validator` | Filters review findings down to those the current changes caused, dropping pre-existing issues. |
| `trackbed:pr-test-analyzer` | Reviews a PR's test coverage for untested behavior, edge cases, and regressions. |
| `trackbed:product-reviewer` | Reviews PRs, specs, or live flows from a product perspective: discoverability, flows, edge cases, copy, and fit. |
| `trackbed:requirements-reviewer` | Checks documented behavior against code and existing tests when the security aspect applies in Conductor Cloud. Provides no security assessment. |
| `trackbed:security-reviewer` | Reviews changes for exploitable flaws: injection, authentication and access control, secrets and crypto, and business-logic bugs. |
| `trackbed:silent-failure-hunter` | Finds swallowed errors, weak error propagation, and misleading fallbacks. |
| `trackbed:type-design-analyzer` | Reviews new or changed types for encapsulation, invariants, usefulness, and enforcement. |
| `trackbed:ux-reviewer` | Reviews changes for usability with Nielsen's heuristics: missing states, confusing flows, poor feedback, and weak recovery. |
| `trackbed:visual-reviewer` | Reviews visual consistency and responsive behavior: design tokens, spacing, typography, color, and breakpoints. |
<!-- END SOURCE-SYNCED AGENT ROWS -->
<!-- prettier-ignore-end -->

## Hooks

Event handlers defined once in the plugin source and packaged for both hosts. Each host maps them to its own lifecycle events. Toggle them with `/trackbed:hooks:toggle`; the [Hook Reference](trackbed/docs/hooks.md) covers configuration, pattern lists, and formatter tables.

<!-- prettier-ignore-start -->
<!-- BEGIN SOURCE-SYNCED HOOK ROWS -->
| Hook | Event | Description |
| --- | --- | --- |
| `block-rm-rf` | PreToolUse (Bash) | Blocks destructive file deletion commands and recommends `trash` instead. |
| `confirm-review-responses` | PreToolUse (Bash) | Blocks commits that include protected review artifacts. |
| `guard-pr-create` | PreToolUse (Bash) | Blocks a Pull Request created outside `trackbed:pr:create` during a `--ship` run. |
| `skill-usage-stats` | PreToolUse (Skill), UserPromptSubmit | Records local skill usage statistics. |
| `conductor-slash-command` | UserPromptSubmit | Runs a `/trackbed:*` command typed at the start of a Conductor chat's first message, which Claude Code does not expand there. |
| `auto-format` | PostToolUse (Write\|Edit) | Auto-formats code after file modifications using detected project formatter. |
| `update-check` | SessionStart (startup) | Checks GitHub at most once a day and shows a notice when a newer plugin version is available, then names the new version once after an update. |
| `tool-check` | SessionStart (startup) | Checks the required tools at most once a day at session start and warns when one is missing, too old, or broken. Installs nothing. |
<!-- END SOURCE-SYNCED HOOK ROWS -->
<!-- prettier-ignore-end -->

## Renamed and Removed Commands

[Renamed and Removed Commands](trackbed/docs/renamed-and-removed-commands.md) lists renamed and removed commands, what to use instead, and what to change in saved prompts and automation. For older removals it does not list, see the [changelog](trackbed/CHANGELOG.md).

## Documentation

Browse the documentation at [trackbed.dev](https://trackbed.dev). It has search and a page for every skill and agent, and it is republished with each release.

Guides in this repository:

- [How trackbed Works](trackbed/docs/concepts.md) — skills, agents, hooks, reports, and how the two hosts differ
- [Review Workflows](trackbed/docs/review.md) — reviewer models, review convergence, stacked PRs, GitHub review rules, and resuming runs
- [Implementing and Shipping](trackbed/docs/shipping.md) — base-branch selection, Linear issue and plan to PR, PR creation, and history rewrites
- [SIW Workflow Reference](trackbed/docs/siw.md)
- [Visual Reports](trackbed/docs/visual-reports.md) — the `--visual` report style: what the page does and which skills support it
- [Hook Reference](trackbed/docs/hooks.md)
- [Recommended MCP Servers](trackbed/docs/mcp-servers.md)
- [Troubleshooting](trackbed/docs/troubleshooting.md) — what to check when a command is missing, blocked, or stopped early
- [Skill usage guides](trackbed/docs/usage) — arguments, options, examples, and results for each skill; the site shows them on the skill's page
- [Agent Autonomy Model](trackbed/docs/agent-autonomy.md)
- [Agent Portability Matrix](trackbed/docs/agent-portability.md)
- [Repository Architecture](trackbed/docs/architecture.md)
- [Repository Code Map](trackbed/docs/code-map.md)
- [Development Guide](trackbed/docs/development.md)
- [Decision Index](trackbed/docs/decisions/README.md)
- [Component Catalog](trackbed/docs/component-catalog.json) (generated compact index of skills, agents, and hooks)

Host documentation:

- Claude Code: [Plugin Documentation](https://code.claude.com/docs/en/plugins), [Plugins Reference](https://code.claude.com/docs/en/plugins-reference), [Hooks Reference](https://code.claude.com/docs/en/hooks), and [Skills Documentation](https://code.claude.com/docs/en/skills)
- Codex: [Plugins](https://developers.openai.com/codex/plugins), [CLI Reference](https://developers.openai.com/codex/cli), and [Skills](https://developers.openai.com/codex/skills)

## Related Plugins

| Plugin | Description |
| --- | --- |
| [Agent Skills for Context Engineering](https://github.com/muratcankoylan/Agent-Skills-for-Context-Engineering) | Agent Skills focused on context engineering principles for building production-grade AI agent systems. |
| [adversarial-spec](https://github.com/zscole/adversarial-spec) | Specification refinement through multi-model debate until consensus is reached. |

## Releases

See [CHANGELOG.md](trackbed/CHANGELOG.md) for version history and [GitHub Releases](https://github.com/trackbed/skills/releases) for release notes.

For maintainers: see [RELEASE.md](trackbed/RELEASE.md) for the release process.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for the contributor and agent workflow, including source maps, verification commands, and documentation expectations. For repository work, start there, then use [docs/architecture.md](trackbed/docs/architecture.md) and [docs/code-map.md](trackbed/docs/code-map.md) to find the relevant subsystem and tests.

### PR Title Format

PR titles must follow [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<scope>)?: <description>
```

**Types:** `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`, `build`, `ci`, `chore`, `revert`

**Examples:**

- `feat: add new skill for code review`
- `fix(hooks): resolve context detection issue`
- `docs: update installation instructions`

The PR title becomes the merge commit message and is used for automatic changelog generation.

Regular branch commits should use plain-English commit messages (no Conventional Commit prefix).

## Development

I maintain the release, security, CI, portability, and documentation systems as part of the project, both to practice and to show how the plugin works.

The shell execution fixtures require Bash and zsh. macOS includes both; the Linux bootstrap installs zsh.

[CONTRIBUTING.md](CONTRIBUTING.md) covers local setup, and the [development guide](trackbed/docs/development.md) has the complete test-target catalog, coverage baselines, pre-PR verification, skill security scans, skill-change evals, and the SkillOpt eval pilot. The short version:

```bash
# Read-only prerequisite check
bash trackbed/scripts/bootstrap-dev.sh --check

# Contributor setup (Python 3.11+ and Node.js 20+)
bash trackbed/scripts/bootstrap-dev.sh --install

# Closest focused test for a documentation change
make -C trackbed test-bats-file BATS_TEST_FILE=tests/repository-instructions.bats

# Format changed files; format:check checks the same files without writing
npm run format
npm run format:check

# Suites that cover one file, printed without running them
make -C trackbed suites-for FILE=scripts/lib/pr_checks.py

# Suites mapped to the files changed against origin/main, including uncommitted ones
make -C trackbed test-changed

# Representative cross-language feedback
make -C trackbed test-smoke

# Check Bats assertions for portable failure propagation
make -C trackbed check-bats-assertions

# Complete default suite (Node + Python + Bats)
make -C trackbed test

# Same suite, running 8 Bats files at a time (needs GNU parallel)
make -C trackbed test BATS_JOBS=8

# Ordinary Pull Request gate
make -C trackbed pr-verify

# Required CI browser interactions (Chrome/Chromium and Node.js 22+)
make -C trackbed test-walkthrough-browser

# Session-search and hook runtime compatibility (requires Python 3.8)
make -C trackbed test-python38-compatibility

# Stronger release-candidate gate
make -C trackbed verify

# Compare a skill change with its base commit (starts paid model sessions)
make -C trackbed skill-eval-compare SUITE=pr-generate-description
```

Skill changes also need a separate SkillSpector installation for the changed-skill security gate. [CONTRIBUTING.md](CONTRIBUTING.md#optional-pre-commit-check) describes the optional managed pre-commit hook, and the [skill-review eval guide](trackbed/evals/skill-review/README.md#live-provider-adapters) covers the optional live evals that spend Anthropic or OpenAI API credits.

## Plugin Structure

The shared plugin source lives in `trackbed/`; this root README is the canonical entry point for both Claude Code and Codex. Claude Code source files are canonical, and Codex output is generated from them at build time.

```
.
├── .claude-plugin/
│   └── marketplace.json     # Root marketplace definition
├── trackbed/
│   ├── .claude-plugin/
│   │   └── plugin.json      # Plugin metadata
│   ├── agents/              # Specialized subagents
│   ├── skills/              # Skills (subdirectories with SKILL.md)
│   ├── shared/              # References and assets used by more than one skill
│   ├── hooks/               # Event handlers
│   │   └── hooks.json
│   ├── docs/                # Usage guides and reference docs
│   │   ├── component-catalog.json  # Generated compact component index
│   │   └── frontmatter-manifest.json  # Generated component metadata
│   └── README.md            # Pointer to this root README
├── .agents/skills/          # Local repository-maintenance skills
├── site/                    # Documentation site rendered from this README, the guides, and components
└── README.md                # Canonical entry point
```

The source tree above feeds both host packages. Claude Code reads the plugin metadata, skills, agents, and hooks directly; the converter packages the same behavior as the native Codex plugin described in [the portability matrix](trackbed/docs/agent-portability.md).

## Adding Components

See [AGENTS.md](AGENTS.md) for detailed conventions. Quick reference:

- **Agents**: Create markdown files in `trackbed/agents/` with `name`, `description`, `model`, and `color` frontmatter.
- **Skills**: Create a subdirectory in `trackbed/skills/` with a `SKILL.md` file. Key frontmatter: `name`, `description`, `disable-model-invocation`, `user-invocable`, `trackbed-platforms`.
- **Hooks**: Edit `trackbed/hooks/hooks.json` to add event handlers. Available events: `PreToolUse`, `PostToolUse`, `UserPromptSubmit`, `SessionStart`, `Stop`.
- **README summaries**: Give each new skill or agent a one-line summary of at most 160 characters under `summaries` in `readme_skill_sync` or `readme_agent_sync` in [synced-contracts.yaml](trackbed/scripts/synced-contracts.yaml). Hooks use `readme_hook_sync.descriptions`.
- **External sources**: Record every adapted source in the skill's `references/sources.yaml` as `usage: inspiration` or `usage: copied`, following [External Sources and Rights](CONTRIBUTING.md#external-sources-and-rights). Use `/trackbed:skill:create` and `/trackbed:skill:review` for the detailed checks.

The [frontmatter manifest](trackbed/docs/frontmatter-manifest.json) supplies skill and agent metadata to the Codex converter, docs site, and component reference generator. After changing frontmatter, refresh the manifest first with `python3 trackbed/scripts/generate-frontmatter-manifest.py --write`.

Run `python3 trackbed/scripts/generate-component-reference.py --write` to refresh the component tables in this README and the [component catalog](trackbed/docs/component-catalog.json). Pass `--check` to validate both without writing. `make -C trackbed skill-contracts` checks generated files for drift and warns on README paragraphs of 500 characters or more.

## Local Repository Maintenance

Claude Code is the canonical plugin source. The native Codex plugin is generated from that source. When Anthropic or OpenAI release new models or prompting guidance, review the affected skills and their declared provider guides in the monthly source audit.

This workspace also includes local maintenance skills under `.agents/skills/`, exposed to Claude Code through the `.claude/skills` symlink. These are for maintaining this repository and are not shipped as part of the public plugin.

| Skill | Description |
| --- | --- |
| `/trackbed:skill:audit-sources` | Audits one or more skills against declared inspiration sources, bootstraps missing `references/sources.yaml` manifests, detects upstream changes from commit history through `gh` for GitHub-hosted sources and from normalized hashes for other sources, retains no fetched source bodies, and writes `.context/skill-source-audit-<timestamp>.md` reports. |

Run `/trackbed:skill:audit-sources` monthly and again before each quarterly catalog review. The audit stays manual because fetching upstream content and trusting its contents are deliberate decisions.

A reported upstream change is a prompt to review a skill, never permission to change it. Fold suggestions into a `SKILL.md` only after human review, and refresh a `baseline_hash` only from a fetch that returned the real source rather than a redirect, login, or error page.

## Attribution

[Attribution](trackbed/docs/attribution.md) credits the projects, practitioners, standards, and official documentation behind specific skills, workflows, and conventions. [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) covers retained third-party material.

## License

MIT
