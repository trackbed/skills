#!/usr/bin/env bash
# Print the absolute directory a workflow report belongs in.
#
# Inside the Conductor workspace that owns this checkout, print its Git-ignored .context/ directory,
# creating it when absent, so reports stay out of `git status`. Otherwise print the project root:
# the Git top-level, or the current directory outside a repository.
# Decision: trackbed/docs/decisions/2026-11-22-review-reports-in-conductor-context.md
set -euo pipefail

if [ "$#" -ne 0 ]; then
  echo "Usage: report-dir.sh" >&2
  exit 2
fi

root="$(git rev-parse --show-toplevel 2> /dev/null)" || root="$PWD"
root="$(cd "$root" && pwd -P)"
context="$root/.context"
workspace="${CONDUCTOR_WORKSPACE_PATH:-}"

# A nested checkout, such as an agent worktree, inherits the variable but is not the workspace.
if [ -n "$workspace" ] \
  && [ "$(cd "$workspace" 2> /dev/null && pwd -P)" = "$root" ] \
  && [ ! -L "$context" ] \
  && { [ -d "$context" ] || [ ! -e "$context" ]; } \
  && git -C "$root" check-ignore --no-index -q -- .context/ 2> /dev/null; then
  for name in REVIEW_OVERVIEW.md REVIEW_OVERVIEW.html; do
    report="$context/$name"
    if [ -L "$report" ] || { [ -e "$report" ] && [ ! -f "$report" ]; } \
      || ! git -C "$root" check-ignore -q -- ".context/$name"; then
      printf 'Unsafe review report path: %s\n' "$report" >&2
      exit 1
    fi
  done
  mkdir -p "$context"
  printf '%s\n' "$context"
else
  printf '%s\n' "$root"
fi
