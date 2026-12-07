#!/usr/bin/env bats

load 'test_helper/common'

setup() {
  RELEASE_REAL_GIT="$(command -v git)"
  export RELEASE_REAL_GIT
  export RELEASE_PRETTIER="$BATS_TEST_DIRNAME/../../node_modules/.bin/prettier"
  export RELEASE_TEST_PATH="$PATH"
  TMP_ROOT="$(cd "$(mktemp -d)" && pwd -P)"
  # Fixtures must behave the same under a contributor's inherited signing settings, so
  # every Git command here reads an isolated global config that demands a signer that
  # does not exist. Only the fixture repository's own config keeps signing off.
  export GIT_CONFIG_GLOBAL="$TMP_ROOT/gitconfig-global"
  export GIT_CONFIG_SYSTEM="$TMP_ROOT/gitconfig-system"
  cat >"$GIT_CONFIG_GLOBAL" <<EOF
[commit]
	gpgsign = true
[tag]
	gpgsign = true
[gpg]
	program = $TMP_ROOT/missing-signer
EOF
  : >"$GIT_CONFIG_SYSTEM"
  PLUGIN_ROOT="$TMP_ROOT/trackbed"
  mkdir -p "$PLUGIN_ROOT/.claude-plugin" "$PLUGIN_ROOT/scripts/lib"
  cat >"$PLUGIN_ROOT/.claude-plugin/plugin.json" <<'EOF'
{
  "name": "trackbed",
  "version": "0.64.0"
}
EOF
  cat >"$PLUGIN_ROOT/package.json" <<'EOF'
{
  "name": "trackbed",
  "version": "0.64.0"
}
EOF
  cat >"$PLUGIN_ROOT/CHANGELOG.md" <<'EOF'
# Changelog
EOF
  cp "$BATS_TEST_DIRNAME/../scripts/release.py" "$PLUGIN_ROOT/scripts/release.py"
  cp "$BATS_TEST_DIRNAME/../scripts/changelog.py" "$PLUGIN_ROOT/scripts/changelog.py"
  cp "$BATS_TEST_DIRNAME/../scripts/lib/atomic_write.py" "$PLUGIN_ROOT/scripts/lib/atomic_write.py"
  init_empty_test_git_repo "$TMP_ROOT"
  git -C "$TMP_ROOT" add .
  git -C "$TMP_ROOT" commit -m "initial" >/dev/null
}

teardown() {
  rm -rf "$TMP_ROOT"
}

# Create a disposable bare remote holding the fixture's initial commit on main.
init_release_fixture_origin() {
  ORIGIN="$TMP_ROOT/origin.git"
  init_empty_test_git_repo "$ORIGIN" --bare
  git -C "$TMP_ROOT" remote add origin "$ORIGIN"
  git -C "$TMP_ROOT" push -q origin HEAD:refs/heads/main
}

# Record every push the release attempts, optionally rejecting it, so tests can assert
# which remote writes were even tried rather than only their final effect.
install_release_push_logging_git() {
  MOCK_BIN="$TMP_ROOT/bin"
  mkdir -p "$MOCK_BIN"
  # Exported like RELEASE_REAL_GIT: the mock reads it from its own environment, so a
  # caller that forgot to thread it through would log nowhere and still assert clean.
  export RELEASE_PUSH_LOG="$TMP_ROOT/push.log"
  : >"$RELEASE_PUSH_LOG"
  cat >"$MOCK_BIN/git" <<'SH'
#!/bin/sh
if [ "$1" = "push" ]; then
  printf '%s\n' "$*" >>"$RELEASE_PUSH_LOG"
  if [ -n "$RELEASE_PUSH_FAILS" ]; then
    echo "simulated push rejection" >&2
    exit 77
  fi
fi
exec "$RELEASE_REAL_GIT" "$@"
SH
  chmod +x "$MOCK_BIN/git"
}

install_release_make_mock() {
  MOCK_BIN="$TMP_ROOT/bin"
  mkdir -p "$MOCK_BIN"
  cat >"$MOCK_BIN/make" <<'SH'
#!/bin/sh
set -e

if [ "$*" = "check-deps" ]; then
  exit 0
fi

if [ "$*" != "verify" ]; then
  echo "unexpected make args: $*" >&2
  exit 2
fi

grep -q '"version": "0.64.1"' .claude-plugin/plugin.json
grep -q '"version": "0.64.1"' package.json
grep -q '## \[0.64.1\]' CHANGELOG.md
SH
  chmod +x "$MOCK_BIN/make"
}

@test "release dry run accepts explicit semantic version" {
  run python3 "$PLUGIN_ROOT/scripts/release.py" 1.2.3 --dry-run

  [ "$status" -eq 0 ]
  [[ "$output" == *"Release: 0.64.0 -> 1.2.3"* ]] || false
  [[ "$output" == *"Would update"* ]] || false
}

@test "release rejects unknown version selector without traceback" {
  run python3 "$PLUGIN_ROOT/scripts/release.py" banana --dry-run

  [ "$status" -eq 2 ]
  [[ "$output" == *"Invalid bump type: banana"* ]] || false
  [[ "$output" != *"Traceback"* ]] || false
}

@test "release checks dependencies before mutating files" {
  MOCK_BIN="$TMP_ROOT/bin"
  mkdir -p "$MOCK_BIN"
  cat >"$MOCK_BIN/make" <<'SH'
#!/bin/sh
if [ "$*" = "check-deps" ]; then
  echo "missing release dependency" >&2
  exit 42
fi

echo "unexpected make args: $*" >&2
exit 2
SH
  chmod +x "$MOCK_BIN/make"

  run env PATH="$MOCK_BIN:$PATH" python3 "$PLUGIN_ROOT/scripts/release.py" patch

  [ "$status" -eq 1 ]
  [[ "$output" == *"Release verification dependencies are missing. Aborting before changing files."* ]] || false
  grep -q '"version": "0.64.0"' "$PLUGIN_ROOT/.claude-plugin/plugin.json"
  grep -q '"version": "0.64.0"' "$PLUGIN_ROOT/package.json"
  ! grep -q '## \[0.64.1\]' "$PLUGIN_ROOT/CHANGELOG.md" || false
}

@test "release verifies generated files after mutation before branch commit" {
  MOCK_BIN="$TMP_ROOT/bin"
  RELEASE_MAKE_LOG="$TMP_ROOT/make.log"
  mkdir -p "$MOCK_BIN"
  cat >"$MOCK_BIN/make" <<'SH'
#!/bin/sh
set -e

current_branch="$(git rev-parse --abbrev-ref HEAD)"

if [ "$*" = "check-deps" ]; then
  printf 'check-deps branch=%s\n' "$current_branch" >>"$RELEASE_MAKE_LOG"
  exit 0
fi

if [ "$*" != "verify" ]; then
  echo "unexpected make args: $*" >&2
  exit 2
fi

printf 'verify branch=%s\n' "$current_branch" >>"$RELEASE_MAKE_LOG"

if [ "$current_branch" = "release/v0.64.1" ]; then
  echo "verification ran after release branch creation" >&2
  exit 3
fi
grep -q '"version": "0.64.1"' .claude-plugin/plugin.json
grep -q '"version": "0.64.1"' package.json
grep -q '## \[0.64.1\]' CHANGELOG.md
"$RELEASE_PRETTIER" --check CHANGELOG.md >/dev/null
SH
  chmod +x "$MOCK_BIN/make"

  run env PATH="$MOCK_BIN:$PATH" RELEASE_MAKE_LOG="$RELEASE_MAKE_LOG" bash -c 'printf "y\n" | python3 "$1" patch' _ "$PLUGIN_ROOT/scripts/release.py"

  [ "$status" -eq 0 ]
  [[ "$output" == *"2. Generating changelog..."*"3. Running release verification..."*"4. Creating release branch..."* ]] || false
  grep -q '^check-deps branch=' "$RELEASE_MAKE_LOG"
  grep -q '^verify branch=' "$RELEASE_MAKE_LOG"
  ! grep -q '^verify branch=release/v0.64.1$' "$RELEASE_MAKE_LOG" || false
  [ "$(git -C "$TMP_ROOT" rev-parse --abbrev-ref HEAD)" = "release/v0.64.1" ]
  [ "$(git -C "$TMP_ROOT" log -1 --pretty=%s)" = "Release v0.64.1" ]
}

