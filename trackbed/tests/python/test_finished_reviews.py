"""Behavioral tests for saving a finished review and posting it from the review queue.

The reviews are saved by the real save script in real Git worktrees. Every GitHub call runs against a fake `gh`
placed first on PATH, which logs each call with its stdin, so a test can prove what was posted and that nothing
else was.
"""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any
from unittest import mock

if __package__:
    from .script_loader import load_script
else:
    from script_loader import load_script

SKILLS = Path(__file__).resolve().parents[2] / "skills"
QUEUE_SCRIPT = SKILLS / "pr:review-queue" / "scripts" / "finished-reviews.py"
SAVE_SCRIPT = SKILLS / "pr:github-review" / "scripts" / "save-prepared-review.py"
with mock.patch.object(sys, "path", [str(QUEUE_SCRIPT.parent), *sys.path]):
    finished_reviews = load_script("finished_reviews", QUEUE_SCRIPT)
save_prepared_review = load_script("save_prepared_review", SAVE_SCRIPT)

HEAD = "a" * 40
OTHER = "b" * 40
BODY = "Two questions inline."
COMMENT = {"path": "src/a.ts", "line": 3, "side": "RIGHT", "body": "What happens when `items` is empty?"}
FAKE_GH = """#!{python}
import json, os, sys
key = " ".join(sys.argv[1:])
data = sys.stdin.read() if key.endswith("--input -") else ""
with open(os.environ["FAKE_GH_LOG"], "a", encoding="utf-8") as handle:
    handle.write(json.dumps([key, data]) + "\\n")
with open(os.environ["FAKE_GH_RESPONSES"], encoding="utf-8") as handle:
    response = json.load(handle).get(key, {{"stderr": "unexpected gh call: " + key, "exit": 97}})
sys.stdout.write(response.get("stdout", ""))
sys.stderr.write(response.get("stderr", ""))
sys.exit(response.get("exit", 0))
"""


def git(cwd: Path, *args: str) -> None:
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", *identity, *args], cwd=cwd, check=True, capture_output=True)


def view_call(pr: int) -> str:
    return f"pr view {pr} --repo acme/demo --json author,state,headRefOid,baseRefName"


def reviews_call(pr: int) -> str:
    return f"api --paginate --slurp repos/acme/demo/pulls/{pr}/reviews"


def post_call(pr: int) -> str:
    return f"api -X POST repos/acme/demo/pulls/{pr}/reviews --input -"


