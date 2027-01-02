# Review Convergence: Gates 1–4

Part of the [review convergence policy](review-convergence.md), which defines the terms used here.

## Quality-Loop Artifact Isolation

Step 2 already created and validated `{review-archive}` with `validate-archive`, stored its canonical path as `REVIEW_ARCHIVE_CANONICAL`, and proved the fixed path is ignored. Before every move, replacement, restoration, or deletion below, rerun `validate-archive --archive-key {archive-key}` and require the same canonical path; stop if the archive identity changed. Do not ask for or substitute another location during this policy.

Use `{review-archive}/` as the workflow's gitignored report archive. After consuming a file-backed gate or resolver result, move only the report that invocation produced or updated there before focused verification or the next unified-scope collection. Gate 1 runs inline, so leave a standalone `REVIEW_OVERVIEW.md` in place. If an invocation produces a file-backed code review, run the shared `report-dir.sh` helper from the repository root before consuming the report. Stop on helper failure and use only the returned directory's `REVIEW_OVERVIEW.md` on success. Resolve the file-backed overengineering path as described below. For the refactor report, check the source path as described in Gate 4. Replace the matching archived file when a gate reruns. Keep finding dispositions and the reviewer handoff ledgers in current run state so moving or replacing a report does not lose caller-visible triage state.

In normal mode, this run has invoked no quality gate yet, so any `OVERENGINEERING_REVIEW_OVERVIEW.md` already sitting in the archive belongs to an earlier invocation. Its `OE-NNN` identities and dispositions may describe another work item or branch and must never be inherited. Delete it before the first quality round and initialize `OVERENGINEERING_LIFECYCLE_ESTABLISHED=false`. Stop instead of deleting when that archived path is not a regular, non-symlink file. Validation-only mode does not read, restore, delete, or recreate this lifecycle file.

Normal overengineering rounds need this run's own previous report so `trackbed:pr:overengineering-review` can preserve `OE-NNN` identities and resolver lifecycle fields. After applicability evaluation and the preceding gates have finished, but immediately before invoking the active overengineering gate, resolve the gate’s directory from the project checkout with `REPORT_DIR="$("${CLAUDE_PLUGIN_ROOT}/scripts/report-dir.sh" --files OVERENGINEERING_REVIEW_OVERVIEW.md OVERENGINEERING_REVIEW_OVERVIEW.html)" || exit 1`. Before each normal invocation, require the destination to be absent, including on the first round. If a standalone report occupies it, report its path and stop with the file in place. If this run already has an archived `OVERENGINEERING_REVIEW_OVERVIEW.md`, restore it only when the destination is absent and the archived path is a regular, non-symlink file. Tell the gate whether this run restored a report and pass its exact path when it did. The delegated gate independently enforces that the restored report is untracked and safe to read. Set `OVERENGINEERING_LIFECYCLE_ESTABLISHED=true` as soon as the gate's first report is archived. Start the gate without a report only while that flag is still `false`; if the archived report is missing while the flag is `true`, stop, because this run established lifecycle state that has since disappeared and a silent fresh start would discard the stable IDs and recorded dispositions the completion rules still depend on. After consuming the refreshed report, or after a resolver updates it, move it back to the archive before focused verification, refactor discovery, or another unified-scope collection; this re-archive is mandatory after every normal-mode invocation, including one that emits no finding, changes no code, or stops on a blocker. Do not pass `--inline` during normal rounds because inline output cannot carry the gate's stable lifecycle state into a later remediation round.

Never leave generated review output in the project root while another applicability check, review, refactor scan, or verification command collects changed and untracked files. Retain the archive as the review-ready handoff. A downstream shipping workflow may retire the registered archive with `trackbed:workflow:cleanup-artifacts --auto` before Pull Request creation.

## Applicability Evaluation

Build `ACTIVE_QUALITY_GATES` and `SKIPPED_QUALITY_GATES` from the round scope after the Review Profile step. For a full pass or closing pass that is the current unified branch scope: committed PR diff plus staged, unstaged, and untracked files. For a delta round it is only `{pre-batch-commit}..HEAD`; a gate the full branch triggers but the delta does not is skipped for that round with the delta paths as evidence and runs again in the confirmation pass. A closing pass runs only the closing gate set and records every other gate as skipped with the profile and the reason the closing set excludes it. The profile only removes gates the rules below would activate; it never activates a gate they skip. Record an evidence-based reason for every skipped gate.