@test "release restores generated files when verification fails" {
  MOCK_BIN="$TMP_ROOT/bin"
  mkdir -p "$MOCK_BIN"
  cat >"$MOCK_BIN/make" <<'SH'
#!/bin/sh
set -e

if [ "$*" = "check-deps" ]; then
  exit 0
fi

if [ "$*" != "verify" ]; then
  echo "unexpected make args: $*" >&2
  exit 2
fi

grep -q '"version": "0.64.1"' .claude-plugin/plugin.json
grep -q '"version": "0.64.1"' package.json
grep -q '## \[0.64.1\]' CHANGELOG.md
exit 9
SH
  chmod +x "$MOCK_BIN/make"

  run env PATH="$MOCK_BIN:$PATH" bash -c 'printf "y\n" | python3 "$1" patch' _ "$PLUGIN_ROOT/scripts/release.py"

  [ "$status" -eq 1 ]
  [[ "$output" == *"Restored release files to their pre-release state."* ]] || false
  [[ "$output" == *"Release verification failed. Aborting before creating release branch."* ]] || false
  grep -q '"version": "0.64.0"' "$PLUGIN_ROOT/.claude-plugin/plugin.json"
  grep -q '"version": "0.64.0"' "$PLUGIN_ROOT/package.json"
  ! grep -q '## \[0.64.1\]' "$PLUGIN_ROOT/CHANGELOG.md" || false
  [ -z "$(git -C "$TMP_ROOT" branch --list release/v0.64.1)" ]
  git -C "$TMP_ROOT" diff --quiet
}

@test "release aborts and restores files when changelog history cannot be read" {
  rm -rf "$TMP_ROOT/.git"
  init_empty_test_git_repo "$TMP_ROOT"
  MOCK_BIN="$TMP_ROOT/bin"
  mkdir -p "$MOCK_BIN"
  cat >"$MOCK_BIN/make" <<'SH'
#!/bin/sh
set -e

if [ "$*" = "check-deps" ]; then
  exit 0
fi

if [ "$*" != "verify" ]; then
  echo "unexpected make args: $*" >&2
  exit 2
fi

exit 0
SH
  chmod +x "$MOCK_BIN/make"

  run env PATH="$MOCK_BIN:$PATH" python3 "$PLUGIN_ROOT/scripts/release.py" patch --ci

  [ "$status" -eq 1 ]
  [[ "$output" == *"No commits found in repository history"* ]] || false
  [[ "$output" == *"Release changelog generation failed:"* ]] || false
  [[ "$output" == *"Aborting after restoring release files."* ]] || false
  grep -q '"version": "0.64.0"' "$PLUGIN_ROOT/.claude-plugin/plugin.json"
  grep -q '"version": "0.64.0"' "$PLUGIN_ROOT/package.json"
  ! grep -q '## \[0.64.1\]' "$PLUGIN_ROOT/CHANGELOG.md" || false
}

@test "CI release at the latest tag refuses before verification or push" {
  git -C "$TMP_ROOT" tag --no-sign v0.64.0
  init_release_fixture_origin
  install_release_push_logging_git
  cat >"$MOCK_BIN/make" <<'SH'
#!/bin/sh
printf '%s\n' "$*" >>"$RELEASE_MAKE_LOG"
SH
  chmod +x "$MOCK_BIN/make"

  run env PATH="$MOCK_BIN:$RELEASE_TEST_PATH" RELEASE_MAKE_LOG="$TMP_ROOT/make.log" \
    python3 "$PLUGIN_ROOT/scripts/release.py" patch --ci

  [ "$status" -eq 1 ]
  [[ "$output" == *"No commits found since last tag"* ]] || false
  [[ "$output" == *"Missing changelog section for 0.64.1"* ]] || false
  [ "$(cat "$TMP_ROOT/make.log")" = "check-deps" ]
  [ ! -s "$RELEASE_PUSH_LOG" ]
  [ -z "$(git -C "$TMP_ROOT" branch --list release/v0.64.1)" ]
  git -C "$TMP_ROOT" diff --quiet HEAD
}

@test "release dry run requires release notes when commits only contain chores" {
  git -C "$TMP_ROOT" tag --no-sign v0.64.0
  git -C "$TMP_ROOT" commit --allow-empty -m 'chore: tidy CI' >/dev/null

  run python3 "$PLUGIN_ROOT/scripts/release.py" patch --dry-run
  [ "$status" -eq 1 ]
  [[ "$output" == *"No changelog-worthy commits found"* ]] || false

  printf '\n## [0.64.1]\n\n### Fixed\n\n  [0.64.1]:\n    https://example.com/v0.64.1\n' >>"$PLUGIN_ROOT/CHANGELOG.md"
  run python3 "$PLUGIN_ROOT/scripts/release.py" patch --dry-run
  [ "$status" -eq 1 ]
  [[ "$output" == *"Empty changelog section for 0.64.1"* ]] || false

  printf '# Changelog\n\n## [0.64.1]\n\n- Curated release note\n' >"$PLUGIN_ROOT/CHANGELOG.md"
  run python3 "$PLUGIN_ROOT/scripts/release.py" patch --dry-run
  [ "$status" -eq 0 ]
  [[ "$output" == *"Would run: git checkout -b release/v0.64.1"* ]] || false
}

@test "release rolls back and re-raises an unexpected failure" {
  install_release_make_mock
  initial_head="$(git -C "$TMP_ROOT" rev-parse HEAD)"
  initial_branch="$(git -C "$TMP_ROOT" symbolic-ref --short HEAD)"

  run env PATH="$MOCK_BIN:$PATH" PYTHONPATH="$PLUGIN_ROOT/scripts" python3 - --ci <<'PY'
from unittest.mock import patch

import release

create_branch = release.git_commit_and_push_branch


def fail_after_commit(repo_root, version, dry_run, ci_mode):
    create_branch(repo_root, version, dry_run, False)
    raise RuntimeError("simulated unexpected release failure")


with patch.object(release, "git_commit_and_push_branch", fail_after_commit):
    raise SystemExit(release.main())
PY

  [ "$status" -eq 1 ]
  [[ "$output" == *"Restored release files to their pre-release state."* ]] || false
  [[ "$output" == *"Left local branch release/v0.64.1 in place"* ]] || false
  [[ "$output" == *"Traceback (most recent call last):"* ]] || false
  [[ "$output" == *"RuntimeError: simulated unexpected release failure"* ]] || false
  [ "$(git -C "$TMP_ROOT" symbolic-ref --short HEAD)" = "$initial_branch" ]
  [ "$(git -C "$TMP_ROOT" rev-parse HEAD)" = "$initial_head" ]
  git -C "$TMP_ROOT" diff --quiet HEAD
}

