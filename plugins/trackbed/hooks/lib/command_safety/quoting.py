"""Quote, parenthesis, and `case` tracking shared by every function that walks raw shell text.

Bottom of the package dependency order. A scanner that decides for itself what
a quote or a `)` means can end a word or a substitution early, and the command
after that point is then never inspected.
"""

from __future__ import annotations

from typing import Optional

ANSI_C_QUOTE = "$'"
WORD_SEPARATORS = frozenset(" \t\r\n;&|()<>")

_COMMAND = "command"
_ARGUMENT = "argument"
_HEADER = "header"
_PATTERN = "pattern"
_CASE = "case"
# Words after which bash still reads a reserved word such as `case`.
_COMMAND_POSITION_WORDS = frozenset(
    {"!", "{", "}", "coproc", "do", "done", "elif", "else", "fi", "if", "then", "time", "-p", "--", "until", "while"}
)


def read_shell_unit(command: str, idx: int, quote: Optional[str]) -> tuple[int, Optional[str]]:
    """Return the index after the unit at `idx` and the quote open from there on.

    `quote` is None, `'`, `"`, or `ANSI_C_QUOTE`. A unit is one character, a
    backslash with the character it escapes, the two-character `$'` opener, or
    `$$`, whose second `$` cannot open a `$'` string.
    """
    char = command[idx]
    if char == "\\" and quote != "'":
        return min(idx + 2, len(command)), quote
    if quote is None:
        if command.startswith("$$", idx):
            return idx + 2, None
        if command.startswith(ANSI_C_QUOTE, idx):
            return idx + 2, ANSI_C_QUOTE
        if char in {"'", '"'}:
            return idx + 1, char
    elif char == quote[-1]:
        return idx + 1, None
    return idx + 1, quote


def expands(quote: Optional[str]) -> bool:
    """Whether `$(...)`, `${...}`, and backticks are expanded inside `quote`."""
    return quote is None or quote == '"'


class CommandStructure:
    """Track the `(` and `case` clauses open in one stretch of command text.

    A `)` that ends a `case` pattern closes nothing, so counting parentheses is
    not enough to find where `$(...)` ends. Feed every unit in order: `feed`
    for unquoted single characters and `extend_word` for quoted, escaped, or
    expanded text. When the text is ambiguous, keep a clause open: the caller
    then reports an unterminated substitution and the hook blocks.
    """

    __slots__ = ("_open", "_position", "_previous", "_word")

    def __init__(self) -> None:
        # Each open `(` holds the position to restore after its `)`.
        self._open: list[str] = []
        self._position = _COMMAND
        self._previous = ""
        self._word = ""

    @property
    def at_word_start(self) -> bool:
        return not self._word

    def extend_word(self, text: str) -> None:
        self._word += text
        self._previous = ""

    def feed(self, char: str) -> bool:
        """Consume one unquoted character; return False for a `)` that closes the enclosing substitution."""
        if char not in WORD_SEPARATORS:
            self.extend_word(char)
            return True

        in_word = bool(self._word)
        self._finish_word()
        in_case = bool(self._open) and self._open[-1] == _CASE
        previous, self._previous = self._previous, char
        if char == "(":
            if self._position != _PATTERN or in_word:
                self._open.append(_PATTERN if self._position == _PATTERN else _COMMAND)
                if self._position != _PATTERN:
                    self._position = _COMMAND
        elif char == ")":
            if not self._open:
                return False
            self._position = _COMMAND if in_case else self._open.pop()
        elif in_case and previous == ";" and char in ";&|":
            self._position = _PATTERN
        elif (char in ";&|" and self._position != _PATTERN) or (char in "\r\n" and self._position == _ARGUMENT):
            self._position = _COMMAND
        return True

    def _finish_word(self) -> None:
        word, self._word = self._word, ""
        if not word:
            return
        in_case = bool(self._open) and self._open[-1] == _CASE
        if word == "esac" and in_case and self._position in {_COMMAND, _PATTERN}:
            self._open.pop()
            self._position = _COMMAND
        elif self._position == _COMMAND:
            if word == "case":
                self._open.append(_CASE)
                self._position = _HEADER
            elif word in {"for", "select"}:
                self._position = _HEADER
            elif word not in _COMMAND_POSITION_WORDS:
                self._position = _ARGUMENT
        elif self._position == _HEADER:
            if word == "do":
                self._position = _COMMAND
            elif word == "in":
                self._position = _PATTERN if in_case else _ARGUMENT
