# workflow:sustain-work

Give an agent one assignment and a time budget, and have it keep deepening the work instead of stopping at the first draft. Use it for investigations or improvements that deserve hours.

**What this changes:** Writes a ledger and notes under `.context/sustained-runs/` in your project, which Git ignores, and the deliverable you asked for. While the run is active, the [`sustained-run` hook](../hooks.md#sustained-run) refuses to let that session finish early. The duration authorizes time only, not extra spending, permissions, or scope.

## Before you run it

- Python 3.8 or later is needed. In Codex, review and trust the plugin's hooks first, because Codex skips them until you do.
- A long run uses your usage limit the whole time. State any spending limit in the assignment.
- Give the session the permissions the work needs. A permission prompt nobody answers stops the run.
- To run many assignments, start each one in its own workspace with this command as its first message. [product:investigation-prompts](product-investigation-prompts.md) writes prompts that already start with it.

## Arguments

| Argument | Meaning |
| --- | --- |
| `<duration>` | The time budget, from `10m` to `24h`, such as `90m` or `12h`. |
| `<assignment or path>` | What to work on, or a file that holds the assignment. |
| `[run]` | With `--resume` or `--status`: the run's name, when several are active. |

## Options

| Option | Effect |
| --- | --- |
| `--resume` | Continue an interrupted run. Time the session was not running does not count as worked. Repeating it after the run is finished only reports the outcome. |
| `--status` | Show the clock, open work, and whether the run needs to be resumed. Changes nothing. |

## Examples

```text
# Work on a prompt file for 12 hours
/trackbed:workflow:sustain-work 12h prompts/001.md

# Spend 90 minutes on a question
/trackbed:workflow:sustain-work 90m Can the sync engine lose edits made offline?

# Continue after a crash, a usage limit, or a closed app
/trackbed:workflow:sustain-work --resume

# See how far a run is
/trackbed:workflow:sustain-work --status
```

## What you get

- The deliverable, with what changed after the first draft, what was verified, and what was not.
- A time account that separates elapsed, worked, automated, blocked, and interrupted time. `worked` is how long the run was open. It does not prove that every minute was active. A long stretch with nothing recorded counts as interrupted.
- A finish before 95% of the budget only with a recorded cause: no useful work left, blocked, a limit reached, or your request.

The run cannot guarantee everything. This is what handles each kind of failure:

| Failure | What handles it |
| --- | --- |
| The agent decides it is done early | The hook sends it back to work, up to three times in a row without progress |
| A crash, a closed app, a sleeping computer, or a usage limit | Nothing inside the session. Run `--resume`, or have something outside it do so, such as `/loop 30m /trackbed:workflow-sustain-work --resume` in an open Claude Code session or a scheduler |
| Time spent on low-value work | Your judgment, from the ledger's closed items and their evidence |
