# Handled Audit Findings

Classify a finding from the active audit run, the last top-level report block when runs were appended. A finding is handled if any of these conditions holds:

- It carries `**Status:** [Auto-fixed]`.
- It carries `**Status:** [Applied directly]`, a legacy read marker only.
- It carries `**Status:** [Contested]`.
- An existing issue under `siw/issues/` covers the finding. Look up candidates by the full issue ID in `Existing issue:`, by a filename such as `siw/issues/ISSUE-G-*-{finding-id}-*.md`, or by searching issue text for the report path and finding ID or the source location. Confirm that the issue describes the same gap and matches the finding's source evidence, such as a spec section, a product screen, or a requirement and code evidence in a legacy implementation audit. The linked issue can be open or closed.

If the annotated issue file is missing or covers a different gap, the annotation is stale. Report it in the run summary and keep the finding eligible unless another condition applies.

Leave handled findings out when selecting work to apply, issues to create, or open gaps to feed into discovery. Keep their evidence available in the report. Before an issue creator skips on an issue-file match, confirm the match through the early duplicate check in `issue-publication.md`. Repeat the check under the publication lock before reserving an ID. Read-only consumers check the files directly.
