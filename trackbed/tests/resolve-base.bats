#!/usr/bin/env bats

load 'test_helper/common'
bats_require_minimum_version 1.5.0

setup() {
	SCRIPT_DIR="$(cd "$BATS_TEST_DIRNAME/.." && pwd)/scripts"
	TMP_DIR="$(mktemp -d)"
	ORIGIN="$TMP_DIR/origin.git"
	WORK="$TMP_DIR/work"
	BIN_DIR="$TMP_DIR/bin"
	mkdir -p "$BIN_DIR"
	write_no_pr_gh
	export PATH="$BIN_DIR:$PATH"

	init_test_git_repo "$WORK" --origin "$ORIGIN"
	cd "$WORK"
	git remote set-head origin main >/dev/null 2>&1
	git switch -c feature >/dev/null 2>&1
}

teardown() {
	if [ -n "${TMP_DIR:-}" ] && [ -d "$TMP_DIR" ]; then
		rm -rf "$TMP_DIR"
	fi
}

write_no_pr_gh() {
	cat >"$BIN_DIR/gh" <<'GH'
#!/bin/sh
echo "no pull requests found for branch \"$(git branch --show-current)\"" >&2
exit 1
GH
	chmod +x "$BIN_DIR/gh"
}

write_broken_gh() {
	cat >"$BIN_DIR/gh" <<'GH'
#!/bin/sh
echo 'failed to connect to api.github.com' >&2
exit 1
GH
	chmod +x "$BIN_DIR/gh"
}

write_gh_base() {
	local branch="$1"
	cat >"$BIN_DIR/gh" <<GH
#!/bin/sh
if [ "\$*" = "pr view --json baseRefName --jq .baseRefName" ]; then
  if [ "\${GH_PROMPT_DISABLED:-}" != "1" ]; then
    exit 3
  fi
  printf '%s\n' "$branch"
  exit 0
fi
exit 1
GH
	chmod +x "$BIN_DIR/gh"
}

write_git_fetch_env_assertion() {
	local real_git
	real_git="${CONDUCTOR_REAL_GIT_PATH:-$(command -v git)}"
	cat >"$BIN_DIR/git" <<GIT
#!/bin/sh
if [ "\$1" = "fetch" ]; then
  if [ "\${GIT_TERMINAL_PROMPT:-}" != "0" ]; then
    echo "missing GIT_TERMINAL_PROMPT=0" >&2
    exit 86
  fi
  if [ "\${GCM_INTERACTIVE:-}" != "Never" ]; then
    echo "missing GCM_INTERACTIVE=Never" >&2
    exit 86
  fi
  case "\${GIT_SSH_COMMAND:-}" in
    *"-oBatchMode=yes"*) ;;
    *)
      echo "missing SSH BatchMode" >&2
      exit 86
      ;;
  esac
  if [ -n "\${EXPECTED_GIT_SSH_COMMAND_FRAGMENT:-}" ]; then
    case "\${GIT_SSH_COMMAND:-}" in
      *"\${EXPECTED_GIT_SSH_COMMAND_FRAGMENT}"*) ;;
      *)
        echo "missing caller SSH command" >&2
        exit 86
        ;;
    esac
  fi
fi
exec "$real_git" "\$@"
GIT
	chmod +x "$BIN_DIR/git"
}

write_slow_git_fetch() {
	local real_git
	real_git="${CONDUCTOR_REAL_GIT_PATH:-$(command -v git)}"
	cat >"$BIN_DIR/git" <<GIT
#!/bin/sh
if [ "\$1" = "fetch" ]; then
  if [ -n "\${MOCK_GIT_FETCH_CHILD_MARKER:-}" ]; then
    sh -c 'sleep "\$1"; printf alive > "\$2"' sh "\${MOCK_GIT_FETCH_CHILD_SLEEP_SECONDS:-0.2}" "\$MOCK_GIT_FETCH_CHILD_MARKER" &
    wait
    exit 87
  fi
  sleep "\${MOCK_GIT_FETCH_SLEEP_SECONDS:-1}"
  exit 87
fi
exec "$real_git" "\$@"
GIT
	chmod +x "$BIN_DIR/git"
}

