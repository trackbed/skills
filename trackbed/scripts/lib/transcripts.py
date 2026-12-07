# Adapted from EveryInc compound-engineering-plugin, ce-sessions scripts.
# Upstream repository: https://github.com/EveryInc/compound-engineering-plugin
# Upstream commit reviewed: 6f9ab03a031c054a8046659926251fb6c149269f
# License: MIT, Copyright (c) 2025 Every.
# Full notice: EveryInc-LICENSE. Exact upstream paths: sources.yaml.
#
"""Read local agent transcripts and identify shell command segments."""

from __future__ import annotations

import json
import os
import re
import shlex
import stat
import sys
import time
from bisect import bisect_left
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path
from typing import Dict, Literal, NamedTuple, cast  # noqa: UP035 - Python 3.8 runtime alias

JsonObject = Dict[str, object]  # noqa: UP006 - evaluated at runtime on Python 3.8
DiscoveryPlatform = Literal["claude", "codex"]
Platform = Literal[DiscoveryPlatform, "cursor"]

_CONDUCTOR_TAG = "system_instruction"
_HOST_WRAPPER_TAGS = (
    _CONDUCTOR_TAG,
    "local-command-caveat",
    "local-command-stderr",
    "local-command-stdout",
    "system-reminder",
    "task-notification",
)
_HOST_WRAPPER_OPEN = re.compile(rf"<({'|'.join(_HOST_WRAPPER_TAGS)})(?:\s[^<>]*)?>", re.IGNORECASE | re.ASCII)
_HOST_WRAPPER_CLOSE = {
    tag: re.compile(f"</{tag}>", re.IGNORECASE | re.ASCII) for tag in _HOST_WRAPPER_TAGS if tag != _CONDUCTOR_TAG
}
_WRAPPER_BOUNDARY = {
    tag: re.compile(rf"<{tag}(?:\s[^<>]*)?>|</{tag}>", re.IGNORECASE | re.ASCII) for tag in _HOST_WRAPPER_TAGS
}
_DISPLAY_TAGS = "|".join(tag for tag in _HOST_WRAPPER_TAGS if tag != _CONDUCTOR_TAG)
_DISPLAY_WRAPPER_BLOCK = re.compile(rf"<(?:{_DISPLAY_TAGS})[^>]*>.*?</(?:{_DISPLAY_TAGS})>", re.DOTALL)
_FENCE = re.compile(r"(`{3,}|~{3,})(.*)")
_LIST_MARKER = re.compile(r"(?:[-+*]|[0-9]{1,9}[.)])[ \t]+(?=\S)")
_INLINE_CODE_BREAK = re.compile(r"\n[ \t\r]*\n|\0")
_CONDUCTOR_CLOSE = f"</{_CONDUCTOR_TAG}>"
_MASKED_RUN = re.compile(r"\0+")
_STANDALONE_CONDUCTOR_CLOSE = re.compile(
    rf"^[ \t]*{_CONDUCTOR_CLOSE}(?=[ \t\r]*$)", re.MULTILINE | re.IGNORECASE | re.ASCII
)
_LINE_BREAK = re.compile(r"[ \t\r]*(?:\n|$)")
_BLANK_LINE = re.compile(r"[ \t\r]*\n[ \t\r]*\n")


class TranscriptShapeError(ValueError):
    """A decoded transcript value does not match a supported checked shape."""


class TranscriptDiagnostics:
    """Count failed parse and read attempts across extraction passes."""

    def __init__(self) -> None:
        self.lines = 0
        self.parse_errors = 0
        self.read_errors = 0

    def add(self, other: TranscriptDiagnostics) -> None:
        self.lines += other.lines
        self.parse_errors += other.parse_errors
        self.read_errors += other.read_errors

    def record_parse_error(self) -> None:
        self.parse_errors += 1

    def record_read_error(self) -> None:
        self.read_errors += 1

    @property
    def partial_errors(self) -> int:
        """All failures that make extraction coverage incomplete."""
        return self.parse_errors + self.read_errors


