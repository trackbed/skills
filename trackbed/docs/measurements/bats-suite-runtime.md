# Bats Suite Runtime

How to run and time the suites is in the development guide: [parallel runs](../development.md#running-bats-suites-in-parallel) and [suite cost](../development.md#measuring-bats-suite-cost).

## 2026-11-30: hosted Pull Request matrix

The [hosted benchmark](https://github.com/trackbed/skills/actions/runs/46522859116) ran the full `make -C trackbed test-bats` target serially and in parallel on each runner. Each pair used the same checkout and toolchain on one runner, with the run order reversed on a second runner of the same image. Timings are wall-clock seconds for the Bats target. GNU parallel setup took 0 seconds on Ubuntu and 2–9 seconds on macOS, measured separately.

| Runner | Bash | Workers | Serial first (serial / parallel) | Parallel first (serial / parallel) |
| --- | --- | --: | --: | --: |
| `ubuntu-latest` | System 5.3.9 | 4 | 436 / 200 | 366 / 164 |
| `macos-latest` | System 3.2.57 | 3 | 952 / 370 | 564 / 241 |
| `macos-latest` | Homebrew 5.3.20 | 3 | 1058 / 272 | 795 / 359 |

All 12 runs discovered the same 135 suite files and reported identical TAP outcomes for 2,392 cases (2,391 passed, one skipped, zero failures). The skip was the browser smoke under Node.js 20. The workflow runs that smoke separately on Node.js 22. In every job, a deliberate failure in an ordinary suite and in a serial-marked suite produced a TAP failure and a nonzero Make exit in both modes.

The Pull Request matrix uses the measured counts of four workers on Ubuntu and three on both macOS jobs. The [workflow](../../../.github/workflows/tests.yml) installs GNU parallel for the matrix and sets `BATS_JOBS` on its full Bats step.

## 2026-11-21: serial and parallel runs on one laptop

Host: Apple M5 Pro, 48 GiB RAM, macOS 26.5.1 arm64, Bash 5.3.20, Bats 1.14.0, GNU parallel 20261022, Node 26.13.1, and Python 3.15.2, on commit `5815d458` plus the SKILLS-131 runner change. All 130 top-level suites, 2,332 tests. Other Conductor workspaces were running agents and tests on the same host throughout, so load was not controlled; the load average is given for each run. Durations are wall-clock seconds for `bash trackbed/tests/run-tests.sh`.

| Run | Duration | Load average | Result |
| --- | --: | --: | --- |
| Serial with `TRACKBED_BATS_TIMINGS=1` | 1,397s (23m 17s) | about 75 | 2,328 passed; the 4 failures were `makefile.bats` runner tests that inherited the outer `TRACKBED_BATS_TIMINGS`, which `setup_bats_runner_repo` now unsets |
| Serial (default) | 808s (13m 28s) | 12–31 | 2,332 passed |
| `TRACKBED_BATS_JOBS=8` | 234s (3m 54s) | 17–31 | 2,331 passed, 1 failed (see below) |
| `TRACKBED_BATS_JOBS=8` | 206s (3m 26s) | 12–14 | 2,332 passed |
| `TRACKBED_BATS_JOBS=16` | 251s (4m 11s) | 13–14 | 2,332 passed |

At comparable load, 8 jobs cut the Bats run from about 13.5 minutes to about 3.5, roughly a 3.9× speedup; 16 jobs was slower than 8 on this host. The slowest suites in the timed serial run were `check-environment.bats` (269s), `adversarial-review-runner.bats` (110s), `confirm-review-responses.bats` (80s), `plan-to-pr-validation.bats` (78s), and `resolve-base.bats` (74s). Those per-suite times come from the run at load average about 75 and are inflated compared with the other rows; under the same load, the longest suite sets a floor for a parallel run. Neither the serial nor the parallel numbers are a measurement of the whole `pr-verify` gate.

The one parallel failure was `commit-conventions-guidance.bats` "this repository exposes its explicit plain-English branch rule above history", which passed when rerun alone. It compares `git for-each-ref` before and after a read-only block, so a ref that another worktree sharing the same `.git` writes in that window fails it, in serial runs too. That cannot happen in a fresh CI clone, so the suite is not marked serial.

## 2026-09-08: time per suite

This inventory is out of date: several of these suites have been renamed, split, or removed since.

Measured on commit `183f1728` plus this timing change: Apple M4 Max, 36 GiB RAM, macOS 26.4.1 arm64, Bash 5.3.9, Bats 1.14.0, Node 24.14.1, and Python 3.14.7. Locked Node dependencies were installed before measurement. One full serial run and immediate serial repeats of its three slowest suites used the commands above, with no concurrent test or scan jobs launched by this workflow. Background host activity and cache state were not controlled.

All 73 selected suites passed. Their elapsed intervals sum to **1,649 seconds (27m 29s)**; this excludes runner setup/reporting outside those intervals and is not a measurement of the full `pr-verify` gate. Every repeated suite also passed. Values below are seconds; a dash means no repeat was collected.

| Suite | Full run | Focused repeat | Status |
| --- | --: | --: | --- |
| `adversarial-review-guidance.bats` | 2 | — | Passed |
| `adversarial-review-runner.bats` | 57 | — | Passed |
| `audit-agent-config-guidance.bats` | 1 | — | Passed |
| `auto-format.bats` | 39 | — | Passed |
| `benchmark-hook-overhead.bats` | 6 | — | Passed |
| `block-rm-rf.bats` | 55 | — | Passed |
| `bootstrap-dev.bats` | 17 | — | Passed |
| `check-enabled.bats` | 13 | — | Passed |
| `check-environment.bats` | 38 | — | Passed |
| `clean-gone-branches.bats` | 56 | — | Passed |
| `code-deprecate-guidance.bats` | 4 | — | Passed |
| `code-migrate-guidance.bats` | 2 | — | Passed |
| `confirm-review-responses.bats` | 121 | 60 | Passed |
| `context-links.bats` | 14 | — | Passed |
| `contract-registry-helper.bats` | 3 | — | Passed |
| `convert-plugin.bats` | 290 | 90 | Passed |
| `demo-reel-skill.bats` | 3 | — | Passed |
| `dev-server-scripts.bats` | 16 | — | Passed |
| `discovery-delegation-guidance.bats` | 1 | — | Passed |
| `docs-sync-release-guidance.bats` | 2 | — | Passed |
| `experience-quality-guidance.bats` | 1 | — | Passed |
| `feature-spec-guidance.bats` | 1 | — | Passed |
| `find-sibling-bugs-guidance.bats` | 1 | — | Passed |
| `forward-progress-guidance.bats` | 1 | — | Passed |
| `git-fixture-helper.bats` | 8 | — | Passed |
| `github-review-guidance.bats` | 2 | — | Passed |
| `guidance-contract-helper.bats` | 4 | — | Passed |
| `gut-check-guidance.bats` | 1 | — | Passed |
| `harden-security-guidance.bats` | 1 | — | Passed |
| `issue-and-plan-to-pr-guidance.bats` | 3 | — | Passed |
| `linear-backlog-refine-guidance.bats` | 1 | — | Passed |
| `linear-breakdown-findings-guidance.bats` | 1 | — | Passed |
| `linear-issue-define-guidance.bats` | 16 | — | Passed |
| `linear-issue-implement-guidance.bats` | 0 | — | Passed |
| `linear-issue-to-pr-guidance.bats` | 3 | — | Passed |
| `linear-review-pr-guidance.bats` | 4 | — | Passed |
| `linear-select-next-guidance.bats` | 2 | — | Passed |
| `lint-skill-contracts.bats` | 79 | — | Passed |
| `makefile.bats` | 49 | — | Passed |
| `noninteractive-git.bats` | 24 | — | Passed |
| `optimize-skill.bats` | 9 | — | Passed |
| `outside-view-guidance.bats` | 0 | — | Passed |
| `plan-to-pr-validation.bats` | 64 | — | Passed |
| `pr-create-guidance.bats` | 39 | — | Passed |
| `pr-generate-description-guidance.bats` | 4 | — | Passed |
| `pr-walkthrough.bats` | 7 | — | Passed |
| `product-describe-behavior-guidance.bats` | 2 | — | Passed |
| `product-pulse-guidance.bats` | 0 | — | Passed |
| `qa-intake-guidance.bats` | 0 | — | Passed |
| `recreate-commits-push-target.bats` | 27 | — | Passed |
| `refactor-pass-guidance.bats` | 2 | — | Passed |
| `release.bats` | 61 | — | Passed |
| `repository-instructions.bats` | 0 | — | Passed |
| `resolve-base.bats` | 85 | — | Passed |
| `resolve-stack-membership.bats` | 16 | — | Passed |
| `review-diff-scripts.bats` | 29 | — | Passed |
| `review-execution-guidance.bats` | 1 | — | Passed |
| `review-shared-tree.bats` | 11 | — | Passed |
| `session-automate-repeats-guidance.bats` | 2 | — | Passed |
| `session-search-scripts.bats` | 1 | — | Passed |
| `siw-issue-reservation.bats` | 177 | 218 | Passed |
| `skill-create-guidance.bats` | 1 | — | Passed |
| `skill-resource-references.bats` | 7 | — | Passed |
| `skill-review-eval.bats` | 8 | — | Passed |
| `skill-source-audit-guidance.bats` | 0 | — | Passed |
| `skill-usage-stats.bats` | 6 | — | Passed |
| `skillopt-adapter.bats` | 9 | — | Passed |
| `skillopt-candidate-review.bats` | 8 | — | Passed |
| `skillspector-runner.bats` | 77 | — | Passed |
| `test-audit-guidance.bats` | 1 | — | Passed |
| `visual-check-slop.bats` | 34 | — | Passed |
| `workflow-artifacts-cleanup.bats` | 2 | — | Passed |
| `worktree-helper.bats` | 17 | — | Passed |

The first investigation target is `convert-plugin.bats`, the largest contributor in the full run (290 seconds, about 18% of the total). Its 90-second repeat shows substantial variability; suite timing alone cannot attribute that difference to fixture setup, package installation, filesystem/cache state, or background load. Measure those phases and the individual full-plugin installation cases next before proposing a fixture change. `siw-issue-reservation.bats` (177/218 seconds) is another substantial contributor; preserve its lock-contention and recovery assertions in any follow-up. These measurements justify further attribution, not removed tests, shared mutable fixtures, or parallel Bats execution.
