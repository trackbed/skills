---
name: pr:product-review
description: "Assess product value, UX heuristics, visual consistency, and accessibility of local changes with specialist agents. Use when asked or delegated by trackbed:pr:github-review with --inline."
argument-hint: "[--subagent-model <model>] [app-url|auto] [--categories a11y,ux,product,visual] [--threshold 0-100] [--base <branch>] [--parallel] [--team] [--inline] [--visual] [--no-diff-comments]"
disable-model-invocation: false
user-invocable: true
---

# Product Review for Pull Request and Local Changes

Review the product, UX, and UI experience of a PR's changes, including local staged/unstaged/untracked work, using specialized agents.

### Model Invocation Contract

- Invoke automatically only when the user explicitly asks in this session for a product, UX, visual, or accessibility review, or when an active `trackbed:pr:github-review` invocation delegates its UI review pass. For a user request, apply the user's options as a direct invocation would.
- The `trackbed:pr:github-review` delegation passes `--base "$REVIEW_BASE" --inline --no-diff-comments` plus the user's `--categories`, `--subagent-model`, and `--parallel` choices when supplied. `REVIEW_BASE` is the Pull Request's base, or on a re-review the last commit the reviewer already reviewed. A delegating caller never adds `--team`, an app URL, or `auto`, and never drops `--inline` or `--no-diff-comments`.
- No other parent workflow may delegate to this skill. Every reviewer stays read-only; model invocation never edits source, posts to GitHub, or chooses dispositions.

**Arguments:** "$ARGUMENTS"

Before selecting a workflow, read and apply `${CLAUDE_PLUGIN_ROOT}/shared/pr-review/references/model-selection.md`. It parses and removes `--subagent-model <model>` before category parsing or Team Mode routing. Its model selection applies to every review subagent in standard, parallel, and Team Mode, including relevance validation.

If `$ARGUMENTS` contains `--no-diff-comments`, set `DIFF_COMMENTS=false` and remove that flag. Otherwise set `DIFF_COMMENTS=true`. Preserve this value for Team Mode and standard review output.

If `$ARGUMENTS` contains `--visual`, set `VISUAL_REPORT=true` and remove that flag. Otherwise set `VISUAL_REPORT=false`. Reject `--visual` together with `--inline`: the visual report mirrors `PRODUCT_REVIEW_OVERVIEW.md`, which inline mode does not write. Preserve this value for Team Mode.

Before aggregation, when `DIFF_COMMENTS=true`, `CONDUCTOR_WORKSPACE_ID` is set, and `mcp__conductor__DiffComment` is already present in the current tool set, read and follow `references/conductor-diff-comments.md` while building the canonical finding set. Preserve its projection identities through ordinal ID assignment for the post-audit projection, including in Team Mode. Detect tools by presence; never call one merely to probe availability.

## Report Location

Run `REPORT_DIR="$("${CLAUDE_PLUGIN_ROOT}/scripts/report-dir.sh" --files PRODUCT_REVIEW_OVERVIEW.md PRODUCT_REVIEW_OVERVIEW.html)" || exit 1` from the project checkout. The helper selects the workspace’s Git-ignored `.context/` in Conductor and the project root otherwise. Write `PRODUCT_REVIEW_OVERVIEW.md` and its optional HTML page in `REPORT_DIR`. Look for the previous report in `REPORT_DIR` first. If absent, check the other location, the project root or its Git-ignored `.context/`. Use a `.context/` copy only when it is a regular, Git-ignored file and neither it nor its parent directory is a symlink. Use these paths in standard and Team Mode.

## Team Mode

If `$ARGUMENTS` contains `--team`, remove that flag, read `references/team-mode.md`, and follow that workflow instead of the standard workflow below. Pass the remaining arguments through as the team-mode arguments. After its final aggregated audit succeeds, run `Post Conductor Diff Comments` below and then stop. When `VISUAL_REPORT=true`, also run `Write the Visual Report` below before stopping.

## Audit Workflow

### Step 1: Parse Arguments

