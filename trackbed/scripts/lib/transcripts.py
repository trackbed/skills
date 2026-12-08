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
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable, Iterator, Sequence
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
_WRAPPER_BOUNDARY = {
    tag: re.compile(rf"<{tag}(?:\s[^<>]*)?>|</{tag}>", re.IGNORECASE | re.ASCII) for tag in _HOST_WRAPPER_TAGS
}
_NON_CONDUCTOR_TAGS = "|".join(tag for tag in _HOST_WRAPPER_TAGS if tag != _CONDUCTOR_TAG)
_DISPLAY_WRAPPER_BLOCK = re.compile(rf"<(?:{_NON_CONDUCTOR_TAGS})[^>]*>.*?</(?:{_NON_CONDUCTOR_TAGS})>", re.DOTALL)
_NON_CONDUCTOR_BOUNDARY = re.compile(
    rf"<(?P<open>{_NON_CONDUCTOR_TAGS})(?:\s[^<>]*)?>|</(?P<close>{_NON_CONDUCTOR_TAGS})>", re.IGNORECASE | re.ASCII
)
_FRAMED_WRAPPER = re.compile(
    rf"^ {{0,3}}(?:<({_NON_CONDUCTOR_TAGS})([ \t][^<>\r\n]+)?>|</({_NON_CONDUCTOR_TAGS})>)[ \t\r]*(?=\n|$)",
    re.MULTILINE | re.IGNORECASE | re.ASCII,
)
_FENCE = re.compile(r"(`{3,}|~{3,})(.*)")
_LIST_MARKER = re.compile(r"(?:[-+*]|[0-9]{1,9}[.)])[ \t]+(?=\S)")
_INLINE_CODE_BREAK = re.compile(r"\n[ \t\r]*\n|\0")
_CONDUCTOR_OPEN = f"<{_CONDUCTOR_TAG}>"
_CONDUCTOR_CLOSE = f"</{_CONDUCTOR_TAG}>"
_QUOTE_PREFIX = re.compile(r" {0,3}>[ \t]?")
_QUOTE_LINE = re.compile(rf"^[ \t]*(?:{_LIST_MARKER.pattern})*>[^\n]*", re.MULTILINE)
_QUOTATION_MARKS = {'"': '"', "'": "'", "“": "”", "‘": "’"}
_INLINE_QUOTATION = re.compile(
    r"\\[^\n]|(?P<quotation>"
    r"""(?<!\w)"(?:\\[^\n]|[^"\\\n])*"(?!\w)"""
    r"|(?<!\w)'(?:\\[^\n]|[^'\\\n]|(?<=\w)'(?=\w))*'(?!\w)"
    r"|“[^“”\n]*”|‘(?:[^‘’\n]|(?<=\w)’(?=\w))*’)"
)
_HTML_COMMENT_MARKER = re.compile(r"<!--|-->")
_HOST_WRAPPER_CLOSE = re.compile(rf"</({'|'.join(_HOST_WRAPPER_TAGS)})>", re.IGNORECASE | re.ASCII)
_LINE_BREAK = re.compile(r"[ \t\r]*(?:\n|$)")
_BLANK_LINE = re.compile(r"\n[ \t\r]*\n")
_FRAME_SEPARATOR = re.compile(r"[ \t\r]*\n[ \t\r]*\n")
_WHITESPACE = re.compile(r"\s*")
_NAMESPACED_COMMAND = re.compile(r"\s*/[A-Za-z0-9][A-Za-z0-9._-]*:[A-Za-z0-9._:-]+(?=\s|$)")
_COMMAND_RECORD = re.compile(
    r"\s*(?:<command-message>[^<]*</command-message>\s*)?<command-name>\s*/?[^<\s]+\s*</command-name>", re.IGNORECASE
)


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
    return text_blocks(
        message_payload(event, platform, strict=strict).get("content", ""),
        strict=strict,
    )


class _CodeSpan(NamedTuple):
    start: int
    closer: int
    end: int


class _FenceLine(NamedTuple):
    width: int
    empty: bool
    opens: bool
    wrapper_close: str | None
    end: int


def _escaped(text: str, offset: int) -> bool:
    start = offset
    while start and text[start - 1] == "\\":
        start -= 1
    return (offset - start) % 2 == 1


def _can_open_fence(run: str, tail: str) -> bool:
    return run[0] == "~" or "`" not in tail


