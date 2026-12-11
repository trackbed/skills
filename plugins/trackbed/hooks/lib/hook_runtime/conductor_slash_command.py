"""Hook: run a /trackbed:* command typed at the start of a Conductor chat's first message.

Conductor puts a <system_instruction> block in front of that message, so
Claude Code does not expand the command. When the user's own text starts with
/trackbed:<skill>, `hooks/lib/conductor-slash-command.js` adds context that
tells the model to read and follow that skill. Every other prompt gets `{}`.
The hook is fail-open: without Node.js or on any Node failure it returns `{}`.
"""

from __future__ import annotations

import os

from .core import EMPTY_RESPONSE, plugin_root, strip_trailing_newlines

INSTRUCTION_END = b"</system_instruction>"
COMMAND_PREFIX = b"/trackbed:"


def could_match(payload: bytes) -> bool:
    """Report whether `/trackbed:` follows a `</system_instruction>` marker."""
    end = payload.find(INSTRUCTION_END)
    return end >= 0 and payload.find(COMMAND_PREFIX, end + len(INSTRUCTION_END)) >= 0


def run(payload: bytes) -> str:
    # Skip Node for the prompts that cannot match.
    if not could_match(payload):
        return EMPTY_RESPONSE

    import shutil
    import subprocess

    node = shutil.which("node")
    if node is None:
        return EMPTY_RESPONSE

    script = os.path.join(plugin_root(), "hooks", "lib", "conductor-slash-command.js")
    result = subprocess.run(
        [node, script],
        input=strip_trailing_newlines(payload),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    output = strip_trailing_newlines(result.stdout)
    if result.returncode != 0 or not output:
        return EMPTY_RESPONSE
    return output.decode("utf-8", "surrogateescape")
