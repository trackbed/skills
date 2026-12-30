# linear:issue-implement

Explore one Linear issue and choose how to proceed after seeing a technical plan. For automated review and optional publication use `trackbed:linear:issue-to-pr`.

**What this changes:** Creates or switches branches and can edit and commit code. Only `--set-in-progress` updates Linear.

## Before you run it

- The Linear MCP server is connected. See [MCP servers](../mcp-servers.md#linear).
- Creating a new issue branch requires `python3` for base resolution.
- With uncommitted changes, you are asked whether to stash, commit, discard, or abort. With `--auto`, the run stops instead.
- Work prepared in SIW is moved to Linear first with `trackbed:siw:transfer-to-linear`.

## Arguments

| Argument     | Meaning                                           |
| ------------ | ------------------------------------------------- |
| `<ISSUE-ID>` | The Linear issue to implement, such as `ABC-123`. |

## Options

| Option | Effect |
| --- | --- |
| `--auto` | Skip the plan confirmation and the approach question when the technical path is clear, and implement autonomously. It still asks about ambiguities that would change scope or behavior. `trackbed:linear:issue-to-pr` sets it when it delegates. |
| `--set-in-progress` | Move the issue to its team's started status, preferring one named In Progress, before any branch work. It asks first unless the issue is in Backlog. Without the flag, Linear is not changed. |

## Examples

```text
# Plan the issue, then choose how to implement it
/trackbed:linear:issue-implement ABC-123

# Also move the issue to In Progress before starting
/trackbed:linear:issue-implement ABC-123 --set-in-progress

# Implement autonomously when the path is clear
/trackbed:linear:issue-implement ABC-123 --auto
```

## What you get

- The issue's branch checked out, under the name Linear suggests. A new branch starts from the repository's [base branch](../shipping.md#base-branch).
- In interactive mode, a summary of the issue: requirements, acceptance criteria, and linked context, including anything that could not be opened.
- In interactive mode, a technical plan to confirm, then a choice of approach:
  - Guided Implementation: step by step, with your review after each task.
  - Context Setup Only: a todo list and starting points, and you drive.
  - Autonomous Implementation: the agent implements, commits as it goes, and runs the project's fast checks.
- With `--auto`, planning still happens but intermediate summaries and plan approval are skipped. You get one report of the changes, the check results, each acceptance criterion with its evidence, and anything that needs your action outside the repository.

If the issue requires owner review of the finished work, even `--auto` pauses before the specified action. You get the proposed change, check results and the decision the owner needs to make. The issue stays open. Starting work or approving the plan never counts as accepting the result. Resume with the recorded owner decision and verify any requested changes. If the decision only holds the merge, you can open the Pull Request while it is pending.

The skill rechecks prerequisites after confirmation, including new comments and changes to linked evidence. If a prerequisite is unmet or cannot be verified, the skill stops before it moves the issue or creates a branch.

When you are ready to publish, run `trackbed:pr:create`. The [shipping guide](../shipping.md#implementing-an-issue-directly) has more detail.
