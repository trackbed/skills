# Keep Code Review Reports in `.context/` Inside Conductor Workspaces

- Status: PROPOSED
- Date: 2026-11-22
- Deciders: repository maintainer (behavior requested in SKILLS-161; design choices made during the implementation)

## Context

`trackbed:pr:code-review` writes `REVIEW_OVERVIEW.md` to the project root, and `trackbed:pr:resolve-review` and `trackbed:git:fixup` update it there. In the root the report is an untracked file, so every tool that looks at untracked files has to know to skip it:

- the `confirm-review-responses` hook stops a commit that stages a protected report;
- the shared review-scope collector drops protected reports from the reviewed files;
- the review execution ledger leaves its own report out of the scope snapshot;
- `trackbed:pr:resolve-review` keeps the report out of its rollback stash.

That handling needed three fixes in one week (#1201, #1248, #1203). Conductor gives each workspace a Git-ignored `.context/` directory for agent files, and several workflows already keep run state there, such as the review convergence archive and the resolver's checkpoints. A file there never appears in `git status`, a stash, or the review scope.

Conductor sets `CONDUCTOR_WORKSPACE_PATH` to the workspace checkout, and other skills already read Conductor's workspace variables. An agent can still work in a nested checkout that inherits the variable, such as a Claude Code agent worktree under the repository's `.claude/worktrees/`.

## Decision

1. **One helper decides.** `scripts/report-dir.sh` prints the absolute directory a report belongs in. It prints `<root>/.context`, creating the directory when absent, only when all of these hold. Otherwise it prints the project root: the Git top-level, or the current directory outside a repository.
   - `CONDUCTOR_WORKSPACE_PATH` is set and resolves to the same directory as the current Git top-level, so a nested checkout keeps its own root.
   - `git check-ignore` reports `.context/` as ignored.
   - `.context` is absent or a real directory, not a symlink or a file.
2. **Producers and readers use the helper.** `trackbed:pr:code-review` writes `REVIEW_OVERVIEW.md` and its `--visual` page to that directory and looks for its previous report only there. `trackbed:pr:resolve-review` reads and writes `REVIEW_OVERVIEW.md` there, `trackbed:pr:review-convergence` archives it from there, and `trackbed:git:fixup` updates it there. The helper ships in both the Claude Code and the Codex plugin.
3. **Detectors look in both places.** Findings auto-detection, `trackbed:workflow:cleanup-artifacts`, and `trackbed:workflow:suggest-next` check every project-root report named in the hook's protected report list both at the root and under `.context/`. The cleanup registry and the suggest-next stage table mark those entries with `report_dir: true`, and tests keep the marks equal to the protected list. Covering every protected name now lets the follow-up issues move their reports without changing the detectors again. When findings intake finds both copies of a name, it uses the newer one and reports the other as skipped.
4. **Everything else stays.** Outside Conductor, or when `.context/` is not ignored, reports land in the project root as before. The commit hook and its protected report list stay, because those reports still reach the working tree.

## Consequences

- In a Conductor workspace a code review leaves `git status` clean. The skip rules for reports in the root still run, but they no longer see this report.
- A report from before the change can remain in the root. The code review no longer reads it as previous-review context, and cleanup and suggest-next still list it.
- Review in a nested agent worktree keeps writing to that worktree's root, as before. Its reports stay with the checkout they describe.
- The other report writers keep the project root until their own issues move them: the other Pull Request reviews (SKILLS-169) and the audit and QA reports (SKILLS-170). `siw/` stays where it is because users edit specs there.

## Alternatives Considered

### Use `$CONDUCTOR_WORKSPACE_PATH/.context` without comparing it to the current checkout

Rejected. A nested checkout inherits the variable. Its reports would land in another checkout, where its own review, resolver, and cleanup would never find them.

### Always write reports to `.context/`

Rejected. Outside Conductor nothing guarantees that `.context/` is ignored, so the report could become a tracked file in a directory the user never chose. The issue also requires no change outside Conductor.

### Check only whether `CONDUCTOR_WORKSPACE_PATH` is set

Rejected. A repository can lack the ignore rule. Then the report would show up as an untracked `.context/` file, and the skip rules would no longer recognize it.

### List explicit `.context/` copies in the cleanup registry and stage table

Rejected. That doubles about 40 registry entries and 14 stage entries, and the copies could drift from the root entries. One `report_dir` mark per entry keeps each report listed once.
