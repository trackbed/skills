#!/usr/bin/env bats

load 'test_helper/common'

setup() {
  SCRIPT_DIR="$(cd "$BATS_TEST_DIRNAME/.." && pwd)/scripts"
  RECREATE="$SCRIPT_DIR/../skills/git:recreate-commits/scripts/recreate.sh"
  TMP_DIR="$(mktemp -d)"
  ORIGIN="$TMP_DIR/origin.git"
  WORK="$TMP_DIR/work"
  BIN_DIR="$TMP_DIR/bin"
  mkdir -p "$BIN_DIR"
  write_no_pr_gh
  export PATH="$BIN_DIR:$PATH"

  init_test_git_repo "$WORK" --origin "$ORIGIN"
  cd "$WORK"
  git remote set-head origin main > /dev/null 2>&1
  git switch -c feature > /dev/null 2>&1
}

teardown() {
  if [ -n "${TMP_DIR:-}" ] && [ -d "$TMP_DIR" ]; then
    rm -rf "$TMP_DIR"
  fi
}

write_no_pr_gh() {
  cat > "$BIN_DIR/gh" << 'GH'
#!/bin/sh
echo "no pull requests found for branch \"$(git branch --show-current)\"" >&2
exit 1
GH
  chmod +x "$BIN_DIR/gh"
}

write_broken_gh() {
  cat > "$BIN_DIR/gh" << 'GH'
#!/bin/sh
echo 'failed to connect to api.github.com' >&2
exit 1
GH
  chmod +x "$BIN_DIR/gh"
}

write_failing_git_ls_tree() {
  local real_git
  real_git="${CONDUCTOR_REAL_GIT_PATH:-$(command -v git)}"
  cat > "$BIN_DIR/git" << GIT
#!/bin/sh
if [ "\$1" = "ls-tree" ]; then
  last_argument=""
  for argument in "\$@"; do
    last_argument="\$argument"
  done
  if [ "\$last_argument" = "\${MOCK_GIT_LS_TREE_PATH:-}" ]; then
    exit 88
  fi
fi
exec "$real_git" "\$@"
GIT
  chmod +x "$BIN_DIR/git"
}

commit_file() {
  local file="$1"
  local content="$2"
  local message="$3"
  printf '%s\n' "$content" > "$file"
  git add "$file"
  git commit -m "$message" > /dev/null
}

create_remote_branch() {
  local branch="$1"
  git branch "$branch" main
  git push origin "$branch" > /dev/null 2>&1
  git fetch origin "$branch:refs/remotes/origin/$branch" > /dev/null 2>&1
}

@test "backup preparation does not create a recovery branch after GitHub lookup failure" {
  create_remote_branch development
  git config --local trackbed.baseBranch development
  write_broken_gh

  run "$RECREATE" base

  [ "$status" -eq 1 ]
  [[ "$output" == *"Could not determine whether the current branch has a Pull Request"* ]] || false
  ! git show-ref --verify --quiet refs/heads/feature-recreate-backup || false
}

@test "backup preparation rejects detached HEAD" {
  git checkout --detach HEAD > /dev/null 2>&1

  run "$RECREATE" base

  [ "$status" -eq 1 ]
  [[ "$output" == *"HEAD is detached; switch to the feature branch first"* ]] || false
}

@test "backup preparation rejects running on the base branch itself" {
  git switch main > /dev/null 2>&1

  run "$RECREATE" base

  [ "$status" -eq 1 ]
  [[ "$output" == *"Current branch is the base branch 'main'; switch to a feature branch first"* ]] || false
}

@test "backup preparation rejects production main even when configured workbench is development" {
  create_remote_branch development
  git config --local trackbed.baseBranch development
  git switch -q main

  run "$RECREATE" base --base development

  [ "$status" -eq 1 ]
  [[ "$output" == *"protected workbench or production branch"* ]] || false
}

@test "backup preparation protects configured development when the explicit base is main" {
  create_remote_branch development
  git config --local trackbed.baseBranch development
  git switch -q development

  run "$RECREATE" base --base main

  [ "$status" -eq 1 ]
  [[ "$output" == *"protected workbench or production branch"* ]] || false
  ! git show-ref --verify --quiet refs/heads/development-recreate-backup || false
}

