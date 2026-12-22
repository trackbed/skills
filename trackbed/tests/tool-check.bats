#!/usr/bin/env bats
# Tests for hooks/tool-check.sh. The notice, daily limit, and failure cases are
# covered in tests/python/test_hook_runtime.py.

setup() {
  PLUGIN_ROOT="$BATS_TEST_DIRNAME/.."
  HOOK="$PLUGIN_ROOT/hooks/tool-check.sh"
  FAKE_BIN="$BATS_TEST_TMPDIR/bin"
  mkdir -p "$FAKE_BIN"
  local tool
  for tool in bash sh head sed cat git jq python3; do
    ln -s "$(command -v "$tool")" "$FAKE_BIN/$tool"
  done

  export CLAUDE_PLUGIN_ROOT="$PLUGIN_ROOT"
  export TRACKBED_HOOK_STATE_FILE="$BATS_TEST_TMPDIR/hook-state.json"
  export TRACKBED_TOOL_CHECK_FILE="$BATS_TEST_TMPDIR/tool-check.json"
  unset CONDUCTOR_WORKSPACE_PATH
}

run_hook() {
  printf '%s' '{"hook_event_name":"SessionStart","source":"startup"}' | PATH="$FAKE_BIN" bash "$HOOK"
}

@test "registers the hook for new sessions only" {
  run jq -e '.hooks.SessionStart[] | select(.matcher == "startup") | .hooks[] | select(.type == "command" and .command == "bash ${CLAUDE_PLUGIN_ROOT}/hooks/tool-check.sh")' \
    "$PLUGIN_ROOT/hooks/hooks.json"

  [ "$status" -eq 0 ]
}

@test "reports missing Node.js once, then stays silent" {
  run run_hook

  [ "$status" -eq 0 ]
  printf '%s' "$output" | jq -e 'keys == ["systemMessage"] and (.systemMessage | contains("node is not on this session"))'

  run run_hook

  [ "$status" -eq 0 ]
  [ "$output" = "{}" ]
}

@test "does nothing when toggled off" {
  printf '{"disabled":["tool-check"]}\n' > "$TRACKBED_HOOK_STATE_FILE"

  run run_hook

  [ "$status" -eq 0 ]
  [ "$output" = "{}" ]
  [ ! -e "$TRACKBED_TOOL_CHECK_FILE" ]
}

@test "returns an empty response without Python" {
  rm "$FAKE_BIN/python3"

  run run_hook

  [ "$status" -eq 0 ]
  [ "$output" = "{}" ]
}
