"""Tests for the Python hook runtime in hooks/lib/hook_runtime.

The path lookup and enabled check are compared with the Bash libraries the
other hooks still source, so both implementations keep resolving the same
files. The file runs on Python 3.8 (see `make test-python38-compatibility`).
"""

from __future__ import annotations

import io
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
HOOK_LIB = PLUGIN_ROOT / "hooks" / "lib"
PATHS_LIB = PLUGIN_ROOT / "scripts" / "lib" / "trackbed-paths.sh"
CHECK_ENABLED_LIB = HOOK_LIB / "check-enabled.sh"
RUNTIME_HOOKS = ("auto-format", "update-check", "skill-usage-stats", "conductor-slash-command")
HOOK_PAYLOADS = {
    "auto-format": {"tool_input": {"file_path": "test.xyz"}},
    "update-check": {"hook_event_name": "SessionStart", "source": "startup"},
    "skill-usage-stats": {"hook_event_name": "UserPromptSubmit", "prompt": "Run /trackbed:qa", "session_id": "s"},
    "conductor-slash-command": {
        "hook_event_name": "UserPromptSubmit",
        "prompt": "<system_instruction>\nConductor\n</system_instruction>\n\n/trackbed:pr:create",
    },
}

sys.path.insert(0, str(HOOK_LIB))
from command_safety.commit import COMMIT_REPLAY_ENV_VARS  # noqa: E402
from hook_runtime import (  # noqa: E402
    auto_format,
    block_rm_rf,
    cli,
    commit_selection,
    conductor_slash_command,
    confirm_review_responses,
    core,
    safety,
    skill_usage_stats,
    update_check,
)

# Environment variables that select hook state and config paths.
PATH_VARIABLES = ("HOME", "XDG_STATE_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME")


def base_env() -> dict[str, str]:
    """Return the caller's environment without any path-selecting variable."""
    return {
        name: value
        for name, value in os.environ.items()
        if name not in PATH_VARIABLES and not name.startswith(("TRACKBED_", "KRAMME_")) and name != "CLAUDE_PLUGIN_ROOT"
    }


def bash_resolve(env: dict[str, str], *args: str) -> str | None:
    result = subprocess.run(
        ["bash", "-c", 'source "$1"; shift; resolve_trackbed_path "$@"', "_", str(PATHS_LIB), *args],
        env=env,
        stdout=subprocess.PIPE,
        text=True,
        check=False,
    )
    return result.stdout.rstrip("\n") if result.returncode == 0 else None


def bash_is_enabled(env: dict[str, str], hook_name: str) -> bool:
    result = subprocess.run(
        ["bash", "-c", 'source "$1"; is_hook_enabled "$2"', "_", str(CHECK_ENABLED_LIB), hook_name],
        env=env,
        check=False,
    )
    return result.returncode == 0