def _fence_spans(
    text: str,
    wrapper_ends: dict[int, int] | None = None,
    block_starts: set[int] | None = None,
) -> tuple[list[_CodeSpan], dict[int, int], dict[int, tuple[int, _CodeSpan]], int | None]:
    spans: list[_CodeSpan] = []
    following: dict[int, int] = {}
    attached: dict[int, tuple[int, _CodeSpan]] = {}
    previous: dict[tuple[int, int, str], int] = {}
    opener: tuple[int, str, int, int, int] | None = None
    pending: list[tuple[int, int]] = []
    list_items: list[tuple[int, int]] = []
    previous_blank = True
    previous_quotes = 0
    for line in re.finditer(r"[^\n]*\n|[^\n]+$", text):
        if opener is not None:
            boundary = wrapper_ends.get(line.start()) if wrapper_ends else None
            if boundary is not None or (block_starts and line.start() in block_starts):
                end = line.start() if boundary is None else boundary
                spans.append(_CodeSpan(opener[0], end, end))
                opener = None
                pending.clear()
                previous.clear()
                if boundary is not None:
                    previous_blank = False
                    continue
        raw = line[0].rstrip("\r\n")
        offset = 0
        quotes = 0
        while (opener is None or quotes < opener[4]) and (quote := _QUOTE_PREFIX.match(raw, offset)) is not None:
            offset = quote.end()
            quotes += 1
        body = raw[offset:].lstrip(" \t")
        gap = len(raw) - offset - len(body)
        indent = len(raw[offset : offset + gap].expandtabs(4))
        offset += gap
        start = line.start() + offset
        if not body and (opener is None or not raw.strip() or quotes == opener[4]):
            previous_blank = True
            continue
        if opener is not None:
            begin, marker, width, container, quote_depth = opener
            if quotes != quote_depth or indent < container:
                span = _CodeSpan(begin, line.start(), line.start())
                spans.append(span)
                for tag, run_start in pending:
                    attached[tag] = (run_start, span)
                opener = None
                pending.clear()
        if quotes != previous_quotes:
            list_items.clear()
        previous_quotes = quotes
        while list_items and list_items[-1][0] > indent:
            list_items.pop()
        container = list_items[-1][0] if list_items else 0

        if opener is None:
            wrapper = _HOST_WRAPPER_OPEN.match(body)
            if wrapper and wrapper[1].lower() == _CONDUCTOR_TAG:
                body = body[wrapper.end() :].lstrip(" \t")
                start = line.start() + len(raw) - len(body)
            item = _LIST_MARKER.match(body)
            if item and indent <= container + 3:
                container = indent + len(item[0].expandtabs(4))
                list_items.append((container, start))
                start += item.end()
                body = body[item.end() :]
            elif indent > container + 3 and (previous_blank or spans and spans[-1].end == line.start()):
                spans.append(_CodeSpan(start, line.end(), line.end()))
                continue

        fence = _FENCE.fullmatch(body)
        if fence and indent <= container + 3:
            run, tail = fence.groups()
            key = (quotes, list_items[-1][1] if list_items else -1, run[0])
            if key in previous:
                following[previous[key]] = start
            previous[key] = start
            if opener is None:
                if _can_open_fence(run, tail):
                    opener = (start, run[0], len(run), container, quotes)
            elif run[0] == marker and len(run) >= width and indent <= opener[3] + 3:
                if not tail.strip():
                    span = _CodeSpan(begin, start, start + len(run))
                    spans.append(span)
                    for tag, run_start in pending:
                        attached[tag] = (run_start, span)
                    opener = None
                    pending.clear()
                elif not quotes and tail.strip().lower() == _CONDUCTOR_CLOSE:
                    pending.append((start + len(run) + len(tail) - len(tail.lstrip()), start))
        previous_blank = False

    if opener is not None:
        for tag, run_start in pending:
            attached[tag] = (run_start, _CodeSpan(opener[0], len(text), len(text)))
    return spans, following, attached, opener[0] if opener else None


def _wrapper_fence_boundaries(
    text: str,
    markup: str,
    fences: list[_CodeSpan],
    next_fence: dict[int, int],
    unclosed_fence: int | None,
    block_breaks: Sequence[int],
    fence_lines: dict[int, _FenceLine | None],
) -> tuple[dict[int, int], set[int]]:
    """Find line-framed wrapper boundaries obscured by a fence that crosses them."""
    if unclosed_fence is not None:
        fences = [*fences, _CodeSpan(unclosed_fence, len(text), len(text))]
    if not fences:
        return {}, set()
    starts = [span.start for span in fences]
    fence_tails: dict[int, bool] = {}
    fence_starts = sorted(next_fence)
    content_end = len(text.rstrip())

    def fence_at(offset: int) -> _CodeSpan | None:
        return _containing_span(offset, starts, fences)

    def recover_tail(offset: int) -> bool:
        owner = fence_at(offset)
        if owner is None or (
            owner.start == offset and _complete_fence_tail(text, offset, next_fence, fence_lines, fence_tails, fence_at)
        ):
            return True
        # A terminal fence can introduce an unfinished example if content follows its run.
        last = next_fence.get(offset)
        return (
            last is not None
            and last not in next_fence
            and (line := _fence_details(text, last, fence_lines)) is not None
            and line.end < content_end
        )

    def following_pair(offset: int) -> tuple[int, int] | None:
        index = bisect_right(fence_starts, offset)
        if index < len(fence_starts):
            start = fence_starts[index]
            if (end := _paired_fence_end(text, start, next_fence, fence_lines)) is not None:
                return start, end
        return None

    opens: dict[str, list[int]] = {}
    candidates: dict[int, tuple[int, int]] = {}
    separated_closes: set[int] = set()
    attached_closes: set[int] = set()
    shifted_fences: dict[int, tuple[int, int]] = {}
    fence_successors: dict[int, tuple[int, int] | None] = {}
    native_blocks: dict[int, int] = {}
    block_content_starts: dict[int, int] = {}
    wrapper_ends: dict[int, int] = {}
    block_starts: set[int] = set()

    for boundary in _NON_CONDUCTOR_BOUNDARY.finditer(text):
        offset, stop = boundary.span()
        if _escaped(text, offset):
            continue
        tag = (boundary["open"] or boundary["close"]).lower()
        span = fence_at(offset)
        pending = opens.get(tag)
        if span is None and markup[offset] != "<":
            continue
        if pending and (repaired := shifted_fences.get(pending[-1])):
            opener = pending[-1]
            repaired = _advance_fence_pair(repaired, offset, fence_successors, following_pair)
            if repaired is None:
                shifted_fences.pop(opener)
            else:
                shifted_fences[opener] = repaired
            if repaired is not None and repaired[0] < offset < repaired[1]:
                # A visible close with a stronger prompt boundary can end a
                # complete host fence followed by an unfinished user example.
                if (
                    span is not None
                    or opener in attached_closes
                    or not boundary["close"]
                    or not _starts_line(text, offset)
                    or not _NAMESPACED_COMMAND.match(text, stop)
                    or not (
                        _at_text_block_end(text, block_breaks, stop)
                        or (opener not in separated_closes and _FRAME_SEPARATOR.match(text, stop))
                    )
                ):
                    continue
        if boundary["open"]:
            if not _starts_line(text, offset):
                continue
            block = bisect_left(block_breaks, offset)
            if span is not None and block:
                block_start = block_breaks[block - 1] + 1
                block_end = block_breaks[block] if block < len(block_breaks) else len(text)
                if block not in block_content_starts:
                    whitespace = _WHITESPACE.match(text, block_start, block_end)
                    assert whitespace is not None
                    block_content_starts[block] = whitespace.end()
                if (
                    span.start < block_start
                    and (span.start == unclosed_fence or span.end <= block_end)
                    and block_content_starts[block] == offset
                ):
                    native_blocks[offset] = block
                    span = None
            if span is None:
                opens.setdefault(tag, []).append(offset)
            continue
        if not pending:
            continue
        opener = pending[-1]
        if (native_block := native_blocks.pop(opener, None)) is not None:
            block_end = block_breaks[native_block] if native_block < len(block_breaks) else len(text)
            if stop <= block_end and _WHITESPACE.fullmatch(text, stop, block_end):
                block_start = block_breaks[native_block - 1] + 1
                block_starts.add(block_start)
                if _starts_line(text, offset):
                    wrapper_ends[text.rfind("\n", block_start, offset) + 1] = offset
                pending.pop()
                candidates.pop(opener, None)
                attached_closes.discard(opener)
                continue
        if span is None:
            pending.pop()
            candidates.pop(opener, None)
            attached_closes.discard(opener)
            shifted_fences.pop(opener, None)
            continue
        if opener in attached_closes or opener >= span.start or not _LINE_BREAK.match(text, stop):
            continue
        line = text.rfind("\n", span.start, offset) + 1
        native_close = _at_text_block_end(text, block_breaks, stop)
        separate = native_close or _FRAME_SEPARATOR.match(text, stop) is not None
        shifted = _shifted_fence(text, span, stop, next_fence, fence_lines, tag, native_close, recover_tail)
        if shifted is None and span.start == unclosed_fence:
            following = following_pair(stop)
            if following is not None and text[following[0]] != text[span.start]:
                shifted = following
        prompt_boundary = separate or (shifted is not None and _NAMESPACED_COMMAND.match(text, stop) is not None)
        if _starts_line(text, offset):
            if opener in separated_closes or (span.start != unclosed_fence and not prompt_boundary):
                continue
            if span.start != unclosed_fence and span.closer not in next_fence and shifted is None:
                continue
            candidates[opener] = (line, offset)
            if shifted is not None:
                shifted_fences[opener] = shifted
            if separate:
                whitespace = _WHITESPACE.match(text, stop)
                assert whitespace is not None
                if not _HOST_WRAPPER_OPEN.match(text, whitespace.end()):
                    separated_closes.add(opener)
        else:
            run = _FENCE.fullmatch(text, line, stop)
            if (
                run
                and run[1][0] == text[span.start]
                and not text.startswith(run[1] + run[1][0], span.start)
                and run[2].strip().lower() == boundary[0].lower()
            ):
                candidates[opener] = (line, offset)
                if separate:
                    attached_closes.add(opener)
                if prompt_boundary and shifted is not None:
                    shifted_fences[opener] = shifted
            elif shifted is not None and prompt_boundary:
                candidates[opener] = (line, offset)
                shifted_fences[opener] = shifted
    wrapper_ends.update(candidates.values())
    return wrapper_ends, block_starts


