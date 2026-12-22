#!/usr/bin/env bash
#
# Last check before a workflow resets a branch to rewrite its commits.
#
# Exits nonzero unless the branch and its tip are the expected ones, the working
# tree is clean, no edit is hidden by an assume-unchanged flag, and the reset
# would not overwrite an ignored file. Read-only: it compares through a temporary
# index that it removes on exit.
# Tests: trackbed/tests/recreate-commits-{base,sha256}.bats

set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
# shellcheck source=lib/shell-helpers.sh
source "$SCRIPT_DIR/lib/shell-helpers.sh"

EXPECTED_BRANCH=""
EXPECTED_TIP=""
RESET_POINT=""

usage() {
  echo "Usage: verify-rewrite-state.sh --expected-branch <branch> --expected-tip <full-oid> --reset-point <full-oid>" >&2
}

while [ $# -gt 0 ]; do
  case "$1" in
    --expected-branch)
      require_value "$1" "${2-}"
      EXPECTED_BRANCH="$2"
      shift 2
      ;;
    --expected-tip)
      require_value "$1" "${2-}"
      EXPECTED_TIP="$2"
      shift 2
      ;;
    --reset-point)
      require_value "$1" "${2-}"
      RESET_POINT="$2"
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

if [ -z "$EXPECTED_BRANCH" ] || [ -z "$EXPECTED_TIP" ] || [ -z "$RESET_POINT" ]; then
  usage
  exit 1
fi
if ! git check-ref-format --branch "$EXPECTED_BRANCH" > /dev/null 2>&1; then
  echo "--expected-branch must be a valid branch name" >&2
  exit 1
fi
OID_LENGTH=$(git_object_id_length)
if ! is_git_object_id "$EXPECTED_TIP" "$OID_LENGTH" \
  || ! git rev-parse --verify --quiet "${EXPECTED_TIP}^{commit}" > /dev/null; then
  echo "--expected-tip must be a full $OID_LENGTH-character lowercase commit OID that resolves locally" >&2
  exit 1
fi
if ! is_git_object_id "$RESET_POINT" "$OID_LENGTH" \
  || ! git rev-parse --verify --quiet "${RESET_POINT}^{commit}" > /dev/null; then
  echo "--reset-point must be a full $OID_LENGTH-character lowercase commit OID that resolves locally" >&2
  exit 1
fi

CURRENT_BRANCH=$(git symbolic-ref --quiet --short HEAD) || {
  echo "HEAD became detached after rewrite validation; stop before resetting." >&2
  exit 1
}
if [ "$CURRENT_BRANCH" != "$EXPECTED_BRANCH" ]; then
  echo "The current branch changed from '$EXPECTED_BRANCH' to '$CURRENT_BRANCH'; stop before resetting." >&2
  exit 1
fi

CURRENT_TIP=$(git rev-parse --verify HEAD)
if [ "$CURRENT_TIP" != "$EXPECTED_TIP" ]; then
  echo "The current tip no longer matches the captured original tip; stop before resetting and preserve the new commits." >&2
  exit 1
fi

WORKTREE_STATUS=""
if ! WORKTREE_STATUS=$(git status --porcelain --untracked-files=all); then
  echo "Could not inspect the working tree; stop before resetting." >&2
  exit 1
fi
if [ -n "$WORKTREE_STATUS" ]; then
  echo "Working tree has uncommitted or untracked changes; commit them or use 'git stash --include-untracked' first" >&2
  exit 1
fi

HIDDEN_EDITS_STATUS=0
python3 "$SCRIPT_DIR/lib/hidden_edits.py" --every-path || HIDDEN_EDITS_STATUS=$?
case "$HIDDEN_EDITS_STATUS" in
  0) ;;
  3)
    echo "Assume-unchanged or skip-worktree content differs from the index; preserve or restore it before resetting." >&2
    exit 1
    ;;
  *)
    echo "Could not compare hidden tracked paths with the index; stop before resetting." >&2
    exit 1
    ;;
esac

IGNORED_PATHS_FILE=""
cleanup() {
  [ -z "$IGNORED_PATHS_FILE" ] || rm -f "$IGNORED_PATHS_FILE"
}
trap cleanup EXIT

IGNORED_PATHS_FILE=$(mktemp "${TMPDIR:-/tmp}/rewrite-ignored-paths.XXXXXX") || {
  echo "Could not create temporary ignored-path inventory; stop before resetting." >&2
  exit 1
}

if ! git ls-files --others --ignored --exclude-standard --directory -z > "$IGNORED_PATHS_FILE"; then
  echo "Could not inspect ignored paths; stop before resetting." >&2
  exit 1
fi

while IFS= read -r -d '' ignored_path; do
  ignored_path=${ignored_path%/}
  [ -n "$ignored_path" ] || continue

  RESET_ENTRY_TYPE=""
  if ! RESET_ENTRY_TYPE=$(git ls-tree --format='%(objecttype)' "$RESET_POINT" -- "$ignored_path"); then
    echo "Could not inspect reset point path '$ignored_path'; stop before resetting." >&2
    exit 1
  fi
  if [ -n "$RESET_ENTRY_TYPE" ]; then
    echo "Ignored path '$ignored_path' overlaps content restored by the reset; move it or stash it with 'git stash --all' first" >&2
    exit 1
  fi

  parent_path="$ignored_path"
  while [[ "$parent_path" == */* ]]; do
    parent_path=${parent_path%/*}
    reset_type=""
    if ! reset_type=$(git ls-tree --format='%(objecttype)' "$RESET_POINT" -- "$parent_path"); then
      echo "Could not inspect reset point path '$parent_path'; stop before resetting." >&2
      exit 1
    fi
    if [ -n "$reset_type" ] && [ "$reset_type" != "tree" ]; then
      echo "Ignored path '$ignored_path' is beneath '$parent_path', which the reset restores as a file; move it or stash it with 'git stash --all' first" >&2
      exit 1
    fi
  done
done < "$IGNORED_PATHS_FILE"
