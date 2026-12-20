# Dedupe Mode

Loaded from `SKILL.md` only when `--dedupe` was honored. Give each concept the scope implements more than once a single tested implementation, so a later change to it happens in one place. Copies whose behavior is provably identical are extracted without asking. Every other cluster goes to the user in one batch at the end.

Dedupe mode reuses these `SKILL.md` sections unchanged: When NOT to proceed (plus the default-mode case for code about to be rewritten), Resolve scope, Establish a commit baseline, Markers, the Chesterton's Fence pre-flight, and steps 3 and 4 of the Simplification Loop (revert, clarity judgment, verify, commit, and recovery). It replaces default-mode discovery: do not launch `trackbed:deslop-reviewer`, and do not pick general simplifications. One cluster is one slice.

## Find clusters

A **cluster** is two or more implementations of one concept. Match intent, not text: three ways of writing "a minute ago" are one cluster. Named helpers, inline blocks, and types that describe the same contract all count. Skip generated files, vendored code, lockfiles, snapshots, and `*.d.ts` files.

- **Non-trivial logic** forms a cluster at two copies.
- **A one- or two-line expression** forms a cluster at three or more copies.
- **A pure pass-through wrapper** is a copy of what it wraps. Resolve it by calling the wrapped code directly. Keep a wrapper that does a job today: an external contract below, a seam that tests swap out, a boundary around a volatile dependency, or an interface with more than one real implementation.

Read-only steps, before any checkpoint:

1. **Inventory.** Write one line of intent for every function, type, and notable inline block in `REFACTOR_SCOPE_PATHS`, grouped by layer. When the user named no scope, inventory only the code the branch added or changed: the committed `git diff "$MERGE_BASE"...HEAD`, the staged and unstaged diffs, and untracked paths. Unchanged code in those files is not inventoried.
2. **Search.** For each intent, search the whole repository for other implementations by meaning: domain terms, call patterns, and similar signatures as well as matching text. Note any existing shared helper.
3. **Cluster.** Keep clusters with at least one copy in the inventoried code. Any other cluster gets a `NOTICED BUT NOT TOUCHING` marker. A chosen cluster includes every copy in the repository, so its extraction also replaces copies outside the scope, such as the older copy of a helper the branch duplicated.
4. **Compare and sort.** For each cluster, list its call sites as `path:line` and every behavioral difference, then sort it into exactly one group:
   - **Reuse:** a shared helper already exists, and an in-scope copy meets every Extract now condition against it. The round replaces the copy with a call to the helper.
   - **Extract now:** clearly one concept, identical behavior, inside one layer or a pure function across layers, outside high-stakes code, and no existing test needs an edit.
   - **Ask:** any behavioral difference; copies that match but may be separate concepts, such as a request type and a database row type; anything in high-stakes code, even when identical (money, auth and permissions, data migrations, concurrency and locking); and any cluster whose extraction would edit an existing test in any way, including an import path, a mock, or a snapshot.
   - **Report only:** cross-layer duplication that is not a shareable pure function. Fixing it moves a rule between layers, which is a different change. Emit `NOTICED BUT NOT TOUCHING`.

If no cluster is Reuse, Extract now, or Ask, report the clusters found, say the scope has no duplication to fix, and stop without verifying, checkpointing, editing, or committing.

## Identical behavior

Copies are identical only after you compare every branch of each one and find the same result for all of these:

- boundaries, rounding, and units
- empty, null, and invalid input
- time zones, locale, and text handling
- errors thrown or swallowed
- side effects, their order, and logging

Any difference, however small, sends the cluster to Ask. Run the Fence on each copy as well: when git history shows one copy changed for a bug fix the others never received, that is a difference, and the Ask item cites the commit.

## Shape of the extraction

- A **pure function** wherever the copies allow, named for the concept in the project's naming style.
- In the **nearest existing module for its subject**, or a new module named for the subject. Never a catch-all such as `utils` or `helpers`.
- Inside one layer by default. Across layers, extract only a pure function, placed where the project's dependency rules allow.
- **External contracts keep working:** published package exports, public API routes and fields, database tables and columns, serialized keys, event names, environment variables, config keys, CLI flags, and names a framework or interface you don't own requires. A replaced published helper stays as a thin re-export of the shared function, and the report lists it.

## Tests

