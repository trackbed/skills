---
name: setup
description: Run a read-only environment health check for this plugin's local workflow tools, repo context, optional CLIs, plugin update status, and detectable Conductor/worktree state. Use after installing the plugin, when a skill fails because a dependency may be missing, or before running a workflow in a new workspace. Not for installing tools, changing config, or repairing broken environments automatically.
trackbed-summary: "Run a read-only health check of the tools, repository context, plugin version, and workspace this plugin depends on."
argument-hint: "[--json|--help]"
disable-model-invocation: false
user-invocable: true
---

# Setup Health Check

Run a non-mutating environment check and report what is ready, missing, or only partially detectable.

## Workflow

1. Parse `$ARGUMENTS`.
   - No arguments: run the default human-readable report.
   - `--json`: request machine-readable output from the script.
   - `--help`: show script usage.
   - Unknown arguments: stop and show usage.

2. Run the bundled checker by resolving the script path relative to this skill directory while keeping the current workspace as the command working directory:

   ```bash
   "$SKILL_DIR/scripts/check-environment.sh"
   ```

   `SKILL_DIR` is the directory containing this `SKILL.md`. Add `--json` when requested. Do not `cd` into the skill directory before running it; the `Context` section intentionally reports the workspace where the skill was invoked. The checker must not install packages, edit config, fetch remotes, delete files, or write repo-local state.

   JSON output uses the Bash escaper in `${CLAUDE_PLUGIN_ROOT}/scripts/lib/shell-helpers.sh` so the checker can report tool availability before Python is installed.

3. Read the report in four groups:
   - `Required` covers Bash, Git, `jq`, system `python3` 3.8+ for hooks, and Node.js 20+.
   - `Recommended` covers tools used by common PR, verification, and conversion workflows. The `Python helpers` row checks whether `python3` meets the 3.10+ floor for helpers that require it.
   - `Optional`: tools used only by specific skills or local maintenance paths.
   - `Context`: repository and local configuration signals, plus Conductor mode, workspace name/path, root path, default branch, allocated port range, and whether a legacy `.conductor/settings.toml` remains. Conductor 0.95 and later keep repository settings in the app, so that file is no longer the live configuration. `Conductor mode: cloud` means browser MCP tooling and `CONDUCTOR_PORT` are unavailable. When `Root path` differs from `Workspace path`, `.context/` and other untracked scratch are visible only in the current workspace. `.context ignored` says whether git ignores that scratch directory and which rule does it. `Codex plugin` reports whether native plugin versions are cached in the Codex home. `Claude plugin cache` lists cached Claude Code versions and, when `jq` can read `installed_plugins.json`, the cached versions registered for this plugin across all scopes and projects. Registrations do not identify the active version or whether the plugin is enabled in this session. The probe honors `CLAUDE_CODE_PLUGIN_CACHE_DIR` before falling back to `CLAUDE_CONFIG_DIR/plugins` or `~/.claude/plugins`. `Claude auto-update` reports the local-file `/plugin` auto-update policy for this marketplace, checking the managed settings file, project local/shared settings, and user settings before falling back to `known_marketplaces.json`. Shared settings follow `CLAUDE_PROJECT_DIR` when available, otherwise the checker working directory. On Unix, local settings use the owned main checkout unless it is rooted at the home directory; a legacy local file in the session directory is lower precedence. Windows and non-repository sessions keep local settings in the session directory. A higher-precedence marketplace entry replaces lower entries whole; without `autoUpdate` it falls back to the recorded toggle. The probe accepts `additionalMarketplaces` when `extraKnownMarketplaces` is absent. An empty settings file counts as an empty object. Unreadable files, managed drop-in fragments or a drop-in directory that cannot be listed, a managed `policyHelper`, and managed marketplace allow or block lists (`strictKnownMarketplaces`, `allowedMarketplaces`, `blockedMarketplaces`) report unknown, because each can change the answer in ways the checker cannot see. Session flags, remote or OS-managed policy, settings an embedding host passes in (such as Claude Desktop or an IDE extension through the SDK `managedSettings` option), and workspace trust are not inspected. Under the default ranking of managed sources, a server-managed or OS policy also makes Claude Code ignore the managed file's marketplace entries, so a file-based answer holds only when neither is present; confirm the session policy under `/plugin`. `Plugin copy` names the directory and manifest version of the plugin copy running the checker. `Plugin update` reports the newest release the `update-check` hook last recorded and when it last checked; the checker reads that record and never fetches the release itself.

   Cache discovery counts version directories under `cache/trackbed/trackbed/`. Explicit host directory overrides work without `HOME`; otherwise a missing home reports `not checked`. Update state uses the shared path resolver in `${CLAUDE_PLUGIN_ROOT}/scripts/lib/trackbed-paths.sh`, the same one the hooks use: `TRACKBED_UPDATE_CHECK_FILE` when set, then the state file under the XDG or home-based `trackbed/` directory. With no override, XDG directory, or home, state is unavailable.

