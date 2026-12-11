---
name: code:copy-review
description: Review unnecessary, redundant, or duplicative UI text across a codebase or the current branch diff. Defaults to a full-codebase audit on the base branch and automatically uses PR/local diff review on non-base branches; use --pr to force diff review. Supports scoped audits, confidence thresholds, and inline output. User-only --apply fixes the findings in the working tree; with --visual it adds a before and after walkthrough with screenshots from the running app.
argument-hint: "[--pr] [--base <branch>] [--threshold 0-100] [--inline] [--visual] [--apply] [--url <url>] [--all | <scope-path>] | --revert <finding-ids>"
disable-model-invocation: false
user-invocable: true
---

# Copy Review for Codebase Scope, Pull Request, or Local Changes

Audit the full codebase for unnecessary UI text when invoked on the resolved base branch. Automatically switch to PR/local diff review on a non-base branch, use `--pr` to force diff review, or pass `--all` or a scope path to force audit mode. The review only reports unless the user adds `--apply`, which fixes the reported findings in the working tree in the same run; `--apply --visual` also writes a before and after walkthrough with screenshots from the running app.

**Arguments:** "$ARGUMENTS"

**Shared rubric:** Read `references/copy-review-rubric.md` before filtering files or launching reviewers. It defines UI-relevant file rules, redundancy categories, confidence/severity rules, finding format, and exclusions.

## Report Location

Run `REPORT_DIR="$("${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.4.0/scripts/report-dir.sh" --files COPY_REVIEW_OVERVIEW.md COPY_REVIEW_OVERVIEW.html)" || exit 1` from the project checkout. The helper selects the workspace’s Git-ignored `.context/` in Conductor and the project root otherwise. Write `COPY_REVIEW_OVERVIEW.md` and its optional HTML page in `REPORT_DIR`. Look for the previous report in `REPORT_DIR` first. If absent, check the other location, the project root or its Git-ignored `.context/`. Use a `.context/` copy only when it is a regular, Git-ignored file and neither it nor its parent directory is a symlink. Use the selected previous path for `--revert` and the output path for `--apply`.

## Review Workflow

### Step 1: Parse Arguments

Before parsing the review arguments, take the flags that belong to fixing:

- **`--apply`:** set `APPLY_MODE=true` and remove the flag; otherwise set `APPLY_MODE=false`. `--apply` edits source files, so honor it only when the user typed it or asked in this session for the copy findings to be fixed; when a caller adds it on its own initiative, set `APPLY_MODE=false` instead and say that applying was skipped for lack of a user request. Reject `--apply` together with `--inline`: the fixes are recorded in `COPY_REVIEW_OVERVIEW.md`, which inline mode does not write.
- **`--url <url>`:** store it as `APP_URL`, the running app to screenshot for the walkthrough, and remove it. Accept only a value that starts with `http://` or `https://`, and reject the flag unless `--apply` and `--visual` are both present.
- **`--revert`:** honor it only on the same kind of user request; when a caller adds it on its own initiative, stop and say that reverting was skipped for lack of a user request. Otherwise set `REVERT_MODE=true` and treat everything after the flag as the request: which changes to undo, by finding ID, with any reasons. Reject any flag or scope given before it. Report `Copy review mode: revert named changes.`, read `references/apply-findings.md`, follow only its **Revert Named Changes** section, and stop without running Steps 2 to 11.

1. If `--base <branch>` flag provided, store as `BASE_BRANCH_OVERRIDE`
2. If `--threshold N` flag provided, store as `custom_threshold` (0-100). Only findings with confidence >= N will be reported. If not provided, set `custom_threshold=75`.
3. If `--inline` flag provided, set `INLINE_MODE=true`
4. If `--visual` flag provided, set `VISUAL_REPORT=true`; otherwise set `VISUAL_REPORT=false`. Reject `--visual` together with `--inline`: the visual report mirrors `COPY_REVIEW_OVERVIEW.md`, which inline mode does not write.
5. If `--pr` is provided, set `FORCE_PR_MODE=true`.
6. Reject invalid combinations before resolving the mode:
   - If `--pr` is combined with `--all` or a positional scope path, report that PR mode and audit scope cannot be combined, then stop.
   - If `--all` and a positional scope path are combined, or more than one positional scope path remains, report the conflicting scope arguments and stop.
   - If `--base` is combined with `--all` or a positional scope path, report that `--base` only applies to PR mode or automatic mode detection, then stop.
   - If an unknown option is provided, report it and stop.
