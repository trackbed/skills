# Stall Causes

Give each stalled item the first cause that matches, reading its table top to bottom. A cause names who has to act, so every next step names that person: an assignee, a PR author, a requested reviewer, or "nobody" when no one holds the work.

The move is the user's when that person is the Linear user or the GitHub login the run resolved. Then give the command when the row names one. When the move is someone else's, name them and what they need to do; a command only helps the person who can run it. A bot that authored a PR cannot act on it: name the bot, and say that a maintainer has to decide.

When an issue's newest comment says what it waits for, such as a decision, a design, or an answer from outside the team, add that after the cause as a short quote with its date. The comment explains the stall; the table still decides the cause.

## Stalled Issues

| # | Cause | Applies when | Whose move | Next step |
| --- | --- | --- | --- | --- |
| 1 | Blocked | A blocker is not completed or canceled | The blocker's assignee | Name the blocker, its state, and its owner. The blocker is the work to move, not this issue. |
| 2 | PR stuck | The issue has an open PR | The open PR's row below | That PR's cause and next step. With several open PRs, use the one without activity the longest. |
| 3 | Merged, not closed | A PR of the issue merged and none is open | The issue's assignee | Close the issue, or name the work that remains. |
| 4 | PR closed unmerged | Every PR of the issue was closed without merging | The issue's assignee | Decide whether the work restarts or the issue goes back to the backlog. |
| 5 | Started, no PR | The state type is `started` and no PR was found | The issue's assignee | Ask whether work exists somewhere. Take the issue over with `$trackbed:linear:issue-to-pr <ISSUE-ID>`, which asks before it takes over a started issue, or add `--continue` where its branch is checked out. Otherwise move it back to the backlog. |
| 6 | Queued, not started | The state type is `unstarted` | The assignee, or nobody | Start it with `$trackbed:linear:issue-to-pr <ISSUE-ID>`, or move it back to the backlog. |

A blocker that is completed or canceled does not block. Leave it out of the cause, and mention the outdated relation only when the cause is "Merged, not closed".

## Open PRs

Use this table for each stalled PR and for the open PR of a stalled issue. Skip row 2 for a PR whose `mergeable` still reads `UNKNOWN` after the second read, and note that conflicts could not be ruled out.

| # | Cause | Applies when | Whose move | Next step |
| --- | --- | --- | --- | --- |
| 1 | Draft | `isDraft` is true | The author | Finish it and mark it ready for review, or close it. |
| 2 | Conflicts | `mergeable` is `CONFLICTING`, or `mergeStateStatus` is `DIRTY` | The author | Resolve the conflicts with the base branch, for example with `$trackbed:pr:shape-up` on the PR's branch. |
| 3 | CI failing | A check is in the `fail` or `cancel` bucket | The author | Fix the failing checks, named in the cause, for example with `$trackbed:pr:shape-up` on the PR's branch. |
| 4 | Changes requested | `reviewDecision` is `CHANGES_REQUESTED` | The author | Answer the review, for example with `$trackbed:pr:github-review-reply <pr-url>`. |
| 5 | Check pending | A check is in the `pending` bucket | Whoever owns that check | Name the pending check and ask its owner to inspect the latest run. A recent rerun may still be in progress. |
| 6 | Awaiting review | `reviewDecision` is `REVIEW_REQUIRED` | The requested reviewers, or the author when `reviewRequests` lists none | Name the reviewers. A reviewer who is the user runs `$trackbed:pr:github-review <pr-url>`. When none is listed, say that no reviewer is visible, and that the author confirms who reviews: `gh` leaves out a team or code-owner request this login cannot see. |
| 7 | Ready, not merged | Nothing above applies: the PR is approved or needs no review, and no check fails or is pending | The author | A merge decision. When `mergeStateStatus` is `BEHIND`, the branch is updated first, for example with `$trackbed:pr:shape-up`. When it is `BLOCKED`, say that GitHub still blocks the merge, for example on a required check that never reported or an unresolved conversation. |

For the user's own open PRs, `$trackbed:pr:review-queue --mine` also reads review threads and superseded check runs. Point to it when the user wants a more exact state than this table gives.
