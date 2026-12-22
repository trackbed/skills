#!/usr/bin/env python3
# Adapted from EveryInc compound-engineering-plugin, ce-sessions/scripts/extract-skeleton.py.
# Upstream repository: https://github.com/EveryInc/compound-engineering-plugin
# Upstream commit reviewed: 6f9ab03a031c054a8046659926251fb6c149269f
# License: MIT, Copyright (c) 2025 Every.
# Full notice: ../../../scripts/lib/EveryInc-LICENSE
#
"""Build a local event outline from a Claude Code, Codex, or Cursor JSONL session file.

Usage:
  cat <session.jsonl> | python3 extract-skeleton.py
  cat <session.jsonl> | python3 extract-skeleton.py --output PATH

Auto-detects platform (Claude Code, Codex, or Cursor) from the JSONL structure.
Extracts:
  - User messages (text only, no tool results)
  - Assistant text (no thinking/reasoning blocks)
  - Collapsed tool call summaries (consecutive same-tool calls grouped)

Consecutive tool calls of the same type are collapsed:
  3+ Read calls -> "[tools] 3x Read (file1, file2, +1 more) -> all ok"
Codex call/result pairs are deduplicated (only the result with status is kept).

When --output PATH is given, the extracted skeleton is written to PATH and
stdout receives only a one-line JSON status (_meta with wrote/bytes/stats).
This lets callers route bulk content to a scratch file without round-tripping
extraction bytes through orchestrator tool results.

Without --output, extracted content goes to stdout and ends with a _meta line.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Callable, TypedDict

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "lib"))
from host_wrappers import strip_host_wrappers, strip_host_wrappers_from_blocks
from session_output import extracted_output, redact_sensitive
from transcripts import (
    JsonObject,
    Platform,
    TranscriptDiagnostics,
    TranscriptShapeError,
    iter_events,
    object_field,
    object_list_field,
    object_list_value,
    string_field,
    string_list_field,
    string_value,
)

EventHandler = Callable[[JsonObject], None]


class ToolEntry(TypedDict, total=False):
    ts: str
    name: str
    target: str
    status: str
    id: str


parser = argparse.ArgumentParser(add_help=True)
parser.add_argument(
    "--output",
    metavar="PATH",
    help="Write extracted skeleton to PATH instead of stdout. Stdout receives a one-line _meta status.",
)
args = parser.parse_args()

stats: dict[str, int] = {
    "lines": 0,
    "parse_errors": 0,
    "user": 0,
    "assistant": 0,
    "tool": 0,
}

# Keep the typed command and query content in the skeleton.
_STRIP_TAG = re.compile(r"</?(?:command-message|command-name|command-args|user_query)[^>]*>")


def clean_text(text: str, *, user_prompt: bool = False) -> str:
    """Remove wrappers and format message text for display."""
    return format_text(strip_host_wrappers(text, user_prompt=user_prompt))


def format_text(text: str) -> str:
    text = _STRIP_TAG.sub("", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return redact_sensitive(text)


# Buffer for pending tool entries: [{"ts", "name", "target", "status"}]
pending_tools: list[ToolEntry] = []


def flush_tools() -> None:
    """Print buffered tool entries, collapsing consecutive same-name groups."""
    if not pending_tools:
        return

    # Group consecutive entries by tool name
    groups: list[list[ToolEntry]] = []
    for entry in pending_tools:
        if groups and groups[-1][0]["name"] == entry["name"]:
            groups[-1].append(entry)
        else:
            groups.append([entry])

    for group in groups:
        name = group[0]["name"]
        if len(group) <= 2:
            # Print individually
            for e in group:
                status = f" -> {e['status']}" if e.get("status") else ""
                ts_prefix = f"[{e['ts']}] " if e.get("ts") else ""
                print(f"{ts_prefix}[tool] {name} {e['target']}{status}")
                stats["tool"] += 1
        else:
            # Collapse
            ts = group[0].get("ts", "")
            targets = [e["target"] for e in group if e.get("target")]
            ok = sum(1 for e in group if e.get("status") == "ok")
            err = sum(1 for e in group if e.get("status") and e["status"] != "ok")
            no_status = len(group) - ok - err

            # Show first 2 targets, then "+N more"
            if len(targets) > 2:
                target_str = ", ".join(targets[:2]) + f", +{len(targets) - 2} more"
            elif targets:
                target_str = ", ".join(targets)
            else:
                target_str = ""

            if no_status == len(group):
                status_str = ""
            elif err == 0:
                status_str = " -> all ok"
            else:
                status_str = f" -> {ok} ok, {err} error"

            ts_prefix = f"[{ts}] " if ts else ""
            print(f"{ts_prefix}[tools] {len(group)}x {name} ({target_str}){status_str}")
            stats["tool"] += len(group)

    pending_tools.clear()


def _safe_slice(value: object, n: int) -> str:
    """Slice value if it is a string; otherwise return ''.

    Some Claude Code / MCP tool inputs put structured data (dicts, lists) in
    fields like `query` or `prompt`. `dict[:N]` raises TypeError, so guard
    every slice with an isinstance check.
    """
    return value[:n] if isinstance(value, str) else ""


def summarize_claude_tool(block: JsonObject) -> tuple[str, str]:
    """Extract name and target from a Claude Code tool_use block."""
    name = string_field(block, "name", "unknown")
    inp = object_field(block, "input")
    fp = inp.get("file_path")
    p = inp.get("path")
    target = (
        (fp if isinstance(fp, str) else None)
        or (p if isinstance(p, str) else None)
        or _safe_slice(inp.get("command"), 120)
        or _safe_slice(inp.get("pattern"), 200)
        or _safe_slice(inp.get("query"), 80)
        or _safe_slice(inp.get("prompt"), 80)
        or ""
    )
    if isinstance(target, str) and len(target) > 120:
        target = target[:120]
    return name, redact_sensitive(target)


def handle_claude(obj: JsonObject) -> None:
    """Print one Claude Code message, buffering its tool calls until the next printed message.

    A tool result sets the status of the buffered call with its ID, or else of the earliest call without one. Text too
    short to matter is dropped: user text up to 15 characters and assistant text up to 20.
    """
    msg_type = obj.get("type")
    ts = string_field(obj, "timestamp")[:19]

    if msg_type == "user":
        msg = object_field(obj, "message")
        content = msg.get("content", "")

        if isinstance(content, list):
            blocks = object_list_value(content, "content")
            result_updates: list[tuple[str | None, str]] = []
            texts: list[str] = []
            for block in blocks:
                if block.get("type") == "tool_result":
                    is_error = block.get("is_error", False)
                    status = "error" if is_error else "ok"
                    tool_use_id = block.get("tool_use_id")
                    checked_id = string_value(tool_use_id, "tool_use_id") if tool_use_id else None
                    result_updates.append((checked_id, status))
                elif block.get("type") == "text":
                    texts.append(string_field(block, "text"))

            for tool_use_id, status in result_updates:
                matched = False
                if tool_use_id:
                    for entry in pending_tools:
                        if entry.get("id") == tool_use_id:
                            entry["status"] = status
                            matched = True
                            break
                if not matched:
                    # Fallback: assign to earliest pending entry without a status
                    for entry in pending_tools:
                        if not entry.get("status"):
                            entry["status"] = status
                            break
            cleaned = strip_host_wrappers_from_blocks(texts)
            content = format_text(" ".join(text for raw, text in zip(texts, cleaned) if len(raw) > 10 and text))
        elif isinstance(content, str):
            content = clean_text(content, user_prompt=True)
        else:
            raise TranscriptShapeError("content is neither text nor a list of objects")

        if len(content) > 15:
            flush_tools()
            print(f"[{ts}] [user] {content[:800]}")
            print("---")
            stats["user"] += 1

    elif msg_type == "assistant":
        msg = object_field(obj, "message")
        has_text = False
        for block in object_list_field(msg, "content"):
            if block.get("type") == "text":
                text = clean_text(string_field(block, "text"))
                if len(text) > 20:
                    if not has_text:
                        flush_tools()
                        has_text = True
                    print(f"[{ts}] [assistant] {text[:800]}")
                    print("---")
                    stats["assistant"] += 1
            elif block.get("type") == "tool_use":
                name, target = summarize_claude_tool(block)
                tool_entry: ToolEntry = {
                    "ts": ts,
                    "name": name,
                    "target": target,
                }
                tool_id = block.get("id")
                if tool_id:
                    tool_entry["id"] = string_value(tool_id, "id")
                pending_tools.append(tool_entry)


def handle_codex(obj: JsonObject) -> None:
    """Print one Codex message, or buffer a finished command with its exit status."""
    msg_type = obj.get("type")
    ts = string_field(obj, "timestamp")[:19]

    if msg_type == "event_msg":
        p = object_field(obj, "payload")
        if p.get("type") == "user_message":
            text = clean_text(string_field(p, "message"), user_prompt=True)
            if len(text) > 15:
                flush_tools()
                print(f"[{ts}] [user] {text[:800]}")
                print("---")
                stats["user"] += 1

        elif p.get("type") == "exec_command_end":
            # This is the deduplicated result — has status info
            command = string_list_field(p, "command")
            cmd_str = command[-1] if command else ""
            command_output = string_field(p, "aggregated_output")

            status = "ok"
            if "Process exited with code " in command_output:
                try:
                    code = int(command_output.split("Process exited with code ")[1].split("\n")[0])
                    if code != 0:
                        status = f"error(exit {code})"
                except (IndexError, ValueError):
                    pass

            if cmd_str:
                # Shorten common patterns for readability
                short_cmd = redact_sensitive(cmd_str[:120])
                pending_tools.append({"ts": ts, "name": "exec", "target": short_cmd, "status": status})

    elif msg_type == "response_item":
        p = object_field(obj, "payload")
        if p.get("type") == "message" and p.get("role") == "assistant":
            for block in object_list_field(p, "content"):
                block_text = string_field(block, "text")
                if block.get("type") == "output_text" and len(block_text) > 20:
                    text = clean_text(block_text)
                    flush_tools()
                    print(f"[{ts}] [assistant] {text[:800]}")
                    print("---")
                    stats["assistant"] += 1

        # Skip function_call — exec_command_end is the deduplicated version with status


def handle_cursor(obj: JsonObject) -> None:
    """Cursor agent transcripts: role-based, no timestamps, same content structure as Claude."""
    role = obj.get("role")
    message = object_field(obj, "message")
    content = object_list_field(message, "content")

    if role == "user":
        texts: list[str] = []
        for block in content:
            if block.get("type") == "text":
                texts.append(string_field(block, "text"))
        text = clean_text(" ".join(texts))
        if len(text) > 15:
            flush_tools()
            # No timestamps available in Cursor transcripts
            print(f"[user] {text[:800]}")
            print("---")
            stats["user"] += 1

    elif role == "assistant":
        has_text = False
        for block in content:
            if block.get("type") == "text":
                text = clean_text(string_field(block, "text"))
                # Skip [REDACTED] placeholder blocks
                if len(text) > 20 and text.strip() != "[REDACTED]":
                    if not has_text:
                        flush_tools()
                        has_text = True
                    print(f"[assistant] {text[:800]}")
                    print("---")
                    stats["assistant"] += 1
            elif block.get("type") == "tool_use":
                name = string_field(block, "name", "unknown")
                inp = object_field(block, "input")
                p = inp.get("path")
                fp = inp.get("file_path")
                target = (
                    (p if isinstance(p, str) else None)
                    or (fp if isinstance(fp, str) else None)
                    or _safe_slice(inp.get("command"), 120)
                    or _safe_slice(inp.get("pattern"), 200)
                    or _safe_slice(inp.get("glob_pattern"), 200)
                    or _safe_slice(inp.get("target_directory"), 200)
                    or ""
                )
                if isinstance(target, str) and len(target) > 120:
                    target = target[:120]
                # No status info available — Cursor doesn't log tool results
                pending_tools.append(
                    {
                        "ts": "",
                        "name": name,
                        "target": redact_sensitive(target),
                    }
                )


handlers: dict[Platform, EventHandler] = {
    "claude": handle_claude,
    "codex": handle_codex,
    "cursor": handle_cursor,
}

with extracted_output(args.output) as output_status:
    diagnostics = TranscriptDiagnostics()
    for platform, event in iter_events(sys.stdin, diagnostics):
        try:
            handlers[platform](event)
        except TranscriptShapeError:
            diagnostics.record_parse_error()

    # Flush any remaining buffered tools
    flush_tools()

    stats["lines"] = diagnostics.lines
    stats["parse_errors"] = diagnostics.partial_errors
    print(json.dumps({"_meta": True, **stats}))

if output_status:
    print(json.dumps({"_meta": True, **output_status, **stats}))