class PathLookupParityTest(unittest.TestCase):
    """`core.resolve_path` resolves the same file as `resolve_trackbed_path`."""

    def setUp(self) -> None:
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.temp))
        self.legacy = self.temp / "plugin" / "hooks" / "hook-state.json"

    def touch(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("{}\n")

    def assert_parity(self, env_overrides: dict[str, str], expected: str | None, legacy: bool = False) -> None:
        env = dict(base_env(), **env_overrides)
        args = ["TRACKBED_HOOK_STATE_FILE", "XDG_STATE_HOME", ".local/state", "hook-state.json"]
        if legacy:
            args.append(str(self.legacy))
        with mock.patch.dict(os.environ, env, clear=True):
            python_path = core.resolve_path(*args)
        self.assertEqual(python_path, expected)
        self.assertEqual(bash_resolve(env, *args), expected)

    def test_override_wins(self) -> None:
        self.assert_parity(
            {"TRACKBED_HOOK_STATE_FILE": "/custom/state.json", "HOME": str(self.temp)}, "/custom/state.json"
        )

    def test_ignores_the_pre_1_0_0_override_name(self) -> None:
        self.assert_parity({"TRACKBED_HOOK_STATE_FILE": "", "KRAMME_HOOK_STATE_FILE": "/legacy/state.json"}, None)

    def test_xdg_base_beats_home(self) -> None:
        xdg = self.temp / "xdg"
        self.assert_parity(
            {"XDG_STATE_HOME": str(xdg), "HOME": str(self.temp / "home")}, f"{xdg}/trackbed/hook-state.json"
        )

    def test_home_default_when_xdg_is_unset(self) -> None:
        home = self.temp / "home"
        self.assert_parity({"HOME": str(home)}, f"{home}/.local/state/trackbed/hook-state.json")

    def test_ignores_state_files_in_the_previous_directory(self) -> None:
        xdg = self.temp / "xdg"
        previous = xdg / "kramme-cc-workflow" / "hook-state.json"
        self.touch(previous)
        self.assert_parity({"XDG_STATE_HOME": str(xdg)}, f"{xdg}/trackbed/hook-state.json")

    def test_existing_legacy_file_after_xdg_files(self) -> None:
        self.touch(self.legacy)
        self.assert_parity({"HOME": str(self.temp / "home")}, str(self.legacy), legacy=True)

    def test_no_home_and_no_xdg_base_resolves_nothing(self) -> None:
        self.assert_parity({}, None)
        self.assert_parity({}, None, legacy=True)
        self.touch(self.legacy)
        self.assert_parity({}, str(self.legacy), legacy=True)


class EnabledCheckTest(unittest.TestCase):
    """`core.is_hook_enabled` honors the toggle state like `is_hook_enabled`."""

    def setUp(self) -> None:
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.temp))
        self.state = self.temp / "hook-state.json"

    def assert_enabled(self, content: str | None, hook_name: str, expected: bool) -> None:
        if content is not None:
            self.state.write_text(content)
        env = dict(base_env(), TRACKBED_HOOK_STATE_FILE=str(self.state), CLAUDE_PLUGIN_ROOT=str(self.temp))
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(core.is_hook_enabled(hook_name), expected)
        self.assertEqual(bash_is_enabled(env, hook_name), expected)

    def test_listed_hook_is_disabled(self) -> None:
        self.assert_enabled('{"disabled":["update-check","auto-format"]}', "update-check", False)

    def test_unlisted_hook_stays_enabled(self) -> None:
        self.assert_enabled('{"disabled":["auto-format"]}', "update-check", True)

    def test_missing_state_enables_every_hook(self) -> None:
        self.assert_enabled(None, "update-check", True)

    def test_malformed_state_fails_open(self) -> None:
        self.assert_enabled("not json", "update-check", True)
        self.assert_enabled('["update-check"]', "update-check", True)

    def test_unresolvable_state_path_enables_every_hook(self) -> None:
        with mock.patch.dict(os.environ, base_env(), clear=True):
            self.assertTrue(core.is_hook_enabled("update-check"))


class DispatchTest(unittest.TestCase):
    def test_entry_point_imports_the_runtime_beside_it(self) -> None:
        entry = runpy.run_path(str(HOOK_LIB / "run_hook.py"), run_name="run_hook")
        self.assertIs(entry["main"], cli.main)

    # Decorators instead of one parenthesized `with`, which Python 3.8 cannot parse.
    @mock.patch.object(cli, "emit")
    @mock.patch.object(cli.importlib, "import_module")
    @mock.patch.object(cli, "is_hook_enabled", return_value=True)
    @mock.patch.object(cli, "read_input", return_value=b"{}")
    def test_hook_error_answers_an_empty_object(
        self, _read_input: mock.Mock, _is_hook_enabled: mock.Mock, import_module: mock.Mock, emit: mock.Mock
    ) -> None:
        import_module.return_value.run.side_effect = RuntimeError("boom")
        self.assertEqual(cli.main(["update-check"]), 0)
        emit.assert_called_once_with("{}")

    def test_unknown_hook_answers_an_empty_object(self) -> None:
        with mock.patch.object(cli, "read_input") as read_input, mock.patch.object(cli, "emit") as emit:
            self.assertEqual(cli.main(["no-such-hook"]), 0)
        read_input.assert_called_once_with(discard=True)
        emit.assert_called_once_with("{}")

    @mock.patch.object(cli.importlib, "import_module")
    @mock.patch.object(cli, "read_input")
    @mock.patch.object(cli, "is_hook_enabled", return_value=False)
    def test_disabled_safety_hook_skips_the_handler(self, _enabled, read_input, import_module) -> None:
        self.assertEqual(cli.main(["block-rm-rf"]), 0)
        read_input.assert_called_once_with(discard=True)
        import_module.assert_not_called()

    @mock.patch.object(safety.sys, "stderr", new_callable=io.StringIO)
    @mock.patch.object(cli, "read_input", return_value=b'{"tool_input": {"command":["unexpected"]}}')
    @mock.patch.object(cli, "is_hook_enabled", return_value=True)
    def test_malformed_safety_input_blocks(self, _enabled, _read_input, stderr) -> None:
        self.assertEqual(cli.main(["block-rm-rf"]), 2)
        self.assertIn("Unable to safely parse command metadata", stderr.getvalue())


