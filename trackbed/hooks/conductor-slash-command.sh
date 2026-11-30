#!/bin/bash
# Hook logic: hooks/lib/hook_runtime/conductor_slash_command.py. Without python3 the hook fails open with {}.
command -v python3 > /dev/null 2>&1 && exec python3 -I -S -B "${CLAUDE_PLUGIN_ROOT}/hooks/lib/run_hook.py" conductor-slash-command; [ -t 0 ] || cat > /dev/null; echo '{}'