class FinishedReviewsCase(unittest.TestCase):
    def setUp(self) -> None:
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.tmp = Path(workspace.name).resolve()
        fake_gh = self.tmp / "gh"
        fake_gh.write_text(FAKE_GH.format(python=sys.executable), encoding="utf-8")
        fake_gh.chmod(0o755)
        self.log = self.tmp / "gh.log"
        self.log.touch()
        self.responses_file = self.tmp / "responses.json"
        environment = {
            # The invalid-root fixture must stay outside Git even with TMPDIR inside the checkout.
            "GIT_CEILING_DIRECTORIES": str(self.tmp.parent),
            "PATH": f"{self.tmp}{os.pathsep}{os.environ.get('PATH', '')}",
            "FAKE_GH_LOG": str(self.log),
            "FAKE_GH_RESPONSES": str(self.responses_file),
        }
        patcher = mock.patch.dict(os.environ, environment)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.queue = self.tmp / "queue"
        self.queue.mkdir()
        git(self.queue, "init", "-q")
        git(self.queue, "commit", "-q", "--allow-empty", "-m", "start")
        previous = Path.cwd()
        os.chdir(self.queue)
        self.addCleanup(os.chdir, previous)
        self.responses: dict[str, dict[str, Any]] = {"api user": {"stdout": '{"login": "octocat"}'}}

    def pull_request(self, pr: int, *reviews: dict[str, Any], **changes: str) -> None:
        value = {"author": "hubot", "state": "OPEN", "head": HEAD, "base": "main", **changes}
        view = {
            "author": {"login": value["author"]},
            "state": value["state"],
            "headRefOid": value["head"],
            "baseRefName": value["base"],
        }
        self.responses[view_call(pr)] = {"stdout": json.dumps(view)}
        self.responses[reviews_call(pr)] = {"stdout": json.dumps([list(reviews)])}
        url = f"https://github.com/acme/demo/pull/{pr}#pullrequestreview-9"
        self.responses[post_call(pr)] = {"stdout": json.dumps({"state": "COMMENTED", "html_url": url})}

    def review(self, pr: int, *options: str, name: str = "", login: str = "octocat", **fields: Any) -> Path:
        """Finish a review of `pr` in its own worktree, and serve the open Pull Request it reviewed."""
        root = self.tmp / (name or f"review-{pr}")
        if not root.exists():
            git(self.queue, "worktree", "add", "-q", "--detach", str(root))
        report = root / "GITHUB_PR_REVIEW_OVERVIEW.md"
        report.write_text(f"# Review of {pr}\n", encoding="utf-8")
        target = ["--repo", "acme/demo", "--pr", str(pr), "--self", login, "--head", HEAD, "--base", "main"]
        counts = [] if "--omitted" in options else ["--omitted", "0"]
        verdict = [] if "--verdict" in options else ["--verdict", "comment"]
        argv = ["--root", str(root), "--report", str(report), *target, *verdict, *counts, *options]
        code, output, errors = self.run_main(
            save_prepared_review, argv, json.dumps({"body": BODY, "comments": [COMMENT], **fields})
        )
        self.assertEqual((code, output), (0, "saved\n"), errors)
        if view_call(pr) not in self.responses:
            self.pull_request(pr)
        return root

    def run_main(self, module: Any, argv: list[str], stdin: str = "") -> tuple[int, str, str]:
        self.responses_file.write_text(json.dumps(self.responses), encoding="utf-8")
        output, errors = io.StringIO(), io.StringIO()
        stream = io.TextIOWrapper(io.BytesIO(stdin.encode("utf-8")), encoding="utf-8")
        with mock.patch.object(sys, "stdin", stream), redirect_stdout(output), redirect_stderr(errors):
            code = module.main(argv)
        return code, output.getvalue(), errors.getvalue()

    def listing(self, *prs: int) -> dict[str, Any]:
        code, output, self.errors = self.run_main(
            finished_reviews, ["list", "--repo", "acme/demo", *[str(pr) for pr in prs]]
        )
        self.assertEqual(code, 0, self.errors)
        document: dict[str, Any] = json.loads(output)
        return document

    def listed(self, *prs: int) -> dict[int, dict[str, Any]]:
        return {entry["pr"]: entry for entry in self.listing(*prs)["reviews"]}

    def reply(self, text: str, offer: str) -> list[dict[str, Any]]:
        argv = ["post", "--repo", "acme/demo", "--offer", offer]
        code, output, errors = self.run_main(finished_reviews, argv, text)
        self.assertEqual(code, 0, errors)
        return [json.loads(line) for line in output.splitlines()]

    def offer(self, *prs: int) -> str:
        offer = self.listing(*prs)["offer"]
        assert isinstance(offer, str)
        return offer

    def writes(self) -> list[tuple[str, dict[str, Any]]]:
        calls = [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]
        return [(key, json.loads(data)) for key, data in calls if "-X" in key]