class SafetyHandlerTest(unittest.TestCase):
    def test_deletion_handler_uses_the_parser_reason(self) -> None:
        reason = cli.SAFETY_HOOKS["block-rm-rf"][1]
        block_rm_rf.check("ls", reason)
        with self.assertRaisesRegex(safety.BlockCommand, "rm -rf is blocked"):
            block_rm_rf.check("rm -rf directory", reason)

    def test_review_handler_rejects_invalid_native_contexts(self) -> None:
        with self.assertRaisesRegex(safety.BlockCommand, "commit-context field contract"):
            confirm_review_responses.validate_contexts([{}, {"staging_steps": [None]}])
        with self.assertRaisesRegex(safety.BlockCommand, "NUL byte"):
            confirm_review_responses.validate_contexts([{"pathspecs": ["invalid\0path"]}])

    def test_review_handler_rejects_parser_error(self) -> None:
        with self.assertRaisesRegex(safety.BlockCommand, "Unable to safely parse command"):
            confirm_review_responses.check("git commit '", cli.SAFETY_HOOKS["confirm-review-responses"][1])


class CommitReplayContractTest(unittest.TestCase):
    def setUp(self) -> None:
        patch = mock.patch.dict(os.environ, {"TRACKBED_SAFETY_BASH": "C:/Git/usr/bin/bash.exe"})
        patch.start()
        self.addCleanup(patch.stop)

    def test_hook_clears_every_environment_variable_the_parser_replays(self) -> None:
        inherited = dict.fromkeys(COMMIT_REPLAY_ENV_VARS, "inherited")
        with mock.patch.dict(os.environ, inherited):
            self.assertTrue(COMMIT_REPLAY_ENV_VARS.isdisjoint(commit_selection.CommitInspection({}).env))

    def test_hook_replays_only_known_repository_environment_variables(self) -> None:
        inspection = commit_selection.CommitInspection(
            {"git_env": ["GIT_INDEX_FILE=selected", "UNRELATED_TEST_VAR=ignored"]}
        )
        self.assertEqual(inspection.env["GIT_INDEX_FILE"], "selected")
        self.assertNotIn("UNRELATED_TEST_VAR", inspection.env)


class CommitInspectionIoTest(unittest.TestCase):
    def test_native_windows_replays_through_git_bash_with_literal_arguments(self) -> None:
        repo = "/c/worktrees/repo with spaces"
        launcher = "C:/Program Files/Git/usr/bin/bash.exe"
        with mock.patch.dict(os.environ, {"BASH_ENV": "untrusted-startup", "TRACKBED_SAFETY_BASH": launcher}):
            with mock.patch.object(commit_selection.os, "name", "nt"):
                inspection = commit_selection.CommitInspection({"git_args": ["-C", repo]})
        with mock.patch.object(commit_selection.subprocess, "run") as run:
            inspection.git("rev-parse", "--git-path", "index")
        self.assertEqual(
            run.call_args.args[0][:8], [launcher, "-c", 'exec git "$@"', "git", "--no-pager", "-C", repo, "-c"]
        )
        self.assertNotIn("BASH_ENV", run.call_args.kwargs["env"])

    def test_matcher_uses_the_launcher_bash(self) -> None:
        launcher = "C:/Program Files/Git/usr/bin/bash.exe"
        with mock.patch.dict(os.environ, {"TRACKBED_SAFETY_BASH": launcher}), mock.patch("subprocess.run") as run:
            confirm_review_responses.protected_paths(
                "C:/Plugin Root", "C:/Artifact List.txt", io.BytesIO(b"notes.txt\0")
            )
        self.assertEqual(run.call_args.args[0][0], launcher)
        self.assertEqual(
            run.call_args.args[0][-2:], ["C:/Plugin Root/scripts/lib/review-artifacts.sh", "C:/Artifact List.txt"]
        )

    def test_nul_fields_preserve_chunk_boundaries_and_reject_truncated_records(self) -> None:
        first = b"x" * (64 * 1024 + 1)
        self.assertEqual(
            list(commit_selection.nul_fields(io.BytesIO(first + b"\0second\0"), "inspect failed")), [first, b"second"]
        )
        with self.assertRaisesRegex(safety.BlockCommand, "inspect failed"):
            list(commit_selection.nul_fields(io.BytesIO(b"first\0truncated"), "inspect failed"))


class ConductorSlashCommandTest(unittest.TestCase):
    def test_node_runs_only_when_a_command_follows_the_conductor_block(self) -> None:
        self.assertTrue(conductor_slash_command.could_match(b"<x>\n</system_instruction>\n/trackbed:qa"))
        self.assertFalse(conductor_slash_command.could_match(b"/trackbed:qa </system_instruction>"))
        self.assertFalse(conductor_slash_command.could_match(b"/trackbed:qa"))


