---
name: linear:issue-implement
description: "Requires Linear MCP. Implement one Linear issue: branch setup, reference mapping, planning, coding, fast verification. Use when asked or when trackbed:linear:issue-to-pr delegates its guarded --auto phase."
argument-hint: <ISSUE-ID> [--auto] [--set-in-progress]
disable-model-invocation: false
user-invocable: true
---

# Implement Linear Issue

Implement one Linear issue on its verified branch. Plan before editing and tie each completion claim to evidence. Local SIW work must be transferred to Linear first.

### Model Invocation Contract

- Invoke automatically only as the exact child of `trackbed:linear:issue-to-pr` when that parent has completed its read-only branch, Pull Request, remote-absence, and Linear-state gates and passes `{issue-id} --auto --set-in-progress` with its validated status handoff (or `{issue-id} --auto --resume-current-branch` with its validated resume handoff, which never transitions Linear).
- That parent may run this invocation in a delegated agent with the selected implementation model and reasoning effort and the same validated handoff.
- No other parent workflow is authorized by this model-invocation exception. Model invocation changes routing only; retain the issue lookup, status-transition, reference mapping, planning, ambiguity, branch, scope, and verification gates, and never invent the parent-owned resume or status handoff.
- A model caller may pass `--set-in-progress` only as that exact gated parent, only with the complete status handoff it resolved, and never alongside `--resume-current-branch`. Only a direct user invocation may supply `--set-in-progress` without a handoff, and it then answers this skill's own confirmation for a non-backlog issue.

**Prerequisite:** Requires the Linear MCP server. For work prepared through SIW, run `trackbed:siw:transfer-to-linear` first and invoke this skill with the resulting Linear issue identifier.

Parse `$ARGUMENTS` before Step 1. If `--auto` is present, set `AUTO_MODE=true` and remove the flag before extracting the Linear issue id. `--auto` skips plan and approach confirmation when the technical path is clear, then chooses Autonomous Implementation. It does not bypass dirty-worktree handling, branch verification, missing Linear metadata, or genuinely blocking product/technical ambiguities. Accept the internal `--resume-current-branch` flag only when `AUTO_MODE=true` and the invoking `trackbed:linear:issue-to-pr --continue` workflow supplies its validated issue ID, exact branch, base commit, entry `HEAD`, remote-absence proof, committed paths, and dirty paths as a parent-owned resume handoff. Set `RESUME_CURRENT_BRANCH=true` and remove the flag before issue-ID extraction. Reject direct, incomplete, mismatched, or duplicate use; this internal adapter is not a standalone dirty-tree bypass.

If `--set-in-progress` is present, set `SET_IN_PROGRESS=true` and remove the flag before issue-ID extraction. It is explicit authorization to move the issue to its team's resolved `started` status in Step 1.5 before any branch or code work, and it authorizes no other Linear write. Reject a duplicate `--set-in-progress`, and reject it together with `--resume-current-branch` because a resumed issue is already started. Default `SET_IN_PROGRESS=false`, which leaves every Linear workflow status untouched.

**Interaction contract.** With `AUTO_MODE=true`, keep the issue analysis, exploration and plan as working context. Continue directly from a clear plan to Autonomous Implementation. Still identify the issue before mutation, verify the branch, honor the status gate and ask about genuine blockers. In a delegated run, relay decisions through the parent and return one implementation handoff, not a series of user reports. Otherwise use the interactive checkpoints below.

## Step 1: Parse Arguments, Fetch Issue, and Apply the Authorized Status Transition

### 1.1 Extract Issue ID from Arguments

`$ARGUMENTS` contains the issue ID provided by the user.

**Validation:**

- Pattern: `{TEAM}-{number}` where TEAM is any alphanumeric prefix
- Case-insensitive (convert to uppercase for display)
- Examples: `wan-123` -> `WAN-123`, `abc-456` -> `ABC-456`

**If no argument provided or invalid format:**