class ListTest(FinishedReviewsCase):
    def test_shows_the_verdict_and_counts_of_each_finished_review_without_writing(self) -> None:
        root = self.review(12, "--verdict", "request-changes", "--omitted", "2", "--incomplete")
        document = self.listing(12)
        self.assertIsNone(document["offer"])
        self.assertEqual(document["reviewer"], "octocat")
        (entry,) = document["reviews"]
        self.assertEqual(entry["state"], "incomplete")
        self.assertIn("own workspace", entry["reason"])
        self.assertEqual(entry["inline"], [COMMENT])
        self.assertEqual((entry["verdict"], entry["comments"], entry["omitted"]), ("request-changes", 1, 2))
        self.assertIs(entry["incomplete"], True)
        self.assertEqual((entry["body"], entry["worktree"]), (BODY, str(root)))
        self.assertEqual(self.writes(), [])

    def test_skips_and_explains_reviews_that_cannot_be_posted(self) -> None:
        pending = {"state": "PENDING", "user": {"login": "octocat"}}
        mine = {"state": "COMMENTED", "user": {"login": "octocat"}, "commit_id": HEAD, "body": BODY}
        for pr in (2, 3, 4, 5, 6):
            self.review(pr)
        self.pull_request(2, head=OTHER)
        self.pull_request(3, pending)
        self.pull_request(4, mine)
        self.pull_request(5, base="release")
        self.pull_request(6, state="MERGED")
        self.review(7, body=" ")
        listed = self.listed(1, 2, 3, 4, 5, 6, 7)
        self.assertEqual({entry["state"] for entry in listed.values()}, {"skipped"})
        self.assertEqual(
            {pr: entry["reason"] for pr, entry in listed.items()},
            {
                1: "no finished review saved in this repository's worktrees",
                2: "PR head moved",
                3: "pending review already exists",
                4: "you already reviewed this head",
                5: "PR base changed",
                6: "the PR is merged",
                7: "prepared review body is empty",
            },
        )

    def test_a_report_changed_after_the_save_is_not_offered(self) -> None:
        root = self.review(12)
        (root / "GITHUB_PR_REVIEW_OVERVIEW.md").write_text("edited", encoding="utf-8")
        self.assertEqual(self.listed(12)[12]["reason"], "the report changed after the review was saved")

    def test_ignores_another_reviewers_review_and_warns_about_an_unusable_record(self) -> None:
        self.review(12, login="someone-else")
        self.review(13)
        record = self.queue / ".git" / "worktrees" / "review-13" / "trackbed-prepared-review.json"
        for content in ("not json", '{"schemaVersion": 99}', '{"schemaVersion": 1, "pr": 13}'):
            with self.subTest(content=content):
                record.write_text(content, encoding="utf-8")
                listed = self.listed(12, 13)
                self.assertEqual([entry["state"] for entry in listed.values()], ["skipped", "skipped"])
                self.assertIn("cannot use the saved review in", self.errors)

    def test_uses_the_newest_of_two_saved_reviews(self) -> None:
        for name, saved_at in (("new", "2026-12-22T10:00:00Z"), ("old", "2026-12-21T10:00:00Z")):
            self.review(12, name=name, body=name)
            record = self.queue / ".git" / "worktrees" / name / "trackbed-prepared-review.json"
            content = {**json.loads(record.read_text(encoding="utf-8")), "saved_at": saved_at}
            record.write_text(json.dumps(content), encoding="utf-8")
        self.assertEqual(self.listed(12)[12]["body"], "new")

    def test_finds_a_review_in_a_worktree_with_an_unusual_path(self) -> None:
        for pr, name in ((12, 'r\u00e9view "12"'), (13, "review\n13"), (14, "review\u202814")):
            with self.subTest(name=name):
                root = self.review(pr, name=name)
                entry = self.listed(pr)[pr]
                self.assertEqual((entry["state"], entry.get("worktree")), ("ready", str(root)))

    def test_an_unreadable_pull_request_is_skipped_without_hiding_the_others(self) -> None:
        self.review(12)
        self.review(13)
        self.responses[view_call(12)] = {"stderr": "HTTP 502", "exit": 1}
        listed = self.listed(12, 13)
        self.assertIn("could not read the Pull Request", listed[12]["reason"])
        self.assertEqual(listed[13]["state"], "ready")


