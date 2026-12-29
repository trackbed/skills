"""Shell syntax primitives shared by every parser mode.

Imports only `quoting` from this package, so the command-prefix normalizer, the
tokenizer, and both policy modes can depend on it without a cycle.
"""

from __future__ import annotations

import os
import re
import shlex
from typing import Optional

from .quoting import ANSI_C_QUOTE, WORD_SEPARATORS, CommandStructure, expands, read_shell_unit

CONTROL_TOKENS = {";", ";;", "&&", "||", "|", "|&", "&"}
NON_KEYWORD_TIME_SENTINEL = "\0trackbed-non-keyword-time\0"
ASSIGNMENT_WORD = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=.*$")
SHELL_FUNCTION_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
SHELL_EXECUTABLES = {"sh", "bash", "zsh", "dash", "ksh"}
SHELL_RESERVED_COMMAND_WORDS = {
    "!",
    "if",
    "then",
    "elif",
    "else",
    "fi",
    "do",
    "done",
    "while",
    "until",
    "for",
    "in",
    "case",
    "esac",
    "{",
    "}",
    "(",
}
SHELL_OPTIONS_WITH_VALUE = {
    "--command",
    "--rcfile",
    "--init-file",
    "--startup-file",
    "-o",
    "-O",
    "+O",
}

# Control tokens after which environment set earlier in the command list is
# still in effect. Used by the commit-contexts mode.
ENV_PERSISTING_CONTROL_TOKENS = {";", "&&", "||"}
# SHELL_RESERVED_COMMAND_WORDS plus a trailing ")". Used wherever a leading
# token is skipped as a boundary keyword, which a subshell close also is:
# the commit-contexts env/export scan, and the command-prefix normalizer's own
# leading-keyword skip. The bare set is used only in _detect_rm_rf_segment,
# which scans for a command word rather than skipping a prefix, so a ")"
# there is not a boundary to step over.
SHELL_KEYWORDS_WITH_SUBSHELL_CLOSE = SHELL_RESERVED_COMMAND_WORDS | {")"}
REDIRECTION_OPERATOR = re.compile(r"(?:\d+|&)?(?:<<<|<<-|<<|<>|<&|>&|>>|>\||<|>)")
# Shell operators that shlex can glue together, longest first, e.g. `);` or `)&&`.
GROUPED_PUNCTUATION = ("&&", "||", ";;", "|&", "&", "|", ";", "(", ")")


class ShellWord(str):
    shell_keyword_eligible: bool

    def __new__(cls, value: str, *, shell_keyword_eligible: bool = True) -> ShellWord:
        word = super().__new__(cls, value)
        word.shell_keyword_eligible = shell_keyword_eligible
        return word


def _decode_ansi_c_string(value: str) -> str:
    """Decode the escape sequences supported by shell ANSI-C quoting."""
    simple_escapes = {
        "a": "\a",
        "b": "\b",
        "e": "\x1b",
        "E": "\x1b",
        "f": "\f",
        "n": "\n",
        "r": "\r",
        "t": "\t",
        "v": "\v",
        "\\": "\\",
        "'": "'",
        '"': '"',
        "?": "?",
    }
    decoded: list[str] = []
    idx = 0
    while idx < len(value):
        if value[idx] != "\\":
            decoded.append(value[idx])
            idx += 1
            continue

        if idx + 1 >= len(value):
            decoded.append("\\")
            break

        escape = value[idx + 1]
        if escape in simple_escapes:
            decoded.append(simple_escapes[escape])
            idx += 2
            continue
        if escape in "01234567":
            end = idx + 2
            while end < min(idx + 4, len(value)) and value[end] in "01234567":
                end += 1
            decoded.append(chr(int(value[idx + 1 : end], 8)))
            idx = end
            continue
        if escape in {"x", "u", "U"}:
            max_digits = {"x": 2, "u": 4, "U": 8}[escape]
            start = idx + 2
            end = start
            while end < min(start + max_digits, len(value)) and value[end] in "0123456789abcdefABCDEF":
                end += 1
            if end == start:
                decoded.extend(("\\", escape))
                idx += 2
                continue
            try:
                decoded.append(chr(int(value[start:end], 16)))
            except ValueError as exc:
                raise ValueError("Invalid ANSI-C Unicode escape.") from exc
            idx = end
            continue
        if escape == "c" and idx + 2 < len(value):
            decoded.append(chr(ord(value[idx + 2].upper()) & 0x1F))
            idx += 3
            continue
        if escape in {"\n", "\r"}:
            idx += 2
            continue

        decoded.extend(("\\", escape))
        idx += 2

    return "".join(decoded)


