"""Heredoc operator scanning shared by every parser mode.

Finds the `<<` operators that open a heredoc body while carrying quote and
substitution context from one command line to the next. Imports only `quoting`
and `syntax` from the package, so the tokenizer can depend on it without a cycle.
"""

from __future__ import annotations

from typing import Optional, TypedDict

from .quoting import CommandStructure, expands, read_shell_unit
from .syntax import read_backtick_substitution


class HeredocSpec(TypedDict):
    delimiter: str
    quoted: bool
    strip_tabs: bool
    start: int
    # Where the owning command's text begins on the operator's line: 0, just inside a `$(` or backtick
    # opened on this line, or just after a multi-line word that closed on this line.
    command_start: int
    # True when the owning command began on an earlier line, so its executable is not on this line.
    owner_started_earlier: bool
    # True inside `$(...)`, where bash also ends the body at a `<delimiter>)` line.
    in_substitution: bool
    # True anywhere inside backticks, whose text is analyzed again, body included, once its escapes are removed.
    in_backtick: bool


class PendingHeredoc(HeredocSpec):
    keep_body: bool


class _ShellFrame:
    """One open shell context: command, substitution, backtick, quote, or arithmetic."""

    __slots__ = ("carried", "kind", "parens", "quote", "start", "started_earlier", "structure")

    def __init__(self, kind: str, start: int, quote: Optional[str] = None) -> None:
        self.kind = kind
        self.start = start
        self.quote = quote
        self.parens = 0
        self.structure = CommandStructure()
        self.carried = False
        self.started_earlier = False


class HeredocScanner:
    """Find heredoc operators line by line, carrying shell context across lines.

    An operator counts only in command context: at top level, or inside `$(...)`
    or backticks, including a substitution nested in double quotes. `<<` inside
    quotes, `$'...'`, `$((...))`, `((...))`, or a comment is not an operator. Feed command
    lines only; heredoc body lines do not change shell context.

    A heredoc whose substitution closes on its own line is dropped: bash 3.2
    runs the following lines as commands while bash 5 reads them as the body,
    so analyzing them as commands is the conservative reading.

    The shell removes one level of backslashes from a backtick substitution
    before it reads the quotes inside. One that closes on its own line is
    skipped whole; `ambiguous` reports escapes or backticks in a longer one
    that this line-by-line scan could misread.
    """

    def __init__(self) -> None:
        self._frames = [_ShellFrame("command", 0)]
        self._continued_frame: Optional[_ShellFrame] = None
        self.ambiguous = False

    def scan(self, line: str) -> list[HeredocSpec]:
        """Return the heredocs this command line opens, in order, and carry its open quotes and substitutions forward.

        Pass the line with its newline: a trailing backslash-newline makes the next line continue the same command.
        """
        for frame in self._frames:
            frame.start = 0
            frame.carried = True
            # A backslash-newline continues the same command onto this line.
            frame.started_earlier = frame is self._continued_frame
        self._continued_frame = None
        heredocs: list[tuple[HeredocSpec, _ShellFrame]] = []
        idx = 0
        length = len(line)

        while idx < length:
            frame = self._frames[-1]
            char = line[idx]

            if frame.kind == "arithmetic":
                if char == "\\":
                    idx += 2
                    continue
                if char == "(":
                    frame.parens += 1
                elif char == ")" and frame.parens:
                    frame.parens -= 1
                elif char == ")":
                    idx += 2 if line.startswith("))", idx) else 1
                    self._close_frame(idx)
                    continue
                idx += 1
                continue

            in_command = frame.kind != "quote"
            if char in "\\`" and any(open_frame.kind == "backtick" for open_frame in self._frames):
                closes_backtick = char == "`" and frame.kind == "backtick"
                escapes_syntax = char == "\\" and line[idx + 1 : idx + 2] in set('\\`"$')
                self.ambiguous = self.ambiguous or escapes_syntax or (char == "`" and not closes_backtick)
            if in_command and char == "#" and frame.structure.at_word_start:
                break
            if in_command and char == "`" and frame.kind == "backtick":
                self._close_frame(idx + 1)
                idx += 1
                continue
            if expands(frame.quote) and char == "`":
                try:
                    _, end = read_backtick_substitution(line, idx)
                except ValueError:
                    pass
                else:
                    frame.structure.extend_word(line[idx:end])
                    idx = end
                    continue
            if expands(frame.quote) and self._open_expansion(line, idx):
                if in_command:
                    frame.structure.extend_word(char)
                idx = self._frames[-1].start
                continue

            end, quote = read_shell_unit(line, idx, frame.quote)
            unit = line[idx:end]
            if quote != frame.quote:
                if quote is None:
                    self._close_frame(end)
                else:
                    frame.structure.extend_word(unit)
                    self._frames.append(_ShellFrame("quote", end, quote))
                idx = end
                continue
            if not in_command:
                idx = end
                continue
            if len(unit) > 1:
                if unit in {"\\\n", "\\\r"}:
                    self._continued_frame = frame
                else:
                    frame.structure.extend_word(unit)
                idx = end
                continue

            # One unquoted character of command text.
            if line.startswith("((", idx) and frame.structure.at_word_start:
                self._frames.append(_ShellFrame("arithmetic", idx + 2))
                idx += 2
                continue
            if line.startswith("<<", idx):
                heredoc, idx = _read_heredoc_operator(line, idx, frame)
                if heredoc is not None:
                    heredoc["in_backtick"] = any(open_frame.kind == "backtick" for open_frame in self._frames)
                    heredocs.append((heredoc, frame))
                continue
            if not frame.structure.feed(char) and frame.kind == "substitution":
                self._close_frame(end)
            elif char == "(" or _separates_commands(line, idx):
                frame.started_earlier = False
            idx = end

        return [heredoc for heredoc, owner in heredocs if any(owner is frame for frame in self._frames)]

    def _close_frame(self, end: int) -> None:
        closed = self._frames.pop()
        if closed.carried:
            # The closed word began on an earlier line, so the enclosing command's text on this line resumes
            # after it, and that command itself began earlier.
            self._frames[-1].start = end
            self._frames[-1].started_earlier = True

    def _open_expansion(self, line: str, idx: int) -> bool:
        """Open a frame for the expansion at `idx`, if one starts there."""
        for opener, kind in (("$((", "arithmetic"), ("$(", "substitution"), ("`", "backtick")):
            if line.startswith(opener, idx):
                self._frames.append(_ShellFrame(kind, idx + len(opener)))
                return True
        return False


