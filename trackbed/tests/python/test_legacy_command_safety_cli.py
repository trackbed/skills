from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

if __package__:
    from .script_loader import load_script
else:
    from script_loader import load_script

PARSER_LIB_DIR = Path(__file__).resolve().parents[2] / "hooks" / "lib"
sys.path.insert(0, str(PARSER_LIB_DIR))

from command_safety import cli as parser_cli  # noqa: E402
from command_safety.commit import COMMIT_REPLAY_ENV_VARS  # noqa: E402

ENTRY_POINT = load_script("git_command_parser", PARSER_LIB_DIR / "git_command_parser.py")

RM_RF_REASON = "rm -rf is blocked. Use `trash` instead (install: brew install trash). Files go to Trash for recovery."
COMMIT_PARSE_ERROR_REASON = "parse failed"
COMMIT_DEFAULT_PARSE_ERROR_REASON = "Unable to safely parse command."
UNPARSEABLE_COMMIT_COMMAND = "git commit -m $'x"


def json_line(value) -> str:
    return json.dumps(value) + "\n"


class GitCommandParserEntryPointTest(unittest.TestCase):
    """In-process contracts for the legacy parser CLI."""

    USAGE = "usage: git_command_parser.py <commit-contexts|rm-rf> <command> [parse-error-reason]\n"

    DISPATCH_CASES = [
        ("rm-rf", ["rm-rf", "rm -rf directory/"], json_line({"block": RM_RF_REASON})),
        (
            "commit-contexts",
            ["commit-contexts", "git -C repo commit", COMMIT_PARSE_ERROR_REASON],
            json_line([{"git_args": ["-C", "repo"], "git_env": []}]),
        ),
        (
            "commit-contexts without a parse-error reason",
            ["commit-contexts", UNPARSEABLE_COMMIT_COMMAND],
            json_line([{"parse_error": COMMIT_DEFAULT_PARSE_ERROR_REASON}]),
        ),
    ]

    def call_main(self, argv: list[str]) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with mock.patch.dict(os.environ), contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            for name in COMMIT_REPLAY_ENV_VARS:
                os.environ.pop(name, None)
            status = parser_cli.main(argv)
        return status, stdout.getvalue(), stderr.getvalue()

    def test_entry_point_reexports_the_package_dispatcher(self) -> None:
        self.assertIs(ENTRY_POINT.main, parser_cli.main)

    def test_main_dispatches_every_known_mode(self) -> None:
        for name, argv, expected_stdout in self.DISPATCH_CASES:
            with self.subTest(name=name):
                status, stdout, stderr = self.call_main(argv)

                self.assertEqual(status, 0)
                self.assertEqual(stdout, expected_stdout)
                self.assertEqual(stderr, "")

    def test_main_reports_usage_without_a_command(self) -> None:
        for name, argv in [("no arguments", []), ("mode only", ["rm-rf"])]:
            with self.subTest(name=name):
                status, stdout, stderr = self.call_main(argv)

                self.assertEqual(status, 2)
                self.assertEqual(stdout, "")
                self.assertEqual(stderr, self.USAGE)

    def test_main_rejects_an_unknown_mode(self) -> None:
        status, stdout, stderr = self.call_main(["not-a-mode", "git status"])

        self.assertEqual(status, 2)
        self.assertEqual(stdout, "")
        self.assertEqual(stderr, "unknown parser mode: not-a-mode\n")
