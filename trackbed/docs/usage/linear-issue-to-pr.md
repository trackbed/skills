# linear:issue-to-pr

Take one Linear issue through implementation, review, and verification. For guided implementation alone, use `trackbed:linear:issue-implement`.

**What this changes:** Can start the issue in Linear, create its branch, rename a Conductor workspace, and commit changes. `--ship` also clears disposable project reports and plans, rewrites local commits, pushes, opens a Pull Request, and pushes CI fixes. It does not merge.

## Before you run it

- The Linear MCP server is connected and `gh` is authenticated.
- The working tree is clean, unless you resume with `--continue`.
- Before changing Linear, the workflow checks the installed implementation and review skills. Missing or disabled shipping skills block only `--ship`; the adversarial reviewer is required only with `--adversarial-review`.
- Finish or abort any unfinished Git operation before starting or resuming.
- The issue has no Pull Request and no remote branch yet.
- For a fresh run, the issue branch doesn't already exist locally. For `--ship`, have `trash` installed for recoverable cleanup. [Walk through the two routes](../tutorial-ship.md).

## Arguments

| Argument     | Meaning                                            |
| ------------ | -------------------------------------------------- |
| `<ISSUE-ID>` | The Linear issue to implement, such as `DISC-202`. |

## Options

| Option | Effect |
| --- | --- |
| `--ship` | Delete the project's disposable reports and plans, such as `REVIEW_OVERVIEW.md` and `PR_PLAN_*.md`, rewrite the branch into narrative commits, push it, open the Pull Request, and fix CI and review feedback until both are clear. Without it, the run stops after verification. |
| `--continue` | Resume an interrupted run on the issue's own unpublished branch. The issue must already be started. |
| `--implementation-model <model>` | Choose the model that implements the issue. Defaults to the current session's model. |
| `--implementation-effort <level>` | Set the reasoning effort for implementation, such as `low` or `medium`. Works with the session model or the selected implementation model. |
| `--review-model <model>` | Choose the model that runs review convergence, applies review-convergence fixes, and validates any changed tree after CI. Defaults independently to the current session's model. CI and Pull Request feedback fixes under `--ship` keep the session's model and effort. |
| `--review-effort <level>` | Set the reasoning effort for the whole review phase, including remediation and post-CI validation. |
| `--strict` | Require an evidence-based decision on every review finding, and use the full review profile. |
| `--cycles <1-5>` | How many fix-and-review rounds the review may take before it asks you. The default is 2. When the last round made progress and nothing needs you, review runs one extra round without asking, never more than five in total. |
| `--depth <balanced\|full>` | Raise the review profile above the one the branch's risk calls for. It never lowers it. |
| `--adversarial-review` | Also get a review from the other model provider on medium- and high-risk work. You decide any of its findings the run wants to reject. |
| `--rebase` | With `--ship`, rebase the opened Pull Request onto its base once if the base moved, and force-push it, instead of asking. |
| `--no-rebase` | With `--ship`, keep the pushed branch as it is if the base moved, and do not ask. You cannot combine it with `--rebase`. |
| `--launch-confirmed` | Skip the start confirmation for an issue that is not started yet, because you already gave it. `trackbed:linear:next` sets this when it launches a run. |

Use any of the four model and effort flags independently. Model flags accept `inherit`, a model ID, or a host alias. On Claude Code, name a different model by its alias, such as `sonnet` or `opus`: an exact model ID works only when it is the session's model, and the workflow stops before starting the issue otherwise. Effort flags accept the lowercase levels your host supports for the selected model. Omitting effort keeps the session level where possible, otherwise the host uses its default. Running review in a separate agent requires a host that lets it launch its own reviewers. The workflow checks both phases before starting the issue. Supply the flags again for a new `--continue` invocation.

## Examples

```text
# Implement, review, and verify, then stop before publishing
/trackbed:linear:issue-to-pr DISC-202

# Do all of that, open the Pull Request, and get CI green
/trackbed:linear:issue-to-pr DISC-202 --ship

# Pick up where an interrupted run stopped
/trackbed:linear:issue-to-pr DISC-202 --continue --ship

# On Claude Code, implement with Sonnet at medium effort and review with Opus at high effort
/trackbed:linear:issue-to-pr DISC-202 --implementation-model sonnet --implementation-effort medium --review-model opus --review-effort high

# Keep the session model and give review a higher reasoning level than implementation
/trackbed:linear:issue-to-pr DISC-202 --implementation-effort low --review-effort high

# Give review more rounds and the full profile on a risky change
/trackbed:linear:issue-to-pr DISC-202 --strict --cycles 4 --ship
```

## What you get

- The issue moved to your team's started status in Linear, and a branch with the implementation committed.
- A [final report](../shipping.md#final-reports) that starts with the outcome and what needs your attention: open questions, choices the run made on its own, and limitations. What was built and what review found and fixed come after, and the status block comes last.
- With `--ship`, an open Pull Request whose checks pass. Before publishing, `trackbed:workflow:cleanup-artifacts` removes the project's disposable reports and plans, including ones from other work, and keeps specifications and shared diagrams; the branch's commits are rewritten into a narrative history, with a backup.

If the issue requires owner acceptance, the run reviews the change first and then asks for the decision once. If the decision only holds the merge, `--ship` still opens the Pull Request and the report says the merge waits for the owner. Otherwise the decision must cover the reviewed change before publication. Neither `--launch-confirmed` nor `--ship` supplies that acceptance.

When acceptance is required before publication, CI can inspect the accepted revision. A fix or rebase that would change it needs fresh review and owner acceptance before another push. Keep the owner decision and evidence with the recovery instructions.

After confirmation, the run checks prerequisites again. If a prerequisite is unmet or cannot be verified, the run stops before it renames the workspace, moves the issue or creates a branch.

When the run cannot decide something safely, it stops and asks you one question with its recommendation. The [shipping guide](../shipping.md#linear-issue-to-pull-request) covers each step in full.