def decode_json_object(line: str) -> JsonObject:
    """Decode one JSONL line and require a top-level object."""
    try:
        value: object = json.loads(line)
    except ValueError as error:
        raise TranscriptShapeError("invalid JSON") from error
    if not isinstance(value, dict):
        raise TranscriptShapeError("top-level JSON value is not an object")
    return cast(JsonObject, value)


def iter_json_objects(
    lines: Iterable[str],
    diagnostics: TranscriptDiagnostics,
) -> Iterator[JsonObject]:
    """Yield checked JSON objects while counting malformed non-empty lines."""
    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        diagnostics.lines += 1
        try:
            yield decode_json_object(line)
        except TranscriptShapeError:
            diagnostics.record_parse_error()


def detect_platform(obj: JsonObject) -> Platform | None:
    """Detect a supported transcript platform from one checked event object."""
    event_type = obj.get("type")
    if event_type in ("user", "assistant"):
        return "claude"
    if event_type in ("session_meta", "turn_context", "response_item", "event_msg"):
        return "codex"
    if obj.get("role") in ("user", "assistant") and "type" not in obj:
        return "cursor"
    return None


def iter_events(
    lines: Iterable[str],
    diagnostics: TranscriptDiagnostics,
    platform: Platform | None = None,
) -> Iterator[tuple[Platform, JsonObject]]:
    """Yield JSONL events for a known platform or detect it from the first recognizable event."""
    for event in iter_json_objects(lines, diagnostics):
        if platform is None:
            platform = detect_platform(event)
            if platform is None:
                continue
        yield platform, event


def object_value(value: object, field: str) -> JsonObject:
    """Require a mapping value."""
    if not isinstance(value, dict):
        raise TranscriptShapeError(f"{field} is not an object")
    return cast(JsonObject, value)


def object_field(obj: JsonObject, key: str) -> JsonObject:
    """Read an optional object field, rejecting a present wrong-shaped value."""
    if key not in obj:
        return {}
    return object_value(obj[key], key)


def object_list_value(value: object, field: str) -> list[JsonObject]:
    """Require a list whose elements are all mappings."""
    if not isinstance(value, list):
        raise TranscriptShapeError(f"{field} is not a list")
    return [object_value(item, f"{field}[]") for item in value]


def object_list_field(obj: JsonObject, key: str) -> list[JsonObject]:
    """Read an optional list-of-objects field."""
    if key not in obj:
        return []
    return object_list_value(obj[key], key)


def string_value(value: object, field: str) -> str:
    """Require a string value."""
    if not isinstance(value, str):
        raise TranscriptShapeError(f"{field} is not a string")
    return value


def string_field(obj: JsonObject, key: str, default: str = "") -> str:
    """Read an optional checked string field."""
    if key not in obj:
        return default
    return string_value(obj[key], key)


def string_list_field(obj: JsonObject, key: str) -> list[str]:
    """Read an optional list whose elements are all strings."""
    if key not in obj:
        return []
    value = obj[key]
    if not isinstance(value, list):
        raise TranscriptShapeError(f"{key} is not a list")
    return [string_value(item, f"{key}[]") for item in value]


def as_object(value: object) -> JsonObject:
    return value if isinstance(value, dict) else {}


def as_list(value: object) -> list[object]:
    return value if isinstance(value, list) else []


def as_str(value: object) -> str:
    return value if isinstance(value, str) else ""


def shell_command(value: object) -> str:
    """Keep shell strings and preserve argument boundaries in command arrays."""
    if isinstance(value, list):
        return shlex.join([part for part in value if isinstance(part, str)])
    return as_str(value)


def codex_command(payload: JsonObject) -> str:
    try:
        arguments = decode_json_object(as_str(payload.get("arguments")) or "{}")
    except TranscriptShapeError:
        arguments = {}
    command = arguments.get("command", arguments.get("cmd", as_object(payload.get("action")).get("command")))
    parts = [as_str(part) for part in as_list(command)[:3]]
    if len(parts) >= 3 and os.path.basename(parts[0]) in ("bash", "sh", "zsh") and parts[1] in ("-c", "-lc"):
        return parts[2]
    return shell_command(command)


