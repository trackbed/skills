"""Output handling for the session-search extractors."""

from __future__ import annotations

import re
from contextlib import contextmanager, redirect_stdout
from typing import Iterator, List, Optional, Pattern, TypedDict

from atomic_write import atomic_text_writer

_SENSITIVE_PATTERNS: List[Pattern[str]] = [
    re.compile(r"(?i)\b(authorization\s*:\s*bearer\s+)[A-Za-z0-9._~+/=-]{12,}"),
    re.compile(r"(?i)\b((?:api[_-]?key|token|secret|password|passwd|pwd)\s*[:=]\s*)[^\s'\"`;&|]{8,}"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b"),
]


class OutputStatus(TypedDict, total=False):
    """Where an extract was written and its size; empty when it went to stdout."""

    wrote: str
    bytes: int


def redact_sensitive(text: object) -> str:
    """Redact common credential shapes before writing extract files."""
    if not isinstance(text, str):
        return ""

    redacted = text
    for pattern in _SENSITIVE_PATTERNS:
        redacted = pattern.sub(
            lambda match: (match.group(1) if match.lastindex else "") + "[REDACTED]",
            redacted,
        )
    return redacted


@contextmanager
def extracted_output(output_path: Optional[str]) -> Iterator[OutputStatus]:
    """Redirect stdout to the output path and fill the yielded status after publication."""
    status: OutputStatus = {}
    if not output_path:
        yield status
        return

    with atomic_text_writer(output_path, mode=0o600, replace_symlink=True) as stream:
        with redirect_stdout(stream):
            yield status
        bytes_written = stream.tell()
    status.update({"wrote": output_path, "bytes": bytes_written})
