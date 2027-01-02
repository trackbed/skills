# linear:next

Rank unstarted issues assigned to you or unassigned by value, blockers, and readiness. By default, the shortlist includes both work an agent can finish independently and work it can prepare for an owner decision. To clean up the backlog first, use `trackbed:linear:backlog-refine`. To see which issues block the most work across the team, use `trackbed:linear:dependency-map`.

**What this changes:** Reports a shortlist. Confirming a Conductor launch starts a new workspace running `trackbed:linear:issue-to-pr` with `--ship`, including publication. Issues requiring owner review get a manual handoff only.

## Before you run it

- The Linear MCP server is connected. See [MCP servers](../mcp-servers.md#linear).

## Arguments

| Argument | Meaning |
| --- | --- |
| `[team or selection query]` | A team name, key, or ID, a request in plain words such as `find 5 agent-ready issues in Backlog`, or both. Without a team, the only team is used, or you are asked. |

## Options

| Option | Effect |
| --- | --- |
| `--state <name>` | Include only issues in this workflow state. Repeat the flag for several states. By default every backlog and unstarted state counts. |
| `--agent-ready` | Include both ready grades, the same as the default. |
| `--autonomous-only` | Include only issues an agent can finish independently. This takes precedence if you pass both flags. |
| `--interest <preference>` | Prefer this kind of work when ranking, such as `small bug fixes`. It filters only when you say `only`. |
| `--mine` | Consider only issues assigned to you. |
| `--unassigned` | Consider only unassigned issues. |
| `--both` | Consider issues assigned to you and unassigned ones. This is the default. |
| `--project <name>` | Consider only issues in this project. |
| `--label <name>` | Consider only issues with this label. |
| `--count <n>` | How many ready issues to find and rank. The default is 10 and the maximum is 25. |
| `--limit <n>` | Collect at most this many candidates each from your issues and from the unassigned ones, highest priority first. The default is 150 and the maximum is 250. |
| `--all` | Assess every matching issue in the backlog instead of stopping once enough ready ones are found. Cannot be combined with `--limit`. |

## Examples

```text
# Find both autonomous work and work needing owner review
/trackbed:linear:next

# Find five unassigned issues in either ready grade
/trackbed:linear:next ENG --agent-ready --unassigned --count 5

# Limit the shortlist to issues an agent can finish independently
/trackbed:linear:next ENG --autonomous-only

# Describe the selection in plain words
/trackbed:linear:next find issues in Backlog or To-do that are ready for autonomous implementation

# Check the whole backlog and prefer small bug fixes
/trackbed:linear:next ENG --all --interest "small bug fixes"
```

## What you get

- The filters that were applied and how much of the backlog was covered.
- One recommended issue with a plain-language summary, the reasons for the choice, and its readiness.
- Every result has a grade. `agent-ready` means an agent can verify all issue-specific criteria independently. `agent-ready-with-owner-review` means only the owner's decision on the completed work remains. Both follow the usual code review, CI and branch protections.
- The shortlist requires verified prerequisites, including those written only in the description. A missing design choice or required input still needs refinement.
- Up to four more ready issues that are independent of the recommendation and of each other.
- One value-ranked shortlist with an estimate of the UI/UX work in each issue, and the valuable issues that are not ready with what each one needs. Look for **Autonomous** or **Manual only** on the recommendation, parallel candidates and shortlist. An autonomous issue still needs workspace checks and your confirmation before launch.
- In a Conductor workspace that can start other workspaces, an offer to start the shortlisted issues an agent can finish. Each one you confirm gets a new workspace that runs `trackbed:linear:issue-to-pr` with `--ship`. Local launches require Conductor 0.95 or later and the `CreateWorkspace` tool.

With `--count 1`, a manual issue can rank first and leave no launch offer. Use `--autonomous-only --count 1` to rank only autonomous work from the outset.

For example, an issue might specify exactly when poll results become visible and require the product owner to accept the resulting decision record. The handoff tells you who decides, what they review and where work stops.

> Owner review (ENG-42): The product owner must accept the proposed record after reviewing rule coverage and check results. Pause before marking it accepted.

Start that work manually with `/trackbed:linear:issue-implement ENG-42`. The [implementation workflow](linear-issue-implement.md) checks the live issue and keeps it open until the owner decision is recorded and requested changes are verified.
