#!/bin/bash
# Common test utilities for BATS tests

# Make hooks path available
export HOOKS_DIR="${BATS_TEST_DIRNAME}/../hooks"
export CLAUDE_PLUGIN_ROOT="${BATS_TEST_DIRNAME}/.."

# Helper: Write stdin to a file, creating its parent directory first.
write_file() {
  local path="$1"
  mkdir -p "$(dirname "$path")"
  cat >"$path"
}

# Helper: Print the path of a file that holds the whole review convergence policy.
#
# The skill splits the policy by phase so a run loads only the part it is using.
# Use this when a test cares what the policy says. Read the single file when the
# test cares which phase loads it.
review_convergence_policy() {
  local references="${BATS_TEST_DIRNAME}/../skills/pr:review-convergence/references"
  local policy="${BATS_TEST_TMPDIR}/review-convergence-policy.md"
  cat "$references"/{review-convergence,gut-check,gates,adversarial-gate,remediation,completion}.md >"$policy" || return 1
  printf '%s\n' "$policy"
}

# Helper: Assert that every named guidance contract is registered.
#
# Usage: assert_required_contracts_registered <contract-name>...
#
# Reads scripts/synced-contracts.yaml next to the suite's plugin root and fails with
# "missing required_file_contracts: <names>" naming every unregistered contract.
# Call it directly instead of through `run`, so a suite can still assert on the
# $status of a command that ran before the assertion.
assert_required_contracts_registered() {
  python3 - "${BATS_TEST_DIRNAME}/../scripts/synced-contracts.yaml" "$@" <<'PY'
import json
import pathlib
import sys

registry = json.loads(pathlib.Path(sys.argv[1]).read_text())
registered = {contract["name"] for contract in registry.get("required_file_contracts", [])}
missing = sorted(set(sys.argv[2:]) - registered)
if missing:
    raise SystemExit(f"missing required_file_contracts: {', '.join(missing)}")
PY
}

# Guidance assertions name both the inspected file and the literal text on failure.
# Order selects one-based occurrences, optionally after the first following marker.
assert_guidance_text() {
  python3 - "$@" <<'PYTHON'
import pathlib
import sys

mode, filename, phrase, *args = sys.argv[1:]
try:
    lines = pathlib.Path(filename).read_text().splitlines()
except OSError as error:
    raise SystemExit(f"{filename}: could not inspect {phrase!r}: {error}")

if mode == "required":
    if not any(phrase in line for line in lines):
        raise SystemExit(f"{filename}: missing required phrase {phrase!r}")
elif mode == "absent":
    if any(phrase in line for line in lines):
        raise SystemExit(f"{filename}: forbidden phrase present {phrase!r}")
elif mode == "count":
    expected, *within = args
    count = sum(phrase in line and (not within or within[0] in line) for line in lines)
    if count != int(expected):
        raise SystemExit(f"{filename}: expected {expected} lines containing {phrase!r}, found {count}; filter={within!r}")
elif mode == "order":
    later, *options = args
    first_occurrence, later_occurrence = (int(value) for value in (options + ["1", "1"])[:2])
    following = options[2] if len(options) > 2 else None
    start = 0
    if following is not None:
        markers = [index + 1 for index, line in enumerate(lines) if following in line]
        if not markers:
            raise SystemExit(f"{filename}: missing order boundary {following!r} for {phrase!r} before {later!r}")
        start = markers[0]
    positions = [[index for index, line in enumerate(lines[start:], start) if item in line] for item in (phrase, later)]
    if len(positions[0]) < first_occurrence or len(positions[1]) < later_occurrence:
        raise SystemExit(f"{filename}: missing occurrence in order check {phrase!r} ({first_occurrence}) before {later!r} ({later_occurrence})")
    if positions[0][first_occurrence - 1] >= positions[1][later_occurrence - 1]:
        raise SystemExit(f"{filename}: expected {phrase!r} ({first_occurrence}) before {later!r} ({later_occurrence})")
else:
    raise SystemExit(f"Unknown guidance assertion: {mode}")
PYTHON
}

assert_required_text() { assert_guidance_text required "$@"; }
assert_absent_text() { assert_guidance_text absent "$@"; }
assert_text_count() { assert_guidance_text count "$@"; }
assert_text_order() { assert_guidance_text order "$@"; }