```
Error: Please provide a Linear issue ID.

Usage: $trackbed:linear:issue-implement <ISSUE-ID>
Example: $trackbed:linear:issue-implement ABC-123

The issue ID should be in the format TEAM-NUMBER (e.g., WAN-521, HEA-456).
```

**Action:** Abort.

### 1.2 Fetch Issue Details

Read `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/shared/linear/references/mcp-operations.md` before the first Linear call; it matches the operations named in this skill to the connected tools. Then fetch complete issue details. `{ISSUE_ID}` is the human-readable identifier from `$ARGUMENTS` (e.g. `WAN-123`), which `get_issue` accepts directly:

```
Claude Code: mcp__linear__get_issue with id: {ISSUE_ID}, includeRelations: true
Codex: get_issue with id: {ISSUE_ID}, includeRelations: true
```

**If Linear MCP operations appear unavailable**, follow "Linear MCP operations unavailable" in `references/error-handling.md` before concluding the server is not connected: load the Linear tools through the host's tool discovery and make one real call first. Never continue without issue data.

**Capture from issue response:**

- `id` - Linear issue UUID. Use this (referred to below as `{issueUuid}`) for any later call that needs the UUID rather than the identifier.
- `identifier` - Human-readable ID (e.g., WAN-123)
- `title` - Issue title
- `description` - Full issue description (markdown)
- `state` - Current state (Backlog, In Progress, etc.)
- `labels` - Associated labels
- `branchName` (`gitBranchName` in the newer tool catalog) - Linear's recommended branch name, used by Step 2
- `url` - Link to issue in Linear
- `project` - Associated project
- `priority` - Issue priority
- Issue relationships - blocking, blocked by, related, duplicate, parent, or child issues when returned
- Linked resources - attachments, links, documents, or other assets when returned

**Show the issue before changing anything.** As soon as the fetch succeeds, display `Linear issue: {identifier} — {title}`. Do this before the Step 1.5 status write and before any Step 2 branch change, so a mistyped issue ID is visible before Linear or the repository changes.

### 1.3 Handle Missing Issue

**If issue not found:**

```
Error: Linear issue {ISSUE_ID} not found.

Please verify:
  - The issue ID is correct (format: TEAM-123)
  - You have access to the issue's team
  - The issue exists in Linear

Try again with $trackbed:linear:issue-implement <correct-issue-id>
```

**Action:** Abort.

### 1.4 Check Prerequisites Before Any Change

Fetch the comments with the captured `{issueUuid}`:

```
Claude Code: mcp__linear__list_comments with issueId: {issueUuid}
Codex: list_comments with issueId: {issueUuid}
```

Read `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/shared/linear/references/agent-readiness.md` and assess startability from the live description, relations, comments and any reference they name as a prerequisite. Continue only when the issue is `ready-to-start`. Otherwise stop before the status transition and branch setup, and report each unmet or unverified prerequisite and what would settle it. This check runs in every mode, including delegated and resumed runs.

### 1.5 Apply the Authorized Status Transition

When `SET_IN_PROGRESS=false`, skip this section entirely: set `{transition-outcome}` to `not requested (--set-in-progress was not supplied)`, make no Linear write, never read or resolve a workflow status, and proceed to Step 2.

When `SET_IN_PROGRESS=true`, read `references/status-transition.md` and follow it completely before Step 2. It owns authorization, immutable-ID-first state resolution, target `started` status resolution, the non-backlog confirmation, the pre-write race close, the status-only write, and the read-back verification. No other step in this skill writes to Linear.

Complete it here, before branch setup, so a declined confirmation or failed write stops the run without having created a branch or touched the worktree. Record `{transition-outcome}` for Step 8's output and for a delegating parent's report.

## Step 2: Branch Setup

