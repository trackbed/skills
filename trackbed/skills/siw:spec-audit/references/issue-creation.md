# SIW Issue Creation (Step 6 detail)

Use this when `SKILL.md` reaches Step 6 and the audit found issue-eligible findings.

**Do not invoke this reference when `INLINE_MODE=true` or `APPLY_MODE=true`.** Inline runs are read-only previews. Apply-mode runs update spec files directly and must not write issue files or update tracker files.

## Eligibility

Only create SIW issues if ALL of these conditions are met:

- `siw/OPEN_ISSUES_OVERVIEW.md` exists (SIW workflow is active)
- `siw/issues/` exists or can be created
- `siw/LOG.md` exists or can be created
- Critical or Major findings were found, or a Minor finding preserves original Critical or Major severity via `**Severity Note:** [Deprioritized — capped at Minor from {original_severity}]`

These rules cover both `SPEC-NNN` findings and `PROD-NNN` product findings from `--product`.

## SIW Issue-State Protocol

Synced SIW issue-state contract (keep aligned across SIW issue creators): every SIW issue creation or tracker-visible issue update keeps the issue file, siw/OPEN_ISSUES_OVERVIEW.md, and siw/LOG.md synchronized as one issue-state change; partial write failures must be surfaced instead of accepted silently.

## 6.1 Ask User

If `AUTO_MODE=true`, skip this prompt and choose **Critical and major only** (this also includes Minor findings whose `Severity Note` preserves original Critical or Major severity).

If `SKILL.md` already collected a concrete Step 6 issue-selection choice (**Critical and major only**, **All findings**, **Let me select**, or **No issues**), honor that choice and skip this prompt. Do not ask the user twice.

A prior **Create SIW issues** routing choice is not a concrete issue-selection choice. Continue to this prompt so the user can choose which findings become issues.

Otherwise (`{S}` counts `SPEC-NNN` and `{P}` counts `PROD-NNN` findings; drop the product clause when `{P}` is 0):

```yaml
header: "Create SIW Issues"
question: "Found {S} actionable spec findings and {P} product findings. Create SIW issues for them?"
options:
  - label: "Critical and major only"
    description: "Create {N} issues for visible Critical/Major findings plus Minor findings that preserve original Critical or Major severity"
  - label: "All findings"
    description: "Create {N} issues including minor ones"
  - label: "Let me select"
    description: "Choose which findings become issues"
  - label: "No issues"
    description: "Keep the report only"
```

## 6.2 Preflight SIW Paths

Confirm `siw/issues/` and `siw/LOG.md` exist or can be created during publication. If either cannot be created, warn and skip Step 6 (report-only mode).

## 6.2.5 Determine Issue-Eligible Findings

Use the issue-eligible finding set selected from Step 6 in `SKILL.md`; do not create issues for findings that fail those selection rules.

## 6.3 Create Issue Files

For each selected finding:

1. Follow the shared `issue-publication.md` procedure with the helper path supplied by `SKILL.md`. For a `PROD-NNN` finding, apply the standard handled-finding skip rule under the publication lock: skip it and report the matched artifact if it carries an `Existing issue:` annotation that resolves to an existing `siw/issues/ISSUE-G-*.md` file, or a file matching `siw/issues/ISSUE-G-*-{finding-id}-*.md` exists. Treat an unresolved `Existing issue:` annotation as stale metadata: warn in the final summary, but do not skip the finding.
2. Reserve a `G` ID and use it for `G-{NNN}` below.
3. Create issue file `siw/issues/ISSUE-G-{NNN}-spec-{slugified-title}.md` using `assets/spec-issue-template.md`.
   - For a `PROD-NNN` finding, name the file `siw/issues/ISSUE-G-{NNN}-product-{finding-id}-{slugified-title}.md` and adapt the template: title prefix `Product:`, `**Related:** Spec Audit Report (Product)`, a Problem line naming the product sub-dimension and `PROD-{id}`, the finding's Product Impact in Context, and acceptance criterion `Follow-up spec audit with --product no longer reports PROD-{id}`.
   - If the finding carries `**Severity Note:** [Deprioritized — capped at Minor from Critical]`, set the issue priority to `High` and copy the `Severity Note` into the issue body.
   - If the finding carries `**Severity Note:** [Deprioritized — capped at Minor from Major]`, set the issue priority to `Medium` and copy the `Severity Note` into the issue body.
   - Assign each issue an explicit `Size` (`XS|S|M|L`) and `Parallelization` category (`Safe to parallelize | Must be sequential | Needs coordination`) so the generated SIW issue matches the current tracker schema.
   - Assign each issue an explicit `Mode`. **Default `AUTO`.** Most spec-revision findings are AUTO. Set `HITL — <one-line reason>` only when resolving the finding requires a concrete human-input step: an unsettled architectural/product decision, design review, a judgment call, manual testing that can't be automated, or external-system access. When unclear, choose `AUTO`. A finding's severity does not by itself make it HITL.

4. Update `siw/OPEN_ISSUES_OVERVIEW.md` with new issue rows.
   - For a brand-new modern section, use the 7-column modern schema including the `Mode` column (`# | Title | Status | Size | Priority | Mode | Related`); the `Mode` cell is `AUTO` or `HITL` (the reason lives in the issue body, not the table).
   - When a section already exists, match its column count exactly (legacy 5-col / pre-Mode 6-col / modern 7-col) and preserve it in place — do not migrate layouts or add a `Mode` column to a section that lacks one.
   - If `## General` already has a section-level `**Parallelization:**` line, treat that line as a roll-up summary for the whole section rather than a per-issue mirror.
   - Recompute it from all real `G-*` issue files after adding the new issue: if every issue shares the same section-level category/gating note, keep that shared summary; otherwise set it to `Mixed — see issue files for exact guidance`.
   - If the General section is still in its empty placeholder state (`_None_` row / no real issues yet), replace the default summary from `siw:init` with the first real issue's category.
   - If an existing legacy General section has no `**Parallelization:**` line, preserve that absence instead of inserting one.
5. Append `- Spec quality audit: created G-{NNN} for {finding-id}` under `## Current Progress` in `siw/LOG.md`, in `### Last Completed` if present.
6. Complete the shared verification, receipt, and release before processing the next finding. If publication fails, stop and surface the partial state in the completion summary, following the shared recovery steps.
7. After publication, annotate a `PROD-NNN` finding's report entry with `Existing issue: G-{NNN}`. If the report cannot be edited, warn in the final summary and include the finding id plus created issue id.
