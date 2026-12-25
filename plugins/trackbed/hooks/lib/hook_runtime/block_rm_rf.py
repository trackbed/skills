"""Apply the shared recursive deletion policy."""

from __future__ import annotations

from command_safety.rm_rf import deletion_reason

from .safety import BlockCommand


def check(command: str, parse_reason: str) -> None:
    reason = deletion_reason(command)
    if isinstance(reason, str) and reason:
        raise BlockCommand(reason)
    if reason is not None:
        raise BlockCommand(parse_reason)