Existing tests pass unmodified, as in default mode. Dedupe mode adds tests and never edits existing ones without the user's answer:

- The shared function gets its own tests in the project's usual test location for its module. When that module already has a test file, add new cases without changing existing ones.
- Build the cases from examples taken from every former call site: the inputs each site passes and the output its copy produces today, including the boundary values found while comparing behavior. Write expected values out literally; never compute them with the function under test.
- Write these tests before any call site moves. They prove each site's behavior survived the move.
- Reuse rounds call an existing helper. When its tests do not cover the replaced copy's examples, add those cases first.

## Phase 1: extract the safe clusters

Before the first round of either phase, run Establish a commit baseline and require the green unchanged baseline from the Simplification Loop. Then apply every Reuse and Extract now cluster, one cluster per round, without asking. With none, go to Phase 2. Each round:

1. Emit a `SIMPLICITY CHECK` naming the cluster and the shared function.
2. Run the Fence on every copy the round will delete.
3. Write the shared function's tests, then the function, and run those tests. A Reuse round only adds the missing cases that Tests requires. If a case fails, never change its expected value to make it pass: the copies differ. Record the paths changed so far as `SLICE_PATHS`, revert them as step 3 of the Simplification Loop directs, and move the cluster to Ask with the failing example.
4. Move every call site to the shared function, then delete the old copies and any pass-through wrappers.
5. Record `SLICE_PATHS` and continue with steps 3 and 4 of the Simplification Loop. Commit the round as one commit.

Never split a cluster across rounds or combine two clusters in one round; step 3's advice to split a large diff does not apply, because a partial extraction leaves one more copy than it found.

**Slice paths.** A round's `SLICE_PATHS` must cover the in-scope paths it changes and may also include, for that cluster only, the files that hold its other copies and call sites, the shared function's module, its test file, and in Phase 2 the existing tests its answer lets you edit. This is the only exception to the requirement in step 3 of the Simplification Loop that `SLICE_PATHS` stay inside `REFACTOR_SCOPE_PATHS`. Pass the widened set through `"${CLAUDE_PLUGIN_ROOT}/scripts/review-artifact-patterns.sh" --without-protected-artifacts`. If the helper drops a path, revert the round and move the cluster to Ask.

**Uncommitted work outside the scope.** The checkpoint commits only `REFACTOR_SCOPE_PATHS`, so a round's commit would take in any uncommitted change in an out-of-scope path, and its revert would discard it. Before the round's first edit, list the paths outside `REFACTOR_SCOPE_PATHS` that it will change and require `git status --porcelain` limited to them to print nothing. If it prints anything, do not start the round: leave the cluster in place and report those paths, so the user can commit that work or add the paths to the scope and run again.

If verification fails, revert the round as step 4 of the Simplification Loop directs and move the cluster to Ask with the failing check. If step 3's clarity judgment rejects the round, revert it as step 3 directs, leave the cluster in place with the reason, and continue with the next round. Step 3's instruction to stop when no candidate remains does not apply here, because Phase 2 still runs.

After the last round, sweep: search the scope again for each extracted concept. Any copy left over gets its own round, or an Ask item when it differs.

## Phase 2: ask about the rest

Present every Ask cluster in one message, as numbered items. Each item gives:

- the call sites, as `path:line`
- the shared intention, in one line
- every exact difference, or `identical; high-stakes: <area>`
- every existing test the extraction would edit, and the edit
- the proposed function signature
- your recommendation: **unify** on one behavior (name which), **keep the differences** as explicit options, or **leave separate**

Recommend leaving separate when keeping the differences would take more than three options. Then wait for the user's answers.

Apply each answered cluster in the same session as its own round, with the Phase 1 order, slice paths, and verification. An answer permits only the test edits that its item listed. Under **unify**, the shared function's new tests expect the chosen behavior's output for the callers it changes, still written out literally, in place of the output their copies produce today. A **unify** answer also lets the expected values change in the tests of the callers whose behavior it changes; keep each one written out in its test, and name those callers in the commit message. A cluster the user does not answer stays as it is.

## Report

End with:

- each cluster extracted or reused, with its commit, plus wrappers removed and re-exports kept
- each user decision, and every caller whose behavior changed because of one
- clusters left in place, and why
- Report-only duplication and copies outside the scope, as `NOTICED BUT NOT TOUCHING` markers
- the verification result before the first round and after the last
