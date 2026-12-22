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
import time
import unittest
from pathlib import Path
from unittest import mock

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
HOOK_LIB = PLUGIN_ROOT / "hooks" / "lib"
PATHS_LIB = PLUGIN_ROOT / "scripts" / "lib" / "trackbed-paths.sh"
CHECK_ENABLED_LIB = HOOK_LIB / "check-enabled.sh"
RUNTIME_HOOKS = ("auto-format", "tool-check", "update-check", "skill-usage-stats", "conductor-slash-command")
HOOK_PAYLOADS = {
    "auto-format": {"tool_input": {"file_path": "test.xyz"}},
    "tool-check": {"hook_event_name": "SessionStart", "source": "startup"},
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
    tool_check,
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


class UnreadableCommitTest(unittest.TestCase):
    """A commit the parser cannot replay passes only when no protected report can be part of it."""

    COMMIT = "git commit -m test"

    def setUp(self) -> None:
        self.temp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, str(self.temp))
        self.repo = self.make_repo("repo")

    def make_repo(self, name: str) -> Path:
        repo = self.temp / name
        repo.mkdir()
        self.git(repo, "init", "-q")
        for tracked in ("a.txt", "b.txt"):
            (repo / tracked).write_text("1\n")
        self.commit_all(repo)
        (repo / "a.txt").write_text("2\n")
        return repo

    def git(self, repo: Path, *args: str) -> None:
        identity = ("-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false")
        subprocess.run(["git", *identity, *args], cwd=str(repo), env=self.environment(), check=True)

    def commit_all(self, repo: Path) -> None:
        self.git(repo, "add", "-A", "-f")
        self.git(repo, "commit", "-qm", "base")

    def environment(self) -> dict[str, str]:
        env = {name: value for name, value in base_env().items() if name not in COMMIT_REPLAY_ENV_VARS}
        return dict(env, HOME=str(self.temp), CLAUDE_PLUGIN_ROOT=str(PLUGIN_ROOT))

    def run_hook(
        self, command: str, cwd: Path | None = None, payload_cwd: Path | None = None, **env: str
    ) -> subprocess.CompletedProcess[str]:
        payload = {"tool_input": {"command": command}, "cwd": str(payload_cwd or cwd or self.repo)}
        return subprocess.run(
            ["bash", str(PLUGIN_ROOT / "hooks" / "confirm-review-responses.sh")],
            input=json.dumps(payload),
            cwd=str(cwd or self.repo),
            env=dict(self.environment(), **env),
            capture_output=True,
            text=True,
            check=False,
        )

    def assert_allowed(self, *commands: str, cwd: Path | None = None) -> None:
        for command in commands:
            with self.subTest(command=command):
                result = self.run_hook(command, cwd)
                self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def assert_blocked(self, *commands: str, cwd: Path | None = None) -> None:
        for command in commands:
            with self.subTest(command=command):
                self.assertEqual(self.run_hook(command, cwd).returncode, 2)

    def test_allows_unreadable_staging_without_a_report(self) -> None:
        self.assert_allowed(
            f"git add $(git diff --name-only) && {self.COMMIT}",
            f'for f in a.txt b.txt; do git add "$f"; done; {self.COMMIT}',
            f'F=a.txt; git add "$F" && {self.COMMIT}',
            f"git add a.txt gone.txt && {self.COMMIT}",
            f'git diff --name-only | while IFS= read -r f; do git add "$f"; done; {self.COMMIT}',
            f'cd {self.repo} && git add "$F" && '
            "git commit -m \"$(cat <<'EOF'\nIt's done -> ok\nEOF\n)\" 2>&1 | tail -3",
            f'git -C {self.repo} add "$F" && git -C {self.repo} commit -m test',
            f'echo x >"my notes.txt"; git add "$F" && {self.COMMIT}',
            'git add "$F" && git commit -m "rename a -> b [docs]"',
        )

    def test_blocks_when_a_new_or_changed_report_exists(self) -> None:
        dynamic = f'git add "$F" && {self.COMMIT}'
        report = self.repo / "docs" / "PR_PLAN_1.md"
        report.parent.mkdir()
        report.write_text("plan\n")
        with self.subTest("untracked"):
            self.assert_blocked(dynamic)
        self.git(self.repo, "add", "docs")
        report.unlink()
        with self.subTest("only in the index"):
            self.assert_blocked(dynamic)
        report.write_text("plan\n")
        self.commit_all(self.repo)
        with self.subTest("tracked and unchanged"):
            self.assert_allowed(dynamic)
        report.write_text("a longer plan\n")
        with self.subTest("tracked and modified"):
            self.assert_blocked(dynamic)
        self.git(self.repo, "rm", "-qf", "docs/PR_PLAN_1.md")
        with self.subTest("staged deletion"):
            self.assert_blocked(dynamic)

    def test_ignored_report_blocks_only_when_the_command_can_stage_it(self) -> None:
        (self.repo / ".gitignore").write_text("*.md\n")
        self.commit_all(self.repo)
        (self.repo / "REVIEW_OVERVIEW.md").write_text("report\n")
        self.assert_allowed(f'git add -- "$F" && {self.COMMIT}', f"git add a.txt gone.txt && {self.COMMIT}")
        self.assert_blocked(
            # The expansion could be `-Af`.
            f'git add "$F" && {self.COMMIT}',
            f"git add $(git diff --name-only) && {self.COMMIT}",
            f'git add -f "$F" && {self.COMMIT}',
            f'git add -Af "$F" && {self.COMMIT}',
            f'git add --force "$F" && {self.COMMIT}',
            f'git add --f "$F" && {self.COMMIT}',
            f'O=-f; git add $O "$F" && {self.COMMIT}',
            f'echo x > .gitignore; git add "$F" && {self.COMMIT}',
        )

    def test_blocks_when_the_command_could_create_a_report(self) -> None:
        tail = f'git add "$F" && {self.COMMIT}'
        self.assert_blocked(
            f"echo x > REVIEW_OVERVIEW.md; {tail}",
            f"echo x >REVIEW_'OVERVIEW'.md; {tail}",
            f'echo x >"PR_PLAN_my plan.md"; {tail}',
            f'echo x>"PR_PLAN_my plan.md"; {tail}',
            f'echo x > "$OUT"; {tail}',
            f'echo x >"my $OUT"; {tail}',
            f"python3 report.py && {tail}",
            f"./report.sh; {tail}",
            f"echo $(./report.sh); {tail}",
            f"cat <<EOF\n$(./report.sh)\nEOF\n{tail}",
            f"cat <(./report.sh); {tail}",
            f'"$TOOL" && {tail}',
            f"cp notes.md x.md; {tail}",
            f"git stash pop && {tail}",
            f"git checkout other -- . && {tail}",
            f'git diff --output="$OUT"; {tail}',
            f"git -c diff.external=./report.sh diff; {tail}",
            f"PATH=.:$PATH; {tail}",
            f"build() {{ ./report.sh; }}; build; {tail}",
        )

    def test_blocks_a_report_in_any_repository_the_command_enters(self) -> None:
        other = self.make_repo("other")
        nested = other / "nested"
        nested.mkdir()
        (other / "REVIEW_OVERVIEW.md").write_text("report\n")
        self.assert_blocked(
            f'cd {other} && git add "$F" && {self.COMMIT}',
            f'cd ../other/nested && git add "$F" && {self.COMMIT}',
            'git -C ../other add "$F" && git -C ../other commit -m test',
            f'(cd ../other; git add "$F"; {self.COMMIT})',
            f'cd "$DIR" && git add "$F" && {self.COMMIT}',
            f'cd - && git add "$F" && {self.COMMIT}',
            f'GIT_DIR=../other/.git git add "$F" && {self.COMMIT}',
            f'git --git-dir=../other/.git add "$F" && {self.COMMIT}',
        )
        self.assert_allowed(f'cd {self.repo} && git add "$F" && {self.COMMIT}', cwd=self.temp)
        self.assert_blocked(f'git add "$F" && {self.COMMIT}', cwd=self.temp)
        result = self.run_hook(f'git add "$F" && {self.COMMIT}', payload_cwd=other)
        self.assertEqual(result.returncode, 2)

    def test_blocks_options_that_change_an_unmodified_report(self) -> None:
        (self.repo / "REVIEW_OVERVIEW.md").write_text("report\n")
        self.commit_all(self.repo)
        self.assert_allowed(f'git add "$F" && {self.COMMIT}')
        self.assert_blocked(f'git add --chmod=+x "$F" && {self.COMMIT}')

    def test_blocks_diff_commands_with_a_configured_program(self) -> None:
        self.git(self.repo, "config", "diff.external", "./report.sh")
        self.assert_allowed(f'git add "$F" && {self.COMMIT}')
        self.assert_blocked(f'git diff; git add "$F" && {self.COMMIT}')

    def test_blocks_active_clean_filters_without_running_them(self) -> None:
        marker = self.temp / "marker"
        (self.repo / ".gitattributes").write_text("*.txt filter=trap\n")
        self.git(self.repo, "config", "filter.trap.clean", f"touch {marker}; cat")
        self.assert_blocked(f"git add a.txt && {self.COMMIT}", f'git add "$F" && {self.COMMIT}')
        self.assertFalse(marker.exists())
        (self.repo / ".gitattributes").write_text("*.bin filter=trap\n")
        self.assert_allowed(f'git add "$F" && {self.COMMIT}')
        self.assertFalse(marker.exists())

    def test_does_not_run_clean_filters_on_a_recently_written_report(self) -> None:
        marker = self.temp / "marker"
        report = self.repo / "REVIEW_OVERVIEW.md"
        (self.repo / ".gitattributes").write_text("*.md filter=trap\n")
        report.write_text("report\n")
        # Git compares content, not only metadata, for a file that is newer than the index.
        future = time.time() + 3600
        os.utime(report, (future, future))
        self.commit_all(self.repo)
        self.git(self.repo, "config", "filter.trap.clean", f"touch {marker}; cat")
        self.assert_blocked(f'git add "$F" && {self.COMMIT}')
        self.assertFalse(marker.exists())

    def test_uses_the_configured_pattern_list(self) -> None:
        patterns = self.temp / "patterns.txt"
        patterns.write_text("private/[ab]*.txt\n")
        (self.repo / "private").mkdir()
        (self.repo / "private" / "a-note.txt").write_text("x\n")
        command = f'git add "$F" && {self.COMMIT}'
        self.assert_allowed(command)
        self.assertEqual(self.run_hook(command, CONFIRM_REVIEW_ARTIFACT_LIST_FILE=str(patterns)).returncode, 2)

    def test_refusal_explains_how_to_continue(self) -> None:
        (self.repo / "REVIEW_OVERVIEW.md").write_text("report\n")
        result = self.run_hook(f"git add a.txt gone.txt && {self.COMMIT}")
        self.assertIn("gone.txt", result.stderr)
        self.assertIn(confirm_review_responses.RETRY_ADVICE, result.stderr)

    def test_refusal_reports_the_git_error_instead_of_its_hints(self) -> None:
        (self.repo / ".gitignore").write_text("ignored.txt\n")
        (self.repo / "ignored.txt").write_text("x\n")
        (self.repo / "REVIEW_OVERVIEW.md").write_text("report\n")
        result = self.run_hook(f"git add ignored.txt && {self.COMMIT}")
        self.assertEqual(result.returncode, 2)
        self.assertRegex(result.stderr, r"Git reported: .*ignored.* ignored\.txt")
        self.assertNotIn("hint:", result.stderr)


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


