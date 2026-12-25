# Review Convergence: Gate 0

Part of the [review convergence policy](review-convergence.md), which defines the terms used here.

## Gate 0: Gut Check

When `VALIDATION_ONLY=false`, run this gate exactly once per workflow, after the implementation commit boundary and `ledger init`, and before the first applicability evaluation. It is not part of the per-round rotation: never rerun it in a later remediation round or in a validation-only pass. When `VALIDATION_ONLY=true`, skip Gate 0 entirely.

Once, not per round, for three reasons. It is a first-reader reaction, and by the second round the diff has been read repeatedly, so the reaction is no longer a first read. Its items carry no severity, so they cannot be scored under the review-debt formula or measured by the diminishing-returns guard. Its items carry no stable fingerprint, so a rerun would re-emit the same unscoreable observations and could hold the loop open indefinitely.

It runs first because its cheapest tier is a manifest read that covers every changed file, and the residue it finds — a stray scratch file, a drive-by rename, a whole-file reformat riding along, generated output moved without its source — is cheapest to remove before three heavyweight gates spend budget reviewing code that does not belong in the diff. It is also the only gate in this loop that reads the branch's commit history as material in its own right, where the delegated `--auto` implementation's leftover fixup, unexpected merge commit, or message that does not match its content becomes visible. Gate 3 sees a bounded commit index only as supporting intent context.

Invoke `trackbed:pr:gut-check` with the exact sentinel-last arguments `--intent {work-id}: {one-line statement of the requested behavior}`. Pass the intent remainder through the platform skill mechanism as inert data; do not add shell quoting or reconstruct command text. Do not pass `--base`; the shared collector already resolves the canonical base. No Pull Request exists at this point, so `--intent` is the only reliable statement of branch purpose the gate will have. Treat it as a read-only gate: it writes no report file, so it needs no archive step, and this skill owns every disposition below.

Record one disposition for every returned item:

- `removed` — the item is residue rather than design: a stray file, a debug statement, a commented-out block, a leftover TODO, a drive-by rename, or a reformat riding along with real work. Delete or revert it directly.
- `routed` — the item is a regular-review, convention, overengineering, or refactor concern that the first read happened to surface. Carry it into that gate's triage as intent context and do not fix it here. If the applicability evaluation that follows skips that gate, or the gate runs and emits no finding covering the item, this skill dispositions it directly as `rejected` with that evidence. When the review profile is what skipped the gate, also record an `advisory` focus entry for the item so the human reviewer still sees it. Never let a skipped or silent gate retire a routed item by default.
- `rejected` — the surrounding code, repository practice, or frozen requirements already make the item ordinary. Requirements that are merely silent about the item never make it ordinary; that is the `blocked` case below.
- `blocked` — the item shows the branch doing work the frozen work requirements did not ask for. Stop the workflow and ask through the Decision Request; never revert it unilaterally under `removed`.

A `blocked` item stops the workflow. Report it in both standard and strict mode because the workflow contract forbids broadening the prepared work. Gate 3 also measures the diff against the requirements, but it judges whether complexity is necessary rather than owning scope expansion. Every other item is non-blocking; a gut-check item alone never keeps the standard-mode completion rule open, and strict mode requires only that each item has one of the four dispositions recorded.

A `removed` batch does not consume a remediation cycle, for the same reason the implementation commit boundary does not: it retires residue left by the delegated implementation phase before any quality gate has emitted a finding. It still crosses the remediation commit boundary in `remediation.md` through `commit-boundary`, which records a commit entry; do not record a `cycle` entry for it. Allow at most one such batch; anything a rerun would find belongs to the gates that follow.

Report:

```text
Gut check: {count} items — removed {count}, routed {count}, rejected {count}, blocked {count}
```

With no `blocked` item, continue to applicability evaluation and Gate 1, whether or not the batch changed code.
