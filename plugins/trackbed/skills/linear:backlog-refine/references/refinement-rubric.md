# Refinement Rubric

Grade every backlog issue on five dimensions, report startability as a separate axis, check the backlog for conflicts between issues, close the gaps that evidence can close, and then map the grades to one action. Grades are a thinking aid; the report must cite the concrete evidence, not just the label.

Aim for a complete specification. Both `agent-ready` and `agent-ready-with-owner-review` meet that bar. Report whether work can start separately. Close gaps from evidence and ask only what evidence cannot settle.

## Clarity

| Grade | Test |
| --- | --- |
| `clear` | A reader who has never seen the issue can name the problem, who it affects, and what "done" looks like from the title and description alone. |
| `vague` | The title or description names a topic or a solution but not the problem, the affected user, or a verifiable outcome. Typical signs: one-line descriptions, "improve X", "look into Y", TODO-style notes. |
| `empty` | No description, or a description that only restates the title. |

## Scope

| Grade | Test |
| --- | --- |
| `pr-sized` | One engineer can plausibly deliver it in one Pull Request: a single problem, a single affected area, and acceptance criteria that do not branch into unrelated behaviors. |
| `oversized` | Multiple independent outcomes, several affected areas, phased language such as "first ... then ...", or a checklist of more than roughly five unrelated tasks. Issues with existing sub-issues that already cover the work are not oversized. |
| `unknown` | Clarity is `vague` or `empty`, so scope cannot be judged. Use the action mapping and require evidence of oversized scope before proposing a split. |

## Freshness

| Grade | Test |
| --- | --- |
| `active` | Updated, commented on, or related to active work within `--stale-days`. |
| `stale` | No update within `--stale-days` and no evidence either way about relevance. |

Freshness measures recency only. It never treats delivered work as obsolete and never selects a terminal state by itself.

## Resolution Evidence

| Grade | Test |
| --- | --- |
| `delivered` | Concrete evidence shows that the requested outcome or acceptance criteria were delivered or one of the issue's explicitly permitted resolutions occurred. For a parent, its own requested outcome or acceptance criteria must be delivered and every required child must be complete. |
| `cancel-supported` | Concrete evidence shows the work was superseded, abandoned, or is no longer relevant; or a stale, empty issue has no owner or remaining value signal after relations and comments are checked. |
| `none` | No sufficient evidence supports either terminal outcome. Continue grading the issue; do not infer a terminal action. |

Use the issue's own requested outcome and acceptance criteria as the completion boundary. Supporting evidence may include linked merged Pull Requests, shipped changes, passing acceptance coverage, comments that identify the delivered resolution, and completed required children. Inspect referenced evidence rather than relying on matching terminology or the state of a related issue.

For a parent issue:

- Verify that its requested outcome or acceptance criteria are delivered; child state alone is not enough when the parent outcome remains unmet.
- Verify every required child is complete.
- Ignore an unfinished child only when the parent explicitly identifies that child as optional, a follow-up, or out of scope.
- When child requiredness or delivery evidence is ambiguous, use `none`; never assume `delivered`.

Age alone, partial progress, a closed parent, similar code, or a completed duplicate is not delivery evidence for the issue being graded. Likewise, age alone is not cancellation evidence when the issue carries priority, customer need, a due date, a milestone, a blocking relation, or a recent value signal.

## Agent-Readiness

Grade each issue with the checklist, grades, and startability rules in `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.7.0/shared/linear/references/agent-readiness.md`.

Preserve a specified decision on finished work in the verification section of every affected rewrite or split child. Carry the owner, decision, evidence and pause point through duplicate merges too. Do not treat that review as an open question or remove it to improve the grade. Missing review details are a gap.

Typical gaps and the action that closes them:

| Gap | Closing action |
| --- | --- |
| Expected behavior implied but unstated; the repository shows current behavior | `rewrite`: state current and expected behavior, derive criteria from the code |
| Criteria exist but are subjective ("looks good", "works well") | `rewrite`: replace with checkable statements; if none are possible, `ask` |
| Decision recorded in a comment but not the description | `rewrite`: fold the decision into the body |
| Open decision with no recorded answer | `ask`: one question to the owner; do not choose on their behalf |
| Several outcomes in one issue | `split`: each child to the agent-ready bar |
| Depends on a design or asset that does not exist yet | `needs-refinement` and `ask` for the missing input; `human-only` only when producing the human judgment or inaccessible work is itself the task |
| Some gaps close from evidence and one still needs a person | `rewrite` what the evidence supports and carry the question as an open decision |
| A technical choice is open and the repository records a decision that settles it | `rewrite`: cite the recorded decision as made |
| Evidence could not be fetched, or the affected area's repository is not in this run | Leave the item unknown and name what a rerun must reach; never `ask` a person for it |

