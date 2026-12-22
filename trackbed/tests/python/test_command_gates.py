"""Contract tests for the gates that skill helpers share."""

from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

LIB = Path(__file__).resolve().parents[2] / "scripts" / "lib"
sys.path.insert(0, str(LIB))
import command_gates  # noqa: E402
from command_gates import GatedCommands, JsonArgumentParser, Stop, decode, emit, usage_error  # noqa: E402

REPORTING = GatedCommands(report_argv=True)
WITHHOLDING = GatedCommands(report_argv=False)
SLEEP = [sys.executable, "-c", "import time; time.sleep(30)", "last-argument"]


class CommandGatesTests(unittest.TestCase):
    def stop(self, call, *args, **options) -> Stop:
        with self.assertRaises(Stop) as caught:
            call(*args, **options)
        return caught.exception

    def test_a_gate_refusal_is_blocked_and_a_wrong_invocation_is_an_error(self):
        refused = Stop("dirty_worktree", "Commit first.")
        self.assertEqual((refused.status, refused.details, str(refused)), ("blocked", {}, "Commit first."))
        self.assertEqual(usage_error("state_invalid", "Rerun.").status, "error")

        stop = self.stop(JsonArgumentParser(prog="helper").parse_args, ["--unknown"])
        self.assertEqual((stop.status, stop.reason), ("error", "usage"))
        self.assertIn("--unknown", stop.message)

    def test_run_returns_any_exit_status_and_gives_the_command_no_input(self):
        script = "import sys; print(len(sys.stdin.read())); sys.exit(3)"
        for commands in (REPORTING, WITHHOLDING):
            result = commands.run([sys.executable, "-c", script], None, "unused")
            self.assertEqual((result.returncode, result.stdout), (3, b"0\n"))

    def test_a_command_that_cannot_start_stops_with_the_callers_reason(self):
        argv = ["trackbed-missing-command", "one", "two", "three"]
        for commands, details in ((REPORTING, {"command": argv}), (WITHHOLDING, {})):
            with self.subTest(report_argv=commands.report_argv):
                stop = self.stop(commands.run, argv, None, "gh_failed")
                self.assertEqual((stop.status, stop.reason, stop.details), ("blocked", "gh_failed", details))
                self.assertTrue(stop.message.startswith("`trackbed-missing-command one two` could not run: "))

    def test_a_timeout_shows_the_whole_command_only_when_reporting_it(self):
        reported = self.stop(REPORTING.run, SLEEP, None, "slow", 0.2)
        self.assertIn("last-argument", reported.message)
        self.assertEqual(reported.details, {"command": SLEEP})

        withheld = self.stop(WITHHOLDING.run, SLEEP, None, "slow", 0.2)
        self.assertEqual(withheld.message, f"`{' '.join(SLEEP[:3])}` timed out after 0.2s.")
        self.assertEqual(withheld.details, {})

    def test_git_accepts_only_the_listed_exit_statuses(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q", directory], check=True)
            missing = ("show-ref", "--verify", "--quiet", "refs/heads/absent")
            self.assertEqual(REPORTING.git(root, *missing, ok=(0, 1)).returncode, 1)

            failed = {"exit_code": 1, "stderr": ""}
            for commands, details in ((REPORTING, {**failed, "command": ["git", *missing]}), (WITHHOLDING, failed)):
                with self.subTest(report_argv=commands.report_argv):
                    stop = self.stop(commands.git, root, *missing, reason="ref_missing")
                    self.assertEqual((stop.reason, stop.details), ("ref_missing", details))
                    self.assertEqual(stop.message, "`git show-ref --verify` failed with exit 1.")

    def test_a_failure_keeps_the_end_of_stderr_and_the_callers_summary(self):
        result = subprocess.CompletedProcess(["gh"], 4, b"", b"x" * 700 + b"\xff tail\n")
        stop = REPORTING.failure("gh_failed", ["gh", "pr", "list", "--head"], result, "gh pr list failed.")
        self.assertEqual(stop.message, "gh pr list failed.")
        self.assertEqual(stop.details["exit_code"], 4)
        self.assertEqual(stop.details["stderr"], ("x" * 700 + "\ufffd tail")[-600:])

    def test_decode_refuses_output_that_is_not_utf_8(self):
        self.assertEqual(decode("blå\n".encode()), "blå\n")
        self.assertEqual(self.stop(decode, b"\xff").reason, "git_failed")
        self.assertEqual(self.stop(decode, b"\xff", "base_unresolved").reason, "base_unresolved")

    def test_emit_prints_one_sorted_line_and_returns_the_exit_code(self):
        extended = {**command_gates.GATE_EXIT_CODES, "needs_branch": 3}
        for status, codes, code in (
            ("ok", None, 0),
            ("blocked", None, 1),
            ("error", None, 2),
            ("needs_branch", extended, 3),
        ):
            with self.subTest(status=status), redirect_stdout(io.StringIO()) as output:
                fields = {"schema_version": 1, "message": "Done."}
                self.assertEqual(emit(status, fields, codes) if codes else emit(status, fields), code)
            expected = f'{{"message": "Done.", "reason": null, "schema_version": 1, "status": "{status}"}}\n'
            self.assertEqual(output.getvalue(), expected)
        with redirect_stdout(io.StringIO()) as output:
            emit("blocked", {"reason": "dirty_worktree"})
        self.assertEqual(json.loads(output.getvalue())["reason"], "dirty_worktree")


if __name__ == "__main__":
    unittest.main()