json_value() {
	local key="$1"
	JSON_OUTPUT="$output" python3 - "$key" <<'PY'
import json
import os
import sys

print(json.loads(os.environ["JSON_OUTPUT"])[sys.argv[1]])
PY
}

json_keys() {
	JSON_OUTPUT="$output" python3 - <<'PY'
import json
import os

print("\n".join(json.loads(os.environ["JSON_OUTPUT"]).keys()))
PY
}

commit_file() {
	local file="$1"
	local content="$2"
	local message="$3"
	printf '%s\n' "$content" >"$file"
	git add "$file"
	git commit -m "$message" >/dev/null
}

create_remote_branch() {
	local branch="$1"
	git branch "$branch" main
	git push origin "$branch" >/dev/null 2>&1
	git fetch origin "$branch:refs/remotes/origin/$branch" >/dev/null 2>&1
}

delete_origin_head() {
	git symbolic-ref --delete refs/remotes/origin/HEAD
}

@test "resolves origin HEAD and prints JSON by default or with --format json" {
	local -a args=(--strict)
	for mode in default explicit; do
		if [ "$mode" = explicit ]; then
			args+=(--format json)
		fi
		run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" "${args[@]}"

		[ "$status" -eq 0 ]
		[ "$(json_keys)" = $'base_ref\nbase_branch\nbase_remote\nmerge_base' ]
		[ "$(json_value base_ref)" = "refs/remotes/origin/main" ]
		[ "$(json_value base_branch)" = main ]
		[ "$(json_value base_remote)" = origin ]
		[ "$(json_value merge_base)" = "$(git merge-base origin/main HEAD)" ]
	done
}

@test "json format treats shell metacharacters as data" {
	local branch='topic-$(touch${IFS}$PWNED_FILE)'
	export PWNED_FILE="$TMP_DIR/json-pwned"
	create_remote_branch "$branch"

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --format json --base "$branch"

	[ "$status" -eq 0 ]
	[ "$(json_value base_branch)" = "$branch" ]
	[ ! -e "$PWNED_FILE" ]
}

@test "sourced helper uses the PR target by default and bypasses it in workbench mode" {
	create_remote_branch release
	git config trackbed.baseBranch main
	write_gh_base release
	source "$SCRIPT_DIR/lib/resolve-base.sh"

	resolve_base
	[ "$BASE_REF" = refs/remotes/origin/release ]
	[ "$BASE_BRANCH" = release ]
	[ "$MERGE_BASE" = "$(git merge-base "$BASE_REF" HEAD)" ]

	resolve_base '' '' --workbench
	[ "$BASE_REF" = refs/remotes/origin/main ]
	[ "$BASE_BRANCH" = main ]
}

@test "sourced helper sets the explicit base literally and forwards a pinned commit" {
	local branch='topic-$(touch${IFS}$PWNED_FILE)'
	local pinned_base
	export PWNED_FILE="$TMP_DIR/helper-pwned"
	create_remote_branch "$branch"
	pinned_base="$(git rev-parse HEAD)"
	source "$SCRIPT_DIR/lib/resolve-base.sh"

	resolve_base "$branch"
	[ "$BASE_REF" = "refs/remotes/origin/$branch" ]
	[ "$BASE_BRANCH" = "$branch" ]
	[ ! -e "$PWNED_FILE" ]

	write_broken_gh
	resolve_base "$branch" "$pinned_base"
	[ "$BASE_REF" = "$pinned_base" ]
	[ "$BASE_BRANCH" = "$branch" ]
	[ "$MERGE_BASE" = "$pinned_base" ]

	commit_file "feature.txt" "feature" "advance feature"
	resolve_base "$pinned_base"
	[ "$BASE_REF" = "$pinned_base" ]
	[ -z "$BASE_BRANCH" ]
	[ "$MERGE_BASE" = "$pinned_base" ]
}