@test "release reports an unexpected failure without a traceback when rollback is incomplete" {
  install_release_make_mock

  run env PATH="$MOCK_BIN:$PATH" PYTHONPATH="$PLUGIN_ROOT/scripts" python3 - --ci <<'PY'
from unittest.mock import patch

import release

with (
    patch.object(release, "git_commit_and_push_branch", side_effect=RuntimeError("simulated unexpected release failure")),
    patch.object(release, "restore_git_index", side_effect=OSError("simulated index restore failure")),
):
    raise SystemExit(release.main())
PY

  [ "$status" -eq 2 ]
  [[ "$output" == *"Rollback file/index restore failed: simulated index restore failure"* ]] || false
  [[ "$output" == *"Release failed: simulated unexpected release failure"* ]] || false
  [[ "$output" == *"Aborting with incomplete rollback."* ]] || false
  [[ "$output" != *"Traceback (most recent call last):"* ]] || false
}

@test "release restores generated files when commit fails" {
  INITIAL_BRANCH="$(git -C "$TMP_ROOT" rev-parse --abbrev-ref HEAD)"
  MOCK_BIN="$TMP_ROOT/bin"
  mkdir -p "$MOCK_BIN"
  cat >"$MOCK_BIN/make" <<'SH'
#!/bin/sh
set -e

if [ "$*" = "check-deps" ]; then
  exit 0
fi

if [ "$*" != "verify" ]; then
  echo "unexpected make args: $*" >&2
  exit 2
fi

grep -q '"version": "0.64.1"' .claude-plugin/plugin.json
grep -q '"version": "0.64.1"' package.json
grep -q '## \[0.64.1\]' CHANGELOG.md
SH
  chmod +x "$MOCK_BIN/make"
  cat >"$TMP_ROOT/.git/hooks/pre-commit" <<'SH'
#!/bin/sh
echo "forced commit failure" >&2
exit 7
SH
  chmod +x "$TMP_ROOT/.git/hooks/pre-commit"

  run env PATH="$MOCK_BIN:$PATH" bash -c 'printf "y\n" | python3 "$1" patch' _ "$PLUGIN_ROOT/scripts/release.py"

  [ "$status" -eq 1 ]
  [[ "$output" == *"Restored release files to their pre-release state."* ]] || false
  [[ "$output" == *"Release git step failed: git commit -m Release v0.64.1"* ]] || false
  grep -q '"version": "0.64.0"' "$PLUGIN_ROOT/.claude-plugin/plugin.json"
  grep -q '"version": "0.64.0"' "$PLUGIN_ROOT/package.json"
  ! grep -q '## \[0.64.1\]' "$PLUGIN_ROOT/CHANGELOG.md" || false
  [ "$(git -C "$TMP_ROOT" rev-parse --abbrev-ref HEAD)" = "$INITIAL_BRANCH" ]
  git -C "$TMP_ROOT" diff --quiet
  git -C "$TMP_ROOT" diff --cached --quiet
}

@test "release restores generated files when push fails" {
  INITIAL_BRANCH="$(git -C "$TMP_ROOT" rev-parse --abbrev-ref HEAD)"
  MOCK_BIN="$TMP_ROOT/bin"
  mkdir -p "$MOCK_BIN"
  cat >"$MOCK_BIN/make" <<'SH'
#!/bin/sh
set -e

if [ "$*" = "check-deps" ]; then
  exit 0
fi

if [ "$*" != "verify" ]; then
  echo "unexpected make args: $*" >&2
  exit 2
fi

grep -q '"version": "0.64.1"' .claude-plugin/plugin.json
grep -q '"version": "0.64.1"' package.json
grep -q '## \[0.64.1\]' CHANGELOG.md
SH
  chmod +x "$MOCK_BIN/make"

  run env PATH="$MOCK_BIN:$PATH" python3 "$PLUGIN_ROOT/scripts/release.py" patch --ci

  [ "$status" -eq 1 ]
  [[ "$output" == *"Restored release files to their pre-release state."* ]] || false
  [[ "$output" == *"Release git step failed: git push origin release/v0.64.1"* ]] || false
  grep -q '"version": "0.64.0"' "$PLUGIN_ROOT/.claude-plugin/plugin.json"
  grep -q '"version": "0.64.0"' "$PLUGIN_ROOT/package.json"
  ! grep -q '## \[0.64.1\]' "$PLUGIN_ROOT/CHANGELOG.md" || false
  [ "$(git -C "$TMP_ROOT" rev-parse --abbrev-ref HEAD)" = "$INITIAL_BRANCH" ]
  git -C "$TMP_ROOT" diff --quiet
  git -C "$TMP_ROOT" diff --cached --quiet
}

@test "release restores detached checkout when push fails" {
  INITIAL_HEAD="$(git -C "$TMP_ROOT" rev-parse HEAD)"
  git -C "$TMP_ROOT" checkout --detach "$INITIAL_HEAD" >/dev/null 2>&1
  MOCK_BIN="$TMP_ROOT/bin"
  mkdir -p "$MOCK_BIN"
  cat >"$MOCK_BIN/make" <<'SH'
#!/bin/sh
set -e

if [ "$*" = "check-deps" ]; then
  exit 0
fi

if [ "$*" != "verify" ]; then
  echo "unexpected make args: $*" >&2
  exit 2
fi

grep -q '"version": "0.64.1"' .claude-plugin/plugin.json
grep -q '"version": "0.64.1"' package.json
grep -q '## \[0.64.1\]' CHANGELOG.md
SH
  chmod +x "$MOCK_BIN/make"

  run env PATH="$MOCK_BIN:$PATH" python3 "$PLUGIN_ROOT/scripts/release.py" patch --ci

  [ "$status" -eq 1 ]
  [[ "$output" == *"Restored release files to their pre-release state."* ]] || false
  [[ "$output" == *"Release git step failed: git push origin release/v0.64.1"* ]] || false
  grep -q '"version": "0.64.0"' "$PLUGIN_ROOT/.claude-plugin/plugin.json"
  grep -q '"version": "0.64.0"' "$PLUGIN_ROOT/package.json"
  ! grep -q '## \[0.64.1\]' "$PLUGIN_ROOT/CHANGELOG.md" || false
  [ "$(git -C "$TMP_ROOT" rev-parse --abbrev-ref HEAD)" = "HEAD" ]
  [ "$(git -C "$TMP_ROOT" rev-parse HEAD)" = "$INITIAL_HEAD" ]
  git -C "$TMP_ROOT" diff --quiet
  git -C "$TMP_ROOT" diff --cached --quiet
}

@test "release rollback preserves pre-existing staged and working file states" {
  install_release_make_mock
  printf 'tracked\n' >"$TMP_ROOT/unrelated.txt"
  git -C "$TMP_ROOT" add unrelated.txt
  git -C "$TMP_ROOT" commit -m "add unrelated file" >/dev/null
  git -C "$TMP_ROOT" update-index --skip-worktree unrelated.txt
  printf 'intent to add\n' >"$TMP_ROOT/intent.txt"
  git -C "$TMP_ROOT" add -N intent.txt
  printf '# Changelog\nstaged state\n' >"$PLUGIN_ROOT/CHANGELOG.md"
  git -C "$TMP_ROOT" add trackbed/CHANGELOG.md
  printf '# Changelog\nworking state\n' >"$PLUGIN_ROOT/CHANGELOG.md"
  chmod 664 "$TMP_ROOT/.git/index"
  cp "$TMP_ROOT/.git/index" "$TMP_ROOT/index.before"
  INDEX_MODE_BEFORE="$(python3 -c 'import os, sys; print(os.stat(sys.argv[1]).st_mode & 0o777)' "$TMP_ROOT/.git/index")"

  run env PATH="$MOCK_BIN:$RELEASE_TEST_PATH" python3 "$PLUGIN_ROOT/scripts/release.py" patch --ci

  [ "$status" -eq 1 ]
  [[ "$output" == *"Restored release files to their pre-release state."* ]] || false
  [ "$(git hash-object "$TMP_ROOT/index.before")" = "$(git hash-object "$TMP_ROOT/.git/index")" ]
  [ "$(python3 -c 'import os, sys; print(os.stat(sys.argv[1]).st_mode & 0o777)' "$TMP_ROOT/.git/index")" = "$INDEX_MODE_BEFORE" ]
  grep -q '^working state$' "$PLUGIN_ROOT/CHANGELOG.md"
  git -C "$TMP_ROOT" show :trackbed/CHANGELOG.md | grep -q '^staged state$'
}

