# pr:hindsight

Use it after you finish implementing something, before a review or a Pull Request. If you implemented this from scratch, knowing what you know now, what would you change? The skill drafts a plan from the requirements and compares it with the branch. It leaves project files alone and writes no report. Resolving a remote base can update local Git metadata. To redo the implementation, use `trackbed:code:refactor-pass --rewrite`. For a decision about a whole product, use `trackbed:code:rebuild-assessment`.

## Options

| Option | Effect |
| --- | --- |
| `--base <branch>` | Compare against `<branch>` instead of the detected base. For an unsubmitted or stale gh-stack layer, detection uses its parent when available. |
| `--intent <text>` | What the change is meant to achieve. The fresh plan is built from it, so this matters most before a Pull Request exists and when the commits say little. It must come last: everything after it is read as the intent. |

## Examples

```text
# Ask what you would change about the current branch
/trackbed:pr:hindsight

# Compare against the develop branch
/trackbed:pr:hindsight --base develop

# Say what the change is for, before a Pull Request exists
/trackbed:pr:hindsight --intent Let admins export the audit log as CSV
```

## What you get

- A reply in the conversation and no file. It covers committed, staged, unstaged, and untracked changes.
- A verdict first: you would build it the same way, the same way with some changes, or a different way. Then the goal as it understood it, so you can correct it.
- One item per worthwhile change, with its location, what the plan does instead, why it is better, and what changing it costs now. `change now` covers missed requirements and worthwhile changes that get materially costlier or riskier after merge. Other worthwhile changes are `follow-up`. Changes that cost more than they gain get one line each.
- The base, stack summary when applicable, number of changed files, and any files it did not read in full. The reply identifies whether the planner had independent context, loaded working-tree instructions, or used this conversation. It flags a brief inferred from the diff.

When the fresh plan matches what you built, it says so and lists nothing.
