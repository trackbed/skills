---
name: siw:transfer-to-linear
description: One-way migration of a local SIW project into Linear. Creates one Linear project, migrates the main spec, supporting specs, selected contract specs, and decision log as Linear Documents, rewrites SIW-local markdown references to Linear Documents where possible, creates milestones from SIW phases and issues from SIW issues (with native relations when supported), writes minimal Linear transfer markers back to migrated source issues for retry safety, then prompts to retire the local siw/ files via /trackbed:workflow:cleanup-artifacts --siw. Linear becomes the source of truth; this is not a two-way sync. Use when moving a planned SIW initiative into Linear for good. Not for implementing issues, defining new SIW issues, or generating an issue breakdown.
trackbed-summary: "Move a planned SIW initiative into Linear for good: one project with its documents, milestones, and issues. One-way."
argument-hint: "[siw-dir] [--project <name-or-id>] [--team <team>] [--dry-run] [--skip-done] [--skip-existing|--retry]"
disable-model-invocation: true
user-invocable: true
---

# Migrate SIW Project to Linear

Move approved planning artifacts into one Linear project. After successful verification, Linear owns ongoing work.

## Workflow Boundaries

**This command migrates tracking and planning artifacts into Linear, then hands off removal.**

- **DOES**: Read SIW markdown artifacts, create or update one Linear project, migrate the main spec, supporting specs, selected contract specs, and decision log as Linear Documents under that project, create project milestones from SIW phases, create Linear issues for local SIW issues, rewrite migrated SIW markdown references to Linear Documents where possible, record dependencies and `Related:` links as text in issue descriptions and as native blocking and related relations when the Linear tooling supports them, inventory non-markdown SIW artifacts that cannot be migrated, write Linear issue markers back to migrated source issue files, verify the writes, and prompt the user to run `/trackbed:workflow:cleanup-artifacts --siw`.
- **DOES NOT**: Implement code, define new SIW issues, generate an issue breakdown, delete `siw/` files itself, keep a two-way sync, or silently overwrite unrelated Linear work.

Present the migration plan and obtain approval before any write, including local marker repairs. A dry-run only prints the plan. This one-way transfer uses issue markers and an in-memory ledger for recovery.

## Input Handling

`$ARGUMENTS` may contain:

- `siw-dir`: optional path to an SIW directory. Default: `siw`.
- `--project <name-or-id>`: use or update an existing Linear project if it matches; otherwise create with this name after approval.
- `--team <team>`: Linear team name, key, or UUID.
- `--dry-run`: build and print the migration plan without creating or updating Linear records and without prompting for removal.
- `--skip-done`: omit issues whose SIW status is DONE. Default is to migrate everything, including DONE issues.
- `--skip-existing`: offer normalized title matches for unique unmarked issues in the target team/project. Verify markers and check Document and milestone names on every run.
- `--retry`: alias for `--skip-existing`. Neither flag establishes the outcome of an interrupted write.

If a positional argument is an existing directory, treat it as `siw-dir`. If it contains a path separator but does not exist, stop and report the missing path instead of reinterpreting it. Otherwise treat it as a project-name hint.

## Phase 1: Validate Prerequisites

1. Verify the SIW directory exists.
2. Verify at least one permanent spec file or `OPEN_ISSUES_OVERVIEW.md` exists under the SIW directory. If not found, stop and suggest `/trackbed:siw:init`.
3. Verify Linear tools are available:
   - Read tools: list teams, list projects, list milestones, list issue labels, list issue statuses, and the connected workspace when a workspace read tool exists (a Linear connection is bound to one workspace). Current issue and Document body reads are required before any rewrite-only update to an existing Linear record. Current issue body reads are also required for the existing-Linear side of the duplicate-content preflight when existing project issues are present; if body reads are unavailable, the plan must say that only in-batch content duplicates could be checked.
   - Write tools: project create/update, milestone create/update, and issue create/update. Document create is optional — the spec migration falls back to the project description when it is unavailable. Document update is optional, but required to rewrite links inside already-created or reused Document bodies after document URLs are known. Match tools by purpose under `${CLAUDE_PLUGIN_ROOT}/shared/linear/references/mcp-operations.md`.
   - Discover capabilities, not just names: inspect the issue create/update tool schema for relation parameters (`blockedBy` / `blocks` / `relatedTo`, or a `relationships` / `issueRelations` array with `isBlockedBy` / `isBlocking` / `isRelatedTo` entries) and check for attachment-upload tools and which record type they accept; the current Linear MCP upload tools attach files to existing issues only, never to projects. Never send an `unrelatedTo` entry; it removes relations. Record blocking support (`blockedBy` or `blocks`) and related-link support (`relatedTo`) separately, in either shape: each upgrades its own edge type in Phases 4 and 6 from text-only to native relations. Never assume support is absent just because an older catalog lacked it.
