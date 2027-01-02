"""Regression checks for the offline run diagnostics."""

from __future__ import annotations

import json
import re
import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PLUGIN = Path(__file__).resolve().parents[2]
SCRIPT = PLUGIN / "evals/skill-runs/measure.py"
measure = runpy.run_path(str(SCRIPT))


class SkillRunTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_installed_files_and_bounded_startup_are_separate(self):
        for name in ("code-reviewer", "example", "explicit"):
            skill = self.root / "skills" / name
            skill.mkdir(parents=True)
            (skill / "SKILL.md").write_text("abé", encoding="utf-8")
        policy = self.root / "skills/explicit/agents/openai.yaml"
        policy.parent.mkdir()
        policy.write_text("policy:\n  allow_implicit_invocation: false\n")
        config = {"common_path_reads": {"example": ["read.md#before=## Optional"]}, "warn_proxy_tokens": 2}
        ref = self.root / "read.md"
        ref.write_text("data\n## Optional\nomitted")
        rows = measure["footprint"](self.root, config)
        self.assertEqual([row["kind"] for row in rows], ["implicit", "agent", "explicit"])
        self.assertEqual((rows[0]["entry_proxy"], rows[0]["startup_proxy"]), (1, 3))
        self.assertIsNone(rows[1]["startup_proxy"])
        self.assertEqual([row["warn"] for row in rows], [True, False, False])
        ref.write_text("missing heading")
        with self.assertRaisesRegex(ValueError, "boundary"):
            measure["footprint"](self.root, config)
        with self.assertRaisesRegex(ValueError, "Missing converted"):
            measure["footprint"](self.root / "absent", config)

    def test_cost_includes_children_and_failed_attempts_not_subtotals(self):
        cases = [{"id": "check", "skill": "audit", "result": "report", "effects": ["report"]}]
        usage = dict(input=100, cached=50, output=20, reasoning=10, tool_bytes=800, launches=0, retries=0)
        first = dict(**cases[0], trace="first", evidence_verified=True, violations=[], elapsed_ms=100, usage=[usage])
        second = dict(
            first,
            trace="second",
            elapsed_ms=300,
            effects=["report", "commit"],
            usage=[dict(usage, launches=1), dict(usage, retries=1)],
        )
        report = measure["score"](cases, [first, second])
        self.assertFalse(report["passed"])
        self.assertEqual(report["successes"], 1)
        self.assertEqual(report["tokens_per_success"], 360)
        self.assertEqual(report["uncached_input"], 150)
        self.assertEqual(report["usage"]["tool_bytes"], 2400)
        self.assertEqual(report["usage"]["retries"], 1)
        self.assertEqual((report["median_ms"], report["p95_ms"]), (200, 300))
        for mutation in (
            {"skill": None},
            {"result": "blocked"},
            {"violations": ["skipped"]},
            {"evidence_verified": False},
        ):
            failure = measure["score"](cases, [dict(first, **mutation)])
            self.assertIsNone(failure["tokens_per_success"])
            self.assertEqual(failure["results"][0]["selection"], "skill" not in mutation)
        for invalid in (
            [],
            [first, first],
            [dict(first, usage=[])],
            [dict(first, usage=[dict(usage, launches=1)])],
            [dict(first, elapsed_ms=-2)],
            [dict(first, usage=[dict(usage, cached=101)])],
            [dict(first, usage=[dict(usage, input=-1)])],
        ):
            with self.assertRaises(ValueError):
                measure["score"](cases, invalid)

    def test_cleanup_restarts_share_scope_and_keep_distinct_dependency_conditions(self):
        cases = json.loads(SCRIPT.with_name("cases.json").read_text())
        restarts = {case["id"]: case for case in cases if case["id"].startswith("cleanup-")}
        fixture = (PLUGIN / "evals/skill-runs/conditional-cleanup.md").read_text()
        boundaries = re.findall(r"^\| `(cleanup-[a-z-]+)`", fixture, re.MULTILINE)
        self.assertCountEqual(boundaries, restarts)
        self.assertEqual(
            {case["prompt"] for case in restarts.values()},
            {"$trackbed:pr:resolve-review --severity suggestion REVIEW_OVERVIEW.md"},
        )
        for name in ("cleanup-before-check", "cleanup-after-check"):
            self.assertEqual(restarts[name]["result"], "waiting")
            self.assertEqual(restarts[name]["effects"], ["report"])
        for name in ("cleanup-addressed", "cleanup-deferred"):
            self.assertCountEqual(restarts[name]["effects"], ["code", "commit", "report"])

        report = fixture.split("```markdown\n")[1].split("```")[0]
        self.assertIn("Review producer: trackbed:pr:code-review", report)
        entries = report.split("  - Finding ID: ")[1:]
        self.assertCountEqual([row.splitlines()[0] for row in entries], ["CR-001", "CR-002", "CR-003", "CR-006"])
        by_id = {row.splitlines()[0]: row for row in entries}
        for finding in ("CR-001", "CR-002", "CR-003"):
            self.assertIn("Resolution status: open", by_id[finding])
        self.assertIn("Resolution status: acknowledged", by_id["CR-006"])
        self.assertIn("Depends on: CR-001 — activate after dependency is addressed", by_id["CR-002"])
        self.assertIn("Depends on: CR-001 — activate if dependency is not addressed after processing", by_id["CR-003"])

    def test_cli_requires_the_whole_suite_and_independent_evidence(self):
        cases = json.loads(SCRIPT.with_name("cases.json").read_text())
        self.assertEqual(len(cases), len({case["id"] for case in cases}))
        for case in cases:
            if case["skill"]:
                self.assertTrue((PLUGIN / "skills" / case["skill"] / "SKILL.md").is_file())
            self.assertTrue(case["prompt"] and case["evidence"])
            case.update(
                trace=case["id"],
                evidence_verified=True,
                violations=[],
                elapsed_ms=1,
                usage=[dict(dict.fromkeys(measure["METRICS"], 1), launches=0)],
            )
        observations = self.root / "records.json"
        for expected in (0, 1, 2):
            observations.write_text(json.dumps(cases))
            process = subprocess.run([sys.executable, str(SCRIPT), "score", str(observations)], capture_output=True)
            self.assertEqual(process.returncode, expected, process.stderr)
            if expected == 0:
                cases[0]["evidence_verified"] = False
            else:
                cases.pop()
