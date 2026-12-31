"""Split shell commands for inspection without executing them."""

from __future__ import annotations

import re
import shlex
from collections.abc import Iterator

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
