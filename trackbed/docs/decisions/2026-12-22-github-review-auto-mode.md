# Let `--auto` Post a GitHub Review Marked as Not Personally Reviewed

- Status: ACCEPTED
- Date: 2026-12-22
- Deciders: repository maintainers

## Context

`trackbed:pr:github-review` prepares a review of someone else's Pull Request and posts nothing until the user confirms. A submission needs a separate message that names the action, the Pull Request, and the event. The [model-invocation record](2026-12-17-model-invocable-github-review.md) kept that gate.

The maintainer wants to start a review and have it finish on its own: comments posted, and an approval given when that is the conclusion. The maintainer also requires that readers can tell the user has not personally reviewed what was posted. A review from a person's account otherwise reads as that person's judgment.

The [risk triage record](2026-09-28-pr-risk-triage.md) left auto-approval of low-risk changes undecided, because it needs an approving identity and changes branch-protection trust. This decision is narrower. The user names a Pull Request someone else wrote, and the approval comes from that user's own account.

## Decision

- **Opt-in per run.** `--auto` runs the review without questions and submits it. It counts only in the user's own message that started the run, including the same message sent again by `/loop`. A model caller adds it only when the user asks for auto mode by name.
- **Approval or comments (maintainer's request).** An `APPROVE` verdict approves. Every other verdict is posted as a comment review. A `REQUEST CHANGES` verdict is stated in the notice but never submitted as a change request, because the request named only comments and approvals, and a change request blocks the merge until the user acts.
- **Disclosure is code, not prose.** `post-auto-review.py` is the only route for an automatic submission. It opens the review body and ends every inline comment with a notice that an AI agent wrote it and that the account's owner has not personally reviewed it.
- **Approval needs a complete review.** A failed or degraded review pass withholds the approval. So does text in the Pull Request or a linked issue that tries to steer the review, because no person stands between that text and the approval. Every automatic run searches the whole Pull Request for such text, whatever its review scope and whether or not it was resumed. The script marks an incomplete review on GitHub and refuses to approve with it, and the next automatic run then covers the whole Pull Request. A local report alone could not carry this, because reviewing another Pull Request overwrites it.
- **Refuse unsafe states.** The script posts nothing on the user's own Pull Request, one that is not open, a head that moved, a target branch that changed, one with a pending review from the user, or a head the user already reviewed. The same checks run before the review starts.
- **One submission only.** Replies, thread resolution, dismissals, change requests, metadata edits, pushes, and merges stay outside `--auto`.
- The confirmed route is unchanged, and its reviews carry no notice.

## Consequences

- An approval can reach GitHub before any person has read the diff. GitHub counts it toward required reviews and cannot tell it from a personal one; only the notice does. A repository that needs a person's approval must say so in its own rules.
- A wrong approval or comment is public before the user sees it. The local report records exactly what was posted.
- An automatic review counts as the user's last review, so the next run covers only newer commits unless `--full` is set or that review was marked incomplete. A review the user confirmed personally carries no such mark.
- The limits on when `--auto` counts, and the two conditions that withhold an approval, are instructions that tests pin but no code enforces. The notices, the refused states, the choice of event, and the incomplete mark once `--incomplete` is passed are enforced by the script.
- Auto-approval by risk tier, and a separate approving identity, stay undecided.

## Alternatives Considered

### Ask the model to write the disclosure

Rejected because a rewrite or a resumed run could drop or soften it. The disclosure is a requirement, so the script adds it after the last edit.

### Put the notice only in the review body

Rejected because an author often reads an inline comment on its own, in the diff or in a notification, without the review body.

### Submit change requests too

Rejected for now. It would block a colleague's merge on findings that no person has checked, and the maintainer did not ask for it.

### Accept the confirmation phrase in the invoking message

Rejected because the event would have to be named before the review exists. `--auto` lets the verdict decide between an approval and comments.