# Fixed-string checks for embedded `run bash -c` blocks, where a failed `grep -q` prints nothing.
# Both take grep's -x, -i, -E, -G and -r options, then the phrase and its files, or read stdin.
# A failure names the phrase and the files. They are exported so the embedded shell can call them.
pin() {
  _pin_scan "$@" && return 0
  echo "missing $_pin_description"
  return 1
}

pin_absent() {
  local scan_status=0
  _pin_scan "$@" || scan_status=$?
  case "$scan_status" in
    0) echo "unexpected $_pin_description" ;;
    1) return 0 ;;
    *) echo "could not check $_pin_description" ;;
  esac
  return 1
}

_pin_scan() {
  local matcher=-F
  local -a options=(-q)
  while [ "$#" -gt 0 ]; do
    case "$1" in
      -E | -G) matcher="$1" ;;
      -x | -i | -r) options+=("$1") ;;
      --)
        shift
        break
        ;;
      *) break ;;
    esac
    shift
  done
  _pin_description="phrase '$1' in ${*:2}"
  [ "$#" -gt 1 ] || _pin_description="phrase '$1' in standard input"
  grep "$matcher" "${options[@]}" -- "$@"
}
export -f pin pin_absent _pin_scan

# Check that one paragraph, list item, or table row of a Markdown section names every concept.
# Usage: assert_concepts FILE SECTION_HEADING_REGEX CONCEPT...
# A concept is a word or phrase with optional `|` alternatives, matched in any order and inflection.
# Prefer it to a literal phrase for behavior, so rewording an instruction does not break the suite.
assert_concepts() {
  python3 "${CLAUDE_PLUGIN_ROOT}/tests/test_helper/guidance_contracts.py" concepts "$@"
}
export -f assert_concepts

# Configure a fixture independently of the contributor's global signing settings.
configure_test_git_repo() {
  local work_dir="$1"
  git -C "$work_dir" config --local user.email "test@example.com" || return 1
  git -C "$work_dir" config --local user.name "Test User" || return 1
  git -C "$work_dir" config --local commit.gpgsign false || return 1
  git -C "$work_dir" config --local tag.gpgsign false || return 1
}

# Initialize a fixture without a seed commit. Extra arguments are Git init options.
init_empty_test_git_repo() {
  local work_dir="$1"
  shift
  git init -q "$@" "$work_dir" || return 1
  configure_test_git_repo "$work_dir"
}

# Clone a fixture and apply the local settings that Git clone does not copy.
clone_test_git_repo() {
  local origin="$1"
  local work_dir="$2"
  shift 2
  git clone -q "$@" "$origin" "$work_dir" || return 1
  configure_test_git_repo "$work_dir"
}

# Helper: Create a deterministic local Git repository for fixtures.
#
# Usage: init_test_git_repo <work-dir> [--origin <bare-path>] [--file <name>]
#
#   --origin <bare-path>  Initialize a bare repository at <bare-path>, clone it into
#                         <work-dir>, and push the initial commit so main tracks
#                         origin/main. Omit to initialize <work-dir> standalone.
#   --file <name>         File committed by the initial commit (default: tracked.txt).
#
# On success, the result has repository-local user.name/user.email, commit and tag
# signing disabled, and a single "initial" commit on main, so fixtures behave the same
# under a contributor's global commit.gpgsign, tag.gpgsign, and init.defaultBranch.
# Global configuration is never modified, and the caller's working directory is
# unchanged -- cd into <work-dir> before running further Git commands.
init_test_git_repo() {
  local work_dir="$1"
  local origin=""
  local initial_file="tracked.txt"
  shift

  while [ "$#" -gt 0 ]; do
    case "$1" in
    --origin)
      if [ "$#" -lt 2 ]; then
        printf 'init_test_git_repo: option requires a value: %s\n' "$1" >&2
        return 1
      fi
      origin="$2"
      shift 2
      ;;
    --file)
      if [ "$#" -lt 2 ]; then
        printf 'init_test_git_repo: option requires a value: %s\n' "$1" >&2
        return 1
      fi
      initial_file="$2"
      shift 2
      ;;
    *)
      printf 'init_test_git_repo: unknown option: %s\n' "$1" >&2
      return 1
      ;;
    esac
  done

  if [ -n "$origin" ]; then
    init_empty_test_git_repo "$origin" --bare || return 1
    clone_test_git_repo "$origin" "$work_dir" || return 1
  else
    init_empty_test_git_repo "$work_dir" || return 1
  fi

  printf 'base\n' >"$work_dir/$initial_file" || return 1
  git -C "$work_dir" add "$initial_file" || return 1
  git -C "$work_dir" commit -m "initial" >/dev/null || return 1
  git -C "$work_dir" branch -M main || return 1

  if [ -n "$origin" ]; then
    git -C "$work_dir" push -u origin main >/dev/null 2>&1 || return 1
  fi
}