class SkillUsageStatsTest(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.temp))
        self.log = self.temp / "logs" / "diagnostics.log"

    def test_payload_without_a_skill_skips_node_lookup(self) -> None:
        payloads = (
            rb'{"prompt":"Summarize the changes.\nInclude test results."}',
            rb'{"prompt":"Review the caf\u00e9 menu."}',
            rb'{"prompt":"Example: \\u006bramme:review:legacy"}',
            rb'{"tool_name":"Skill","tool_input":{"name":"caf\u00e9"}}',
        )
        with mock.patch.object(skill_usage_stats.shutil, "which", side_effect=AssertionError("unexpected Node lookup")):
            for payload in payloads:
                with self.subTest(payload=payload):
                    self.assertEqual(skill_usage_stats.run(payload), core.EMPTY_RESPONSE)

    def test_diagnostics_keep_only_the_newest_lines(self) -> None:
        env = dict(base_env(), TRACKBED_SKILL_USAGE_DIAGNOSTIC_FILE=str(self.log))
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

    def test_failure_cause_is_the_bounded_first_stderr_line(self) -> None:
        self.assertEqual(skill_usage_stats.failure_cause(b"first\r\nsecond\n"), "first")
        self.assertEqual(len(skill_usage_stats.failure_cause(b"x" * 1000)), 200)
        self.assertEqual(skill_usage_stats.failure_cause(b""), "")


class UpdateCheckTest(unittest.TestCase):
    CHANGELOG = "\n".join(
        [
            "# Changelog",
            "## Unreleased",
            "- **Breaking:** not released yet",
            "## [0.90.0] - 2026-11-03",
            "- **BREAKING:** counted",
            "- Breaking: counted",
            "## [0.89.0] - 2026-10-27",
            "- breaking counted",
            "## [0.88.0] - 2026-10-20",
            "- **BREAKING:** already installed",
            "",
        ]
    )

    def setUp(self) -> None:
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.temp))
        self.root = self.temp / "plugin"
        (self.root / ".claude-plugin").mkdir(parents=True)
        (self.root / ".claude-plugin" / "plugin.json").write_text('{"version":"0.90.0"}\n')
        (self.root / "CHANGELOG.md").write_text(self.CHANGELOG)
        self.state = self.temp / "state" / "update-check.json"
        self.env = dict(
            base_env(),
            CLAUDE_PLUGIN_ROOT=str(self.root),
            TRACKBED_UPDATE_CHECK_FILE=str(self.state),
            CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
        )

    def run_hook(self) -> str:
        with mock.patch.dict(os.environ, self.env, clear=True):
            return update_check.run(b"")

    def test_counts_breaking_entries_between_versions(self) -> None:
        changelog = str(self.root / "CHANGELOG.md")
        self.assertEqual(update_check.count_breaking_changes(changelog, "0.88.0", "0.90.0"), 3)
        self.assertEqual(update_check.count_breaking_changes(changelog, "0.89.0", "0.90.0"), 2)
        self.assertEqual(update_check.count_breaking_changes(changelog, "0.90.0", "0.90.0"), 0)

    def test_names_an_update_once_without_the_network(self) -> None:
        self.state.parent.mkdir()
        self.state.write_text('{"checkedAt":0,"latestVersion":"","seenVersion":"0.88.0"}')

        message = json.loads(self.run_hook())["systemMessage"]

        self.assertEqual(
            message,
            f"trackbed updated from 0.88.0 to 0.90.0 (3 breaking changes). Changelog: {update_check.CHANGELOG_URL}",
        )
        self.assertEqual(
            json.loads(self.state.read_text()), {"checkedAt": 0, "latestVersion": "", "seenVersion": "0.90.0"}
        )
        self.assertEqual(self.run_hook(), "{}")

    def test_curl_launch_failure_keeps_local_notice_and_records_attempt(self) -> None:
        self.state.parent.mkdir()
        self.state.write_text('{"seenVersion":"0.88.0"}')
        del self.env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"]
        curl_path = mock.patch.object(update_check.shutil, "which", return_value="/bin/curl")
        curl_run = mock.patch.object(update_check.subprocess, "run", side_effect=PermissionError)
        with curl_path, curl_run:
            self.assertIn("updated from 0.88.0 to 0.90.0", json.loads(self.run_hook())["systemMessage"])
        state = json.loads(self.state.read_text())
        self.assertGreater(state["checkedAt"], 0)
        self.assertEqual(state["seenVersion"], "0.90.0")

    def test_malformed_state_reads_as_a_first_run(self) -> None:
        self.state.parent.mkdir()
        for state in ('{"checkedAt":"12","latestVersion":1,"seenVersion":"latest"}', "[]", "not json", "[" * 1500):
            with self.subTest(state=state):
                self.state.write_text(state)
                self.assertEqual(self.run_hook(), "{}")
                self.assertEqual(json.loads(self.state.read_text())["seenVersion"], "0.90.0")

    def test_a_held_lock_skips_the_run(self) -> None:
        with mock.patch.dict(os.environ, self.env, clear=True):
            lock = update_check.lock_state(str(self.state))
            assert lock is not None
            try:
                self.assertEqual(update_check.run(b""), "{}")
            finally:
                os.close(lock)
        self.assertFalse(self.state.exists())


