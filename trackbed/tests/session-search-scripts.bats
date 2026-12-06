#!/usr/bin/env bats

bats_require_minimum_version 1.5.0

setup() {
	SCRIPTS="$BATS_TEST_DIRNAME/../skills/session:automate-repeats/scripts"
	TEST_DIR=$(mktemp -d)
}

teardown() {
	rm -rf "$TEST_DIR"
}

write_codex_session() {
	cat >"$TEST_DIR/codex.jsonl" <<'JSONL'
{"timestamp":"2026-06-06T10:00:00Z","type":"session_meta","payload":{"cwd":"/tmp/demo-repo","id":"codex-test-session","timestamp":"2026-06-06T10:00:00Z","source":"codex"}}
{"timestamp":"2026-06-06T10:01:00Z","type":"turn_context","payload":{"cwd":"/tmp/demo-repo","model":"gpt-test"}}
{"timestamp":"2026-06-06T10:02:00Z","type":"event_msg","payload":{"type":"user_message","message":"Please debug the auth script. API_KEY=sk-abcdefghijklmnopqrstuvwxyz123456"}}
{"timestamp":"2026-06-06T10:03:00Z","type":"response_item","payload":{"type":"message","role":"assistant","content":[{"type":"output_text","text":"I will inspect the failing auth command and avoid exposing secrets."}]}}
{"timestamp":"2026-06-06T10:04:00Z","type":"event_msg","payload":{"type":"exec_command_end","command":["zsh","-lc","curl -H 'Authorization: Bearer supersecret1234567890' https://example.invalid"],"aggregated_output":"Process exited with code 1\nAuthorization: Bearer supersecret1234567890 failed","stderr":"Authorization: Bearer supersecret1234567890 failed"}}
JSONL
}

@test "discover-sessions exits cleanly when no session stores exist" {
	mkdir -p "$TEST_DIR/home"

	run env -u CLAUDE_CONFIG_DIR -u CODEX_HOME HOME="$TEST_DIR/home" bash "$SCRIPTS/discover-sessions.sh" demo-repo 1

	[ "$status" -eq 0 ]
	[ "$output" = "" ]
}

@test "extract-metadata filters by cwd and keyword without content output" {
	write_codex_session

	run python3 "$SCRIPTS/extract-metadata.py" --cwd-filter demo-repo --keyword debug "$TEST_DIR/codex.jsonl"

	[ "$status" -eq 0 ]
	grep -qF '"platform": "codex"' <<<"$output"
	grep -qF '"match_count": 1' <<<"$output"
	grep -qF '"files_matched": 1' <<<"$output"
	! grep -qF 'sk-abcdefghijklmnopqrstuvwxyz123456' <<<"$output" || false
}

@test "extract-metadata rejects unknown and abbreviated options" {
  run python3 "$SCRIPTS/extract-metadata.py" --key debug
  [ "$status" -eq 2 ]
  [[ "$output" == *"usage:"*"unrecognized arguments:"*"--key"* ]] || false
}

@test "extract-metadata rejects misspelled options that contain spaces" {
  run --separate-stderr python3 "$SCRIPTS/extract-metadata.py" '--keywrod=demo file.jsonl'
  [ "$status" -eq 2 ]
  [ -z "$output" ]
  [[ "$stderr" == *"usage:"*"unrecognized arguments: --keywrod"* ]] || false

  run --separate-stderr python3 "$SCRIPTS/extract-metadata.py" --keyword '--keywrod=demo file.jsonl'
  [ "$status" -eq 2 ]
  [ -z "$output" ]
  [[ "$stderr" == *"usage:"*"unrecognized arguments: --keywrod"* ]] || false
}

@test "extract-metadata escapes control characters in argument errors" {
  local argument
  for argument in $'-export\r\033.jsonl' $'-export\r\033 copy.jsonl'; do
    run --separate-stderr python3 "$SCRIPTS/extract-metadata.py" "$argument"
    [ "$status" -eq 2 ]
    [ -z "$output" ]
    [[ "$stderr" == *"usage:"*"unrecognized arguments: -export\r\x1b"* ]] || false
    [[ "$stderr" != *$'\r'* && "$stderr" != *$'\033'* ]] || false
  done
}

