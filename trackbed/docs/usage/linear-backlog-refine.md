# linear:backlog-refine

Prepare a team's backlog for planning. Check clarity, size, freshness, and readiness for unattended work. To pick work use `trackbed:linear:next`; to refine one issue use `trackbed:linear:issue-define`. To see which issues block the most work across the team, use `trackbed:linear:dependency-map`.

**What this changes:** Drafts changes first. Only updates Linear with `--apply` and approval of each batch.

## Before you run it

- The Linear MCP server is connected. See [MCP servers](../mcp-servers.md#linear).
- You are in the repository the issues are about. The skill reads the code to fill gaps in an issue. Without it, those gaps are reported as not checked.

## Arguments

| Argument | Meaning |
| --- | --- |
| `[team]` | The team's name, key, or ID. Without it, the only team is used, or you are asked which one. |

## Options

| Option | Effect |
| --- | --- |
| `--project <name>` | Grade only issues in this project. |
| `--label <name>` | Grade only issues with this label. |
| `--stale-days <n>` | Flag an issue as stale after this many days without an update. The default is 90. |
| `--limit <n>` | Collect at most this many backlog issues, least recently updated first. The default is 200 and the maximum is 400. |
| `--all` | Grade every matching backlog issue without a cap. Project and label filters still apply. Cannot be combined with `--limit`. |
| `--apply` | After the report, present the proposed changes one batch at a time and write the ones you confirm to Linear. |

## Examples

```text
# Grade up to 200 backlog issues from the ENG team
/trackbed:linear:backlog-refine ENG

# Grade the full matching backlog for one project
/trackbed:linear:backlog-refine ENG --project "Checkout" --all

# Look at one project only, and treat 60 days without an update as stale
/trackbed:linear:backlog-refine ENG --project "Checkout" --stale-days 60

# Grade, then apply the changes you approve batch by batch
/trackbed:linear:backlog-refine ENG --apply
```

## What you get

- An inline report for capped runs. With `--all`, the conversation gives the coverage and counts and links to a local report saved in batches. The detailed report includes issue grades, proposed actions, conflicts, drafts, and open questions.
- Separate counts for `agent-ready` and `agent-ready-with-owner-review` issues, each showing which can start now. A decision on finished work stays in the issue with the evidence the owner needs and the action that must wait.
- For each issue that is not ready for an agent: what is missing, what was checked, a draft that fills the gaps the skill could, and a question for a person about the rest, with the options to choose from. The report counts the issues that wait on an answer, on a decision between conflicting issues, or on something the run could not read.
- An updated proposal when you answer a question in the conversation, including questions about a proposed split child. With `--all`, the saved report reflects the updated proposal. Your answer reaches Linear only in a batch you approve with `--apply`.
- With `--all`, full coverage requires fetching every matching page, checking for conflicts across batches, and verifying a report entry for every collected issue. If the run stops early, it reports the gap and links to any saved results.
- Without `--apply`, no change in Linear.
- With `--apply`, the batches you confirm are written. Completed and canceled issues get a comment and move to the team's completed or canceled status. Rewrites replace the title and description. Splits create sub-issues under the original. Duplicates hand their unique detail to the issue that stays, then move to the team's duplicate or canceled status with a comment. No issue is deleted, and each one is reported as applied, partially applied, skipped, or failed.

Issues already in progress are left out. Use `/trackbed:linear:next` for both ready grades. Add `--autonomous-only` to limit results to work an agent can finish independently.