@test "release rollback retries transient reset and branch checkout failures" {
  INITIAL_BRANCH="$(git -C "$TMP_ROOT" rev-parse --abbrev-ref HEAD)"
  install_release_make_mock
  RELEASE_GIT_LOG="$TMP_ROOT/git.log"
  cat >"$MOCK_BIN/git" <<'SH'
#!/bin/sh
set -e

if [ "$1" = "reset" ] && [ "$2" = "--mixed" ]; then
  echo reset >>"$RELEASE_GIT_LOG"
  if [ ! -e "$RELEASE_RESET_FAILED" ]; then
    : >"$RELEASE_RESET_FAILED"
    exit 71
  fi
fi
if [ "$1" = "checkout" ] && [ "$2" = "$RELEASE_START_BRANCH" ]; then
  echo checkout >>"$RELEASE_GIT_LOG"
  if [ ! -e "$RELEASE_CHECKOUT_FAILED" ]; then
    : >"$RELEASE_CHECKOUT_FAILED"
    exit 72
  fi
fi
exec "$RELEASE_REAL_GIT" "$@"
SH
  chmod +x "$MOCK_BIN/git"

  run env PATH="$MOCK_BIN:$RELEASE_TEST_PATH" \
    RELEASE_GIT_LOG="$RELEASE_GIT_LOG" \
    RELEASE_RESET_FAILED="$TMP_ROOT/reset-failed" \
    RELEASE_CHECKOUT_FAILED="$TMP_ROOT/checkout-failed" \
    RELEASE_START_BRANCH="$INITIAL_BRANCH" \
    python3 "$PLUGIN_ROOT/scripts/release.py" patch --ci

  [ "$status" -eq 1 ]
  [[ "$output" == *"Restored release files to their pre-release state."* ]] || false
  [ "$(grep -c '^reset$' "$RELEASE_GIT_LOG")" -eq 2 ]
  [ "$(grep -c '^checkout$' "$RELEASE_GIT_LOG")" -eq 2 ]
  [ "$(git -C "$TMP_ROOT" rev-parse --abbrev-ref HEAD)" = "$INITIAL_BRANCH" ]
}

@test "release reports incomplete rollback when branch checkout retries fail" {
  INITIAL_BRANCH="$(git -C "$TMP_ROOT" rev-parse --abbrev-ref HEAD)"
  install_release_make_mock
  cat >"$MOCK_BIN/git" <<'SH'
#!/bin/sh
if [ "$1" = "checkout" ] && [ "$2" = "$RELEASE_START_BRANCH" ]; then
  echo "checkout recovery denied by fixture" >&2
  exit 73
fi
exec "$RELEASE_REAL_GIT" "$@"
SH
  chmod +x "$MOCK_BIN/git"

  run env PATH="$MOCK_BIN:$RELEASE_TEST_PATH" \
    RELEASE_START_BRANCH="$INITIAL_BRANCH" \
    python3 "$PLUGIN_ROOT/scripts/release.py" patch --ci

  [ "$status" -eq 2 ]
  [[ "$output" == *"Automatic rollback was incomplete."* ]] || false
  [[ "$output" == *"git -C $TMP_ROOT checkout $INITIAL_BRANCH"* ]] || false
  [[ "$output" == *"Git recovery error: checkout recovery denied by fixture"* ]] || false
  [[ "$output" == *"Rollback command failed (exit 73)"* ]] || false
  [[ "$output" == *"Aborting with incomplete rollback."* ]] || false
  [[ "$output" != *"Restored release files to their pre-release state."* ]] || false
}

@test "release reports incomplete rollback when reset retries fail" {
  install_release_make_mock
  cat >"$MOCK_BIN/git" <<'SH'
#!/bin/sh
if [ "$1" = "reset" ] && [ "$2" = "--mixed" ]; then
  echo "reset recovery denied by fixture" >&2
  exit 75
fi
exec "$RELEASE_REAL_GIT" "$@"
SH
  chmod +x "$MOCK_BIN/git"

  run env PATH="$MOCK_BIN:$RELEASE_TEST_PATH" python3 "$PLUGIN_ROOT/scripts/release.py" patch --ci

  [ "$status" -eq 2 ]
  [[ "$output" == *"Automatic rollback was incomplete."* ]] || false
  [[ "$output" == *"git -C $TMP_ROOT reset --mixed"* ]] || false
  [[ "$output" == *"Git recovery error: reset recovery denied by fixture"* ]] || false
  [[ "$output" != *"Restored release files to their pre-release state."* ]] || false
}

@test "release reports incomplete rollback when detached checkout retries fail" {
  INITIAL_HEAD="$(git -C "$TMP_ROOT" rev-parse HEAD)"
  git -C "$TMP_ROOT" checkout --detach "$INITIAL_HEAD" >/dev/null 2>&1
  install_release_make_mock
  cat >"$MOCK_BIN/git" <<'SH'
#!/bin/sh
if [ "$1" = "checkout" ] && [ "$2" = "--detach" ]; then
  exit 74
fi
exec "$RELEASE_REAL_GIT" "$@"
SH
  chmod +x "$MOCK_BIN/git"

  run env PATH="$MOCK_BIN:$RELEASE_TEST_PATH" python3 "$PLUGIN_ROOT/scripts/release.py" patch --ci

  [ "$status" -eq 2 ]
  [[ "$output" == *"git -C $TMP_ROOT checkout --detach $INITIAL_HEAD"* ]] || false
  [[ "$output" != *"Restored release files to their pre-release state."* ]] || false
}

@test "release restores files and index but reports incomplete rollback without a captured HEAD" {
  git -C "$TMP_ROOT" checkout --detach HEAD >/dev/null 2>&1
  cp "$TMP_ROOT/.git/index" "$TMP_ROOT/index.before"
  MOCK_BIN="$TMP_ROOT/bin"
  mkdir -p "$MOCK_BIN"
  cat >"$MOCK_BIN/git" <<'SH'
#!/bin/sh
case "$*" in
  'rev-parse --verify HEAD') exit 73 ;;
  'checkout --detach'*) : >"$RELEASE_CHECKOUT_LOG"; exit 74 ;;
esac
exec "$RELEASE_REAL_GIT" "$@"
SH
  cat >"$MOCK_BIN/make" <<'SH'
#!/bin/sh
case "$*" in
  check-deps) exit 0 ;;
  verify)
    git add .claude-plugin/plugin.json && echo "Staged the changed manifest during verification"
    ;;
