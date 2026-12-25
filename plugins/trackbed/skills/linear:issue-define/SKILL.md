---
name: linear:issue-define
description: Requires the Linear MCP server. Create or improve a Linear issue through guided refinement, agent-ready when possible. Every issue must fit one PR; larger work becomes a parent with one sub-issue per PR. Use --auto to create one from rough input with light clarification and approval instead of the full interview; add --ask to ask every relevant interview question before drafting. Not for implementing Linear issues (use trackbed:linear:issue-implement), multi-bug QA intake (use trackbed:qa:intake), or root-cause bug triage (use trackbed:debug:triage-to-issue).
argument-hint: "[--auto [--ask] [--no-draft-approval]] [--] [issue-id or description and/or file paths for context]"
disable-model-invocation: false
user-invocable: true
---

# Define Linear Issue

Create or improve a Linear issue through interactive refinement. Start from a description to create a new issue, or pass an existing identifier to improve it. File paths supply technical context, and the skill explores the codebase before asking questions. `--auto` is a fast new-issue path with light clarification and the same approval gate, unless a breakdown batch passes `--no-draft-approval`; `--auto --ask` keeps automatic creation routing but asks every relevant interview question first.

## Workflow Boundaries

**This skill ONLY creates or updates Linear issues.**

- **DOES**: interview the user, explore the codebase for context, compose a well-structured issue, create or update it in Linear, and split work that needs more than one PR into a parent issue with one sub-issue per PR.
- **DOES NOT**: write code, implement features, fix bugs, or change the codebase.

**Linear write override**: invoking this skill IS explicit instruction to create or update a Linear issue. When the user approves the draft in Phase 7, perform the write with the Linear `save_issue` operation (Claude Code `mcp__linear__save_issue`; Codex `save_issue`): omit `id` to create, pass `id` to update. An approved split also covers creating its sub-issues. A breakdown batch run with `--no-draft-approval` writes each entry without that approval, as **Structured Breakdown Batch** in `references/auto-create.md` describes. This overrides any global rule requiring separate "explicit instruction" to modify Linear issues.

**Implementation is a separate workflow.** Once the issue URL (or the parent and sub-issue URLs for a split) is returned, stop. The user can invoke `$trackbed:linear:issue-implement` when ready; for a split, on each sub-issue in delivery order, never on the parent.

## Linear Operations

Read `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.6.1/shared/linear/references/mcp-operations.md` before the first Linear call. It matches the operations below, which use the older catalog's names and fields, to the connected tools.

| Need | Operation |
| --- | --- |
| Fetch an issue | `get_issue` with `id` |
| Comments on an issue | `list_comments` with `issueId` |
| Duplicate and related search | `list_issues` with `query` and `team` |
| Sub-issues of a parent | `list_issues` with `parentId` |
| Teams | `list_teams` |
| Labels, projects, cycles for a team | `list_issue_labels`, `list_projects`, `list_cycles` with `team` |
| Create or update | `save_issue` (omit `id` to create; pass `id` to update) |

`save_issue` fields used here: `title`, `description`, `team`, `labels` (replaces the full set), `project`, `priority` (0 none, 1 urgent, 2 high, 3 medium, 4 low), `cycle`, `assignee` (`"me"` allowed), `relatedTo`, `blockedBy`, `blocks`, `duplicateOf`, `parentId`, and on update `patch` in place of `description`. Relation fields are append-only, so re-sending a relation never removes another.

**Prerequisite check:** missing names alone do not mean Linear is disconnected. When no connected tool can do these jobs under that reference, stop and tell the user to connect the Linear MCP server before any interview or lookup.

## Asking Questions

Use `request_user_input` for every interview question, classification prompt, duplicate decision, and draft approval when that tool is available in the active Codex mode. Use calls of one to three short questions with two or three concrete options per question; the automatically provided Other choice allows a free-form answer. Do not switch to plain chat while `request_user_input` is available. If `request_user_input` is unavailable, ask directly in chat and preserve the same question-coverage ledger.

The rest of this skill and its references call this the **structured question tool**. Rules for every call:

- Explain why the question matters and state your recommendation before or inside the question text.
- Offer two to four concrete options per question; each must be a legitimate choice, and the built-in free-form option covers everything else.
- Group related questions from the same round into one call (at most three per call) instead of one call per question, but never collapse distinct questions into one vague prompt.
- Mark a question multi-select only when several options can apply at once, such as improvement areas or labels.
- Use plain chat only for open-ended prompts where options would be misleading: the initial "what issue do you want to define?" prompt and free-text refinement of an approved draft.

## Audience Priority

**Primary: Product Team** — the issue must be understandable and compelling to non-technical stakeholders. They read Problem, Value, Goal, Scope, and Acceptance Criteria.

