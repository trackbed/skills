# Linear Shipping Hooks

This reference binds every hook in `{pr-shipping-contract}` for the Linear issue workflow. Read it first, then follow `{pr-shipping-contract}` completely with these bindings.

Ship only after every applicable gate completed in regular-review/convention-review/overengineering-review/refactor order, the selected review mode's completion rule passed, and final verification passed. Standard mode permits reported Judgment Call, advisory, and refactor observations but requires zero accepted unresolved Critical, Important, or `OVERDONE` findings and no genuine manual blocker. Strict mode requires every emitted finding to have a disposition and likewise permits only explicitly deferred optional findings to remain.

## Additional Authorization

Every shared grant applies to the current Linear issue branch only. `--ship` additionally authorizes retiring current-project disposable workflow artifacts using the safe automatic cleanup path, bounded the same way.

`--rebase` additionally authorizes one rebase of the Pull Request this invocation opened onto its base, and its force-push, when `trackbed:pr:fix-ci` finds the branch behind. The rebase runs through `trackbed:pr:rebase --force-push`, which keeps its conflict, red-flag, verification, and lease gates. It never authorizes a second rebase, a rebase of another branch, or a push that bypasses a lease mismatch. Without `--rebase`, the shared contract's ban on force-pushing the open Pull Request stands.

## Hook Bindings

When CI changes the tree, run the validation-only convergence pass with the same review model, reasoning effort, and direct or delegated invocation form as Step 3. Apply the settings at launch independently of `{validation-extra-args}`, including when that binding is `none`.

- `{work-id}`: `{issue-id}`.
- `{archive-key}`: `linear-issue-to-pr`.
- `{work-requirements}`: `{issue-requirements}`, the frozen sentinel-last block passed to the pre-publication convergence call.
- `{work-branch}`: `{issue-branch}`, the Linear issue branch validated in this skill's Step 2 and selected during implementation.
- `{pre-publication-hook}`: retire workflow artifacts.

  When the overengineering gate is active, it writes or refreshes `OVERENGINEERING_REVIEW_OVERVIEW.md`, and the PR-refactor gate writes or refreshes `REFACTOR_OPPORTUNITIES_OVERVIEW.md`; a delegated resolver may also create a convention or broad-review overview. `trackbed:pr:review-convergence` moves these reports under `.context/linear-issue-to-pr/reviews/` before later scope collection. Invoke `trackbed:workflow:cleanup-artifacts --auto` before Pull Request creation so every registered archived or root-level disposable report is retired.

  `--ship` authorizes the cleanup skill's auto-selected current-project disposable set. Preserve permanent specifications and shared diagrams exactly as that skill requires. Never fall back to permanent deletion when safe automatic cleanup refuses to run.

  If cleanup reports a missing `trash` dependency, dirty tracked artifact, unexpected directory contents, or failed deletion, stop before history rewriting or push.

- `{scope-proof}`: classify dirty paths by ownership.
  - If dirty files are clearly workflow-produced implementation or remediation changes, return to the quality policy's remediation commit boundary, verify and commit only those classified paths, then rerun review and final verification.
  - If any dirty path may predate this workflow or fall outside the Linear issue, stop and ask whether it belongs in the Pull Request.

  The Linear workflow has no committed-path scope beyond the issue branch itself, so the committed-path proof and its final recheck reduce to confirming the current branch is still the Linear issue branch.

- `{create-invocation}`: `trackbed:pr:create --linear-issue {issue-id} --require-generated-description --no-artifacts`. The explicit issue identifier is authoritative; do not re-extract it from the branch name. When `ADVERSARIAL_REVIEW=true`, append `--independent-review-line <line>` with the checked, immutable pre-publication `{independent-review-line}` from `cross-provider-review.md`, as one inert quoted argument. This carries the record into the generated PR body before publication.
- `{post-create-hook}`: none.
- `{fix-ci-invocation}`: `trackbed:pr:fix-ci --no-consolidate`. When Step 1 recorded `{rebase-flag}`, append it: `trackbed:pr:fix-ci --no-consolidate --rebase` or `trackbed:pr:fix-ci --no-consolidate --no-rebase`. The later-session recovery invocation is always `trackbed:pr:fix-ci --no-consolidate` without `{rebase-flag}`, because the grant expires with this invocation. Keep its `Base drift:` line for the final report. A rebase changes the tree, so the shared contract's validation-only pass and final-tree verification run afterwards.
- `{fix-ci-guard}`: pass the owner review requirement as context to fix-ci on every invocation. With no owner decision or when only merging waits, bind to `none`. A changed revision still needs fresh acceptance before merging when the owner controls that action.
  - For any other owner decision, pass the Owner review line, accepted tree and recorded acceptance source. Require the current Pull Request head and local checkout to match the accepted tree. Missing or conflicting evidence blocks remediation.
  - Allow inspection of CI and review feedback. Before every fix commit or push, enforce that same tree. If a change is needed, stop before editing, staging, committing or pushing and return the blocker. Stop before delegating a rebase too, even with `--rebase`, because it can push a different tree immediately.
  - Hand the fix off for local preparation. Verify and review the revised change, then obtain fresh recorded acceptance from the named owner for that exact tree before publishing it. Recheck the tree immediately before push. Never reuse acceptance from an earlier revision.
- `{validation-extra-args}`: resolve immediately before shared Step 8's validation-only invocation, after fix-ci has finished. When `ADVERSARIAL_REVIEW=false`, bind to `none`. Otherwise compute the final change patch ID using the shared Independent Review Record reference named in SKILL.md. If a checked completed different-provider result from this invocation has an identical patch ID, bind to `none` and record `same change patch` with both IDs and the retained earlier attestation. Otherwise bind to `--adversarial-review`, including when the initial review was skipped for the light profile. Missing or failed patch computation is a blocker; never silently disable the review. After the pass returns, when the flag was forwarded, apply `cross-provider-review.md`'s Handoff Checks to its `Adversarial review:` line for `{final-tree}` and retain that checked result for the final report. With same-patch reuse, retain the earlier result and the successful comparison instead; do not interpret the pass's `not requested` line as a new review.
- `{blocked-handoff}`: stop with the Pull Request URL, or the pushed branch when no Pull Request exists, and the delegated skill's exact blocker, then end this top-level invocation. Use the guarded recovery below for the existing Pull Request. In a later session, do not rerun `trackbed:linear:issue-to-pr` or claim a cross-session Step 7 resume.

## Guarded Recovery

Include the issue ID and `{fix-ci-guard}` in every recovery handoff. For a non-merge decision, include the Owner review line, accepted tree and acceptance source alongside `trackbed:pr:fix-ci --no-consolidate`. Never suggest the bare command for that case. Before invoking it in a later session, recheck the live issue, comments and acceptance against the current head. If the requirement or its evidence cannot be established, stop. Carry the same guard into every retry without the previous rebase grant.

## Linear Failure Notes

- **Cleanup failure** — no history rewrite or push has started; fix the cleanup blocker and resume at the shared contract's Step 2.
- **CI or review-feedback loop stops** — preserve the Pull Request and the delegated skill's exact blocker under `{blocked-handoff}`; use Guarded Recovery in the later session.
