"""Command-string tokenization shared by every parser mode.

Turns a raw command string into the token segments the policy modes walk:
heredoc bodies stripped (and their substitutions harvested), newlines folded
into separators, ANSI-C quoting expanded, and command substitutions replaced
by indexed placeholders the modes can resolve later.

Depends on `prefix` because deciding whether a heredoc body is executable
means normalizing the wrappers in front of the command that reads it.
"""

from __future__ import annotations

import shlex
from collections.abc import Iterator
from typing import Optional, cast

from .heredoc import HeredocScanner, PendingHeredoc
from .prefix import normalize_command_prefix
from .quoting import expands, read_shell_unit
from .syntax import (
    CONTROL_TOKENS,
    NON_KEYWORD_TIME_SENTINEL,
    SHELL_EXECUTABLES,
    ShellWord,
    _basename,
    _expand_ansi_c_quoted_strings,
    _extract_body_substitutions,
    _shell_invocation_reads_stdin,
    _tokenize_heredoc_prefix,
    _tokens_for_heredoc_command,
    normalize_shell_tokens,
    read_backtick_substitution,
    read_dollar_substitution,
    strip_shell_comments,
    unescape_backtick_body,
)
from .vocabulary import command_substitution_placeholder
from .vocabulary import extract_placeholder_indexes as extract_placeholder_indexes

# Characters that end a word once redirections stay attached to it.
_WORD_BOUNDARIES = frozenset(" \t\r\n()|&;")


def _heredoc_feeds_shell_stdin(command_prefix: str) -> bool:
    try:
        tokens = _tokens_for_heredoc_command(_tokenize_heredoc_prefix(command_prefix))
    except ValueError:
        return False

    normalized = normalize_command_prefix(tokens)
    if normalized.executable is None or _basename(normalized.executable) not in SHELL_EXECUTABLES:
        return False
    return _shell_invocation_reads_stdin(normalized.arguments)


def strip_heredoc_bodies(command: str) -> tuple[str, list[str]]:
    """Blank each heredoc body and return the command with the substitutions those bodies would run.

    Line breaks stay. A body that a shell runs as commands stays too, as does one whose command began on an
    earlier line. A quoted delimiter stops expansion, so those bodies yield no substitutions.
    """
    lines = command.splitlines(keepends=True)
    stripped_lines: list[str] = []
    pending_heredocs: list[PendingHeredoc] = []
    extracted: list[str] = []
    # Bodies that the shell still expands, joined per heredoc because a `$(...)` can span body lines.
    body: list[str] = []
    scanner = HeredocScanner()

    def finish_body() -> None:
        extracted.extend(_extract_body_substitutions("".join(body)))
        body.clear()

    for line in lines:
        if pending_heredocs:
            current = pending_heredocs[0]
            # Strip trailing newline for comparison only.
            compare = line[:-1] if line.endswith("\n") else line
            if current["strip_tabs"]:
                # POSIX: <<- strips leading TABs only (never spaces).
                compare = compare.lstrip("\t")
            if compare == current["delimiter"]:
                stripped_lines.append(line)
                pending_heredocs.pop(0)
                finish_body()
                continue
            if current["in_substitution"] and compare.startswith(current["delimiter"] + ")"):
                # bash also ends a heredoc inside `$(...)` at `<delimiter>)` and parses the rest of that line as
                # command text; no pending heredoc can receive a body after its substitution closed.
                pending_heredocs.clear()
                finish_body()
                stripped_lines.append(line)
                _queue_heredocs(scanner, line, pending_heredocs)
                continue
            if current["keep_body"]:
                stripped_lines.append(line)
            elif line.endswith("\n"):
                stripped_lines.append("\n")
            else:
                stripped_lines.append("")
            if not current["quoted"] and not current["keep_body"]:
                body.append(line)
            continue

        stripped_lines.append(line)
        _queue_heredocs(scanner, line, pending_heredocs)

    finish_body()
    if scanner.ambiguous and "<<" in command:
        raise ValueError("Cannot place heredocs around an escaped multi-line backtick substitution.")
    return "".join(stripped_lines), extracted


