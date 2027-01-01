# Script Helper Library

This directory contains shared shell, Python, and Node helpers used by standalone
scripts and hooks. Calling scripts own command behavior.

## Files

| File | Responsibility |
| --- | --- |
| `atomic_write.py` | Atomically replaces files from UTF-8 text, raw bytes, or a text stream. It uses a unique temporary file in the destination directory and applies the requested file mode before publication. |
| `branch_roles.py` | Runs `resolve-branch-roles.sh` and returns its protected branches for the Python helpers. Raises `ValueError` when the script fails or its list is missing, empty, or malformed. |
| `branch-roles.sh` | Selects the workbench branch and decides which branches are protected, from `trackbed.baseBranch`, Conductor’s default branch, and the remote default branch; used by `resolve-base.sh` and `pr:rebase` batch mode. |
| `codex_events.py` | Turns Codex session events into prompts, commands, edits, and MCP calls, counting each once across the paginated, legacy, and older log formats. |
| `command_gates.py` | Provides the `Stop` exception, the argument parser, the `run`, `git`, and `failure` command helpers, and the JSON output for the `linear:issue-to-pr` and `pr:create` preflights. `linear:next` uses the exception and the parser. Each caller chooses whether a stop may show the full command. |
| `git_operations.py` | Detects unfinished Git operations in a worktree. The CLI exits 0 when clear, 3 when an operation is found, and 2 when the check fails. |
| `github_review.py` | Checks that a finished GitHub review can still be posted, validates its inline comments, and submits it once. Used by `pr:github-review --auto` and the review queue; callers decide what authorizes the write and what the review says. |
| `hidden_edits.py` | Finds edits that `git status` hides because a path is marked assume-unchanged or skip-worktree. The CLI exits 0 when there are none, 3 when there are some, and 2 when the check fails. Callers must treat a failed check as a refusal. |
| `host_wrappers.py` | Removes the text that agent hosts wrap around user prompts, such as reminders, local command output, and Conductor instructions, and keeps examples of those tags that the user typed. |
| `inline_page.py` | Reads inline assets, escapes page text and JSON script data, pins scripts with a hash-based Content Security Policy, fills templates, and writes pages atomically. Used by the visual report, decisions, walkthrough, and discovery interview builders. |
| `json_values.py` | Defines the shared JSON object type and field accessors. Checked accessors reject malformed values. Permissive accessors return an empty value when the supplied value has the wrong type. |
| `plan_text.py` | Parses Markdown metadata and sections for plan intake and archive validation. Ignores headings inside fenced code blocks. |
| `pr_checks.py` | Reads Pull Request checks with `gh`, decides which run of a check counts, and classifies GitHub conclusions. `replaced_runs` lets the newest run of a workflow and event replace the older ones, unless it was skipped. The review queue applies it to whole workflow runs. The watcher and the stack overview apply it to each check through `counted_checks`, so a newer run that skipped or lacks a job cannot hide its failure. Stale checks and startup failures fail, although `gh pr checks` calls them pending, and unknown results count as pending. Both review queue modes use the classifier. Reviewer mode reports cancelled checks separately. |
| `pr_staging.py` | Opens run directories below `.trackbed/` that Git's local exclude file hides, and reads, writes, locates, and locks their manifests, for the helpers that stage Pull Request files; callers own what a staged file may be. |
| `prepared_review.py` | Saves, loads, and identifies the finished review that `pr:github-review` leaves in a worktree's Git directory for the review queue. |
| `push_endpoint.py` | Resolves the one push URL of a remote for the helpers that publish or force-push, and refuses a remote with several. Strict mode also refuses embedded credentials, unknown transports, and remote-helper syntax. Error messages never contain the URL. The CLI prints the URL, or exits 1 when it refuses. |
| `review_process.py` | Runs bounded Python review commands with noninteractive environments and process-group cleanup, and provides the `run`, `tail`, `git`, `gh_json`, `is_ancestor`, and `valid_branch` helpers; callers supply deadlines, and `git` and `gh_json` raise the caller's exception type. |
| `review_reply.py` | Reads the targets in a GitHub review confirmation for both direct submission and the review queue. |
| `review_threads.py` | Reads GitHub review threads and their comment pages for shape-up, showtime, and the author queue. Classifies unresolved threads with an option to count replies to people as answered. |
| `risk_classification.py` | Classifies paths for risk triage, stack review, and Showtime. Loads the risk policy from a caller-supplied trusted revision. |
| `risk_patterns.py` | Defines the path and content patterns used by risk triage and the secret patterns used by PR artifact staging. |
| `risk_report.py` | Runs `risk-signals.py`, optionally with a policy revision and a deadline, and validates the report fields used by PR descriptions, review convergence, code review, and Showtime. Holds the mapping from risk floor to review profile. |
| `skill_frontmatter.py` | Decodes skill frontmatter for the contract linter and limits how much the `linear:issue-to-pr` preflight and the `workflow:suggest-next` inventory read from installed skills. |
| `resolve-base.sh` | Provides `resolve_base` for skills. It passes optional overrides to the base resolver, uses strict mode by default, and sets `BASE_REF`, `BASE_BRANCH`, and `MERGE_BASE` from JSON in the calling Bash shell. |
| `review-artifacts.sh` | Loads protected report patterns, filters NUL-delimited paths for the review-response hook and review scopes, and excludes generated visual report pages from untracked path lists. |
| `shell_segments.py` | Splits shell commands into argument lists, optionally omitting redirections, and skips heredoc bodies. |
| `sustained_run.py` | Reads and writes the state of a sustained run and splits its elapsed time. Shared by the `workflow:sustain-work` helper and the `sustained-run` hook, so it runs on Python 3.8. |
| `transcripts.py` | Reads agent JSONL events and identifies user text and tool calls. Discovers Claude Code and Codex sessions and re-exports `shell_segments` for installed consumers. |
| `worktree_eligibility.py` | Checks worktree location, current branch, unfinished operations, and visible and hidden edits for the author queue and batch rebase. The CLI prints the skip reason or nothing when eligible. Inspection exceptions also produce a diagnostic on stderr and exit 2. |
| `sources.yaml` | Records the upstream sources and revisions for the shared transcript code. |
| `EveryInc-LICENSE` | Contains the MIT notice for adapted session code. |
| `review-scope.sh` | Provides `collect_review_scope` to load repository scope and normalize the caller directory, and `review_untracked_paths` to emit the raw NUL-delimited untracked subset for content handoffs. |
| `shell-helpers.sh` | Provides required-argument and port validation, shell assignment quoting, JSON object emit/decode with a single Python guard, bounded command execution, signal cleanup, and a noninteractive review command environment. |
| `trackbed-paths.sh` | Provides `trackbed_setting` for `TRACKBED_*` settings and resolves state and configuration paths. Shared by every hook through `hooks/lib/check-enabled.sh` and by the setup checker. |
| `skill-eval-scoring.js` | Summarizes graded runs and compares check pass rates to calculate the advisory verdict for `scripts/skill-eval-compare.js`. |
| `skill-usage-cost.js` | Transcript indexing for `scripts/skill-usage.js cost` and `decisions`, and per-session cost and token summaries and rendering for `cost`. |
| `skill-usage-decision-requests.js` | Run selection, per-run counts of where a workflow stopped for the user, and rendering for `scripts/skill-usage.js decisions`. |
| `skill-usage-input.js` | Bounded line streaming, usage log decoding, and diagnostics shared by the usage analysis commands. |
| `skill-usage-report.js` | Usage log filtering for `report`, and aggregation and rendering shared with `scan`. |
| `skill-usage-scan.js` | Transcript traversal and explicit invocation extraction for `scan`. |
| `skill-name-spellings.json` | The prefixes that hosts and users put before a skill name, and how each maps to `trackbed:<name>`. Read by `scripts/skill-usage.js` and `hooks/lib/hook_runtime/skill_usage_stats.py`; `tests/fixtures/skill-name-cases.json` checks that both map names alike. |
| `trackbed-runtime.js` | Skill folder resolution, JSON record guards, settings and state paths, and Codex rollout parsing for `scripts/skill-usage.js` and its libraries. |
| `visual_evidence_images.py` | Validates and embeds raster evidence in decision documents and browser interview rounds. Covered by `tests/python/test_visual_decisions_build.py` and `tests/python/test_interview_ui.py`. |

