# code:outside-view

Find problems a structured audit missed. Readers in fresh conversations explore without a rubric, then compare their complaints with the latest ranked `trackbed:code:refactor-opportunities` audit.

**What this changes:** Writes a report with score history and blind spots. Does not edit code.

## Options

| Option | Effect |
| --- | --- |
| `--subagent-model <model>` | Run the in-repo raters on this model: a model class, a model ID, or `inherit`. See [Reviewer Models](../review.md#reviewer-models). |
| `--raters N` | How many in-repo raters to launch, from 3 to 6. The default is 4. |
| `--output <path>` | Write the report to this path instead of the default `OUTSIDE_VIEW_REPORT.md`. A path outside the working tree needs your confirmation. With `--visual`, the page goes beside it under the same name. |
| `--visual` | Also write `OUTSIDE_VIEW_REPORT.html`, an interactive page of the same report. See [Visual Reports](../visual-reports.md). |
| `--compare <report-path>` | Compare the complaints with this report instead of the latest `CODEBASE_WEAKNESS_REPORT.md` in the project root or `.context/`. |
| `--cross-model` | Allow one extra rater from a different model family, which sends source files to that provider. It runs only when the host can run that model fully isolated; otherwise the run continues without it and says why. |

## Examples

```text
# Rate the codebase with the default four raters
/trackbed:code:outside-view

# Use six raters and also write the interactive page
/trackbed:code:outside-view --raters 6 --visual

# Compare with a weakness audit stored somewhere else
/trackbed:code:outside-view --compare docs/audits/CODEBASE_WEAKNESS_REPORT.md
```

## What you get

- `OUTSIDE_VIEW_REPORT.md` in Git-ignored `.context/` in a Conductor workspace, or in the project root elsewhere. It carries forward run history from the latest prior report in either location. It holds each rater's score from 1 to 10, the complaints grouped by in-repo support (`consensus`, `split`, or `single-voice`) or marked `cross-model only`, the strengths, and what each rater looked at.
- A comparison with the weakness audit: each cluster is marked as covered by it, filtered out of it, or a blind spot. An in-repo blind spot that returns in two or more consecutive comparable runs comes with a suggestion for where to encode it, such as a lint rule or an audit signal.
- A reply with the report path, the mean score and its trend, the top three clusters, the number of blind spots, and anything that ran in a reduced way.

The run needs at least three usable in-repo ratings. If all raters finish or fail and fewer than three qualify, the run closes and leaves the earlier report untouched. Running the same command again starts fresh. Cross-model ratings appear separately and never affect the quorum, scores or support counts. Run `trackbed:code:refactor-opportunities` with `--ranked` first for a weakness audit comparison.

When resume is available, repeating an interrupted run with the same inputs reuses finished ratings. The skill replaces the report and its history together. If the interruption came just after replacement, resuming uses the saved report without adding a duplicate row.

Readers must start without the conversation. If instructions may have loaded or tool restrictions are uncertain, the report explains the limitation and marks the quorum as qualified. This includes Codex. You still get the current observations and audit comparison.

Score trends and automatic promotion suggestions need consecutive runs with documented controls and matching host version, model, launch settings, rating protocol and successful rater count. A qualified run, a change in those conditions or an older row without comparison data breaks the series. Earlier scores and complaints remain in history.
