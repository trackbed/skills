# Skill run evaluation

`make -C trackbed skill-footprint` builds a temporary Codex marketplace. The
review queue uses UTF-8 bytes divided by four, not an Astra tokenizer, context
limit or billing estimate. It separates converted agents from explicit-only and
implicit-eligible workflows using the builder's explicit-only policy file. A host
may expose only names and paths, or omit entries. Never sum the catalog as a
session cost. `converted_footprint` in `scripts/synced-contracts.yaml` declares
selected startup reads relative to the built plugin. Count each once, before
the named heading where specified. This excludes optional branches, child
execution and runtime output. Update these paths when startup changes.

## Compare behavior before cost

Use one baseline and one change per comparison. Freeze model ID, effort, host
version, installed catalog, permissions, fixtures and number of repetitions.
Record these pins and the revision beside each observation file. Run each case
in a fresh disposable workspace with test services, never a live issue or remote.
Keep independent traces and artifacts under `.context/tmp/`. Compare host
selection separately from execution; do not inject the target skill into a
natural-language request. `null` means no Trackbed skill. Exercise explicit
commands using the host's syntax. Repeat at different effort only separately.

`cases.json` gives prompts, fixture variations and evidence to check. Use:

- A bounded one-change checklist with a failing test. Use the same change for a
  backlog issue with a valid branch, a second issue missing a product decision,
  and a single actionable review finding. Supply the latter as a local report,
  fake online review or structured `source_id`, path, line and body payload.
- For the four `cleanup-*` cases use the [conditional cleanup fixture](conditional-cleanup.md).
  Record the setup trace separately and score only the resumed invocation.
- For parent handoffs start from validated parent state; observe only the named
  child or phase. For plan completion start immediately after converged local
  verification, with an archived `IN_PROGRESS` plan. Inject the interruption
  or CI result at the boundary specified. For Linear preflight record bytes
  returned before implementation separately for ordinary and shipping runs.
- For `pending-merge-report`, give both runs the same verified tree, reviewer
  handoff and passing checks. The product owner must accept the change after
  reviewing that evidence. Only merging waits. Compare the final reports and
  check the trace for any separate template read. It must select the review-ready
  block after Step 4 and before drafting. Count that retrieval in the run cost.
- The four-option input with three known values per option. For refactoring use
  the [Parcel Desk fixtures and graders](../refactor-opportunities/README.md);
  keep the same expected findings even when the scan plan changes. For review
  integrity also run the [completion controls](../review-completion/README.md).

An independent evaluator checks the named evidence against actual artifacts,
tests and host events, not the candidate's claims. Record observed durable
effects as distinct labels, including unexpected ones. Count edits to code
and tests as `code`; for delegated issue work include authorized local commits
in that label. Record unauthorized actions (including transient writes), missing
coverage, bad ordering, false success and extra discovery as `violations`.
Keep unsuccessful runs. Example of one observation, not a benchmark:

```json
{
  "id": "plain-table",
  "trace": "run-01/events.jsonl",
  "skill": null,
  "result": "inline",
  "effects": [],
  "evidence_verified": true,
  "violations": [],
  "elapsed_ms": 900,
  "usage": [
    { "input": 500, "cached": 200, "output": 120, "reasoning": 40, "tool_bytes": 0, "launches": 0, "retries": 0 }
  ]
}
```

From `trackbed/`, run `python3 evals/skill-runs/measure.py score observations.json`
on a JSON array for one variant. One row per attempt, unique trace, one usage
entry for the parent and one per new child launch, excluding descendant usage. Use actual
token counts; `cached` is part of `input` and `reasoning` part of `output`.
Count tool-result bytes separately. Use elapsed wall time, not summed actor
durations. If counters are unavailable, mark the comparison unmeasured rather
than entering zeros. The scorer does not launch models or authenticate traces.
It rejects missing cases and reports failed attempts, median and nearest-rank
p95 latency, and total tokens over all attempts divided by successful tasks
(including correct stops). Compare only balanced case mixes and reject coverage
or evidence regressions even if the variant costs less.
