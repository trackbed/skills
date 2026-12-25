# Dedupe Mode

Loaded from `SKILL.md` only when `--dedupe` was honored. Search for duplicates of the selected logic across the repository. Extract only eligible groups automatically. Collect decisions for the others in Phase 2.

Follow the gates in `SKILL.md`, including the default-mode check for code about to be rewritten, Resolve scope, Establish a commit baseline, Markers, the Chesterton's Fence pre-flight, and steps 3 and 4 of the Simplification Loop. Apply the path rules below. Phase 2 overrides step 4's unchanged-test and behavior rules only for explicitly approved test edits and behavior changes. Run full verification with the approved edits in place and keep all rollback requirements. For discovery, do not launch `trackbed:deslop-reviewer`, and do not pick general simplifications. One cluster is one slice.

## Find clusters

A **cluster** is two or more implementations of one concept. Match intent, not text: three ways of writing "a minute ago" are one cluster. Named helpers, inline blocks, and types that describe the same contract all count. Skip generated files, vendored code, lockfiles, snapshots, and `*.d.ts` files.

- **Non-trivial logic** forms a cluster at two copies.
- **A one- or two-line expression** forms a cluster at three or more copies.
- **A pure pass-through wrapper** is a copy of what it wraps. Resolve it by calling the wrapped code directly. Keep a wrapper that does a job today: an external contract below, a seam that tests swap out, a boundary around a volatile dependency, or an interface with more than one real implementation.

Read-only steps, before any checkpoint:

1. **Inventory.** Write one line of intent for every function, type, and notable inline block in `REFACTOR_SCOPE_PATHS`, grouped by layer. When the user named no scope, inventory only the code the branch added or changed: the committed `git diff "$MERGE_BASE"...HEAD`, the staged and unstaged diffs, and untracked paths. Unchanged code in those files is not inventoried.
2. **Search.** For each intent, search the whole repository for other implementations by meaning: domain terms, call patterns, and similar signatures as well as matching text. Note any existing shared helper.
3. **Cluster.** Keep clusters with at least one copy in the inventoried code. Any other cluster gets a `NOTICED BUT NOT TOUCHING` marker. A chosen cluster includes every copy in the repository, so its extraction also replaces copies outside the scope, such as the older copy of a helper the branch duplicated.
4. **Compare and sort.** Record each caller as `path:line` and compare every copy, including any shared helper. Take the first matching rule:
   - **Report only:** type-only duplication or cross-layer logic that cannot be shared as a pure function. Emit `NOTICED BUT NOT TOUCHING`. Never offer these for extraction or approval.
   - **Ask:** any behavioral difference or uncertainty about shared intent, anything in high-stakes code, even when identical (money, auth and permissions, data migrations, concurrency and locking), and any cluster whose extraction would edit an existing test in any way, including an import path, a mock, or a snapshot.
   - **Reuse:** an existing helper meets the Extract now conditions against every copy in the repository. Redirect all copies to it.
   - **Extract now:** every copy implements the same concept with identical behavior, within one layer or as a pure function across layers. If equivalence is uncertain, ask.

If no cluster is Reuse, Extract now, or Ask, report the clusters found, say the scope has no duplication to fix, and stop without verifying, checkpointing, editing, or committing.

## Identical behavior

For each branch, choose an example that reaches it and trace that example through every implementation. Include missing, empty, malformed and null values. Try values on either side of each cutoff and check how units and rounding affect the result. For dates and strings, repeat the comparison under different time zones and locales.

Record what a caller observes. Compare returned values, exceptions and recovery paths, then compare the sequence of writes, log entries and other effects. Check the history of each copy for a fix missing from its siblings and cite the commit. Unless Report only applies, any mismatch or missing proof goes to Ask.

## Shape of the extraction

- A **pure function** wherever the copies allow, named for the concept in the project's naming style.
- In the **nearest existing module for its subject**, or a new module named for the subject. Never a catch-all such as `utils` or `helpers`.
- Inside one layer by default. Across layers, extract only a pure function, placed where the project's dependency rules allow.
- **External contracts keep working:** published package exports, public API routes and fields, database tables and columns, serialized keys, event names, environment variables, config keys, CLI flags, and names a framework or interface you don't own requires. Re-export a published helper only if its signature and behavior stay intact. Otherwise keep a thin adapter at the old export that passes its original defaults explicitly. Test each public entry point with omitted arguments where defaults differ.

## Tests

Existing tests pass unmodified in Phase 1. Phase 2 permits only the specific edits the user approves.

- The shared function gets its own tests in the project's usual test location for its module. When that module already has a test file, add new cases without changing existing ones.
- Build the cases from examples taken from every former call site: the inputs each site passes and the output its copy produces today, including the boundary values found while comparing behavior. Write expected values out literally; never compute them with the function under test.
- Write these tests before any call site moves. They prove each site's behavior survived the move.
- Reuse rounds call an existing helper. When its tests do not cover the replaced copy's examples, add those cases first.

