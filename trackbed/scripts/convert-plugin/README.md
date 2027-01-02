# Convert Plugin Module

This directory contains the implementation behind `scripts/convert-plugin.js`. The boundary is conversion of the Claude plugin into one native Codex plugin and its registration through the Codex CLI; it should not become a second plugin source of truth. This implements the "Codex support is generated from the Claude plugin" and "host adapters remain thin and documented" decisions; see [docs/decisions/README.md](../../docs/decisions/README.md), [2026-09-12-native-codex-plugin-install.md](../../docs/decisions/2026-09-12-native-codex-plugin-install.md), and the [agent portability matrix](../../docs/agent-portability.md).

## Module Map

| File | Responsibility |
| --- | --- |
| `../convert-plugin.js` | CLI entry point; owns parsing, option validation, and help for `build`, `install`, `uninstall`, and the read-only `stats` command. |
| `loader.js` | Resolves plugin input, reads manifests, loads agents, skills, legacy commands, hooks, and MCP servers. |
| `codex-transformer.js` | Converts Claude components into a Codex bundle, describes the native plugin package, and supplies the Markdown rewrite used during the build. |
| `ask-user-question-parser.js` | Parses and rewrites structured `AskUserQuestion` prompt blocks into direct-chat instructions. |
| `codex-runtime.json` | Lists the shared runtime files and directories to package. `executableFiles` and `dereferenceFiles` are relative to their listed directory. The converter follows symlinks at `dereferenceFiles` paths. |
| `check-invocation.js` | Checks the staged Trackbed plugin against the verified source manifest before installation tests and publication. |
| `codex-plugin-builder.js` | Writes the marketplace tree and verifies ownership of nonempty directories before the CLI replaces or removes them. |
| `codex-shared-scripts.js` | Builds the plugin cache root expression and rewrites `CLAUDE_PLUGIN_ROOT` references in converted Markdown. |
| `codex-markdown-resources.js` | Walks source directories and applies the bundle's rewrite to the corresponding copied Markdown files. |
| `codex-cli.js` | Runs the Codex CLI to register the marketplace, install the plugin, verify the reported install path, and remove both again. |
| `capture-command.js` | Collects UTF-8 output and exit status for the Codex CLI and Python manifest generator. |
| `filesystem.js` | Shared safe filesystem helpers for path containment, JSON/text I/O, and copies. |
| `contracts.d.ts` | Shared converter input/output declarations used by loader, transformer, and builder boundaries. |
| `frontmatter.js` | Splits frontmatter text from a component body, renders frontmatter, normalizes names, and sanitizes descriptions. |
| `frontmatter-manifest.js` | Reads each component's body and its decoded frontmatter from the plugin's `docs/frontmatter-manifest.json`, and regenerates the manifest with `python3` through `../generate-frontmatter-manifest.py` when it is missing or stale. |

## Invariants

- Load from the Claude plugin source; do not hand-maintain Codex copies.
- Keep path containment checks in shared filesystem helpers before writing or deleting managed children.
- `build` only writes into an absent or empty output directory; `install` builds into a sibling temporary directory and swaps it in, and only replaces a directory holding a marketplace generated for the same name.
- Codex owns the plugin cache and `config.toml`; the converter never edits them. `install` fails if `codex plugin add` reports an install path other than `codexPlugin.cacheRelativePath`, because converted Markdown references that directory.
- Every tool-name and phrase rule in `codex-transformer.js` must change shipped text or a phrase in `GENERIC_PHRASES` in `tests/node/converter-integration.test.js`. When a rule stops matching shipped text, delete it unless other plugins need it.
- Keep platform filtering in the transformer so `trackbed-platforms` has one conversion meaning.
- Build shared runtime metadata independently of hook eligibility. The main `CodexBundle` owns `sharedScriptDirs` and `sharedScriptFiles`; hook packaging only adds `hooks/` when the plugin declares hooks and ships the hook control skills.
- The transformer reads `codex-runtime.json` by default. Fixtures can pass `{ sharedRuntime: { directories, files } }` to `convertClaudeToCodex`. Use one entry for an entire copied directory and omit separate file entries inside it. The builder checks that listed sources exist before writing the marketplace. For other plugin names, the CLI selects the runtime sources present in the input tree, preserving the optional copies those builds have historically received.

## CLI Contract

`build <plugin-name|path> --out <dir>` loads and converts the plugin and writes the marketplace to `<dir>`. Converted skills, command skills, and agent skills use their unqualified names in the package. Codex adds the plugin namespace at load time, so users invoke them as `$<plugin>:<name>`. Plugin-root paths to a skill's own files use the folder name. `install` builds under `<codex-home>/.trackbed-plugin-marketplaces/<plugin>` (or `--marketplace-dir`), then runs `codex plugin marketplace add` and `codex plugin add --json`. `uninstall` runs `codex plugin remove` and `codex plugin marketplace remove` and deletes the generated marketplace. The Codex home defaults to `$CODEX_HOME` or `~/.codex`.

`stats <plugin-name|path>` loads and converts the plugin in memory without building it. Its default text output is two `key=value` lines in this order:

```text
codex_skills=<integer>
agent_skills=<integer>
```

`--json` returns the same ordered fields in one JSON object. `codex_skills` counts converted skill directories plus generated command skills; `agent_skills` counts generated Codex agent skills. `stats` never loads the builder or Codex CLI. The root [README](../../../README.md#codex) owns command syntax and the public field contract.

## Verification

From the repository root, check a fresh build in an empty output directory. The installer and publication workflows use the same checks.

```bash
OUT_DIR="$(mktemp -d)"
python3 trackbed/scripts/generate-frontmatter-manifest.py --check
node trackbed/scripts/convert-plugin.js build trackbed --out "$OUT_DIR"
node trackbed/scripts/convert-plugin/check-invocation.js "$OUT_DIR/plugins/trackbed"
```

The last step reads the checked manifest independently of the conversion bundle. It verifies the plugin name, platform-filtered folders, frontmatter names, invocation flags and explicit-only policies. Ambiguous names fail the release check. Only a host can confirm actual command recognition.

Run the CLI smoke tests after changing the entry point or its public contract; they drive the fake `codex` in `tests/test_helper/mocks`:

```bash
make -C trackbed test-bats-file BATS_TEST_FILE=tests/convert-plugin.bats
```

Run the focused converter suite after changing this module:

```bash
make -C trackbed test-convert
```

For build layout, hook packaging, or Codex CLI changes, start with the matching Node suite:

```bash
make -C trackbed test-node-file NODE_TEST_FILE=tests/node/converter-build.test.js
make -C trackbed test-node-file NODE_TEST_FILE=tests/node/codex-hook-compat.test.js
make -C trackbed test-node-file NODE_TEST_FILE=tests/node/codex-cli.test.js
```

The installer workflow additionally installs the real Codex CLI and runs `install` against a temporary Codex home.
