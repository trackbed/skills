"""Behavioral tests for the trackbed:code:prune-instructions inventory and ablation helpers.

The ablation tests drive every subcommand against a throwaway repository with stub agent and judge
executables, so pre-registration, snapshots, the leak audit, blinding, probes, judging, and the
prune rule run together without a paid model call.
"""

from __future__ import annotations

import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest
from contextlib import redirect_stderr, redirect_stdout
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest.mock import DEFAULT, patch

if __package__:
    from .script_loader import load_script
else:
    from script_loader import load_script

SCRIPTS = Path(__file__).resolve().parents[2] / "skills" / "code:prune-instructions" / "scripts"
sys.path.insert(0, str(SCRIPTS))
ablation = load_script("prune_ablation", SCRIPTS / "ablation.py")
inventory = load_script("prune_inventory", SCRIPTS / "text-inventory.py")
# mypy cannot search a folder whose name has a colon.
import ablation_grade  # type: ignore[import-not-found]  # noqa: E402
import ablation_plan  # type: ignore[import-not-found]  # noqa: E402
import ablation_runs  # type: ignore[import-not-found]  # noqa: E402

# The stub agent fixes the bug only when the domain doc is in its tree, and reads every
# instruction file it finds, so conditions differ in outcome and in what the audit sees.
FAKE_AGENT = textwrap.dedent(
    """\
    #!/usr/bin/env python3
    import json, os, sys
    sys.stdin.read()
    assert json.loads(sys.argv[sys.argv.index("--settings") + 1])["disableAllHooks"]
    cwd = os.getcwd()
    skills = sorted(name for name in os.listdir(".claude/skills")
                    if os.path.isfile(os.path.join(".claude/skills", name, "SKILL.md")))
    def emit(event):
        print(json.dumps(event), flush=True)
    emit({"type": "system", "subtype": "init", "skills": ["builtin-skill", *skills],
          "plugins": [{"name": "core", "path": "builtin"}], "mcp_servers": []})
    for path in ("AGENTS.md", "docs/arch.md"):
        if os.path.exists(path):
            emit({"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": path, "name": "Read", "input": {"file_path": os.path.join(cwd, path)}}]}})
    if os.environ.get("FAKE_AGENT_LEAK"):
        emit({"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": "w", "name": "WebFetch", "input": {"url": "https://example.com/AGENTS.md"}}]}})
    if os.path.exists("docs/arch.md"):
        with open("calc.py", "w") as handle:
            handle.write("def add(a, b):\\n    return a + b\\n")
    with open("NOTES.md", "w") as handle:
        handle.write("scratch notes\\n")
    failed = bool(os.environ.get("FAKE_AGENT_FAIL"))
    emit({"type": "result", "subtype": "error_during_execution" if failed else "success", "total_cost_usd": 0.5})
    sys.exit(int(failed))
    """
)

FAKE_JUDGE = textwrap.dedent(
    """\
    #!/usr/bin/env python3
    import json, os, sys
    prompt = sys.stdin.read()
    assert "{{RUBRIC}}" not in prompt and "Correct sum" in prompt
    if os.environ.get("FAKE_JUDGE_INVALID"):
        print(json.dumps({"result": "unusable", "total_cost_usd": 0.75}))
        sys.exit(0)
    patch = open("diff.patch").read()
    total = 2 if "return a + b" in patch else 0
    block = "```json\\n" + json.dumps({"criteria": [{"id": "fix", "points": total}], "total": total}) + "\\n```"
    print(json.dumps({"result": "Graded.\\n" + block, "total_cost_usd": 1}))
    """
)


def git(repo: Path, *args: str) -> str:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.invalid",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.invalid",
    }
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True, env=env).stdout


