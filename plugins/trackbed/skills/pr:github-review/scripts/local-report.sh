#!/usr/bin/env bash
# Bind the most recent report to this checkout and GitHub reviewer.
set -euo pipefail

mode=$1
cd "$2"
report=$3
reviewer=$4
root=$(pwd -P)
name=GITHUB_PR_REVIEW_OVERVIEW.md
case "$report" in
  "$root/$name") ;;
  "$root/.context/$name") [[ ! -L .context ]] || exit 1 ;;
  *) exit 1 ;;
esac
[[ -n "$reviewer" && ! -L "$report" ]] || exit 1
tracked=$(git ls-files -- "$report")
[[ -z "$tracked" ]] || exit 1
if [[ "$mode" == writable ]]; then
  [[ ! -e "$report" || -f "$report" ]]
  exit
fi

[[ -f "$report" ]] || exit 1
git_dir=$(git rev-parse --absolute-git-dir)
stamp="$git_dir/trackbed-github-review"
digest=$(git hash-object --no-filters -- "$report")
case "$mode" in
  record)
    tmp=$(mktemp "$stamp.XXXXXX")
    printf '%s %s\n' "$reviewer" "$digest" > "$tmp"
    mv -f "$tmp" "$stamp"
    ;;
  check)
    [[ -f "$stamp" && "$(< "$stamp")" == "$reviewer $digest" ]]
    ;;
  *) exit 1 ;;
esac
