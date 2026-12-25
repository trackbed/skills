"""Hook: record skill usage statistics from prompt and skill-tool events.

The hook appends local JSONL records that `scripts/skill-usage.js` reports on.
It is intentionally silent: it always answers `{}` so usage tracking adds no
noise to conversations. When recording fails, a bounded diagnostic log records
why, without event contents.
"""

from __future__ import annotations

import os
import time

from .core import EMPTY_RESPONSE, plugin_root, read_json_file, resolve_path, setting

PLUGIN_NAME = "trackbed"
DEFAULT_DIAGNOSTIC_MAX_LINES = 20
MAX_NESTING = 8


def diagnostic_max_lines() -> int:
    value = setting("TRACKBED_SKILL_USAGE_DIAGNOSTIC_MAX_LINES", str(DEFAULT_DIAGNOSTIC_MAX_LINES))
    if not value.isascii() or not value.isdigit() or int(value) < 1:
        return DEFAULT_DIAGNOSTIC_MAX_LINES
    return int(value)


def record_diagnostic(reason: str) -> None:
    """Append one diagnostic line and keep only the newest lines."""
    path = resolve_path(
        "TRACKBED_SKILL_USAGE_DIAGNOSTIC_FILE",
        "XDG_STATE_HOME",
        ".local/state",
        "skill-usage-diagnostics.log",
    )
    if not path:
        return
    timestamp = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    try:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "a", encoding="utf-8", errors="replace") as handle:
            handle.write(f"{timestamp} skill-usage-stats: {reason}\n")
        with open(path, encoding="utf-8", errors="replace") as handle:
            lines = handle.readlines()
        max_lines = diagnostic_max_lines()
        if len(lines) > max_lines:
            # Rewrite in place so the file keeps its permissions.
            with open(path, "w", encoding="utf-8") as handle:
                handle.writelines(lines[-max_lines:])
    except OSError:
        pass


def could_match(payload: bytes) -> bool:
    if rb"\u00" in payload:
        import re

        # Decode ASCII JSON escapes for the check and keep escaped backslashes intact.
        payload = re.sub(
            rb"\\\\|\\u00([0-7][0-9a-fA-F])",
            lambda match: bytes([int(match[1], 16)]) if match[1] else match[0],
            payload,
        )
    return b"trackbed" in payload or b"kramme" in payload


class SkillNames:
    """Finds skill names in text and maps each spelling to `trackbed:<frontmatter name>`.

    The spellings are in `scripts/lib/skill-name-spellings.json`, which
    `scripts/skill-usage.js` also reads. Names are mapped when recorded because
    only the plugin copy that ran the event knows which skills it shipped.
    """

    def __init__(self, root: str) -> None:
        import json
        import re

        from .host import WHITESPACE

        with open(os.path.join(root, "scripts", "lib", "skill-name-spellings.json"), encoding="utf-8") as handle:
            spellings = json.load(handle)["prefixes"]
        self._skills_root = os.path.join(root, "skills")
        self._prefixes = [(spelling["prefix"], spelling["names"]) for spelling in spellings]
        name = f"((?:{'|'.join(re.escape(prefix) for prefix, _ in self._prefixes)})[A-Za-z0-9:_-]+)"
        # Claude Code records typed commands inside `<command-name>` tags, so a `>` may precede the slash.
        self._slash = re.compile(rf"(?:^|[{WHITESPACE}>])/{name}")
        # Codex users invoke skills as `$trackbed:...`; the slash form also works there.
        self._codex = re.compile(rf"(?:^|[{WHITESPACE}>])[$/]{name}")
        self._direct = re.compile(rf"/?{name}(?:[{WHITESPACE}]|$)")

    def in_prompt(self, text: str, codex: bool) -> list[str]:
        pattern = self._codex if codex else self._slash
        return self._mapped(pattern.findall(text))

    def in_tool_field(self, text: str) -> list[str]:
        direct = self._direct.match(text)
        return self._mapped([direct[1]] if direct else []) + self.in_prompt(text, codex=False)

    def _mapped(self, spelled: list[str]) -> list[str]:
        return [name for name in map(self.canonical, spelled) if name]

    def canonical(self, spelled: str) -> str | None:
        """Return the mapped name, or None for a spelling that names no shipped skill."""
        from .host import find_skill_folder

        prefix, names = next(row for row in self._prefixes if spelled.startswith(row[0]))
        if names == "none":
            return None
        name = spelled[len(prefix) :]
        if names == "typed" or ":" in name:
            return f"{PLUGIN_NAME}:{name}"
        try:
            folder = find_skill_folder(self._skills_root, name)
        except OSError as error:
            # Keep going: a Skill event is still recorded, as an unrecognized skill.
            record_diagnostic(f"read skills directory failed {describe_error(error)}")
            return None
        return f"{PLUGIN_NAME}:{folder}" if folder else None


def first_value(source: dict[str, object], *keys: str) -> object:
    """Return the first value that is present and not null."""
    return next((source[key] for key in keys if source.get(key) is not None), None)


def text_or_empty(value: object) -> str:
    return value if isinstance(value, str) else ""


def collect_strings(value: object, depth: int = 0) -> list[str]:
    if depth > MAX_NESTING:
        return []
    if isinstance(value, str):
        return [value]
    children = value if isinstance(value, list) else value.values() if isinstance(value, dict) else ()
    return [text for child in children for text in collect_strings(child, depth + 1)]


