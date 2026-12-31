"""Markdown structure shared by plan intake and archive validation."""

from __future__ import annotations

import re


class ValidationError(Exception):
    """A stable user-facing validation failure."""

    def __init__(self, code: str, message: str, details: dict[str, object] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}


def mask_fenced_blocks(text: str) -> str:
    """Replace fenced Markdown content with spaces while preserving offsets."""
    result: list[str] = []
    fence_character: str | None = None
    fence_length = 0
    for line in text.splitlines(keepends=True):
        boundary = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line.rstrip("\r\n"))
        if fence_character is None:
            if boundary is None:
                result.append(line)
                continue
            marker = boundary.group(1)
            fence_character = marker[0]
            fence_length = len(marker)
        elif boundary is not None:
            marker = boundary.group(1)
            if marker[0] == fence_character and len(marker) >= fence_length and not boundary.group(2).strip():
                fence_character = None
                fence_length = 0
        result.append(re.sub(r"[^\r\n]", " ", line))
    return "".join(result)


def opening_metadata(text: str) -> str:
    first_h2 = re.search(r"(?m)^## ", mask_fenced_blocks(text))
    return text[: first_h2.start()] if first_h2 else text


def section(text: str, heading: str) -> str | None:
    level = len(heading) - len(heading.lstrip("#"))
    pattern = re.compile(rf"(?m)^{re.escape(heading)}\s*$")
    structure = mask_fenced_blocks(text)
    matches = list(pattern.finditer(structure))
    if len(matches) > 1:
        raise ValidationError("SECTION_DUPLICATE", f"Section appears more than once: {heading}")
    if not matches:
        return None
    start = matches[0].end()
    next_heading = re.search(rf"(?m)^#{{1,{level}}}\s+", structure[start:])
    end = start + next_heading.start() if next_heading else len(text)
    return text[start:end].strip()


def remove_section(text: str, heading: str) -> str:
    structure = mask_fenced_blocks(text)
    occurrences = list(re.finditer(rf"(?m)^{re.escape(heading)}\s*$", structure))
    if len(occurrences) > 1:
        raise ValidationError("LIFECYCLE_DUPLICATE", f"Lifecycle section appears more than once: {heading}")
    if not occurrences:
        return text
    start = occurrences[0].start()
    next_h2 = re.search(r"(?m)^##\s+", structure[occurrences[0].end() :])
    end = occurrences[0].end() + next_h2.start() if next_h2 else len(text)
    prefix = text[:start].rstrip()
    suffix = text[end:].lstrip()
    return f"{prefix}\n\n{suffix}" if suffix else f"{prefix}\n"