## Closing Gaps

For every `needs-refinement` issue that is not `delivered`, `cancel-supported`, a duplicate, or contested by an unresolved `contradiction`, try to close each failing or unknown item from evidence before deciding that a person must. The table names where to look for each item.

| Item | Where to look before asking a person |
| --- | --- |
| Problem is stated | Comments, the parent issue, and linked requests or Pull Requests for what is wrong and for whom; the repository's current behavior for what is missing. |
| Outcome is observable | The same sources, and how the affected flow behaves in the repository today, so the draft can state current and expected behavior. |
| Acceptance criteria are verifiable by running something | The stated outcome, turned into checks that use the area's existing tests, commands, requests, or contracts. Add no criterion for an outcome the issue neither states nor implies. |
| Scope is bounded | The parent, siblings, and related issues that own neighboring work; name them as non-goals. |
| Decisions are made | Comments on the issue, its parent, and related issues; linked documents; and decisions the repository records, such as a decision record or a documented convention. A pattern that is only common in the code is context, not a decision. |
| Inputs are reachable | Each link, fetched; the repository, for the sample data, contract, or design the issue names. |
| Dependencies are clear | Fetched relations and the state of each blocker; issues the body or comments mention without a relation. |
| Done is detectable | The tests and verification commands the repository already uses for the affected area. |

Give each item one result:

- Closed: name the source that settles it. Only evidence closes an item; a plausible reading of the issue is not a source.
- Needs a person: name what was checked and the one fact still missing. Checked sources are the only grounds for this result.
- Still unknown: name the fetch that failed, or the repository the affected area lives in when this run cannot read it. Never turn unknown evidence into a question for a person.

A question decides the problem or outcome when its options lead to different problem statements or outcomes, so no single draft holds; the action is `ask`. When the options differ only in a detail the open decision itself covers, such as one acceptance criterion, the draft holds and carries the question.

Before leaving an issue `human-only`, name the judgment or access that is the work itself. When that part is one decision or one input and the rest could be implemented once it exists, the issue is `needs-refinement` and that part is the question to ask.

Write each question so that one line answers it: state what was checked, offer the options the evidence supports with what each would change, name who can answer when the issue records an owner, and say what becomes `agent-ready` once it is answered. Offer the options; never pick one.

## Duplicates

Treat two issues as duplicates when either holds:

- Linear records an explicit `duplicate` relation between them.
- Their problem statements describe the same user-visible defect or outcome in the same area, and neither description names a distinction from the other.

A competing approach to the same outcome is not such a distinction; see Conflicts. Shared labels, the same project, or overlapping keywords alone make issues `related`, not duplicates. Report related issues as a cluster without proposing `merge`.

## Conflicts

Open issues conflict when they cannot all be delivered as written, or when they pull the same surface or goal in different directions.

| Type | Test |
| --- | --- |
| `contradiction` | The issues cannot all be delivered as written: delivering one undoes, prevents, or invalidates another's outcome, acceptance criteria, or recorded decision. |
| `divergence` | Each issue can be delivered, but together they push the same surface, contract, or stated goal toward incompatible ends, leaving a direction choice undecided. |

Signals to check:

- Product: opposite changes to the same behavior, default, setting, or policy, such as adding versus removing, required versus optional, or shown versus hidden; different expected results for the same user action; the same surface optimized for different target users; opposing tradeoffs on the same flow, such as less friction versus more verification; a decision in one issue that rejects, rather than defers, what another requires.
- Technical: one issue removes, deprecates, or migrates away from a component, dependency, API, or pattern that another extends or newly depends on; incompatible changes to the same API, schema, event, or data contract; competing approaches to the same problem; acceptance criteria that require behavior another issue removes or changes; work that would breach a performance, size, cost, or security constraint another issue sets.

Not conflicts: issues that change the same area compatibly, which are `related`; duplicates that share an approach; follow-ups or refinements of another issue; overlaps that sequencing or a wording update reconciles without choosing between outcomes; different priorities alone; and the cost every change carries, such as more code or more options, unless an issue sets the specific budget or principle the other would breach.

Record each conflict's issues, type, perspective (`product`, `technical`, or both), and basis: `explicit` when an issue or comment already names the conflict, otherwise `inferred`. Quote or closely paraphrase the conflicting statement from each issue and name its source, such as the description, the acceptance criteria, or a comment. Shared keywords or labels alone never establish a conflict.

A conflict is resolved in Linear only when a recorded decision addresses it, such as an owner's comment choosing a direction; an earlier decision that a newer issue challenges leaves the conflict open. An owner may settle the decision in the session for draft generation. Apply the same rules to those drafts: a side whose description does not yet reflect the decision fails `Decisions are made`, and a `rewrite` folds the decision in. Grade a side `cancel-supported` only when evidence shows that the decision supersedes it. A conflict alone is never cancellation evidence.