def _quote_ansi_c_fragment(value: str) -> str:
    quoted = shlex.quote(value)
    if quoted == value:
        return f"'{value}'"
    return quoted


def _expand_ansi_c_quoted_strings(command: str) -> str:
    """Replace unquoted $'...' forms with equivalent shlex-safe strings."""
    expanded: list[str] = []
    ansi_start = 0
    quote: Optional[str] = None
    idx = 0
    while idx < len(command):
        end, next_quote = read_shell_unit(command, idx, quote)
        if next_quote == ANSI_C_QUOTE:
            if quote is None:
                ansi_start = end
        elif quote == ANSI_C_QUOTE:
            expanded.append(_quote_ansi_c_fragment(_decode_ansi_c_string(command[ansi_start:idx])))
        else:
            expanded.append(command[idx:end])
        idx, quote = end, next_quote

    if quote == ANSI_C_QUOTE:
        raise ValueError("Unterminated ANSI-C quoted string.")
    return "".join(expanded)


def _read_expansion(command: str, idx: int, quote: Optional[str]) -> Optional[tuple[str, int]]:
    """Return the expansion starting at `idx`, without its shell comments, and the index after it."""
    if not expands(quote):
        return None
    if command.startswith("$(", idx):
        inner, end = read_dollar_substitution(command, idx)
        return f"$({inner})", end
    if command.startswith("${", idx):
        end = read_parameter_expansion(command, idx)
        return command[idx:end], end
    if command[idx] == "`":
        inner, end = read_backtick_substitution(command, idx)
        return f"`{inner}`", end
    return None


def read_parameter_expansion(command: str, start: int) -> int:
    """Find the closing brace without treating expansion data as shell comments."""
    idx = start + 2
    quote: Optional[str] = None
    while idx < len(command):
        expansion = _read_expansion(command, idx, quote)
        if expansion is not None:
            idx = expansion[1]
            continue
        if quote is None and command[idx] == "}":
            return idx + 1
        idx, quote = read_shell_unit(command, idx, quote)
    raise ValueError("Unterminated shell parameter expansion.")


def _comment_end(command: str, idx: int) -> int:
    end = command.find("\n", idx)
    return len(command) if end == -1 else end


def strip_shell_comments(command: str) -> str:
    """Remove shell comments before quote-sensitive tokenization and newline folding."""
    result: list[str] = []
    quote: Optional[str] = None
    word_start = True
    idx = 0
    while idx < len(command):
        if quote is None and word_start and command[idx] == "#":
            idx = _comment_end(command, idx)
            continue
        expansion = _read_expansion(command, idx, quote)
        if expansion is not None:
            text, idx = expansion
            result.append(text)
            word_start = False
            continue
        end, next_quote = read_shell_unit(command, idx, quote)
        unit = command[idx:end]
        result.append(unit)
        if unit != "\\\n":
            word_start = quote is None and next_quote is None and unit in WORD_SEPARATORS
        idx, quote = end, next_quote
    return "".join(result)


def read_dollar_substitution(command: str, start: int) -> tuple[str, int]:
    """Read the `$(` at `start`; return its text without comments and the index after its closing `)`.

    A bare `(` is not counted, so a subshell's `)` ends the reading early and the rest stays in the outer
    command. Raises ValueError when no `)` closes the substitution.
    """
    inner: list[str] = []
    structure = CommandStructure()
    quote: Optional[str] = None
    idx = start + 2

    while idx < len(command):
        if quote is None and structure.at_word_start and command[idx] == "#":
            idx = _comment_end(command, idx)
            continue
        expansion = _read_expansion(command, idx, quote)
        if expansion is not None:
            text, idx = expansion
            inner.append(text)
            structure.extend_word(text)
            continue
        end, next_quote = read_shell_unit(command, idx, quote)
        unit = command[idx:end]
        if quote is None and next_quote is None and len(unit) == 1:
            if not structure.feed(unit):
                return "".join(inner), end
        elif unit != "\\\n":
            structure.extend_word(unit)
        inner.append(unit)
        idx, quote = end, next_quote

    raise ValueError("Unterminated command substitution.")


