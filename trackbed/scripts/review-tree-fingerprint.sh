#!/usr/bin/env bash
#
# Emit a manifest of every working-tree path a review agent could read as
# evidence and could also mutate: tracked files that differ from HEAD (staged
# or unstaged) and untracked, non-ignored files.
#
# Output starts with one "@head<TAB><commit>" metadata record, followed by one
# sorted "<state><TAB><path>" line per path. <state> is a git blob OID for a
# regular file, "absent" for a listed-but-missing path, "symlink:<target>",
# "nonfile", or "unreadable".
#
# Capture the manifest before launching review agents and again after
# collecting their findings. Changed HEAD metadata invalidates the complete
# review batch; changed path records require re-verifying findings for those
# paths against the current working tree.
#
# Ignored files are deliberately excluded: build output and caches are not
# review evidence, and hashing them would make every incidental write look
# like a mutated review scope.

set -euo pipefail

SCRIPT_DIR=$(CDPATH='' cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
# shellcheck source=lib/shell-helpers.sh
source "$SCRIPT_DIR/lib/shell-helpers.sh"

usage() {
  cat >&2 << 'USAGE'
Usage: review-tree-fingerprint.sh [capture | compare BASELINE]

capture (also the default): print the working-tree manifest to stdout.
compare: read BASELINE and capture the current tree.
  0  Unchanged
  1  Path records changed (diff on stdout)
  2  Comparison failed (diagnostic on stderr)
  3  HEAD differs from baseline (diagnostic on stderr)
USAGE
}

collect_paths() {
  local captured_head=$1

  # This function runs in a tested pipeline, where Bash suppresses errexit.
  # Propagate each producer failure explicitly so the manifest fails closed.
  git diff --name-only -z "$captured_head" -- || return 1
  git ls-files --others --exclude-standard -z || return 1
}

describe_paths() {
  local path state
  while IFS= read -r -d '' path; do
    if [ -L "$path" ]; then
      state="symlink:$(readlink -- "$path" 2> /dev/null || printf '?')"
    elif [ -f "$path" ]; then
      state=$(git hash-object -- "$path" 2> /dev/null) || state="unreadable"
    elif [ -e "$path" ]; then
      state="nonfile"
    else
      state="absent"
    fi
    printf '%s\t%s\n' "$state" "$path"
  done
}

capture_manifest() {
  local captured_head current_head repo_root path_manifest
  if ! git rev-parse --is-inside-work-tree > /dev/null 2>&1; then
    echo "review-tree-fingerprint.sh: not inside a git working tree" >&2
    return 1
  fi

  if ! captured_head=$(git rev-parse --verify --quiet 'HEAD^{commit}'); then
    echo "review-tree-fingerprint.sh: HEAD has no commit to compare against" >&2
    return 1
  fi

  # Resolve and hash paths from the repository root even when called from a subdirectory.
  repo_root=$(git rev-parse --show-toplevel) || return 1
  cd "$repo_root" || return 1
  if ! path_manifest=$(collect_paths "$captured_head" | describe_paths | LC_ALL=C sort -u); then
    echo "review-tree-fingerprint.sh: could not capture working-tree paths" >&2
    return 1
  fi

  current_head=$(git rev-parse --verify 'HEAD^{commit}') || return 1
  if [ "$current_head" != "$captured_head" ]; then
    echo "review-tree-fingerprint.sh: HEAD changed during manifest capture" >&2
    return 1
  fi

  printf '@head\t%s\n' "$captured_head" || return 1
  if [ -n "$path_manifest" ]; then
    printf '%s\n' "$path_manifest"
  fi
}

valid_head_record() {
  local manifest=$1 prefix=$'@head\t' head_record
  head_record=${manifest%%$'\n'*}
  [[ "$head_record" == "$prefix"* && "$manifest" != *$'\n@head\t'* ]] \
    && is_git_object_id "${head_record:${#prefix}}"
}

compare_manifest() {
  local before after diff_status=0
  before=$(cat -- "$1") || return 2
  after=$(capture_manifest) || return 2

  if ! valid_head_record "$before" || ! valid_head_record "$after"; then
    echo "review-tree-fingerprint.sh: missing, duplicate, or malformed HEAD metadata" >&2
    return 2
  fi

  if [ "${before%%$'\n'*}" != "${after%%$'\n'*}" ]; then
    echo "review-tree-fingerprint.sh: HEAD changed since manifest capture" >&2
    return 3
  fi

  # The matching HEAD is the unique first record in both streams.
  diff <(printf '%s\n' "$before") <(printf '%s\n' "$after") || diff_status=$?
  if [ "$diff_status" -gt 1 ]; then
    printf 'review-tree-fingerprint.sh: diff failed (exit %s)\n' "$diff_status" >&2
    return 2
  fi
  return "$diff_status"
}

case "$#:${1-}" in
  0: | 1:capture)
    capture_manifest
    ;;
  2:compare)
    compare_manifest "$2"
    ;;
  1:-h | 1:--help)
    usage
    ;;
  *)
    printf 'review-tree-fingerprint.sh: unknown argument(s): %s\n' "$*" >&2
    usage
    exit 2
    ;;
esac
