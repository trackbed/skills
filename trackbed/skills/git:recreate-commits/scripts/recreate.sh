#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
PLUGIN_ROOT=$(cd -- "$SCRIPT_DIR/../../.." && pwd -P)
# shellcheck source=../../../scripts/lib/shell-helpers.sh
source "$PLUGIN_ROOT/scripts/lib/shell-helpers.sh"
# shellcheck source=../../../scripts/lib/branch-roles.sh
source "$PLUGIN_ROOT/scripts/lib/branch-roles.sh"

emit() {
  emit_json_object "python3 is required for commit recreation helper output." "$@"
}

stop() {
  emit str:status error str:message "$1"
  exit 1
}

run() {
  local output
  output=$("$@") || stop "Helper action '$action' failed. See the command diagnostics."
  printf '%s\0' "$output" | emit str:status ok stdin:output ""
}

read_stack() {
  local resolved
  resolved=$("$PLUGIN_ROOT/scripts/resolve-stack-membership.sh") || stop "$1"
  # The packaged resolver emits Bash-quoted assignments.
  eval "$resolved"
}

fast_forward_local_base() {
  local base_branch="$1" base_ref="$2" local_ref local_tip remote_tip
  local_ref="refs/heads/$base_branch"
  if git show-ref --verify --quiet "$local_ref"; then
    local_tip=$(git rev-parse "$local_ref")
    remote_tip=$(git rev-parse "$base_ref")
    if [ "$local_tip" != "$remote_tip" ]; then
      if ! git merge-base --is-ancestor "$local_tip" "$remote_tip"; then
        stop "Local base branch '$base_branch' has diverged from origin/$base_branch; resolve manually before retrying"
      fi
      git update-ref "$local_ref" "$remote_tip" "$local_tip" || stop "Could not fast-forward local base branch '$base_branch'."
    fi
  fi
}

create_recovery_backup() {
  local backup_ref="$1" original_tip="$2" force_backup="$3" existing_backup_tip
  if git show-ref --verify --quiet "refs/heads/$backup_ref"; then
    existing_backup_tip=$(git rev-parse "refs/heads/$backup_ref")
    if [ "$existing_backup_tip" = "$original_tip" ]; then
      return
    elif [ "$force_backup" -ne 1 ]; then
      echo "Backup branch '$backup_ref' already exists at $existing_backup_tip; refusing to move it." >&2
      echo "Inspect it with: git log --oneline --decorate -n 5 $backup_ref" >&2
      echo "Recover with: git reset --hard $backup_ref" >&2
      stop "After confirming it is safe to replace, rerun with --force-backup."
    fi
    git branch -f "$backup_ref" "$original_tip" > /dev/null || stop "Could not move recovery backup '$backup_ref'."
  else
    git branch "$backup_ref" "$original_tip" > /dev/null || stop "Could not create recovery backup '$backup_ref'."
  fi
}

