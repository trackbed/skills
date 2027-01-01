.PHONY: test-walkthrough-browser test-python38-compatibility lint lint-shell lint-python lint-js typecheck-python format format-check pre-commit pr-verify verify test test-smoke test-changed suites-for installed-resources test-bootstrap test-bats test-bats-file test-node test-node-watch test-node-file test-python test-python-file test-verbose test-convert test-block test-format test-skill-usage test-skill-contracts test-skill-review-eval test-skill-review-live-eval coverage unit-coverage coverage-node coverage-python coverage-bats-contract skill-contracts skill-security skill-security-changed skill-security-semantic skill-security-semantic-changed skill-eval-skill-review skill-eval-compare skillopt-candidate-check bootstrap-check bootstrap-install install-test-deps check-deps check-bats-deps check-node-deps check-python-deps check-coverage-inventory-deps check-shell-deps check-ruff-deps check-mypy-deps check-js-deps check-static-deps check-test-deps check-format-deps check-security-deps check-security-changed-deps

ROOT_DIR := $(abspath ..)
PLUGIN_REL := $(shell basename "$(CURDIR)")
DEV_VENV_BIN ?= $(ROOT_DIR)/.venv/bin
dev_tool = $(shell if [ -x "$(DEV_VENV_BIN)/$(1)" ]; then printf '%s\n' "$(DEV_VENV_BIN)/$(1)"; else printf '%s\n' "$(1)"; fi)
SHELLCHECK ?= $(call dev_tool,shellcheck)
SHELLCHECK_SEVERITY ?= warning
RUFF ?= $(call dev_tool,ruff)
MYPY ?= $(call dev_tool,mypy)
ESLINT ?= $(ROOT_DIR)/node_modules/.bin/eslint
PRETTIER ?= $(ROOT_DIR)/node_modules/.bin/prettier
PYTHON38 ?= python3.8
TSC ?= $(ROOT_DIR)/node_modules/.bin/tsc
SKILLSPECTOR_FORMAT ?= markdown
SKILLSPECTOR_SEMANTIC_FORMAT ?= json
SKILLSPECTOR_FAIL_ON ?= none
SKILLSPECTOR_BASE ?= $(if $(BASE_REF),$(BASE_REF),origin/main)
NODE_TEST_FILES = tests/node/*.test.js
CONVERTER_NODE_TEST_FILES = \
	tests/node/converter-core.test.js \
	tests/node/converter-build.test.js \
	tests/node/converter-integration.test.js \
	tests/node/codex-cli.test.js \
	tests/node/codex-hook-compat.test.js
CONVERTER_BATS_TEST_FILE = tests/convert-plugin.bats
SMOKE_NODE_TEST_FILES = tests/node/frontmatter.test.js tests/node/scorer.test.js
SMOKE_PYTHON_TEST_FILE = tests/python/test_git_command_parser.py
SMOKE_BATS_TEST_FILE = tests/linear-issue-implement-guidance.bats
BOOTSTRAP_BATS_TEST_FILE = tests/bootstrap-dev.bats
PYTHON_TEST_DIR = tests/python
PYTHON_TEST_PATTERN = test_*.py
# Python test files to run at a time, each in its own process.
PYTHON_JOBS ?= 4
PYTHON_MAINTENANCE_TEST_DIR = ../.agents/skills/trackbed:skill:audit-sources/scripts
PYTHON_MYPY_CONFIG = mypy.ini
PYTHON_TEST_MYPY_CONFIG = mypy-tests.ini
PYTHON_TEST_SOURCES = tests/python tests/test_helper tests/run_python_tests.py
PYTHON_RUFF_CONFIG = .ruff.toml
# Aggregate floors sit a few points below what CI measures, because the numbers
# differ slightly between supported Node and Python versions. Only raise them.
NODE_COVERAGE_LINES ?= 92
NODE_COVERAGE_BRANCHES ?= 85
NODE_COVERAGE_FUNCTIONS ?= 92
PYTHON_COVERAGE_MIN ?= 80
# Per-file floor for measured Python sources. Kept conservative because `trace`
# attributes lines differently across supported Python versions; seed
# python.measured_floors for legacy debt instead of lowering this value.
PYTHON_FILE_COVERAGE_MIN ?= 20
PYTHON_FILE_COVERAGE_STALE_MARGIN ?= 15
COVERAGE_PRODUCTION_INVENTORY = config/coverage-production-sources.json
COVERAGE_GATE = python3 scripts/coverage-gate.py --root "$(ROOT_DIR)" --plugin "$(PLUGIN_REL)" --inventory "$(COVERAGE_PRODUCTION_INVENTORY)" --file-minimum "$(PYTHON_FILE_COVERAGE_MIN)" --stale-margin "$(PYTHON_FILE_COVERAGE_STALE_MARGIN)"

FORMAT_BASE ?= $(if $(GITHUB_BASE_REF),origin/$(GITHUB_BASE_REF),origin/main)
FORMAT_FILE_PATTERNS = '*.bats' '*.js' '*.mjs' '*.json' '*.md' '*.sh' '*.yaml' '*.yml'
PYTHON_FORMAT_FILE_PATTERNS = '*.py'

SHELLCHECK_FILES = \
	hooks/*.sh \
	hooks/lib/*.sh \
	$(filter-out scripts/siw-issue-reservation.sh,$(wildcard scripts/*.sh)) \
	scripts/dev-server/*.sh \
	scripts/lib/*.sh \
	evals/skillopt/scripts/*.sh \
	evals/_lib/*.sh \
	evals/*/*/scaffold.sh \
	skills/*/scripts/*.sh \
	$(wildcard skills/*/assets/*.sh) \
	tests/run-tests.sh \
	$(wildcard tests/test_helper/*.bash tests/test_helper/*.sh) \
	tests/test_helper/mocks/codex \
	tests/test_helper/mocks/skillspector

JAVASCRIPT_BROWSER_ASSETS = $(filter-out \
	skills/pr:walkthrough/assets/d3.v7.9.0.min.js, \
	$(wildcard skills/*/assets/*.js shared/*/assets/*.js))

# Keep ShellCheck warning-clean by default so new shell risks stay visible.
lint: lint-shell lint-python lint-js skill-contracts check-bats-assertions ## [everyday] Lint shell, Python, JavaScript, skill contracts, and Bats assertions

lint-shell: check-shell-deps ## Lint only shell and Bats files
	@"$(SHELLCHECK)" --severity=$(SHELLCHECK_SEVERITY) $(SHELLCHECK_FILES)
	@"$(SHELLCHECK)" -x --check-sourced --severity=$(SHELLCHECK_SEVERITY) scripts/siw-issue-reservation.sh
	@"$(SHELLCHECK)" --shell=bats --severity=warning --exclude=SC2164 tests/*.bats

lint-python: check-python-deps check-ruff-deps typecheck-python ## Lint and type-check only Python files
	@"$(RUFF)" check --config "$(PYTHON_RUFF_CONFIG)" . ../.agents/skills/trackbed:skill:audit-sources/scripts

typecheck-python: check-python-deps check-mypy-deps ## Type-check only the Python sources and tests
	@files=$$($(COVERAGE_GATE) inventory --list) || exit $$?; \
		cd "$(ROOT_DIR)" && "$(MYPY)" --config-file "$(PLUGIN_REL)/$(PYTHON_MYPY_CONFIG)" $$files
	@cd "$(ROOT_DIR)" && "$(MYPY)" --config-file "$(PLUGIN_REL)/$(PYTHON_TEST_MYPY_CONFIG)" $(addprefix $(PLUGIN_REL)/,$(PYTHON_TEST_SOURCES))

lint-js: check-js-deps ## Lint and type-check only JavaScript files
	@"$(TSC)" -p jsconfig.json && \
		"$(TSC)" --allowJs --checkJs --noEmit --skipLibCheck --strict true \
			--noUnusedLocals --noUnusedParameters --noFallthroughCasesInSwitch \
			--ignoreDeprecations 6.0 --target ES2022 --module commonjs --moduleResolution node10 \
			--lib ES2022,DOM --types node \
			skills/pr:walkthrough/assets/walkthrough-types.d.ts $(JAVASCRIPT_BROWSER_ASSETS) && \
		"$(ESLINT)" .

format: ## [everyday] Format changed files
format-check: ## Check the formatting of changed files without writing
format: FORMAT_PRETTIER_MODE = --write
format: FORMAT_RUFF_MODE =
format-check: FORMAT_PRETTIER_MODE = --check
format-check: FORMAT_RUFF_MODE = --check

define format_changed_files
python3 "$(CURDIR)/scripts/changed-tests.py" --base "$(FORMAT_BASE)" --list-changed -- $(1) | ( \
	files=(); \
	while IFS= read -r -d '' path; do files+=("$$path"); done; \
	if [ "$${#files[@]}" -gt 0 ]; then \
		$(2) -- "$${files[@]}"; \
	fi \
)
endef

format format-check: SHELL := /bin/bash
format format-check: check-format-deps check-ruff-deps check-python-deps
	@set -o pipefail; cd "$(ROOT_DIR)" && \
		$(call format_changed_files,$(FORMAT_FILE_PATTERNS),"$(PRETTIER)" $(FORMAT_PRETTIER_MODE) --ignore-unknown) && \
		$(call format_changed_files,$(PYTHON_FORMAT_FILE_PATTERNS),"$(RUFF)" format $(FORMAT_RUFF_MODE) --config "$(CURDIR)/$(PYTHON_RUFF_CONFIG)")

# List the targets that carry a `## ` description on their rule line. `## [everyday] `
# puts a target in the first group. This file is the only list to maintain.
.PHONY: help
help: ## Show this list
	@awk -F ':.*## ' ' \
		/^[a-z0-9-]+:.*## / { \
			row = sprintf("  %-32s %s\n", $$1, $$2); \
			if (sub(/\[everyday\] /, "", row)) everyday = everyday row; else other = other row; \
		} \
		END { printf "Everyday targets:\n%s\nOther targets:\n%s", everyday, other }' Makefile

# Optional contributor gate; this does not install or modify repository Git hooks.
pre-commit: format-check lint test-smoke installed-resources ## Fast optional gate: formatting, lint, smoke tests, installed resources

installed-resources: check-node-deps ## Check that shipped skills reference only files inside the plugin
	@node scripts/check-installed-resources.js

# Pre-PR gate: local test, coverage, lint, format, contract, and changed-skill
# SkillSpector checks. CI also owns runtime-compatibility and installer jobs.
pr-verify: SKILLSPECTOR_FORMAT=json
pr-verify: SKILLSPECTOR_FAIL_ON=high
pr-verify: check-deps lint format-check skill-contracts skill-security-changed coverage test-bats ## [everyday] Run the ordinary Pull Request gate; BATS_JOBS=8 is faster

# Full local/release gate: PR checks plus the standalone skill-review eval split.
verify: pr-verify skill-eval-skill-review ## [everyday] Release-candidate gate: pr-verify plus the skill-review eval

.PHONY: skill-footprint
skill-footprint: check-node-deps check-python-deps ## Measure the size of what each skill loads
	@python3 evals/skill-runs/measure.py footprint

skill-contracts: check-python-deps ## Check skill contracts and generated files for drift
	@python3 scripts/lint-skill-contracts.py
	@python3 scripts/generate-frontmatter-manifest.py --check
	@python3 scripts/generate-protected-artifacts.py --check

test: check-test-deps check-bats-assertions test-node test-python test-bats ## [everyday] Run the complete Node, Python, and Bats suite; BATS_JOBS=8 is faster

# Representative cross-language loop; historical timings are in docs/development.md.
test-smoke: check-test-deps test-bootstrap ## [everyday] Run the quick cross-language smoke suite
	@node --test $(SMOKE_NODE_TEST_FILES)
	@python3 -m unittest $(SMOKE_PYTHON_TEST_FILE)
	@bats $(SMOKE_BATS_TEST_FILE)

# Suites mapped to the files changed against FORMAT_BASE, including uncommitted
# and untracked files; the mapping rules are in scripts/changed-tests.py.
test-changed: check-test-deps ## [everyday] Run the suites mapped to your changed files
	@chmod +x tests/test_helper/mocks/*
	@python3 scripts/changed-tests.py --base "$(FORMAT_BASE)"

suites-for: check-python-deps ## [everyday] List the suites that cover FILE=<path>, without running them
	@test -n "$(FILE)" || { echo "FILE is required (for example: make suites-for FILE=scripts/lib/pr_checks.py)"; exit 2; }
	@python3 scripts/changed-tests.py --suites-for "$(FILE)"

# Focused entry point for the portable bootstrap contracts.
test-bootstrap: check-bats-deps ## Test the setup script
	@bats $(BOOTSTRAP_BATS_TEST_FILE)

# Reject Bash 3.2 assertions whose failures can be hidden by later commands.
.PHONY: check-bats-assertions
check-bats-assertions: check-python-deps ## Check Bats assertions for hidden failures and wording pins
	@python3 tests/test_helper/check_bats_assertions.py

test-bats: check-bats-deps check-bats-assertions ## Run every Bats suite; BATS_JOBS=<n> runs n at a time (needs GNU parallel)
	@$(if $(BATS_JOBS),TRACKBED_BATS_JOBS='$(BATS_JOBS)' )./tests/run-tests.sh

test-bats-file: check-bats-deps ## [everyday] Run one Bats suite: BATS_TEST_FILE=tests/<name>.bats
	@test -n "$(BATS_TEST_FILE)" || { echo "BATS_TEST_FILE is required (for example: tests/block-rm-rf.bats)"; exit 2; }
	@chmod +x tests/test_helper/mocks/*
	@bats "$(BATS_TEST_FILE)"

test-node: check-node-deps ## Run every Node test
	@node --test $(NODE_TEST_FILES)

test-node-watch: check-node-deps ## Re-run affected Node tests when files change
	@node --test --watch $(NODE_TEST_FILES)

test-node-file: check-node-deps ## [everyday] Run one Node test file: NODE_TEST_FILE=tests/node/<name>.test.js
	@test -n "$(NODE_TEST_FILE)" || { echo "NODE_TEST_FILE is required (for example: tests/node/frontmatter.test.js)"; exit 2; }
	@node --test "$(NODE_TEST_FILE)"

test-python: check-python-deps ## Run every Python test; PYTHON_JOBS=<n> sets how many files run at a time
	@python3 tests/run_python_tests.py --jobs "$(PYTHON_JOBS)" --pattern '$(PYTHON_TEST_PATTERN)' "$(PYTHON_TEST_DIR)" "$(PYTHON_MAINTENANCE_TEST_DIR)"

test-python-file: check-python-deps ## [everyday] Run one Python test file: PYTHON_TEST_FILE=tests/python/test_<name>.py
	@test -n "$(PYTHON_TEST_FILE)" || { echo "PYTHON_TEST_FILE is required (for example: tests/python/test_git_command_parser.py)"; exit 2; }
	@python3 -m unittest "$(PYTHON_TEST_FILE)"

# Required CI browser interaction check; missing Chrome is a failure.
test-walkthrough-browser: ## Run the browser interaction check that CI requires (needs Chrome)
	@command -v bats >/dev/null 2>&1 || { echo "BATS not found."; exit 1; }
	@TRACKBED_REQUIRE_BROWSER_SMOKE=1 bats --filter '^PR walkthrough supports initial render, tab switch, search, and tour navigation$$' tests/pr-walkthrough.bats

# Isolated legacy extractor and hook runtime compatibility, separate from the contributor floor.
test-python38-compatibility: ## Run the Python 3.8 compatibility tests; PYTHON38=<path> picks the interpreter
	@"$(PYTHON38)" -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3, 8) else "Use Python 3.8 for this compatibility check")'
	@"$(PYTHON38)" tests/python/test_session_search_python38.py
	@"$(PYTHON38)" tests/python/test_shell_segments.py
	@"$(PYTHON38)" tests/python/test_host_wrappers.py
	@"$(PYTHON38)" tests/python/test_codex_events.py
	@"$(PYTHON38)" tests/python/test_hook_runtime.py
	@"$(PYTHON38)" tests/python/test_prompt_hooks.py
	@"$(PYTHON38)" tests/python/test_sustained_run.py

# Verbose output (shows each test name)
test-verbose: ## Run every Bats suite and show each test name
	@chmod +x tests/test_helper/mocks/*
	@bats tests/*.bats

# Run the converter Node contracts and Bats CLI smoke tests.
test-convert: check-node-deps check-bats-deps ## Test the Codex converter
	@node --test $(CONVERTER_NODE_TEST_FILES)
	@chmod +x tests/test_helper/mocks/*
	@bats $(CONVERTER_BATS_TEST_FILE)

test-block: ## Test the block-rm-rf hook
	@chmod +x tests/test_helper/mocks/*
	@bats tests/block-rm-rf.bats

test-format: ## Test the auto-format hook
	@chmod +x tests/test_helper/mocks/*
	@bats tests/auto-format.bats

test-skill-usage: ## Test the skill-usage-stats hook
	@chmod +x tests/test_helper/mocks/*
	@bats tests/skill-usage-stats.bats

test-skill-contracts: ## Test the skill contract linter
	@bats tests/lint-skill-contracts-*.bats

test-skill-review-eval: ## Test the skill-review eval harness
	@bats tests/skill-review-eval.bats

# Live adapter checks use fake SDK sessions and Responses endpoints; this target never spends credits.
test-skill-review-live-eval: check-node-deps check-bats-deps ## Test the live-eval adapters with fake providers; spends no credits
	@node --test tests/node/credit-pool.test.js tests/node/eval-state.test.js tests/node/claude-predict.test.js tests/node/openai-predict.test.js tests/node/run-live-eval.test.js tests/node/ci-checkpoint.test.js
	@bats tests/skill-review-live-eval.bats

skill-security: check-security-deps ## Scan every skill with SkillSpector
	@./scripts/run-skillspector.sh --all --format "$(SKILLSPECTOR_FORMAT)" --fail-on "$(SKILLSPECTOR_FAIL_ON)"

skill-security-changed: ## Scan changed skills and shared resources with SkillSpector
	@./scripts/run-skillspector.sh --changed --base "$(SKILLSPECTOR_BASE)" --format "$(SKILLSPECTOR_FORMAT)" --fail-on "$(SKILLSPECTOR_FAIL_ON)"

skill-security-semantic: check-security-deps ## Scan every skill with SkillSpector and a model (sends content to the provider)
	@./scripts/run-skillspector.sh --all --semantic --format "$(SKILLSPECTOR_SEMANTIC_FORMAT)" --fail-on "$(SKILLSPECTOR_FAIL_ON)"

skill-security-semantic-changed: ## Scan changed skills with SkillSpector and a model (sends content to the provider)
	@./scripts/run-skillspector.sh --changed --base "$(SKILLSPECTOR_BASE)" --semantic --format "$(SKILLSPECTOR_SEMANTIC_FORMAT)" --fail-on "$(SKILLSPECTOR_FAIL_ON)"

skill-eval-skill-review: ## Run the offline skill-review eval
	@node evals/skill-review/run-eval.js --split all --json

# Compare one eval suite on a base commit against the working tree. This starts
# real model sessions through `claude plugin eval`, so no verification gate
# runs it.
skill-eval-compare: ## Compare SUITE=<suite> with a base commit; starts paid model sessions
	@test -n "$(SUITE)" || { echo "Usage: make skill-eval-compare SUITE=<suite> [BASE=<ref>] [RUNS=<n>] [ARGS='<options>']"; exit 2; }
	@node scripts/skill-eval-compare.js "$(SUITE)" $(if $(BASE),--base "$(BASE)") $(if $(RUNS),--runs "$(RUNS)") $(ARGS)

skillopt-candidate-check: ## Run the checks for a SkillOpt candidate
	@python3 scripts/lint-skill-contracts.py
	@./scripts/run-skillspector.sh --changed --base "$(SKILLSPECTOR_BASE)" --format json --fail-on high
	@node --test $(NODE_TEST_FILES)
	@python3 -m unittest discover -s $(PYTHON_TEST_DIR) -p '$(PYTHON_TEST_PATTERN)'
	@./tests/run-tests.sh
	@node evals/skill-review/run-eval.js --split all --json

coverage: unit-coverage coverage-bats-contract ## Run Node and Python tests with coverage floors and check the source inventory

# The full Node and Python unit suites also supply their coverage reports.
unit-coverage: coverage-node coverage-python ## Run Node and Python tests with coverage floors

# Native coverage thresholds were added after the Node 20 version used in CI,
# so aggregate its LCOV counters here. See https://nodejs.org/api/test.html#coverage-reporters
coverage-node: check-node-deps check-coverage-inventory-deps
	@$(COVERAGE_GATE) node-lcov --minimums $(NODE_COVERAGE_LINES) $(NODE_COVERAGE_BRANCHES) $(NODE_COVERAGE_FUNCTIONS) $(NODE_TEST_FILES)

coverage-python: check-coverage-inventory-deps
	@$(COVERAGE_GATE) python-trace --minimum "$(PYTHON_COVERAGE_MIN)" --test-dir "$(PYTHON_TEST_DIR)" --maintenance-dir "$(PYTHON_MAINTENANCE_TEST_DIR)" --test-pattern '$(PYTHON_TEST_PATTERN)' --jobs "$(PYTHON_JOBS)"

coverage-bats-contract: check-coverage-inventory-deps ## Check the coverage inventory and its Bats suite mappings
	@$(COVERAGE_GATE) bats-contracts

# Portable development setup. Check mode is read-only; install mode is explicit.
bootstrap-check: ## Report missing development tools without installing them
	@bash scripts/bootstrap-dev.sh --check

bootstrap-install: ## Install missing development tools
	@bash scripts/bootstrap-dev.sh --install

# Backward-compatible setup alias.
install-test-deps: bootstrap-install

# Read-only prerequisite check. This verifies that the tools the verification
# targets need are installed; it never lints, tests, or installs anything.
check-deps: check-static-deps check-test-deps check-format-deps check-security-changed-deps ## Check that the tools the gates need are installed
	@echo "All verification dependencies installed."

check-bats-deps:
	@command -v bats >/dev/null 2>&1 || { echo "BATS not found. Run 'make install-test-deps'"; exit 1; }
	@command -v jq >/dev/null 2>&1 || { echo "jq not found. Run 'make install-test-deps'"; exit 1; }

check-node-deps:
	@command -v node >/dev/null 2>&1 || { echo "node not found. Install Node.js before running Node unit tests or coverage."; exit 1; }
	@node -e "require.resolve('yaml')" >/dev/null 2>&1 || { echo "Node dependencies not installed. Run 'npm ci' from the repository root before running Node unit tests or coverage."; exit 1; }

check-python-deps:
	@command -v python3 >/dev/null 2>&1 || { echo "python3 not found."; exit 1; }

check-coverage-inventory-deps: check-python-deps

check-shell-deps:
	@command -v "$(SHELLCHECK)" >/dev/null 2>&1 || { echo "$(SHELLCHECK) not found. Install shellcheck before running lint or verify."; exit 1; }

check-ruff-deps:
	@command -v "$(RUFF)" >/dev/null 2>&1 || { echo "$(RUFF) not found. Install ruff before running lint or verify."; exit 1; }

check-mypy-deps:
	@command -v "$(MYPY)" >/dev/null 2>&1 || { echo "$(MYPY) not found. Install development dependencies from requirements-dev.txt before running lint or verify."; exit 1; }

check-js-deps:
	@command -v node >/dev/null 2>&1 || { echo "node not found. Install Node.js before running lint-js or verify."; exit 1; }
	@command -v "$(TSC)" >/dev/null 2>&1 || { echo "TypeScript not found at $(TSC). Run 'npm ci' from the repository root or set TSC to an executable command."; exit 1; }
	@command -v "$(ESLINT)" >/dev/null 2>&1 || { echo "ESLint not found at $(ESLINT). Run 'npm ci' from the repository root or set ESLINT to an executable command."; exit 1; }

check-static-deps: check-python-deps check-shell-deps check-ruff-deps check-mypy-deps check-js-deps

check-test-deps: check-bats-deps check-node-deps check-python-deps

check-format-deps:
	@command -v node >/dev/null 2>&1 || { echo "node not found. Install Node.js before running format-check or verify."; exit 1; }
	@command -v npm >/dev/null 2>&1 || { echo "npm not found. Install npm before running format-check or verify."; exit 1; }
	@command -v "$(PRETTIER)" >/dev/null 2>&1 || { echo "Prettier not found at $(PRETTIER). Run 'npm ci' from the repository root or set PRETTIER to an executable command."; exit 1; }

check-security-deps:
	@command -v skillspector >/dev/null 2>&1 || { echo "skillspector not found. Install SkillSpector before running skill-security or verify."; exit 1; }

check-security-changed-deps:
	@if git -C "$(ROOT_DIR)" rev-parse --show-toplevel >/dev/null 2>&1 && merge_base=$$(git -C "$(ROOT_DIR)" merge-base "$(SKILLSPECTOR_BASE)" HEAD 2>/dev/null); then \
		if { git -C "$(ROOT_DIR)" diff --name-only "$$merge_base"; git -C "$(ROOT_DIR)" ls-files --others --exclude-standard; } | grep -Eq '^$(PLUGIN_REL)/skills/[^/]+/'; then \
			command -v skillspector >/dev/null 2>&1 || { echo "skillspector not found. Install SkillSpector before running skill-security or verify."; exit 1; }; \
		fi; \
	fi