@test "backup preparation permits develop when it has no protected branch role" {
  git switch -c develop > /dev/null 2>&1
  commit_file "develop.txt" "feature work" "Work on develop"
  local original_tip
  original_tip="$(git rev-parse HEAD)"

  run "$RECREATE" base --base main

  [ "$status" -eq 0 ]
  [ "$(jq -er .base.original_branch <<< "$output")" = "develop" ]
  [ "$(jq -er .base.original_tip <<< "$output")" = "$original_tip" ]
  [ "$(git rev-parse develop-recreate-backup)" = "$original_tip" ]
  [ "$(git rev-parse HEAD)" = "$original_tip" ]
}

@test "after commit fails when it does not resolve" {
  run "$RECREATE" base --after missing-commit

  [ "$status" -eq 1 ]
  [[ "$output" == *"--after commit 'missing-commit' does not resolve"* ]] || false
}

@test "after commit fails when it is not an ancestor of HEAD" {
  git switch -c sibling main > /dev/null 2>&1
  commit_file "sibling.txt" "sibling" "sibling"
  local sibling_commit
  sibling_commit="$(git rev-parse HEAD)"
  git switch feature > /dev/null 2>&1

  run "$RECREATE" base --after "$sibling_commit"

  [ "$status" -eq 1 ]
  [[ "$output" == *"--after commit '$sibling_commit' is not an ancestor of HEAD"* ]] || false
}

@test "backup preparation exports reset point original tip and creates recovery branch" {
  commit_file "feature.txt" "feature" "feature commit"
  local feature_tip
  feature_tip="$(git rev-parse HEAD)"

  run "$RECREATE" base

  [ "$status" -eq 0 ]
  [ "$(jq -er .base.reset_point <<< "$output")" = "$(jq -er .base.merge_base <<< "$output")" ]
  [ "$(jq -er .base.original_branch <<< "$output")" = "feature" ]
  [ "$(jq -er .base.original_tip <<< "$output")" = "$feature_tip" ]
  [ "$(jq -er .base.backup_ref <<< "$output")" = "feature-recreate-backup" ]
  [ "$(git rev-parse feature-recreate-backup)" = "$feature_tip" ]
}

@test "backup preparation reuses an existing exact-tip recovery branch on retry" {
  commit_file "feature.txt" "feature" "feature commit"
  local feature_tip
  feature_tip="$(git rev-parse HEAD)"
  git branch feature-recreate-backup "$feature_tip"

  run "$RECREATE" base

  [ "$status" -eq 0 ]
  [ "$(jq -er .base.original_tip <<< "$output")" = "$feature_tip" ]
  [ "$(jq -er .base.backup_ref <<< "$output")" = "feature-recreate-backup" ]
  [ "$(git rev-parse feature-recreate-backup)" = "$feature_tip" ]
}

@test "backup preparation preserves Git base branch names with non-UTF-8 bytes" {
  local branch=$'release-\302'
  if ! git branch "$branch" main; then
    skip "Git cannot store this ref on the test filesystem"
  fi
  git push origin "$branch" > /dev/null 2>&1

  run env LC_ALL=C.UTF-8 "$RECREATE" base --base "$branch"

  [ "$status" -eq 0 ]
  [ "$(git rev-parse feature-recreate-backup)" = "$(git rev-parse HEAD)" ]
}

@test "backup preparation detects a checkout change during backup creation" {
  local real_git feature_tip
  real_git="$(command -v git)"
  feature_tip="$(git rev-parse HEAD)"
  cat > "$BIN_DIR/git" << GIT
#!/bin/sh
if [ "\$1" = branch ] && [ "\$2" = feature-recreate-backup ]; then
  "$real_git" switch -q main || exit
fi
exec "$real_git" "\$@"
GIT
  chmod +x "$BIN_DIR/git"

  run "$RECREATE" base

  [ "$status" -eq 1 ]
  [ "$(jq -er .message <<< "$output")" = "The current branch changed after base resolution; stop before rewriting history." ]
  [ "$(git rev-parse feature-recreate-backup)" = "$feature_tip" ]
}