esac
exit 75
SH
  chmod +x "$MOCK_BIN/git" "$MOCK_BIN/make"

  run env PATH="$MOCK_BIN:$RELEASE_TEST_PATH" \
    RELEASE_CHECKOUT_LOG="$TMP_ROOT/detached-checkout.log" \
    python3 "$PLUGIN_ROOT/scripts/release.py" patch --ci

  [ "$status" -eq 2 ]
  [[ "$output" == *"Staged the changed manifest during verification"* ]] || false
  [[ "$output" == *"Release verification failed and rollback was incomplete."* ]] || false
  [[ "$output" != *"Restored release files to their pre-release state."* ]] || false
  [ ! -e "$TMP_ROOT/detached-checkout.log" ]
  cmp "$TMP_ROOT/index.before" "$TMP_ROOT/.git/index"
  git -C "$TMP_ROOT" diff --exit-code HEAD -- trackbed
}

@test "release reports incomplete rollback when the index cannot be restored" {
  install_release_make_mock
  PHYSICAL_TMPDIR="$TMP_ROOT/recovery-temp"
  SYMLINKED_TMPDIR="$TMP_ROOT/recovery-temp-link"
  mkdir -p "$PHYSICAL_TMPDIR"
  ln -s "$PHYSICAL_TMPDIR" "$SYMLINKED_TMPDIR"
  cp "$TMP_ROOT/.git/index" "$TMP_ROOT/index.before"
  cat >"$MOCK_BIN/git" <<'SH'
#!/bin/sh
if [ "$1" = "push" ] && [ "$3" = "release/v0.64.1" ]; then
  rm -f "$RELEASE_GIT_DIR/index"
  mkdir "$RELEASE_GIT_DIR/index"
  exit 76
fi
exec "$RELEASE_REAL_GIT" "$@"
SH
  chmod +x "$MOCK_BIN/git"

  run env PATH="$MOCK_BIN:$RELEASE_TEST_PATH" \
    RELEASE_GIT_DIR="$TMP_ROOT/.git" \
    TMPDIR="$SYMLINKED_TMPDIR" \
    python3 "$PLUGIN_ROOT/scripts/release.py" patch --ci

  [ "$status" -eq 2 ]
  [[ "$output" == *"Automatic rollback was incomplete."* ]] || false
  [[ "$output" == *"$TMP_ROOT/.git/index"* ]] || false
  [[ "$output" == *"cp -- $PHYSICAL_TMPDIR/release-recovery-"* ]] || false
  [[ "$output" == *"Rollback file/index restore failed:"* ]] || false
  [[ "$output" == *"Recovery target:"* ]] || false
  [[ "$output" != *"$SYMLINKED_TMPDIR/release-recovery-"* ]] || false
  [[ "$output" != *"Restored release files to their pre-release state."* ]] || false

  recovery_commands="$(printf '%s\n' "$output" | sed -n '/^    /s/^    //p')"
  while IFS= read -r recovery_command; do
    eval "$recovery_command"
  done <<<"$recovery_commands"

  [ -f "$TMP_ROOT/.git/index" ]
  [ "$(git hash-object "$TMP_ROOT/index.before")" = "$(git hash-object "$TMP_ROOT/.git/index")" ]
}

@test "release refuses to replace an existing local release branch" {
  INITIAL_BRANCH="$(git -C "$TMP_ROOT" rev-parse --abbrev-ref HEAD)"
  git -C "$TMP_ROOT" branch release/v0.64.1
  BRANCH_OID_BEFORE="$(git -C "$TMP_ROOT" rev-parse release/v0.64.1)"
  cp "$TMP_ROOT/.git/index" "$TMP_ROOT/index.before"

  # No make mock is installed, so reaching the dependency check would fail differently.
  run python3 "$PLUGIN_ROOT/scripts/release.py" patch --ci

  [ "$status" -eq 1 ]
  [[ "$output" == *"local branch release/v0.64.1 already exists"* ]] || false
  [[ "$output" == *"No file, branch, or remote ref was changed."* ]] || false
  [ "$(git -C "$TMP_ROOT" rev-parse release/v0.64.1)" = "$BRANCH_OID_BEFORE" ]
  [ "$(git -C "$TMP_ROOT" rev-parse --abbrev-ref HEAD)" = "$INITIAL_BRANCH" ]
  [ "$(git hash-object "$TMP_ROOT/index.before")" = "$(git hash-object "$TMP_ROOT/.git/index")" ]
  grep -q '"version": "0.64.0"' "$PLUGIN_ROOT/.claude-plugin/plugin.json"
  grep -q '"version": "0.64.0"' "$PLUGIN_ROOT/package.json"
  ! grep -q '## \[0.64.1\]' "$PLUGIN_ROOT/CHANGELOG.md" || false
}

@test "release refuses to replace an existing remote release branch" {
  init_release_fixture_origin
  git -C "$TMP_ROOT" push -q origin HEAD:refs/heads/release/v0.64.1
  REMOTE_OID_BEFORE="$(git -C "$ORIGIN" rev-parse refs/heads/release/v0.64.1)"

  run python3 "$PLUGIN_ROOT/scripts/release.py" patch --ci

  [ "$status" -eq 1 ]
  [[ "$output" == *"remote branch origin/release/v0.64.1 already exists"* ]] || false
  [[ "$output" == *"No file, branch, or remote ref was changed."* ]] || false
  [ "$(git -C "$ORIGIN" rev-parse refs/heads/release/v0.64.1)" = "$REMOTE_OID_BEFORE" ]
  [ -z "$(git -C "$TMP_ROOT" branch --list release/v0.64.1)" ]
  grep -q '"version": "0.64.0"' "$PLUGIN_ROOT/.claude-plugin/plugin.json"
  ! grep -q '## \[0.64.1\]' "$PLUGIN_ROOT/CHANGELOG.md" || false
}

@test "release refuses unrelated staged content and leaves the index untouched" {
  printf 'unrelated staged\n' >"$TMP_ROOT/unrelated.txt"
  git -C "$TMP_ROOT" add unrelated.txt
  STAGED_BLOB_BEFORE="$(git -C "$TMP_ROOT" rev-parse :unrelated.txt)"
  cp "$TMP_ROOT/.git/index" "$TMP_ROOT/index.before"

  run python3 "$PLUGIN_ROOT/scripts/release.py" patch --ci

  [ "$status" -eq 1 ]
  [[ "$output" == *"unrelated staged changes would enter the release commit: unrelated.txt"* ]] || false
  [[ "$output" == *"No file, branch, or remote ref was changed."* ]] || false
  [ "$(git hash-object "$TMP_ROOT/index.before")" = "$(git hash-object "$TMP_ROOT/.git/index")" ]
  [ "$(git -C "$TMP_ROOT" rev-parse :unrelated.txt)" = "$STAGED_BLOB_BEFORE" ]
  [ -z "$(git -C "$TMP_ROOT" branch --list release/v0.64.1)" ]
  grep -q '"version": "0.64.0"' "$PLUGIN_ROOT/.claude-plugin/plugin.json"
  ! grep -q '## \[0.64.1\]' "$PLUGIN_ROOT/CHANGELOG.md" || false
}

