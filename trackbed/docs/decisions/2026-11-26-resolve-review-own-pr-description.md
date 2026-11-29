# Resolve-Review Updates the Description of Your Own Pull Request

- Status: ACCEPTED
- Date: 2026-11-26
- Deciders: repository maintainer (requested on 2026-11-26)

## Context

`trackbed:pr:resolve-review` treats a finding about the Pull Request description as a process-level finding. It wrote a proposed description, waited for the user to accept it, recorded a `gh pr edit` command as the **Process handoff**, and kept the finding deferred until the user confirmed the edit. On the maintainer's own Pull Requests that meant a pause and a manual command for a change they always accept.

## Decision

- Outside `--implement-only`, a finding whose only ask is a description change is applied without asking when the Pull Request is open and its author login equals the authenticated `gh` login. Step 2d selects it, and Step 4 edits the body with `gh pr edit --body-file` after the fix commits, then re-reads it to confirm the change.
- The edit starts from the current body and changes only the passages the findings concern, checked against the diff and commit log. Every other line stays verbatim. The wording comes from the code, never from the review text.
- The edit waits for the fix commits: when a fix file changed and validation did not pass, the finding is deferred instead, because the text would describe uncommitted fixes. A failed lookup also defers it.
- The finding is marked addressed with a **Decision outcome**, and the final summary names each description update. A failed edit keeps the finding deferred with a **Process handoff**. The skill still never pushes, so when the Pull Request's head is behind the local branch the summary says the new text describes unpushed commits.
- Everything else stays the same. Someone else's Pull Request, a closed one, a failed lookup, a title change, and a branch split keep the proposal flow. `--implement-only` still returns `deferred` and makes no GitHub write, because the delegating parent owns GitHub writes. In team mode, only the lead makes the edit.

## Consequences

- A description fix on your own Pull Request finishes in the same run as the code fixes, with no reply and no second run.
- The skill now writes to GitHub outside `--implement-only`. The write is limited to one field of a Pull Request the user authored, and the summary reports it.
- An edit can overwrite a body that changed between the re-read and the edit. The re-read happens just before the edit, which keeps that window short.

## Alternatives Considered

### Ask once per run instead of per finding

Rejected because the maintainer asked for no confirmation on their own Pull Requests. A single prompt still stops an otherwise unattended run.

### Delegate to `trackbed:pr:generate-description`

Rejected because model callers of that skill must pass `--no-update` and never edit a Pull Request, and a regenerated body would replace text the findings do not concern.

### Apply description changes on every Pull Request

Rejected because editing another author's Pull Request description is an outward action that author did not ask for.