def read_backtick_substitution(command: str, start: int) -> tuple[str, int]:
    """Read the backtick at `start`; return its text with escapes kept and the index after the closing one.

    Raises ValueError when no backtick closes the substitution.
    """
    inner: list[str] = []
    idx = start + 1
    escaped = False

    while idx < len(command):
        char = command[idx]

        if escaped:
            inner.append(char)
            escaped = False
            idx += 1
            continue

        if char == "\\":
            inner.append(char)
            escaped = True
            idx += 1
            continue

        if char == chr(96):
            return "".join(inner), idx + 1

        inner.append(char)
        idx += 1

    raise ValueError("Unterminated backtick command substitution.")


def unescape_backtick_body(inner: str, quote: Optional[str] = None) -> str:
    """Remove the backslash level the shell strips before it runs a backtick substitution."""
    return re.sub(r'\\([$`\\"])' if quote == '"' else r"\\([$`\\])", r"\1", inner)


def _extract_body_substitutions(line: str) -> list[str]:
    # Collect $(...) / `...` contents from unquoted heredoc body text.
    subs: list[str] = []
    idx = 0
    length = len(line)
    while idx < length:
        ch = line[idx]
        if ch == "$" and idx + 1 < length and line[idx + 1] == "(":
            inner, idx = read_dollar_substitution(line, idx)
            subs.append(inner)
            continue
        if ch == chr(96):
            inner, idx = read_backtick_substitution(line, idx)
            subs.append(unescape_backtick_body(inner))
            continue
        idx += 1
    return subs


def _basename(token: str) -> str:
    return os.path.basename(token.lstrip("\\"))


def _basename_no_unescape(token: str) -> str:
    """Used by the commit-contexts mode.

    Unlike _basename(), this does not strip a leading backslash, so a token
    that still carries one after tokenization -- `\\git`, from a command
    string containing `\\\\git` -- is not recognized as `git` here. The
    rm-rf detector uses _basename() instead and does catch the escaped
    form. Keep this delta explicit rather than merging the two helpers.
    """
    return os.path.basename(token)


def _is_assignment(token: str) -> bool:
    """Identify assignment words so hook_runtime/report_absence.py can skip them before a command."""
    return ASSIGNMENT_WORD.match(token) is not None


def _is_shell_function_name(token: str) -> bool:
    return SHELL_FUNCTION_NAME.match(token) is not None


def _skip_empty_function_parens(tokens: list[str], idx: int) -> int:
    if idx < len(tokens) and tokens[idx] == "()":
        return idx + 1
    if idx + 1 < len(tokens) and tokens[idx] == "(" and tokens[idx + 1] == ")":
        return idx + 2
    return idx


def _function_body_start(tokens: list[str], idx: int) -> Optional[int]:
    token = tokens[idx]

    if token == "function":
        if idx + 1 >= len(tokens) or not _is_shell_function_name(tokens[idx + 1]):
            return None
        body_idx = _skip_empty_function_parens(tokens, idx + 2)
        if body_idx < len(tokens) and tokens[body_idx] == "{":
            return body_idx
        return None

    if not _is_shell_function_name(token):
        return None

    body_idx = _skip_empty_function_parens(tokens, idx + 1)
    if body_idx == idx + 1:
        return None
    if body_idx < len(tokens) and tokens[body_idx] == "{":
        return body_idx
    return None


def _is_bare_redirection(token: str) -> bool:
    return REDIRECTION_OPERATOR.fullmatch(token) is not None