When `ADVERSARIAL_REVIEW=true`, append `adversarial-review` to `ACTIVE_QUALITY_GATES` in a full-scope pass or a validation-only pass; its applicability comes from the user's explicit cross-provider authorization rather than diff shape. In a normal remediation delta round record it as skipped because it must attest the full tree. A validation-only delta is the exception: Gates 1–4 use the CI remediation delta, while Gate 5 reviews the full committed branch without `--base`. When `ADVERSARIAL_FORWARDED=true` and the round's profile is `light`, record `adversarial-review` as skipped with the reason `light profile: forwarded requests run only for medium and high risk`, even in a full-scope pass, and report `Adversarial review: skipped (light profile)` unless a later round's raised profile runs the gate. When false, record `adversarial-review` as skipped because it was not requested. Never auto-enable an external provider from CLI presence.

### Regular Code Review

Activate `code-review` when the diff changes executable source, tests, schemas, public contracts, runtime/build configuration, scripts, or behavior-bearing documentation. Also activate it whenever the change claims a bug fix, feature, migration, security change, performance change, or error-handling change.

Skip it only when the complete scope is non-behavioral prose, static metadata, or generated-output churn with no contract, instruction, release, or verification claim to review. When uncertain, activate it.

### Convention Review

Activate `convention-review` when the diff introduces or materially changes any of:

- dependencies, modules, file placement, public types, schemas, or architectural boundaries;
- helpers, wrappers, abstractions, configuration layers, or result/error/loading patterns;
- validation, guards, catches, retries, fallbacks, logging, feature flags, or other defensive behavior;
- lint, formatting, type-checking, build, test, or repository instruction conventions;
- a new implementation pattern where peer files could establish precedent.

Skip it for generated-only changes, pure copy/prose edits, fixture/data refreshes, or a mechanical change that introduces no pattern choice. A small diff is not by itself a reason to skip. When uncertain whether the change establishes a precedent, activate it.

In the light and balanced profiles, those rules give way to explicit convention triggers, because this gate rarely changes code on such branches. Activate it only when the round scope contains at least one trigger: a new code file; a dependency manifest, lockfile, or submodule change; a new or changed export, module entry point, public type, schema, or interface contract; a lint, formatter, type-checker, build, or test-runner configuration change; a repository instruction file change; a new helper, wrapper, configuration layer, or error, retry, fallback, logging, or feature-flag mechanism rather than a use of an existing one; or a Gate 0 item routed to convention review. In a closing pass, run it only when a remediation batch in this run introduced a trigger or fixed a convention finding. Otherwise record `skip — {profile} profile; no convention trigger` with the paths you checked.

### Overengineering Review

Activate `overengineering-review` when the diff introduces or materially changes an abstraction, helper layer, generic mechanism, extensibility point, configuration surface, compatibility path, defensive branch, retry/fallback, state machine, indirection, or design whose necessity must be judged against the frozen work requirements. Also activate it when Gate 0, regular review, or convention review identifies needless complexity, speculative generality, unlikely-edge-case hedging, or a solution materially broader than the requested behavior.

Skip it for generated-only changes, pure copy/prose/metadata edits, fixture or lockfile refreshes, and narrow mechanical changes with no structural or defensive choice. The fact that an implementation follows local convention is not a reason to skip this task-relative lens. When uncertain whether the branch added machinery beyond the frozen requirements, activate it.

In a closing pass, run it only when a batch fixed an `OVERDONE` finding, applied a Judgment Call simplification, or touched one of the triggers above; otherwise its initial-pass verdicts stand for code no batch changed.

### PR-Scoped Refactor Discovery

Activate `refactor-opportunities` when the reviewed diff adds or materially changes logic, control flow, state/data transformation, component/module structure, abstractions, duplication, type invariants, error handling, or performance-sensitive code. Also activate it when regular or convention review identifies accidental complexity, repeated code, a questionable seam, or cleanup needed to make the accepted fix fit cleanly.