# Helper: Create JSON input for block-rm-rf hook
make_bash_input() {
  local cmd="$1"
  jq -n --arg cmd "$cmd" '{tool_input:{command:$cmd}}'
}

# Helper: Check if output indicates a block decision (exit 2 + stderr message)
# Bats run sets status and output.
# shellcheck disable=SC2154
is_blocked() {
  [ "$status" -eq 2 ] && [ -n "$output" ]
}

# Helper: Check if output is empty (allowed)
is_allowed() {
  [ -z "$output" ] || [ "$output" = "{}" ]
}

# Helper: Run a command-safety hook with command metadata.
run_safety_hook() {
  local hook="$1"
  local cmd="$2"
  make_bash_input "$cmd" | bash "$hook"
}

_prepare_safety_hook_plugin_root() {
  local plugin_root="$1"

  mkdir -p "$plugin_root/hooks/lib" "$plugin_root/scripts/lib"
  cp -R "$HOOKS_DIR/lib/hook_runtime" "$plugin_root/hooks/lib/"
  cp "$HOOKS_DIR/lib/"{check-enabled.sh,run_hook.py,run-safety-hook.sh} "$plugin_root/hooks/lib/"
  cp "$HOOKS_DIR/../scripts/lib/"{trackbed-paths.sh,review-artifacts.sh} "$plugin_root/scripts/lib/"
  cp "$HOOKS_DIR/confirm-review-artifacts.txt" "$plugin_root/hooks/"
}

# Run the real parser and policy with Python and Git available but no jq.
run_safety_hook_without_jq() {
  local hook="$1"
  local cmd="$2"
  local fake_bin="$BATS_TEST_TMPDIR/no-jq-bin"

  mkdir -p "$fake_bin"
  ln -s "$(command -v python3)" "$fake_bin/python3"
  ln -s "$(command -v git)" "$fake_bin/git"
  ln -s /bin/bash "$fake_bin/bash"
  make_bash_input "$cmd" | env PATH="$fake_bin" /bin/bash "$hook"
}

run_disabled_safety_hook_without_python() {
  local hook="$1"
  local hook_id="$2"
  local cmd="$3"
  local fake_bin="$BATS_TEST_TMPDIR/disabled-bin"
  local state="$BATS_TEST_TMPDIR/disabled-state.json"

  mkdir -p "$fake_bin"
  ln -s "$(command -v cat)" "$fake_bin/cat"
  printf '%s\n' "{\"disabled\":[\"$hook_id\"]}" >"$state"
  make_bash_input "$cmd" | env PATH="$fake_bin" TRACKBED_HOOK_STATE_FILE="$state" /bin/bash "$hook"
}

# Helper: Exercise the fail-closed path when python3 is unavailable.
run_safety_hook_without_python() {
  local hook="$1"
  local cmd="$2"
  local fake_bin="$BATS_TEST_TMPDIR/no-python-bin"
  local command_name command_path

  rm -rf "$fake_bin"
  mkdir -p "$fake_bin"
  for command_name in bash jq cat grep sed; do
    command_path="$(command -v "$command_name")"
    ln -s "$command_path" "$fake_bin/$command_name"
  done
  make_bash_input "$cmd" | env PATH="$fake_bin" CLAUDE_PLUGIN_ROOT="$CLAUDE_PLUGIN_ROOT" "$fake_bin/bash" "$hook"
}

