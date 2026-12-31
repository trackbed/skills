# Agent-Readiness

Can the agent prepare the entire reviewable change without guessing what the owner wants? Grade the specification first. Check whether work can start separately.

## Checklist

Require concrete evidence for every item for either ready grade. Record the source for each pass and the gap for each failure or unknown. Priority, labels, assignment, state and words like "straightforward" cannot establish readiness. Never promote an issue while required evidence is unknown.

| Item | Test |
| --- | --- |
| Problem is stated | The issue says what is wrong or missing and for whom. |
| Outcome is observable | A reader can describe the user-visible or system-visible behavior after the change. |
| Acceptance criteria are verifiable by running something | The agent can check every objective criterion with a test, command, request or reproducible step with an expected result. Only the explicit owner decision below may remain. |
| Scope is bounded | The change fits one Pull Request. An explicit non-goal or boundary keeps neighboring work out of scope. |
| Decisions are made | The description settles what to build, including decisions made in comments. No TBD, competing option or later comment leaves implementation open. |
| Inputs are reachable | Reproduction steps, data, designs and contracts are available to the agent from the issue, accessible references or the repository. No missing credentials, assets or tacit knowledge. |
| Dependencies are clear | Blocking relations are resolved or named by identifier. External prerequisites are described clearly enough to verify. |
| Done is detectable | The issue states how to confirm completion and, when owner review is required, where to pause and what proves acceptance. |

## Grades

| Grade | Meaning |
| --- | --- |
| `agent-ready` | The agent can implement the full scope and independently verify every issue-specific criterion. No extra human decision or evidence is required. |
| `agent-ready-with-owner-review` | The agent can prepare the complete change and run every objective check. The only remaining human step is explicit acceptance of that completed work. The issue must name the owner or role, the decision, the evidence to present and the action that must wait (the pause point). |
| `needs-refinement` | An answer could change what to build, a required input is unavailable, review details are incomplete or another checklist item fails or lacks evidence. |
| `human-only` | The work itself requires a person, such as testing on venue hardware, operating a production account or signing a legal assessment. Keep such issues clear for humans and do not force them toward `agent-ready`. |

Ordinary code review, required CI and branch protections apply to both ready grades. Routine reviewer approval alone never requires the owner-review grade. A vague request for subjective sign-off cannot substitute for objective criteria.

- A fixed range of 2–8 stations with boundary tests and preservation of challenges without stations can be `agent-ready`. A proposed upper limit still needs refinement.
- Documenting agreed rules for showing poll results in stages is `agent-ready-with-owner-review` if the product owner must review the proposed record, rule coverage and check results before it can be marked accepted.
- A bounded investigation with reachable inputs, an evidence-based deliverable and an observable stopping condition can be `agent-ready`. A hosting comparison can conclude that no provider qualifies if the issue allows it. Budget approval and service selection are separate work.

## Startability

For both ready grades, check Linear relations **and** prerequisites written in the description, including external checks with no linked issue. Check relevant comments for changes. Record one result for each issue.

- `ready-to-start` requires evidence that all prerequisites are satisfied and no blocker remains.
- `awaiting-prerequisite` names known unresolved prerequisites by identifier or description. Faster polling that must follow a live telemetry check waits until that check is verified.
- `unknown` names missing dependency or access evidence when the state cannot be established.

Only `ready-to-start` issues are eligible for immediate implementation. Declaring a prerequisite does not satisfy it. Acceptance of finished work does not block starting it.

## Owner review

Carry one line per issue through selection, planning, implementation and handoff.

`Owner review ({issue-id}): {owner or role} must {decision} after reviewing {evidence}. Pause before {action}.`

Prepare the reviewable change and run every objective check. Stop before the named action, even when it is marking a record accepted, merging or closing the issue. Present the proposed change, criterion coverage and actual check results with the decision request. Identify failed or missing evidence explicitly. Keep the issue open and the decision pending.

Only the named action and anything that depends on it wait. When the action is merging the Pull Request, review and publication can finish first, and the owner decides on the open Pull Request. For any other action, publication waits too, because merging a linked Pull Request can close the issue. Finish the workflow's own code review before requesting acceptance, so the owner decides once on the reviewed change.

Launch confirmation, plan or draft approval, routine review and passing checks never grant owner acceptance. Resume past the pause only with recorded, explicit acceptance by the named owner or role covering the current work. Cite the decision and its source, such as an attributable Linear comment or signed decision record. If the reviewer’s authority or the revision they accepted is unclear, stay paused. Apply and verify requested changes and obtain fresh acceptance if the reviewed work changes. If the workflow cannot preserve the pause, use a manual handoff and exclude the issue from automatic shipping.