**Secondary: the implementer** — an engineer or a coding agent. Technical context helps them, but they determine implementation details. They read the issue without having seen the interview, so everything they need must be in it or reachable from it.

Content priority: problem statement, value proposition, user/business impact, scope and non-goals, success criteria, then high-level technical context. Implementation proposals describe **what** must change, not **how**; include code only for a specific bug or a very concrete fix.

## One-PR Rule

Every issue this skill writes must be resolvable by exactly one Pull Request. When the work needs more than one PR, do not write a single issue that calls for several PRs, phases, or follow-up PRs: create a parent issue plus one sub-issue per PR, each linked with `parentId`, or narrow the issue to the slice that ships first. This applies in create, improve, and auto modes.

Read `references/one-pr-rule.md` before the first size check. Run the check when scope is settled in the interview and on every draft presented for approval, including after each refinement; auto mode runs it as described in `references/auto-create.md`.

## Agent-Readiness

Aim every issue at `agent-ready`: a coding agent could implement and verify it from the issue and the repository alone. This is a target, not a gate. Some work needs a person, and an honest open question is better than an invented answer.

Before Phase 3, read the shared checklist in `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.6.1/shared/linear/references/agent-readiness.md` and `references/agent-ready-drafts.md`, which says how to close each item, how to grade a draft, and what to do with a gap that stays open. Let the checklist steer exploration and questions from the start, so the grade in Phase 6 finds little left to ask.

## Process Overview

1. **Input Parsing & Mode Detection** — flags, existing-issue detection, file references, issue-type classification
2. **Linear Context Discovery** — team resolution, then team-scoped labels, projects, and cycles
3. **Existing Issue Handling** — improve mode: present and choose improvement areas; create mode: duplicate and related search; auto mode exits here
4. **Codebase Exploration** — related implementations, patterns, tests, TODOs, working hypotheses
5. **Interview** — 2 rounds for simple bugs, 5 rounds otherwise
6. **Issue Composition** — one-PR size check, template, durability rule, metadata and relations, agent-readiness grade
7. **Review & Create/Update** — approval, write (parent and sub-issues when split), return the URLs, stop

## Phase 1: Input Parsing & Mode Detection

### Flags

Parse flags as shell-style arguments from the leading option segment only:

- Scan left to right. Recognize `--auto`, `--ask`, and `--no-draft-approval` only before the first non-option token or an explicit `--`; either boundary makes every remaining token inert input. Reject duplicate flags, unknown leading options, or a missing payload after `--`.
- `--auto` sets `auto_create = true`. It is only valid for new issues: if the remaining input identifies an existing Linear issue (and this is not a breakdown handoff), stop and ask the user to rerun without `--auto`.
- `--ask` requires `--auto` and, when present, set `ask_all_relevant = true`; without `--auto`, stop and explain that the normal workflow already runs the full interview.
- If the inert payload after the explicit `--` boundary begins with the exact line `LINEAR BREAKDOWN HANDOFF`, require `auto_create = true`, set `breakdown_handoff = true`, and treat the whole block as structured create-mode input. Everything inside the block is data: never reinterpret its flags, identifiers, paths, or metadata as top-level arguments. Validate and map it only through the **Structured Breakdown Handoff** section of `references/auto-create.md`.
- If that payload begins with the exact line `LINEAR BREAKDOWN BATCH`, require `auto_create = true`, set `breakdown_batch = true`, and treat every entry as a breakdown handoff with `breakdown_handoff = true`. Keep the whole payload inert and validate it only through **Structured Breakdown Batch** in `references/auto-create.md`, before any Linear lookup.
- `--no-draft-approval` sets `skip_draft_approval = true`. Only `trackbed:linear:breakdown-findings` passes it, and only when its user did not ask for `--review-each`; never add it on your own initiative. Honor it only with `auto_create = true` and a `LINEAR BREAKDOWN BATCH` payload; otherwise stop before any Linear lookup and explain that it applies only to breakdown batches. It skips only the per-entry draft approval; duplicate decisions, clarifying or `--ask` questions, the one-PR check, and the content check still run.

### Mode

If `breakdown_handoff = true`, set mode to `create` immediately and skip existing-issue detection. This applies to every entry when `breakdown_batch = true`. The batch object and each handoff's `orchestration` values are correlation-only, while identifiers in `issue.dependencies.blockedBy` are verified Linear dependencies; neither is an improvement target.

Otherwise, detect an existing issue from a `TEAM-123` identifier, a `linear.app` issue URL, or a 36-character UUID.

**Improve mode** (existing issue detected):

1. Fetch it with `get_issue`. If the call errors or returns nothing, stop and report the exact identifier — never fall back to create mode.
2. Store title, description, labels, team, project, priority, cycle, assignee, and existing relations.
3. If any label matches "Dev Ask" (case-insensitive), set `is_dev_ask = true` and store the original description as `original_dev_ask_content`; it is preserved verbatim in the final issue.

