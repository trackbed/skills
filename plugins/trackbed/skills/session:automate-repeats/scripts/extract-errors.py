#!/usr/bin/env python3
# Adapted from EveryInc compound-engineering-plugin, ce-sessions/scripts/extract-errors.py.
# Upstream repository: https://github.com/EveryInc/compound-engineering-plugin
# Upstream commit reviewed: 6f9ab03a031c054a8046659926251fb6c149269f
# License: MIT, Copyright (c) 2025 Every.
# Full notice: ../../../scripts/lib/EveryInc-LICENSE
#
"""Extract error signals from a Claude Code, Codex, or Cursor JSONL session file.

Usage:
  cat <session.jsonl> | python3 extract-errors.py
  cat <session.jsonl> | python3 extract-errors.py --output PATH

Auto-detects platform from the JSONL structure.
Note: Cursor agent transcripts do not log tool results, so no errors can be extracted.
Finds failed tool calls / commands and outputs them with timestamps.

When --output PATH is given, the extracted error log is written to PATH and
stdout receives only a one-line JSON status (_meta with wrote/bytes/stats).
This lets callers route bulk content to a scratch file without round-tripping
extraction bytes through orchestrator tool results.

Without --output, extracted content goes to stdout and ends with a _meta line.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "lib"))
from codex_events import CodexNormalizer, CodexPrompt, CodexRecord
from session_output import extracted_output, redact_sensitive
from transcripts import (
    JsonObject,
    Platform,
    TranscriptDiagnostics,
    TranscriptShapeError,
    iter_events,
    object_field,
    object_list_field,
    string_field,
)

EventHandler = Callable[[JsonObject], None]

parser = argparse.ArgumentParser(add_help=True)
parser.add_argument(
    "--output",
    metavar="PATH",
    help="Write extracted errors to PATH instead of stdout. Stdout receives a one-line _meta status.",
)
args = parser.parse_args()

stats: dict[str, int] = {"lines": 0, "parse_errors": 0, "errors_found": 0}


def summarize_error(raw: object) -> str:
    """Extract a short error summary instead of dumping the full payload."""
    text = str(raw).strip()
    # Take the first non-empty line as the error message
    for line in text.split("\n"):
        line = line.strip()
        if line:
            return redact_sensitive(line[:200])
    return redact_sensitive(text[:200])


def handle_claude(obj: JsonObject) -> None:
    """Print each tool result that the host marked as an error."""
    if obj.get("type") == "user":
        message = object_field(obj, "message")
        content = message.get("content")
        if isinstance(content, str) or content is None:
            return
        for block in object_list_field(message, "content"):
            if block.get("type") == "tool_result" and block.get("is_error"):
                ts = string_field(obj, "timestamp")[:19]
                summary = summarize_error(block.get("content", ""))
                print(f"[{ts}] [error] {summary}")
                print("---")
                stats["errors_found"] += 1


codex_events = CodexNormalizer()


def show_codex_errors(records: list[CodexRecord]) -> None:
    """Print each Codex action that failed, and each command that wrote to stderr."""
    for record in records:
        if isinstance(record, CodexPrompt):
            continue
        is_command = record.kind in ("command", "script")
        if not record.failed and not (is_command and record.stderr):
            continue
        target = redact_sensitive(record.text[:120])
        if is_command:
            exit_code = record.exit_code or None
            label = f"exit={exit_code} cmd={target}"
        else:
            label = f"apply_patch {target}" if record.kind == "edit" else target
        print(f"[{record.timestamp[:19]}] [error] {label}: {summarize_error(record.stderr or record.output)}")
        print("---")
        stats["errors_found"] += 1


def handle_codex(obj: JsonObject) -> None:
    show_codex_errors(codex_events.feed(obj))


# Cursor transcripts don't log tool results — no errors to extract
def handle_noop(obj: JsonObject) -> None:
    pass


handlers: dict[Platform, EventHandler] = {
    "claude": handle_claude,
    "codex": handle_codex,
    "cursor": handle_noop,
}

with extracted_output(args.output) as output_status:
    diagnostics = TranscriptDiagnostics()
    for platform, event in iter_events(sys.stdin, diagnostics):
        try:
            handlers[platform](event)
        except TranscriptShapeError:
            diagnostics.record_parse_error()

    show_codex_errors(codex_events.finish())
    stats["lines"] = diagnostics.lines
    stats["parse_errors"] = diagnostics.partial_errors
    print(json.dumps({"_meta": True, **stats}))

if output_status:
    print(json.dumps({"_meta": True, **output_status, **stats}))
