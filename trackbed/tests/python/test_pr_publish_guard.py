"""Tests for scripts/pr-publish-guard.py and the guard-pr-create hook module."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

if __package__:
    from .script_loader import load_script
else:
    from script_loader import load_script

PLUGIN_ROOT = Path(__file__).resolve().parents[2]
guard = load_script("pr_publish_guard", PLUGIN_ROOT / "scripts" / "pr-publish-guard.py")
sys.path.insert(0, str(PLUGIN_ROOT / "hooks" / "lib"))
from hook_runtime import guard_pr_create  # noqa: E402
from hook_runtime.safety import BlockCommand  # noqa: E402

TITLE = "feat(orchestration): enforce blueprint limits between lane steps"
BODY = "## What and why\n\nEnforce limits between steps.\n\nCloses SJAK-121\n"


def run(*args: str) -> subprocess.CompletedProcess[str]:
    """Run the helper in-process so coverage measures it."""
    stdout, stderr = io.StringIO(), io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(stderr):
        code = guard.main(list(args))
    return subprocess.CompletedProcess(list(args), code, stdout.getvalue(), stderr.getvalue())


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-c", "user.email=t@example.com", "-c", "user.name=t", *args],
        cwd=repo,
        check=True,
        stdout=subprocess.PIPE,
        text=True,
    )
    return result.stdout.strip()


class PublishGuardTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name).resolve()
        self.repo = base / "repo"
        subprocess.run(["git", "init", "-q", "-b", "feat/x", str(self.repo)], check=True)
        git(self.repo, "commit", "-q", "--allow-empty", "-m", "init")
        self.title = base / "title"
        self.body = base / "body"
        self.title.write_text(TITLE + "\n", encoding="utf-8")
        self.body.write_text(BODY, encoding="utf-8")
        self.previous_cwd = os.getcwd()
        os.chdir(self.repo)
        self.git_dir = Path(git(self.repo, "rev-parse", "--absolute-git-dir"))
        self.run_id = "0" * 32

    def tearDown(self) -> None:
        os.chdir(self.previous_cwd)
        self.tmp.cleanup()

    def record(self, *extra: str) -> subprocess.CompletedProcess[str]:
        return run(
            "record", "--run-id", self.run_id, "--title-file", str(self.title), "--body-file", str(self.body), *extra
        )

    def begin(self) -> None:
        result = run("begin", "--branch", "feat/x")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.run_id = result.stdout.split("PR_PUBLISH_GUARD_RUN_ID=", 1)[1].strip()

    def verify(self, **overrides: object) -> subprocess.CompletedProcess[str]:
        with mock.patch.object(guard, "pull_request", return_value=self.pr(**overrides)):
            return run("verify", "--pr", "7", "--run-id", self.run_id)

    def state(self, name: str) -> dict[str, object] | None:
        path = self.git_dir / "trackbed" / name
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None

    def pr(self, **overrides: object) -> dict[str, object]:
        data: dict[str, object] = {
            "number": 7,
            "title": TITLE,
            "body": BODY,
            "isDraft": False,
            "headRefName": "feat/x",
            "headRefOid": git(self.repo, "rev-parse", "HEAD"),
        }
        data.update(overrides)
        return data

    def test_begin_requires_the_current_branch(self) -> None:
        result = run("begin", "--branch", "other")
        self.assertEqual(result.returncode, 1)
        self.assertIn("not other", result.stderr)
        self.assertIsNone(self.state("pr-publish-guard.json"))

    def test_begin_drops_an_earlier_receipt(self) -> None:
        self.begin()
        expired_run = self.run_id
        self.assertEqual(self.record().returncode, 0)
        with mock.patch.object(guard.time, "time", return_value=time.time() + guard.MAX_AGE_SECONDS + 1):
            self.begin()
        self.assertIsNone(self.state("pr-description-receipt.json"))
        self.assertIn("does not belong", run("end", "--run-id", expired_run).stderr)
        self.assertEqual(self.record().returncode, 0)

    def test_second_run_cannot_replace_or_end_the_active_guard(self) -> None:
        self.begin()
        self.assertEqual(self.record().returncode, 0)
        self.assertIn("already active", run("begin", "--branch", "feat/x").stderr)
        owner = self.run_id
        self.run_id = "0" * 32
        self.assertIn("does not belong", self.record().stderr)
        self.assertIn("does not belong", self.verify().stderr)
        self.assertIn("does not belong", run("end", "--run-id", self.run_id).stderr)
        self.run_id = owner
        self.assertEqual(self.verify().returncode, 0)

    def test_held_lock_rejects_another_begin(self) -> None:
        path = self.git_dir / "trackbed" / "pr-publish-guard.json"
        with guard.locked_guard(str(path)):
            result = subprocess.run(
                [sys.executable, str(guard.__file__), "begin", "--branch", "feat/x"],
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertEqual(result.returncode, 1)
        self.assertIn("Unable to lock", result.stderr)
        self.begin()

    def test_record_binds_the_receipt_to_the_run_and_head(self) -> None:
        self.begin()
        result = self.record("--linear-issue", "sjak-121")
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = self.state("pr-description-receipt.json")
        guard_state = self.state("pr-publish-guard.json")
        assert receipt is not None and guard_state is not None
        self.assertEqual(self.run_id, guard_state["run_id"])
        self.assertEqual(receipt["run_id"], guard_state["run_id"])
        self.assertEqual(receipt["head"], git(self.repo, "rev-parse", "HEAD"))
        self.assertEqual(receipt["title"], TITLE)

    def test_record_rejects_unusable_descriptions(self) -> None:
        self.begin()
        cases = {
            "title": ("Enforce limits", BODY, "Conventional Commits"),
            "empty body": (TITLE, " \n", "empty"),
            "placeholder": (TITLE, "[Implementation approach]\n", "placeholder"),
            "missing requirement": (TITLE, "MISSING REQUIREMENT: rollback plan\n", "MISSING REQUIREMENT"),
            "plain issue link": (TITLE, "[SJAK-121](https://linear.app/x)\n", "Closes SJAK-121"),
            "different issue URL": (TITLE, "Closes https://linear.app/acme/issue/SJAK-1210/fix\n", "Closes SJAK-121"),
            "incidental mention": (TITLE, "This no longer closes SJAK-121.\n", "Closes SJAK-121"),
        }
        for name, (title, body, message) in cases.items():
            with self.subTest(name):
                self.title.write_text(title, encoding="utf-8")
                self.body.write_text(body, encoding="utf-8")
                result = self.record("--linear-issue", "SJAK-121")
                self.assertEqual(result.returncode, 1)
                self.assertIn(message, result.stderr)
                self.assertIsNone(self.state("pr-description-receipt.json"))

    def test_record_accepts_closing_and_reference_keywords(self) -> None:
        self.begin()
        for line in (
            "Fixes SJAK-121",
            "Related to SJAK-121",
            "Refs: [SJAK-121](https://linear.app/x)",
            "Closes https://linear.app/acme/issue/SJAK-121/fix",
        ):
            with self.subTest(line):
                self.body.write_text(f"Body.\n\n{line}\n", encoding="utf-8")
                self.assertEqual(self.record("--linear-issue", "SJAK-121").returncode, 0)

    def test_verify_accepts_the_published_receipt_and_ends_the_guard(self) -> None:
        self.begin()
        self.record()
        result = self.verify(body=BODY.replace("\n", "\r\n"))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PR_PUBLISH_GUARD=verified", result.stdout)
        self.assertIsNone(self.state("pr-publish-guard.json"))
        self.assertIsNone(self.state("pr-description-receipt.json"))

    def test_verify_rejects_a_pull_request_published_without_a_receipt(self) -> None:
        self.begin()
        with mock.patch.object(guard, "pull_request", return_value=self.pr()) as pull_request:
            result = run("verify", "--pr", "7", "--run-id", self.run_id)
        self.assertEqual(result.returncode, 1)
        self.assertIn("not published through it", result.stderr)
        pull_request.assert_not_called()
        self.assertIsNotNone(self.state("pr-publish-guard.json"))

    def test_verify_rejects_a_mismatched_pull_request(self) -> None:
        self.begin()
        self.record()
        result = self.verify(title="feat: hand-written")
        self.assertEqual(result.returncode, 1)
        self.assertIn("title is 'feat: hand-written'", result.stderr)

    def test_verify_rejects_drafts_and_changed_bodies(self) -> None:
        self.begin()
        self.record()
        for fields, diagnostic in (
            ({"isDraft": True}, "ready for review"),
            ({"isDraft": None}, "ready for review"),
            ({"body": BODY.replace("Closes SJAK-121", "")}, "body does not match"),
        ):
            with self.subTest(fields):
                result = self.verify(**fields)
                self.assertEqual(result.returncode, 1)
                self.assertIn(diagnostic, result.stderr)
                self.assertIsNotNone(self.state("pr-publish-guard.json"))

    def test_attachment_receipt_accepts_uploads_partial_uploads_and_the_prepared_fallback(self) -> None:
        self.begin()
        base = self.title.parent
        image = "./.trackbed/pr-evidence/run/01-before-thing.png"
        video = "./.trackbed/pr-evidence/run/02-after-thing.mp4"
        image_url = "https://github.com/user-attachments/assets/00000000-0000-0000-0000-000000000001"
        video_url = "https://github.com/user-attachments/assets/00000000-0000-0000-0000-000000000002"
        fallback, attachments = base / "fallback", base / "attach.nul"
        self.body.write_text(f"{BODY}\n![Before]({image}) \t\n", encoding="utf-8")
        fallback_body = f"{BODY}\n_Before_\n"
        fallback.write_text(fallback_body, encoding="utf-8")
        attachments.write_text(f"{image}#Before\0{video}\0", encoding="utf-8")
        result = self.record("--attach-file", str(attachments), "--fallback-body-file", str(fallback))
        self.assertEqual(result.returncode, 0, result.stderr)
        receipt = self.state("pr-description-receipt.json")
        assert receipt is not None
        uploaded = f"{BODY}\n![Before]({image_url})\n\n{video_url}"
        self.assertTrue(guard.matches_body(uploaded, receipt))
        self.assertTrue(guard.matches_body(f"{fallback_body}\n{video_url}", receipt))
        self.assertTrue(guard.matches_body(fallback_body, receipt))
        self.assertFalse(guard.matches_body(uploaded.replace("Closes SJAK-121", ""), receipt))
        self.assertFalse(guard.matches_body(uploaded.replace(image_url, "https://example.com/image.png"), receipt))
        self.assertEqual(self.verify(body=uploaded).returncode, 0)

    def test_verify_requires_an_active_guard(self) -> None:
        result = self.verify()
        self.assertEqual(result.returncode, 1)
        self.assertIn("No publish guard is active", result.stderr)

    def test_pull_request_reports_gh_failures(self) -> None:
        failure = subprocess.CalledProcessError(1, ["gh"], stderr=b"HTTP 401: Bad credentials\n")
        with mock.patch.object(guard.subprocess, "run", side_effect=failure):
            with self.assertRaisesRegex(guard.GuardError, "Bad credentials"):
                guard.pull_request("7")
        ok = subprocess.CompletedProcess([], 0, stdout=json.dumps(self.pr()).encode())
        with mock.patch.object(guard.subprocess, "run", return_value=ok) as gh:
            self.assertEqual(guard.pull_request("7")["number"], 7)
        self.assertIn("body,isDraft", gh.call_args.args[0][-1])
        self.assertEqual(gh.call_args.kwargs["env"]["GH_PROMPT_DISABLED"], "1")

    def test_end_removes_the_state(self) -> None:
        self.begin()
        self.record()
        self.assertEqual(run("end", "--run-id", self.run_id).stdout.strip(), "PR_PUBLISH_GUARD=ended")
        self.assertFalse((self.git_dir / "trackbed" / "pr-publish-guard.json").exists())
        self.assertFalse((self.git_dir / "trackbed" / "pr-description-receipt.json").exists())

    def test_hook_reads_the_state_the_script_writes(self) -> None:
        command = "gh pr create --title x"
        guard_pr_create.check(command, "", str(self.repo))
        self.begin()
        with self.assertRaisesRegex(BlockCommand, "trackbed:pr:create"):
            guard_pr_create.check(command, "", str(self.repo))
        self.record()
        guard_pr_create.check(command, "", str(self.repo))

    def test_hook_resolves_leading_cd_and_shell_continuations(self) -> None:
        self.begin()
        for prefix, cwd in (("", str(self.repo)), ('cd -- "repo" && ', self.tmp.name)):
            with self.subTest(prefix), self.assertRaisesRegex(BlockCommand, "trackbed:pr:create"):
                guard_pr_create.check(prefix + "gh \\\n  pr create", "", cwd)

    def test_hook_follows_every_cd_before_the_creation_command(self) -> None:
        self.begin()
        for command in (
            'set -e; cd "repo" && gh pr create',
            f"cd /; cd -- '{self.repo}' && gh pr create",
            "(pushd repo && gh pr create)",
        ):
            with self.subTest(command), self.assertRaisesRegex(BlockCommand, "trackbed:pr:create"):
                guard_pr_create.check(command, "", self.tmp.name)
        # A cd after the creation command, or one inside a quoted argument, does not count.
        guard_pr_create.check("gh pr create; cd repo", "", self.tmp.name)
        guard_pr_create.check("gh pr create --title 'x; cd repo'", "", self.tmp.name)

    def test_hook_allows_the_standalone_help_probe(self) -> None:
        self.begin()
        for command in ("env GH_PROMPT_DISABLED=1 gh pr create --help", "gh pr create -h"):
            with self.subTest(command):
                guard_pr_create.check(command, "", str(self.repo))
        for command in (
            "gh pr create --help; gh pr create",
            "gh pr create --help && gh pr create --title x",
            "gh pr create --title x --body --help",
            "env X=1; gh pr create --help",
            "gh pr create --help\ngh pr create",
        ):
            with self.subTest(command), self.assertRaisesRegex(BlockCommand, "trackbed:pr:create"):
                guard_pr_create.check(command, "", str(self.repo))

    def test_block_message_names_the_run_id_for_pr_create(self) -> None:
        self.begin()
        with self.assertRaisesRegex(BlockCommand, "--publish-guard-run-id " + self.run_id):
            guard_pr_create.check("gh pr create", "", str(self.repo))

    def test_hook_allows_outside_a_git_repository(self) -> None:
        guard_pr_create.check("gh pr create", "", self.tmp.name)


class CreationDetectionTest(unittest.TestCase):
    CASES = {
        "gh pr create --title x": True,
        "env GH_PROMPT_DISABLED=1 gh pr create \\\n  --base main": True,
        "gh -R acme/app pr create": True,
        "/usr/local/bin/gh pr new": True,
        "git status && gh pr create": True,
        "gh api repos/acme/app/pulls -f title=x": True,
        "gh api repos/acme/app/pulls --method POST --input body.json": True,
        "gh api graphql -f query='mutation { createPullRequest(input: {}) { x } }'": True,
        "gh api -X POST -f title='feat: support A & B' -f head=x -f base=main repos/acme/app/pulls": True,
        'gh api -f body="a; b | c" --method POST repos/acme/app/pulls': True,
        "gh pr create --title 'A & B'": True,
        "gh api graphql --input /tmp/create-pr.json": True,
        "gh api graphql -F query=@/tmp/create-pr.graphql": True,
        "gh api graphql -f query='query { viewer { login } }'": False,
        "gh pr view": False,
        "gh pr view; echo pr create": False,
        "ghost pr create": False,
        "gh api repos/acme/app/pulls": False,
        "gh api 'repos/acme/app/pulls?head=acme:x'": False,
        "gh api repos/acme/app/pulls/12/comments -f body=x": False,
        "git commit -m 'gh'": False,
    }

    def test_detects_pull_request_creation(self) -> None:
        for command, expected in self.CASES.items():
            with self.subTest(command):
                self.assertEqual(guard_pr_create.creation_start(command) is not None, expected)


if __name__ == "__main__":
    unittest.main()