4. If a tool is missing, provide the install command from the report as guidance only. Install hints assume macOS/Homebrew with Linux (apt) alternates where they exist; adapt to the user's platform and package manager. Do not run installs unless the user explicitly asks in a separate follow-up.

5. Turn context gaps into guidance only; never edit files to fix them:
   - `.context ignored: no`: suggest adding `.context/` to the clone's exclude file, at the path `git rev-parse --git-path info/exclude` prints (this clone only; in a worktree `.git` is a file, so `.git/info/exclude` fails), or `.gitignore` (shared), because session-search skeletons and other scratch land there.
   - `codex` row `ok` and `Codex plugin: not installed`: explain that Codex has no native plugin installation. Give `codex plugin marketplace add trackbed/skills --ref codex-plugin`, then `codex plugin add trackbed@trackbed` as guidance only. The checkout alternative is `npm install`, then `node trackbed/scripts/convert-plugin.js install trackbed` from the repository root. Never run these commands during the check.
   - `codex` row `ok` and `Codex plugin: installed`: enablement and hook trust are not inspected. Suggest `codex plugin list` for the user to check status themselves.
   - More than one Claude cache version: explain that cached or registered copies can belong to different scopes or projects; their presence alone does not mean this session loaded a superseded copy. In Claude Code, suggest `/plugin` to check this session's status and restart sessions after updating. In Codex, when `codex` is available, recommend installing the native plugin. Do not delete cache directories.
   - When `codex` is missing, say nothing about the Codex plugin.
   - `Claude auto-update` starts with `off`: ask the user to confirm the effective session policy in `/plugin`; if it is off, suggest turning it on under `/plugin` → Marketplaces → `trackbed` → Enable auto-update, so updates arrive without manual commands. Say nothing for `not registered`.
   - `Plugin update` reports a version as available: give the host's update commands as guidance only. In Claude Code, run `/plugin marketplace update trackbed`, then `/reload-plugins`. For published Codex installs, run `codex plugin marketplace upgrade trackbed`, then `codex plugin add trackbed@trackbed`, and restart Codex. Never run them during the check.

6. For integrations that are not reliably inspectable from the shell, report them as `manual-check` instead of inventing a status. This includes authenticated app connectors such as Linear and Figma, plus Conductor MCP tool availability, unless their local configuration is directly visible. In the readable report, give one concrete action the user can take to check each integration and the visible result that confirms it. Keep credentials in the provider's own UI. Never ask for secrets in chat.

7. For `--json` and `--help`, return the requested output directly. Open the human-readable reply with the overall readiness status and its reason. If blocked, name the first required tool to fix.
   - `Ready` when all tool checks pass.
   - `Ready with optional gaps` when all required tool checks pass and a recommended or optional tool check fails.
   - `Blocked`: at least one required tool is missing, below its documented minimum version, or unable to complete its runtime probe.

   If the user has already named a task in this conversation, add one line below the verdict explaining what to check or retry. Otherwise skip the line without asking. Keep the verdict unchanged. Use only the report and facts already supplied. Never run the task or probe a service. Preserve the user's flags and leave unrelated install hints in the grouped results.
   - If the code review used `--inline`, point the user to the original conversation. That mode neither creates nor updates `REVIEW_OVERVIEW.md`.
   - For a saved code review, point the user to `REVIEW_OVERVIEW.md` in the original checkout's root or its Git-ignored Conductor `.context/`. Reading it needs no new review.
   - For any workflow with a `Blocked` verdict, tell the user to fix the first required failure and rerun `/trackbed:setup` before retrying the workflow. This takes priority over task advice below.
   - For a branch review without posted comments, suggest `/trackbed:pr:code-review --no-diff-comments`. Missing `gh` alone need not stop a local review. If the user reported a failed base lookup, suggest verifying the target branch and retrying with `--base <branch>`.
   - For live product review with `Conductor mode: cloud`, explain that review here is code-only. For browser evidence, suggest retrying `/trackbed:pr:product-review <app-url>` in a local session with browser tools and the running app's URL.
   - If access is uncertain, name the manual check before retrying. For example, confirm the intended Linear workspace in the provider UI or check the session's command list for a missing skill. A listed connector cannot confirm access, and a cached plugin cannot confirm activation.

   Follow with the grouped results and guidance. List any step 5 findings after the tool results as cleanup notes. They never change the status.

## Safety Rules

- Keep the default path read-only.
- Do not auto-install missing tools.
- Never run `codex plugin` or `claude plugin` commands during the check.
- Never read Codex `config.toml` or modify either host's plugin caches, `installed_plugins.json`, `known_marketplaces.json`, or the update-check state file.
- Do not modify `.conductor/settings.toml`, `conductor.json`, `.worktreeinclude`, hook config, shell profiles, MCP settings, `.gitignore` or `.git/info/exclude`, or the Codex `AGENTS.md`.
- Treat missing optional integrations as guidance, not failure.