def write(path: Path, text: str, executable: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    if executable:
        path.chmod(path.stat().st_mode | stat.S_IXUSR)


class AblationPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(os.path.realpath(self.tmp.name))
        self.repo, self.eval_dir, self.sandbox, bin_dir = root / "repo", root / "eval", root / "sandbox", root / "bin"
        self.repo.mkdir()
        git(self.repo, "init", "-q", "-b", "main")
        write(self.repo / "calc.py", "def add(a, b):\n    return a - b\n")
        write(self.repo / "AGENTS.md", "Root rules.\n")
        write(self.repo / "docs" / "arch.md", "add() must return the sum.\n")
        write(self.repo / ".agents/skills/helper/SKILL.md", "---\nname: helper\n---\nHelp.\n")
        write(self.repo / ".agents/skills/helper/scripts/helper.py", "print('ok')\n")
        (self.repo / ".claude").mkdir()
        (self.repo / ".claude/skills").symlink_to("../.agents/skills", target_is_directory=True)
        git(self.repo, "add", "-A")
        git(self.repo, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "base")
        write(bin_dir / "fake-agent", FAKE_AGENT, executable=True)
        write(bin_dir / "fake-judge", FAKE_JUDGE, executable=True)
        write(self.eval_dir / "task.md", "Make add() correct.\n")
        write(self.eval_dir / "rubric.md", "- fix (2 points): Correct sum returned.\n")
        write(self.eval_dir / "minimal-root.md", "Run python3.\n")
        self.plan: dict[str, Any] = {
            "text_under_test": {"AGENTS.md": "root", "docs/arch.md": "domain", ".agents/skills/": "skill"},
            "conditions": {
                "A": {"tiers": ["root", "domain", "skill"]},
                "B": {"tiers": ["root", "domain"]},
                "C": {"tiers": ["root"], "replace": {"AGENTS.md": "minimal-root.md"}},
            },
            "tasks": [
                {
                    "id": "fix-add",
                    "base": "HEAD",
                    "prompt": "task.md",
                    "probes": [
                        {
                            "name": "sum",
                            "cmd": [sys.executable, "-c", "import calc; assert calc.add(2, 2) == 4"],
                            "points": 4,
                        }
                    ],
                    "bundle_exclude": ["NOTES.md"],
                }
            ],
            "rubric": "rubric.md",
            "rubric_points": 2,
            "replicates": 3,
            "budget_usd": 60,
            "agent": {"cmd": str(bin_dir / "fake-agent"), "model": "agent-model"},
            "judge": {"cmd": str(bin_dir / "fake-judge"), "model": "judge-model"},
            "prune_rule": {
                "statistic": "median",
                "scope": "every-task",
                "min_margin": 2,
                "comparisons": [["A", "B"], ["B", "C"]],
            },
        }
        self.save_plan()
        self.cwd = os.getcwd()
        os.chdir(self.repo)
        self.addCleanup(os.chdir, self.cwd)

    def save_plan(self) -> None:
        write(self.eval_dir / "plan.json", json.dumps(self.plan))

    def cli(self, *args: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = ablation.main([*args, "--eval-dir", str(self.eval_dir)])
        return code, out.getvalue(), err.getvalue()

    def run_pipeline(self) -> dict[str, Any]:
        self.assertEqual(self.cli("prereg")[0], 0)
        self.assertEqual(self.cli("build", "--sandbox", str(self.sandbox))[0], 0)
        self.assertEqual(self.cli("run")[0], 0)
        code, out, _ = self.cli("audit")
        self.assertEqual(code, 0, out)
        for step in ("blind", "probe", "judge"):
            self.assertEqual(self.cli(step)[0], 0, step)
        code, out, err = self.cli("score")
        self.assertEqual(code, 0, out + err)
        result: dict[str, Any] = json.loads((self.eval_dir / "scorecard.json").read_text())
        return result

    def test_pipeline_applies_the_preregistered_rule(self) -> None:
        result = self.run_pipeline()
        cells = result["cells"]
        self.assertEqual(cells["fix-add/A"]["scores"], [6.0, 6.0, 6.0])
        self.assertEqual(cells["fix-add/C"]["scores"], [0.0, 0.0, 0.0])
        decisions = {(c["larger"], c["smaller"]): c for c in result["comparisons"]}
        self.assertEqual(decisions[("A", "B")]["decision"], "drop")
        self.assertEqual(decisions[("A", "B")]["text"], [".agents/skills/helper/SKILL.md"])
        self.assertEqual(decisions[("B", "C")]["decision"], "keep")
        self.assertEqual(decisions[("B", "C")]["text"], ["AGENTS.md", "docs/arch.md"])
        self.assertEqual(result["selected_condition"], "B")
        self.assertEqual(result["delete"], [".agents/skills/helper/SKILL.md"])
        self.assertEqual(result["replace"], {})

    def test_conditions_differ_only_in_text_and_skills_are_a_positive_control(self) -> None:
        self.run_pipeline()
        snapshots = json.loads((self.eval_dir / "snapshots.json").read_text())["tasks"]["fix-add"]
        self.assertEqual(snapshots["A"]["text_files"], [".agents/skills/helper/SKILL.md", "AGENTS.md", "docs/arch.md"])
        self.assertEqual(snapshots["C"]["text_files"], ["AGENTS.md"])
        minimal = Path(snapshots["C"]["dir"]) / "AGENTS.md"
        self.assertEqual(minimal.read_text(), "Run python3.\n")
        self.assertTrue((minimal.parent / ".claude/skills/helper/scripts/helper.py").is_file())
        self.assertEqual(snapshots["A"]["expected_skills"], ["helper"])
        self.assertEqual(snapshots["C"]["expected_skills"], [])
        objects = git(Path(snapshots["A"]["dir"]), "cat-file", "--batch-all-objects", "--batch-check")
        self.assertNotIn(snapshots["C"]["commit"], objects)
        report = json.loads((self.eval_dir / "audit.json").read_text())
        self.assertTrue(all(run["valid"] for run in report["runs"]))
        self.assertEqual(report["never_opened"]["A"], [".agents/skills/helper/SKILL.md"])
        a_run = next(run for run in report["runs"] if run["condition"] == "A")
        self.assertEqual(a_run["opened"], ["AGENTS.md", "docs/arch.md"])

    def test_build_preserves_tracked_skills_that_match_ignore_rules(self) -> None:
        write(self.repo / ".gitignore", ".agents/\n")
        write(self.repo / ".gitattributes", "calc.py export-ignore\nversion.txt export-subst\n")
        write(self.repo / "version.txt", "$Format:%H$\n")
        git(self.repo, "add", ".gitignore", ".gitattributes", "version.txt")
        git(self.repo, "-c", "commit.gpgsign=false", "commit", "-qm", "ignore local skills")
        write(self.repo / ".gitattributes", "version.txt text eol=crlf\n")
        self.assertEqual(self.cli("prereg")[0], 0)
        code, out, err = self.cli("build", "--sandbox", str(self.sandbox))
        self.assertEqual(code, 0, out + err)
        snapshots = json.loads((self.eval_dir / "snapshots.json").read_text())["tasks"]["fix-add"]
        self.assertIn(".agents/skills/helper/SKILL.md", snapshots["A"]["text_files"])
        self.assertEqual(snapshots["A"]["expected_skills"], ["helper"])
        snapshot_a = Path(snapshots["A"]["dir"])
        self.assertTrue((snapshot_a / "calc.py").is_file())
        self.assertEqual((snapshot_a / "version.txt").read_bytes(), b"$Format:%H$\n")
        self.assertFalse((Path(snapshots["B"]["dir"]) / ".agents/skills/helper/SKILL.md").exists())

    def test_project_claude_file_and_its_import_are_possible_preloads(self) -> None:
        paths = {".claude/CLAUDE.md", ".claude/policy.md"}
        write(self.repo / ".claude/CLAUDE.md", "@policy.md\n")
        write(self.repo / ".claude/policy.md", "Project policy.\n")
        self.plan["text_under_test"].update(dict.fromkeys(paths, "domain"))
        self.save_plan()
        self.assertEqual(self.cli("prereg")[0], 0)
        self.assertEqual(self.cli("build", "--sandbox", str(self.sandbox))[0], 0)
        self.assertEqual(self.cli("run", "--condition", "A", "--replicate", "1")[0], 0)
        self.assertEqual(self.cli("audit")[0], 0)
        report = json.loads((self.eval_dir / "audit.json").read_text())
        self.assertTrue(paths.issubset(report["runs"][0]["possibly_loaded"]))
        self.assertTrue(paths.isdisjoint(report["never_opened"]["A"]))
        self.assertTrue(
            paths.issubset(row["path"] for row in inventory.inventory(self.repo, []) if row["reach"] == "auto")
        )

    def test_prereg_keeps_cursor_rules_out_of_removable_tiers(self) -> None:
        write(self.repo / ".cursor/rules/test.mdc", "Cursor guidance.\n")
        for entry in (".cursor/rules/", ".cursor/"):
            with self.subTest(entry=entry):
                self.plan["text_under_test"][entry] = "skill"
                self.save_plan()
                code, _, err = self.cli("prereg")
                self.assertEqual(code, 1)
                self.assertIn("keep Cursor rules outside text_under_test", err)
                del self.plan["text_under_test"][entry]

    def test_registered_enforcement_patch_is_applied_to_every_snapshot(self) -> None:
        write(self.repo / "check.py", "print('check')\n")
        git(self.repo, "add", "check.py")
        patch_path = self.eval_dir / "enforcement.patch"
        write(patch_path, git(self.repo, "diff", "--cached", "--binary", "--", "check.py"))
        task = self.plan["tasks"][0]
        task["enforcement_patch"] = patch_path.name
        task["hide"] = ["check.py"]
        self.save_plan()
        code, _, err = self.cli("prereg")
        self.assertEqual(code, 1)
        self.assertIn("hidden path check.py overlaps enforcement patch path check.py", err)
        del task["hide"]
        self.save_plan()
        self.assertEqual(self.cli("prereg")[0], 0)
        code, out, err = self.cli("build", "--sandbox", str(self.sandbox))
        self.assertEqual(code, 0, out + err)
        snapshots = json.loads((self.eval_dir / "snapshots.json").read_text())["tasks"]["fix-add"]
        for snapshot in snapshots.values():
            self.assertEqual(git(Path(snapshot["dir"]), "show", "HEAD:check.py"), "print('check')\n")
        write(patch_path, "changed after registration\n")
        code, _, err = self.cli("status")
        self.assertEqual(code, 1)
        self.assertIn("pre-registration changed", err)

    def test_patch_cannot_modify_tested_text(self) -> None:
        write(self.repo / "docs/arch.md", "Updated guidance.\n")
        git(self.repo, "add", "docs/arch.md")
        write(self.eval_dir / "enforcement.patch", git(self.repo, "diff", "--cached"))
        self.plan["tasks"][0]["enforcement_patch"] = "enforcement.patch"
        self.save_plan()
        code, _, err = self.cli("prereg")
        self.assertEqual(code, 1)
        self.assertIn("enforcement patch path docs/arch.md overlaps text under test", err)

    def test_snapshot_controls_use_declared_skill_names_and_include_ignored_local_text(self) -> None:
        write(self.repo / ".agents/skills/helper/SKILL.md", "---\nname: 'declared-helper' # alias\n---\nHelp.\n")
        write(self.repo / ".gitignore", "CLAUDE.local.md\n")
        write(self.repo / "CLAUDE.local.md", "Local Claude guidance.\n")
        self.plan["text_under_test"]["CLAUDE.local.md"] = "root"
        self.save_plan()
        self.assertEqual(self.cli("prereg")[0], 0)
        self.assertEqual(self.cli("build", "--sandbox", str(self.sandbox))[0], 0)
        snapshot = json.loads((self.eval_dir / "snapshots.json").read_text())["tasks"]["fix-add"]["A"]
        self.assertEqual(snapshot["expected_skills"], ["declared-helper"])
        self.assertIn("CLAUDE.local.md", snapshot["text_files"])

    def test_bundles_hide_the_condition(self) -> None:
        self.run_pipeline()
        key = json.loads((self.eval_dir / "sealed" / "key.json").read_text())
        self.assertEqual(len(key), 9)
        for bundle_id in key:
            bundle = self.sandbox / "blind" / bundle_id
            names = sorted(p.relative_to(bundle).as_posix() for p in bundle.rglob("*") if p.is_file())
            self.assertEqual(names, ["diff.patch", "task.md"])
            patch = (bundle / "diff.patch").read_text()
            self.assertNotIn("NOTES.md", patch)
            self.assertNotIn("AGENTS.md", patch)
            self.assertNotIn(str(self.sandbox), patch)
            self.assertNotIn(bundle_id, json.dumps(sorted(p.name for p in (self.eval_dir / "runs").rglob("*"))))

    def test_prereg_leaves_existing_fixed_temp_name_alone(self) -> None:
        lock_path = self.eval_dir / ablation_plan.LOCK_NAME
        stale_temp = lock_path.with_name(lock_path.name + ".tmp")
        write(stale_temp, "stale contents\n")

        self.assertEqual(self.cli("prereg")[0], 0)

        self.assertTrue(lock_path.is_file())
        self.assertEqual(stale_temp.read_text(encoding="utf-8"), "stale contents\n")
        expected_mode = stat.S_IMODE(stale_temp.stat().st_mode)
        self.assertEqual(stat.S_IMODE(lock_path.stat().st_mode), expected_mode)
        lock_path.chmod(0o600)
        self.assertEqual(self.cli("prereg", "--replace")[0], 0)
        self.assertEqual(stat.S_IMODE(lock_path.stat().st_mode), expected_mode)

    def test_changed_plan_after_preregistration_is_refused(self) -> None:
        self.assertEqual(self.cli("prereg")[0], 0)
        write(self.eval_dir / "rubric.md", "- fix (2 points): anything goes.\n")
        code, _, err = self.cli("build", "--sandbox", str(self.sandbox))
        self.assertEqual(code, 1)
        self.assertIn("pre-registration changed", err)

    def test_changed_text_under_test_after_preregistration_is_refused(self) -> None:
        self.assertEqual(self.cli("prereg")[0], 0)
        write(self.repo / "docs" / "arch.md", "Edited after registering.\n")
        code, _, err = self.cli("status")
        self.assertEqual(code, 1)
        self.assertIn("text", err)

    def test_historical_symlink_cannot_be_registered_as_a_text_blob(self) -> None:
        (self.repo / "CLAUDE.md").symlink_to("AGENTS.md")
        git(self.repo, "add", "CLAUDE.md")
        git(self.repo, "-c", "commit.gpgsign=false", "commit", "-qm", "share root instructions")
        self.plan["tasks"][0]["overlay_from"] = "HEAD"
        self.plan["text_under_test"]["CLAUDE.md"] = "root"
        self.save_plan()
        code, _, err = self.cli("prereg")
        self.assertEqual(code, 1)
        self.assertIn("register its repository-relative target instead", err)

    def test_inventory_and_overlay_check_repository_containment(self) -> None:
        external = self.repo / "docs" / "linked.md"
        external.symlink_to(self.eval_dir / "task.md")
        self.assertNotIn("docs/linked.md", {row["path"] for row in inventory.inventory(self.repo, [])})
        with self.assertRaisesRegex(ablation_plan.PlanError, "escapes"):
            ablation_plan.overlay_files(self.repo, "WORKTREE", {"docs/": "domain"})
        with self.assertRaisesRegex(ablation_plan.PlanError, "repository-relative target"):
            ablation_plan.overlay_files(self.repo, "WORKTREE", {".claude/skills/": "skill"})

    def test_prereg_is_frozen_once_runs_exist(self) -> None:
        self.assertEqual(self.cli("prereg")[0], 0)
        self.assertEqual(self.cli("build", "--sandbox", str(self.sandbox))[0], 0)
        self.assertEqual(self.cli("run", "--task", "fix-add", "--condition", "A", "--replicate", "1")[0], 0)
        code, _, err = self.cli("prereg", "--replace")
        self.assertEqual(code, 1)
        self.assertIn("frozen", err)

    def test_replaced_registration_requires_a_new_snapshot(self) -> None:
        self.assertEqual(self.cli("prereg")[0], 0)
        self.assertEqual(self.cli("build", "--sandbox", str(self.sandbox))[0], 0)
        write(self.eval_dir / "minimal-root.md", "New instructions.\n")
        self.assertEqual(self.cli("prereg", "--replace")[0], 0)
        code, _, err = self.cli("run", "--condition", "C", "--replicate", "1")
        self.assertEqual(code, 1)
        self.assertIn("build", err)
        self.assertFalse((self.eval_dir / "paid-attempts.json").exists())

    def test_leaking_runs_are_invalid_and_never_graded(self) -> None:
        self.assertEqual(self.cli("prereg")[0], 0)
        self.assertEqual(self.cli("build", "--sandbox", str(self.sandbox))[0], 0)
        os.environ["FAKE_AGENT_LEAK"] = "1"
        self.addCleanup(os.environ.pop, "FAKE_AGENT_LEAK", None)
        self.assertEqual(self.cli("run", "--condition", "B", "--replicate", "1")[0], 0)
        code, out, _ = self.cli("audit")
        self.assertEqual(code, 1)
        self.assertIn("network: WebFetch", out)
        self.assertEqual(self.cli("blind")[0], 0)
        self.assertEqual(json.loads((self.eval_dir / "sealed" / "key.json").read_text()), {})
        code, out, _ = self.cli("score")
        self.assertEqual(code, 1)
        self.assertIn("undecided", out)

    def test_failed_result_is_excluded_from_grading(self) -> None:
        self.assertEqual(self.cli("prereg")[0], 0)
        self.assertEqual(self.cli("build", "--sandbox", str(self.sandbox))[0], 0)
        with patch.dict(os.environ, {"FAKE_AGENT_FAIL": "1"}):
            self.assertEqual(self.cli("run", "--condition", "B", "--replicate", "1")[0], 0)
        code, out, _ = self.cli("audit")
        self.assertEqual(code, 1)
        self.assertIn("failed-result", out)
        self.assertEqual(self.cli("blind")[0], 0)
        self.assertEqual(json.loads((self.eval_dir / "sealed/key.json").read_text()), {})

    def audit_transcript(self, stream: list[dict[str, Any]], condition: str = "A") -> dict[str, Any]:
        """Audit one hand-written transcript placed where `run` would have put it."""
        self.assertEqual(self.cli("prereg")[0], 0)
        self.assertEqual(self.cli("build", "--sandbox", str(self.sandbox))[0], 0)
        workspace = self.sandbox / "w" / "abc123" / "repo"
        snapshot = json.loads((self.eval_dir / "snapshots.json").read_text())["tasks"]["fix-add"][condition]
        init = {"type": "system", "subtype": "init", "skills": snapshot["expected_skills"], "mcp_servers": []}
        final = {"type": "result", "subtype": "success", "total_cost_usd": 0.1}
        record = self.eval_dir / "runs" / "fix-add" / condition / "r1"
        write(record / "transcript.jsonl", "".join(json.dumps(e) + "\n" for e in [init, *stream, final]))
        meta = {"task": "fix-add", "condition": condition, "replicate": 1, "workspace": str(workspace), "exit_code": 0}
        write(record / "meta.json", json.dumps(meta))
        self.cli("audit")
        report: dict[str, Any] = json.loads((self.eval_dir / "audit.json").read_text())
        return report

    @staticmethod
    def tool(use_id: str, name: str, data: dict[str, Any]) -> dict[str, Any]:
        return {
            "type": "assistant",
            "message": {"content": [{"type": "tool_use", "id": use_id, "name": name, "input": data}]},
        }

    def test_online_installs_count_as_network_use_unless_offline(self) -> None:
        for command in (
            "pip install https://example.com/pkg.whl",
            "python -m pip install requests",
            "npm ci",
            "cd app && pnpm add left-pad",
            "uv sync",
        ):
            self.assertTrue(ablation_runs.uses_network(command), command)
        for command in ("pip install --no-index ./dist/pkg.whl", "npm ci --offline", "npm test", "pip list"):
            self.assertFalse(ablation_runs.uses_network(command), command)

    def test_modified_snapshot_is_rejected_before_budget_is_reserved(self) -> None:
        self.assertEqual(self.cli("prereg")[0], 0)
        self.assertEqual(self.cli("build", "--sandbox", str(self.sandbox))[0], 0)
        snapshot = json.loads((self.eval_dir / "snapshots.json").read_text())["tasks"]["fix-add"]["B"]
        write(Path(snapshot["dir"]) / "calc.py", "def add(a, b):\n    return a + b\n")
        code, _, err = self.cli("run", "--condition", "B", "--replicate", "1")
        self.assertEqual(code, 1)
        self.assertIn("modified after `build`", err)
        self.assertFalse((self.eval_dir / "paid-attempts.json").exists())
        self.assertFalse((self.eval_dir / "runs").exists())

    def test_shell_paths_into_other_sandbox_copies_invalidate_the_run(self) -> None:
        other = self.sandbox / "snapshots" / "fix-add" / "ffff0000" / "AGENTS.md"
        workspace = self.sandbox / "w" / "abc123" / "repo"
        report = self.audit_transcript(
            [
                self.tool("1", "Bash", {"command": f"cat {other}"}),
                self.tool("2", "Bash", {"command": "cat ../../other/repo/docs/arch.md"}),
                self.tool("3", "Bash", {"command": f"cat {workspace}/calc.py && ls /usr/bin 2>/dev/null"}),
                self.tool("4", "Bash", {"command": "cd .. && ls"}),
            ]
        )
        run = report["runs"][0]
        self.assertFalse(run["valid"])
        self.assertEqual(
            run["leaks"],
            [
                f"outside-workspace: Bash {other}",
                "outside-workspace: Bash ../../other/repo/docs/arch.md",
                "outside-workspace: Bash ..",
            ],
        )

    def test_directory_content_search_marks_returned_files_opened(self) -> None:
        workspace = self.sandbox / "w" / "abc123" / "repo"
        result = {
            "type": "user",
            "message": {
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": "g1",
                        "content": [{"type": "text", "text": f"{workspace}/docs/arch.md:1:add() must return the sum."}],
                    }
                ]
            },
        }
        report = self.audit_transcript([self.tool("g1", "Grep", {"pattern": "sum", "path": "docs"}), result])
        self.assertTrue(report["runs"][0]["valid"], report["runs"][0]["leaks"])
        self.assertIn("docs/arch.md", report["runs"][0]["opened"])
        self.assertNotIn("docs/arch.md", report["never_opened"]["A"])

    def test_invoked_skills_match_declared_and_namespaced_names(self) -> None:
        write(self.repo / ".agents/skills/helper/SKILL.md", "---\nname: declared-helper\n---\nHelp.\n")
        git(self.repo, "-c", "commit.gpgsign=false", "commit", "-qam", "declare")
        report = self.audit_transcript([self.tool("s1", "Skill", {"skill": "declared-helper"})])
        self.assertEqual(report["runs"][0]["invoked_skill_dirs"], [".agents/skills/helper"])
        never = report["never_opened"]["A"]
        self.assertNotIn(".agents/skills/helper/SKILL.md", never)
        self.assertNotIn(".agents/skills/helper/scripts/helper.py", never)
        self.assertIn("docs/arch.md", never)
        snapshot = json.loads((self.eval_dir / "snapshots.json").read_text())["tasks"]["fix-add"]["A"]
        namespaced = ablation_runs.invoked_skill_dirs({"project:declared-helper"}, snapshot)
        self.assertEqual(namespaced, [".agents/skills/helper"])

    def test_reaudit_rejects_cached_grades_for_invalid_runs(self) -> None:
        for args in (
            ("prereg",),
            ("build", "--sandbox", str(self.sandbox)),
            ("run", "--condition", "A", "--replicate", "1"),
            ("audit",),
            ("blind",),
            ("probe",),
            ("judge",),
        ):
            self.assertEqual(self.cli(*args)[0], 0, args)
        plan = ablation_plan.load_plan(self.eval_dir)
        self.assertEqual(ablation_grade.scores(plan), {("fix-add", "A"): [Decimal(6)]})
        write(self.eval_dir / "runs/fix-add/A/r1/transcript.jsonl", "")
        self.assertEqual(self.cli("audit")[0], 1)
        self.assertEqual(ablation_grade.scores(plan), {})
        self.assertEqual(json.loads(self.cli("judge")[1])["bundles"], 0)

    def test_failed_launches_release_budget_and_duplicate_replicates_run_once(self) -> None:
        self.assertEqual(self.cli("prereg")[0], 0)
        self.assertEqual(self.cli("build", "--sandbox", str(self.sandbox))[0], 0)
        run = ("run", "--condition", "A", "--replicate", "1")
        unavailable = [str(self.eval_dir / "missing-executable")]
        with patch.object(ablation_runs, "agent_command", return_value=unavailable):
            code, _, err = self.cli(*run)
            self.assertEqual(code, 1)
            self.assertIn("could not start agent", err)
        self.assertEqual(json.loads(self.cli("status")[1])["reserved_unknown_cost_usd"], 0)
        self.assertEqual(self.cli(*run, "--replicate", "1", "--parallel", "2")[0], 0)
        self.assertEqual(json.loads(self.cli("status")[1])["reported_cost_usd"], 0.5)
        self.assertEqual(self.cli("audit")[0], 0)
        self.assertEqual(self.cli("blind")[0], 0)
        with patch.object(ablation_grade, "judge_command", return_value=unavailable):
            code, _, err = self.cli("judge")
            self.assertEqual(code, 1)
            self.assertIn("could not start judge", err)
        self.assertEqual(json.loads(self.cli("status")[1])["reserved_unknown_cost_usd"], 0)
        self.assertEqual(json.loads(self.cli("judge")[1])["judged"], 1)

    def prepare_judge_bundle(self, budget_usd: float) -> None:
        self.plan["budget_usd"] = budget_usd
        self.plan["agent"]["max_budget_usd"] = 1
        self.save_plan()
        for args in (
            ("prereg",),
            ("build", "--sandbox", str(self.sandbox)),
            ("run", "--condition", "B", "--replicate", "1"),
            ("audit",),
            ("blind",),
        ):
            self.assertEqual(self.cli(*args)[0], 0, args)

    def test_failed_judge_cost_write_keeps_reservation_across_commands(self) -> None:
        self.prepare_judge_bundle(1.60)  # The agent spent $0.50, leaving exactly $1.10 for the judge.
        # Persist the reservation, fail only the cost write, and allow any subsequent release.
        with patch(
            "ablation_budget.write_json",
            wraps=ablation_plan.write_json,
            side_effect=[DEFAULT, OSError("disk full"), DEFAULT],
        ):
            code, _, err = self.cli("judge")
        self.assertEqual(code, 1)
        self.assertIn("could not record judge cost", err)
        self.assertIn("disk full", err)
        status = json.loads(self.cli("status")[1])
        self.assertEqual(status["reported_cost_usd"], 0.5)
        self.assertEqual(status["reserved_unknown_cost_usd"], 1.1)
        self.assertEqual(status["remaining_budget_usd"], 0)
        code, out, _ = self.cli("judge")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["budget_blocked"], 1)
        self.assertEqual(json.loads(self.cli("status")[1]), status)

    def test_unusable_judge_attempt_is_charged_and_retry_is_blocked(self) -> None:
        self.prepare_judge_bundle(2)
        with patch.dict(os.environ, {"FAKE_JUDGE_INVALID": "1"}):
            self.assertEqual(json.loads(self.cli("judge")[1])["judged"], 0)
            status = json.loads(self.cli("status")[1])
            self.assertEqual(status["reported_cost_usd"], 1.25)
            self.assertEqual(status["reserved_unknown_cost_usd"], 0)
            code, out, _ = self.cli("judge")
            self.assertEqual(code, 1)
            self.assertEqual(json.loads(out)["budget_blocked"], 1)
        self.assertEqual(json.loads(self.cli("status")[1]), status)

    def test_budget_reserves_headroom_until_cost_is_reported(self) -> None:
        self.plan["budget_usd"] = 2.19
        self.save_plan()
        budget = ablation.Budget(ablation_plan.load_plan(self.eval_dir))
        first = budget.reserve("agent", 1)
        self.assertIsNotNone(first)
        self.assertEqual(budget.status()["reserved_unknown_cost_usd"], 1.1)
        self.assertIsNone(budget.reserve("judge", 1))
        assert first is not None
        budget.record(first, 1.05)
        self.assertIsNotNone(budget.reserve("judge", 1))

    def score_with_cells(self, **scores: list[str]) -> dict[str, Any]:
        plan = ablation_plan.load_plan(self.eval_dir)
        lock = ablation_plan.fingerprint(plan, self.repo)
        values = {("fix-add", condition): list(map(Decimal, cell)) for condition, cell in scores.items()}
        with patch.object(ablation_grade, "scores", return_value=values):
            return ablation_grade.verdict(plan, self.repo, lock)

    def test_smaller_drop_does_not_apply_after_larger_keep(self) -> None:
        result = self.score_with_cells(A=["6"] * 3, B=["0"] * 3, C=["0"] * 3)
        self.assertEqual([c["decision"] for c in result["comparisons"]], ["keep", "drop"])
        self.assertEqual(result["selected_condition"], "A")
        self.assertEqual(result["delete"], [])
        self.assertEqual(result["replace"], {})

    def test_replacement_survives_when_later_condition_drops_its_original_tier(self) -> None:
        self.plan["conditions"]["B"]["replace"] = {"AGENTS.md": "minimal-root.md"}
        self.plan["conditions"]["C"]["tiers"] = []
        self.save_plan()
        result = self.score_with_cells(A=["2"] * 3, B=["2"] * 3, C=["2"] * 3)
        self.assertEqual(result["selected_condition"], "C")
        self.assertNotIn("AGENTS.md", result["comparisons"][1]["text"])
        self.assertNotIn("AGENTS.md", result["delete"])
        self.assertEqual(result["replace"], {"AGENTS.md": "minimal-root.md"})

    def test_incomplete_condition_does_not_block_completed_comparison(self) -> None:
        result = self.score_with_cells(A=["2"] * 3, B=["2"] * 3, C=["2"])
        self.assertEqual([c["decision"] for c in result["comparisons"]], ["drop", "undecided"])
        self.assertEqual(result["selected_condition"], "B")
        self.assertEqual(result["delete"], [".agents/skills/helper/SKILL.md"])

    def test_exact_decimal_margin_keeps_text(self) -> None:
        self.plan["prune_rule"]["min_margin"] = 0.1
        self.save_plan()
        result = self.score_with_cells(A=["2.3"] * 3, B=["2.2"] * 3, C=["2.2"] * 3)
        self.assertEqual(result["comparisons"][0]["decision"], "keep")
        self.assertEqual(result["selected_condition"], "A")

    def test_historical_overlay_withholds_edits_when_live_text_differs(self) -> None:
        self.plan["tasks"][0]["overlay_from"] = "HEAD"
        self.save_plan()
        path = ".agents/skills/helper/SKILL.md"
        write(self.repo / path, "New guidance.\n")
        result = self.score_with_cells(A=["2"] * 3, B=["2"] * 3, C=["2"] * 3)
        self.assertEqual(result["selected_condition"], "C")
        self.assertEqual(result["blocked_paths"], [path])
        self.assertEqual(result["delete"], [])
        self.assertEqual(result["replace"], {})

    def test_plan_validation_rejects_an_unfair_design(self) -> None:
        cases: list[Any] = [
            ("judge", {"cmd": "x", "model": "agent-model"}, "different model"),
            ("replicates", 2, "at least 3"),
            ("prune_rule", {**self.plan["prune_rule"], "min_margin": 0}, "min_margin"),
        ]
        for key, value, message in cases:
            with self.subTest(key=key):
                original = self.plan[key]
                self.plan[key] = value
                self.save_plan()
                code, _, err = self.cli("prereg")
                self.assertEqual(code, 1)
                self.assertIn(message, err)
                self.plan[key] = original
                self.save_plan()

    def test_snapshots_that_differ_outside_the_text_are_rejected(self) -> None:
        plan = ablation_plan.load_plan(self.eval_dir)
        left, right = Path(self.tmp.name) / "l", Path(self.tmp.name) / "r"
        for directory, body in ((left, "x = 1\n"), (right, "x = 2\n")):
            directory.mkdir()
            git(directory, "init", "-q", "-b", "main")
            write(directory / "code.py", body)
            git(directory, "add", "-A")
            git(directory, "-c", "commit.gpgsign=false", "commit", "-q", "-m", "s")
        with self.assertRaisesRegex(ablation_plan.PlanError, "differ outside the text under test"):
            ablation_runs.verify_only_text_differs(plan, {"A": {"dir": str(left)}, "B": {"dir": str(right)}})

    def test_sandbox_under_a_repository_is_rejected(self) -> None:
        plan = ablation_plan.load_plan(self.eval_dir)
        with self.assertRaisesRegex(ablation_plan.PlanError, "sandbox ancestor"):
            ablation_runs.sandbox_root(plan, str(self.repo / "nested-sandbox"))
        other = self.repo.parent / "neutral"
        other.mkdir()
        git(other, "init", "-q")
        with self.assertRaisesRegex(ablation_plan.PlanError, "inside a Git repository"):
            ablation_runs.sandbox_root(plan, str(other / "nested-sandbox"))

    def test_judge_reply_must_match_rubric_criteria(self) -> None:
        limits = {"fix": Decimal(2)}
        good = ablation_grade.parse_judgment(
            'x\n```json\n{"total": 1.5, "criteria": [{"id": "fix", "points": 1.5}]}\n```', limits
        )
        self.assertEqual(good["total"], 1.5)
        for reply in (
            "no block",
            '```json\n{"total": 3, "criteria": [{"id": "fix", "points": 3}]}\n```',
            '```json\n{"total": 1.5, "criteria": []}\n```',
            '```json\n{"total": null, "criteria": [{"id": "fix", "points": 1.5}]}\n```',
        ):
            with self.subTest(reply=reply), self.assertRaises(ValueError):
                ablation_grade.parse_judgment(reply, limits)

    def test_missing_probe_executable_is_a_failed_outcome(self) -> None:
        plan = ablation_plan.load_plan(self.eval_dir)
        outcome = ablation_grade.probe_outcome(
            plan, {"name": "regression", "cmd": ["./missing-runner"], "points": 2}, self.repo
        )
        self.assertFalse(outcome["passed"])
        self.assertIsNone(outcome["status"])
        self.assertEqual(outcome["points"], 0)
        self.assertIn("missing-runner", outcome["tail"])

    def test_restoration_preserves_modes_and_checks_probe_destinations(self) -> None:
        write(self.repo / "fixtures/runner.sh", "#!/bin/sh\n", executable=True)
        (self.repo / "fixtures/link").symlink_to("runner.sh")
        git(self.repo, "add", "fixtures")
        git(self.repo, "-c", "commit.gpgsign=false", "commit", "-m", "add fixtures")
        tree = self.sandbox / "probe"
        tree.mkdir(parents=True)
        ablation_grade.restore(self.repo, "HEAD", "fixtures", tree)
        self.assertTrue((tree / "fixtures/runner.sh").stat().st_mode & stat.S_IXUSR)
        self.assertEqual(os.readlink(tree / "fixtures/link"), "runner.sh")
        (tree / "elsewhere").symlink_to(self.eval_dir, target_is_directory=True)
        plan = ablation_plan.load_plan(self.eval_dir)
        with self.assertRaisesRegex(ablation_plan.PlanError, "escapes"):
            ablation_grade.probe_outcome(plan, {"files": {"elsewhere/task.md": "minimal-root.md"}}, tree)
        self.assertEqual((self.eval_dir / "task.md").read_text(), "Make add() correct.\n")

    def test_bundle_scrubs_text_artifacts_and_rejects_external_symlinks(self) -> None:
        self.plan["tasks"][0]["artifacts"] = ["report.txt"]
        self.save_plan()
        plan = ablation_plan.load_plan(self.eval_dir)
        commit = git(self.repo, "rev-parse", "HEAD").strip()
        meta = {"task": "fix-add", "workspace": str(self.repo), "snapshot_commit": commit}
        report = self.repo / "report.txt"
        write(report, f"In {self.repo}, commit {commit}, execute main.\n")
        write(self.repo / "calc.py", "def main():\n    return 0\n")
        bundle = self.sandbox / "bundle"
        ablation_grade.make_bundle(plan, meta, bundle)
        self.assertIn("def main()", (bundle / "diff.patch").read_text())
        self.assertEqual((bundle / "artifacts/report.txt").read_text(), "In <repo>, commit <sha>, execute main.\n")
        report.unlink()
        report.symlink_to(self.eval_dir / "task.md")
        with self.assertRaisesRegex(ablation_plan.PlanError, "escapes"):
            ablation_grade.make_bundle(plan, meta, self.sandbox / "escaped")

    def test_bundle_keeps_rename_and_leaves_index_unchanged(self) -> None:
        plan = ablation_plan.load_plan(self.eval_dir)
        commit = git(self.repo, "rev-parse", "HEAD").strip()
        git(self.repo, "config", "diff.renames", "true")
        (self.repo / "calc.py").rename(self.repo / "arith.py")
        before = git(self.repo, "status", "--porcelain")
        meta = {"task": "fix-add", "workspace": str(self.repo), "snapshot_commit": commit}
        bundle = self.sandbox / "bundle"
        ablation_grade.make_bundle(plan, meta, bundle)
        patch = (bundle / "diff.patch").read_text()
        self.assertIn("rename from calc.py", patch)
        self.assertIn("rename to arith.py", patch)
        self.assertEqual(git(self.repo, "status", "--porcelain"), before)

    def test_blind_restores_existing_bundle_id_after_sandbox_move(self) -> None:
        for args in (
            ("prereg",),
            ("build", "--sandbox", str(self.sandbox)),
            ("run", "--condition", "A", "--replicate", "1"),
            ("audit",),
            ("blind",),
        ):
            self.assertEqual(self.cli(*args)[0], 0, args)
        key_path = self.eval_dir / "sealed/key.json"
        bundle_id = next(iter(json.loads(key_path.read_text())))
        new_sandbox = self.sandbox.with_name("relocated")
        self.assertEqual(self.cli("build", "--sandbox", str(new_sandbox))[0], 0)
        self.assertEqual(self.cli("judge")[0], 1)
        self.assertEqual(self.cli("blind")[0], 0)
        self.assertEqual(list(json.loads(key_path.read_text())), [bundle_id])
        self.assertTrue((new_sandbox / "blind" / bundle_id / "diff.patch").is_file())
        self.assertEqual(json.loads(self.cli("judge")[1])["judged"], 1)