## Usage

Resolve the library from the calling script's own location so sourcing works
regardless of the caller's current directory:

```bash
SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
# shellcheck source=lib/shell-helpers.sh
source "$SCRIPT_DIR/lib/shell-helpers.sh"
```

Scripts in a subdirectory should adjust the source path from their own
`SCRIPT_DIR`, for example `"$SCRIPT_DIR/../lib/shell-helpers.sh"`.

Python scripts put this directory on `sys.path` before importing from it, because
an installed plugin is not a Python package. Count the parents from the script's
own location: a script in `trackbed/scripts/` uses `parent / "lib"`, and a script
in `trackbed/skills/<name>/scripts/` goes up to the plugin root first:

```python
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "lib"))
from json_values import JsonObject, as_object  # noqa: E402
from review_process import run  # noqa: E402
```

A module name such as `json_values` therefore always refers to a file in this
directory. A skill script may import its own siblings, this library, and the
standard library, but never another skill's scripts; the contract linter checks
that. When two sibling modules need the library, let one of them set the path and
import it first, then add `# isort: split` so the formatter keeps the order.

Node scripts require helpers relative to their own file, for example
`require("./lib/trackbed-runtime")`. Node helpers use only Node core modules
because they ship unchanged into the converted Codex plugin.

## Boundary Rules

- Shell helpers must not change shell options such as `errexit`, `nounset`, or
  `pipefail`; callers own those policies.
- Shell helpers must handle their own expected failure paths instead of relying on
  `set -e`.
- Keep command-line policy and user-facing success output in the calling
  script.

## Verification

Run shell lint after changing a shell helper:

```bash
make -C trackbed lint-shell
```

Run the focused tests and type check after changing `trackbed-runtime.js` or
`skill-name-spellings.json`:

```bash
make -C trackbed test-node-file NODE_TEST_FILE=tests/node/trackbed-runtime.test.js
make -C trackbed test-node-file NODE_TEST_FILE=tests/node/skill-usage.test.js
make -C trackbed test-python-file PYTHON_TEST_FILE=tests/python/test_prompt_hooks.py
make -C trackbed test-bats-file BATS_TEST_FILE=tests/skill-usage-stats.bats
make -C trackbed lint-js
```

Run the focused tests and type check after changing `skill-usage-cost.js`:

```bash
make -C trackbed test-node-file NODE_TEST_FILE=tests/node/skill-usage-cost.test.js
make -C trackbed lint-js
```

Run the focused tests and type check after changing
`skill-usage-decision-requests.js`:

```bash
make -C trackbed test-node-file NODE_TEST_FILE=tests/node/skill-usage-decision-requests.test.js
make -C trackbed lint-js
```