@test "sourced helper works from Bash stdin with a checkout-local json module" {
	: >json.py
	run env PYTHONIOENCODING=utf-7 bash -s -- "$SCRIPT_DIR/lib/resolve-base.sh" "$(git rev-parse HEAD)" <<'BASH'
set -euo pipefail
source "$1"
resolve_base release+next "$2"
printf '%s\n' "$BASE_REF" "$BASE_BRANCH" "$MERGE_BASE"
BASH

	[ "$status" -eq 0 ]
	[ "${lines[0]}" = "$(git rev-parse HEAD)" ]
	[ "${lines[1]}" = release+next ]
	[ "${lines[2]}" = "${lines[0]}" ]
}

@test "sourced helper preserves Git ref bytes across locale encodings" {
	local utf8_locale ref_locale utf8_mode resolved_json
	local branch=$'release-\351' python_branch=$'release-\303\251'
	utf8_locale="$(locale -a | awk 'tolower($0) ~ /utf-?8/ && !found++ { print }')"
	[ -n "$utf8_locale" ] || skip "UTF-8 locale unavailable"
	local -a ref_locales=("$utf8_locale")
	if LC_ALL=en_US.ISO-8859-1 locale charmap 2>/dev/null | grep -Eq '^ISO-?8859-1$'; then
		ref_locales+=(en_US.ISO-8859-1)
	fi
	if ! git branch "$branch" main; then
		skip "Git cannot store this ref on the test filesystem"
	fi
	git push origin "$branch" >/dev/null 2>&1
	create_remote_branch "$python_branch"
	source "$SCRIPT_DIR/lib/resolve-base.sh"

	for ref_locale in "${ref_locales[@]}"; do
		LC_ALL="$ref_locale" PYTHONUTF8=0 resolve_base "$branch"
		[ "$BASE_REF" = "refs/remotes/origin/$branch" ]
		[ "$BASE_BRANCH" = "$branch" ]
		for utf8_mode in 0 1; do
			resolved_json="$(LC_ALL="$ref_locale" PYTHONUTF8="$utf8_mode" "$SCRIPT_DIR/resolve-base.sh" --base "$python_branch" --format json)"
			LC_ALL="$ref_locale" PYTHONUTF8="$utf8_mode" python3 -c 'import json, sys
assert json.load(sys.stdin)["base_branch"] == sys.argv[1]
' "$python_branch" <<<"$resolved_json"
		done
	done
}

@test "sourced helper uses the cached base after a fetch failure only in tolerant mode" {
	git remote set-url origin "$TMP_DIR/missing-origin.git"
	source "$SCRIPT_DIR/lib/resolve-base.sh"

	run --separate-stderr resolve_base main

	[ "$status" -eq 1 ]
	[[ "$stderr" == *"Failed to fetch origin/main"* ]] || false

	resolve_base main '' --tolerate-fetch-failure
	[ "$BASE_REF" = refs/remotes/origin/main ]
	[ "$BASE_BRANCH" = main ]
	[ "$MERGE_BASE" = "$(git merge-base origin/main HEAD)" ]
}

@test "sourced helper leaves the caller's values intact on malformed output" {
	mkdir -p "$TMP_DIR/scripts/lib"
	cp "$SCRIPT_DIR/lib/"{resolve-base,shell-helpers}.sh "$TMP_DIR/scripts/lib/"
	cat >"$TMP_DIR/scripts/resolve-base.sh" <<'SH'
#!/bin/sh
printf '%s\n' '{"base_ref":"new-ref","base_branch":"new-branch","merge_base":null}'
SH
	chmod +x "$TMP_DIR/scripts/resolve-base.sh"
	source "$TMP_DIR/scripts/lib/resolve-base.sh"
	BASE_REF=old-ref BASE_BRANCH=old-branch MERGE_BASE=old-merge-base

	! resolve_base || false
	[ "$BASE_REF" = old-ref ]
	[ "$BASE_BRANCH" = old-branch ]
	[ "$MERGE_BASE" = old-merge-base ]
}

