# Verdict Rubric

## Two Answers per Decision

Each decision gets two separate answers:

1. **From scratch today:** `same`, `different` with the alternative, or `undetermined` with the evidence needed to decide. This answers whether the product would be built the same way.
2. **Verdict:** what to do about it now. This adds the cost of moving from where the product is.

The answers often differ. A choice nobody would make today can still be right to keep, because the gain does not cover the move.

The report's headline answer follows from the first answer: `Yes` when every load-bearing decision is `same`, `No` when most load-bearing decisions are `different`, and `Mostly` for the other results when the evidence settles the answer. Use `Undetermined` when the remaining gaps could change the answer. When there are no load-bearing decisions, use the same rule across the local decisions. With no decisions, use `Undetermined`.

## Decision Verdicts

| Verdict | Meaning | It must show |
| --- | --- | --- |
| `keep` | It would be chosen again today. | That it is still supported, and why the strongest alternative does not win. |
| `keep — not worth changing` | Something else would be chosen today, and the gain does not cover the cost of moving. | The from-scratch choice, the size of the gain, and the cost that outweighs it. |
| `simplify` | Its purpose stands, and it carries more than the requirements need: configuration, layers, options, generality, or services. | What is surplus, which requirement shows it is surplus, and what remains. |
| `remove` | It serves no current requirement, or it duplicates something that stays. | That nothing in the requirements ledger depends on it, with the search made for callers and contracts, and what stops working. |
| `redesign` | Something else would be chosen today, and the difference pays for the move. | The target, the step-by-step path to it, or the reason no such path exists. |
| `not assessed` | The research did not reach it, or the evidence supports no verdict. | The reason. |

`keep — not worth changing` is a form of `keep`, and `not assessed` is the absence of a verdict, so the verdicts remain four. `keep — not worth changing` and `redesign` both claim that something else would be chosen today, and both need the same evidence for that claim.

## Justification Fields

For each local plain `keep`, write a compact entry with its decision ID, code evidence, source IDs, and the strongest alternative and why it loses. In repository-only mode, use the evidence for provisional `keep` in Step 5 of `SKILL.md`.

Write these for every verdict other than a plain `keep`, and for every load-bearing `keep`:

- **Evidence in the code:** where the decision lives and how much depends on it, with `path:line`.
- **Origin:** when and why it was chosen, and which of its constraints still hold.
- **Today:** what the research shows, citing source IDs.
- **Benefit:** the concrete gain, with a size where one can be measured: code, services, or dependencies removed; a support date gained; advisories closed; a measured latency or cost. When no size can be measured, say so.
- **Trade-offs:** what gets worse, is lost, or stops working.
- **Cost and path:** effort as `S` (days), `M` (weeks), `L` (a quarter), or `XL` (longer); the incremental path; and whether the move can be reversed.
- **Evidence against:** what was searched for to find reasons against the change, and what was found.
- **Counter-argument:** the strongest case against this verdict from the challenge pass, and why it does or does not hold.
- **Confidence:** `HIGH`, `MED`, or `LOW`, with what it rests on.

## Biases to Counter

Check each verdict against both directions of error:

- **Novelty.** Newer is not better. A replacement needs signs of maturity: age, release history, maintainers, adoption. When two options meet the requirements, prefer the longer-proven one.
- **Sunk cost.** Existing is not justified. Code volume and years invested are costs of moving, not reasons the choice is right.
- **Unfamiliarity.** Code that is hard to read is not thereby wrong. Find the reason it looks as it does before judging it.
- **Success stories.** Accounts of migrations that went well are published more often than those that did not. The search for contrary evidence corrects for this.
- **Marketing.** A product's own comparison with its competitors is commentary.

## The Three Options

- **Keep.** The product is close to what would be built today, or the differences do not pay for themselves. Normal maintenance continues, with any `simplify` and `remove` items, and small local `redesign` items, done as ordinary work.
- **Refactor.** The foundation is sound and the product changes in place while it stays in production. This includes replacing whole components one at a time behind existing boundaries, with temporary code that lets old and new run side by side until the old part is retired.
- **Rebuild.** The foundation itself, such as the data model, the core architecture, or the platform, is what would not be chosen today, and it cannot be reached step by step at lower total cost and risk. A new system is built beside the old one and users and data move to it.

When subsystems differ, recommend per subsystem: a product can be `keep` overall with one subsystem to `rebuild`.

## Comparing the Options

Compare the three options on these dimensions, each against the product as it is today:

| Dimension | What to weigh |
| --- | --- |
| Fit with today's practice | How far the result is from the from-scratch design, and whether its parts are supported |
| Maintainability | Code and concepts the team must own, upgrade paths, how easily a newcomer becomes productive |
| Security | Supported versions, open advisories, attack surface, the access model |
| Performance | Measured effects only; unmeasured expectations are labelled as such |
| Complexity | Moving parts, services, special cases, operational burden |
| Transition cost and risk | Effort, time until users see a benefit, what could go wrong on the way, and whether it can be undone |

For each cell write `better`, `same`, `worse`, or `unknown`, one sentence of reasoning, and the `DEC` IDs and any `S` IDs it rests on. For `unknown`, name the missing evidence. Do not total the cells into a score. The table informs the recommendation; the rules below decide it.

## Embedded-Knowledge Inventory

Complete this before a rebuild can be recommended, for the area the rebuild would replace. It prices what the current code knows that no specification records:

- **Fix history:** how many changes in the area's history repaired a defect, and what kinds of conditions they handle.
- **Regression tests:** which behaviors are pinned by tests, and which are not.
- **Compatibility handling:** code for specific clients, versions, formats, data shapes, or integration quirks.
- **Stored data:** shapes and volumes that a new system must read or migrate, including old shapes still present.
- **Incidental behavior:** the `incidental` rows of the requirements ledger.

Estimate from it how much behavior a rebuild would have to rediscover, and how much of that is specified by tests. Behavior that exists only in code and is covered by no test is the main risk of a rebuild.

## The Rebuild Bar

Recommend **rebuild** only when all of these hold:

1. The `redesign` verdicts fall on the foundation: decisions that most of the code depends on.
2. The incremental route costs more or carries more risk than building anew, or a documented constraint makes an incremental route infeasible. Describe the route considered and the evidence for its cost, risk, or infeasibility.
3. The embedded-knowledge inventory is complete and its cost is in the estimate.
4. The time to parity is estimated, and the plan says how the product keeps serving its users until then.

When a rebuild condition fails, recommend **refactor** only if a viable in-place route exists for the recommended changes. In that case, recommend it if a load-bearing decision has a `redesign` verdict or if local `redesign` verdicts together govern a large share of the code. Recommend **keep** when the assessed evidence supports retaining the foundation and handling the remaining `redesign`, `simplify`, and `remove` items as ordinary maintenance.

Report **Undecided** when a missing verdict, unresolved constraint, or unverified claim could change which course is justified, or when none of the options clears its bar. Identify the decision or comparison it affects and the specific evidence that would settle it. An absent `redesign` verdict does not by itself support **keep**.

## First Moves

Give the recommended option an ordered list of first moves. For each: what it changes, what it unlocks, its risk, and the observation that shows it worked. For a redesign or rebuild, the first move is the cheapest step that tests the riskiest assumption, such as a spike on the hardest migration, before anything is committed.

When the assessment is undecided, make the first move a way to obtain the missing evidence.

## What Would Change the Recommendation

Name the events that should reopen it: a dependency reaching end of support, a requirement appearing or going away, usage data that settles an `unverified use` question, a planning constraint turning out different from the assumption used, or a measured result contradicting an unmeasured expectation.
