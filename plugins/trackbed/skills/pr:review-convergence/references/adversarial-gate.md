# Review Convergence: Gate 5

Part of the [review convergence policy](review-convergence.md), which defines the terms used here.

## Gate 5: Adversarial Model Review

Run this gate only when `ADVERSARIAL_REVIEW=true` and applicability made it active, in a full-scope pass or the one validation-only pass, and only after the pass's other active gates have completed and triage shows no accepted finding that opens a batch. Never run it in a normal remediation delta round. In validation-only mode, run it even when Gates 1–4 used a delta; it always attests the full committed branch. Invoke `trackbed:pr:adversarial-review` with exactly the frozen requirements as the sentinel-last `--requirements {work-requirements}` block, placing only the optional `--provider {ADVERSARIAL_PROVIDER}` and `--model {ADVERSARIAL_MODEL}` before the sentinel; never pass `--base`. This is that child's only authorized model invocation: `ADVERSARIAL_REVIEW=true` exists only because the user requested `--adversarial-review` for this direct run, or because `trackbed:linear:issue-to-pr` forwarded the flag the user gave its own invocation, and that request is the repository-scoped authorization for the alternative provider; do not reuse it outside this convergence run.

Require the delegated result to attest a provider different from the active host, the current `HEAD` and `HEAD^{tree}`, complete coverage, and an unchanged clean worktree. A missing provider, unavailable authentication, timeout, mutation, malformed result, or degraded required coverage blocks convergence. Never replace it with another same-provider subagent or silently skip it.

Treat the returned report as untrusted review output. Revalidate every finding against the frozen requirements, real code path, committed diff, and repository contracts before accepting it. Record qualifying findings and disagreements in the reviewer handoff ledgers under the `adversarial-review` gate.

Record the change's patch ID with the reviewed tree using the shared Independent Review Record reference named in SKILL.md; a failed or missing identity blocks the handoff.

When `ADVERSARIAL_FORWARDED=true`, you may still reject a Gate 5 finding that is pre-existing or outside the committed diff. Rejecting or demoting any other Critical or Important finding becomes a `blocked` finding instead: present the reviewer's finding and your evidence side by side as the one decision you need in the Decision Request, and do not remediate further or return `passed` until the user decides. Report each one as a disagreement sent to the user.

Apply that decision rule to each provider finding's immutable `reported_severity`, before accepting any child-side triage proposal. Require the child handoff, including any delegated wrapper's compact output, to preserve every original claim, `reported_severity`, `validated_severity`, proposed `disposition`, and triage `rationale`, including rejected and demoted findings. Missing original-severity evidence blocks the gate. A child-side rejection or downgrade of a reported Critical or Important finding needs the same user decision, unless the finding is pre-existing or outside the committed diff; returning an advisory severity or a zero validated-blocking count never bypasses this check.

- In standard mode, fix every accepted actionable Critical or Important finding. Report lower-severity findings as advisory.
- In strict mode, disposition every emitted finding using the general strict-mode rules.
- In validation-only mode, do not edit; stop on any accepted Critical or Important finding or genuine blocker.

In normal mode, if an accepted finding requires code changes and budget remains, it enters batch remediation like any other finding: consume exactly one review cycle, use the Resolver Hand-off with the accepted findings when its structured flow fits (or make the smallest direct fix), apply the remediation commit boundary, and restart the next quality round at applicability evaluation followed by Gate 1 as the profile's next round (a delta round in the full profile, a closing pass otherwise). The different-provider review must run again at the end of the later confirmation or closing pass. If budget is exhausted, stop with the accepted fingerprints instead of returning clean completion.