def _advance_fence_pair(
    pair: tuple[int, int] | None,
    offset: int,
    successors: dict[int, tuple[int, int] | None],
    following_pair: Callable[[int], tuple[int, int] | None],
) -> tuple[int, int] | None:
    expired: list[int] = []
    while pair is not None and pair[1] <= offset:
        end = pair[1]
        expired.append(end)
        if end not in successors:
            successors[end] = following_pair(end)
        pair = successors[end]
    # Boundaries move forward, so later wrappers can skip expired pairs.
    for end in expired:
        successors[end] = pair
    return pair


def _shifted_fence(
    text: str,
    host: _CodeSpan,
    stop: int,
    following: dict[int, int],
    lines: dict[int, _FenceLine | None],
    tag: str,
    native_close: bool,
    recover_tail: Callable[[int], bool],
) -> tuple[int, int] | None:
    # A fence crossing the wrapper can absorb a typed opener or close at a bare opener.
    interior = following.get(host.start)
    if interior is not None and stop < interior < host.closer:
        opening = _fence_details(text, interior, lines)
        if (
            opening
            and not opening.empty
            and opening.opens
            and opening.width <= host.end - host.closer
            and (
                opening.wrapper_close != tag
                or native_close
                or not (_FRAME_SEPARATOR.match(text, opening.end) or _NAMESPACED_COMMAND.match(text, opening.end))
            )
        ):
            return interior, host.closer

    later = _paired_fence_end(text, host.closer, following, lines)
    if later is not None and recover_tail(later):
        return host.closer, later
    return None


def _paired_fence_end(
    text: str, start: int, following: dict[int, int], lines: dict[int, _FenceLine | None]
) -> int | None:
    close = following.get(start)
    if close is not None:
        opening = _fence_details(text, start, lines)
        closing = _fence_details(text, close, lines)
        if opening and opening.opens and closing and closing.empty and closing.width >= opening.width:
            return close
    return None


def _complete_fence_tail(
    text: str,
    later: int,
    following: dict[int, int],
    lines: dict[int, _FenceLine | None],
    tails: dict[int, bool],
    span_at: Callable[[int], _CodeSpan | None],
) -> bool:
    checked: list[int] = []
    while later not in tails:
        checked.append(later)
        opening = following.get(later)
        if opening is None:
            complete = True
            break
        owner = span_at(opening)
        close = _paired_fence_end(text, opening, following, lines)
        if close is None:
            complete = False
            break
        if owner is not None and owner.start < opening < owner.closer:
            run = _fence_details(text, opening, lines)
            if close != owner.closer or run is None or run.empty:
                complete = False
                break
        later = close
    else:
        complete = tails[later]
    tails.update(dict.fromkeys(checked, complete))
    return complete


def _containing_span(offset: int, starts: list[int], spans: list[_CodeSpan]) -> _CodeSpan | None:
    index = bisect_right(starts, offset) - 1
    if index >= 0 and offset < spans[index].end:
        return spans[index]
    return None


def _at_text_block_end(text: str, breaks: Sequence[int], offset: int) -> bool:
    index = bisect_left(breaks, offset)
    return index < len(breaks) and _WHITESPACE.fullmatch(text, offset, breaks[index]) is not None


def _mask_spans(text: str, spans: list[_CodeSpan]) -> str:
    pieces: list[str] = []
    end = 0
    for span in spans:
        pieces.extend((text[end : span.start], "\0" * (span.end - span.start)))
        end = span.end
    pieces.append(text[end:])
    return "".join(pieces)


def _inline_spans(text: str) -> tuple[list[_CodeSpan], dict[int, _CodeSpan]]:
    ticks = list(re.finditer("`+", text))
    next_run: dict[int, tuple[int, int]] = {}
    pairs: dict[int, _CodeSpan] = {}
    next_start = len(text)
    for tick in reversed(ticks):
        start, stop = tick.span()
        if _INLINE_CODE_BREAK.search(text, stop, next_start):
            next_run.clear()
        next_start = start
        opening = start + _escaped(text, start)
        if (closer := next_run.get(stop - opening)) is not None:
            pairs[start] = _CodeSpan(opening, *closer)
        next_run[stop - start] = (start, stop)

    spans = []
    end = 0
    for tick in ticks:
        if tick.start() >= end and (span := pairs.get(tick.start())) is not None:
            spans.append(span)
            end = span.end
    return spans, pairs


