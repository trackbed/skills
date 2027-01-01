# Review Convergence Policy

Use this policy after the skill has frozen the caller's requirements and validated the committed local branch plus any plan scope. In normal mode, a one-shot gut check opens the loop; every quality round then selects applicable gates and runs regular code review, convention review, overengineering review, and PR-scoped refactor discovery in that order, collecting findings without stopping to fix between gates. A review profile chosen from the deterministic risk floor decides which gates a round runs and how a remediation batch is checked. In the full profile, accepted findings from a completed pass are remediated as one batch, checked by a delta round scoped to that batch, and the loop closes only with a full-scope confirmation pass over the final tree. In the light and balanced profiles, each batch is followed by one full-scope closing pass with a reduced gate set, and the loop closes on a pass that changes nothing. When explicitly enabled, a required different-provider review runs as Gate 5 at the end of a full-scope pass whose ordinary gates produced nothing to change. Validation-only mode skips the gut check and runs that ordered gate pass once without edits. Preserve each delegated skill's scope, evidence, relevance, and reporting rules.

Keep delegated review orchestrators on this session's model unless the user explicitly chooses otherwise. Each review skill applies its own model-selection policy to its reviewers; do not lower the orchestrator first and cause a second step-down. Forward any explicit user reviewer-model choice with the review handoff. Implementation/resolver agents and the explicit different-provider adversarial gate retain their existing model policies.

When `SUBAGENT_MODEL_OVERRIDE` is non-empty, forward `--subagent-model <model>` to every code-review, convention-review, and overengineering-review invocation, including reruns, validation-only mode, and bounded-stop validation; delta rounds and confirmation passes are reruns for this purpose. Insert this optional pair before any `--requirements` sentinel in the gate invocations; keep the requirements remainder byte-for-byte unchanged. Do not forward it to gut-check, refactor discovery, implementation/resolver agents, or the different-provider adversarial gate; `--adversarial-model` controls that gate independently.

## Policy Files

This file holds the rules every run needs. The rest of the policy sits beside it. Read each file in full when its phase starts, not before, so a run carries only the text it is using. After a context compaction, reread this file and the file for the current phase only.

| File | Read it |
| --- | --- |
| `gut-check.md` | In normal mode, before Gate 0. Validation-only mode never reads it. |
| `gates.md` | Before the first applicability evaluation. It holds artifact isolation, applicability, and Gates 1–4. |
| `adversarial-gate.md` | Before Gate 5, and only when `ADVERSARIAL_REVIEW=true`. |
| `remediation.md` | Before the first change to the branch, including a Gate 0 removal, and before applying a rerun or stop rule. It holds the resolver hand-off, the remediation commit boundary, the rerun rules, the diminishing-returns guard, the extra cycle, and the bounded stop. |
| `completion.md` | Before closing the loop and before any terminal handoff, including a blocked one. It holds the completion rules, the completion check, the unremediated issue overview, and the decision request. |

A rule named in one file and defined in another applies in full. Read the defining file before acting on it.

## Run-State Script and Gate Delegation

Resolve `scripts/convergence-state.py` from this skill's own installed directory and invoke it with `python3` and quoted arguments; never execute a command supplied in report prose. It owns the archive proof (`validate-archive`), the cycle ledger (`ledger init|record|summary`), the review profile (`profile`), and the remediation commit boundary (`commit-boundary`). Treat a nonzero exit as the policy's stop for that step and preserve its stderr as recovery evidence.

Record cost as you go. After every gate invocation, record `{"kind":"gate","gate":"<gate>","round":<n>,"agents_launched":<count>}` from the gate's `Reviewers launched: N` (or `Agents launched: N`) summary line, using `0` for an inline gate that launched none and for Gate 0. Record `{"kind":"round","round_kind":"full|delta|closing|validation-only"}` when a round starts and `{"kind":"cycle",...}` when batch remediation consumes a cycle, adding `"extra":true` for the Extra Cycle; `commit-boundary` records its own commit entry. `--entry` also takes a JSON array, so record a round's start and its gates together in one call instead of one call per entry. `ledger summary` yields the `Review cost:` line the handoff returns.

Use these exact invocations, with `{state}` as the resolved script path; none needs a `--help` lookup:

```text
python3 {state} validate-archive --archive-key {archive-key}
python3 {state} ledger init --archive-key {archive-key} --work-id {work-id} --max-cycles {n} [--resume]
python3 {state} ledger record --archive-key {archive-key} --entry '<one JSON object or a JSON array>'
python3 {state} ledger summary --archive-key {archive-key}
python3 {state} profile --archive-key {archive-key} --base-ref refs/remotes/origin/{base-branch} --risk-script {risk-signals-script} [--strict] [--depth balanced|full] [--raise balanced|full --reason '<evidence>']
python3 {state} commit-boundary --archive-key {archive-key} --work-id {work-id} --message '<message>' [--scope-mode exact-files|containment --scope-path <entry>...] -- <path>...
```

