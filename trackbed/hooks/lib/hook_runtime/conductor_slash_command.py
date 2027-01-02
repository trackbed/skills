"""Hook: run a /trackbed:* command typed at the start of a Conductor chat's first message.

Conductor puts a <system_instruction> block in front of that message. It then
no longer starts with `/`, so Claude Code does not expand the command, and the
model cannot start a `disable-model-invocation: true` skill through the Skill
tool. When the user's own text starts with /trackbed:<skill>, this hook adds
context that tells the model which skill the user typed and how to run it, as
the slash command would have. Every other prompt, and any failure, gets `{}`.
"""

from __future__ import annotations

import os
import sys

from .core import EMPTY_RESPONSE, plugin_root

# Isolated hook processes only have hooks/lib on the plugin import path.
# Locate the shared decoder beside this installation, independent of the event.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "scripts", "lib"))

INSTRUCTION_OPEN = "<system_instruction>"
INSTRUCTION_END = b"</system_instruction>"
COMMAND_PREFIX = b"/trackbed:"
# Claude Code accepts both the frontmatter name (`pr:github-review`) and its
# hyphenated id (`pr-github-review`) after the plugin name.
COMMAND_PATTERN = r"/trackbed:([a-z0-9][a-z0-9:-]*)"


def could_match(payload: bytes) -> bool:
    """Report whether `/trackbed:` follows a `</system_instruction>` marker."""
    end = payload.find(INSTRUCTION_END)
    return end >= 0 and payload.find(COMMAND_PREFIX, end + len(INSTRUCTION_END)) >= 0


def parse_leading_command(prompt: str) -> tuple[str, str, str] | None:
    """Return the command as typed, its skill name, and its arguments.

    Only text after Conductor's instruction blocks counts. Claude Code itself
    expands a slash command that starts the message.
    """
    import re

    from .host import CONDUCTOR_INSTRUCTION_CLOSE, WHITESPACE, strip_conductor_instructions

    if not prompt.lstrip(WHITESPACE).startswith(INSTRUCTION_OPEN) or CONDUCTOR_INSTRUCTION_CLOSE not in prompt:
        return None
    text = strip_conductor_instructions(prompt).lstrip(WHITESPACE)
    match = re.match(rf"{COMMAND_PATTERN}(?=[{WHITESPACE}]|$)", text)
    return (match[0], match[1], text[match.end() :].strip(WHITESPACE)) if match else None


def find_skill(root: str, typed_name: str) -> str | None:
    """Return the folder name of a skill the user can invoke in Claude Code."""
    from pathlib import Path

    from skill_frontmatter import frontmatter_boolean_value, read_bounded_frontmatter

    from .host import PLATFORM_CLAUDE_CODE, find_skill_folder

    skills_root = os.path.join(root, "skills")
    folder = find_skill_folder(skills_root, typed_name)
    if folder is None:
        return None
    try:
        fields = read_bounded_frontmatter(Path(skills_root, folder, "SKILL.md"))
    except (OSError, ValueError):
        return None
    if "user-invocable" in fields and frontmatter_boolean_value(fields, "user-invocable") is not True:
        return None
    platforms = fields.get("trackbed-platforms", [PLATFORM_CLAUDE_CODE])
    if not isinstance(platforms, list) or not all(isinstance(item, str) and item.strip() for item in platforms):
        return None
    if PLATFORM_CLAUDE_CODE not in (item.lower() for item in platforms):
        return None
    return folder


def render_context(root: str, folder: str, typed: str, arguments: str) -> str:
    skill_dir = os.path.join(root, "skills", folder)
    argument_line = (
        f"- `$ARGUMENTS` means the text between these markers:\n<arguments>\n{arguments}\n</arguments>"
        if arguments
        else "- `$ARGUMENTS` is empty: the user gave no arguments."
    )
    return "\n".join(
        [
            f"The user's message starts with the slash command `{typed}`. Conductor put its <system_instruction> "
            "block in front of the message, so Claude Code did not expand the command. The user typed it, so treat "
            f"this message as the expanded command for the skill `trackbed:{folder}`:",
            "",
            f"1. Read `{os.path.join(skill_dir, 'SKILL.md')}` and follow its instructions after the YAML "
            "frontmatter, exactly as if they had been expanded into this message.",
            f"2. Base directory for this skill: {skill_dir}",
            "3. Substitute these values wherever the skill uses them:",
            f"- `${{CLAUDE_PLUGIN_ROOT}}` means `{root}`.",
            argument_line,
            "",
            "Do not call the Skill tool for this skill. This message is already the user's invocation, and the "
            "Skill tool may refuse a skill that only the user can start.",
        ]
    )


def run(payload: bytes) -> str:
    if not could_match(payload):
        return EMPTY_RESPONSE

    import json

    from .host import PLATFORM_CODEX, detect_platform, read_event

    event = read_event(payload)
    prompt = event.get("prompt")
    event_name = event.get("hook_event_name")
    if not isinstance(prompt, str) or (isinstance(event_name, str) and event_name != "UserPromptSubmit"):
        return EMPTY_RESPONSE
    # Only Claude Code needs this slash adapter. Codex uses native dollar mentions.
    root = os.path.abspath(plugin_root())
    if detect_platform(event) == PLATFORM_CODEX or not os.path.exists(
        os.path.join(root, ".claude-plugin", "plugin.json")
    ):
        return EMPTY_RESPONSE

    command = parse_leading_command(prompt)
    if command is None:
        return EMPTY_RESPONSE
    typed, name, arguments = command
    folder = find_skill(root, name)
    if folder is None:
        return EMPTY_RESPONSE
    return json.dumps(
        {
            "hookSpecificOutput": {
                "hookEventName": "UserPromptSubmit",
                "additionalContext": render_context(root, folder, typed, arguments),
            }
        }
    )