@test "pinned base commit skips refetch and remains stable when remote base moves" {
	local pinned_base
	pinned_base="$(git rev-parse refs/remotes/origin/main)"

	git switch main >/dev/null 2>&1
	commit_file "remote-move.txt" "remote move" "move remote main"
	git push origin main >/dev/null 2>&1
	git switch feature >/dev/null 2>&1

	write_slow_git_fetch
	export MOCK_GIT_FETCH_SLEEP_SECONDS=10
	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --base main --base-commit "$pinned_base"

	[ "$status" -eq 0 ]
	[ "$(json_value base_ref)" = "$pinned_base" ]
	[ "$(json_value base_branch)" = "main" ]
	[ "$(json_value merge_base)" = "$pinned_base" ]
}

@test "pinned base commit rejects non-full and missing OIDs" {
	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --base main --base-commit HEAD
	[ "$status" -eq 1 ]
	[[ "$stderr" == *"--base-commit must be a full 40-character lowercase commit OID"* ]] || false

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --base main --base-commit 0000000000000000000000000000000000000000
	[ "$status" -eq 1 ]
	[[ "$stderr" == *"Pinned base commit '0000000000000000000000000000000000000000' does not resolve locally"* ]] || false
}

@test "pinned SHA-1 base works with Git that predates object format discovery" {
  local base real_git
  base="$(git rev-parse main)"
  real_git="${CONDUCTOR_REAL_GIT_PATH:-$(command -v git)}"
  cat >"$BIN_DIR/git" <<'GIT'
#!/bin/sh
if [ "$*" = 'rev-parse --show-object-format' ]; then
  printf '%s\n' '--show-object-format'
  exit 0
fi
exec "$REAL_GIT" "$@"
GIT
  chmod +x "$BIN_DIR/git"

  run --separate-stderr env REAL_GIT="$real_git" "$SCRIPT_DIR/resolve-base.sh" --base main --base-commit "$base" --format json
  [ "$status" -eq 0 ]
  [ "$(json_value base_ref)" = "$base" ]
}

@test "explicit commit OID base resolves locally without fetching a branch" {
	commit_file "first.txt" "first" "first feature commit"
	local pre_batch_commit
	pre_batch_commit="$(git rev-parse HEAD)"
	commit_file "remediation.txt" "remediation" "remediation commit"
	write_gh_base "main"
	write_slow_git_fetch
	export MOCK_GIT_FETCH_SLEEP_SECONDS=10

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --strict --base "$pre_batch_commit"

	[ "$status" -eq 0 ]
	[ "$(json_value base_ref)" = "$pre_batch_commit" ]
	[ "$(json_value base_branch)" = "" ]
	[ "$(json_value merge_base)" = "$pre_batch_commit" ]
}

@test "explicit commit OID base rejects missing commits and a branch pin" {
	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --base 0000000000000000000000000000000000000000
	[ "$status" -eq 1 ]
	[[ "$stderr" == *"Explicit base commit '0000000000000000000000000000000000000000' does not resolve locally"* ]] || false
	[[ "$stderr" != *"Failed to fetch"* ]] || false

	local head_commit
	head_commit="$(git rev-parse HEAD)"
	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --base "$head_commit" --base-commit "$head_commit"
	[ "$status" -eq 1 ]
	[[ "$stderr" == *"--base-commit pins a branch base; it cannot be combined with a commit OID --base"* ]] || false
}

