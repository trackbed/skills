# pr:triage-risk

Decide how much review a branch needs. Get a risk tier, recommended commands, and decisions for a person. A low tier is not approval.

**What this changes:** Read-only. Does not run the recommended reviews, approve, comment, label, or write files.

## Before you run it

- The work is committed. Uncommitted changes are counted in the reply but not triaged.
- The risk helper reads `.github/pr-risk.json` from the locally available default branch of `origin`. It checks `origin/HEAD` first, then `origin/main` and `origin/master` if the symbolic ref is absent. Triage stops if the helper cannot resolve a policy revision.

## Options

| Option | Effect |
| --- | --- |
| `--base <branch>` | Compare against `<branch>` instead of the detected base branch. |

## Examples

```text
# Triage the committed work on the current branch
/trackbed:pr:triage-risk

# Triage against the develop branch
/trackbed:pr:triage-risk --base develop

# Triage one layer of a manually chained branch against its parent branch
/trackbed:pr:triage-risk --base feature/auth-layer
```

## What you get

- A reply in the conversation that starts with `PR risk: LOW`, `MEDIUM`, or `HIGH` and the main reason. No file is written and nothing is posted.
- The scope that was triaged, each signal with its evidence and whether reading the diff confirmed or discounted it, and any risk that only the diff showed.
- "Review lanes": the review commands to run, in order, with the reason for each.
- "Needs a human": the decisions a person must make, each tied to the file or line it concerns.

A low tier calls for a quick read by one reviewer, a medium tier for a full code review before approval, and a high tier for a full code review plus a person's answer to every "Needs a human" item. `trackbed:pr:review-convergence` uses the same signals to choose its [review profile](../review.md#review-profiles).
