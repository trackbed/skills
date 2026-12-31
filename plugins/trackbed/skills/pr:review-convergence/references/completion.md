# Review Convergence: Completion

Part of the [review convergence policy](review-convergence.md), which defines the terms used here.

## Standard Mode

Finish a standard quality loop only when:

1. Every applicable gate ran in the required order.
2. No accepted actionable Critical or Important regular-review finding remains.
3. No accepted actionable Critical or Important convention finding remains.
4. No accepted `OVERDONE` finding remains; when active, the overengineering report is current and its Judgment Calls are reported as advisory.
5. When active, the refactor report is current and its opportunities are reported as advisory.
6. When active, the adversarial review matches the current tree and has no accepted actionable Critical or Important finding.
7. Every skipped gate has a current evidence-based reason.
8. No required quality-gate coverage is degraded.
9. No batch opened only for advisory items, and every accepted advisory item left unfixed is recorded as `deferred_optional`.

Do not label standard mode as “zero findings”; label it “zero accepted unresolved Critical/Important or OVERDONE findings, with judgment-call, refactor, and advisory observations reported.”

## Validation-Only Completion

Validation-only mode completes only when every applicable gate ran once in order, including the requested adversarial gate, every skipped gate has current evidence, no accepted Critical, Important, or `OVERDONE` finding or genuine blocker remains, required coverage is not degraded, every optional finding has a reported evidence-based disposition, generated reports are isolated, and the worktree plus `HEAD` tree remain unchanged. Return `stop=validation-only` with the `Validation scope` line and do not run the normal rerun, diminishing-returns, or final-verification transition.

## Completion Check

Before returning, confirm:

- In normal mode, Gate 0 ran exactly once before the first applicability evaluation and every returned item is recorded as `removed`, `routed`, `rejected`, or `blocked`; in validation-only mode, Gate 0 did not run.
- The review profile was evaluated before every round's applicability evaluation, never lowered within the run, and named as the evidence for every gate it skipped.
- In normal mode, no gut-check item reported work outside the frozen requirements, and every `routed` item either entered its owning gate's triage or was dispositioned directly when that gate was skipped or silent.
- The selected mode's final-pass rule is met: standard mode has no accepted unresolved Critical, Important, or `OVERDONE` finding and preserves remaining manual, Judgment Call, or advisory observations for reporting; strict mode has a disposition for every emitted finding.
- No accepted required finding remains unresolved; any optional finding excluded at diminishing returns is explicitly deferred with evidence.
- No code changed after the latest focused verification.
- Every remediation batch that changed code crossed the remediation commit boundary, and the worktree contains no uncommitted workflow-owned source changes.
- When `PLAN_SCOPE_ACTIVE=true`, every proposed, dirty, staged, and committed remediation path satisfied `PLAN_SCOPE_MODE`; exact-file eligibility was rechecked before each staging boundary when applicable; and the final committed path set from `{scope-base-commit}` was revalidated before success.
- Every generated review report is isolated under `.context/{archive-key}/reviews/`, not present in the unified review scope.
- A final `validate-archive` run still returns `REVIEW_ARCHIVE_CANONICAL`, so the archive components are real non-symlink directories below the repository root and Git still ignores the path.
- `ledger summary` agrees with run state: its cycle count equals the cycles reported, its `extra_cycle` value matches the handoff's `extra cycle` field, every remediation commit appears in its commit list, and its `Review cost:` line is the one the handoff returns.
- An extra cycle ran only under the Extra Cycle rule, at most once, and never past five cycles in total.
- The final tree received a full-scope pass in which every gate its round made applicable ran in regular-review → convention-review → overengineering-review → refactor → adversarial-review order, omitting only gates recorded as skipped; a delta round never closed the loop.
- Every fingerprint fixed by a batch was confirmed absent by the final full pass (the final closing pass in the light and balanced profiles); none remains pending confirmation.
- Every skipped gate has a current evidence-based reason.
- When active, the final refactor report matches code that subsequently passed regular, convention, and overengineering review after its last accepted refactor.
- When active, the final adversarial review matches the final verified tree and attests a provider different from the active host.
- Any degraded refactor, overengineering, convention, or broad-review coverage is resolved or reported as a blocker.
- Every Gut Check item, qualifying finding, and focus item is present exactly once with its final disposition in the three handoff ledgers, and all three ledgers validate against the Step 6 JSON schema.
- The unremediated issue overview was produced from final run state at every terminal handoff after review activity began, includes interrupted-pass evidence from `REVIEW_ACTIVITY_STATUS`, excludes fixed work, and agrees with the final Gut Check counts, finding counts, and handoff ledgers.
- `DIFF_COMMENTS_POSTED_TOTAL` is a nonnegative integer equal to the sum of newly posted counts returned by normal-mode Gate 1 invocations; validation-only invocations contributed zero.

Return the stop reason (`converged`, `diminishing returns`, or `validation-only`), remediation cycles used, whether the extra cycle ran, review-debt score trend, counts of fixed, rejected, deferred optional, and blocked findings, and the unremediated issue overview. A nonzero required or blocked count prevents clean completion until the caller supplies the missing input.

## Unremediated Issue Overview

