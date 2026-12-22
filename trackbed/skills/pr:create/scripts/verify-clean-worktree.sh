#!/usr/bin/env bash
#
# Check that the working tree holds no uncommitted work, including edits hidden
# by an assume-unchanged or skip-worktree flag, which `git status` leaves out.
#
# Read-only. --allow-visible checks only for the hidden edits. Exits 1 when the
# tree is not clean and 2 on a usage error.
# Tests: trackbed/tests/pr-create-guidance.bats

set -euo pipefail

SCRIPT_LIB=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../../../scripts/lib" && pwd -P)

CHECK_VISIBLE_STATUS=true
case "$#" in
  0) ;;
  1)
    if [ "$1" != "--allow-visible" ]; then
      echo "Usage: verify-clean-worktree.sh [--allow-visible]" >&2
      exit 2
    fi
    CHECK_VISIBLE_STATUS=false
    ;;
  *)
    echo "Usage: verify-clean-worktree.sh [--allow-visible]" >&2
    exit 2
    ;;
esac

WORKTREE_STATUS=""
if ! WORKTREE_STATUS=$(git status --porcelain --untracked-files=all); then
  echo "Could not inspect the working tree; stop before creating the Pull Request." >&2
  exit 1
fi
if [ "$CHECK_VISIBLE_STATUS" = true ] && [ -n "$WORKTREE_STATUS" ]; then
  echo "Working tree has uncommitted or untracked changes; preserve or commit them before creating the Pull Request." >&2
  exit 1
fi

HIDDEN_EDITS_STATUS=0
python3 "$SCRIPT_LIB/hidden_edits.py" || HIDDEN_EDITS_STATUS=$?
case "$HIDDEN_EDITS_STATUS" in
  0) ;;
  3)
    echo "Hidden tracked content differs from the index; preserve or restore it before creating the Pull Request." >&2
    exit 1
    ;;
  *)
    echo "Could not compare hidden tracked paths with the index; stop before creating the Pull Request." >&2
    exit 1
    ;;
esac