def text_blocks(content: object, *, strict: bool = True) -> list[str]:
    """Read text blocks while excluding tool results and other non-text blocks."""
    if isinstance(content, str):
        return [content]
    blocks = object_list_value(content, "content") if strict else list(map(as_object, as_list(content)))
    return [
        string_field(block, "text") if strict else as_str(block.get("text"))
        for block in blocks
        if block.get("type") in ("text", "input_text") or (not strict and "type" not in block and "text" in block)
    ]


def message_payload(event: JsonObject, platform: Platform, *, strict: bool = True) -> JsonObject:
    key = "payload" if platform == "codex" else "message"
    return object_field(event, key) if strict else as_object(event.get(key))


def user_text(event: JsonObject, platform: Platform, *, strict: bool = True) -> list[str]:
    """Read the user text in a Claude Code, Codex, or Cursor event."""
    if platform == "codex":
        kind = event.get("type")
        if kind not in ("event_msg", "response_item"):
            return []
        payload = message_payload(event, platform, strict=strict)
        if kind == "event_msg":
            if payload.get("type") == "user_message":
                return [string_field(payload, "message") if strict else as_str(payload.get("message"))]
            return []
        if payload.get("type") == "message" and payload.get("role") == "user":
            return text_blocks(payload.get("content", []), strict=strict)
        return []

    role = event.get("type" if platform == "claude" else "role")
    if role != "user":
        return []
    return text_blocks(message_payload(event, platform, strict=strict).get("content", ""), strict=strict)


def _inside_leading_conductor(prefix: str) -> bool:
    searchable = _mask_inline_code(prefix)
    end = 0
    for opener in _HOST_WRAPPER_OPEN.finditer(searchable):
        if opener.start() < end:
            continue
        if prefix[end : opener.start()].strip():
            break
        tag = opener[1].lower()
        close, _ = _wrapper_ends(searchable, opener.end(), tag)
        if close is None:
            return tag == _CONDUCTOR_TAG
        end = close
    return False


def _mask_fences(text: str, *, attached_closers: bool = True) -> str:
    if "```" not in text and "~~~" not in text:
        return text
    pieces: list[str] = []
    end = 0
    opener: tuple[int, str, int, int] | None = None
    inside_host: bool | None = None
    after_host, host_piece = 0, 0
    list_indents: list[int] = []
    for line in re.finditer(r"[^\n]+", text):
        body = line[0].lstrip(" \t")
        offset = len(line[0]) - len(body)
        indent = len(line[0][:offset].expandtabs(4))
        if not body.strip():
            continue
        if opener is not None:
            start, marker, width, container = opener
            if indent < container:
                # A dedent ends a list item's fence and starts parsing outside it.
                pieces.extend((text[end:start], "\0" * (line.start() - start)))
                end = line.start()
                opener = None
            else:
                fence = _FENCE.fullmatch(body)
                if fence and indent <= container + 3 and fence[1][0] == marker and len(fence[1]) >= width:
                    suffix = fence[2].strip()
                    if attached_closers and suffix.lower() == _CONDUCTOR_CLOSE and inside_host is None:
                        inside_host = _inside_leading_conductor(
                            "".join(pieces[host_piece:]) + text[max(end, after_host) : start]
                        )
                    if not suffix or (suffix.lower() == _CONDUCTOR_CLOSE and inside_host):
                        stop = line.start() + offset + len(fence[1])
                        pieces.extend((text[end:start], "\0" * (stop - start)))
                        end = stop
                        if suffix:
                            after_host, host_piece = line.end(), len(pieces)
                        opener = None
                continue

        wrapper = _HOST_WRAPPER_OPEN.match(body)
        if wrapper and wrapper[1].lower() == _CONDUCTOR_TAG:
            body = body[wrapper.end() :]
            offset += wrapper.end()
            gap = len(body) - len(body.lstrip(" \t"))
            offset += gap
            body = body[gap:]
        while list_indents and list_indents[-1] > indent:
            list_indents.pop()
        container = list_indents[-1] if list_indents else 0
        if indent > container + 3:
            continue
        item = _LIST_MARKER.match(body)
        if item:
            indent += len(item[0].expandtabs(4))
            list_indents.append(indent)
            offset += item.end()
            body = body[item.end() :]
            container = indent
        fence = _FENCE.fullmatch(body)
        if fence and (fence[1][0] == "~" or "`" not in fence[2]):
            opener = (line.start() + offset, fence[1][0], len(fence[1]), container)
            inside_host = None
    pieces.append(text[end:])
    return "".join(pieces)


