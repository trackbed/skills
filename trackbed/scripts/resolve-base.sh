#!/usr/bin/env bash
#
# Resolve a PR base ref for workflow skills.
#
# Default output contract: shell-quoted KEY=VALUE lines suitable for:
#   eval "$("${CLAUDE_PLUGIN_ROOT}/scripts/resolve-base.sh" ...)"
# JSON output is available with --format json for structured consumers. The
# shell format is retained temporarily for existing skill snippets until W03B.
#
# Fetches the resolved remote base without changing local branches.

set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
# shellcheck source=lib/shell-helpers.sh
source "$SCRIPT_DIR/lib/shell-helpers.sh"
# shellcheck source=lib/branch-roles.sh
source "$SCRIPT_DIR/lib/branch-roles.sh"

BASE_FLAG=""
BASE_COMMIT_FLAG=""
FETCH_MODE="strict"
WORKBENCH_MODE=0
BASE_ONLY_MODE=0
OUTPUT_FORMAT="shell"
RESOLVE_BASE_FETCH_TIMEOUT_SECONDS="${RESOLVE_BASE_FETCH_TIMEOUT_SECONDS:-30}"
RESOLVE_BASE_GH_LOOKUP_TIMEOUT_SECONDS="${RESOLVE_BASE_GH_LOOKUP_TIMEOUT_SECONDS:-10}"

usage() {
  cat >&2 << 'USAGE'
Usage: resolve-base.sh [--base <branch-or-full-oid>] [--workbench] [--base-only] [--base-commit <full-oid>] [--strict|--tolerate-fetch-failure] [--format shell|json]

--workbench skips the current Pull Request target when starting independent work.
--base-only selects a base for independent work without comparing it with HEAD; MERGE_BASE is empty.
--base with a full lowercase commit OID in the repository's object format uses that local commit without fetching; BASE_BRANCH is empty.

--base-only exits 3 when the selected remote base cannot be fetched.

Default output is shell-quoted assignments:
  BASE_REF BASE_BRANCH MERGE_BASE

JSON output fields:
  base_ref base_branch base_remote merge_base
USAGE
}

emit_json() {
  emit_json_object \
    "python3 is required for --format json" \
    "str:base_ref" "$BASE_REF" \
    "str:base_branch" "$BASE_BRANCH" \
    "str:base_remote" "$BASE_REMOTE" \
    "str:merge_base" "$MERGE_BASE"
}

emit_output() {
  case "$OUTPUT_FORMAT" in
    shell)
      quote_assignment BASE_REF "$BASE_REF"
      quote_assignment BASE_BRANCH "$BASE_BRANCH"
      quote_assignment MERGE_BASE "$MERGE_BASE"
      ;;
    json)
      emit_json
      ;;
  esac
}

while [ $# -gt 0 ]; do
  case "$1" in
    --base)
      require_value "$1" "${2-}"
      BASE_FLAG="$2"
      shift 2
      ;;
    --workbench)
      WORKBENCH_MODE=1
      shift
      ;;
    --base-only)
      BASE_ONLY_MODE=1
      shift
      ;;
    --base-commit)
      require_value "$1" "${2-}"
      BASE_COMMIT_FLAG="$2"
      shift 2
      ;;
    --strict)
      FETCH_MODE="strict"
      shift
      ;;
    --tolerate-fetch-failure)
      FETCH_MODE="tolerate"
      shift
      ;;
    --format)
      require_value "$1" "${2-}"
      case "$2" in
        shell | json)
          OUTPUT_FORMAT="$2"
          ;;
        *)
          echo "--format must be 'shell' or 'json'" >&2
          exit 1
          ;;
      esac
      shift 2
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown argument: $1" >&2
      usage
      exit 1
      ;;
  esac
done

if ! git rev-parse --show-toplevel > /dev/null 2>&1; then
  echo "Not inside a git repository" >&2
  exit 1