For an unresolved conflict:

- A `contradiction` fails `Decisions are made` for every issue whose outcome it contests, because the backlog holds competing options for that outcome. A `divergence` alone fails no checklist item; report it so the owner can choose a direction.
- Never settle it on the owner's behalf: do not pick a side, cite the conflict as a reason to `cancel` either side, or write the choice into a draft. Name the decision, the option each side represents, the evidence that bears on it, such as priority, customer need, recency, or a linked decision, and who can decide, naming each side's owner when the issues record one.
- Issues that share an outcome but prescribe competing approaches are duplicates in a `contradiction`: merge them, carrying the competing approach into the canonical issue as an open decision, so the canonical issue fails `Decisions are made` until the approach is chosen.

## Action Mapping

Apply the first matching row:

| Condition | Action |
| --- | --- |
| `resolution-evidence = delivered` | `complete` |
| `resolution-evidence = cancel-supported` | `cancel` |
| Duplicate of a canonical issue | `merge` |
| Unresolved `contradiction` after terminal and duplicate checks | `ask` once for the whole conflict; do not split or rewrite a side yet |
| An answer from a person decides the problem or outcome, at any clarity or scope | `ask` |
| `clarity = clear` and `scope = oversized` | `split` |
| `agent-readiness = needs-refinement` with at least one item closed from evidence | `rewrite`; carry any item that still needs a person as an open decision with its question |
| `agent-readiness = needs-refinement` with no item closed and an item that needs a person | `ask` |
| `clarity = clear` and `scope = pr-sized` and `freshness = stale` with no value signal | `ask` about relevance; keep any unavailable evidence marked unknown |
| `agent-readiness = needs-refinement` with no item closed and every open item still unknown | `keep`, and name what a rerun must reach |
| `clarity = vague` and enough context in Linear or the repository to draft a better description | `rewrite` |
| `clarity = vague` or `empty` and the missing information exists only with a person | `ask` |
| `clarity = clear` and `scope = pr-sized` and `freshness = active` and either ready grade or `human-only` | `keep` |
| `clarity = clear` and `scope = pr-sized` and `freshness = stale` with any value signal | `keep`, and note the staleness |
| `clarity = empty` and `freshness = stale` with no value signal and no owner after relations and comments are checked | `cancel` |

Value signals: Linear priority of Medium or higher, a customer need, a due date, a milestone or release, a `blocks` relation, or a comment from the last `--stale-days` asking for the work.

## Drafting Rules for `rewrite` and `split`

Draft to the agent-readiness checklist: the reader is an autonomous agent that will take the description at face value.

- Lead with the problem and the outcome; implementation direction is optional and must stay architectural.
- Name the affected user or stakeholder.
- Give acceptance criteria that are individually verifiable by running something, with the expected result stated.
- State explicit non-goals, and list decisions already made so the agent does not reopen them.
- Include how to confirm completion: which tests to add or pass and which behavior to demonstrate.
- Ground the draft in the repository where possible: confirm current behavior before describing it, and name the modules involved.
- Build the draft from the items the gap-closing pass closed, and keep each item's source for the report.
- Carry an item that still needs a person as an open decision that states its question, and write the rest so it holds whichever way the question is answered. An open decision keeps the issue `needs-refinement`.
- Never invent decisions, criteria, or product intent that the original issue, its comments, and the cited evidence do not support; leave the gap open and put its question to a person.
- Keep an outcome contested by an unresolved `contradiction` as an open decision that names the other issue, and never settle any conflict through a non-goal, an acceptance criterion, or a decision already made.
- Describe modules, behaviors, and contracts; do not include file paths, line numbers, or internal helper or class names, because they rot after refactors.
- Preserve every concrete fact from the original, such as reproduction steps, customer references, and links. Rewrite the framing, not the evidence.
- Split children must each be independently shippable; if a child only makes sense after another, say so in the child's description rather than folding them back together.

Each split child needs a full implementation brief, not only a title and one-line scope:

- Stable draft key and title; problem, affected user, and observable outcome.
- Explicit scope and non-goals, plus decisions already made.
- Individually checkable acceptance criteria with expected results, and a verification method the agent can use to detect completion.
- Reachable inputs and relevant module or contract context.
- Prerequisites identified by existing Linear identifier or sibling draft key; say "none" when no prerequisite exists. The apply phase translates these into `blockedBy` relations as well as description text.

Re-grade each complete child description against every checklist item. Preserve unresolved gaps and mark the child `needs-refinement` rather than padding the brief with invented requirements. Reject cyclic or unresolved draft-key references before presenting a split for approval; dependent children may be fully specified while still awaiting a prerequisite.
