# How trackbed Works

trackbed adds three kinds of components to your coding agent: skills you run, agents that skills delegate to, and hooks that run on their own. This page explains each one and what they leave behind in your repository.

## Skills

A skill is a named workflow, such as reviewing a branch or opening a Pull Request.

- **Running one.** Type `/trackbed:<name>` in Claude Code or `$trackbed:<name>` in Codex, followed by any arguments: `/trackbed:pr:code-review --base develop`.
- **Names.** Most names are `<area>:<action>`, so `pr:fix-ci` works on Pull Requests and `linear:next` works with Linear. [Find a Skill by Task](../../README.md#find-a-skill-by-task) maps what you want to do to the skill for it.
- **What it changes.** Each usage guide describes the effects before its examples. Check this separately from the invocation label. A command you type yourself can still push without asking again.

## Who can start a skill

**User** means you must ask for that skill. **User, Auto** means the host can also select it, subject to that skill's rules. **Background** means the host applies it without a command, as with commit-message guidance.

| How work starts | Example | What it authorizes |
| --- | --- | --- |
| You name the command | You run `/trackbed:pr:create --manual` | You get prompts about committing and publishing. Without `--manual`, a direct invocation publishes unattended. |
| The host selects a matching skill | You ask, “Which checks pass on this branch?” | The host can select `/trackbed:verify:run` to run checks. That request doesn't authorize fixing failures or publishing. |
| A workflow delegates a step | You run `/trackbed:linear:issue-to-pr DISC-202 --ship` | The workflow can call `trackbed:pr:create` to publish that issue branch. Without `--ship`, it stops after verification. |

`User, Auto` is not blanket permission. For example, `pr:create` allows automatic delegation only from the issue and plan publishing workflows. The host's permissions still apply. See [which commands run unattended](shipping.md#unattended-by-default) and [host auto mode](../../README.md#auto-mode).

## What a workflow considers

When planning a feature, designing an API, or checking a change, Trackbed weighs three perspectives: can users complete the task (UX), can developers maintain and test it (DX), and can an agent find the right instructions and verify the result (AX)? A change need not affect all three. Preserve behavior outside the task, explain deliberate tradeoffs, and back regression claims with checks.

## Agents

An agent is a specialist that a skill hands part of its work to, such as `trackbed:security-reviewer` or `trackbed:pr-test-analyzer`. `/trackbed:pr:code-review` starts the review agents that apply to your changes and combines what they report.

You rarely start an agent yourself. Most agents only report findings and cannot edit files; each [agent's page](../../README.md#agents) says whether it changes code and which skills use it.

## Hooks

A hook runs without being asked, around the host's own actions. `block-rm-rf` stops a destructive delete before it runs, `auto-format` formats a file after the agent edits it, and `update-check` tells you when a new version is out.

Every hook can be switched off with `/trackbed:hooks:toggle`. The [Hook Reference](hooks.md) describes each one.

## Reports

Many skills write a Markdown file in your project. For example, code review saves `REVIEW_OVERVIEW.md` in the project root, or in `.context/` in a Conductor workspace where Git ignores that folder. `/trackbed:pr:resolve-review` reads that report, applies eligible fixes, and commits them locally. [Walk through an example](tutorial-review.md).

- Add `--inline` to get the result in the conversation instead of a file, on skills that support it.
- Add `--visual` to also get an interactive page. See [Visual Reports](visual-reports.md).
- These files are working files, not part of your change. `/trackbed:workflow:cleanup-artifacts` removes them, and the `confirm-review-responses` hook asks before one is committed.
- Skills that can resume after an interruption keep their progress under `.context/`, which must be git-ignored.

## Two Hosts, One Plugin

The plugin is written for Claude Code and converted into a native Codex plugin from the same source, so both hosts get the same skills and hooks. Two things differ:

- Commands start with `/` in Claude Code and `$` in Codex.
- In Codex, each agent is packaged as a skill.

## Where to Go Next

- [Quick Start](../../README.md#quick-start) installs the plugin and runs a first skill.
- [Workflows](../../README.md#workflows) shows the skills in the order a change moves through them.
- [Troubleshooting](troubleshooting.md) covers what to check when something does not work.