@test "backup preparation honors a caller-selected retry-safe backup ref" {
  commit_file "feature.txt" "feature" "feature commit"
  local feature_tip
  feature_tip="$(git rev-parse HEAD)"
  local backup_ref="feature-recreate-backup-${feature_tip}"

  run "$RECREATE" base --backup-ref "$backup_ref"

  [ "$status" -eq 0 ]
  [ "$(jq -er .base.backup_ref <<< "$output")" = "$backup_ref" ]
  [ "$(git rev-parse "$backup_ref")" = "$feature_tip" ]
}

@test "backup preparation rejects a custom backup ref that aliases the current branch" {
  commit_file "feature.txt" "feature" "feature commit"
  local feature_tip
  feature_tip="$(git rev-parse HEAD)"

  run "$RECREATE" base --backup-ref feature

  [ "$status" -eq 1 ]
  [[ "$output" == *"--backup-ref must not name the current branch being rewritten"* ]] || false
  [ "$(git rev-parse feature)" = "$feature_tip" ]
}

@test "backup preparation uses after commit as reset point" {
  commit_file "one.txt" "one" "feature one"
  local after_commit
  after_commit="$(git rev-parse HEAD)"
  commit_file "two.txt" "two" "feature two"
  local feature_tip
  feature_tip="$(git rev-parse HEAD)"

  run "$RECREATE" base --after "$after_commit"

  [ "$status" -eq 0 ]
  [ "$(jq -er .base.after_commit <<< "$output")" = "$after_commit" ]
  [ "$(jq -er .base.reset_point <<< "$output")" = "$after_commit" ]
  [ "$(jq -er .base.original_tip <<< "$output")" = "$feature_tip" ]
}

@test "backup preparation rejects dirty working tree" {
  printf 'dirty\n' >> tracked.txt

  run "$RECREATE" base

  [ "$status" -eq 1 ]
  [[ "$output" == *"Working tree has uncommitted or untracked changes; commit them or use 'git stash --include-untracked' first"* ]] || false
}

@test "backup preparation rejects untracked work that reset hard would overwrite" {
  git rm tracked.txt > /dev/null
  git commit -m "delete tracked file" > /dev/null
  printf 'untracked replacement\n' > tracked.txt

  run "$RECREATE" base

  [ "$status" -eq 1 ]
  [[ "$output" == *"Working tree has uncommitted or untracked changes; commit them or use 'git stash --include-untracked' first"* ]] || false
  ! git show-ref --verify --quiet refs/heads/feature-recreate-backup || false
}

@test "backup preparation rejects ignored work that overlaps the reset point" {
  git rm tracked.txt > /dev/null
  printf 'tracked.txt\n' > .gitignore
  git add .gitignore
  git commit -m "delete and ignore tracked file" > /dev/null
  printf 'ignored replacement\n' > tracked.txt

  run "$RECREATE" base

  [ "$status" -eq 1 ]
  [[ "$output" == *"Ignored path 'tracked.txt' overlaps content restored by the reset"* ]] || false
  ! git show-ref --verify --quiet refs/heads/feature-recreate-backup || false
}

@test "backup preparation rejects modified assume-unchanged tracked content" {
  git update-index --assume-unchanged tracked.txt
  printf 'hidden modification\n' > tracked.txt

  run "$RECREATE" base

  [ "$status" -eq 1 ]
  [[ "$output" == *"Assume-unchanged or skip-worktree content differs from the index"* ]] || false
  [ "$(cat tracked.txt)" = "hidden modification" ]
  ! git show-ref --verify --quiet refs/heads/feature-recreate-backup || false
}

@test "backup preparation permits clean assume-unchanged tracked content" {
  git update-index --assume-unchanged tracked.txt

  run "$RECREATE" base

  [ "$status" -eq 0 ]
  [ "$(jq -er .base.original_branch <<< "$output")" = "feature" ]
  [[ "$(git ls-files -v tracked.txt)" == h* ]] || false
}

