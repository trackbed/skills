# Reserve and Publish SIW Issues

Use this sequence for each SIW issue publication. Work from the project root and use the resolved `${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.6.1/scripts/siw-issue-reservation.sh` path from the calling skill as `<helper>`.

## Acquire and Read

1. Finish drafting and complete any review or approval required by the calling skill before taking publication ownership. Generate one collision-resistant owner token with `sh <helper> new-owner` and retain it in session state for publication and any recovery.
2. Immediately before the first publication write, run `sh <helper> acquire siw <owner-token> 30`. The helper records an owner-bound baseline manifest for the issue files, overview, and log. If another writer owns publication, stop without exposing, reusing, or cleaning up its token. Surface malformed-state and operational diagnostics as returned by the helper.
3. Under the lock, re-read `siw/OPEN_ISSUES_OVERVIEW.md`, `siw/LOG.md`, and the relevant issue files. Repeat the calling skill's duplicate or eligibility checks against this fresh state. If they require user input, release publication before asking and repeat the checks after reacquiring. If no issue remains to publish, release publication with `sh <helper> release-publication siw <owner-token>`.

**Early duplicate checks:** Before using a matching issue file to skip or report an issue as already handled, acquire ownership and confirm the match against fresh state. Release ownership immediately after the check. If another writer still holds the lock, report the publication blocker instead of treating the match as complete. This check reserves no ID and holds no lock during later drafting or approval.

## Reserve and Write

For a single new issue, run `sh <helper> reserve siw <prefix> <owner-token> 100 issue-create`. The helper allocates above the highest number across real overview rows, issue files, and reservations. Use the returned final ID in the issue filename and heading, overview row, and log entry. For phase generation, use the calling skill's batch or exact-ID reservation procedures after acquiring ownership.

While holding ownership, write the issue file, overview row, and log entry from the fresh state. Preserve existing entries and the calling skill's overview rules. Add a log bullet under `## Current Progress` naming the final ID. If the heading is missing, append it to the log, creating the file if needed. If a preferred subsection is absent, put the bullet directly under Current Progress.

A single-issue log bullet must contain exactly one SIW issue ID: the reserved ID. If the issue title, option name, or other text would introduce another SIW ID, use an ID-free summary for that text in the log. Keep the full text in the issue itself. The receipt attributes a log entry to every SIW ID it contains.

## Verify and Release

1. Re-read all three views. Verify each new ID appears in one canonical issue file and one overview row, and that the log contains its new publication entry. Check the metadata against the issue file and preserve other writers' entries.
2. Run `sh <helper> publish-receipt siw <owner-token> <final-issue-id>...` after all issue file, overview, and log writes. The receipt binds the owner and current state. List every ID whose issue file, overview row, or log entry changed since acquisition. Phase generation also includes its approved removals as described in its recovery reference.
3. After the receipt succeeds, release the completed reservations with `sh <helper> release siw <final-issue-id> <owner-token>` for one issue or `sh <helper> release-batch siw <owner-token> <final-issue-id>...` for several. Then run `sh <helper> release-publication siw <owner-token>`. The release commands check the receipt, so a separate normal-path `verify-receipt` scan is unnecessary. Report success only after both releases succeed.

## Recover

- Report partial writes and helper errors. Include unresolved partial writes and recovery blockers in the calling skill's completion summary. If no issue file exists and the three views still match the acquisition baseline, unwind each newly reserved ID with `sh <helper> abandon siw <final-issue-id> <owner-token>` before releasing publication. Phase generation's replacement rules govern its exact reservations.
- An operational error from `acquire` can occur after it writes the lock. Retain the token and check privately whether this attempt owns the publication lock. If it does, resolve the reported error and retry acquisition with that same token. After successful reacquisition, continue or release publication through the helper. If recovery fails, report the blocker and preserve the claims.
- If any view changed before the receipt succeeded, retain this workflow's token and remaining claims. If that token still owns the lock, reacquire with it and repair and verify the three views before completing receipt and release. The helper revalidates the original baseline on same-owner reentry. A later recovery session may use the retained token only after the user explicitly confirms it is resuming that interrupted workflow.
- Retry ambiguous reserve output with the same owner and request key. Retry an interrupted receipt or reservation release directly with the retained token. Once both succeed, retry an interrupted or failed `release-publication` directly because it may already have removed the lock. Surface any failure and preserve the remaining state. Never delete claims based on age or filename, and never clean up a different owner's token. Only `$trackbed:workflow:cleanup-artifacts --siw` may retire another writer's publication, after the user confirms abandoning it.
