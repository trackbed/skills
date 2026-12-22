# Agent Portability

Claude Code plugin source is canonical for this repository. Other agent-host surfaces are generated from that source, instruction-only compatibility notes, local repository-maintenance tooling, or intentionally unsupported.

Use this document when reviewing converter, hook, MCP, or host-adapter changes. If a future change adds a host-facing surface, update this matrix and add a contract test in the same PR.

Paths in code spans are relative to `trackbed/` unless they start with `.agents/` or `.github/`.

## Status Vocabulary

| Status | Meaning |
| --- | --- |
| `canonical` | Source behavior is authored and reviewed here. Other hosts must not become a second source of truth for this behavior. |
| `generated` | Output is produced by repository tooling from canonical source. Edit the source or converter, not installed copies. |
| `thin adapter` | Host-specific wrapper behavior that preserves canonical intent without adding independent product semantics. |
| `optional` | A host capability may be used when present but cannot be required for canonical behavior or successful degradation. |
| `instruction-only` | Compatibility guidance for an agent runtime. It maps behavior, but does not implement a runtime feature. |
| `local-only` | Repository-maintenance tooling used in this checkout. It is not shipped as plugin runtime behavior. |
| `unsupported` | No maintained adapter contract exists. A future adapter must name its source files and tests before this status changes. |

## Portability Matrix