fi
BASE_IS_COMMIT=0
if [ -n "$BASE_FLAG$BASE_COMMIT_FLAG" ]; then
  OID_LENGTH=$(git_object_id_length)
  if [ -n "$BASE_COMMIT_FLAG" ] && ! is_git_object_id "$BASE_COMMIT_FLAG" "$OID_LENGTH"; then
    echo "--base-commit must be a full $OID_LENGTH-character lowercase commit OID" >&2
    exit 1
  fi
  if is_git_object_id "$BASE_FLAG" "$OID_LENGTH"; then
    BASE_IS_COMMIT=1
    if [ -n "$BASE_COMMIT_FLAG" ]; then
      echo "--base-commit pins a branch base; it cannot be combined with a commit OID --base" >&2
      exit 1
    fi
  fi
fi
CURRENT_BRANCH=$(git symbolic-ref --quiet --short HEAD || true)

fetch_remote_branch() {
  local remote="$1"
  local branch="$2"
  local label="$3"
  local remote_ref="refs/remotes/${remote}/${branch}"
  local fetch_status=0
  local fetch_stderr

  fetch_stderr=$(mktemp "${TMPDIR:-/tmp}/resolve-base-fetch-stderr.XXXXXX")
  if run_review_command "$RESOLVE_BASE_FETCH_TIMEOUT_SECONDS" git fetch "$remote" "refs/heads/${branch}:${remote_ref}" 2> "$fetch_stderr"; then
    if ! grep -q '^fatal:' "$fetch_stderr"; then
      cat "$fetch_stderr" >&2
      rm -f "$fetch_stderr"
      return 0
    fi
    fetch_status=1
  else
    fetch_status=$?
  fi
  cat "$fetch_stderr" >&2
  rm -f "$fetch_stderr"

  if [ "$FETCH_MODE" = "tolerate" ] && git rev-parse --verify --quiet "${remote_ref}^{commit}" > /dev/null; then
    if [ "$fetch_status" -eq 124 ] || [ "$fetch_status" -eq 142 ]; then
      echo "Warning: timed out fetching ${remote}/${branch}; using existing ${remote_ref}" >&2
    else
      echo "Warning: failed to fetch ${remote}/${branch}; using existing ${remote_ref}" >&2
    fi
    return 0
  fi

  if [ "$fetch_status" -eq 124 ] || [ "$fetch_status" -eq 142 ]; then
    echo "Timed out fetching ${remote}/${branch}${label:+ for $label} after ${RESOLVE_BASE_FETCH_TIMEOUT_SECONDS}s" >&2
  else
    echo "Failed to fetch ${remote}/${branch}${label:+ for $label}" >&2
  fi
  if [ "$BASE_ONLY_MODE" -eq 1 ]; then
    exit 3
  fi
  exit 1
}

remote_exists() {
  git remote get-url "$1" > /dev/null 2>&1
}

BASE_BRANCH=""
BASE_REMOTE=""

if [ "$BASE_IS_COMMIT" -eq 1 ]; then
  # A delta review scopes to a local commit, such as the commit before a
  # remediation batch, that no remote branch names; never fetch it.
  if ! git rev-parse --verify --quiet "${BASE_FLAG}^{commit}" > /dev/null; then
    echo "Explicit base commit '$BASE_FLAG' does not resolve locally" >&2
    exit 1
  fi
  BASE_REF="$BASE_FLAG"
elif [ -n "$BASE_FLAG" ]; then
  case "$BASE_FLAG" in
    refs/remotes/*/*)
      BASE_REMOTE=${BASE_FLAG#refs/remotes/}
      BASE_REMOTE=${BASE_REMOTE%%/*}
      BASE_BRANCH=${BASE_FLAG#refs/remotes/"${BASE_REMOTE}"/}
      ;;
    refs/heads/*)
      BASE_REMOTE="origin"
      BASE_BRANCH=${BASE_FLAG#refs/heads/}
      ;;
    */*)
      CANDIDATE_REMOTE=${BASE_FLAG%%/*}
      if remote_exists "$CANDIDATE_REMOTE"; then
        BASE_REMOTE="$CANDIDATE_REMOTE"
        BASE_BRANCH=${BASE_FLAG#*/}
      else
        BASE_REMOTE="origin"
        BASE_BRANCH=$BASE_FLAG
      fi
      ;;
    *)
      BASE_REMOTE="origin"
      BASE_BRANCH=$BASE_FLAG
      ;;
  esac

  if [ -z "$BASE_BRANCH" ]; then
    echo "Explicit base ref '$BASE_FLAG' did not include a branch name" >&2
    exit 1
  fi
  if ! remote_exists "$BASE_REMOTE"; then
    echo "Explicit base ref '$BASE_FLAG' names unknown remote '$BASE_REMOTE'" >&2
    exit 1
  fi
  if ! git check-ref-format --branch "$BASE_BRANCH" > /dev/null 2>&1; then
    echo "Explicit base branch '$BASE_BRANCH' is not a valid branch name" >&2
    exit 1
  fi

  BASE_REF="refs/remotes/${BASE_REMOTE}/${BASE_BRANCH}"
  if [ -z "$BASE_COMMIT_FLAG" ]; then
    fetch_remote_branch "$BASE_REMOTE" "$BASE_BRANCH" "explicit base ref '$BASE_FLAG'"
  fi
