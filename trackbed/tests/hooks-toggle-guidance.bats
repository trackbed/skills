#!/usr/bin/env bats

load 'test_helper/common'

setup() {
	SKILL="$BATS_TEST_DIRNAME/../skills/hooks:toggle/SKILL.md"
	LIB="$BATS_TEST_DIRNAME/../hooks/lib/check-enabled.sh"
	FIXTURE_HOME="$BATS_TEST_TMPDIR/home"
	FIXTURE_XDG="$BATS_TEST_TMPDIR/xdg"
	FIXTURE_PLUGIN="$BATS_TEST_TMPDIR/plugin"
	CURRENT_STATE="$FIXTURE_XDG/trackbed/hook-state.json"
	PREVIOUS_STATE="$FIXTURE_XDG/kramme-cc-workflow/hook-state.json"
	PLUGIN_STATE="$FIXTURE_PLUGIN/hooks/hook-state.json"
}

run_with_state() {
	run env -u TRACKBED_HOOK_STATE_FILE -u KRAMME_HOOK_STATE_FILE \
		HOME="$FIXTURE_HOME" XDG_STATE_HOME="$FIXTURE_XDG" CLAUDE_PLUGIN_ROOT="$FIXTURE_PLUGIN" \
		"$@"
}

assert_resolved_state() {
	local expected="$1"
	shift
	run_with_state "$@" bash -c 'source "$1"; resolve_hook_state_file' _ "$LIB"
	[ "$status" -eq 0 ]
	[ "$output" = "$expected" ]
}

@test "hook toggle follows the documented state file precedence" {
	assert_required_text "$SKILL" 'Resolve the state file the same way `hooks/lib/check-enabled.sh` does, and use that resolved path for every read and write'
	local overrides='If `TRACKBED_HOOK_STATE_FILE` is set, use that path; otherwise use `KRAMME_HOOK_STATE_FILE`'
	local current_location='${XDG_STATE_HOME:-$HOME/.local/state}/trackbed/hook-state.json'
	local previous_location='${XDG_STATE_HOME:-$HOME/.local/state}/kramme-cc-workflow/hook-state.json'
	local plugin_location='${CLAUDE_PLUGIN_ROOT}/hooks/hook-state.json'
	assert_text_order "$SKILL" "$overrides" "$current_location"
	assert_text_order "$SKILL" "$current_location" "$previous_location"
	assert_text_order "$SKILL" "$previous_location" "$plugin_location"

	write_file "$PLUGIN_STATE" <<< '{"disabled":["auto-format"]}'
	assert_resolved_state "$PLUGIN_STATE"

	write_file "$PREVIOUS_STATE" <<< '{"disabled":["update-check"]}'
	assert_resolved_state "$PREVIOUS_STATE"

	write_file "$CURRENT_STATE" <<< '{"disabled":[]}'
	assert_resolved_state "$CURRENT_STATE"

	local legacy_override="$BATS_TEST_TMPDIR/legacy-override.json"
	local current_override="$BATS_TEST_TMPDIR/current-override.json"
	write_file "$legacy_override" <<< '{"disabled":["skill-usage-stats"]}'
	write_file "$current_override" <<< '{"disabled":["conductor-slash-command"]}'
	assert_resolved_state "$legacy_override" env KRAMME_HOOK_STATE_FILE="$legacy_override"
	assert_resolved_state "$current_override" env TRACKBED_HOOK_STATE_FILE="$current_override" \
		KRAMME_HOOK_STATE_FILE="$legacy_override"
}

@test "missing state uses the current default location with hooks enabled" {
	assert_required_text "$SKILL" 'a missing file means all hooks are enabled'
	assert_resolved_state "$CURRENT_STATE"
	assert_resolved_state "$FIXTURE_HOME/.local/state/trackbed/hook-state.json" env -u XDG_STATE_HOME

	run_with_state bash -c 'source "$1"; is_hook_enabled block-rm-rf && is_hook_enabled confirm-review-responses' _ "$LIB"
	[ "$status" -eq 0 ]
	[ ! -e "$CURRENT_STATE" ]
}

@test "malformed state guidance reports the error and offers reset before writes" {
	write_file "$CURRENT_STATE" <<< '{"disabled":["block-rm-rf",]}'
	assert_resolved_state "$CURRENT_STATE"
	run jq empty "$CURRENT_STATE"
	[ "$status" -ne 0 ]

	local invalid_state='If the file exists but is not valid JSON, do not guess'
	assert_required_text "$SKILL" "$invalid_state"
	assert_required_text "$SKILL" 'report it and offer `reset` to restore a clean state'
	assert_text_order "$SKILL" "$invalid_state" 'Write updated JSON back to file'
	assert_required_text "$SKILL" 'Write `{"disabled": []}` to the resolved state file'
}

@test "disabling either enabled guardrail requires confirmation before editing fixture state" {
	write_file "$CURRENT_STATE" <<< '{"disabled":["auto-format"]}'
	assert_resolved_state "$CURRENT_STATE"
	run_with_state bash -c 'source "$1"; is_hook_enabled block-rm-rf && is_hook_enabled confirm-review-responses' _ "$LIB"
	[ "$status" -eq 0 ]

	local guardrails='If the change disables a safety guardrail (`block-rm-rf`, `confirm-review-responses`)'
	assert_required_text "$SKILL" "$guardrails, warn the user which protection is being removed and confirm before writing"
	assert_text_order "$SKILL" "$guardrails" 'Update the `disabled` array'
	assert_text_order "$SKILL" "$guardrails" 'Write updated JSON back to file'
}