1. If argument starts with `http` or equals `auto` → store as `app_url` (enables visual mode for agents)
2. If `--categories` flag → parse comma-separated list. Valid values: `a11y`, `ux`, `product`, `visual`, `all`
3. If `--threshold N` → store as `custom_threshold` (0-100). Replaces the per-category default report thresholds. Only findings with confidence >= N will be reported. Default thresholds if not specified: a11y = 90, ux/product/visual = 70.
4. If `--base <branch>` → store as `BASE_BRANCH_OVERRIDE`
5. If `--parallel` (or deprecated bare `parallel` for backward compatibility) → launch agents in parallel instead of sequentially
6. If `--team` → use Team Mode and remove it from the remaining arguments
7. If `--inline` → set `INLINE_MODE=true` and do not write `PRODUCT_REVIEW_OVERVIEW.md`
8. Default: all applicable categories, sequential, default thresholds

### Step 2: Load Project Review Conventions

Before selecting files or launching agents:

1. Read any repo-root project instruction files if present (`AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md`, markdown instruction files in repo-root `.claude/`, or equivalents).
2. Extract initial explicit review constraints from those repo-root instruction files and the UI code, especially:
   - UI stack (for example Tailwind)
   - component/design system requirements (for example Material Design 3)
   - accessibility requirements
   - platform scope (desktop/mobile/web)
3. Unless `--categories` excludes `product`, read `references/product-lens.md` and also gather the product conventions it lists.
4. Pass the merged conventions to every reviewer agent and tell them to prioritize documented conventions over generic best practices.

### Step 3: Resolve Base Branch and Identify UI-Relevant Changed Files

Use the shared plugin script to resolve the base branch and build the unified change scope (committed PR diff + staged + unstaged + untracked). It resolves in this order: explicit `--base`, the stack base of a gh-stack layer that has no open Pull Request or needs a restack, PR target branch, repository `trackbed.baseBranch`, `CONDUCTOR_DEFAULT_BRANCH`, then `origin/HEAD`/`origin/main`/`origin/master`. It runs in strict mode, so fetch failures stop the workflow with the script's stderr message.

```bash
COLLECT_ARGS=(--strict --format nul --stack-context)
[ -n "${BASE_BRANCH_OVERRIDE:-}" ] && COLLECT_ARGS+=(--base "$BASE_BRANCH_OVERRIDE")

source "${CLAUDE_PLUGIN_ROOT}/scripts/lib/review-scope.sh" || exit 1
collect_review_scope "${COLLECT_ARGS[@]}" || exit 1
```

The shared scope helper moves the calling shell to the repository root and sets `BASE_REF`, `BASE_BRANCH`, `MERGE_BASE`, newline-delimited `CHANGED_FILES`, and the `STACK_CONTEXT` JSON document without evaluating collected values. Use `CHANGED_FILES` for the file filtering below. When the `STACK_CONTEXT` state is `stacked` or `unknown`, read `${CLAUDE_PLUGIN_ROOT}/shared/pr-review/references/stacked-pr-review.md` and apply its orchestrator rules in Steps 7, 8, and 11.

Read `references/ui-relevance-heuristics.md`, then filter for UI-relevant files using this contract marker: UI relevance path contract: `ui-relevance-path-contract-v1`.

A file is UI-relevant when it matches any of these categories:

- **Components**: `*.tsx`, `*.jsx`, `*.vue`, `*.svelte`, `*.astro`, `*.mdx`, `*.component.ts`, `*.component.html`
- **Templates**: `*.html`, `*.htm`, `*.hbs`, `*.ejs`, `*.pug`
- **Styles**: `*.css`, `*.scss`, `*.sass`, `*.less`, `*.styl`, `*.styled.ts`, `*.styled.js`, `*.module.css`, `*.module.scss`
- **Configuration**: `tailwind.config.*`, `theme.*`, files under `design-tokens/`
- **View and route directories**: files under `pages/`, `views/`, `screens/`, `routes/`, or `app/`
- **UI component directories**: files under `component/`, `components/`, `ui/`, `widgets/`, `layouts/`, or `templates/`
- **Style directories**: files under `styles/` or `css/`
- **Static asset directories**: image or SVG files under `public/`, `static/`, or `assets/` (`*.svg`, `*.png`, `*.jpg`, `*.jpeg`, `*.gif`, `*.webp`, `*.avif`, `*.ico`)

The `ux`, `visual`, and `a11y` categories audit the UI-relevant files only. The `product` category audits every file in `CHANGED_FILES`, because permission rules, defaults, and flow logic also change outside UI paths.