def _markup_without_comments(
    text: str,
    markup: str,
    inline: list[_CodeSpan],
    quote_block: Callable[[int], int | None],
    block_breaks: Sequence[int],
) -> str:
    if "<!--" not in markup:
        return markup
    comments: list[_CodeSpan] = []
    starts = [span.start for span in inline]
    wrapper_ends = [
        match
        for match in _HOST_WRAPPER_CLOSE.finditer(markup)
        if not _quoted_or_escaped_tag(text, *match.span())
        and (quote_block(match.start()) is None or _ends_quoted_payload(text, *match.span()))
    ]
    wrapper_offsets = [match.start() for match in wrapper_ends]
    ends_by_tag: dict[str, list[int]] = {}
    for match in wrapper_ends:
        ends_by_tag.setdefault(match[1].lower(), []).append(match.start())
    opens_by_tag: dict[str, list[int]] = {}
    for match in _HOST_WRAPPER_OPEN.finditer(markup):
        opens_by_tag.setdefault(match[1].lower(), []).append(match.start())

    def close_follows(tag: str, offset: int, previous_end: int | None = None) -> bool:
        ends = ends_by_tag[tag]
        following = bisect_left(ends, offset)
        if following == len(ends):
            return False
        if previous_end is not None and _at_text_block_end(text, block_breaks, previous_end):
            return False
        start = ends[following]
        if _WHITESPACE.fullmatch(text, offset, start) is not None:
            return True
        if previous_end is None:
            return False
        stop = start + len(tag) + 3
        opens = opens_by_tag.get(tag, ())
        if bisect_left(opens, offset) != bisect_left(opens, start):
            return False
        # A framed close can follow a host tail after the comment. A new
        # same-tag opener or a preceding native block end makes it independent.
        return (
            _at_text_block_end(text, block_breaks, stop)
            and bisect_left(block_breaks, previous_end) == bisect_left(block_breaks, stop)
        ) or (_FRAME_SEPARATOR.match(text, stop) is not None and _NAMESPACED_COMMAND.match(text, stop) is not None)

    opening = None
    opening_quote = None
    inline_opener = False
    restart: tuple[int, re.Match[str]] | None = None
    for marker in _HTML_COMMENT_MARKER.finditer(text):
        offset = marker.start()
        if _escaped(text, offset):
            continue
        quote = quote_block(offset)
        if opening is not None and opening_quote is not None and opening_quote != quote:
            opening = None
        if marker[0] == "<!--":
            if markup[offset] != "<":
                continue
            previous = bisect_left(wrapper_offsets, offset) - 1
            if opening is None:
                opening = offset
                opening_quote = quote
                inline_opener = not _starts_line(text, offset) and _LINE_BREAK.match(text, marker.end()) is not None
                restart = None
            elif (
                inline_opener
                and restart is None
                and _starts_line(text, offset)
                and opening_quote == quote
                and previous >= 0
                and wrapper_offsets[previous] > opening
                and quote_block(wrapper_offsets[previous]) is None
                and _LINE_BREAK.match(text, wrapper_ends[previous].end())
            ):
                restart = offset, wrapper_ends[previous]
        elif opening is not None:
            if opening_quote != quote:
                if markup[offset] == "-":
                    # The quote marker can be literal content inside a host comment.
                    previous = bisect_left(wrapper_offsets, offset) - 1
                    if (
                        _starts_line(text, opening)
                        or previous < 0
                        or wrapper_offsets[previous] < opening
                        or close_follows(wrapper_ends[previous][1].lower(), marker.end())
                    ):
                        comments.append(_CodeSpan(opening, offset, marker.end()))
                    opening = None
                continue
            if markup[offset] != "-":
                index = bisect_right(starts, offset) - 1
                if index < 0 or offset >= inline[index].end or inline[index].start <= opening:
                    continue
                # Markdown inside an HTML comment can hide its terminator.
                # If the span starts after a wrapper close, require a later
                # close of that wrapper before crossing the earlier boundary.
                previous = bisect_left(wrapper_offsets, inline[index].start) - 1
                if previous >= 0 and wrapper_offsets[previous] > opening:
                    tag = wrapper_ends[previous][1].lower()
                    if bisect_left(ends_by_tag[tag], inline[index].end) == len(ends_by_tag[tag]):
                        continue
            if restart is not None:
                restart_at, previous_close = restart
                if not close_follows(previous_close[1].lower(), marker.end(), previous_close.end()):
                    opening = restart_at
            comments.append(_CodeSpan(opening, offset, marker.end()))
            opening = None
    return _mask_spans(markup, comments) if comments else markup


def _inline_wrapper_breaks(text: str, inline: list[_CodeSpan], pairs: dict[int, _CodeSpan]) -> list[_CodeSpan]:
    """Find attributed wrapper lines where a code span crosses only the opener."""
    starts = [span.start for span in inline]
    opens: dict[str, list[re.Match[str]]] = {}
    breaks = []
    for boundary in _FRAMED_WRAPPER.finditer(text):
        if boundary[1]:
            opens.setdefault(boundary[1].lower(), []).append(boundary)
            continue
        if not (pending := opens.get(boundary[3].lower())):
            continue
        opener = pending.pop()
        start = opener.start()
        index = bisect_left(starts, start) - 1
        if not opener[2] or index < 0 or not opener.end() < inline[index].end <= boundary.start():
            continue
        close_index = bisect_right(starts, boundary.start()) - 1
        alternate = pairs.get(inline[index].closer)
        if boundary.start() >= inline[close_index].end and alternate and alternate.end <= boundary.start():
            following = bisect_left(starts, alternate.closer)
            if following == len(starts) or starts[following] != alternate.closer:
                breaks.append(_CodeSpan(start - 1, start - 1, start))
    return sorted(breaks)


