#!/bin/bash
# Shared resolver for trackbed state and configuration paths. Hooks load it
# through hooks/lib/check-enabled.sh and the setup checker sources it directly,
# so both resolve the same file. An explicit override wins, then the XDG
# (or home default) trackbed/ directory and any supplied plugin-local fallback.
# Usage: trackbed_setting TRACKBED_NAME [DEFAULT [RESULT_VAR]]
# Assign to RESULT_VAR when the caller needs to preserve trailing newlines.
trackbed_setting() {
  local setting_name="$1"
  local setting_value="${!setting_name:-${2:-}}"
  if [ -n "${3:-}" ]; then
    printf -v "$3" '%s' "$setting_value"
  else
    printf '%s\n' "$setting_value"
  fi
}

# Usage: resolve_trackbed_path OVERRIDE_VAR XDG_VAR XDG_DEFAULT_SUBDIR FILENAME [LEGACY_PATH]
resolve_trackbed_path() {
  local override_var="$1"
  local xdg_var="$2"
  local xdg_default_subdir="$3"
  local filename="$4"
  local legacy_path="${5:-}"
  local override_value
  local xdg_base
  local default_path

  trackbed_setting "$override_var" "" override_value
  if [ -n "$override_value" ]; then
    printf '%s\n' "$override_value"
    return 0
  fi

  xdg_base="${!xdg_var:-}"
  if [ -z "$xdg_base" ]; then
    if [ -z "${HOME:-}" ]; then
      if [ -n "$legacy_path" ] && [ -f "$legacy_path" ]; then
        printf '%s\n' "$legacy_path"
        return 0
      fi
      return 1
    fi
    xdg_base="${HOME}/${xdg_default_subdir}"
  fi
  default_path="${xdg_base}/trackbed/${filename}"

  if [ -f "$default_path" ]; then
    printf '%s\n' "$default_path"
  elif [ -n "$legacy_path" ] && [ -f "$legacy_path" ]; then
    printf '%s\n' "$legacy_path"
  else
    printf '%s\n' "$default_path"
  fi
}
