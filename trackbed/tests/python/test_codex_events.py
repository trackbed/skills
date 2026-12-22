"""Codex log shapes, checked through the normalizer and every script that reads it.

All records are synthetic. Their field names follow openai/codex `protocol/src/items.rs` and `protocol/src/protocol.rs`.
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
SESSION_SCRIPTS = PLUGIN_ROOT / "skills" / "session:automate-repeats" / "scripts"
SIGNALS = PLUGIN_ROOT / "skills" / "code:audit-practice" / "scripts" / "session-signals.py"
sys.path.insert(0, str(PLUGIN_ROOT / "scripts" / "lib"))

from codex_events import CodexAction, CodexNormalizer, CodexPrompt  # noqa: E402

REPO = "/work/demo"
PROMPT = "$trackbed:qa check the synthetic cart page"
READ_SKILL = "sed -n 1,80p /home/demo/.codex/skills/trackbed:qa/SKILL.md"
INJECTED = "<environment_context>\n  <cwd>/work/demo</cwd>\n</environment_context>"


def record(kind: str, payload: dict[str, Any]) -> dict[str, Any]:
    return {"timestamp": "2026-12-01T10:00:00.000Z", "type": kind, "payload": payload}


def event(kind: str, **fields: Any) -> dict[str, Any]:
    return record("event_msg", {"type": kind, **fields})


def response(kind: str, **fields: Any) -> dict[str, Any]:
    return record("response_item", {"type": kind, **fields})


def item(kind: str, **fields: Any) -> dict[str, Any]:
    return event("item_completed", item={"type": kind, **fields})


def user_message(text: str) -> dict[str, Any]:
    return response("message", role="user", content=[{"type": "input_text", "text": text}])


def user_item(text: str) -> dict[str, Any]:
    return item("UserMessage", id="u", content=[{"type": "text", "text": text, "text_elements": []}])


def command_item(call_id: str, command: str, exit_code: int = 0, **fields: Any) -> dict[str, Any]:
    fields = {"status": "failed" if exit_code else "completed", "source": "unified_exec_startup", **fields}
    return item("CommandExecution", id=call_id, command=["/bin/zsh", "-lc", command], exit_code=exit_code, **fields)


def exec_call(call_id: str, source: str) -> dict[str, Any]:
    return response("custom_tool_call", call_id=call_id, name="exec", input=source)


def exec_output(call_id: str, *results: str, status: str = "Script completed") -> dict[str, Any]:
    texts = [f"{status}\nWall time 0.1 seconds\nOutput:\n", *results]
    blocks = [{"type": "input_text", "text": text} for text in texts]
    return response("custom_tool_call_output", call_id=call_id, output=blocks)


def shell_call(call_id: str, command: str) -> dict[str, Any]:
    return response("function_call", call_id=call_id, name="exec_command", arguments=json.dumps({"cmd": command}))


def shell_output(call_id: str, exit_code: int, output: str = "") -> dict[str, Any]:
    text = f"Chunk ID: ab12\nWall time: 0.1000 seconds\nProcess exited with code {exit_code}\nOutput:\n{output}"
    return response("function_call_output", call_id=call_id, output=text)


def turn(turn_id: str) -> list[dict[str, Any]]:
    return [event("task_started", turn_id=turn_id), record("turn_context", {"turn_id": turn_id, "cwd": REPO})]


META = record("session_meta", {"id": "synthetic", "cwd": REPO})
REPLY = response("message", role="assistant", content=[{"type": "output_text", "text": "The synthetic run is done."}])

# One prompt, a skill read, an edit, a failing test run, and a failing MCP call, in each shape Codex saves.
PAGINATED = [
    META,
    *turn("t1"),
    user_message(INJECTED),
    user_message(PROMPT),
    user_item(PROMPT),
    exec_call("c1", "await Promise.all(commands.map(cmd => tools.exec_command({cmd})))"),
    command_item("exec-1", READ_SKILL),
    item("FileChange", id="exec-2", status="completed", changes={"cart.py": {"type": "add", "content": ""}}),
    command_item("exec-3", "pytest -q", 1, aggregated_output="1 failed"),
    item(
        "McpToolCall",
        id="exec-4",
        server="demo",
        tool="lookup",
        arguments={},
        status="failed",
        error={"message": "no such cart"},
    ),
    exec_output("c1", "done"),
    REPLY,
    event("task_complete", turn_id="t1"),
]
LEGACY = [
    META,
    *turn("t1"),
    user_message(INJECTED),
    user_message(PROMPT),
    event("user_message", message=PROMPT),
    exec_call("c1", f'const r = await tools.exec_command({{cmd: "{READ_SKILL}"}}); text(r)'),
    exec_output("c1", '{"chunk_id":"ab12","exit_code":0,"output":"# QA"}'),
    response("custom_tool_call", call_id="c2", name="apply_patch", input="*** Begin Patch\n*** Add File: cart.py\n"),
    event("patch_apply_end", call_id="c2", success=True, status="completed", changes={"cart.py": {"type": "add"}}),
    response("custom_tool_call_output", call_id="c2", output="Exit code: 0\nWall time: 0 seconds\nOutput:\nSuccess."),
    shell_call("c3", "pytest -q"),
    shell_output("c3", 1, "1 failed"),
    response("function_call", call_id="c4", name="mcp__demo__lookup", arguments="{}"),
    event(
        "mcp_tool_call_end",
        call_id="c4",
        invocation={"server": "demo", "tool": "lookup"},
        result={"Err": "no such cart"},
    ),
    response("function_call_output", call_id="c4", output="no such cart"),
    REPLY,
    event("task_complete", turn_id="t1"),
]
# Every action appears both as a call and as an item, and the prompt in all three shapes.
MIXED = [
    *LEGACY[:6],
    user_item(PROMPT),
    LEGACY[6],
    command_item("exec-1", READ_SKILL),
    *LEGACY[7:12],
    command_item("c3", "pytest -q", 1, aggregated_output="1 failed"),
    *LEGACY[12:],
]
SHAPES = {"paginated": PAGINATED, "legacy": LEGACY, "mixed": MIXED}


def normalize(records: list[dict[str, Any]]) -> list[CodexPrompt | CodexAction]:
    normalizer = CodexNormalizer()
    found = [found for entry in records for found in normalizer.feed(entry)]
    return found + normalizer.finish()


def actions(records: list[dict[str, Any]]) -> list[tuple[str, str, str]]:
    return [(found.kind, found.text, found.status) for found in normalize(records) if isinstance(found, CodexAction)]


def prompts(records: list[dict[str, Any]]) -> list[str]:
    return ["".join(found.blocks) for found in normalize(records) if isinstance(found, CodexPrompt)]


class CodexEventTests(unittest.TestCase):
    def run_script(self, script: Path, records: list[dict[str, Any]], *args: str) -> str:
        result = subprocess.run(
            [sys.executable, "-B", str(script), *args],
            input="".join(json.dumps(entry) + "\n" for entry in records),
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_every_shape_yields_the_same_prompt_and_actions(self) -> None:
        for shape, records in SHAPES.items():
            with self.subTest(shape=shape):
                self.assertEqual(prompts(records), [PROMPT])
                self.assertEqual(
                    actions(records),
                    [
                        ("command", READ_SKILL, "ok"),
                        ("edit", "cart.py", "ok"),
                        ("command", "pytest -q", "error"),
                        ("mcp", "mcp__demo__lookup", "error"),
                    ],
                )

    def test_skeleton_reports_every_shape_alike(self) -> None:
        for shape, records in SHAPES.items():
            with self.subTest(shape=shape):
                output = self.run_script(SESSION_SCRIPTS / "extract-skeleton.py", records)
                self.assertIn(f"[user] {PROMPT}\n", output)
                self.assertIn("[tool] apply_patch cart.py -> ok\n", output)
                self.assertIn("[tool] exec pytest -q -> error(exit 1)\n", output)
                self.assertNotIn("environment_context", output)
                meta = json.loads(output.splitlines()[-1])
                self.assertEqual(
                    {key: meta[key] for key in ("user", "assistant", "tool", "parse_errors")},
                    {"user": 1, "assistant": 1, "tool": 4, "parse_errors": 0},
                )

    def test_errors_report_every_shape_alike(self) -> None:
        for shape, records in SHAPES.items():
            with self.subTest(shape=shape):
                output = self.run_script(SESSION_SCRIPTS / "extract-errors.py", records)
                self.assertIn("[error] exit=1 cmd=pytest -q: 1 failed\n", output)
                self.assertIn("[error] mcp__demo__lookup: no such cart\n", output)
                self.assertEqual(json.loads(output.splitlines()[-1])["errors_found"], 2)

    def test_skill_usage_counts_the_prompt_and_the_read_once_each(self) -> None:
        for shape, records in SHAPES.items():
            with self.subTest(shape=shape):
                output = self.run_script(
                    SESSION_SCRIPTS / "extract-skill-usage.py", records, "--known-skill", "trackbed:qa"
                )
                evidence = json.loads(output)
                self.assertEqual(evidence["skills"], ["trackbed:qa"])
                self.assertEqual(evidence["skill_events"], 2)
                self.assertEqual(evidence["unknown_skill_events"], 0)
                self.assertEqual(evidence["parse_errors"], 0)

    def test_practice_signals_count_every_shape_alike(self) -> None:
        for shape, records in SHAPES.items():
            with self.subTest(shape=shape), tempfile.TemporaryDirectory() as directory:
                log = Path(directory) / "rollout.jsonl"
                log.write_text("".join(json.dumps(entry) + "\n" for entry in records), encoding="utf-8")
                args = ("--cwd-prefix", REPO, "--claude-projects", f"{directory}/none", "--codex-sessions", directory)
                summary = json.loads(self.run_script(SIGNALS, [], *args))
                self.assertEqual(summary["prompts"]["total"], 1)
                self.assertEqual(summary["changes"]["edits"], 1)
                self.assertEqual(summary["changes"]["median_exploration_calls_before_first_edit"], 1)
                self.assertEqual(summary["verification"]["check_runs"], 1)
                self.assertEqual(summary["verification"]["sessions_ending_after_unchecked_edits"], 0)
                self.assertEqual(summary["diagnostics"]["unparsed_lines"], 0)

    def test_a_resumed_thread_keeps_turns_saved_in_the_other_shape(self) -> None:
        old_turn = [*turn("t1"), user_item("first request"), command_item("a", "make build")]
        new_turn = [
            *turn("t2"),
            user_message("second request"),
            event("user_message", message="second request"),
            shell_call("b", "make test"),
            shell_output("b", 0),
        ]
        records = [META, *old_turn, *new_turn]
        self.assertEqual(prompts(records), ["first request", "second request"])
        self.assertEqual(actions(records), [("command", "make build", "ok"), ("command", "make test", "ok")])

    def test_a_prompt_typed_twice_counts_twice_in_every_shape(self) -> None:
        both = [entry for _ in range(2) for entry in (event("user_message", message="continue"), user_item("continue"))]
        self.assertEqual(prompts([META, *turn("t1"), *both]), ["continue"] * 2)

    def test_response_messages_are_prompts_only_when_no_event_confirms_them(self) -> None:
        records = [META, *turn("t1"), user_message(INJECTED), user_message("only copy"), REPLY]
        self.assertEqual(prompts(records), ["only copy"])

    def test_a_confirmed_prompt_does_not_hide_a_later_turn_without_events(self) -> None:
        injected = [user_message(f"<{tag}>\nsynthetic\n</{tag}>") for tag in ("turn_aborted", "skill")]
        for first in (user_item("first request"), event("user_message", message="first request")):
            with self.subTest(first=first["payload"]["type"]):
                records = [META, *turn("t1"), user_message("first request"), first, REPLY]
                records += [*turn("t2"), *injected, user_message("second request"), REPLY]
                self.assertEqual(prompts(records), ["first request", "second request"])

    def test_a_running_call_waits_for_its_item(self) -> None:
        call = [META, *turn("t1"), exec_call("c1", 'tools.exec_command({cmd: "make test"})')]
        running = exec_output("c1", status="Script running with cell ID 7")
        self.assertEqual(actions([*call, running]), [("command", "make test", "")])
        self.assertEqual(
            actions([*call, running, command_item("exec-1", "make test", 2)]), [("command", "make test", "error")]
        )

    def test_a_check_started_before_the_last_edit_leaves_it_unchecked(self) -> None:
        start = [META, *turn("t1")]
        check = [
            shell_call("c1", "pytest -q"),
            response("function_call_output", call_id="c1", output="Process running with session ID 7\nOutput:\n"),
        ]
        finished = event("exec_command_end", call_id="c1", command=["pytest", "-q"], exit_code=0)
        edit = LEGACY[7:10]
        cases = {
            "held to the turn end": ([*start, *check, *edit], 1),
            "finished after the edit": ([*start, *check, *edit, finished], 1),
            "started after the edit": ([*start, *edit, *check], 0),
        }
        for name, (records, unchecked) in cases.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as directory:
                log = Path(directory) / "rollout.jsonl"
                log.write_text("".join(json.dumps(entry) + "\n" for entry in records), encoding="utf-8")
                args = ("--cwd-prefix", REPO, "--claude-projects", f"{directory}/none", "--codex-sessions", directory)
                verification = json.loads(self.run_script(SIGNALS, [], *args))["verification"]
                self.assertEqual(verification["check_runs"], 1)
                self.assertEqual(verification["sessions_ending_after_unchecked_edits"], unchecked)

    def test_input_typed_into_a_running_command_is_not_another_command(self) -> None:
        records = [
            command_item("a", "python3", source="unified_exec_interaction"),
            command_item("a", "python3"),
        ]
        self.assertEqual(actions(records), [("command", "python3", "ok")])

    def test_declined_commands_are_failures(self) -> None:
        records = [META, command_item("a", "rm -r build", -1, status="declined")]
        self.assertEqual(actions(records), [("command", "rm -r build", "declined")])
        output = self.run_script(SESSION_SCRIPTS / "extract-errors.py", records)
        self.assertEqual(json.loads(output.splitlines()[-1])["errors_found"], 1)

    def test_exec_scripts_yield_their_literal_commands(self) -> None:
        cases: tuple[tuple[str, list[tuple[str, str, str]]], ...] = (
            (
                """await tools.exec_command({workdir: "/w", 'cmd': 'echo \\'hi\\'\\nls'})""",
                [("command", "echo 'hi'\nls", "")],
            ),
            (
                "tools.exec_command({cmd:`ls`}); tools.exec_command({cmd:`pwd`})",
                [("command", "ls", ""), ("command", "pwd", "")],
            ),
            ('tools.exec_command({cmd: "echo \\ud83d\\ude00"})', [("command", "echo \U0001f600", "")]),
            ("a.map(cmd => tools.exec_command({cmd}))", [("script", "a.map(cmd => tools.exec_command({cmd}))", "")]),
            ('text({cmd: "cat notes"}); tools.update_plan({})', []),
        )
        for source, expected in cases:
            with self.subTest(source=source):
                self.assertEqual(actions([META, exec_call("c1", source), exec_output("c1")]), expected)

    def test_exec_scripts_ignore_calls_that_do_not_run(self) -> None:
        call = 'tools.exec_command({cmd: "pytest -q"})'
        real = 'tools.exec_command({cmd: "ls"})'
        for source in (f"// {call}", f"/* {call}\n*/", f"text('{call}')", f"text(`{call}`)"):
            with self.subTest(source=source):
                self.assertEqual(actions([META, exec_call("c1", source)]), [])
                self.assertEqual(actions([META, exec_call("c1", f"{source}\n{real}")]), [("command", "ls", "")])

    def test_exec_scripts_keep_calls_next_to_quotes_and_slashes(self) -> None:
        call = 'tools.exec_command({/* list */ cmd: "ls // {a}", workdir: "/w"})'
        for source in (
            f"text(`${{(await {call}).output}} it's`)",
            f"text(`a ${{[1].map(n => {{ return `${{n}}`; }})}} b`); {call}",
            f"const url = 'https://example.com'; {call}",
            f"x.split(/[`'\"/]/); {call}",
            f"const half = 4 / 2; {call}",
        ):
            with self.subTest(source=source):
                self.assertEqual(actions([META, exec_call("c1", source)]), [("command", "ls // {a}", "")])

    def test_exec_scripts_with_computed_commands_stay_scripts(self) -> None:
        for value in ('"git " + verb', "`git ${verb}`", '"git ".concat(verb)', 'fast ? "ls" : "pwd"'):
            with self.subTest(value=value):
                source = f"tools.exec_command({{cmd: {value}}})"
                self.assertEqual(actions([META, exec_call("c1", source)]), [("script", source, "")])

    def test_differing_exit_codes_in_one_script_stay_unknown(self) -> None:
        call = exec_call("c1", 'tools.exec_command({cmd:"a"}); tools.exec_command({cmd:"b"})')
        for codes, status in (((0, 0), "ok"), ((0, 1), ""), ((2, 2), "error")):
            with self.subTest(codes=codes):
                output = exec_output("c1", *(f'{{"exit_code":{code},"output":""}}' for code in codes))
                self.assertEqual([found[2] for found in actions([META, call, output])], [status, status])

    def test_command_output_cannot_pass_for_the_exit_status(self) -> None:
        records = [META, shell_call("c1", "cat log"), shell_output("c1", 0, "Process exited with code 9")]
        self.assertEqual(actions(records), [("command", "cat log", "ok")])

    def test_dollar_names_count_only_when_they_open_a_codex_prompt(self) -> None:
        link = "[$trackbed:qa](/home/demo/.codex/skills/qa/SKILL.md) now"
        for text, expected in ((link, 1), ("$trackbed:qa", 1), ("run $trackbed:qa", 0), ("$5 is enough", 0)):
            with self.subTest(text=text):
                output = self.run_script(
                    SESSION_SCRIPTS / "extract-skill-usage.py", [META, user_item(text)], "--known-skill", "trackbed:qa"
                )
                self.assertEqual(json.loads(output)["skill_events"], expected)
        claude = [{"type": "user", "message": {"content": "$trackbed:qa now"}}]
        output = self.run_script(SESSION_SCRIPTS / "extract-skill-usage.py", claude, "--known-skill", "trackbed:qa")
        self.assertEqual(json.loads(output)["skill_events"], 0)


if __name__ == "__main__":
    unittest.main()