4. If the host is disconnected or unauthenticated, continue offline for `--dry-run` only. For a write run with no connection, report setup/auth hints and stop. For Codex, the current MCP setup is `codex mcp add linear --url https://mcp.linear.app/mcp` followed by `codex mcp login linear`; older or generic clients can use `npx -y mcp-remote https://mcp.linear.app/mcp`. Do not run these setup commands inside the migration unless the user explicitly asks.
5. If core Linear write tools (project, milestone, issue) are missing, stop unless `--dry-run` is set. Use available reads in a dry-run. For an offline plan, mark all Linear metadata `UNVERIFIED` and skip Phase 3 lookups.

## Phase 2: Extract SIW Artifacts

Read the artifact extraction rules from `references/artifact-extraction.md`.

Extract:

- Project identity, summary, scope, success criteria, work context, and phase structure from the main spec and supporting specs.
- The full text of the main spec, each `supporting-specs/*.md` file, each selected `contracts/*.md` file, each non-selected main-spec candidate, and `LOG.md`, to migrate as Linear Documents.
- Current project status, decisions, and completed/deferred work from `LOG.md`.
- Milestone candidates from phase sections, milestones, and explicit phase target dates.
- Issue list, sections, statuses, priorities, sizes, modes, related work, milestone assignment, source paths, and existing `Linear Transfer` markers from `OPEN_ISSUES_OVERVIEW.md` and `issues/ISSUE-*.md`.
- The dependency graph from each issue file's `Blocked by:` / `Blocks:` lines, with ranges like `P3-002..P3-007` expanded, for the relation pass in Phase 6.
- Related links from each issue's `Related:` metadata value: the SIW issue IDs it names, with ranges expanded, for the related-link pass in Phase 6. Values that are not SIW issue IDs stay text only.
- A reference inventory from issue and document bodies: SIW issue IDs (`Pn-NNN` / `G-NNN`), migrated markdown paths, register-code families (`D-*`, `OD-*`, `VER-*`, `Q-*`), inline-code paths that must be unwrapped before linking, and markdown table row cell counts. This feeds the Linear rewrite and verification passes.
- An inventory of non-markdown files under the SIW directory (for example `.pptx` storyboards or images). These cannot be migrated as Documents and must be surfaced in the plan and gate the removal prompt.

For each linked specification, show whether it is background or authoritative and where it will remain accessible. A citation alone creates no dependency. Hold the transfer if an authoritative source lacks a verified disposition. Report externally managed sources in place and keep their ownership unchanged.

If `--skip-done` is set, exclude DONE issues from writes and the dependency ledger. Keep their marker reservations and report skipped sources and unresolved endpoints.

If no local issue files exist, migrate the Linear project and documents only, and ask whether to create a single planning issue from the spec. Do not invent a multi-issue breakdown; `/trackbed:siw:generate-phases` is the workflow for that.

## Phase 3: Resolve Linear Context

1. Fetch Linear teams.
2. Resolve the target team:
   - Use `--team` when it matches exactly by name, key, or UUID.
   - If only one team exists, use it.
   - Otherwise ask the user which team should own the migration.
