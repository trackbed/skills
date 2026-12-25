# Filter Review Findings in One Step Without an Agent

- Status: PROPOSED
- Date: 2026-12-24
- Deciders: repository maintainer (pending)
- Decision review: 2027-01-20
- Would replace: [2026-10-21-filter-role-model-default.md](2026-10-21-filter-role-model-default.md)

## Context

After the primary reviewers return, `trackbed:pr:code-review` launched two more agents. `trackbed:pr-relevance-validator` classified every finding as caused by the change or not. A second `trackbed:deslop-reviewer` run, in meta-review mode, added warnings to suggestions and never removed one. The [execution evidence record](2026-09-08-review-execution-evidence.md) requires both stages, and the [risk-routed convergence record](2026-10-20-risk-routed-review-convergence.md) lets a run skip them only when no finding reaches them.

### What the two agents cost and did

Claude Code transcripts on one Mac, 2026-12-21 to 2026-12-24. The window is short and token shares are weighted estimates.

- 56 sessions ran `trackbed:pr:github-review`. The validator was 109 of their 1,432 subagent launches and about 5.5% of their review cost. The meta-review was 91 launches and about 1.7%.
- 76 of 118 validator runs had a summary table that could be parsed. They filtered 95 of 937 findings, and 47 of the 76 filtered nothing.
- 66 of 98 meta-review runs could be parsed. They flagged 158 of 945 suggestions.
- A validator run cost a median of about 220,000 weighted tokens and a meta-review about 84,000.

### Replay against the script

The recorded commits were still available for 98 of the 118 validator runs, so the new sorting code ran on their real diffs.

| Question | Result |
| --- | --- |
| How many raw reviewer findings need judgement? | 384 of 1,947 (20%), in the 81 runs whose findings had readable locations. Median 3 per run. |
| How many runs need no judgement at all? | 15 of 81 |
| Of 99 findings a validator filtered, how many still go to judgement? | 76 |
| How many sit on a changed line and now pass? | 19 |
| How many are about the Pull Request description or whole scope and now pass? | 4 |

The 19 were mostly old problems on lines the change had moved, rewrapped, or partly fixed. The reviewer had already labelled at least 14 of them pre-existing. Two were rated Important.

The 99 were read from the validators' free-form replies and located by hand. Filtered findings without a usable location are missing. The validators' reasons were read but not checked against the code, so the replay shows what changes, not which side was right.

## Decision

One `filter` stage replaces `relevance` and `slop-meta`. It launches no agent.

- **A script passes findings on changed lines.** `review-execution.js sort` compares each location with the committed, staged, unstaged, and untracked changes since the merge base. One changed line in a cited range is enough. New files, `PR description`, and `review-scope` findings also pass. Nothing can filter a passed finding for relevance.
- **The orchestrator judges the rest.** It keeps a finding when unsure. Filtering needs a category, a reason, and evidence: the merge-base line, or why the change cannot reach the code.
- **The same step checks suggestions for slop.** Every kept finding gets a warning or an explicit `none`. A warning never removes a finding.
- **The helper records the stage.** Only `review-execution.js filter` can complete it. It sorts again and refuses missing judgements, filtering without evidence, and filtering a passed finding.
- **The step cannot be skipped.** It also runs on zero findings, where it costs one command. The seal fails without it, and fails when the report leaves out a filtered finding.

`trackbed:deslop-reviewer` stays a primary reviewer of the diff and loses its unused meta-review mode. `trackbed:pr-relevance-validator` stays for `trackbed:pr:product-review`, `trackbed:pr:convention-review`, and `trackbed:code:copy-review`, which do not change.

### Why the orchestrator judges

- **An agent would still launch most of the time.** 66 of the 81 replayed runs had something to judge, and the slop check needs every kept suggestion, so "only when needed" would save little.
- **The remaining work is small.** With a median of three findings, one agent launch costs more than reading a few base lines. The orchestrator's context was already a median of about 274,000 tokens at this point, so each extra turn costs roughly 27,000 weighted tokens; a few turns stay below one validator run.
- **The orchestrator already decides more than this.** It merges, regrades, and drops findings during aggregation.

The cost is independence. An agent has not seen the discussion, while an orchestrator that wrote the change may prefer to call a problem old. The rules above limit that: it cannot touch findings on changed lines, it must cite evidence, and every filtered finding stays in the report. The helper checks that evidence is present, not that it is true.

## Consequences

- A review launches up to two fewer agents. In the measured sessions both stages together were about 7% of review cost, and the orchestrator's own work takes back part of that.
- More findings stay active. In the replay, 23 of 99 formerly filtered findings would have stayed: about one extra finding for every four runs.
- Moved or reformatted code counts as changed, so old problems in it are reported.
- Slop warnings come from the model that writes the report, not from a specialist prompt. No replay measured whether it warns as often.
- Ledgers from older plugin versions are rejected. An interrupted or already sealed review from before the update needs a fresh run.

## Open Question

Should a finding on a changed line go to judgement when its own reviewer marked it `NOTICED BUT NOT TOUCHING`? That would send at least 14 of the 19 back to judgement. It is not built, because the approved rule passes every finding on a changed line, and validators sometimes overruled that label.

## Alternatives Considered

### One agent, launched only when a finding needs judgement

Keeps an independent reader. Rejected on the launch rate above. It is the fallback if the orchestrator filters wrongly.

### Keep both agents on a cheaper model

This is the 2026-10-21 proposal. It lowers the price of each launch but keeps both launches and the waiting. Its label-agreement replay was never run.

### Drop the filter and report everything

Rejected. 76 of the 99 filtered findings were on lines the change did not touch, and reporting them as active would widen the review's scope.

## If Accepted

- Add the amendments drafted in the execution evidence and risk-routed convergence records.
- Mark the 2026-10-21 record as superseded by this one. Its question about the validator in product and convention review then closes without a change.
- Move this record to Settled Decisions and update the code-review completion row there.

## Decision Review

On 2027-01-20, count how often the orchestrator filtered a finding, check a sample of those against the merge base, and compare the slop warning rate with 158 of 945. Return to the single agent if the sample shows findings filtered wrongly.