class PostTest(FinishedReviewsCase):
    def test_posts_only_the_picked_reviews_as_comments_whatever_their_verdict(self) -> None:
        for pr, verdict in ((12, "approve"), (13, "request-changes"), (14, "comment")):
            self.review(pr, "--verdict", verdict)
        first, *results = self.reply("post 12 and #13 as comments", self.offer(12, 13, 14))
        self.assertEqual(first, {"accepted": True, "prs": [12, 13]})
        self.assertEqual([item["submit_status"] for item in results], ["submitted — COMMENTED"] * 2)
        self.assertEqual(results[0]["url"], "https://github.com/acme/demo/pull/12#pullrequestreview-9")
        payload = {"commit_id": HEAD, "event": "COMMENT", "body": BODY, "comments": [COMMENT]}
        self.assertEqual(self.writes(), [(post_call(12), payload), (post_call(13), payload)])

    def test_accepts_all_and_ways_to_name_pull_requests(self) -> None:
        for reply, expected in (
            ("post all as comments", [12, 13]),
            ("Yes, please post them all.", [12, 13]),
            ("Post the prepared reviews to PRs 13, 12", [12, 13]),
            ("publish https://github.com/acme/demo/pull/13 as a comment", [13]),
            ("post Acme/demo#12", [12]),
            ('"post 12, 13."', [12, 13]),
            ("post 12, 13...", [12, 13]),
            ("Submit PR12 as comment only", [12]),
            ("post review 12", [12]),
            ("Post the prepared review to Pull Request 12", [12]),
            ("post the finished reviews for pull requests 12 and 13", [12, 13]),
            ("post the review of 12 as a comment", [12]),
            ("ok, publish all the finished reviews as comment reviews", [12, 13]),
            ("post only PR 12 and PR 13, please", [12, 13]),
        ):
            with self.subTest(reply=reply):
                self.assertEqual(finished_reviews.picked(reply, "acme/demo", [12, 13]), expected)

    def test_ambiguous_ranges_stop_before_looking_up_saved_reviews(self) -> None:
        offer = finished_reviews.make_offer(
            "acme/demo", [{"pr": pr, "id": f"{pr:016x}", "state": "ready"} for pr in (12, 13, 14)]
        )
        self.assertEqual(finished_reviews.picked("post 12,14 as comments", "acme/demo", [12, 13, 14]), [12, 14])
        with mock.patch.object(finished_reviews, "saved_reviews") as lookup:
            for reply in (
                "post 12..14",
                "post #12...#14",
                "post 12 .. #14",
                "post acme/demo#12..14",
                "post 12:14 as comments",
                "post #12 : #14",
                "post acme/demo#12:PR14",
                "post https://github.com/acme/demo/pull/12:14",
                "post 12;14",
                "post 12+14",
            ):
                with self.subTest(reply=reply):
                    (result,) = self.reply(reply, offer)
                    self.assertIs(result["accepted"], False)
            lookup.assert_not_called()
        self.assertEqual(self.log.read_text(encoding="utf-8"), "")

    def test_explicit_list_with_url_and_final_period_posts_only_named_comments(self) -> None:
        for pr in (12, 13, 14):
            self.review(pr)
        reply = "post Acme/demo#14, https://github.com/acme/demo/pull/12."
        first, *_ = self.reply(reply, self.offer(12, 13, 14))
        self.assertEqual(first, {"accepted": True, "prs": [12, 14]})
        self.assertEqual(
            [(call, data["event"]) for call, data in self.writes()],
            [(post_call(12), "COMMENT"), (post_call(14), "COMMENT")],
        )

    def test_refuses_every_other_reply_and_posts_nothing(self) -> None:
        self.review(12)
        self.review(13)
        offer = self.offer(12, 13)
        for reply in (
            "",
            "yes",
            "all",
            "12, 13",
            "post",
            "post them",
            "post none",
            "post all except 13",
            "post all but 13",
            "post 12, not 13",
            "don't post 12",
            "don’t post 12",
            "should I post 12?",
            "post 12 if CI passes",
            "post 12 as approve",
            "post 12 and approve 13",
            "post 12 as request changes",
            "post 12-13",
            "post 12#13",
            "post https://github.com/acme/demo/pull/12/13",
            "post 12 to 13",
            "post PRs 12 to PR 13",
            "post 12 and review 13",
            "Post 12, review 13",
            "post 12 and please review 13",
            "post 12 and request review for 13",
            "post 12 and pull 13",
            "post all and review them",
            "post 14",
            "post all and 12",
            "post other/demo#12",
            "post https://github.com/other/demo/pull/12",
            "/trackbed:pr:review-queue post all",
            "start 12 and post 13",
            "post 12 as comment and start a workspace for 13",
            "post 12 only; comment on 13",
            "post 12. Comment on 13.",
            "post the review of 12 on 13 as a comment",
            "post review 12 to PR 13",
            "post a comment on 12",
            "post all reviews for 12",
        ):
            with self.subTest(reply=reply):
                (result,) = self.reply(reply, offer)
                self.assertIs(result["accepted"], False)
                self.assertIn('"post all as comments"', result["example"])
        self.assertEqual(self.writes(), [])

    def test_mixed_offer_requires_complete_names_even_after_the_incomplete_review_is_replaced(self) -> None:
        self.review(12, "--incomplete")
        self.review(13, "--omitted", "2")
        self.review(14)
        offer = self.offer(12, 13, 14)
        self.review(12)
        with mock.patch.object(finished_reviews, "saved_reviews") as lookup:
            for text in ("post all", "publish them all as comments", "post 12", "post 14 and 12", "yes"):
                with self.subTest(text=text):
                    (result,) = self.reply(text, offer)
                    self.assertIs(result["accepted"], False)
                    self.assertNotIn("all", result["example"])
                    self.assertIn("post 13 as comment", result["example"])
            lookup.assert_not_called()
        self.assertEqual(self.writes(), [])
        first, *_ = self.reply("post 14, 13 as comments", offer)
        self.assertEqual(first, {"accepted": True, "prs": [13, 14]})
        self.assertEqual([call for call, _ in self.writes()], [post_call(13), post_call(14)])

    def test_complete_offer_still_allows_all_when_a_finding_cannot_be_anchored(self) -> None:
        self.review(12, "--omitted", "2")
        self.review(13)
        first, *_ = self.reply("post all as comments", self.offer(12, 13, 14))
        self.assertEqual(first, {"accepted": True, "prs": [12, 13]})
        self.assertEqual([payload["comments"] for _, payload in self.writes()], [[COMMENT], [COMMENT]])

    def test_a_complete_review_that_loses_coverage_is_skipped(self) -> None:
        self.review(12)
        self.review(13)
        offer = self.offer(12, 13)
        self.review(13, "--incomplete")
        _, posted, changed = self.reply("post all", offer)
        self.assertTrue(posted["submit_status"].startswith("submitted"))
        self.assertIn("changed", changed["submit_status"])
        self.assertEqual([call for call, _ in self.writes()], [post_call(12)])

    def test_a_review_that_changed_after_the_offer_is_not_posted(self) -> None:
        self.review(12)
        self.review(13)
        offer = self.offer(12, 13)
        self.review(12, comments=[{**COMMENT, "body": "Something the user was not shown."}])
        _, changed, unchanged = self.reply("post all", offer)
        self.assertEqual(changed["submit_status"], "not submitted — the saved review changed after it was offered")
        self.assertEqual(unchanged["submit_status"], "submitted — COMMENTED")
        self.assertEqual([call for call, _ in self.writes()], [post_call(13)])

    def test_a_refreshed_report_with_the_same_review_can_still_be_posted(self) -> None:
        root = self.review(12)
        offer = self.offer(12)
        (root / "GITHUB_PR_REVIEW_OVERVIEW.md").write_text("declined", encoding="utf-8")
        self.review(12)
        self.assertEqual(self.reply("post 12", offer)[1]["submit_status"], "submitted — COMMENTED")

    def test_checks_each_pull_request_again_before_posting(self) -> None:
        self.review(12)
        self.review(13)
        offer = self.offer(12, 13)
        self.pull_request(12, head=OTHER)
        self.pull_request(13, {"state": "PENDING", "user": {"login": "octocat"}})
        _, moved, pending = self.reply("post all", offer)
        self.assertEqual(moved["submit_status"], "not submitted — PR head moved")
        self.assertEqual(pending["submit_status"], "not submitted — pending review already exists")
        self.assertEqual(self.writes(), [])

    def test_switching_accounts_cannot_post_an_identical_review_from_another_login(self) -> None:
        self.review(12)
        offer = self.offer(12)
        self.review(12, login="someone-else", name="second-reviewer")
        self.responses["api user"] = {"stdout": '{"login": "someone-else"}'}
        _, result = self.reply("post 12", offer)
        self.assertTrue(result["submit_status"].startswith("not submitted"))
        self.assertEqual(self.writes(), [])

    def test_lost_receipt_for_a_subset_is_reconciled_without_repeating_the_write(self) -> None:
        self.review(7, "--verdict", "request-changes")
        self.review(8)
        offer = self.offer(7, 8)
        self.pull_request(8, head=OTHER)
        self.responses[post_call(7)] = {"stderr": "timeout (HTTP 408)", "exit": 1}
        first, result = self.reply("post 7 as comment", offer)
        self.assertEqual(first, {"accepted": True, "prs": [7]})
        self.assertTrue(result["submit_status"].startswith("write outcome unknown"))
        self.pull_request(7, {"state": "COMMENTED", "user": {"login": "octocat"}, "commit_id": HEAD, "body": BODY})
        document = self.listing(7, 8)
        self.assertIsNone(document["offer"])
        self.assertEqual(
            [row["reason"] for row in document["reviews"]], ["you already reviewed this head", "PR head moved"]
        )
        self.assertEqual([(key, payload["event"]) for key, payload in self.writes()], [(post_call(7), "COMMENT")])

    def test_a_failed_post_is_reported_and_not_retried(self) -> None:
        for pr in (12, 13, 14):
            self.review(pr)
        self.responses[post_call(12)] = {"stderr": "gh: Bad Gateway (HTTP 502)", "exit": 1}
        rejected = {"stdout": '{"errors": ["line is outside the diff"]}', "stderr": "gh: No (HTTP 422)", "exit": 1}
        self.responses[post_call(13)] = rejected
        _, unknown, refused, posted = self.reply("post all", self.offer(12, 13, 14))
        self.assertTrue(unknown["submit_status"].startswith("write outcome unknown"))
        self.assertTrue(refused["submit_status"].startswith("not submitted — GitHub rejected the review"))
        self.assertIn("line is outside the diff", refused["submit_status"])
        self.assertEqual(posted["submit_status"], "submitted — COMMENTED")
        self.assertEqual(len(self.writes()), 3)


