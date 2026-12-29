"""Exercise the dependency map with fictional Linear snapshots."""

from __future__ import annotations

import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from html import escape
from pathlib import Path
from unittest.mock import patch

if __package__:
    from .browser_page import render
    from .script_loader import load_script
else:
    from browser_page import render
    from script_loader import load_script

PLUGIN = Path(__file__).resolve().parents[2]
builder = load_script("dependency_map", PLUGIN / "skills/linear:dependency-map/scripts/build-map.py")


def issue(n: int, **fields: object) -> dict[str, object]:
    return {
        "id": f"ENG-{n}",
        "title": f"Issue {n}",
        "state": "unstarted",
        "grade": "agent-ready",
        "evidence": "Description, tests, linked fixtures and comments verified.",
        "checks": "verified",
        **fields,
    }


def snapshot(*rows: dict[str, object], **fields: object) -> dict[str, object]:
    return {"team": "Engineering", "issues": list(rows), "gaps": [], **fields}


class DependencyMapTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(contextlib.chdir(tmp.name))

    def test_diamond_deduplicates_paths_inverse_reads_and_repeated_edges(self) -> None:
        data = snapshot(
            issue(1, blocks=["ENG-3", "ENG-2", "ENG-2"]),
            issue(2, blockedBy=["ENG-1"], blocks=["ENG-4"]),
            issue(3, grade="needs-refinement"),
            issue(4, blockedBy=["ENG-2", "ENG-3"]),
        )
        _, gaps, ranked = builder.analyze(data)
        self.assertFalse(gaps)
        root, left, right, leaf = ranked
        self.assertEqual([i.reach for i in ranked], [3, 1, 1, 0])
        self.assertEqual(root.blocks, ["ENG-2", "ENG-3"])
        self.assertEqual(root.frees, ["ENG-2"])
        self.assertEqual(left.start, "awaiting-prerequisite")
        self.assertEqual(right.start, "n/a")
        self.assertEqual(leaf.blockers, ["ENG-2", "ENG-3"])
        self.assertFalse(left.frees or right.frees)
        self.assertEqual(builder.build(data)["first"], root.id)

    def test_highest_reach_and_best_start_can_differ(self) -> None:
        data = snapshot(
            issue(1, grade="human-only", blocks=["ENG-2", "ENG-3", "ENG-4", "ENG-5"]),
            issue(2, blocks=["ENG-3"]),
            issue(3),
            issue(4),
            issue(5),
            issue(6, blocks=["ENG-7", "ENG-8"]),
            issue(7, state="started"),
            issue(8, checks="unknown"),
            issue(9, state="backlog", blocks=["ENG-10"]),
            issue(10),
            issue(11, state="started", blocks=["ENG-12"]),
            issue(12),
            issue(13, state="triage", blocks=["ENG-12"]),
        )
        result = builder.build(data)
        self.assertEqual(result["top"][0]["id"], "ENG-1")
        self.assertEqual(result["startable"], ["ENG-6", "ENG-9"])
        self.assertEqual(result["first"], "ENG-9")
        self.assertEqual(result["frees"], ["ENG-10"])

    def test_suggested_start_prefers_unassigned_work_and_names_the_owner(self) -> None:
        owned = issue(1, owner="Alice", blocks=["ENG-3", "ENG-4"])
        rows = [issue(3), issue(4), issue(5)]
        free = issue(2, owner="Unassigned", blocks=["ENG-5"])
        result = builder.build(snapshot(owned, free, *rows))
        self.assertEqual(result["startable"], ["ENG-1", "ENG-2"])
        self.assertEqual((result["first"], result["owner"]), ("ENG-2", "Unassigned"))
        self.assertEqual(result["frees"], ["ENG-5"])
        self.assertEqual(result["top"][0]["owner"], "Alice")

        result = builder.build(snapshot(owned, issue(2, blocks=["ENG-5"]), *rows))
        self.assertEqual((result["first"], result["owner"]), ("ENG-1", "Alice"))
        dom = render(self, Path(result["path"]).read_text())
        self.assertRegex(dom, r'<div id="action">.*?<b>Alice</b>')

    def test_cycles_exclude_self_and_keep_real_downstream_issues(self) -> None:
        data = snapshot(
            issue(1, blocks=["ENG-2"]),
            issue(2, blocks=["ENG-1", "ENG-3"]),
            issue(3),
            issue(4, blocks=["ENG-4"]),
        )
        _, _, ranked = builder.analyze(data)
        self.assertEqual([(i.id, i.reach) for i in ranked], [("ENG-2", 2), ("ENG-1", 2), ("ENG-3", 0), ("ENG-4", 0)])
        self.assertEqual([i.id for i in ranked if i.cycle], ["ENG-2", "ENG-1", "ENG-4"])
        self.assertTrue(all(i.start == "awaiting-prerequisite" and not i.frees for i in ranked))
        self.assertFalse(ranked[-1].blocks)

    def test_context_edges_and_terminal_issues_do_not_inflate_reach(self) -> None:
        data = snapshot(
            issue(1, related=["ENG-2"], children=["ENG-3"], duplicates=["ENG-4"], blockedBy=["ENG-8"]),
            issue(2, blocks=["OPS-8"]),
            issue(3, parent="ENG-1"),
            issue(4, blockedBy=["OPS-8"]),
            outside={"OPS-8": "open", "ENG-8": "closed"},
        )
        _, gaps, ranked = builder.analyze(data)
        self.assertFalse(gaps)
        self.assertTrue(all(i.reach == 0 for i in ranked))
        self.assertEqual(ranked[0].start, "ready-to-start")
        self.assertEqual(ranked[0].context["Children"], ["ENG-3"])
        self.assertEqual(ranked[1].context["Related"], ["ENG-1"])
        self.assertEqual(ranked[2].context["Parent"], ["ENG-1"])
        self.assertEqual(ranked[3].start, "awaiting-prerequisite")
        self.assertIsNone(builder.build(data)["first"])

    def test_partial_reads_and_unresolved_prerequisites_never_promise_a_start(self) -> None:
        for extra in ({"gaps": ["Page missing"]}, {"outside": {"OPS-8": "unknown"}}, {}):
            blocker = issue(1, blocks=["ENG-2"], blockedBy=[] if "gaps" in extra else ["OPS-8"])
            result = builder.build(snapshot(blocker, issue(2), **extra))
            self.assertTrue(result["gaps"])
            self.assertEqual(result["top"][0]["start"], "unknown")
            self.assertFalse(result["top"][0]["frees"])
            self.assertIsNone(result["first"])
        _, _, ranked = builder.analyze(snapshot(issue(1, checks="waiting"), issue(2, checks="unknown")))
        self.assertEqual([i.start for i in ranked], ["awaiting-prerequisite", "unknown"])

    def test_invalid_snapshots_never_write_a_page(self) -> None:
        for data in (
            snapshot(),
            snapshot(issue(1), issue(1)),
            snapshot(issue(1, state="completed")),
            snapshot(issue(1, grade="sure")),
            snapshot(issue(1, checks="")),
            snapshot(issue(1, blocks="ENG-1")),
            snapshot(issue(1, blocked_by=["ENG-2"])),
            snapshot(issue(1), relations=[]),
            snapshot(issue(1, id="bad key")),
            snapshot(issue(1, url="https://linear.app.example.org")),
            snapshot(issue(1, evidence=None)),
        ):
            with self.subTest(data=data), self.assertRaises(ValueError):
                builder.build(data)
        self.assertFalse(Path(".context").exists())

    def test_cli_fails_cleanly_and_html_keeps_hostile_titles_as_data(self) -> None:
        path = Path("input.json")
        with patch.object(sys, "argv", ["build-map.py", str(path)]):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(builder.main(), 1)
            title = "</script><img src=x onerror=alert(1)>"
            path.write_text(json.dumps(snapshot(issue(1, title=title, url="https://linear.app/demo/issue/ENG-1"))))
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(builder.main(), 0)
        page = Path(json.loads(output.getvalue())["path"])
        self.assertEqual(page.stat().st_mode & 0o777, 0o600)
        body = page.read_text()
        self.assertNotIn(title, body)
        self.assertIn(r"\u003c/script>", body)

    def test_browser_shows_the_ranking_arrows_and_readiness(self) -> None:
        result = builder.build(snapshot(issue(1, blocks=["ENG-2"]), issue(2, blocks=["ENG-3"]), issue(3)))
        page = Path(result["path"]).read_text()
        dom = render(self, page)
        self.assertIn('<h2 id="title" tabindex="-1">Issue 1</h2>', dom)
        self.assertIn('href="#ENG-1" aria-current="true"', dom)
        self.assertIn('marker-end="url(#ready)"', dom)
        self.assertIn("Last blocker for 1 agent-ready issue", dom)
        self.assertIn("2 downstream", dom)

    def test_browser_maps_context_when_there_are_no_blocking_edges(self) -> None:
        data = snapshot(issue(1, parent="ENG-2", related=["ENG-3"]), issue(2), issue(3))
        result = builder.build(data)
        dom = render(self, Path(result["path"]).read_text())
        self.assertEqual(result["blocking"], 0)
        self.assertIn("No active blocking links found", dom)
        self.assertEqual(dom.count('class="context"'), 2)
        self.assertIn('<span class="relation">Parent</span>', dom)
        self.assertIn('<span class="relation">Related</span>', dom)

    def test_reranking_and_filtering_do_not_recompute_dependencies(self) -> None:
        data = snapshot(
            issue(1, blocks=["ENG-2"]),
            issue(2, blocks=["ENG-3", "ENG-4"], grade="human-only"),
            issue(3, grade="needs-refinement"),
            issue(4),
        )
        page = Path(builder.build(data)["path"]).read_text()
        checks = """
        <script>
        window.addEventListener("load", () => {
          const doc = document.querySelector("iframe").contentDocument;
          const results = [];
          function record() {
            results.push([...doc.querySelectorAll("nav a")].map(row =>
              row.querySelector("b").textContent + "=" + row.querySelector("strong").textContent
            ).join(","));
          }
          function select(id, value) {
            const input = doc.getElementById(id);
            input.value = value;
            input.dispatchEvent(new Event("change"));
            record();
          }
          record();
          select("order", "direct");
          select("order", "frees");
          select("filter", "startable");
          document.body.textContent = results.join("|");
        });
        </script>
        """
        dom = render(self, f'<iframe srcdoc="{escape(page)}"></iframe>{checks}')
        rows = re.findall(r"<body>(.*?)</body>", dom)
        self.assertEqual(
            rows,
            ["ENG-1=3,ENG-2=2,ENG-3=0,ENG-4=0|ENG-2=2,ENG-1=1,ENG-3=0,ENG-4=0|ENG-2=1,ENG-1=0,ENG-3=0,ENG-4=0|ENG-1=0"],
        )
