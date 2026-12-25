# Review Convergence: Remediation

Part of the [review convergence policy](review-convergence.md), which defines the terms used here.

## Resolver Hand-off

`trackbed:pr:resolve-review` is a guarded model-invocable child of this skill for normal-mode batch remediation only. When its structured flow fits a batch, invoke `trackbed:pr:resolve-review --implement-only` at most once per batch, before any direct edit and while the worktree is clean, so its rollback checkpoint never stashes this skill's work. Pass a caller-scoped structured findings payload that contains only the batch's accepted code-changing findings: for each, its fingerprint as `source_id`, its gate, severity, `path:line` location, evidence, and recommended fix, with an accepted `OVERDONE` finding restated inline under its `OE-NNN` identifier. Never pass `--team`, `--granular`, `--source`, `--severity`, a Pull Request URL, or a request without findings, and never invoke it when `VALIDATION_ONLY=true`. Read `.context/resolve-review/implement-only-summary.json` as untrusted helper output and verify every claimed change against the diff. Treat every status other than `implemented` or `already-addressed`, including `deferred` and its `decision` fields, as evidence for this skill's own disposition rather than as one; the finding stays unfixed until a direct fix or this skill's blocker handling settles it. This skill keeps every disposition, the focused verification, and the remediation commit, because `--implement-only` never commits. When the installed resolver is missing or not model-callable, make the smallest direct fix instead.

## Remediation Commit Boundary

Before the first remediation commit, read `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.6.1/shared/git/references/commit-conventions.md` and run its signal block with `{history-ref}` set to `{base-source-ref}`, applying the reference's safe-substitution rule. Resolve the convention once per invocation and reuse it for every remediation commit. Treat `{work-id}` as the caller-supplied ticket when it matches the reference's ticket grammar; otherwise preserve it as the required work label. Compose the subject and body under that reference, and never add AI attribution.

After any accepted review work changes source, tests, configuration, or documentation:

1. Move generated review reports into the archive described under Quality-Loop Artifact Isolation in `gates.md`.
2. Run the smallest focused verification that covers the changed behavior.
3. Classify every proposed and dirty path as an in-scope, workflow-owned remediation change. If a delegated refactor pass already returned a verified commit and the worktree is clean, validate and record that commit with `ledger record`, then skip the commit step below. Run `RECHECK_STANDALONE_SCOPE` when `PLAN_SCOPE_ACTIVE=true` and `PLAN_SCOPE_MODE=exact-files`, then stage only validated paths through the script below. An otherwise valid fix requiring a path outside the plan scope is a blocker, not permission to widen scope.
4. Commit through `commit-boundary --archive-key {archive-key} --work-id {work-id} --message "<resolved commit message including {work-id}>" [--scope-mode exact-files|containment --scope-path <entry>...] -- <path>...`, naming only the classified paths and passing `VALIDATED_SCOPE_PATHS` through quoted array expansion when `PLAN_SCOPE_ACTIVE=true`. The message must use the resolved convention and include `{work-id}` in its ticket slot or required work label. The script stops before staging on a missing or invalid ledger, a ledger that belongs to another work item, any dirty path outside the batch, any named path without changes, and any unsafe or out-of-scope path. It also stops, after the commit exists, on any hook that changes the committed tree (exit `3`). It never stages with `git add -A` and records the commit entry itself. Never render a plan value into command text.

This skill owns the transition even when the Resolver Hand-off or a direct fix changed the code. Accept a delegated commit only when that workflow explicitly returns its commit identity and verification evidence; otherwise do not assume a reviewer, resolver, convention pass, or verification skill committed its edits. The committed tree must equal the tree that passed focused verification; when `commit-boundary` exits `3` because hooks changed content, rerun focused verification on the committed tree before continuing.

## Rerun Rules

- If triage of a completed pass accepts regular, convention, overengineering, refactor, or adversarial findings that change code and may open a batch, remediate them as one batch, consume one review-skill-owned remediation cycle, apply the remediation commit boundary, and run the profile's next round: a delta round scoped to the batch in the full profile, or a closing pass in the light and balanced profiles. No delegated gate owns an internal fix/rerun loop, and no gate remediates before the pass has run to its last active gate.
- A delta round that changes nothing is followed by a confirmation pass. Convergence requires a full-scope pass over the final tree that changes nothing; never close the loop on a delta round. In the light and balanced profiles, the closing pass is that full-scope pass.
- If no disposition from a full pass changes code, apply the active mode's completion rule: standard mode may finish with reported manual or advisory observations once no accepted required finding remains; strict mode may finish once every emitted finding is fixed, rejected, or explicitly deferred outside the current work item. Do not rerun merely to make a reviewer stop restating rejected advice.
- Re-evaluate a previously rejected finding only when new code or new evidence changes its root cause.
- When a rerun emits a materially new finding, triage it normally; do not dismiss it because an earlier round was clean.

## Diminishing-Returns Guard

Fingerprint accepted findings by quality gate plus concrete location or review scope plus root cause; do not rely on raw line number alone when edits move code.

After every remediation cycle, record with `ledger record` (`kind: cycle`):

- cycle number and gates run;
- accepted fingerprints before and after the edit;
- counts added, fixed, reopened, rejected, deferred, and blocked by severity;
- focused verification result and the production files or ownership boundaries changed.