Complete this step before any other step, so issue parsing, planning, and every edit happen on the issue branch. Only the Step 1.4 prerequisite check and the Step 1.5 status transition may precede it, because neither touches Linear rather than the repository; a declined or failed transition stops the run before this step rather than creating a branch.

Read `references/branch-setup.md` and follow it completely. Extract or generate `branchName`, handle dirty-worktree state, resolve the base with `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/scripts/lib/resolve-base.sh`, create or switch to the branch, verify `git branch --show-current` matches, and display the branch confirmation. Only after this confirmation may you proceed to Step 3.

---

## Step 3: Parse and Present Issue Context

### 3.1 Review Issue Comments

Use the comments fetched in Step 1.4 as additional context.

### 3.2 Map Referenced Linear Context

Build a `REFERENCE_MAP` from the issue response, issue description, and comments before planning. Include:

- Other Linear issues from relationship fields and inline issue keys.
- Linear documents from document fields, Linear doc URLs, or stable doc slugs/IDs.
- Attachments, screenshots, Figma links, external docs, or other assets that may affect implementation.

For each referenced Linear issue, fetch accessible details with `get_issue`/`mcp__linear__get_issue` using `includeRelations: true`. For each referenced Linear document, fetch accessible details with `get_document`/`mcp__linear__get_document` when a stable ID or slug is available. Do not guess document IDs from vague titles.

For every reference, record: `reference`, `type`, `source location`, `access result`, and `implementation relevance`. If a referenced document or asset cannot be opened because of missing permissions, unavailable tools, unsupported file type, expired URL, or missing ID/slug, keep it in `REFERENCE_MAP` as inaccessible. Disclose it in the interactive summary or automatic handoff; raise blocking gaps before implementation. Do not silently ignore inaccessible referenced context.

### 3.3 Parse Issue Description

Extract the following from the description and `REFERENCE_MAP`.

- **Requirements:** include lists, tasks, user stories and explicit requirements.
- **Acceptance Criteria:** collect explicit criteria, "Done when..." statements and verification checkpoints. Separate objective checks from any decision reserved for the owner.
- **Technical Notes:** capture implementation hints, API specifications, database changes and related files or components.
- **Referenced Context:** identify related Linear issues and documents, details that change requirements, dependencies or sequencing, and inaccessible documents or assets requiring follow-up.

### 3.4 Recheck prerequisites and identify owner review

Apply the shared contract read in Step 1.4. Stop before implementation if the mapped references reveal an unmet or unverified prerequisite that Step 1.4 could not see. On fresh and resumed runs, identify any issue-specific owner review even without a selection handoff. Compare any supplied Owner review line with the live evidence for this issue. Resolve missing or conflicting details as blockers in Step 5, never as permission to proceed.

Carry the Owner review line into the plan and every handoff. Schedule the objective checks and review evidence before the pause point. A decision about what to build belongs in Step 5. Acceptance of finished work waits until Step 7.

### 3.5 Issue summary

Only in interactive mode, summarize the requirements, acceptance criteria and linked context that changes them, including inaccessible references. Do not echo the issue description.

## Step 4: Codebase Exploration (PLANNING PHASE)

### 4.1 Exploration Steps

Scale these steps to the issue. For a small, well-specified change, the closest existing pattern and its tests can be enough; dispatch the exploration subagent in step 3 when the change spans modules or the issue names no concrete area.

Resolve `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/shared/implementation/references/context-preparation.md` as `{context-preparation-reference}`, then read it for the preparation checklist. Reuse relevant context already loaded.

1. **Use the reference map as research input:**
   - Incorporate accessible related issues and Linear documents into the feature description and implementation constraints
   - Treat inaccessible referenced documents/assets as explicit research gaps
   - Map dependencies or sequencing implied by related issues before choosing files to edit

2. **Search for similar features/patterns:**
   - Use the available code-search tools (e.g. Glob and Grep) to find related code
   - Look for existing implementations of similar functionality
   - Identify relevant modules, services, or components

