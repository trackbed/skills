#!/bin/bash
# trackbed hook bundle bootstrap start
if [ -z "${CLAUDE_PLUGIN_ROOT:-}" ]; then
  _claude_hook_source="${BASH_SOURCE:-$0}"
  _claude_hook_dir="$(CDPATH= cd -- "$(dirname -- "$_claude_hook_source")" && pwd)"
  CLAUDE_PLUGIN_ROOT="$(CDPATH= cd -- "$_claude_hook_dir/.." && pwd)"
fi
export CLAUDE_PLUGIN_ROOT
unset _claude_hook_source _claude_hook_dir
# trackbed hook bundle bootstrap end
source "${CLAUDE_PLUGIN_ROOT}/hooks/lib/run-safety-hook.sh" confirm-review-responses "git command parser" || exit 2