@test "uses GitHub PR base metadata before origin HEAD" {
	create_remote_branch "develop"
	write_gh_base "develop"

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 0 ]
	[ "$(json_value base_ref)" = "refs/remotes/origin/develop" ]
	[ "$(json_value base_branch)" = "develop" ]
}

@test "GitHub lookup failure cannot fall through to a configured workbench" {
	create_remote_branch development
	git config --local trackbed.baseBranch development
	write_broken_gh

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --strict

	[ "$status" -eq 1 ]
	[[ "$stderr" == *"failed to connect to api.github.com"* ]] || false
	[[ "$stderr" == *"Could not determine whether the current branch has a Pull Request"* ]] || false
	[ -z "$output" ]
}

@test "a no-PR result for another branch cannot select the configured workbench" {
	git config --local trackbed.baseBranch development
	cat >"$BIN_DIR/gh" <<'GH'
#!/bin/sh
echo 'no pull requests found for branch "other"' >&2
exit 1
GH
	chmod +x "$BIN_DIR/gh"

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --strict

	[ "$status" -eq 1 ]
	[[ "$stderr" == *"Could not determine whether the current branch has a Pull Request"* ]] || false
}

@test "GitHub PR base metadata wins over CONDUCTOR_DEFAULT_BRANCH" {
	create_remote_branch "develop"
	write_gh_base "develop"

	run --separate-stderr env CONDUCTOR_DEFAULT_BRANCH=main "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 0 ]
	[ "$(json_value base_ref)" = "refs/remotes/origin/develop" ]
	[ "$(json_value base_branch)" = "develop" ]
}

@test "repository base setting selects development while origin HEAD stays on main" {
	create_remote_branch "development"
	git config --local trackbed.baseBranch development

	run --separate-stderr env CONDUCTOR_DEFAULT_BRANCH=main "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 0 ]
	[ "$(json_value base_ref)" = "refs/remotes/origin/development" ]
	[ "$(json_value base_branch)" = "development" ]
}

@test "the pre-1.0.0 base setting is ignored" {
	create_remote_branch "development"
	create_remote_branch "release"
	git config --local kramme.baseBranch development

	run --separate-stderr env -u CONDUCTOR_DEFAULT_BRANCH "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 0 ]
	[ "$(json_value base_branch)" = "main" ]

	git config --local trackbed.baseBranch release
	run --separate-stderr env CONDUCTOR_DEFAULT_BRANCH=main "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 0 ]
	[ "$(json_value base_branch)" = "release" ]
}

@test "repository base setting keeps main as workbench when Conductor names development" {
	create_remote_branch development
	git config --local trackbed.baseBranch main
	git tag v1 main

	run --separate-stderr env CONDUCTOR_DEFAULT_BRANCH=development "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 0 ]
	[ "$(json_value base_branch)" = "main" ]
	[ "$(json_value base_ref)" = "refs/remotes/origin/main" ]
}

@test "GitHub PR target wins over repository base setting" {
	create_remote_branch "development"
	git config --local trackbed.baseBranch development
	write_gh_base "main"

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 0 ]
	[ "$(json_value base_branch)" = "main" ]
}

@test "new-work mode ignores current PR target and uses repository workbench" {
	create_remote_branch development
	git config --local trackbed.baseBranch development
	write_gh_base main

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --strict --workbench

	[ "$status" -eq 0 ]
	[ "$(json_value base_branch)" = development ]
	[ "$(json_value base_ref)" = refs/remotes/origin/development ]
}

@test "new-work mode keeps main workbench with tag releases despite another PR target" {
	create_remote_branch development
	git config --local trackbed.baseBranch main
	git tag v1 main
	write_gh_base development

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --strict --workbench

	[ "$status" -eq 0 ]
	[ "$(json_value base_branch)" = main ]
	[ "$(json_value base_ref)" = refs/remotes/origin/main ]
}

