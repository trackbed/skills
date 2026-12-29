#!/usr/bin/env bash
#
# Shared shell helpers for standalone scripts.

# Print the contents of a JSON string without its surrounding quotes.
# Bash variables cannot contain NUL, so escape the remaining U+0001–U+001F bytes.
json_escape() {
  local value="$1" code byte escape
  # A Unicode escape avoids differences in how Bash modes handle a doubled backslash.
  value=${value//\\/\\u005c}
  value=${value//\"/\\\"}

  for ((code = 1; code < 32; code++)); do
    printf -v byte '\\%03o' "$code"
    printf -v byte '%b' "$byte"
    printf -v escape '\\u%04x' "$code"
    value=${value//"$byte"/"$escape"}
  done

  printf '%s' "$value"
}

# Print the full object ID length for the current repository's storage format.
git_object_id_length() {
  local object_format
  object_format=$(git rev-parse --show-object-format) || return
  case "$object_format" in
    # Git versions that predate the flag can echo it as an unrecognized argument.
    sha1 | --show-object-format) printf '40\n' ;;
    sha256) printf '64\n' ;;
    *)
      echo "Unsupported Git object format '$object_format'." >&2
      return 1
      ;;
  esac
}

# Check full Git object ID syntax. Omit the length to match either format
# using Bash's regex rules. Pass a length to require lowercase in that format.
is_git_object_id() {
  local oid="$1" length="${2-}"
  if [ "$#" -eq 1 ]; then
    [[ "$oid" =~ ^([0-9a-f]{40}|[0-9a-f]{64})$ ]]
  else
    [ "${#oid}" -eq "$length" ] && [ "$oid" = "${oid%%[!0123456789abcdef]*}" ]
  fi
}

# Required-value failures use a single bare message. Callers with an established
# usage-error contract may pass its exit status and message prefix.
require_value() {
  local flag="$1"
  local value="${2-}"
  local exit_status="${3:-1}"
  local message_prefix="${4-}"
  case "$value" in
    "" | --*)
      echo "${message_prefix}${flag} requires a value" >&2
      exit "$exit_status"
      ;;
  esac
}

# Check for a TCP port from 1 to 65535. Discovery probes use this to skip a bad
# candidate and continue.
is_port() {
  local value="$1"
  case "$value" in
    '' | *[!0-9]*) return 1 ;;
  esac
  [ "$value" -ge 1 ] 2> /dev/null && [ "$value" -le 65535 ] 2> /dev/null
}

# Exit with an error when a port the caller supplied is invalid.
require_explicit_port() {
  local port="$1"
  if ! is_port "$port"; then
    echo "ERROR: explicit port must be between 1 and 65535: $port" >&2
    exit 1
  fi
}

quote_assignment() {
  local name="$1"
  local value="${2-}"
  printf '%s=%q\n' "$name" "$value"
}