@test "local release preparation writes no remote refs and leaves the installer version alone" {
  install_release_make_mock
  init_release_fixture_origin
  install_release_push_logging_git
  printf '{\n  "name": "installer",\n  "version": "9.9.9"\n}\n' >"$TMP_ROOT/package.json"
  git -C "$ORIGIN" show-ref >"$TMP_ROOT/origin-refs.before"

  run env PATH="$MOCK_BIN:$RELEASE_TEST_PATH" \
    bash -c 'printf "y\n" | python3 "$1" patch' _ "$PLUGIN_ROOT/scripts/release.py"

  [ "$status" -eq 0 ]
  [[ "$output" == *"Created branch release/v0.64.1"* ]] || false
  [[ "$output" == *"Run: git push origin release/v0.64.1"* ]] || false
  [ ! -s "$RELEASE_PUSH_LOG" ]
  git -C "$ORIGIN" show-ref >"$TMP_ROOT/origin-refs.after"
  diff "$TMP_ROOT/origin-refs.before" "$TMP_ROOT/origin-refs.after"
  [ "$(git -C "$TMP_ROOT" rev-parse --abbrev-ref HEAD)" = "release/v0.64.1" ]
  [ "$(git -C "$TMP_ROOT" log -1 --pretty=%s)" = "Release v0.64.1" ]
  grep -q '"version": "0.64.1"' "$PLUGIN_ROOT/.claude-plugin/plugin.json"
  grep -q '"version": "9.9.9"' "$TMP_ROOT/package.json"
}

@test "failed CI push leaves every existing remote ref at its original OID" {
  install_release_make_mock
  init_release_fixture_origin
  install_release_push_logging_git
  git -C "$ORIGIN" show-ref >"$TMP_ROOT/origin-refs.before"

  run env PATH="$MOCK_BIN:$RELEASE_TEST_PATH" RELEASE_PUSH_FAILS=1 \
    python3 "$PLUGIN_ROOT/scripts/release.py" patch --ci

  [ "$status" -eq 1 ]
  [[ "$output" == *"Release git step failed: git push origin release/v0.64.1"* ]] || false
  [[ "$output" == *"Restored release files to their pre-release state."* ]] || false
  [ "$(cat "$RELEASE_PUSH_LOG")" = "push origin release/v0.64.1" ]
  git -C "$ORIGIN" show-ref >"$TMP_ROOT/origin-refs.after"
  diff "$TMP_ROOT/origin-refs.before" "$TMP_ROOT/origin-refs.after"
  grep -q '"version": "0.64.0"' "$PLUGIN_ROOT/.claude-plugin/plugin.json"
  ! grep -q '## \[0.64.1\]' "$PLUGIN_ROOT/CHANGELOG.md" || false

  # The attempt created a branch it must not delete, so it has to name it.
  [ -n "$(git -C "$TMP_ROOT" branch --list release/v0.64.1)" ]
  [[ "$output" == *"Left local branch release/v0.64.1 in place"* ]] || false
  [[ "$output" == *"git branch -D release/v0.64.1"* ]] || false

  # Retrying without that cleanup refuses on the leftover instead of replacing it.
  LEFTOVER_OID="$(git -C "$TMP_ROOT" rev-parse release/v0.64.1)"
  run env PATH="$MOCK_BIN:$RELEASE_TEST_PATH" RELEASE_PUSH_FAILS=1 \
    python3 "$PLUGIN_ROOT/scripts/release.py" patch --ci

  [ "$status" -eq 1 ]
  [[ "$output" == *"local branch release/v0.64.1 already exists"* ]] || false
  [ "$(git -C "$TMP_ROOT" rev-parse release/v0.64.1)" = "$LEFTOVER_OID" ]
  [ "$(cat "$RELEASE_PUSH_LOG")" = "push origin release/v0.64.1" ]
}

@test "release fixtures keep signing local when the inherited signer is unavailable" {
  [ "$(git config --global --get commit.gpgsign)" = "true" ]
  [ "$(git config --global --get tag.gpgsign)" = "true" ]
  [ ! -e "$(git config --global --get gpg.program)" ]
  [ "$(git -C "$TMP_ROOT" config --get commit.gpgsign)" = "false" ]
  [ "$(git -C "$TMP_ROOT" config --get tag.gpgsign)" = "false" ]
  install_release_make_mock

  run env PATH="$MOCK_BIN:$RELEASE_TEST_PATH" bash -c 'printf "y\n" | python3 "$1" patch' _ "$PLUGIN_ROOT/scripts/release.py"

  [ "$status" -eq 0 ]
  [ "$(git -C "$TMP_ROOT" log -1 --pretty=%s)" = "Release v0.64.1" ]
  [ "$(git -C "$TMP_ROOT" log -1 --pretty='%G?')" = "N" ]
}

@test "release refuses when origin cannot be inspected" {
  git -C "$TMP_ROOT" remote add origin "$TMP_ROOT/nonexistent.git"
  cp "$TMP_ROOT/.git/index" "$TMP_ROOT/index.before"

  run python3 "$PLUGIN_ROOT/scripts/release.py" patch --ci

  [ "$status" -eq 1 ]
  [[ "$output" == *"could not inspect origin/release/v0.64.1"* ]] || false
  [[ "$output" == *"No file, branch, or remote ref was changed."* ]] || false
  [ "$(git hash-object "$TMP_ROOT/index.before")" = "$(git hash-object "$TMP_ROOT/.git/index")" ]
  [ -z "$(git -C "$TMP_ROOT" branch --list release/v0.64.1)" ]
  grep -q '"version": "0.64.0"' "$PLUGIN_ROOT/.claude-plugin/plugin.json"
  ! grep -q '## \[0.64.1\]' "$PLUGIN_ROOT/CHANGELOG.md" || false
}

@test "release refuses work staged during verification and keeps it staged" {
  MOCK_BIN="$TMP_ROOT/bin"
  mkdir -p "$MOCK_BIN"
  cat >"$MOCK_BIN/make" <<'SH'
#!/bin/sh
set -e

if [ "$*" = "check-deps" ]; then
  exit 0
fi

if [ "$*" != "verify" ]; then
  echo "unexpected make args: $*" >&2
  exit 2
fi

grep -q '"version": "0.64.1"' .claude-plugin/plugin.json
# Stand in for a contributor staging unrelated work while verification runs.
printf 'staged during verify\n' >"$RELEASE_RACE_ROOT/unrelated.txt"
git -C "$RELEASE_RACE_ROOT" add unrelated.txt
SH
  chmod +x "$MOCK_BIN/make"

  run env PATH="$MOCK_BIN:$RELEASE_TEST_PATH" RELEASE_RACE_ROOT="$TMP_ROOT" \
    python3 "$PLUGIN_ROOT/scripts/release.py" patch --ci

  [ "$status" -eq 1 ]
  [[ "$output" == *"unrelated staged changes would enter the release commit: unrelated.txt"* ]] || false
  [[ "$output" == *"Aborting after restoring release files."* ]] || false
  # The refusal must not discard the staging it refused for.
  [ "$(git -C "$TMP_ROOT" rev-parse :unrelated.txt)" = "$(git hash-object "$TMP_ROOT/unrelated.txt")" ]
  [ -z "$(git -C "$TMP_ROOT" branch --list release/v0.64.1)" ]
  grep -q '"version": "0.64.0"' "$PLUGIN_ROOT/.claude-plugin/plugin.json"
  ! grep -q '## \[0.64.1\]' "$PLUGIN_ROOT/CHANGELOG.md" || false
}

@test "release ignores a rename Git detects in the working tree" {
  install_release_make_mock
  printf 'aaaa\nbbbb\ncccc\ndddd\neeee\n' >"$TMP_ROOT/rename-source.txt"
  git -C "$TMP_ROOT" add rename-source.txt
  git -C "$TMP_ROOT" commit -m "add rename source" >/dev/null
  mv "$TMP_ROOT/rename-source.txt" "$TMP_ROOT/rename-target.txt"
  git -C "$TMP_ROOT" add -N rename-target.txt
  # Git reports this in the worktree column, which stages nothing.
  [[ "$(git -C "$TMP_ROOT" status --porcelain -- rename-source.txt rename-target.txt)" == " R "* ]] || false

  run env PATH="$MOCK_BIN:$RELEASE_TEST_PATH" bash -c 'printf "y\n" | python3 "$1" patch' _ "$PLUGIN_ROOT/scripts/release.py"

  [ "$status" -eq 0 ]
  [[ "$output" != *"Release preflight refused"* ]] || false
  [ "$(git -C "$TMP_ROOT" rev-parse --abbrev-ref HEAD)" = "release/v0.64.1" ]
  [ "$(git -C "$TMP_ROOT" log -1 --pretty=%s)" = "Release v0.64.1" ]
}

