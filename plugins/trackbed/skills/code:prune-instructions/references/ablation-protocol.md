# Ablation Protocol

## Contents

- Choosing tasks
- Writing the plan
- Conditions
- The prune rule
- Running the helper
- What isolation the runner gives, and what it does not
- Reading the leak audit
- Grading
- Applying the verdict

All commands run from the repository root. `ABLATION` is `python3 <skill-dir>/scripts/ablation.py`, and `--eval-dir` is the run's eval directory.

## Choosing Tasks

Pick one or two tasks that represent the work agents do in this repository and that the text under test claims to help with. A task needs an objective outcome a probe can measure without a person.

The strongest source is a recently merged change whose tests landed with it:

- `base`: the parent of the merge, or of the change's first commit.
- `enforcement_patch`: a Git patch relative to the eval directory, required when Step 3 changed enforcement. Omit the field when no checks changed. Adapt just the checks and their wiring to the task's base. Apply the same patch to both calibration trees and every condition so the runs use the checks that replaced the prose. Keep its paths out of `hide` and `text_under_test` so probe restoration and instruction overlays preserve the patched checks. If a patch cannot apply cleanly to the base and the merged solution, choose another task or skip the eval.
- `prompt`: the task as the issue or Pull Request stated it, rewritten so it does not reveal the solution, file names the fix chose, or the tests.
- Held-out tests: copy the tests the change added into the eval directory and list them under a probe's `files`, which `probe` copies into each finished run. The runs never see them.
- `hide`: files that exist at `base` but must stay unseen during the run, such as a test file the change rewrote. `build` removes them and `probe` restores them from `base`.
- Probes: use held-out tests for task success, the full suite for regression coverage, and a stress test for a representative edge. Run each probe in a fresh copy. A task-success probe goes red to green. A regression probe starts green and must stay green.
- Each probe's `cmd` is an argument list, run without a shell. Write `["sh", "-c", "..."]` when a probe needs shell syntax.

Prefer a task where the instructions under test plausibly matter: one that touches a boundary a rule protects, a workflow a skill covers, or a convention a doc explains. A task no text could influence measures nothing.

Write `rubric.md` beside the plan with three to six lines in the form `- criterion-id (2 points): What the diff must show.`. Use unique IDs and make the point values add up to `rubric_points`. Score outcomes visible in the diff or artifacts, such as correctness, scope, tests, and conventions.

## Writing the Plan

Copy `assets/plan.example.json` to `plan.json` in the eval directory and fill it in. Every file it names is relative to the eval directory.

- `text_under_test` maps exact instruction paths or directories with a trailing `/` to tiers. A directory matches only `.md`, `.mdx`, `.mdc`, and `.txt` descendants. Keep files with any blocked claim out of these tiers. Use exact paths when a directory pattern would include a protected file or when testing other text formats. For symlinked instruction directories, list the in-repository target so the discovery link stays intact.
- Keep guidance specific to other hosts common across conditions. Claude Code runs these tasks and cannot measure whether Cursor applies its rules effectively. The runner rejects Cursor rules in `text_under_test`. Include `AGENTS.md` in a removable tier only when you verify Claude loads it in the conditions meant to include it. A separate `CLAUDE.md` can suppress standalone `AGENTS.md` discovery under the default Claude settings.
- `overlay_from` is `WORKTREE` (default) to test the pruned text from Step 3 before it is committed, or a commit. The inventory includes ignored project-local `CLAUDE.local.md` files. Include one in the working-tree overlay only with the user's approval to send its contents to the eval. Report an omission if affected conditions would otherwise claim to represent the full current setup. For a historical instruction symlink, register the repository-relative target and keep the link in the base tree. When a historical overlay differs from today's file contents, the verdict can inform the report but cannot authorize changing those files.
- `agent.model` is the model the repository's agents normally use. `judge.model` must be a different model; `prereg` refuses a plan where they match.
- `budget_usd` is the approved total for scheduling. Before launching, each attempt reserves 110% of its `agent.max_budget_usd` or `judge.max_budget_usd`. Settled calls use their reported estimated costs even if their results are invalid. Attempts without a reported estimate retain the buffered reservation. Claude applies its cutoff after API calls and actual charges can exceed the estimate and the buffer. Include that limitation and the retry allowance when confirming the budget.
- `replicates` is at least 3.

## Conditions

The default three:

- **A, full:** every tier: root instructions, domain docs, skills, rules.
- **B, domain-only:** root instructions and domain docs; no skills, commands, subagents, or path rules.
- **C, minimal root:** omit the root tier and replace the host's root file, normally `CLAUDE.md`, with `minimal-root.md`. List any other host-loaded root, local, and scoped files you intend to remove and have verified the host exercises. Check which common instructions will still load.

Adjust tiers to the repository. List comparisons in one ordered chain starting from the full condition, each removing a tier or replacing an existing instruction file with shorter content.

## The Prune Rule

The rule is fixed in the plan before any run and is applied mechanically by `score`:

- For each comparison `[larger, smaller]`, the text the larger condition adds is kept only when, on every task, the larger condition's median score beats the smaller condition's median by at least `min_margin`. Otherwise it is dropped.
- A comparison is `undecided` if either of its conditions has fewer than `replicates` graded runs on any task. Leave undecided text in place and rerun within the approved budget or report the gaps.
- Ties and small wins drop the larger text. The burden of proof is on the text.

Choose `min_margin` against the score scale before running: about a third of the rubric's points is a reasonable default for three replicates. Write the reason for the margin in the report.