def _mask_code_spans(text: str) -> str:
    """Hide matched fences and inline code without moving text offsets."""
    return _mask_inline_code(_mask_fences(text))


def _mask_inline_code(text: str) -> str:
    ticks = list(re.finditer("`+", text))
    if len(ticks) < 2:
        return text
    # Escapes apply before a code span opens. Inside it, a matching run always closes it.
    next_run: dict[int, int] = {}
    closing: dict[int, tuple[int, int]] = {}
    next_start = len(text)
    for index in range(len(ticks) - 1, -1, -1):
        start, stop = ticks[index].span()
        if _INLINE_CODE_BREAK.search(text, stop, next_start):
            next_run.clear()
        next_start = start
        backslash_start = start
        while backslash_start and text[backslash_start - 1] == "\\":
            backslash_start -= 1
        opening = start + (start - backslash_start) % 2
        if stop - opening in next_run:
            closing[index] = (opening, next_run[stop - opening])
        next_run[stop - start] = index
    parts = []
    end = index = 0
    while index < len(ticks):
        if index in closing:
            start, index = closing[index]
            parts.append(text[end:start])
            end = ticks[index].end()
            parts.append("\0" * (end - start))
        index += 1
    parts.append(text[end:])
    return "".join(parts)


def _wrapper_ends(text: str, start: int, tag: str) -> tuple[int | None, int | None]:
    """Find the balanced close and, for an unbalanced block, the last close seen."""
    depth = 1
    last_close = None
    for boundary in _WRAPPER_BOUNDARY[tag].finditer(text, start):
        if boundary[0].startswith("</"):
            last_close = boundary.end()
            depth -= 1
            if depth == 0:
                return last_close, last_close
        else:
            depth += 1
    return None, last_close


def _conductor_closes(text: str) -> tuple[dict[int, int], int | None]:
    """Index the balanced closes and trailing fallback in a single pass."""
    openers: list[int] = []
    closes: dict[int, int] = {}
    last_close = None
    for boundary in _WRAPPER_BOUNDARY[_CONDUCTOR_TAG].finditer(text):
        if boundary[0].startswith("</"):
            last_close = boundary.end()
            if openers:
                closes[openers.pop()] = last_close
        else:
            openers.append(boundary.end())
    return closes, last_close


