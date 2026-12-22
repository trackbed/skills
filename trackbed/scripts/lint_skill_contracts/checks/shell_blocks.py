"""Enforce per-file limits on fenced shell blocks in skills and shared resources."""

from __future__ import annotations

import json
import re
from pathlib import Path

from ..io import read_text, rel, resolve, skill_paths
from .types import CheckResult, LintContext

LABEL = "shell block baseline"
MARKDOWN_GLOBS = ("trackbed/skills/*/**/*.md", "trackbed/shared/**/*.md")
AUTHORING_GUIDE = "CONTRIBUTING.md#change-guidelines"
SHELL_LANGUAGES = frozenset({"bash", "sh", "shell", "zsh"})

OPENING_FENCE = re.compile(r"^ {0,3}(?P<fence>`{3,}|~{3,})(?P<info>.*)$")
CLOSING_FENCE = re.compile(r"^ {0,3}(?P<fence>`{3,}|~{3,}) *$")
QUOTE_MARKER = re.compile(r"^ {0,3}> ?")
LIST_MARKER = re.compile(r"^ {0,3}(?:[-+*]|[0-9]{1,9}[.)])(?P<padding> +)")
COMMENT_START = re.compile(r"^ {0,3}<!--")


def _continue_containers(line: str, containers: list[int | None]) -> tuple[str, int]:
    """Strip the surviving prefix of quote markers and list indentation."""
    for depth, indent in enumerate(containers):
        if indent is None:
            quote = QUOTE_MARKER.match(line)
            if not quote:
                return line, depth
            line = line[quote.end() :]
        else:
            if line.strip() and not line.startswith(" " * indent):
                return line, depth
            line = line[indent:]
    return line, len(containers)


def _open_containers(line: str, containers: list[int | None]) -> str:
    while True:
        quote = QUOTE_MARKER.match(line)
        if quote:
            containers.append(None)
            line = line[quote.end() :]
            continue
        item = LIST_MARKER.match(line)
        if not item:
            return line
        padding = len(item["padding"])
        indent = item.end() if padding <= 4 else item.start("padding") + 1
        containers.append(indent)
        line = line[indent:]


def count_shell_blocks(text: str) -> int:
    """Count shell fences, including those inside list items and block quotes."""
    count = 0
    containers: list[int | None] = []
    open_fence: str | None = None
    in_comment = False
    for raw_line in text.splitlines():
        line, depth = _continue_containers(raw_line.expandtabs(4), containers)
        if depth < len(containers):
            # A fence or comment ends when its Markdown container ends.
            del containers[depth:]
            open_fence = None
            in_comment = False
        if open_fence is not None:
            closing = CLOSING_FENCE.match(line)
            if closing and closing["fence"][0] == open_fence[0] and len(closing["fence"]) >= len(open_fence):
                open_fence = None
            continue
        if in_comment:
            in_comment = "-->" not in line
            continue
        line = _open_containers(line, containers)
        if COMMENT_START.match(line):
            in_comment = "-->" not in line
            continue
        opening = OPENING_FENCE.match(line)
        if opening is None:
            continue
        info = opening["info"].strip()
        if opening["fence"][0] == "`" and "`" in info:
            continue  # Inline code such as ```text``` is not a fence.
        open_fence = opening["fence"]
        language = info.split(maxsplit=1)[0].lower() if info else ""
        if language in SHELL_LANGUAGES:
            count += 1
    return count


def load_baseline(path: Path, relative: str, result: CheckResult) -> dict[str, int] | None:
    try:
        value = json.loads(read_text(path))
    except OSError as exc:
        result.failures.append(f"{LABEL}: cannot read {relative}: {exc}")
        return None
    except json.JSONDecodeError as exc:
        result.failures.append(f"{LABEL}: {relative} is not valid JSON: {exc}")
        return None
    if not isinstance(value, dict) or not all(
        isinstance(count, int) and not isinstance(count, bool) and count > 0 for count in value.values()
    ):
        result.failures.append(f"{LABEL}: {relative} must map file paths to positive block counts")
        return None
    return value


def check_shell_blocks(context: LintContext) -> CheckResult:
    """Fail when a file has more shell blocks than its baseline, and warn when the baseline can be lowered."""
    result = CheckResult()
    config = context.registry.get("shell_block_baseline")
    if config is None:
        return result
    if not isinstance(config, dict):
        result.failures.append(f"{LABEL}: shell_block_baseline must be an object")
        return result

    baseline_relative = config.get("baseline")
    if not isinstance(baseline_relative, str) or not baseline_relative:
        result.failures.append(f"{LABEL}: baseline must be a non-empty path")
        return result

    baseline = load_baseline(resolve(context.root, baseline_relative), baseline_relative, result)
    if baseline is None:
        return result

    discovered = {rel(path, context.root): path for glob in MARKDOWN_GLOBS for path in skill_paths(context.root, glob)}
    for relative, path in sorted(discovered.items()):
        count = count_shell_blocks(read_text(path))
        allowed = baseline.get(relative, 0)
        if count > allowed:
            result.failures.append(
                f"{LABEL}: {relative} has {count} fenced shell blocks, above its baseline of {allowed}; "
                "move the shell steps into a packaged helper script and show the command in an inline code span "
                f"(see {AUTHORING_GUIDE})"
            )
        elif count < allowed:
            fix = f"lower its entry to {count}" if count else "remove its entry"
            result.warnings.append(
                f"{LABEL}: {relative} has {count} fenced shell blocks, below its baseline of {allowed}; "
                f"{fix} in {baseline_relative} so the removed blocks cannot return"
            )

    for relative in sorted(set(baseline) - set(discovered)):
        result.warnings.append(
            f"{LABEL}: {baseline_relative} lists {relative}, which is not a scanned file; remove its entry"
        )
    return result