def _redirection_token_count(tokens: list[str], idx: int) -> int:
    """Return how many tokens the redirection starting at `tokens[idx]` spans, or 0.

    The target is attached (`2>/dev/null`, `<<EOF`, and `2>&1` once
    `normalize_shell_tokens` has rejoined it) or the next token (`2> err`).
    A bare operator with nothing after it spans only itself.
    CommandSurvey.segment in hook_runtime/report_absence.py uses this count
    to skip redirection targets when collecting command arguments.
    """
    match = REDIRECTION_OPERATOR.match(tokens[idx])
    if match is None:
        return 0
    if match.end() < len(tokens[idx]) or idx + 1 >= len(tokens):
        return 1
    return 2


def _split_grouped_punctuation(token: str) -> list[str]:
    if token in CONTROL_TOKENS or token in {"(", ")"} or not token or any(char not in "()|&;" for char in token):
        return [token]
    parts: list[str] = []
    while token:
        part = next(operator for operator in GROUPED_PUNCTUATION if token.startswith(operator))
        parts.append(part)
        token = token[len(part) :]
    return parts


def normalize_shell_tokens(tokens: list[str]) -> list[str]:
    """Undo two shlex artifacts before segments are split.

    shlex joins adjacent punctuation, so `(cd x); rm` yields `);`; split such
    runs into shell operators. It also splits `2>&1`, `<&0`, `>|out`, and
    `&>out` at `&` or `|`, which would end the command early and orphan its
    later words; rejoin those redirections into one token.
    """
    split = [part for token in tokens for part in _split_grouped_punctuation(token)]
    merged: list[str] = []
    idx = 0
    while idx < len(split):
        token = split[idx]
        following = split[idx + 1] if idx + 1 < len(split) else ""
        target = split[idx + 2] if idx + 2 < len(split) else ""
        joins_target = following == "&" or (following == "|" and token.endswith(">"))
        if _is_bare_redirection(token) and token[-1] in "<>" and joins_target and target:
            if target not in CONTROL_TOKENS and target not in {"(", ")"}:
                merged.append(token + following + target)
                idx += 3
                continue
        if token == "&" and following.startswith(">"):
            merged.append(token + following)
            idx += 2
            continue
        merged.append(token)
        idx += 1
    return merged


def _tokenize_heredoc_prefix(line: str) -> list[str]:
    lexer = shlex.shlex(_expand_ansi_c_quoted_strings(line), posix=True, punctuation_chars="()|&;")
    lexer.whitespace_split = True
    lexer.commenters = ""
    return normalize_shell_tokens(list(lexer))


def _tokens_for_heredoc_command(tokens: list[str]) -> list[str]:
    """Return the words of the last command in a heredoc prefix, without redirections."""
    command_tokens: list[str] = []
    idx = 0
    while idx < len(tokens):
        redirection_tokens = _redirection_token_count(tokens, idx)
        if redirection_tokens:
            idx += redirection_tokens
            continue
        if tokens[idx] in CONTROL_TOKENS:
            command_tokens = []
        else:
            command_tokens.append(tokens[idx])
        idx += 1

    return command_tokens


def _shell_has_c_option(word: str) -> bool:
    return word.startswith("-") and not word.startswith("--") and "c" in word[1:]


def _shell_invocation_reads_stdin(args: list[str]) -> bool:
    idx = 0
    skip_option_operand = False
    # `-s` reads commands from stdin even when positional parameters follow.
    reads_stdin_option = False

    while idx < len(args):
        word = args[idx]

        if skip_option_operand:
            skip_option_operand = False
            idx += 1
            continue

        if word in {"-c", "--command"} or word.startswith("--command="):
            return False

        if _shell_has_c_option(word):
            return False

        if word in SHELL_OPTIONS_WITH_VALUE:
            skip_option_operand = True
            idx += 1
            continue

        if any(word.startswith(prefix + "=") for prefix in ("--rcfile", "--init-file", "--startup-file")):
            idx += 1
            continue

        if word == "--":
            idx += 1
            continue

        if word.startswith("-") or word.startswith("+"):
            reads_stdin_option = reads_stdin_option or (word.startswith("-") and "s" in word[1:])
            idx += 1
            continue

        return reads_stdin_option

    return True
