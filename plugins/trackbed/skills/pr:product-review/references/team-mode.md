# Team-Based Product Review

Read and apply `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.6.1/shared/pr-review/references/model-selection.md` before creating the team. Reuse the standard workflow's selected reviewer model for every teammate and later validation spawn. Preserve `SUBAGENT_MODEL_OVERRIDE` from startup parsing; do not reset it because `--subagent-model` was already removed from the team arguments.

Run the product review using multi-agent execution. Each reviewer runs with its own context window and can cross-validate findings with other reviewers.

This reference is loaded by `$trackbed:pr:product-review --team`; assume `--team` has already been removed from `$ARGUMENTS`.

**Arguments:** "$ARGUMENTS"

## Prerequisites

This skill requires multi-agent execution.

- **Claude Code:** Agent Teams must be enabled (`CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS`).
- **Codex:** run in a Codex runtime with `multi_agent` enabled.

If multi-agent execution is not available, print:

```
Multi-agent execution is not enabled. Run $trackbed:pr:product-review instead.
Claude Code: add CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1 to settings.json.
Codex: use a runtime with `multi_agent` enabled (for example, Conductor Codex runtime).
```

Then stop.

## Workflow

### Step 1: Determine Review Scope

Same as `$trackbed:pr:product-review` Steps 1-6:

1. Parse arguments: `app_url` (starts with `http`), `--categories` filter, `--threshold N`, `--base <ref>` override, and optional `--inline` output mode
   - No `parallel` argument — team version is inherently parallel
2. Load project review conventions from the project's instruction files (`AGENTS.md`, `CLAUDE.md`, or equivalents) and the UI code, plus the product conventions in `references/product-lens.md` unless `--categories` excludes `product`
3. Resolve base branch using shared base precedence (explicit `--base` → stack base of a gh-stack layer that has no open Pull Request or needs a restack → PR target branch → repository/Conductor base → remote default fallback) and keep `STACK_CONTEXT`. See `$trackbed:pr:product-review` Step 3 for full logic.
4. Identify UI-relevant changed files via git diff (committed using resolved base, staged, unstaged, untracked), and keep the full changed-file list as the product reviewer's scope
5. Read the previous review context using Step 4 in `SKILL.md`
6. Determine which agents to launch (same logic: always product, ux and visual when UI files changed, conditionally a11y)
7. If `app_url` is provided, capture `BROWSER_EVIDENCE` as in the base skill's Step 6 before spawning teammates

If no UI-relevant files found, apply the base skill's Step 3 rule: continue with the product reviewer alone, or stop with the same message as the base skill when `--categories` also excludes `product`.

### Step 2: Spawn Review Agents

Create a multi-agent review session named `pr-product-review` and use **delegate mode** (coordination only, no implementation).

- **Claude Code:** create an Agent Team.
- **Codex:** launch equivalent parallel review agents via multi-agent mode.

Pass the shared working-tree reference's `Reviewer rules` to every teammate verbatim.

Before creating the team, follow `Capture the baseline` in the shared working-tree reference.

Spawn teammates based on applicable review categories. Each teammate receives:

- The resolved `BASE_BRANCH`, `BASE_REF`, and `MERGE_BASE` from Step 1 and the git diff commands to run (`git diff "$MERGE_BASE"...HEAD`, `git diff --cached`, `git diff`)
- When `STACK_CONTEXT` reports `stacked`, the stack context JSON and the `Reviewer rules` section of the stacked Pull Request reference that `$trackbed:pr:product-review` Step 3 loads
- Untracked files: decoded repository-relative paths and full file contents. Before launching reviewers, the orchestrator runs `review_untracked_paths "$CHANGED_FILES"` in its shell with the sourced scope helper, captures the output and requires success, then decodes NUL records as raw repository-relative names (never shell command substitution or line splitting) and reads each listed file. Pass the resulting paths and contents to agents, not the helper command. The helper omits files outside the collected scope, such as a visual report page
- The teammate's file scope: the UI-relevant changed files, or every changed file for the product reviewer
- For the product reviewer, the reviewer brief from `references/product-lens.md`, verbatim
- Project conventions extracted from the project instruction files (explicitly mention stack requirements like Tailwind or Material Design 3 when present)
- If `app_url` is still set: the URL, `BROWSER_EVIDENCE`, and the base skill's Step 7 instructions for reading and reporting that evidence
- Instructions to **message other teammates** when they find cross-cutting product or UX issues

