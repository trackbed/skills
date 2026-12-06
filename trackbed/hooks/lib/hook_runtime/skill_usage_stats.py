"""Hook: record skill usage statistics from prompt and skill-tool events.

The hook is intentionally silent: the canonical recorder,
`scripts/skill-usage.js record`, writes local JSONL records, and the hook
always answers `{}` so usage tracking adds no noise to conversations. When the
recorder cannot run, a bounded diagnostic log records why.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time

from .core import EMPTY_RESPONSE, plugin_root, resolve_path, setting, strip_trailing_newlines

DEFAULT_DIAGNOSTIC_MAX_LINES = 20
# The recorder formats failures without event payloads; keep at most this many
# characters of its first stderr line.
MAX_CAUSE_LENGTH = 200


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


def failure_cause(stderr: bytes) -> str:
    lines = stderr.decode("utf-8", "replace").splitlines()
    return lines[0].replace("\r", "")[:MAX_CAUSE_LENGTH] if lines else ""


def could_match(payload: bytes) -> bool:
    if rb"\u00" in payload:
        # Decode ASCII JSON escapes for the check and keep escaped backslashes intact.
        payload = re.sub(
            rb"\\\\|\\u00([0-7][0-9a-fA-F])",
            lambda match: bytes([int(match[1], 16)]) if match[1] else match[0],
            payload,
        )
    return b"trackbed" in payload or b"kramme" in payload


def run(payload: bytes) -> str:
    if not could_match(payload):
        return EMPTY_RESPONSE

    payload = strip_trailing_newlines(payload)
    node = shutil.which("node")
    if node is None:
        record_diagnostic("node unavailable")
        return EMPTY_RESPONSE

    recorder = os.path.join(plugin_root(), "scripts", "skill-usage.js")
    if not os.path.isfile(recorder):
        record_diagnostic("canonical recorder missing")
        return EMPTY_RESPONSE

    try:
        result = subprocess.run(
            [node, recorder, "record"],
            input=payload,
            capture_output=True,
            check=False,
        )
    except OSError as error:
        record_diagnostic(f"record could not start node errno={error.errno}")
        return EMPTY_RESPONSE
    output = strip_trailing_newlines(result.stdout)
    if result.returncode != 0:
        # Report a signal as the shell does: 128 plus the signal number.
        status = result.returncode if result.returncode > 0 else 128 - result.returncode
        cause = failure_cause(result.stderr)
        suffix = f" cause={cause}" if cause else ""
        record_diagnostic(f"record failed status={status}{suffix}")
        return EMPTY_RESPONSE
    if not output:
        record_diagnostic("record produced empty output")
        return EMPTY_RESPONSE
    return output.decode("utf-8", "surrogateescape")