Skip it for docs/copy/metadata/generated-only changes, test-fixture refreshes, dependency-lock churn, or a narrow mechanical fix whose changed code is already demonstrably simple and contains no structural choice. When uncertain, activate it.

In standard mode the gate is advisory, so its output over code that a batch will change is wasted. When `STRICT_REVIEW=false`, additionally skip it in every delta round and in any full pass whose Gates 1–3 triage accepted a finding that opens a batch, recording `skip — advisory; deferred to the confirmation pass` (the closing pass in the balanced profile); run it in the full-scope pass that has nothing left to change. Strict mode keeps the diff-shape rule alone because its slices are applied.

The light profile never runs this gate; record `skip — light profile; advisory refactor scan not proportionate to the risk floor`. Strict mode always selects the full profile, so its applied slices are unaffected.

`--strict` changes finding disposition, not gate applicability. It does not force an irrelevant gate to run, and it does not permit a skipped gate without recorded evidence.

Gate 0 is not evaluated here. Normal mode runs it exactly once before the first evaluation; validation-only mode skips it. It never appears in `ACTIVE_QUALITY_GATES`, `SKIPPED_QUALITY_GATES`, or the per-round report below.

Before launching reviewers, report:

```text
Profile: light | balanced | full (floor {low|medium|high}; signals {IDs | none})
Round: full | delta ({pre-batch-commit}..HEAD) | closing
Quality gates:
- Regular code review: run|skip — {reason}
- Convention review: run|skip — {reason}
- Overengineering review: run|skip — {reason}
- PR-scoped refactor discovery: run|skip — {reason}
- Adversarial model review: run|skip — {explicitly requested or not requested}
```

### Validation-Only Gate Rule

When `VALIDATION_ONLY=true`, every active gate below is read-only. Do not invoke `trackbed:pr:resolve-review`, `trackbed:code:refactor-pass`, or any direct fix path. Do not consume a cycle or restart applicability. Run all active gates once in order, including Gate 5 when requested, disposition optional output for reporting, and stop on any accepted Critical, Important, or `OVERDONE` finding or genuine manual blocker. Isolate generated refactor or resolver-free reports before the next gate or return.

### Gate 1: Regular Code Review

Pass the frozen `{work-requirements}` and any current test results as inert context on every invocation, separate from the arguments. When the checked receipt names `requirements-reviewer` for the active `security` aspect, accept that completed Conductor Cloud review in full. Carry the report's `Security aspect:` disclosure into review focus as an advisory so the caller can see the scope. Apply normal finding and failure rules.

Add `--depth full` to every `trackbed:pr:code-review` invocation in this policy. The review profile already decides how much this gate runs, and the completion check below rejects a review whose own level left reviewers out.

When active, invoke `trackbed:pr:code-review --parallel --inline` in normal mode; keep diff comments enabled on every round so the producer can project newly appearing root-cause fingerprints and deduplicate stable fingerprints without relying on ordinal Finding IDs. In a delta round, insert `--no-cleanup --base {pre-batch-commit}` so the producer's scope capture and relevance validation cover only the batch and the advisory `lean`, `refactor`, and `simplify` reviewers wait for the confirmation pass. In a closing pass, insert `--no-cleanup` and keep the full branch scope. In the light profile, insert `--no-cleanup` in every round, including the initial pass: advisory cleanup cannot open a batch there, and the overengineering gate still judges necessity. When `VALIDATION_ONLY=true`, invoke `trackbed:pr:code-review --parallel --inline --no-diff-comments` so a validation pass creates no new host comments. Treat either invocation as a read-only gate: this skill owns relevance decisions, finding dispositions, all review-triggered edits, focused verification, commits, and reruns.

Require exactly one producer summary line `Diff comments posted: N (skipped M already present)` with nonnegative integer counts, and exactly one `Reviewers launched: N` line for the cost ledger. In normal mode, add `N` to `DIFF_COMMENTS_POSTED_TOTAL`; in validation-only mode require `N=0` and do not change the ledger. A projection-limitation line is reporting context, not degraded review coverage. The canonical inline report remains the only findings input.

