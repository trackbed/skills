# Rebuild Assessment — {focus or "whole product"}

<!-- trackbed:code:rebuild-assessment -->

- **Date:** {TODAY}
- **Scope:** {focus argument, or "whole product"}
- **Assessed commit:** {full commit ID, or "none (not a git repository)"}
- **Working tree:** {clean | dirty (N paths) | none (not a git repository)}
- **Previous assessment:** {date and recommendation of the report this one replaces, or "none"}

## Recommendation

**{Keep | Refactor | Rebuild | Undecided}** — {one sentence saying why, in plain words}. {For a recommendation, give confidence and what it rests on. When undecided, name the evidence needed to decide.}

**Would it be built the same way today?** {Yes | Mostly | No | Undetermined}. {Give counts of same, different, and undetermined decisions behind this answer.}

{When subsystems differ, one line per subsystem with its own recommendation.}

{When the run was repository-only or its research fell short: "Provisional: {reason}".}

### What decides it

{The three to five decisions that weigh most on the recommendation, each as one line: DEC ID, the decision, its verdict, and the consequence.}

### First moves

1. {What to do first, what it unlocks, its risk, and the observation that shows it worked.}

### What would change this recommendation

- {An event or finding that should reopen it.}

### Changes since the previous assessment

{The verdicts that differ from the earlier report, and the recommendation if it differs, each with the reason. Leave this section out when there was no earlier report.}

## Options Compared

Each option against the product as it is today.

| Dimension | Keep | Refactor | Rebuild |
| --- | --- | --- | --- |
| Fit with today's practice | {better \| same \| worse \| unknown, with reasoning and evidence IDs} | {…} | {…} |
| Maintainability | {…} | {…} | {…} |
| Security | {…} | {…} | {…} |
| Performance | {…} | {…} | {…} |
| Complexity | {…} | {…} | {…} |
| Transition cost and risk | {…} | {…} | {…} |

### The rebuild bar

| Condition | Met? | Why |
| --- | --- | --- |
| The redesign verdicts fall on the foundation | {yes \| no} | {…} |
| An incremental route costs more, carries more risk, or is infeasible | {yes \| no} | {the route considered and evidence for the cost, risk, or blocking constraint} |
| The embedded-knowledge inventory is complete and costed | {yes \| no} | {…} |
| Time to parity is estimated and the product keeps serving users until then | {yes \| no} | {…} |

### Embedded knowledge

{For the area a rebuild would replace: fix history, regression tests, compatibility handling, stored data, and incidental behavior, with the estimate of what a rebuild would have to rediscover. Write "Not required: rebuild was not a candidate" when no redesign verdict touches the foundation.}

## The Design That Would Be Built Today

{One paragraph describing the from-scratch design, then one line per layer.}

| Layer | Today's choice | Same as now? | Sources |
| --- | --- | --- | --- |
| {layer} | {choice or evidence needed} | {same \| different \| undetermined} | {S IDs or repository references} |

## Requirements Ledger

What the product must do for the people and systems outside it.

| ID | Requirement | Evidence | Status |
| --- | --- | --- | --- |
| REQ-001 | {one sentence, no technology named} | {path:line or document} | {evidenced \| inferred \| incidental: treat as a requirement or free to change \| unverified use} |

### Open questions about requirements

- {An incidental behavior or unverified feature, and the data that would settle it.}

## Decision Ledger

| ID | Decision | Layer | Serves | Weight | From scratch today | Verdict | Confidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| DEC-001 | {what was chosen, with version} | {layer} | {REQ IDs or "none found"} | {load-bearing \| local} | {same \| different, with the alternative \| undetermined, with the gap} | {keep \| keep — not worth changing \| simplify \| remove \| redesign \| not assessed} | {HIGH \| MED \| LOW} |

**Totals:** {N} keep · {N} keep — not worth changing · {N} simplify · {N} remove · {N} redesign · {N} not assessed

**Layers with nothing to record:** {layers marked `not present`, or "none"}

## Justifications

Use a full block for each redesign, remove, simplify, keep — not worth changing, and load-bearing keep, in that order. Record unassessed decisions under Research Coverage.

### DEC-001 — {decision}: {verdict}

- **Evidence in the code:** {where it lives and how much depends on it, with path:line}
- **Origin:** {when and why it was chosen; each constraint marked still holds, no longer holds, or unknown; or "origin unknown"}
- **Today:** {what the research shows, citing S IDs with their dates}
- **Benefit:** {the concrete gain, with a size where one can be measured, or "size not measurable"}
- **Trade-offs:** {what gets worse, is lost, or stops working}
- **Cost and path:** {S \| M \| L \| XL; the incremental path; whether it can be reversed}
- **Evidence against:** {what was searched for to find reasons against the change, and what was found}
- **Counter-argument:** {the strongest case against this verdict from the challenge pass, and why it does or does not hold}
- **Confidence:** {HIGH \| MED \| LOW — what it rests on}

{Repeat per decision.}

### Local keep verdicts

- **{DEC ID}** — {code evidence with path and line, source IDs for support and the strongest alternative, and why that alternative loses. For provisional `keep`, cite the repository evidence and constraint.}

## Assumptions

| Assumption | Source | If it is wrong |
| --- | --- | --- |
| {a planning constraint or inferred fact} | {the user's request, the repository, or "assumed"} | {how the recommendation changes} |

## Research Coverage

- **Decisions:** {N} inventoried · {N} researched in full · {N} researched at the local level · {N} not assessed
- **Not assessed:** {DEC IDs with the reason for each, or "none"}
- **Sources opened:** {N} primary · {N} measurement · {N} experience · {N} commentary (never counted as evidence)
- **Dates of sources behind present-state claims:** {oldest} to {newest}
- **Searches for contrary evidence:** {N} made, {N} found something
- **Unverified claims:** {N, with where they appear, or "none"}
- **Conflicts between sources:** {each conflict and the source taken as more authoritative, or "none"}
- **Access gaps:** {URLs that could not be fetched, or "none"}
- **How the research ran:** {research agents or main thread; challenge pass as a separate agent or a separate pass; any other degraded mode}
- **What the challenge pass changed:** {verdicts overturned, weakened, or downgraded, or "nothing"}

## Source Log

| ID | Title and publisher | URL | Type | Dated | Read | Supports |
| --- | --- | --- | --- | --- | --- | --- |
| S-001 | {as shown on the page} | {URL} | {primary \| measurement \| experience \| commentary} | {date or "undated"} | {TODAY} | {the claim and the DEC IDs that use it} |