def _conductor_end(
    text: str,
    searchable: str,
    start: int,
    standalone: list[tuple[int, int]],
    boundaries: tuple[dict[int, int], int | None],
    *,
    truncated: bool,
) -> tuple[int | None, str]:
    closes, last_close = boundaries
    balanced = closes.get(start)
    if last_close is not None and last_close <= start:
        last_close = None
    first = bisect_left(standalone, (start, start))
    if first == len(standalone):
        return (last_close if balanced is None and not truncated else balanced), searchable

    next_wrapper = None
    if balanced is not None:
        tag_start = balanced - len(_CONDUCTOR_CLOSE)
        if text[tag_start - 1 : tag_start] in ("`", "~") and searchable[tag_start - 1] == "\0":
            # A literal run attached to a tag can be inside a complete fence.
            # Prefer the later standalone close when both sides support it.
            following = bisect_left(standalone, (balanced, balanced), first)
            if following < len(standalone):
                line_start, line_end = standalone[following]
                if not _HOST_WRAPPER_OPEN.search(searchable, balanced, line_start):
                    plain_host = _mask_fences(text[start:line_start], attached_closers=False)
                    if (
                        plain_host[tag_start - start] == "\0"
                        and _mask_code_spans(text[balanced:])[line_end - balanced - 1] != "\0"
                    ):
                        return line_end, searchable
        # An adjacent prompt or a closing line is stronger evidence than a later
        # standalone marker. Only look past a tag mentioned between prose words.
        if (
            text[tag_start - 1 : tag_start] not in (" ", "\t")
            or text[balanced : balanced + 1] not in (" ", "\t")
            or _LINE_BREAK.match(text, balanced)
        ):
            return balanced, searchable
        next_wrapper = _HOST_WRAPPER_OPEN.search(searchable, balanced)

    hidden_closes: list[tuple[int, int]] = []
    hidden_end = 0
    last_standalone = None
    for index in range(first, len(standalone)):
        line_start, line_end = standalone[index]
        if next_wrapper and next_wrapper.start() < line_start:
            break
        if line_end <= hidden_end:
            continue
        hidden = _MASKED_RUN.match(searchable, line_end - 1)
        if hidden:
            hidden_end = hidden.end()
            if balanced is None:
                hidden_closes.append((line_end, hidden.end()))
            continue
        if balanced is not None:
            if balanced < line_start and _BLANK_LINE.match(text, line_end):
                return line_end, searchable
            break
        last_standalone = line_end

    if balanced is not None:
        return balanced, searchable
    if last_standalone is not None and not truncated:
        return last_standalone, searchable
    if hidden_closes:
        code_starts = [run.start() for run in _MASKED_RUN.finditer(searchable, hidden_closes[0][0] - 1)]
        fence_starts = [offset for offset in code_starts if _FENCE.match(text, offset)]
        for raw_end, hidden_end in reversed(hidden_closes):
            # A stray host delimiter can pair with the user's code. Reinterpret
            # the run only if it fits without crossing an independent example.
            line_start = text.rfind("\n", raw_end, hidden_end) + 1
            fence = _FENCE.fullmatch(text[line_start:hidden_end].lstrip(" \t")) if line_start else None
            barriers = fence_starts if fence else code_starts
            next_index = bisect_left(barriers, hidden_end)
            limit = barriers[next_index] if next_index < len(barriers) else len(text)
            suffix = text[raw_end:limit]
            masked_suffix = _mask_code_spans(suffix)
            code_start = masked_suffix.find("\0")
            code_end = hidden_end - raw_end
            if (
                0 <= code_start < code_end
                and suffix[:code_start].strip()
                and _MASKED_RUN.fullmatch(masked_suffix, code_start, code_end)
            ):
                return raw_end, searchable[:raw_end] + _mask_code_spans(text[raw_end:])

    return (None if truncated else last_close), searchable


def _prompt_ranges(text: str, *, truncated: bool = False, conductor: bool = True) -> list[tuple[int, int]]:
    """Identify the spans to keep before formatting them as text or blocks."""
    ranges: list[tuple[int, int]] = []
    end = 0
    saw_prompt_text = False
    unmatched: set[str] = set()
    unbalanced: set[str] = set()
    standalone: list[tuple[int, int]] | None = None
    conductor_boundaries: tuple[dict[int, int], int | None] | None = None
    searchable = _mask_code_spans(text)
    conductor_end = 0
    position = 0
    while (opener := _HOST_WRAPPER_OPEN.search(searchable, position)) is not None:
        position = opener.end()
        tag = opener[1].lower()
        if tag in unmatched:
            continue
        if tag == _CONDUCTOR_TAG:
            if not conductor or saw_prompt_text:
                continue
            # Only treat complete leading Conductor blocks as preambles.
            if text[end : opener.start()].strip():
                saw_prompt_text = True
                continue
            if standalone is None:
                standalone = [match.span() for match in _STANDALONE_CONDUCTOR_CLOSE.finditer(text)]
            if conductor_boundaries is None:
                conductor_boundaries = _conductor_closes(searchable)
            close, masked = _conductor_end(
                text, searchable, opener.end(), standalone, conductor_boundaries, truncated=truncated
            )
            if masked is not searchable:
                searchable = masked
                conductor_boundaries = None
        else:
            closer = _HOST_WRAPPER_CLOSE[tag].search(searchable, opener.end())
            close = closer.end() if closer is not None else None
            if (
                tag in ("system-reminder", "local-command-stdout")
                and close is not None
                and tag not in unbalanced
                and not saw_prompt_text
                and not text[end : opener.start()].strip()
            ):
                outer_close, _ = _wrapper_ends(searchable, opener.end(), tag)
                if outer_close is None:
                    # Keep the first-close behavior and avoid rescanning this suffix.
                    unbalanced.add(tag)
                else:
                    close = outer_close
        if close is None:
            if tag == _CONDUCTOR_TAG and truncated:
                return []
            # An unclosed wrapper stays as text. Skip further searches for this tag.
            unmatched.add(tag)
            continue
        if tag == _CONDUCTOR_TAG:
            ranges.clear()
            conductor_end = close
        else:
            ranges.append((end, opener.start()))
            saw_prompt_text = saw_prompt_text or bool(text[end : opener.start()].strip())
        end = close
        position = end
    if conductor_end:
        suffix = text[conductor_end:]
        if "`" in suffix or "~~~" in suffix:
            # A host fence may still be open at the wrapper close. Scan the
            # isolated prompt once so its examples start with fresh code state.
            return [
                (start + conductor_end, stop + conductor_end) for start, stop in _prompt_ranges(suffix, conductor=False)
            ]
    ranges.append((end, len(text)))
    return ranges