# require_scratch_boundary <repo-root> <boundary-relative-path> <path> <error-prefix>
#
# Resolves <path> to a canonical absolute path (expanding "~" and following
# symlinks) and requires it to be <repo-root>/<boundary-relative-path> or a
# path nested beneath it. <repo-root> is canonicalized the same way before
# comparison, so containment is judged on resolved paths rather than literal
# substrings: a path that merely mentions the boundary directory name, or a
# symlink that resolves outside it, is rejected (fail-closed). Prints the
# canonical resolved path on stdout. Exits 1 with an "${error_prefix}..."
# diagnostic on stderr when python3 is unavailable, resolution fails, or the
# resolved path escapes the boundary. Requires python3.
require_scratch_boundary() {
  local repo_root="$1"
  local boundary_relative="$2"
  local path="$3"
  local error_prefix="$4"

  if ! command -v python3 > /dev/null 2>&1; then
    echo "${error_prefix}python3 is required to validate scratch paths" >&2
    exit 1
  fi

  local repo_root_real
  repo_root_real="$(cd "$repo_root" && pwd -P)"
  local boundary_real="$repo_root_real/$boundary_relative"

  local resolved
  if ! resolved="$(
    python3 - "$path" << 'PY'
import sys
from pathlib import Path

try:
    print(Path(sys.argv[1]).expanduser().resolve())
except (OSError, RuntimeError) as exc:
    print(exc, file=sys.stderr)
    sys.exit(1)
PY
  )"; then
    echo "${error_prefix}failed to resolve path: $path" >&2
    exit 1
  fi

  case "$resolved/" in
    "$boundary_real"/*) ;;
    *)
      echo "${error_prefix}path must stay under $boundary_real: $resolved" >&2
      exit 1
      ;;
  esac

  printf '%s\n' "$resolved"
}

# emit_json_object <missing-python-message> (<kind>:<key> <value>)...
#
# Emits one compact JSON object built from ordered key/value pairs on
# stdout. <kind> is "str" for a plain string value, "lines" to split the
# value on newlines into a JSON array of strings, "json" to embed a JSON
# document, or "stdin" to read the next NUL-terminated value from stdin.
# For "stdin", pass an empty placeholder argument. Values are passed as separate argv
# entries, so shell metacharacters in a value are inert. Requires python3.
emit_json_object() {
  local missing_python_message="$1"
  shift

  if ! command -v python3 > /dev/null 2>&1; then
    echo "$missing_python_message" >&2
    exit 1
  fi

  # Keep the callers' argv encoding while excluding local import paths and site hooks.
  PYTHONPATH="" python3 -S -c 'import sys

if sys.path and sys.path[0] == "":
    del sys.path[0]
import json

args = sys.argv[1:]
fields = {}
stdin_values = None
for index in range(0, len(args), 2):
    kind, _, key = args[index].partition(":")
    value = args[index + 1]
    if kind == "json":
        fields[key] = json.loads(value)
    elif kind == "stdin":
        if stdin_values is None:
            raw = sys.stdin.buffer.read().decode("utf-8", "surrogateescape")
            stdin_values = iter(raw.split("\0"))
        fields[key] = next(stdin_values)
    else:
        fields[key] = (value.split("\n") if value else []) if kind == "lines" else value

json.dump(fields, sys.stdout, separators=(",", ":"))
sys.stdout.write("\n")
' "$@"
}

# Initialize the action and check Python before a helper can change the repository.
setup_json_action() {
  JSON_ACTION_PYTHON_ERROR="python3 is required for $1 helper output."
  JSON_ACTION=${2-}
  command -v python3 > /dev/null || {
    echo "$JSON_ACTION_PYTHON_ERROR" >&2
    exit 1
  }
}

json_action_emit() {
  emit_json_object "$JSON_ACTION_PYTHON_ERROR" "$@"
}

json_action_stop() {
  json_action_emit str:status error str:message "$1"
  exit 1
}

json_action_run() {
  local output
  output=$("$@") || json_action_stop "Helper action '$JSON_ACTION' failed. See the command diagnostics."
  printf '%s\0' "$output" | json_action_emit str:status ok stdin:output ""
}

json_action_read_stack() {
  local resolved
  resolved=$("$1/scripts/resolve-stack-membership.sh") || json_action_stop "$2"
  # The packaged resolver emits Bash-quoted assignments.
  eval "$resolved"
}

json_action_emit_stack() {
  json_action_read_stack "$@"
  json_action_emit str:status ok str:membership "$STACK_MEMBERSHIP" \
    str:cli_supported "$STACK_CLI_SUPPORTED" str:cli_available "$STACK_CLI_AVAILABLE" \
    str:pr_number "$STACK_PR_NUMBER" str:number "$STACK_NUMBER"
}

# read_json_string_fields <missing-python-message> <malformed-json-message> \
#   <subject-label> <output-mode> <field>...
#
# Reads one JSON object from stdin, requires each named field to be present
# as a string, and writes each value to stdout in the given order.
# <output-mode> is "nul" to NUL-terminate each value (safe for values that
# contain newlines) or "newline" to newline-terminate each value (callers
# must guarantee their fields never contain NUL or newline bytes). Every
# decoded value is rejected if it contains a NUL byte, since a NUL inside a
# value would otherwise be indistinguishable from a field delimiter.
# Requires python3.
read_json_string_fields() {
  local missing_python_message="$1"
  local malformed_json_message="$2"
  local subject_label="$3"
  local output_mode="$4"
  shift 4

  if ! command -v python3 > /dev/null 2>&1; then
    echo "$missing_python_message" >&2
    exit 1
  fi

  python3 -I -c 'import json
import sys

malformed_message, subject, output_mode, *fields = sys.argv[1:]
if output_mode not in ("nul", "newline"):
    sys.exit(f"read_json_string_fields: unknown output mode {output_mode!r}")

try:
    data = json.loads(sys.stdin.buffer.read().decode("utf-8"))
except (json.JSONDecodeError, UnicodeDecodeError) as exc:
    print(f"{malformed_message}: {exc}", file=sys.stderr)
    sys.exit(1)

if not isinstance(data, dict):
    print(f"{subject} output must be an object", file=sys.stderr)
    sys.exit(1)

results = []
for field in fields:
    value = data.get(field)
    if not isinstance(value, str):
        print(f"{subject} field {field!r} must be a string", file=sys.stderr)
        sys.exit(1)
    if "\0" in value:
        print(f"{subject} field {field!r} must not contain NUL", file=sys.stderr)
        sys.exit(1)
    results.append(value)

terminator = b"\0" if output_mode == "nul" else b"\n"
for value in results:
    sys.stdout.buffer.write(value.encode("utf-8", "surrogateescape") + terminator)
' "$malformed_json_message" "$subject_label" "$output_mode" "$@"
}

run_with_timeout() {
  local timeout_seconds="$1"
  shift

  perl -MTime::HiRes=alarm -e '
    my $timeout = shift @ARGV;
    my $pid = fork();
    die "failed to fork command: $!\n" unless defined $pid;

    if ($pid == 0) {
      setpgrp(0, 0) or die "failed to create command process group: $!\n";
      exec @ARGV;
      die "failed to exec command: $!\n";
    }

    my $terminate_child_group = sub {
      my ($exit_code) = @_;
      kill "KILL", -$pid;
      kill "KILL", $pid;
      waitpid($pid, 0);
      exit $exit_code;
    };
    local $SIG{ALRM} = sub { $terminate_child_group->(124) };
    local $SIG{HUP} = sub { $terminate_child_group->(129) };
    local $SIG{INT} = sub { $terminate_child_group->(130) };
    local $SIG{TERM} = sub { $terminate_child_group->(143) };

    alarm($timeout);
    my $waited = waitpid($pid, 0);
    my $status = $?;
    alarm(0);

    die "failed to wait for command: $!\n" if $waited == -1;
    exit(128 + ($status & 127)) if $status & 127;
    exit(($status >> 8) & 255);
  ' "$timeout_seconds" "$@"
}

noninteractive_git_ssh_command() {
  local ssh_command ssh_path_quote="'\\''"
  # Git's order is GIT_SSH_COMMAND, then core.sshCommand, then GIT_SSH, then ssh.
  # GIT_SSH is an executable path; the other two contain shell syntax.
  if [ -n "${GIT_SSH_COMMAND:-}" ]; then
    ssh_command=$GIT_SSH_COMMAND
  elif ssh_command=$(GIT_OPTIONAL_LOCKS=0 git config --get core.sshCommand 2> /dev/null < /dev/null) && [ -n "$ssh_command" ]; then
    :
  elif [ -n "${GIT_SSH:-}" ]; then
    ssh_command="'${GIT_SSH//\'/$ssh_path_quote}'"
  else
    ssh_command=ssh
  fi
  printf '%s -oBatchMode=yes\n' "$ssh_command"
}

# Apply prompt suppression only to the bounded child command, preserving stdin.
run_review_command() (
  local deadline="$1"
  shift
  export GH_PROMPT_DISABLED=1 GIT_TERMINAL_PROMPT=0 GCM_INTERACTIVE=Never
  GIT_SSH_COMMAND=$(noninteractive_git_ssh_command) || return
  export GIT_SSH_COMMAND
  run_with_timeout "$deadline" "$@"
)