7. Select explicit audit mode before branch detection:
   - If `--all` is provided, set `SCAN_MODE=true` and `TARGET_SCOPE` to the repo root.
   - If exactly one positional scope path is provided, set `SCAN_MODE=true` and store it as `TARGET_SCOPE`.
8. If no explicit audit scope was provided, run `source "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.4.0/scripts/lib/resolve-base.sh" && resolve_base "${BASE_BRANCH_OVERRIDE:-}"` in Bash. On failure, report the error and stop. On success, capture the helper's `BASE_BRANCH` and `BASE_REF` and set `CURRENT_BRANCH` from `git branch --show-current` in the same shell.
9. Select the automatic mode:
   - If `FORCE_PR_MODE=true`, set `SCAN_MODE=false` and skip the remaining automatic-detection rules.
   - Otherwise, if `CURRENT_BRANCH` is non-empty and equals `BASE_BRANCH`, set `SCAN_MODE=true` and `TARGET_SCOPE` to the repo root.
   - Otherwise, if `CURRENT_BRANCH` is non-empty and differs from `BASE_BRANCH`, set `SCAN_MODE=false`.
   - Otherwise HEAD is detached; compare `git rev-parse HEAD` with `git rev-parse "$BASE_REF"` and use full-codebase audit mode when they match or PR/local diff mode when they differ.
10. Always report the selected mode before scanning: `Copy review mode: codebase audit ({scope}).` or `Copy review mode: PR/local diff against {BASE_REF}.`

### Step 2: Load Rubric and Project Review Conventions

1. Read the local copy-review rubric at `references/copy-review-rubric.md`.
2. Read any repo-root project instruction files if present (`AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md`, markdown instruction files in repo-root `.claude/`, or equivalents).
3. Extract initial UI stack, component library, design system, target audience, and content strategy conventions from those repo-root instruction files and the surrounding UI code.
4. Pass the rubric and merged conventions to the reviewer agent, and instruct it to prioritize documented conventions over generic best practices.
5. In diff mode, read `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.4.0/shared/findings/references/finding-lifecycle.md` and apply the local report check under **Product review and copy diff review** before reading prior findings or revert decisions. For file output, apply the same check to the Markdown destination. Use only the verified report for the rest of this step and Step 4.
6. From the previous report selected under Report Location, when present, read its `## Reverted by Request` section and any earlier finding marked `Action taken: Acknowledged — change reverted at the user's request`. Keep any source evidence from the original revert with its decision for Step 9. In codebase scan mode, match by file, enclosing component, and original text and carry the `acknowledged` status and action into matching findings. In diff mode, use **Copy revert matching** for Steps 8 and 10. A scan's carry-forward by file, component, and text alone does not establish the occurrence.

### Step 3: PR/Local Diff Mode — Resolve Base Branch and Identify UI-Relevant Changed Files

When `SCAN_MODE=false`, run this section. When `SCAN_MODE=true`, skip to Step 6.

Use the shared plugin script to resolve the base branch and build the unified change scope (committed PR diff + staged + unstaged + untracked). It resolves in this order: explicit `--base`, PR target branch, repository `trackbed.baseBranch`, `CONDUCTOR_DEFAULT_BRANCH`, then `origin/HEAD`/`origin/main`/`origin/master`. It runs in strict mode, so fetch failures stop the workflow with the script's stderr message.

```bash
COLLECT_ARGS=(--strict)
[ -n "${BASE_BRANCH_OVERRIDE:-}" ] && COLLECT_ARGS+=(--base "$BASE_BRANCH_OVERRIDE")

source "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.4.0/scripts/lib/review-scope.sh" || exit 1
collect_review_scope "${COLLECT_ARGS[@]}" || exit 1
```

The shared scope helper moves the calling shell to the repository root and sets `BASE_REF`, `BASE_BRANCH`, `MERGE_BASE`, and newline-delimited `CHANGED_FILES` without evaluating collected values; `STACK_CONTEXT` stays empty because this skill does not pass `--stack-context`. Use `CHANGED_FILES` for the file filtering below.