def strip_host_wrappers(text: str, *, user_prompt: bool = True, truncated: bool = False) -> str:
    """Remove host blocks, including a partial preamble when the prompt was truncated."""
    if not user_prompt:
        return _DISPLAY_WRAPPER_BLOCK.sub("", text)
    return " ".join(text[start:end] for start, end in _prompt_ranges(text, truncated=truncated))


def strip_host_wrappers_from_blocks(blocks: list[str]) -> list[str]:
    """Clean a full user prompt while preserving its original text blocks."""
    text = "\n".join(blocks)
    ranges = _prompt_ranges(text)
    cleaned = []
    block_start = range_index = 0
    for block in blocks:
        block_end = block_start + len(block)
        pieces = []
        while range_index < len(ranges):
            start, end = ranges[range_index]
            if start >= block_end:
                break
            if end > block_start:
                pieces.append(text[max(start, block_start) : min(end, block_end)])
            if end >= block_end:
                break
            range_index += 1
        cleaned.append(" ".join(pieces))
        block_start = block_end + 1
    return cleaned


class ToolCall(NamedTuple):
    name: str
    input: object
    call_id: str


def tool_calls(event: JsonObject, platform: Platform, *, strict: bool = True) -> list[ToolCall]:
    """Identify calls and keep raw inputs for consumer-specific interpretation."""
    if platform == "codex":
        if event.get("type") != "response_item":
            return []
        payload = message_payload(event, platform, strict=strict)
        kind = payload.get("type")
        if kind not in ("function_call", "custom_tool_call", "local_shell_call"):
            return []
        name = string_field(payload, "name", str(kind)) if strict else as_str(payload.get("name")) or "local_shell"
        return [ToolCall(name, payload.get("arguments", payload.get("input", {})), as_str(payload.get("call_id")))]

    if event.get("type" if platform == "claude" else "role") != "assistant":
        return []
    message = message_payload(event, platform, strict=strict)
    blocks: Iterable[JsonObject] = (
        object_list_field(message, "content") if strict else map(as_object, as_list(message.get("content")))
    )
    return [
        ToolCall(
            string_field(block, "name", "unknown") if strict else as_str(block.get("name")),
            block.get("input", {}),
            as_str(block.get("id")),
        )
        for block in blocks
        if block.get("type") == "tool_use"
    ]


_REDIRECTION = re.compile(r"<<<|<<-|<<|>>|<>|<&|>&|>\||&>>|&>|<|>")


def _after_heredoc(command: str, start: int, delimiter: str, strip_tabs: bool) -> int:
    """Advance past a here-document body without interpreting its contents."""
    while start < len(command):
        end = command.find("\n", start)
        if end < 0:
            return len(command)
        line = command[start:end]
        start = end + 1
        if (line.lstrip("\t") if strip_tabs else line) == delimiter:
            break
    return start