@test "extract-metadata accepts repeated filters between transcript paths" {
  write_codex_session
  sed 's/demo-repo/other repo/g; s/codex-test-session/other-session/g' "$TEST_DIR/codex.jsonl" >"$TEST_DIR/other repo.jsonl"
  sed 's/demo-repo/excluded-repo/g; s/codex-test-session/excluded-session/g' "$TEST_DIR/codex.jsonl" >"$TEST_DIR/excluded.jsonl"

  run python3 "$SCRIPTS/extract-metadata.py" "$TEST_DIR/codex.jsonl" \
    --cwd-filter demo-repo '--cwd-filter=other repo' '--keyword=debug the auth' \
    "$TEST_DIR/other repo.jsonl" "$TEST_DIR/excluded.jsonl"

  [ "$status" -eq 0 ]
  [[ "$output" == *'"session": "codex-test-session"'* ]] || false
  [[ "$output" == *'"session": "other-session"'* ]] || false
  [[ "$output" != *'"session": "excluded-session"'* ]] || false
  [[ "$output" == *'"files_processed": 3'* ]] || false
}

@test "extract-metadata rejects stray positionals" {
  write_codex_session

  run --separate-stderr python3 "$SCRIPTS/extract-metadata.py" --keyword debug "$TEST_DIR/codex.jsonl" extra
  [ "$status" -eq 2 ]
  [ -z "$output" ]
  [[ "$stderr" == *"usage:"*"expected a .jsonl file"* ]] || false
}

@test "extract-metadata accepts a literal dash followed by a space" {
  write_codex_session
  cd "$TEST_DIR"
  sed 's/demo-repo/- project/g' codex.jsonl >"./- transcript.jsonl"

  run python3 "$SCRIPTS/extract-metadata.py" --cwd-filter '- project' '- transcript.jsonl'

  [ "$status" -eq 0 ]
  [[ "$output" == *'"session": "codex-test-session"'* ]] || false
}

@test "extract-metadata accepts dash-prefixed cwd and keyword values" {
  write_codex_session
  sed 's/demo-repo/-archive repo/g; s/Please debug/Please -debug/' "$TEST_DIR/codex.jsonl" >"$TEST_DIR/archive.jsonl"

  run python3 "$SCRIPTS/extract-metadata.py" --cwd-filter '-archive repo' --keyword -debug "$TEST_DIR/archive.jsonl"

  [ "$status" -eq 0 ]
  [[ "$output" == *'"session": "codex-test-session"'* ]] || false
  [[ "$output" == *'"match_count": 1'* ]] || false
}

@test "extract-metadata validates arguments before displaying help" {
  run python3 "$SCRIPTS/extract-metadata.py" --help
  [ "$status" -eq 0 ]
  [[ "$output" == *"usage:"* ]] || false

  run python3 "$SCRIPTS/extract-metadata.py" --help --key
  [ "$status" -eq 2 ]
  [[ "$output" == *"usage:"*"unrecognized arguments: --key"* ]] || false
}

@test "extract-metadata rejects missing option values" {
  run python3 "$SCRIPTS/extract-metadata.py" --cwd-filter --keyword debug
  [ "$status" -eq 2 ]
  [[ "$output" == *"usage:"*"--cwd-filter: expected one argument"* ]] || false

  run python3 "$SCRIPTS/extract-metadata.py" --keyword
  [ "$status" -eq 2 ]
  [[ "$output" == *"usage:"*"--keyword: expected one argument"* ]] || false

  run python3 "$SCRIPTS/extract-metadata.py" --keyword=
  [ "$status" -eq 2 ]
  [[ "$output" == *"usage:"*"--keyword: expected a non-empty value"* ]] || false
}

@test "extract-skeleton writes redacted scratch output" {
	write_codex_session
	out="$TEST_DIR/skeleton.txt"

	run python3 "$SCRIPTS/extract-skeleton.py" --output "$out" <"$TEST_DIR/codex.jsonl"

	[ "$status" -eq 0 ]
	grep -qF '"wrote":' <<<"$output"
	grep -qF '[REDACTED]' "$out"
	! grep -qF 'sk-abcdefghijklmnopqrstuvwxyz123456' "$out" || false
	! grep -qF 'supersecret1234567890' "$out" || false
}

@test "extract-errors writes redacted error output" {
	write_codex_session
	out="$TEST_DIR/errors.txt"

	run python3 "$SCRIPTS/extract-errors.py" --output "$out" <"$TEST_DIR/codex.jsonl"

	[ "$status" -eq 0 ]
	grep -qF '"errors_found": 1' <<<"$output"
	grep -qF '[REDACTED]' "$out"
	! grep -qF 'supersecret1234567890' "$out" || false
}

