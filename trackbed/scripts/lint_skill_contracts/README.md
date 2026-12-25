# Skill Contract Linter

This package implements the registry-driven checks behind
[`../lint-skill-contracts.py`](../lint-skill-contracts.py). This directory owns the parsing,
validation, synchronization, and reporting behavior.

The package's top-level module exports only `main`. Other consumers, including
[`../generate-component-reference.py`](../generate-component-reference.py) and
the tests, import from the module that owns each name. Modules in the package
import each other relatively. The frontmatter checks share the installed decoder
in [`../lib/skill_frontmatter.py`](../lib/skill_frontmatter.py).

## Responsibility Map

| Area | Owning modules | Start here when |
| --- | --- | --- |
| CLI entry point | `../lint-skill-contracts.py`, `__init__.py` | The script cannot load the package or reach `main`. |
| CLI and reporting | `cli.py` | Arguments, exit status, warning output, or failure output is wrong. |
| Warning comparison | `warning_comparison.py` | Snapshot loading, matching or regression counts are wrong. |
| Shared parsing and paths | `frontmatter.py`, `markdown.py`, `strings.py`, `io.py` | Frontmatter values, Markdown table cells, normalized strings, resolved paths, skill discovery, or registry JSON loading are wrong. |
| Invocable names | `naming.py` | The `trackbed` plugin namespace or a qualified `trackbed:<name>` skill or agent name is wrong. |
| Contract schema | `schema.py` | Schema loading, fallback behavior, required frontmatter fields, or source-manifest fields are wrong. |
| Check orchestration | `checks/__init__.py`, `checks/types.py`, `checks/registry.py`, `registry_types.py` | Check ordering, shared context, the registry's static type, or failure and warning aggregation is wrong. |
| Text and file contracts | `checks/basic.py` | Synced text, inventory, heading order, file identity, or required-file checks are wrong. |
| Workflow guidance contracts | `checks/base_diff_scope.py`, `checks/epilogue.py`, `checks/ui_relevance.py` | Base-diff guidance, forbidden skill epilogue sections, or UI-relevance rules and fixtures are wrong. |
| Manifest, provenance, hook, and mechanical contracts | `checks/marker_manifest.py`, `checks/source_provenance.py`, `checks/hooks_json.py`, `checks/mechanical.py` | Source manifests, copied-source licensing or immutable origin metadata, forbidden source snapshots, hook registration, frontmatter, naming, `SKILL.md` line budgets, or the instruction character budget are wrong. |
| Suite references | `checks/suite_references.py`, called from `checks/mechanical.py`; the scan lives in `skill_suites.py` | Derived suite coverage misses or misattributes a skill, or a `skill_contract_exceptions` entry is malformed, stale, or redundant. |
| Script suites | `script_suites.py`, used by [`../coverage-gate.py`](../coverage-gate.py) and [`../changed-tests.py`](../changed-tests.py) | The coverage check misses a Bats suite that runs a script, or accepts one that only mentions it. |
| Source loads | `source_loads.py`, used by [`../changed-tests.py`](../changed-tests.py) | `suites-for` or `test-changed` misses a script that uses a shared library, or a unit suite that loads a source. |
| Routing distinctness | `checks/routing_distinctness.py` | Skill descriptions overlap too closely for auto-invocation routing, a recorded routing boundary is stale, removable, or missing its positive clause, or the nearest-pair burndown is wrong. |
| Invocation graph | `checks/invocation_graph.py` | A skill hands off to a model-disabled skill, tells users to run a hidden skill, or an invocation-graph allowlist entry is stale or malformed. |
| Shell block baseline | `checks/shell_blocks.py`, `../../config/shell-block-baseline.json` | A skill or shared Markdown file gains a fence tagged `bash`, `sh`, `shell`, or `zsh`, the per-file count is wrong, or the baseline needs lowering after blocks move into helper scripts. |
| Decision reviews | `checks/decision_reviews.py` | A proposed decision record is past its `Decision review` date, or the date cannot be read. |
| Import boundaries | `checks/import_boundaries.py` | A skill's Python, Bash, or Node script loads code from another skill or from outside the shared library. |
| Function docs | `checks/function_docs.py` | A production Python function of 60 lines or more has no docstring. |
| File sizes | `checks/file_sizes.py`, called from `checks/mechanical.py` | A source or test file passes its size limit, or a `file_line_budgets` entry in the registry is malformed or stale. |
| README synchronization | `readme.py`, `readme_summaries.py`, `checks/readme_sync.py` | Skill, agent, or hook reference rows drift from their source metadata, a skill or agent has no `trackbed-summary` or one that is too long, or generated component-reference output is wrong. |
| README prose | `checks/readme_prose.py` | The long-paragraph burndown misses or misreports a README paragraph or list item. |
| Compact component catalog | `catalog.py`, `checks/component_catalog.py` | The generated JSON component index drifts, omits a component, or emits a path that does not exist. |

The ordered runtime boundary is `checks/registry.py`. New checks belong in a
focused check module and must be registered there; a check that reads a new
registry section also adds its key to `Registry` in `registry_types.py`. Keep
generic parsing in the shared helpers, and keep CLI presentation in `cli.py`.

`LintContext.registry` is the `Registry` TypedDict from `registry_types.py`.
Functions that take the registry directly annotate it, and check modules get it
typed through `LintContext`. Both commands use `io.load_registry`, which checks
the outer JSON object. Each section is typed as `object` until its reader
checks the shape. The README sync readers report a malformed setting as a
failure and skip that sync; the catalog generator reads its source paths
through the same helpers. The separate `.schema` field is the `ContractSchema`
TypedDict from `schema.py`, whose sections stay `object` until the readers in
that module narrow them.

