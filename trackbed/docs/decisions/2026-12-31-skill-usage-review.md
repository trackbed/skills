# Check usage monthly and review the catalog quarterly

- Status: ACCEPTED
- Date: 2026-12-31
- Deciders: repository maintainers

## Context

The [October proposal](2026-10-28-monthly-skill-improvement-review.md) would select up to five skills by usage and cost each month. That could catch recurring friction before the affected release ages out of the evidence window. Waiting for reported incidents alone could miss the same friction entirely.

The [usage report](../hooks.md#skill-usage-stats) cannot distinguish a quiet week from a week of lost records. Its warning pools hosts. Suppose two hosts each contribute 21 records a week. Losing every record from one host leaves 21, still above a quarter of the usual 42. We have no verified trial outcome or current adoption estimate.

## Decision

Keep the [usage portrait's cadence](2026-07-06-skill-usage-portrait.md). This decision supersedes the October proposal. There is no monthly quota, ranked work queue or required public log.

### Monthly evidence check

The evidence owner checks the current 30-day and 90-day reports. Read warnings and skipped or unreadable input **before** filtering by host, invocation channel or running plugin version. A successful exit, even with `--strict`, can accompany a capture warning.

Check which releases and skills were actually available on each host during the window. Compare like channels across hosts. Codex records explicit prompts, while Claude Code can also record Skill tool events. Look for independent evidence that expected activity reached the recorder. If coverage is unknown, a spelling is unresolved or records are missing, repair the evidence first. Defer decisions that depend on the affected counts. Never fill a gap with zeros or infer the running release from the source checkout.

### Workflow failures and follow-up

The workflow owner investigates a verified failure when it occurs. Contain safety risks immediately, even after one occurrence. For work suggested by usage patterns, require reliable coverage and a specific contract defect in at least two independent sessions or three distinct asks on the latest or preceding release. Check that the host and contract are comparable. Retries of one ask count once.

Try one reversible change at a time. Record the baseline, expected result and regression check. Add a static test when it can catch the failure. Once the release carrying the change has been in use for at least two weeks, repeat the measurement on that exact release, even if the skill has fallen out of frequent use. Pause if coverage is inadequate. Revert the experiment on recurrence or new safety risk.

### Quarterly catalog review

The catalog owner reviews core, emerging, observe and sunset candidates under the [catalog shape policy](2026-07-29-skill-catalog-shape.md#require-evidence-in-catalog-shape-changes). Structural changes still require current dated reports, relevant counts, alternatives, routing and safety differences, and an adoption review date for emerging skills.

Give emerging work a full quarter. Preserve rare safety paths and [practice exercises](0001-audience-model.md) with a distinct purpose, owner and review date. Check consumers and recent maintenance before acting on weak signals. Neither zero recorded use nor cost alone justifies retiring a skill.

## Optional private record

Try this once at the next trend check. Repeat the counts for each relevant skill, host, release and channel. Mark missing evidence as unknown. Keep the record local and omit prompts, paths, session identifiers and raw diagnostic text. Drop the extra record if it would require sensitive data or if two checks pass without changing a decision.

```text
Check date and evidence owner:
Skill, host, running release and invocation channel:
30 days — covered dates, invocations and distinct sessions:
90 days — covered dates, invocations and distinct sessions:
Capture — independent check, warnings, skips, unknowns and gaps:
Decision and reason — investigate / observe / preserve as showcase / defer for evidence:
Action owner, next review date and reversal condition:
If testing a change — metric, baseline, target and regression check:
Follow-up — exact release, remeasurement date, result and stop condition:
```

## Consequences and reconsideration

Some defects may wait longer for attention. Reconsider monthly selection only after two monthly checks with consent and reliable coverage. Hide a week of activity and verify that the same work still qualifies. At equal effort, monthly selection must find at least one more verified recurring problem than either quarterly review or incident response alone. Require zero avoidable interventions and follow-up showing improvement without safety regression.

The next question is whether each host can independently count eligible dispatches. With explicit consent, a local weekly comparison by host, running release and channel could reconcile those counts with matched, unknown and rejected events and days covered. For one skill, distinguish that target from the rest on both sides. If both sources share a detector or are silent, coverage remains unknown. This decision introduces no new collection.
