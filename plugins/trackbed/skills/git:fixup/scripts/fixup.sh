#!/usr/bin/env bash
#
# Run one step of a fixup-commit workflow and print the result as JSON.
#
# Three actions change the repository: commit stages the given paths and creates
# a fixup commit, autosquash folds fixup commits into their targets and so
# rewrites history, and restack rebases the stack above the branch. The other
# actions only read.
# Tests: trackbed/tests/pr-create-guidance.bats and resolve-stack-membership.bats

set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
PLUGIN_ROOT=$(cd -- "$SCRIPT_DIR/../../.." && pwd -P)
# shellcheck source=../../../scripts/lib/shell-helpers.sh
source "$PLUGIN_ROOT/scripts/lib/shell-helpers.sh"

setup_json_action "fixup" "${1-}"
if [ "$#" -gt 0 ]; then shift; fi
case "$JSON_ACTION" in
  base)
    base_args=(--strict --format json)
    if [ -n "${1-}" ]; then base_args+=(--base "$1"); fi
    result=$("$PLUGIN_ROOT/scripts/resolve-base.sh" "${base_args[@]}") \
      || json_action_stop "Base resolution failed; see the message above and stop. Use --base=<branch> if the target branch is ambiguous."
    json_action_emit str:status ok json:base "$result"
    ;;
  branch)
    current_branch=$(git symbolic-ref --quiet HEAD) \
      || json_action_stop "HEAD is detached; switch to the feature branch before running fixup."
    current_branch=${current_branch#refs/heads/}
    if [ "$current_branch" = "$1" ]; then
      json_action_stop "Current branch is the base branch '$1'; fixup rewrites feature-branch history only."
    fi
    roles=$("$PLUGIN_ROOT/scripts/resolve-branch-roles.sh" --local-only) || json_action_stop "Could not resolve protected branches."
    protected=$(python3 -I -c 'import json, sys; print(sys.argv[1] in json.load(sys.stdin)["protected_branches"])' \
      "$current_branch" <<< "$roles") || json_action_stop "Could not read protected branches."
    if [ "$protected" = True ]; then
      json_action_stop "Current branch '$current_branch' is protected; fixup rewrites feature-branch history only."
    fi
    upstream=$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2> /dev/null || true)
    if [ -n "$upstream" ] && git rev-parse --verify --quiet "$upstream" > /dev/null \
      && ! git merge-base --is-ancestor "$upstream" HEAD; then
      json_action_emit str:status confirmation_required str:branch "$current_branch" \
        str:message "Upstream '$upstream' is ahead of or diverged from local HEAD; autosquash would rewrite shared history."
    else
      json_action_emit str:status ok str:branch "$current_branch"
    fi
    ;;
  staged)
    json_action_run git diff --cached --name-only
    ;;
  changes)
    tracked=$(git diff --name-status -M) || json_action_stop "Could not inspect tracked changes."
    untracked=$(git ls-files --others --exclude-standard) || json_action_stop "Could not inspect untracked files."
    printf '%s\0' "$tracked" "$untracked" | json_action_emit str:status ok stdin:tracked "" stdin:untracked ""
    ;;
  log)
    json_action_run git log --oneline "$1"..HEAD
    ;;
  merges)
    json_action_run git log --merges --oneline "$1"..HEAD
    ;;
  fixups)
    json_action_run git log "$1"..HEAD --oneline --grep '^fixup!'
    ;;
  stack)
    json_action_emit_stack "$PLUGIN_ROOT" "Stack membership could not be determined; stop before creating fixup commits."
    ;;
  target)
    json_action_run git log "$1"..HEAD --oneline -- "$2"
    ;;
  commit)
    [ "$#" -ge 2 ] || json_action_stop "Pass a target commit and at least one path."
    target=$1
    shift
    git add -- "$@" >&2 || json_action_stop "Could not stage the paths for the fixup commit."
    json_action_run git commit --fixup="$target"
    ;;
  autosquash)
    if ! output=$(GIT_SEQUENCE_EDITOR=true git rebase -i --autosquash "$1"); then
      printf '%s\n' "$output" >&2
      rebase_dir=$(git rev-parse --git-path rebase-merge)
      if [ -d "$rebase_dir" ] && [ -n "$(git ls-files --unmerged)" ]; then
        json_action_stop "Rebase failed due to conflicts between fixup changes and target commit."
      fi
      json_action_stop "Autosquash failed. See the Git diagnostic."
    fi
    printf '%s\0' "$output" | json_action_emit str:status ok stdin:output ""
    ;;
  report-dir)
    json_action_run "$PLUGIN_ROOT/scripts/report-dir.sh"
    ;;
  restack)
    json_action_run gh stack rebase --upstack --no-trunk
    ;;
  *)
    json_action_stop "Unknown fixup helper action: $JSON_ACTION"
    ;;
esac
