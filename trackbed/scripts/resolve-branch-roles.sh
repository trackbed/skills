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
  echo "Usage: resolve-branch-roles.sh [--protect-develop]" >&2
}

protect_develop=0
case "$#:${1-}" in
  0:) ;;
  1:--protect-develop) protect_develop=1 ;;
  1:-h | 1:--help)
    usage
    exit 0
    ;;
  *)
    usage
    exit 1
    ;;
esac

if ! git rev-parse --show-toplevel > /dev/null 2>&1; then
  echo "Not inside a git repository" >&2
  exit 1
fi

load_branch_roles "$protect_develop"
protected_lines=$(printf '%s\n' "${PROTECTED_BRANCHES[@]}")
emit_json_object \
  "python3 is required to report branch roles" \
  "str:base_branch" "$WORKBENCH_BASE" \
  "str:configured_base" "$CONFIGURED_BASE" \
  "str:configured_base_key" "$CONFIGURED_BASE_KEY" \
  "str:conductor_default" "$CONDUCTOR_DEFAULT" \
  "str:remote_default" "$REMOTE_DEFAULT" \
  "lines:protected_branches" "$protected_lines"
