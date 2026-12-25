# Tracker Schema

Use this schema when writing `siw/OPEN_ISSUES_OVERVIEW.md`. Phase 6.2 of phase generation uses the phase generation rules. QA intake, audit resolution, spec audit, and bug triage use the single-issue rules.

Apply it only while the parent skill holds publication ownership, after re-reading the current overview and reserving final IDs. Derive the edit from that fresh state and verify it against every new issue file and the log before releasing ownership.

## Table Layout

- Inspect each existing section before appending rows.
- If a section already uses the **7-column** schema `| # | Title | Status | Size | Priority | Mode | Related |`, keep that schema and emit Mode for new rows.
- If a section already uses the **6-column** schema `| # | Title | Status | Size | Priority | Related |` (pre-Mode), preserve it for compatibility. Only migrate to the 7-column schema when the user explicitly requests a schema migration.
- If a section already uses the legacy **5-column** `| # | Title | Status | Priority | Related |`, preserve that schema and do not inject Size or Mode columns into that section.
- Use the 7-column schema for a new section. When appending to a tracker with legacy 5- or pre-Mode 6-column tables, match the existing dominant schema for the new section.

The `Mode` cell is `AUTO` or `HITL`. Keep any HITL reason in the issue file's metadata.

If you add any non-DONE issues to a phase section currently marked ` (DONE)`, remove the marker so the header stays accurate. Make this edit without prompting while publication ownership is held.

## Phase Generation

Add all new issues grouped by phase. Modern sections use one group-level `**Parallelization:**` summary. In append mode, preserve any existing summary exactly as written. If a legacy section predates that metadata, keep the line absent unless the user explicitly requests a schema migration.

## Single-Issue Updates

1. Use the reserved ID and the new issue file's metadata to add a `READY` row to `## General` for a `G` ID or the matching phase section for a phase ID. Apply the table layout rules above. If the section has an empty `_None_` row, replace it with the first real row. If the layout has a `Mode` column and the issue has no Mode, use `AUTO`.
2. Recompute the section's `**Parallelization:**` summary from all real issue files for that section, including the newly written file. If their categories and gating notes agree, use that guidance. Otherwise use `Mixed — see issue files for exact guidance`. A new modern section or a modern section getting its first issue uses that issue's guidance in place of any placeholder summary. Keep the summary absent in existing legacy sections that lack it.
3. If the overview write fails, stop the normal publication sequence. Report which of the issue file, overview, and log were written, then follow the [publication recovery procedure](issue-publication.md#recover).

## Examples

```markdown
# Open Issues Overview

## General

**Parallelization:** {Safe to parallelize | Must be sequential | Needs coordination}

| #     | Title   | Status | Size   | Priority   | Mode | Related |
| ----- | ------- | ------ | ------ | ---------- | ---- | ------- |
| G-001 | {Title} | READY  | {Size} | {Priority} | AUTO |         |
| G-002 | {Title} | READY  | {Size} | {Priority} | HITL |         |

## Phase 1: {Goal}

**Parallelization:** {Safe to parallelize after P1-001 | Must be sequential | Needs coordination}

| #      | Title   | Status | Size   | Priority | Mode | Related |
| ------ | ------- | ------ | ------ | -------- | ---- | ------- |
| P1-001 | {Title} | READY  | {Size} | High     | AUTO |         |
| P1-002 | {Title} | READY  | {Size} | Medium   | AUTO | P1-001  |

## Phase 2: {Goal}

**Parallelization:** {Safe to parallelize | Must be sequential after Phase 1 | Needs coordination}

| #      | Title   | Status | Size   | Priority | Mode | Related |
| ------ | ------- | ------ | ------ | -------- | ---- | ------- |
| P2-001 | {Title} | READY  | {Size} | High     | HITL | Phase 1 |

**Status Legend:** READY | IN PROGRESS | IN REVIEW | DONE

**Details:** See `siw/issues/ISSUE-{prefix}-XXX-*.md` files.
```

Legacy compatibility example when appending to an older 5-column tracker:

```markdown
## Phase 1: {Goal}

| #      | Title   | Status | Priority | Related |
| ------ | ------- | ------ | -------- | ------- |
| P1-001 | {Title} | READY  | High     |         |
| P1-002 | {Title} | READY  | Medium   | P1-001  |
```

When reading existing tracker rows in append mode, accept legacy title-case `Ready` and `In Progress` as `READY` and `IN PROGRESS`. Emit uppercase statuses for all new or updated rows.