def _queue_heredocs(scanner: HeredocScanner, line: str, pending_heredocs: list[PendingHeredoc]) -> None:
    for heredoc in scanner.scan(line):
        # A command that began on an earlier line has its executable out of view; analyze the body as commands.
        keep_body = (
            heredoc["in_backtick"]
            or heredoc["owner_started_earlier"]
            or _heredoc_feeds_shell_stdin(line[heredoc["command_start"] : heredoc["start"]])
        )
        pending_heredocs.append(cast(PendingHeredoc, {**heredoc, "keep_body": keep_body}))


def normalize_newlines(command: str) -> str:
    """Drop heredoc bodies and comments, join backslash-continued lines, and turn other unquoted newlines into `;`."""
    command, _ = strip_heredoc_bodies(command)
    command = strip_shell_comments(command)
    normalized: list[str] = []
    quote: Optional[str] = None
    idx = 0

    while idx < len(command):
        end, next_quote = read_shell_unit(command, idx, quote)
        unit = command[idx:end]
        if quote is None and unit in {"\n", "\r"}:
            normalized.append(";")
        elif unit not in {"\\\n", "\\\r"}:
            normalized.append(unit)
        idx, quote = end, next_quote

    return "".join(normalized)


def _replace_nonkeyword_time_word(raw_word: str) -> str:
    if raw_word == "time" or not any(marker in raw_word for marker in ("'", '"', "\\")):
        return raw_word
    try:
        parsed_word = shlex.split(raw_word, comments=False, posix=True)
    except ValueError:
        return raw_word
    if parsed_word == ["time"]:
        return NON_KEYWORD_TIME_SENTINEL
    return raw_word


def _mark_nonkeyword_time_words(command: str) -> str:
    """Mark shell words that evaluate to `time` but cannot be the keyword."""
    marked: list[str] = []
    word_start = 0
    quote: Optional[str] = None
    idx = 0

    while idx < len(command):
        end, next_quote = read_shell_unit(command, idx, quote)
        if quote is None and command[idx] in _WORD_BOUNDARIES:
            marked.extend((_replace_nonkeyword_time_word(command[word_start:idx]), command[idx]))
            word_start = end
        idx, quote = end, next_quote

    marked.append(_replace_nonkeyword_time_word(command[word_start:]))
    return "".join(marked)


def tokenize(command: str) -> list[str]:
    command = _expand_ansi_c_quoted_strings(normalize_newlines(command))
    command = _mark_nonkeyword_time_words(command)
    lexer = shlex.shlex(command, posix=True, punctuation_chars="()|&;")
    lexer.whitespace_split = True
    lexer.commenters = ""
    return [
        ShellWord("time", shell_keyword_eligible=False) if token == NON_KEYWORD_TIME_SENTINEL else token
        for token in normalize_shell_tokens(list(lexer))
    ]


def split_segments(tokens: list[str]) -> Iterator[tuple[list[str], Optional[str]]]:
    """Yield each command's tokens with the control operator that ends it, or None at the end of the input."""
    current: list[str] = []
    for token in tokens:
        if token in CONTROL_TOKENS:
            if current:
                yield current, token
                current = []
            continue
        current.append(token)
    if current:
        yield current, None


def replace_command_substitutions(command: str) -> tuple[str, list[str]]:
    """Replace each substitution with an indexed placeholder and return the substitutions' text.

    Substitutions from heredoc bodies come first and have no placeholder in the command, so callers must also
    inspect the entries that no token refers to. Raises ValueError for an unterminated substitution.
    """
    command, heredoc_body_substitutions = strip_heredoc_bodies(command)
    command = strip_shell_comments(command)
    # Start with any substitutions extracted from unquoted heredoc
    # bodies - they're still executed by the shell and need inspection.
    substitutions = list(heredoc_body_substitutions)
    result: list[str] = []
    quote: Optional[str] = None
    idx = 0

    while idx < len(command):
        if expands(quote) and command.startswith("$(", idx):
            inner, idx = read_dollar_substitution(command, idx)
        elif expands(quote) and command[idx] == "`":
            inner, idx = read_backtick_substitution(command, idx)
            inner = unescape_backtick_body(inner, quote)
        else:
            end, quote = read_shell_unit(command, idx, quote)
            result.append(command[idx:end])
            idx = end
            continue
        substitutions.append(inner)
        result.append(command_substitution_placeholder(len(substitutions) - 1))

    return "".join(result), substitutions