@test "backup preparation rejects modified skip-worktree tracked content" {
  git update-index --skip-worktree tracked.txt
  printf 'hidden modification\n' > tracked.txt

  run "$RECREATE" base

  [ "$status" -eq 1 ]
  [[ "$output" == *"skip-worktree content differs from the index"* ]] || false
  [ "$(cat tracked.txt)" = "hidden modification" ]
  ! git show-ref --verify --quiet refs/heads/feature-recreate-backup || false
}

@test "backup preparation permits clean and absent skip-worktree paths" {
  commit_file "sparse.txt" "sparse" "add a path outside the sparse checkout"
  git update-index --skip-worktree tracked.txt sparse.txt
  rm sparse.txt

  run "$RECREATE" base

  [ "$status" -eq 0 ]
  [ "$(git ls-files -v tracked.txt sparse.txt)" = $'S sparse.txt\nS tracked.txt' ]
}

@test "backup preparation fails closed when hidden paths cannot be compared" {
  local real_git
  real_git="${CONDUCTOR_REAL_GIT_PATH:-$(command -v git)}"
  git update-index --skip-worktree tracked.txt
  cat > "$BIN_DIR/git" << GIT
#!/bin/sh
for argument in "\$@"; do
  [ "\$argument" != "update-index" ] || exit 88
done
exec "$real_git" "\$@"
GIT
  chmod +x "$BIN_DIR/git"

  run "$RECREATE" base

  [ "$status" -eq 1 ]
  [[ "$output" == *"Could not compare hidden tracked paths with the index; stop before resetting."* ]] || false
  ! git show-ref --verify --quiet refs/heads/feature-recreate-backup || false
}

@test "backup preparation fails closed when direct reset-tree inspection fails" {
  git rm tracked.txt > /dev/null
  printf 'tracked.txt\n' > .gitignore
  git add .gitignore
  git commit -m "delete and ignore tracked file" > /dev/null
  printf 'ignored replacement\n' > tracked.txt
  export MOCK_GIT_LS_TREE_PATH=tracked.txt
  write_failing_git_ls_tree

  run "$RECREATE" base

  [ "$status" -eq 1 ]
  [[ "$output" == *"Could not inspect reset point path 'tracked.txt'"* ]] || false
  ! git show-ref --verify --quiet refs/heads/feature-recreate-backup || false
}

@test "backup preparation fails closed when parent reset-tree inspection fails" {
  git switch main > /dev/null 2>&1
  commit_file "blocked" "base file" "add blocking base file"
  git push origin main > /dev/null 2>&1
  git switch feature > /dev/null 2>&1
  git rebase main > /dev/null
  git rm blocked > /dev/null
  printf 'blocked/ignored.txt\n' > .gitignore
  git add .gitignore
  git commit -m "replace file with ignored directory" > /dev/null
  mkdir -p blocked
  printf 'ignored replacement\n' > blocked/ignored.txt
  export MOCK_GIT_LS_TREE_PATH=blocked
  write_failing_git_ls_tree

  run "$RECREATE" base

  [ "$status" -eq 1 ]
  [[ "$output" == *"Could not inspect reset point path 'blocked'"* ]] || false
  ! git show-ref --verify --quiet refs/heads/feature-recreate-backup || false
}

@test "backup preparation fails closed when git status cannot inspect the worktree" {
  printf 'broken' > .git/index

  run "$RECREATE" base

  [ "$status" -eq 1 ]
  [[ "$output" == *"Could not inspect the working tree; stop before creating a recovery backup"* ]] || false
  ! git show-ref --verify --quiet refs/heads/feature-recreate-backup || false
}