## Running the Helper

1. `ABLATION prereg --eval-dir <dir>` validates the plan and writes `prereg.lock.json` with hashes of the plan, rubric, judge template, named files, resolved commits, and text under test. Every later command checks the lock. After re-registering with `--replace`, rebuild before running. A paid attempt freezes registration.
2. `ABLATION build --eval-dir <dir>` builds one snapshot per task and condition outside every repository. It starts from the base tree, applies the registered enforcement patch if present, removes held-out paths, and overlays the condition's text. It commits the result with a fixed author, date, message, and branch name. It fails when two conditions differ in any path outside the text under test, or when a sandbox ancestor holds an instruction file a host would load.
3. `ABLATION run --eval-dir <dir> [--parallel N]` runs every missing replicate. Each run copies its snapshot to a fresh, opaquely named directory and starts a new headless session there with the task prompt. Order is replicate-major with conditions shuffled per round, so time-of-day drift spreads across conditions. Existing runs are kept; rerunning the command fills gaps.
4. `ABLATION audit --eval-dir <dir>` parses every transcript, then lists leaks, the text each run opened, and the text no run opened. It exits 1 when any run is invalid.
5. `ABLATION blind`, `ABLATION probe`, and `ABLATION judge` grade the valid runs. `ABLATION score` applies the rule and prints the scorecard. `ABLATION status` verifies the lock and reports spend so far.

## What Isolation the Runner Gives, and What It Does Not

The runner starts `claude -p` with `--setting-sources project,local`, `--strict-mcp-config`, `--no-session-persistence`, `WebFetch` and `WebSearch` disallowed, and the plan's model, budget, permission mode, and tools. Checked on Claude Code 2.1.335:

- Project settings only keep the user's own `CLAUDE.md`, user skills, user plugins, and user MCP servers out of the session. Claude Code's built-in skills and plugins still load, identically in every condition.
- The runner disables project and local hooks through the session settings. If a task depends on an agent hook for enforcement or the machine has administrator-managed hooks that affect the session, choose a task and environment where those hooks cannot affect the result.
- The project's `CLAUDE.md`, its `@` imports, and `.claude/skills/` in the snapshot load normally, so the condition's text is what the session sees.
- Instruction files in parent directories would load into every condition, which is why the sandbox must live outside any repository and `build` checks its ancestors.
- The session can still run any shell command as the user. Isolation is about what the agent is told, not a security boundary. Snapshots hold no history, so `git log` cannot reveal deleted text, but the network can, which is why web tools are disallowed and the audit flags network commands.

A different host or version can load different surfaces. The audit's positive control catches the most common failure: when a condition's tree holds `.claude/skills/<name>/SKILL.md` and the session's start event does not list `<name>`, the ablation of skills tests nothing, and the run is invalid.

## Reading the Leak Audit

`audit.json` lists, per run:

- `leaks`: `no-init`, `no-result`, or `failed-result` for incomplete or unsuccessful sessions, `plugin` for a non-built-in plugin, `mcp`, `control` for an unloaded expected skill, `outside-workspace`, `host-path`, and `network`.
- `opened`: text-under-test files the run read through a file tool, a content search, or a shell command naming the path.
- `invoked_skills`: skills the run called.
- `possibly_loaded`: root instruction files, Claude rules, and transitive repository-local imports present in the snapshot. Their presence identifies candidates for preloading. The transcript's skill list records observed skill discovery separately.

The report lists observed opens and possible preloads. Omit possible preloads from the never-opened list because the transcript may omit reads performed during session startup.

The latest audit determines which runs count toward the verdict. Rerun an invalid run with a new replicate number (`--replicate 4`) and record the replacement in the report. If the same leak repeats in one condition, stop: the conditions no longer differ only in the text under test. Fix the cause and start a new eval directory.

## Grading

- `blind` writes one bundle per valid run into the sandbox. Each contains `task.md`, `diff.patch`, and optional UTF-8 text `artifacts/` from the task's globs. Bundle generation removes workspace paths and commit identifiers and excludes the text under test, filtered paths, and Git metadata. The ID-to-run key stays in `sealed/key.json` outside the bundle.
- `probe` copies each valid run's final tree, restores hidden files and probe files, runs every probe command, and records pass or fail and points.
- `judge` runs the judge model in random bundle order with read tools, the frozen prompt, and the rubric. It validates every criterion and derives the total from its points. Invalid replies and timeouts remain pending and can be retried within the budget.
- A replicate's score is the judge's total plus the probe points it passed.

Do not open `sealed/key.json`, transcripts, or the per-run directories while judging is in progress, and do not adjust any score by hand.

## Applying the Verdict

Use `scorecard.json`, not a reading of it:

- `selected_condition` is the configuration reached by following consecutive `drop` verdicts from the full condition. A `keep` or `undecided` verdict stops the chain, so a later `drop` remains diagnostic.
- Apply the scorecard's `delete` paths and `replace` sources. If any target differs from the baseline tested on any task, the scorecard withholds the entire edit set and lists `blocked_paths`. Report those paths and use a new eval to measure the current versions. Mark `undecided` text unproven and list the missing runs.
- `extra_text_hurt_on`: tasks where the larger condition scored below the smaller one. Read those runs' bundles and transcripts and record what the text led the agent to do.

Then look across transcripts for failure modes that repeat in at least two runs, such as a skipped generation step, a wrong test command, an edit to a generated file, or a forbidden import. Each one becomes a check under the conversion rules in `claim-ledger.md`, not a new sentence of prose.