@test "invalid repository base setting stops instead of falling through to main" {
	git config --local trackbed.baseBranch 'bad name'

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 1 ]
	[[ "$stderr" == *"Configured trackbed.baseBranch 'bad name' is not a valid branch name"* ]] || false
}

@test "empty repository base setting stops instead of falling through to main" {
	git config --local trackbed.baseBranch ''

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 1 ]
	[[ "$stderr" == *"Configured trackbed.baseBranch is empty"* ]] || false
}

@test "uses CONDUCTOR_DEFAULT_BRANCH when PR metadata is absent and origin HEAD is missing" {
	create_remote_branch "develop"
	delete_origin_head

	run --separate-stderr env CONDUCTOR_DEFAULT_BRANCH=develop "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 0 ]
	[ "$(json_value base_ref)" = "refs/remotes/origin/develop" ]
	[ "$(json_value base_branch)" = "develop" ]
}

@test "CONDUCTOR_DEFAULT_BRANCH wins over origin HEAD" {
	create_remote_branch "develop"

	run --separate-stderr env CONDUCTOR_DEFAULT_BRANCH=develop "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 0 ]
	[ "$(json_value base_ref)" = "refs/remotes/origin/develop" ]
	[ "$(json_value base_branch)" = "develop" ]
}

@test "ignores invalid or missing CONDUCTOR_DEFAULT_BRANCH and falls through" {
	run --separate-stderr env CONDUCTOR_DEFAULT_BRANCH='bad name' "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 0 ]
	[ "$(json_value base_ref)" = "refs/remotes/origin/main" ]
	[ "$(json_value base_branch)" = "main" ]

	run --separate-stderr env CONDUCTOR_DEFAULT_BRANCH=nonexistent "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 0 ]
	[ "$(json_value base_ref)" = "refs/remotes/origin/main" ]
	[ "$(json_value base_branch)" = "main" ]
}

@test "fetch disables interactive credential prompts" {
	export GIT_SSH_COMMAND="custom-ssh --identity test-key"
	export EXPECTED_GIT_SSH_COMMAND_FRAGMENT="$GIT_SSH_COMMAND"
	write_git_fetch_env_assertion

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --base main

	[ "$status" -eq 0 ]
	[ "$(json_value base_ref)" = "refs/remotes/origin/main" ]
	[ "$(json_value base_branch)" = "main" ]
}

@test "falls back to origin main when origin HEAD is missing" {
	delete_origin_head
	git --git-dir="$ORIGIN" symbolic-ref HEAD refs/heads/unborn

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 0 ]
	[ "$(json_value base_ref)" = "refs/remotes/origin/main" ]
	[ "$(json_value base_branch)" = "main" ]
}

@test "falls back to origin master when no origin HEAD or origin main tracking ref exists" {
	create_remote_branch "master"
	delete_origin_head
	git --git-dir="$ORIGIN" symbolic-ref HEAD refs/heads/unborn
	git update-ref -d refs/remotes/origin/main

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 0 ]
	[ "$(json_value base_ref)" = "refs/remotes/origin/master" ]
	[ "$(json_value base_branch)" = "master" ]
}

@test "fails when no automatic base source is available" {
	delete_origin_head
	git --git-dir="$ORIGIN" symbolic-ref HEAD refs/heads/unborn
	git update-ref -d refs/remotes/origin/main

	run --separate-stderr env -u CONDUCTOR_DEFAULT_BRANCH "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 1 ]
	[[ "$stderr" == *"Could not determine base branch; expected PR metadata, trackbed.baseBranch, CONDUCTOR_DEFAULT_BRANCH, origin/HEAD, origin/main, or origin/master"* ]] || false
}

@test "explicit base branch wins over GitHub metadata and origin HEAD" {
	create_remote_branch "develop"
	write_gh_base "main"

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --base develop

	[ "$status" -eq 0 ]
	[ "$(json_value base_ref)" = "refs/remotes/origin/develop" ]
	[ "$(json_value base_branch)" = "develop" ]
}

