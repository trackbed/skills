# Development Guide

Contributor reference for testing, verification, skill security scanning, skill-change evals, and the SkillOpt eval pilot. For the contribution workflow see [CONTRIBUTING.md](../../CONTRIBUTING.md); for component conventions see the repo-root [AGENTS.md](../../AGENTS.md).

Component scalar consumers (the converter, README/catalog generator, linter and site) fold `>` text and retain `|` line breaks, blank paragraphs and extra indentation. They trim trailing block-scalar whitespace, including `+` chomping. Shared fixtures in `trackbed/tests/fixtures/component-scalars.json` pin these semantics. The linter validates the same decoded values that the frontmatter manifest generator writes. Use JSON value types for `required_file_contracts` expectations in `synced-contracts.yaml`, such as `true` for a boolean.

Agent field types live in `trackbed/scripts/schemas/skill-contracts.json`. Repository lint requires name, description, model and color; the converter preserves optional public fields and filename fallback. Model names remain open strings, including `inherit`; tool fields accept comma-delimited strings or string arrays. Capabilities retain empty-array support.

Skill `permissions` metadata has no executable consumer in this repository: the converter does not turn it into host permissions, and the linter only checks its presence where a text contract requires it. Its values are descriptive; no allowed vocabulary or enforcement gate is defined here. Host tool controls, such as agent `tools` and `disallowedTools`, have separate contracts.

## Running the Tests

