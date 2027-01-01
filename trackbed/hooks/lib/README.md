# Hook Helper Library

This directory contains shared helpers used by hook scripts in
`trackbed/hooks/`. Keep hook-specific policy in the hook script, or in the
hook's module for hooks on the Python runtime; keep cross-hook parsing and
toggle behavior here.

## Files

| File | Responsibility |
| --- | --- |
| `check-enabled.sh` | Reads the resolved hook state file, honors disabled hooks, and drains stdin on disabled hooks. Loads the state and config path resolver from [`scripts/lib/trackbed-paths.sh`](../../scripts/lib/trackbed-paths.sh). |
| `command_safety/` | Parser functions called directly by the Python hook runtime. They handle shell wrappers, environment propagation, command substitutions, heredocs, and Git subcommands. See the module map below. |
| `run-safety-hook.sh` | Starts the isolated Python runtime for safety hooks. If Python is missing, checks the toggle in Bash and blocks enabled hooks with exit 2. |
| `run_hook.py` | Entry point of the Python hook runtime: `python3 -I -S -B run_hook.py <hook-name>`. Informational launchers print `{}` if Python is missing. The safety launchers use the exit-status contract above. It adds its own directory to `sys.path`, which isolated mode leaves out, and calls `hook_runtime.cli.main`. See [Python hook runtime](#python-hook-runtime). |
| `hook_runtime/` | The Python hook runtime: the enabled check, the state and config path lookup, hook input and output, and one module per hook it runs. See the module map below. |

### `command_safety/` module map

Within this package, a module may import only modules listed earlier in the
table. Keep `rm_rf.py` and `commit.py` independent of each other so that each
mode can load and run on its own.

| Module | Responsibility |
| --- | --- |
| `__init__.py` | Import-free package marker that lets each hook load its parser mode independently. |
| `structs.py` | `_StructValue`, the `__slots__` value-object base the result types share instead of `dataclasses`. |
| `quoting.py` | The one place that decides what a quote, escape, `$'...'`, parenthesis, or `case` pattern covers. Every function that walks raw shell text advances with `read_shell_unit()`, and `CommandStructure` finds the `)` that closes a `$(...)`. Imports nothing else in the package. |
| `syntax.py` | Shell syntax primitives: ANSI-C decoding, command-substitution readers, token normalization (splitting shlex-joined operators such as `);` and rejoining redirections such as `2>&1`), redirection and heredoc-prefix helpers, basename and assignment helpers, and the shared shell keyword/executable/option sets. [`hook_runtime/report_absence.py`](hook_runtime/report_absence.py) also uses `_is_assignment` and `_redirection_token_count` to identify command arguments. Imports only `quoting.py`. |
| `heredoc.py` | `HeredocScanner`: finds the `<<` operators that open a heredoc body. It carries quote, `$(...)`, backtick, `$'...'`, and arithmetic context across command lines, ignores `<<` in comments, and reports where the owning command's text starts on the operator's line and whether that command began on an earlier line. Imports only `quoting.py` and `syntax.py`. |
| `vocabulary.py` | Shared command-substitution placeholders and the options consumed by `xargs` (for `rm-rf`) and `git` (for `commit-contexts`). |
| `prefix.py` | `normalize_command_prefix()` and one handler per execution wrapper (`env`, `sudo`, `nice`, `timeout`, `time`, `nohup`, `exec`, `command`/`builtin`). Reports what actually runs; applies no policy. |
| `lexer.py` | Heredoc stripping, newline folding, tokenization, segment splitting, and command-substitution placeholders. Uses `prefix.py` to decide whether a heredoc body is executable. |
| `rm_rf.py` | The `rm-rf` mode. `deletion_reason()` detects recursive deletion through wrappers, `find`/`xargs`, `eval`, and substitutions. |
| `commit.py` | The `commit-contexts` mode. `commit_contexts()` returns the commit contexts, including replay environment and content selection. |

## Python hook runtime

The hook launchers start `run_hook.py` with their toggle name. The runtime checks the
toggle before importing the handler and drains ignored inputs in chunks. An
enabled safety hook allows silently or blocks with a diagnostic and exit 2.
Informational hooks print a JSON response and return `{}` with exit 0 on error.
Hook registrations in `hooks.json` name the `.sh` launchers.

The runtime must run on Python 3.8: `make -C trackbed
test-python38-compatibility` runs its tests there, and Ruff's formatter, which
targets a newer Python, can emit syntax such as parenthesized `with` blocks that
3.8 cannot parse. Startup imports only `os` and `sys`; import heavier modules
where a hook first needs them, because two of these hooks run on every prompt.

| Module | Responsibility |
| --- | --- |
| `__init__.py` | Package marker. Imports and re-exports nothing, because every hook executes it. |
| `core.py` | `setting()` and `resolve_path()` match the Bash helpers in [`scripts/lib/trackbed-paths.sh`](../../scripts/lib/trackbed-paths.sh). Also handles payload input and UTF-8 response output. |
| `cli.py` | Checks the toggle and dispatches to a handler with the response policy for that hook. |
| `auto_format.py` | Selects and runs formatters after a file edit, checks project formatter trust, caches detection, and optionally retains bounded diagnostics. |
| `host.py` | Decodes prompt events, detects the host, strips Conductor's instruction blocks, and finds skill folders. Shared by the two hooks that read prompts. |
| `safety.py` | Validates command metadata and defines the blocking response. |
| `block_rm_rf.py` | Applies the deletion parser result. |
| `confirm_review_responses.py` | Validates commit contexts and matches the selected paths against the shared protected report patterns. |
| `guard_pr_create.py` | During a `--ship` run's publish guard, blocks a Pull Request creation command unless the description receipt from [`scripts/pr-publish-guard.py`](../../scripts/pr-publish-guard.py) matches `HEAD`. Matches command text and resolves the worktree from the payload's `cwd` and any leading literal `cd`. |
| `commit_selection.py` | Replays commit selections in a private index and object store with Git hooks and external filters guarded. |
| `report_absence.py` | When a commit cannot be replayed, checks that no new or changed protected report can be part of it. Refuses to answer for a command that runs anything outside its short list. |
| `sustained_run.py` | The `sustained-run` hook: refuses to end the turn of a session that owns an active sustained run with budget left, a limited number of times. Reads the run through [`scripts/lib/sustained_run.py`](../../scripts/lib/sustained_run.py). |
| `tool_check.py` | The `tool-check` hook: runs the setup skill's `check-environment.sh --required --json` at most once a day and reports unusable tools. Uses the lock and state writer in `update_check.py`. |
| `update_check.py` | The `update-check` hook: daily manifest fetch through `curl`, the installed-version notice, and the `fcntl` lock around the state read, check, and write. |
| `skill_usage_stats.py` | The `skill-usage-stats` hook: appends one JSONL record per skill the event invokes and keeps a bounded diagnostic log when that fails. Maps names with [`skill-name-spellings.json`](../../scripts/lib/skill-name-spellings.json), which [`scripts/skill-usage.js`](../../scripts/skill-usage.js) also reads. |
| `conductor_slash_command.py` | The `conductor-slash-command` hook: when Conductor's `<system_instruction>` block hides a `/trackbed:<skill>` command at the start of the first message, tells the model which skill the user typed and how to run it. Decodes the payload only when `/trackbed:` follows a `</system_instruction>` marker. |

To move another hook onto the runtime, add its module and an entry in
`cli.HOOK_MODULES` for informational hooks or `cli.SAFETY_HOOKS` for command safety. Use the matching launcher and response contract. A safety entry that sets its third field receives the payload's `cwd` as a third `check` argument.

## Git command parser mode contracts

The runtime extracts `.tool_input.command` and passes it to the hook handler.
Each handler calls its parser function directly and applies its result.

| Parser function and caller | Accepted command shapes | Return value | Nested parsing | Failure posture |
| --- | --- | --- | --- | --- |
| `commit_contexts()` — [`confirm-review-responses.sh`](../confirm-review-responses.sh) | Command lists containing `git commit`, including normalized wrappers, repository-selection options and environment, inline shell commands, command substitutions, and index/worktree/pathspec selection forms. | An ordered list of commit contexts. An empty list indicates that the parser found no commits. See the field contract below. | Follows inline shell commands and command substitutions through depth 4 while carrying replayable repository state. | Parse ambiguity returns `[{"parse_error": "<reason>"}]`. Unsupported commit selection or dynamic repository selection adds `selection_error` to the context. The hook blocks on malformed fields or a string carrying a NUL byte. It blocks on either error or a replay failure unless `report_absence.py` rules out a protected report. |
| `deletion_reason()` — [`block-rm-rf.sh`](../block-rm-rf.sh) | Command lists containing recursive-and-forced `rm`, `find -delete`, `find -exec`/`-execdir`, `xargs`, `shred`, or `unlink`, including normalized wrappers, inline shell commands, `eval`, shell functions, executable heredocs, and command/process substitutions. | `None` to allow, or a nonempty blocking reason. | Inspects supported destructive shapes through depth 5. If another nested command would require analysis beyond that bound, the parser blocks instead of classifying its contents. | Tokenization, prefix-normalization, or Python recursion failure returns an explicit parse-ambiguity block reason. Analysis-depth exhaustion retains the generic `rm -rf` block reason. Commands with no recognized destructive shape pass only when analysis completes within the bound. A final `rm -rf` of the temporary directory that the command's first statement created is dropped before analysis; see [Allowed Commands](../../docs/hooks.md#allowed-commands). |

All modes bound recursive `env -S`/`--split-string` expansion to 64 expansions
and 100,000 characters of expanded payload. Exceeding either bound is a parse
failure and therefore blocks in every mode. The hooks also block on malformed
metadata, missing Python, parser exceptions, or invalid parser results.
An absent or empty command is allowed before parser invocation.

### Commit-context fields

[`CommitContext`](command_safety/commit.py) and `parse_commit_selection()` own
the parser schema. The review-response handler validates every field before
replaying the selection:

| Field | Contract |
| --- | --- |
| `git_args` | Ordered string array of Git arguments captured before `commit`, including repository selectors and other global options. The parser flags dynamic selectors. The hook replays only an allowlisted safe subset such as `-C`, `--git-dir`, or `--work-tree`. Present on normal commit contexts. |
| `git_env` | Ordered string array of replayable `GIT_*` assignments that select repository, index, object, namespace, or pathspec behavior. Present on normal commit contexts. |
| `selection_mode` | Effective commit content selection: `index` when absent, otherwise `all`, `include`, or `only`. |
| `pathspecs` | Ordered command-line pathspecs, excluding shell redirections such as `2>&1` or `<<EOF`. Present with non-index selection, including an empty array when the mode itself selects content. |
| `staging_steps` | Optional ordered arrays of validated `git add` arguments preceding this commit in the same command list. Replayed against a private index and object store before applying commit selection; a different repository/index context or unsupported add arguments blocks inspection. |
| `pathspec_from_file` | Optional path to a line- or NUL-delimited pathspec file. `-` and dynamically substituted paths are rejected. |
| `pathspec_file_nul` | Boolean delimiter flag emitted with `pathspec_from_file`; defaults to `false`. |
| `selection_error` | Modeled commit with dynamic repository selection or content-selection arguments that cannot be replayed safely. The consuming hook blocks with this reason unless `report_absence.py` rules out a protected report. |
| `parse_error` | Standalone fail-closed sentinel carrying the caller-supplied parse-error reason. |

## Boundary Rules

- Every hook must check the toggle state before doing real work. Hooks on the
  Python runtime get the check from `hook_runtime/cli.py`. Bash code that acts
  without the runtime, such as `run-safety-hook.sh` when Python is missing,
  sources `check-enabled.sh` and calls `exit_if_hook_disabled`. Keep `core.py`
  and the Bash helpers resolving the same paths. This is the "every hook
  supports toggling" decision; see
  [docs/decisions/README.md](../../docs/decisions/README.md).
- Helpers must fail open only where the hook policy already treats missing or
  malformed local state as non-blocking.
- Parser changes need regression tests for the hook that consumes the parser,
  not just direct helper tests.
- Do not add repository-specific workflow policy here. For example, deciding
  which review artifacts must be excluded belongs in
  `hook_runtime/confirm_review_responses.py` and `confirm-review-artifacts.txt`.

## Verification

Representative wrapper cases for the `commit-contexts` consumer live in
[`git-command-parser-cases.json`](../../tests/fixtures/git-command-parser-cases.json).
The direct parser cases live in
[`test_git_command_parser.py`](../../tests/python/test_git_command_parser.py):
`GitCommitContextsTest` covers `commit_contexts()`, while
`DeletionReasonTest` covers `deletion_reason()`. The consuming-hook suites add policy
fixtures for each mode:

| Mode | Representative consuming fixtures |
| --- | --- |
| `commit-contexts` | `git -C repo commit`, worktree/index selection, pathspec files, dynamic repository selection, and malformed context fields. |
| `rm-rf` | Direct and wrapped `rm -rf`, `find`/`xargs`, substitutions and shell heredocs, quoted text and `git rm` allow cases, plus safe and destructive commands below, at, and beyond the analysis bound. |

Run the helper toggle tests after changing `check-enabled.sh`:

```bash
bats trackbed/tests/check-enabled.bats
```

After changing the Python hook runtime, run its tests, which also compare its
path lookup and enabled check with the Bash helpers, and the suites of the
hooks it runs:

```bash
make -C trackbed test-python-file PYTHON_TEST_FILE=tests/python/test_hook_runtime.py
make -C trackbed test-python-file PYTHON_TEST_FILE=tests/python/test_prompt_hooks.py
make -C trackbed test-python-file PYTHON_TEST_FILE=tests/python/test_sustained_run.py
bats trackbed/tests/auto-format.bats trackbed/tests/sustained-run.bats trackbed/tests/tool-check.bats trackbed/tests/update-check.bats trackbed/tests/skill-usage-stats.bats trackbed/tests/conductor-slash-command.bats
```

For parser or safety-hook contract changes, run the parser
suite and both consumers:

```bash
make -C trackbed test-python-file PYTHON_TEST_FILE=tests/python/test_git_command_parser.py
bats trackbed/tests/confirm-review-responses.bats trackbed/tests/block-rm-rf.bats
```

For the `rm-rf` analysis-bound contract specifically, run its direct and
consuming-hook suites:

```bash
make -C trackbed test-python-file PYTHON_TEST_FILE=tests/python/test_git_command_parser.py
make -C trackbed test-bats-file BATS_TEST_FILE=tests/block-rm-rf.bats
```

For documentation-only changes, also check the scoped diff:

```bash
git diff --check -- trackbed/hooks/lib/README.md trackbed/hooks/lib/command_safety
```