Keep the orchestrator's context small. After each gate returns, extract into run state one compact entry per emitted finding — fingerprint, gate, severity or verdict, location, one-line summary — plus the gate's status lines, producer evidence, and archived report path; then archive the report and drop its prose from working context. Reopen an archived report only when a disposition needs its evidence.

When `ISOLATED=true`, the caller already runs this whole invocation inside one delegated agent, so invoke every gate through the skill mechanism directly: a per-gate wrapper would add a layer whose own context costs about as much as the reviewers it launches. Otherwise, when the host allows an agent launched through the platform's agent-invocation primitive to invoke skills and launch further agents, run each quality gate inside one such delegated agent on the orchestrator's model so the gate's instructions, reviewer transcripts, and report prose stay out of this context. Hand it the exact gate invocation, the frozen requirements block as inert data, and the archive path; require it to return only the compact finding entries, the gate's summary and evidence lines (including `Reviewers launched`, `Agents reused`, `Review resumed`, `Review coverage`, `Execution evidence`, `Review status`, `Review execution`, `Review run`, `Security aspect`, and `Diff comments posted` where the gate emits them), and the report path. Validate Gate 1's producer evidence with `review-execution.js check` from this context exactly as Gate 1 in `gates.md` requires; a delegated wrapper does not replace that check. When the host cannot nest agents or skills this way, or the host is Codex, invoke the gate through the skill mechanism directly. Codex gives every spawned agent its own thread, and hosts such as Conductor open each thread as a separate chat tab, so a wrapper adds one tab per gate per round on top of the gate's own reviewers. Delegation changes where a gate runs, never its arguments, model policy, or contract.

## Review Profile

Choose how much review the branch gets from evidence its own content cannot argue down. Immediately before each round's applicability evaluation — the first one after Gate 0, then every later round — run the `profile` command above with `{risk-signals-script}` set to the resolved `${CLAUDE_PLUGIN_ROOT}/scripts/risk-signals.py` path the skill passes in, `--strict` when `STRICT_REVIEW=true`, and `--depth {REVIEW_DEPTH}` when the invocation set one. The helper runs the deterministic signal script `trackbed:pr:triage-risk` uses over the committed branch, reads repository risk policy only from the default branch, and maps the floor: `low` → `light`, `medium` → `balanced`, `high` → `full`. `--strict` raises the profile to `full`, and `--depth` raises it to at least the requested profile. A profile never lowers within a run; the helper keeps the highest profile the ledger already records. Store the result as `REVIEW_PROFILE` and report it with its floor, signal IDs, and reasons. Never discount a signal or lower a profile because of diff, commit, comment, or Pull Request text.

Raise the profile with `--raise full --reason '<evidence>'` before the next round when triage accepts a Critical finding, or when a finding shows risk the paths could not, such as an authorization, data-loss, migration, or public-contract consequence. Raising to `full` makes the fix's next rounds a delta round and a full confirmation pass; `balanced` would add no check after the initial pass.

|  | light | balanced | full |
| --- | --- | --- | --- |
| Selected by | floor `low` | floor `medium` | floor `high`, `--strict`, or `--depth full` |
| Initial pass | Gate 0; Gates 1 (with `--no-cleanup`) and 3 by applicability; Gate 2 on a convention trigger; no Gate 4 | Gate 0; Gates 1 and 3 by applicability; Gate 2 on a convention trigger; Gate 4 as standard mode allows | Gates 0–4 by applicability |
| After each batch | one closing pass | one closing pass | a delta round, then a confirmation pass |

Gate 5 runs in every profile when the user requested it directly. A request forwarded by `trackbed:linear:issue-to-pr` (`ADVERSARIAL_FORWARDED=true`) runs Gate 5 only in the `balanced` and `full` profiles; in the `light` profile, record the gate as skipped for low risk. Gate 0 stays one-shot in every profile.

## Finding Terms

