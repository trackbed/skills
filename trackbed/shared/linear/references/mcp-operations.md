# Linear MCP Operations

Linear's MCP server has two tool catalogs, and a user may be connected to either. Skills name operations by the older catalog, such as `get_issue`. Hosts may add a prefix such as `mcp__linear__`.

## Rule

1. Match each operation by purpose, not by name. When the named tool is not listed, use the connected Linear tool that does the same job.
2. Read that tool's live schema before the first call and shape the inputs to it. The skill decides what to read or write; the schema decides how to pass it.
3. Treat Linear as unavailable only when no connected tool can do the job. Hosts can defer MCP tools, so search for them by server and purpose, not only by an older name.

A matching tool adds no permission. Make only the reads and writes the skill allows, and never replace an update with a delete, merge, or bulk tool.

## Old and New Names

| Purpose | Older catalog | Newer catalog |
| --- | --- | --- |
| Read an issue | `get_issue` | `RetrieveEntities` with type `Issue`; select the description, relations, and other fields you need |
| Search issues by text | `list_issues` with `query` | `SearchEntities` with entity type `Issue`; check each result's team |
| List issues by team, state, or assignee | `list_issues` | `ListIssues` with a `view` and `filter` |
| List sub-issues | `list_issues` with `parentId` | `RetrieveEntities` on the parent, selecting `subIssues` |
| Read comments | `list_comments` | `RetrieveEntities` selecting `comments`, or `QueryIssueActivity` |
| Read state history | `get_issue` with `stateHistory` | `QueryIssueActivity` with `history` |
| Create an issue | `save_issue` without `id` | `CreateIssue` |
| Update an issue | `save_issue` with `id` | `UpdateIssue` |
| Add a comment | `save_comment` | `PostComment` |
| List a team's statuses | `list_issue_statuses` | `RetrieveEntities` with type `Team`, selecting `issueStates` |
| Find teams | `list_teams`, `get_team` | `ListTeams` |
| List labels, projects, cycles | `list_issue_labels`, `list_projects`, `list_cycles` | `ListIssueLabels`, `ListProjects`, `ListCycles` |
| Read a document | `get_document` | `RetrieveEntities` with type `Document` |
| Identify the current user | `get_user` with `query: "me"` | `GetCurrentUser` |

## Differences in the Newer Catalog

- **Fields:** `DescribeEntityTypes` lists the fields each type accepts, and unknown names are rejected. An issue has `gitBranchName`, `parentIssue`, and `subIssues` in place of `branchName`, a parent, and children. Use `gitBranchName` wherever a skill asks for `branchName`.
- **State type:** an issue's `status` is only a string. Get the state's ID and type by matching that name exactly and uniquely, ignoring case, against the team's `issueStates`, where the type is `stateType`.
- **References:** writes take objects such as `{ "id": "<uuid>" }`, not names, `"me"`, or `TEAM-123` keys. Resolve each ID first.
- **Relations:** pass an array, `relationships` on create and `issueRelations` on update. Its entries are `isBlockedBy`, `isBlocking`, `isRelatedTo`, and `isDuplicateOf`, each holding the other issue's UUID; they replace `blockedBy`, `blocks`, `relatedTo`, and `duplicateOf`. Never send `unrelatedTo`: it removes every relation with that issue.
- **Labels:** create takes the full list. Update takes `add` and `remove` operations, so send only the difference from the current labels.
- **Description edits:** in place of a `patch` argument, `UpdateIssue` accepts `patch` operations inside `description`. A plain string replaces the whole body.
- **Lists:** `ListIssues` uses manual order unless you pass `orderBy`, and pages with `limit` (at most 50) and `skip` in place of a cursor. Read the `entity-filtering` guide with `ReadSkillGuide` before writing a `filter`.
