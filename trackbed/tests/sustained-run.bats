#!/usr/bin/env bats
# Runs hooks/sustained-run.sh as the host does. The blocking rules and the ledger are
# covered in tests/python/test_sustained_run.py.

setup() {
  PLUGIN_ROOT="$BATS_TEST_DIRNAME/.."
  HOOK="$PLUGIN_ROOT/hooks/sustained-run.sh"
  PROJECT="$BATS_TEST_TMPDIR/project"
  mkdir -p "$PROJECT"
  export CLAUDE_PLUGIN_ROOT="$PLUGIN_ROOT"
  export TRACKBED_HOOK_STATE_FILE="$BATS_TEST_TMPDIR/hook-state.json"
  export CLAUDE_CODE_SESSION_ID="owner"
  unset CODEX_THREAD_ID CLAUDE_PROJECT_DIR CONDUCTOR_WORKSPACE_PATH
  cd "$PROJECT"
  git init -q
  python3 "$PLUGIN_ROOT/skills/workflow:sustain-work/scripts/run.py" start --budget 1h --name probe --task "Decide X" > /dev/null
}

stop_event() {
  printf '{"hook_event_name":"Stop","session_id":"%s","cwd":"%s"}' "$1" "$PROJECT" | bash "$HOOK"
}

@test "registers the hook for every stop" {
  run jq -e '.hooks.Stop[].hooks[] | select(.type == "command" and .command == "bash ${CLAUDE_PLUGIN_ROOT}/hooks/sustained-run.sh")' \
    "$PLUGIN_ROOT/hooks/hooks.json"

  [ "$status" -eq 0 ]
}

@test "sends the owning session back to work and leaves other sessions alone" {
  run stop_event owner
  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e '.decision == "block" and (.reason | contains("remain"))'

  run stop_event another
  [ "$status" -eq 0 ]
  [ "$output" = "{}" ]
}

@test "does nothing when toggled off" {
  printf '{"disabled":["sustained-run"]}\n' > "$TRACKBED_HOOK_STATE_FILE"

  run stop_event owner

  [ "$status" -eq 0 ]
  [ "$output" = "{}" ]
}
