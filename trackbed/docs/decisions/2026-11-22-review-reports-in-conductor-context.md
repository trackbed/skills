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
   - `.context` is absent or a real directory. The helper rejects symlinks and non-regular report paths in either output directory and verifies that each `.context/` output is Git-ignored.
2. **Producers and readers use the helper.** `trackbed:pr:code-review` writes `REVIEW_OVERVIEW.md` and its `--visual` page to that directory and looks for its previous report only there. `trackbed:pr:resolve-review` reads and writes `REVIEW_OVERVIEW.md` there, `trackbed:pr:review-convergence` uses that path for file-backed results and leaves standalone reports in place, and `trackbed:git:fixup` updates it there. The helper ships in both the Claude Code and the Codex plugin.
3. **Detectors look in both places.** Findings intake scans both locations for its supported findings reports. The cleanup registry and the next-step stage table mark their eligible project-root reports with `report_dir: true` using the hook's protected list. Next-step suggestions pass the discovered code review report path to the resolver. A stage can list other reports in either location and suggest only commands that can open the selected copy. When findings intake finds both copies of a name, it uses the newer one and reports the other as skipped.
4. **Everything else stays.** Outside Conductor, or when `.context/` is not ignored, reports land in the project root as before. The commit hook and its protected report list stay, because those reports still reach the working tree.

## Consequences

- In a Conductor workspace a code review adds no untracked report to `git status`.
- A report from before the change can remain in the root. The code review no longer reads it as previous-review context, and cleanup and suggest-next still list it.
- Review in a nested agent worktree keeps writing to that worktree's root, as before. Its reports stay with the checkout they describe.
- SKILLS-170 extends this helper to QA and the refactor, outside-view, agent-readiness, dependency, docs, and whole-product audits. These workflows name their default output files when calling the helper. When they read a prior report or QA baseline, the helper checks both locations and returns the newer regular file if both exist. `siw/` stays where it is because users edit specs there.
- SKILLS-169 extends the helper to product, GitHub, GitHub reply, convention, overengineering, and copy review. These workflows pass their output filenames through `--files` and can read existing reports from both locations.

## Alternatives Considered

### Use `$CONDUCTOR_WORKSPACE_PATH/.context` without comparing it to the current checkout

Rejected. A nested checkout inherits the variable. Its reports would land in another checkout, where its own review, resolver, and cleanup would never find them.

### Always write reports to `.context/`

Rejected. Outside Conductor nothing guarantees that `.context/` is ignored, so the report could become a tracked file in a directory the user never chose. The issue also requires no change outside Conductor.

### Check only whether `CONDUCTOR_WORKSPACE_PATH` is set

Rejected. A repository can lack the ignore rule. Then the report would show up as an untracked `.context/` file, and the skip rules would no longer recognize it.

### List explicit `.context/` copies in the cleanup registry and stage table

Rejected. That doubles about 40 registry entries and 14 stage entries, and the copies could drift from the root entries. One `report_dir` mark per entry keeps each report listed once.