Filter changed paths using the UI-relevant file rules in `references/copy-review-rubric.md`.

After identifying the changed UI files, discover any additional nested instruction files that apply to those files (for example `AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md`, markdown instruction files in a nearby `.claude/` directory, or tool-specific equivalents) and merge those constraints into the conventions from Step 2 before launching the reviewer agent.

If no UI-relevant files found, reply inline with the following message (regardless of `INLINE_MODE`) and stop. Do not create or update `COPY_REVIEW_OVERVIEW.md`.

```
No UI-relevant files detected in this PR or local working tree.

Changed files: {comma-separated list of file extensions or paths from the unified change scope}

No UI copy to review.
```

### Step 4: Check for Previous Review

In diff review mode, parse the report verified in Step 2 for Step 8, including entries kept outside the active sections. Capture each ID, location, enclosing block (`Component` or `Enclosing block`), root cause, severity, status, action taken, evidence, and any `Selected resolution`. Keep the full record for any finding retained in history. Infer missing statuses using the shared Statuses section and apply the legacy severity-filter exception in the producer notes.

In codebase scan mode, do not use an existing overview to filter audit findings. The new report represents the latest requested scan and replaces the prior overview unless `INLINE_MODE=true`.

### Step 5: PR/Local Diff Mode — Launch Copy Reviewer Agent

When `SCAN_MODE=false`, launch **trackbed:copy-reviewer** using the platform's agent-invocation primitive with:

- The loaded rubric from `references/copy-review-rubric.md`
- The resolved `BASE_BRANCH`, `BASE_REF`, and `MERGE_BASE` from Step 3
- Project conventions extracted from the discovered instruction files and established UI patterns
- The list of UI-relevant changed files
- Committed PR diff: `git diff "$MERGE_BASE"...HEAD`
- Staged local diff: `git diff --cached`
- Unstaged local diff: `git diff`
- Untracked files: decoded repository-relative paths and full file contents. Before launching reviewers, the orchestrator runs `review_untracked_paths "$CHANGED_FILES"` in its shell with the sourced scope helper, captures the output and requires success, then decodes NUL records as raw repository-relative names (never shell command substitution or line splitting) and reads each listed file. Pass the resulting paths and contents to agents, not the helper command. The helper omits files outside the collected scope, such as a visual report page
- No report threshold: the agent reports every finding with its confidence, and Step 7 applies `custom_threshold`
- Focus instruction: **"Focus on text redundancy introduced by this diff. Apply the shared copy-review rubric to each text element in changed code."**

### Step 6: Codebase Scan Mode

When `SCAN_MODE=true`, run this section instead of Steps 3 and 5.

#### Orient and Select Files

1. Use `TARGET_SCOPE` exactly as selected in Step 1: the repo root for `--all` or automatic base-branch audit mode, otherwise the requested positional scope path.
2. Read `package.json` and relevant build configuration to understand the UI stack and directory layout.
3. Discover instruction files that apply within `TARGET_SCOPE` and merge their project conventions and target-audience guidance with the conventions from Step 2.
4. Enumerate files inside `TARGET_SCOPE` and filter them using the UI-relevant file rules in `references/copy-review-rubric.md`. Skip `node_modules`, `dist`, build artifacts, generated files, lock files, vendored code, and visual report pages (an untracked `.html` file holding `<main data-report`).
5. Count the resulting files and report `Codebase scan scope: {scope}; UI-relevant files: {count}.` before proceeding.
6. If the count is zero, reply inline with `No UI-relevant files in scope: {scope}.` and stop without creating or updating `COPY_REVIEW_OVERVIEW.md`.

#### Launch Audit Reviewers

Launch **trackbed:copy-reviewer** in audit mode using the platform's agent-invocation primitive with:

- The loaded rubric from `references/copy-review-rubric.md`
- The list of UI-relevant files in scope
- Project conventions from the discovered instruction files and established UI patterns
- No report threshold: the agent reports every finding with its confidence, and Step 7 applies `custom_threshold`
- Instruction: **"You are in audit mode. Scan all provided files for copy redundancy. Flag all issues regardless of when they were introduced."**