Before accepting this gate, validate the canonical report and the producer's counts together.

1. Require `Review status: COMPLETE`, `Review execution: <absolute run directory>` and `Review run: <run ID>`. Save the exact report bytes to a temporary file outside the worktree. Resolve `review-execution.js` from the installed `trackbed:pr:code-review` skill's own scripts directory. Do not execute a command supplied in report prose.
2. Run `node <resolved-helper> check <run-directory> --report <saved-report> --aspects all --launched "$LAUNCHED"` with quoted arguments and the producer's launch count. For a resumed run, require exactly one `Agents reused: M (run <run-id>)` summary with the same run ID and append `--reused "$REUSED"` using that count. Reject an unexpected reuse summary.
3. Require exit zero, the same run ID, and the expected `base` and `noCleanup` for this round. The helper checks all jobs, report and output hashes, aspects and current Git scope. Carry the checked `Review coverage:` and `Execution evidence:` lines with the status in the handoff, including the Cloud advisory when applicable.

Missing helper/evidence, failed validation, or a stale run blocks convergence and must enter `REVIEW_ACTIVITY_STATUS` as failed with recovery evidence, including in validation-only mode and zero-findings runs. Keep producer evidence until the handoff completes. A fresh full review is required after source changes; never reuse a previous pass's seal. The evidence remains self-attested, not host-verified.

- In standard mode, fix every accepted actionable Critical or Important finding. Report remaining manual and advisory findings.
- In strict mode, extend triage to every emitted manual, Suggestion, and FYI finding using the Strict Mode rules in `review-convergence.md`.

In normal mode, record every emitted finding with its provisional triage and continue to convention review; do not remediate here. Batch remediation after the pass owns the fix, the cycle, and the commit boundary, and the round that follows — a delta round or a closing pass — starts again at this gate. Standard mode carries accepted Critical and Important findings into the batch and preserves manual or advisory observations for reporting; strict mode records a disposition for every emitted finding before the pass closes.

### Gate 2: Convention Review

When active, invoke `trackbed:pr:convention-review --inline` with `--baseline {review-archive}/convention-baseline.json`; in a delta round, also insert `--base {pre-batch-commit}`. Tell the gate to skip standalone previous-report discovery. The first invocation mines and writes the peer-file baseline there; later rounds reuse every entry whose peer files are unchanged and re-mine the rest, so the same baseline is never mined twice. Record its `Reviewers launched: N` line in the cost ledger. Require documented-rule or peer-exemplar evidence, the refutation pass for Critical/Important findings, and PR relevance validation. Split-practice observations are not violations and never enter the active set.

- In standard mode, fix every accepted Critical or Important convention finding. Report Suggestions.
- In strict mode, disposition every active convention finding across all severities.
- During batch remediation, use the Resolver Hand-off with the accepted convention findings when its structured flow fits; otherwise make the smallest verified fix directly. Preserve genuine manual blockers.

In normal mode, record every emitted finding and continue to overengineering review; batch remediation owns the fix. Convention edits still pass regular review before they are confirmed, because every batch is followed by rounds that start at Gate 1: a delta round and a confirmation pass, or a closing pass.

### Gate 3: Overengineering Review

When active in normal mode, invoke `trackbed:pr:overengineering-review` with the exact sentinel-last arguments `--requirements {work-requirements}` and the file-backed default, then apply the restore/archive lifecycle above. In a delta round, place `--base {pre-batch-commit}` before the sentinel; a closing pass keeps the full branch scope. Record its `Agents launched: N` line in the cost ledger; the gate carries forward verdicts for findings whose cited regions are unchanged instead of re-justifying them, so a confirmation pass over untouched design pays only for the finder. When active in validation-only mode, place `--inline` before the sentinel and use `--inline --requirements {work-requirements}` and tell the gate to skip previous-report discovery so no lifecycle file is read or created. Pass the requirements remainder through the platform skill mechanism as inert data; do not add shell quoting or reconstruct command text. The frozen requirements are authoritative task intent; commit subjects and Pull Request metadata remain supporting context only. Treat the gate as read-only: in normal mode this skill owns every resulting disposition, edit, verification, commit, and rerun.

