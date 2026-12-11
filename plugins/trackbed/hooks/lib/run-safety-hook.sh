#!/bin/bash
# trackbed hook bundle bootstrap start
if [ -z "${CLAUDE_PLUGIN_ROOT:-}" ]; then
  _claude_hook_source="${BASH_SOURCE:-$0}"
  _claude_hook_dir="$(CDPATH= cd -- "$(dirname -- "$_claude_hook_source")" && pwd)"
  CLAUDE_PLUGIN_ROOT="$(CDPATH= cd -- "$_claude_hook_dir/../.." && pwd)"
fi
export CLAUDE_PLUGIN_ROOT
unset _claude_hook_source _claude_hook_dir
# trackbed hook bundle bootstrap end
# The runtime checks toggles when Python is available. Use the Bash check
# when Python is missing so explicitly disabled hooks can still exit quietly.
if command -v python3 > /dev/null 2>&1; then
  safety_bash="$BASH"
  if [ "$OSTYPE" = msys ]; then
    # Native Python needs the Windows path of this Git Bash executable.
    safety_bash=$(/usr/bin/cygpath -am -- "${BASH%.exe}.exe") || safety_bash=""
  fi
  if TRACKBED_SAFETY_BASH="$safety_bash" python3 -I -S -B "${CLAUDE_PLUGIN_ROOT}/hooks/lib/run_hook.py" "$1"; then
    exit 0
  else
    status=$?
    if [ "$status" -ne 2 ]; then
      echo "$1 hook: unable to run the Python safety hook." >&2
    fi
    exit 2
  fi
fi

source "${CLAUDE_PLUGIN_ROOT}/hooks/lib/check-enabled.sh" || exit 2
exit_if_hook_disabled "$1" ""
[ -t 0 ] || /bin/cat > /dev/null
printf '%s hook: python3 not found; refusing to run safety hook without the shared %s. Install python3 or disable this hook explicitly.\n' "$1" "$2" >&2
exit 2
