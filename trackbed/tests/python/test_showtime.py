"""Behavioral tests for the showtime helper's `board` and `reply` commands."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest import mock

if __package__:
    from .review_thread_fixtures import comment, connection, thread
    from .showtime_fixtures import (
        BASE,
        ORIGIN,
        REPO,
        RISK_REPORT,
        SELF_ID,
        Json,
        ShowtimeCase,
        oid,
        review_page,
        showtime,
    )
else:
    from review_thread_fixtures import comment, connection, thread
    from showtime_fixtures import (
        BASE,
        ORIGIN,
        REPO,
        RISK_REPORT,
        SELF_ID,
        Json,
        ShowtimeCase,
        oid,
        review_page,
        showtime,
    )


class BoardTests(ShowtimeCase):
    def test_each_workspace_lands_on_one_stage_with_its_move(self) -> None:
        host = self.host
        host.workspace("oslo", chat="running")
        host.workspace("cairo", oid("b"), agent="codex", ahead=3)
        host.workspace("hanoi", oid("c"))
        host.pull_request(11, "me/hanoi", oid("c"), checks=[{"name": "test", "state": "FAILURE"}])
        host.workspace("perth", oid("d"))
        host.pull_request(12, "me/perth", oid("d"))
        host.workspace("dublin", oid("e"))
        host.lists["merged"].append(
            {
                "number": 9,
                "url": "u9",
                "state": "MERGED",
                "headRefOid": oid("e"),
                "headRefName": "me/dublin",
                "headRepository": {"nameWithOwner": REPO},
            }
        )
        board = self.board()

        stages = {row["name"]: (row["stage"], row["group"]) for row in board["workspaces"]}
        self.assertEqual(
            stages,
            {
                "oslo": ("working", "working"),
                "cairo": ("work_done_no_pr", "nudge"),
                "hanoi": ("pr_not_in_shape", "nudge"),
                "perth": ("merge_ready", "merge_ready"),
                "dublin": ("merged", "merged"),
            },
        )
        cairo, hanoi = self.row(board, "cairo")["move"], self.row(board, "hanoi")["move"]
        self.assertEqual((cairo["message"], cairo["session_id"]), ("$trackbed:pr:create --showtime", "chat-cairo"))
        self.assertEqual(hanoi["message"], "/trackbed:pr-shape-up")
        self.assertNotEqual(cairo["message_id"], hanoi["message_id"])
        self.assertEqual(self.row(board, "dublin")["move"], {"kind": "archive"})
        self.assertEqual([entry["number"] for entry in board["train"]], [12])
        self.assertEqual(board["train"][0]["workspace_id"], "ws-perth")
        self.assertEqual(self.row(board, "hanoi")["label"], "PR not in shape")

    def test_the_board_document_and_the_saved_state(self) -> None:
        host = self.host
        host.sections = [{"id": "s-mine", "name": "Client work", "kind": "custom"}]
        host.workspace("cairo", oid("b"), section="s-mine")
        host.workspace("lima", oid("c"))
        host.pull_request(5, "me/lima", oid("c"), title="feat!: drop v1", files=["a.py"])
        host.workspace("perth", oid("d"))
        host.pull_request(6, "me/perth", oid("d"), files=["a.py"])
        host.pull_request(7, "me/gone", oid("e"), draft=True, files=["a.py"])
        board = self.board("--idle-minutes", "5")

        def pull_request(number: int, letter: str, title: str) -> Json:
            url = f"https://github.com/{REPO}/pull/{number}"
            return {"number": number, "url": url, "title": title, "head_oid": oid(letter)}

        def row(name: str, **fields: Any) -> Json:
            session = next(item for item in host.sessions if item["id"] == f"chat-{name}")
            chat = {
                "id": f"chat-{name}",
                "agent": "claude",
                "state": "idle",
                "last_message_at": session["lastMessageAt"],
                "idle_minutes": 30,
                "app_url": None,
            }
            return {
                "id": f"ws-{name}",
                "name": name,
                "branch": f"me/{name}",
                "app_url": f"conductor://workspace?id=ws-{name}",
                "section_id": None,
                "move": None,
                "read_tail": False,
                "chat": chat,
                "holds": [],
            } | fields

        lima, perth = pull_request(5, "c", "feat!: drop v1"), pull_request(6, "d", "fix: change 6")
        breaking = ["its title or description marks a breaking change"]
        nudge = {"signature": "create", "count": 1}
        needs_me, ready = (section["section_id"] for section in board["sections"]["create"])
        self.assertEqual(
            board,
            {
                "schema_version": 2,
                "status": "ok",
                "checked_at": datetime.fromtimestamp(board["checked_at_epoch"], UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "checked_at_epoch": board["checked_at_epoch"],
                "dry_run": False,
                "idle_minutes": 5,
                "repository": {
                    "name_with_owner": REPO,
                    "host": "github.com",
                    "selector": ORIGIN,
                    "default_branch": "main",
                    "merge_method": "squash",
                    "required_checks": [],
                },
                "base_oid": BASE,
                "workspaces": [
                    row(
                        "cairo",
                        section_id="s-mine",
                        stage="work_done_no_pr",
                        label="Work done, no PR",
                        group="nudge",
                        reasons=["1 commit(s) ahead of `main` and no Pull Request"],
                        move={
                            "kind": "send",
                            "command": "create",
                            "session_id": "chat-cairo",
                            "message": "/trackbed:pr-create --showtime",
                            "message_id": board["workspaces"][0]["move"]["message_id"],
                            "nudge": nudge,
                        },
                        read_tail=True,
                        pr=None,
                    ),
                    row(
                        "lima",
                        stage="held",
                        label="Held",
                        group="needs_me",
                        reasons=breaking,
                        pr=lima,
                        holds=breaking,
                    ),
                    row(
                        "perth",
                        stage="merge_ready",
                        label="Merge-ready",
                        group="merge_ready",
                        reasons=["it passes the merge gate"],
                        pr=perth,
                    ),
                ],
                "orphans": [
                    {
                        "pr": pull_request(7, "e", "fix: change 7"),
                        "stage": "orphan_blocked",
                        "label": "PR with no workspace, not ready",
                        "reasons": ["it is a draft", "it has no workspace, so no command can be sent"],
                        "holds": [],
                    }
                ],
                "train": [perth | {"workspace_id": "ws-perth", "shared_with": [5, 7]}],
                "held": [lima | {"workspace_id": "ws-lima", "holds": breaking}],
                "sections": {
                    "create": [
                        {"name": "Needs me", "section_id": needs_me},
                        {"name": "Merge-ready", "section_id": ready},
                    ],
                    "moves": [
                        {"section_id": needs_me, "name": "Needs me", "workspace_ids": ["ws-lima"]},
                        {"section_id": ready, "name": "Merge-ready", "workspace_ids": ["ws-perth"]},
                    ],
                    "left_in_place": ["cairo"],
                },
                "changes": ["First pass: there is no earlier board to compare with."],
                "notes": [],
            },
        )
        self.assertEqual(json.loads((self.state / "board.json").read_text()), board)
        self.assertEqual(json.loads((self.state / "state.json").read_text()), {"schema_version": 2, "nudges": {}})

    def test_a_workspace_that_does_not_match_its_records_is_never_moved(self) -> None:
        host = self.host
        host.workspace("cork", oid("b"), state="failed")
        host.workspaces[-1]["failureReason"] = "setup script exited 1"
        host.workspace("lima", oid("c"))
        host.pull_request(5, "me/lima", oid("c"))
        host.checkouts[host.workspaces[-1]["path"]]["branch"] = "me/other"
        host.workspace("perth", oid("d"))
        host.pull_request(6, "me/perth", oid("d"), head_repository="fork/demo")
        host.workspace("quito", oid("e"))
        host.workspaces[-1]["path"] = str(self.root / "absent")
        board = self.board()

        self.assertEqual(
            {row["name"]: (row["stage"], row["reasons"], row["move"]) for row in board["workspaces"]},
            {
                "cork": ("setup_failed", ["setup failed: setup script exited 1"], None),
                "lima": (
                    "unreadable",
                    [
                        "its folder could not be read: the checked-out branch differs from the Conductor workspace"
                        " branch"
                    ],
                    None,
                ),
                "perth": (
                    "unreadable_pr",
                    ["Pull Request #6 could not be read: its head repository differs from the workspace origin"],
                    None,
                ),
                "quito": ("unreadable", ["its folder could not be read: the folder is missing"], None),
            },
        )
        self.assertEqual([row["pr"] and row["pr"]["number"] for row in board["workspaces"]], [None, 5, 6, None])
        self.assertFalse([call for call in host.calls if str(self.root / "cork") in call or "checks" in call])
        self.assertEqual((board["train"], board["held"], board["orphans"]), ([], [], []))

    def test_a_past_pull_request_is_shown_only_when_it_decided_the_stage(self) -> None:
        host = self.host
        for name, letter, status, chat in (("lima", "b", "", "idle"), ("perth", "c", "", "running")):
            host.workspace(name, oid(letter), status=status, chat=chat)
            host.lists["closed"].append(
                {
                    "number": 9,
                    "url": f"u-{name}",
                    "state": "CLOSED",
                    "headRefOid": oid(letter),
                    "headRefName": f"me/{name}",
                    "headRepository": {"nameWithOwner": REPO},
                }
            )
        board = self.board()
        self.assertEqual(
            [(row["stage"], row["pr"]) for row in board["workspaces"]],
            [("pr_closed", {"number": 9, "url": "u-lima", "title": None, "head_oid": oid("b")}), ("working", None)],
        )

    def test_only_an_idle_chat_about_to_get_a_command_has_its_branch_history_read(self) -> None:
        host = self.host
        host.workspace("cairo", oid("b"))
        host.workspace("dirty", oid("c"), status="?? new.py")
        host.workspace("empty", oid("d"), ahead=0)
        host.workspace("perth", oid("e"))
        host.pull_request(12, "me/perth", oid("e"))
        host.workspace("quito", oid("6"))
        host.pull_request(13, "me/quito", oid("6"), head_repository="fork/demo")
        for name, letter, status in (("dublin", "7", ""), ("accra", "8", "?? new.py")):
            host.workspace(name, oid(letter), status=status)
            host.lists["merged"].append(
                {
                    "number": 9,
                    "url": "u9",
                    "state": "MERGED",
                    "headRefOid": oid(letter),
                    "headRefName": f"me/{name}",
                    "headRepository": {"nameWithOwner": REPO},
                }
            )
        board = self.board()
        self.assertEqual(self.row(board, "dublin")["move"], {"kind": "archive"})
        self.assertEqual(
            (self.row(board, "accra")["stage"], self.row(board, "accra")["move"], self.row(board, "accra")["reasons"]),
            ("merged", None, ["Pull Request #9 is merged, but the workspace has uncommitted changes"]),
        )
        looked_up = [part for call in host.calls for part in call if part.startswith("--head=")]
        self.assertEqual(looked_up, ["--head=me/cairo"])

    def test_the_last_message_is_read_only_from_an_idle_chat(self) -> None:
        self.host.workspace("cairo", oid("b"))
        self.host.workspace("lima", oid("c"), ahead=0)
        self.host.workspace("perth", oid("d"), ahead=0, chat="paused")
        self.host.workspace("quito", oid("e"), ahead=0)
        self.host.sessions.pop()
        self.assertEqual(
            {row["name"]: row["read_tail"] for row in self.board()["workspaces"]},
            {"cairo": True, "lima": True, "perth": False, "quito": False},
        )

    def test_extra_pull_requests_on_one_branch_and_a_full_list_are_noted(self) -> None:
        self.host.workspace("perth")
        self.host.pull_request(1, "me/perth", base="staging")
        self.host.pull_request(2, "me/perth", reviews=None)
        for number in range(3, 101):
            self.host.pull_request(number, f"me/gone-{number}", oid("b"), draft=True)
        board = self.board()
        self.assertEqual(self.row(board, "perth")["pr"]["number"], 2)
        self.assertEqual(
            board["notes"],
            [
                "Pull Request #1 shares branch 'me/perth' and is left out.",
                "Only your first 100 open Pull Requests were read.",
            ],
        )

    def test_a_held_or_unreadable_pull_request_without_a_workspace_is_listed(self) -> None:
        self.host.pull_request(21, "me/held", title="feat!: drop v1")
        self.host.pull_request(22, "me/unread", oid("b"), reviews=None)
        board = self.board()
        breaking = ["its title or description marks a breaking change"]
        unread = "Pull Request #22 could not be read: could not read the reviews of Pull Request #22: graphql failed"
        self.assertEqual(
            [(row["stage"], row["reasons"], row["holds"]) for row in board["orphans"]],
            [("held", breaking, breaking), ("unreadable_pr", [unread], [])],
        )
        self.assertEqual(
            [(entry["number"], entry["workspace_id"], entry["holds"]) for entry in board["held"]],
            [(21, None, breaking)],
        )

    def test_no_merge_method_also_empties_the_held_list(self) -> None:
        self.host.workspace("perth")
        self.host.pull_request(12, "me/perth", title="feat!: drop v1")
        self.host.repo |= {"squashMergeAllowed": False, "mergeCommitAllowed": False}
        board = self.board()
        self.assertEqual((self.row(board, "perth")["stage"], board["held"]), ("held", []))

    def test_the_board_names_the_repository_and_its_merge_method(self) -> None:
        self.host.workspace("perth")
        self.host.pull_request(12, "me/perth")
        expected = {
            "name_with_owner": REPO,
            "host": "github.com",
            "selector": ORIGIN,
            "default_branch": "main",
            "merge_method": "squash",
            "required_checks": [],
        }
        self.assertEqual(self.board()["repository"], expected)
        self.host.repo |= {"squashMergeAllowed": False, "mergeCommitAllowed": False}
        board = self.board()
        self.assertEqual((board["repository"]["merge_method"], board["train"]), (None, []))
        self.assertIn("The repository allows no merge method, so nothing can merge.", board["notes"])

    def test_board_only_reads_and_names_the_repository_on_every_gh_pr_call(self) -> None:
        self.host.workspace("perth")
        self.host.pull_request(12, "me/perth")
        self.board()
        for call in self.host.calls:
            if call[:2] == ["gh", "pr"]:
                self.assertEqual(
                    call[3 if call[2] == "list" else 4 : 5 if call[2] == "list" else 6], ["--repo", ORIGIN], call
                )
                self.assertIn(call[2], ("list", "checks"), call)
            self.assertFalse({"push", "commit", "merge", "rebase", "reset", "checkout", "--admin"} & set(call), call)

    def test_its_own_workspace_and_pull_request_are_left_out(self) -> None:
        self.host.workspace("regina")
        self.host.workspaces[-1]["id"] = SELF_ID
        self.host.pull_request(30, "me/regina")
        board = self.board()
        self.assertFalse([call for call in self.host.calls if call[:3] == ["git", "-C", str(self.root / "regina")]])
        self.assertEqual((board["workspaces"], board["orphans"], board["train"]), ([], [], []))
        self.assertEqual(board["notes"], ["Pull Request #30 belongs to this workspace and is left out."])

    def test_a_pull_request_without_a_workspace_can_join_the_train_but_is_never_nudged(self) -> None:
        self.host.pull_request(21, "me/gone", oid("b"))
        self.host.objects.discard(oid("b"))
        self.host.pull_request(22, "me/red", oid("c"), checks=[{"name": "test", "state": "FAILURE"}])
        board = self.board()
        self.assertEqual(
            [(row["pr"]["number"], row["stage"]) for row in board["orphans"]],
            [(21, "merge_ready"), (22, "orphan_blocked")],
        )
        self.assertEqual(board["train"], [board["train"][0]])
        self.assertEqual((board["train"][0]["number"], board["train"][0]["workspace_id"]), (21, None))
        self.assertIn(["git", "fetch", "--quiet", "--no-tags", "origin", "refs/pull/21/head"], self.host.calls)

    def test_hold_rules_keep_a_green_pull_request_off_the_train(self) -> None:
        host = self.host
        for name, number, letter, change in (
            ("breaking", 1, "b", {"title": "fix(codex)!: drop the old installer"}),
            ("risky", 2, "c", {"risk": {"floor": "high", "signals": [{"id": "path:ci", "level": "high"}]}}),
            ("unknown", 3, "d", {"risk": None}),
            ("asked", 4, "e", {"reviews": review_page(decision="CHANGES_REQUESTED")}),
        ):
            host.workspace(name, oid(letter))
            host.pull_request(number, f"me/{name}", oid(letter), **change)
        board = self.board()
        self.assertEqual(board["train"], [])
        self.assertEqual(sorted(entry["number"] for entry in board["held"]), [1, 2, 3, 4])
        holds = {row["name"]: row["holds"][0] for row in board["workspaces"]}
        self.assertIn("breaking change", holds["breaking"])
        self.assertIn("`path:ci`", holds["risky"])
        self.assertIn("could not be computed (risk-signals: git diff failed)", holds["unknown"])
        self.assertIn("requested changes", holds["asked"])

    def test_the_risk_floor_is_read_only_for_a_pull_request_with_no_blocker(self) -> None:
        self.host.workspace("hanoi")
        self.host.pull_request(11, "me/hanoi", draft=True)
        self.board()
        self.assertFalse([call for call in self.host.calls if len(call) > 1 and call[1].endswith("risk-signals.py")])

    def test_a_risk_report_that_lacks_a_field_holds_the_pull_request(self) -> None:
        self.host.workspace("perth")
        self.host.pull_request(12, "me/perth")
        self.assertEqual([entry["number"] for entry in self.board()["train"]], [12])
        for field in RISK_REPORT:
            with self.subTest(missing=field):
                self.host.risk[oid("a")] = {key: value for key, value in RISK_REPORT.items() if key != field}
                board = self.board()
                self.assertEqual((board["train"], [entry["number"] for entry in board["held"]]), ([], [12]))
                self.assertIn("could not be computed", board["held"][0]["holds"][0])

    def test_a_risk_script_that_cannot_finish_holds_the_pull_request(self) -> None:
        self.host.workspace("perth")
        self.host.pull_request(12, "me/perth")
        for failure, reason in (
            (subprocess.TimeoutExpired("risk-signals.py", 60), "(timed out after 60s)"),
            (OSError("no such interpreter"), "(no such interpreter)"),
        ):
            with self.subTest(reason=reason), mock.patch("subprocess.run", side_effect=failure):
                board = self.board()
                self.assertEqual((board["train"], [entry["number"] for entry in board["held"]]), ([], [12]))
                self.assertIn(reason, board["held"][0]["holds"][0])

    def test_checks_go_stale_when_a_later_merge_touches_the_same_or_a_shared_file(self) -> None:
        host = self.host
        host.workspace("same", oid("b"))
        host.pull_request(1, "me/same", oid("b"), files=["src/a.py"], moved=["src/a.py", "docs/x.md"])
        host.workspace("shared", oid("c"))
        host.pull_request(2, "me/shared", oid("c"), files=["src/b.py"], moved=["trackbed/Makefile"])
        host.workspace("apart", oid("d"))
        host.pull_request(3, "me/apart", oid("d"), files=["src/c.py"], moved=["docs/x.md"])
        board = self.board()
        self.assertEqual(self.row(board, "same")["stage"], "pr_not_in_shape")
        self.assertIn("`src/a.py` changed on `main` since its head commit", self.row(board, "same")["reasons"][0])
        self.assertIn("`trackbed/Makefile`", self.row(board, "shared")["reasons"][0])
        self.assertEqual(self.row(board, "apart")["stage"], "merge_ready")

    def test_required_checks_gate_and_other_failures_are_only_noted(self) -> None:
        host = self.host
        host.workspace("perth")
        checks = [
            {"name": "test", "state": "SUCCESS"},
            {"name": "scan", "state": "STALE"},
        ]
        host.pull_request(12, "me/perth", checks=checks, required=[checks[0]])
        host.workspace("lima", oid("b"))
        host.pull_request(13, "me/lima", oid("b"), checks=checks, required=[])
        host.workspace("quito", oid("c"))
        host.pull_request(14, "me/quito", oid("c"), checks=[], required=[])
        host.workspace("turin", oid("d"))
        host.pull_request(15, "me/turin", oid("d"), checks=[{"name": "new", "state": "NEW_CONCLUSION"}])
        host.workspace("rome", oid("e"))
        host.pull_request(16, "me/rome", oid("e"), checks=[checks[0]], required=[])
        board = self.board()
        self.assertEqual(self.row(board, "perth")["stage"], "merge_ready")
        self.assertIn("#12: checks that are not required are failing: `scan`.", board["notes"])
        self.assertEqual(self.row(board, "lima")["stage"], "pr_not_in_shape")
        self.assertEqual(self.row(board, "quito")["stage"], "no_checks")
        self.assertEqual(self.row(board, "turin")["stage"], "checks_running")
        self.assertEqual(self.row(board, "rome")["stage"], "merge_ready")

    def test_malformed_branch_protection_prevents_a_merge_plan(self) -> None:
        self.host.workspace("perth")
        self.host.pull_request(12, "me/perth", required=[])
        for field in ("contexts", "checks"):
            with self.subTest(field=field):
                self.host.protection = {field: 1}
                code, board = self.invoke(
                    "board", "--conductor", self.host.conductor_file(), "--state-dir", str(self.state)
                )
                self.assertEqual((code, board["status"]), (1, "error"))
                self.assertIn("default branch's protection", board["message"])
                self.assertIn(f"{field} is not a list", board["message"])
                self.assertFalse(self.state.exists())

    def test_a_required_check_that_has_not_reported_is_pending(self) -> None:
        self.host.rules = [
            {"type": "required_status_checks", "parameters": {"required_status_checks": [{"context": "build"}]}}
        ]
        self.host.protection = {"contexts": ["lint"], "checks": [{"context": "lint", "app_id": 1}]}
        self.host.workspace("perth")
        self.host.pull_request(12, "me/perth", required=[])
        board = self.board()
        self.assertEqual(board["repository"]["required_checks"], ["build", "lint"])
        self.assertEqual(self.row(board, "perth")["stage"], "checks_running")
        self.assertIn("`build`, `lint`", self.row(board, "perth")["reasons"][0])
        self.host.checks["12"] = [
            {"name": "test", "state": "FAILURE"},
            {"name": "build", "state": "SUCCESS"},
            {"name": "lint", "state": "SUCCESS"},
        ]
        board = self.board()
        self.assertEqual(self.row(board, "perth")["stage"], "merge_ready")
        self.assertIn("#12: checks that are not required are failing: `test`.", board["notes"])

    def test_the_train_orders_by_shared_files_then_age(self) -> None:
        for name, number, letter, files in (
            ("a", 5, "b", ["x.py", "y.py"]),
            ("b", 3, "c", ["x.py"]),
            ("c", 8, "d", ["z.py"]),
        ):
            self.host.workspace(name, oid(letter))
            self.host.pull_request(number, f"me/{name}", oid(letter), files=files)
        train = self.board()["train"]
        self.assertEqual([(entry["number"], entry["shared_with"]) for entry in train], [(8, []), (3, [5]), (5, [3])])

    def test_later_thread_and_comment_pages_hold_the_pull_request(self) -> None:
        first = comment("coderabbitai", "2026-04-01T10:00:00Z", "Bot")
        reply = comment("me", "2026-04-01T11:00:00Z")
        reviewer = comment("ana", "2026-04-01T12:00:00Z")
        self.host.workspace("perth")
        self.host.pull_request(12, "me/perth", reviews=review_page(cursor="threads-2"))
        self.host.thread_pages["threads-2"] = review_page([thread(first, reply, cursor="comments-2")])
        self.host.comment_pages["comments-2"] = connection([reviewer])

        row = self.row(self.board(), "perth")

        self.assertEqual(row["stage"], "human_review")

    def test_a_pull_request_that_cannot_be_read_blocks_only_its_own_workspace(self) -> None:
        self.host.workspace("hanoi")
        self.host.pull_request(11, "me/hanoi")
        self.host.workspace("perth", oid("b"))
        self.host.pull_request(12, "me/perth", oid("b"))
        invalid = review_page()
        invalid["data"]["repository"]["pullRequest"]["comments"]["nodes"] = {"invalid": []}
        for reviews, reason in ((None, "graphql failed"), (invalid, "could not parse the reviews")):
            with self.subTest(reason=reason):
                self.host.reviews["11"] = reviews
                board = self.board()
                row = self.row(board, "hanoi")
                self.assertEqual((row["stage"], row["move"]), ("unreadable_pr", None))
                self.assertIn(reason, row["reasons"][0])
                self.assertEqual([entry["number"] for entry in board["train"]], [12])

    def test_commands_are_counted_across_passes_and_stop_after_two(self) -> None:
        self.host.workspace("cairo", ahead=2)
        passes = []
        for _ in range(3):
            row = self.row(self.board("--idle-minutes", "0"), "cairo")
            passes.append(row)
            if row["move"]:
                for _ in range(2):
                    self.assertEqual(
                        self.invoke(
                            "record-nudge", "--message-id", row["move"]["message_id"], "--state-dir", str(self.state)
                        )[0],
                        0,
                    )
        self.assertEqual([row["stage"] for row in passes], ["work_done_no_pr", "work_done_no_pr", "nudge_limit"])
        self.assertIsNone(passes[2]["move"])
        self.host.checkouts[self.host.workspaces[0]["path"]]["ahead"] = 0
        self.assertEqual(self.row(self.board("--idle-minutes", "0"), "cairo")["stage"], "empty")
        self.assertEqual(json.loads((self.state / "state.json").read_text())["nudges"], {})

    def test_the_count_survives_the_stages_a_delivered_command_leads_to(self) -> None:
        self.host.workspace("cairo", ahead=2)
        chat = self.host.sessions[0]

        def deliver() -> Json:
            move = self.row(self.board("--idle-minutes", "0"), "cairo")["move"]
            self.assertEqual(move["kind"], "send")
            self.invoke("record-nudge", "--message-id", move["message_id"], "--state-dir", str(self.state))
            return move

        self.assertEqual(deliver()["nudge"]["count"], 1)
        for state, expected in (("running", "working"), ("waiting_for_user", "waiting"), ("error", "chat_error")):
            with mock.patch.dict(chat, {"state": state}):
                self.assertEqual(self.row(self.board("--idle-minutes", "0"), "cairo")["stage"], expected)
            self.assertIn("ws-cairo", json.loads((self.state / "state.json").read_text())["nudges"])
        self.assertEqual(deliver()["nudge"]["count"], 2)
        self.assertEqual(self.row(self.board("--idle-minutes", "0"), "cairo")["stage"], "nudge_limit")

    def test_the_shape_up_count_survives_running_checks_and_a_failed_read(self) -> None:
        self.host.workspace("hanoi")
        self.host.pull_request(11, "me/hanoi", checks=[{"name": "test", "state": "FAILURE"}])

        def deliver() -> Json:
            move = self.row(self.board("--idle-minutes", "0"), "hanoi")["move"]
            self.invoke("record-nudge", "--message-id", move["message_id"], "--state-dir", str(self.state))
            return move

        self.assertEqual(deliver()["nudge"]["count"], 1)
        self.host.checks["11"] = self.host.required["11"] = [{"name": "test", "state": "IN_PROGRESS"}]
        self.assertEqual(self.row(self.board("--idle-minutes", "0"), "hanoi")["stage"], "checks_running")
        with mock.patch.dict(self.host.reviews, {"11": None}):
            self.assertEqual(self.row(self.board("--idle-minutes", "0"), "hanoi")["stage"], "unreadable_pr")
        self.host.checks["11"] = self.host.required["11"] = [{"name": "test", "state": "FAILURE"}]
        self.assertEqual(deliver()["nudge"]["count"], 2)

    def test_a_past_pull_request_on_the_branch_stops_the_create_command(self) -> None:
        def past(number: int, branch: str, head: str, state: str = "MERGED") -> Json:
            return {
                "number": number,
                "url": f"u{number}",
                "state": state,
                "headRefOid": head,
                "headRefName": branch,
                "headRepository": {"nameWithOwner": REPO},
            }

        self.host.workspace("lagos", oid("b"), ahead=2)
        self.host.lists["merged"].append(past(9, "me/lagos", oid("c")))
        self.host.workspace("accra", oid("d"), ahead=2)
        self.host.older.append(past(4, "me/accra", oid("d")))
        self.host.workspace("tunis", oid("e"), ahead=2, contains=[oid("6")])
        self.host.older.append(past(6, "me/tunis", oid("6")))
        board = self.board("--idle-minutes", "0")
        lagos = self.row(board, "lagos")
        self.assertEqual((lagos["stage"], lagos["move"]), ("past_pr_elsewhere", None))
        self.assertIn("#9 on this branch was merged", lagos["reasons"][0])
        accra = self.row(board, "accra")
        self.assertEqual((accra["stage"], accra["move"]), ("merged", {"kind": "archive"}))
        self.assertEqual(self.row(board, "tunis")["stage"], "work_done_no_pr")

    def test_github_merge_state_decides_the_gate_too(self) -> None:
        self.host.workspace("perth")
        self.host.pull_request(12, "me/perth", merge_state="BEHIND")
        self.host.workspace("lima", oid("b"))
        self.host.pull_request(13, "me/lima", oid("b"), merge_state="BLOCKED")
        self.host.workspace("quito", oid("c"))
        self.host.pull_request(14, "me/quito", oid("c"), reviews=review_page(decision="REVIEW_REQUIRED"))
        board = self.board()
        stages = {name: self.row(board, name)["stage"] for name in ("perth", "lima", "quito")}
        self.assertEqual(stages, {"perth": "pr_not_in_shape", "lima": "protected", "quito": "review_required"})
        self.assertEqual(board["train"], [])

    def test_a_board_rebuilt_within_the_idle_window_does_not_count_twice(self) -> None:
        self.host.workspace("cairo", ahead=2)
        message_ids = set()
        for _ in range(4):
            move = self.row(self.board(), "cairo")["move"]
            self.assertEqual(move["kind"], "send")
            message_ids.add(move["message_id"])
        self.assertEqual(len(message_ids), 1)
        self.host.sessions[0]["lastMessageAt"] = "2026-01-01T10:00:00.000Z"
        self.assertNotIn(self.row(self.board(), "cairo")["move"]["message_id"], message_ids)
        self.assertEqual(json.loads((self.state / "state.json").read_text())["nudges"], {})

    def test_a_second_pr_on_a_live_branch_cannot_make_the_first_an_orphan(self) -> None:
        self.host.workspace("perth", chat="running")
        self.host.pull_request(12, "me/perth")
        self.host.pull_request(13, "me/perth", base="staging")
        board = self.board()
        self.assertEqual(self.row(board, "perth")["pr"]["number"], 12)
        self.assertEqual((board["orphans"], board["train"]), ([], []))

    def test_the_archive_plan_matches_repository_branch_and_head(self) -> None:
        ws = self.host.workspace("perth")
        self.host.workspace("dublin")
        self.host.lists["merged"].append(
            {
                "number": 9,
                "url": "u9",
                "state": "MERGED",
                "headRefOid": oid("a"),
                "headRefName": "me/perth",
                "headRepository": {"nameWithOwner": REPO},
            }
        )
        board = self.board()
        self.assertEqual(self.row(board, "perth")["move"], {"kind": "archive"})
        self.assertEqual(self.row(board, "dublin")["move"]["kind"], "send")

        def check() -> tuple[int, Json]:
            return self.invoke(
                "archive-check",
                "--workspace",
                ws,
                "--conductor",
                self.host.conductor_file(),
                "--state-dir",
                str(self.state),
            )

        self.assertEqual(check()[0], 0)
        checkout = self.host.checkouts[self.host.workspaces[0]["path"]]
        for changed in ({"status": " M work.py"}, {"head": oid("b")}, {"branch": "other"}):
            with mock.patch.dict(checkout, changed):
                self.assertEqual(check()[0], 1)

        def refusal(workspace: str = ws) -> str:
            code, document = self.invoke(
                "archive-check",
                "--workspace",
                workspace,
                "--conductor",
                self.host.conductor_file(),
                "--state-dir",
                str(self.state),
            )
            self.assertEqual((code, document["status"]), (1, "error"))
            return str(document["message"])

        self.assertIn("does not clear this workspace", refusal("ws-dublin"))
        with mock.patch.dict(self.host.sessions[0], {"state": "running"}):
            self.assertIn("no longer idle", refusal())
        with mock.patch.dict(self.host.workspaces[0], {"state": "archived"}):
            self.assertIn("no longer available", refusal())
        with mock.patch.object(showtime.time, "time", return_value=showtime.time.time() + 901):
            self.assertIn("older than fifteen minutes", refusal())

    def test_changes_compare_with_the_saved_board(self) -> None:
        self.host.workspace("hanoi")
        self.host.pull_request(11, "me/hanoi", checks=[{"name": "test", "state": "IN_PROGRESS"}])
        self.assertEqual(self.board()["changes"], ["First pass: there is no earlier board to compare with."])
        self.host.checks["11"] = self.host.required["11"] = [{"name": "test", "state": "SUCCESS"}]
        self.host.workspace("oslo", oid("b"), chat="running")
        self.assertEqual(
            self.board()["changes"], ["`hanoi`: Checks running → Merge-ready", "`oslo` is new: Agent working"]
        )
        self.host.workspaces.pop()
        self.assertEqual(self.board()["changes"], ["`oslo` is no longer listed (archived or removed)"])

    def test_changes_name_pull_requests_without_a_workspace(self) -> None:
        self.host.workspace("oslo", oid("b"), chat="running")
        self.board()
        self.host.pull_request(21, "me/gone", oid("c"), draft=True)
        self.assertEqual(self.board()["changes"], ["#21 has no workspace: PR with no workspace, not ready"])
        self.assertEqual(self.board()["changes"], [])
        self.host.lists["open"][0]["isDraft"] = False
        self.assertEqual(self.board()["changes"], ["#21: PR with no workspace, not ready → Merge-ready"])
        self.host.lists["open"].clear()
        self.assertEqual(self.board()["changes"], ["#21 no longer waits without a workspace"])

    def test_the_board_is_saved_in_the_workspace_by_default(self) -> None:
        self.host.workspace("cairo")
        with mock.patch.dict(os.environ, {"CONDUCTOR_WORKSPACE_PATH": str(self.root / "own")}):
            code, board = self.invoke("board", "--conductor", self.host.conductor_file())
        self.assertEqual(code, 0)
        saved = self.root / "own" / ".context" / "showtime"
        self.assertEqual(json.loads((saved / "board.json").read_text()), board)
        self.assertEqual(sorted(path.name for path in saved.iterdir()), ["board.json", "state.json"])

    def test_a_dry_run_leaves_an_earlier_board_as_it_was(self) -> None:
        self.host.workspace("cairo")
        self.board()
        before = {path.name: path.read_bytes() for path in self.state.iterdir()}
        self.host.workspace("oslo", oid("b"), chat="running")
        self.assertEqual(self.board("--dry-run")["changes"], ["`oslo` is new: Agent working"])
        self.assertEqual({path.name: path.read_bytes() for path in self.state.iterdir()}, before)

    def test_a_dry_run_saves_nothing(self) -> None:
        self.host.workspace("cairo", ahead=2)
        board = self.board("--dry-run")
        self.assertTrue(board["dry_run"])
        self.assertFalse(self.state.exists())

    def test_the_sidebar_plan_needs_the_sections_list(self) -> None:
        self.host.workspace("oslo", chat="running")
        plan = self.board()["sections"]
        self.assertEqual([entry["name"] for entry in plan["create"]], ["Working"])
        self.assertEqual(plan["moves"][0]["workspace_ids"], ["ws-oslo"])
        self.host.sections = None
        self.assertIsNone(self.board()["sections"])

    def test_two_workspaces_on_one_issue_are_noted(self) -> None:
        self.host.workspace("lyon", branch="me/skills-147-first")
        self.host.workspace("dakar", oid("b"), branch="me/skills-147-again")
        self.host.workspace("oslo", oid("c"), branch="me/skills-9-alone")
        self.assertEqual(self.board()["notes"], ["2 workspaces work on SKILLS-147: `dakar`, `lyon`."])

    def test_failures_that_stop_the_board_are_reported_as_errors(self) -> None:
        self.host.fetch_exit = 1
        code, document = self.invoke("board", "--conductor", self.host.conductor_file(), "--state-dir", str(self.state))
        self.assertEqual((code, document["status"]), (1, "error"))
        self.assertIn("could not fetch `main` from origin", document["message"])
        bad = self.root / "bad.json"
        for content, expected in (
            ("[]", "as a JSON object"),
            ('{"workspaces": [{"id": "w"}], "sessions": []}', "has no `name`"),
            ('{"workspaces": [], "sessions": "none"}', "`sessions` in the Conductor file must be a list"),
        ):
            bad.write_text(content, encoding="utf-8")
            code, document = self.invoke("board", "--conductor", str(bad), "--state-dir", str(self.state))
            self.assertEqual(code, 1)
            self.assertIn(expected, document["message"])


class GitHistoryTests(unittest.TestCase):
    def test_later_merge_counts_earlier_topic_commits_that_changed_shared_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)

            def git(*args: str, day: int = 1) -> str:
                date = f"2026-01-0{day}T12:00:00Z"
                env = os.environ | {"GIT_AUTHOR_DATE": date, "GIT_COMMITTER_DATE": date}
                return subprocess.run(
                    ["git", "-c", "core.hooksPath=/dev/null", "-C", temporary, *args],
                    env=env,
                    check=True,
                    capture_output=True,
                    text=True,
                ).stdout

            git("init", "-b", "main")
            git("config", "user.email", "fixture@example.com")
            git("config", "user.name", "Fixture")
            git("commit", "--allow-empty", "-m", "Base")
            git("switch", "-c", "older-topic")
            (path / "Makefile").write_text("older topic\n", encoding="utf-8")
            (path / "web").mkdir()
            (path / "web" / "uv.lock").write_text("version = 1\n", encoding="utf-8")
            git("add", "Makefile", "web/uv.lock")
            git("commit", "-m", "Shared build change", day=2)
            git("switch", "-c", "candidate", "main")
            git("commit", "--allow-empty", "-m", "Candidate", day=3)
            git("switch", "main")
            git("merge", "--no-ff", "-m", "Land older topic", "older-topic", day=4)
            with mock.patch.object(showtime.reads, "git", git):
                _, stale = showtime.reads.stale_facts({"head_oid": "candidate"}, "main")
            self.assertEqual((stale["stale"], stale["shared"]), (True, ["Makefile", "web/uv.lock"]))


class ReplyTests(ShowtimeCase):
    def reply(self, text: str) -> tuple[int, Json]:
        path = self.root / "tail.txt"
        path.write_text(text, encoding="utf-8")
        return self.invoke("reply", "--message-file", str(path))

    def test_reads_the_message_from_a_file_and_runs_nothing(self) -> None:
        text = "Decision needed · PR #4: rebase now?\n\n1. Rebase (recommended): rebases $(touch /tmp/x).\n2. Skip.\n"
        code, document = self.reply(text)
        self.assertEqual((code, document["kind"], document["reply"]), (0, "decision", "Option 1: Rebase"))
        self.assertEqual(self.host.calls, [])
        self.assertEqual(self.reply("All done.")[1]["kind"], "none")

    def test_a_missing_or_huge_file_is_an_error(self) -> None:
        code, document = self.invoke("reply", "--message-file", str(self.root / "absent.txt"))
        self.assertEqual((code, document["status"]), (1, "error"))
        code, document = self.reply("x" * (showtime.MAX_MESSAGE_BYTES + 1))
        self.assertIn("larger than", document["message"])


if __name__ == "__main__":
    unittest.main()