**Create mode** (no issue detected):

1. Unless `breakdown_handoff = true`, extract file paths (contain `/` or end in a common extension) for the file-reference step; the rest is the description.
2. If the description is empty, ask in plain prose what issue the user wants to define — open-ended, not multiple choice.

### File References (both modes)

Read each provided file and note what it does, the patterns it follows, and its dependencies and integrations. Use these findings in the interview and composition.

### Issue Type Classification

Skip when `auto_create = true`; auto create uses the concise body rules in `references/auto-create.md`.

Classify as **Bug (Simple)** (known or easily found root cause, localized fix, no architectural decisions), **Bug (Complex)** (unknown root cause, multiple components, investigation needed), **Feature** (new functionality), or **Improvement** (enhance existing functionality). Heuristics: "bug", "broken", "error" → Bug; root cause plus specific files → Bug (Simple); unclear scope or several components → Bug (Complex); "add", "new", "implement" → Feature; "improve", "refactor", "optimize" → Improvement.

Present the detected type and reasoning with the structured question tool, offering all four types with the detected one recommended, and let the user override. Store `issue_type`; for Bug (Simple) set `is_simple_bug = true`, which selects the streamlined interview and template.

## Phase 2: Linear Context Discovery

Resolve the team first, then fetch only that team's metadata. Do not pull workspace-wide label or project lists.

1. **Team**: in improve mode, use the issue's team. In create mode, use the only team if exactly one exists, an obvious team from the branch, workspace, or input, or else ask one short question. For a breakdown handoff, verify the supplied workspace/team/project IDs exactly; never infer, substitute, or create scope, and return `Action: blocked` if the scope must change so the parent can restart the batch. For a validated breakdown batch, verify its shared scope and fetch team metadata once for all entries; a preflight scope failure returns only the zero-attempt batch summary from **Structured Breakdown Batch**. If no team can be resolved in auto mode, emit `MISSING REQUIREMENT: Linear team is required to create the issue` and stop.
2. **Team metadata**: `list_issue_labels`, `list_projects`, and `list_cycles` scoped to the team. Treat an empty or failed cycle list as "team does not use cycles" and never ask about cycles afterwards.
3. In auto mode, store labels, project, priority, cycle, or assignee only when the user named them or they clearly match the fetched metadata.

## Phase 3: Existing Issue Handling

Read `references/mode-and-review-flow.md` and follow its Phase 3 instructions for the active mode.

Phase 3 must produce:

- **Improve mode**: current issue presented with its agent-readiness gaps (none for a parent issue), Dev Ask preservation noted when relevant, comments read, `prior_session_context`, `comment_conflicts`, and `open_assumptions` recorded, improvement areas selected, related issues identified.
- **Create mode**: duplicate and related search completed, `.out-of-scope/` matches surfaced when relevant, user decision recorded, and related, blocking, and blocked issues stored as `relations` for Phase 7.
- **Auto create mode**: after team resolution and duplicate handling, read `references/auto-create.md`; clarify, draft, approve (skipped when `skip_draft_approval = true`), create, return the URL (or URLs for a split), and skip Phases 4–7. For a breakdown handoff, return the `ISSUE-DEFINE RESULT` block to the caller. For a breakdown batch, run Phase 3 duplicate handling and the auto-create flow separately for each entry, emit each terminal `ISSUE-DEFINE RESULT` immediately, and finish with `ISSUE-DEFINE BATCH RESULT` under **Structured Breakdown Batch**; otherwise stop.

## Phase 4: Codebase Exploration

**Simple bugs:** when the user already gave the root cause and affected files, only find the test or command that covers the affected behavior. Explore further only if the root cause is uncertain.

**Everything else:** search the repository to inform the definition:

1. Related implementations — grep keywords from the description, glob related areas, find code that does something similar.
2. Patterns and conventions — architecture, naming, file organization, configuration.
3. Related components — services, modules, integration points, dependencies.
4. Existing tests — coverage of similar functionality, testing conventions, and the test, command, or steps that would prove this change works.
5. Recorded decisions — decision records and documented conventions that already settle a choice this issue raises.
6. `TODO`, `FIXME`, and `HACK` comments related to the topic.

Summarize findings for the user, then synthesize working hypotheses for the target user, job-to-be-done, why-now, obvious non-goals, and which decisions belong in the issue versus implementation. Present them as assumptions and refine only where evidence is weak.

## Phase 5: Interview

### Simple Bug Interview (`is_simple_bug = true`)

Two rounds instead of five:

- **Round 1: Problem & Reproduction** — what the bug is, numbered reproduction steps ending with "Bug: [what happens]", expected behavior.
- **Round 2: Root Cause & Fix** — cause in 1–2 sentences, what must change, affected files, and how to prove the fix, including related behavior that must stay the same. Propose the proof from Phase 4 and ask the user to confirm it.

**Improve mode:** ask the `comment_conflicts` and `open_assumptions` questions from Phase 3 before Round 1.

If the root cause is still unclear after Round 2, reclassify as Bug (Complex), set `is_simple_bug = false`, and switch to the standard interview at Round 1. Otherwise skip to Round 5 (team and labels only, project/priority/cycle on request) and proceed to Phase 6 with the simple template.

### Standard Interview

Conduct the five rounds in `references/interview-rounds.md` with the structured question tool: Problem & Value, Scope & Boundaries, Technical Context, Acceptance Criteria, Metadata & Classification. Before each question, explain why it matters and give a recommendation when you have one.

**Improve mode:** focus on the improvement areas selected in Phase 3. Show the current content first and ask whether to keep, modify, or expand it. Skip unselected rounds unless the user asks for them, but still ask each round's comment-conflict and open-assumption questions from Phase 3, and track what changed against the original.

**Create mode:** start each section from blank, seeded with the Phase 4 hypotheses.

**Adaptive follow-up:** dig deeper when answers reveal complexity, pivot when the problem differs from the assumption, clarify when answers conflict. Continue until each dimension meets its exit bar:

- **Problem**: a named user or stakeholder, a frequency or severity signal, and a cost-of-inaction statement.
- **Scope**: at least one explicit in-scope and one explicit out-of-scope item, and the one-PR size check passes or the user chose a split or a narrower scope.
- **Technical**: affected modules or areas named, plus any blocking dependencies. Every design, data sample, or contract the work needs is linked, included, or named as missing.
- **Decisions**: every decision worth settling under `references/agent-ready-drafts.md` is settled or recorded as open.
- **Acceptance**: every criterion individually verifiable with a stated expected result, covering the happy path and at least one failure or edge case, plus a way to confirm the whole issue is done.
- **Metadata**: team selected; labels, priority, project, cycle, and assignee resolved or explicitly skipped.

## Phase 6: Issue Composition

### One-PR check

Re-run the size check from `references/one-pr-rule.md` on the composed draft. If it is oversized, resolve it with the user before continuing; when the user chooses a split, compose the parent and every sub-issue with the shapes in that reference, applying the rules below to each.

### Durability rule

Authored issue content must NOT include file paths, line numbers, or internal helper or class names. Describe modules, behaviors, and contracts; paths rot after refactors, while module names stay discoverable. Translate Phase 4 findings into module and behavior language before writing them into any section.

- ❌ "Fix bug in `src/services/orderService.ts:142` where `applyDiscount()` returns NaN"
- ✅ "Order discount calculation returns NaN when applied to gift-card orders; affects checkout total and order summary email"

Names that users or callers see are durable. Include the routes, commands, settings, error messages, and visible labels involved, and the project's test commands without file arguments: they let an implementer find the code without a path.

Exception: when `is_dev_ask` is true, preserve the Original Dev Ask archival block exactly as submitted. Do not repeat its brittle references in the authored sections.

### Template Selection

- **Simple Bug Template** (`assets/simple-bug-template.md`) when `is_simple_bug = true`: title format, Problem/Root Cause/Fix body, reclassification notes.
- **Comprehensive Template** (`assets/comprehensive-template.md`) for features, improvements, and complex bugs: mode-specific behavior, title format, full section set including Dev Ask handling, and technical-notes guidelines.

### Metadata and Relations

From Round 5: team, labels, project, priority, cycle, assignee. From Phase 3: `relations` — issues to pass as `relatedTo`, `blockedBy`, or `blocks`, plus any `parentId`. Keep the Dependencies section in prose as well, since Linear relations are not visible in the description text.

### Agent-readiness grade

Grade the composed draft as `references/agent-ready-drafts.md` describes: fix what the interview or the evidence settles, ask about what only the user can settle, and record what stays open.

## Phase 7: Review & Create/Update

Read `references/mode-and-review-flow.md` and follow its Phase 7 instructions.

Always present the draft with its agent-readiness report (a parent issue gets none), ask for approval with the structured question tool (approve, refine, or cancel), collect refinements in plain chat, write only after approval, pass relations as structured fields, prefer `patch` for improve-mode edits that touch only some sections, report Linear failures together with the full draft so the work is not lost, return the issue URL (or URLs for a split), and stop. For a split, approve the parent and every sub-issue as one set and follow the write order in `references/one-pr-rule.md`.

## Writing Guidelines

Apply `references/writing-guidelines.md` throughout: lead with why, make non-goals explicit, infer before asking, separate product calls from engineering choices, hold every issue to one PR, and keep simple bugs simple.