@test "extract-skill-usage writes only validated skill names" {
	cat >>"$TEST_DIR/codex-skill.jsonl" <<'JSONL'
{"timestamp":"2026-06-06T10:00:00Z","type":"session_meta","payload":{"cwd":"/tmp/demo-repo","id":"codex-skill-session","timestamp":"2026-06-06T10:00:00Z","source":"codex"}}
{"timestamp":"2026-06-06T10:01:00Z","type":"response_item","payload":{"type":"function_call","name":"exec_command","arguments":"{\"cmd\":\"sed -n 1,80p /tmp/.codex/skills/trackbed:session:automate-repeats/SKILL.md\",\"token\":\"sk-abcdefghijklmnopqrstuvwxyz123456\"}"}}
JSONL
	out="$TEST_DIR/skill-usage.json"

	run python3 "$SCRIPTS/extract-skill-usage.py" \
		--known-skill trackbed:session:automate-repeats \
		--output "$out" <"$TEST_DIR/codex-skill.jsonl"

	[ "$status" -eq 0 ]
	grep -qF '"skills": ["trackbed:session:automate-repeats"]' "$out"
	grep -qF '"skill_events": 1' "$out"
	grep -qF '"unknown_skill_events": 0' "$out"
	! grep -qF '/tmp/.codex' "$out" || false
	! grep -qF 'sk-abcdefghijklmnopqrstuvwxyz123456' "$out" || false
}

@test "discover-sessions lists Claude projects by encoded cwd prefix, not repo-name glob" {
	# Claude Code encodes /work/my.repo as -work-my-repo, which a "*my.repo*" glob misses.
	local claude="$TEST_DIR/claude-config/projects"
	mkdir -p "$TEST_DIR/home" "$claude/-work-my-repo/subagents" "$claude/-elsewhere-other"
	touch "$claude/-work-my-repo/a.jsonl" "$claude/-work-my-repo/subagents/d.jsonl" "$claude/-elsewhere-other/c.jsonl"

	run env -u CODEX_HOME HOME="$TEST_DIR/home" CLAUDE_CONFIG_DIR="$TEST_DIR/claude-config" \
		bash "$SCRIPTS/discover-sessions.sh" my.repo 1 --platform claude --cwd-prefix /work/my.repo

	[ "$status" -eq 0 ]
	[ "${#lines[@]}" -eq 1 ]
	[[ "${lines[0]}" == "$claude/-work-my-repo/"*"a.jsonl" ]] || false

	run env -u CODEX_HOME HOME="$TEST_DIR/home" CLAUDE_CONFIG_DIR="$TEST_DIR/claude-config" \
		bash "$SCRIPTS/discover-sessions.sh" my.repo 1 --platform claude

	[ "$status" -eq 0 ]
	[[ "$output" == *"a.jsonl"* ]] || false
	[[ "$output" == *"c.jsonl"* ]] || false
	[[ "$output" != *"d.jsonl"* ]] || false
}

@test "discover-sessions honors CODEX_HOME and lists a shared store once" {
	mkdir -p "$TEST_DIR/home/.agents/sessions/2026"
	touch "$TEST_DIR/home/.agents/sessions/2026/rollout-1.jsonl"

	run env -u CLAUDE_CONFIG_DIR HOME="$TEST_DIR/home" CODEX_HOME="$TEST_DIR/home/.agents" \
		bash "$SCRIPTS/discover-sessions.sh" demo-repo 1 --platform codex

	[ "$status" -eq 0 ]
	[ "$output" = "$TEST_DIR/home/.agents/sessions/2026/rollout-1.jsonl" ]
}

@test "discover-sessions works from a relative zsh invocation with CDPATH" {
  mkdir -p "$TEST_DIR/home/.agents/sessions"
  touch "$TEST_DIR/home/.agents/sessions/rollout-1.jsonl"
  cd "$SCRIPTS/.."

  run env HOME="$TEST_DIR/home" CODEX_HOME="$TEST_DIR/home/.agents" CDPATH=. \
    zsh scripts/discover-sessions.sh demo-repo 1 --platform codex

  [ "$status" -eq 0 ]
  [ "$output" = "$TEST_DIR/home/.agents/sessions/rollout-1.jsonl" ]
}
