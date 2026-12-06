#!/usr/bin/env bats
# Tests for the guard-pr-create.sh hook and the publish-guard state it reads.

load 'test_helper/common'

setup() {
	HOOK="$BATS_TEST_DIRNAME/../hooks/guard-pr-create.sh"
	GUARD="$BATS_TEST_DIRNAME/../scripts/pr-publish-guard.py"
	export TRACKBED_HOOK_STATE_FILE="$BATS_TEST_TMPDIR/hook-state.json"
	REPO="$BATS_TEST_TMPDIR/repo space"
	git init -q -b feat/x "$REPO"
	git -C "$REPO" -c user.email=t@example.com -c user.name=t commit -q --allow-empty -m init
	printf 'feat(x): add a thing\n' >"$BATS_TEST_TMPDIR/title"
	printf '## What and why\n\nAdds a thing.\n\nCloses SJAK-121\n' >"$BATS_TEST_TMPDIR/body"
	cd "$REPO" || return 1
}

run_hook() {
	run run_safety_hook "$HOOK" "$1"
}

begin_guard() {
	local output
	output=$(python3 "$GUARD" begin --branch feat/x) || return
	RUN_ID=${output##*PR_PUBLISH_GUARD_RUN_ID=}
}

record_receipt() {
	python3 "$GUARD" record --run-id "$RUN_ID" --title-file "$BATS_TEST_TMPDIR/title" \
		--body-file "$BATS_TEST_TMPDIR/body" --linear-issue SJAK-121 >/dev/null
}

guard_file() {
	printf '%s/trackbed/pr-publish-guard.json\n' "$(git rev-parse --absolute-git-dir)"
}

@test "allows Pull Request creation when no ship run is active" {
	run_hook "gh pr create --title x --body y"
	[ "$status" -eq 0 ]
	[ -z "$output" ]
}

@test "blocks a direct gh pr create during a ship run without a receipt" {
	begin_guard
	run_hook 'env GH_PROMPT_DISABLED=1 gh pr create --base main --head feat/x --body-file /tmp/body'
	is_blocked
	[[ "$output" == *"trackbed:pr:create"* ]] || false
	[[ "$output" == *"pr-publish-guard.py\" end --run-id $RUN_ID"* ]] || false
}

@test "blocks REST and GraphQL creation during a ship run" {
	begin_guard
	run_hook 'gh api repos/acme/app/pulls -f title=x -f head=feat/x -f base=main'
	is_blocked
	run_hook "gh api graphql -f query='mutation { createPullRequest(input: {}) { pullRequest { url } } }'"
	is_blocked
	run_hook "gh api -X POST -f title='feat: support A & B' -f head=feat/x -f base=main repos/acme/app/pulls"
	is_blocked
	run_hook 'gh api graphql --input /tmp/create-pr.json'
	is_blocked
}

@test "allows pr:create's standalone help probe during a ship run" {
	begin_guard
	run_hook 'env GH_PROMPT_DISABLED=1 gh pr create --help'
	[ "$status" -eq 0 ]
	[ -z "$output" ]
}

@test "checks a creation command after a shell preamble in its cd worktree" {
	begin_guard
	cd "$BATS_TEST_TMPDIR" || return 1
	command="set -e; cd \"$REPO\" && gh pr create --title x"
	run bash "$HOOK" < <(jq -n --arg cwd "$PWD" --arg command "$command" '{tool_input:{command:$command},cwd:$cwd}')
	is_blocked
}

@test "allows commands that do not create a Pull Request during a ship run" {
	begin_guard
	for command in 'gh pr view --json number' 'gh pr list --head feat/x' \
		'gh api repos/acme/app/pulls/12/comments -f body=thanks' 'git push origin feat/x'; do
		run_hook "$command"
		[ "$status" -eq 0 ]
	done
}

@test "allows creation once trackbed:pr:create recorded a receipt for HEAD" {
	begin_guard
	record_receipt
	run_hook 'gh pr create --title x --body-file /tmp/body'
	[ "$status" -eq 0 ]
	[ -z "$output" ]
}

@test "blocks again after HEAD moves past the receipt" {
	begin_guard
	record_receipt
	git -c user.email=t@example.com -c user.name=t commit -q --allow-empty -m later
	run_hook 'gh pr create --title x'
	is_blocked
}

@test "rejects a receipt recorded before the guard started" {
	run python3 "$GUARD" record --run-id 00000000000000000000000000000000 \
		--title-file "$BATS_TEST_TMPDIR/title" --body-file "$BATS_TEST_TMPDIR/body"
	[ "$status" -eq 1 ]
	begin_guard
	run_hook 'gh pr create --title x'
	is_blocked
}

@test "allows creation on a branch the guard does not name" {
	begin_guard
	git switch -q -c other
	run_hook 'gh pr create --title x'
	[ "$status" -eq 0 ]
}

@test "allows creation after the guard ends or expires" {
	begin_guard
	python3 "$GUARD" end --run-id "$RUN_ID" >/dev/null
	run_hook 'gh pr create --title x'
	[ "$status" -eq 0 ]

	begin_guard
	python3 - "$(guard_file)" <<'PY'
import json, sys
path = sys.argv[1]
record = json.load(open(path))
record["started_at"] -= 25 * 60 * 60
json.dump(record, open(path, "w"))
PY
	run_hook 'gh pr create --title x'
	[ "$status" -eq 0 ]
}

@test "blocks when the guard file cannot be read" {
	begin_guard
	printf 'not json' >"$(guard_file)"
	run_hook 'gh pr create --title x'
	is_blocked
	[[ "$output" == *"Unable to read"* ]] || false
}

@test "reads the repository from the payload cwd" {
	begin_guard
	cd "$BATS_TEST_TMPDIR" || return 1
	run bash "$HOOK" < <(jq -n --arg cwd "$REPO" '{tool_input:{command:"gh pr create --title x"},cwd:$cwd}')
	is_blocked
}

@test "checks a wrapped creation command in its leading cd worktree" {
	begin_guard
	cd "$BATS_TEST_TMPDIR" || return 1
	command="cd \"$REPO\" || exit 1"$'\ngh \\\n  pr create --title x'
	run bash "$HOOK" < <(jq -n --arg cwd "$PWD" --arg command "$command" '{tool_input:{command:$command},cwd:$cwd}')
	is_blocked
}

@test "does nothing when disabled" {
	begin_guard
	printf '{"disabled":["guard-pr-create"]}\n' >"$TRACKBED_HOOK_STATE_FILE"
	run_hook 'gh pr create --title x'
	[ "$status" -eq 0 ]
	[ -z "$output" ]
}

@test "is registered as a Bash PreToolUse hook" {
	run jq -r '.hooks.PreToolUse[] | select(.matcher == "Bash") | .hooks[].command' "$HOOKS_DIR/hooks.json"
	[[ "$output" == *'hooks/guard-pr-create.sh'* ]] || false
}

@test "the shipping contract starts and verifies the guard around trackbed:pr:create" {
	contract="$BATS_TEST_DIRNAME/../shared/implementation/references/pr-shipping-contract.md"
	creation="$BATS_TEST_DIRNAME/../skills/pr:create/references/confirmation-and-creation.md"
	grep -qF 'scripts/pr-publish-guard.py" begin --branch "{work-branch}"' "$contract"
	grep -qF 'scripts/pr-publish-guard.py" verify --pr {pr-number} --run-id "{publish-guard-run-id}"' "$contract"
	grep -qF 'Never create the Pull Request yourself, record a receipt yourself, or end the guard to get past the hook' "$contract"
	grep -qF '**Publish guard**' "$contract"
	grep -qF 'scripts/pr-publish-guard.py" record --run-id "{publish-guard-run-id}" --title-file "{pr-title-file}" --body-file "{pr-publish-body-file}"' "$creation"
}