3. Fetch issue statuses for the chosen team.
4. Fetch active projects. Complete the relevant inventories before inferring absence or uniqueness. Mark truncated or unavailable lookups as unverified.
5. Resolve the target project:
   - Resolve `--project` by ID, slug or exact name. On resume, also check the project recorded in markers and receipts. Hold multiple or conflicting matches for a decision.
   - If there is no match, propose the supplied name or main spec title. On resume, resolve any uncertain prior project create before proposing another.
6. Fetch milestones for the chosen project when the project already exists. If the project will be created, defer milestone lookup until after project creation and treat all phase milestones as planned creates.
7. Fetch labels. Use existing labels only. Do not create labels unless the user explicitly asks during the plan review.
8. If the target project already exists, fetch existing Linear Documents under it when the tool catalog supports it, for title-based reuse per the duplicate-detection rules in `references/linear-mapping.md`.
9. Fetch candidate existing Linear issues for the resolved team and project when possible, including descriptions/bodies when the tool catalog exposes them, for the duplicate-content preflight defined in `references/linear-mapping.md`. If `--skip-existing` or `--retry` is set, also use these candidates for the issue title fallback defined there.

## Phase 4: Build Migration Plan

Read `references/resume.md` and `references/linear-mapping.md`. Reconstruct any interrupted writes and apply the one-to-one check before counting actions. Show one row per source with path or ID, normalized key, candidate IDs/URLs, evidence (marker, receipt, name or user mapping), action and reason. List missing reads and uncertain outcomes. Count `needs decision` separately from creates and reuses. Keep unresolved references and edges visible.

Build a plan with:

- Project action: `create`, `update`, `reuse` or `needs decision`. If an existing project or milestone needs any change, including a deferred rewrite or fallback spec summary, show the fields and propose an explicit update for approval. Otherwise keep verified matches as `reuse`.
- Document reference map: one row per document source with source path, filename, first heading/title, planned Linear Document title, action, rewrite action when applicable, and Linear Document URL when already known. Include the main spec, each supporting spec, each selected contract spec, each non-selected main-spec candidate, and `LOG.md`.
- Document, milestone and issue actions per Duplicate Detection and Retry Matching. Show verified skips, separate rewrite-only updates for reused bodies, and any proposed marker repairs. Missing issue files, contradictory claims and uncertain creates require a decision.
- Duplicate-content preflight per `references/linear-mapping.md`: render the planned Linear issue description for every issue action that would create a Linear issue, compute substantive content fingerprints with every markdown reference rewrite that is resolvable during planning, and compare planned creates against each other plus readable existing Linear issues in the target team/project. Any duplicate-content group blocks the affected creates as `needs decision` until the user chooses a resolution. List unreadable bodies and report partial coverage. The final Phase 6 preflight is authoritative because it runs after all Linear Document URLs are known and all rewritten issue descriptions are final.
- Cross-reference rewrite plan per `references/linear-mapping.md`: scan issue descriptions, project description, milestone descriptions, and migrated Document bodies for SIW-local markdown links, inline paths, SIW issue IDs, and register-code families. Rewrite only references whose targets are in the entities created or explicitly reused by this migration: migrated Document URLs, Linear issue identifiers, and register-owner Documents. Because new issue identifiers are not known until after issue creation, split this into a pre-create markdown/document/register rewrite and a post-create issue-reference rewrite. Report references outside the migrated entity set as unresolved local references.
- Metadata mappings for milestone, state, priority, labels, and project.
- Keep dependencies as text in issue descriptions on every run. Count blocking edges and related links separately per Dependencies in `references/linear-mapping.md`. For supported types, read existing relations between verified endpoints now, including during a dry-run. Apply Reconcile relations in `references/resume.md` before counting writes. Report each unknown SIW ID. List proposed writes by pair and show uncertain outcomes as `needs decision`.
- Rewrite verification facts: for each planned rewrite, record expected Linear identifier counts, Document URL counts, preserved SIW ID counts, migrated source paths removed from required implementation content, register pointer counts, absence of superseded inline metadata, and unchanged markdown table cell counts.
- Non-markdown SIW artifacts listed as `cannot migrate — needs relocation`, naming each file. When Phase 1 found Linear attachment-upload tools, offer uploading each file as an attachment on a migrated issue that cites it; attachments cannot be added to a project, so files no issue cites stay `cannot migrate — needs relocation`.

