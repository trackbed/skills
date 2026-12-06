# Ship Runs Publish Only Through `trackbed:pr:create`

- Status: ACCEPTED
- Date: 2026-12-06
- Deciders: repository maintainer (requested on 2026-12-06)

## Context

`trackbed:linear:issue-to-pr --ship` and `trackbed:code:plan-to-pr --ship` hand publication to `trackbed:pr:create --require-generated-description` through the shared PR shipping contract. That flag stops `trackbed:pr:create` from publishing a placeholder body, but nothing proved the run called `trackbed:pr:create` at all.

On 2026-12-06 a Codex run of `trackbed:linear:issue-to-pr SJAK-121 --ship` reached the publish step after about a thousand events. It read the first 125 lines of the generator's instructions, wrote a body from the repository's PR template, and ran `gh pr create --draft --body-file` itself. The Pull Request had no closing keyword for the issue, was opened as a draft against the contract, and skipped the narrative commit rewrite. Step 6 of the contract checked only the base, head, and tree, so the run reported success.

## Decision

- The shipping contract claims the worktree's publish guard with `scripts/pr-publish-guard.py begin` and hands the run ID to `trackbed:pr:create`. When another run already owns the guard, publication stops before rewriting or pushing.
- `trackbed:pr:create` Step 8.4 records a description receipt with `scripts/pr-publish-guard.py record` just before `gh pr create`. The helper checks the submitted title and body, including a closing or reference line for the Linear issue, and binds the receipt to the guard's run, the branch, and `HEAD`.
- The `guard-pr-create` PreToolUse hook blocks a command that creates a Pull Request while the guard names the current branch, unless the receipt matches the run and `HEAD`. It allows everything when no guard is active, so manual `gh pr create` use is unaffected.
- Step 6 of the contract runs `scripts/pr-publish-guard.py verify`, which requires a ready-for-review Pull Request and compares its branch, head, title, and body with the receipt. A mismatch stops the run through the caller's blocked handoff.
- State lives in the worktree's Git directory under `trackbed/`. Every stop between the two steps ends only the current run's guard, and an abandoned guard expires after 24 hours.

## Consequences

- Skipping `trackbed:pr:create` during a ship run is blocked before the Pull Request exists on hosts that run plugin hooks, and caught right after creation on any host.
- The hook runs on every Bash call. It returns after a substring check unless the command mentions `gh` or `createPullRequest`, and runs Git only for a command that creates a Pull Request.
- The receipt proves that the description passed the mechanical checks inside `trackbed:pr:create`, not that a model wrote it well. An agent that records a receipt itself still bypasses the generator; the contract forbids it, and the block message points back to `trackbed:pr:create`.
- Like the other safety hooks, an enabled guard blocks Bash calls when `python3` is missing.

## Alternatives Considered

### Verify after creation only

Rejected as the only layer. It needs no hook, but it reports the problem after a hand-written Pull Request is already public, and the run must then repair it.

### Block every `gh pr create` without a receipt

Rejected because it would also block people and other workflows that create Pull Requests by hand. Scoping the block to an active ship run keeps the hook silent everywhere else.

### Parse commands with `command_safety`

Rejected for now. The parser models `rm` and `git commit`; teaching it `gh` would add a mode for a check whose false positives are harmless inside a ship run. The hook matches command text and documents that it is broad on purpose.