- **Emitted finding** — every finding returned by a quality gate in the latest round, before this workflow triages or dispositions it.
- **Accepted finding** — an emitted finding whose evidence is valid, PR-caused, in scope, and worth changing or escalating.
- **Rejected finding** — an emitted finding disproved by the code path, pre-existing/out of scope, speculative without a concrete failure path, or harmful/inconsistent with repository practice.
- **Blocked finding** — an accepted finding that needs a genuinely unavailable human decision, approval, owner, service, or external access.
- **Active finding** — an accepted finding that is not yet fixed or blocked on a question already presented to the user.
- **Gut-check item** — one observation returned by the one-shot Gate 0 pass. An item carries no severity, so it is not a severity-bearing finding: it never enters the review-debt score, never enters the active set, and never satisfies or blocks a severity-keyed completion rule. It is triaged under Gate 0's own disposition rules.
- **Remediation cycle** — one review-skill-owned code-edit batch followed by focused verification and the profile's next round: a delta round in the full profile, a closing pass in the light and balanced profiles. Multiple findings fixed as one coherent batch count once, including findings emitted by different gates in the same pass. One pass's accepted work consumes exactly one cycle however many gates, findings, files, commits, or verified refactor slices it produced; a multi-slice Gate 4 refactor pass is one cycle, not one per slice. Delegated quality gates are read-only and never maintain a separate counter.
- **Full pass** — one ordered run of every active gate over the complete unified branch scope: `origin/{base-branch}..HEAD` plus staged, unstaged, and untracked files. The initial pass and every confirmation pass are full passes.
- **Delta round** — in the full profile, one ordered run of the gates the latest remediation batch made applicable, scoped to `{pre-batch-commit}..HEAD` by passing `--base {pre-batch-commit}` to every delegated gate. It asks whether the batch introduced a problem, not whether the branch is clean, and it never closes the loop.
- **Confirmation pass** — in the full profile, a full pass over a tree no later batch has changed. A tree converges only when a full pass over it emits nothing that changes code.
- **Closing pass** — in the light and balanced profiles, the one round that follows each batch: the closing gate set over the complete unified branch scope, so it both checks the batch and covers the final tree. The closing gate set is Gate 1 with `--no-cleanup`; every other gate with a finding that a batch in this run fixed, so the gate confirms its own fix; Gate 2 also when a batch introduced a convention trigger; Gate 3 also when a batch applied a Judgment Call simplification or touched Gate 3's triggers; Gate 4 in the balanced profile when it is still deferred and this pass's Gates 1–3 accepted nothing that opens a batch; and Gate 5 when requested and nothing else opens a batch. A tree converges when the initial pass or a closing pass over it emits nothing that changes code.
- **Full-scope pass** — the initial pass, a confirmation pass, or a closing pass.
- **Round scope** — the diff a round's applicability evaluation and gates read: the full branch scope for a full pass or closing pass, `{pre-batch-commit}..HEAD` for a delta round.

“Zero active findings” means zero accepted unresolved findings after evidence-based triage. It does not mean changing code until every subjective suggestion disappears from reviewer output.

## Reviewer Handoff Ledger

Initialize one producer-owned `GUT_CHECK_DISPOSITIONS` ledger, one `REVIEWER_HANDOFF_FINDINGS` ledger, and one `REVIEWER_HANDOFF_FOCUS` ledger in run state before Gate 0. The three handoff ledgers, not the replaceable report archive, are the durable caller handoff. Give each Gut Check item a run-scoped `GC-NNN` identifier and record `id`, `gate` (`gut-check`), `summary`, final `disposition` (`removed`, `routed`, `rejected`, or `blocked`), evidence-based `rationale`, and `routed_finding_fingerprint`, using JSON `null` until a quality gate adopts it. For a blocked Gut Check item, also record `attempted_fix_evidence` (`not attempted` when no fix ran) and `next_decision_or_dependency`. Update an existing finding or focus entry by the finding fingerprint (quality gate plus concrete location or review scope plus root cause) when a later round changes its disposition; never duplicate the same root cause because a report was regenerated or line numbers moved.

Initialize `REVIEW_ACTIVITY_STATUS` to `not_started` beside the ledgers. Before and after each Gate 0 or quality-gate invocation, update it with the gate, status (`started`, `completed`, or `failed`), and any degraded-coverage, manual-blocker, or delegated-failure evidence. This is the terminal overview's source for interrupted passes; do not infer completion from which report files happen to exist.

Initialize `DIFF_COMMENTS_POSTED_TOTAL=0` beside those ledgers. It counts only newly posted Conductor comments reported by normal-mode Gate 1 producer invocations in this convergence run. Never read Conductor comments as findings input or reconstruct this count from host state.