class _CodeRegions:
    def __init__(self, text: str, block_breaks: Sequence[int] = ()):
        self.quoted_lines = [line.span() for line in _QUOTE_LINE.finditer(text)]
        self.quote_starts = [start for start, _ in self.quoted_lines]
        self.quote_blocks: list[int] = []
        self.quoted_closes: dict[str, set[int]] = {}
        previous_end = -1
        block = 0
        for start, end in self.quoted_lines:
            if start != previous_end + 1:
                block = start
            self.quote_blocks.append(block)
            previous_end = end
        fences, self.next_fence, self.attached, self.unclosed_fence = _fence_spans(text)
        self.fence_lines: dict[int, _FenceLine | None] = {}
        self.fence_gaps: dict[int, bool] = {}
        # Inline spans stop at separate transcript text blocks. Fenced code and
        # host wrappers can still span blocks.
        block_spans = [_CodeSpan(offset, offset, offset + 1) for offset in block_breaks]
        for recover in (True, False):
            fence_mask = _mask_spans(text, fences)
            inline_mask = _mask_spans(fence_mask, block_spans)
            inline, self.inline_pairs = _inline_spans(inline_mask)
            if not recover or not (fences or self.unclosed_fence is not None):
                break
            markup = _markup_without_comments(
                text, _mask_spans(fence_mask, inline), inline, self.quote_block, block_breaks
            )
            ends, starts = _wrapper_fence_boundaries(
                text, markup, fences, self.next_fence, self.unclosed_fence, block_breaks, self.fence_lines
            )
            if not (ends or starts):
                break
            fences, self.next_fence, self.attached, self.unclosed_fence = _fence_spans(text, ends, starts)
        if inline and (breaks := _inline_wrapper_breaks(fence_mask, inline, self.inline_pairs)):
            inline, self.inline_pairs = _inline_spans(_mask_spans(inline_mask, breaks))
        self.mask = _mask_spans(fence_mask, inline)
        self.markup = _markup_without_comments(text, self.mask, inline, self.quote_block, block_breaks)
        self.inline_quotations = [
            match.span() for match in _INLINE_QUOTATION.finditer(self.markup) if match["quotation"] is not None
        ]
        self.spans = sorted(fences + inline)
        self.starts = [span.start for span in self.spans]
        self.fences = {span.start for span in fences}
        self.fence_tails: dict[int, bool] = {}
        self.recovered_fences: dict[int, tuple[list[int], list[int]]] = {}
        self.block_breaks = block_breaks
        self.blank_lines = [line.start() for line in _BLANK_LINE.finditer(text)]

    def containing(self, offset: int) -> _CodeSpan | None:
        return _containing_span(offset, self.starts, self.spans)

    def quote_block(self, start: int) -> int | None:
        quote = bisect_right(self.quote_starts, start) - 1
        return self.quote_blocks[quote] if quote >= 0 and start < self.quoted_lines[quote][1] else None

    def quoted_wrapper_closes(self, text: str, tag: str) -> set[int]:
        if tag not in self.quoted_closes:
            closes: set[int] = set()
            depth = 0
            block = -1
            if self.quoted_lines:
                for boundary in _WRAPPER_BOUNDARY[tag].finditer(self.markup):
                    start = boundary.start()
                    current = self.quote_block(start)
                    if current is None or self.literal_tag(text, *boundary.span()):
                        continue
                    if current != block:
                        block, depth = current, 0
                    if not boundary[0].startswith("</"):
                        depth += 1
                    elif depth:
                        depth -= 1
                        closes.add(start)
            self.quoted_closes[tag] = closes
        return self.quoted_closes[tag]

    def literal_tag(self, text: str, start: int, end: int) -> bool:
        quotation = bisect_right(self.inline_quotations, (start, end)) - 1
        if quotation >= 0 and end < self.inline_quotations[quotation][1]:
            return True
        if _quoted_or_escaped_tag(text, start, end) or (self.markup[start] != "<" and self.mask[start] == "<"):
            return True
        tick = start
        while tick and text[tick - 1] == "`":
            tick -= 1
        if tick == start:
            return False
        if _escaped(text, tick) and text.startswith(r"\`", end):
            return True
        # A stray earlier tick can absorb the opener of a quoted tag.
        pair = self.inline_pairs.get(tick)
        if pair is None:
            return False
        opener = _HOST_WRAPPER_OPEN.fullmatch(text, start, end)
        if pair.closer == end:
            payload = self.containing(end)
            if opener is not None and payload is not None and payload.start == end:
                closer = f"</{opener[1].lower()}>"
                close_end = payload.end + len(closer)
                if text[payload.end : close_end].lower() == closer and not text.startswith("`", close_end):
                    return False
            return True
        if opener is None:
            return False
        if len(opener[0]) > len(opener[1]) + 2:
            left = self.containing(tick)
            right = self.containing(pair.closer)
            if left and left.closer == tick and right and right.start == pair.closer:
                return False
        closer = f"</{opener[1].lower()}>"
        closing = pair.closer - len(closer)
        return closing >= end and text[closing : pair.closer].lower() == closer and "\n" not in text[end:closing]

    def at_block_end(self, text: str, offset: int) -> bool:
        return _at_text_block_end(text, self.block_breaks, offset)

    def has_blank_line(self, start: int, end: int) -> bool:
        index = bisect_left(self.blank_lines, start)
        return index < len(self.blank_lines) and self.blank_lines[index] < end

    def interior_fence(self, span: _CodeSpan, boundary: int) -> int | None:
        run = self.next_fence.get(span.start)
        return run if run is not None and boundary < run < span.closer else None

    def prompt_recovery(self, text: str, span: _CodeSpan, boundary: int, *, truncated: bool) -> bool:
        if boundary >= span.closer:
            return False
        if span.start not in self.fences:
            alternative = self.inline_pairs.get(span.closer)
            return bool(
                alternative is not None
                and (not _escaped(text, alternative.closer) or "\n" not in text[alternative.start : alternative.closer])
                and self.containing(alternative.closer) is None
                and bool(prompt := text[boundary : span.closer].strip())
                and "\n" not in prompt
            )
        # Try the delimiter pairing after the prospective wrapper close.
        # The original scan can have paired a host opener with a user fence.
        interior = self.interior_fence(span, boundary)
        if interior is not None:
            # In a cut record this can be a complete host fence with a
            # quoted delimiter and a sample info string.
            if truncated:
                return False
            candidate = _fence_details(text, interior, self.fence_lines)
            return bool(
                candidate
                and not candidate.empty
                and candidate.opens
                and candidate.width <= span.end - span.closer
                and not _WHITESPACE.fullmatch(text, boundary, interior)
                and self.has_blank_line(boundary, interior)
            )
        later = self.next_fence.get(span.closer)
        if later is None:
            return False
        fence = _fence_details(text, later, self.fence_lines)
        if not fence or fence.width < span.end - span.closer or not fence.empty:
            return False
        if span.end not in self.fence_gaps:
            self.fence_gaps[span.end] = _WHITESPACE.fullmatch(text, span.end, later) is not None
        if self.fence_gaps[span.end]:
            return False
        if (truncated or not _FRAME_SEPARATOR.match(text, boundary)) and _WHITESPACE.fullmatch(
            text, boundary, span.closer
        ):
            return False
        covered = self.containing(later)
        if covered is None:
            return True
        if covered.start != later:
            return False
        return _complete_fence_tail(text, later, self.next_fence, self.fence_lines, self.fence_tails, self.containing)

    def recovered_code_contains(self, span: _CodeSpan, boundary: int, offset: int) -> bool:
        """Check a competing close against the alternate delimiter alignment."""
        if span.start not in self.fences:
            pair = self.inline_pairs.get(span.closer)
            return pair is not None and pair.start < offset < pair.end
        if self.interior_fence(span, boundary) is not None:
            return offset < span.end
        if span.closer not in self.recovered_fences:
            starts, ends = [], []
            opening = span.closer
            while (closing := self.next_fence.get(opening)) is not None:
                starts.append(opening)
                ends.append(closing)
                if self.containing(closing) is None or (following := self.next_fence.get(closing)) is None:
                    break
                opening = following
            self.recovered_fences[span.closer] = starts, ends
        starts, ends = self.recovered_fences[span.closer]
        index = bisect_right(starts, offset) - 1
        return index >= 0 and offset < ends[index]


