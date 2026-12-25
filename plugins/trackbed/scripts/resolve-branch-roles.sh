#!/usr/bin/env bash
#
# Report repository branch roles as JSON without fetching.

set -euo pipefail

SCRIPT_DIR=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
# shellcheck source=lib/shell-helpers.sh
source "$SCRIPT_DIR/lib/shell-helpers.sh"
# shellcheck source=lib/branch-roles.sh
source "$SCRIPT_DIR/lib/branch-roles.sh"

usage() {
  echo "Usage: resolve-branch-roles.sh [--protect-develop] [--local-only]" >&2
}

protect_develop=0
local_only=0
case "$#:${1-}" in
  1:-h | 1:--help)
    usage
    exit 0
    ;;
esac
for flag in "$@"; do
  case "$flag" in
    --protect-develop) protect_develop=1 ;;
    --local-only) local_only=1 ;;
    *)
      usage
      exit 1
      ;;
  esac
done

if [ "$local_only" -eq 1 ]; then
  export GIT_NO_LAZY_FETCH=1 GIT_ALLOW_PROTOCOL=
fi

if ! git rev-parse --show-toplevel > /dev/null 2>&1; then
  echo "Not inside a git repository" >&2
  exit 1
fi

load_branch_roles "$protect_develop" origin "$local_only"
protected_lines=$(printf '%s\n' "${PROTECTED_BRANCHES[@]}")
emit_json_object \
  "python3 is required to report branch roles" \
  "str:base_branch" "$WORKBENCH_BASE" \
  "str:configured_base" "$CONFIGURED_BASE" \
  "str:configured_base_key" "$CONFIGURED_BASE_KEY" \
  "str:conductor_default" "$CONDUCTOR_DEFAULT" \
  "str:remote_default" "$REMOTE_DEFAULT" \
  "lines:protected_branches" "$protected_lines"