After identifying the files in scope, discover any additional nested instruction files that apply to those files (for example `AGENTS.md`, `CLAUDE.md`, `.github/copilot-instructions.md`, markdown instruction files in a nearby `.claude/` directory, or tool-specific equivalents) and merge those constraints into the conventions from Step 2 before launching reviewer agents.

If `CHANGED_FILES` is empty:

```
No changes detected in this branch or local working tree.
Nothing to review.
```

**Action:** Stop.

If no UI-relevant files are found, the `ux`, `visual`, and `a11y` categories have nothing to audit: continue with the product reviewer alone and record this line in the report's `## Coverage Status`:

```
UX, visual, and accessibility review not run: no UI-relevant files matched (changed file types: {types}).
```

If `--categories` also excludes `product`, stop instead:

```
No UI-relevant files detected in this PR or local working tree.

Changed files: {list file types}

No UI/UX changes detected to audit.
```

**Action:** Stop.

### Step 4: Check for Previous Audit

Read `${CLAUDE_PLUGIN_ROOT}/shared/findings/references/finding-lifecycle.md` for finding fields, statuses, and previous-review rules. If a previous `PRODUCT_REVIEW_OVERVIEW.md` was found, apply the local report check under **Product review and copy diff review** before reading it. For file output, apply the same check to the Markdown destination. Parse verified records for Step 9, including entries kept outside the active sections. Capture each ID, location, enclosing block, reviewer category, root cause, severity, status, action taken, and evidence available. Keep the full record for any finding retained in history. Infer missing statuses using the shared Statuses section and apply the legacy severity-filter exception in the producer notes.

### Step 5: Determine Which Agents to Launch

**Launch unless `--categories` excludes `product`:**

- **trackbed:product-reviewer** — product thinking and user flow analysis, over every changed file

**Launch when UI files changed:**

- **trackbed:ux-reviewer** — usability heuristics and interaction states
- **trackbed:visual-reviewer** — visual consistency and responsive design

**Conditionally launch when UI files changed:**

- **trackbed:a11y-auditor** — accessibility (WCAG 2.1 AA)

  Only launch if accessibility is a project requirement:
  1. Search the project instruction files gathered in Steps 2-3 for keywords: `accessibility`, `a11y`, `WCAG`, `aria`, `screen reader`
  2. Check `package.json` for a11y tooling: `eslint-plugin-jsx-a11y`, `axe-core`, `pa11y`, `@axe-core/*`
  3. Check for `.accessibilityrc`, a11y rules in ESLint/Biome config
  4. If **any signal found** → a11y is a requirement, launch the agent
  5. If **no signal found** → skip unless user explicitly passes `--categories a11y` or `--categories all`
  6. When skipped, include in output:
     ```
     Note: A11y audit skipped — no accessibility requirements detected in this project.
     Use `--categories a11y` to run it explicitly.
     ```

**Respect `--categories` filter:**

- If `--categories ux` → only launch trackbed:ux-reviewer
- If `--categories a11y` → launch trackbed:a11y-auditor regardless of detection
- If `--categories product,visual` → launch trackbed:product-reviewer and trackbed:visual-reviewer
- If `--categories all` → launch all 4 agents (a11y included regardless of detection)
- If no `--categories` flag → launch every agent the groups above select

After applying the filter, drop `ux`, `visual`, and `a11y` when Step 3 found no UI-relevant files.

### Step 6: Detect Browser Automation (If URL Provided)

Track where the visual evidence comes from in `VISUAL_SOURCE`: `provided` for an `http` argument, `detected` for a detector URL, `entered by user` for a URL the user typed in this step. Whenever this step clears `app_url`, record the reason as `VISUAL_SKIP_REASON` for the report.

If `app_url` was provided and `CONDUCTOR_IS_LOCAL` is `0`, emit `Warning: Conductor cloud workspace detected (no browser MCP); continuing in code-only mode. Confirm with /trackbed:setup.`, clear `app_url`, and continue directly to Step 7 without detecting browser automation.

If `app_url` was provided:

0. If `app_url` is `auto`, resolve it with the shared dev-server detector before checking browser automation:

   ```bash
   if ${CLAUDE_PLUGIN_ROOT}/scripts/dev-server/detect-url.sh auto --check-owner; then
     :
   else
     printf '%s\n' "__DETECTOR_UNAVAILABLE__"
   fi
   ```

   - `http://...` or `https://...` — replace `app_url` with the resolved URL. In an interactive session, ask the user to confirm it before use, offering to enter another URL or to continue in code-only mode; if non-interactive, use it.
   - `__MULTIPLE_URLS__` — list candidates and ask the user to choose one; if non-interactive, clear `app_url`, warn, and continue in code-only mode.
   - `__NO_RUNNING_SERVER__` — in an interactive session, say that no dev server answered and ask the user for this checkout's dev-server URL or to continue in code-only mode; if non-interactive, clear `app_url`, warn, and continue in code-only mode.
   - `__FOREIGN_SERVER__` — another Git checkout serves every server found, so screenshots would show code that is not on this branch. List each URL with the directory that serves it and ask the user whether to use one, replacing `app_url` with the chosen URL; if non-interactive, clear `app_url`, warn, and continue in code-only mode.
   - `__UNCONFIRMED_OWNER__` — replace `app_url` with the URL on the next line; the report marks it `serving checkout unconfirmed` (Step 7). In an interactive session, confirm it with the user as for a resolved URL, saying that its serving checkout is unknown.
   - `__DETECTOR_UNAVAILABLE__` — ask the user for the dev-server URL; if non-interactive, clear `app_url`, warn that the shared detector is unavailable, and continue in code-only mode.

   Accept a URL the user enters only when it starts with `http://` or `https://`.

1. Check for available browser MCP tools in the priority order `trackbed:browse` uses for the target. For a local `app_url` (`localhost`, `127.0.0.1`, or `[::1]`), that order prefers providers that run their own browser profile:
   - `mcp__chrome-devtools__*` tools, then `mcp__playwright__*` tools, then `mcp__claude-in-chrome__*` tools for a local `app_url`
   - `mcp__claude-in-chrome__*` tools, then `mcp__chrome-devtools__*` tools, then `mcp__playwright__*` tools otherwise
2. If found → pass `app_url` and browser MCP type to agents so they can take screenshots
3. If none found, clear `app_url` and warn:

   ```
   Warning: No browser automation MCP detected. Using code-only analysis.

   For visual review, install one of:
     - Claude in Chrome extension (recommended)
     - Chrome DevTools MCP
     - Playwright MCP
   ```

   Continue in code-only mode.

### Step 7: Launch Agents

For each applicable agent, launch the reviewer using the platform's agent-invocation primitive with:

- The resolved `BASE_BRANCH`, `BASE_REF`, and `MERGE_BASE` from Step 3, so agents use the correct diff scope
- Project conventions extracted from the project instruction files (explicitly mention stack requirements like Tailwind or Material Design 3 when present)
- The reviewer's file scope from Step 3: the UI-relevant changed files, or every changed file for the product reviewer
- For the product reviewer, the reviewer brief from `references/product-lens.md`, verbatim
- Committed PR diff: `git diff "$MERGE_BASE"...HEAD` (using the base resolved in Step 3)
- Staged local diff: `git diff --cached`
- Unstaged local diff: `git diff`
- Untracked files: decoded repository-relative paths and full file contents. Before launching reviewers, the orchestrator runs `review_untracked_paths "$CHANGED_FILES"` in its shell with the sourced scope helper, captures the output and requires success, then decodes NUL records as raw repository-relative names (never shell command substitution or line splitting) and reads each listed file. Pass the resulting paths and contents to agents, not the helper command. The helper omits files outside the collected scope, such as a visual report page
- The `app_url` and browser MCP type (if visual mode), plus the instruction to end its output with `Browser evidence: yes` when it inspected `app_url` in the browser, or `Browser evidence: no`
- When `STACK_CONTEXT` reports `stacked`: the stack context JSON and the `Reviewer rules` section of the stacked Pull Request reference
- No report threshold: each agent reports every finding with its confidence, and Step 8 applies the threshold

Read `references/shared-working-tree.md` and instruct every reviewer that it is **read-only**. Every reviewer in this audit reads the same working tree, which usually holds uncommitted work, so a file one reviewer edits becomes false evidence for the others and produces fabricated findings that cite real files and real lines. No reviewer may create, edit, delete, move, or rename files, mutate git state, or run a command that rewrites files as a side effect, including formatters, `--fix` linters, codemods, dependency installs, and test runners that update snapshots or golden files. In visual mode, browser evidence stays read-only: never save a screenshot, recording, or trace into the repository working tree. Recommended code changes belong in the finding text; applying them is `/trackbed:pr:resolve-review`'s job.