def _quoted_pair(before: str, after: str) -> bool:
    return bool(after) and _QUOTATION_MARKS.get(before) == after


def _quoted_or_escaped_tag(text: str, start: int, end: int) -> bool:
    before = text[start - 1 : start]
    after = text[end : end + 1]
    return (
        _escaped(text, start)
        or (before, after) == ("(", ")")
        or (before == after and before in ("*", "_"))
        or _quoted_pair(before, after)
    )


def _wrapper_closes(text: str, code: _CodeRegions, tag: str) -> tuple[dict[int, int], dict[int, int]]:
    opens: list[int] = []
    closes: dict[int, int] = {}
    endings: dict[int, int] = {}
    for boundary in _WRAPPER_BOUNDARY[tag].finditer(code.mask):
        start, end = boundary.span()
        if code.literal_tag(text, start, end):
            continue
        quoted = code.quote_block(start) is not None
        if boundary[0].startswith("</"):
            if quoted and (
                not opens
                or start in code.quoted_wrapper_closes(text, tag)
                or code.quote_block(opens[-1]) is not None
                or not _ends_quoted_payload(text, start, end)
            ):
                if opens and code.quote_block(opens[-1]) is not None:
                    opens.pop()
                continue
            owner = opens.pop() if opens else None
            if owner is not None and _quoted_pair(text[owner - 1 : owner], text[end : end + 1]):
                continue
            endings[end] = owner if owner is not None else -1
            if owner is not None:
                closes[owner] = end
        elif not quoted or (len(boundary[0]) > len(tag) + 2 and _ends_quoted_payload(text, start, end)):
            opens.append(start)
    return closes, endings


def _ends_quoted_payload(text: str, start: int, end: int) -> bool:
    return text[start - 1 : start] not in ("", ">", " ", "\t") and _LINE_BREAK.match(text, end) is not None


def _starts_line(text: str, start: int) -> bool:
    prefix = text[max(0, start - 4) : start]
    indent = prefix.rsplit("\n", 1)[-1]
    return len(indent) <= 3 and not indent.strip(" ")


def _fence_line(text: str, start: int) -> re.Match[str] | None:
    line_end = text.find("\n", start)
    return _FENCE.fullmatch(text, start, len(text) if line_end < 0 else line_end)


def _fence_details(text: str, start: int, cache: dict[int, _FenceLine | None]) -> _FenceLine | None:
    if start not in cache:
        match = _fence_line(text, start)
        if match is None:
            cache[start] = None
        else:
            run, tail = match.groups()
            stripped = tail.strip()
            close = _HOST_WRAPPER_CLOSE.fullmatch(stripped)
            cache[start] = _FenceLine(
                len(run), not stripped, _can_open_fence(run, tail), close[1].lower() if close else None, match.end()
            )
    return cache[start]


def _ends_attached_fence(
    text: str, code: _CodeRegions, attachment: tuple[int, _CodeSpan], stop: int, *, truncated: bool
) -> bool:
    run_start, fence = attachment
    if fence.closer == len(text):
        return True
    if fence.closer == fence.end:
        return _WHITESPACE.fullmatch(text, stop, fence.closer) is not None and not _WRAPPER_BOUNDARY[
            _CONDUCTOR_TAG
        ].match(text, fence.closer)
    if code.prompt_recovery(text, fence, stop, truncated=truncated):
        return True
    # An independent opener after the attached marker can account for the
    # ordinary closing run. The wrapper tag then lies outside both fences.
    later = code.next_fence.get(run_start)
    if later is None or later >= fence.closer:
        return False
    match = _fence_details(text, later, code.fence_lines)
    return bool(
        match
        and not match.empty
        and match.wrapper_close != _CONDUCTOR_TAG
        and match.opens
        and match.width <= fence.end - fence.closer
    )


