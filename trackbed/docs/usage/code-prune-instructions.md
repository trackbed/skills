# code:prune-instructions

Find out which rules in `AGENTS.md`, `CLAUDE.md`, and related files earn their place. Compare a real task with full instructions, domain docs only, and minimal instructions. For read-only advice use `trackbed:code:audit-agent-config`.

**What this changes:** After plan approval, removes redundant instructions and replaces enforceable rules with checks. Leaves edits uncommitted. The default evaluation runs paid agent sessions.

## Before you run it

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
