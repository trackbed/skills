"""Shared input and response contract for the fail-closed safety hooks."""

from __future__ import annotations

import json
import os
import sys


class BlockCommand(Exception):
    """A parser, policy, or inspection error that must reject the tool call."""


def launcher_bash() -> str:
    """Reuse the launcher shell, including Git Bash on native Windows."""
    bash = os.environ.get("TRACKBED_SAFETY_BASH")
    if bash:
        return bash
    if os.name == "nt":
        raise BlockCommand("Unable to locate Git Bash for commit inspection. Start the hook using Git Bash.")
    return "bash"


def read_command(payload: bytes) -> str:
    """Return the payload's shell command, empty when it has none. Raises ValueError for malformed metadata."""
    metadata = json.loads(payload.decode("utf-8"))
    if not isinstance(metadata, dict):
        raise ValueError("Expected a hook input object")
    tool_input = metadata.get("tool_input")
    if tool_input is None:
        return ""
    if not isinstance(tool_input, dict):
        raise ValueError("Expected a tool input object")
    command = tool_input.get("command")
    if command is None:
        return ""
    if not isinstance(command, str) or "\0" in command:
        raise ValueError("Expected a command string without NUL bytes")
    command.encode("utf-8")
    # The previous shell boundary stripped trailing newlines through command substitution.
    return command.rstrip("\n")


def read_cwd(payload: bytes) -> str:
    """Return the payload's `cwd`, or an empty string when the host sent none."""
    metadata = json.loads(payload.decode("utf-8"))
    cwd = metadata.get("cwd") if isinstance(metadata, dict) else None
    if not isinstance(cwd, str) or "\0" in cwd or not os.path.isdir(cwd):
        return ""
    return cwd


def block(reason: str) -> int:
    print(reason, file=sys.stderr)
    return 2
