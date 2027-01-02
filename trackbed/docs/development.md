# Development Guide

Full command catalog and contributor reference for testing, verification, skill security scanning, skill-change evals, and the SkillOpt eval pilot. For the contribution workflow see [CONTRIBUTING.md](../../CONTRIBUTING.md); for component conventions see the repo-root [AGENTS.md](../../AGENTS.md). `make -C trackbed help` lists the targets in a terminal.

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

Start with the suites that `make -C trackbed suites-for FILE=<path>` lists, run through the [single-file targets](code-map.md#test-entry-points). Use smoke for representative feedback and the complete gates below for Pull Request and release validation; focused and smoke checks do not replace those gates. The [dated Bats measurements](#measuring-bats-suite-cost) record host conditions and suite costs separately from the older aggregate timings.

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

The coverage floors are 92% lines, 85% branches, and 92% functions for Node, plus an 80% production-line aggregate for Python. They sit a few points below the results CI measured on 2026-12-21 (96.47%/90.22%/96.57% for Node, and 89.86% for Python) and should only move up. The `coverage` step of a recent `Run hook tests` job prints the current numbers.

`coverage-node` keeps the human-readable test report separate from the machine-readable LCOV report. The gate matches each LCOV source to the JavaScript production inventory, sums hit and total counters for measured sources, and applies the baselines to those weighted production totals. Test files and registered `contract_only` sources do not contribute to the denominator. Missing measured sources, unregistered production sources, malformed records, duplicate source records, and impossible hit/total pairs fail the gate. A valid zero branch or function denominator is treated as 100% because the measured sources contain no obligations for that metric.

The copied-Makefile regression fixture was exercised with Node 20.20.2 and the development runtime, Node 24.14.1. On both runtimes, deliberately undercovered production failed the gate despite a test file containing 120 fully executed assertions; the counter fixtures also cover unequal file sizes so a simple average of per-file percentages cannot satisfy the contract.

`coverage-python` also enforces a 20% per-file floor (`PYTHON_FILE_COVERAGE_MIN`) on every measured source and prints the ten lowest-covered files with the floor each one must clear. Sources that predate the floor are seeded in `python.measured_floors` with the lower value they currently hold; a seeded file that climbs 15 points past the default floor (`PYTHON_FILE_COVERAGE_STALE_MARGIN`) fails the gate until its entry is deleted, so the ratchet only moves upward. Keep floors conservative: `trace` attributes lines slightly differently across supported Python versions, so a floor set at a file's exact measurement will flap.

Bats exercises shell integration behavior, so `coverage` reports its complete top-level `tests/*.bats` file/test inventory as a contract proxy rather than claiming line coverage.

The `coverage` target finds production sources with [`discover_sources`](../scripts/coverage-gate.py), which matches paths and extensions, regardless of executable permissions:

- JavaScript, Python and shell (`.js` and `.mjs`, `.py`, `.sh`) under `trackbed/evals/`, `trackbed/hooks/`, `trackbed/scripts/` and the `scripts/` directories of both shipped and repository-maintenance skills (`trackbed/skills/` and `.agents/skills/`).
- JavaScript and shell in shipped skills' `assets/` directories, plus JavaScript in `trackbed/shared/` asset directories.

Discovery skips symlinks, Python `test_*.py` files and `__init__.py`.

Every discovered JavaScript or Python source is measured unless [the coverage inventory](../config/coverage-production-sources.json) says otherwise, so a source that the unit tests load needs no entry. A measured source that is missing from the native coverage report fails `coverage-node` or `coverage-python`. Add a unit test for it. If the report cannot include it consistently across supported runtimes, list its path in `contract_only` instead. A contract-only source may still appear incidentally in a native report, but the coverage gate does not require it there or include its Python result in the measured aggregate. Vendored JavaScript assets that are intentionally outside coverage may instead be registered in `javascript.excluded` with a non-empty rationale. Update the inventory when a listed source is moved or removed, or changes coverage mode.

Every shell source, including skill assets, and every `contract_only` source needs a top-level `trackbed/tests/*.bats` suite that runs it; the Bats runner does not recurse into nested test directories. `coverage-bats-contract` finds these suites with [`script_suites.py`](../scripts/lint_skill_contracts/script_suites.py), so a new script needs a test but no inventory entry. A suite counts when it runs or sources the script, or a copy of it, or when it runs another script that does. A suite that only quotes the path, or reads, copies, or syntax-checks the file, does not count. The scan follows variables that start from `$BATS_TEST_DIRNAME`, and paths relative to the plugin or the repository.

When a suite covers a script in a way the scan cannot see, such as a path built at run time or a browser asset checked as text, record the suite in `path_suites`. The check fails for an entry that names a missing file or suite, or that the scan makes redundant.

The optional `python.measured_floors` map records accepted debt against the per-file floor by mapping a measured Python source to the lower percentage it currently holds. Keys must name measured sources, and values must be non-negative numbers below the stale-floor threshold (`PYTHON_FILE_COVERAGE_MIN + PYTHON_FILE_COVERAGE_STALE_MARGIN`); invalid entries fail every coverage target that consumes the map.

`test-changed` runs the Node, Python, and Bats suites mapped to every file changed against `FORMAT_BASE` (`origin/main` locally), including staged, unstaged, and untracked files, so the fast loop follows the change. Each changed file selects suites by these rules:

- A top-level `tests/*.bats` suite, a `tests/node/*.test.js` or `tests/python/test_*.py` file, or a maintenance-skill `test_*.py` selects itself.
- A file anywhere in a skill directory selects the suites that read that skill, as the [skill contract lookup](code-map.md#skill-contract-lookup) derives them, and the Python and Node suites that run code from its `scripts/` or `assets/` folder.
- Any file outside the code selects every suite that spells out its path, from the repository or from the plugin directory. Shell paths, Python `/` joins, and `path.join` arguments all count; a file at the repository root counts as `../README.md`. This covers `trackbed/shared/`, `trackbed/agents/`, configuration, and workflows. A source outside `trackbed/shared/` gets the same lookup only when no other rule maps it, because guidance suites name a script to check how a skill calls it.
- A file listed in `path_suites` in the coverage inventory selects the suites given there. Use it for files that suites depend on without naming them, such as the test helpers and paths a suite builds at run time. A key can be a pattern for a whole folder, such as `trackbed/evals/*/scaffold.sh`.
- A source selects the Bats suites that run it, as the coverage check finds them. For a shell or `contract_only` source, that includes the suites that reach it through another script.
- A source selects the Python and Node suites that load it, directly or through a test helper module. A test helper selects the suites that load it.
- A file in `trackbed/scripts/lib/` also selects the suites of every script that loads it, directly or through other scripts. [`source_loads.py`](../scripts/lint_skill_contracts/source_loads.py) reads the loads from Python imports, Node `require` and `import` paths, and the library files that scripts name, so a new user of a library needs no entry. The scan includes maintenance skills, and a deleted or renamed file keeps its users. When the user is a skill script, only the unit suites that name that script count, or all of the skill's when none does. Only the shared library is followed this way. A widely used file selects many suites: `json_values.py` had 44 on 2026-12-22, ten of them Bats, while most library files had ten or fewer.
- A Python or JavaScript source also selects the suites whose `measured_suites` patterns match its repository-relative path in [the coverage inventory](../config/coverage-production-sources.json), unless `contract_only` or `excluded` lists it or it is an `__init__.py` file. These case-sensitive patterns use Python's `fnmatchcase`, so `*` includes subdirectories. Add a mapping only when the other rules miss a suite, such as a Bats suite that runs a module through a hook or a command. Each suite runs once even if multiple rules match.
- A JavaScript or Python source in the plugin or a maintenance skill also selects the unit test that shares its name: `tests/node/<name>.test.js` for JavaScript, `tests/python/test_<name>.py` for Python with hyphens read as underscores, and for a maintenance-skill script, `test_<name>.py` beside it.

The target prints each selected suite with the files that selected it, then lists changed files with no mapped suite so you can check whether the area needs [another check](code-map.md#where-to-start) or the lookup misses a suite. With no changes, or none that map, it reports that no tests ran and exits 0. CI and `pr-verify` still run the full suite.

To find the tests of one file before you change it, ask for its suites. Test files are often named after a feature instead of the source, so a search by file name misses about half of them:

```bash
make -C trackbed suites-for FILE=scripts/lib/pr_checks.py
```

`trackbed/scripts/changed-tests.py` also lists paths for `make format` and `make format-check`. Each formatter receives existing paths that match its Git pathspecs. These come from Git's added, copied, modified, and renamed entries and from non-ignored untracked files. Test selection also considers deleted paths and rename sources when looking for existing suites.

For Node changes, `test-node-watch` uses the [built-in test runner's dependency watching](https://nodejs.org/docs/latest-v20.x/api/test.html#watch-mode). For a focused change-to-test loop, use `test-node-file` with a suite that `suites-for` lists; the equivalent npm command is `npm run test:node:file -- trackbed/tests/node/<file>.test.js` from the repository root.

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

The `Run hook tests` aggregate requires successful hook-matrix, browser-smoke, static-check, Python 3.8 compatibility, and documentation site jobs. It checks every job in its `needs` list with one generic check, so a job added to that list is required without another edit. Failure, cancellation, or skipping any of them fails the aggregate. Other workflows, such as the isolated installer checks, retain their separate CI jobs.

The Linux jobs use `coverage` as their full Node and Python unit test run. It checks Node LCOV, combines Python traces from both discovery roots, and validates the Bats contract inventory. The macOS system Bash job runs `test-node` and `test-python` without tracing, which made it the slowest job of the workflow. These jobs also run the measured smoke subset, and every hook-matrix job runs the Bats suite. A push to `main` repeats the workflow with one Ubuntu matrix entry, because two Pull Requests that pass on their own can still break `main` together.

### Pre-PR Verification

Format changed files first, as the [contributor guide](../../CONTRIBUTING.md#verification) describes.

Run the closest focused target first when iterating on a change. `make -C trackbed test-smoke` provides representative cross-language feedback; `make -C trackbed test` is the complete default suite. It runs the Node unit tests, Python unit tests, and Bats integration tests. For ordinary Pull Request verification, run:

```bash
make -C trackbed pr-verify BATS_JOBS=8
```

The `pr-verify` target runs the read-only dependency check, shell/Python/JS linting, format checks, skill-contract linting, changed-skill SkillSpector scanning with `--fail-on high`, the Bats suite, and `coverage`. The coverage-backed Node and Python runs supply both the unit test results and coverage gates. CI additionally runs environment-specific compatibility and isolated installer jobs. The Bats suite covers the skill-review eval, and `make verify` adds the standalone eval pass.

To verify prerequisites without running any gate, use `make -C trackbed check-deps` (or `npm run check:deps`). It is read-only: it reports missing tools and installs nothing.

Register each fixed output in the [workflow artifact catalog](../shared/workflow-artifacts/references/workflow-artifacts.json) with its `id`, `path`, and `producer`. Add a `cleanup` object when cleanup should offer the artifact for removal. For next-step guidance, reference the catalog ID from `artifact_ids` in the [stage table](../skills/workflow:suggest-next/references/artifact-stages.json). A stage can group paths that share a producer.

Set `protect_basename` to `true` to protect the final path component in any directory. For example, `siw/SPEC_STRENGTHENING_PLAN.html` produces `SPEC_STRENGTHENING_PLAN.html`. Cleanup also checks `.context/` for eligible project-root entries with this flag. Next-step inventory checks `.context/` for project-root stage paths that match a protected basename pattern.

The generator preserves catalog order within the report and HTML sections. Run `python3 trackbed/scripts/generate-protected-artifacts.py --write` from the repository root after changing protection. `make -C trackbed skill-contracts` checks that the bundled list matches the catalog.

Use these runtimes to choose the smallest useful gate and to set a command timeout. They come from different runs and machines, so treat them as orders of magnitude:

| Target | Runtime | Notes |
| --- | --- | --- |
| `check-deps` | under 1s | Read-only tool check |
| `test-smoke` | about 10s | Representative cross-language loop |
| `coverage` | 2–3 min | 158s on the Ubuntu runner on 2026-12-21, before Python files ran in parallel |
| `test-bats` | 13 min, or 4 min with `BATS_JOBS=8` | [Measured on 2026-11-21](measurements/bats-suite-runtime.md) on a shared laptop |
| `pr-verify` | up to 28 min | Dominated by `test-bats`, so set `BATS_JOBS=8`. Run it in the background: it outlasts most default command timeouts |

Run `make -C trackbed coverage` on its own when only the unit suites, inventory, or floors are in question.

#### Running Python tests in parallel

`test-python` and `coverage-python` run four test files at a time, each in its own process, through [`run_python_tests.py`](../tests/run_python_tests.py). Set `PYTHON_JOBS=N` to change that. A passing file prints one line with its time, and a failing file prints its whole output. Because every file gets a fresh process, a test cannot depend on what another file imported.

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

No suite carries the serial marker yet, because no measured run found a suite that fails only alongside others.

On an Apple M5 Pro, `BATS_JOBS=8` cut the Bats run from about 13.5 minutes to about 3.5, and 16 jobs was slower than 8. The Pull Request matrix uses four workers on Ubuntu and three on macOS; the [workflow](../../.github/workflows/tests.yml) installs GNU parallel and sets `BATS_JOBS`. See the [Bats suite runtime](measurements/bats-suite-runtime.md) record for the hosts, loads, and per-suite times.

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

Earlier runs, with their hosts and results, are in [Bats suite runtime](measurements/bats-suite-runtime.md).

GitHub Actions also runs the standalone skill-review eval as a separate path-filtered, scheduled, and manual workflow. That workflow uploads the aggregate JSON result as the `skill-review-eval` artifact and is meant to catch harness or fixture regressions without treating score movement as a merge gate.

The `docs-links.yml` workflow checks external links in the README and the guides once a week and on demand. It fails only for a page or host that no longer exists, and it never runs on a Pull Request, because an outage on another site must not block a merge.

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

The runner deletes a skill's earlier report before scanning it again. A scan that writes no report, or a report whose `issues` is not a list of findings, fails the run in blocking and advisory mode alike.

Triage high and critical findings before installation, release, or merge. In ordinary Pull Requests, fix enforceable high and critical findings or record a specific accepted finding before merging. Enable semantic scanning only when provider credentials are intentionally configured and the skill contents are acceptable to send to that provider. Semantic scans are never part of a Pull Request gate.

#### Semantic scan after merge

The **Skill Security Semantic Scan** workflow is a report-only trial; the [decision record](decisions/2026-11-11-semantic-skill-scan-trial.md) explains why it runs after merge and what the trial must show. After a push to `main` that changes `trackbed/skills/` or `trackbed/shared/`, it runs the static scan and then the LLM scan on the directories that push changed. A manual run scans the whole tree.

To turn it on, add the provider key as the `SKILLSPECTOR_OPENAI_API_KEY` secret and name the model in the `SKILLSPECTOR_SEMANTIC_MODEL` repository variable. Clear the variable to turn it off. The model must have an entry in `trackbed/config/skillspector-model-registry.yaml`, because the pinned SkillSpector release only knows the token limits of older models.

The job summary lists the findings the model added and the static findings it dropped, and the `skillspector-semantic-reports` artifact holds both sets of JSON reports. Findings never fail the run. It fails when the scanner fails, when a report is missing or has no list of issues, when a report shows the model was not used, or when a model call failed; the Problems section of the summary says which.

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

Run `make -C trackbed skill-footprint` from the repository root to rank converted instructions, including selected startup reads from `trackbed/scripts/synced-contracts.yaml`. This is an offline size proxy, not measured model use. The [skill run evaluation](../evals/skill-runs/README.md) pairs routing and effect checks with cost per successful task from independent host observations.

The contract linter also warns about any skill, reference, shared file, or agent above the `instruction_char_budget` in the same registry. The footprint covers `SKILL.md` entries and declared startup reads; this warning covers the reference files a run loads later.

### Review Completion Checks

`/trackbed:pr:code-review` seals each run with local completion evidence; the [review guide](review.md#completion-evidence) describes the contract. Run the completion regression checks with:

```bash
node --test trackbed/tests/node/review-execution.test.js trackbed/tests/node/review-receipt.test.js trackbed/tests/node/review-filter.test.js trackbed/tests/node/review-level.test.js trackbed/tests/node/review-completion-eval.test.js
```

The execution helper checks the invocation ID on both `finish` and `record --manifest`. Its `resume` command verifies saved output hashes and marks the boundary between launches and reuse. The receipt tests cover that boundary, report disclosures and the counts a consumer supplies to `check`.

The [completion evaluation guide](../evals/review-completion/README.md) provides nine early-stop and control cases for live model checks. Passing fixture tests is not a claim that Astra passed those live cases.

### Cold Reader Isolation Probe

`trackbed:cold-reader` requests omission of project instructions on Claude Code 2.1.271 or later. Offline tests check the probe's logic. Use the live check after a Claude Code or Agent SDK upgrade that touches subagent startup. It runs the `claude` on your `PATH`, uses your Claude login or `ANTHROPIC_API_KEY`, and spends a few short sessions of model usage:

```bash
node trackbed/scripts/probe-cold-reader-isolation.js
```

Pass `--model <model>` to change the default `sonnet`, `--variant isolated`, `control`, or `unreadable` to run one variant, or `--claude-path <path>` to test another binary. It prints a JSON report naming the Claude Code version it tested and exits `0` when every variant passes. The `isolated` variant needs the `control` variant to mean anything: if a normal agent cannot see the planted markers either, the setup is broken and the cold reader's result proves nothing. See the [decision](decisions/2026-11-02-cold-reader-isolation.md).

Before attributing exposure to a failed control, check the executable version, registered plugin agent and effective omission setting. An unsupported or stripped field means the control was absent. If the field was applied, repeated exposure with a passing control suggests a failure on that configuration. Require both control markers, unchanged prompts, no parent marker and no child tool reads in the startup checks. Missing evidence leaves the cause open. The separate denied-read check needs a failed result matching the named read's request ID. Passing that check still means the reader could not access the file.

#### Probe Run Record

Add a row after every live run, passed or failed, so anyone can see when isolation last held and on which Claude Code version. Put the newest run first. Take the version, model, and each variant's result from the JSON report, and mark a variant you skipped with `--variant` as `not run`. Use Notes for the reason you ran it and, for a failure, the variant's `problems`.

| Date | Claude Code | Model | `isolated` | `control` | `unreadable` | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| 2026-11-09 | 2.1.319 | `sonnet` | passed | passed | passed | Seed run made when this record was added |

### Skill Change Evals

`trackbed/scripts/skill-eval-compare.js` answers one question: is this change to a skill an improvement? It runs an eval suite with [`claude plugin eval`](https://code.claude.com/docs/en/plugin-evals) against two versions of the plugin, a base commit and your working tree, and reports which checks improved, got worse, or stayed within noise. Both versions run the working tree's cases, so the plugin is the only difference. See the [decision](decisions/2026-11-11-skill-change-evals.md).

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
- A case's `scaffold.sh`, and the files in a suite's `_project/` or a case's `fixtures/`, need no coverage entry, because folder patterns in `path_suites` cover them. For any other new script, run `make -C trackbed coverage-bats-contract`.

Shell commands in a run have no network, so `gh` and Linear lookups fail there; the `pr-generate-description` prompts pass `--base main` for that reason. On macOS the script puts wrappers for the real developer tools first on `PATH`, because the `/usr/bin` launchers for Git, Python, and Make cannot run inside the runner's sandbox.

### Decision Request Measurement

`scripts/skill-usage.js decisions` counts how often `trackbed:linear:issue-to-pr` and `trackbed:code:plan-to-pr` runs stopped for the user. Use it to check whether a change to those workflows, or to a skill they delegate to, made the stops rarer or easier to answer. Run it from `trackbed/`:

```bash
node scripts/skill-usage.js decisions --since 2026-10-14 --until 2026-11-12
node scripts/skill-usage.js decisions --since 14d --plugin-version 1.0.1
```

It reads the usage file and the Claude Code transcripts on this machine, and it prints counts only. `--plugin-version` compares releases; the version comes from each run's usage record. The [hooks guide](hooks.md#count-decision-requests-per-workflow) defines every number.

In the four weeks before 2026-11-12, 90 of 121 runs stopped at least once, with 1.50 decision requests per run. The [decision request record](measurements/decision-requests.md) has the full baseline and explains how it differs from the earlier hand count.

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

The shared decision format, compared on 2026-11-13, raised the checks passed from 61 to 75 of 93 with no check getting worse; see the [comparison](measurements/decision-requests.md#comparison-on-2026-11-13).

### Bash Hook Invocation Benchmark

Run the reusable process-level benchmark for the hooks registered against the `Bash` matcher:

```bash
./trackbed/scripts/benchmark-hook-overhead.sh
./trackbed/scripts/benchmark-hook-overhead.sh --iterations 50 --warmups 5
```

The benchmark uses temporary hook-state files to run enabled and disabled arms through the normal toggle mechanism. It launches the Bash-matched hook processes concurrently to mirror [Claude Code's matching-hook execution model](https://code.claude.com/docs/en/hooks#hook-handler-fields) and measures them for `echo hi` and `git status --short`; it does not include the hook dispatcher or execution of the user's command. Samples are interleaved, and added gating overhead is the median of the paired enabled-minus-disabled samples.

The hooks add about 40 ms to a Bash command on Linux and 11–29 ms on macOS, far below the 150 ms acceptance threshold. A persistent bytecode cache saves another 20–30 ms on Linux. The runs behind these numbers are in [hook latency](measurements/hook-latency.md).

To compare a cached with an uncached run, use one machine and one Python installation for all three arms:

```bash
./trackbed/scripts/benchmark-hook-overhead.sh --compare-bytecode-cache --iterations 50 --warmups 5
```

This mode copies the hook tree into a temporary directory and rotates warm-cache, uncached, and disabled runs. The warm arm uses an external bytecode prefix. The uncached and disabled arms use the launcher's regular `-B` flag, which still lets Python read its installed standard-library bytecode. The benchmark checks a verbose import trace for a cache hit on the deletion parser and checks that the scratch plugin contains zero bytecode files. Run it without other tests running on the same machine.

Enabling a persistent cache requires a host policy that lets the hook populate the cache while protecting its files and directory from agent tools. In Claude Code, check both the shell sandbox and the file-tool permissions, including whether the session allows unsandboxed shell commands. A home cache directory is writable by commands in an unrestricted session. See [Claude Code's sandbox reference](https://code.claude.com/docs/en/sandbox-reference#what-runs-outside-the-sandbox).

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

The entry points are the split check, dry-run or real SkillOpt runner, candidate export, and candidate review packet documented in [`trackbed/evals/skillopt/README.md`](../evals/skillopt/README.md). Generated `best_skill.md` output is never auto-applied. A candidate is eligible for a normal source edit only after the manual review packet under `.context/skillopt-runs/skill-review/<run-id>/candidate-review/` has been inspected, the patch applies cleanly, the eval scores do not regress, and the candidate gate passes:

```bash
make -C trackbed skillopt-candidate-check
```

The candidate gate runs skill contract linting, changed-skill SkillSpector scanning with JSON output and `--fail-on high`, Node unit tests, Python unit tests, Bats integration tests, and the full skill-review eval split.

Do not add another skill to the optimization loop until it has a deterministic train/val/test split, false-positive coverage, a candidate gate, and the same manual acceptance model. SkillOpt-Sleep is proposal-only: it may suggest candidate edits from prior sessions, but deterministic held-out evals and the manual review packet remain the acceptance gate.