def _conductor_end(text: str, code: _CodeRegions, start: int, *, truncated: bool) -> int | None:
    """Prefer line-framed closes and use compact closes for older records."""
    depth = 1
    legacy = None
    next_opener = None
    recovered = None
    recovery_span = None
    after_recovered = None
    checked_span = None
    standalone_legacy = None
    compact_close = None
    pending = 0
    pending_line = -1
    framed = _LINE_BREAK.match(text, start) is not None
    for boundary in _WRAPPER_BOUNDARY[_CONDUCTOR_TAG].finditer(text, start):
        offset, stop = boundary.span()
        if code.literal_tag(text, offset, stop):
            continue
        closer = boundary[0].startswith("</")
        if code.quote_block(offset) is not None and (
            not closer
            or offset in code.quoted_wrapper_closes(text, _CONDUCTOR_TAG)
            or not _ends_quoted_payload(text, offset, stop)
        ):
            continue
        if 0 <= pending_line <= offset:
            pending = 0
            pending_line = -1
        line_close = closer and _starts_line(text, offset)
        standalone = line_close and _LINE_BREAK.match(text, stop) is not None
        if not closer and offset == after_recovered and boundary[0].lower() == _CONDUCTOR_OPEN:
            return recovered
        span = code.containing(offset)
        attachment = code.attached.get(offset)
        if (span is not None or attachment) and not (
            attachment and _ends_attached_fence(text, code, attachment, stop, truncated=truncated)
        ):
            if recovered is None and depth == 1 and standalone and span is not None and span != checked_span:
                checked_span = span
                adjacent = _adjacent_frame_start(text, stop)
                if code.prompt_recovery(text, span, stop, truncated=truncated and adjacent is None):
                    recovered = stop
                    recovery_span = span
                    after_recovered = adjacent
            continue

        if not closer:
            if legacy is not None and (not framed or offset == next_opener):
                return legacy
            if boundary[0].lower() == _CONDUCTOR_OPEN and _prose_tag(text, offset, stop, at_line_end=True):
                if pending_line < 0:
                    line_end = text.find("\n", stop)
                    pending_line = len(text) if line_end < 0 else line_end
                pending += 1
            else:
                if offset == next_opener:
                    legacy = next_opener = None
                depth += 1
            continue

        if pending:
            pending -= 1
            if not framed and legacy is None:
                if _LINE_BREAK.match(text, stop):
                    legacy = stop
                elif compact_close is None and not _prose_tag(text, offset, stop):
                    # The opener may be a bare example. Use this close only if
                    # we find no outer close after it.
                    compact_close = stop
            continue
        if depth > 1:
            depth -= 1
            continue
        if standalone or attachment:
            separator = _FRAME_SEPARATOR.match(text, stop)
            if recovered is not None and recovery_span is not None:
                recovered_separator = _FRAME_SEPARATOR.match(text, recovered)
                if (not separator or recovered_separator) and code.recovered_code_contains(
                    recovery_span, recovered, offset
                ):
                    return recovered
                if not separator and recovered_separator and code.interior_fence(recovery_span, recovered) is None:
                    return recovered
            if legacy is not None and (not framed or _FRAME_SEPARATOR.match(text, legacy)) and not separator:
                return legacy
            if framed and standalone and not separator and not attachment:
                if _adjacent_frame_start(text, stop, require_blank=False) is not None:
                    return stop
                if code.at_block_end(text, stop):
                    # The next text block can quote the same delimiter.
                    return stop
                if standalone_legacy is None:
                    standalone_legacy = stop
                continue
            return stop
        elif not framed and not _prose_tag(text, offset, stop):
            return stop
        separator = _FRAME_SEPARATOR.match(text, stop)
        if legacy is not None and not (framed and separator and next_opener is None):
            continue
        if framed:
            attached_text = text[stop : stop + 1] in (" ", "\t") and text[offset - 1] not in " \t*_`([{\"'"
            if not (line_close or _LINE_BREAK.match(text, stop) or attached_text):
                continue
        elif not standalone and text[stop : stop + 1] not in (" ", "\t"):
            continue
        legacy = stop
        next_opener = _adjacent_frame_start(text, stop, require_blank=False)
    return recovered or standalone_legacy or legacy or compact_close


def _prose_tag(text: str, start: int, stop: int, *, at_line_end: bool = False) -> bool:
    if text[start - 1 : start] not in (" ", "\t"):
        return False
    if _LINE_BREAK.match(text, stop):
        return at_line_end and not _starts_line(text, start)
    return text[stop : stop + 1] in (" ", "\t", ",", ".", ":", ";", "!", "?")


def _covered_preamble_end(text: str, code: _CodeRegions, end: int, *, truncated: bool) -> int | None:
    while True:
        whitespace = _WHITESPACE.match(text, end)
        assert whitespace is not None
        opener = _HOST_WRAPPER_OPEN.match(text, whitespace.end())
        if not opener or opener[1].lower() != _CONDUCTOR_TAG:
            return end
        span = code.containing(opener.start())
        if span is None or span.start >= end:
            return end
        close = _reparse_covered_wrappers(text, end, span.end, code.block_breaks, truncated=truncated)
        if close is None or close == end:
            return close
        end = close


def _adjacent_frame_start(text: str, close: int, *, require_blank: bool = True) -> int | None:
    separator = (_FRAME_SEPARATOR if require_blank else _LINE_BREAK).match(text, close)
    if separator is None:
        return None
    whitespace = _WHITESPACE.match(text, separator.end())
    assert whitespace is not None
    start = whitespace.end()
    end = start + len(_CONDUCTOR_OPEN)
    if text[start:end].lower() == _CONDUCTOR_OPEN and _LINE_BREAK.match(text, end):
        return start
    return None


def _reparse_covered_wrappers(
    text: str, end: int, covered_end: int, block_breaks: Sequence[int], *, truncated: bool
) -> int | None:
    # Reparse the adjacent wrappers whose openers were hidden by the old
    # alignment. A window can cut a wrapper or its code example in half.
    # Grow it geometrically until there is enough context to verify a close.
    limit = covered_end
    while True:
        newline = text.find("\n", limit)
        limit = len(text) if newline < 0 else newline + 1
        section = text[end:limit]
        local_code = _CodeRegions(section, _slice_breaks(block_breaks, end, limit))
        position = 0
        while position < covered_end - end:
            whitespace = _WHITESPACE.match(section, position)
            assert whitespace is not None
            opener = _HOST_WRAPPER_OPEN.match(section, whitespace.end())
            if not opener or opener[1].lower() != _CONDUCTOR_TAG or end + opener.start() >= covered_end:
                return end + position
            close = _conductor_end(section, local_code, opener.end(), truncated=truncated)
            # An adjacent frame gives the lexer a restart point. Looking for a
            # matching fence across later frames would repeatedly scan them.
            if close is None or (
                limit < len(text)
                and local_code.unclosed_fence is not None
                and local_code.unclosed_fence < close
                and _adjacent_frame_start(text, end + close) is None
            ):
                if limit == len(text):
                    return None if truncated else end + position
                break
            position = close
        else:
            return end + position
        limit = min(len(text), end + (limit - end) * 2)


