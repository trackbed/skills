# Let the Model Start a GitHub Review of Someone Else's Pull Request

- Status: ACCEPTED
- Date: 2026-12-17
- Deciders: repository maintainers

## Context

`trackbed:pr:github-review` is model-disabled because it can create a pending review and submit a review on GitHub. The repository keeps side-effecting skills model-disabled by default. The standing exceptions cover [orchestration children](2026-08-29-model-invocable-orchestration-children.md) and [ADR authoring](2026-11-02-model-invocable-adr-authoring.md).

A reviewer's common follow-up after a review is "pull the latest changes and re-review". The skill can now re-review only the commits pushed since an earlier review, including one that was never submitted. However, a plain request in chat could not start it, so the reviewer had to remember and type the command. The maintainer wants that plain request to work.

Each GitHub write in this skill already has its own gate. Invoking the skill is never confirmation. A pending review needs `--draft-review` or a yes to the Step 12 offer. A submission needs a separate message that names the action, the Pull Request, and the event, and a bundled checker verifies that message.

## Decision

- `trackbed:pr:github-review` is model-invocable and stays user-invocable.
- The model invokes it only when the user's current message asks to review someone else's Pull Request, or to pull the latest changes on one and re-review it.
- A model caller passes the Pull Request the user named and the user's request. It adds a flag only when the user's message asks for that behavior, and never adds `--draft-review` on its own initiative.
- No parent workflow may delegate to this skill under this exception.
- Model invocation changes routing only. The GitHub Write Gate, the pending-review offer, and the submission confirmation apply unchanged.

## Consequences

- "Pull the latest changes and re-review" works in plain chat, including in a new session.
- The skill's name and description enter every session's model-visible skill list.
- The model can start a long review on its own: delegated reviewers, a Linear audit, and a clarity check of about 30–50 minutes. The description limits routing to explicit review requests.
- The rule against adding `--draft-review` is an instruction, not a platform-enforced check. A focused test pins it in `SKILL.md`, but cannot prove a run obeyed it. Submission stays behind the bundled confirmation checker in either case.

## Alternatives Considered

### Keep the skill model-disabled

Rejected because the reviewer had to type the command for every follow-up review. A plain request in chat did nothing.

### Make a separate model-invocable re-review skill

Rejected because it would duplicate the review workflow and its write gates. Only how the review starts differs.