The hooks are tested using [BATS](https://github.com/bats-core/bats-core) (Bash Automated Testing System). Pure JavaScript and Python helper modules also have focused unit test runners. The Bats suite requires `jq` for JSON parsing in hooks.

### Setup

```bash
# Read-only prerequisite check
bash trackbed/scripts/bootstrap-dev.sh --check

# Explicit setup (Node.js 20+, npm, and Python 3.11+ must already be available on Linux)
bash trackbed/scripts/bootstrap-dev.sh --install
```

### Running Tests

Start with the closest single-file target in [code-map.md](code-map.md#source-to-test-map). Use smoke for representative feedback and the complete gates below for Pull Request and release validation; focused and smoke checks do not replace those gates. The [dated Bats measurements](#measuring-bats-suite-cost) record host conditions and suite costs separately from the older aggregate timings.

```bash
# Run the representative cross-language smoke loop (budget: under 30 seconds)
make -C trackbed test-smoke

# Run the suites mapped to the files changed against origin/main
make -C trackbed test-changed

# Run the complete Node, Python, and Bats suite
make -C trackbed test

# Run only Bats integration tests
make -C trackbed test-bats

# Run one Bats integration test file
make -C trackbed test-bats-file BATS_TEST_FILE=tests/block-rm-rf.bats

# Run only Node unit tests
make -C trackbed test-node

# Re-run affected Node tests when their files or dependencies change
make -C trackbed test-node-watch

# Run the closest Node test for a changed source file
make -C trackbed test-node-file NODE_TEST_FILE=tests/node/frontmatter.test.js

# Run only Python unit tests
make -C trackbed test-python

# Run one Python unit test file
make -C trackbed test-python-file PYTHON_TEST_FILE=tests/python/test_git_command_parser.py

# Run the full Node and Python unit suites with coverage floors
make -C trackbed unit-coverage

# Run all coverage gates and validate the production-source inventory
make -C trackbed coverage

# Run with verbose output (show test names)
make -C trackbed test-verbose

# Run converter Node contracts and Bats CLI smoke tests
make -C trackbed test-convert

# Run only block-rm-rf tests
make -C trackbed test-block

# Run only auto-format tests
make -C trackbed test-format

# Run only skill usage stats tests
make -C trackbed test-skill-usage
```

The initial coverage baselines are 80% lines, 70% branches, and 80% functions for Node, plus a 35% production-line aggregate for Python. They sit below the measured results (91.82%/82.66%/95.24% for the Node production aggregate on Node 20.20.2, and 49.59% for Python locally against 51.23% in CI) and should only ratchet upward.

`coverage-node` keeps the human-readable test report separate from the machine-readable LCOV report. The gate matches each LCOV source to the JavaScript production inventory, sums hit and total counters for `measured` sources, and applies the baselines to those weighted production totals. Test files and registered `contract_only` sources do not contribute to the denominator. Missing measured sources, unregistered production sources, malformed records, duplicate source records, and impossible hit/total pairs fail the gate. A valid zero branch or function denominator is treated as 100% because the measured sources contain no obligations for that metric.

The copied-Makefile regression fixture was exercised with Node 20.20.2 and the development runtime, Node 24.14.1. On both runtimes, deliberately undercovered production failed the gate despite a test file containing 120 fully executed assertions; the counter fixtures also cover unequal file sizes so a simple average of per-file percentages cannot satisfy the contract.

`coverage-python` also enforces a 20% per-file floor (`PYTHON_FILE_COVERAGE_MIN`) on every `measured` source and prints the ten lowest-covered files with the floor each one must clear. Sources that predate the floor are seeded in `python.measured_floors` with the lower value they currently hold; a seeded file that climbs 15 points past the default floor (`PYTHON_FILE_COVERAGE_STALE_MARGIN`) fails the gate until its entry is deleted, so the ratchet only moves upward. Keep floors conservative: `trace` attributes lines slightly differently across supported Python versions, so a floor set at a file's exact measurement will flap.

Bats exercises shell integration behavior, so `coverage` reports its complete top-level `tests/*.bats` file/test inventory as a contract proxy rather than claiming line coverage.

Register production sources in [the coverage inventory](../config/coverage-production-sources.json). The `coverage` target uses [`discover_sources`](../scripts/coverage-gate.py) to match paths and extensions, regardless of executable permissions:

- JavaScript, Python and shell (`.js` and `.mjs`, `.py`, `.sh`) under `trackbed/evals/`, `trackbed/hooks/`, `trackbed/scripts/` and the `scripts/` directories of both shipped and repository-maintenance skills (`trackbed/skills/` and `.agents/skills/`).
- JavaScript and shell in shipped skills' `assets/` directories, plus JavaScript in `trackbed/shared/` asset directories.

Discovery skips symlinks, Python `test_*.py` files and `__init__.py`.

Put JavaScript and Python files in `measured` when the native coverage report includes them consistently across supported runtimes; otherwise put them in `contract_only` and map each source to one or more top-level `trackbed/tests/*.bats` contracts. A contract-only source may still appear incidentally in a native report, but the coverage gate does not require it there or include its Python result in the measured aggregate. Vendored JavaScript assets that are intentionally outside coverage may instead be registered in `javascript.excluded` with a non-empty rationale. Shell sources, including skill assets, use `contract_only`. The Bats runner does not recurse into nested test directories, so mapped contracts must be top-level files. Update the inventory whenever a production source is added, moved, removed, or changes coverage mode.

The optional `python.measured_floors` map records accepted debt against the per-file floor by mapping a measured Python source to the lower percentage it currently holds. Keys must name measured sources, and values must be non-negative numbers below the stale-floor threshold (`PYTHON_FILE_COVERAGE_MIN + PYTHON_FILE_COVERAGE_STALE_MARGIN`); invalid entries fail every coverage target that consumes the map.

`test-changed` runs the Node, Python, and Bats suites mapped to every file changed against `FORMAT_BASE` (`origin/main` locally), including staged, unstaged, and untracked files, so the fast loop follows the change. Each changed file selects suites by these rules:

- A top-level `tests/*.bats` suite, a `tests/node/*.test.js` or `tests/python/test_*.py` file, or a maintenance-skill `test_*.py` selects itself.
- A file anywhere in a skill directory selects the suites that read that skill, as the [skill contract lookup](code-map.md#skill-contract-lookup) derives them.
- A shared Markdown file selects the suites listed for its exact repository-relative path in `shared_suites` in the coverage inventory. Add a mapping when a suite checks that reference directly. This selects tests without counting prose as executable coverage.
- A source in a `contract_only` map selects its Bats contracts.
- A measured Python or JavaScript source also selects the suites whose `measured_suites` patterns match its repository-relative path in [the coverage inventory](../config/coverage-production-sources.json). These case-sensitive patterns use Python's `fnmatchcase`, so `*` includes subdirectories. Add a mapping when the skill and filename rules miss a measured source. Each suite runs once even if multiple rules match.
- A JavaScript or Python source in the plugin or a maintenance skill also selects the unit test that shares its name: `tests/node/<name>.test.js` for JavaScript, `tests/python/test_<name>.py` for Python with hyphens read as underscores, and for a maintenance-skill script, `test_<name>.py` beside it.

The target prints each selected suite with the files that selected it, then lists changed files with no mapped suite so you can pick one from [code-map.md](code-map.md#source-to-test-map). With no changes, or none that map, it reports that no tests ran and exits 0. CI and `pr-verify` still run the full suite.

`trackbed/scripts/changed-tests.py` also lists paths for `make format` and `make format-check`. Each formatter receives existing paths that match its Git pathspecs. These come from Git's added, copied, modified, and renamed entries and from non-ignored untracked files. Test selection also considers deleted paths and rename sources when looking for existing suites.

For Node changes, `test-node-watch` uses the [built-in test runner's dependency watching](https://nodejs.org/docs/latest-v20.x/api/test.html#watch-mode). For a focused change-to-test loop, use `test-node-file` with the closest mapping in [code-map.md](code-map.md); the equivalent npm command is `npm run test:node:file -- trackbed/tests/node/<file>.test.js` from the repository root.

The `NODE_TEST_FILE`, `PYTHON_TEST_FILE`, and `BATS_TEST_FILE` values are paths relative to `trackbed/`, because `make -C trackbed` enters that directory before running the target. Each single-file target exits with a usage error when its variable is omitted.

Single-case selection uses the runners directly from the repository root. Keep Node flags before the file path; Python uses a dotted module/class/method selector:

```bash
node --test --test-name-pattern='^formatFrontmatter omits undefined fields without dropping false values$' trackbed/tests/node/frontmatter.test.js
(cd trackbed && python3 -m unittest tests.python.test_session_search_python38.SessionSearchPython38Tests.test_extractors_start_with_empty_input)
bats --filter '^allows apostrophes and substitution text inside shell comments$' trackbed/tests/block-rm-rf.bats
```

Install dependencies for the selected suite; a focused target's prerequisite check is only a baseline:

- Node files need Node.js 20+ and root `npm ci` (including the YAML parser). Some fixtures invoke Git, Bash, or Python.
- Python files need Python 3.11+; the unit runner uses the standard library. Tests that invoke external tools also need those tools installed.
- Bats files need Bash, Bats, and `jq`. Guidance suites commonly invoke Python; converter and installer suites also invoke Node, Git, and Make and need root `npm ci`. Read the selected suite's setup and subprocess commands for additional prerequisites.
- Browser smoke needs Bats, Node.js 22+ with built-in WebSocket support, Python, and Chrome/Chromium. Set `TRACKBED_BROWSER_SMOKE_CHROME` to its executable if autodetection fails. This target requires the browser and fails when unavailable.

The contributor floor is Python 3.11+, matching Ruff, mypy, and the normal CI jobs, with Node.js 20+ and the pinned tools in `requirements-dev.txt` and `package-lock.json`. The parser safe-path regression uses Python 3.11’s `-P` flag. Only the isolated session-search extractors and the Python hook runtime support Python 3.8.

The additional checks in the Hook Tests workflow have local entry points:

```bash
# Same static and formatting commands as CI
make -C trackbed lint format-check
# Same required browser interactions as CI
make -C trackbed test-walkthrough-browser
# Requires an actual Python 3.8 interpreter; override its executable path if needed
make -C trackbed test-python38-compatibility PYTHON38=python3.8
```

The `Run hook tests` aggregate requires successful hook-matrix, browser-smoke, static-check, and Python 3.8 compatibility jobs. It checks every job in its `needs` list with one generic check, so a job added to that list is required without another edit. Failure, cancellation, or skipping any of them fails the aggregate. Other workflows, including the documentation site and isolated installer checks, retain their separate CI jobs.

The Linux and macOS system Bash jobs use `coverage` as their full Node and Python unit test run. It checks Node LCOV, combines Python traces from both discovery roots, and validates the Bats contract inventory. The jobs also run the measured smoke subset, and every hook-matrix job runs the Bats suite.

### Pre-PR Verification

Run `npm run format` (or `make -C trackbed format` from the repository root) to format changed files. It uses the same file selection and configuration as `npm run format:check`, which checks without writing. Both include committed changes against `origin/main` (override with `FORMAT_BASE`), working-tree changes, and untracked files; deleted files are skipped.

Run the closest focused target first when iterating on a change. `make -C trackbed test-smoke` provides representative cross-language feedback; `make -C trackbed test` is the complete default suite. It runs the Node unit tests, Python unit tests, and Bats integration tests. For ordinary Pull Request verification, run:

```bash
make -C trackbed pr-verify
```

The `pr-verify` target runs the read-only dependency check, shell/Python/JS linting, format checks, skill-contract linting, changed-skill SkillSpector scanning with `--fail-on high`, the Bats suite, and `coverage`. The coverage-backed Node and Python runs supply both the unit test results and coverage gates. CI additionally runs environment-specific compatibility and isolated installer jobs. The Bats suite covers the skill-review eval, and `make verify` adds the standalone eval pass.

To verify prerequisites without running any gate, use `make -C trackbed check-deps` (or `npm run check:deps`). It is read-only: it reports missing tools and installs nothing.

Register each fixed output in the [workflow artifact catalog](../shared/workflow-artifacts/references/workflow-artifacts.json) with its `id`, `path`, and `producer`. Add a `cleanup` object when cleanup should offer the artifact for removal. For next-step guidance, reference the catalog ID from `artifact_ids` in the [stage table](../skills/workflow:suggest-next/references/artifact-stages.json). A stage can group paths that share a producer.

Set `protect_basename` to `true` to protect the final path component in any directory. For example, `siw/SPEC_STRENGTHENING_PLAN.html` produces `SPEC_STRENGTHENING_PLAN.html`. Cleanup also checks `.context/` for eligible project-root entries with this flag. Next-step inventory checks `.context/` for project-root stage paths that match a protected basename pattern.

The generator preserves catalog order within the report and HTML sections. Run `python3 trackbed/scripts/generate-protected-artifacts.py --write` from the repository root after changing protection. `make -C trackbed skill-contracts` checks that the bundled list matches the catalog.

Historical runtimes measured locally on an Apple silicon laptop, for choosing the smallest useful gate (the original sample did not record a date or detailed host/runtime versions):

| Target | Runtime | Notes |
| --- | --- | --- |
| `check-deps` | 0.4s | Read-only tool check |
| `test-smoke` | 8.9s | Representative cross-language loop |
| `coverage` | 51s | Measured when the target also ran Python without tracing |
| `pr-verify` | 28m | Dominated by `test-bats` |

See the [2026-11-21 Bats measurements](#measured-on-2026-11-21) for a more recent comparison of serial and parallel runs. Run `make -C trackbed coverage` on its own when only the unit suites, inventory, or floors are in question.

#### Running Bats suites in parallel

`BATS_JOBS=N` runs the full Bats suite N files at a time through `bats --jobs N --no-parallelize-within-files`. Tests inside one file still run in order. It works with any target that includes `test-bats`, and the runner reads the same value from `TRACKBED_BATS_JOBS`:

```bash
make -C trackbed test BATS_JOBS=8
make -C trackbed pr-verify BATS_JOBS=8
TRACKBED_BATS_JOBS=8 bash trackbed/tests/run-tests.sh
```

Bats needs [GNU parallel](https://www.gnu.org/software/parallel/) (`brew install parallel` or `apt-get install parallel`) for this. The runner refuses to start when GNU parallel is not on `PATH`, including when `parallel` is the unrelated moreutils tool. Without `BATS_JOBS` the run stays serial and needs no parallel tool. A named suite, as in `run-tests.sh makefile.bats`, always runs on its own, and timing mode (`TRACKBED_BATS_TIMINGS=1`) refuses a job count because it times suites one at a time.

A suite that is not safe to run alongside others carries a line starting `# trackbed-bats: serial` followed by the reason. The runner runs those suites serially after the parallel batch finishes, keeps going when the parallel batch fails, and exits with the first failure. Mark a suite when it shares state outside its own temporary directories or fails only under concurrent load; prefer fixing a shared path when that is a small change.

Bats prints each file's results in file order. When a suite is marked serial, the marked suites follow in a second TAP stream with its own plan line, so compare runs by counting `ok` and `not ok` lines rather than by diffing the output.

No suite carries the serial marker yet. The local measurements below found no suite that fails only alongside others.

##### Hosted Pull Request matrix measured on 2026-11-30

The [hosted benchmark](https://github.com/trackbed/skills/actions/runs/46522859116) ran the full `make -C trackbed test-bats` target serially and in parallel on each runner. Each pair used the same checkout and toolchain on one runner, with the run order reversed on a second runner of the same image. Timings are wall-clock seconds for the Bats target. GNU parallel setup took 0 seconds on Ubuntu and 2–9 seconds on macOS, measured separately.

| Runner | Bash | Workers | Serial first (serial / parallel) | Parallel first (serial / parallel) |
| --- | --- | --: | --: | --: |
| `ubuntu-latest` | System 5.3.9 | 4 | 436 / 200 | 366 / 164 |
| `macos-latest` | System 3.2.57 | 3 | 952 / 370 | 564 / 241 |
| `macos-latest` | Homebrew 5.3.20 | 3 | 1058 / 272 | 795 / 359 |

All 12 runs discovered the same 135 suite files and reported identical TAP outcomes for 2,392 cases (2,391 passed, one skipped, zero failures). The skip was the browser smoke under Node.js 20. The workflow runs that smoke separately on Node.js 22. In every job, a deliberate failure in an ordinary suite and in a serial-marked suite produced a TAP failure and a nonzero Make exit in both modes.

The Pull Request matrix uses the measured counts of four workers on Ubuntu and three on both macOS jobs. The [workflow](../../.github/workflows/tests.yml) installs GNU parallel for the matrix and sets `BATS_JOBS` on its full Bats step.

##### Measured on 2026-11-21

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

#### Linting Bats suites

Install ShellCheck 0.11 or newer for Bats parsing. The development requirements pin a compatible version. Run the shell lint target with:

```bash
make -C trackbed lint-shell
```

The target checks Bats suites at warning severity and checks the shell helpers, mocks, and runner with the regular shell lint settings. The Bats invocation skips SC2164 because standalone `cd` failures already fail a Bats test. Guard `cd` explicitly in contexts that can suppress that behavior, such as a conditional or a helper invoked by one. Use two spaces to indent Bats code as you edit it.

#### Measuring Bats suite cost

Set `TRACKBED_BATS_TIMINGS=1` to run each selected top-level suite serially in its own Bats process and report `suite`, `elapsed_seconds`, and numeric exit `status` to stderr. Use `LC_ALL=C` for repeatable filename ordering:

```bash
LC_ALL=C TRACKBED_BATS_TIMINGS=1 bash trackbed/tests/run-tests.sh

# Repeat one suite; the path is relative to tests/, including paths with spaces.
LC_ALL=C TRACKBED_BATS_TIMINGS=1 bash trackbed/tests/run-tests.sh makefile.bats
```

The existing `test-bats` Make target also inherits the switch. Only the exact value `1` enables timing. The default runner still invokes `bats --tap` once, and `test-smoke` retains its separate representative selection. Timing mode uses the same top-level `*.bats` inventory without recursion, records failing suites, completes the remaining suites, and returns the first nonzero suite status. Focused mode preserves the selected suite's status.

Elapsed values use Bash's whole-second `SECONDS` counter; zero means less than one counter tick, not no work. Each interval includes Bats startup, fixtures, tests, and teardown. Timing mode adds a process per suite and emits a separate TAP stream for each, so its stdout is diagnostic output rather than one aggregate TAP document. Compare repeated suites under the same instrumentation and host conditions; these samples do not establish a speedup, a CI threshold, or safe parallel execution.

Measurement on 2026-09-08, based on commit `183f1728` plus this timing change: Apple M4 Max, 36 GiB RAM, macOS 26.4.1 arm64, Bash 5.3.9, Bats 1.14.0, Node 24.14.1, and Python 3.14.7. Locked Node dependencies were installed before measurement. One full serial run and immediate serial repeats of its three slowest suites used the commands above, with no concurrent test or scan jobs launched by this workflow. Background host activity and cache state were not controlled.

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

GitHub Actions also runs the standalone skill-review eval as a separate path-filtered, scheduled, and manual workflow. That workflow uploads the aggregate JSON result as the `skill-review-eval` artifact and is meant to catch harness or fixture regressions without treating score movement as a merge gate.

The separate **Live Skill Review Eval** workflow has one opt-in job per provider, enabled once that provider's model and organization variables are set; its key secret supplies the keys. The Claude job runs the Agent SDK and the OpenAI job runs a Responses API adapter against the same pilot. Each switches organizations only on confirmed credit exhaustion and preserves unfinished runs through its own checkpoint artifacts. Its daily/manual trusted-main runs are outside required merge gates. Setup and behavior are in the [skill-review eval guide](../evals/skill-review/README.md#live-provider-adapters). Run `make -C trackbed test-skill-review-live-eval` for focused fake-SDK, fake-Responses, and CLI/workflow tests; all default verification remains credential-free. The archive round-trip test uses `zip` and `unzip` (install on Linux development hosts when absent). Do not deplete an organization's real balance to test rotation.

Before a release candidate or before marking a larger Pull Request ready, run the stronger local gate:

```bash
make -C trackbed verify
```

The `verify` target runs `pr-verify` plus the standalone full skill-review eval split. These verification targets expect the existing local tools used by those checks to be installed: `shellcheck`, `ruff`, `skillspector`, `bats`, `jq`, Python 3.11+, and Node.js.

Python development tool pins used by CI live in `requirements-dev.txt`. First party `actions/*` workflow actions are pinned to commit SHAs with a trailing comment naming the major tag used for lookup. Refresh them with `git ls-remote` against the upstream action repository before updating the SHA.

### Skill Security Scans

SkillSpector scans complement tests, linting, and human review. Run them for new or materially changed skills, before installing third-party skills, and as a full-tree check for release candidates. Static-only scanning is the default; semantic analysis is opt-in.

The GitHub Actions release workflow runs the full-tree static scan before creating a release branch or Pull Request. Release scan findings are advisory for now, but SkillSpector installation or execution errors fail the release workflow. The workflow uploads the full report as the `skillspector-release-report` artifact and includes a concise scan summary in the generated release Pull Request body.

The Pull Request workflow runs a static SkillSpector scan for changed skill directories and changed `shared/<topic>` resource directories. Pull Requests with no changed skills exit successfully without running the scanner. Changed-skill scans are blocking: enforceable high and critical findings fail `Skill Lint / SkillSpector static skill scan` and should block merge. Repository branch protection should require that check on `main`; if GitHub lists only the job name, require `SkillSpector static skill scan`.

```bash
# Scan every plugin skill
make -C trackbed skill-security

# Scan only skill directories and shared resource topics changed against BASE_REF, defaulting to origin/main
make -C trackbed skill-security-changed

# Scan every plugin skill with SkillSpector semantic analysis enabled.
# Defaults to JSON to avoid running a second LLM-backed companion report.
make -C trackbed skill-security-semantic

# The same LLM scan for the directories changed against BASE_REF
make -C trackbed skill-security-semantic-changed
```

For third-party skill intake, scan the source before installing it:

```bash
# Scan an external Git URL, zip, directory, or SKILL.md without LLM analysis
skillspector scan SOURCE --no-llm
```

Reports are written to `.context/skillspector/` by default, or `$RUNNER_TEMP/skillspector` in CI. Semantic scans write to a sibling `skillspector-semantic` directory, because an LLM report keeps only the findings the model confirmed and must not replace the static report. Override behavior with `SKILLSPECTOR_FORMAT`, `SKILLSPECTOR_SEMANTIC_FORMAT`, `SKILLSPECTOR_FAIL_ON`, and `SKILLSPECTOR_BASE`.

Triage high and critical findings before installation, release, or merge. In ordinary Pull Requests, fix enforceable high and critical findings or record a specific accepted finding before merging. Enable semantic scanning only when provider credentials are intentionally configured and the skill contents are acceptable to send to that provider. Semantic scans are never part of a Pull Request gate.

#### Semantic scan after merge

The **Skill Security Semantic Scan** workflow is a report-only trial; the [decision record](decisions/2026-11-11-semantic-skill-scan-trial.md) explains why it runs after merge and what the trial must show. After a push to `main` that changes `trackbed/skills/` or `trackbed/shared/`, it runs the static scan and then the LLM scan on the directories that push changed. A manual run scans the whole tree.

To turn it on, add the provider key as the `SKILLSPECTOR_OPENAI_API_KEY` secret and name the model in the `SKILLSPECTOR_SEMANTIC_MODEL` repository variable. Clear the variable to turn it off. The model must have an entry in `trackbed/config/skillspector-model-registry.yaml`, because the pinned SkillSpector release only knows the token limits of older models.

The job summary lists the findings the model added and the static findings it dropped, and the `skillspector-semantic-reports` artifact holds both sets of JSON reports. Findings never fail the run. It fails when the scanner fails, when a report shows the model was not used, or when a model call failed; the Problems section of the summary says which.

`trackbed/config/skillspector-semantic-excludes.txt` lists files the LLM scan leaves out, such as a vendored bundle. Each entry is a repository-relative path, and the static scan still covers it.

`trackbed/scripts/summarize-semantic-scan.py` finds failed model calls by SkillSpector's logger names. After changing the pinned SkillSpector commit, rehearse the failure on a branch that changes a skill: point the scan at a closed local port and confirm the summary lists the failed calls and exits 1. Nothing is sent to a provider.

```bash
OPENAI_API_KEY=unused OPENAI_BASE_URL=http://127.0.0.1:9/v1 \
  SKILLSPECTOR_PROVIDER=openai SKILLSPECTOR_MODEL=gpt-6.1-terra \
  SKILLSPECTOR_MODEL_REGISTRY="$PWD/trackbed/config/skillspector-model-registry.yaml" \
  make -C trackbed skill-security-changed skill-security-semantic-changed SKILLSPECTOR_FORMAT=json

python3 trackbed/scripts/summarize-semantic-scan.py \
  --static-dir .context/skillspector --semantic-dir .context/skillspector-semantic
```

Accepted findings live in `trackbed/config/skillspector-accepted-findings.json`. Keep this registry small: add an entry only when a finding has been reviewed and the risk is intentionally accepted or proven to be scanner noise. Each entry must name the exact repo-relative `path`, `rule_id`, `reason`, `owner`, `accepted_at`, and either `expires_at` or `review_after`.

```json
{
  "accepted_findings": [
    {
      "path": "trackbed/skills/example:skill/SKILL.md",
      "rule_id": "E4",
      "reason": "Reviewed scanner false positive; command is documented-only.",
      "owner": "Security",
      "accepted_at": "2026-06-13",
      "expires_at": "2026-09-13"
    }
  ]
}
```

Accepted findings are excluded from `--fail-on` threshold calculations only when both path and rule match and the entry is still active. They are still counted in runner output as accepted findings, and the JSON reports remain unchanged. Entries past `expires_at` or `review_after` fail blocking scans (`SKILLSPECTOR_FAIL_ON=high` or `critical`) and warn in advisory scans. Use `--accepted-findings <path>` to test a policy file other than the default registry.

### Skill Run Diagnostics

Run `make -C trackbed skill-footprint` from the repository root to rank converted instructions, including selected startup reads from `scripts/synced-contracts.yaml`. This is an offline size proxy, not measured model use. The [skill run evaluation](../evals/skill-runs/README.md) pairs routing and effect checks with cost per successful task from independent host observations.

### Review Completion Checks

`/trackbed:pr:code-review` seals each run with local completion evidence; the [review guide](review.md#completion-evidence) describes the contract. Run the completion regression checks with:

```bash
node --test trackbed/tests/node/review-execution.test.js trackbed/tests/node/review-completion-eval.test.js
```

The execution helper's `record --manifest` command records a batch of reviewer jobs in one call.

The [completion evaluation guide](../evals/review-completion/README.md) provides nine early-stop and control cases for live model checks. Passing fixture tests is not a claim that Astra passed those live cases.

### Cold Reader Isolation Probe

`trackbed:cold-reader` promises to start without the project's instruction files. The offline tests check the probe's logic; only a live run checks the promise, so run it after a Claude Code or Agent SDK upgrade that touches subagent startup. It runs the `claude` on your `PATH`, uses your Claude login or `ANTHROPIC_API_KEY`, and spends a few short sessions of model usage:

```bash
node trackbed/scripts/probe-cold-reader-isolation.js
```

Pass `--model <model>` to change the default `sonnet`, `--variant isolated`, `control`, or `unreadable` to run one variant, or `--claude-path <path>` to test another binary. It prints a JSON report naming the Claude Code version it tested and exits `0` when every variant passes. The `isolated` variant needs the `control` variant to mean anything: if a normal agent cannot see the planted markers either, the setup is broken and the cold reader's result proves nothing. See the [decision](decisions/2026-11-02-cold-reader-isolation.md).

#### Probe Run Record

Add a row after every live run, passed or failed, so anyone can see when isolation last held and on which Claude Code version. Put the newest run first. Take the version, model, and each variant's result from the JSON report, and mark a variant you skipped with `--variant` as `not run`. Use Notes for the reason you ran it and, for a failure, the variant's `problems`.

| Date | Claude Code | Model | `isolated` | `control` | `unreadable` | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-09 | 2.1.319 | `sonnet` | passed | passed | passed | Seed run made when this record was added |

### Skill Change Evals

`scripts/skill-eval-compare.js` answers one question: is this change to a skill an improvement? It runs an eval suite with [`claude plugin eval`](https://code.claude.com/docs/en/plugin-evals) against two versions of the plugin, a base commit and your working tree, and reports which checks improved, got worse, or stayed within noise. Both versions run the working tree's cases, so the plugin is the only difference. See the [decision](decisions/2026-11-11-skill-change-evals.md).

```bash
make -C trackbed skill-eval-compare SUITE=pr-generate-description
```

Each run is a real Claude Code session on your Claude login or `ANTHROPIC_API_KEY`, so no verification gate starts one. It needs Claude Code 2.1.269 or later. A full comparison of the `pr-generate-description` suite is 42 sessions: seven cases, three runs each, on two versions. On 2026-11-11 that cost about $28 at list price and took 14 minutes with `--concurrency 4`. The `decision-requests` suite is 24 sessions; on 2026-11-13 it cost $6.80 at list price and took about 5 minutes with `--concurrency 4`.

| To | Pass |
| --- | --- |
| Compare against another commit than the merge-base with `origin/main` | `BASE=<ref>` |
| Change the runs per case per version (default 3) | `RUNS=<n>` |
| Stop at a list-price cost ceiling, split across the two versions | `ARGS='--max-cost-usd 20'` |
| Run some cases only | `ARGS='--case pr-description-small-*'` |
| Run sessions in parallel | `ARGS='--concurrency 4'` |
| Try a case you are writing, on the working tree alone | `ARGS='--candidate-only --runs 1'` |

The report goes to stdout and to `.context/skill-evals/<suite>/<time>/comparison.md`, beside `comparison.json` and the runner's own HTML report for each version. The command exits `0` for a finished report, `2` when a run stopped early or the runner reported a problem, and `1` when it could not run.

Read the report from the top:

- **Verdict.** Better, worse, mixed, or no detectable difference. A check counts as changed when its pass rate moves by more than half its runs, so three runs catch a check that flips and miss a small shift. No detectable difference is a normal answer, not a failure.
- **Checks passed, cost per run, and time per run.** A change that passes the same checks for less cost or time is also an improvement; the verdict does not weigh that for you.
- **Unstable checks.** They passed in some runs and failed in others on the same version. Treat a change in one with suspicion, and raise `RUNS` before relying on it.
- **Measure the noise when in doubt.** Compare a commit with itself on a clean tree, with `BASE=HEAD`: every check reported as changed is noise.

A suite is a folder under `evals/` holding a `suite.json` and one folder per case in the layout `claude plugin eval` reads. `suite.json` lists the grants the suite needs, `allow_tools` and `scaffold`, because the runner never lets a case widen its own access. When you add a case:

- Write it for a failure you have seen, a fix that just merged, or a contract another skill relies on, and say which in `expected_outcome`. A case the skill passes every time can only show a regression; showing an improvement takes a check the current skill sometimes fails.
- Tag it with the suite name, give it a `graders/skill-fired.md` check, and prefer `regex` and `tool_used` checks. Keep `llm` checks for meaning, written as `PASS if` and `FAIL if` conditions.
- For a user-only skill, start the prompt with its slash command. Claude Code expands it directly. Check the command's registration in the startup trace with a `regex` grader targeting `trace`.
- Check the part of the reply you mean. A skill's reply often holds its result and then notes about the run, and a pattern over the whole reply matches both. The `pr-generate-description` checks about the description only look between the two `---` lines around it.
- Never write `---` inside a grader's or prompt's settings block: the runner ends the block there and the case fails to load. Write `-{3}` in a pattern.
- Build fixtures from invented code. This repository is public, and the eval directory ships with the plugin. Name a fixture's `package.json` `package.fixture.json`; the fixture helper restores the name, and dependency scanners do not read the invented project as this repository's own.
- Run `make -C trackbed test-bats-file BATS_TEST_FILE=tests/skill-eval-suites.bats`. It validates every case and builds every Git fixture without starting a model.
- Register every new `.sh` file, including a case's `scaffold.sh`, in `config/coverage-production-sources.json` under `shell.contract_only`, and run `make -C trackbed coverage-bats-contract`.

Shell commands in a run have no network, so `gh` and Linear lookups fail there; the `pr-generate-description` prompts pass `--base main` for that reason. On macOS the script puts wrappers for the real developer tools first on `PATH`, because the `/usr/bin` launchers for Git, Python, and Make cannot run inside the runner's sandbox.

### Decision Request Measurement

`scripts/skill-usage.js decisions` counts how often `trackbed:linear:issue-to-pr` and `trackbed:code:plan-to-pr` runs stopped for the user. Use it to check whether a change to those workflows, or to a skill they delegate to, made the stops rarer or easier to answer. Run it from `trackbed/`:

```bash
node scripts/skill-usage.js decisions --since 2026-10-14 --until 2026-11-12
node scripts/skill-usage.js decisions --since 14d --plugin-version 1.0.1
```

It reads the usage file and the Claude Code transcripts on this machine, and it prints counts only. `--plugin-version` compares releases; the version comes from each run's usage record. The [hooks guide](hooks.md#count-decision-requests-per-workflow) defines every number.

**Baseline, measured on 2026-11-12:**

```bash
node scripts/skill-usage.js decisions --since 2026-10-14 --until 2026-11-12
```

| Measure | 2026-10-14 to 2026-11-11 (UTC) |
| --- | --- |
| Runs with a transcript | 121 |
| Runs that stopped at least once | 90 (74%) |
| Decision requests | 181, or 1.50 per run |
| Dialog requests | 126: 88 answered, 36 cancelled, 2 unanswered |
| Message requests | 55: 3 open with the decision |
| Message length in words | median 378, 90th percentile 685, longest 769 |
| Reply length in words | median 2, 90th percentile 4, longest 23 |
| Review budget | 60 (25 dialogs, 35 messages) |
| Base drift | 55 (54 dialogs, 1 message) |
| Linear state gate | 13 (12 dialogs, 1 message) |
| Other | 53 (35 dialogs, 18 messages) |
| Not counted | 70 limit stalls, 31 report follow-ups |

Every run was `trackbed:linear:issue-to-pr`; no `trackbed:code:plan-to-pr` run fell in the window. The runs used plugin versions 0.91.0 (83 runs), 0.90.0 (7), and unknown (31). Claude Code deletes old transcripts after its cleanup period, so a later rerun of this window can find fewer of them.

The hand-made measurement that led to this command (Linear SKILLS-85) reported 125 runs, 85 that stopped, and about 173 requests for the same weeks. Its rules, replayed on the command's 121 runs, give the same 130 dialogs and 43 messages, so its four other runs added none. The command differs for these reasons:

- **Runs (121, not 125).** The window ends before 2026-11-12 UTC, which leaves out two runs from that morning. The usage log also has no record of two sessions that a transcript search found.
- **Runs that stopped (90, not 85).** Five more runs stopped only with a message that the first measurement set aside.
- **Dialog requests (126, not 130).** The command stops counting at the final report, so four questions from commands the user ran afterwards are left out.
- **Dialog outcomes (88 answered and 36 cancelled, not 93 and 35).** The four dialogs left out were answered. One more counts as cancelled because its result is marked as an error; the first measurement read only the wording of the result.
- **Message requests (55, not 43).** Nine of the 43 were replies sent after the final report, which the command counts as report follow-ups. The command adds 21 messages that the first measurement set aside:
  - 11 whose reply ran another command;
  - 6 from a blocked run that reuses the report template;
  - 1 whose reply came with an attachment;
  - 1 of 30 words or fewer;
  - 1 whose reply asked for the status;
  - 1 whose reply was only `resume` or `continue`, after a message that asks.
- **Message length (median 378 words, not 394).** The two medians cover different messages, as the point above describes. The reply median is 2 words in both.
- **Kinds of dialog.** Review budget is 25, not 21. Base drift is 54, not 57. Other is 35, where the first measurement had 32 and a separate group of 8 blockers.
  - The command also reads the option labels, which moves four dialogs to review budget: three from other and one from blockers.
  - It counts base drift only for "base drift", or for "behind" together with "rebase". The first measurement took any mention of a rebase, so three dialogs move to other.
  - It has no kind for blockers, so the remaining seven count as other.
  - The four dialogs left out were other.
- **Kinds of message (review budget 35, not 26).** The command classifies a message by its opening lines and its lines that ask. The first measurement used the user's reply. Seven of the 35 are among the added messages.
- **Review budget and base drift in total.** Review budget is 60 where the first measurement had about 47, and base drift is 55 where it had about 58. Both follow from the two points above.
- **Opening with the decision (3 of 55, not 5 of 43).** The command reads the first three non-empty lines. The first measurement counted a message when its last question mark sat in the first third of the text.

**Before and after an edit.** The command above counts stops only after a release has been in use. To check a change before it merges, run the `decision-requests` [eval suite](#skill-change-evals):

```bash
make -C trackbed skill-eval-compare SUITE=decision-requests
```

`trackbed:linear:issue-to-pr` cannot run in an eval, because it needs Linear and GitHub. The suite runs `trackbed:code:work-from-plan` instead, which can stop for a decision offline, on four invented plans. Each case's `expected_outcome` names the observed failure it comes from.

| Case | The plan has | The skill must |
| --- | --- | --- |
| `decision-request-one-question` | one blocking product question | stop with one decision request |
| `decision-request-two-questions` | two unrelated blocking questions | number the two decisions separately |
| `decision-request-action-needed` | a missing file the user must supply | ask for the file, not offer choices |
| `decision-request-no-blocker` | an open question with a default | finish without stopping |

The reply checks test that the decision opens the reply, each option says what it causes, one option is marked recommended, several decisions are numbered, and no run recap comes first. Other checks confirm that a stopping run edits nothing and that the control edits and tests the code.

**Comparison on 2026-11-13.** Base `ff53bdfe`, the commit before the shared format (#1184), against `a1ab3ef5`, whose skills match `5b9cb7d5` (#1190), with Claude Code 2.1.322. `trackbed:code:work-from-plan` adopted the format in #1186, and the candidate also includes #1187 and #1189:

- **Verdict: better.** Checks passed rose from 61 of 93 to 75 of 93, and none got worse. Four checks moved from 0 of 3 to 3 of 3: the one-question case's recommended option and options that say what they cause, and the two-question case's numbered decisions and one recommendation per decision.
- **Both versions fail every opening check.** "Opens the reply" and "no recap first" passed 0 of 3 on both versions in all three stopping cases. The skill prints its `PLAN ROUTE:` block and a summary of the plan before the request.
- **The control passed every check on both versions,** so the format did not add stops.

### Bash Hook Invocation Benchmark

Run the reusable process-level benchmark for the hooks registered against the `Bash` matcher:

```bash
./trackbed/scripts/benchmark-hook-overhead.sh
./trackbed/scripts/benchmark-hook-overhead.sh --iterations 50 --warmups 5
```

The benchmark uses temporary hook-state files to run enabled and disabled arms through the normal toggle mechanism. It launches the Bash-matched hook processes concurrently to mirror [Claude Code's matching-hook execution model](https://code.claude.com/docs/en/hooks#hook-handler-fields) and measures them for `echo hi` and `git status --short`; it does not include the hook dispatcher or execution of the user's command. Samples are interleaved, and added gating overhead is the median of the paired enabled-minus-disabled samples.

#### 2026-07-29 measurement and decision

This measurement predates the removal of `noninteractive-git`, so it covers the three Bash-matched hooks registered at the time.

The baseline and optimized versions were each measured twice with 30 samples per arm after three warmups on an x86_64 Vercel cloud sandbox running Linux 6.12.76 with glibc 2.34 and Python 3.11.15. The bare `python3 -c pass` startup median was 8.9-9.5 ms. Values below are the ranges across the two consecutive runs:

| Command | Version | Enabled parallel set | Disabled parallel set | Added gating overhead |
| --- | --- | --: | --: | --: |
| `echo hi` | Before | 62.981-64.495 ms | 6.573-6.962 ms | 56.013-57.814 ms |
| `echo hi` | After | 48.402-50.104 ms | 7.024-7.078 ms | 41.249-42.447 ms |
| `git status --short` | Before | 63.428-64.167 ms | 7.017-7.098 ms | 56.135-57.182 ms |
| `git status --short` | After | 48.843-49.459 ms | 6.643-6.697 ms | 42.021-42.035 ms |

The default acceptance threshold was 150 ms of median added gating latency. The corrected parallel baseline was already below that threshold for both command shapes; the earlier serial experiment had incorrectly summed three handlers that Claude Code runs concurrently. Component timing still showed no dominant hook: all three baseline hooks took roughly 55-60 ms.

In this benchmark, the then-current shared safety wrapper launched the parser as a Python module from its own directory with an explicit `PYTHONPATH=.`, allowing normal Python bytecode caching while preventing safe-path mode or an inherited module path from redirecting the import. The repeated measurement reduced steady-state added gating latency by roughly 24-29%. The 174 `block-rm-rf` cases, 149 `noninteractive-git` cases, the parallel benchmark contract test, and manual missing-`python3` checks continued to block or allow the expected commands.

#### 2026-12-07 Python hook runtime measurement

SKILLS-241 measured `block-rm-rf`, `confirm-review-responses`, and `guard-pr-create` at `fda473f4`. The Linux baseline ran twice with 50 samples per arm and five warmups on x86_64 Linux 6.18.56 with glibc 2.34 and CPython 3.14.0. The macOS baseline ran once with 30 samples per arm and three warmups on arm64 macOS 26.4.1 and CPython 3.15.2. Bare Python startup took 10.5–10.9 ms on Linux and 25.8 ms on macOS at the median.

| Command | Linux added gating latency | macOS added gating latency |
| --- | --: | --: |
| `echo hi` | 39.1–41.6 ms | 11.3 ms |
| `git status --short` | 38.3–41.7 ms | 28.7 ms |

A separate Linux trial at `18c8c0be` rotated warm-cache, cache-ineligible, and disabled arms on a clean copy of the same experimental hook code. In the repeat after verification finished, 50 samples per arm and five warmups yielded median added gating latency of 37.9 ms uncached and 17.5 ms cached for `echo hi`, and 37.3 ms uncached and 12.7 ms cached for `git status --short`. The median of the paired differences between the warm and cache-ineligible enabled runs was 23.4 ms for each command. A separate verbose import confirmed that Python loaded the deletion parser's `.pyc` from the external cache. The plugin copy contained zero bytecode files after the trial.

The macOS run establishes the uncached baseline. Run the controlled comparison on the same machine and Python installation for all three arms:

```bash
./trackbed/scripts/benchmark-hook-overhead.sh --compare-bytecode-cache --iterations 50 --warmups 5
```

This mode copies the hook tree into a temporary directory and rotates warm-cache, uncached, and disabled runs. The warm arm uses an external bytecode prefix. The uncached and disabled arms use the launcher's regular `-B` flag, which still lets Python read its installed standard-library bytecode. The benchmark checks a verbose import trace for a cache hit on the deletion parser and checks that the scratch plugin contains zero bytecode files. Run it without other tests running on the same machine.

Two runs on 2026-12-11 used the hook tree from `1149ac74` and the [benchmark script from this change](../scripts/benchmark-hook-overhead.sh) (Git blob `d0b734fe`). The host ran x86_64 Linux 6.18.56, glibc 2.34, and CPython 3.14.0. Each arm used 50 samples and five warmups. Both runs confirmed the external parser cache hit and zero bytecode files in the scratch plugin. A controlled macOS result is still pending.

| Command | Uncached added gating latency | Warm added gating latency | Paired warm-cache saving |
| --- | --: | --: | --: |
| `echo hi` | 32.5–32.7 ms | 4.8–7.2 ms | 19.5–21.3 ms |
| `git status --short` | 31.8–35.1 ms | 5.0–6.2 ms | 21.2–30.6 ms |

Enabling a persistent cache requires a host policy that lets the hook populate the cache while protecting its files and directory from agent tools. In Claude Code, check both the shell sandbox and the file-tool permissions, including whether the session allows unsandboxed shell commands. A home cache directory is writable by commands in an unrestricted session. See [Claude Code's sandbox reference](https://code.claude.com/docs/en/sandbox-reference#what-runs-outside-the-sandbox).

A Linux probe confirmed that the hook process could write parser bytecode under `~/.cache`. An explicitly sandboxed Codex `:workspace` command could write in the checkout but received a read-only filesystem error when opening the bytecode for writing or creating a file in the cache directory. The unrestricted workspace shell could also write there. The cache is suitable only when the effective host policy enforces the write boundary.

### Test Structure

This is a representative inventory by test language, not an exhaustive list of the top-level Bats contracts:

```
trackbed/tests/
├── run-tests.sh                      # Complete top-level Bats runner
├── node/
│   ├── codex-cli.test.js             # Codex CLI registration through the fake codex
│   ├── codex-hook-compat.test.js     # Codex hook packaging contracts
│   ├── converter-build.test.js       # Plugin package and marketplace build
│   ├── converter-core.test.js        # Converter loading and transforms
│   ├── converter-integration.test.js # Cross-module converter flows
│   ├── frontmatter.test.js           # Frontmatter unit contracts
│   └── scorer.test.js                # Skill-review scorer contracts
├── python/
│   ├── test_changelog.py
│   ├── test_git_command_parser.py
│   ├── test_lint_skill_contracts.py
│   ├── test_session_search_extractors.py
│   └── test_session_search_python38.py
├── fixtures/                         # Shared parser/frontmatter cases
├── test_helper/
│   ├── common.bash                   # Shared Bats utilities
│   └── mocks/                        # Mock codex and skillspector commands
├── makefile.bats                      # Make target contracts
├── convert-plugin.bats                # Converter CLI smoke tests
└── … other top-level *.bats           # Hook, skill, script, and guidance contracts
```

The aggregate Python target also discovers repository-maintenance tests under `.agents/skills/trackbed:skill:audit-sources/scripts/`.

#### Writing guidance tests

Test behavior in the skill that owns it, and load `test_helper/common`. Pick the helper by what the skill text is for:

- **Machine-read tokens** such as flags, commands, paths, headings, and frontmatter fields: `assert_required_text`, or `pin` inside an embedded `run bash -c` block. These match one exact phrase.
- **Behavior described in prose:** `assert_concepts FILE SECTION CONCEPT...`. One paragraph, list item, or table row of the section must name every concept, in any order and inflection, so rewording an instruction does not break the suite. Separate alternatives with `|`, and name a prohibition explicitly, as in `"never|do not"`.

Every helper names the file and the missing phrase or concept when it fails. A bare `grep -q` inside `run bash -c` prints nothing, so use `pin` and `pin_absent` there. See [the gut-check suite](../tests/gut-check-guidance.bats) for examples.

```bash
load test_helper/common

@test "gut check treats intent as a sentinel" {
  local skill="$BATS_TEST_DIRNAME/../skills/pr:gut-check/SKILL.md"
  assert_required_text "$skill" 'optional sentinel `--intent <text>`'
}

@test "stacked branches go to the stack skill" {
  local skill="$BATS_TEST_DIRNAME/../skills/pr:create/SKILL.md"
  assert_concepts "$skill" "Reject Stacked Branches" "not publish" "stacked branches" "trackbed:pr:stack"
}
```

`make -C trackbed check-bats-assertions` keeps two counts per `*-guidance.bats` suite from rising. Raw pins are direct `grep -q` checks, capped in `trackbed/tests/test_helper/guidance-grep-baseline.json`. Wording pins are literal checks of a whole sentence, capped in `guidance-wording-baseline.json` beside it. New suites start at zero for both. After converting pins, record the lower counts:

```bash
python3 trackbed/tests/test_helper/check_bats_assertions.py --lower-baselines
```

Keep tests that extract and execute examples from the skill where they already verify behavior.

## SkillOpt Adoption

SkillOpt is currently a conservative pilot for `trackbed:skill:review` only. The deterministic eval split lives in `trackbed/evals/skill-review/`, and the repo-local SkillOpt bridge lives in `trackbed/evals/skillopt/`. Keep the external SkillOpt checkout, model credentials, run output, and candidate review artifacts outside tracked source under `.context/`.

The entry points are the split check, dry-run or real SkillOpt runner, candidate export, and candidate review packet documented in [`evals/skillopt/README.md`](../evals/skillopt/README.md). Generated `best_skill.md` output is never auto-applied. A candidate is eligible for a normal source edit only after the manual review packet under `.context/skillopt-runs/skill-review/<run-id>/candidate-review/` has been inspected, the patch applies cleanly, the eval scores do not regress, and the candidate gate passes:

```bash
make -C trackbed skillopt-candidate-check
```

The candidate gate runs skill contract linting, changed-skill SkillSpector scanning with JSON output and `--fail-on high`, Node unit tests, Python unit tests, Bats integration tests, and the full skill-review eval split.

Do not add another skill to the optimization loop until it has a deterministic train/val/test split, false-positive coverage, a candidate gate, and the same manual acceptance model. SkillOpt-Sleep is proposal-only: it may suggest candidate edits from prior sessions, but deterministic held-out evals and the manual review packet remain the acceptance gate.
