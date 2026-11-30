"""Hook dispatch for the Python hook runtime.

One process runs one hook. The dispatcher checks the toggle before importing
the handler and drains input without buffering it when the handler is disabled
or does not use a payload.

Every hook here answers with one JSON object and must never fail the host's
event, so any unexpected error ends in an empty `{}` response with exit 0.
"""

from __future__ import annotations

import importlib

from .core import EMPTY_RESPONSE, emit, is_hook_enabled, read_input

# Toggle name, as passed by the hook script and stored in hook-state.json,
# mapped to the module in this package that implements the hook.
HOOK_MODULES = {
    "conductor-slash-command": "conductor_slash_command",
    "skill-usage-stats": "skill_usage_stats",
    "update-check": "update_check",
}


def main(argv: list[str]) -> int:
    """Run the hook named by `argv[0]` and print its JSON response."""
    hook_name = argv[0] if argv else ""
    module_name = HOOK_MODULES.get(hook_name)
    if module_name is None or not is_hook_enabled(hook_name):
        read_input(discard=True)
        emit(EMPTY_RESPONSE)
        return 0

    payload = read_input(discard=hook_name == "update-check")
    try:
        response = importlib.import_module(f"{__package__}.{module_name}").run(payload)
    except Exception:  # noqa: BLE001 - fail open: a hook error must not break the event
        response = EMPTY_RESPONSE
    emit(response or EMPTY_RESPONSE)
    return 0