def _slice_breaks(breaks: Sequence[int], start: int, stop: int) -> list[int]:
    return [offset - start for offset in breaks[bisect_left(breaks, start) : bisect_left(breaks, stop)]]


def _prompt_ranges(
    text: str, block_breaks: Sequence[int] = (), *, truncated: bool = False, conductor: bool = True
) -> list[tuple[int, int]]:
    """Identify the spans to keep before formatting them as text or blocks."""
    if "<" not in text:
        return [(0, len(text))]
    code = _CodeRegions(text, block_breaks)
    ranges: list[tuple[int, int]] = []
    end = 0
    conductor_end = 0
    saw_prompt_text = False
    wrappers: dict[str, tuple[dict[int, int], list[int], dict[int, int]]] = {}
    position = 0
    while (opener := _HOST_WRAPPER_OPEN.search(code.mask, position)) is not None:
        position = opener.end()
        tag = opener[1].lower()
        if code.literal_tag(text, *opener.span()):
            continue
        if not saw_prompt_text and _WHITESPACE.fullmatch(text, end, opener.start()) is None:
            saw_prompt_text = True
        if conductor_end and saw_prompt_text:
            break
        # After ordinary text, later Conductor openers are user content.
        if tag == _CONDUCTOR_TAG and (not conductor or saw_prompt_text):
            continue
        if tag == _CONDUCTOR_TAG:
            close = _conductor_end(text, code, opener.end(), truncated=truncated)
            if close is not None:
                close = _covered_preamble_end(text, code, close, truncated=truncated)
        else:
            if tag not in wrappers:
                balanced, owners = _wrapper_closes(text, code, tag)
                wrappers[tag] = balanced, list(owners), owners
            balanced, endings, owners = wrappers[tag]
            close = balanced.get(opener.start())
            if code.unclosed_fence is not None and end <= code.unclosed_fence < opener.start():
                continue
            if (
                close is None
                and code.quote_block(opener.start()) is None
                and (
                    not saw_prompt_text
                    or _starts_line(text, opener.start())
                    or not text[opener.end() : opener.end() + 1].isspace()
                )
            ):
                # Legacy output can quote a bare opener inside its payload.
                index = bisect_right(endings, opener.end())
                if index < len(endings):
                    ending = endings[index]
                    owner = owners[ending]
                    if owner < 0 or (
                        text[owner : owner + len(tag) + 2].lower() == f"<{tag}>"
                        and _prose_tag(text, owner, owner + len(tag) + 2)
                        and not code.has_blank_line(opener.end(), owner)
                    ):
                        close = ending
            if (
                close is not None
                and code.unclosed_fence is not None
                and opener.start() <= code.unclosed_fence < close
                and saw_prompt_text
                and not code.at_block_end(text, close)
            ):
                close = None
        if close is None:
            if tag == _CONDUCTOR_TAG and truncated:
                return []
            saw_prompt_text = True
            continue
        if tag == _CONDUCTOR_TAG:
            conductor_end = close
        else:
            ranges.append((end, opener.start()))
        end = position = close
    if conductor_end:
        return [
            (start + conductor_end, stop + conductor_end)
            for start, stop in _prompt_ranges(
                text[conductor_end:], _slice_breaks(block_breaks, conductor_end, len(text)), conductor=False
            )
        ]
    ranges.append((end, len(text)))
    return ranges


def _join_blocks(blocks: list[str]) -> tuple[str, list[int]]:
    breaks = []
    offset = 0
    for block in blocks[:-1]:
        offset += len(block)
        breaks.append(offset)
        offset += 1
    return "\n".join(blocks), breaks


def strip_host_wrappers(
    text: str | list[str],
    *,
    user_prompt: bool = True,
    truncated: bool = False,
    ignore_incomplete_local_output: bool = False,
) -> str:
    """Remove host blocks from a string or join and clean separate text blocks."""
    text, breaks = _join_blocks(text) if isinstance(text, list) else (text, [])
    if not user_prompt:
        return _DISPLAY_WRAPPER_BLOCK.sub("", text)
    ranges = _prompt_ranges(text, breaks, truncated=truncated)
    if ignore_incomplete_local_output:
        leading = _WHITESPACE.match(text)
        assert leading is not None
        opener = _HOST_WRAPPER_OPEN.match(text, leading.end())
        first_kept = leading.end()
        for start, end in ranges:
            whitespace = _WHITESPACE.match(text, start, end)
            assert whitespace is not None
            if whitespace.end() < end:
                first_kept = whitespace.end()
                break
        remaining = _HOST_WRAPPER_OPEN.match(text, first_kept)
        if (
            remaining is not None
            and remaining[1].lower().startswith("local-command-")
            and (
                first_kept == leading.end()
                or opener is not None
                and opener[1].lower() == "system-reminder"
                and len(remaining[0]) > len(remaining[1]) + 2
            )
        ):
            next_block = bisect_right(breaks, first_kept)
            if next_block == len(breaks):
                return ""
            command_start = breaks[next_block] + 1
            command_end = breaks[next_block + 1] if next_block + 1 < len(breaks) else len(text)
            if not _COMMAND_RECORD.match(text, command_start, command_end):
                return ""
            ranges = [(max(start, command_start), end) for start, end in ranges if end > command_start]
    return " ".join(text[start:end] for start, end in ranges)


def strip_host_wrappers_from_blocks(blocks: list[str]) -> list[str]:
    """Clean a full user prompt while preserving its original text blocks."""
    text, breaks = _join_blocks(blocks)
    ranges = _prompt_ranges(text, breaks)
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
        return [
            ToolCall(
                name,
                payload.get("arguments", payload.get("input", {})),
                as_str(payload.get("call_id")),
            )
        ]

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
        else (
            Path(os.environ.get("CODEX_HOME") or home / ".codex") / "sessions",
            home / ".agents" / "sessions",
        )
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
    for _, _, path in discover(
        prefixes,
        time.time() - int(days) * 86400,
        platform=cast(DiscoveryPlatform, platform),
    ):
        print(path)


if __name__ == "__main__":
    main()