| Host surface | Status | Source of truth | Output or runtime surface | Contract |
| --- | --- | --- | --- | --- |
| Claude Code plugin | `canonical` | `.claude-plugin/plugin.json`, `skills/`, `agents/`, `hooks/`, `manifest.mcpServers`, `.mcp.json` | Claude Code plugin install | Author plugin behavior here first. |
| Code review in Conductor Cloud | `canonical`, `generated` | `skills/pr:code-review/scripts/review-execution.js`, `agents/requirements-reviewer.md` | Reviewer selection and completion evidence | Only `CONDUCTOR_IS_LOCAL=0` selects the [Cloud requirements check](review.md#conductor-cloud-coverage) for an active security aspect. The helper rechecks the roster on reload and requires a disclosure before accepting completion. Covered by `tests/node/review-execution.test.js`. |
| Codex plugin (skills, agent skills, hooks, shared scripts, MCP config) | `generated` | `skills/`, `commands/`, `agents/`, `hooks/`, `manifest.mcpServers`, `.mcp.json`, the [Codex runtime manifest](../scripts/convert-plugin/codex-runtime.json), and the [converter modules](../scripts/convert-plugin/README.md) | One native Codex plugin inside a generated marketplace. Codex installs it into `<codex-home>/plugins/cache/<marketplace>/<plugin>/<version>` through `codex plugin marketplace add` and `codex plugin add` and owns the cache, config tables, updates, and removal. | Generated from Claude plugin source and converter modules; do not hand-maintain installed copies. Converted skills, generated command skills, and agent skills share one `skills/` directory. Each keeps a name and folder without the plugin prefix, such as `pr:code-review`. Codex adds the plugin name when loading the skill, so users invoke it as `$trackbed:pr:code-review`. Codex ignores the `disable-model-invocation` frontmatter key, so every converted skill or generated command skill whose source sets `disable-model-invocation: true` also ships `agents/openai.yaml` with `policy.allow_implicit_invocation: false`; Codex then leaves it out of implicit model selection and runs it only when the user names it with `$<skill-name>`. Skill Markdown resolves shared helpers and skill-local scripts through the plugin cache directory expression `${CODEX_HOME:-$HOME/.codex}/plugins/cache/<marketplace>/<plugin>/<version>`; hook commands keep `${CLAUDE_PLUGIN_ROOT}`, which Codex sets for plugin hooks, and every hook script carries a self-locating bootstrap for shells without it. Hook packaging requires the `trackbed:hooks:toggle` skill. Claude tool names are translated inside the skills; no Codex-wide `AGENTS.md` instruction block is written. Explicit exhaustive-question guidance preserves structured `request_user_input` use when the active Codex mode exposes it and retains direct-chat fallback. |
| Cross-provider adversarial PR review | `canonical`, `generated`, `thin adapter` | `skills/pr:adversarial-review/`, `skills/pr:review-convergence/` | Hardened alternative-provider CLI in local workspaces; different-provider Conductor cloud session when `CONDUCTOR_IS_LOCAL=0`; temporary review snapshot or provider-specific cloud artifact | Explicit opt-in only. The reviewer provider must differ from the active host, local execution receives a temporary tracked-file snapshot, cloud execution must preserve the prepared tree, and provider, result, coverage, or integrity failures block rather than fall back. |
| Subagent model selection (PR review and opted-in non-review roles) | `canonical`, `generated`, `instruction-only` | `shared/pr-review/references/model-selection.md`, loaded by the PR review producers and wrappers and by non-review skills that name its Non-Review Subagent Roles section | Claude agent invocation model override; Codex `spawn_agent` model override with a compatible fork mode | Keep reviewers on the orchestrator's own model by default, select one class below the trusted active orchestrator when `TRACKBED_REVIEW_SUBAGENT_LEVEL=lower`, or use `--subagent-model <model>` (`inherit` preserves the orchestrator model; the flag wins over the setting). Parse the override before routing, preserve the requirements sentinel, and forward it through wrappers, validation, and reruns. Unknown classes or unsupported default selection retain host defaults with a reported limitation; unsupported explicit choices stop. Opted-in non-review lens, recon, drafting, and filter roles use the same flag, setting, ladder, and `same` default; the orchestrator, file-editing agents, and cross-provider or cross-model modes keep their own policies. Tests: `tests/review-model-selection-guidance.bats`, `tests/node/converter-integration.test.js`. |
| Outsider-reader isolation (cold reads, comprehension reads, outside-view raters) | `canonical`, `generated`, `instruction-only` | `agents/cold-reader.md`, `shared/agents/references/cold-reader.md`, and the skills that name that contract | Claude Code plugin agent with `omitClaudeMd: true` (Claude Code 2.1.271 or later) and a `tools: Read, Grep, Glob` allowlist; generated Codex agent skill followed by a new `spawn_agent` with `fork_turns="none"` or `fork_context: false` | Claude Code starts the reader without the user, project, and local `CLAUDE.md` files and their `AGENTS.md` import. The converter drops both fields, so a Codex reader may still receive project and user-level instruction files and relies on the agent's written rules to ignore them and not to delegate, and adopting skills that report isolation record it as reduced. No reader receives the conversation; a host that cannot start one that way skips the read instead of simulating it. Tests: `tests/cold-reader-guidance.bats`, `tests/review-shared-tree.bats`, `tests/node/probe-cold-reader-isolation.test.js`. Live check, on demand: `node trackbed/scripts/probe-cold-reader-isolation.js`. See the [decision](decisions/2026-11-02-cold-reader-isolation.md). |
| Local repository-maintenance skills | `local-only` | Repository-local `./.agents/skills/` and local exposure through `./.claude/skills/` | This repository checkout | Used to maintain this repo and not shipped as plugin runtime behavior. |
| Live Claude skill-review eval host | `local-only`, `thin adapter` | `evals/skill-review/{claude-predict,review-profile,live-predict,providers,credit-pool,eval-state,run-live-eval,ci-checkpoint}.js` | Direct Agent SDK session using a minimal staged reviewer plugin and one fixture | Only `trackbed:skill:review`; explicit model and selected API key; read-only file/skill tools with real-path hooks; no user settings, unrelated MCP, answer key, subscription fallback, or fallback to another provider. Checkpoints under `.context/claude-evals/`; local/manual or trusted-main scheduled CI. Tests: `tests/node/{credit-pool,eval-state,claude-predict,run-live-eval,ci-checkpoint}.test.js`, `tests/skill-review-live-eval.bats`. |
| Live OpenAI skill-review eval host | `local-only`, `thin adapter` | `evals/skill-review/{openai-predict,review-profile,live-predict,providers,credit-pool,eval-state,run-live-eval,ci-checkpoint}.js` | Direct Responses API requests from the eval process, with the profile's Skill, Read, Glob, and Grep tools implemented locally over the same staged reviewer and fixture | Only `trackbed:skill:review`; explicit model and selected API key in the request header only; `store: false`; real-path checks before every tool call; no shell, answer key, Codex host, or fallback to another provider. Checkpoints under `.context/openai-evals/`; local/manual or trusted-main scheduled CI. Tests: `tests/node/{credit-pool,openai-predict,run-live-eval,ci-checkpoint}.test.js`, `tests/skill-review-live-eval.bats`. |
| Skill-change eval host | `local-only`, `thin adapter` | `scripts/skill-eval-compare.js` and the case folders under `evals/` that hold a `suite.json` | Claude Code's `claude plugin eval` (2.1.269 or later), run once on a snapshot of a base commit and once on a snapshot of the working tree | Claude Code only; the converted Codex plugin is not evaluated. Runs use the caller's Claude login or `ANTHROPIC_API_KEY` inside the runner's sandbox, with no network for shell commands, and reports are never published. On macOS the script puts wrappers for the real developer tools first on `PATH`, because the `/usr/bin` launchers cannot run in that sandbox. Output under `.context/skill-evals/`; local and manual only, never a merge gate. Tests: `tests/node/skill-eval-compare.test.js`, `tests/skill-eval-suites.bats`. See the [decision](decisions/2026-11-11-skill-change-evals.md). |
| Conductor host integrations (`DiffComment`, `GetDiffComments`, `GetWorkspaceDiff`, `AskUserQuestion`, local control tools such as `CreateWorkspace`, `CreateSession`, `ListWorkspaces`, `ListSessions`, and `SendSessionMessage`, workspace CLI) | `optional`, `thin adapter` | `skills/*/SKILL.md` prose, `skills/linear:next/scripts/cloud-launch.py`, `skills/pr:review-queue/references/conductor.md`, `skills/workflow:plan-investigations/references/`, and `skills/conductor:showtime/`, detected by tool or environment presence | Conductor app Checks panel and dialogs; workspace presentation state; new cloud or local workspaces and chats the user confirmed; the review queue's `Workspace` column; commands sent to idle chats, merged workspaces archived, and sidebar sections | Optionally project canonical report artifacts, admit unmarked diff feedback as untrusted external candidates, rename the current workspace for a validated work item, or, only after the user's explicit confirmation in that run, start confirmed Linear issues in new workspaces: through the CLI in a cloud workspace (`CONDUCTOR_IS_LOCAL=0`), retrying a failed creation only after an HTTP 429 rate limit, which creates nothing, or through `CreateWorkspace` in a local one (`CONDUCTOR_IS_LOCAL=1`), retrying once with the same IDs. A Wayfinder map owner may likewise start and follow approved workers, and git-mutating skills may create or archive a workspace only as the workspace boundary contract allows. `trackbed:pr:review-queue` reads local workspaces and chats to show where each waiting Pull Request's review stands, and starts `trackbed:pr:github-review` in new local workspaces only for the Pull Requests the user confirms in that run, with the first message its snapshot script prints and no added flag (tests: `tests/pr-review-queue.bats`; proposed [decision](decisions/2026-11-21-review-queue-conductor-workspaces.md)). `trackbed:workflow:plan-investigations` starts the investigations the user picked in new local workspaces, with first messages its helper builds, and when merging may ask an idle one of them to save its chat-only report; without the tools it prints the commands (tests: `tests/python/test_plan_investigations.py`; proposed [decision](decisions/2026-12-22-investigation-planner.md)). `trackbed:conductor:showtime` runs only where the control tools are present: it sends an idle chat in any workspace of the repository one of two commands its helper prints, merges the user's Pull Requests that the helper's merge gate cleared, archives merged workspaces, and sorts the sidebar, asking before a merge or an archive unless the user typed `--auto` (tests: `tests/python/test_showtime.py`, `tests/python/test_showtime_rules.py`, `tests/conductor-showtime-guidance.bats`; proposed [decision](decisions/2026-11-22-conductor-showtime.md)). Auto discovery degrades without blocking canonical work when the host surface is absent or fails; explicit selection reports unavailability. Host projections and names never become authoritative findings or workflow identity. |
| Conductor first-message slash commands | `thin adapter` | `hooks/conductor-slash-command.sh`, `hooks/lib/hook_runtime/conductor_slash_command.py`, `hooks/lib/conductor-slash-command.js` | Claude Code `UserPromptSubmit` `additionalContext` | Claude Code only: the hook does nothing in the converted Codex plugin or without Python or Node.js. Acts only when the message starts with Conductor's `<system_instruction>` block and the user's own text starts with `/trackbed:<skill>` naming a user-invocable Claude Code skill; it then tells the model to read and follow that `SKILL.md` with the plugin root and arguments filled in. Tests: `tests/node/conductor-slash-command.test.js`, `tests/conductor-slash-command.bats`. |
| Missing-tool notice at session start | `thin adapter` | `hooks/tool-check.sh`, `hooks/lib/hook_runtime/tool_check.py`, `skills/setup/scripts/check-environment.sh` | `SessionStart` `systemMessage`; in Conductor also `additionalContext` | Conductor does not display hook messages, so when `CONDUCTOR_WORKSPACE_PATH` is set the hook asks the model to pass the notice on. Codex inside Conductor is untested. Reports only. Tests: `tests/python/test_hook_runtime.py`, `tests/tool-check.bats`. |
| Other hosts | `unsupported` | None | None | Unsupported unless a future row names source files, generated outputs, and tests. |

For confirmed `trackbed:linear:next` workspace launches, a separate explicit yes to cross-provider review enables the launch helper's `--adversarial-review` option. The helper writes it into each workspace's first issue-to-pr invocation, which a local launch passes unchanged to `CreateWorkspace`; settings and environment variables never enable it. The helper also writes `--launch-confirmed` for each confirmed issue the skill passes as `--unstarted`, which answers issue-to-pr's start confirmation only while the issue's state type is `unstarted`; settings and environment variables never set it either. Other launches keep their original messages.

Packaged shell excerpts use `${1}` for literal positional parameters and awk `$(1)` field syntax so host argument substitution leaves them intact. Brace shell variables before refspec colons and quote glob patterns passed as arguments. Reusable cleanup and stack inventory checks live in skill-local `scripts/` and run through their Bash entrypoints; fresh invocations restore explicit arguments and frozen values from run state. These execution rules grant no delegation or publication authority.

## Converter Contract

The loader reads each skill's, agent's, and legacy command's frontmatter from the plugin's generated `docs/frontmatter-manifest.json`, which `scripts/generate-frontmatter-manifest.py` writes with the contract linter's parser; the converter parses no source frontmatter itself. Each entry records the SHA-256 of its frontmatter text. When the manifest is missing or an entry no longer matches its file, the loader regenerates every entry through `python3`, so a clean `trackbed` checkout or `npx` install needs no Python.

`convertClaudeToCodex` produces one `CodexBundle` with these generated surfaces:

- `skillDirs`: converted canonical skill directories.
- `generatedSkills`: command-backed generated Codex skills.
- `agentSkills`: generated agent skills; they are packaged in the same plugin `skills/` directory.
- `sharedScriptDirs` and `sharedScriptFiles`: runtime paths from [`codex-runtime.json`](../scripts/convert-plugin/codex-runtime.json), copied into the plugin's `scripts/`, `shared/`, and `hooks/` directories independently of hook eligibility. A missing listed source fails the build. Markdown under `shared/` receives the same Codex rewrite as skill-local references.
- `codexPlugin` describes the native plugin package. It holds `name`, `marketplaceName`, `version`, the `.codex-plugin/plugin.json` `manifest` with any `mcpServers` config, `hooks` plus `hookSourceDir` when hook packaging is eligible, and the `cacheRelativePath` Codex installs into.
- `rewriteMarkdown` converts instructions in source skill bodies and copied Markdown resources. It resolves plugin-root references in all Markdown the builder writes, including command and agent skills whose instructions were converted when the bundle was created.

`buildCodexMarketplace` writes that bundle as `<out>/.agents/plugins/marketplace.json` plus `<out>/plugins/<name>/` with `.codex-plugin/plugin.json`, `skills/`, `scripts/`, and optionally `hooks/`. Entries in `skillDirs` and `generatedSkills` whose source sets `disable-model-invocation: true` carry `allowImplicitInvocation: false`, and the builder writes `skills/<skill>/agents/openai.yaml` with `policy.allow_implicit_invocation: false` for each of them. `install` builds the marketplace under the Codex home, registers it with `codex plugin marketplace add`, installs with `codex plugin add`, and fails if Codex reports an install path other than `cacheRelativePath`. The release workflow publishes the same build to the `codex-plugin` branch so `codex plugin marketplace add trackbed/skills --ref codex-plugin` installs without a checkout.

Installed output under the Codex plugin cache, the generated marketplace, or the published branch is not source behavior. Repository-local `./.agents/skills/` remains the local-only source for maintenance skills. Change canonical source or converter modules, then rebuild.

## Installing from a Checkout

The root [README](../../README.md#codex) lists the install, update, and removal commands. Use the plugin name from `.claude-plugin/marketplace.json` (here: `trackbed`).

The converter's `install` command:

- builds the marketplace under `<codex-home>/.trackbed-plugin-marketplaces/trackbed`, registers it with `codex plugin marketplace add`, and installs it with `codex plugin add`;
- fails if Codex places the plugin anywhere other than `plugins/cache/trackbed/trackbed/<version>` under the Codex home, because the converted skills reference that directory;
- uses `$CODEX_HOME` or `~/.codex` as the Codex home; override it with `--codex-home`.

`scripts/install-codex.sh` installs missing converter runtime dependencies and forwards additional arguments to the converter.

If files from pre-plugin Codex installs remain, remove the copied skills, shared helpers, and managed tool-map block in `AGENTS.md` by hand. To reuse an older marketplace location, remove its Codex registration and move the generated directory aside first.

### Installed State

`codex plugin list` shows the plugin as `trackbed@trackbed` with its status, version, and marketplace source. The registration lives in the Codex `config.toml` as `[marketplaces.trackbed]` and `[plugins."trackbed@trackbed"]`, and the installed files live under `plugins/cache/trackbed/trackbed/<version>` in the Codex home.

Converted skills reference that directory through `${CODEX_HOME:-$HOME/.codex}`, so keep `CODEX_HOME` exported in shells Codex runs when you use a non-default Codex home.

### Building and Inspecting

Build the marketplace without installing, for inspection or publishing:

```bash
node trackbed/scripts/convert-plugin.js build trackbed --out /tmp/trackbed-codex
```

The output root holds `.agents/plugins/marketplace.json` and `plugins/trackbed/` with `.codex-plugin/plugin.json`, `skills/` (converted skills, generated command skills, and agent skills), `scripts/` (shared helpers), and `hooks/` when the hook control skills are present.

Inspect the generated skill counts without building:

```bash
node trackbed/scripts/convert-plugin.js stats trackbed
node trackbed/scripts/convert-plugin.js stats trackbed --json
```

The default output contains `codex_skills=<integer>` followed by `agent_skills=<integer>`. JSON output contains the same two integer fields in an object. `codex_skills` counts converted skill directories plus generated command skills; `agent_skills` counts generated Codex agent skills. Both groups are packaged in the plugin's `skills/` directory.

### Publishing

CI regenerates the `codex-plugin` branch on every release tag. The release-tag workflow calls the publisher with that exact tag, so tags created by GitHub Actions still publish the marketplace. If the branch is ever missing, maintainers can rebuild it from the Actions tab by running **Publish Codex Plugin** against `main`.

## Codex Usage Decision

As of 2026-07-06, keep Codex output first-class. Local Codex evidence showed recent sessions using generated `kramme:*` skills:

- `~/.codex/skills/` contained 105 managed `kramme*` skill directories, while `~/.codex/prompts/` was absent. The managed install state and manifest were last updated on 2026-06-23 at 15:03:42 +0200.
- The packaged usage runtime had 684 `kramme:*` records in `~/.local/state/kramme-cc-workflow/skill-usage.jsonl`, spanning 2026-05-28 through 2026-07-06.
- Codex logs contained 312 pre-audit reads of installed `~/.codex/skills/kramme:*` files from 2026-06-27 through 2026-07-06; 262 of those reads were tied to 74 distinct Codex thread IDs.
- Shell history contained 169 `codex` CLI invocations since 2026-05-24, with the latest on 2026-07-06 at 12:48:34 +0200.

As of 2026-09-12, Codex output ships as one native Codex plugin instead of files copied into `~/.codex/skills` and `~/.agents/skills`. See [2026-09-12-native-codex-plugin-install.md](decisions/2026-09-12-native-codex-plugin-install.md).

Maintain a quarterly end-to-end Codex dogfood check: install into the Codex home, confirm `codex plugin list` shows the plugin as installed and enabled, start a Codex session, invoke at least one `trackbed:*` skill, verify the usage JSONL record and Codex log hit, and keep installer CI in the required path while that check keeps passing.
