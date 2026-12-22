"""Run the packaged CI rewrite helper in Bash and zsh against disposable remotes."""

import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

if __package__:
    from .script_loader import load_script
else:
    from script_loader import load_script

PLUGIN = Path(__file__).resolve().parents[2]
HELPER = PLUGIN / "skills/pr:fix-ci/scripts/rewrite.py"
STACK = PLUGIN / "scripts/git-rewrite/stack-publication.py"


class RewriteTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="trackbed 'rewrite' ")
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.repo = self.root / "repo"
        self.remote = self.root / "remote.git"
        self.state = self.root / "rewrite state.json"
        self.git("init", "--bare", str(self.remote), cwd=self.root)
        self.git("init", "-b", "development", str(self.repo), cwd=self.root)
        with (self.repo / ".git/config").open("a", encoding="utf-8") as config:
            config.write("[user]\n\tname = Fixture\n\temail = fixture@example.invalid\n[commit]\n\tgpgsign = false\n")
        self.git("commit", "--allow-empty", "-m", "Base")
        self.git("remote", "add", "origin", str(self.remote))
        self.git("push", "origin", "development")
        self.git("switch", "-c", "feature/test")
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.fake_gh('printf "development\\n"\n')

    def fake_gh(self, body):
        gh = self.bin / "gh"
        gh.write_text("#!/bin/sh\n" + body)
        gh.chmod(0o755)

    def git(self, *args, cwd=None):
        return subprocess.check_output(["git", *args], cwd=cwd or self.repo, stderr=subprocess.PIPE, text=True).strip()

    def write(self, name, content):
        (self.repo / name).write_text(content + "\n")

    def commit(self, subject, name, content):
        self.write(name, content)
        self.git("add", "--", name)
        self.git("commit", "-m", subject)

    def helper(self, shell, *args, status="ok", helper=HELPER, **env):
        command = [str(helper)] if helper == HELPER else [sys.executable, str(helper)]
        result = subprocess.run(
            [shell, "-eu", "-c", '"$@"', shell, *command, *args],
            cwd=self.repo,
            env={**os.environ, "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}", "TMPDIR": str(self.root), **env},
            capture_output=True,
            text=True,
            check=False,
        )
        if helper != HELPER:
            self.assertEqual(result.returncode, 0, result.stderr)
            return result.stdout
        data = json.loads(result.stdout)
        self.assertEqual(result.returncode, int(status == "stopped"), (data, result.stderr))
        self.assertEqual(data["status"], status, data)
        return data

    def prepare(self, shell, mode, *args, **kwargs):
        return self.helper(shell, "prepare", "--mode", mode, "--state", str(self.state), *args, **kwargs)

    def step(self, shell, action, *args, **kwargs):
        return self.helper(shell, action, "--state", str(self.state), *args, **kwargs)

    def test_fixup_groups_staged_unstaged_and_orphan_files(self):
        literal = "file[*]\nname"
        self.commit("Original first", literal, "first")
        self.commit("Original second", "second", "second")
        original = self.git("rev-parse", "HEAD")
        self.git("push", "origin", "HEAD")
        outcomes = []
        for shell in ("bash", "zsh"):
            with self.subTest(shell=shell):
                self.assertEqual(self.prepare(shell, "fixup")["base"], "development")
                self.write(literal, "first fixed")
                self.write("second", "second fixed")
                self.git("add", "second")
                self.write("orphan file", "new")
                self.step(shell, "fixup", "--orphan-message", "Add orphan file")
                outcomes.append(self.git("log", "--format=%s", "--reverse", "origin/development..HEAD"))
                self.assertEqual(self.git("show", f"HEAD~2:{literal}"), "first fixed")
                self.assertEqual(self.git("show", "HEAD~1:second"), "second fixed")
                self.assertEqual(self.git("show", "HEAD:orphan file"), "new")
                self.assertEqual(self.git("status", "--porcelain"), "")
                self.assertEqual(self.step(shell, "publish")["head"], self.git("rev-parse", "HEAD"))
                self.assertEqual(
                    self.git("rev-parse", "refs/heads/feature/test", cwd=self.remote), self.git("rev-parse", "HEAD")
                )
                self.git("reset", "--hard", original)
                self.git("push", "--force", "origin", "HEAD")
                self.state.unlink()
        self.assertEqual(outcomes, ["Original first\nOriginal second\nAdd orphan file"] * 2)

    def test_consolidation_uses_pr_target_and_preserves_orphan(self):
        self.commit("Original first", "first", "one")
        self.commit("Original second", "second", "two")
        self.commit("[FIX PIPELINE] First", "first", "changed")
        self.commit("[FIX PIPELINE] Orphan", "orphan", "new")
        original = self.git("rev-parse", "HEAD")
        self.git("push", "origin", "HEAD")
        outcomes = []
        for shell in ("bash", "zsh"):
            with self.subTest(shell=shell):
                info = self.prepare(shell, "consolidation")
                self.assertEqual(
                    [fix["subject"] for fix in info["fix_commits"]], ["[FIX PIPELINE] First", "[FIX PIPELINE] Orphan"]
                )
                self.step(shell, "consolidation")
                self.assertEqual(self.git("show", "HEAD~2:first"), "changed")
                self.assertEqual(self.git("diff", original, "HEAD"), "")
                outcomes.append(self.git("log", "--format=%s", "--reverse", "origin/development..HEAD"))
                self.git("reset", "--hard", original)
                self.state.unlink()
        self.assertEqual(outcomes, ["Original first\nOriginal second\n[FIX PIPELINE] Orphan"] * 2)

    def test_intervening_push_is_rejected_after_fetch_for_both_flows(self):
        self.commit("Original", "first", "one")
        self.git("push", "origin", "HEAD")
        collaborator = self.root / "collaborator"
        self.git("clone", "--branch", "feature/test", str(self.remote), str(collaborator))
        self.git("config", "user.name", "Collaborator", cwd=collaborator)
        self.git("config", "user.email", "collaborator@example.invalid", cwd=collaborator)
        for shell in ("bash", "zsh"):
            for mode in ("fixup", "consolidation"):
                with self.subTest(shell=shell, mode=mode):
                    self.git("fetch", "origin")
                    self.git("reset", "--hard", "origin/feature/test")
                    observed = self.git("rev-parse", "HEAD")
                    self.prepare(shell, mode)
                    self.git("commit", "--allow-empty", "-m", "Collaborator", cwd=collaborator)
                    self.git("push", "origin", "HEAD", cwd=collaborator)
                    self.git("fetch", "origin")
                    self.assertEqual(json.loads(self.state.read_text())["lease"]["oid"], observed)
                    self.git("commit", "--amend", "--allow-empty", "-m", "Rewritten")
                    stop = self.step(shell, "publish", status="stopped")
                    self.assertIn("stale info", stop["detail"])
                    self.assertEqual(
                        self.git("rev-parse", "refs/heads/feature/test", cwd=self.remote),
                        self.git("rev-parse", "HEAD", cwd=collaborator),
                    )
                    self.state.unlink()

    def test_publication_timeout_reports_failure_and_keeps_original_snapshot(self):
        self.git("push", "origin", "HEAD")
        self.prepare("bash", "fixup")
        snapshot = self.state.read_bytes()
        git = self.bin / "git"
        real_git = shutil.which("git")
        assert real_git is not None
        git.write_text(f'#!/bin/sh\nif [ "$3" = push ]; then exec sleep 3; fi\nexec {shlex.quote(real_git)} "$@"\n')
        git.chmod(0o755)
        rewrite = load_script("fix_ci_rewrite", HELPER)
        args = [str(HELPER), "publish", "--state", str(self.state)]
        output = io.StringIO()
        previous = Path.cwd()
        try:
            os.chdir(self.repo)
            with (
                patch.dict(os.environ, {"PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"}),
                patch.object(rewrite, "NETWORK_TIMEOUT", 0.5, create=True),
                patch.object(sys, "argv", args),
                redirect_stdout(output),
            ):
                self.assertEqual(rewrite.main(), 1)
        finally:
            os.chdir(previous)

        result = json.loads(output.getvalue())
        self.assertEqual(result["status"], "stopped")
        self.assertIn("Timed out after 0.5s", result["message"])
        self.assertIn("Could not confirm publication", result["message"])
        self.assertIn("Keep the original lease", result["message"])
        self.assertEqual(self.state.read_bytes(), snapshot)

    def test_prepare_cannot_replace_an_existing_snapshot(self):
        self.git("push", "origin", "HEAD")
        rewrite = load_script("fix_ci_rewrite", HELPER)
        args = [str(HELPER), "prepare", "--mode", "fixup", "--state", str(self.state)]
        previous = Path.cwd()
        try:
            os.chdir(self.repo)
            with patch.dict(os.environ, {"PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}"}):
                with patch.object(sys, "argv", args), redirect_stdout(io.StringIO()):
                    self.assertEqual(rewrite.main(), 0)
                    snapshot = self.state.read_bytes()
                    self.git("commit", "--allow-empty", "-m", "New remote tip")
                    self.git("push", "origin", "HEAD")
                    self.assertEqual(rewrite.main(), 1)
                    self.assertEqual(self.state.read_bytes(), snapshot)
        finally:
            os.chdir(previous)

    def test_capture_lease_requires_one_exact_ref_record(self):
        rewrite = load_script("fix_ci_rewrite", HELPER)
        oid = "a" * 40
        ref = "refs/heads/feature/test"
        record = f"{oid}\t{ref}"
        endpoint = str(self.remote)
        sha256_oid = "b" * 64
        valid_leases = ((sha256_oid, f"{sha256_oid}\t{ref}"), (oid, record), (oid, record + "\n"))
        for accepted_oid, observed in valid_leases:
            with (
                self.subTest(observed=observed),
                patch.object(rewrite, "push_endpoint", return_value=endpoint),
                patch.object(rewrite, "command", side_effect=[observed, "", ""]),
            ):
                self.assertEqual(
                    rewrite.capture_lease("feature/test"), {"endpoint": endpoint, "ref": ref, "oid": accepted_oid}
                )
        for observed in (record + "\n\n", f"{record}\n{record}\n", f"{oid}\t{ref}-other\n", f"{oid[:12]}\t{ref}"):
            with (
                self.subTest(observed=observed),
                patch.object(rewrite, "push_endpoint", return_value=endpoint),
                patch.object(rewrite, "command", side_effect=[observed]) as command,
            ):
                with self.assertRaisesRegex(rewrite.Stop, "Ambiguous remote branch observation"):
                    rewrite.capture_lease("feature/test")
                self.assertEqual(command.call_count, 1)

    def test_prepare_refuses_a_remote_with_several_push_urls(self):
        self.git("push", "origin", "HEAD")
        self.git("remote", "set-url", "--push", "origin", str(self.remote))
        self.git("remote", "set-url", "--add", "--push", "origin", "https://user:secret-token@example.invalid/mirror")
        for mode in ("fixup", "consolidation"):
            with self.subTest(mode=mode):
                stop = self.prepare("bash", mode, status="stopped")
                self.assertIn("must resolve to exactly one push URL", stop["message"])
                self.assertNotIn("secret-token", json.dumps(stop))
                self.assertFalse(self.state.exists())

    def test_missing_target_returns_same_stop_in_both_shells(self):
        self.git("push", "origin", "HEAD")
        self.fake_gh("exit 0\n")
        results = [self.prepare(shell, "fixup", status="stopped") for shell in ("bash", "zsh")]
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0]["message"], "Pull Request target branch is missing; stop before rewriting commits.")
        self.assertFalse(self.state.exists())

    def test_consolidation_conflict_aborts_and_preserves_commits(self):
        self.commit("Original", "first", "one")
        self.commit("[FIX PIPELINE] First", "first", "two")
        self.git("switch", "development")
        self.commit("Conflicting base change", "first", "different")
        self.git("push", "origin", "HEAD")
        self.git("switch", "feature/test")
        self.git("push", "origin", "HEAD")
        original = self.git("rev-parse", "HEAD")
        for shell in ("bash", "zsh"):
            with self.subTest(shell=shell):
                self.prepare(shell, "consolidation")
                outcome = self.step(shell, "consolidation", status="stopped")
                self.assertEqual(
                    outcome["message"],
                    "Consolidation failed due to conflicts. Your `[FIX PIPELINE]` commits are preserved on the branch.",
                )
                self.assertEqual(self.git("rev-parse", "HEAD"), original)
                self.assertEqual(self.git("status", "--porcelain"), "")
                self.state.unlink()

    def test_rewrites_stop_before_committing_during_an_unfinished_cherry_pick(self):
        self.commit("Original", "first", "one")
        self.git("push", "origin", "HEAD")
        original = self.git("rev-parse", "HEAD")
        self.write("first", "pending fix")
        marker = self.repo / self.git("rev-parse", "--git-path", "CHERRY_PICK_HEAD")
        for mode, options in (("fixup", ("--orphan-message", "Add fix")), ("consolidation", ())):
            with self.subTest(mode=mode):
                self.prepare("bash", mode)
                marker.write_text(original + "\n")
                self.assertIn("cherry-pick", self.step("bash", mode, *options, status="stopped")["message"])
                self.assertEqual(self.git("rev-parse", "HEAD"), original)
                self.assertEqual((self.repo / "first").read_text(), "pending fix\n")
                self.assertTrue(marker.exists())
                marker.unlink()
                self.state.unlink()

    def test_stack_publication_stops_before_restacking_during_an_unfinished_revert(self):
        stack_state = self.root / "stack.json"
        self.prepare("bash", "fixup", "--stack-state", str(stack_state))
        marker = self.repo / self.git("rev-parse", "--git-path", "REVERT_HEAD")
        marker.write_text(self.git("rev-parse", "HEAD") + "\n")
        self.fake_gh("exit 99\n")
        self.assertIn("revert", self.step("bash", "publish", status="stopped")["message"])
        self.assertTrue(marker.exists())

    def test_rebase_that_cannot_start_reports_git_error(self):
        self.git("config", "rebase.autoStash", "false")
        self.commit("Original", "first", "one")
        self.commit("[FIX PIPELINE] First", "first", "two")
        self.git("push", "origin", "HEAD")
        original = self.git("rev-parse", "HEAD")
        self.write("first", "uncommitted")
        for shell in ("bash", "zsh"):
            with self.subTest(shell=shell):
                self.prepare(shell, "consolidation")
                outcome = self.step(shell, "consolidation", status="stopped")
                self.assertEqual(outcome["message"], "The rebase could not start; history was not rewritten.")
                self.assertIn("unstaged changes", outcome["detail"])
                self.assertEqual(self.git("rev-parse", "HEAD"), original)
                self.assertEqual((self.repo / "first").read_text(), "uncommitted\n")
                self.state.unlink()

    def test_failed_restack_stops_before_stack_publication(self):
        self.commit("Original", "first", "one")
        self.git("push", "origin", "HEAD")
        original = self.git("rev-parse", "HEAD")
        self.fake_gh(
            """case "$*" in
  "stack view --json") printf '%s\n' '{"branches":[{"name":"feature/test"}]}' ;;
  "stack rebase --upstack --no-trunk") exit 9 ;;
  *) printf 'development\n' ;;
esac
"""
        )
        stack_state = str(self.root / "stack.json")
        self.helper("bash", "capture", "--state", stack_state, "--remote", "origin", helper=STACK)
        self.helper("bash", "prepare", "--state", stack_state, helper=STACK)
        self.git("commit", "--amend", "-m", "Rewritten")
        for shell in ("bash", "zsh"):
            with self.subTest(shell=shell):
                self.prepare(shell, "consolidation", "--stack-state", stack_state)
                outcome = self.step(shell, "publish", status="stopped")
                self.assertEqual(outcome["message"], "gh stack failed (exit 9).")
                self.assertEqual(self.git("rev-parse", "refs/heads/feature/test", cwd=self.remote), original)
                self.state.unlink()


if __name__ == "__main__":
    unittest.main()
