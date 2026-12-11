# Work Context Profiles

Work Context is an optional metadata section in SIW specs that tells downstream tools what type of work this is and which quality dimensions matter most. It lives in the spec as a `## Work Context` table, set during init and editable anytime.

## Profile Definitions

| Profile | Work Type | Default Maturity | Priority Dimensions | Deprioritized Dimensions |
| --- | --- | --- | --- | --- |
| Production Feature | Production | Full Lifecycle | All 8 active | None |
| Prototype / Spike | Prototype | Early Exploration | Actionability, Technical Design | Completeness, Testability |
| Internal Tool | Internal Tool | Varies | Actionability, Clarity | None |
| Tech Debt / Refactor | Refactor | Maintenance | Technical Design, Testability | Scope |
| Documentation / Process | Documentation | Varies | Clarity, Completeness | Technical Design |

### Profile Notes (default content for the Notes field)

- **Production Feature**: _(empty)_
- **Prototype / Spike**: "Focus on proving the concept works. Keep implementation rationale explicit while completeness and test coverage may mature later."
- **Internal Tool**: "Built for internal team use. Keep the problem and decision rationale explicit; market-fit analysis is not required."
- **Tech Debt / Refactor**: "Focus on safe transformation. Document why the change is needed and the constraints that define it."
- **Documentation / Process**: "Focus on clear, complete documentation. Technical implementation details are secondary."

## Section Format

The Work Context section appears in the spec after `## Overview` and before `## Objectives` (or `## Linked Specifications` for slim specs):

```markdown
## Work Context

| Attribute               | Value                            |
| ----------------------- | -------------------------------- |
| **Work Type**           | {work_type}                      |
| **Maturity**            | {maturity}                       |
| **Priority Dimensions** | {comma-separated list}           |
| **Deprioritized**       | {comma-separated list or "None"} |
| **Notes**               | {freeform context or empty}      |
```

## Parsing Instructions

Downstream tools that consume Work Context should:

1. Look for a `## Work Context` heading in the spec file(s)
2. Parse the Markdown table for attribute values. Match attribute names with or without bold formatting.
3. If the section is **not found**, default to Production Feature profile (all dimensions active, full rigor)
4. If the section is found but malformed, warn and fall back to Production Feature defaults
5. The Notes field is informational — it does not change tool behavior

## Downstream Behavior Rules

### spec-audit

- During aggregation, cap Critical or Major findings at Minor when all affected dimensions are deprioritized. Record `original_severity` and place `**Severity Note:** [Deprioritized — capped at Minor from {original_severity}]` immediately after the Severity line in each capped report entry. If a merged finding affects any non-deprioritized dimension, keep its normally assigned severity and list all affected dimensions.
- Add a "Work Context Applied" section at the top of `AUDIT_SPEC_REPORT.md` showing detected profile and severity adjustments
- Use the prompt block below for explorer subagents, dimension auditors, and the cross-reviewer. Fill in the values from the spec. Omit the block when Work Context is Production Feature or unspecified.

```text
## Work Context Adjustments

Work Type: {work_context.work_type}
Priority dimensions: {work_context.priority_dimensions}
Deprioritized dimensions: {work_context.deprioritized}

For deprioritized dimensions, assess and report severity normally. Tag each finding with **[Deprioritized — cap to Minor during aggregation]** so the lead can apply the cap after recording the original severity.

For priority dimensions, apply strict scrutiny and flag even small gaps. Tag each finding with **[Priority dimension]**.

Evaluate the remaining dimensions as usual.
```

### product-review

- **Work Types `Prototype` and `Refactor`**: offer to skip Product and continue the readiness audit. If the user proceeds with Product, run it with full rigor.
- **Internal Tool**: under "Target User Clarity," check that the spec identifies the development team as the target user. Skip market segmentation and persona research. Under "Problem/Solution Fit," judge the tool against team productivity needs and skip competitive analysis and market alternatives.
- **Documentation / Process**: focus on Scope Correctness and Success Criteria Quality. Cap User State Modeling and Critical Moments Coverage findings at Minor.
- **Production Feature**: no adjustments.
- Add a "Work Context" note at the top of the report.

### discovery

#### Quality gap map

- When building the quality gap map, order gaps using Work Context priority:
  1. Critical gaps in priority dimensions (always first)
  2. Major gaps in priority dimensions
  3. Critical gaps in normal dimensions
  4. Major gaps in normal dimensions
  5. Critical gaps in deprioritized dimensions (include only if Critical)
  6. Skip Major/Minor gaps in deprioritized dimensions unless all other gaps are resolved
- Select the top 3-5 gaps from this ordered list for interview focus
- When choosing interview topics from this gap map, skip deprioritized dimensions unless a Critical-severity gap exists.

#### Discovery interview confidence

Match the Work Type value to the closest profile in Profile Definitions, accepting values from either the Work Type or Profile column. Default to Production Feature. Treat legacy `Priority Dimensions` and `Deprioritized` values as interview ordering hints only. Use the normalized profile to classify the seven discovery dimensions:

| Profile | Critical Dimensions | Can Deprioritize |
| --- | --- | --- |
| Production Feature | All | None |
| Prototype / Spike | Problem Understanding, Outcome Vision, Scope Boundaries | Risk Awareness, Constraint Awareness |
| Internal Tool | Problem Understanding, Scope Boundaries, Priority Alignment | Stakeholder Clarity (beyond immediate team) |
| Tech Debt / Refactor | Scope Boundaries, Constraint Awareness, Risk Awareness | Stakeholder Clarity, Priority Alignment |
| Documentation / Process | Problem Understanding, Outcome Vision, Scope Boundaries | Constraint Awareness, Risk Awareness |

When choosing interview topics by confidence, skip deprioritized dimensions unless they're at Low.

### generate-phases

Phase count and task sizing by profile:

- **Production Feature**: 3-5 phases (default). Each phase results in demoable, tested software.
- **Prototype / Spike**: 2-3 phases. Larger, more exploratory phases. Phase 1 proves the core concept. Acceptance criteria focus on "does it work" over "is it production-ready." Skip polish and documentation phases.
- **Internal Tool**: 3-4 phases. Prioritize getting to a working tool fast. Phase 1 is the happy-path core workflow.
- **Tech Debt / Refactor**: 2-4 phases ordered by risk. Phase 1 tackles the highest-risk transformation with rollback capability. Include explicit rollback verification in phase acceptance criteria.
- **Documentation / Process**: Phases map to document sections or workflow stages. Each phase produces a reviewable deliverable.

Pass Work Context to the review subagent so it can validate phase count and task sizing appropriateness.

#### Breakdown review

- For prototypes, do not flag broad task scope or missing test tasks.
- For refactors, verify each task has rollback safety.

## Auto-detection Heuristics

During init, suggest a profile based on `project_description` keywords:

| Keywords | Suggested Profile |
| --- | --- |
| prototype, spike, experiment, proof of concept, POC, try out, explore, exploratory | Prototype / Spike |
| internal, developer tool, devtool, tooling, script, automation | Internal Tool |
| refactor, tech debt, migration, cleanup, upgrade, modernize | Tech Debt / Refactor |
| doc, documentation, process, runbook, playbook, guide | Documentation / Process |
| _(default)_ | Production Feature |