Build one concise human-readable overview at every terminal handoff after review activity begins. Project the latest validated run state after the last completed or failed activity: an early Gate 0 blocker, an initial no-change pass, a post-remediation pass, the single validation-only pass, or an interrupted quality pass caused by delegated failure, degraded coverage, or a manual blocker. Use `REVIEW_ACTIVITY_STATUS`, `GUT_CHECK_DISPOSITIONS`, the cycle ledger when present in normal mode, `REVIEWER_HANDOFF_FINDINGS`, and `REVIEWER_HANDOFF_FOCUS` as the only sources; never reconstruct the overview from superseded reports in `{review-archive}`. Before grouping, when failed or incomplete `REVIEW_ACTIVITY_STATUS` evidence or a cycle-ledger verification failure is not already represented by a Gut Check, finding, or focus entry, record one `required_unresolved` finding entry for that gate with a stable fingerprint, the failure summary and rationale, `attempted_fix_evidence`, and `next_decision_or_dependency`. For an interrupted pass, name the failed or incomplete gate and preserve its recovery evidence instead of implying that the ordered pass completed.

Group the final-state items as follows:

- **Required unresolved** — every finding whose final disposition is `required_unresolved` or `blocked`, and every Gut Check item whose final disposition is `blocked`. Include its gate, summary, why it remains unresolved, attempted-fix evidence, and the smallest decision or dependency needed next.
- **Deferred optional** — every finding whose final disposition is `deferred_optional`. Include its gate, summary, concrete benefit, and the evidence-based reason remediation stopped short of fixing it.
- **Rejected reviewer findings** — every retained finding and Gut Check item whose final disposition is `rejected`. Include its gate, summary, and why the workflow determined that changing the code would be incorrect, out of scope, unsupported, or disproportionate. Label these as rejected reviewer findings, not unresolved defects.
- **Review focus** — every remaining focus-ledger entry and every `routed` Gut Check item that could not reach its owning quality gate before an early terminal blocker. Render an unlinked routed item with kind `unreviewed_routed`, its summary and rationale, and the gate or blocker that prevented triage so manual, advisory, Judgment Call, risk, and unfinished first-read notes remain visible.

Exclude findings whose final disposition is `fixed`, resolved focus entries, Gut Check items recorded as `removed`, and `routed` Gut Check items linked to an owning finding fingerprint. Deduplicate finding and focus entries by final fingerprint; when both ledgers contain the same fingerprint, keep only the finding under its stronger group and omit the focus duplicate. List each retained item exactly once under its strongest applicable group: required unresolved, deferred optional, rejected reviewer findings, then review focus. When every group is empty, return exactly `Unremediated issues: none`. Otherwise return the four group labels with `none` for any empty group. This overview is an inline projection of run state, not a new durable artifact, and must agree with `REVIEW_ACTIVITY_STATUS`, the final Gut Check counts, finding counts, and all three arrays in reviewer handoff JSON.

## Decision Request

Every question this policy asks the user about an open finding or Gut Check item reaches them through the handoff's `Decision request` field: the run returns `Review convergence: blocked` with the request instead of asking separately. Follow the shared decision-request format that SKILL.md Step 6 names.

Build the request when normal mode returns `blocked` with at least one open item: a finding whose final disposition is `required_unresolved` or `blocked`, or a Gut Check item whose final disposition is `blocked`, that the user has not already declined in an earlier request. Otherwise return `Decision request: none`. Validation-only mode always returns `none`, because it never edits or starts a budget and the shipping caller's Pull Request handoff owns that stop.

Build it from the same final run state as the overview: the handoff ledgers and the cycle ledger. Each open item's `next_decision_or_dependency` and `attempted_fix_evidence` are its raw material.

- **Grouping:** Put open items that one answer settles into one decision, such as required unresolved findings that all resume under one new fix budget. Give an item its own decision when it needs its own product, scope, public-contract, security, or external-access choice. Each open item appears in exactly one decision, never in two and never left out. Number several decisions as the shared format's Several Decisions section shows.
- **Work item:** `{work-id}`, or `{work-branch}` in a direct run without a tracker issue.
- **Evidence:** one or two sentences for each open item the decision covers: its gate, what is wrong and where, and what the attempted fix showed, including what the extra cycle changed when it ran.
- **Options:** the recommended option gives its reason, and each option says what it costs in fix cycles. When the run ended at a bounded stop or with no cycles left, resuming starts a new budget of up to `MAX_AUTOMATIC_REMEDIATION_CYCLES` cycles for the covered items, under the Bounded Stop rule; otherwise resuming continues the current loop on the cycles left, which the option states. Resumed decisions in one request share that budget, and an option that changes no code, such as stopping here, costs `0` cycles. Offer genuinely distinct alternatives only.
- **No `State:` line:** the caller adds the one it owns, and a direct run adds its own under SKILL.md Step 6. Leave out fixed findings and the overview groups; the other Step 6 handoff fields already carry them.

The user's answer to a decision applies to every item that decision covers and to nothing else. Resume those items under the Manual Findings and Bounded Stop rules, then return a new handoff. An answer that resumes nothing, such as stopping here, ends the run: the blocked handoff already returned stands, and no new request follows. When the user resumes some decisions and declines others, record each declined answer in its items' `next_decision_or_dependency`; those items keep their disposition and never return in a later request.
