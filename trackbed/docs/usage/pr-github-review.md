# pr:github-review

Review someone else's Pull Request and get a verdict and draft comments. For your branch use `trackbed:pr:code-review`. For feedback on it use `trackbed:pr:github-review-reply`.

**What this changes:** Writes a local report by default. `--draft-review` creates a private pending review on GitHub. Submitting requires a separate request, here or in the review queue, unless you pass `--auto`, which posts the review without asking and marks it as automated.

Claude can also start it when you ask in chat to review someone else's Pull Request, or to pull its latest changes and re-review it. A review Claude starts follows the same rules for GitHub writes.

When the review produces inline comments, checking that the author can act on them adds about 30–50 minutes. Add `--no-clarity-check` to skip that step.

## Before you run it

- `gh` and `jq` are installed, and `gh` is authenticated.
- You run it from a clone of the Pull Request's repository.
- Linear access is needed only when the Pull Request links Linear issues. Without it, the report says what was not covered.

## Arguments

| Argument | Meaning |
| --- | --- |
| `[pr-number\|pr-url]` | The Pull Request to review. Without it, the current branch's Pull Request is used when it requests your review; otherwise you choose from the Pull Requests waiting for your review. |

## Options

| Option | Effect |
| --- | --- |
| `--subagent-model <model>` | Run the review agents on this model: a model class, a model ID, or `inherit`. See [Reviewer Models](../review.md#reviewer-models). |
| `--stack` | Review the whole stack the Pull Request belongs to: measure each layer, check what crosses layers, and plan the per-layer reviews. Combines only with `--inline` and `--visual`. |
| `--auto` | Run without questions and post the review: the inline comments, and an approval if that is the verdict. Everything posted says that you have not personally reviewed it. See [Posting without asking](../review.md#posting-without-asking). Cannot be combined with `--draft-review`, `--fresh`, or `--stack`. |
| `--draft-review` | Create the pending review with the draft inline comments without asking first. It stays unsubmitted. |
| `--no-clarity-check` | Skip the check in which fresh readers test each draft comment for clarity. That check takes about 30–50 minutes. |
| `--base <ref>` | Compare against `<ref>` instead of the Pull Request's target branch. Use it when the detected base is wrong. |
| `--categories a11y,ux,product,visual` | Limit the UI review to these categories, given as a comma-separated list. |
| `--code-only` | Skip the UI review even when UI files changed. |
| `--sequential` | Launch the reviewers one after another instead of at the same time. |
| `--fresh` | Ignore the existing review conversation and review the whole Pull Request as a first pass. |
| `--full` | Review the whole diff even when you reviewed this Pull Request before. Without it, a re-review covers only what changed since your last review. |
| `--since <commit>` | Review only what changed since this commit, usually the full `Reviewed head` from an earlier report, even if you never submitted that review. Cannot be combined with `--full` or `--fresh`. |
| `--include-bots` | Include comments from bots and apps when reading the conversation. By default only people's comments count. |
| `--all-threads` | Also include resolved threads and hidden comments in the conversation. |
| `--inline` | Reply with the report in the conversation and write no file. Cannot be combined with `--visual`. |
| `--visual` | Also write `GITHUB_PR_REVIEW_OVERVIEW.html`, or `GITHUB_STACK_REVIEW_OVERVIEW.html` with `--stack`, an interactive page of the same report. See [Visual Reports](../visual-reports.md). |
| `--keep-worktree` | Keep the temporary worktree on disk and report its path. |

A saved report can narrow a review only when it is untracked and matches the checksum saved for your GitHub account in this checkout’s Git directory. If the report lists incomplete coverage, the next re-review checks the whole diff again. Use `--inline` if the report path is tracked.

The code review it runs always uses the [`full` level](pr-code-review.md#options), whatever the Pull Request's risk.

## Examples

```text
# Review a Pull Request by number
/trackbed:pr:github-review 482

# Review it and create the pending review with the inline comments
/trackbed:pr:github-review 482 --draft-review

# Review it, post the comments, and approve it if nothing important is found
/trackbed:pr:github-review 482 --auto

# Map the whole stack before reviewing its layers
/trackbed:pr:github-review 482 --stack

# Re-review what the author pushed since your earlier review of 482
/trackbed:pr:github-review 482 pull the latest changes and re-review

# A shorter pass: code only, no clarity check, report in the conversation
/trackbed:pr:github-review 482 --code-only --no-clarity-check --inline
```

## What you get

- `GITHUB_PR_REVIEW_OVERVIEW.md` in the workspace’s Git-ignored `.context/` in Conductor or in the project root otherwise: a recommended verdict, findings by severity, the state of the open conversation, coverage of linked Linear issues, draft comments, and a prepared review body. With `--stack`, `GITHUB_STACK_REVIEW_OVERVIEW.md` instead, and no GitHub write at all.
- An offer to create one private pending review with the eligible inline comments. Before accepting, you can ask for changes, such as “Drop the comment about naming and show me the revised draft.” The skill updates the local report and asks again. Only you can see the pending review until you submit it. Its payload is kept under `.context/github-review-drafts/`, which must be ignored by Git.
- A submitted review only after you send a separate message such as `Post the prepared review to PR 482 as request changes`, when you pick the review in [`trackbed:pr:review-queue`](pr-review-queue.md#what-you-get), or with `--auto`. It never replies to or resolves threads; it hands you the prepared text.
- Your checked-out branch left as it is. The temporary worktree is removed unless you pass `--keep-worktree`.

**To re-review after the author pushes**, ask `Pull the latest changes and re-review`, in the same conversation or a new one. The skill fetches the new head and reviews only the commits pushed since your earlier review. That review can be the local report, even if you never submitted it. It also checks whether the earlier findings were addressed and reads the conversation again. As before, it offers to create a pending review. The report is replaced when you review another Pull Request; after that, pass the earlier `Reviewed head` with `--since`.

**To resume an interrupted single-PR review**, run the command again from the same clone with the same review options. For PR 482 with default settings, use `/trackbed:pr:github-review 482`. Leave off `--auto` and `--draft-review` to keep the result local. If a GitHub write had an uncertain outcome, inspect the PR first.

A matching run reuses saved work within 24 hours of its start and refreshes the GitHub conversation when in scope. If review inputs changed or resume was off, the review starts over. See [Resuming Interrupted Reviews and Audits](../review.md#resuming-interrupted-reviews-and-audits).

The [review guide](../review.md#reviewing-someone-elses-pull-request) covers re-reviews, the clarity check, and what the skill writes to GitHub.