@test "rewrite-state verification rejects commits created after backup" {
  commit_file "feature.txt" "feature" "feature commit"
  run "$RECREATE" base
  [ "$status" -eq 0 ]
  local original_tip reset_point
  original_tip="$(jq -er .base.original_tip <<< "$output")"
  reset_point="$(jq -er .base.reset_point <<< "$output")"
  commit_file "late.txt" "late" "late commit"

  run "$SCRIPT_DIR/verify-rewrite-state.sh" \
    --expected-branch "$(jq -er .base.original_branch <<< "$output")" \
    --expected-tip "$original_tip" \
    --reset-point "$reset_point"

  [ "$status" -eq 1 ]
  [[ "$output" == *"current tip no longer matches the captured original tip"* ]] || false
}

@test "rewrite-state verification rejects a branch change after backup" {
  commit_file "feature.txt" "feature" "feature commit"
  run "$RECREATE" base
  [ "$status" -eq 0 ]
  local original_tip reset_point
  original_tip="$(jq -er .base.original_tip <<< "$output")"
  reset_point="$(jq -er .base.reset_point <<< "$output")"
  git switch main > /dev/null 2>&1

  run "$SCRIPT_DIR/verify-rewrite-state.sh" \
    --expected-branch "$(jq -er .base.original_branch <<< "$output")" \
    --expected-tip "$original_tip" \
    --reset-point "$reset_point"

  [ "$status" -eq 1 ]
  [[ "$output" == *"current branch changed from 'feature' to 'main'"* ]] || false
}

@test "backup preparation fast-forwards matching local base branch to origin" {
  git switch main > /dev/null 2>&1
  local old_main
  old_main="$(git rev-parse HEAD)"
  commit_file "remote.txt" "remote" "remote main"
  git push origin main > /dev/null 2>&1
  git reset --hard "$old_main" > /dev/null
  git switch feature > /dev/null 2>&1

  run "$RECREATE" base

  [ "$status" -eq 0 ]
  [ "$(git rev-parse main)" = "$(git rev-parse refs/remotes/origin/main)" ]
}

@test "backup preparation rejects diverged local base branch" {
  git switch main > /dev/null 2>&1
  commit_file "local.txt" "local" "local main"
  git switch feature > /dev/null 2>&1

  run "$RECREATE" base

  [ "$status" -eq 1 ]
  [[ "$output" == *"Local base branch 'main' has diverged from origin/main; resolve manually before retrying"* ]] || false
}

@test "backup preparation leaves the local base alone for a pinned origin base or a different remote" {
  local base_tip
  base_tip="$(git rev-parse main)"
  git switch main > /dev/null 2>&1
  commit_file "local.txt" "local" "diverge from remote main"
  local local_tip
  local_tip="$(git rev-parse main)"
  git switch feature > /dev/null 2>&1
  git remote add upstream "$ORIGIN"

  run "$RECREATE" base --base main --base-commit "$base_tip"
  [ "$status" -eq 0 ]
  [ "$(git rev-parse main)" = "$local_tip" ]

  run "$RECREATE" base --base upstream/main
  [ "$status" -eq 0 ]
  [ "$(git rev-parse main)" = "$local_tip" ]
}

@test "backup preparation refuses to replace existing backup branch without force" {
  commit_file "one.txt" "one" "feature one"
  local old_tip
  old_tip="$(git rev-parse HEAD)"
  git branch feature-recreate-backup "$old_tip"
  commit_file "two.txt" "two" "feature two"

  run "$RECREATE" base

  [ "$status" -eq 1 ]
  [[ "$output" == *"Backup branch 'feature-recreate-backup' already exists at $old_tip; refusing to move it."* ]] || false
}

@test "force backup moves existing backup branch to current tip" {
  commit_file "one.txt" "one" "feature one"
  git branch feature-recreate-backup HEAD
  commit_file "two.txt" "two" "feature two"
  local new_tip
  new_tip="$(git rev-parse HEAD)"

  run "$RECREATE" base --force-backup

  [ "$status" -eq 0 ]
  [ "$(git rev-parse feature-recreate-backup)" = "$new_tip" ]
}

@test "backup preparation refuses to run from the plugin repository itself" {
  cd "$SCRIPT_DIR/.."

  run "$RECREATE" base

  [ "$status" -eq 1 ]
  [[ "$output" == *"Refusing to prepare a backup against the repository that contains this plugin script."* ]] || false
}
