# Shared Scripts

This folder holds two kinds of top-level files:

- **Runtime helpers** run inside an installed plugin: skills, agents, and hooks call them through `${CLAUDE_PLUGIN_ROOT}/scripts/...`.
- **Maintainer tools** run only from a repository checkout: Make targets, CI workflows, releases, and contributor checks.

Claude Code installs the whole `trackbed/` folder, so both kinds reach Claude Code users. The Codex converter copies only the runtime helpers. The [Codex runtime manifest](convert-plugin/codex-runtime.json) defines which scripts ship.

Paths below are relative to `trackbed/`, and script names to this folder. Run one with the matching `make -C trackbed test-*-file` target from the [code map](../docs/code-map.md#test-entry-points).

## Runtime Helpers

Each file below is listed in the runtime manifest and ships in the converted Codex plugin.

| File | Main users | Closest test |
| --- | --- | --- |
| `code-outline.py` | `code:refactor-opportunities` | `tests/python/test_code_outline.py` |
| `collect-review-diff.sh` | `pr:code-review`, `code:refactor-pass`, `test:audit`, `git:fixup`, `code:breakdown-findings` | `tests/review-diff-scripts.bats` |
| `list-stack-worktrees.sh` | `pr:rebase`, `pr:stack` | `tests/list-stack-worktrees.bats` |
| `plan_archive.py` | `code:plan-to-pr` intake and archive revalidation, `validate-archive-scope.py` | `tests/plan-to-pr-validation.bats` |
| `pr-artifacts.py` | `pr:create` | `tests/python/test_pr_artifacts.py` |
| `pr-evidence.py` | `pr:create`, `pr:generate-description` | `tests/python/test_pr_evidence.py` |
| `pr-publish-guard.py` | `pr:create`, and `linear:issue-to-pr` and `code:plan-to-pr` through the PR shipping contract; the `guard-pr-create` hook reads its state | `tests/python/test_pr_publish_guard.py` |
| `pr-review-feedback.py` | `pr:github-review`, `pr:github-review-reply`, `pr:resolve-review`, shared PR shipping contract | `tests/python/test_pr_review_feedback.py` |
| `pr-watch.py` | `pr:fix-ci` CI wait, `pr:shape-up` wait for AI reviewers; run as `shared/git/references/pr-watch.md` describes | `tests/python/test_pr_watch.py` |
| `report-dir.sh` | Code review, audit, and QA report workflows | `tests/report-dir.bats` |
| `resolve-base.sh` | Branch-aware skills such as `pr:generate-description`, `git:recreate-commits`, `code:plan-to-pr`, and `linear:issue-implement` | `tests/resolve-base.bats` |
| `resolve-branch-roles.sh` | PR creation preflight, author queue, stack-context resolution, fixup, single-branch rebase, and commit conventions | `tests/resolve-branch-roles.bats` |
| `resolve-stack-context.py` | `pr:github-review`, `pr:review-convergence`, `collect-review-diff.sh` | `tests/python/test_resolve_stack_context.py` |
| `resolve-stack-membership.sh` | `pr:create`, `pr:fix-ci`, `pr:rebase`, `pr:review-queue`, `pr:stack`, `git:recreate-commits` | `tests/resolve-stack-membership.bats` |
| `review-artifact-patterns.sh` | `pr:code-review`, `code:refactor-pass` | `tests/review-artifact-patterns.bats` |
| `review-tree-fingerprint.sh` | `pr:code-review`, `pr:product-review`, `pr:generate-description` | `tests/review-shared-tree.bats` |
| `risk-signals.py` | `pr:triage-risk`, `pr:generate-description`, `pr:review-convergence`, `pr:code-review`, `conductor:showtime` | `tests/python/test_risk_signals.py` |
| `siw-issue-reservation.sh` | `siw:generate-phases`, `debug:triage-to-issue`, `qa:intake`, `siw:resolve-audit`, `siw:spec-audit`, `workflow:cleanup-artifacts` | `tests/siw-issue-reservation.bats` |
| `skill-usage.js` | Usage reports, run by hand over the records of the `skill-usage-stats` hook | `tests/node/skill-usage.test.js` |
| `validate-archive-scope.py` | `code:plan-to-pr`, `pr:fix-ci`, `pr:review-convergence` | `tests/plan-to-pr-validation.bats` |
| `verify-rewrite-state.sh` | `git:recreate-commits` | `tests/recreate-commits-base.bats` |
| `visual-report.py` | Review and audit skills that render HTML reports, such as `pr:code-review` and `code:refactor-opportunities` | `tests/python/test_visual_report.py` |
| `worktree-tree-id.sh` | `verify:run`, `pr:code-review`, `code:refactor-opportunities`, `code:outside-view`, `code:agent-readiness` | `tests/worktree-tree-id.bats` |

### Protected review artifact filter

`review-artifact-patterns.sh --without-protected-artifacts` reads NUL-delimited repository-relative paths and writes the paths that survive the filter, in input order and with NUL delimiters. It fails if the protected list is missing or empty, or if the last input path lacks its NUL terminator.

The commit hook, review collector, and refactor pass use the bundled list by default. `CONFIRM_REVIEW_ARTIFACT_LIST_FILE` overrides the commit hook's list. All three use Bash `case` glob matching. A pattern without a slash matches the basename in any directory. A pattern with a slash matches the entire path or a suffix starting after a directory separator.

## Maintainer Tools

Each file below stays out of the runtime manifest. No shipped skill, agent, or hook may depend on it.

| File | Main users | Closest test |
| --- | --- | --- |
| `benchmark-hook-overhead.sh` | Contributors measuring hook latency ([development guide](../docs/development.md)) | `tests/benchmark-hook-overhead.bats` |
| `bootstrap-dev.sh` | `make bootstrap-check` and `make bootstrap-install`, and the project Claude Code `SessionStart` hook, which reports missing tools with `--session-note` | `tests/bootstrap-dev.bats` |
| `changed-tests.py` | `make test-changed`, selecting suites for changed files, `make suites-for`, listing the suites of one file, and `make format` / `make format-check`, listing paths for each formatter | `tests/python/test_changed_tests.py`, `tests/makefile.bats` |
| `changelog.py` | `release.py` | `tests/python/test_changelog.py` |
| `check-doc-citations.py` | The Python test suite, checking `path:line` citations in maintainer guides | `tests/python/test_doc_citations.py` |
| `check-external-links.py` | The weekly `docs-links.yml` workflow, reporting dead external links in the README and the guides | `tests/python/test_external_links.py` |
| `check-installed-resources.js` | `make installed-resources` and `make pre-commit` | `tests/skill-resource-references.bats` |
| `check-skill-edit.sh` | The project Claude Code `PostToolUse` hook in `.claude/settings.json`, checking skill edits under `skills/` | `tests/check-skill-edit.bats` |
| `convert-plugin.js` | Codex conversion entry point for `install-codex.sh`, the `setup` checkout instructions, and CI | `tests/convert-plugin.bats` |
| `coverage-gate.py` | The `make coverage` targets, which check the coverage inventory and per-file floors | `tests/python/test_coverage_gate.py` |
| `generate-component-reference.py` | Contributors regenerating `docs/component-catalog.json` after component changes | `tests/lint-skill-contracts-readme.bats` |
| `generate-frontmatter-manifest.py` | `make skill-contracts`, contributors regenerating `docs/frontmatter-manifest.json` after frontmatter changes, and the converter when that manifest is missing or stale | `tests/python/test_component_metadata.py` |
| `generate-protected-artifacts.py` | `make skill-contracts` and contributors updating protected patterns in `shared/workflow-artifacts/references/workflow-artifacts.json` | `tests/python/test_generate_protected_artifacts.py` |
| `install-codex.sh` | Codex checkout installs and the installer CI workflow | `tests/convert-plugin.bats` |
| `lint-skill-contracts.py` | `make skill-contracts` and `make lint`; implementation in `lint_skill_contracts/` | `tests/python/test_lint_skill_contracts.py` |
| `probe-cold-reader-isolation.js` | On-demand live check of the `cold-reader` agent | `tests/node/probe-cold-reader-isolation.test.js` |
| `release.py` | The release workflow ([release guide](../RELEASE.md)) | `tests/release.bats` |
| `run-skillspector.sh` | `make skill-security`, `make skill-security-changed`, and the semantic variants | `tests/skillspector-runner.bats` |
| `skill-eval-compare.js` | `make skill-eval-compare` | `tests/node/skill-eval-compare.test.js` |
| `summarize-semantic-scan.py` | The semantic SkillSpector CI workflow | `tests/python/test_summarize_semantic_scan.py` |
| `synced-contracts.yaml` | Data, not code: the contract registry read by `lint-skill-contracts.py` and `generate-component-reference.py` | `tests/lint-skill-contracts-registry.bats` |

## Subfolders

| Folder | Kind | Guide |
| --- | --- | --- |
| `convert-plugin/` | Maintainer: the Codex converter behind `convert-plugin.js` | [README](convert-plugin/README.md) |
| `dev-server/` | Runtime: shared dev-server detection for browser and visual workflows | [README](dev-server/README.md) |
| `git-rewrite/` | Runtime: `stack-publication.py` freezes stack leases before a rewrite and publishes the stack atomically; `sources.yaml` records its external sources | none |
| `lib/` | Runtime: shell, Python, and Node helpers that other scripts source or import | [README](lib/README.md) |
| `lint_skill_contracts/` | Maintainer: the skill-contract linter package | [README](lint_skill_contracts/README.md) |
| `schemas/` | Maintainer: the contract schema in `skill-contracts.json`, loaded for the converter by `skill-contracts.js` and read by the linter | none |
| `siw-issue-reservation/` | Runtime: POSIX shell modules sourced by `siw-issue-reservation.sh` | [Code map](../docs/code-map.md#where-to-start) |

The reservation helper loads `siw-issue-reservation/inputs.sh` for validation and owner tokens, `siw-issue-reservation/hashes.sh` for SHA-256, `siw-issue-reservation/claims.sh` for ownership and locks, and `siw-issue-reservation/reservations.sh` for issue IDs. It uses `siw-issue-reservation/publication-state.sh` for state and baselines and `siw-issue-reservation/receipts.sh` for publication evidence.

## Adding a Script

Name a command with hyphens, such as `pr-watch.py`, and a module that other Python files import with underscores, such as `plan_text.py`, because Python cannot import a name with a hyphen. A command that other files also import needs underscores too, so an underscore name alone does not rule out an entry point: look for `if __name__ == "__main__"` or for the row in the tables above.

1. Give the file coverage. A JavaScript or Python file that a unit test loads needs no registration: `make coverage` measures every such source it finds and fails while one is missing from the native coverage report. When that report cannot include the file, list it in the coverage inventory, [`config/coverage-production-sources.json`](../config/coverage-production-sources.json), under that language's `contract_only`, and add a top-level Bats suite that runs it. A shell script needs such a suite too, but no entry. The [development guide](../docs/development.md) describes how the check finds the suite and what to do when it cannot.
2. For a runtime helper, add a file entry to [`convert-plugin/codex-runtime.json`](convert-plugin/codex-runtime.json). Set `"executable": true` for a script that callers run directly. A single directory entry covers its files, so add individual files only outside listed directories. Update the manifest when moving or deleting a listed source. A missing source fails the build.
3. In shipped JavaScript, require only Node core modules and files inside the plugin: the converted plugin installs no npm dependencies.
4. `make lint` type-checks every JavaScript file and applies the type-aware ESLint rules in [`eslint.config.mjs`](../eslint.config.mjs). Do not add a new file to the `exclude` list in [`jsconfig.json`](../jsconfig.json); that list is for browser assets, which have their own type-check pass, and eval fixtures.

Then add a row to the matching table above, and name the `${CLAUDE_PLUGIN_ROOT}/scripts/...` path in the body of every `SKILL.md` that runs it. Check that `make -C trackbed suites-for FILE=<path>` lists the script's suites, and follow the [selection rules](../docs/development.md#running-tests) when one is missing. The [code map](../docs/code-map.md#where-to-start) needs a row only when the script opens a new area or needs a check that is not a test suite.
