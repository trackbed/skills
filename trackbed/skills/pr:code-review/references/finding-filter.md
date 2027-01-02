# Finding filter

One step between the primary reviewers and aggregation. A script passes the findings that cite a changed line, the orchestrator judges the rest, and the same step checks every kept suggestion for slop. It launches no agent.

## 1. Write the findings

Use short unique IDs such as `F1` and `F2`. Save every primary finding to a JSON array outside the working tree. Use `[]` when every reviewer returned zero findings. Do not merge, drop, or reword findings here; aggregation does that later.

```json
[
  {
    "id": "F1",
    "reviewer": "silent-failure-hunter",
    "location": "src/example.js:40-44",
    "summary": "The retry swallows the last error"
  }
]
```

- `location` is a repository-relative `path:line` or `path:first-last`, `PR description`, or `review-scope`. Use an array when a finding cites several places.
- Keep the full raw record, with every field and standalone marker such as `OVERENGINEERING`, under the same `id` in your notes. The filter adds to that record and never replaces it.

## 2. Sort

Run `node "$REVIEW_SKILL_DIR/scripts/review-execution.js" sort "$REVIEW_RUN" --findings "$FINDINGS"`.

The helper compares each location with the committed, staged, unstaged, and untracked changes since the merge base. It reads each of those diffs, so an edit undone by a later one still counts. It returns two lists:

- `passed`: at least one cited line was added or changed, the file is new, or the finding is about the change as a whole (`PR description` or `review-scope`). These stay. Do not judge their relevance, even when a reviewer marked one `NOTICED BUT NOT TOUCHING`.
- `judge`: every other finding, with the reason in `why`.

## 3. Judge the `judge` list

Decide only whether the change under review caused the finding. Do not re-evaluate whether the finding is right.

**Keep** it when the change makes the defect reachable, depends on the unchanged code for correctness, alters its behavior, or makes a comment or document false. Neither an unmodified file nor distance from a changed line makes a finding pre-existing.

**Filter** it only when you can show one of these:

- `pre-existing`: the same problem is in the merge-base version, and the change neither introduced nor exposed it. Read the base with `git show "$MERGE_BASE:path/to/file"`.
- `out-of-scope`: the file is not part of the change, and nothing in the change reaches it.

Rules:

- **When unsure, keep it.** A missing line number or an unfinished trace is not a reason to filter.
- **Every filtered finding needs evidence**: the base line as `path:line`, or why the change cannot reach the code. For a protected subject (`Protected-subject findings` in `review-discipline.md`), read that line in this step instead of relying on a reviewer's label.
- **Judge the finding, not your own work.** If you wrote the change earlier in this conversation, that is not evidence that a problem was already there.
- **Stacked layers:** when `STACK_CONTEXT` reports `stacked`, code from a layer below is `pre-existing`. Name that layer's branch and Pull Request in the reason.

## 4. Check suggestions for slop

For every kept finding, ask whether following its suggestion would add one of these to the code:

- comments that repeat the code
- checks or error handling for something that cannot happen, or that local practice does not use and no concrete failure path justifies
- casts or ignores that silence a type error
- an abstraction, option, or wrapper with one use
- naming, structure, or logging unlike the surrounding file

Write a warning only when you are clearly confident. A warning is advice to the reader and never removes a finding.

## 5. Record

```json
{
  "relevance": {
    "F2": { "verdict": "keep", "reason": "src/new.js:12 is the first caller" },
    "F3": {
      "verdict": "filter",
      "category": "pre-existing",
      "reason": "The same unchecked read, and the change does not call it",
      "evidence": "merge base src/old.js:88"
    }
  },
  "slop": {
    "F1": "none",
    "F2": "Defensive overkill: the caller already validates the value"
  }
}
```

`relevance` has one entry for each finding in `judge`. `slop` has one entry for each kept finding, `"none"` when there is nothing to warn about. For an empty findings array, use `{"relevance": {}, "slop": {}}`.

Run `node "$REVIEW_SKILL_DIR/scripts/review-execution.js" filter "$REVIEW_RUN" --findings "$FINDINGS" --judgements "$JUDGEMENTS"`.

The helper sorts the findings again, checks the judgements, and records the `filter` stage. It refuses a missing judgement, a filtered finding without evidence, and any attempt to filter a passed finding. A refusal records nothing, so correct the file and run the command again.

Continue with the `kept` list it returns. List every entry in `filtered` under `## Filtered (Pre-existing/Out-of-scope)` on its own line, also when two share a location: `- NOTICED BUT NOT TOUCHING: <location>: <description> - <reason>; <evidence> [<id>]`. Copy the location and `id` exactly as recorded, and join several with `, `. The seal rejects a report that leaves one out.

## 6. Account for kept findings

After aggregation, include one line per kept filter ID under `## Relevance Filter`. Link each active finding to its final Finding ID. Merged duplicates can share a destination. A finding removed later needs one explicit disposition with a concrete reason. Use `addressed`, `settled`, `policy`, `refuted` or `redundant` only when the existing review rules justify it. Keep the previous-review and policy reporting too. Omit these lines for an empty kept list.

```text
- Filter disposition: F1 -> CR-001
- Filter disposition: F2 -> CR-001
- Filter disposition: F3 -> addressed: previous CR-012 was fixed in restore.js:42
```