def shell_segments(command: str, *, include_redirections: bool = True) -> Iterator[list[str]]:
    """Read shell words for inspection while preserving quoted arguments."""
    segments: list[list[str]] = []
    argv: list[str] = []
    word: list[str] = []
    heredocs: list[tuple[str, bool]] = []
    quote = ""
    redirect = ""
    index = 0

    def finish_word() -> None:
        nonlocal redirect
        if not word:
            return
        value = "".join(word)
        if any(char in value for char in "\"'\\"):
            value = shlex.split(value, comments=False)[0]
        if redirect in ("<<", "<<-"):
            heredocs.append((value, redirect == "<<-"))
        if include_redirections or not redirect:
            argv.append(value)
        word.clear()
        redirect = ""

    try:
        while index < len(command):
            char = command[index]
            index += 1
            if char == "\\" and quote != "'" and index < len(command):
                escaped = command[index]
                index += 1
                if escaped != "\n":
                    word.extend((char, escaped))
            elif quote:
                word.append(char)
                if char == quote:
                    quote = ""
            elif char in "\"'":
                quote = char
                word.append(char)
            elif char == "#" and not word:
                newline = command.find("\n", index)
                index = len(command) if newline < 0 else newline
            elif char in "<>&" and (operator := _REDIRECTION.match(command, index - 1)):
                if (
                    not include_redirections
                    and not redirect
                    and char != "&"
                    and word
                    and all(d in "0123456789" for d in word)
                ):
                    word.clear()
                finish_word()
                redirect = operator.group()
                index = operator.end()
                if include_redirections:
                    argv.append(redirect)
            elif char in ";|&()`\n":
                finish_word()
                if argv:
                    segments.append(argv)
                    argv = []
                redirect = ""
                if char == "\n":
                    for delimiter, strip_tabs in heredocs:
                        index = _after_heredoc(command, index, delimiter, strip_tabs)
                    heredocs.clear()
            elif char in " \t\r":
                finish_word()
            else:
                word.append(char)

        finish_word()
    except ValueError:
        return
    if argv:
        segments.append(argv)
    yield from segments


def discover(
    prefixes: Sequence[str],
    cutoff: float,
    *,
    platform: DiscoveryPlatform | None = None,
    claude_root: Path | None = None,
    codex_root: Path | None = None,
) -> list[tuple[float, DiscoveryPlatform, Path]]:
    """List recent Claude Code and Codex transcripts, newest first."""
    home = Path.home()
    if claude_root is None:
        claude_root = Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude") / "projects"
    codex_roots = (
        (codex_root,)
        if codex_root is not None
        else (Path(os.environ.get("CODEX_HOME") or home / ".codex") / "sessions", home / ".agents" / "sessions")
    )

    candidates: list[tuple[float, DiscoveryPlatform, Path]] = []
    if platform in (None, "claude") and claude_root.is_dir():
        encoded = tuple(re.sub(r"[^A-Za-z0-9]", "-", prefix) for prefix in prefixes)
        for project in claude_root.glob("*"):
            if project.is_dir() and (not encoded or project.name.startswith(encoded)):
                candidates.extend(_recent(project.glob("*.jsonl"), "claude", cutoff))
    if platform in (None, "codex"):
        seen = set()
        for root in codex_roots:
            if not root.is_dir():
                continue
            resolved = root.resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            candidates.extend(_recent(root.rglob("*.jsonl"), "codex", cutoff))
    return sorted(candidates, key=lambda candidate: candidate[0], reverse=True)


def _recent(
    paths: Iterable[Path], platform: DiscoveryPlatform, cutoff: float
) -> Iterator[tuple[float, DiscoveryPlatform, Path]]:
    for path in paths:
        try:
            info = path.stat()
            if stat.S_ISREG(info.st_mode) and info.st_mtime >= cutoff:
                yield info.st_mtime, platform, path
        except OSError:
            continue


def main() -> None:
    """Provide the Claude Code and Codex discovery backend for discover-sessions.sh."""
    platform, days, *raw_prefixes = sys.argv[1:]
    if platform not in ("claude", "codex"):
        raise SystemExit(f"Unknown platform: {platform}")
    prefixes = []
    for raw in raw_prefixes:
        prefix = raw.rstrip("/") or "/"
        prefixes.append(prefix)
        if Path(prefix).is_dir():
            prefixes.append(str(Path(prefix).resolve()))
    for _, _, path in discover(prefixes, time.time() - int(days) * 86400, platform=cast(DiscoveryPlatform, platform)):
        print(path)


if __name__ == "__main__":
    main()