else
  BASE_REMOTE="origin"
  if [ "$WORKBENCH_MODE" -ne 1 ] && [ -n "$CURRENT_BRANCH" ] && command -v gh > /dev/null 2>&1; then
    PR_LOOKUP_STDERR=$(mktemp "${TMPDIR:-/tmp}/resolve-base-pr-stderr.XXXXXX")
    if BASE_BRANCH=$(run_review_command "$RESOLVE_BASE_GH_LOOKUP_TIMEOUT_SECONDS" gh pr view --json baseRefName --jq '.baseRefName' 2> "$PR_LOOKUP_STDERR"); then
      if [ -z "$BASE_BRANCH" ]; then
        rm -f "$PR_LOOKUP_STDERR"
        echo "GitHub returned an empty Pull Request base; cannot safely select a fallback" >&2
        exit 1
      fi
    else
      PR_LOOKUP_STATUS=$?
      if [ "$PR_LOOKUP_STATUS" -ne 1 ] \
        || [ "$(cat "$PR_LOOKUP_STDERR")" != "no pull requests found for branch \"$CURRENT_BRANCH\"" ]; then
        cat "$PR_LOOKUP_STDERR" >&2
        rm -f "$PR_LOOKUP_STDERR"
        echo "Could not determine whether the current branch has a Pull Request; re-run with --base <branch> after verifying its target" >&2
        exit 1
      fi
    fi
    rm -f "$PR_LOOKUP_STDERR"
  fi
  if [ -z "$BASE_BRANCH" ]; then
    load_branch_roles
    BASE_BRANCH=$WORKBENCH_BASE
  else
    BASE_BRANCH=${BASE_BRANCH#refs/heads/}
    BASE_BRANCH=${BASE_BRANCH#refs/remotes/origin/}
    BASE_BRANCH=${BASE_BRANCH#origin/}
    if ! valid_branch_role_name "$BASE_BRANCH"; then
      echo "Base branch '$BASE_BRANCH' is not a valid branch name" >&2
      exit 1
    fi
  fi
  if [ -z "$BASE_BRANCH" ]; then
    echo "Could not determine base branch; expected PR metadata, trackbed.baseBranch, CONDUCTOR_DEFAULT_BRANCH, origin/HEAD, origin/main, or origin/master" >&2
    exit 1
  fi
  BASE_REF="refs/remotes/origin/${BASE_BRANCH}"
  if [ -z "$BASE_COMMIT_FLAG" ]; then
    fetch_remote_branch origin "$BASE_BRANCH" ""
  fi
fi

if [ -n "$BASE_COMMIT_FLAG" ]; then
  if ! git rev-parse --verify --quiet "${BASE_COMMIT_FLAG}^{commit}" > /dev/null; then
    echo "Pinned base commit '$BASE_COMMIT_FLAG' does not resolve locally" >&2
    exit 1
  fi
  BASE_REF="$BASE_COMMIT_FLAG"
fi

if ! git rev-parse --verify --quiet "${BASE_REF}^{commit}" > /dev/null; then
  echo "Base ref '$BASE_REF' does not resolve to a commit" >&2
  exit 1
fi
MERGE_BASE=""
if [ "$BASE_ONLY_MODE" -ne 1 ]; then
  if ! MERGE_BASE=$(git merge-base "$BASE_REF" HEAD); then
    echo "No merge base between '$BASE_REF' and HEAD; histories are unrelated" >&2
    exit 1
  fi
fi

emit_output