class InvocationTest(FinishedReviewsCase):
    def test_rejects_invalid_invocations(self) -> None:
        for argv in (
            ["list", "--repo", "acme/demo"],
            ["list", "--repo", "demo", "12"],
            ["post", "--repo", "acme/demo"],
            ["post", "--repo", "acme/demo", "--offer", "12"],
            ["post", "--repo", "acme/demo", "--offer", f"12:{'0' * 16}", "--offer", f"12:{'1' * 16}"],
            ["post", "--repo", "acme/demo", "--offer", f"12:{'0' * 16}", "--event", "APPROVE"],
        ):
            with self.subTest(argv=argv), self.assertRaises(SystemExit) as stopped:
                self.run_main(finished_reviews, argv)
            self.assertEqual(stopped.exception.code, 2)

    def test_incomplete_or_relabelled_offer_is_rejected_before_lookup(self) -> None:
        self.review(12)
        self.review(13, "--incomplete")
        offer = self.offer(12, 13)
        with mock.patch.object(finished_reviews, "saved_reviews") as lookup:
            for repo, value in (
                ("acme/demo", offer.split(",")[0]),
                ("acme/demo", offer.replace("incomplete", "ready")),
                ("other/demo", offer),
            ):
                with self.subTest(repo=repo, value=value), self.assertRaises(SystemExit) as stopped:
                    self.run_main(finished_reviews, ["post", "--repo", repo, "--offer", value], "post all")
                self.assertEqual(stopped.exception.code, 2)
            lookup.assert_not_called()
        self.assertEqual(self.writes(), [])

    def test_stops_when_the_login_cannot_be_read(self) -> None:
        self.responses["api user"] = {"stderr": "not logged in", "exit": 1}
        code, output, errors = self.run_main(finished_reviews, ["list", "--repo", "acme/demo", "12"])
        self.assertEqual((code, output), (1, ""))
        self.assertIn("could not read the GitHub login", errors)

    def test_does_not_save_a_review_it_cannot_post(self) -> None:
        root = self.review(12)
        record = self.queue / ".git" / "worktrees" / "review-12" / "trackbed-prepared-review.json"
        before = record.read_bytes()
        report = root / "GITHUB_PR_REVIEW_OVERVIEW.md"
        target = ["--repo", "acme/demo", "--pr", "12", "--self", "octocat", "--head", HEAD, "--base", "main"]
        rest = [*target, "--verdict", "comment", "--omitted", "0"]
        bad_comment = json.dumps({"body": BODY, "comments": [{**COMMENT, "line": 0}]})
        for argv, stdin in (
            (["--root", str(root), "--report", str(report), *rest], bad_comment),
            (["--root", str(root), "--report", str(report), *rest], "not json"),
            (["--root", str(root), "--report", str(root / "missing.md"), *rest], "{}"),
            (["--root", str(self.tmp), "--report", str(report), *rest], "{}"),
        ):
            with self.subTest(argv=argv, stdin=stdin):
                code, output, errors = self.run_main(save_prepared_review, argv, stdin)
                self.assertEqual((code, output), (1, ""))
                self.assertIn("The review was not saved for the review queue", errors)
        self.assertEqual(record.read_bytes(), before)
        self.assertEqual(record.stat().st_mode & 0o777, 0o600)


if __name__ == "__main__":
    unittest.main()
