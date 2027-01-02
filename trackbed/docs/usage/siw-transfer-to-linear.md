# siw:transfer-to-linear

Move an approved spec and issue set from `siw/` to Linear once, not as a continuing sync. To prepare the issue set use `trackbed:siw:generate-phases` or [follow a complete example](../tutorial-plan.md).

**What this changes:** `--dry-run` previews only. A confirmed transfer writes the project, documents, milestones, and issues in Linear and records each transfer locally. Deletes nothing.

## Before you run it

- The Linear MCP server is connected and can create projects, milestones, and issues. See [MCP servers](../mcp-servers.md#linear). `--dry-run` also works without it and marks the Linear details as `UNVERIFIED`.
- The SIW directory holds a spec file or `OPEN_ISSUES_OVERVIEW.md`.

## Arguments

| Argument | Meaning |
| --- | --- |
| `[siw-dir]` | The SIW directory. The default is `siw`. A value that is not an existing directory and contains no path separator is read as a project name. |

## Options

| Option | Effect |
| --- | --- |
| `--project <name-or-id>` | Use the existing Linear project that matches this ID, slug, or exact name. If none matches, a project with this name is created. |
| `--team <team>` | The Linear team that owns the migrated work: a name, key, or UUID. Without it, the only team is used, or you are asked. |
| `--dry-run` | Print the migration plan and stop. No Linear writes or local marker changes. |
| `--skip-done` | Leave out issues whose SIW status is `DONE`. By default every issue is migrated. |
| `--skip-existing` | Offer matches by normalized title for unique unmarked issues. A title alone needs your confirmation. Every run checks existing markers and reserves their targets. |
| `--retry` | Same as `--skip-existing`. Use it to resume a migration that stopped partway. |

## Examples

```text
# Review the migration plan without writing to Linear
/trackbed:siw:transfer-to-linear --dry-run

# Migrate siw/ into a named project owned by one team
/trackbed:siw:transfer-to-linear --project "Notification System" --team ENG

# Inspect a partial transfer before resuming
/trackbed:siw:transfer-to-linear siw --project "Notification System" --team ENG --dry-run --retry

# Resume after resolving uncertain writes and reviewing the revised plan
/trackbed:siw:transfer-to-linear siw --project "Notification System" --team ENG --retry
```

## What you get

- The migration plan shows what will be created, reused, updated or skipped, duplicate content, local references and files that cannot be migrated. Reused projects and milestones stay unchanged unless you approve an update.
- The retry preview separates verified blocking edges and related links from remaining writes. Resolve uncertain pairs and confirm the Linear workspace before anything is written.
- In Linear: the project, Documents for the main spec, the supporting specs, selected specs from `siw/contracts/`, and `LOG.md`, milestones for the phases, and the issues. Dependencies are kept as text and, where the Linear tools support it, as native relations.
- A `## Linear Transfer` marker in each source file for a newly created issue. If a create succeeded before the marker was saved, verify the returned ID and approve the repair separately. If its outcome is unknown, the transfer pauses even if the title no longer matches.
- A result with the project URL, counts, unresolved rows and any text-only relations. Missing or unreadable evidence prevents a clean result. Keep the retry ledger if an issue write fails.

Only after a clean migration does it suggest retiring the local files with `trackbed:workflow:cleanup-artifacts` and `--siw`. Then implement with `trackbed:linear:issue-implement` or `trackbed:linear:issue-to-pr`. The [SIW guide](../siw.md#transfer-to-linear) covers the migration in full.
