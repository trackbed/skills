# pr:review-queue

Find Pull Requests waiting for your review. The default view lists personal requests in this repository, not requests to a team. Use `--mine` for your own Pull Requests and one next action for each.

**What this changes:** Reads GitHub, and posts finished reviews as comments only when you pick them. It never approves, requests changes, reruns jobs, or merges. In local Conductor it can start review workspaces for the changes you confirm.

## Before you run it

- Both modes need authenticated `gh` and Python 3.9 or later. With `--mine`, Git is needed and worktrees are named only for the repository you run it in.
- Run it inside a clone of a GitHub repository, or pass `--repo` or `--all-repos`.
- Finished reviews can be posted only for the repository you run it in, and only when `trackbed:pr:github-review` ran in a worktree of that repository, as Conductor workspaces do.
- The Conductor part needs a local Conductor workspace whose agent has Conductor's workspace tools. Without them the report is the same, minus the `Workspace` column and the offer.

## Arguments

| Argument | Meaning |
| --- | --- |
| `[OWNER/NAME#N ...]` | Pull Requests to look up again by number, such as `acme/web#412`. On a recheck, pass every Pull Request from the previous report. |

## Options

| Option | Effect |
| --- | --- |
| `--mine` | Report your own open Pull Requests instead: one state, one next action, and the eligible local worktree for each. Takes no Pull Request refs. |
| `--repo OWNER/NAME` | Search this repository instead of the one you run it in. |
| `--all-repos` | Search every repository your GitHub login can read, grouped by repository. Cannot be combined with `--repo`. |
| `--since ISO-8601` | Also include Pull Requests you reviewed that changed since this time, and ones that requested you and closed since then. With `--mine`, also include your Pull Requests that closed since then. On a recheck, pass the snapshot time of the previous report. |

## Examples

```text
# Show the open Pull Requests in this repository that request your review
/trackbed:pr:review-queue

# Show the queue for another repository
/trackbed:pr:review-queue --repo acme/web

# Show the queue across every repository you can read
/trackbed:pr:review-queue --all-repos

# Show where each of your own open Pull Requests stands and what it needs next
/trackbed:pr:review-queue --mine

# Recheck since the last report, including two Pull Requests it listed
/trackbed:pr:review-queue --since 2026-11-12T09:30:00Z acme/web#412 acme/api#87
```

## What you get

- A report in the conversation. No file is written, and nothing changes on GitHub until you pick reviews to post.
- An opening sentence with the snapshot time in UTC, how many Pull Requests wait on you, and how many of those look ready for review. On a recheck, it also says what changed since the last report.
- A table per repository that always has these columns:

  | Column | Shows |
  | --- | --- |
  | PR | The number and title, linked to the Pull Request |
  | Author | Who opened it |
  | Linear issue | The linked issue, or "none found" |
  | CI | Green, running, failing, cancelled, or none |
  | Waiting | How long it has waited on you |
  | Ready? | "Yes", "Probably", or "No", with the reasons |
  | Your part | Not reviewed, a pending review you never submitted, your open threads, or a re-request |
  | Workspace | In Conductor only: the review workspace and where its review stands, or "none" |

- Finished items in a separate "No longer waiting on you" table.
- Notes where the table needs them, such as a failing check that looks like a flake, and a suggested order for working through the queue.
- In Conductor, an offer to start reviews for the Pull Requests that have no workspace, look ready, and have no pending review of yours. After you answer yes and name which, each one gets its own new workspace that runs `trackbed:pr:github-review` on it. Those reviews only report: they post nothing to GitHub until you confirm, in their own workspace or in the queue chat.
- An offer to post complete reviews when any are ready. See "Post finished reviews" below.

**Post finished reviews.** Run the queue again once reviews have finished. Check the repository and sending account, then read the verdict, review text and inline comments. Each preview links to its report. Your next message in the same chat picks the reviews.

When every preview is complete, you can post them all in one reply.

```text
post all as comments
```

If any preview is incomplete, name only complete reviews. For example, if 412 and 415 are complete and 418 is incomplete, use this reply and inspect 418 in its own workspace.

```text
post 412 and 415 as comments
```

- Every review is posted from your account as a comment review with its inline comments, even when its verdict is to approve or request changes. It carries no notice that an AI agent wrote it. To approve, request changes, or edit a comment, use the review's own workspace.
- On a mixed list, “all” or a selection that includes an incomplete review posts nothing. When none are complete, the queue offers no posting action. Findings left out because GitHub cannot anchor them stay in the report and do not by themselves make a review incomplete.
- Separate numbers with commas or “and”. A range such as “412:415”, an exception such as “all except 412” or a combined request to post and start workspaces does nothing.
- If a result is missing or uncertain, inspect GitHub first. Never retry the batch. Re-list and confirm only reviews you know did not go through.
- These are skipped, with the reason: a review that has not finished, a Pull Request with new commits or a new target branch since its review, one where you have a pending review, and one whose latest commit you already reviewed.
- Reviews that ran with `--inline`, `--auto`, or plugin version 1.6.0 or earlier cannot be posted from the queue. Post those in their own workspace.
- The review's own chat needs no answer afterwards. If you confirm there anyway, it finds the posted review and does not post it twice.

With `--mine`, the report instead has one table per repository with these columns:

| Column | Shows |
| --- | --- |
| PR | The number and title, linked to the Pull Request |
| State | Draft, conflicts, CI failing, AI feedback, human feedback, CI running, behind, awaiting review, ready, or unknown |
| Next action | Run `/trackbed:pr:shape-up` in the worktree, reply with `/trackbed:pr:github-review-reply`, your merge decision, wait, recheck when GitHub has not computed the merge state, nothing for a draft, or no eligible worktree with the reason |
| Worktree | The clean local worktree that has the branch checked out at the published head, or why there is none |

Rows where the next move is yours come first. The [state list](../../skills/pr:review-queue/references/author-mode.md) gives the order in which the states apply and the JSON fields a timer can read without a model.

Both scripts emit `passing` and `pending` in place of `green` and `running`. If you consume reviewer snapshots, update the values you match in `ci`. For author snapshots, update `ci.state` and accept `schemaVersion: 2`.

The [review guide](../review.md#your-review-queue) explains how the waiting time, the readiness estimate, your part, and CI are read.
