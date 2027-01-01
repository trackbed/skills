"""Hook dispatch for the Python hook runtime.

One process runs one hook. The dispatcher checks the toggle before importing
the handler and drains input without buffering it when the handler is disabled
or does not use a payload.

Informational hooks fail open with an empty JSON response. Safety hooks
allow silently and fail closed with a diagnostic and exit 2.
"""

from __future__ import annotations

import importlib

from .core import EMPTY_RESPONSE, emit, is_hook_enabled, read_input

# Toggle name, as passed by the hook script and stored in hook-state.json,
# mapped to the module in this package that implements the hook.
HOOK_MODULES = {
    "auto-format": "auto_format",
    "conductor-slash-command": "conductor_slash_command",
    "skill-usage-stats": "skill_usage_stats",
    "sustained-run": "sustained_run",
    "tool-check": "tool_check",
    "update-check": "update_check",
}

# Informational hooks whose handler ignores the payload.
PAYLOAD_FREE_HOOKS = ("tool-check", "update-check")


# Toggle name mapped to the handler module, the reason given when the input
# cannot be inspected, and whether the handler also needs the command's `cwd`.
SAFETY_HOOKS = {
    "block-rm-rf": (
        "block_rm_rf",
        "Unable to safely parse command metadata. Refusing potentially destructive deletion command.",
        False,
    ),
    "confirm-review-responses": (
        "confirm_review_responses",
        "Unable to safely parse command. Refusing possible git commit that may stage a review artifact.",
        True,
    ),
    "guard-pr-create": (
        "guard_pr_create",
        "Unable to safely read command metadata. Refusing possible Pull Request creation during a ship run.",
        True,
    ),
}


def run_safety_hook(hook_name: str, module_name: str, parse_reason: str, uses_cwd: bool = False) -> int:
    """Return 0 to allow the command or 2 to block it. Unreadable input and handler errors block."""
    from .safety import BlockCommand, block, read_command, read_cwd

    try:
        if not is_hook_enabled(hook_name):
            read_input(discard=True)
            return 0
        payload = read_input()
        command = read_command(payload)
        cwd = read_cwd(payload) if uses_cwd else ""
    except Exception:  # noqa: BLE001 - uninspectable metadata must block the tool call
        return block(parse_reason)

    if not command:
        return 0
    try:
        handler = importlib.import_module(f"{__package__}.{module_name}")
        if uses_cwd:
            handler.check(command, parse_reason, cwd)
        else:
            handler.check(command, parse_reason)
    except BlockCommand as error:
        return block(str(error))
    except Exception as error:  # noqa: BLE001 - an unexpected safety hook error must block the tool call
        return block(f"{parse_reason} The {hook_name} handler failed ({type(error).__name__}).")
    return 0


def main(argv: list[str]) -> int:
    """Run the hook named by `argv[0]` under its response policy."""
    hook_name = argv[0] if argv else ""
    safety_hook = SAFETY_HOOKS.get(hook_name)
    if safety_hook is not None:
        return run_safety_hook(hook_name, *safety_hook)
    module_name = HOOK_MODULES.get(hook_name)
    if module_name is None or not is_hook_enabled(hook_name):
        read_input(discard=True)
        emit(EMPTY_RESPONSE)
        return 0

    payload = read_input(discard=hook_name in PAYLOAD_FREE_HOOKS)
    try:
        response = importlib.import_module(f"{__package__}.{module_name}").run(payload)
    except Exception:  # noqa: BLE001 - fail open: a hook error must not break the event
        response = EMPTY_RESPONSE
    emit(response or EMPTY_RESPONSE)
    return 0