class HookScriptTest(unittest.TestCase):
    """Run the one-line hook scripts the way the host does."""

    def setUp(self) -> None:
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.temp))
        self.cwd = self.temp / "cwd"
        self.cwd.mkdir()

    def run_hook(self, hook_name: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(PLUGIN_ROOT / "hooks" / f"{hook_name}.sh")],
            input=json.dumps(HOOK_PAYLOADS[hook_name]),
            cwd=str(self.cwd),
            env=dict(env, CLAUDE_PLUGIN_ROOT=str(PLUGIN_ROOT)),
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )

    def test_nonregular_states_do_not_block_update_hook(self) -> None:
        toggle = self.temp / "toggle.pipe"
        update = self.temp / "update.pipe"
        os.mkfifo(toggle)
        os.mkfifo(update)
        env = dict(
            base_env(),
            TRACKBED_HOOK_STATE_FILE=str(toggle),
            TRACKBED_UPDATE_CHECK_FILE=str(update),
            CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
        )
        result = self.run_hook("update-check", env)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "{}\n", ""))
        self.assertTrue(update.is_file())

    def test_toggled_off_hooks_exit_silently(self) -> None:
        state = self.temp / "state"
        toggle = self.temp / "hook-state.json"
        toggle.write_text(json.dumps({"disabled": list(RUNTIME_HOOKS)}))
        env = dict(
            base_env(),
            HOME=str(self.temp / "home"),
            XDG_STATE_HOME=str(state),
            XDG_CACHE_HOME=str(self.temp / "cache"),
            TRACKBED_HOOK_STATE_FILE=str(toggle),
        )
        for hook_name in RUNTIME_HOOKS:
            with self.subTest(hook=hook_name):
                result = self.run_hook(hook_name, env)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, "{}\n")
                self.assertEqual(result.stderr, "")
        self.assertFalse(state.exists())
        self.assertFalse((self.temp / "cache").exists())
        self.assertEqual(list(self.cwd.iterdir()), [])

    def test_no_home_or_xdg_base_writes_nothing_into_the_current_directory(self) -> None:
        for hook_name in RUNTIME_HOOKS:
            with self.subTest(hook=hook_name):
                result = self.run_hook(hook_name, base_env())
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIsInstance(json.loads(result.stdout), dict)
                self.assertEqual(sorted(path.name for path in self.cwd.iterdir()), [])

    def test_auto_format_diagnostic_write_failure_keeps_the_formatter_status(self) -> None:
        log = self.cwd / "last-error.log"
        calls = self.cwd / "formatter-calls"
        command = [
            sys.executable,
            "-c",
            "import sys; open('formatter-calls', 'a').write('called\\n'); sys.exit(7)",
        ]
        with mock.patch.object(auto_format.tempfile, "NamedTemporaryFile", side_effect=OSError):
            self.assertEqual(auto_format.run_formatter(command, str(self.cwd), log), (False, False))
        self.assertEqual(calls.read_text(), "called\n")
        self.assertFalse(log.exists())

    def test_auto_format_uses_the_launchers_logical_path_for_trust(self) -> None:
        alias = self.temp / "alias"
        alias.symlink_to(self.cwd, target_is_directory=True)
        (self.cwd / "CLAUDE.md").write_text("format: echo formatting\n")
        trust_file = self.temp / "trusted-roots"
        trust_file.write_text(f"{alias}\n")
        env = dict(base_env(), PWD=str(alias), TRACKBED_AUTOFORMAT_TRUST_FILE=str(trust_file))

        result = self.run_hook("auto-format", env)

        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(json.loads(result.stdout), {"systemMessage": "Formatted (CLAUDE.md: echo formatting)"})


if __name__ == "__main__":
    unittest.main()
