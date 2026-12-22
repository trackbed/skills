"""Behavioral tests for the showtime helper's `merge` command."""

from __future__ import annotations

import json
import unittest
from collections.abc import Callable, Sequence
from functools import partial
from typing import Any
from unittest import mock

if __package__:
    from .showtime_fixtures import REPO, Json, ShowtimeCase, oid, review_page, showtime
else:
    from showtime_fixtures import REPO, Json, ShowtimeCase, oid, review_page, showtime


class MergeTests(ShowtimeCase):
    def ready(self, **change: Any) -> Json:
        self.host.workspace("perth")
        self.host.pull_request(12, "me/perth", **change)
        return self.board()

    def refusal(self, message: str) -> tuple[int, Json]:
        return 1, {"schema_version": 2, "status": "refused", "pr": 12, "message": message}

    def when_reading_the_base(self, change: Callable[[], object]) -> Any:
        """Apply a change after the fresh board, when the merge reads the default branch again."""

        def run(argv: Sequence[str], timeout: float, input: bytes | None = None) -> Any:
            result = self.host(argv, timeout, input)
            if list(argv[:2]) == ["git", "ls-remote"]:
                change()
            return result

        return mock.patch.object(showtime.reads.review_process, "run", run)

    def test_merges_a_cleared_pull_request_pinned_to_its_head(self) -> None:
        self.ready()
        board = self.state / "board.json"
        board.chmod(0o644)
        code, document = self.merge(12, oid("a"))
        self.assertEqual(
            (code, document["status"], document["outcome"], document["method"]), (0, "ok", "merged", "squash")
        )
        self.assertEqual(
            self.merges(),
            [
                [
                    "gh",
                    "api",
                    "--hostname",
                    "github.com",
                    "--method",
                    "PUT",
                    f"repos/{REPO}/pulls/12/merge",
                    "-f",
                    f"sha={oid('a')}",
                    "-f",
                    "merge_method=squash",
                ]
            ],
        )
        self.assertEqual(json.loads(board.read_text())["train"], [])
        self.assertEqual(board.stat().st_mode & 0o777, 0o600)
        code, document = self.merge(12, oid("a"))
        self.assertEqual((code, document["status"]), (1, "refused"))

    def test_merge_cleans_a_saved_board_with_no_held_entries(self) -> None:
        saved = self.ready()
        saved["held"] = None
        board = self.state / "board.json"
        board.write_text(json.dumps(saved), encoding="utf-8")

        code, document = self.merge(12, oid("a"))

        self.assertEqual((code, document["status"], document["outcome"]), (0, "ok", "merged"))
        self.assertEqual(len(self.merges()), 1)
        stored = json.loads(board.read_text())
        self.assertEqual((stored["train"], stored["held"]), ([], []))

    def test_merge_refuses_a_malformed_held_entry_before_the_request(self) -> None:
        saved = self.ready()
        saved["held"] = [None]
        board = self.state / "board.json"
        before = json.dumps(saved)
        board.write_text(before, encoding="utf-8")

        code, document = self.merge(12, oid("a"))

        self.assertEqual((code, document["status"]), (1, "error"))
        self.assertFalse(self.merges())
        self.assertEqual(board.read_text(encoding="utf-8"), before)

    def test_refuses_what_the_saved_board_did_not_clear(self) -> None:
        missing = self.refusal("there is no saved board; run `board` first")
        self.assertEqual(self.merge(12, oid("a")), missing)
        saved = self.ready()
        for number, head in ((13, oid("a")), (12, oid("b"))):
            message = f"the saved board does not clear Pull Request #{number} at `{head}` for merging"
            code, document = self.merge(number, head)
            self.assertEqual((code, document["status"], document["message"]), (1, "refused", message))
        with mock.patch.object(showtime.time, "time", return_value=saved["checked_at_epoch"] + 901):
            self.assertEqual(
                self.merge(12, oid("a")),
                self.refusal("the saved board is older than fifteen minutes; run `board` again"),
            )
        for change in ({"status": "error"}, {"schema_version": 1}):
            (self.state / "board.json").write_text(json.dumps(saved | change), encoding="utf-8")
            self.assertEqual(self.merge(12, oid("a")), missing)
        self.assertFalse(self.merges())
        (self.state / "board.json").write_text(json.dumps(saved), encoding="utf-8")
        with mock.patch.object(showtime.time, "time", return_value=saved["checked_at_epoch"] + 900):
            self.assertEqual(self.merge(12, oid("a"))[0], 0)

    def test_merge_replaces_symlinked_board_and_leaves_its_target_intact(self) -> None:
        self.ready()
        board = self.state / "board.json"
        target = board.with_name("saved-board.json")
        board.rename(target)
        board.symlink_to(target)
        original = target.read_bytes()

        code, document = self.merge(12, oid("a"))

        self.assertEqual((code, document.get("outcome")), (0, "merged"), document)
        self.assertFalse(board.is_symlink())
        self.assertEqual(json.loads(board.read_text())["train"], [])
        self.assertEqual(target.read_bytes(), original)

    def test_refuses_when_the_pull_request_changed_after_the_board(self) -> None:
        self.ready()
        pr = self.host.lists["open"][0]
        for change, expected in (
            ({"isDraft": True}, "it is a draft"),
            ({"baseRefName": "staging"}, "showtime does not merge stacked"),
            ({"mergeable": "CONFLICTING"}, "conflicts"),
        ):
            with mock.patch.dict(pr, change):
                code, document = self.merge(12, oid("a"))
            self.assertEqual((code, document["status"]), (1, "refused"), change)
            self.assertIn(expected, document["message"])
        self.host.lists["open"].clear()
        self.assertIn("no longer open at the approved head", self.merge(12, oid("a"))[1]["message"])
        self.assertFalse(self.merges())

    def test_merging_rechecks_feedback_workspace_and_base(self) -> None:
        self.ready()
        with mock.patch.dict(self.host.reviews, {"12": review_page(decision="CHANGES_REQUESTED")}):
            self.assertIn("requested changes", self.merge(12, oid("a"))[1]["message"])
        with mock.patch.dict(self.host.sessions[0], {"state": "running"}):
            self.assertIn("chat is running", self.merge(12, oid("a"))[1]["message"])
        self.host.remote_base = oid("e")
        self.assertEqual(self.merge(12, oid("a")), self.refusal("the default branch moved during verification"))
        self.assertFalse(self.merges())

    def test_a_local_edit_during_merge_verification_blocks_the_write(self) -> None:
        self.ready()
        checkout = self.host.checkouts[self.host.workspaces[0]["path"]]
        for change in ({"status": "?? local.txt"}, {"head": oid("b")}, {"branch": "me/other"}):
            with self.subTest(change=change), mock.patch.dict(checkout):
                with self.when_reading_the_base(partial(checkout.update, change)):
                    self.assertEqual(
                        self.merge(12, oid("a")), self.refusal("the workspace checkout changed during verification")
                    )
        self.assertFalse(self.merges())

    def test_a_workspace_that_disappears_during_merge_verification_blocks_the_write(self) -> None:
        self.ready()

        def disappear() -> None:
            self.host.workspaces.clear()
            self.host.conductor_file()

        with self.when_reading_the_base(disappear):
            self.assertEqual(self.merge(12, oid("a")), self.refusal("the workspace disappeared during verification"))
        self.assertFalse(self.merges())

    def test_a_board_that_expires_during_merge_verification_blocks_the_write(self) -> None:
        self.ready()
        now = showtime.time.time()
        with mock.patch.object(showtime.time, "time", return_value=now) as clock:
            with self.when_reading_the_base(lambda: setattr(clock, "return_value", now + 902)):
                self.assertEqual(
                    self.merge(12, oid("a")),
                    self.refusal("the saved board is older than fifteen minutes; run `board` again"),
                )
        self.assertFalse(self.merges())

    def test_refuses_when_the_repository_or_the_workspace_changed_after_the_board(self) -> None:
        self.ready()
        with mock.patch.dict(self.host.repo, {"squashMergeAllowed": False}):
            self.assertEqual(
                self.merge(12, oid("a")),
                self.refusal("the repository, default branch, or merge method changed"),
            )
        self.host.workspaces.clear()
        self.assertEqual(self.merge(12, oid("a")), self.refusal("the workspace or hold reasons changed"))
        self.assertFalse(self.merges())

    def test_a_refusal_quotes_every_reason_of_the_pull_request(self) -> None:
        self.ready()
        with mock.patch.dict(self.host.lists["open"][0], {"isDraft": True, "mergeStateStatus": "BEHIND"}):
            self.assertEqual(
                self.merge(12, oid("a")),
                self.refusal(
                    "Pull Request #12 no longer passes the merge gate: it is behind `main`, which branch protection"
                    " requires it to be up to date with; it is a draft"
                ),
            )
        gone = self.refusal(
            "Pull Request #12 no longer passes the merge gate: it is no longer open at the approved head"
        )
        self.host.files[oid("b")] = self.host.moved[oid("b")] = []
        with mock.patch.dict(self.host.lists["open"][0], {"headRefOid": oid("b"), "isDraft": True}):
            self.assertEqual(self.merge(12, oid("a")), gone)
        self.host.lists["open"].clear()
        self.assertEqual(self.merge(12, oid("a")), gone)

    def test_a_refusal_reports_a_command_that_was_already_sent_twice(self) -> None:
        self.ready()
        nudges = {"ws-perth": {"signature": "shape-up:behind", "count": 2, "at": 0}}
        (self.state / "state.json").write_text(json.dumps({"schema_version": 2, "nudges": nudges}), encoding="utf-8")
        with mock.patch.dict(self.host.lists["open"][0], {"mergeStateStatus": "BEHIND"}):
            _, document = self.merge(12, oid("a"))
        self.assertIn("; `trackbed:pr:shape-up` was sent 2 times for the same problem", document["message"])

    def test_a_pull_request_without_a_workspace_merges(self) -> None:
        self.host.pull_request(21, "me/gone")
        self.board()
        self.assertEqual(self.merge(21, oid("a"))[1]["status"], "ok")

    def test_merging_reads_only_its_own_pull_request_and_keeps_the_rest_of_the_board(self) -> None:
        host = self.host
        host.workspace("cairo", oid("b"), ahead=2)
        host.workspace("lima", oid("c"))
        host.pull_request(5, "me/lima", oid("c"))
        host.workspace("perth")
        host.pull_request(12, "me/perth")
        move = self.row(self.board("--idle-minutes", "0"), "cairo")["move"]
        self.invoke("record-nudge", "--message-id", move["message_id"], "--state-dir", str(self.state))
        state = (self.state / "state.json").read_bytes()
        before = json.loads((self.state / "board.json").read_text())
        host.calls.clear()

        self.assertEqual(self.merge(12, oid("a"))[0], 0)

        self.assertFalse([call for call in host.calls if {"merged", "closed", "all"} & set(call)])
        self.assertEqual({call[3] for call in host.calls if call[:3] == ["gh", "pr", "checks"]}, {"12"})
        visited = {call[2] for call in host.calls if call[:2] == ["git", "-C"]}
        self.assertEqual(visited, {str(self.root / "perth")})
        self.assertEqual((self.state / "state.json").read_bytes(), state)
        train = [entry for entry in before["train"] if entry["number"] == 5]
        self.assertEqual(json.loads((self.state / "board.json").read_text()), before | {"train": train})

    def test_a_held_pull_request_merges_only_with_the_explicit_flag(self) -> None:
        board = self.ready(title="feat!: drop the v1 API")
        self.assertEqual(([entry["number"] for entry in board["held"]], board["train"]), ([12], []))
        code, document = self.merge(12, oid("a"))
        self.assertEqual((code, document["status"]), (1, "refused"))
        code, document = self.merge(12, oid("a"), "--allow-held")
        self.assertEqual((code, document["outcome"]), (0, "merged"))

    def test_a_held_pull_request_whose_holds_changed_is_refused(self) -> None:
        self.ready(title="feat!: drop the v1 API")
        with mock.patch.dict(self.host.reviews, {"12": review_page(decision="CHANGES_REQUESTED")}):
            code, document = self.merge(12, oid("a"), "--allow-held")
        self.assertEqual((code, document["status"]), (1, "refused"))
        self.assertIn("hold reasons changed", document["message"])
        self.assertFalse(self.merges())

    def test_a_dry_run_board_clears_nothing(self) -> None:
        self.host.workspace("perth")
        self.host.pull_request(12, "me/perth")
        self.board("--dry-run")
        self.assertEqual(self.merge(12, oid("a"))[1]["status"], "refused")

    def test_reports_failure_when_github_does_not_confirm_a_synchronous_merge(self) -> None:
        self.ready()
        self.host.merge_exit = 1
        code, document = self.merge(12, oid("a"))
        self.assertEqual((code, document["status"]), (1, "failed"))
        self.assertIn("Required status check is expected", document["message"])
        self.host.merge_exit, self.host.merge_lands = 0, False
        code, document = self.merge(12, oid("a"))
        self.assertEqual((code, document["status"]), (1, "failed"))
        for answer, message in (
            ((0, '{"merged": false}', ""), "GitHub did not confirm a synchronous merge"),
            ((0, "no JSON", ""), "GitHub did not confirm a synchronous merge"),
            ((1, '{"message": "Head branch was modified"}', ""), "Head branch was modified"),
            ((1, '{"merged": true}', "HTTP 502"), "HTTP 502"),
        ):
            with self.subTest(answer=answer), mock.patch.object(self.host, "merge_answer", answer):
                self.assertEqual(
                    self.merge(12, oid("a")),
                    (
                        1,
                        {
                            "schema_version": 2,
                            "pr": 12,
                            "url": f"https://github.com/{REPO}/pull/12",
                            "method": "squash",
                            "status": "failed",
                            "message": message,
                        },
                    ),
                )
        self.assertEqual(
            [entry["number"] for entry in json.loads((self.state / "board.json").read_text())["train"]], [12]
        )


class MergeArgumentsTests(ShowtimeCase):
    def test_rejects_a_head_that_is_not_a_full_commit_id(self) -> None:
        code, document = self.merge(12, "abc123")
        self.assertEqual((code, document["status"]), (1, "error"))


if __name__ == "__main__":
    unittest.main()