3. **Only for cross-module or unlocated work**, dispatch a codebase-exploration subagent (or search directly if unavailable):

   Pass `{context-preparation-reference}` as a resolved path and include relevant context already loaded. Ask it to read that reference, find existing implementations related to {feature description from issue plus accessible reference context}, and identify the relevant files, patterns, and conventions used in this codebase. In Claude Code this is the `Explore` agent using a subagent when available; otherwise in the main thread.

4. **Identify key files and patterns:**
   - List files that will likely need modification
   - Note existing patterns to follow
   - Find test patterns for similar features

### 4.2 Present Findings

Only in interactive mode, present the Codebase Exploration Results from `references/display-templates.md`.

---

## Step 5: Upfront Questions (PLANNING PHASE)

Resolve what you can from the issue and code before asking.

### 5.1 Identify Ambiguities

Review the issue and exploration results to identify:

- Unclear requirements or acceptance criteria
- Multiple valid technical approaches
- Scope boundaries (what's in/out)
- Dependencies on other work
- Testing expectations
- Referenced documents or assets that could not be accessed and might change implementation

### 5.2 Ask Clarifying Questions

Collect every question that blocks implementation before asking any of them. In `AUTO_MODE`, first choose conservative defaults when the codebase and issue text clearly support them: prefer the smallest in-scope implementation, prefer the existing local pattern with the strongest precedent, and prefer the narrowest test set that covers the acceptance criteria. If an ambiguity would change product scope, data model, security posture, public API, or user-visible behavior, ask even in `AUTO_MODE`.

If none remain, go to 5.3 without loading question templates. When delegated to an agent, return the complete request to the parent instead of opening a dialog.

Ask the remaining questions together in one decision request: read `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/shared/implementation/references/decision-request.md` and follow it for this request, with the issue identifier as the work item. When there are several, number each one (`Decision 1 of 3`). Give each question the evidence that changes the choice and options that say what each one causes, with the recommended option first and marked `(recommended)`. In the host's question dialog, send every question in one call; when they do not fit in one call, send the request as one message instead. Never wait for one answer before asking the next question. Ask again only about a question that an answer raised.

Read example questions from `references/question-examples.md` when composing the request.

### 5.3 Create Technical Plan

Read the technical plan template from `assets/technical-plan.md` and populate it based on the gathered context and user answers.

Choose the approach by considering user experience (UX: clear, reliable task completion), developer experience (DX: understanding, maintenance, testing, and debugging), and agent experience (AX: context discovery, predictable execution, recovery, and verification). Prefer improvements across all three within the issue's scope; unchanged or inapplicable dimensions are acceptable. Preserve established behavior and contracts outside the intended change, make intentional changes and material tradeoffs explicit in the plan, and name relevant regression checks. This principle does not expand the issue or bypass the ambiguity handling above.

When `RESUME_CURRENT_BRANCH=true`, reconcile every committed and dirty path in the parent resume handoff against the fetched issue, mapped references, codebase evidence, and this completed technical plan. Require the current branch and entry lineage still to match the handoff, require every entry path to be necessary or already-valid work for the issue, and inspect the existing diff before planning further edits. Stop without modifying, staging, stashing, discarding, or resetting anything if a path is unrelated, ambiguous, missing from the working copy, or incompatible with the chosen approach. Record the accepted entry paths and any autonomous decision needed to finish them for the parent reviewer handoff.

If `AUTO_MODE=true`, once no blocking ambiguity remains, choose **Autonomous Implementation** and go straight to Step 7. Otherwise present the plan and get confirmation before Step 6.

## Step 6: Implementation Approach Selection (interactive only)

Ask the user directly in chat:
Question label: Implementation Approach
Question: How would you like to proceed with implementing this issue?
Suggested options:
- Guided Implementation — I'll create a detailed plan with tasks, then implement step-by-step with verification at each stage. Best for complex features.
- Context Setup Only — I'll set up the branch and create a todo list, but you'll guide the implementation. Best when you know the approach.
- Autonomous Implementation — I'll analyze the codebase, plan, implement, commit as I go, and verify. Check in when done. Best for straightforward tasks.

---

## Step 7: Workflow Execution by Approach

Read the implementation workflow for the selected approach from `references/implementation-workflows.md`. Follow the Guided, Context Setup, or Autonomous workflow selected in Step 5 or 6. Resolve `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/shared/implementation/references/forward-progress.md` as `{forward-progress-reference}`, then read it before applying the convention in that workflow.

For owner review in Guided or Autonomous Implementation, including `--auto`, follow the shared Owner review rules throughout Step 7. Keep the gated action out of the implementation tasks. Run all issue-specific objective checks alongside fast verification. If a check fails or cannot run, report the blocker. Otherwise present the change and evidence using the Step 5.2 decision request format. Neither a finished implementation nor a start confirmation proves acceptance.

In Context Setup Only, list any pause point and checks still to run. While owner review is pending, omit publication commands unless the named action is merging.

---

## Step 8: Success Output

While awaiting owner acceptance of the change, replace success output with the decision request and keep the issue open. Withhold publication suggestions too, unless the named action is merging; then suggest `$trackbed:pr:create` and say that the merge waits for the owner. For a delegated run, return the normal parent handoff with `Owner review: pending`, the Owner review line and the decision request. A pending decision is not an implementation blocker: the parent reviews the change and asks the owner. On resumption, verify the recorded decision covers the current change and rerun checks for requested changes before proceeding. Include the decision source in the handoff when accepted. In delegated runs, report `Owner review: accepted` with its source, or `Owner review: none` without this requirement.

For Autonomous Implementation, return Step 7’s verified results once, including `{transition-outcome}`. For a delegated run this is the parent handoff: include the exact branch, transition proof or continuation, implementation status, accepted resume paths, assumptions and open decisions, inaccessible context and impact, changed files, per-criterion evidence, fast checks with tree ID and remaining blockers. Do not suggest publication or wait for acknowledgment. A blocker is not success.

For Guided or Context Setup Only, use the Success Output template from `references/display-templates.md` and distinguish preparation from completed work.

---

## Important Constraints

### Commit Messages

Bind `{branch-roles-report}` to `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/scripts/resolve-branch-roles.sh` for convention discovery.

Before creating any commit, read `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/shared/git/references/commit-conventions.md` and run its signal block with `{history-ref}` set to `auto`, applying the reference's safe-substitution rule. Resolve the convention once per invocation and reuse it for every commit. When this skill is delegated by `trackbed:linear:issue-to-pr`, use `{issue-id}` as the caller-supplied ticket; otherwise use the reference's normal ticket-source order. Compose the subject and body under that reference, keeping `{issue-id}` in the ticket slot or as its required work label when the convention has no ticket slot. Never add AI/Claude attribution to commits or code.

### Linear Writes

The Step 1.5 status transition is the only Linear write in this skill, and it runs only under `--set-in-progress`. Never change an issue's title, description, labels, assignee, project, or comments, and never transition an issue this invocation was not given.

### Linear Issue Linking

While owner review is pending, use a plain issue reference and avoid closing keywords. Otherwise, when creating commits, **PREFER** including issue reference:

- `WAN-123: Add platform picker guard`
- `Fixes WAN-123`

### Verification Before Completion

**ALWAYS** run verification before claiming completion. Use `trackbed:verify:run --fast`: the project's fast iteration tier covers implementation claims. Do not run the full pre-push or pre-PR sweep here. It runs once before publication: in `trackbed:pr:review-convergence` when `trackbed:linear:issue-to-pr` delegates, otherwise before the user's first push or Pull Request.

### Respect Existing Patterns

**ALWAYS** search for and follow existing patterns in the codebase before implementing.

---

## Error Handling

Read the error handling guidance from `references/error-handling.md`.