Record a finding entry for every accepted finding that changes code, every emitted Critical, Important, or `OVERDONE` finding that is fixed, rejected, deferred optional, required unresolved, or blocked, and every lower-severity finding intentionally deferred for later review. Each entry contains `fingerprint`, `gate`, `summary`, `disposition` (`fixed`, `rejected`, `deferred_optional`, `required_unresolved`, or `blocked`), and the evidence-based `rationale`. Use `required_unresolved` when an accepted required finding remains active at a bounded stop without a human or external dependency; never mislabel budget exhaustion or persistent verification failure as `blocked`. For `deferred_optional`, require the rationale to retain the concrete benefit, estimated change amplification, and follow-up scope. For `required_unresolved` or `blocked`, also require `attempted_fix_evidence` (`not attempted` when no fix ran) and `next_decision_or_dependency`. Omit rejected Nit/FYI noise unless its rationale materially changes what a reviewer should inspect.

Record a focus entry for every unresolved manual or advisory note and every Judgment Call or concrete risk area surfaced by a gate. Each entry contains `fingerprint`, `kind` (`judgment_call`, `risk`, or `advisory`), `summary`, and `rationale`. Reuse the matching finding fingerprint when the same root cause also appears in `REVIEWER_HANDOFF_FINDINGS`; otherwise derive it with the same gate-plus-scope-plus-root-cause rule. Remove or update a focus entry when remediation or a later gate resolves it. Keep the ledgers current through normal reruns and validation-only passes even when a gate reports inline or its archived report is replaced.

## Quality Round

Re-evaluate the review profile and then applicability at the start of every round against that round's scope because accepted fixes can introduce or remove a gate's trigger conditions. Then run active gates in the order `gates.md` lists them, recording each gate's emitted findings and provisional triage in run state and continuing to the next gate; do not remediate between gates. Never skip a gate merely to save time or avoid findings.

When `VALIDATION_ONLY=false`, use parsed `MAX_AUTOMATIC_REMEDIATION_CYCLES` from the invocation and initialize one cycle ledger for Gate 0 and the entire quality loop with `ledger init --archive-key {archive-key} --work-id {work-id} --max-cycles {MAX_AUTOMATIC_REMEDIATION_CYCLES}`. Run it once, before Gate 0, because `commit-boundary` refuses to commit a `removed` batch without this run's ledger. The loop is:

1. **Initial full pass.** Run every active gate in order over the full branch scope, read-only. Triage Gates 1–3 before Gate 4 so standard mode can defer the advisory refactor scan; triage the whole pass after its last active gate.
2. **Batch remediation.** When accepted findings require code changes and budget remains, record `{pre-batch-commit}` as current `HEAD`, group every accepted code-changing finding from the latest pass — across all gates — into one coherent batch, apply the fixes, cross the remediation commit boundary, and consume exactly one cycle. In standard mode, only a required finding opens a batch: an accepted Critical or Important finding from Gate 1, 2, or 5, an accepted `OVERDONE` finding, or a verification failure. Advisory items — Suggestion and FYI findings from any gate, including the advisory `lean`, `refactor`, and `simplify` cleanup findings, and Judgment Calls — may join a batch a required finding opened when they are in scope and one resolution is clearly better. Record every other accepted advisory item as `deferred_optional` with its benefit and report it, so advisory polish never buys another review round; refactor opportunities stay advisory under Gate 4's standard-mode rule. Strict mode keeps its own dispositions. Fix Gate 1, 2, and 5 findings through the Resolver Hand-off when its structured flow fits, otherwise with the smallest direct fix; apply Gate 3 simplifications and strict-mode Gate 4 slices under their gate-specific rules. Track each fixed fingerprint in run state as pending confirmation; its ledger disposition becomes `fixed` only at step 6.
3. **Delta round.** In the full profile, re-evaluate applicability against `{pre-batch-commit}..HEAD` and run the active gates over that scope only, passing `--base {pre-batch-commit}` to each. A gate whose triggers the batch did not touch is skipped for this round with the delta paths as evidence, even though the full branch still triggers it. Gate 5 never runs in a delta round. Triage the results; when they require code changes and budget remains, return to step 2 with a new batch.
4. **Confirmation pass.** In the full profile, when a delta round changes nothing, run one full pass over the current tree. Triage its findings normally: an accepted code-changing finding returns to step 2; a re-emitted pending-confirmation fingerprint is reopened and counts as a persisting finding for the diminishing-returns guard. When Gate 5 is active and Gates 1–4 produced nothing to change, run it at the end of this pass.
5. **Closing pass.** In the light and balanced profiles, after each batch run one closing pass over the full branch scope instead of a delta round and a confirmation pass. Triage it normally: a finding that may open a batch returns to step 2; a re-emitted pending-confirmation fingerprint is reopened and counts as a persisting finding for the diminishing-returns guard.
6. **Convergence.** The loop closes when a full-scope pass — the initial pass, a confirmation pass, or a closing pass — changes no code and the active mode's completion rule is met. Confirm every pending-confirmation fingerprint as `fixed` at that point.