@test "the branch re-check does not re-inspect the remote" {
  init_release_fixture_origin
  MOCK_BIN="$TMP_ROOT/bin"
  mkdir -p "$MOCK_BIN"
  cat >"$MOCK_BIN/make" <<'SH'
#!/bin/sh
set -e

if [ "$*" = "check-deps" ]; then
  exit 0
fi

if [ "$*" != "verify" ]; then
  echo "unexpected make args: $*" >&2
  exit 2
fi

grep -q '"version": "0.64.1"' .claude-plugin/plugin.json
# Break the remote after the first preflight has already inspected it.
git -C "$RELEASE_RACE_ROOT" remote set-url origin "$RELEASE_RACE_ROOT/nonexistent.git"
SH
  chmod +x "$MOCK_BIN/make"

  run env PATH="$MOCK_BIN:$RELEASE_TEST_PATH" RELEASE_RACE_ROOT="$TMP_ROOT" \
    bash -c 'printf "y\n" | python3 "$1" patch' _ "$PLUGIN_ROOT/scripts/release.py"

  [ "$status" -eq 0 ]
  [[ "$output" != *"could not inspect origin"* ]] || false
  [ "$(git -C "$TMP_ROOT" rev-parse --abbrev-ref HEAD)" = "release/v0.64.1" ]
  [ "$(git -C "$TMP_ROOT" log -1 --pretty=%s)" = "Release v0.64.1" ]
}

@test "release commits content staged in its own files" {
  install_release_make_mock
  printf '# Changelog\nstaged release note\n' >"$PLUGIN_ROOT/CHANGELOG.md"
  git -C "$TMP_ROOT" add trackbed/CHANGELOG.md

  run env PATH="$MOCK_BIN:$RELEASE_TEST_PATH" bash -c 'printf "y\n" | python3 "$1" patch' _ "$PLUGIN_ROOT/scripts/release.py"

  [ "$status" -eq 0 ]
  [[ "$output" != *"Release preflight refused"* ]] || false
  # Documented in RELEASE.md: release-owned files are rewritten from disk and committed,
  # so staging them is not the "unrelated staged content" the preflight refuses.
  git -C "$TMP_ROOT" show HEAD:trackbed/CHANGELOG.md | grep -q 'staged release note'
  [ "$(git -C "$TMP_ROOT" show --name-only --pretty=format: HEAD | sed '/^$/d' | sort | tr '\n' ' ')" \
    = "trackbed/.claude-plugin/plugin.json trackbed/CHANGELOG.md trackbed/package.json " ]
}

@test "an incomplete refusal rollback names the files it could not restore" {
  MOCK_BIN="$TMP_ROOT/bin"
  mkdir -p "$MOCK_BIN"
  cat >"$MOCK_BIN/make" <<'SH'
#!/bin/sh
set -e

if [ "$*" = "check-deps" ]; then
  exit 0
fi

if [ "$*" != "verify" ]; then
  echo "unexpected make args: $*" >&2
  exit 2
fi

grep -q '"version": "0.64.1"' .claude-plugin/plugin.json
# Trigger the re-check after release files have changed.
printf 'staged during verify\n' >"$RELEASE_RACE_ROOT/unrelated.txt"
git -C "$RELEASE_RACE_ROOT" add unrelated.txt
SH
  chmod +x "$MOCK_BIN/make"

  run env PATH="$MOCK_BIN:$RELEASE_TEST_PATH" RELEASE_RACE_ROOT="$TMP_ROOT" \
    PYTHONPATH="$PLUGIN_ROOT/scripts" python3 - patch --ci <<'PY'
import errno
from pathlib import Path
from unittest.mock import patch

import release

write_bytes = Path.write_bytes


def fail_changelog_restore(path, contents):
    if path == release.get_repo_root() / "CHANGELOG.md":
        raise PermissionError(errno.EACCES, "Permission denied", path)
    return write_bytes(path, contents)


with patch.object(Path, "write_bytes", fail_changelog_restore):
    raise SystemExit(release.main())
PY

  [ "$status" -eq 2 ]
  [[ "$output" == *"Still holding this release's content: $PLUGIN_ROOT/CHANGELOG.md"* ]] || false
  [[ "$output" == *"Restore those files yourself; your index was not touched."* ]] || false
  [[ "$output" == *"Release file restore failed:"* ]] || false
  [[ "$output" == *"Permission denied"* ]] || false
  [[ "$output" == *"Aborting with incomplete rollback."* ]] || false
  # No manual-recovery block: it would tell the operator to overwrite the index.
  [[ "$output" != *"Automatic rollback was incomplete."* ]] || false
  # The staged work that caused the refusal is still staged.
  [ "$(git -C "$TMP_ROOT" rev-parse :unrelated.txt)" = "$(git hash-object "$TMP_ROOT/unrelated.txt")" ]
  [ -z "$(git -C "$TMP_ROOT" branch --list release/v0.64.1)" ]
}

@test "release workflow isolates SkillSpector from verification dependencies" {
  WORKFLOW="$BATS_TEST_DIRNAME/../../.github/workflows/release.yml"
  workflow_step() {
    local name="$1"
    sed -n "/^      - name: $name\$/,/^      - name: /p" "$WORKFLOW" | sed '$d'
  }

  verification_install="$(workflow_step "Install release verification dependencies")"
  scanner_install="$(workflow_step "Install isolated SkillSpector")"
  dependency_check="$(workflow_step "Check release verification dependencies")"
  dry_run_verification="$(workflow_step "Run dry-run release verification")"
  scanner_run="$(workflow_step "Run SkillSpector release scan")"

  [ -n "$verification_install" ]
  [ -n "$scanner_install" ]
  [ -n "$dependency_check" ]
  [ -n "$dry_run_verification" ]
  [ -n "$scanner_run" ]
  [[ "$verification_install" != *"SkillSpector.git"* ]] || false
  [[ "$scanner_install" == *'python3 -m venv "$RUNNER_TEMP/skillspector-venv"'* ]] || false
  [[ "$scanner_install" == *'"$RUNNER_TEMP/skillspector-venv/bin/python" -m pip install'* ]] || false
  [[ "$scanner_install" == *'ln -s "$RUNNER_TEMP/skillspector-venv/bin/skillspector" "$RUNNER_TEMP/skillspector-bin/skillspector"'* ]] || false
  [[ "$scanner_install" != *"GITHUB_PATH"* ]] || false
  [[ "$dependency_check" == *'PATH="$RUNNER_TEMP/skillspector-bin:$PATH"'* ]] || false
  [[ "$dry_run_verification" == *'PATH="$RUNNER_TEMP/skillspector-bin:$PATH"'* ]] || false
  [[ "$scanner_run" == *'PATH="$RUNNER_TEMP/skillspector-bin:$PATH"'* ]] || false
}

