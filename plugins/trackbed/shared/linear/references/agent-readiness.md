# Agent-Readiness

The shared bar for Linear issues that a coding agent can implement and verify without a person in the loop. The adopting skill says when to grade and what to do with the result.

An issue is `agent-ready` only when every item passes. Record the failing items for every other issue.

| Item | Test |
| --- | --- |
| Problem is stated | The issue says what is wrong or missing and for whom, not only what to build. |
| Outcome is observable | A reader can describe the user-visible or system-visible behavior after the change. |
| Acceptance criteria are verifiable by running something | Each criterion can be checked by a test, a command, a request, or a reproducible manual step with a stated expected result; none requires taste or a stakeholder's opinion. |
| Scope is bounded | The work is Pull Request-sized, and at least one explicit non-goal or boundary prevents the agent from expanding into neighboring work. |
| Decisions are made | No open questions, "TBD", "discuss with", or competing options remain in the body or recent comments. Decisions that were made in comments are reflected in the description. |
| Inputs are reachable | Reproduction steps, sample data, links, designs, or API contracts the work depends on are either in the issue or derivable from the repository. Nothing requires credentials, unreleased assets, or a person's tacit knowledge. |
| Dependencies are clear | Blocking relations are resolved or explicitly stated as prerequisites with their identifiers. |
| Done is detectable | The issue says how to confirm completion (tests to add or pass, behavior to demonstrate), so the agent can stop at the right point. |

| Grade | Meaning |
| --- | --- |
| `agent-ready` | Every item passes with concrete evidence. The specification is complete; declared prerequisites may still prevent starting. |
| `needs-refinement` | An item fails or required evidence is unknown. A repository-grounded rewrite, an answer, or a supplied input could enable autonomous work. A missing product decision or inaccessible asset is a refinement gap when it is an input to implementation. |
| `human-only` | Human judgment, design direction, or privileged access is itself the required work and cannot be delegated to the agent. Keep such issues clear for humans; do not force them toward `agent-ready`. |

An investigation or spike can be `agent-ready` when it has a bounded question, reachable inputs, a defined evidence-based deliverable, and an observable stopping condition. For example, reproduce a regression and report the triggering conditions with a regression test. Do not classify by verbs such as "investigate" or "decide" alone; choosing a product direction that requires stakeholder judgment remains `human-only`.

For each `agent-ready` specification, assess startability separately: `ready-to-start` requires verified satisfied prerequisites and no unresolved blocker; `awaiting-prerequisite` names known unresolved dependencies by identifier; `unknown` names missing dependency or access evidence. Only `ready-to-start` issues are eligible for immediate implementation. A documented prerequisite passes the dependency clarity item but does not establish startability.

Do not infer agent-readiness from priority, an `agent-ready` label, assignment, state name, or a phrase such as "straightforward" alone. Those are supporting signals, not substitutes for the checklist. Record evidence for every passing item and gaps for failing or unknown items. Never promote an issue while required evidence is unknown.
