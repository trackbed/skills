# Recover an interrupted transfer

Use this check on every run before counting creates. It also applies after a timeout, reauthorization or backoff. Keep the working plan in memory. Use the existing issue markers and any retry ledger the user supplies.

## Reconstruct the last attempt

- Identify the workspace, team, project, source paths and IDs, substantive input versions and selection flags for this plan. Compare against the last approved plan or returned IDs when available. Ignore only expected marker additions when comparing source files.
- A first transfer with no prior attempt starts at “Never sent”. Treat a reported interruption, prior markers or a retry ledger as evidence of a prior run even without retry flags.
- On resume, establish which requests succeeded, failed without committing, were never sent or remain uncertain. If history is missing, ask the user which operation was in flight before treating unmatched rows as new. If the boundary cannot be narrowed down, hold the entire uncertain batch. In a dry-run, include open questions in the preview and stop after printing it without prompting or writing.
- A missing marker, a ledger row marked `PENDING`, a missing title hit or an empty search result cannot prove that a request never committed. A target may have been renamed or a response lost. Do not issue another create to find out. If a prior project might exist, resolve it before proposing a new one.

## Decide each attempted create

Use the table for projects, Documents, milestones and issues. Compare the original request with the current source and destination. A receipt is a returned ID tied to that request, including a confirmed success row in the retry ledger. Fetch that exact record and verify type, workspace, project and team as applicable, readable content and exclusive ownership. If no prior snapshot survives, verify the current source and scope against the returned record and have the user reconcile any uncertainty. Treat conflicting evidence as a hold. A late reply for changed inputs cannot authorize the new plan.

| Evidence               | Same inputs and scope | Changed or unverified |
| ---------------------- | --------------------- | --------------------- |
| Never sent             | create                | replan                |
| Confirmed no commit    | create                | replan                |
| Outcome unknown        | hold                  | hold                  |
| Receipt without marker | reuse                 | hold                  |
| Verified marker        | reuse                 | hold                  |

- **create** keeps the row eligible for ordinary matching and both duplicate-content checks. It grants no write permission.
- **replan** discards the old decision. Rebuild from current inputs and seek fresh approval.
- **hold** means `needs decision`. Keep the source and candidates visible. Require evidence of no commit or an explicit source-to-target mapping verified against the current record. If the original outcome remains unknown, stop. Keep the disputed row pending and exclude it from target lookups for rewrites and relations. Choosing to create separate issues for a content duplicate cannot waive this hold.
- **reuse** requires a successful current read and the one-to-one check in `linear-mapping.md`. For a project or milestone, carry the ID forward without writing. If a description still needs work, propose an update for approval in Phase 4.

For a confirmed prior issue create without a marker, include a separate marker repair in the plan. After explicit approval, recheck the source, append only the missing marker using the verified issue and project URLs and original transfer date, then read it back. If evidence is missing or the marker changed, stop and report the unresolved row. Record a successful repair as `SKIPPED_EXISTING` and a failed repair as `CREATED_NO_MARKER`. Never overwrite a conflicting marker or stamp an unrelated pre-existing issue.

For example, a response for version A can resolve an identical retry after checking the returned ID. If the issue body changed to B while the response was pending, show both versions for reconciliation. Do not overwrite B, silently accept A or create B as a second issue.

## Reconcile relations

- In Phase 4, deduplicate pairs and compare blocking direction and unordered related pairs separately. Assign each pair one status. First set aside pairs with unknown, held or excluded endpoints as unresolved. Of the rest, classify unsupported types as text only, then supported pairs with a planned create at either endpoint as awaiting creation.
- For the remaining supported pairs between verified targets, count a confirmed pair as verified. Count it as missing only after a complete read confirms absence. Mark unavailable, partial or conflicting evidence as uncertain (`needs decision`) and hold the retry until resolved.
- Planned writes equal missing pairs plus pairs awaiting creation. For example, if one of two blocking edges is verified and one is missing, plan one write. If the second is uncertain, plan zero and report the hold.

## Before resuming

Rebuild the counts, references and relations after each resolution. Invalidate approval when inputs, scope, target claims or planned actions change. Recheck these facts before writing and on every resume. Keep dependent rewrites and relations pending until both endpoints are verified. Report unresolved outcomes and missing evidence even if no creates remain.