@test "release tag workflow calls Codex publication for the exact release tag" {
  WORKFLOW="$BATS_TEST_DIRNAME/../../.github/workflows/release-tag.yml"

  grep -q '^  publish-codex:$' "$WORKFLOW"
  grep -q '    needs: tag' "$WORKFLOW"
  grep -q '      tag: \${{ steps.release.outputs.tag }}' "$WORKFLOW"
  grep -q '    uses: ./.github/workflows/publish-codex-plugin.yml' "$WORKFLOW"
  grep -q '      source_ref: \${{ needs.tag.outputs.tag }}' "$WORKFLOW"
  grep -q 'echo "tag=v\${VERSION}" >>"\$GITHUB_OUTPUT"' "$WORKFLOW"
}

@test "release tag workflow deploys the docs site once the release is tagged" {
  WORKFLOW="$BATS_TEST_DIRNAME/../../.github/workflows/release-tag.yml"
  deploy_job="$(sed -n '/^  deploy-docs:$/,$p' "$WORKFLOW")"

  # The workflow runs only for a merged release Pull Request.
  grep -q "startsWith(github.event.pull_request.head.ref, 'release/v')" "$WORKFLOW"
  grep -q 'github.event.pull_request.merged == true' "$WORKFLOW"
  [ -n "$deploy_job" ]
  [[ "$deploy_job" == *'    needs: tag'* ]] || false
  [[ "$deploy_job" == *'    permissions: {}'* ]] || false
  [[ "$deploy_job" == *'    uses: ./.github/workflows/deploy-docs-site.yml'* ]] || false
  [[ "$deploy_job" == *'      VERCEL_DEPLOY_HOOK_URL: ${{ secrets.VERCEL_DEPLOY_HOOK_URL }}'* ]] || false
}

@test "docs deployment workflow posts the Deploy Hook and skips without the secret" {
  WORKFLOW="$BATS_TEST_DIRNAME/../../.github/workflows/deploy-docs-site.yml"
  VERCEL_CONFIG="$BATS_TEST_DIRNAME/../../site/vercel.json"

  grep -q '^  workflow_call:$' "$WORKFLOW"
  grep -q '^  workflow_dispatch:$' "$WORKFLOW"
  grep -q '^permissions: {}$' "$WORKFLOW"
  # The URL is a credential: it reaches the shell through the environment only.
  [ "$(grep -c 'secrets\.VERCEL_DEPLOY_HOOK_URL' "$WORKFLOW")" -eq 1 ]
  grep -q '          VERCEL_DEPLOY_HOOK_URL: \${{ secrets.VERCEL_DEPLOY_HOOK_URL }}' "$WORKFLOW"
  grep -q 'if \[ -z "\$VERCEL_DEPLOY_HOOK_URL" \]; then' "$WORKFLOW"
  grep -q -- '--request POST --output /dev/null "\$VERCEL_DEPLOY_HOOK_URL"' "$WORKFLOW"
  grep -q -- 'curl --fail ' "$WORKFLOW"
  # Only the hook deploys: Vercel must not also deploy every push.
  [ "$(jq -r '.git.deploymentEnabled' "$VERCEL_CONFIG")" = "false" ]
  [ "$(jq -r 'has("ignoreCommand")' "$VERCEL_CONFIG")" = "false" ]
}

@test "Codex publication workflow accepts a release ref and remains tag-triggered" {
  WORKFLOW="$BATS_TEST_DIRNAME/../../.github/workflows/publish-codex-plugin.yml"

  grep -q '^  workflow_call:$' "$WORKFLOW"
  grep -q '^  push:$' "$WORKFLOW"
  grep -q '      - "v\*"' "$WORKFLOW"
  grep -q '      source_ref:' "$WORKFLOW"
  grep -q '          ref: \${{ inputs.source_ref || github.ref }}' "$WORKFLOW"
  grep -q 'git commit -q -m "Build Codex plugin from \${SOURCE_SHA}"' "$WORKFLOW"
}

# Execute the actual publication step so extraction failures must stop before gh.
run_release_pr_step() {
  python3 - "$BATS_TEST_DIRNAME/../../.github/workflows/release.yml" "$TMP_ROOT/pr-step.sh" <<'PY'
from pathlib import Path
import sys
source = Path(sys.argv[1]).read_text().split('      - name: Create Pull Request\n', 1)[1]
script = source.split('        run: |\n', 1)[1]
script = '\n'.join(line[10:] for line in script.splitlines())
Path(sys.argv[2]).write_text(script.replace('${{ steps.release.outputs.version }}', '0.64.1'))
PY
  MOCK_BIN="$TMP_ROOT/bin"
  mkdir -p "$MOCK_BIN"
  cat >"$MOCK_BIN/gh" <<'SH'
#!/bin/sh
printf '%s\n' "$*" >>"$RUNNER_TEMP/gh.log"
SH
  chmod +x "$MOCK_BIN/gh"
  run env PATH="$MOCK_BIN:$RELEASE_TEST_PATH" RUNNER_TEMP="$TMP_ROOT" \
    bash -e "$TMP_ROOT/pr-step.sh"
}

@test "release PR publication stops when the changelog section is missing" {
  cd "$TMP_ROOT"
  run_release_pr_step
  [ "$status" -ne 0 ]
  [[ "$output" == *"Missing changelog section for 0.64.1"* ]] || false
  [ ! -e "$TMP_ROOT/gh.log" ]
}

@test "release PR publication stops when changelog reading fails" {
  rm "$PLUGIN_ROOT/CHANGELOG.md"
  cd "$TMP_ROOT"
  run_release_pr_step
  [ "$status" -ne 0 ]
  [[ "$output" == *"FileNotFoundError"* ]] || false
  [ ! -e "$TMP_ROOT/gh.log" ]
}

@test "release PR publication refuses a section with no notes" {
  printf '# Changelog\n\n## [0.64.1] - 2026-11-16\n\n### Fixed\n\n## [0.64.0]\n- Older notes\n' >"$PLUGIN_ROOT/CHANGELOG.md"
  cd "$TMP_ROOT"
  run_release_pr_step
  [ "$status" -ne 0 ]
  [[ "$output" == *"Empty changelog section for 0.64.1"* ]] || false
  [ ! -e "$TMP_ROOT/gh.log" ]
}

@test "release PR publication includes only the requested release notes" {
  cat >"$PLUGIN_ROOT/CHANGELOG.md" <<'MD'
# Changelog

## [0.64.1] - 2026-11-16

### Fixed

[diagnostics]: https://example.com/diagnostics

- Read the [recovery diagnostics][diagnostics] and the [upgrade guide][].

## [0.64.0]

- Older notes

[0.64.1]: https://example.com/v0.64.1
[0.64.0]: https://example.com/v0.64.0
[Upgrade Guide]: <https://example.com/upgrade>
  "Upgrade guide"
MD
  cd "$TMP_ROOT"
  run_release_pr_step
  [ "$status" -eq 0 ]
  [ -s "$TMP_ROOT/gh.log" ]
  grep -Fq '[recovery diagnostics][diagnostics]' "$TMP_ROOT/release-pr-body.md"
  grep -Fq '[diagnostics]: https://example.com/diagnostics' "$TMP_ROOT/release-pr-body.md"
  grep -Fq '[0.64.1]: https://example.com/v0.64.1' "$TMP_ROOT/release-pr-body.md"
  grep -Fq '[Upgrade Guide]: <https://example.com/upgrade>' "$TMP_ROOT/release-pr-body.md"
  grep -Fq '  "Upgrade guide"' "$TMP_ROOT/release-pr-body.md"
  ! grep -q 'Older notes' "$TMP_ROOT/release-pr-body.md" || false
  ! grep -Fq '[0.64.0]:' "$TMP_ROOT/release-pr-body.md" || false
}