# Exercise a launcher that can invoke Python but cannot start the runtime.
run_safety_hook_without_runtime() {
  local hook="$1"
  local cmd="$2"
  local plugin_root="$BATS_TEST_TMPDIR/missing-runtime-plugin"

  mkdir -p "$plugin_root/hooks/lib"
  cp "$HOOKS_DIR/lib/run-safety-hook.sh" "$plugin_root/hooks/lib/"
  printf '%s\n' 'raise SystemExit(1)' >"$plugin_root/hooks/lib/run_hook.py"
  make_bash_input "$cmd" | env CLAUDE_PLUGIN_ROOT="$plugin_root" bash "$hook"
}

# Exercise a runtime whose Python parser package is unavailable.
run_safety_hook_without_python_parser() {
  local hook="$1"
  local cmd="$2"
  local plugin_root="$BATS_TEST_TMPDIR/missing-python-parser-plugin"

  _prepare_safety_hook_plugin_root "$plugin_root"
  make_bash_input "$cmd" | env CLAUDE_PLUGIN_ROOT="$plugin_root" bash "$hook"
}

# Replace only the parser's return value inside an isolated copy of the plugin.
run_safety_hook_with_parser_output() {
  local hook="$1"
  local cmd="$2"
  local parser_output="$3"
  local plugin_root

  plugin_root="$(mktemp -d "$BATS_TEST_TMPDIR/parser-output-plugin.XXXXXX")"
  _prepare_safety_hook_plugin_root "$plugin_root"
  cp -R "$HOOKS_DIR/lib/command_safety" "$plugin_root/hooks/lib/"
  if [[ "$hook" == */block-rm-rf.sh ]]; then
    cat >>"$plugin_root/hooks/lib/command_safety/rm_rf.py" <<'PYTHON'

def deletion_reason(command):
    import json
    import os

    return json.loads(os.environ["SAFETY_HOOK_TEST_PARSER_OUTPUT"])
PYTHON
  else
    cat >>"$plugin_root/hooks/lib/command_safety/commit.py" <<'PYTHON'

def commit_contexts(command, parse_error_reason):
    import json
    import os

    return json.loads(os.environ["SAFETY_HOOK_TEST_PARSER_OUTPUT"])
PYTHON
  fi
  make_bash_input "$cmd" |
    env SAFETY_HOOK_TEST_PARSER_OUTPUT="$parser_output" CLAUDE_PLUGIN_ROOT="$plugin_root" bash "$hook"
}

# Helper: Emit the supported cross-policy command-prefix matrix for a payload.
safety_command_prefix_matrix() {
  local payload="$1"

  printf '%s\n' \
    "$payload" \
    "timeout 1 $payload" \
    "timeout -s KILL 1 $payload" \
    "nice -n 10 $payload" \
    "env FOO=bar $payload" \
    "env -S \"$payload\"" \
    "env --split-string=\"$payload\"" \
    "nohup $payload" \
    "exec $payload" \
    "exec -c $payload" \
    "exec -cl $payload" \
    "sudo FOO=bar $payload" \
    "time FOO=bar $payload" \
    "timeout 1 nice -n 10 env FOO=bar bash -c '$payload'"
}

# Helper: Emit malformed command prefixes that every safety policy rejects.
safety_malformed_prefix_matrix() {
  local payload="$1"

  printf '%s\n' \
    "timeout 1 bash -c \$'$payload" \
    "nice -n 10 env FOO=bar bash -c \$'$payload" \
    "env -S '\"$payload'" \
    "env --split-string='\"$payload'"
}

# Helper: Create JSON input for auto-format hook
make_format_input() {
  local path="$1"
  jq -n --arg path "$path" '{tool_input:{file_path:$path}}'
}

# Helper: Check if output contains systemMessage
has_system_message() {
  [[ "$output" == *'"systemMessage"'* ]]
}

# Helper: Check if output indicates no formatter
has_no_formatter() {
  [[ "$output" == *'No formatter'* ]]
}

# Helper: Check if output indicates every attempted formatter failed
has_formatter_failure() {
  [[ "$output" == *'Formatter failed'* ]]
}

# Helper: Assert $output is valid JSON (a hook must always emit valid JSON,
# even for adversarial input such as quotes, backslashes, control characters,
# or values that look like command-line flags).
assert_valid_json() {
  printf '%s' "$output" | jq -e . >/dev/null
}