def prompt_texts(event: dict[str, object]) -> list[str]:
    from .host import as_object

    def last_message(source: dict[str, object]) -> object:
        messages = source.get("messages")
        return messages[-1] if isinstance(messages, list) and messages else None

    nested = as_object(event.get("payload"))
    roots = [
        event.get("prompt"),
        event.get("message"),
        last_message(event),
        event.get("body"),
        event.get("text"),
        event.get("content"),
        nested.get("prompt"),
        nested.get("message"),
        last_message(nested),
    ]
    return [text for root in roots for text in collect_strings(root)]


def skill_tool_input(event: dict[str, object]) -> dict[str, object]:
    """Return the input of a Skill tool event, or an empty object for any other event."""
    from .host import as_object

    tool_name = text_or_empty(first_value(event, "tool_name", "toolName", "tool", "name")).lower()
    tool_input = as_object(first_value(event, "tool_input", "toolInput"))
    is_skill = tool_name == "skill" or any(tool_input.get(key) for key in ("skill", "skill_name", "skillName"))
    return tool_input if is_skill else {}


def build_records(event: dict[str, object], root: str) -> list[dict[str, object]]:
    """Return one record per distinct skill the event invokes, explicit prompts first."""
    from .host import PLATFORM_CODEX, as_object, detect_platform, strip_conductor_instructions

    names = SkillNames(root)
    platform = detect_platform(event)
    codex = platform == PLATFORM_CODEX
    prompt_skills = [
        skill
        for text in prompt_texts(event)
        for skill in names.in_prompt(strip_conductor_instructions(text) if codex else text, codex)
    ]
    tool_input = skill_tool_input(event)
    name_fields = [text_or_empty(tool_input.get(key)) for key in ("name", "skill", "skill_name", "skillName")]
    other_fields = [text_or_empty(tool_input.get(key)) for key in ("command", "prompt", "text")]
    tool_skills = [skill for text in name_fields + other_fields for skill in names.in_tool_field(text)]

    prompt_source = {"kind": "explicit", "source": "prompt"}
    tool_source = {"kind": "tool", "source": "tool_input"}
    found = [{"skill": skill, **prompt_source} for skill in dict.fromkeys(prompt_skills)]
    found += [{"skill": skill, **tool_source} for skill in dict.fromkeys(tool_skills)]
    if not tool_skills:
        # A host that renames plugin skills first shows up here. Only the name fields count:
        # the other fields can mention the plugin without invoking anything.
        unrecognized = next((text for text in name_fields if PLUGIN_NAME in text), None)
        if unrecognized:
            found.append({"unrecognizedSkill": unrecognized, **tool_source})
    if not found:
        return []

    # A Claude Code plugin carries `.claude-plugin/`; the converted Codex plugin carries `.codex-plugin/`.
    manifests = (read_json_file(os.path.join(root, d, "plugin.json")) for d in (".claude-plugin", ".codex-plugin"))
    versions = (text_or_empty(as_object(manifest).get("version")) for manifest in manifests)
    seconds, milliseconds = divmod(int(time.time() * 1000), 1000)
    base: dict[str, object] = {
        "schemaVersion": 1,
        "recordedAt": f"{time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(seconds))}.{milliseconds:03d}Z",
        "sessionId": text_or_empty(first_value(event, "session_id", "sessionId", "conversation_id", "conversationId")),
        "cwd": text_or_empty(first_value(event, "cwd", "workspace", "project_dir")),
        "platform": platform,
        "pluginVersion": next(filter(None, versions), ""),
        "event": text_or_empty(first_value(event, "hook_event_name", "hookEventName", "event", "type")),
    }
    return [{**base, **fields} for fields in found]


def append_records(records: list[dict[str, object]]) -> None:
    """Append the records in one write, so concurrent sessions do not interleave lines."""
    import json

    path = resolve_path("TRACKBED_SKILL_USAGE_FILE", "XDG_STATE_HOME", ".local/state", "skill-usage.jsonl")
    if not path:
        raise FileNotFoundError("no state directory")
    path = os.path.abspath(path)
    lines = "".join(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n" for record in records)
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    with open(path, "ab", opener=lambda file, flags: os.open(file, flags, 0o600)) as handle:
        # A lone surrogate has no UTF-8 form; this writes it as the JSON escape it arrived as.
        handle.write(lines.encode("utf-8", "backslashreplace"))


def describe_error(error: Exception) -> str:
    """Describe a failure by class, errno name, and file, never by its message, which can quote the event."""
    parts = [f"error={type(error).__name__}"]
    if isinstance(error, OSError):
        import errno

        if error.errno is not None:
            parts.append(f"code={errno.errorcode.get(error.errno, error.errno)}")
        if error.filename:
            parts.append(f"file={error.filename}")
    return " ".join(parts)


def run(payload: bytes) -> str:
    if not could_match(payload):
        return EMPTY_RESPONSE

    from .host import read_event

    try:
        records = build_records(read_event(payload), plugin_root())
        if records:
            append_records(records)
    except Exception as error:  # noqa: BLE001 - fail open, but leave a trace that recording stopped
        record_diagnostic(f"record failed {describe_error(error)}")
    return EMPTY_RESPONSE