If the scope exceeds 50 files, split it into batches. When the agent-invocation primitive supports parallelism, launch the batches in parallel; otherwise scan the batches sequentially.

Collect findings from all batches, deduplicate findings with the same file, line, and underlying issue, and group them by rubric category to identify systemic patterns. Promote findings that appear in three or more locations to at least Important severity. Continue through the shared validation, filtering, and reporting steps below.

### Step 7: Validate Relevance

After collecting findings from the copy reviewer, drop findings whose confidence is below `custom_threshold`.

If no separate agent runtime is available, perform the same copy review and relevance validation directly in the main thread. If an invoked copy reviewer or relevance validator is unavailable, times out, or returns output that cannot be parsed as findings, surface the failure to the user with the agent name and what was attempted, then stop without writing `COPY_REVIEW_OVERVIEW.md`. Do not fabricate findings or silently continue with an empty result.

When `SCAN_MODE=true`, skip the PR relevance validator: every finding grounded in a file inside the requested audit scope is in scope regardless of when it was introduced. Continue to Step 8.

When `SCAN_MODE=false`:

- Launch **trackbed:pr-relevance-validator** using the same agent-invocation primitive with the remaining findings and the `MERGE_BASE` from Step 3
- Cross-reference each finding against the full review scope (committed PR diff + staged/unstaged/untracked local changes)
- Filter pre-existing issues and out-of-scope problems
- Return only findings caused by this combined scope

### Step 8: Apply Previous Review Context

In codebase scan mode, skip this step. The audit reports all qualifying issues in the requested scope.

In diff review mode, apply the shared Previous-review rules and copy review's producer notes to the validated findings and the prior records from Steps 2 and 4. Revalidate unmatched prior findings within the current diff scope and confidence threshold.

- Keep settled findings out of the active sections. Retain prior records in `Previous Review Context` only when their IDs are absent from the active and previously addressed sections.
- List addressed matches under `Filtered (Previously Addressed)` and report the shared counts in `Previous Review Context`.

### Step 9: Aggregate and Write Results

In diff review mode, preserve matching finding IDs. Assign new IDs using the next unused `COPY-NNN` numbers in report order above all IDs from Step 4 and the last number recorded in `Previous Review Context`. Start at `COPY-001` on the first run. Set `Resolution status: open` on active findings.

After validation and filtering, organize findings into severity tiers:

