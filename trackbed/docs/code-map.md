# Code Map

Use this map to choose the first files to read, and `suites-for` to find the tests of a file.

## Find the Tests

```bash
make -C trackbed suites-for FILE=<path>
make -C trackbed test-changed
```

`suites-for` prints the suites that cover one file, with the rule that selected each. `test-changed` runs the suites for every file changed on your branch or in your working tree, and lists the files it could not map. The rules are in [development.md](development.md#running-tests). When a suite is missing, fix the lookup there instead of listing the suite in this map.

Neither command runs the linters, the generated-file checks, or anything that needs the network or spends model usage. The [table below](#where-to-start) names those by area. Afterwards, use `make -C trackbed test-smoke` for representative feedback, `pr-verify` for Pull Request gates, or `verify` for release candidates. The full command list lives in [development.md](development.md#running-the-tests) and the [Makefile](../Makefile).

## Test Entry Points

Paths passed through Make file variables are relative to `trackbed/`.

| Scope | Complete suite | Focused file |
| --- | --- | --- |
| Node | `make -C trackbed test-node` | `make -C trackbed test-node-file NODE_TEST_FILE=tests/node/<file>.test.js` |
| Python | `make -C trackbed test-python` | `make -C trackbed test-python-file PYTHON_TEST_FILE=tests/python/test_<name>.py` |
| Bats | `make -C trackbed test-bats` | `make -C trackbed test-bats-file BATS_TEST_FILE=tests/<name>.bats` |
| Converter | `make -C trackbed test-convert` (Node converter contracts plus Bats CLI smoke) | `make -C trackbed test-node-file NODE_TEST_FILE=tests/node/converter-core.test.js` (also `converter-build.test.js`, `converter-integration.test.js`, `codex-cli.test.js`, or `codex-hook-compat.test.js`) or `make -C trackbed test-bats-file BATS_TEST_FILE=tests/convert-plugin.bats` |

## Where to Start

Paths are relative to the repository root. The last column lists only what `suites-for` does not: checks that are not test suites, and suites that read a whole folder, or loop over one, which the lookup cannot tie to one file.

| Area | Start with | Also run |
| --- | --- | --- |
| Skills | `trackbed/skills/*/SKILL.md`, then the `references/`, `assets/`, and `scripts/` files it names | `make -C trackbed test-skill-contracts`, `make -C trackbed skill-security-changed`, and `make -C trackbed test-convert` when the change affects conversion |
| Agents | `trackbed/agents/*.md` | `python3 trackbed/scripts/lint-skill-contracts.py`, `make -C trackbed test-convert`, and `bats trackbed/tests/review-shared-tree.bats trackbed/tests/cold-reader-guidance.bats`, which loop over the agent files |
| Shared skill resources | `trackbed/shared/` and the helpers in `trackbed/scripts/` that skills name through `${CLAUDE_PLUGIN_ROOT}` | `make -C trackbed installed-resources`, `make -C trackbed test-convert` |
| Shared script library | `trackbed/scripts/lib/README.md` says what each helper owns and how to import it | `make -C trackbed test-python38-compatibility` for `shell_segments.py`, `host_wrappers.py`, and `transcripts.py` |
| Shared workflow and findings contracts | `trackbed/shared/implementation/`, `trackbed/shared/findings/`, `trackbed/shared/git/`, `trackbed/shared/pr-review/` | — |
| Hooks | `trackbed/hooks/hooks.json`, `trackbed/hooks/lib/README.md`; the handlers are in `trackbed/hooks/lib/hook_runtime/` | `make -C trackbed test-convert`; `make -C trackbed test-python38-compatibility` for the hook runtime |
| Git command safety parsing | `trackbed/hooks/lib/command_safety/`, called from `trackbed/hooks/lib/hook_runtime/block_rm_rf.py` and `trackbed/hooks/lib/hook_runtime/confirm_review_responses.py` | — |
| Codex converter | `trackbed/scripts/convert-plugin/README.md`, `trackbed/scripts/convert-plugin.js`, `trackbed/scripts/install-codex.sh` | `make -C trackbed test-convert` |
| Generated frontmatter manifest | `trackbed/scripts/generate-frontmatter-manifest.py`, `trackbed/docs/frontmatter-manifest.json` | `python3 trackbed/scripts/generate-frontmatter-manifest.py --check` |
| Generated component reference | `trackbed/scripts/generate-component-reference.py`, `trackbed/scripts/lint_skill_contracts/readme.py`, `trackbed/scripts/lint_skill_contracts/catalog.py`, and `trackbed-summary` in each skill's and agent's frontmatter | `python3 trackbed/scripts/generate-component-reference.py --check` |
| Workflow artifact catalog and protected report names | `trackbed/shared/workflow-artifacts/references/workflow-artifacts.json`, `trackbed/scripts/generate-protected-artifacts.py`, which writes `trackbed/hooks/confirm-review-artifacts.txt` | `python3 trackbed/scripts/generate-protected-artifacts.py --check` |
| Skill contract linting | `trackbed/scripts/lint_skill_contracts/README.md` maps each check to its module | `make -C trackbed test-skill-contracts`, `python3 trackbed/scripts/lint-skill-contracts.py` |
| Contract configuration and schemas | `trackbed/scripts/synced-contracts.yaml`, `trackbed/scripts/schemas/skill-contracts.json`, `trackbed/config/coverage-production-sources.json` | `make -C trackbed test-skill-contracts`, `make -C trackbed coverage` |
| Changed-file test selection | `trackbed/scripts/changed-tests.py`, `trackbed/scripts/lint_skill_contracts/skill_suites.py`, `trackbed/scripts/lint_skill_contracts/source_loads.py` | — |
| Setup and installation discovery | `trackbed/skills/setup/scripts/check-environment.sh`, `trackbed/docs/usage/setup.md`, `trackbed/scripts/lib/trackbed-paths.sh` | — |
| Project skill-edit and session-start hooks | `.claude/settings.json`, `trackbed/scripts/check-skill-edit.sh`, `trackbed/scripts/bootstrap-dev.sh` (the `--session-note` mode), `check_single_skill` in `trackbed/scripts/lint_skill_contracts/checks/mechanical.py` (the `--skill` mode) | — |
| Local maintenance skills | `.agents/skills/`, `.claude/skills/` discovery symlinks | `make -C trackbed test-python`, which includes their tests |
| Review convergence | `trackbed/skills/pr:review-convergence/references/review-convergence.md` and its Policy Files table; the run state is in `trackbed/skills/pr:review-convergence/scripts/convergence-state.py` | — |
| Archive classification, provenance and scope | `trackbed/scripts/plan_archive.py`, `trackbed/scripts/validate-archive-scope.py`, `trackbed/shared/implementation/references/archive-validation.md` | — |
| Final reports and decision requests | `trackbed/shared/implementation/references/final-report.md`, `trackbed/shared/implementation/references/decision-request.md`, then Step 5 of `trackbed/skills/linear:issue-to-pr/SKILL.md` and Step 7 of `trackbed/skills/code:plan-to-pr/SKILL.md` | — |
| Pull Request shipping | `trackbed/shared/implementation/references/pr-shipping-contract.md`, `trackbed/skills/linear:issue-to-pr/references/shipping-contract.md`; the publish guard is `trackbed/scripts/pr-publish-guard.py`, and Step 2 of `trackbed/skills/pr:fix-ci/SKILL.md` handles base drift | — |
| Issue-to-PR and PR create preflights | `trackbed/skills/linear:issue-to-pr/scripts/preflight.py`, `trackbed/skills/pr:create/scripts/pr-create-preflight.py`, and their shared `trackbed/scripts/lib/command_gates.py` | — |
| Pull Request artifacts and screenshot evidence | `trackbed/scripts/pr-artifacts.py`, `trackbed/scripts/pr-evidence.py`, `trackbed/scripts/lib/pr_staging.py` | — |
| GitHub review re-review scope, stacks, and automatic posting | `trackbed/skills/pr:github-review/scripts/`, `trackbed/skills/pr:github-review/references/delta-review.md`, `trackbed/skills/pr:github-review/references/stack-mode.md`, `trackbed/skills/pr:github-review/references/auto-mode.md` | — |
| Posting finished reviews from the review queue | `trackbed/skills/pr:review-queue/references/post-finished-reviews.md`, `trackbed/skills/pr:review-queue/scripts/finished-reviews.py`, `trackbed/skills/pr:github-review/scripts/save-prepared-review.py`, and their shared `trackbed/scripts/lib/prepared_review.py` and `trackbed/scripts/lib/github_review.py` | — |
| CI checks and review threads | `trackbed/scripts/lib/pr_checks.py`, `trackbed/scripts/lib/review_threads.py`; the watcher is `trackbed/scripts/pr-watch.py`, described in `trackbed/shared/git/references/pr-watch.md` | — |
| Conductor workspace board (`trackbed:conductor:showtime`) | `trackbed/skills/conductor:showtime/scripts/showtime.py`, `trackbed/skills/conductor:showtime/references/` | — |
| PR risk triage signals | `trackbed/scripts/risk-signals.py`, `trackbed/skills/pr:triage-risk/references/signals.md` | — |
| Base, stack, and branch-role helpers | `trackbed/scripts/resolve-base.sh`, `trackbed/scripts/resolve-stack-context.py`, `trackbed/scripts/resolve-branch-roles.sh`, `trackbed/shared/git/references/stack-operations.md` | — |
| History rewrites and leases | `trackbed/shared/git/references/stack-rewrite-safety.md`, `trackbed/scripts/git-rewrite/stack-publication.py`, `trackbed/skills/pr:fix-ci/scripts/rewrite.py`, `trackbed/skills/git:recreate-commits/scripts/recreate.sh` | — |
| SIW issue-ID reservation and publication lock | `trackbed/scripts/siw-issue-reservation.sh` (CLI and protocol), `trackbed/shared/siw/references/issue-publication.md` (shared sequence), `trackbed/skills/siw:generate-phases/references/publication-recovery.md` (batch and replacement rules), `trackbed/skills/workflow:cleanup-artifacts/references/siw-mode.md` (retirement) | `make -C trackbed test-convert`, `make -C trackbed test-skill-contracts` |
| Review execution, evidence rules, and closeout | `trackbed/skills/pr:code-review/references/execution-contract.md`, `trackbed/skills/pr:code-review/references/review-discipline.md`, `trackbed/skills/pr:code-review/references/closeout-loop.md` | — |
| Review documented-rule sources and `REVIEW.md` policy | `trackbed/skills/pr:convention-review/SKILL.md` Step 3, `trackbed/skills/pr:convention-review/references/baseline-mining.md` Tier 1, `trackbed/skills/pr:code-review/SKILL.md` Steps 7 and 11 | — |
| Review working tree and verification reuse | `trackbed/shared/pr-review/references/shared-working-tree.md`, `trackbed/scripts/review-tree-fingerprint.sh`, `trackbed/scripts/worktree-tree-id.sh`, `trackbed/skills/verify:run/references/completion-claims.md` | — |
| Subagent models | `trackbed/shared/pr-review/references/model-selection.md` | — |
| Report directory | `trackbed/scripts/report-dir.sh`, `trackbed/shared/findings/references/findings-intake.md` | — |
| Outsider-reader isolation | `trackbed/shared/agents/references/cold-reader.md`, `trackbed/agents/cold-reader.md` | Live check, which spends model usage: `node trackbed/scripts/probe-cold-reader-isolation.js` |
| Linear agent-readiness contract | `trackbed/shared/linear/references/agent-readiness.md`, `trackbed/skills/linear:issue-define/references/agent-ready-drafts.md` | — |
| Linear MCP tool names (older and newer catalogs) | `trackbed/shared/linear/references/mcp-operations.md`, `trackbed/skills/siw:transfer-to-linear/references/linear-mapping.md` | — |
| Ranked codebase audits and implicit state machines | `trackbed/skills/code:refactor-opportunities/`; the outline and import graph come from `trackbed/scripts/code-outline.py` | — |
| Shared debugging and writing methods | `trackbed/shared/debug/`, `trackbed/shared/writing/` | — |
| Session transcripts and Codex log formats | `trackbed/scripts/lib/transcripts.py`, `trackbed/scripts/lib/codex_events.py`, `trackbed/skills/session:automate-repeats/scripts/`, `trackbed/skills/code:audit-practice/scripts/session-signals.py` | `make -C trackbed test-python38-compatibility` |
| Investigation planning (`trackbed:workflow:plan-investigations`) | `trackbed/skills/workflow:plan-investigations/references/investigations.json`, which repeats the arguments and report file of each skill it names; `trackbed/skills/workflow:plan-investigations/scripts/` | — |
| Sustained runs (`trackbed:workflow:sustain-work`) | `trackbed/skills/workflow:sustain-work/scripts/run.py` writes the ledger, `trackbed/scripts/lib/sustained_run.py` holds the clock, and `trackbed/hooks/lib/hook_runtime/sustained_run.py` blocks early stops | `make -C trackbed test-python38-compatibility` |
| Skill usage stats | `trackbed/hooks/lib/hook_runtime/skill_usage_stats.py` records; `trackbed/scripts/skill-usage.js` reports; both read `trackbed/scripts/lib/skill-name-spellings.json` | `make -C trackbed test-python38-compatibility` |
| Visual reports (`--visual`) | `trackbed/scripts/visual-report.py`, `trackbed/shared/visual/references/visual-report.md`, `trackbed/shared/visual/assets/` | `make -C trackbed lint-js` |
| Decision documents (`trackbed:visual:decisions`) | `trackbed/skills/visual:decisions/scripts/build-decisions.py`, `trackbed/skills/visual:decisions/assets/decisions.js` | `make -C trackbed lint-js`; in a browser, build `trackbed/skills/visual:decisions/assets/example/content.json` and open the page |
| Interview browser rounds (`--ui`) | `trackbed/skills/discovery:interview/scripts/interview-ui.py`, `trackbed/skills/discovery:interview/references/ui-mode.md` | `make -C trackbed lint-js` |
| Dev-server detection | `trackbed/scripts/dev-server/README.md` | — |
| Test runners and Bats assertions | `trackbed/tests/run-tests.sh`, `trackbed/tests/run_python_tests.py`, `trackbed/tests/test_helper/check_bats_assertions.py` | `make -C trackbed check-bats-assertions`; CI runs Linux Bash, macOS Bash 3.2, and modern macOS Bash |
| Static checks | `trackbed/jsconfig.json`, `trackbed/eslint.config.mjs`, `trackbed/mypy.ini` for the files in the coverage inventory, `trackbed/mypy-tests.ini` for tests and helpers | `make -C trackbed lint-js`, `make -C trackbed typecheck-python` |
| Required CI | `.github/workflows/tests.yml`, `.github/workflows/site.yml`, `trackbed/Makefile` | — |
| Release and changelog | `trackbed/RELEASE.md`, `trackbed/scripts/release.py`, `trackbed/scripts/changelog.py` | — |
| Hook invocation benchmark | `trackbed/scripts/benchmark-hook-overhead.sh` | — |
| SkillSpector | `trackbed/scripts/run-skillspector.sh`, `trackbed/config/skillspector-accepted-findings.json`; the LLM scan after merge is `.github/workflows/skill-security-semantic.yml` | `make -C trackbed skill-security-changed` |
| Evals | `trackbed/evals/README.md` lists every suite with its purpose, command, and cost | `make -C trackbed test-skill-review-eval` and `make -C trackbed test-skill-review-live-eval` run offline and need no credentials. `make -C trackbed skill-eval-compare SUITE=<suite>` spends model usage. `make -C trackbed skill-footprint` measures instruction size offline |
| Public docs and conventions | `README.md`, `CONTRIBUTING.md`, `AGENTS.md`, `trackbed/docs/` | `make -C trackbed test-bats-file BATS_TEST_FILE=tests/repository-instructions.bats`, `python3 trackbed/scripts/lint-skill-contracts.py`, `python3 trackbed/scripts/check-doc-citations.py`, and `git diff --check`. `python3 trackbed/scripts/check-external-links.py` needs the network |
| Documentation site | `site/README.md`, `site/scripts/lib/config.mjs`; it renders the README, the guides, and `trackbed/docs/usage/` | After [site setup](../../CONTRIBUTING.md#documentation-site), run `npm --prefix site run typecheck`, `npm --prefix site test`, then `npm --prefix site run build` to validate rendering and internal links |
| Documentation site deployment | `.github/workflows/deploy-docs-site.yml`, the `deploy-docs` job in `.github/workflows/release-tag.yml`, `site/vercel.json` | `actionlint .github/workflows/deploy-docs-site.yml .github/workflows/release-tag.yml` |

## Skill Contract Lookup

From the repository root, list the suites that cover a skill by passing its `SKILL.md`, or any other file in its directory:

```bash
python3 trackbed/scripts/lint_skill_contracts/skill_suites.py trackbed/skills/pr:create/SKILL.md
```

The linter uses this lookup to check that every skill has a covering suite. `suites-for` starts from it and adds the unit suites that run the skill's scripts and assets. Run a returned suite through its [entry point](#test-entry-points), without the leading `trackbed/`.

The lookup scans Bats and Python suites for skill directory references. It recognizes literal `skills/<name>/` paths and Python quoted path joins such as `root / "skills" / "<name>"`. Adding or removing a direct read updates the lookup automatically. Broad wildcard checks across every skill do not count.

Record what the scan gets wrong in `skill_contract_exceptions` in `trackbed/config/coverage-production-sources.json`, as `{suite, skills, kind, reason}` with a non-empty reason. Use `kind: incidental` when the suite names a skill path without covering the skill, such as an asserted hook output; the lookup drops it. Use `kind: indirect` for coverage the scan cannot see, such as a path the suite builds at run time or a registry the suite checks for the skill; the lookup adds it. The linter fails an incidental exception whose suite no longer names the skill and an indirect exception the scan already finds. It cannot tell when an indirect suite stops reading the skill, so update those entries with the suite.

No lookup result means the skill is still listed under `skill_contract_coverage.mechanical_only` in `trackbed/scripts/synced-contracts.yaml`. The linter warns for that reviewed debt and fails when a skill has neither a covering suite nor a burndown entry.

## Common Investigation Paths

When a skill behaves incorrectly, start with its `SKILL.md`, then load only the files it references: its own skill directory and any plugin-level `trackbed/shared/` or `trackbed/scripts/` paths its `SKILL.md` names. Check `trackbed/scripts/lint-skill-contracts.py` if the issue is frontmatter, naming, description length, platform filtering, or self-contained resource policy.

When a hook blocks or misses a command, inspect the hook script, then the shared helpers under `trackbed/hooks/lib/` (see `trackbed/hooks/lib/README.md` for the helper responsibility map). `run_hook.py` dispatches to the safety handler, which calls the parser directly; the parser for complex shell and git command shapes lives in `trackbed/hooks/lib/command_safety/`, one module per policy mode over shared syntax, vocabulary, prefix, and lexer layers.

For skill usage report and scan output, degraded-input diagnostics, and strict mode, see [hooks.md](hooks.md#skill-usage-stats).

When Codex output is wrong, read `trackbed/scripts/convert-plugin.js` first, then follow the boundary in `trackbed/scripts/convert-plugin/README.md`: loader, transformer, plugin builder, and Codex CLI registration.

When browser or visual skills cannot find an app, read `trackbed/scripts/dev-server/README.md`, the relevant shell detector, and the skill-local reference that calls it.
