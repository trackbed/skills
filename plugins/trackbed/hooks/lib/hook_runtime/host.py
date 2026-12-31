"""What the hooks that read prompts share: event decoding, host detection, and skill folders."""

from __future__ import annotations

import json
import os
import re

from .core import setting

# Host names match the `trackbed-platforms` skill frontmatter values.
PLATFORM_CODEX = "codex"
PLATFORM_CLAUDE_CODE = "claude-code"

CONDUCTOR_INSTRUCTION_CLOSE = "</system_instruction>"
# What JavaScript's `\s` and `trim()` match. Python's own versions differ on U+FEFF, U+0085, and
# U+001C to U+001F, so the hooks would disagree with `scripts/skill-usage.js` about those.
WHITESPACE = (
    "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000\ufeff"
)
CODEX_ROLLOUT_FILE = re.compile(r"rollout-.+\.jsonl")


def as_object(value: object) -> dict[str, object]:
    return value if isinstance(value, dict) else {}


def read_event(payload: bytes) -> dict[str, object]:
    """Decode a hook payload. Anything but a JSON object reads as an empty event."""
    try:
        return as_object(json.loads(payload.decode("utf-8", "replace")))
    except (ValueError, RecursionError):
        return {}


def detect_platform(event: dict[str, object]) -> str:
    """Name the host that sent the event, or return an empty string.

    Codex markers are checked before `CLAUDECODE` because a Codex process
    started from a Claude Code shell inherits `CLAUDECODE=1`.
    """
    platform = event.get("platform")
    if isinstance(platform, str) and platform:
        return platform
    override = setting("TRACKBED_AGENT_PLATFORM")
    if override:
        return override
    turn_id = event.get("turn_id")
    if isinstance(turn_id, str) and turn_id:
        return PLATFORM_CODEX
    transcript = event.get("transcript_path")
    if isinstance(transcript, str) and CODEX_ROLLOUT_FILE.fullmatch(os.path.basename(transcript)):
        return PLATFORM_CODEX
    return PLATFORM_CLAUDE_CODE if os.environ.get("CLAUDECODE") == "1" else ""


def strip_conductor_instructions(text: str) -> str:
    """Return the text after the last Conductor instruction block."""
    return text.rpartition(CONDUCTOR_INSTRUCTION_CLOSE)[2]


def find_skill_folder(skills_root: str, typed_name: str) -> str | None:
    """Return the shipped skill folder for a name or its hyphenated id.

    An exact name wins, and a hyphenated id that fits two folders has no owner.
    Raises OSError when the skills directory cannot be read.
    """
    with os.scandir(skills_root) as entries:
        folders = [
            entry.name for entry in entries if entry.is_dir(follow_symlinks=False) and not entry.name.startswith(".")
        ]
    if typed_name in folders:
        return typed_name
    matches = [folder for folder in folders if folder.replace(":", "-") == typed_name]
    return matches[0] if len(matches) == 1 else None