def _separates_commands(line: str, idx: int) -> bool:
    """Whether `line[idx]` is a `;`, `|`, or `&` operator rather than part of `>|`, `2>&1`, or `&>`."""
    char = line[idx]
    previous = line[idx - 1 : idx]
    if char == ";":
        return True
    if char == "|":
        return previous != ">"
    return char == "&" and previous not in ("<", ">") and not line.startswith("&>", idx)


def _read_heredoc_operator(line: str, start: int, owner: _ShellFrame) -> tuple[Optional[HeredocSpec], int]:
    """Read the `<<` operator at `start`; return its spec, if any, and the index after it."""
    if line.startswith("<<<", start):
        return None, start + 3

    idx = start + 2
    strip_tabs = line.startswith("-", idx)
    if strip_tabs:
        idx += 1
    while idx < len(line) and line[idx] in {" ", "\t"}:
        idx += 1

    token: list[str] = []
    quoted = False
    if idx < len(line) and line[idx] in {"'", '"'}:
        end = line.find(line[idx], idx + 1)
        if end == -1:
            # An unterminated quote is not a delimiter; let the scan open it.
            return None, idx
        quoted = True
        token.append(line[idx + 1 : end])
        idx = end + 1
    else:
        while idx < len(line):
            char = line[idx]
            if char in {" ", "\t", "\n", "\r", ";", "|", "&", "<", ">", "(", ")", "`"}:
                break
            if char == "\\" and idx + 1 < len(line):
                idx += 1
                char = line[idx]
            token.append(char)
            idx += 1

    delimiter = "".join(token)
    if not delimiter:
        return None, idx
    return {
        "delimiter": delimiter,
        "quoted": quoted,
        "strip_tabs": strip_tabs,
        "start": start,
        "command_start": owner.start,
        "owner_started_earlier": owner.started_earlier,
        "in_substitution": owner.kind == "substitution",
        "in_backtick": False,
    }, idx