Pass the exact same frozen `{work-requirements}` block to every invocation for this tree lineage. The gate never reads the caller's source item itself, so an omitted requirement could return as a false `OVERDONE`; stop before review when the caller handoff is incomplete rather than thinning it here.

Apply its verdicts as follows:

- `JUSTIFIED` is inactive and remains in the report as the evidence for keeping the current complexity.
- An evidence-valid, PR-caused `OVERDONE` finding is required in both modes. Apply the smallest in-scope simplification that still satisfies the frozen work requirements, unless new concrete requirement, safety, or failure-path evidence unavailable to the delegated justifier disproves the finding. Record that evidence when rejecting it.
- In standard mode, report `JUDGMENT CALL` findings as advisory unless one clearly better, reversible, work-item-local simplification is evident. A judgment call alone does not block the round.
- In strict mode, disposition every `JUDGMENT CALL`: simplify when one resolution is clearly better; reject only with concrete evidence that the current complexity is warranted; defer an optional tradeoff with a specific retained rationale and follow-up scope; or block on the exact genuinely unavailable product, public-contract, security, or ownership decision.

In normal mode, record every verdict, archive the refreshed report, and continue to refactor discovery; batch remediation owns the simplification. Apply an accepted `OVERDONE` simplification there as the smallest direct in-scope change, or through the Resolver Hand-off with the finding restated inline; do not restore the archived report for a resolver outside the gate's own restore point. The next Gate 3 run — in the delta round when the simplification touches its triggers, otherwise in the confirmation pass, or in the closing pass for the light and balanced profiles — reconciles the `OE-NNN` lifecycle by verifying the root cause is gone. The delta round and confirmation pass, or the closing pass, run regular review over the simplified code before Gate 3 reruns. Archive the refreshed report before pausing on any blocker so generated output never remains in the unified branch scope.

### Gate 4: PR-Scoped Refactor Opportunities

When active, invoke `trackbed:code:refactor-opportunities` with `pr`; in a delta round, add `--base {pre-batch-commit}`. Require its PR relevance gate so pre-existing repository debt and broad untouched-file cleanup remain observations, not active findings. The skill writes or refreshes `REFACTOR_OPPORTUNITIES_OVERVIEW.md` and does not edit code. Before reading or archiving it, resolve the expected directory from the repository root with the shared `report-dir.sh --files REFACTOR_OPPORTUNITIES_OVERVIEW.md`. Require the reported absolute path to match that directory plus the fixed filename and the source to be a regular, non-symlink file. Stop on helper failure or mismatch.

In standard mode, keep valid refactor opportunities advisory and report the recommended first refactor; they do not block the round. Run the gate only in a full pass whose Gates 1–3 triage left nothing to change (see Applicability Evaluation above) — in the balanced profile that full-scope pass may be the closing pass — and record its `Agents launched: N` line in the cost ledger.

In strict normal mode, triage every active PR-scoped opportunity:

- During batch remediation, apply the `trackbed:code:refactor-pass` contract to each accepted, narrow, behavior-preserving opportunity one slice at a time. Apply Chesterton's Fence, emit its required markers, keep tests unmodified, run `trackbed:verify:run`, and commit each verified slice. Every slice accepted in this gate pass belongs to the same remediation cycle as the rest of the batch.
- Reject clean code, speculative improvements, subjective renames, behavior changes, and findings that fail the refactor scan's evidence or PR relevance rules.
- Defer automation-candidate themes over 500 lines and refactors whose main blast radius is outside the frozen requirements. Record the concrete follow-up scope and why it does not belong in this Pull Request; do not widen the branch. When `PLAN_SCOPE_ACTIVE=true`, also reject or block every opportunity whose required path fails the active exact-or-containment rule.

In normal mode, after Gate 4 triage the whole pass. When the pass produced nothing that changes code and Gate 5 is active in a full-scope pass, continue to Gate 5; otherwise close the pass and continue at batch remediation or the completion rule. Refactored code still passes regular, convention, and overengineering review before the loop closes: only strict mode applies refactor slices, strict mode always selects the full profile, and that profile's delta round and confirmation pass follow every batch.
