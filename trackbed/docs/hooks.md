# Hook Reference

Hooks run on their own around the host's work: before a shell command, after a file edit, when a session starts, when a turn ends. The [hook table](../../README.md#hooks) lists all nine with the event each one listens to. This page covers how to switch a hook off and what each one does in detail.

| Hook | What it does for you |
| --- | --- |
| [`block-rm-rf`](#block-rm-rf) | Stops destructive deletion commands before they run. |
| [`confirm-review-responses`](#confirm-review-responses) | Blocks commits that include protected review artifacts. |
| [`guard-pr-create`](#guard-pr-create) | Keeps a `--ship` run from opening its Pull Request outside `trackbed:pr:create`. |
| [`auto-format`](#auto-format) | Formats a file after the agent edits it, with your project's formatter. |
| [`tool-check`](#tool-check) | Warns you when a tool the plugin requires is missing or too old. |
| [`update-check`](#update-check) | Tells you when a newer plugin version is out. |
| [`sustained-run`](#sustained-run) | Keeps a `trackbed:workflow:sustain-work` run going until its time budget is used. |
| [`skill-usage-stats`](#skill-usage-stats) | Records which skills you use, locally. |
| [`conductor-slash-command`](#conductor-slash-command) | Runs a `/trackbed:*` command you type at the start of a new Conductor chat. |

## Toggling Hooks

Use `/trackbed:hooks:toggle` to enable or disable hooks:

```bash
# List all hooks and their status
/trackbed:hooks:toggle status

# Disable a hook
/trackbed:hooks:toggle auto-format disable

# Enable a hook
/trackbed:hooks:toggle auto-format enable

# Toggle a hook (enable if disabled, disable if enabled)
/trackbed:hooks:toggle auto-format

# Reset all hooks to enabled
/trackbed:hooks:toggle reset
```

State is stored in `${XDG_STATE_HOME:-$HOME/.local/state}/trackbed/hook-state.json` by default, with `TRACKBED_HOOK_STATE_FILE` override support and legacy fallback to `hooks/hook-state.json`. When a hook is disabled, the hook script drains stdin before exiting to avoid broken-pipe errors if the runner is piping JSON input.

The hook launchers start the Python runtime (`hooks/lib/run_hook.py`), which checks the toggle state before loading the handler. Without Python, the safety hooks use the Bash toggle check and block when enabled. Auto-format and the other informational hooks print `{}`.

The shared path resolver (`scripts/lib/trackbed-paths.sh`, and `hooks/lib/hook_runtime/core.py` in the Python runtime) uses the override when set. Otherwise it looks under `trackbed/` in `XDG_STATE_HOME` (or `XDG_CONFIG_HOME` for configuration), using the home default when the XDG variable is unset. An explicitly supplied plugin-local file can serve as a fallback. With no existing file, it returns the current default path. If both the XDG base and `HOME` are absent, only an override or existing explicit legacy file can resolve; it never invents a path under `/`.

## block-rm-rf

`block-rm-rf`, `confirm-review-responses`, and `guard-pr-create` require `python3` at runtime. If Python is missing, an enabled safety hook blocks the Bash tool call until Python is installed or the hook is explicitly disabled.

### Blocked Patterns

**Direct commands:**

- `rm -rf` (and variants: `-fr`, `-r -f`, `--recursive --force`)
- `shred`, `unlink`

**Path variants:**

- `/bin/rm -rf`, `/usr/bin/rm -rf`, `./rm -rf`

**Bypass attempts:**

- `command rm -rf`, `env rm -rf`, `\rm -rf`
- `sudo rm -rf`, `xargs rm -rf`

**Subshell execution:**

- `sh -c "rm -rf ..."`, `bash -c "rm -rf ..."`, `zsh -c "rm -rf ..."`

**Find commands:**

- `find . -delete`
- `find . -exec rm -rf {} \;`

### Analysis Bound

The hook follows supported nested shell commands, `eval`, shell functions, executable heredocs, and command/process substitutions through analysis depth 5. A command that would require deeper analysis is blocked with the generic `rm -rf` reason, even when the hidden payload would ultimately be safe. This fail-closed bound prevents extra nesting from turning an unclassified destructive command into an allow decision; simplify an over-nested command so the hook can classify it.

### Allowed Commands

- `git rm` (tracked by git, recoverable)
- `echo "rm -rf"` (quoted strings are safe)
- `rm file.txt` (no recursive+force)
- `rm -r dir/` (recursive but no force)
- `rm -rf "$TMP"` as the last statement of a command whose first statement is `TMP=$(mktemp -d)`

The temporary-directory exception needs all of the following. Anything else is blocked as before.

- The first statement is `NAME=$(mktemp -d)`, optionally with `-t <prefix>` or a template directly under `/tmp` or `${TMPDIR:-/tmp}`. `NAME` is `d` or `dir`, or contains `tmp`, `temp`, `scratch`, or `work`, in any case.
- The last statement is exactly `rm -rf "$NAME"` or `rm -rf "${NAME}"` (or `-fr`), in double quotes, with no other path, slash, or redirection.
- In between, `NAME` appears only as `$NAME` or `${NAME}`, so nothing visibly assigns it again.
- In between, there is no `eval`, `source`, `.`, unclosed heredoc, or assignment to a variable whose name is computed, nothing that moves or mounts existing data (such as `mv`, `rename`, or `mount`), and no other blocked deletion.

The hook reads the command text only. It cannot see what a script run in between does.

### Why use `trash` instead of `rm -rf`?

The `trash` command moves files to the system Trash instead of permanently deleting them:

- **Recoverable**: Files can be restored from Trash if deleted accidentally
- **Safe**: No risk of catastrophic data loss from typos or glob expansion errors
- **Familiar**: Works just like `rm` but with a safety net

Install: `brew install trash`

> **Note:** This is a best-effort defense, not a comprehensive security barrier. There will always be edge cases that aren't covered.

## confirm-review-responses

`confirm-review-responses` blocks a commit that includes a protected review artifact, such as `REVIEW_OVERVIEW.md`, so a report left in the working tree is not committed by accident.

Unstage the protected files or select commit paths that exclude them. To intentionally allow a file, edit `hooks/confirm-review-artifacts.txt` before retrying. There is no interactive confirmation bypass. Entries support shell-style glob patterns, so generated artifacts like `PR_PLAN_*.md` can be guarded without listing every file explicitly.

To maintain the bundled patterns in the Trackbed source repository, follow the [workflow artifact catalog instructions](development.md#pre-pr-verification).

The hook includes files selected by earlier `git add` commands in the same command list. It inspects them in a private index and object store, then applies the commit selection, including `--only` exclusions.

Some commands hide what they stage, such as `git add "$FILE"`, `git add` in a loop, or an add of a path that no longer exists. The hook allows such a command when it can rule out a protected report:

- The command does not name a protected report.
- No repository the command enters has a new, changed, or staged report. An ignored report counts only when the command could stage it, for example with `git add -f`, or with `git add "$FILE"`, where the variable could hold `-f`. Write `git add -- "$FILE"` to rule that out.
- The command runs only basic shell commands and Git commands that do not write files, so it cannot create a report first. A test run, formatter, or script in the same command does not qualify, and neither does a Git command that would run a configured content filter or diff program.

Otherwise the hook blocks with a reason. Run `git add` as its own command first, then `git commit`, so the hook can read the staged files.

## guard-pr-create

`guard-pr-create` makes `trackbed:linear:issue-to-pr --ship` and `trackbed:code:plan-to-pr --ship` publish through `trackbed:pr:create`, which generates and checks the Pull Request title and body. Without it, an agent deep in a long run can skip that skill, write a body by hand, and run `gh pr create` itself.

The hook does nothing outside a ship run. The shared PR shipping contract starts the run's publish guard with `scripts/pr-publish-guard.py begin` just before it calls `trackbed:pr:create`, and ends it once the created Pull Request is verified. While the guard names the current branch, the hook blocks a command that creates a Pull Request unless `trackbed:pr:create` recorded a description receipt for the current `HEAD` in the same run. It records that receipt with `scripts/pr-publish-guard.py record` after it checks the title and body, just before it runs `gh pr create`.

- **What counts as creating a Pull Request:** `gh pr create` or `gh pr new`, a `gh api` write to a repository's `pulls` collection, a GraphQL `createPullRequest` mutation, and a `gh api graphql` request read from a file or stdin (`--input`, `query=@file`), which the hook cannot inspect. The standalone `gh pr create --help` probe that `trackbed:pr:create` runs is allowed. The hook matches command text after joining Bash line continuations, ignores `;`, `&`, and `|` inside quotes, and looks up the worktree from the shell working directory and every literal `cd` or `pushd` that runs before the creation command.
- **Where the state lives:** `trackbed/pr-publish-guard.json` and `trackbed/pr-description-receipt.json` in the worktree's Git directory. Each worktree permits one active ship run. The guard assigns that run an ID for recording, verification, and cleanup.
- **Clearing a stuck guard:** an abandoned guard expires after 24 hours. To clear it sooner, run `python3 <plugin-root>/scripts/pr-publish-guard.py end --run-id <run-id>` in that worktree with the ID from the blocked run. The hook diagnostic also shows the command.
- **After creation:** the shipping contract runs `scripts/pr-publish-guard.py verify` and stops unless the Pull Request is ready for review and its branch, head, title, and body match the receipt. The body check allows prepared fallback content and GitHub's attachment rewrites. This check also runs on hosts without the hook.

## auto-format

### Supported Formatters

| Language              | Formatter     | Detection                          |
| --------------------- | ------------- | ---------------------------------- |
| JavaScript/TypeScript | Prettier      | `"prettier"` in package.json       |
| JavaScript/TypeScript | Biome         | `"@biomejs/biome"` in package.json |
| CSS/SCSS/JSON/HTML/MD | Prettier      | `"prettier"` in package.json       |
| Python                | Black         | `black` in pyproject.toml          |
| Python                | Ruff          | `ruff` in pyproject.toml           |
| Go                    | gofmt         | go.mod exists                      |
| Rust                  | rustfmt       | Cargo.toml exists                  |
| C#                    | dotnet format | \*.csproj exists                   |
| Shell                 | shfmt         | globally available                 |
| Nx workspace          | nx format     | nx.json exists                     |

**Priority**: trusted CLAUDE.md override > Biome > Prettier > global tools

### CLAUDE.md Override

Add a format directive to your project's CLAUDE.md to specify a custom formatter:

```markdown
format: bun run format
```

Or use the `formatter:` key:

```markdown
formatter: npm run format
```

Because this directive is executable project-controlled code, the hook only runs it when the project root is listed in a user-side trust file outside the repository.

Default trust file: `${XDG_CONFIG_HOME:-$HOME/.config}/trackbed/autoformat-trusted-roots`

Override the trust file location with `TRACKBED_AUTOFORMAT_TRUST_FILE`.

The trust file format is one absolute project root per line. Blank lines and `#` comments are ignored:

```text
# auto-format trusts
/Users/me/src/my-project
```

If a CLAUDE.md directive exists but the project is not trusted, the hook skips that directive, falls through to detected formatters, and reports how to enable the directive in the system message. Project-wide npm format scripts are also skipped in this case because they are executable project-controlled code.

Trust is checked on every invocation, including when formatter detection comes from the cache. Cached command strings remain data: the hook validates the cache shape, decodes empty and escaped fields losslessly, and never sources or evaluates the cache file.

### Caching

Detection results are cached in `${XDG_CACHE_HOME:-$HOME/.cache}/claude-format` to avoid re-scanning project files on every write. The cache is automatically invalidated when any of these files change:

- `CLAUDE.md`, `package.json`, `pyproject.toml`, `nx.json`, `go.mod`, `Cargo.toml`

To clear the default cache manually: `trash ~/.cache/claude-format`

The hook looks up formatter executables on each run, so installing or removing a global formatter takes effect immediately.

Malformed cache data is ignored and replaced by a fresh detection result.

### Failure Diagnostics

Set `TRACKBED_AUTOFORMAT_DEBUG=1` to retain bounded formatter failure evidence locally. The hook stores only the latest failed attempt for the project at `${XDG_CACHE_HOME:-$HOME/.cache}/claude-format/<project-cache-key>.last-error.log`, limits retained stderr to 64 KiB, creates the file with mode `0600`, and reports its path in the hook message. Successful-attempt output is discarded, raw diagnostics never enter hook JSON, and an inability to create the diagnostic file does not prevent formatting.

Debug retention is off by default. Unset `TRACKBED_AUTOFORMAT_DEBUG` or set it to any value other than `1` to keep formatter output ephemeral.

### Skipped Files

The hook automatically skips:

- **Binary files**: png, jpg, pdf, zip, exe, dll, woff, etc.
- **Generated directories**: exact path components named `node_modules/`, `dist/`, `build/`, `.git/`, `vendor/`, `__pycache__/`, `coverage/`, `.cache/`, `.next/`, `.nuxt/`, or `.output/` (names such as `redist/` and `rebuild/` are not skipped)
- **Lock files**: `*.lock`, `package-lock.json`, `pnpm-lock.yaml`
- **Source maps**: `*.map`
- **Minified files**: `*.min.js`, `*.min.css`

## tool-check

`tool-check` warns you when a tool from the `Required` section of `/trackbed:setup` is missing, too old, or does not run. The warning names the tool, what does not work without it, and how to install it. The hook never installs anything, and it says nothing when every tool works.

It runs when a new session starts, not on resume, `/clear`, or compaction. It checks at most once a day for each set of tool locations, so the warning appears in one chat a day until the tool works. An app that finds the tools in other places gets its own check, so a session that has every tool does not hide the warning in an app that lacks one. The hook runs `skills/setup/scripts/check-environment.sh --required --json`, so both use the same tools, minimum versions, and wording.

How the warning reaches you depends on the host:

- **Claude Code and Codex** receive it as the hook's `systemMessage`, which they show to you. It does not enter the model's context.
- **Conductor** does not display hook messages. When `CONDUCTOR_WORKSPACE_PATH` is set, the hook also adds context that asks the model to end its reply with the warning, and not to install the tool unless you ask.

The hook sees the `PATH` of the app that started the session. If a tool works in your terminal but the hook reports it missing, add its directory to that app's `PATH`.

The time and tool locations of each check from the last day are stored in `${XDG_STATE_HOME:-$HOME/.local/state}/trackbed/tool-check.json`; set `TRACKBED_TOOL_CHECK_FILE` to override the path. To check again before the day is over, delete that file and start a new session, or run `/trackbed:setup`. Turn the hook off with `/trackbed:hooks:toggle tool-check disable`.

The hook returns `{}` when Python, Bash, or file locking is unavailable, when the state path cannot be resolved, or when the check fails or takes longer than five seconds. A failed check is not retried until the next day. Without Python, the safety hooks report the problem instead, because they block Bash commands.

See [the decision record](decisions/2026-12-22-session-start-tool-check.md) for the alternatives.

## update-check

`update-check` runs when a new session starts: it is registered on `SessionStart` with the `startup` matcher, so resuming, `/clear`, and compaction do not run it. It can show two notices. Both arrive as the hook's `systemMessage`, which the host shows to you; the hook prints no plain stdout or `additionalContext`, which would go into the model's context:

- **A newer version is available.** At most once a day, the hook fetches `trackbed/.claude-plugin/plugin.json` from the `main` branch on raw.githubusercontent.com with `curl --max-time 2`. Only release Pull Requests change that version, so it is the version an update would install. When it is newer than the installed copy, the notice names both versions and the host's update instructions. The notice appears in the session that ran the check, so an update you skip is mentioned again the next day.
- **The plugin was updated.** The first session that starts on a newer installed version names the previous and new versions once. In Claude Code it also counts the changelog entries marked breaking in between, from the plugin's bundled `CHANGELOG.md`; Codex packages do not include the changelog, so the count is omitted there.

Claude Code notices recommend `/plugin marketplace update trackbed`, then `/reload-plugins`. Codex notices give both install paths explicitly: Git marketplaces use `codex plugin marketplace upgrade trackbed`, then `codex plugin add trackbed@trackbed`; local/checkout installs, including `npx`, rerun their original install command. Restart Codex after updating. The hook does not inspect Codex configuration or invoke the Codex CLI to select a path.

State lives in `${XDG_STATE_HOME:-$HOME/.local/state}/trackbed/update-check.json` by default; set `TRACKBED_UPDATE_CHECK_FILE` to override the path. It holds three fields:

- `checkedAt`: epoch seconds of the last check attempt, successful or not. A failed check is not retried until the next day.
- `latestVersion`: the newest release the last successful check found.
- `seenVersion`: the newest version a session has started with. It only moves forward, so an older copy installed in another scope or project never triggers a notice. The first run records the installed version without a notice.

`/trackbed:setup` reports this record as `Plugin update` without fetching anything.

The hook holds a Python `fcntl` file lock across the state read, check, and write. Concurrent startups skip the check silently, leaving any pending installed-version notice for a later startup. The lock file is `<state-file>.lock`; the OS releases the lock when its processes exit, including after termination, so the file may remain without blocking future checks.

The fetch is one HTTPS request a day per state file. It sends nothing beyond what any request reveals, such as your IP address and curl's user agent. Set `CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC` to any non-empty value to skip it; the update notice still works because it needs no network. Turn the whole hook off with `/trackbed:hooks:toggle update-check disable`.

The hook returns `{}` if Python or file locking is unavailable, the state path cannot be resolved, or the installed manifest lacks a release version. Malformed state is treated as a first run. A failed remote check or missing `curl` suppresses the availability notice while the local installed-version check can still run.

The check runs synchronously because Claude Code never shows a background (`async`) hook's `systemMessage` to the user; it goes to the model on the next turn instead. Claude Code lets you type while `SessionStart` hooks run, but its first response waits for them, which is why the fetch has a two-second limit and runs at most once a day. Agent SDK clients decide whether to display it. Conductor 0.107.1 does not, so update notices are not visible there.

Claude Code's own auto-update is off by default for this marketplace. Turning it on under `/plugin` → Marketplaces → `trackbed` makes the available-version notice rare, because Claude Code then updates the plugin in the background and shows its own `Plugin updated` message. Codex has no auto-update; it shows `systemMessage` as a warning and asks you to review and trust a new or changed plugin hook before it runs.

See [the decision record](decisions/2026-10-28-plugin-update-notices.md) for the alternatives that were rejected.

## sustained-run

`sustained-run` keeps an agent from finishing a [`trackbed:workflow:sustain-work`](usage/workflow-sustain-work.md) run early. When the agent ends its turn with budget left, the hook refuses and tells it how much time and how many backlog items remain. It does nothing in any session that does not own an active run.

It lets the turn end when:

- the run is finished, or the agent recorded that it is blocked;
- the run waits for an automated job and the host reports a background task or scheduled prompt that will wake the session. Codex reports neither, so there the agent has to keep working or poll the job;
- three refusals in a row brought no progress in the ledger. New progress arms the hook again. Once the budget is used, it refuses at most three more times;
- Python is missing, or the run's files cannot be read or written.

After a long silence, such as a usage limit or a closed app, it asks the agent to run the helper's `resume` first, so that the gap does not use up the budget.

Hosts do not run the hook after an interrupt, an API error, or a usage limit. Codex runs it only after you review and trust it. Claude Code also ends a turn after eight refusals without a tool call, which this hook never reaches.

The hook reads `.context/sustained-runs/<run>/state.json` and keeps its counters in `hook.json` beside it. The message it sends holds only fixed text, the helper's path, and numbers, because Codex passes it to the model as a user message. To stop a run, tell the agent to stop, interrupt it, or run `/trackbed:hooks:toggle sustained-run disable`.

See [the decision record](decisions/2026-12-31-sustained-runs.md) for the alternatives.

## skill-usage-stats

`skill-usage-stats` records local JSONL usage events when a prompt contains a `/trackbed:*` skill invocation or when a Skill tool event names a `trackbed:*` skill.

The hook runs on Python alone; the `scripts/skill-usage.js` commands below need Node.js. Before decoding the payload, the hook checks it for `trackbed` or `kramme`, including names encoded with JSON Unicode escapes.

Releases before 1.0.0 named skills `kramme:*` under the plugin name `kramme-cc-workflow`. The hook maps those spellings, and `report` maps stored `kramme:` records, to the matching `trackbed:` name, so usage from before the rename counts toward the current name. Names are mapped when they are recorded, because Claude Code sends hyphenated ids such as `trackbed:pr-create` that only the installed skill folders can resolve; a record therefore keeps its name after the skill is renamed or removed. The spellings are in `scripts/lib/skill-name-spellings.json`, which the hook and `scan` both read.

Each record's `platform` field names the host that produced the event. The recorder resolves it in this order:

1. A non-empty `platform` field in the hook payload.
2. A non-empty `TRACKBED_AGENT_PLATFORM` environment variable.
3. `codex` when the payload has a non-empty `turn_id` or a `transcript_path` named `rollout-*.jsonl`.
4. `claude-code` when `CLAUDECODE` is `1`.
5. Otherwise an empty string.

Codex markers are checked before `CLAUDECODE` because a Codex process started from a Claude Code shell inherits `CLAUDECODE=1`.

Each record's `pluginVersion` field is the `version` from the manifest of the plugin that runs the hook: `.claude-plugin/plugin.json` in Claude Code and `.codex-plugin/plugin.json` in the converted Codex plugin. It is empty when neither manifest is readable and absent from records written before the field existed; reports treat both as `unknown`. The manifest version changes only at release, so a local install of an unreleased checkout reports the last released version.

When a Skill tool event names a skill that contains the plugin name `trackbed` but maps to no shipped skill, the recorder writes that name to an `unrecognizedSkill` field in place of `skill`. A host that changes how it names plugin skills produces these records, so the change shows up in reports instead of silently dropping events. Only the Skill tool's skill-name fields count; prompts, and therefore Codex events, never produce them.

For Codex prompts, the recorder ignores everything up to the last Conductor `</system_instruction>` block and accepts both `$trackbed:*` and `/trackbed:*` invocations. Claude Code prompts keep the `/trackbed:*` rule. The converted Codex plugin ships this hook, but Codex has no Skill tool, so only the `UserPromptSubmit` entry fires there. Codex may also require you to trust plugin hooks before they run.

Records are stored outside the repository at:

```text
${XDG_STATE_HOME:-$HOME/.local/state}/trackbed/skill-usage.jsonl
```

Set `TRACKBED_SKILL_USAGE_FILE` to override the path, for example in tests or when keeping separate per-platform stats.

Generate a report:

```bash
node scripts/skill-usage.js report --since 30d
node scripts/skill-usage.js report --kind explicit --json
node scripts/skill-usage.js report --json --strict
node scripts/skill-usage.js report --platform codex --since 30d
node scripts/skill-usage.js report --plugin-version 0.89.0
```

`--platform` accepts `claude-code`, `codex`, `unknown` (records with an empty `platform`), `all` (the default), and labels set by `TRACKBED_AGENT_PLATFORM` or found in the selected usage file. A label outside those sources is a usage error. `--plugin-version` accepts a version, `unknown` (records without one), or `all` (the default); use it to compare how a skill was used before and after a release.

Every report also checks whether recording has stalled. It compares the records of the last 7 days with the median weekly count of the 8 weeks before them, across the whole usage file and regardless of report filters. When that median is at least 20 and the last 7 days hold under a quarter of it, the report writes a warning to stderr: recording may have stopped, or usage fell. Because the baseline follows the data, the warning catches the start of a gap; after about a month of low counts it stops. The warning never changes the exit status, even with `--strict`. `unrecognizedSkill` records count toward neither side; the skipped-line diagnostics below report them.

Scan existing transcript files for historical explicit invocations:

```bash
node scripts/skill-usage.js scan ~/.claude/projects --json
```

Scan Codex sessions the same way:

```bash
node scripts/skill-usage.js scan ~/.codex/sessions --since 30d --json
```

For paths beginning with a dash, put all options before `--`, as in `node scripts/skill-usage.js scan --json -- -export.jsonl`.

Scan treats a file whose first line is a Codex `session_meta` record as a Codex rollout and streams it line by line. Only the first `session_meta` classifies the file, because forked threads replay parent history after a second one. Subagent threads (`thread_source` `subagent`, or a `source` object with a `subagent` key) are skipped without reading further. In top-level threads, scan counts explicit invocations in user messages only. It skips injected `# AGENTS.md instructions for` and `<environment_context>` messages and ignores text before the last Conductor `</system_instruction>`. It also ignores developer and assistant messages and the user text that `event_msg` and `compacted` records repeat. Each thread id is one session, and `--since` filters by message timestamp. Large tool output can exceed the 1 MiB line limit, so whole-history Codex scans usually report a few overlong-line diagnostics. Once the Codex hook records events, do not add `scan` totals to `report --platform codex` totals for the same period; both count the same sessions.

Reports and scans tolerate degraded input by default. They retain valid totals, write skipped-line and read-failure diagnostics to stderr, and exit successfully. Healthy `--json` output remains an array. When diagnostics occur, JSON output is an object with `summary` and `diagnostics` fields instead. Add `--strict` to render the same result but exit nonzero when any input was skipped or could not be read. Individual JSONL records larger than 1 MiB are skipped with diagnostics so malformed or truncated lines cannot make memory use unbounded. Reports leave `unrecognizedSkill` records that match their filters out of the totals, count them as skipped lines, and name the latest one on stderr; `cost` ignores them, and earlier versions of the script skip them as invalid usage records.

Scan treats JSONL as its canonical streaming format. Whole-document JSON and plaintext use a compatibility fallback limited to 1 MiB per file. Larger non-JSONL files are skipped with diagnostics; `--strict` makes that condition fail the command after rendering the degraded result.

Each scan tracks physical directory and file identities across all supplied roots. Symlink aliases, directory cycles, hardlinks, and overlapping roots do not count the same transcript twice. Device/inode identity is used when available, with a resolved-path fallback when the filesystem supplies no inode. Distinct files with identical content and repeated events within a file still count separately. Identities reset for every scan invocation. Roots retain their supplied order, directory entries retain their sorted order, and directory pruning still applies to the encountered path before it is marked visited. The first encountered unpruned path supplies the transcript and any read diagnostics; later aliases do not retry it within that scan.

The hook is silent and fail-open. If Python is unavailable, if the payload cannot be parsed, or if recording fails, the hook returns `{}` and does not block the session. When recording fails, it adds a line with the error class, error code, and file to `skill-usage-diagnostics.log` beside the usage file, never the event's contents.

### Estimate cost per entry skill

`cost` joins the usage file with local Claude Code transcripts to show where session budget goes, per entry skill and per subagent type:

```bash
node scripts/skill-usage.js cost --since 30d
node scripts/skill-usage.js cost --since 2026-10-06 --json
node scripts/skill-usage.js cost --projects /path/to/claude/projects --limit 10
```

Costs are API-equivalent estimates taken from Claude Code's `cost-state` records, including on subscription plans. They are not billed spend. The command is read-only, local, and offline. It reads only the transcripts of sessions named in the usage file, from `--projects`, which defaults to `$CLAUDE_CONFIG_DIR/projects` or `~/.claude/projects`.

- **Entry skill.** A session's entry skill is its earliest `explicit` record. Sessions with only `tool` records form a `(tool only)` row. `--since` applies to the entry record, or to the earliest record of a tool-only session. Records with `platform` `codex` are excluded because Codex rollouts have no `cost-state` records.
- **Session cost.** The last `cost-state` `totalCostUSD` in `<project>/<session-id>.jsonl`. Snapshots are cumulative and already include subagent usage. A session with `hasUnknownModelCost` counts toward `unknownModelCostSessions`.
- **Limit hits.** A session counts in `limitHitSessions` when its main transcript has an assistant record with `isApiErrorMessage: true` whose text contains "hit your session limit". The same phrase in user or queue records, and hits inside subagent transcripts, do not count.
- **Weighted tokens.** Each assistant `message.id` counts once per file, because Claude Code repeats the same usage on every content-block line. Weights are input + 1.25 × cache creation + 0.1 × cache read + 5 × output tokens. Subagent weights come from `<session-id>/subagents/agent-*.jsonl` and nested workflow directories, and the paired `agent-*.meta.json` supplies `agentType` and whether `model` overrides the parent model.

JSON rows have `entrySkill`, `sessions`, `sessionsWithTranscript`, `sessionsWithCost`, `totalCostUSD`, `medianCostUSD`, `maxCostUSD`, `unknownModelCostSessions`, `limitHitSessions`, `mainWeightedTokens`, `subagentWeightedTokens`, `subagentShare`, and `agentTypes` (`agentType`, `launches`, `modelOverrides`, `weightedTokens`, and `share` of the row's weighted tokens). Rows are sorted by total cost. The table shows the top three agent types, drops the pre-1.0.0 `kramme-cc-workflow:` prefix from older records, and ends with a totals line.

`cost` follows the same diagnostics and `--strict` contract as `report`. Unreadable transcript, subagent, or meta files are read failures. Malformed or overlong lines and invalid meta files are skipped lines; a subagent with invalid meta reports as `(unknown)`. Claude Code deletes old transcripts after its cleanup period, so a missing transcript is not a diagnostic; it shows as `sessions` minus `sessionsWithTranscript`. Large tool results exceed the 1 MiB line limit, so real histories usually report a few overlong-line diagnostics.

Both `cost` and `decisions` discard measurements from a transcript if reading stops with an error, even after valid lines. Skipped lines still count toward diagnostics. A subagent launch and its metadata still count when its transcript is unreadable, with zero weighted tokens for that file.

Stdout carries only skill names, agent types, counts, costs, and token weights. Prompts, subagent task descriptions, and paths stay off stdout; stderr diagnostics keep the `file=<path>` format.

### Count decision requests per workflow

`decisions` counts how often a `trackbed:linear:issue-to-pr` or `trackbed:code:plan-to-pr` run stopped for the user, and how easy those stops were to answer. Like `cost`, it joins the usage file with local Claude Code transcripts:

```bash
node scripts/skill-usage.js decisions --since 30d
node scripts/skill-usage.js decisions --since 2026-10-14 --until 2026-11-12
node scripts/skill-usage.js decisions --plugin-version 1.0.1 --json
```

The command is read-only, local, and offline. A run is a Claude Code session with an `explicit` record of one of the two workflows. Its first such record supplies the date and the plugin version. `--since` is inclusive and `--until` is exclusive. `--plugin-version` accepts a version, `unknown`, or `all` (the default). Codex sessions are excluded.

Counting starts at the message that invokes the workflow and stops at the workflow's final report. Subagent records are skipped.

- **Dialog request.** A call to a tool whose name contains `AskUserQuestion`. It is `answered` when a result came back, `cancelled` when the result is an error or says the question was cancelled or interrupted, and `unanswered` when no result exists.
- **Message request.** The last assistant message before a reply from the user.
  - `words` counts that message.
  - `replyWords` counts the reply as typed: without any Conductor instruction block, and without the elements Claude Code stores around a slash command.
  - `opensWithDecision` counts messages whose first three non-empty lines hold a question mark or start a decision request: `Decision needed`, `Decision N of M`, or `Action needed`.
- **Kind.** The first match wins:
  1. `state-gate`: the text says "proceed with implementation" or "move the issue to".
  2. `base-drift`: it says "base drift", or both "behind" and "rebase".
  3. `review-budget`: it says "budget", "cycle", or "round".
  4. `other`: everything else.

  A dialog is classified by its headers, questions, and option labels. A message is classified by its first three non-empty lines and its lines that hold a question mark, because the rest usually recaps the run.

- **Limit stall.** A reply to a Claude Code error or placeholder message, or a reply that is only `resume` or `continue` to a message that asks nothing. A message asks when it holds a question mark or opens with a decision request's first line; such a reply to it is a message request. A limit stall is not a decision request.
- **Report follow-up.** A user message after the final report. It is not a decision request.
- **Final report.** A message with a `Pull Request:` line that holds a link or `not created (--ship was not supplied)`, a `Completion disposition: success` line, a line that opens with the "Needs your attention" label, or the phrase "What to focus on in review" from older reports. A message that opens with a decision request's first line never counts as a report.

Two limits follow from these rules:

- A run that stops after its Pull Request is open still prints the Pull Request line, so replies to it count as follow-ups.
- A message the user never replied to is not counted, because nothing marks it as a request.

JSON rows have `skill`, `runs`, `runsWithTranscript`, `runsWithDecisionRequest`, `decisionRequests`, `requestsPerRun`, `byKind` (`kind`, `dialog`, `message`), `dialogs` (`total`, `answered`, `cancelled`, `unanswered`), `messages` (`total`, `opensWithDecision`, and `words` and `replyWords` with `median`, `p90`, and `max`), `limitStalls`, and `reportFollowUps`. `runs` counts every selected run. `runsWithTranscript` counts runs whose transcript was read and holds the invoking message, and every number after it comes from those runs.

`decisions` follows the same diagnostics and `--strict` contract as `cost`. Stdout carries only skill names and counts. Prompts, questions, replies, and paths stay off stdout; stderr diagnostics keep the `file=<path>` format.

## conductor-slash-command

Conductor puts a `<system_instruction>` block in front of the first message of every chat. That message no longer starts with `/`, so Claude Code does not expand a `/trackbed:*` command typed at its start. The model only sees the text. When it then calls the Skill tool, a skill that only you can start, such as `/trackbed:pr:shape-up`, may be refused. Later messages in the chat are not affected.

This hook runs on `UserPromptSubmit`. It acts only when all of these hold:

- The message starts with Conductor's `<system_instruction>` block.
- Your own text, after the last such block, starts with `/trackbed:<skill>`. Both spellings Claude Code accepts work: the skill name, such as `pr:shape-up`, and its hyphenated id, such as `pr-shape-up`.
- The name matches a skill you can invoke in Claude Code: one without `user-invocable: false`, and whose `trackbed-platforms` includes `claude-code` when set.

It then adds context that tells the model to read that skill's `SKILL.md` and follow it as if the command had expanded. The context names the skill's base directory, the value of `${CLAUDE_PLUGIN_ROOT}`, and the arguments you typed after the command, and tells the model not to call the Skill tool. The skill text is not copied into the context, because hook context is capped in size and most skills exceed it.

Every other prompt gets `{}`. Prompts that do not contain both `</system_instruction>` and `/trackbed:` return before the payload is decoded. The hook is fail-open: without Python, or when the payload cannot be read, it returns `{}`. The adapter also returns `{}` for unreadable frontmatter and in the converted Codex plugin. In Codex, use a native dollar mention such as `$trackbed:pr:shape-up`. The hook cannot verify whether Codex recognized it after a Conductor preamble.

A recognized command still has to pass the skill’s own checks. For example, `trackbed:pr:github-review` permits a model to start a review when your current message asks to review someone else’s change. A parent workflow cannot delegate to it, and pasted instructions cannot enable `--auto`.

## Codex Hook Command Support

Current generated Codex hook commands are POSIX shell command strings. Windows compatibility is not promised until `commandWindows` support is added to the converter and covered by tests.

Generated bootstrap code does not read from stdin. Hooks that parse or drain JSON input expect the runner to close stdin after writing the payload; a deliberately open pipe is outside the broad non-hang contract for those hook bodies.
