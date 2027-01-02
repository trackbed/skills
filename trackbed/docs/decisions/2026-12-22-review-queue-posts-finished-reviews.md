# Let the Review Queue Post Finished Reviews as Comments

- Status: PROPOSED
- Date: 2026-12-22
- Deciders: repository maintainer (not yet agreed; proposed by the agent that built it)
- Extends: [2026-11-21-review-queue-conductor-workspaces.md](2026-11-21-review-queue-conductor-workspaces.md) (creating workspaces was the skill's only write)

## Context

`trackbed:pr:review-queue` can start one review workspace per Pull Request. Each review then asks for its own confirmation in its own workspace. On 21-22 December 2026 one queue chat started 21 review workspaces, and the user sent each one the same reply apart from the Pull Request number, asking it to post the prepared review as a comment.

[`--auto`](2026-12-22-github-review-auto-mode.md) does not solve this. It counts only in the user's own message, the queue may not add it, and it posts without the user seeing the verdict.

The existing rules leave two places where the confirmation could be given once. The [model-invocation record](2026-12-17-model-invocable-github-review.md) lets no parent workflow delegate to `trackbed:pr:github-review`, and the review queue never messages a chat.

The Markdown report alone cannot be posted safely. It names each comment's location and text, but which comments GitHub can anchor is recorded only as prose. Conductor's review workspaces are Git worktrees of one repository, so a process in the queue's workspace can find the others with `git worktree list`.

## Decision

1. **Post from the queue chat.** The user's approval stays in the chat that acts on it. No approval crosses chats, the queue still messages no chat, and the ban on delegating to `trackbed:pr:github-review` is unchanged.
2. **The review saves what it would post.** After each report write, `trackbed:pr:github-review` saves the review body, the eligible comments, the reviewed head, the target branch, the verdict, and the report's digest in the worktree's own Git directory. The report's reviewer stamp already lives there. A report changed after the save invalidates the record. `--inline` and `--auto` runs save nothing.
3. **The user picks after seeing the verdicts.** The queue shows the sending account and repository, each verdict, the full review body and inline comments, any omitted findings count, and a report link. The user's next message in that chat picks which to post.
4. **A script reads the pick.** `finished-reviews.py` gets the reply verbatim. The whole reply must be one plain request to post. “All” is available only when every preview is complete. On a mixed list the user must name complete reviews. Incomplete reviews go back to their own workspaces. A single checksummed offer binds the ordered review IDs and their original eligibility so dropping an incomplete row cannot silently narrow “all”. Anything else refuses the whole reply, so "all except 412", "412 as approve", or "post 412 only; comment on 415" posts nothing. Unlike the confirmation in the review's own chat, the event may be left out, because only one is possible.
5. **Comments only.** The script has no option for another event. A review that recommends changes or an approval is posted as a comment review.
6. **Skip and report.** The script posts nothing for a Pull Request without a saved review, with a head or target branch that changed, with a pending review from the user, or whose head the user already reviewed. It also refuses a review whose content differs from what was offered. It checks at the offer and again before each post, and never retries.
7. **No automated-review notice.** The user confirms the preview in the queue. The confirmed route also carries no notice. The offer says so.
8. **No duplicate from the review's own chat.** That chat does not learn about the post. Its two posting routes now stop when GitHub already has a submitted review from the user on the same head with the same body.

## Consequences

- A batch of complete reviews needs one reply. Approving, requesting changes, and editing a comment still happen in the review's own workspace.
- The preview exposes the inline comments, but confirmation cannot tell us whether the user read them. If that should be disclosed to authors, the notices of `--auto` are the model.
- `trackbed:pr:review-queue` is model-invocable and now has a GitHub write. The model can start the skill and make the offer. Only the script can post, and only from a reply it accepts.
- The script cannot tell who wrote the reply it is given. That it is the user's own message, passed unchanged, is an instruction that tests pin but no code enforces. The same holds for the existing confirmation checker.
- Reviews finished before this change, and reviews in another repository or a separate clone, have no record the queue can find. They are posted in their own workspace.
- Two chats that post the same review in the same few seconds could both pass the check.

## Alternatives Considered

### Pass the approval on to each review chat

The queue chat would message each picked review chat, which would verify the user's approval in the queue chat's transcript before posting, as [Showtime's handoff](../../shared/git/references/showtime-handoff.md) does.

Rejected. It adds a second relayed approval, and this one would authorize a GitHub write that other people see. The queue would have to message chats, and `trackbed:pr:github-review` would have to accept another skill as a caller. The transcript check would be made by the model in every review chat, while a script can check a reply in the queue chat. It would also resume every review chat, with its whole review in context, to make one API call each. Its advantage is that the review chat holds all the state and learns the outcome. The saved record and the duplicate check cover those needs.

### Let the queue add `--auto` when it starts the reviews

Rejected. The user would approve the posts before any verdict exists, and `--auto` can approve a Pull Request.

### Read the comments out of the Markdown report

Rejected. The model writes the report, and which comments are eligible is prose. A parser that misreads one would post a comment the review had left out, or make GitHub reject the whole review.

### Offer approvals and change requests too

Rejected. An approval counts toward merging and a change request blocks it, so each deserves a look at that one review.