Use the same agent-selection logic as `$trackbed:pr:product-review` Step 5 (always-launch set, conditional a11y detection, and `--categories` filter) — substitute "spawn the teammate" for "launch the agent". Mission files: $trackbed:ux-reviewer skill, $trackbed:product-reviewer skill, $trackbed:visual-reviewer skill, and $trackbed:a11y-auditor skill.

### Step 3: Create and Assign Tasks

Create tasks in the shared task list:

**Phase 1 tasks (parallel):**

- One task per reviewer: "Audit [category] in PR changes"
- Assign each task to its corresponding teammate

**Phase 2 task (blocked on all Phase 1 tasks):**

- "Validate finding relevance against full audit scope" -- the coordinator prepares this task before spawning the validator
- Once all Phase 1 tasks finish, collect their findings and perform the working-tree integrity check in Step 5 before starting the validator. Abandon the audit if that check requires it.
- Before the validator starts, drop findings below the report threshold with the same rule as `$trackbed:pr:product-review` Step 8, then spawn a **relevance-validator** teammate with only the remaining findings
- Mission from $trackbed:pr-relevance-validator skill
- Pass the resolved `BASE_BRANCH`, `BASE_REF`, and `MERGE_BASE` from Step 1 so relevance validation uses the same PR base, plus `STACK_CONTEXT` when it reports `stacked`
- Cross-references all findings against the full audit scope (PR diff + staged/unstaged/untracked local changes)
- Filters pre-existing and out-of-scope issues

### Step 4: Monitor and Facilitate

While teammates work:

- Monitor task progress via the platform's task-listing primitive
- Relay any questions teammates have about the codebase or PR context
- If a teammate gets stuck, provide additional context or redirect
- If a selected reviewer teammate is unavailable, times out, or returns output that cannot be parsed as findings, record the teammate name, category, and what was attempted. Continue only if at least one selected reviewer succeeded, and include the `## Coverage Status` degraded-coverage banner in the final report. If all selected reviewers fail, or if the relevance validator fails, stop without writing `PRODUCT_REVIEW_OVERVIEW.md`. Do not fabricate findings or present a partial team audit as complete.

### Step 5: Collect and Aggregate Results

Follow `Compare with the baseline` in the shared working-tree reference after Phase 1 and before starting the relevance validator, as directed in Step 3. Repeat the **working-tree integrity check** after all tasks complete to cover the validator’s task window. Use the same baseline for both checks.

Then aggregate:

1. Apply the relevance-validator's filtering
2. Apply previous review context using Step 9 in `SKILL.md`
3. Preserve and assign finding IDs and statuses using Step 10 in `SKILL.md`

### Step 6: Write PRODUCT_REVIEW_OVERVIEW.md or Reply Inline

Write the report as described in Step 11 of `SKILL.md`, using `assets/product-review-report-format.md`.

In both modes, set `Mode` and `Visual evidence` by the base skill's Step 7 Mode field rule, from the teammates' `Browser evidence` lines. When the tree changed, report `Working tree mutated during audit:` in `Coverage Status` using the standard format.

- Use `# Product Review Summary (Team Review)` as the title.
- Insert `## Team` before `Relevance Filter` with the reviewer count and the validated and filtered counts.
- Insert `## Cross-Review Notes` before `Filtered (Pre-existing/Out-of-scope)` with disputes and cross-validation results.

### Step 7: Cleanup

1. Shut down all review agents
2. Clean up the multi-agent session

## Usage Examples

```
$trackbed:pr:product-review --team
# Full team review with all applicable reviewers

$trackbed:pr:product-review --team http://localhost:3000
# Team review with visual mode

$trackbed:pr:product-review --team --categories ux,product
# Team audit focused on specific categories

$trackbed:pr:product-review --team --categories a11y
# Accessibility only (runs regardless of project detection)

$trackbed:pr:product-review --team http://localhost:4200 --categories ux,visual --threshold 85
# Combined: visual mode, specific categories, custom threshold

$trackbed:pr:product-review --team --inline
# Team audit that replies inline instead of writing PRODUCT_REVIEW_OVERVIEW.md
```

## When to Use This vs `$trackbed:pr:product-review`

Use **this mode** when:

- The PR is large or touches many UI areas
- You want reviewers to cross-validate each other's findings
- You want higher-quality findings with fewer false positives
- The PR has product, UX, and accessibility concerns benefiting from multiple perspectives

Use **standard `$trackbed:pr:product-review`** when:

- The PR is small or focused
- You want faster, lower-cost review
- You only need one or two review categories