In `checks/basic.py`, text-contract normalization yields
immutable `TextContract` and `TextContractInventory` records from `checks/types.py`.
Execution consumes their typed fields and tuple paths. Normalization retains
valid members of malformed path lists and yields one group at a time to preserve
validation and execution diagnostic order. Non-string normalizers retain the
default whitespace behavior. Inventory discovery and text reads share one
invocation-local cache.

## Investigation Paths

- A skill-frontmatter diagnostic starts in `checks/mechanical.py`, then follows
  parsing into `frontmatter.py` and field definitions into `schema.py`.
- A README row mismatch starts in `checks/readme_sync.py`, then follows
  comparison and rendering into `readme.py`. Each component kind (skills,
  agents, hooks) is one `ComponentSync`, built from its registry section by
  `skill_component_sync`, `agent_component_sync`, or `hook_component_sync`.
  `check` reports missing, extra, and mismatched rows; `render` regenerates the
  agent and hook tables whole and reuses the missing-row and extra-row checks
  before rewriting skill rows in place. The write-capable consumer is
  [`../generate-component-reference.py`](../generate-component-reference.py).
- A component catalog mismatch starts in `checks/component_catalog.py`, then
  follows rendering into `catalog.py`. The README and catalog readers share
  the skill source directory lookup and default in `readme.py`. The README
  checks report component source problems, and the catalog check reports that
  generation is blocked.
- Missing, duplicated, or reordered diagnostics start in `checks/registry.py`
  and `checks/types.py`; only final terminal formatting belongs in `cli.py`.
- A wrong value in the frontmatter manifest the Codex converter reads starts in
  `frontmatter_values` in `../lib/skill_frontmatter.py`. The write-capable consumer is
  [`../generate-frontmatter-manifest.py`](../generate-frontmatter-manifest.py).

## Tests and Commands

The focused Python suite covers parsing helpers, schema-backed frontmatter
behavior, check registration and aggregation, representative specialized
checks, README helpers, and the CLI entry point:

```bash
make -C trackbed test-python-file PYTHON_TEST_FILE=tests/python/test_lint_skill_contracts.py
```

The Bats suite exercises the CLI against the live registry and integration
fixtures for text, file, hook, manifest, mechanical, and README synchronization
contracts:

```bash
make -C trackbed test-skill-contracts
```

Run the linter itself when changing
[`../synced-contracts.yaml`](../synced-contracts.yaml), the shared
[`../schemas/skill-contracts.json`](../schemas/skill-contracts.json), or a
registered source:

```bash
python3 trackbed/scripts/lint-skill-contracts.py
```

Full runs compare all qualifying warnings with the reviewed
[warning snapshot](../../config/contract-warning-baseline.json). They list only
the new and worsened ones and count the rest. `--all-warnings` lists every
warning. The comparison uses line counts, character counts, shell block counts,
and routing scores by rule and subject. README paragraphs match by length within
a file because line numbers shift. Other messages match verbatim.

A missing or invalid snapshot disables the comparison, so the run lists every
warning. When a check fails it may have skipped inputs, so a failed run does not
count resolved warnings. Single-skill runs skip the comparison.

The snapshot is a sorted JSON array of warning messages without the
`::warning::` prefix. Update entries only after reviewing the change in debt.
The snapshot has no effect on rule thresholds, file allowances, or exit status.

A file budget in `file_line_budgets` can fail the run. Its `baseline` records the
length a reviewer accepted for each large file, and a file that grows more than
`growth_allowance` lines past it fails. Split the file, or raise its baseline and
say in the Pull Request why the file should stay whole.

`--skill <path>` runs only the per-file `SKILL.md` checks from
`checks/mechanical.py` (frontmatter fields and types, description length, line
budget) and prints no burndown warnings. The project Claude Code hook
(`../check-skill-edit.sh`) uses it after each `SKILL.md` edit because the full
run is too slow for an edit loop.

Test sources:

- [`../../tests/python/test_lint_skill_contracts.py`](../../tests/python/test_lint_skill_contracts.py)
- [`../../tests/python/test_lint_skill_contract_inputs.py`](../../tests/python/test_lint_skill_contract_inputs.py)
- [`../../tests/python/test_lint_routing_distinctness.py`](../../tests/python/test_lint_routing_distinctness.py)
- [`../../tests/python/test_lint_invocation_graph.py`](../../tests/python/test_lint_invocation_graph.py)
- [`../../tests/python/test_lint_shell_blocks.py`](../../tests/python/test_lint_shell_blocks.py)
- [`../../tests/python/test_lint_decision_reviews.py`](../../tests/python/test_lint_decision_reviews.py)
- [`../../tests/python/test_lint_import_boundaries.py`](../../tests/python/test_lint_import_boundaries.py)
- [`../../tests/python/test_lint_function_docs.py`](../../tests/python/test_lint_function_docs.py)
- [`../../tests/lint-skill-contracts-mechanical.bats`](../../tests/lint-skill-contracts-mechanical.bats)
- [`../../tests/lint-skill-contracts-readme.bats`](../../tests/lint-skill-contracts-readme.bats)
- [`../../tests/lint-skill-contracts-registry.bats`](../../tests/lint-skill-contracts-registry.bats)
- [`../../tests/lint-skill-contracts-repository.bats`](../../tests/lint-skill-contracts-repository.bats)
- [`../../tests/lint-skill-contracts-routing.bats`](../../tests/lint-skill-contracts-routing.bats)
- [`../../tests/lint-skill-contracts-text.bats`](../../tests/lint-skill-contracts-text.bats)