Capture the pre-launch working-tree manifest before any reviewer starts:

```bash
TREE_MANIFEST_BEFORE=$(mktemp "${TMPDIR:-/tmp}/review-tree.XXXXXX") || {
  echo "Could not create temporary tree-manifest file; stop." >&2
  exit 1
}
"${CLAUDE_PLUGIN_ROOT}/scripts/review-tree-fingerprint.sh" > "$TREE_MANIFEST_BEFORE" || {
  rm -f "$TREE_MANIFEST_BEFORE"
  echo "Working-tree manifest capture failed; see the message above and stop." >&2
  exit 1
}
```

**Sequential (default):** Launch agents one at a time. Easier to read and act on.

**Parallel (if user passes `--parallel`):** Launch all agents simultaneously. Faster but results come back together. Parallel reviewers share one working tree; the read-only mandate above is what keeps their evidence independent.

**Working-tree integrity check.** After every reviewer has returned, before relevance validation, re-capture the manifest and compare:

```bash
TREE_MANIFEST_AFTER=$(mktemp "${TMPDIR:-/tmp}/review-tree.XXXXXX") || {
  echo "Could not create temporary tree-manifest file; stop." >&2
  exit 1
}
"${CLAUDE_PLUGIN_ROOT}/scripts/review-tree-fingerprint.sh" > "$TREE_MANIFEST_AFTER" || {
  rm -f "$TREE_MANIFEST_BEFORE" "$TREE_MANIFEST_AFTER"
  echo "Working-tree manifest re-capture failed; see the message above and stop." >&2
  exit 1
}
diff "$TREE_MANIFEST_BEFORE" "$TREE_MANIFEST_AFTER"
```

Parse both manifests using the record contract in `references/shared-working-tree.md`. Compare the `@head` metadata records before deriving `MUTATED_PATHS`. If the commits differ, discard the complete finding batch, stop without writing `PRODUCT_REVIEW_OVERVIEW.md`, and require a fresh scope capture and audit; do not attribute an unknown concurrent commit or branch switch to a reviewer. Only when the commits match may you compare the remaining path records. An empty path-record `diff` means the tree is intact; continue. Any path-record difference means a reviewer mutated the shared tree: collect those differing paths as `MUTATED_PATHS` and apply the mutation handling in `references/shared-working-tree.md` — re-verify every finding citing a mutated path against the text now on disk, drop the ones that no longer reproduce, report the paths in `## Coverage Status`, and never revert or clean them. If `MUTATED_PATHS` covers most of the audited scope, stop without writing `PRODUCT_REVIEW_OVERVIEW.md` and report the mutation instead.

**Mode field:** Set `Mode` to `Visual + Code` only when at least one reviewer that completed reports `Browser evidence: yes`; otherwise set `Code-only`, even when an `app_url` was requested. Fill the report's `Visual evidence` field with `app_url` and `VISUAL_SOURCE`, adding `serving checkout unconfirmed` after an `__UNCONFIRMED_OWNER__` result, or `served from <checkout root>` when the user chose a `__FOREIGN_SERVER__` URL. When no reviewer captured browser evidence, write `none` with `VISUAL_SKIP_REASON`, `no app URL requested`, or `reviewers captured no browser evidence`.

**Agent failure handling.** If a selected reviewer agent is unavailable, times out, or returns output that cannot be parsed as findings, record the failed agent name and what was attempted. Continue only if at least one selected reviewer succeeded, and include a degraded-coverage banner in the final report: `Coverage degraded: <agent names> failed; findings below exclude <categories>.` If all selected reviewers fail, or if the relevance validator fails, stop without writing `PRODUCT_REVIEW_OVERVIEW.md`. Do not fabricate findings or present a partial audit as complete.

### Step 8: Validate Relevance

After collecting findings from all agents:

- Drop findings whose confidence is below `custom_threshold`, or below the category default when no threshold was given (a11y 90; ux, product, and visual 70)
- Launch **trackbed:pr-relevance-validator** with the remaining findings, the resolved `BASE_BRANCH`, `BASE_REF`, and `MERGE_BASE`, and `STACK_CONTEXT` when it reports `stacked`
- Cross-reference each finding against the full audit scope (PR diff + staged/unstaged/untracked local changes)
- Filter pre-existing issues and out-of-scope problems
- Return only findings caused by this combined scope

