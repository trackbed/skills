# trackbed

A cross-host agent workflow plugin for Claude Code and Codex that automates the daily development lifecycle:

- **[Plan](#prepare-with-siw-implement-with-linear)** — requirements discovery, feature specs, and initial issue definition with SIW (Structured Implementation Workflow)
- **[Build](#implement-and-ship-a-linear-issue)** — guided implementation of Linear issues, up to a full issue-to-PR pipeline
- **[Review](#review-and-ship-a-pr)** — specialized review agents for code quality, conventions, product, UX, and accessibility
- **[Test & verify](#inspect-and-test-a-live-app)** — browser-driven QA with evidence capture and project-aware verification runs
- **[Explain](#visual)** — self-contained HTML diagrams, PR walkthroughs, and codebase onboarding guides

Claude Code is the canonical source, and Codex is a first-class native plugin generated from that same source. Install the host you use, or install both when you want to move between them.

The skills are continually updated for the latest Anthropic and OpenAI models: Claude in Claude Code and GPT in Codex. When either provider releases a new model or new prompting guidance, the skills are revised to follow it. Each skill records the provider guides it follows, and the monthly [source audit](#local-repository-maintenance) flags when one changes.

![A code review report as an interactive page: the verdict first, then the findings by severity, with an outline beside them](site/public/images/visual-report.png)

Add `--visual` to a review, audit, or plan to read its report as a page like this one, shown here with sample findings. See [Visual Reports](trackbed/docs/visual-reports.md).

<!-- prettier-ignore-start -->
> [!IMPORTANT]
> Thanks for checking this out. It is my personal workflow, built primarily for myself. It is also a practice arena and showcase: the release, security, CI, portability, and documentation machinery are intentionally maintained as part of the work. I experiment in the open and ship updates quickly, so skills may change or occasionally be removed. Questions are always welcome. Feel free to fork, "steal" ideas, or jump straight to the [sources of inspiration](#attribution).

> [!NOTE]
> Meaningful parts of this plugin are adapted from projects and practitioners across the agent-tooling community. The [Attribution](#attribution) section credits the specific sources behind individual skills, workflows, and conventions.
<!-- prettier-ignore-end -->

## Table of Contents

Using the plugin:

- [Quick Start](#quick-start)
- [Requirements](#requirements)
- [Installation & Updating](#installation--updating)
- [Workflows](#workflows)
- [Configuration](#configuration)

Reference:

- [Skills](#skills)
- [Agents](#agents)
- [Hooks](#hooks)
- [Renamed and Removed Commands](#renamed-and-removed-commands)
- [Documentation](#documentation)
- [Related Plugins](#related-plugins)
- [Releases](#releases)

Contributing & maintenance:

- [Contributing](#contributing)
- [Development](#development)
- [Plugin Structure](#plugin-structure)
- [Adding Components](#adding-components)
- [Local Repository Maintenance](#local-repository-maintenance)
- [Attribution](#attribution)
- [License](#license)

## Quick Start

Install in Claude Code, inside a session:

```bash
/plugin marketplace add trackbed/skills
/plugin install trackbed@trackbed
```

Or install in Codex, from your terminal:

```bash
codex plugin marketplace add trackbed/skills --ref codex-plugin
codex plugin add trackbed@trackbed
```

Then check your environment and try a first workflow:

```bash
/trackbed:setup           # read-only check of tools, repository context, and plugin updates
/trackbed:pr:code-review  # review the changes on your current branch
/trackbed:verify:run      # run tests, linting, and type checks for changed code
```

In Codex, start skills with `$` instead of `/`, for example `$trackbed:setup`. See [Installation & Updating](#installation--updating) for other install methods, auto-update, and [agent prompts](#install-or-upgrade-with-an-agent) that install or upgrade both hosts at once.

Unsure which skill to run? Describe your task in your own words. For example, `/trackbed:workflow:suggest-next How do I review my branch without editing it?` suggests a command you can choose to run.

## Requirements

The plugin needs no other plugin and no MCP server for basic use. Use a current release of [Claude Code](https://code.claude.com/docs/en/installation#system-requirements) or the Codex CLI; the plugin does not pin a minimum host version.

Trackbed supports macOS, Linux, and WSL. Native Windows is unsupported. On Windows, install and run your host inside WSL. See [Windows installation troubleshooting](trackbed/docs/troubleshooting.md#a-marketplace-install-fails-on-windows).

### Core Tools

| Tool | Used for | Install |
| --- | --- | --- |
| `bash` | Hook runtime | Pre-installed on macOS and most Linux distributions, including common WSL distributions. |
| `git` | Version control | Pre-installed on most systems |
| `jq` | Auto-format hook JSON parsing | `brew install jq` (macOS) / `apt install jq` (Linux) |
| `python3` | The safety, update-check, skill-usage-stats, and Conductor slash-command hooks. Helpers also use Python for JSON base resolution and `--visual` report finalization. | System Python 3.8+ for hooks. Use Python 3.10+ for helpers that require it. |
| `node` | Code review completion, local skill-usage recording, and running commands typed at the start of a Conductor chat | Install Node.js 20+ |

The enabled safety hooks block Bash tool calls when Python is unavailable. Without Python, the `update-check`, usage-recording, and `conductor-slash-command` hooks stay silent. Without Node.js, the usage-recording hook records a diagnostic and otherwise stays silent, and `conductor-slash-command` does nothing. The `update-check` hook uses Python file locking and uses `curl` only to check for available updates. If hooks cannot run in your environment, disable them with `/trackbed:hooks:toggle`.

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

These skills cover the full lifecycle of a change. Most work runs through the middle phases; the situational **Chart** phase up front is for tasks too big or foggy to plan in one pass.

| Phase | When to use it | Skills |
| --- | --- | --- |
| **Chart** (situational) | Huge or foggy initiatives whose route can't fit in one session | `/trackbed:discovery:wayfinder` |
| **Clarify** | Requirements are vague, contested, or half-formed | `/trackbed:discovery:interview` (`--siw` for tracked SIW work) |
| **Spec** | Turn intent into a written source of truth | `/trackbed:docs:feature-spec`, `/trackbed:siw:init` |
| **Break down** | Split the spec into tracked issues | `/trackbed:siw:generate-phases` |
| **Transfer** | Make Linear the implementation source of truth | `/trackbed:siw:transfer-to-linear` |
| **Implement** | Build one issue at a time | `/trackbed:linear:issue-implement`, `/trackbed:linear:issue-to-pr` |
| **Review & verify** | Check quality before shipping | `/trackbed:pr:code-review`, `/trackbed:verify:run` |

Most tasks begin at Clarify or Spec and flow into SIW, the local Markdown-based workflow for refining a specification and its first issue set. Approved work then transfers one way to Linear for implementation and Pull Requests. Use `/trackbed:research` whenever a phase needs a cited answer from primary sources, and ask for a throwaway prototype when a disposable experiment would settle one design question.

Feature specs, API design, Linear implementation planning, review resolution, agent-readiness recommendations, skill authoring and review, and completion verification weigh user experience (UX), developer experience (DX), and agent experience (AX) together. They:

- preserve established behavior and contracts outside the intended change;
- make intentional changes and material tradeoffs explicit;
- support regression claims with relevant checks.

Unchanged or inapplicable dimensions are fine; the principle never requires extra scope.

### Prepare with SIW, implement with Linear

SIW refines non-trivial work into a spec-driven initial issue set, then migrates the durable planning context into Linear.

```bash
/trackbed:siw:init                         # link or create a spec, set up siw/ directory
/trackbed:siw:spec-audit                   # validate and refine the specification
/trackbed:siw:generate-phases              # break the spec into phased issues
/trackbed:siw:transfer-to-linear           # migrate specs, decisions, milestones, and issues
/trackbed:workflow:cleanup-artifacts --siw # retire local SIW files after verified transfer
```

See the [SIW guide](trackbed/docs/siw.md) for the full workflow reference.

### Implement and ship a Linear issue

```bash
/trackbed:linear:issue-to-pr DISC-202 --strict --ship    # implement, review, verify, and open the PR
/trackbed:linear:issue-to-pr DISC-202 --continue --ship  # resume after an interrupted session
```

1. **Preflight:** checks Linear's target branch and confirms there is no existing Pull Request or remote branch for it. Needs a clean tree unless you pass `--continue`.
2. **Start:** moves a Backlog issue to the team's started status, preferring In Progress; any other state asks first unless `--launch-confirmed` covers an unstarted issue. Renames a detected Conductor workspace, best-effort.
3. **Implement** the issue with `/trackbed:linear:issue-implement`.
4. **Review:** freezes the issue's requirements and runs [review convergence](trackbed/docs/review.md#review-convergence) on the branch.
5. **Ship** (`--ship` only): opens the PR and runs `/trackbed:pr:fix-ci` until CI and review feedback are clear.
6. **Hand off:** a [final report](trackbed/docs/shipping.md#final-reports) that leads with the outcome and what you need to check or decide, then what was built and what review found.

| Flag | Effect |
| --- | --- |
| `--ship` | Open the PR and stabilize CI; without it, the run stops after verification |
| `--strict` | Give every review finding an evidence-based disposition; forces the `full` review profile |
| `--cycles <1-5>` | Fix-and-rerun budget for review convergence (default 2); review may add one extra cycle without asking |
| `--depth balanced\|full` | Raise the review profile above the branch's risk floor; it never lowers it |
| `--adversarial-review` | Also get a review from the model provider opposite your host on medium- and high-risk work; you decide any of its findings the run wants to reject |
| `--continue` | Resume on the issue's exact unpublished branch; the issue must already be started and every changed path must belong to it |
| `--launch-confirmed` | Count an earlier yes as the start confirmation, for `unstarted` issues only; `/trackbed:linear:next` workspace launches set it |

`/trackbed:code:plan-to-pr` runs the same pipeline for one `PR_PLAN_*.md` file. The [shipping guide](trackbed/docs/shipping.md) covers preconditions, status changes, and the handoff in full.

### Review and ship a PR

```bash
/trackbed:pr:code-review    # run specialized review agents on your branch
/trackbed:pr:resolve-review # fix the findings
/trackbed:pr:create         # restructure commits and open the PR
/trackbed:pr:fix-ci         # iterate until CI passes
/trackbed:pr:shape-up       # later: rebase, fix CI, answer AI reviewers as needed
```

`/trackbed:pr:create` and `/trackbed:pr:fix-ci` run unattended, including history rewrites and force-pushes; add `--manual` to keep their prompts. The [shipping guide](trackbed/docs/shipping.md#unattended-by-default) covers all five skills that work this way.

`/trackbed:pr:shape-up` also runs without prompts of its own: it rebases with a lease, pushes CI fixes, and posts replies to AI reviewers, but never to people. See [shaping up an open Pull Request](trackbed/docs/shipping.md#shaping-up-an-open-pull-request).

In Conductor, `/trackbed:conductor:showtime` takes one pass over every workspace of the repository: it sends idle chats the command they need, asks before merging the Pull Requests that pass its merge gate, and sorts the sidebar. `--auto` merges without asking. See [driving Conductor workspaces to merge](trackbed/docs/shipping.md#driving-conductor-workspaces-to-merge).

More review skills cover product, convention, UX, and GitHub-reviewer flows. Which one should you use?

| Need | Use |
| --- | --- |
| How much review the branch needs, which review commands to run, and which decisions need a human | `/trackbed:pr:triage-risk` |
| Anything in the branch that looks strange, unusual, or unnecessary | `/trackbed:pr:gut-check` |
| What you would change if you implemented the branch from scratch | `/trackbed:pr:hindsight` |
| Independent review by a provider different from the active Claude Code or Codex host | `/trackbed:pr:adversarial-review` |
| Review my branch and report findings without editing the code | `/trackbed:pr:code-review` |
| Review my branch, apply eligible fixes to the working tree, and verify them | `/trackbed:pr:code-review --loop` |
| Convention drift and overcaution vs. established codebase practice | `/trackbed:pr:convention-review` |
| Needless complexity and unlikely-edge-case hedging vs. what the task requires | `/trackbed:pr:overengineering-review` |
| Product-value, flow, copy, and edge-case review, plus UX, visual, and accessibility review when UI files changed | `/trackbed:pr:product-review` |
| Which PRs wait on your review, where each one stands, and whether it looks ready | `/trackbed:pr:review-queue` |
| Where each of your own open PRs stands and what it needs next | `/trackbed:pr:review-queue --mine` |
| Review someone else's PR and draft comments locally for me to approve | `/trackbed:pr:github-review` |
| Triage and respond to review comments on your own PR | `/trackbed:pr:github-review-reply` |
| Rebase, fix CI, and answer AI reviewer comments on your open PR in one run | `/trackbed:pr:shape-up` |
| Move every Conductor workspace of the repository toward a merged PR, and merge the ones that are ready | `/trackbed:conductor:showtime` |
| Implement fixes from local review findings | `/trackbed:pr:resolve-review` |
| Whether an open PR's title and body still match the branch diff | `/trackbed:pr:generate-description --check` |

`/trackbed:pr:github-review` is report-only by default; it writes a pending review or submits one only when you explicitly ask. A re-review covers only what changed since your last review, and `--stack` maps a whole stack first. Review skills handle stacked Pull Requests one layer at a time, and interrupted reviews resume within 24 hours. The [review guide](trackbed/docs/review.md) covers reviewer models, review convergence, stacks, and GitHub write rules.

New work starts from the repository's workbench branch. Set it with `git config --local trackbed.baseBranch <branch>` when it differs from the remote default; the [shipping guide](trackbed/docs/shipping.md#base-branch) explains how the skills choose it.

`/trackbed:pr:stack` uses stack numbers for remote checkout and whole-stack merges. Checkout recovery restores the original branch before retrying. Partial merges stop on stack-number collisions. Links preserve supplied PR identifiers; bare leading numbers require stack-number and local-branch collision checks, while explicit PR URLs bypass numeric selection.

Before a stack `rebase` or `sync` changes a branch checked out in another Conductor workspace, `/trackbed:pr:stack` and `/trackbed:pr:rebase` name that workspace and wait for your confirmation. They resolve conflicts where gh-stack paused them and pass `--accept-base-change` only when you approve it.

PR creation and rebasing check for unfinished Git operations in the worktree. See [the shipping guide](trackbed/docs/shipping.md#unattended-by-default).

### Inspect and test a live app

```bash
/trackbed:browse http://localhost:3000         # navigate, screenshot, inspect
/trackbed:qa http://localhost:3000             # structured QA with evidence
/trackbed:product:review http://localhost:3000 # whole-product experience review
```

### Quick utilities

```bash
/trackbed:verify:run          # run tests, linting, and type checks for changed code
/trackbed:setup               # report missing local workflow dependencies
/trackbed:visual:explain      # generate an HTML diagram or explainer page
/trackbed:code:refactor-pass  # simplification + AI-slop pass on recent changes
/trackbed:code:work-from-plan # route and execute a standalone implementation plan
```

### Read a report as an interactive page

```bash
/trackbed:pr:code-review --visual          # also writes REVIEW_OVERVIEW.html
/trackbed:code:breakdown-findings --visual # also writes PR_PLAN_INDEX.html
```

Skills that write a Markdown report or plan take `--visual` to add one self-contained HTML page beside it. The page opens with the verdict and takes the shape of its report: findings by severity, plans by wave, a QA run by what was tested, questions by rank, an audit by its scorecard.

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

Instead of maintaining a static permission allowlist, use the host's built-in auto mode to reduce approval prompts while retaining its automatic safety checks:

- **Claude Code** — start a session with `claude --permission-mode auto`
- **Codex** — start a session with `codex --approve-for-me`

Enable auto mode only in repositories you trust, and review changes before publishing them.

## Skills

All plugin functionality is delivered through skills. The Invocation column shows who can start each one:

- **User:** only you, from the host's `/` menu (`$` in Codex). These skills set `disable-model-invocation: true` and never auto-run.
- **User, Auto:** you, or the host when the context matches the skill.
- **Background:** only the host, automatically. These skills set `user-invocable: false` and don't appear in the menu.

Each row gives a one-line summary. The full description lives in the skill's `SKILL.md`, and the generated [component catalog](trackbed/docs/component-catalog.json) indexes every skill, agent, and hook by name, invocation mode, and source path.

### Find a Skill by Task

| I want to… | Use |
| --- | --- |
| Find which trackbed skill fits my task, or what to run next | `/trackbed:workflow:suggest-next` |
| Turn a vague idea into clear requirements | `/trackbed:discovery:interview` |
| Chart an initiative too big or foggy to plan in one session | `/trackbed:discovery:wayfinder` |
| Get a cited answer from primary sources | `/trackbed:research` |
| Write a feature spec | `/trackbed:docs:feature-spec`, or `/trackbed:siw:init` for tracked work |
| Write a PRD for the prototype I'm shipping | `/trackbed:product:prd` |
| Record an architecture decision | `/trackbed:docs:adr` |
| Create or refine a Linear issue | `/trackbed:linear:issue-define` |
| Pick the next Linear issue to work on | `/trackbed:linear:next` |
| Implement and ship a Linear issue | `/trackbed:linear:issue-to-pr` |
| Implement a saved plan | `/trackbed:code:plan-to-pr` or `/trackbed:code:work-from-plan` |
| Review my branch | `/trackbed:pr:code-review`, or see [which review to use](#review-and-ship-a-pr) |
| Open a PR | `/trackbed:pr:create` |
| Fix failing CI on my PR | `/trackbed:pr:fix-ci` |
| Get my open PR ready to merge: rebase, green CI, and AI reviewer comments answered | `/trackbed:pr:shape-up` |
| Move all my Conductor workspaces toward merged PRs | `/trackbed:conductor:showtime` |
| See which PRs wait on my review | `/trackbed:pr:review-queue` |
| See what each of my open PRs needs next | `/trackbed:pr:review-queue --mine` |
| Review someone else's PR | `/trackbed:pr:github-review` |
| Respond to review comments on my PR | `/trackbed:pr:github-review-reply` |
| Run tests, linting, and type checks | `/trackbed:verify:run` |
| Investigate a bug | `/trackbed:debug:investigate` |
| Learn which design decisions would have prevented recent bugs | `/trackbed:code:learn-from-fixes` |
| Test a running app | `/trackbed:qa` |
| Find refactoring candidates or tech debt | `/trackbed:code:refactor-opportunities`, or add `--for <spec>` before building a planned change |
| Decide whether to keep, refactor, or rebuild a product, with web research on what you would choose today | `/trackbed:code:rebuild-assessment` |
| Stop agents from repeating a mistake by turning it into a type, lint rule, or check | `/trackbed:code:encode-constraint` |
| Cut agent instructions to the text that measurably helps, turning enforceable rules into checks first | `/trackbed:code:prune-instructions` |
| Upgrade a framework or library | `/trackbed:code:migrate` |
| Explain a system or change visually | `/trackbed:visual:explain` |
| Decide on findings, tradeoffs, or whatever is still waiting on me, in a document that records my choices | `/trackbed:visual:decisions` |
| Make a document easier to read | `/trackbed:text:clarify` |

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

#### Discovery, Research & Learning

Requirements discovery, primary-source research, and checks that you understand a topic.

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:research` | User, Auto | `[research question or topic] [--output <path>]` | Answer a question from primary sources, such as official docs, specs, or source code, and save one cited Markdown artifact. |
| `/trackbed:discovery:wayfinder` | User | `[initiative description \| map-path [ticket-id]]` | Chart a huge or foggy initiative as a local decision map and resolve one open question per session until it is ready for planning. |
| `/trackbed:discovery:interview` | User, Auto | `[topic \| file-path(s) \| siw] [--siw] [--apply] [--visual] [--ui] [--ideate] [--decision-tree] [--research]` | Interview you about a topic, proposal, or spec to uncover requirements, priorities, and non-goals, then write a plan; `--siw` feeds an SIW spec. |
| `/trackbed:discovery:strategic-inquiry` | User | `[focus, e.g. 'onboarding', src/auth, or omit for whole repo] [--max-questions N] [--output <path>] [--inline] [--visual]` | Generate ranked strategic questions about hidden assumptions, contradictions, and load-bearing decisions in a codebase or area. |
| `/trackbed:learn:verify-understanding` | User | `[topic: PR, branch, feature, document, spec, etc.] [--answer-options\|--choices]` | Confirm that you understand a PR, feature, spec, or other topic through questions and a checklist before calling it done. |

#### Product

Product direction, demand validation, post-prototype PRDs, behavior documentation, and design critique.

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:product:strategy` | User | `[optional: section or notes to revisit, e.g. 'metrics', 'active tracks']` | Create or update `STRATEGY.md`, a concise product anchor covering problem, users, metrics, active tracks, and non-goals. |
| `/trackbed:product:validate-demand` | User, Auto | `[idea or evidence] [--output <repo-relative-path>]` | Judge whether a product idea has enough demand evidence to justify more work: GO, PIVOT, KILL, or INSUFFICIENT EVIDENCE. |
| `/trackbed:product:prd` | User | `[feature name or path to an existing PRD]` | Write a PRD after prototyping that records which candidate ships and why, how success is measured, and when to roll back; log results after launch. |
| `/trackbed:product:describe-behavior` | User | `[product or surface] [--source <path>] [--output <path>] [--resume]` | Document how an existing product behaves from the user's perspective, grounded in code, tests, and the running app. |
| `/trackbed:product:design-critic` | User, Auto | `[file-path, screenshot, URL, or product question]` | (experimental) Critique product UI and UX, including flows, hierarchy, trust, and jobs-to-be-done, rather than visual polish alone. |
| `/trackbed:product:review` | User | `<url\|auto> [--flows <flow1,flow2,...>] [--focus <dimension>] [--inline] [--visual]` | (experimental) Review a live product across flows for navigation, discoverability, onboarding, consistency, dead ends, and trust. |

#### Linear

Linear issue tracking. These skills need an authenticated Linear MCP server; `issue-to-pr` and `review-pr` also use the GitHub CLI. See the [shipping guide](trackbed/docs/shipping.md#linear-issue-to-pull-request).

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:linear:backlog-refine` | User | `[team] [--project <name>] [--label <name>] [--stale-days <n>] [--limit <n>\|--all] [--apply]` | Grade a Linear team's open backlog and propose completing, cancelling, merging, splitting, or rewriting issues. Read-only unless `--apply`. |
| `/trackbed:linear:breakdown-findings` | User | `[--auto] [--ask] [--review-each] [--dry-run] [--resume <partial-report-path>] [--team <team>] [--project <project>] [--label <label>] [--] [source ...]` | Turn reviewed audit, review, scan, or QA findings into coordinated, PR-sized Linear issues. |
| `/trackbed:linear:issue-define` | User, Auto | `[--auto [--ask] [--no-draft-approval]] [--] [issue-id or description and/or file paths for context]` | Create or improve a Linear issue that fits one PR; larger work becomes a parent with sub-issues. `--auto` drafts from rough input. |
| `/trackbed:linear:issue-implement` | User, Auto | `<ISSUE-ID> [--auto] [--set-in-progress]` | Implement one Linear issue: branch setup, reference mapping, planning, coding, and fast verification. |
| `/trackbed:linear:issue-to-pr` | User | `<ISSUE-ID> [--continue] [--strict] [--cycles <1-5>] [--depth <balanced\|full>] [--adversarial-review] [--launch-confirmed] [--ship] [--rebase\|--no-rebase] [--implementation-model <model>] [--implementation-effort <level>] [--review-model <model>] [--review-effort <level>]` | Take one Linear issue through implementation, review convergence, and verification; `--ship` also opens the PR and fixes CI. |
| `/trackbed:linear:next` | User | `[team or selection query] [--state <name>] [--agent-ready] [--interest <preference>] [--mine\|--unassigned\|--both] [--project <name>] [--label <name>] [--count <n>] [--limit <n>\|--all]` | Find up to 10 valuable, unstarted Linear issues by default, with plain-language summaries, when deciding what to pick up next. |
| `/trackbed:linear:review-pr` | User, Auto | `[PR-number\|PR-url] [ISSUE-ID]` | Check that an existing PR implements its Linear issue, tracing each requirement to diff, code, and test evidence. Read-only. |

#### Pull Requests

PR creation, review, iteration, and resolution. See the [review guide](trackbed/docs/review.md) and the [shipping guide](trackbed/docs/shipping.md).

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:pr:create` | User, Auto | `[--manual] [--draft] [--rebase] [--base <branch>] [--linear-issue <ISSUE-ID>] [--attach <file[#alt]>]... [--no-capture] [--artifact <file[#name]>]... [--no-artifacts] [--independent-review-line <line>] [--require-generated-description] [--authorize-history-rewrite]` | Publish a new PR with narrative commits, a generated title and body, screenshots, preview artifact uploads, and a lease-protected push. |
| `/trackbed:pr:stack` | User | `[init [--base <trunk>] <branches...> \| submit \| sync \| merge <pr-number> \| adopt [--base <trunk>] <branches...> \| status]` | Create and manage GitHub stacked PRs with gh-stack when a change should land as a chain of small dependent PRs. |
| `/trackbed:pr:adversarial-review` | User, Auto | `[--provider claude\|codex] [--model <id>] [--base <branch>] [--requirements <authoritative requirements>]` | Get one read-only review of your branch from a different model provider than the host you are using. |
| `/trackbed:pr:code-review` | User, Auto | `[--subagent-model <model>] [aspects] [--emphasize <dim>...] [--base <branch>] [--previous-review <path>] [--no-cleanup] [--parallel] [parallel] [--team] [--inline] [--visual] [--loop] [--no-diff-comments]` | Review branch changes for bugs, tests, errors, types, architecture, security, performance, and cleanup; writes `REVIEW_OVERVIEW.md`. |
| `/trackbed:pr:review-convergence` | User, Auto | `[--subagent-model <model>] [--strict] [--rounds <1-5>] [--depth <balanced\|full>] [--adversarial-review [--adversarial-provider claude\|codex] [--adversarial-model <id>]] [--derive \| LINEAR-ISSUE \| --requirements <authoritative requirements>]` | Take a clean committed branch through ordered review gates, bounded fixes, and verification against frozen requirements. |
| `/trackbed:pr:resolve-review` | User, Auto | `[--team] [--implement-only] [--granular] [--severity ...] [--source local\|online\|conductor] [review\|url\|instructions]` | Implement fixes for code-review or Conductor diff-comment findings as commits on the current branch. |
| `/trackbed:pr:github-review-reply` | User, Auto | `[--auto] [--implement\|--no-implement] [--post] [--resolve] [--inline] [--visual] [--humanize] [--human-only\|--bot-only\|--include-bots] [--all] [--only <login>] [pr-url\|instructions]` | Triage review comments on your own PR, make the needed changes, and draft or post replies. |
| `/trackbed:pr:github-review` | User | `[--subagent-model <model>] [pr-number\|pr-url] [--stack] [--draft-review] [--no-clarity-check] [--base <ref>] [--categories a11y,ux,product,visual] [--code-only] [--sequential] [--fresh] [--full] [--include-bots] [--all-threads] [--inline] [--visual] [--keep-worktree]` | Review someone else's GitHub PR or its whole stack, including linked Linear issues. Report-only unless you ask for a pending review. |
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
| `/trackbed:code:optimize` | User | `[spec.yaml \| optimization goal] [--auto]` | (experimental) Run repeatable, metric-driven optimization experiments when a measurable outcome needs variants instead of guess-and-check. |
| `/trackbed:code:refactor-pass` | User | `[scope ... \| --rewrite]` | Simplify recent changes and clean up AI slop slice by slice without changing behavior; `--rewrite` redoes mediocre recent work properly. |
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

Decision records, specs, solution notes, document review, and plain-language editing.

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:docs:adr` | User, Auto | `[decision title]` | Write an Architecture Decision Record for a significant, long-lived decision, following the project's existing ADR format. |
| `/trackbed:docs:feature-spec` | User | `[feature name, brief description, or origin plan path] [--synthesize\|--auto]` | Write a lightweight PRD-style feature spec before coding, for features that need written alignment but not the full SIW workflow. |
| `/trackbed:docs:track-rejected-enhancements` | User | `<record\|check\|append\|reconsider> <concept>` | (experimental) Record rejected enhancement ideas in `.out-of-scope/` and check new requests against them. |
| `/trackbed:docs:review` | User | `[markdown-path] [--trade-offs] [--inline\|--file\|--output <path>] [--visual]` | Review one Markdown document, such as a plan, proposal, or README draft, and get a verdict with severity-ordered findings. |
| `/trackbed:docs:solution-note` | User | `[problem, lesson, or context] \| --refresh [solution-note-path\|--all] [--apply]` | Record a solved problem in `docs/solutions/` after a fix, migration, or lesson; `--refresh` audits existing notes against the code. |
| `/trackbed:docs:ubiquitous-language` | User | — | Extract a DDD-style glossary of domain terms from the conversation into `UBIQUITOUS_LANGUAGE.md`, flagging ambiguous terms. |
| `/trackbed:text:clarify` | User, Auto | `[--humanize] [file-path or text]` | Rewrite prose so readers can understand and act on it quickly; `--humanize` removes AI-writing patterns instead. |

#### Skill Authoring

Create and review plugin skills.

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:skill:create` | User | `[skill-name or description]` | Scaffold a new plugin skill with best-practice structure, frontmatter, and progressive disclosure. |
| `/trackbed:skill:review` | User, Auto | `[skill-path \| skill-name \| proposed skill text]` | Review a skill for focused scope, progressive disclosure, portability, safety, and documentation quality. |

#### Workflow & Configuration

Environment checks, verification, next-skill suggestions, artifact cleanup, guided setup scripts, session review, and hook configuration.

| Skill | Invocation | Arguments | Description |
| --- | --- | --- | --- |
| `/trackbed:setup` | User, Auto | `[--json\|--help]` | Run a read-only health check of the tools, repository context, plugin version, and workspace this plugin depends on. |
| `/trackbed:verify:run` | User, Auto | `[--fast \| --full] [--force] [--base <branch> [--base-commit <oid>]]` | Run the project's tests, linting, formatting, builds, and type checks for affected code; `--fast` runs the quick tier. |
| `/trackbed:workflow:cleanup-artifacts` | User, Auto | `[--auto \| --siw]` | Delete disposable workflow artifacts such as review, audit, and QA reports, plans, and diagrams; `--siw` retires the `siw/` workspace. |
| `/trackbed:workflow:suggest-next` | User, Auto | `[question]` | Suggest at most three trackbed commands for a task or for the artifacts in your workspace, read from the installed skills. Read-only. |
| `/trackbed:workflow:wizard` | User, Auto | `[procedure description or target script path]` | Generate an interactive Bash wizard for manual procedures such as third-party setup, one-off migrations, or CI secrets. |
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
<!-- END SOURCE-SYNCED HOOK ROWS -->
<!-- prettier-ignore-end -->

## Renamed and Removed Commands

Update saved prompts and automation before upgrading; the old names no longer resolve. [CHANGELOG.md](trackbed/CHANGELOG.md) has the release-by-release detail.

### Renamed

| Old → new | What to change |
| --- | --- |
| `kramme-cc-workflow` and `kramme:` → `trackbed` and `trackbed:` | Remove the old plugin and marketplace, then [install Trackbed](#installation--updating). Rename `KRAMME_*` settings to `TRACKBED_*` and `kramme.baseBranch` to `trackbed.baseBranch`. Move the contents of the old `kramme-cc-workflow/` state and config folders to `trackbed/` under `${XDG_STATE_HOME:-$HOME/.local/state}` and `${XDG_CONFIG_HOME:-$HOME/.config}`. Update saved commands and checkout paths to the Trackbed names. |
| `/kramme:siw:spec-audit:auto-fix` and `/kramme:siw:apply-spec-audit-fixes` → `/trackbed:siw:spec-audit --apply <report>` | Pass the report path after `--apply`; `--auto`, `--dry-run`, `--threshold 60-100`, and `--allow-dirty` still work. `--apply` without a path audits first, then fixes the new report. `--dry-run` needs an existing report (`--apply <report> --dry-run`); audit-first dry runs are rejected before auditing or writing files. For a read-only audit, use `--inline` without `--apply`. |
| `/kramme:docs:out-of-scope` → `/trackbed:docs:track-rejected-enhancements` | Nothing; arguments and behavior are unchanged. |
| `/kramme:code:cleanup-ai` → `/trackbed:code:refactor-pass` | The replacement does not preserve the old arguments or side effects. Remove `--auto`; omit arguments to use the canonical branch review scope, or pass file and directory scope tokens instead of a base branch. When cleanup candidates exist, it verifies and checkpoints scoped uncommitted input, then verifies and commits each simplification separately. |
| `/kramme:pr:ux-review` → `/trackbed:pr:product-review` | Arguments are unchanged. It also runs the product reviewer over every changed file by default (`--categories product` gives the former product-only review) and writes `PRODUCT_REVIEW_OVERVIEW.md` with `PROD-NNN` finding IDs. It no longer reads, cleans up, or guards `UX_REVIEW_OVERVIEW.md`, so delete leftover copies by hand. |
| `/kramme:siw:discovery` → `/trackbed:discovery:interview --siw` | Pass `--siw` (or a bare `siw`, or `siw/` paths); plain topic text no longer starts an SIW run. `--apply` now works only on a direct user request and confirms the edits in-session. |
| `/kramme:siw:remove` → `/trackbed:workflow:cleanup-artifacts --siw` | Keeps the SIW-only scope, the transfer-to-Linear-first warning, and the temporary-only, all-SIW, or abort confirmation. It cannot be combined with `--auto`, skips directories instead of force-deleting them when `trash` is missing, and skips `siw/issues/` or `siw/qa-intake/` when they hold unexpected files. |
| `/kramme:pr:verify-description` → `/trackbed:pr:generate-description --check` | Keeps `--base`, `--strict`, the drift rubric, and the report shape; the report heading is now `PR Description Check`. `--strict` also reports two clarity Suggestions: an opening that doesn't say what changes, and an untestable behavior change or risk without a Test plan scenario. Remove `--fix`: after Important or Critical drift, `--check` asks once (y/N) before regenerating and updating the PR; add `--no-update` for a report with no prompt. |
| `/kramme:siw:product-audit` → `/trackbed:siw:spec-audit --product` | Keeps `--auto` and `--inline` and adds the readiness dimensions. Product findings keep `PROD-NNN` IDs but are written to `AUDIT_SPEC_REPORT.md` alongside `SPEC-NNN` findings, are never auto-fixed by `--apply`, and resolve through `/trackbed:siw:resolve-audit`. No skill reads or commit-guards `PRODUCT_AUDIT.md` anymore; SIW spec detection still ignores it, and `/trackbed:workflow:cleanup-artifacts` removes leftover copies. |
| `/kramme:visual:diagram` → `/trackbed:visual:explain` | Keep the topic argument. Find generated diagrams under `~/.trackbed/diagrams/`. |
| `/kramme:visual:onboarding` → `/trackbed:visual:explain --onboarding` | Nothing; the focus-area or audience argument, behavior, and `onboarding-{project-name}.html` output are unchanged. |
| `/kramme:docs:solution-refresh` → `/trackbed:docs:solution-note --refresh` | The note-path and `--all` targets and `--apply` now follow `--refresh`; deletion and consolidation still ask first. |
| `/kramme:code:weakness-audit` → `/trackbed:code:refactor-opportunities --ranked` | Add `--ranked` and drop `--team`. The `full`, `path`, and `feature` scopes, `--output`, `--max-findings`, `--solo`, and `--base` are kept, and it still writes `CODEBASE_WEAKNESS_REPORT.md` with `WA-NNN` IDs. Ranked mode is user-only, so a model or another skill never starts it; automation must ask the user to run it. |
| `/kramme:text:humanize` → `/trackbed:text:clarify --humanize` | Takes one file or one text block per run, and treats a single-line argument that merely contains a slash, such as `Fixed in src/api/orders.ts`, as text. The pattern catalog, opt-in voice pass, and confirm-before-write flow are kept. `/trackbed:pr:github-review` keeps its humanize pass, and `/trackbed:pr:github-review-reply` now humanizes drafted replies only with `--humanize`. |
| `/kramme:pr:plan-split` → `/trackbed:code:breakdown-findings --split` | Keeps `--base <branch>`, `--auto`, the seam strategies, and the SPLIT or KEEP AS ONE decision. It now writes the `PR_PLAN_*.md` set itself instead of printing a handoff. Split plans still carry the worktree Implementation Setup; implement them by hand, then reconcile with `--reconcile`. |
| `/kramme:pr:update-split-plans` → `/trackbed:code:breakdown-findings --reconcile` | Pass the same plan paths, `--all`, `--worktree`, `--source`, `--base`, and `--auto` options. Former no-scope calls must add `--all` to preserve the removed command's active-plan-only default; zero-scope reconcile intentionally retains `trackbed:code:breakdown-findings`'s existing all-indexed behavior. |
| `/kramme:workflow-artifacts:cleanup` → `/trackbed:workflow:cleanup-artifacts` | Nothing; every argument, mode, and safety gate is unchanged. |
| `/kramme:linear:select-next` → `/trackbed:linear:next` | Pass `--agent-ready` instead of `--agent-ready-only`; other arguments and behavior are unchanged. |
| `--auto` → default on `/trackbed:git:recreate-commits`, `/trackbed:pr:create`, `/trackbed:pr:fix-ci`, `/trackbed:pr:generate-description`, and `/trackbed:pr:rebase` | Typed commands, and requests that name one of these skills, now run unattended. Add `--manual` wherever you relied on the prompts; a leftover `--auto` is ignored. `/trackbed:pr:rebase` now skips its safety gates unless you pass `--manual` or `--force-push`. See [Unattended by Default](trackbed/docs/shipping.md#unattended-by-default). |

### Removed

| Removed | Use instead |
| --- | --- |
| `/kramme:siw:issue-define` | Before transfer, update the spec and run `/trackbed:siw:generate-phases`, choosing Append when issues exist. For a standalone issue or after transfer, use `/trackbed:linear:issue-define`. Existing local issue files stay valid; edit them directly and keep `siw/OPEN_ISSUES_OVERVIEW.md` and `siw/LOG.md` in sync. |
| `/kramme:ci:design-pipeline` | Ask directly for CI/CD pipeline design or gate planning. `/trackbed:pr:fix-ci` still handles failures in an existing Pull Request pipeline. |
| `/kramme:product:pulse` | Ask directly for a time-windowed product health recap. `/trackbed:product:strategy` and `/trackbed:product:review` still read existing reports under `docs/pulse-reports/`, and `/trackbed:siw:spec-audit --product` reads compound's reports from its configured `docs_root`, but nothing here generates them anymore. |
| `/kramme:code:incremental` | Use ordinary implementation requests for small verified slices and `/trackbed:code:refactor-pass` for narrow behavior-preserving cleanup. For structural refactors, survey candidates with `/trackbed:code:refactor-opportunities`, then ask for planning and implementation directly. No replacement keeps the interview-driven Decision Document and tiny-commit workflow. |
| `/kramme:code:source-driven` | Use `/trackbed:code:migrate` for version migrations, `/trackbed:research` for cited research artifacts, and the host's source tools to verify unstable third-party facts during implementation. |
| `/kramme:test:generate` | Ask directly for tests that follow the project's existing conventions, and use `/trackbed:test:audit` to assess an existing suite. |
| `/kramme:git:worktree` and `/kramme:git:clean-gone-branches` | Use Conductor workspace management, or run `git worktree` and `git branch` directly. Their helper scripts are gone too, and no replacement keeps their Conductor-path guards or confirmation-gated branch deletion. |
| `/kramme:visual:plan-review` and `/kramme:visual:project-recap` | Use `/trackbed:pr:walkthrough --report` to explain a branch or Pull Request, `/trackbed:visual:explain` to visualize a plan or architecture, and `/trackbed:visual:explain --onboarding` for a codebase overview. |
| `/kramme:visual:generate-image` | Use the image tools in your host. The Gemini image-generation script and its API-key setup are no longer bundled. |
| `/kramme:visual:demo-reel` | Use `/trackbed:pr:create` to reuse or capture and attach screenshots or recordings of UI changes. See [Screenshots](trackbed/docs/shipping.md#screenshots). |
| `/kramme:session:context-setup` | `/trackbed:code:work-from-plan`, `/trackbed:code:plan-to-pr`, and `/trackbed:linear:issue-implement` keep a shared preparation checklist with focused context loading, and a shared forward-progress reference covers context recovery. Ask directly for rules-file updates; the setup ritual, markers, and mandatory repair gate are retired. |
| `/kramme:nx:setup-portless` and the `nx` skill domain | Ask directly for portless setup or Nx `dev:local`/`dev:full` target wiring. No replacement keeps its target templates or certificate-trust steps. |
| `/trackbed:visual:check-slop` | Ask directly for a check of HTML screens for AI-style UI patterns, or use `/trackbed:pr:product-review` for broader UX, visual, and accessibility critique. The bundled Gesso Build detector, its 73 rules, and its `--fix` mode are no longer shipped. |
| `/trackbed:docs:sync-release` | Ask directly to compare install, usage, architecture, and contract docs against a release range, or use `/trackbed:docs:review` for one document. No replacement keeps the evidence-linked drift report or its `--apply` mode. |
| `/trackbed:docs:to-markdown` | Ask directly for a conversion, or run MarkItDown yourself: `uvx --from 'markitdown[all]' markitdown <file>`. `/trackbed:setup` no longer checks for `uvx` or `markitdown`. |
| `/trackbed:docs:update-agents-md` | Ask directly for `AGENTS.md` edits, or use `/trackbed:code:encode-constraint` to turn a rule into a check. Its keyword style rules, pointer checks, and Hard-Cut Greenfield Policy template are no longer shipped. |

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

This workspace also includes local maintenance skills under `.agents/skills/`, exposed to Claude Code through the `.claude/skills` symlink. These are for maintaining this repository and are not shipped as part of the public plugin.

| Skill | Description |
| --- | --- |
| `/trackbed:skill:audit-sources` | Audits one or more skills against declared inspiration sources, bootstraps missing `references/sources.yaml` manifests, detects upstream changes from commit history through `gh` for GitHub-hosted sources and from normalized hashes for other sources, retains no fetched source bodies, and writes `.context/skill-source-audit-<timestamp>.md` reports. |

Run `/trackbed:skill:audit-sources` monthly and again before each quarterly catalog review. The audit stays manual because fetching upstream content and trusting its contents are deliberate decisions.

A reported upstream change is a prompt to review a skill, never permission to change it. Fold suggestions into a `SKILL.md` only after human review, and refresh a `baseline_hash` only from a fetch that returned the real source rather than a redirect, login, or error page.

## Attribution

This plugin is shaped by work shared across the agent-tooling community. The sections below credit the projects, practitioners, standards, and official documentation behind specific skills, workflows, and conventions.

Copied prose, scripts, templates, and substantial assets must be permitted by a verified upstream license and ship with its complete required notice, not only an attribution in this README. Adapted workflows should record their source in the skill's `references/sources.yaml`, rewrite the workflow in this plugin's style, and avoid direct ports of long monolithic skill bodies. See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) for retained third-party material and its skill-local notices.

### From [addyosmani/agent-skills](https://github.com/addyosmani/agent-skills)

- `trackbed:code:work-from-plan`, `trackbed:code:plan-to-pr`, and `trackbed:linear:issue-implement` context preparation, plus the shared forward-progress reference's context recovery: Adapted from [context-engineering](https://github.com/addyosmani/agent-skills/tree/main/skills/context-engineering).
- `trackbed:docs:feature-spec`: Adapted from [spec-driven-development](https://github.com/addyosmani/agent-skills/tree/main/skills/spec-driven-development).
- `trackbed:docs:adr`: Adapted from [documentation-and-adrs](https://github.com/addyosmani/agent-skills/tree/main/skills/documentation-and-adrs).
- `trackbed:code:deprecate`: Adapted from [deprecation-and-migration](https://github.com/addyosmani/agent-skills/tree/main/skills/deprecation-and-migration).
- `trackbed:code:api-design` contract-first rules, retry safety with idempotency keys, error shape and status mapping, naming conventions, pagination, REST patterns, and TypeScript interface patterns: Adapted from [api-and-interface-design](https://github.com/addyosmani/agent-skills/tree/main/skills/api-and-interface-design).
- `trackbed:code:encode-constraint` bypass guards, shrink-only baselines, entry-point red runs, and check-script exit statuses: Informed by [constraint-driven-development](https://github.com/addyosmani/agent-skills/tree/main/skills/constraint-driven-development).
- `trackbed:debug:triage-to-issue` Prove-It regression-test conventions: Adapted from [test-driven-development](https://github.com/addyosmani/agent-skills/tree/main/skills/test-driven-development).
- `trackbed:debug:investigate` and `trackbed:debug:triage-to-issue` shared root-cause procedure (reproduce, isolate, trace, and bisect guidance): Adapted from [debugging-and-error-recovery](https://github.com/addyosmani/agent-skills/tree/main/skills/debugging-and-error-recovery).
- `trackbed:browse` security boundaries, JavaScript constraints, content boundary markers, and Addy marker conventions: adapted from [browser-testing-with-devtools](https://github.com/addyosmani/agent-skills/tree/main/skills/browser-testing-with-devtools).
- `trackbed:qa` network triage ladder, clean-console standard, accessibility ladder, and Addy marker conventions: adapted from [browser-testing-with-devtools](https://github.com/addyosmani/agent-skills/tree/main/skills/browser-testing-with-devtools).
- `trackbed:git:commit-message`, `trackbed:pr:generate-description`, `trackbed:git:recreate-commits`, `trackbed:pr:rebase`: Addy output markers, the Change Summary triplet (`CHANGES MADE / THINGS I DIDN'T TOUCH / POTENTIAL CONCERNS`) in `trackbed:git:recreate-commits`, 6-item pre-commit checklist, and "dev branches are costs" framing adapted from [git-workflow-and-versioning](https://github.com/addyosmani/agent-skills/tree/main/skills/git-workflow-and-versioning). Addy's per-commit Conventional Commits rule is explicitly rejected.

### From [EveryInc/compound-engineering-plugin](https://github.com/EveryInc/compound-engineering-plugin)

- `trackbed:architecture-strategist`, `trackbed:design-iterator`, and `trackbed:performance-oracle`: Adapted from the plugin's review agents.
- `trackbed:product:strategy`: Adapted from skill `ce-strategy`.
- `trackbed:code:optimize`: Adapted from [ce-optimize](https://github.com/EveryInc/compound-engineering-plugin/tree/6f9ab03a031c054a8046659926251fb6c149269f/plugins/compound-engineering/skills/ce-optimize), reviewed at commit `6f9ab03a031c054a8046659926251fb6c149269f`.
- `trackbed:session:automate-repeats`: Adapted from skill `ce-sessions`, including its safe session discovery and extraction scripts reviewed at commit `6f9ab03a031c054a8046659926251fb6c149269f`.
- `trackbed:setup`: Informed by skill `ce-setup`, first reviewed at commit `6f9ab03a031c054a8046659926251fb6c149269f`; its workflow and checker are original.
- `trackbed:docs:solution-note` (including `--refresh`): Adapted from skills `ce-compound` and `ce-compound-refresh`, reviewed at commit `6f9ab03a031c054a8046659926251fb6c149269f`.
- `trackbed:docs:review`: Adapted from [ce-doc-review](https://github.com/EveryInc/compound-engineering-plugin/tree/main/plugins/compound-engineering/skills/ce-doc-review).
- `trackbed:code:work-from-plan`: Adapted from [ce-work](https://github.com/EveryInc/compound-engineering-plugin/tree/main/plugins/compound-engineering/skills/ce-work) and [ce-plan](https://github.com/EveryInc/compound-engineering-plugin/tree/main/plugins/compound-engineering/skills/ce-plan) as a thin routing adapter, not a full autonomous execution pipeline.
- `trackbed:linear:issue-implement` showing the issue title before the first write, tool discovery before reporting Linear unavailable, the stop after two failed fixes, and pending user action for acceptance criteria outside the repository: Informed by [ce-work](https://github.com/EveryInc/compound-engineering-plugin/tree/7dc50943bbf959dbe6a93a175e41e5fff8395e00/skills/ce-work), reviewed at commit `7dc50943bbf959dbe6a93a175e41e5fff8395e00`.
- `trackbed:pr:triage-risk` handling of deleted files and quiet failures: Informed by `ce-code-review` pull requests [#1719](https://github.com/EveryInc/compound-engineering-plugin/pull/1719) and [#1888](https://github.com/EveryInc/compound-engineering-plugin/pull/1888), reviewed at commit `18c2be5e3d79024f20bce936b8cb05272621760a`.
- `trackbed:code:api-design` Design It Twice framing rules and final-pick verification: Informed by [ce-bakeoff](https://github.com/EveryInc/compound-engineering-plugin/tree/main/skills/ce-bakeoff), reviewed at commit `6e7655a1ccf359e9e82cdcbdf38fa37a4ec680e1`.
- Codex converter: Inspired by the plugin's converter approach.
- External-source adaptation policy, copied-script attribution guardrails, and artifact-lifecycle prompts: Informed by [the repository at commit `6f9ab03a031c054a8046659926251fb6c149269f`](https://github.com/EveryInc/compound-engineering-plugin/tree/6f9ab03a031c054a8046659926251fb6c149269f), including representative skills `ce-compound`, `ce-compound-refresh`, `ce-plan`, `ce-code-review`, and `ce-optimize`.
- Shared dev-server detection scripts and browser-facing auto URL detection contract: Adapted from [ce-polish](https://github.com/EveryInc/compound-engineering-plugin/tree/6f9ab03a031c054a8046659926251fb6c149269f/plugins/compound-engineering/skills/ce-polish), reviewed at commit `6f9ab03a031c054a8046659926251fb6c149269f`.

### From [google/elephant-goldfish-model](https://github.com/google/elephant-goldfish-model)

Reviewed at commit `403d8881d62022490637d740657b33f01e321ea8`, the Codex integration guide at `4ac6b173c15704339bcd654f22a16b4c30120385`, and the readiness standard and style reviewer at `6efc127defc561e3a672b3d155b8216255a10e25`. These are ideas rewritten in this plugin's own words; no upstream text is retained.

- `trackbed:cold-reader` and its launch contract: Informed by its [Claude Code](https://github.com/google/elephant-goldfish-model/blob/403d8881d62022490637d740657b33f01e321ea8/docs/claude.md) and [Codex](https://github.com/google/elephant-goldfish-model/blob/4ac6b173c15704339bcd654f22a16b4c30120385/docs/codex.md) integration guides.
- The marker technique in `scripts/probe-cold-reader-isolation.js` and the probe's [run record](trackbed/docs/development.md#probe-run-record): Informed by its [isolation probe](https://github.com/google/elephant-goldfish-model/blob/403d8881d62022490637d740657b33f01e321ea8/tests/integration/test_claude.py) and [harness test record](https://github.com/google/elephant-goldfish-model/blob/403d8881d62022490637d740657b33f01e321ea8/TESTING.md).
- The comprehension read in `trackbed:docs:review` and `trackbed:siw:spec-audit`: Informed by its [comprehension reviewer](https://github.com/google/elephant-goldfish-model/blob/403d8881d62022490637d740657b33f01e321ea8/agents/comprehension.md).
- The opt-in false-compromise read (`--trade-offs`) in `trackbed:docs:review`: Informed by its [inventive catalyst](https://github.com/google/elephant-goldfish-model/blob/6a8001ea31ccf72430ba0603a467ec6df9f69dd7/agents/inventive_catalyst.md) reviewer, reviewed at commit `6a8001ea31ccf72430ba0603a467ec6df9f69dd7`; trackbed writes its own pattern list.
- The current-state claims check in `trackbed:codebase-pattern-reviewer` and the `path:line` citation check in `scripts/check-doc-citations.py`: Informed by its [codebase details reviewer](https://github.com/google/elephant-goldfish-model/blob/403d8881d62022490637d740657b33f01e321ea8/agents/codebase_details.md).
- The `trackbed:siw:spec-audit` checks for file boundaries, decisions left to the implementer, defensive additions, and caveat remedies: Informed by its [readiness standard](https://github.com/google/elephant-goldfish-model/blob/6efc127defc561e3a672b3d155b8216255a10e25/resources/document_standards/implementation-readiness-standard.md), [review design](https://github.com/google/elephant-goldfish-model/blob/403d8881d62022490637d740657b33f01e321ea8/docs/designs/review.md), and [style reviewer](https://github.com/google/elephant-goldfish-model/blob/6efc127defc561e3a672b3d155b8216255a10e25/agents/style.md).
- The Caveats and Claims test in the shared plain-language rubric that `trackbed:text:clarify` and `trackbed:pr:generate-description` apply: Informed by its [style reviewer](https://github.com/google/elephant-goldfish-model/blob/6efc127defc561e3a672b3d155b8216255a10e25/agents/style.md).
- The failure-signal, rollback, and running-cost checks in `trackbed:siw:spec-audit` and `trackbed:docs:review`: Informed by the cost, migration, and observability lenses in [egm-brainstorm](https://github.com/google/elephant-goldfish-model/blob/403d8881d62022490637d740657b33f01e321ea8/skills/egm-brainstorm/SKILL.md).
- Rejected approaches in `trackbed:docs:feature-spec`: Informed by [egm-draft](https://github.com/google/elephant-goldfish-model/blob/403d8881d62022490637d740657b33f01e321ea8/skills/egm-draft/SKILL.md).
- Where `trackbed:docs:adr` may take deciders from: Informed by the rejection-attribution change to [egm-draft](https://github.com/google/elephant-goldfish-model/blob/de27902a154c4a92dd52aac50082d53873e6ac91/skills/egm-draft/SKILL.md) in [#249](https://github.com/google/elephant-goldfish-model/pull/249), reviewed at commit `de27902a154c4a92dd52aac50082d53873e6ac91`.
- `trackbed:workflow:suggest-next`: Informed by the draft [EGM Ask design](https://github.com/google/elephant-goldfish-model/blob/394aa38db6ceb641d4e37adc552e0a56535aa093/docs/designs/ask.md) from [#218](https://github.com/google/elephant-goldfish-model/pull/218), reviewed at commit `394aa38db6ceb641d4e37adc552e0a56535aa093`.
- The contest and escalate rules in `trackbed:siw:resolve-audit` and `trackbed:pr:resolve-review`: Informed by [egm-resolve](https://github.com/google/elephant-goldfish-model/blob/403d8881d62022490637d740657b33f01e321ea8/skills/egm-resolve/SKILL.md).

### Other sources

- `trackbed:verify:run` evidence-before-claims rule and red-green check: Inspired by [obra/superpowers](https://github.com/obra/superpowers)' verification-before-completion skill.
- `trackbed:debug:triage-to-issue`: The hands-off bug-to-issue workflow is adapted from Matt Pocock's [triage-issue](https://github.com/mattpocock/skills/tree/383b6a06d59c4ce0ffcb14112bfd91265a86cf91/skills/triage-issue), while its vertical RED-GREEN cycle guidance is adapted from Pocock's [TDD skill](https://github.com/mattpocock/skills/tree/main/skills/engineering/tdd).
- Module-depth guidance in `trackbed:code:agent-readiness`, `trackbed:code:refactor-opportunities`, `trackbed:code:api-design`, `trackbed:pr:code-review` with `trackbed:architecture-strategist`, `trackbed:pr:triage-risk`, and the spec, issue, and plan templates: Informed by AI Hero's [How To Make Codebases AI Agents Love](https://www.aihero.dev/how-to-make-codebases-ai-agents-love). The shared architecture glossary adapts the vocabulary of Matt Pocock's [codebase-design skill](https://github.com/mattpocock/skills/tree/main/skills/engineering/codebase-design).
- `trackbed:code:refactor-opportunities` hot-spot seeding, deepening patterns, planned-change mode (`--for`), and one-item hand-off: Informed by Matt Pocock's [improve-codebase-architecture skill](https://github.com/mattpocock/skills/tree/main/skills/engineering/improve-codebase-architecture) and AI Hero's [guide to it](https://www.aihero.dev/skills-improve-codebase-architecture).
- Name-collision guidance in the shared implementation context checklist that `trackbed:linear:issue-implement`, `trackbed:code:work-from-plan`, and `trackbed:code:plan-to-pr` apply, and the search-uniqueness checks in `trackbed:code:agent-readiness`: Informed by Modem's [How AI coding agents read your code](https://modem.ai/blog/how-coding-agents-read-your-code).
- `trackbed:code:audit-practice`: The eighteen mistakes it checks for are adapted from Matt Pocock's [post on agentic coding mistakes](https://x.com/mattpocockuk/status/2109973273924579720), with terms read through AI Hero's [AI Coding Dictionary](https://www.aicodingdictionary.com/).
- `trackbed:code:encode-constraint`: Inspired by [@poteto's X post](https://x.com/poteto/status/2109699980248408574) on treating the codebase as agent memory and turning each observed agent mistake into a constraint.
- `trackbed:code:rebuild-assessment`: Its preference for replacing components step by step over a full rewrite follows Martin Fowler's [Strangler Fig](https://martinfowler.com/bliki/StranglerFigApplication.html), and its inventory of what a rebuild would have to rediscover follows Joel Spolsky's [Things You Should Never Do, Part I](https://www.joelonsoftware.com/2000/04/06/things-you-should-never-do-part-i/).
- `trackbed:product:prd`: The PRD written after prototyping as a decision record, with its behavior contract, golden-set evals, rollout gates, kill switch, and change log, is adapted from Aakash Gupta's [post on an AI-era PRD template](https://x.com/aakashgupta/status/2112951808050245874).
- The `shape:deleted-test` risk signal in `trackbed:pr:triage-risk` and the removed-coverage check in `trackbed:pr-test-analyzer`: Informed by the pre-merge check for weakened tests in Daniel Moka's [article on building a software factory](https://x.com/dmokafa/status/2122591275845112164).
- `trackbed:git:commit-message`: From [getsentry/skills](https://github.com/getsentry/skills/blob/main/plugins/sentry-skills/skills/commit/SKILL.md).
- `trackbed:text:clarify` and the shared plain-language rubric that `trackbed:pr:generate-description` also applies: Inspired by [fofr's GOV.UK style skill](https://gist.github.com/fofr/505e225f9bf5e839d30c12ba6bfa0be2) and official GOV.UK guidance on [identifying user needs](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/plan-manage-content/identify-user-needs/) and [using clear language](https://guidance.publishing.service.gov.uk/writing-to-gov-uk-standards/writing-guidelines/clear-language/), adapted into a locale-neutral reader-task workflow.
- `trackbed:text:clarify --humanize`: Its AI-writing pattern catalog adapts Wikipedia: Signs of AI writing (maintained by WikiProject AI Cleanup) under CC BY-SA 4.0 and retains adapted text from [blader/humanizer](https://github.com/blader/humanizer)'s `SKILL.md` at commit [`3e1da8bfce43ecbe43a56f3cb00b62fbdf1cbd56`](https://github.com/blader/humanizer/blob/3e1da8bfce43ecbe43a56f3cb00b62fbdf1cbd56/SKILL.md) under the MIT License. Both notices ship with the skill.
- `trackbed:visual:explain`, including its `--onboarding` mode: Adapted from [nicobailon/visual-explainer](https://github.com/nicobailon/visual-explainer).
- Skills authoring patterns: Inspired by [mgechev/skills-best-practices](https://github.com/mgechev/skills-best-practices).
- Current-model checks in `trackbed:skill:review`, `trackbed:skill:create`, `trackbed:code:audit-agent-config`, and `trackbed:code:audit-practice`: Informed by Anthropic's prompting guides for [Claude Fable 5.2](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-fable-5-2) and [Claude Opus 5.5](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/prompting-claude-opus-5-5) and OpenAI's [Using GPT-6.2](https://developers.openai.com/api/docs/guides/latest-model) guide.
- Turn-ending rules in `trackbed:linear:issue-to-pr`, `trackbed:code:plan-to-pr`, `trackbed:pr:review-convergence`, and `trackbed:pr:github-review`, and the reader rule in the shared final report and decision request formats: Informed by the same three guides.
- Effort handling for stepped-down reviewers in the shared review model policy: Grounded in Claude Code's [subagent documentation](https://code.claude.com/docs/en/sub-agents).
- `trackbed:session:automate-repeats` effectiveness evidence, counterfactual improvement gate, and explicit skill-use extraction: Inspired by Warp's [skill-doctor workflow, rubrics, guidance, and collector at commit `737129f`](https://github.com/warpdotdev/common-skills/tree/737129fae58e1feb4ec956c0f0bfa597b5c6ee89/.agents/skills/skill-doctor).
- `trackbed:pr:github-review-reply`: GitHub review comment listing, review-summary reads, top-level PR comment reads/posts, reply posting, review thread mapping, and thread resolution operations are grounded in official GitHub REST and GraphQL API documentation.
- `trackbed:pr:github-review`: review-requested PR discovery, PR-context reads, `pull/<N>/head` fetch, existing-conversation mapping (REST review comments, GraphQL review threads, issue comments, prior reviews), and the optional review-submission/reply appendix are grounded in the GitHub CLI manual and official GitHub REST/GraphQL/search documentation.

## License

MIT