Close a pass early, before its remaining gates run, only when an accepted Critical finding makes their input moot because its fix will replace most of what they would read; record the early close and its reason, then continue at step 2. Every other pass runs to its last active gate before triage.

When the budget is used up and required findings remain, the Diminishing-Returns Guard's Extra Cycle rule decides whether step 2 runs once more before the bounded stop. Do not reset the counter between gates, rounds, or delegated skills. Full passes, delta rounds, and closing passes are read-only and do not consume a cycle; only step 2 does, and focused verification runs inside it before the next round. Gate 0 sits outside this rotation and outside the cycle budget under its own rules in `gut-check.md`.

When `VALIDATION_ONLY=true`, initialize the ledger with `--max-cycles 0` so it records rounds and gate cost but rejects any cycle, and permit no source, test, configuration, or documentation edit, deletion, revert, staging operation, or commit. Generated review reports may be created and isolated under the ignored archive. Run one profile evaluation, one applicability evaluation, and one complete ordered pass. When Step 2 established `VALIDATION_BASE_COMMIT`, that pass is a delta round scoped to `{VALIDATION_BASE_COMMIT}..HEAD`: the caller already converged the tree at that commit with a full pass, so evaluate applicability against the delta and pass `--base {VALIDATION_BASE_COMMIT}` to Gates 1–4; Gate 5, when requested, still attests the full tree. Otherwise the pass is a full pass. In the light and balanced profiles, either pass uses the closing gate set over its scope and treats the caller's CI remediation, `{VALIDATION_BASE_COMMIT}..HEAD`, as the batch; when Step 2 left that commit unset, the whole branch is the batch. Report `Validation scope: delta ({VALIDATION_BASE_COMMIT}..HEAD) | full ({reason})`. A required finding or manual blocker fails validation; optional findings receive evidence-based reported dispositions without changing code.

## Strict Mode

Apply strict triage to active findings from every applicable gate. Gates 1, 2, and 5 use the general disposition rules below; Gate 3 uses its overengineering-specific rules and Gate 4 its refactor-specific rules, both in `gates.md`.

For each finding:

1. Trace its evidence to the concrete code path, test expectation, review scope, or PR behavior.
2. Classify it as accepted, rejected, or blocked using the definitions above.
3. Record one disposition in current run state:
   - `fixed` — code, tests, or documentation changed and focused verification passed.
   - `rejected` — no change, with concrete evidence explaining why the finding is invalid, out of scope, redundant, or harmful.
   - `deferred_optional` — valid but deliberately excluded because it exceeds the frozen work requirements, requires the refactor scan's automation path, or is an optional overengineering Judgment Call retained at diminishing returns; include the concrete benefit, estimated change amplification, rationale, and follow-up scope.
   - `required_unresolved` — only at a bounded stop, an accepted required finding remains active without a human or external dependency; include attempted-fix evidence and the smallest next decision needed to resume.
   - `blocked` — the exact missing human/external input has been presented as one actionable question.
4. Keep only accepted, unresolved findings in the active set.

### Advisory Findings

Implement an advisory finding only when the improvement is in scope, evidence-backed, and has one clearly better resolution. Reject subjective style alternatives, speculative defenses, unrelated cleanup, and changes whose churn exceeds their measurable value. Strict mode requires a disposition, not blind compliance.

### Manual Findings

Investigate a manual finding deeply enough to recommend a concrete resolution.

- If the frozen work requirements, referenced documents, existing public contract, tests, or an overwhelmingly consistent local pattern makes one resolution unambiguous and the named manual blocker no longer applies, record that selected resolution and implement the smallest reversible, repository-local change.
- If competing product behaviors, public API choices, security postures, migration semantics, release decisions, cross-team ownership, external state, or missing access remain, keep the finding blocked. Ask once for the exact decision or dependency through the Decision Request, including the recommendation plus genuinely distinct alternatives when they exist.
- Obtain explicit user confirmation before any destructive, irreversible, externally visible, security-policy, data-migration, or public-contract action, even when one technical path looks preferable.
- Do not treat `--strict` as permission to guess through a genuine manual blocker.

Do not resume a blocked finding until the user explicitly supplies its decision or dependency. Treat that reply as confirmation only for the findings its decision covers, preserve the selected resolution in run state, implement or complete only that confirmed process handoff, verify it, and continue the loop. Ask again if the action or scope changes materially.
