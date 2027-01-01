# Repository Architecture

This repository packages a personal workflow plugin for Claude Code and includes a Codex conversion path. The root [README.md](../../README.md) is the canonical entry point for user-facing documentation, and `trackbed/docs/` holds the deep usage guides it links; this file is a short map for maintainers and agents. Paths in code spans start at the repository root.

## Top-Level Shape

- `trackbed/` is the plugin source. Its `trackbed/.claude-plugin/plugin.json` is the installable plugin manifest.
- `.claude-plugin/marketplace.json` is the root marketplace entry that points at `trackbed/`.
- `README.md` documents install, requirements, short workflow guides, configuration, the skill, agent, and hook reference, testing entry points, and releases. Deep usage reference lives in linked guides such as `trackbed/docs/review.md`, `trackbed/docs/shipping.md`, `trackbed/docs/siw.md`, and `trackbed/docs/hooks.md`.
- `AGENTS.md` records local contribution conventions; `CLAUDE.md` imports it for Claude Code.
- `.agents/skills/` contains repository-maintenance skills that are not shipped as part of the public plugin.
- `site/` builds the documentation site. It renders README sections, the user-facing guides, and one page per skill and agent from their sources and the usage guides in `trackbed/docs/usage/`, holds no page content of its own, and sits outside `trackbed/` so it is never installed with the plugin. See its [README](../../site/README.md).

## Plugin Subsystems

The [code map](code-map.md) names the first files to read in each area and the checks it needs besides its test suites.

| Subsystem | Main files | Responsibility |
| --- | --- | --- |
| Skills | `trackbed/skills/*/SKILL.md`, `trackbed/skills/*/references/`, `trackbed/skills/*/assets/`, `trackbed/skills/*/scripts/`, `trackbed/shared/<topic>/` | User-invocable and background workflows. Skills carry their runtime policy inside their own directory or in plugin-level `trackbed/shared/` references and assets used by more than one skill. |
| Agents | `trackbed/agents/*.md` | Specialized Claude Code subagents used by skills and PR review workflows. |
| Hooks | `trackbed/hooks/hooks.json`, `trackbed/hooks/*.sh`, `trackbed/hooks/lib/` | Claude Code lifecycle hooks for command safety, formatting, review confirmation, `--ship` Pull Request publication, usage stats, sustained runs, and update notices. |
| Shared scripts | `trackbed/scripts/*.sh`, `trackbed/scripts/*.py`, `trackbed/scripts/*.js`, `trackbed/scripts/lib/`, `trackbed/scripts/dev-server/` | Helpers shared by skills, hooks, release workflows, and browser-facing workflows, plus maintainer checks such as `check-doc-citations.py` and `probe-cold-reader-isolation.js`. The [scripts README](../scripts/README.md) marks which files ship and how to add one. |
| Codex converter | `trackbed/scripts/convert-plugin.js`, `trackbed/scripts/convert-plugin/` | Loads the Claude plugin, transforms components for Codex, and writes managed output under a Codex home. |
| Evals | `trackbed/evals/skill-review/`, `trackbed/evals/skillopt/`, `trackbed/evals/pr-generate-description/`, `trackbed/evals/decision-requests/`, `trackbed/evals/refactor-opportunities/`, `trackbed/evals/hooks-toggle/`, `trackbed/evals/skill-runs/`, `trackbed/evals/_lib/`, `trackbed/scripts/skill-eval-compare.js` | Deterministic fixture evals, optional live Claude SDK and OpenAI Responses adapters with per-provider sequential credit failover/checkpoints, and the local SkillOpt adapter for the `trackbed:skill:review` pilot. Skill-change evals are case folders that `trackbed/scripts/skill-eval-compare.js` runs through `claude plugin eval` on a base commit and on the working tree. The [eval index](../evals/README.md) lists every suite with its command and cost. |
| Review completion | `trackbed/skills/pr:code-review/scripts/review-execution.js`, `trackbed/evals/review-completion/` | Self-attested execution ledger, scope/report validation, and independently observed completion evaluations; consumed by review convergence. |
| Configuration and contracts | `trackbed/scripts/synced-contracts.yaml`, `trackbed/scripts/schemas/`, `trackbed/config/` | Registry-driven component contracts, shared converter/linter schema, coverage inventory, and scanner policy. The linter owns synchronization; the converter consumes the schema. |
| Local maintenance | `.agents/skills/`, `.claude/skills/` | Repository-only workflows and discovery symlinks; excluded from the shipped catalog and converted plugin. |
| Shared resources | `trackbed/shared/<topic>/{references,assets}/` | One installed copy of cross-skill workflow contracts, findings, review, audit, writing, and visual resources. Consuming skills name each resource path in their bodies. |
| Tests | `trackbed/tests/*.bats`, `trackbed/tests/node/`, `trackbed/tests/python/`, `trackbed/tests/test_helper/` | Bats integration suites plus focused Node and Python unit suites, converter contracts, eval harnesses, and skill guidance contracts. |

