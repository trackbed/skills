#!/usr/bin/env bash
# Resolve the directory for default report outputs or locate an existing report.
#
# For writes, print the Git-ignored .context/ directory of the Conductor workspace that owns this checkout,
# creating it when absent, so reports stay out of `git status`. Otherwise print the project root:
# the Git top-level, or the current directory outside a repository.
# With --find, print the newest eligible report path (root wins ties), or nothing if neither exists.
# Decision: trackbed/docs/decisions/2026-11-22-review-reports-in-conductor-context.md
set -euo pipefail

usage() {
  echo "Usage: report-dir.sh [--files NAME [NAME ...] | --find NAME]" >&2
  exit 2
}

mode='write'
case "${1:-}" in
  '')
    [ "$#" -eq 0 ] || usage
    set -- REVIEW_OVERVIEW.md REVIEW_OVERVIEW.html
    ;;
  --files)
    shift
    [ "$#" -ge 1 ] || usage
    ;;
  --find)
    shift
    [ "$#" -eq 1 ] || usage
    mode='find'
    ;;
  *) usage ;;
esac
for name in "$@"; do
  case "$name" in
    '' | [!a-zA-Z0-9]* | *[!a-zA-Z0-9._-]*) usage ;;
  esac
done

root="$(git rev-parse --show-toplevel 2> /dev/null)" || root="$PWD"
root="$(cd "$root" && pwd -P)"
context="$root/.context"
workspace="${CONDUCTOR_WORKSPACE_PATH:-}"

if [ "$mode" = find ]; then
  root_report="$root/$1"
  context_report="$context/$1"
  if [ ! -L "$context" ] && [ -f "$context_report" ] && [ ! -L "$context_report" ] \
    && { [ ! -f "$root_report" ] || [ -L "$root_report" ] || [ "$context_report" -nt "$root_report" ]; }; then
    printf '%s\n' "$context_report"
  elif [ -f "$root_report" ] && [ ! -L "$root_report" ]; then
    printf '%s\n' "$root_report"
  fi
  exit 0
fi

# A nested checkout, such as an agent worktree, inherits the variable but is not the workspace.
report_dir="$root"
if [ -n "$workspace" ] \
  && [ "$(cd "$workspace" 2> /dev/null && pwd -P)" = "$root" ] \
  && [ ! -L "$context" ] \
  && { [ -d "$context" ] || [ ! -e "$context" ]; } \
  && git -C "$root" check-ignore --no-index -q -- .context/ 2> /dev/null; then
  report_dir="$context"
fi

for name in "$@"; do
  report="$report_dir/$name"
  if [ -L "$report" ] || { [ -e "$report" ] && [ ! -f "$report" ]; } \
    || { [ "$report_dir" = "$context" ] && ! git -C "$root" check-ignore -q -- ".context/$name"; }; then
    printf 'Unsafe report path: %s\n' "$report" >&2
    exit 1
  fi
done

if [ "$report_dir" = "$context" ]; then
  mkdir -p "$context"
fi
printf '%s\n' "$report_dir"