### Step 9: Apply Previous Review Context

Apply the shared Previous-review rules and product review's producer notes to the validated findings and the prior records from Step 4. Revalidate unmatched prior findings within the current categories, scope, and confidence thresholds.

- Keep settled findings out of the active sections. Retain prior records in `Previous Review Context` only when their IDs are absent from the active and previously addressed sections.
- List addressed matches under `Filtered (Previously Addressed)` and report the shared counts in `Previous Review Context`.

### Step 10: Aggregate Results

Preserve matching finding IDs. Assign new findings the next unused `PROD-NNN` numbers in report order above all IDs from Step 4 and the last number recorded in `Previous Review Context`. Start at `PROD-001` on the first run. Set `Resolution status: open` on active findings.

After validation and filtering, organize findings:

- **Critical Product Issues** (must fix before merge) — only validated findings
- **Important Product Issues** (should fix) — only validated findings
- **Product Suggestions** (nice to have) — only validated findings
- **Open Questions** (need product owner input) and **Assumptions Used** (what the product reviewer inferred from incomplete context) — only when the product reviewer ran
- **Product Strengths** (what's well-done)
- **Filtered** (pre-existing or out-of-scope) — shown separately
- **Previously Addressed** — shown separately

### Step 11: Write Findings or Reply Inline

If `INLINE_MODE=true`:

- Reply with the full audit inline using the report format from `assets/product-review-report-format.md`
- Do **not** create or update `PRODUCT_REVIEW_OVERVIEW.md`

Otherwise, write to `PRODUCT_REVIEW_OVERVIEW.md` in `REPORT_DIR` using the report format from `assets/product-review-report-format.md`. Include every section even if empty (with count of 0), except those the format marks as omittable.

In both modes, add the stacked Pull Request reference's `Stack:` line under the report title when the stack context is `stacked` or `unknown`.

When file output is used, `PRODUCT_REVIEW_OVERVIEW.md` is a working artifact — it should NOT be committed. It is intended to be cleaned up by `/trackbed:workflow:cleanup-artifacts` when that skill is installed.

### Post Conductor Diff Comments (When Available)

After the canonical audit succeeds, when `CONDUCTOR_WORKSPACE_ID` is set, handle the optional projection for Team Mode, inline output, and file output. If `DIFF_COMMENTS=true` and `mcp__conductor__DiffComment` is already present in the current tool set, apply `references/conductor-diff-comments.md` using the identities preserved during aggregation. Otherwise report `Diff comments posted: 0 (skipped 0 already present)` and `Diff comment projection: skipped — disabled by --no-diff-comments` or `Diff comment projection: skipped — DiffComment unavailable`, as applicable.

### Write the Visual Report (`--visual`)

When `VISUAL_REPORT=true`, add `PRODUCT_REVIEW_OVERVIEW.html` beside the written `PRODUCT_REVIEW_OVERVIEW.md`, after standard file output and after Team Mode writes its aggregated audit. Synced visual report contract (keep aligned across report producers): only the user's own `--visual` in this invocation turns the page on, so never add the flag for a skill this one delegates to; the Markdown output is finished first and stays the record every other skill reads; then read `${CLAUDE_PLUGIN_ROOT}/shared/visual/references/visual-report.md` and follow it to hand-write one interactive HTML page beside that output, in the shape and from the template named below, finalize it with `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/visual-report.py" <page>`, and include `Visual report: <absolute path>` in the run's closing output. Shape: `findings`, from the template `${CLAUDE_PLUGIN_ROOT}/shared/visual/assets/report-findings.html`. Its reader is the branch's author, deciding which product, usability, visual, and accessibility problems to fix before release. Follow-up command for the page: `/trackbed:pr:resolve-review`.

**Decision document.** Synced decision document handoff (keep aligned across report producers): when the user asks for a decision document, a walkthrough with options and recommendations, or a place to record their choices, finish this skill's own output first and then invoke `trackbed:visual:decisions` with that output's path; never invoke it unasked, never write that page yourself, and never act on a recorded choice without a new request.

### Step 12: Provide Action Plan

If Critical or Important issues found, suggest running `/trackbed:pr:resolve-review` to address them.