- **Critical Copy Issues** (must fix before merge) -- only validated findings
- **Important Copy Issues** (should fix) -- only validated findings
- **Copy Suggestions** (nice to have) -- only validated findings
- **Filtered** (pre-existing or out-of-scope) -- shown separately
- **Previously Addressed** -- shown separately
- **Copy Strengths** (what's well-done)

For codebase scan mode, also group findings by rubric category, summarize systemic patterns, and order recommended actions by impact and effort.

Include every applicable section from the format even if empty (with a count of 0).

If `INLINE_MODE=true`:

- Reply with the full report inline using the report format from `assets/copy-review-report-format.md`.
- In codebase scan mode, replace the report's base-branch metadata with the requested scope and file count, and include a "Patterns & Themes" section.
- Do **not** create or update `COPY_REVIEW_OVERVIEW.md`

Otherwise:

- Write to `COPY_REVIEW_OVERVIEW.md` in `REPORT_DIR` using the report format from `assets/copy-review-report-format.md`.
- In codebase scan mode, replace the report's base-branch metadata with the requested scope and file count, include a "Patterns & Themes" section, and overwrite any prior overview because the file represents the latest scan.
- Treat the file as a working artifact that should **not** be committed and can be cleaned up by `$trackbed:workflow:cleanup-artifacts`
- Preserve every decision from Step 2 in `## Reverted by Request`, using `assets/applied-changes-format.md`, even when the new scope or threshold omits the finding. These records are separate from the active findings and have no finding IDs.

### Step 10: Apply the Findings (`--apply`)

When `APPLY_MODE=false`, skip this step. When the report has no Critical or Important finding, and no Suggestion the user asked to have applied, say `Nothing to apply: no Critical or Important findings.` and continue.

Otherwise read `references/apply-findings.md` and follow it. It fixes the Critical and Important findings in the working tree without committing, runs `trackbed:verify:run --fast`, and records each outcome in the report with the statuses from `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.4.0/shared/findings/references/finding-lifecycle.md`. This skill fixes its own findings and never invokes `trackbed:pr:resolve-review`.

When `VISUAL_REPORT=true` as well, that reference hands off to `references/walkthrough-capture.md`, which uses `APP_URL` or finds the running app with `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.4.0/scripts/dev-server/detect-url.sh`, and screenshots each change before and after its edit. It checks each capture pass for working-tree changes with `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.4.0/scripts/review-tree-fingerprint.sh`. The fixes never wait on a screenshot.

### Write the Visual Report (`--visual`)

When `VISUAL_REPORT=true`, add `COPY_REVIEW_OVERVIEW.html` beside the written `COPY_REVIEW_OVERVIEW.md`, in diff review and codebase scan mode alike, after Step 10 has recorded its outcomes. Synced visual report contract (keep aligned across report producers): only the user's own `--visual` in this invocation turns the page on, so never add the flag for a skill this one delegates to; the Markdown output is finished first and stays the record every other skill reads; then read `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.4.0/shared/visual/references/visual-report.md` and follow it to hand-write one interactive HTML page beside that output, in the shape and from the template named below, finalize it with `python3 "${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.4.0/scripts/visual-report.py" <page>`, and include `Visual report: <absolute path>` in the run's closing output. Shape: `findings`, from the template `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.4.0/shared/visual/assets/report-findings.html`; when at least one finding ended Step 10 with an `Applied —` outcome, `changes`, from the template `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.4.0/shared/visual/assets/report-changes.html`. Its reader owns the interface text and is deciding which labels and helper text to cut; on a `changes` page, checking each change against the running app and deciding which to keep. Follow-up command for the page: `$trackbed:pr:resolve-review`; for a `changes` page, `$trackbed:code:copy-review --revert`.

A `changes` page is the before and after walkthrough. Copy the report's `Apply run` value into `data-run-id` on `<main>`. Each finding with an `Applied —` outcome is one entry under its finding ID, with its screenshot pair, or its `Before` and `After` text when it has none, as the comparison. Every other finding goes in an open `Left unchanged` section with its status.

### Step 11: Provide Action Plan

If `APPLY_MODE=true`, lead with what changed: the files edited, that nothing is committed, the verification result, and `$trackbed:code:copy-review --revert <finding-ids>` as the way to undo a change. Suggest `$trackbed:pr:resolve-review` only for findings still `open` or `deferred`.

Otherwise, if Critical or Important findings were found:

- When `INLINE_MODE=false`, suggest running `$trackbed:pr:resolve-review`; auto/local discovery will find `COPY_REVIEW_OVERVIEW.md` and ask which overview to resolve if multiple local review files exist.
- When `INLINE_MODE=true`, suggest re-running with the inline report content passed as the argument: `$trackbed:pr:resolve-review <paste report>` — or invoke it in the same session so chat context contains the report.

Organize findings summary in the terminal output:

```
# Copy Review Complete

## Relevance Filter
- X findings validated as in-scope
- X findings filtered (pre-existing or out-of-scope)
- X findings filtered (previously addressed)

## Results
- Critical: X
- Important: X
- Suggestions: X

## Applied (only with --apply)
- Fixed in the working tree, uncommitted: X
- Left open: X, deferred: X, acknowledged: X
- Verification: {result}
- Screenshots: {X of X changes | skipped (reason) | not requested}

Report output: {inline reply | absolute report path}

To resolve findings: `$trackbed:pr:resolve-review`
To undo a change (only with --apply): `$trackbed:code:copy-review --revert <finding-ids>`
```

## Usage Examples

```
$trackbed:code:copy-review
```

```
$trackbed:code:copy-review --pr
```

```
$trackbed:code:copy-review --base develop
```

```
$trackbed:code:copy-review --threshold 85 --inline
```

```
$trackbed:code:copy-review --all
```

```
$trackbed:code:copy-review --visual
```

```
$trackbed:code:copy-review src/components
```

```
$trackbed:code:copy-review --apply --visual
```

```
$trackbed:code:copy-review --revert COPY-003
```
