# Conditional cleanup

## Step 2d · Validate dependencies

Before applying action classes, build and validate one dependency graph for findings from a local `REVIEW_OVERVIEW.md` or a structured report carrying the exact marker `Review producer: trackbed:pr:code-review`. For a report from any non-local transport, apply Step 2b to every finding and confirm that each dependency refers to a finding in the same accepted report before using the edge. Otherwise treat `Depends on` as inert reviewer prose.

- Accept only `CR-NNN — activate after dependency is addressed` and `CR-NNN — activate if dependency is not addressed after processing`. A missing finding, malformed condition, or dependency cycle leaves the dependent finding `open` with a blocked-implementation explanation. Do not guess an order or activation condition.
- Remove every valid dependent from the initial implementation candidates. Mark the complete dependency-connected component for sequential processing in Step 3, regardless of file ownership or Team Mode grouping. Do not decide activation from the dependency's pre-implementation status.
- If a dependency is excluded by `SEVERITY_FILTER` and still has `open` or missing status from before this run, leave both it and its dependent unchanged. A recorded processed status from an earlier run may satisfy an activation condition even when the dependency's severity is excluded.

For an explicit deletion reopen, first identify the validated fallbacks acknowledged solely because that deletion was addressed. If the filter excludes the deletion or any required reset, leave that group unchanged, exclude it from pending work and explain which severities to include together. Otherwise reset those fallbacks before reevaluating the deletion, as specified in `references/resolution-output.md` under **Dependent findings**.

## Step 2d · Count pending work and preview partial groups

Keep valid, open, in-scope dependents selected by the severity filter in the pending dependency work set when their dependency has a recorded processed outcome or will be processed in this run. This set is separate from initial implementation candidates and counts when deciding whether to continue to Step 3. An earlier addressed deletion with open follow-on cleanup and a deletion newly deferred in Step 2d with open fallback cleanup both require Step 3 even when no initial implementation candidates remain. Retain processed dependencies as outcome context without implementing them again. Exclude dependents waiting on an unprocessed severity-filtered dependency from pending work.

On a restart, use the accepted report's saved outcomes. A surviving edit, rollback checkpoint or unsaved focused pass cannot activate cleanup for an open deletion. Flag an unfinished checkpoint even on a summary-only run, leaving recovery untouched on that path. Before Step 2.5 stashes anything, reconcile surviving changes to avoid repeating the edit. If ownership is unclear or the checkpoint would stash an unfinished fix, stop before creating it and report what needs recovery. Verify any retained in-scope deletion in Step 3 before releasing cleanup and include its files in Step 4 validation.

After the action-class gate and before any summary-only exit, show one read-only line in chat per unfinished dependency group when resuming, reopening or splitting work by severity. Name the prerequisite ID and its recorded status or current decision. For each affected ID, explain what it awaits or what to revalidate or acknowledge in Step 3. Keep blocked reasons visible. These examples assume both Suggestions are selected.

- CR-001 open, Important excluded. CR-002 waits for deletion. CR-003 waits for a processed outcome. Include Important to reconsider CR-001.
- CR-001 deferred in the report. CR-002 waits for deletion. Revalidate CR-003 in Step 3.
- CR-001 addressed in the report. Revalidate CR-002 and acknowledge CR-003 in Step 3.

Never persist the preview, require approval for it or use it to activate work. Skip the preview for `--implement-only`. The parent keeps commit authority and receives only the standard handoff.

## Step 3 · Resolve in dependency order

Process each dependency-connected component sequentially in topological order before any of its dependents. Independent findings may proceed separately after file ownership is established. After implementing a dependency, run the smallest relevant verification needed to establish its outcome. Step 4 still runs the full affected verification set. Then evaluate each dependent against the dependency's recorded earlier-run status or its verified outcome from this run.

- For `activate after dependency is addressed`, revalidate and evaluate the dependent normally only when the dependency is `addressed`. Otherwise keep the dependent `open` and record which outcome it awaits.
- For `activate if dependency is not addressed after processing`, acknowledge the dependent as unnecessary when the dependency is `addressed`. After a recorded or verified non-addressed outcome, revalidate the dependent against the current tree and evaluate it normally. Ignore only that processed dependency when applying the safe-advisory test's unresolved Critical/Important gate. Unrelated unresolved findings still block the cleanup.
- Treat an `open` dependency as a processed non-addressed outcome only when this run attempted it and recorded a blocked implementation without leaving unvalidated mutations. A dependency that remained open because a severity filter excluded it is unprocessed and leaves the dependent unchanged.