@test "explicit local base ref is normalized to origin remote branch" {
	create_remote_branch "develop"

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --base refs/heads/develop

	[ "$status" -eq 0 ]
	[ "$(json_value base_ref)" = "refs/remotes/origin/develop" ]
	[ "$(json_value base_branch)" = "develop" ]
}

@test "explicit remote base ref preserves its remote" {
	local upstream="$TMP_DIR/upstream.git"
	init_empty_test_git_repo "$upstream" --bare
	git remote add upstream "$upstream"
	git push upstream main:release >/dev/null 2>&1

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --base refs/remotes/upstream/release --format json

	[ "$status" -eq 0 ]
	[ "$(json_value base_ref)" = "refs/remotes/upstream/release" ]
	[ "$(json_value base_branch)" = release ]
	[ "$(json_value base_remote)" = upstream ]
}

@test "explicit branch name with slash is treated as an origin branch when prefix is not a remote" {
	create_remote_branch "release/next"

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --base release/next

	[ "$status" -eq 0 ]
	[ "$(json_value base_ref)" = "refs/remotes/origin/release/next" ]
	[ "$(json_value base_branch)" = "release/next" ]
}

@test "explicit remote-qualified base uses the named remote when it exists" {
	local upstream="$TMP_DIR/upstream.git"
	init_empty_test_git_repo "$upstream" --bare
	git remote add upstream "$upstream"
	git push upstream main:release >/dev/null 2>&1

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --base upstream/release

	[ "$status" -eq 0 ]
	[ "$(json_value base_ref)" = "refs/remotes/upstream/release" ]
	[ "$(json_value base_branch)" = "release" ]
}

@test "explicit base fails when origin remote is missing" {
	git remote remove origin

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --base main

	[ "$status" -eq 1 ]
	[[ "$stderr" == *"Explicit base ref 'main' names unknown remote 'origin'"* ]] || false
}

@test "invalid explicit base branch fails before fetch" {
	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --base "bad..name"

	[ "$status" -eq 1 ]
	[[ "$stderr" == *"Explicit base branch 'bad..name' is not a valid branch name"* ]] || false
}

@test "strict mode fails when fetching the resolved base fails" {
	git fetch origin main >/dev/null 2>&1
	git remote set-url origin "$TMP_DIR/missing-origin.git"

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --strict

	[ "$status" -eq 1 ]
	[[ "$stderr" == *"Failed to fetch origin/main"* ]] || false
}

@test "default fetch mode is strict" {
	git fetch origin main >/dev/null 2>&1
	git remote set-url origin "$TMP_DIR/missing-origin.git"

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 1 ]
	[[ "$stderr" == *"Failed to fetch origin/main"* ]] || false
}

@test "strict mode fails when fetching the resolved base times out" {
	write_slow_git_fetch
	export RESOLVE_BASE_FETCH_TIMEOUT_SECONDS="0.05"
	export MOCK_GIT_FETCH_SLEEP_SECONDS="1"
	export MOCK_GIT_FETCH_CHILD_MARKER="$TMP_DIR/leaked-fetch-child"
	export MOCK_GIT_FETCH_CHILD_SLEEP_SECONDS="0.2"

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --strict

	[ "$status" -eq 1 ]
	[[ "$stderr" == *"Timed out fetching origin/main after 0.05s"* ]] || false
	sleep 0.3
	[ ! -e "$MOCK_GIT_FETCH_CHILD_MARKER" ]
}

@test "tolerates fetch failure when a cached remote ref exists" {
	git fetch origin main >/dev/null 2>&1
	git remote set-url origin "$TMP_DIR/missing-origin.git"

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --tolerate-fetch-failure

	[ "$status" -eq 0 ]
	[[ "$stderr" == *"Warning: failed to fetch origin/main; using existing refs/remotes/origin/main"* ]] || false
	[ "$(json_value base_ref)" = "refs/remotes/origin/main" ]
	[ "$(json_value base_branch)" = "main" ]
}

