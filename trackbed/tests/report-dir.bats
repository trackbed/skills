#!/usr/bin/env bats
#
# scripts/report-dir.sh decides where review reports go: the Conductor workspace's
# Git-ignored .context/ directory, or the project root everywhere else.

setup() {
	HELPER="$BATS_TEST_DIRNAME/../scripts/report-dir.sh"
	REPO="$BATS_TEST_TMPDIR/repo"
	mkdir -p "$REPO/src"
	git init -q "$REPO"
	REPO="$(cd "$REPO" && pwd -P)"
	printf '.context/\n' >"$REPO/.gitignore"
	unset CONDUCTOR_WORKSPACE_PATH
}

@test "Conductor workspace with an ignored .context returns .context and keeps reports out of git status" {
	cd "$REPO/src"
	CONDUCTOR_WORKSPACE_PATH="$REPO" run "$HELPER" </dev/null
	[ "$status" -eq 0 ]
	[ "$output" = "$REPO/.context" ]
	[ -d "$REPO/.context" ]

	printf '# Review\n' >"$output/REVIEW_OVERVIEW.md"
	run git -C "$REPO" status --porcelain --untracked-files=all
	[ "$status" -eq 0 ]
	[[ "$output" != *REVIEW_OVERVIEW.md* ]] || false
}

@test "an unset workspace variable returns the project root" {
	cd "$REPO/src"
	run "$HELPER" </dev/null
	[ "$status" -eq 0 ]
	[ "$output" = "$REPO" ]
	[ ! -e "$REPO/.context" ]
}

@test "an empty workspace variable returns the project root" {
	cd "$REPO"
	CONDUCTOR_WORKSPACE_PATH="" run "$HELPER" </dev/null
	[ "$status" -eq 0 ]
	[ "$output" = "$REPO" ]
}

@test "a .context that Git does not ignore returns the project root" {
	: >"$REPO/.gitignore"
	cd "$REPO"
	CONDUCTOR_WORKSPACE_PATH="$REPO" run "$HELPER" </dev/null
	[ "$status" -eq 0 ]
	[ "$output" = "$REPO" ]
	[ ! -e "$REPO/.context" ]
}

@test "a checkout other than the workspace returns its own project root" {
	OTHER="$BATS_TEST_TMPDIR/other"
	mkdir -p "$OTHER"
	cd "$REPO"
	CONDUCTOR_WORKSPACE_PATH="$OTHER" run "$HELPER" </dev/null
	[ "$status" -eq 0 ]
	[ "$output" = "$REPO" ]
}

@test "a symlinked .context returns the project root" {
	mkdir -p "$BATS_TEST_TMPDIR/elsewhere"
	ln -s "$BATS_TEST_TMPDIR/elsewhere" "$REPO/.context"
	cd "$REPO"
	CONDUCTOR_WORKSPACE_PATH="$REPO" run "$HELPER" </dev/null
	[ "$status" -eq 0 ]
	[ "$output" = "$REPO" ]
}

@test "a symlinked report inside ignored .context blocks automatic use" {
	mkdir "$REPO/.context"
	ln -s "$REPO/.gitignore" "$REPO/.context/REVIEW_OVERVIEW.md"
	cd "$REPO"
	CONDUCTOR_WORKSPACE_PATH="$REPO" run "$HELPER" </dev/null
	[ "$status" -eq 1 ]
	[[ "$output" == *"Unsafe review report path:"* ]] || false
}

@test "a tracked report inside ignored .context blocks automatic use" {
	mkdir "$REPO/.context"
	printf '# Review\n' >"$REPO/.context/REVIEW_OVERVIEW.html"
	git -C "$REPO" add -f -- .context/REVIEW_OVERVIEW.html
	cd "$REPO"
	CONDUCTOR_WORKSPACE_PATH="$REPO" run "$HELPER" </dev/null
	[ "$status" -eq 1 ]
	[[ "$output" == *"Unsafe review report path:"* ]] || false
}

@test "outside a Git repository returns the current directory" {
	PLAIN="$BATS_TEST_TMPDIR/plain"
	mkdir -p "$PLAIN"
	PLAIN="$(cd "$PLAIN" && pwd -P)"
	cd "$PLAIN"
	CONDUCTOR_WORKSPACE_PATH="$PLAIN" GIT_CEILING_DIRECTORIES="$BATS_TEST_TMPDIR" run "$HELPER" </dev/null
	[ "$status" -eq 0 ]
	[ "$output" = "$PLAIN" ]
}

@test "rejects arguments" {
	run "$HELPER" extra </dev/null
	[ "$status" -eq 2 ]
	[[ "$output" == *"Usage: report-dir.sh"* ]] || false
}
