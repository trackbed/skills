# workflow:plan-investigations

Find out which audits and bug hunts are worth running in this repository, start the ones you pick, and merge what they find into one list.

**What this changes:** Planning is read-only. After you pick entries, it creates one Conductor workspace per pick and starts an investigation there; without Conductor it only prints the commands. `--collect` writes `INVESTIGATION_FINDINGS.md`. It never changes your code.

To write standalone prompts for a product question, use [product:investigation-prompts](product-investigation-prompts.md).

## Before you run it

- Run it inside a Git repository. The ranking uses file names and the last 90 days of history on the default branch, so unmerged work is not covered.
- Starting workspaces needs the Conductor app and its agent tools.
- Investigations run in parallel on your Mac and share your usage limit. The costs shown are estimates from how many agents each one launches, not measurements.

## Arguments

| Argument | Meaning |
| --- | --- |
| `[focus or budget]` | What to concentrate on, or how much to spend, in your own words. |
| `[<report-path> ...]` | With `--collect`: the report files to merge. Without paths, it reads the workspaces from your latest run. |

## Options

| Option | Effect |
| --- | --- |
| `--collect` | Merge the finished investigations instead of planning new ones. An investigation that only replied in chat is first asked to save its report in its own workspace. |

## Examples

```text
# Ask what is worth investigating here
/trackbed:workflow:plan-investigations

# Concentrate on one area
/trackbed:workflow:plan-investigations the sync engine

# Merge the results when the investigations have finished
/trackbed:workflow:plan-investigations --collect

# Merge reports from sessions you ran yourself
/trackbed:workflow:plan-investigations --collect AGENT_NATIVE_AUDIT.md DEPENDENCY_AUDIT.md
```

## What you get

- A table of three to five investigations, best first, each with why it fits this repository, a rough cost, and the command that runs it. Most are existing audit skills. Bug hunts use a brief that ships with this skill, because no audit covers bugs across a codebase.
- A question asking which to start. Nothing starts until you answer with your picks.
- A link to each new workspace. An investigation can stop to ask you something there.
- With `--collect`, a list of findings checked against one commit. Each `IF` entry cites its original findings. If two bug hunts both use `BH-001`, the report labels tell you which is which. Merged entries explain how one fix addresses all the observations.
- A record of what was left out and why. Design decisions stay separate. Suspected leaked credentials are counted but never copied.
- The skill checks what each older report covered, even when it found nothing. If that area changed or the check fails, the report marks coverage as partial. You can supply fresh reports or agree to a narrower scope.
- If fixes conflict, the skill asks you to choose. It saves your decision, moves rejected alternatives out of the active list and checks the revised report so a new session can use it.
- When the list is ready, commands to turn it into Pull Request plans (`/trackbed:code:breakdown-findings`) or Linear issues (`/trackbed:linear:breakdown-findings`). An empty list needs no planning.

Keep the workspaces until you have collected their results, because the reports live there.
