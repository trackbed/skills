# Agent-Ready Drafts

How to prepare and grade a complete issue. The checklist, grades, and startability rules are in `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/shared/linear/references/agent-readiness.md`.

The implementer may be a coding agent that sees only the issue, what it links to, and the repository. It never sees this interview.

## Close Each Item

Check the evidence before asking the user, then put the answer where the implementer will read it.

| Item | Evidence to check first | Where the draft states it |
| --- | --- | --- |
| Problem is stated | The user's input, comments, related issues, and how the affected area behaves today | Problem |
| Outcome is observable | The current behavior of the affected flow, so the draft can contrast it with the wanted one | Goal, or Expected Behavior for a bug |
| Acceptance criteria are verifiable by running something | Existing tests, commands, requests, or contracts for the area | Acceptance Criteria: each names a condition and the result it must give |
| Scope is bounded | Related issues and sibling slices that own neighboring work, and behavior that must stay as it is | Out of Scope |
| Decisions are made | Comments, linked documents, decision records, and documented conventions. A pattern that is only common in the code is context, not a decision | Decision Boundaries, or Context in an `--auto` issue |
| Inputs are reachable | Each link, opened; the repository, for the sample data, contract, or design the work needs | References: a link that opens, or the content itself |
| Dependencies are clear | The relations found in Phase 3 and the state of each blocker | Dependencies, plus the native relation |
| Done is detectable | The tests and commands the project already uses for the area | Verification |

When the only human step is acceptance of completed work, put the owner or role, decision, evidence and pause point under Verification in each affected draft. Keep the objective checks in Acceptance Criteria. Preserve this review requirement even if another item fails. Missing review details are gaps. A fully specified review is a verification step and stays out of Open Decisions. Approving the issue draft never grants acceptance of the work.

### Decisions worth settling

Settle a decision when its answer changes product scope, the data model, security, a public API, or behavior users see. `trackbed:linear:issue-implement` stops to ask about these even with `--auto`. State each settled one as decided, so the agent does not reopen it.

The user's answers and recorded decisions settle a decision. Your own inference does not until the user approves it: state the inferred choice in the draft and name it under `Inferred` in the report, so approving the draft confirms it. When the run shows no report or asks for no approval, put it in `## Open Decisions` instead.

Infer only what the requested outcome cannot work without. Leave out an improvement nobody asked for, even a sensible one; listing it under `Inferred` does not justify it.

Leave every other technical choice to the implementer. Do not ask the user about it, and do not list it as open.

## Grade the Draft

Grade the composed draft against every checklist item, and again after a refinement changes its content. For a split, grade each sub-issue on its own; the parent is not implemented, so it gets no grade. The same holds for an existing issue whose sub-issues already cover its work.

1. Grade only what the draft says, together with the links you opened and the repository. An answer from the interview that is missing from the draft fails its item. Point to the text that passes each item.
2. Check every statement about how the system works today against the code, including those in the options of an open decision. A policy or a document says what should happen, not what does. Correct or remove a statement you added that you cannot confirm: an agent acts on it as fact. Keep what the user, the existing issue, or a breakdown handoff reported, and mark it as reported, not confirmed, when the code cannot confirm it. Never name a handoff as the source. When the code contradicts a report, do not drop it silently: raise the conflict with the user, or state both in the draft when the run cannot ask.
3. When the interview or the evidence already settles a failing item, fix the draft.
4. Otherwise ask the user, within the question limit of the active mode. Offer the options the evidence supports and say what each one changes.
5. Grade again. Never invent a criterion, a decision, or product intent to pass an item.

In improve mode, do not rewrite a section the user left unselected to close a gap. Report the gap and offer to close it.

### When a gap stays open

- **Only a person can settle it:** add it to `## Open Decisions` with the question, the options, and who can answer when known. Write the rest of the draft so it holds whichever way the question is answered. The grade is `needs-refinement`.
- **This run could not check it**, for example because a link did not open or the affected code is in another repository: the item is unknown, not a question for the user. Name what to check in the report. The grade is `needs-refinement`.
- **The judgment or access is the work itself**, such as choosing a product direction: the grade is `human-only`. Name that work and keep the issue clear for the person who will do it. When only one decision or input is missing and an agent could do the rest, the grade is `needs-refinement` instead.

The grade never blocks filing. The user can approve a draft with open gaps.

## Report the Grade

Show this next to the draft, outside the issue body, once per graded issue:

```text
Agent-readiness: {agent-ready | agent-ready-with-owner-review | needs-refinement | human-only: the work that needs a person}
{Owner review line when required}
Startability: {ready-to-start | awaiting-prerequisite: identifiers | unknown: missing evidence}
Inferred: {each decision worth settling that you chose, and what it rests on}
Gaps: {checklist item: what is missing and what would close it}
```

Include `Startability` for both ready grades only, `Inferred` only when you chose something, and `Gaps` only for `needs-refinement`. Never write the grade into Linear, as text or as a label: it goes stale, and the skills that pick work grade the live issue again.