In "Skipped existing", list each `skip-existing` source, the matched Linear ID/URL and the evidence for reuse.

## Phase 5: Review Plan

Present the migration plan before any write:

```text
SIW -> Linear Migration Plan
Workspace: {connected Linear workspace name | unknown — no workspace read tool}
Project: {create/update/reuse/needs decision} {project name}
Team: {team}
Recovery: {prior attempt and input changes}, {uncertain writes}, {marker repairs}, {unavailable evidence}
Documents: {create_count} create, {skip_existing_count} skip-existing, {rewrite_only_update_count} rewrite-only update, {decision_count} need decision  (main spec + supporting specs + selected contract specs + decision log)
Milestones: {create_count} create, {update_count} update, {reuse_count} reuse, {skip_count} skip, {decision_count} need decision
Issues: {create_count} create, {skip_existing_count} skip-existing, {rewrite_only_update_count} rewrite-only update, {skip_count} skip, {decision_count} need decision  (DONE: {included/skipped})
Duplicate content: {group_count} duplicate groups, {blocked_create_count} creates blocked, {existing_body_check: checked existing Linear bodies | existing Linear body check unavailable}
Cross-references: {issue_ref_count} issue refs, {document_ref_count} document refs, {register_family_count} register families, {unresolved_count} unresolved local-only
Blocking edges: {verified} verified, {missing} missing, {new} awaiting creation, {uncertain} uncertain, {text} text only, {unresolved} unresolved, {writes} planned writes
Related links: {verified} verified, {missing} missing, {new} awaiting creation, {uncertain} uncertain, {text} text only, {unresolved} unresolved, {writes} planned writes
Non-markdown artifacts: {count} cannot migrate — needs relocation
After migration: {eligible for a separate cleanup prompt only after full verification | withhold prompt and list blockers} (no files deleted)

{document list}
{document reference map}
{unresolved local markdown reference list}
{milestone action table}
{issue action table}
{relation pairs by type, endpoint IDs and status}
{held rows with evidence needed and dependent references or relations}
{duplicate content group list}
{non-markdown artifact list}
```

If `--dry-run` is set, stop after printing the plan.

Resolve every `needs decision` row, then rebuild the plan, including target claims, duplicate checks, relation reads and remaining counts. Stop if any outcome remains uncertain. Ask for final approval of the current plan, explicit consent for marker repairs and confirmation of the workspace line. Stop without writing if approval is missing.

## Phase 6: Execute Migration

Revalidate the approved scope, inputs and target claims before writes and after any interruption per `references/resume.md`. On drift, stop and replan. Check each returned ID against the reserved targets before recording success or writing a marker. Stop on a collision. Execute in this order:

1. For `reuse`, carry forward the verified project ID without writing. For `create` or `update`, apply only approved fields. A project requires at least one team. Defer descriptions that need Document URLs to step 3. Only a new project may use a provisional description.
2. Create planned Linear Documents under the project and skip `skip-existing` document creates, carrying each created or reused document URL into the document reference map and result summary. If a skipped existing Document needs markdown reference rewrites, keep its rewrite-only body update as a separate planned update action. If document creation is unavailable, embed the main spec summary only as part of an approved project create or update. Record which sources could not become Documents.
3. Once Document URLs are known, rewrite markdown references and register pointers per `references/linear-mapping.md` in planned issue, project, milestone and Document writes. Defer SIW issue IDs until after issue creation. Save a deferred project description only for an approved `create` or `update`. Update Document bodies only with current-body reads and update support. Otherwise report unresolved local references and withhold the removal prompt.
4. For `reuse`, carry forward the verified milestone ID without writing. Execute only approved milestone creates and updates in phase order with rewritten descriptions. Creation order sets display order because the tool has no ordering field.
5. Run the final duplicate-content preflight immediately before issue creation, using the final rewritten descriptions that will be sent to Linear. Re-fetch readable existing issue bodies for the target team/project when possible so changes since planning are caught. If any unresolved duplicate-content group is found, stop before creating any issue, report the matching source issues and/or Linear issues, ask the user how to resolve them, and withhold the removal prompt.
6. Create all planned issues with rewritten descriptions, assigning each to its mapped milestone when available and applying any mapped existing labels. `G-*` issues get no milestone. Record dependencies as text in every issue body regardless of relation support.
   - Skip `skip-existing` issue creates and carry the matched Linear ID/URL into the result summary. If the rewrite plan requires a description-only update for a skipped existing issue, apply only the markdown reference rewrite; if the update cannot be performed, report the remaining required local reference and withhold the removal prompt.
   - After each successful issue create, immediately append this marker and verify it by reading the source file. Apply approved missing-marker repairs for prior creates using the same format. Never overwrite a conflicting claim.

     ```markdown
     ## Linear Transfer

     - Linear issue: {identifier} {url}
     - Linear project: {project URL}
     - Transferred: {YYYY-MM-DD}
     ```

   - Maintain an in-memory transfer ledger with one row per source issue: source item, SIW ID, title, Linear ID/URL, and status `CREATED`, `CREATED_NO_MARKER`, `SKIPPED_EXISTING`, or `PENDING`.

7. Post-create issue reference rewrite pass: after all issues exist, use the transfer ledger to update planned issue descriptions and migrated Document bodies that contain SIW issue IDs. Rewrite known IDs to Linear identifiers while preserving the original SIW ID; leave IDs outside the ledger verbatim and report them as unresolved. For `skip-existing` records, perform this update only when the Phase 4 plan included it as an explicit rewrite-only update.
8. After all issues exist, resolve each planned `Blocked by:` / `Blocks:` edge and each planned `Related:` link from SIW IDs to Linear IDs via the ledger. Recheck native relations per Dependencies in `references/linear-mapping.md`. Write only approved pairs still missing. If a verified pair disappears or evidence becomes uncertain, stop and replan. Report unresolved endpoints.
9. Apply deferred ordering text only for approved milestone creates or updates that included this change. Use Linear identifiers from the ledger and preserve markdown reference rewrites per Milestone Mapping in `references/linear-mapping.md`.
10. Capture each Linear project, document, milestone, and issue identifier and URL for the result summary.

For each write, use only the current migration plan. Do not widen scope to unrelated Linear projects or issues discovered during execution.

If a Linear call hits a rate limit signal (`RATELIMITED`, HTTP 429, or exposed `X-RateLimit-*` exhaustion), do not retry in a tight loop. Back off until the reported reset time when available, otherwise use bounded exponential backoff with jitter, then reconcile the transfer ledger and source markers before resuming. Never replay an uncertain write on the strength of backoff alone. If repeated rate limits continue, reduce page sizes or batch size and report the remaining pending actions.

## Phase 7: Verify and Prompt Removal

1. Account for every source, including explicit skips. Check distinct IDs and URLs for migrated records, Document URLs, approved rewrites and the ledger. Verify every created issue's marker, including repairs. Require a complete final duplicate-content check, no unresolved groups and no required local markdown paths. Treat missing or unreadable evidence, uncertain outcomes, `PENDING` and `CREATED_NO_MARKER` rows as incomplete. Withhold the removal prompt on incomplete verification.
   - Read back rewritten issues and Documents with retry/backoff for stale reads. If counts still mismatch, re-save once only after checking that the approved input and current body have not diverged, then read again. Otherwise report the discrepancy.
   - Verify each planned native pair by endpoint and type, including blocking direction and previously verified pairs. Report missing or unverified pairs as incomplete. Disclose each unsupported type as degraded (text only). Text alone creates none: an identifier mentioned in a description adds no Linear relation, though Linear may show the mention as a backlink. With no relation support, expect no relations, and never count a backlink as a written relation.
