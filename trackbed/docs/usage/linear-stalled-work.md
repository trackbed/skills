# linear:stalled-work

Find the work your team started and then stopped moving: issues that left the backlog and have had no activity since, and open Pull Requests nobody has touched. Each one comes with why it is stuck and whose move it is. To pick unstarted work, use `trackbed:linear:next`. For the current state of your own open Pull Requests, use `trackbed:pr:review-queue --mine`.

**What this changes:** Nothing. It reads Linear and GitHub and replies in the conversation. It never moves, assigns, or comments on an issue, and never comments on, re-runs, merges, or closes a Pull Request.

## Before you run it

- The Linear MCP server is connected. See [MCP servers](../mcp-servers.md#linear).
- `gh` is authenticated.
- Run it inside a clone of the GitHub repository that carries the team's work. Outside a repository it still reads the Pull Requests attached to issues, but it cannot look for other stalled Pull Requests.

## Arguments

| Argument | Meaning |
| --- | --- |
| `[team]` | A team name, key, or ID. Without it, the only team is used, or you are asked. |

## Options

| Option | Effect |
| --- | --- |
| `--days <n>` | Count work as stalled after this many days without activity. The default is 7. |
| `--mine` | Report only issues assigned to you and Pull Requests you opened. |

## Examples

```text
# Find what has stalled in your team
/trackbed:linear:stalled-work

# Use a shorter window for the ENG team
/trackbed:linear:stalled-work ENG --days 3

# Check only your own issues and Pull Requests
/trackbed:linear:stalled-work --mine
```

## What you get

- A report in the conversation. No file is written and nothing changes in Linear or on GitHub.
- An opening sentence with the time of the check in UTC, the team, the window, and how many issues and Pull Requests are stalled. When nothing is stalled, it says so and stops.
- A table of stalled issues. An issue is in scope once it has left the backlog: it is in a started state such as In Progress or In Review, or queued in a state such as Todo. The report checks attached Pull Requests and also matches the issue key in repository titles and branch names, even when an older Pull Request is already attached. It is stalled when the issue, its comments, its sub-issues, and its Pull Requests have all been quiet for the whole window.

  | Column | Shows |
  | --- | --- |
  | Issue | The identifier and title, linked to the issue |
  | State | Its current state |
  | Owner | The assignee, or "unassigned" |
  | Left backlog | The date it left the backlog and how many days ago |
  | Last activity | How many days ago and what it was, including updates to sub-issues, or "none since it left the backlog" |
  | Why it is stuck | Blocked by an open issue, a stuck Pull Request, merged but not closed, a Pull Request closed without merging, started with no Pull Request, or queued and never started |
  | Next step | What to do next, and who does it |

- A table of stalled Pull Requests: the open ones in this repository that nobody has touched for the whole window and whose next step is not already shown in the issue table. A blocked issue keeps all its stalled Pull Requests in this table. For an issue with several stalled Pull Requests, only the one covered by the issue row is omitted. It shows the author, the linked issue and its state, when it was opened, its last activity, and why it is stuck: a draft, conflicts, failing CI, requested changes, a pending check, a missing review, or ready but not merged.
- The issue or Pull Request is bold in each row where the next move is yours. The report closes by naming the first of those steps without running it.
- Notes where the tables need them, such as an issue that is only possibly stalled because its Pull Request could not be read.

A Pull Request counts as touched when someone pushes, comments, reviews, or edits it, and a bot counts too. One that only a bot keeps touching is therefore not reported.
