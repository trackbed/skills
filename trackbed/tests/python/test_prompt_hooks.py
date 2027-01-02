"""Tests for the hooks that read prompts: `skill-usage-stats` and `conductor-slash-command`.

The file runs on Python 3.8 (see `make test-python38-compatibility`).
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest
from collections.abc import Mapping
from pathlib import Path
from unittest import mock

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
EMPTY_RESPONSE = "{}"
SPELLINGS = PLUGIN_ROOT / "scripts" / "lib" / "skill-name-spellings.json"

sys.path.insert(0, str(PLUGIN_ROOT / "scripts" / "lib"))
from skill_frontmatter import frontmatter_boolean_value, frontmatter_values  # noqa: E402

sys.path.insert(0, str(PLUGIN_ROOT / "hooks" / "lib"))
from hook_runtime import conductor_slash_command, host, skill_usage_stats  # noqa: E402


def plugin_root_with(test: unittest.TestCase, skills: dict[str, str], manifest: str = ".claude-plugin") -> Path:
    """Build a minimal plugin root from skill folder names and their extra frontmatter."""
    root = Path(tempfile.mkdtemp()).resolve()
    test.addCleanup(shutil.rmtree, str(root))
    (root / manifest).mkdir()
    (root / manifest / "plugin.json").write_text("{}")
    for folder, frontmatter in skills.items():
        (root / "skills" / folder).mkdir(parents=True)
        (root / "skills" / folder / "SKILL.md").write_text(f"---\nname: {folder}\n{frontmatter}---\n# Body\n")
    return root


class HostTest(unittest.TestCase):
    def test_detects_the_platform_in_order_of_precedence(self) -> None:
        rollout = "/home/u/.codex/sessions/2026/10/10/rollout-2026-10-10T09-00-00-abc.jsonl"
        transcript = "/home/u/.claude/projects/repo/abc.jsonl"
        claude = {"CLAUDECODE": "1"}
        override = {"TRACKBED_AGENT_PLATFORM": "env-value", "CLAUDECODE": "1"}
        cases: list[tuple[dict[str, object], dict[str, str], str]] = [
            ({"platform": "custom", "turn_id": "turn-1"}, override, "custom"),
            ({"turn_id": "turn-1"}, override, "env-value"),
            ({"platform": "", "turn_id": "turn-1"}, {"TRACKBED_AGENT_PLATFORM": ""}, "codex"),
            ({"turn_id": "turn-1"}, claude, "codex"),
            ({"transcript_path": rollout}, claude, "codex"),
            ({"turn_id": "", "transcript_path": transcript}, claude, "claude-code"),
            ({"transcript_path": None, "turn_id": 7}, {}, ""),
            ({}, {"CLAUDECODE": "0"}, ""),
        ]
        for event, env, expected in cases:
            with self.subTest(event=event, env=env), mock.patch.dict(os.environ, env, clear=True):
                self.assertEqual(host.detect_platform(event), expected)

    def test_strips_everything_up_to_the_last_conductor_block(self) -> None:
        self.assertEqual(host.strip_conductor_instructions("$trackbed:qa"), "$trackbed:qa")
        self.assertEqual(
            host.strip_conductor_instructions("<system_instruction>a</system_instruction> b </system_instruction>tail"),
            "tail",
        )

    def test_finds_exact_skill_folders_and_unique_hyphenated_ids(self) -> None:
        folders = ("pr:create", "qa", "some-domain:action", "some:domain-action")
        root = plugin_root_with(self, dict.fromkeys(folders, ""))
        skills = root / "skills"
        (skills / "not-a-folder").write_text("")
        for typed, expected in (
            ("pr:create", "pr:create"),
            ("pr-create", "pr:create"),
            ("qa", "qa"),
            ("some-domain-action", None),
            ("not-a-folder", None),
            ("missing", None),
        ):
            with self.subTest(typed=typed):
                self.assertEqual(host.find_skill_folder(str(skills), typed), expected)
        (skills / "pr-create").mkdir()
        self.assertEqual(host.find_skill_folder(str(skills), "pr-create"), "pr-create")


class ConductorSlashCommandTest(unittest.TestCase):
    BLOCK = "<system_instruction>\nYou are working inside Conductor.\n</system_instruction>\n\n"

    def respond(self, root: Path, prompt: object, **fields: object) -> str:
        event = {"hook_event_name": "UserPromptSubmit", "prompt": prompt, **fields}
        env = {"CLAUDECODE": "1", "CLAUDE_PLUGIN_ROOT": str(root)}
        with mock.patch.dict(os.environ, env, clear=True):
            return conductor_slash_command.run(json.dumps(event).encode())

    def context(self, root: Path, prompt: str) -> str:
        output = json.loads(self.respond(root, prompt))["hookSpecificOutput"]
        self.assertEqual(output["hookEventName"], "UserPromptSubmit")
        return output["additionalContext"]

    def test_only_a_command_after_the_conductor_block_can_match(self) -> None:
        self.assertTrue(conductor_slash_command.could_match(b"<x>\n</system_instruction>\n/trackbed:qa"))
        self.assertFalse(conductor_slash_command.could_match(b"/trackbed:qa </system_instruction>"))
        self.assertFalse(conductor_slash_command.could_match(b"/trackbed:qa"))

    def test_parses_a_command_typed_after_the_instruction_blocks(self) -> None:
        attached = "<system_instruction>\nAttached files\n</system_instruction>\n\n"
        self.assertEqual(
            conductor_slash_command.parse_leading_command(
                f"{self.BLOCK}{attached}  /trackbed:pr:github-review 8704 --stack\nfocus on tests"
            ),
            ("/trackbed:pr:github-review", "pr:github-review", "8704 --stack\nfocus on tests"),
        )

    def test_separates_commands_by_javascript_whitespace(self) -> None:
        parse = conductor_slash_command.parse_leading_command
        self.assertEqual(parse(f"\ufeff{self.BLOCK}\ufeff/trackbed:qa\ufeff8704\ufeff"), ("/trackbed:qa", "qa", "8704"))
        for separator in ("\x85", "\x1c"):
            with self.subTest(separator=separator):
                self.assertIsNone(parse(f"{self.BLOCK}{separator}/trackbed:qa"))
                self.assertIsNone(parse(f"{self.BLOCK}/trackbed:qa{separator}8704"))

    def test_ignores_prompts_without_a_leading_command(self) -> None:
        for prompt in (
            "/trackbed:pr:create",
            f"Please run {self.BLOCK}/trackbed:pr:create",
            f"{self.BLOCK}Run /trackbed:pr:create later",
            f"{self.BLOCK}/trackbed:pr:create/extra",
            f"{self.BLOCK}/other:pr:create",
            "<system_instruction>never closed /trackbed:pr:create",
        ):
            with self.subTest(prompt=prompt):
                self.assertIsNone(conductor_slash_command.parse_leading_command(prompt))

    def test_skips_skills_the_user_cannot_invoke_in_claude_code(self) -> None:
        root = plugin_root_with(
            self,
            {
                "domain:background": "user-invocable: false\n",
                "domain:codex-only": "trackbed-platforms: [codex]\n",
                "domain:both": "trackbed-platforms: [claude-code, codex]\n",
            },
        )
        self.assertIsNone(conductor_slash_command.find_skill(str(root), "domain:background"))
        self.assertIsNone(conductor_slash_command.find_skill(str(root), "domain:codex-only"))
        self.assertEqual(conductor_slash_command.find_skill(str(root), "domain:both"), "domain:both")

    def test_decodes_visibility_and_platforms_before_adding_context(self) -> None:
        cases = (
            ("user-invocable: false", False),
            ('user-invocable: "false"', False),
            ("trackbed-platforms: [codex]", False),
            ("trackbed-platforms:\n  - codex", False),
            ("trackbed-platforms: [claude-code, codex]", True),
            ("trackbed-platforms: [codex,\n  claude-code\n]", True),
            ("trackbed-platforms: [claude-code] # enabled", True),
            ("trackbed-platforms:\n  - claude-code # enabled", True),
            ('trackbed-platforms: ["codex # comment", claude-code]', True),
            ('trackbed-platforms:\n  - "claude-code # quoted"', False),
            ('trackbed-platforms: ["claude-code", "codex"]', True),
            ('user-invocable: "TRUE"\ntrackbed-platforms:\n  - Claude-Code', True),
            ("user-invocable: maybe", False),
            ("user-invocable: true\nuser-invocable: false", False),
            ("trackbed-platforms: claude-code", False),
            ("trackbed-platforms: [claude-code, false]", False),
        )
        for fields, visible in cases:
            with self.subTest(fields=fields):
                root = plugin_root_with(self, {"kit:read": fields + "\n"})
                response = self.respond(root, f"{self.BLOCK}/trackbed:kit:read")
                self.assertEqual("additionalContext" in response, visible)

    def test_resolves_every_shipped_user_invocable_skill_by_both_spellings(self) -> None:
        for skill in (PLUGIN_ROOT / "skills").iterdir():
            source = (skill / "SKILL.md").read_text(encoding="utf-8")
            fields = frontmatter_values(source)
            platforms = fields.get("trackbed-platforms", ["claude-code"])
            assert isinstance(platforms, list)
            hidden = frontmatter_boolean_value(fields, "user-invocable") is False or "claude-code" not in [
                platform.lower() for platform in platforms
            ]
            for typed in (skill.name, skill.name.replace(":", "-")):
                with self.subTest(typed=typed):
                    self.assertEqual(
                        conductor_slash_command.find_skill(str(PLUGIN_ROOT), typed), None if hidden else skill.name
                    )

    def test_tells_the_model_to_run_the_typed_skill(self) -> None:
        root = plugin_root_with(self, {"pr:github-review": ""})
        context = self.context(root, f"{self.BLOCK}/trackbed:pr-github-review 8704")
        skill_dir = root / "skills" / "pr:github-review"
        for expected in (
            "starts with the slash command `/trackbed:pr-github-review`",
            "skill `trackbed:pr:github-review`",
            f"Read `{skill_dir / 'SKILL.md'}`",
            f"Base directory for this skill: {skill_dir}",
            f"`${{CLAUDE_PLUGIN_ROOT}}` means `{root}`",
            "<arguments>\n8704\n</arguments>",
            "Do not call the Skill tool for this skill",
        ):
            self.assertIn(expected, context)
        without_arguments = self.context(root, f"{self.BLOCK}/trackbed:pr:github-review")
        self.assertIn("`$ARGUMENTS` is empty", without_arguments)
        self.assertNotIn("<arguments>", without_arguments)

    def test_stays_silent_outside_a_claude_code_plugin_or_on_other_events(self) -> None:
        prompt = f"{self.BLOCK}/trackbed:qa"
        root = plugin_root_with(self, {"qa": ""})
        codex_root = plugin_root_with(self, {"qa": ""}, manifest=".codex-plugin")
        self.assertNotEqual(self.respond(root, prompt), EMPTY_RESPONSE)
        self.assertEqual(self.respond(codex_root, prompt), EMPTY_RESPONSE)
        self.assertEqual(self.respond(root, prompt, turn_id="turn-1"), EMPTY_RESPONSE)
        self.assertEqual(self.respond(root, prompt, hook_event_name="PreToolUse"), EMPTY_RESPONSE)
        self.assertEqual(self.respond(root, [prompt]), EMPTY_RESPONSE)
        self.assertEqual(self.respond(root, f"{self.BLOCK}/trackbed:missing"), EMPTY_RESPONSE)


class SkillUsageStatsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.temp))
        self.log = self.temp / "logs" / "diagnostics.log"
        self.usage = self.temp / "state" / "trackbed" / "skill-usage.jsonl"

    def record(self, *events: Mapping[str, object], **env: str) -> list[dict[str, object]]:
        """Run the hook for each event and return every record in the default usage file."""
        env = {
            "XDG_STATE_HOME": str(self.temp / "state"),
            "TRACKBED_SKILL_USAGE_DIAGNOSTIC_FILE": str(self.log),
            "CLAUDE_PLUGIN_ROOT": str(PLUGIN_ROOT),
            **env,
        }
        with mock.patch.dict(os.environ, env, clear=True):
            for event in events:
                self.assertEqual(skill_usage_stats.run(json.dumps(event).encode()), EMPTY_RESPONSE)
        if not self.usage.exists():
            return []
        return [json.loads(line) for line in self.usage.read_text(encoding="utf-8").splitlines()]

    def test_payload_without_a_skill_is_not_decoded(self) -> None:
        payloads = (
            rb'{"prompt":"Summarize the changes.\nInclude test results."}',
            rb'{"prompt":"Review the caf\u00e9 menu."}',
            rb'{"prompt":"Example: \\u006bramme:review:legacy"}',
            rb'{"tool_name":"Skill","tool_input":{"name":"caf\u00e9"}}',
        )
        with mock.patch.object(host, "read_event", side_effect=AssertionError("unexpected decoding")):
            for payload in payloads:
                with self.subTest(payload=payload):
                    self.assertEqual(skill_usage_stats.run(payload), EMPTY_RESPONSE)

    def test_record_holds_the_fields_reports_use(self) -> None:
        records = self.record(
            {
                "hook_event_name": "UserPromptSubmit",
                "prompt": "/trackbed:qa then /trackbed:qa caf\u00e9",
                "session_id": "s1",
                "cwd": "/caf\u00e9",
            },
            CLAUDECODE="1",
        )
        manifest = json.loads((PLUGIN_ROOT / ".claude-plugin" / "plugin.json").read_text())
        self.assertEqual(len(records), 1)
        self.assertRegex(str(records[0].pop("recordedAt")), r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z$")
        self.assertEqual(
            records[0],
            {
                "schemaVersion": 1,
                "sessionId": "s1",
                "cwd": "/caf\u00e9",
                "platform": "claude-code",
                "pluginVersion": manifest["version"],
                "event": "UserPromptSubmit",
                "skill": "trackbed:qa",
                "kind": "explicit",
                "source": "prompt",
            },
        )
        self.assertEqual(self.usage.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.usage.parent.stat().st_mode & 0o777, 0o700)
        self.assertFalse(self.log.exists())

    def test_maps_every_spelling_like_skill_usage_js(self) -> None:
        cases = json.loads((PLUGIN_ROOT / "tests" / "fixtures" / "skill-name-cases.json").read_text())
        for case in cases:
            with self.subTest(typed=case["typed"]):
                if self.usage.exists():
                    self.usage.unlink()
                records = self.record(
                    {"prompt": f"/{case['typed']} now"}, {"tool_name": "Skill", "tool_input": {"skill": case["typed"]}}
                )
                recognized = [(record["skill"], record["kind"]) for record in records if "skill" in record]
                expected = [(case["skill"], "explicit"), (case["skill"], "tool")] if case["skill"] else []
                self.assertEqual(recognized, expected)

    def test_finds_commands_after_the_whitespace_skill_usage_js_accepts(self) -> None:
        cases = json.loads((PLUGIN_ROOT / "tests" / "fixtures" / "skill-separator-cases.json").read_text())
        records = self.record(
            *({"prompt": f"Run{case['separator']}/trackbed:qa", "session_id": case["name"]} for case in cases)
        )
        self.assertEqual(
            [record["sessionId"] for record in records], [case["name"] for case in cases if case["counted"]]
        )

    def test_keeps_skill_events_that_name_the_plugin_but_no_shipped_skill(self) -> None:
        inputs = (
            {"skill": "trackbed/pr-create"},
            {"skill": "anthropic-skills:pdf"},
            {"skill": "other-plugin:kramme-pr-create"},
            {"skill": "other-plugin:helper", "command": "/trackbed:gone"},
            {"skill": "trackbed:pr-create"},
        )
        records = self.record(*({"tool_name": "Skill", "tool_input": tool_input} for tool_input in inputs))
        self.assertEqual(
            [(record.get("skill"), record.get("unrecognizedSkill"), record["kind"]) for record in records],
            [(None, "trackbed/pr-create", "tool"), ("trackbed:pr:create", None, "tool")],
        )

    def test_reads_codex_syntax_only_from_codex_and_only_after_the_conductor_block(self) -> None:
        block = "<system_instruction>\nRun /kramme:conductor:hidden first\n</system_instruction>\n"
        prompt = f"{block}$trackbed:pr-create and /trackbed:qa"
        codex = self.record({"prompt": prompt, "turn_id": "turn-1"}, CLAUDECODE="1")
        self.assertEqual(
            [(record["skill"], record["platform"]) for record in codex],
            [("trackbed:pr:create", "codex"), ("trackbed:qa", "codex")],
        )
        self.usage.unlink()
        claude = self.record({"prompt": "Ignore $trackbed:pr:create but run /trackbed:qa"}, CLAUDECODE="1")
        self.assertEqual([record["skill"] for record in claude], ["trackbed:qa"])

    def test_reads_the_version_of_either_host_manifest(self) -> None:
        for manifests, expected in (
            ({".claude-plugin": '{"version":"0.90.0"}', ".codex-plugin": '{"version":"0.89.0"}'}, "0.90.0"),
            ({".codex-plugin": '{"version":"0.89.0"}'}, "0.89.0"),
            ({".claude-plugin": "{not json", ".codex-plugin": '{"version":"0.88.0"}'}, "0.88.0"),
            ({".claude-plugin": '{"name":"trackbed"}'}, ""),
        ):
            root = Path(tempfile.mkdtemp())
            self.addCleanup(shutil.rmtree, str(root))
            (root / "scripts" / "lib").mkdir(parents=True)
            shutil.copy(str(SPELLINGS), str(root / "scripts" / "lib"))
            for directory, content in manifests.items():
                (root / directory).mkdir()
                (root / directory / "plugin.json").write_text(content)
            with self.subTest(expected=expected), mock.patch.dict(os.environ, {}, clear=True):
                records = skill_usage_stats.build_records({"prompt": "/trackbed:a:b"}, str(root))
                self.assertEqual([record["pluginVersion"] for record in records], [expected])

    def test_malformed_payload_is_not_a_recording_failure(self) -> None:
        with mock.patch.dict(os.environ, {"TRACKBED_SKILL_USAGE_DIAGNOSTIC_FILE": str(self.log)}, clear=True):
            self.assertEqual(skill_usage_stats.run(b"{not json /trackbed:qa"), EMPTY_RESPONSE)
        self.assertFalse(self.log.exists())

    def test_failures_are_diagnosed_without_event_contents(self) -> None:
        event = {"prompt": "/trackbed:secret:skill private words", "session_id": "private-session"}
        blocker = self.temp / "file"
        blocker.write_text("")
        blocked = str(blocker / "usage.jsonl")
        self.record(event, TRACKBED_SKILL_USAGE_FILE=blocked)
        self.record(event, CLAUDE_PLUGIN_ROOT=str(self.temp / "missing"))
        self.record(event, XDG_STATE_HOME="")
        log = self.log.read_text()
        self.assertRegex(log, r"skill-usage-stats: record failed error=\w+ code=(ENOTDIR|EEXIST) file=" + str(blocker))
        self.assertIn("record failed error=FileNotFoundError code=ENOENT file=", log)
        self.assertEqual(len(log.splitlines()), 3)
        self.assertNotIn("private", log)
        self.assertNotIn("secret", log)

    def test_unreadable_skills_directory_keeps_the_skill_event(self) -> None:
        root = self.temp / "plugin"
        (root / "scripts" / "lib").mkdir(parents=True)
        shutil.copy(str(SPELLINGS), str(root / "scripts" / "lib"))
        event = {"tool_name": "Skill", "tool_input": {"skill": "trackbed:pr-create"}}
        records = self.record(event, CLAUDE_PLUGIN_ROOT=str(root))
        self.assertEqual([record["unrecognizedSkill"] for record in records], ["trackbed:pr-create"])
        self.assertIn("read skills directory failed", self.log.read_text())

    def test_diagnostics_keep_only_the_newest_lines(self) -> None:
        env = {"TRACKBED_SKILL_USAGE_DIAGNOSTIC_FILE": str(self.log)}
        for max_lines, expected in (("2", 2), ("0", 3), ("x", 3)):
            env["TRACKBED_SKILL_USAGE_DIAGNOSTIC_MAX_LINES"] = max_lines
            with self.subTest(max_lines=max_lines), mock.patch.dict(os.environ, env, clear=True):
                self.log.parent.mkdir(exist_ok=True)
                self.log.write_text("")
                for reason in ("one", "two", "three"):
                    skill_usage_stats.record_diagnostic(reason)
                lines = self.log.read_text().splitlines()
                self.assertEqual(len(lines), expected)
                self.assertTrue(lines[-1].endswith(" skill-usage-stats: three"))


if __name__ == "__main__":
    unittest.main()