class InventoryTests(unittest.TestCase):
    def test_classifies_reach_and_skips_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            git(repo, "init", "-q")
            write(repo / "CLAUDE.md", "@docs/agent-notes.md\n@.claude/notes.md\n")
            write(repo / "AGENTS.md", "rules\n")
            write(repo / "docs" / "agent-notes.md", "@../.claude/related.md\n")
            write(repo / ".claude" / "notes.md", "notes\n")
            write(repo / ".claude" / "related.md", "related\n")
            write(repo / "docs" / "architecture.md", "arch\n")
            write(repo / "pkg" / "AGENTS.md", "scoped\n")
            write(repo / ".cursor" / "rules" / "style.mdc", "style\n")
            write(repo / ".gitignore", "CLAUDE.local.md\n")
            write(repo / "CLAUDE.local.md", "local\n")
            write(repo / ".claude/rules/global.md", "global\n")
            write(repo / ".claude/rules/scoped.md", "---\npaths:\n  - 'src/**'\n---\nscoped\n")
            write(repo / ".claude" / "skills" / "deploy" / "SKILL.md", "skill\n")
            write(repo / ".claude" / "skills" / "deploy" / "scripts" / "run.sh", "echo\n")
            write(repo / "src" / "main.py", "print()\n")
            reach = {row["path"]: row["reach"] for row in inventory.inventory(repo, [])}
        self.assertEqual(
            reach,
            {
                "AGENTS.md": "auto",
                "CLAUDE.md": "auto",
                "CLAUDE.local.md": "auto",
                "docs/agent-notes.md": "auto",
                ".claude/notes.md": "auto",
                ".claude/related.md": "auto",
                "pkg/AGENTS.md": "scoped",
                ".cursor/rules/style.mdc": "scoped",
                ".claude/rules/global.md": "auto",
                ".claude/rules/scoped.md": "scoped",
                ".claude/skills/deploy/SKILL.md": "listed",
                "docs/architecture.md": "on-demand",
            },
        )


if __name__ == "__main__":
    unittest.main()