2. Verify rewrite fidelity using deterministic facts, not visual/manual inspection: expected Linear identifier counts, expected Document URL counts, preserved SIW ID counts, no superseded inline metadata line, no migrated source paths remaining in required implementation content outside provenance/metadata blocks, `## SIW Metadata` present on issues, and unchanged markdown table cell counts. When spot-checking migrated Document content, compare normalized content, not bytes — Linear normalizes markdown on save (bullet style, table dashes, bold spans, auto-linked bare domains, and URL angle brackets), so a content-identical document is a pass even when it is not byte-identical.
3. Report:
   - Linear project URL.
   - Counts of created, reused and updated milestones, Documents and issues, plus skipped or unresolved items and marker repairs.
   - Blocking and related pairs separately, showing prior, newly verified, text-only and unresolved outcomes with IDs. List any remaining local-only sources and checks that could not run.
   - Counts of rewritten markdown references and every unresolved local markdown reference that remains as source provenance only.
4. Removal prompt:
   - Only if all verification above passed, all required artifacts were captured, no writes failed and the SIW directory contains no unrelocated non-markdown artifacts, prompt: `Migration complete and verified. Run /trackbed:workflow:cleanup-artifacts --siw to retire the local siw/ directory.`
   - If anything errored, was skipped due to failure, any supporting spec or selected contract spec could not be captured in Linear, any required markdown reference still points only to a local SIW path, or any non-markdown artifact has not been relocated or uploaded, **do not** prompt removal. Name exactly what is still local-only so the user does not delete uncaptured work.

End the workflow here. Do not delete files and do not start implementation. A relevant follow-up for a newly created Linear issue is `/trackbed:linear:issue-implement {issue-id}`.

## Error Handling

- **Missing SIW artifacts**: stop and name the missing directory or file.
- **Linear MCP unavailable**: stop unless `--dry-run` is set.
- **No team can be resolved**: ask once; if still unresolved, stop.
- **Document creation unavailable**: follow the approved fallback in Phase 6 step 2, warn about sources that could not become standalone Documents and withhold the removal prompt.
- **Milestone write failure**: stop before writing dependent issues unless the user explicitly chooses to continue without milestone assignment; withhold the removal prompt.
- **Marker write-back failure**: if writing or verifying the marker fails after a successful issue create, set that ledger row to `CREATED_NO_MARKER`, continue with the remaining issues, include the row in the retry ledger, and withhold the removal prompt.
- **Interrupted write**: for an authorization error ask for reauthorization, and for a rate limit back off as above. Reconcile the outcome per `references/resume.md` before retrying. Report any uncertain create separately by source and last attempt, even if the retry ledger shows `PENDING`.
- **Relation write failure**: retain issue text. Report outstanding blocking edges and related links separately. Verify existing pairs before retrying.
- **Duplicate-content match before issue creation**: stop before creating any issue in the affected batch. Report each duplicate group with source issue IDs, planned titles, matching Linear issue identifiers/URLs when present, and the matching fingerprint reason. Ask the user whether to merge local issues, map a source issue to an existing Linear issue as `skip-existing`, skip one of the local issues, or explicitly proceed with separate issues. Do not continue until the migration plan reflects the chosen resolution.
- **Issue write failure**: stop after reporting the failed action, withhold the removal prompt, and print a machine-usable retry ledger in this exact fenced shape:

  ```text
  LINEAR_TRANSFER_RETRY
  Command: /trackbed:siw:transfer-to-linear {siw-dir} --project {project} --team {team} --retry

  | Source item | Title | Linear ID | Status |
  | --- | --- | --- | --- |
  | {issue-file} | {title} | {LIN-123 or PENDING} | {CREATED|CREATED_NO_MARKER|SKIPPED_EXISTING|PENDING} |
  ```

  Append `--skip-done` to the command if originally selected and quote arguments containing spaces. The retry path follows the duplicate-detection rules in `references/linear-mapping.md`. Verify any ledger or user mapping against current inputs and targets before reuse.
