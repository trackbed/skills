#!/usr/bin/env bash
# shellcheck source-path=SCRIPTDIR
#
# Source this file by absolute path before calling resolve_base.

# resolve_base [base-override [pinned-commit [--workbench|--tolerate-fetch-failure]]]
#
# Empty overrides leave base selection to resolve-base.sh. Requires python3.
# A branch lookup fetches the selected remote-tracking ref.
# On success, set BASE_REF, BASE_BRANCH, and MERGE_BASE in the calling shell.
resolve_base() {
  if [ "$#" -gt 3 ] || { [ "$#" -eq 3 ] && [ "$3" != --workbench ] && [ "$3" != --tolerate-fetch-failure ]; }; then
    echo "Usage: resolve_base [base-override [pinned-commit [--workbench|--tolerate-fetch-failure]]]" >&2
    return 2
  fi
  local base_override="${1-}" pinned_commit="${2-}"
  local -a args=(--format json)
  if [ -n "$base_override" ]; then
    args+=(--base "$base_override")
  fi
  if [ -n "$pinned_commit" ]; then
    args+=(--base-commit "$pinned_commit")
  fi
  if [ "$#" -eq 3 ]; then
    args+=("$3")
  fi

  local script_dir="${BASH_SOURCE[0]%/*}" resolved_json
  # Match the decoder's UTF-8 and surrogateescape encoding.
  resolved_json=$(LC_ALL=C PYTHONUTF8=1 PYTHONIOENCODING=utf-8 "$script_dir/../resolve-base.sh" "${args[@]}") || return

  local base_ref base_branch merge_base
  # Git ref names are byte strings, including under a UTF-8 locale.
  {
    LC_ALL=C IFS= read -r -d '' base_ref \
      && LC_ALL=C IFS= read -r -d '' base_branch \
      && LC_ALL=C IFS= read -r -d '' merge_base
  } < <(
    # shellcheck source=shell-helpers.sh
    source "$script_dir/shell-helpers.sh" || exit
    read_json_string_fields \
      "python3 is required to parse resolve-base JSON output" \
      "Invalid resolve-base JSON output" \
      "resolve-base JSON" \
      nul base_ref base_branch merge_base <<< "$resolved_json"
  ) || {
    echo "Base resolution did not return all expected fields." >&2
    return 1
  }

  # shellcheck disable=SC2034
  BASE_REF=$base_ref BASE_BRANCH=$base_branch MERGE_BASE=$merge_base
}