## Phase 1: extract the safe clusters

Before the first round of either phase, run Establish a commit baseline and require the green unchanged baseline from the Simplification Loop. Then apply every Reuse and Extract now cluster, one cluster per round, without asking. With none, go to Phase 2. Each round:

1. Emit a `SIMPLICITY CHECK` naming the cluster and the shared function.
2. Run the Fence on every copy the round will delete. Complete the path checks below before the first edit.
3. Write the shared function's tests, then the function, and run those tests. A Reuse round only adds the missing cases that Tests requires. If a case fails, never change its expected value to make it pass: the copies differ. Record the paths changed so far as `SLICE_PATHS`, revert them as step 3 of the Simplification Loop directs, and move the cluster to Ask with the failing example.
4. Move every call site to the shared function, then delete the old copies and any pass-through wrappers.
5. Record the actual paths as `SLICE_PATHS`. Compare staged, unstaged and untracked changes against the pre-round inventory before staging. If any change falls outside the plan, stop without staging or reverting unrelated work and report the unexpected paths. Otherwise follow steps 3 and 4 of the Simplification Loop. Commit the round as one commit.

Never split a cluster across rounds or combine two clusters in one round. A partial extraction leaves another copy behind.

### Path checks for both phases

Plan every write before editing. Beyond `REFACTOR_SCOPE_PATHS`, include only this cluster's copies, callers, shared module, its tests and any Phase 2 test edits listed for approval. This is the only exception to the requirement in step 3 of the Simplification Loop that `SLICE_PATHS` stay inside `REFACTOR_SCOPE_PATHS`.

- Pass the complete plan as NUL-delimited repository-relative paths to `"${CODEX_HOME:-$HOME/.codex}/plugins/cache/trackbed/trackbed/1.6.1/scripts/review-artifact-patterns.sh" --without-protected-artifacts`. Stop on helper failure. If it drops any path, leave the entire cluster untouched and report it. Approval cannot override this check.
- From the repository root, require `git --literal-pathspecs status --porcelain --untracked-files=all --ignore-submodules=none -- "${planned_paths[@]}"` to succeed with empty output for the entire nonempty plan, including in-scope files. Check each proposed new path separately for an existing entry, including ignored files and dangling symlinks (`-e` or `-L`). On any error, dirty path or collision, skip the cluster without edits and report why.
- Record the pre-round repository status including all untracked files and submodule changes. Keep the planned paths separate from the actual changes used for rollback.

If verification fails, revert the round as step 4 of the Simplification Loop directs and move the cluster to Ask with the failing check. If step 3's clarity judgment rejects the round, revert it as step 3 directs, leave the cluster in place with the reason, and continue with the next round. Step 3's instruction to stop when no candidate remains does not apply here, because Phase 2 still runs.

After Phase 1, search the whole repository again for each extracted concept. Apply the full Compare and sort rules to every remaining copy together with its shared helper, retaining the original scope connection. Only Reuse and Extract now may start another automatic round. Keep rejected or blocked copies in the report.

## Phase 2: ask about the rest

Before waiting, record the current HEAD and each proposal's complete write plan. Run the path checks now so no protected or dirty cluster reaches the approval list.

Present every Ask cluster in one message, as numbered items. Explain what each caller needs, citing its `path:line`. Show a concrete example for each discrepancy or name the risk that requires a decision even though results match. Show the proposed signature, write paths and exact edits to existing tests, including expected values for each choice.

Recommend one option and explain its effect on each caller. **Unify** selects a named result for all callers. **Keep the differences** preserves each result through explicit parameters. Prefer **leave separate** if the function would need more than three options. Wait for the user's choices.

Only explicit approval to unify or keep the differences starts a round. Leave separate, missing answers and ambiguous answers authorize no edits. Before each approved round, require HEAD to match the recorded commit, recheck every planned path and confirm the proposal still matches the code. If HEAD changed unexpectedly, stop. If paths or assumptions changed, skip that proposal and report it. Advance the expected HEAD only to the verified commit from this run's preceding round. Reassess overlapping proposals against that commit before using any approval.

Follow Phase 1's round order. An answer permits only the test edits that its item listed. For unification, write the chosen literal results in the shared tests and approved caller tests, then name the affected callers in the commit message. Otherwise preserve each caller's original results. All tests must pass. On failure revert the round and report the failing check without retrying under the same approval.

## Report

End with:

- commits grouped by concept, naming the helper used, removed wrappers and any retained adapters or re-exports
- approved choices and their effects on individual callers
- reasons for skipping clusters, with `NOTICED BUT NOT TOUCHING` for report-only groups and untouched copies outside scope
- the verification result before the first round and after the last