## Runtime Flow

Claude Code installs the plugin from `trackbed/`. Skills and agents are loaded from their directories, and hook events are wired through `trackbed/hooks/hooks.json`. The hook launchers start the Python runtime in `trackbed/hooks/lib/hook_runtime/`. It checks the toggle before loading the handler and owns state and config path lookup and input handling. Safety launchers use the Bash toggle helper when Python is missing.

Command-safety hooks share a fail-closed parser boundary: the Python runtime validates hook input and parser results, and `trackbed/hooks/lib/command_safety/` owns syntax analysis and policy modes. The `rm-rf` mode analyzes supported destructive shapes through depth 5 and blocks with its generic deletion reason when deeper analysis would be required. See the [hook helper library](../hooks/lib/README.md#git-command-parser-mode-contracts) for mode contracts and focused verification.

For Codex, `trackbed/scripts/convert-plugin.js` is the entry point. It loads the Claude plugin, reads component metadata from the generated frontmatter manifest, filters platform-specific skills, converts skills, commands, and agents, and describes one native Codex plugin package. The transformer supplies the Markdown rewrite, including the plugin cache path for `CLAUDE_PLUGIN_ROOT` references. `codex-plugin-builder.js` applies that rewrite as it writes the package into a marketplace tree. `install` builds the marketplace under the Codex home and registers and installs it through the Codex CLI (`codex-cli.js`). Codex owns the plugin cache, config tables, updates, and removal. See the [converter module map](../scripts/convert-plugin/README.md#module-map) for ownership and focused verification and the root [README](../../README.md#codex) for the public command reference.

Browser and visual workflows use the shared dev-server detector in `trackbed/scripts/dev-server/`. It resolves an already running local app; it does not start a server.

Shared runtime helpers belong to the main `CodexBundle`, independently of whether hook packaging is eligible. The transformer builds the directory and file metadata once, and the builder copies them into the plugin's `trackbed/scripts/` and `trackbed/hooks/` directories, so skills retain their helpers when hooks or hook controls are absent. The plugin-level `trackbed/shared/` directory travels the same way, and its Markdown receives the rewrite that skill-local references get.

How much independence skills and agents take at runtime is described in [agent-autonomy.md](agent-autonomy.md).

The live eval entry point `trackbed/evals/skill-review/run-live-eval.js` delegates to the existing runner's prediction-command boundary. `--provider` selects the Claude adapter, an isolated read-only SDK session, or the OpenAI adapter, a Responses API loop over the same read-only tools. Both stage only one reviewer and fixture, share the organization rotation in `live-predict.js`, and persist predictions before stdout. Each provider has its own credit pool, which advances only on confirmed depletion; ordinary errors stop or use bounded same-key retries, and no provider falls back to another. Checkpoints and reports stay under `.context/claude-evals/` or `.context/openai-evals/`. A separate trusted-main scheduled/manual workflow restores validated checkpoint artifacts; no live credentials or paid calls enter the default PR checks. See the [decision](decisions/2026-10-24-sequential-credit-evals.md).

## State and Generated Output

- Hook toggle state defaults to `${XDG_STATE_HOME:-$HOME/.local/state}/trackbed/hook-state.json`.
- Skill usage events default to `${XDG_STATE_HOME:-$HOME/.local/state}/trackbed/skill-usage.jsonl`.
- Tool-check state defaults to `${XDG_STATE_HOME:-$HOME/.local/state}/trackbed/tool-check.json`; see [hooks.md](hooks.md#tool-check).
- Update-check state defaults to `${XDG_STATE_HOME:-$HOME/.local/state}/trackbed/update-check.json`; see [hooks.md](hooks.md#update-check).
- Codex conversion writes a generated marketplace under `<codex-home>/.trackbed-plugin-marketplaces/`; Codex copies the plugin into `<codex-home>/plugins/cache/`. The Codex home defaults to `$CODEX_HOME` or `~/.codex`.
- SkillOpt and other local run artifacts belong under `.context/` and must not be committed.

## Verification Model

The smallest useful check is the focused test closest to the changed source. `make -C trackbed suites-for FILE=<path>` lists the suites that cover a file. The representative cross-language smoke loop is:

```bash
make -C trackbed test-smoke
```

The complete default suite runs Node, Python, and Bats tests:

```bash
make -C trackbed test
```

Use `make -C trackbed lint` for shell, Python, and JavaScript linting. Use `make -C trackbed pr-verify` for Pull Request gates and `make -C trackbed verify` for release candidates. For the other checks an area needs, see the [code map](code-map.md#where-to-start).