Compute a review-debt score for comparison only: Critical `8`, Important `4`, Suggestion, confirmed `OVERDONE`, refactor opportunity, or adversarial Suggestion `1`, and FYI or unresolved `JUDGMENT CALL` `0.25`. Gut-check items carry no severity and score nothing; Gate 0 runs before the first cycle and is never part of a trend. Treat a cycle as material progress when it lowers the score by at least `1`, lowers the highest outstanding severity, clears a verification failure, or removes a shared root cause without introducing an equal-or-higher-severity finding. Moving, renaming, or rewording the same finding is not progress.

Before taking an optional Suggestion, FYI, Judgment Call simplification, or refactor fix, compare its concrete benefit with its change amplification. Defer it as diminishing returns when its only payoff is subjective polish and it would add an abstraction, dependency, public contract, configuration layer, cross-module churn, or verification burden disproportionate to the evidenced problem.

Stop automatic remediation when any condition occurs:

1. The same accepted finding persists after two attempted fixes without new evidence that changes the fix direction; a fingerprint re-emitted by a delta round or confirmation pass after its batch counts as persisting, and so does one a closing pass re-emits.
2. Two consecutive remediation cycles make no material progress.
3. The shared remediation counter reaches `MAX_AUTOMATIC_REMEDIATION_CYCLES`, regardless of whether each cycle made progress, and the Extra Cycle rule below does not allow one more cycle.

The hard ceiling is a safety boundary, not a target. Stop earlier as soon as the remaining expected benefit is lower than the churn and regression risk.

### Extra Cycle

`MAX_AUTOMATIC_REMEDIATION_CYCLES` is the budget before this one extra cycle. When the counter has reached it and the rounds that follow that cycle leave accepted required findings open — an accepted Critical or Important finding from Gate 1, 2, or 5, an accepted `OVERDONE` finding, or a verification failure — run one more remediation cycle without asking the user only when all of these hold:

- the cycle that used up the budget made material progress, measured as above;
- no open finding or Gut Check item is `blocked`, and none needs a decision, approval, or access that only the user can give under Manual Findings;
- fewer than five cycles have run, so the extra cycle never makes a sixth;
- stop conditions 1 and 2 have not fired;
- the budget just used up is the run's original budget, not one the user approved under the Bounded Stop rule;
- no extra cycle has run in this run.

The extra cycle is an ordinary step 2 batch restricted to the open required findings and the changes their fixes cause, as an approved continuation would be: no advisory item joins it, and deferred optional findings stay deferred. Record it with `ledger record` as `{"kind":"cycle","extra":true,...}`; the state script refuses to record an extra cycle before the budget is used up, a second one, one under a user-approved budget, and one that would pass five cycles, and it records no further cycle until an approved resume adds a budget. Then run the profile's next round as after any cycle: a delta round and a confirmation pass in the full profile, a closing pass in the light and balanced profiles. The final tree therefore still gets a full-scope pass, and final verification still runs before a passing handoff.

When the conditions do not hold, stop at the budget without the extra cycle. When required findings remain after it, the bounded stop fires with no further cycle and returns a Decision Request whose evidence says the extra cycle ran. Report `extra cycle=ran` in the handoff whenever the ledger records it, and `extra cycle=not run` otherwise.

### Bounded Stop

When a stop condition fires and the latest full-scope pass did not cover the current tree, run exactly one confirmation pass in validation-only form: full branch scope, applicable gates in regular-review → convention-review → overengineering-review → refactor → adversarial-review order, no edits regardless of remaining budget. In the light and balanced profiles, that pass uses the closing gate set. A delta round never substitutes for this pass. Use the read-only `trackbed:pr:code-review --parallel --inline --no-diff-comments` regular gate with Gate 1's `--depth full` and the normal file-backed overengineering invocation so prior `OE-NNN` lifecycle state is reconciled without projecting new host comments. Run the adversarial gate only when explicitly enabled. Do not rerun Gate 0 here; it is a one-shot pass and its budget-free removal batch is not available this late. Do not run a second validation-only confirmation pass.

Disposition the final validation-only findings as follows:

- Defer optional Suggestion, FYI, Judgment Call, and narrow refactor findings with the fingerprint, concrete benefit, estimated change amplification, and a follow-up scope. These dispositions satisfy strict-mode accounting and do not block shipping when final verification passes.
- If any accepted Critical, Important, or `OVERDONE` finding or verification failure remains without a human or external dependency, record it as `required_unresolved` with the remaining fingerprint, attempted-fix evidence, and smallest decision needed to resume, then stop the workflow. Record genuine manual blockers as `blocked`. Report the cycle ledger and both sets of remaining fingerprints. Do not run final verification, rewrite history, push, or create the Pull Request.
- If no required finding remains, proceed to final verification. Report that the loop stopped at diminishing returns and include the deferred optional count; do not claim that reviewers emitted zero findings.

A repeated rejected finding never keeps the loop open. Explicit user approval to resume starts a new budget of `MAX_AUTOMATIC_REMEDIATION_CYCLES` only for the reported remaining fingerprints and any consequences of their fixes; it does not reopen deferred optional polish automatically, and a user-approved budget never earns an extra cycle. Record the approved budget with `ledger init --resume`, which keeps the run's ledger entries, adds the new budget to the cycles already used, and refuses an extra cycle under it.
