# code:prune-instructions

Use it when your repository's agent instructions have grown and you no longer know which of them help. It reads `AGENTS.md`, `CLAUDE.md`, rule files, skills, and architecture and spec docs, deletes what only repeats the code, and turns each rule a tool can check into a lint rule, type, or test. Then it measures the rest: agents do the same real task with the full instructions, with domain docs only, and with a minimal root file, and the text that does not earn its place is deleted. For read-only verdicts on agent configuration, use `trackbed:code:audit-agent-config`; for one recurring mistake, use `trackbed:code:encode-constraint`.

## Before you run it

- **It edits files.** Checks, deleted prose, and a shorter root file are left uncommitted for you to review. You approve the plan once before any edit.
- **The eval costs money.** It plans at least three headless Claude Code sessions per condition and task, plus one judgment per usable run. You approve the scheduling budget before the first call. Each attempt, including a retry, reserves its estimated limit plus 10% headroom. Actual charges can exceed that estimate. Use `--no-eval` to stop after the checks and deletions.
- **It needs the `claude` CLI** on your `PATH` for the eval, and a recently merged change whose tests can be held out works best as the task.
- **The eval measures Claude Code.** Keep rules specific to Cursor or another host in every condition.
- **The rule is fixed first.** You agree on the tasks, the scoring rubric, and the rule that decides what is deleted before any run starts. Any checks added during the prune are carried into every condition. After registration, changing those inputs requires a new run.

## Arguments

| Argument | Meaning |
| --- | --- |
| `[scope-path]` | Audit only instruction files at or under this path. Without it, the whole repository is audited. |

## Options

| Option | Effect |
| --- | --- |
| `--no-eval` | Stop after turning rules into checks and deleting redundant prose. Kept judgment rules are reported as unproven. |
| `--eval-dir <path>` | Resume an earlier run from its eval directory, after checking that nothing it pre-registered has changed. |

## Examples

```text
# Prune and measure the whole repository's agent instructions
/trackbed:code:prune-instructions

# Only turn rules into checks and delete redundant prose
/trackbed:code:prune-instructions --no-eval

# Resume an eval that stopped partway
/trackbed:code:prune-instructions --eval-dir .context/prune-instructions/2026-12-04-c8m2
```

## What you get

- **Uncommitted changes:** new or tightened checks, each shown failing on a violation and passing on the repository, and the prose they replace deleted.
- **A claim ledger:** every statement in the instruction files, classed as restating code, mechanically enforceable, or a judgment call, with its evidence and what happened to it.
- **A scorecard:** each condition's median score per task, from blinded judgments and objective probes. It lists the selected configuration and its edits, or identifies files whose current contents differ from the tested baseline and prevent applying those edits.
- **What agents read:** observed opens, possible preloads, and tasks where extra text made results worse.
- **A leak audit:** runs that reached outside their copy, loaded unexpected plugins, or used the network are excluded and rerun.
- `REPORT.md`, transcripts, judgments, the paid-attempt log, and the pre-registration lock in a unique, Git-ignored eval directory under `.context/prune-instructions/`.

Recurring agent mistakes seen in the runs become checks, not new instructions.