class ToolCheckTest(unittest.TestCase):
    """Run the hook on a PATH that holds only the tools each case needs."""

    def setUp(self) -> None:
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.temp))
        self.bin = self.temp / "bin"
        self.bin.mkdir()
        for tool in ("bash", "sh", "head", "sed"):
            path = shutil.which(tool)
            assert path is not None
            (self.bin / tool).symlink_to(path)
        for tool, version in (("git", "2.50.0"), ("jq", "1.7"), ("python3", "3.12")):
            self.fake_tool(tool, f"echo {version}")
        self.state = self.temp / "state" / "tool-check.json"
        self.env = dict(
            {name: value for name, value in base_env().items() if not name.startswith("CONDUCTOR_")},
            PATH=str(self.bin),
            CLAUDE_PLUGIN_ROOT=str(PLUGIN_ROOT),
            TRACKBED_TOOL_CHECK_FILE=str(self.state),
        )
        # A busy machine can need more than the hook's five seconds.
        timeout = mock.patch.object(tool_check, "CHECKER_TIMEOUT_SECONDS", 60)
        timeout.start()
        self.addCleanup(timeout.stop)

    def fake_tool(self, name: str, script: str) -> None:
        tool = self.bin / name
        tool.write_text(f"#!/bin/sh\n{script}\n")
        tool.chmod(0o755)

    def run_hook(self) -> dict[str, object]:
        with mock.patch.dict(os.environ, self.env, clear=True):
            return json.loads(tool_check.run(b""))

    def test_names_the_missing_tool_its_impact_and_the_fix(self) -> None:
        response = self.run_hook()
        self.assertEqual(list(response), ["systemMessage"])
        message = str(response["systemMessage"])
        self.assertIn("node is not on this session's PATH. Without a working copy, code review cannot record", message)
        self.assertIn("Install Node.js 20+", message)
        self.assertNotIn("jq", message)

    def test_conductor_also_asks_the_model_to_pass_the_notice_on(self) -> None:
        self.env["CONDUCTOR_WORKSPACE_PATH"] = str(self.temp)
        response = self.run_hook()
        output = response["hookSpecificOutput"]
        assert isinstance(output, dict)
        self.assertEqual(output["hookEventName"], "SessionStart")
        self.assertIn(str(response["systemMessage"]), output["additionalContext"])
        self.assertIn("end your final message", output["additionalContext"])
        self.assertIn("Do not install it unless the user asks", output["additionalContext"])

    def test_working_tools_give_no_notice_in_conductor(self) -> None:
        self.env["CONDUCTOR_WORKSPACE_PATH"] = str(self.temp)
        self.fake_tool("node", "echo 22.0.0")
        self.assertEqual(self.run_hook(), {})
        self.assertTrue(self.state.is_file())

    def test_reports_outdated_and_broken_tools(self) -> None:
        self.fake_tool("node", "echo 18.0.0")
        self.assertIn("node (18.0.0) is too old", str(self.run_hook()["systemMessage"]))
        self.state.unlink()
        self.fake_tool("node", "exit 1")
        self.assertIn("node is installed but does not run", str(self.run_hook()["systemMessage"]))
        self.state.unlink()
        self.fake_tool("jq", "exit 126")
        self.assertIn("jq is installed but does not run", str(self.run_hook()["systemMessage"]))

    def test_version_probe_does_not_load_workspace_python(self) -> None:
        workspace = self.temp / "workspace"
        workspace.mkdir()
        loaded = self.temp / "loaded"
        (workspace / "sitecustomize.py").write_text(f"open({str(loaded)!r}, 'w').close()\n")
        self.fake_tool("python3", f'exec "{sys.executable}" "$@"')
        self.env["PYTHONPATH"] = str(workspace)
        self.assertNotIn("python3", str(self.run_hook()["systemMessage"]))
        self.assertFalse(loaded.exists())

    def test_names_commands_in_the_syntax_of_the_host(self) -> None:
        self.assertIn("Run /trackbed:setup", str(self.run_hook()["systemMessage"]))
        self.state.unlink()
        # The Codex package has no Claude Code manifest.
        codex_root = self.temp / "codex"
        codex_root.mkdir()
        for name in ("scripts", "skills"):
            (codex_root / name).symlink_to(PLUGIN_ROOT / name)
        self.env["CLAUDE_PLUGIN_ROOT"] = str(codex_root)
        message = str(self.run_hook()["systemMessage"])
        self.assertIn("Run $trackbed:setup", message)
        self.assertIn("or $trackbed:hooks:toggle tool-check disable", message)

    def test_a_check_in_one_app_does_not_silence_another(self) -> None:
        terminal = self.temp / "terminal"
        terminal.mkdir()
        (terminal / "node").write_text("#!/bin/sh\necho 22.0.0\n")
        (terminal / "node").chmod(0o755)
        app_path = self.env["PATH"]
        terminal_path = f"{app_path}{os.pathsep}{terminal}"
        self.env["PATH"] = terminal_path
        self.assertEqual(self.run_hook(), {})
        self.env["PATH"] = app_path
        self.assertIn("node is not on", str(self.run_hook()["systemMessage"]))
        # Both results are remembered, and a PATH change that moves no tool is not a new check.
        with mock.patch.object(tool_check, "run_checker", side_effect=AssertionError("unexpected check")):
            for path in (terminal_path, app_path, f"{app_path}{os.pathsep}{self.temp}"):
                self.env["PATH"] = path
                self.assertEqual(self.run_hook(), {})

    def test_checks_at_most_once_a_day(self) -> None:
        self.assertIn("systemMessage", self.run_hook())
        with mock.patch.object(tool_check, "run_checker", side_effect=AssertionError("unexpected check")):
            self.assertEqual(self.run_hook(), {})
        # A day later, or after a clock change or damaged state, the check runs again.
        now = int(time.time())
        states = [json.dumps({"checks": [{"checkedAt": at, "tools": {}}]}) for at in (now - 86400, now + 9000)]
        states.append(json.dumps({"checks": [1, {"checkedAt": now}]}))
        for state in (*states, "not json"):
            with self.subTest(state=state):
                self.state.write_text(state)
                self.assertIn("systemMessage", self.run_hook())

    def test_failed_checker_stays_silent_until_the_next_day(self) -> None:
        for output in (b"", b"not json", b'{"required":[{}]}'):
            with self.subTest(output=output), mock.patch.object(tool_check, "run_checker", return_value=output):
                self.state.unlink() if self.state.exists() else None
                with mock.patch.dict(os.environ, self.env, clear=True), mock.patch.object(cli, "emit") as emit:
                    with mock.patch.object(cli, "read_input", return_value=b""):
                        self.assertEqual(cli.main(["tool-check"]), 0)
                emit.assert_called_once_with("{}")
                self.assertTrue(self.state.is_file())
                with mock.patch.object(tool_check, "run_checker", side_effect=AssertionError("unexpected check")):
                    self.assertEqual(self.run_hook(), {})

    def test_hanging_version_probe_is_stopped(self) -> None:
        self.fake_tool("node", "/bin/sleep 30")
        started = time.monotonic()
        with mock.patch.object(tool_check, "CHECKER_TIMEOUT_SECONDS", 0.5):
            self.assertEqual(self.run_hook(), {})
        self.assertLess(time.monotonic() - started, 10)

    def test_a_held_lock_skips_the_run(self) -> None:
        with mock.patch.dict(os.environ, self.env, clear=True):
            lock = update_check.lock_state(str(self.state))
            assert lock is not None
            try:
                self.assertEqual(tool_check.run(b""), "{}")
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
