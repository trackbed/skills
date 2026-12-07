#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
PLUGIN_ROOT=$(cd -- "$SCRIPT_DIR/../../.." && pwd -P)
# shellcheck source=../../../scripts/lib/shell-helpers.sh
source "$PLUGIN_ROOT/scripts/lib/shell-helpers.sh"

emit() {
  emit_json_object "python3 is required for fixup helper output." "$@"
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

# Check the JSON dependency before any subcommand can change the repository.
command -v python3 > /dev/null || {
  echo "python3 is required for fixup helper output." >&2
  exit 1
}

action=${1-}
if [ "$#" -gt 0 ]; then shift; fi
case "$action" in
  base)
    base_args=(--strict --format json)
    if [ -n "${1-}" ]; then base_args+=(--base "$1"); fi
    result=$("$PLUGIN_ROOT/scripts/resolve-base.sh" "${base_args[@]}") \
      || stop "Base resolution failed; see the message above and stop. Use --base=<branch> if the target branch is ambiguous."
    emit str:status ok json:base "$result"
    ;;
  branch)
    current_branch=$(git symbolic-ref --quiet HEAD) \
      || stop "HEAD is detached; switch to the feature branch before running fixup."
    current_branch=${current_branch#refs/heads/}
    if [ "$current_branch" = "$1" ]; then
      stop "Current branch is the base branch '$1'; fixup rewrites feature-branch history only."
    fi
    roles=$("$PLUGIN_ROOT/scripts/resolve-branch-roles.sh" --local-only) || stop "Could not resolve protected branches."
    protected=$(python3 -I -c 'import json, sys; print(sys.argv[1] in json.load(sys.stdin)["protected_branches"])' \
      "$current_branch" <<< "$roles") || stop "Could not read protected branches."
    if [ "$protected" = True ]; then
      stop "Current branch '$current_branch' is protected; fixup rewrites feature-branch history only."
    fi
    upstream=$(git rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2> /dev/null || true)
    if [ -n "$upstream" ] && git rev-parse --verify --quiet "$upstream" > /dev/null \
      && ! git merge-base --is-ancestor "$upstream" HEAD; then
      emit str:status confirmation_required str:branch "$current_branch" \
        str:message "Upstream '$upstream' is ahead of or diverged from local HEAD; autosquash would rewrite shared history."
    else
      emit str:status ok str:branch "$current_branch"
    fi
    ;;
  staged)
    run git diff --cached --name-only
    ;;
  changes)
    tracked=$(git diff --name-status -M) || stop "Could not inspect tracked changes."
    untracked=$(git ls-files --others --exclude-standard) || stop "Could not inspect untracked files."
    printf '%s\0' "$tracked" "$untracked" | emit str:status ok stdin:tracked "" stdin:untracked ""
    ;;
  log)
    run git log --oneline "$1"..HEAD
    ;;
  merges)
    run git log --merges --oneline "$1"..HEAD
    ;;
  fixups)
    run git log "$1"..HEAD --oneline --grep '^fixup!'
    ;;
  stack)
    resolved=$("$PLUGIN_ROOT/scripts/resolve-stack-membership.sh") \
      || stop "Stack membership could not be determined; stop before creating fixup commits."
    # The packaged resolver emits Bash-quoted assignments.
    eval "$resolved"
    emit str:status ok str:membership "$STACK_MEMBERSHIP" \
      str:cli_supported "$STACK_CLI_SUPPORTED" str:cli_available "$STACK_CLI_AVAILABLE" str:number "$STACK_NUMBER"
    ;;
  target)
    run git log "$1"..HEAD --oneline -- "$2"
    ;;
  commit)
    [ "$#" -ge 2 ] || stop "Pass a target commit and at least one path."
    target=$1
    shift
    git add -- "$@" >&2 || stop "Could not stage the paths for the fixup commit."
    run git commit --fixup="$target"
    ;;
  autosquash)
    if ! output=$(GIT_SEQUENCE_EDITOR=true git rebase -i --autosquash "$1"); then
      printf '%s\n' "$output" >&2
      rebase_dir=$(git rev-parse --git-path rebase-merge)
      if [ -d "$rebase_dir" ] && [ -n "$(git ls-files --unmerged)" ]; then
        stop "Rebase failed due to conflicts between fixup changes and target commit."
      fi
      stop "Autosquash failed. See the Git diagnostic."
    fi
    printf '%s\0' "$output" | emit str:status ok stdin:output ""
    ;;
  report-dir)
    run "$PLUGIN_ROOT/scripts/report-dir.sh"
    ;;
  restack)
    run gh stack rebase --upstack --no-trunk
    ;;
  *)
    stop "Unknown fixup helper action: $action"
    ;;
esac