prepare_base() {
  local base_args=(--format json) pinned_base=0 after_arg="" backup_ref="" force_backup=0
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --base | --base-commit | --after | --backup-ref)
        case "${2-}" in "" | --*) stop "$1 requires a value" ;; esac
        case "$1" in
          --base) base_args+=("$1" "$2") ;;
          --base-commit)
            base_args+=("$1" "$2")
            pinned_base=1
            ;;
          --after) after_arg="$2" ;;
          --backup-ref) backup_ref="$2" ;;
        esac
        shift 2
        ;;
      --force-backup)
        force_backup=1
        shift
        ;;
      *) stop "Unknown base preparation argument: $1" ;;
    esac
  done
  if [ -n "$backup_ref" ] && { [[ ! "$backup_ref" =~ ^[A-Za-z0-9][A-Za-z0-9._/-]*$ ]] \
    || ! git check-ref-format --branch "$backup_ref" > /dev/null 2>&1; }; then
    stop "--backup-ref must be a conservative valid branch name"
  fi

  local repo_root worktree_status original_branch original_tip
  repo_root=$(git rev-parse --show-toplevel 2> /dev/null) || stop "Not inside a git repository"
  repo_root=$(cd "$repo_root" && pwd -P)
  if [ "$SCRIPT_DIR" = "$repo_root" ] || [[ "$SCRIPT_DIR" == "$repo_root"/* ]]; then
    echo "Run the commit recreation helper from the user repository; do not cd into the plugin directory." >&2
    stop "Refusing to prepare a backup against the repository that contains this plugin script."
  fi
  worktree_status=$(git status --porcelain --untracked-files=all) \
    || stop "Could not inspect the working tree; stop before creating a recovery backup"
  if [ -n "$worktree_status" ]; then
    stop "Working tree has uncommitted or untracked changes; commit them or use 'git stash --include-untracked' first"
  fi
  original_branch=$(git symbolic-ref --quiet --short HEAD) || stop "HEAD is detached; switch to the feature branch first"
  original_tip=$(git rev-parse HEAD) || stop "Could not resolve the original tip."
  if [ "$backup_ref" = "$original_branch" ]; then
    stop "--backup-ref must not name the current branch being rewritten"
  fi
  backup_ref=${backup_ref:-"${original_branch}-recreate-backup"}

  load_branch_roles || stop "Branch roles could not be resolved."
  local result base_ref base_branch base_remote merge_base after_commit="" reset_point
  result=$("$PLUGIN_ROOT/scripts/resolve-base.sh" "${base_args[@]}") \
    || stop "Base resolution failed; see the message above and stop."
  if ! {
    LC_ALL=C IFS= read -r -d '' base_ref && LC_ALL=C IFS= read -r -d '' base_branch \
      && LC_ALL=C IFS= read -r -d '' base_remote && LC_ALL=C IFS= read -r -d '' merge_base
  } < <(read_json_string_fields "python3 is required for commit recreation helper output." "Invalid base JSON" \
    "Base resolution" nul base_ref base_branch base_remote merge_base <<< "$result"); then
    stop "Base resolution failed; see the message above and stop."
  fi
  if [ "$original_branch" = "$base_branch" ]; then
    stop "Current branch is the base branch '$base_branch'; switch to a feature branch first"
  fi
  if branch_is_protected "$original_branch"; then
    stop "Current branch '$original_branch' is a protected workbench or production branch; switch to a feature branch first"
  fi
  if [ -n "$after_arg" ]; then
    after_commit=$(git rev-parse --verify "$after_arg^{commit}" 2> /dev/null) \
      || stop "--after commit '$after_arg' does not resolve"
    if ! git merge-base --is-ancestor "$after_commit" "$original_tip"; then
      stop "--after commit '$after_arg' is not an ancestor of HEAD"
    fi
  fi
  reset_point=${after_commit:-"$merge_base"}
  "$PLUGIN_ROOT/scripts/verify-rewrite-state.sh" \
    --expected-branch "$original_branch" --expected-tip "$original_tip" --reset-point "$reset_point" \
    || stop "Rewrite preparation failed; see the message above and stop."
  if [ "$pinned_base" -eq 0 ] && [ "$base_remote" = origin ]; then
    fast_forward_local_base "$base_branch" "$base_ref"
  fi
  create_recovery_backup "$backup_ref" "$original_tip" "$force_backup"
  if [ "$(git symbolic-ref --quiet --short HEAD)" != "$original_branch" ]; then
    stop "The current branch changed after base resolution; stop before rewriting history."
  fi

  result=$(emit str:base_ref "$base_ref" str:base_branch "$base_branch" str:merge_base "$merge_base" \
    str:after_commit "$after_commit" str:reset_point "$reset_point" str:original_branch "$original_branch" \
    str:original_tip "$original_tip" str:backup_ref "$backup_ref")
  emit str:status ok json:base "$result"
}

command -v python3 > /dev/null || {
  echo "python3 is required for commit recreation helper output." >&2
  exit 1
}

action=${1-}
if [ "$#" -gt 0 ]; then shift; fi
case "$action" in
  base)
    prepare_base "$@"
    ;;
  stack)
    read_stack "Stack membership could not be determined; stop before rewriting history."
    emit str:status ok str:membership "$STACK_MEMBERSHIP" \
      str:cli_supported "$STACK_CLI_SUPPORTED" str:cli_available "$STACK_CLI_AVAILABLE" str:pr_number "$STACK_PR_NUMBER" str:number "$STACK_NUMBER"
    ;;
  inventory)
    command -v jq > /dev/null 2>&1 \
      || stop "jq is required to enumerate the stacked branches before a history rewrite."
    stack_branch_names=$("$SCRIPT_DIR/stack-branch-names.sh") \
      || stop "gh stack view returned an invalid branch inventory; stop before rewriting history."
    original_branch_in_stack=0
    while IFS= read -r branch; do
      git check-ref-format --branch "$branch" > /dev/null 2>&1 \
        || stop "gh stack view returned an invalid branch name; stop before rewriting history."
      [ "$branch" != "$1" ] || original_branch_in_stack=1
    done <<< "$stack_branch_names"
    if [ "$original_branch_in_stack" -ne 1 ]; then
      stop "The validated current branch is missing from the local stack inventory; stop before rewriting history."
    fi
    emit str:status ok lines:branches "$stack_branch_names"
    ;;
  push-target)
    resolved=$("$SCRIPT_DIR/resolve-push-target.sh" --original-tip "$1" --base-branch "$2") \
      || stop "Push-target resolution failed; stop before rewriting history."
    # The packaged resolver emits Bash-quoted assignments.
    eval "$resolved"
    if [ -z "$PUSH_LEASE_OID" ] && [ -n "$3" ]; then
      stop "The current Pull Request branch has no remote-tracking upstream; set one explicitly before rewriting history."
    fi
    push_state=''
    if [ -n "$PUSH_LEASE_OID" ]; then
      push_state=$(mktemp "${TMPDIR:-/tmp}/trackbed-recreate-push.XXXXXX") \
        || stop "Could not create private push state; stop before rewriting history."
      if ! printf '%s\0' "$PUSH_SOURCE_BRANCH" "$PUSH_REMOTE_URL" "$PUSH_REMOTE_REF" "$PUSH_LEASE_OID" > "$push_state"; then
        rm -f -- "$push_state"
        stop "Could not write private push state; stop before rewriting history."
      fi
    fi
    if ! emit str:status ok str:source_branch "$PUSH_SOURCE_BRANCH" str:push_state "$push_state" \
      str:remote_name "$PUSH_REMOTE" str:remote_ref "$PUSH_REMOTE_REF" str:lease_oid "$PUSH_LEASE_OID"; then
      [ -z "$push_state" ] || rm -f -- "$push_state"
      exit 1
    fi
    ;;
  verify-rewrite)
    if [ "$1" = --require-unstacked ]; then
      shift
      read_stack "Stack membership could not be revalidated; stop before rewriting history."
      if [ "$STACK_MEMBERSHIP" != none ]; then
        stop "The branch joined a local or server-side stack after initial validation; stop before rewriting history."
      fi
    fi
    run "$PLUGIN_ROOT/scripts/verify-rewrite-state.sh" \
      --expected-branch "$1" --expected-tip "$2" --reset-point "$3"
    ;;
  restack)
    run gh stack rebase --upstack --no-trunk
    ;;
  push)
    [ "$#" -eq 1 ] || stop "Pass the frozen push state file."
    if [ ! -f "$1" ] || [ -L "$1" ] || [ ! -O "$1" ] || ! {
      IFS= read -r -d '' source_branch \
        && IFS= read -r -d '' remote_url \
        && IFS= read -r -d '' remote_ref \
        && IFS= read -r -d '' lease_oid
    } < "$1"; then
      stop "Could not read private push state; stop before pushing."
    fi
    if [ "$(git symbolic-ref --quiet --short HEAD)" != "$source_branch" ]; then
      stop "The current branch changed after push-target resolution; stop before pushing."
    fi
    if [ -z "$remote_url" ] || [ "$remote_ref" != "refs/heads/$source_branch" ]; then
      stop "The frozen push target is missing or invalid."
    fi
    oid_length=$(git_object_id_length) || stop "Could not validate the frozen push lease."
    if ! is_git_object_id "$lease_oid" "$oid_length"; then
      stop "The frozen push lease must be a full $oid_length-character lowercase commit OID."
    fi
    push_status=0
    output=$(git push --no-follow-tags --force-with-lease="$remote_ref:$lease_oid" -- "$remote_url" "HEAD:$remote_ref" 2>&1) \
      || push_status=$?
    # Git traces can quote or re-encode a URL before displaying it.
    case "$remote_url" in
      *://*@* | *://*\?*) output='' ;;
      *) output=${output//"$remote_url"/[push destination]} ;;
    esac
    if [ "$push_status" -ne 0 ]; then
      if [ -n "$output" ]; then printf '%s\n' "$output" >&2; fi
      stop "Git rejected the push to the captured destination."
    fi
    printf '%s\0' "$output" | emit str:status ok stdin:output ""
    ;;
  single-commit)
    original_tip=$1
    reset_point=$2
    message_file=$3
    if [ "$(git rev-parse HEAD)" != "$original_tip" ]; then
      stop "HEAD moved after revalidation; stop before rewording."
    fi
    count=$(git rev-list --count "$reset_point..HEAD") || stop "Could not count commits in the rewrite range."
    non_merge_count=$(git rev-list --no-merges --count "$reset_point..HEAD") \
      || stop "Could not count non-merge commits in the rewrite range."
    if [ "$count" -eq 1 ] && [ "$non_merge_count" -eq 1 ] \
      && [ "$(git rev-parse HEAD^)" = "$reset_point" ]; then
      output=$(git commit --amend --file="$message_file") || stop "Could not write the recreated commit. See the command diagnostics."
      printf '%s\0' "$output" | emit str:status ok str:mode reworded stdin:output ""
    else
      git reset --soft "$reset_point" >&2 || stop "Could not soft-reset to the rewrite point."
      output=$(git commit --file="$message_file") || stop "Could not write the recreated commit. See the command diagnostics."
      printf '%s\0' "$output" | emit str:status ok str:mode squashed str:count "$count" stdin:output ""
    fi
    ;;
  *)
    stop "Unknown commit recreation helper action: $action"
    ;;
esac