@test "tolerates fetch timeout when a cached remote ref exists" {
	write_slow_git_fetch
	export RESOLVE_BASE_FETCH_TIMEOUT_SECONDS="0.05"
	export MOCK_GIT_FETCH_SLEEP_SECONDS="1"

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --tolerate-fetch-failure

	[ "$status" -eq 0 ]
	[[ "$stderr" == *"Warning: timed out fetching origin/main; using existing refs/remotes/origin/main"* ]] || false
	[ "$(json_value base_ref)" = "refs/remotes/origin/main" ]
	[ "$(json_value base_branch)" = "main" ]
}

@test "normal mode allows detached HEAD" {
	git checkout --detach HEAD >/dev/null 2>&1

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 0 ]
	[ "$(json_value base_branch)" = "main" ]
}

@test "normal mode allows running on the base branch itself" {
	git switch main >/dev/null 2>&1

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 0 ]
	[ "$(json_value base_branch)" = "main" ]
}

@test "fails when histories are unrelated" {
	git switch --orphan unrelated >/dev/null 2>&1
	git rm -r --cached . >/dev/null 2>&1 || true
	rm -f tracked.txt
	commit_file "unrelated.txt" "unrelated" "unrelated root"

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --base main

	[ "$status" -eq 1 ]
	[[ "$stderr" == *"No merge base between 'refs/remotes/origin/main' and HEAD; histories are unrelated"* ]] || false
}

@test "base-only mode resolves a workbench across unrelated histories" {
	git switch --orphan unrelated >/dev/null 2>&1
	git rm -r --cached . >/dev/null 2>&1 || true
	rm -f tracked.txt
	commit_file "unrelated.txt" "unrelated" "unrelated root"

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --workbench --base-only

	[ "$status" -eq 0 ]
	[ "$(json_value base_ref)" = "refs/remotes/origin/main" ]
	[ "$(json_value merge_base)" = "" ]
}

@test "fails outside a git repository" {
	cd "$TMP_DIR"

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh"

	[ "$status" -eq 1 ]
	[[ "$stderr" == *"Not inside a git repository"* ]] || false
}

@test "fetching a newer base updates the tracking ref without moving local branches" {
	local local_refs main_tip pushed_tip
	main_tip="$(git rev-parse main)"
	clone_test_git_repo "$ORIGIN" "$TMP_DIR/advance" --branch main
	(
		cd "$TMP_DIR/advance"
		commit_file "remote.txt" "remote" "remote main"
		git push origin main >/dev/null 2>&1
	)
	pushed_tip="$(git -C "$TMP_DIR/advance" rev-parse main)"
	[ "$(git rev-parse origin/main)" = "$main_tip" ]
	local_refs="$(git for-each-ref --format='%(refname) %(objectname)' refs/heads)"

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --base main

	[ "$status" -eq 0 ]
	[ "$(git for-each-ref --format='%(refname) %(objectname)' refs/heads)" = "$local_refs" ]
	[ "$(git rev-parse origin/main)" = "$pushed_tip" ]
}

@test "argument parser rejects missing values and unknown arguments" {
	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --base
	[ "$status" -eq 1 ]
	[[ "$stderr" == *"--base requires a value"* ]] || false

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --base-commit
	[ "$status" -eq 1 ]
	[[ "$stderr" == *"--base-commit requires a value"* ]] || false

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --format
	[ "$status" -eq 1 ]
	[[ "$stderr" == *"--format requires a value"* ]] || false

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --format shell
	[ "$status" -eq 1 ]
	[[ "$stderr" == *"--format must be 'json'"* ]] || false

	run --separate-stderr "$SCRIPT_DIR/resolve-base.sh" --bogus
	[ "$status" -eq 1 ]
	[[ "$stderr" == *"Unknown argument: --bogus"* ]] || false
}
