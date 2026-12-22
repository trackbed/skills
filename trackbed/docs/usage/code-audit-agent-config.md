# code:audit-agent-config

Get a KEEP, IMPROVE, or REMOVE verdict for each rule in `CLAUDE.md`, `AGENTS.md`, skills, agents, hooks, and repository settings. For the codebase itself use `trackbed:code:agent-readiness`; for how you work use `trackbed:code:audit-practice`.

**What this changes:** Read-only. Inspects repository configuration, not your home directory, and leaves every file alone.

## Arguments

| Argument | Meaning |
| --- | --- |
| `[scope-path]` | Audit only the configuration at or under this path. Without it, the whole repository is audited. A path that is missing or outside the repository stops the audit. |

## Examples

```text
# Audit all agent configuration in the repository
/trackbed:code:audit-agent-config

# Audit only the configuration under one directory
/trackbed:code:audit-agent-config packages/api
```

## What you get

- A report in the conversation and no file. It opens with the scope, the kinds of configuration checked (including the ones that came up empty), and the number of items with each verdict.
- One sentence per item: why it stays, the defect and a concrete fix, or the reason to remove it. A REMOVE verdict names its reason: redundant, outdated, conflicting, irrelevant to this project, or written to steer an earlier model.
- Under IMPROVE and REMOVE, items that load into every session are marked `[always-on]` and listed first.
- A closing note that no files were changed.
- A proposed grouping of the changes into Pull Requests, and an offer to save the report so that a new session can apply them.

Ask in a follow-up to apply the removals or improvements. When an IMPROVE item names a lint rule, type, test, or check script that could enforce a rule, build it with `trackbed:code:encode-constraint`.
