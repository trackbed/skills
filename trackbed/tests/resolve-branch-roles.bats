#!/usr/bin/env bats

load 'test_helper/common'

setup() {
	SCRIPT_DIR="$(cd "$BATS_TEST_DIRNAME/.." && pwd)/scripts"
	TMP_DIR="$(mktemp -d)"
	ORIGIN="$TMP_DIR/origin.git"
	WORK="$TMP_DIR/work"

	init_test_git_repo "$WORK" --origin "$ORIGIN"
	cd "$WORK"
	git remote set-head origin main >/dev/null 2>&1
}

teardown() {
	if [ -n "${TMP_DIR:-}" ] && [ -d "$TMP_DIR" ]; then
		rm -rf "$TMP_DIR"
	fi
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

@test "branch roles report the workbench and every protected role without fetching" {
	create_remote_branch production
	git remote set-head origin production
	git config --local trackbed.baseBranch refs/heads/workbench
	git config --local kramme.baseBranch legacy
	git remote set-url origin "$TMP_DIR/missing.git"

	run env CONDUCTOR_DEFAULT_BRANCH=workspace "$SCRIPT_DIR/resolve-branch-roles.sh"

	[ "$status" -eq 0 ]
	jq -e '
		.base_branch == "workbench"
		and .configured_base == "refs/heads/workbench"
		and .configured_base_key == "trackbed.baseBranch"
		and .conductor_default == "workspace"
		and .remote_default == "production"
		and (.protected_branches | sort) ==
			["main", "master", "production", "refs/heads/workbench", "workbench", "workspace"]
	' <<< "$output"
}

@test "branch roles ignore nonlocal config and explicitly opt into protecting develop" {
	export GIT_CONFIG_GLOBAL="$TMP_DIR/global.gitconfig"
	git config --global trackbed.baseBranch global-workbench

	run env CONDUCTOR_DEFAULT_BRANCH=main "$SCRIPT_DIR/resolve-branch-roles.sh" --protect-develop

	[ "$status" -eq 0 ]
	jq -e '
		.base_branch == "main"
		and .configured_base_key == ""
		and .protected_branches == ["main", "master", "develop"]
	' <<< "$output"
}

@test "branch roles look up the remote default when origin HEAD is unavailable" {
	create_remote_branch production
	git --git-dir="$ORIGIN" symbolic-ref HEAD refs/heads/production
	delete_origin_head
	git update-ref -d refs/remotes/origin/production

	run env CONDUCTOR_DEFAULT_BRANCH=missing "$SCRIPT_DIR/resolve-branch-roles.sh"

	[ "$status" -eq 0 ]
	jq -e '
		.base_branch == "production"
		and .remote_default == "production"
		and (.protected_branches | sort) == ["main", "master", "missing", "production"]
	' <<< "$output"
	! git show-ref --verify --quiet refs/remotes/origin/production || false

	run env CONDUCTOR_DEFAULT_BRANCH= "$SCRIPT_DIR/resolve-branch-roles.sh" --protect-develop --local-only

	[ "$status" -eq 0 ]
	jq -e '
		.base_branch == "main"
		and .remote_default == ""
		and (.protected_branches | sort) == ["develop", "main", "master"]
	' <<< "$output"
}

@test "branch roles reject an origin HEAD outside origin tracking refs" {
	git symbolic-ref refs/remotes/origin/HEAD refs/heads/main

	run "$SCRIPT_DIR/resolve-branch-roles.sh"

	[ "$status" -ne 0 ]
	[[ "$output" == *"refs/remotes/origin/HEAD does not point to a valid origin branch"* ]] || false
}

@test "single-branch rebase checks local protected roles independently of the resolved base" {
	local skill="$BATS_TEST_DIRNAME/../skills/pr:rebase/SKILL.md"
	local prerequisites="$BATS_TEST_TMPDIR/rebase-prerequisites.md"

	sed -n '/^### Step 1: Validate Prerequisites$/,/^### Step 1\.5:/p' "$skill" > "$prerequisites"

	assert_text_count "$prerequisites" 'resolve-branch-roles.sh" --protect-develop --local-only' 1 '`protected_branches`'
	assert_required_text "$prerequisites" 'stop if the current branch is in that array'
	assert_required_text "$prerequisites" 'regardless of the resolved base'
}
