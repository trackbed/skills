# Snapshot format

Use one JSON object. This fictional example shows a complete specification that is still waiting.

```json
{
  "team": "Engineering (ENG)",
  "gaps": [],
  "outside": { "OPS-8": "open", "ENG-7": "closed" },
  "issues": [
    {
      "id": "ENG-9",
      "title": "Choose a retention period",
      "state": "started",
      "owner": "Morgan",
      "grade": "human-only",
      "evidence": "Description requires a policy decision by the data owner. Morgan must choose the period.",
      "checks": "verified",
      "blocks": ["ENG-10"]
    },
    {
      "id": "ENG-10",
      "title": "Expire old logs",
      "state": "backlog",
      "grade": "agent-ready",
      "evidence": "Description specifies stale audit logs, cutoff behavior, deletion test and exclusion of billing logs. Latest comment confirms the design. Repository has the fixture. ENG-9 and OPS-8 are named prerequisites. Done when the boundary tests pass.",
      "checks": "verified",
      "blockedBy": ["ENG-9", "OPS-8"],
      "parent": "ENG-7"
    },
    {
      "id": "ENG-11",
      "title": "Document the agreed retention rules",
      "state": "backlog",
      "owner": "Unassigned",
      "grade": "agent-ready-with-owner-review",
      "ownerReview": {
        "role": "Data owner",
        "decision": "accept the proposed record",
        "evidence": "the rule table and boundary check results",
        "pause": "marking the record accepted",
        "revision": "ENG-11 updated 2026-12-30T14:15Z"
      },
      "evidence": "The issue fixes the record format and points to the rule table and boundary checks. The data owner must accept the record. ENG-10 must finish first.",
      "checks": "verified",
      "blockedBy": ["ENG-10"]
    }
  ]
}
```

- `team` is the resolved display name and key. `gaps` lists coverage problems such as incomplete pagination or unreadable relations, including affected identifiers. Use an empty list only after verifying coverage. Gaps suppress start recommendations and last-blocker claims.
- `issues` holds one row per open team issue. Required fields are `id` (current issue key), `title`, `state` (Linear state **type** of `triage`, `backlog`, `unstarted` or `started`), `grade`, `evidence` and `checks`. Include `url` (the returned HTTPS Linear issue URL), `owner` (display name, or exactly `Unassigned` when confirmed, because the suggested start prefers those issues) and the workflow state name in `status` when available. Keep evidence concise and cite its source. Include a next step for a gap. Use only the fields described here.
- Include `ownerReview` only for `agent-ready-with-owner-review`, including when blocked. Supply exactly the five nonempty strings shown above. Use the decision-maker’s name or role, the decision after “must”, the evidence after “after reviewing” and the action after “Pause before”. Cite the current issue update or reviewed change in `revision`. The assignee in `owner` may be different. Never infer acceptance from assignment, confirmation or an earlier revision. If details are missing, use `needs-refinement` and describe the gap in `evidence`.
- `checks` describes prerequisites **other than the listed blocking relations**. Use `verified` only when all other prerequisites are verified satisfied, `waiting` for a known outstanding prerequisite, or `unknown` for missing evidence. Name the prerequisite or uncertainty in `evidence`. A waiting or review state can prevent a new start even with no edges.
- For work already prepared and awaiting owner acceptance, set `"checks": "waiting"` even when the actual `state` is `backlog` or `unstarted`. Keep that state and the `ownerReview` details. Cite the prepared change and pending decision in `evidence`. A future acceptance step alone does not prevent initial preparation.
- Use arrays of issue keys for `blocks` (this issue blocks them) and `blockedBy` (they block this issue). Match `isBlocking` and `isBlockedBy` by direction. The builder merges reciprocal reads and repeated keys. Omit empty arrays. For context, use one `parent` key and arrays of `children`, `related` and `duplicates`. Verify every key against the read results.
- `outside` maps referenced keys absent from the team rows to `open` (confirmed active external issue), `closed` (terminal or archived), or `unknown` (unverified). If a canceled or archived issue still supplies a needed input, reflect that in `checks`. Missing keys count as unknown. Unverified blockers prevent starting.
- The builder counts each reachable open team issue once, including direct dependents and excluding the starting issue even in cycles. It ranks by reach, then direct count, then how many agent-ready backlog or unstarted issues have only that prerequisite left, then identifier. Its suggested start prefers confirmed unassigned startable blockers, then maximizes that last count, breaking ties by rank. The printed `owner` belongs to the suggested start. These are dependency counts, never promises of delivery.
- `startable`, `first` and `frees` remain autonomous only. `manual` lists blockers ready for manual preparation in impact order. `frees_manual` lists owner-review issues that would lose their last prerequisite. Neither changes the ranking. Partial coverage suppresses both kinds of start and release claims.
