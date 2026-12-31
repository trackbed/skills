"""Normalize Codex session events into prompts, commands, edits, and MCP calls.

Codex has saved this activity in several shapes:

- Paginated threads save `item_completed` events that hold the finished turn item.
- Legacy threads save `user_message`, `patch_apply_end`, and `mcp_tool_call_end` events, but no event for a finished
  command. Only the model's `response_item` call and its output show that one ran.
- Older releases also saved `exec_command_end`.

One thread can mix shapes, for example after a newer Codex resumes it. The format is defined in openai/codex,
`codex-rs/rollout/src/policy.rs` and `codex-rs/protocol/src/{items,protocol}.rs`.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from typing import Literal, NamedTuple, Union

from json_values import (
    JsonObject,
    JsonShapeError,
    as_list,
    as_object,
    as_str,
    object_field,
    string_field,
    string_list_field,
)
from transcripts import codex_command, decode_json_object, shell_command, text_blocks, tool_calls

COMMAND_TOOLS = frozenset(
    {"container.exec", "exec_command", "local_shell", "local_shell_call", "shell", "shell_command"}
)
SCRIPT_TOOL = "exec"
EDIT_TOOL = "apply_patch"
# Codex saves these as user messages; most are listed in codex-rs/thread-store/src/local/rollout_migration/rollback.rs.
INJECTED_PREFIXES = (
    "# AGENTS.md instructions for",
    "<environment_context>",
    "<goal_context>",
    "<recommended_plugins>",
    "<skill>",
    "<subagent_notification>",
    "<turn_aborted>",
    "<user_instructions>",
    "<user_shell_command>",
)

# A "script" is an `exec` call whose shell commands are computed at run time, so only its source is known.
ActionKind = Literal["command", "script", "edit", "mcp"]
Status = Literal["", "ok", "error", "declined"]

_SHELLS = frozenset({"bash", "sh", "zsh"})
_OUTPUT_START = re.compile(r"^Output:$", re.MULTILINE)
_EXIT_CODE = re.compile(r"^(?:Process exited with code|Exit code:) (-?\d+)\s*$", re.MULTILINE)
_JSON_EXIT_CODE = re.compile(r'"exit_code":\s*(-?\d+)')
_STILL_RUNNING = re.compile(r"^(?:Process running with session ID|Script running with cell ID) ", re.MULTILINE)
_SCRIPT_FAILED = re.compile(r"^Script (?:failed|terminated)$", re.MULTILINE)
_PATCHED_FILE = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+?)\s*$", re.MULTILINE)
_SCRIPT_SHELL_CALL = re.compile(r"\btools\.(?:exec_command|shell_command|shell)\s*\(")
# Both script patterns search `_js_code` output, where string contents are blank and `${` marks an interpolation. The
# string must be the whole value, so a command joined from parts does not match.
_SCRIPT_COMMAND = re.compile(
    r"""\s*\{(?:[^{}]*?,)?\s*["']?(?:cmd|command)["']?\s*:\s*("[^"]*"|'[^']*'|`[^`$]*`)\s*[,}]"""
)
_JS_TOKEN = re.compile(
    r"""//[^\n]*|/\*.*?(?:\*/|\Z)"""  # comment
    r"""|(?<=[(,=:\[!&|?;{])\s*/(?![/*])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/"""  # regular expression
    r"""|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'"""
    r"""|[`{}]""",
    re.DOTALL,
)
_JS_TEMPLATE_TEXT = re.compile(r"(?:\\.|\$(?!\{)|[^\\$`])*", re.DOTALL)
_JS_COMMAND_KEYS = frozenset({'"cmd"', "'cmd'", '"command"', "'command'"})
_JS_ESCAPE = re.compile(r"\\(?:u([0-9A-Fa-f]{4})|x([0-9A-Fa-f]{2})|(\r?\n)|(.))", re.DOTALL)
_JS_CONTROL = {"b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v", "0": "\0"}


class CodexPrompt(NamedTuple):
    """One user turn, with its text blocks kept apart."""

    timestamp: str
    blocks: list[str]


class CodexAction(NamedTuple):
    """One finished or attempted action; an empty status means the log does not say how it ended.

    `text` is the command line, the script source, the edited paths, or the `mcp__server__tool` name. `order` places the
    action among the session's events by its call when the log links the two, and otherwise by its completion. Actions
    can be reported late, so compare `order` to tell which came first.
    """

    timestamp: str
    kind: ActionKind
    text: str
    call_id: str = ""
    status: Status = ""
    exit_code: int | None = None
    output: str = ""
    stderr: str = ""
    order: int = 0

    @property
    def failed(self) -> bool:
        return self.status in ("error", "declined")


CodexRecord = Union[CodexPrompt, CodexAction]  # noqa: UP007 - evaluated at runtime on Python 3.8


class CodexNormalizer:
    """Turn a stream of Codex events into prompts and actions, counting each once.

    Pass every event to `feed`, then call `finish`. Both return the records that became certain. A malformed event
    raises `JsonShapeError` from `feed`, which can then take the next event.

    Within a turn, completed items win over the calls that started them. A call is reported from its output only when
    the turn has no completed item of its kind. One that is still running is held until the turn ends, because its item
    can follow. User messages in `response_item` records also carry injected context, so they count only in a turn that
    has no `UserMessage` item or `user_message` event.
    """

    def __init__(self) -> None:
        self._turn_id = ""
        self._events_fed = 0
        self._completed_kinds: set[str] = set()
        self._reported_calls: set[str] = set()
        self._open_calls: dict[str, list[CodexAction]] = {}
        self._running: list[CodexAction] = []
        self._unconfirmed: list[CodexPrompt] = []
        self._prompts_confirmed = False
        self._prompt_copies: Counter[tuple[str, str]] = Counter()
        self._reported_prompts: Counter[str] = Counter()

    def feed(self, event: JsonObject) -> list[CodexRecord]:
        self._events_fed += 1
        event_type = event.get("type")
        if event_type not in ("turn_context", "event_msg", "response_item"):
            return []
        payload = object_field(event, "payload")
        timestamp = string_field(event, "timestamp")
        kind = payload.get("type")
        if event_type == "turn_context" or kind in ("task_started", "turn_started"):
            return self._start_turn(as_str(payload.get("turn_id")))
        if event_type == "response_item":
            return self._response_item(event, payload, timestamp)
        if kind in ("task_complete", "turn_complete", "turn_aborted"):
            return self.finish()
        if kind == "user_message":
            return self._confirmed_prompt("event", CodexPrompt(timestamp, [string_field(payload, "message")]))
        if kind == "item_completed":
            item = object_field(payload, "item")
            if item.get("type") == "UserMessage":
                return self._confirmed_prompt("item", CodexPrompt(timestamp, text_blocks(item.get("content", []))))
            return self._completed(_completed_item(item, timestamp))
        return self._completed(_end_event(payload, timestamp))

    def finish(self) -> list[CodexRecord]:
        """Report what the current turn still holds."""
        return [*self._take_unconfirmed(), *self._take_open_actions()]

    def _start_turn(self, turn_id: str) -> list[CodexRecord]:
        if turn_id and turn_id == self._turn_id:
            return []
        records: list[CodexRecord] = list(self._take_open_actions())
        self._turn_id = turn_id
        self._completed_kinds.clear()
        self._prompts_confirmed = False
        self._prompt_copies.clear()
        self._reported_prompts.clear()
        return records

    def _response_item(self, event: JsonObject, payload: JsonObject, timestamp: str) -> list[CodexRecord]:
        kind = payload.get("type")
        if kind == "message":
            if payload.get("role") == "assistant":
                return list(self._take_unconfirmed())
            if payload.get("role") == "user" and not self._prompts_confirmed:
                self._unconfirmed.append(CodexPrompt(timestamp, text_blocks(payload.get("content", []))))
            return []
        if kind in ("function_call_output", "custom_tool_call_output"):
            return list(self._close_call(as_str(payload.get("call_id")), _output_text(payload.get("output"))))
        for call in tool_calls(event, "codex"):
            actions = [
                action._replace(order=self._events_fed)
                for action in _call_actions(call.name, call.input, payload, call.call_id, timestamp)
            ]
            if actions and call.call_id:
                self._open_calls[call.call_id] = actions
            elif actions:
                self._running.extend(actions)
            return list(self._take_unconfirmed())
        return []

    def _close_call(self, call_id: str, output: str) -> list[CodexAction]:
        actions = self._open_calls.pop(call_id, [])
        if not actions:
            return []
        header = _header(output)
        if _STILL_RUNNING.search(header):
            self._running.extend(actions)
            return []
        exit_code = _exit_code(header, output, actions)
        status: Status = "" if exit_code is None else "error" if exit_code else "ok"
        if not status and _SCRIPT_FAILED.search(header):
            status = "error"
        return self._report_calls(
            action._replace(status=status, exit_code=exit_code, output=_body(output)) for action in actions
        )

    def _take_open_actions(self) -> list[CodexAction]:
        held = [*self._running, *(action for actions in self._open_calls.values() for action in actions)]
        self._running.clear()
        self._open_calls.clear()
        return self._report_calls(held)

    def _report_calls(self, actions: Iterable[CodexAction]) -> list[CodexAction]:
        reported = [
            action
            for action in actions
            if ("command" if action.kind == "script" else action.kind) not in self._completed_kinds
        ]
        self._reported_calls.update(action.call_id for action in reported if action.call_id)
        return reported

    def _completed(self, action: CodexAction | None) -> list[CodexRecord]:
        if action is None:
            return []
        self._completed_kinds.add(action.kind)
        if action.call_id:
            if action.call_id in self._reported_calls:
                return []
            self._reported_calls.add(action.call_id)
        return [*self._take_unconfirmed(), action._replace(order=self._started_at(action.call_id))]

    def _started_at(self, call_id: str) -> int:
        """Place a completed action at its call when that call is still held, and otherwise at the current event."""
        held = [*self._open_calls.get(call_id, []), *self._running] if call_id else []
        return next((action.order for action in held if action.call_id == call_id), self._events_fed)

    def _confirmed_prompt(self, shape: str, prompt: CodexPrompt) -> list[CodexRecord]:
        self._prompts_confirmed = True
        self._unconfirmed.clear()
        return list(self._first_copy(shape, prompt))

    def _take_unconfirmed(self) -> list[CodexPrompt]:
        prompts = [
            prompt
            for held in self._unconfirmed
            if not next((block.lstrip() for block in held.blocks if block.strip()), "").startswith(INJECTED_PREFIXES)
            for prompt in self._first_copy("message", held)
        ]
        self._unconfirmed.clear()
        return prompts

    def _first_copy(self, shape: str, prompt: CodexPrompt) -> list[CodexPrompt]:
        """Drop a prompt that this turn already reported in another shape; the same shape twice is a repeat."""
        text = "".join(prompt.blocks).strip()
        if not text:
            return []
        self._prompt_copies[shape, text] += 1
        if self._prompt_copies[shape, text] <= self._reported_prompts[text]:
            return []
        self._reported_prompts[text] += 1
        return [prompt]


def _completed_item(item: JsonObject, timestamp: str) -> CodexAction | None:
    call_id = as_str(item.get("id"))
    kind = item.get("type")
    if kind == "CommandExecution":
        return _finished_command(item, call_id, timestamp)
    if kind == "FileChange":
        return _finished_edit(item, call_id, timestamp)
    if kind == "McpToolCall":
        return _finished_mcp_call(item, item, call_id, timestamp)
    return None


def _end_event(payload: JsonObject, timestamp: str) -> CodexAction | None:
    call_id = as_str(payload.get("call_id"))
    kind = payload.get("type")
    if kind == "exec_command_end":
        return _finished_command(payload, call_id, timestamp)
    if kind == "patch_apply_end":
        return _finished_edit(payload, call_id, timestamp)
    if kind == "mcp_tool_call_end":
        return _finished_mcp_call(payload, object_field(payload, "invocation"), call_id, timestamp)
    return None


def _status(value: object) -> Status:
    if value == "declined":
        return "declined"
    if value == "failed":
        return "error"
    return "" if value in ("in_progress", "inProgress") else "ok"


def _finished_command(source: JsonObject, call_id: str, timestamp: str) -> CodexAction | None:
    command = string_list_field(source, "command")
    # Input typed into a running command repeats that command's line.
    if not command or source.get("source") == "unified_exec_interaction":
        return None
    is_shell = len(command) >= 3 and command[0].rsplit("/", 1)[-1] in _SHELLS and command[1] in ("-c", "-lc")
    text = command[2] if is_shell else shell_command(command)
    if not text:
        return None
    output = as_str(source.get("aggregated_output"))
    recorded = source.get("exit_code")
    exit_code = recorded if isinstance(recorded, int) else _header_exit_code(_header(output))
    status = _status(source.get("status"))
    if exit_code and status != "declined":
        status = "error"
    return CodexAction(timestamp, "command", text, call_id, status, exit_code, output, as_str(source.get("stderr")))


def _finished_edit(source: JsonObject, call_id: str, timestamp: str) -> CodexAction:
    status: Status = "error" if source.get("success") is False else "ok"
    if "status" in source:
        status = _status(source["status"])
    return CodexAction(
        timestamp,
        "edit",
        ", ".join(object_field(source, "changes")),
        call_id,
        status,
        output=as_str(source.get("stdout")),
        stderr=as_str(source.get("stderr")),
    )


def _finished_mcp_call(source: JsonObject, target: JsonObject, call_id: str, timestamp: str) -> CodexAction:
    # An end event wraps its result as {"Ok": result} or {"Err": message}; an item has separate result and error fields.
    wrapped = as_object(source.get("result"))
    result = as_object(wrapped.get("Ok", wrapped))
    message = as_str(as_object(source.get("error")).get("message")) or as_str(wrapped.get("Err"))
    status = _status(source.get("status"))
    if message or result.get("isError") is True or result.get("is_error") is True:
        status = "error"
    name = f"mcp__{string_field(target, 'server')}__{string_field(target, 'tool')}"
    return CodexAction(timestamp, "mcp", name, call_id, status, output=message or _output_text(result.get("content")))


def _call_actions(
    name: str, tool_input: object, payload: JsonObject, call_id: str, timestamp: str
) -> list[CodexAction]:
    """Read what a call attempts; an `exec` script can hold several shell commands."""
    if name in COMMAND_TOOLS:
        if isinstance(tool_input, str) and tool_input:
            decode_json_object(tool_input)  # `codex_command` reads malformed arguments as empty.
        command = codex_command(payload)
        return [CodexAction(timestamp, "command", command, call_id)] if command else []
    if name == SCRIPT_TOOL:
        kind, texts = _script_commands(as_str(tool_input))
        return [CodexAction(timestamp, kind, text, call_id) for text in texts]
    if name == EDIT_TOOL:
        paths = _PATCHED_FILE.findall(_patch_text(tool_input))
        return [CodexAction(timestamp, "edit", ", ".join(paths), call_id)]
    namespace = as_str(payload.get("namespace")).rstrip("_")
    full_name = f"{namespace}__{name}" if namespace.startswith("mcp__") else name
    return [CodexAction(timestamp, "mcp", full_name, call_id)] if full_name.startswith("mcp__") else []


def _script_commands(source: str) -> tuple[ActionKind, list[str]]:
    """Find the literal shell commands in an `exec` script, or return the script when it computes them all."""
    code = _js_code(source)
    calls = list(_SCRIPT_SHELL_CALL.finditer(code))
    literals = [source[slice(*match.span(1))] for call in calls if (match := _SCRIPT_COMMAND.match(code, call.end()))]
    if literals:
        return "command", [_decode_literal(literal) for literal in literals]
    return "script", [source.strip()] if calls else []


def _js_code(source: str) -> str:
    """Blank comments, regular expressions, and string contents, so that only running code can match.

    Offsets stay the same. Code inside a template's `${}` is kept, because it runs, and so are quoted command keys.
    """
    parts: list[str] = []
    open_braces: list[int] = []  # Nested `{` count for each `${` being read.
    position = 0
    while token := _JS_TOKEN.search(source, position):
        text = token[0]
        parts.append(source[position : token.start()])
        position = token.end()
        in_template = text == "`"
        if text == "{" and open_braces:
            open_braces[-1] += 1
        elif text == "}" and open_braces:
            if open_braces[-1]:
                open_braces[-1] -= 1
            else:
                open_braces.pop()
                in_template = True
        elif len(text) > 1 and text not in _JS_COMMAND_KEYS:
            edge = text[0] if text[0] in "\"'" else " "
            text = edge + " " * (len(text) - 2) + edge
        parts.append(text)
        if in_template:
            template = _JS_TEMPLATE_TEXT.match(source, position)
            end = template.end() if template else position
            parts.append(" " * (end - position))
            interpolates = source.startswith("${", end)
            if interpolates:
                open_braces.append(0)
            position = end + (2 if interpolates else 1)
            parts.append(source[end:position])
    return "".join([*parts, source[position:]])


def _decode_literal(literal: str) -> str:
    text = _JS_ESCAPE.sub(_unescape, literal[1:-1])
    # JavaScript writes one emoji as two escapes, which printing rejects until they are joined.
    return text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")


def _unescape(match: re.Match[str]) -> str:
    code = match[1] or match[2]
    if code:
        return chr(int(code, 16))
    return "" if match[3] else _JS_CONTROL.get(match[4], match[4])


def _patch_text(tool_input: object) -> str:
    text = as_str(tool_input)
    try:
        return as_str(decode_json_object(text).get("input"))
    except JsonShapeError:
        return text


def _output_text(value: object) -> str:
    """Join the text of a tool output saved as a string, a list of blocks, or an object that holds either."""
    if isinstance(value, dict):
        return _output_text(value.get("content"))
    if isinstance(value, list):
        return "\n".join(as_str(as_object(block).get("text")) for block in as_list(value))
    return as_str(value)


def _header(output: str) -> str:
    """Keep the status lines Codex puts before a command's own output."""
    marker = _OUTPUT_START.search(output)
    return output[: marker.start()] if marker else output


def _body(output: str) -> str:
    """Drop the status lines, and unwrap a result that was saved as JSON."""
    marker = _OUTPUT_START.search(output)
    body = output[marker.end() :].strip() if marker else output
    try:
        return as_str(decode_json_object(body).get("output")) or body
    except JsonShapeError:
        return body


def _header_exit_code(header: str) -> int | None:
    match = _EXIT_CODE.search(header)
    return int(match[1]) if match else None


def _exit_code(header: str, output: str, actions: Sequence[CodexAction]) -> int | None:
    """Read the exit code that applies to every action of one call, or None when the output does not settle it."""
    code = _header_exit_code(header)
    if code is not None or actions[0].kind not in ("command", "edit"):
        return code
    codes = [int(match) for match in _JSON_EXIT_CODE.findall(output)]
    # A script prints results in any order, so differing codes cannot be matched to commands.
    return codes[0] if len(codes) == len(actions) and len(set(codes)) == 1 else None
