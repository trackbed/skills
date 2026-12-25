from __future__ import annotations

import io
import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import cast
from unittest.mock import patch

SCRIPTS_DIR = Path(__file__).resolve().parents[2] / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

from lint_skill_contracts import cli  # noqa: E402
from lint_skill_contracts import schema as schema_module  # noqa: E402
from lint_skill_contracts.catalog import render_component_catalog  # noqa: E402
from lint_skill_contracts.checks import basic  # noqa: E402
from lint_skill_contracts.checks.basic import (  # noqa: E402
    check_ordered_heading_contracts,
    check_required_file_contracts,
    check_text_contracts,
)
from lint_skill_contracts.checks.registry import run_checks  # noqa: E402
from lint_skill_contracts.checks.types import (  # noqa: E402
    CheckResult,
    LintContext,
    TextContract,
    TextContractInventory,
)
from lint_skill_contracts.io import load_json_object, load_registry  # noqa: E402
from lint_skill_contracts.readme import check_component_syncs, render_readme_component_sync  # noqa: E402
from lint_skill_contracts.registry_types import Registry  # noqa: E402


class WarningComparisonTest(unittest.TestCase):
    def report(
        self, baseline: str | None, warnings: list[str], *, failed: bool = False, options: tuple[str, ...] = ()
    ) -> str:
        """Run the linter with these warnings, and with the reviewed snapshot unless `baseline` is None."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            if baseline is not None:
                path = root / "trackbed/config/contract-warning-baseline.json"
                path.parent.mkdir(parents=True)
                path.write_text(baseline, encoding="utf-8")
            failures = ["broken contract"] if failed else []
            with (
                patch.object(sys, "argv", ["lint", "--repo-root", directory, *options]),
                patch.object(cli, "run", return_value=CheckResult(failures, warnings)),
                patch("sys.stdout", new_callable=io.StringIO) as output,
            ):
                self.assertEqual(cli.main(), int(failed))
            return output.getvalue()

    def annotations(self, output: str) -> list[str]:
        return [line.removeprefix("::warning::") for line in output.splitlines() if line.startswith("::warning::")]

    def test_lists_only_regressions_unless_asked_for_every_warning(self) -> None:
        output = self.report('["same"]', ["same", "added"])
        self.assertEqual(self.annotations(output), ["New: added"])
        self.assertIn("Run with --all-warnings to list all 2.", output)

        output = self.report('["same"]', ["same", "added"], options=("--all-warnings",))
        self.assertEqual(self.annotations(output), ["same", "added"])
        self.assertNotIn("Run with --all-warnings", output)

        output = self.report('["same"]', ["same"])
        self.assertEqual(self.annotations(output), [])
        self.assertNotIn("skill contract lint warnings:", output)
        self.assertNotIn("Run with --all-warnings", self.report("[]", ["added"]))

    def test_unchanged_and_resolved_occurrences(self) -> None:
        self.assertIn("2 unchanged", self.report('["same", "same"]', ["same", "same"]))
        self.assertIn(
            "0 new, 0 worsened, 1 unchanged, 0 improved, 1 resolved",
            self.report('["same", "same"]', ["same"]),
        )
        self.assertIn("1 resolved", self.report('["gone"]', []))

    def test_paragraph_insertions_and_deletions_preserve_unchanged_matches(self) -> None:
        def paragraph(line: int, length: int) -> str:
            return f"readme prose: long-paragraph burndown: README.md:{line} is {length} chars (warn at 500)"

        previous = [paragraph(1, 510), paragraph(3, 600)]
        output = self.report(json.dumps(previous), [paragraph(1, 600)])
        self.assertIn("0 new, 0 worsened, 1 unchanged, 0 improved, 1 resolved", output)

        inserted = [paragraph(1, 700), paragraph(3, 510), paragraph(5, 600)]
        output = self.report(json.dumps(previous), inserted)
        self.assertIn("1 new, 0 worsened, 2 unchanged, 0 improved, 0 resolved", output)

    def test_shrinking_below_threshold_with_stale_allowance_is_an_improvement(self) -> None:
        previous = ["mechanical: production code size baseline: a.py has 501 lines (at baseline 501; warn at 500)"]
        current = ["mechanical: production code size baseline can be removed: a.py has 499 lines (warn at 500)"]
        self.assertIn("0 new, 0 worsened, 0 unchanged, 1 improved", self.report(json.dumps(previous), current))

    def test_removing_top_warning_does_not_make_next_warning_new(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            readme = root / "README.md"
            readme.write_text("Longest paragraph here.\n\nStill too long.", encoding="utf-8")
            registry: Registry = {"readme_prose": {"warn_paragraph_chars": 5, "report_limit": 1}}
            result = cli.run(root, registry)
            self.assertEqual(len(result.warnings), 1)
            self.assertEqual(len(result.overflow), 1)
            path = root / "trackbed/config/contract-warning-baseline.json"
            path.parent.mkdir(parents=True)
            with (
                patch.object(cli, "load_registry", return_value=registry),
                patch.object(sys, "argv", ["lint", "--repo-root", directory]),
            ):
                with patch("sys.stdout", new_callable=io.StringIO) as stdout:
                    cli.main()
                self.assertIn("Warning comparison unavailable", stdout.getvalue())
                self.assertEqual(stdout.getvalue().count("::warning::"), 2)
                self.assertIn(f"::warning::{result.overflow[0]}", stdout.getvalue())

                path.write_text(json.dumps(result.warnings), encoding="utf-8")
                with patch("sys.stdout", new_callable=io.StringIO) as stdout:
                    cli.main()
                self.assertEqual(self.annotations(stdout.getvalue()), [f"New: {result.overflow[0]}"])

                path.write_text(json.dumps(result.warnings + result.overflow), encoding="utf-8")
                for resolved in (0, 1):
                    if resolved:
                        readme.write_text("Still too long.", encoding="utf-8")
                    with patch("sys.stdout", new_callable=io.StringIO) as stdout:
                        cli.main()
                    output = stdout.getvalue()
                    self.assertEqual(self.annotations(output), [])
                    self.assertIn(
                        f"0 new, 0 worsened, {2 - resolved} unchanged, 0 improved, {resolved} resolved", output
                    )

    def test_skipped_budget_does_not_resolve_warnings(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "README.md").write_text("Longest paragraph.\n\nStill too long.", encoding="utf-8")
            path = root / "trackbed/config/contract-warning-baseline.json"
            path.parent.mkdir(parents=True)
            path.write_text('["previous budget warning"]', encoding="utf-8")
            registry = {
                "mechanical": {"file_line_budgets": [{"name": "code", "globs": ["*.py"], "warn_lines": 0}]},
                "readme_prose": {"warn_paragraph_chars": 5, "report_limit": 1},
            }
            with (
                patch.object(cli, "load_registry", return_value=registry),
                patch.object(sys, "argv", ["lint", "--repo-root", directory]),
                patch("sys.stdout", new_callable=io.StringIO) as stdout,
            ):
                self.assertEqual(cli.main(), 1)
            output = stdout.getvalue()
            self.assertIn("::error::mechanical: file line budget", output)
            self.assertIn("Warning comparison: 2 new, 0 worsened, 0 unchanged, 0 improved\n", output)
            self.assertNotIn("resolved", output)
            self.assertEqual(output.count("::warning::"), 2)

    def test_regressions_and_improvements_are_independent(self) -> None:
        previous = [
            "mechanical: production code size baseline: a.py has 501 lines (1 line above baseline 500)",
            "mechanical: long-description burndown: b description is 600 chars (warn at 500)",
            "gone",
        ]
        current = [
            "mechanical: production code size baseline: a.py has 502 lines (2 lines above baseline 500)",
            "mechanical: long-description burndown: b description is 550 chars (warn at 500)",
            "mechanical: test code size budget: unbaselined c.py has 1001 lines (warn at 1000)",
        ]
        output = self.report(json.dumps(previous), current)
        self.assertEqual(self.annotations(output), [f"New: {current[2]}", f"Worsened (501 -> 502): {current[0]}"])
        self.assertIn("1 new, 1 worsened, 0 unchanged, 1 improved, 1 resolved", output)
        failed = self.report(json.dumps(previous), current, failed=True)
        self.assertIn("::error::broken contract", failed)
        self.assertEqual(self.annotations(failed), self.annotations(output))

    def test_unavailable_baseline_keeps_annotations_without_claiming_success(self) -> None:
        for baseline in (None, "{", "{}", "[42]"):
            with self.subTest(baseline=baseline):
                output = self.report(baseline, ["current"])
                self.assertEqual(self.annotations(output), ["current"])
                self.assertIn("Warning comparison unavailable", output)
                self.assertNotIn("0 new", output)


class RegistrySectionTest(unittest.TestCase):
    def test_bad_catalog_section_is_reported_alongside_other_failures(self) -> None:
        for value in ("wrong", None):
            with self.subTest(component_catalog=value):
                context = LintContext(
                    root=Path("/unused"),
                    registry={"component_catalog": value, "hooks_json": "wrong"},
                    schema={},
                )
                self.assertEqual(
                    run_checks(context).failures,
                    ["hooks_json must be an object", "component catalog: component_catalog must be an object"],
                )

    def test_bad_sections_report_their_names_and_leave_other_checks_running(self) -> None:
        context = LintContext(
            root=Path("/unused"),
            registry={
                "base_diff_scope": "wrong",
                "marker_implies_manifest": ["wrong"],
                "source_provenance": 1,
                "epilogue_forbidden": True,
                "hooks_json": "wrong",
                "readme_skill_sync": "wrong",
                "readme_agent_sync": ["wrong"],
                "readme_hook_sync": 1,
                "invocation_graph": ["wrong"],
            },
            schema={},
        )
        self.assertEqual(run_checks(context).failures, [f"{key} must be an object" for key in context.registry])


class HookManifestTest(unittest.TestCase):
    def test_registry_checks_nested_hooks_and_identifies_the_failing_entry(self) -> None:
        command = {"type": "command", "command": "echo ok"}
        valid = {"matcher": "Bash", "hooks": [command]}
        label = "hooks json: hooks.json PreToolUse[2]"
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            path = root / "hooks.json"
            context = LintContext(root=root, registry={"hooks_json": {"path": path.name}}, schema={})
            for entry, expected in (
                (valid, []),
                ({"hooks": [command]}, [f"{label} must define a string matcher"]),
                ({**valid, "matcher": " "}, [f"{label} must define a non-empty matcher"]),
                ({**valid, "hooks": []}, [f"{label} must define a non-empty hooks list"]),
                (
                    {**valid, "hooks": [command, {**command, "type": "unknown"}]},
                    [f"{label}.hooks[2] has unsupported type 'unknown'; expected one of ['command']"],
                ),
            ):
                with self.subTest(entry=entry):
                    manifest = {"hooks": {"PreToolUse": [valid, entry]}}
                    path.write_text(json.dumps(manifest), encoding="utf-8")
                    self.assertEqual(run_checks(context).failures, expected)


class ReadmeSkillSyncInputsTest(unittest.TestCase):
    def test_skill_defaults_from_loaded_registry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            skill = root / "trackbed/skills/sample/SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text(
                "---\nname: sample\ndescription: Sample skill\n"
                "user-invocable: true\ndisable-model-invocation: true\n---\n",
                encoding="utf-8",
            )
            readme = "start\n| `/trackbed:sample` | User | — | Sample skill |\nend\n"
            (root / "README.md").write_text(readme, encoding="utf-8")
            path = root / "registry.yaml"
            markers = {"start_marker": "start", "end_marker": "end"}
            path.write_text(json.dumps({"readme_skill_sync": markers}), encoding="utf-8")
            registry = load_registry(path)

            failures: list[str] = []
            check_component_syncs(root, registry, {}, failures)
            self.assertEqual(failures, [])
            self.assertEqual(render_readme_component_sync(root, registry), (readme, []))

    def test_null_readme_fails_the_generator_without_a_traceback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            path = root / "registry.yaml"
            path.write_text(json.dumps({"readme_skill_sync": {"readme": None}}), encoding="utf-8")
            result = subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "generate-component-reference.py"),
                    "--repo-root",
                    str(root),
                    "--registry",
                    str(path),
                    "--check",
                ],
                capture_output=True,
                text=True,
            )

        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, "")
        self.assertEqual(
            result.stdout.splitlines(),
            [
                "component reference sync failed:",
                "::error::component reference sync: readme must be a string",
            ],
        )

    def test_readme_keeps_marker_and_summary_diagnostics_in_order(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / "trackbed/skills").mkdir(parents=True)
            (root / "README.md").write_text("## Skills\n## Agents\n", encoding="utf-8")
            rendered, failures = render_readme_component_sync(
                root, {"readme_skill_sync": {"start_marker": "start", "end_marker": 1, "max_summary_chars": True}}
            )

        self.assertIsNone(rendered)
        self.assertEqual(
            failures,
            [
                "readme skill sync: max_summary_chars must be a positive integer",
                "readme skill sync: start_marker and end_marker must both be strings",
            ],
        )

    def test_agent_and_hook_defaults_are_shared_by_the_catalog(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            agent = root / "trackbed/agents/reviewer.md"
            agent.parent.mkdir(parents=True)
            agent.write_text("---\nname: reviewer\ndescription: Review changes\n---\n", encoding="utf-8")
            hooks = root / "trackbed/hooks/hooks.json"
            hooks.parent.mkdir()
            hooks.write_text('{"hooks": {}}', encoding="utf-8")
            registry: Registry = {
                "component_catalog": {},
                "readme_agent_sync": {},
                "readme_hook_sync": {},
                "readme_skill_sync": {},
            }
            (root / "trackbed/skills").mkdir()
            _, rendered, failures = render_component_catalog(root, registry, {})
            self.assertEqual(failures, [])
            assert rendered is not None
            self.assertEqual(json.loads(rendered)["agents"][0]["path"], "trackbed/agents/reviewer.md")

    def test_bad_path_settings_are_reported_by_every_reader(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / "README.md").write_text("start\nend\n", encoding="utf-8")
            (root / "hooks.json").write_text('{"hooks": {}}', encoding="utf-8")
            for name in ("skills", "agents"):
                (root / name).mkdir()
            markers = {"start_marker": "start", "end_marker": "end"}
            valid = {
                "readme_skill_sync": {**markers, "skills_dir": "skills"},
                "readme_agent_sync": {**markers, "agents_dir": "agents"},
                "readme_hook_sync": {**markers, "hooks_json": "hooks.json"},
            }
            for kind, field in (("skill", "skills_dir"), ("agent", "agents_dir"), ("hook", "hooks_json")):
                key = f"readme_{kind}_sync"
                for bad in (42, None, ["path"]):
                    with self.subTest(field=field, bad=bad):
                        registry = cast(Registry, {**valid, key: {**valid[key], field: bad}})
                        expected = [f"readme {kind} sync: {field} must be a string"]
                        failures: list[str] = []
                        check_component_syncs(root, registry, {}, failures)
                        self.assertEqual(failures, expected)
                        self.assertEqual(render_readme_component_sync(root, registry), (None, expected))
                        catalog = render_component_catalog(root, {**registry, "component_catalog": {}}, {})
                        self.assertEqual(catalog[1:], (None, expected))

                registry = cast(Registry, {key: {**valid[key], "readme": ["README.md"]}})
                failures = []
                check_component_syncs(root, registry, {}, failures)
                self.assertEqual(failures, [f"readme {kind} sync: readme must be a string"])
                self.assertEqual(
                    render_readme_component_sync(root, registry),
                    (None, ["component reference sync: readme must be a string"]),
                )

            for names in (42, "trackbed:sample", [["trackbed:sample"]]):
                with self.subTest(allow_readme_only_skills=names):
                    skill_config = {**valid["readme_skill_sync"], "allow_readme_only_skills": names}
                    failures = []
                    check_component_syncs(root, {"readme_skill_sync": skill_config}, {}, failures)
                    self.assertEqual(
                        failures, ["readme skill sync: allow_readme_only_skills must be an array of strings"]
                    )

    def test_hook_sync_rejects_a_non_string_plugin_root(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / "README.md").write_text("", encoding="utf-8")
            (root / "hooks.json").write_text('{"hooks": {}}', encoding="utf-8")
            config = {"hooks_json": "hooks.json", "plugin_root": []}
            rendered, failures = render_readme_component_sync(root, {"readme_hook_sync": config})
            self.assertIsNone(rendered)
            self.assertEqual(failures, ["readme hook sync: plugin_root must be a string"])

    def test_catalog_keeps_missing_skill_config_diagnostic(self) -> None:
        path, rendered, failures = render_component_catalog(
            Path("/unused"),
            {
                "component_catalog": {"path": "catalog.json"},
                "readme_skill_sync": [],
                "readme_agent_sync": {},
                "readme_hook_sync": {},
            },
            {},
        )

        self.assertEqual(path, "catalog.json")
        self.assertIsNone(rendered)
        self.assertEqual(
            failures,
            [
                "component catalog: catalog.json is generated from README sync metadata; "
                "registry is missing readme_skill_sync"
            ],
        )


class ValidatedTextContractTest(unittest.TestCase):
    def test_normalized_records_detach_paths_and_inventory_from_raw_input(self) -> None:
        paths = ["a.md", "a.md"]
        inventory = {"glob": "*.md", "marker": "marker"}
        failures: list[str] = []
        records = list(
            basic._normalize_text_contracts(
                {
                    "text_contracts": [
                        {
                            "name": "copies",
                            "extract_regex": "value: (.*)",
                            "paths": paths,
                            "normalizer": "linewise",
                            "inventory": inventory,
                        }
                    ]
                },
                failures,
            )
        )
        paths.append("b.md")
        inventory["marker"] = "changed"
        self.assertEqual(failures, [])
        self.assertEqual(
            records,
            [
                TextContract(
                    label="copies",
                    extract_regex="value: (.*)",
                    paths=("a.md", "a.md"),
                    normalizer="linewise",
                    inventory=TextContractInventory(glob="*.md", marker="marker"),
                )
            ],
        )
        with self.assertRaises(FrozenInstanceError):
            records[0].label = "changed"  # type: ignore[misc]
        parsed = records[0].inventory
        assert parsed is not None
        with self.assertRaises(FrozenInstanceError):
            parsed.marker = "changed"  # type: ignore[misc]

    def test_partial_paths_execute_before_next_group_diagnostics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / "a.md").write_text("value: one", encoding="utf-8")
            (root / "b.md").write_text("value: two", encoding="utf-8")
            context = basic.LintContext(
                root=root,
                registry={
                    "text_contracts": [
                        {
                            "extract_regex": "value: (.*)",
                            "paths": [1, "a.md", "", "b.md"],
                            "inventory": {"glob": "", "marker": ""},
                        },
                        {"name": "last"},
                    ]
                },
                schema={},
            )
            self.assertEqual(
                basic.check_text_contracts(context).failures,
                [
                    "text_contracts[0]: entry missing required string key 'name'",
                    "text_contracts[0]: 'paths' entries must be strings",
                    "text_contracts[0]: 'paths' entries must be non-empty strings",
                    "text_contracts[0]: inventory glob must be a non-empty string",
                    "text_contracts[0]: b.md:1 differs from a.md:1; expected 'one', got 'two'",
                    "last: entry missing required string key 'extract_regex'",
                    "last: entry missing required list key 'paths'",
                ],
            )

    def test_text_contract_reports_only_the_first_inventory_validation_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / "a.md").write_text("value: one", encoding="utf-8")
            cases: list[tuple[object, list[str]]] = [
                (None, []),
                ([], ["copies: inventory must be an object"]),
                ({}, ["copies: inventory glob must be a non-empty string"]),
                ({"glob": 1, "marker": ""}, ["copies: inventory glob must be a non-empty string"]),
                ({"glob": "*.md"}, ["copies: inventory marker must be a non-empty string"]),
                ({"glob": "*.md", "marker": []}, ["copies: inventory marker must be a non-empty string"]),
            ]
            for inventory, failures in cases:
                with self.subTest(inventory=inventory):
                    context = basic.LintContext(
                        root=root,
                        registry={
                            "text_contracts": [
                                {
                                    "name": "copies",
                                    "extract_regex": r"value: (\w+)",
                                    "paths": ["a.md", "a.md"],
                                    "inventory": inventory,
                                }
                            ]
                        },
                        schema={},
                    )
                    self.assertEqual(basic.check_text_contracts(context).failures, failures)

    def test_non_string_and_unknown_normalizers_keep_default_behavior(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / "a.md").write_text("one   two", encoding="utf-8")
            (root / "b.md").write_text("one two", encoding="utf-8")
            normalizers: list[object] = [None, False, 1, [], {}, "unknown"]
            for normalizer in normalizers:
                with self.subTest(normalizer=normalizer):
                    context = basic.LintContext(
                        root=root,
                        registry={
                            "text_contracts": [
                                {
                                    "name": "copies",
                                    "extract_regex": "(.+)",
                                    "paths": ["a.md", "b.md"],
                                    "normalizer": normalizer,
                                }
                            ]
                        },
                        schema={},
                    )
                    self.assertEqual(basic.check_text_contracts(context).failures, [])

    def test_non_list_groups_and_empty_valid_path_set_keep_diagnostics(self) -> None:
        context = basic.LintContext(root=Path("/unused"), registry={"text_contracts": {}}, schema={})
        self.assertEqual(
            basic.check_text_contracts(context).failures, ["text_contracts: registry entry must be a list"]
        )
        context.registry["text_contracts"] = [
            {
                "name": "empty",
                "extract_regex": "x",
                "paths": [None, ""],
                "inventory": [],
            }
        ]
        self.assertEqual(
            basic.check_text_contracts(context).failures,
            [
                "empty: 'paths' entries must be strings",
                "empty: 'paths' entries must be non-empty strings",
                "empty: inventory must be an object",
            ],
        )


class TextContractInventoryReadsTest(unittest.TestCase):
    def test_overlapping_inventories_share_reads_and_keep_ordered_failures(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir).resolve()
            (root / "a.md").write_text("marker marker\nvalue: one\n", encoding="utf-8")
            (root / "b.md").write_text("marker\nvalue: two\n", encoding="utf-8")
            group = {
                "extract_regex": r"value: (\w+)",
                "paths": ["a.md", "a.md", "missing.md"],
                "inventory": {"glob": "*.md", "marker": "marker"},
            }
            context = basic.LintContext(
                root=root,
                registry={
                    "text_contracts": [
                        {"name": "first", **group},
                        "malformed",
                        {"name": "bad", **group, "inventory": {"glob": "*.md", "marker": ""}},
                        {"name": "second", **group, "paths": ["a.md", "b.md"]},
                        {
                            "name": "overlap",
                            **group,
                            "paths": ["./a.md"],
                            "inventory": {"glob": "a*.md", "marker": "value:"},
                        },
                    ]
                },
                schema={},
            )
            with (
                patch.object(basic, "read_text", wraps=basic.read_text) as reads,
                patch.object(basic, "skill_paths", wraps=basic.skill_paths) as discoveries,
            ):
                result = basic.check_text_contracts(context)

            self.assertEqual(
                result.failures,
                [
                    "first: registered inventory contains duplicate paths",
                    "first: a.md contains 2 inventory markers; expected exactly 1",
                    "first: discovered unregistered contract copy: b.md",
                    "first: registered contract copy is not discoverable: missing.md",
                    "first: registered inventory count 3 does not equal discovered count 2",
                    "first: registered path is missing: missing.md",
                    "text_contracts[1]: entry must be an object",
                    "bad: inventory marker must be a non-empty string",
                    "bad: registered path is missing: missing.md",
                    "second: a.md contains 2 inventory markers; expected exactly 1",
                    "second: b.md:2 differs from a.md:2; expected 'one', got 'two'",
                    "overlap: discovered unregistered contract copy: a.md",
                    "overlap: registered contract copy is not discoverable: ./a.md",
                ],
            )
            self.assertEqual(result.warnings, [])
            self.assertEqual(discoveries.call_count, 2)
            self.assertCountEqual([call.args[0] for call in reads.call_args_list], [root / "a.md", root / "b.md"])

    def test_repeated_invocations_reread_content_and_rediscover_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir).resolve()
            path = root / "a.md"
            path.write_text("marker\nvalue: one\n", encoding="utf-8")
            context = basic.LintContext(
                root=root,
                registry={
                    "text_contracts": [
                        {
                            "name": "copies",
                            "extract_regex": r"value: (\w+)",
                            "paths": ["a.md"],
                            "inventory": {"glob": "*.md", "marker": "marker"},
                        }
                    ]
                },
                schema={},
            )
            self.assertEqual(basic.check_text_contracts(context).failures, [])
            path.write_text("marker marker\nvalue: one\n", encoding="utf-8")
            self.assertEqual(
                basic.check_text_contracts(context).failures,
                ["copies: a.md contains 2 inventory markers; expected exactly 1"],
            )
            path.write_text("no contract\n", encoding="utf-8")
            (root / "b.md").write_text("marker\nvalue: two\n", encoding="utf-8")
            self.assertEqual(
                basic.check_text_contracts(context).failures,
                [
                    "copies: discovered unregistered contract copy: b.md",
                    "copies: registered contract copy is not discoverable: a.md",
                    "copies: no registered contract match in a.md",
                ],
            )


class SiwIssueCreatorContractTest(unittest.TestCase):
    def test_every_registered_creator_must_name_the_helper_and_publication_reference(self) -> None:
        repo_root = SCRIPTS_DIR.parents[1]
        registry = json.loads((SCRIPTS_DIR / "synced-contracts.yaml").read_text(encoding="utf-8"))
        contracts = {contract["name"]: contract for contract in registry["text_contracts"]}
        triad = contracts["siw-issue-state-triad"]
        reservation = contracts["siw-issue-creator-reservation-helper"]
        entry_points = {str(Path(*Path(path).parts[:3]) / "SKILL.md") for path in triad["paths"]}
        self.assertCountEqual(reservation["paths"], entry_points)

        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            context = LintContext(root=root, registry={"text_contracts": [reservation]}, schema={})
            required_paths = (
                "${CLAUDE_PLUGIN_ROOT}/scripts/siw-issue-reservation.sh",
                "${CLAUDE_PLUGIN_ROOT}/shared/siw/references/issue-publication.md",
            )
            original_texts = {}
            for relative_path in reservation["paths"]:
                source = (repo_root / relative_path).read_text(encoding="utf-8")
                destination = root / relative_path
                destination.parent.mkdir(parents=True)
                destination.write_text(source, encoding="utf-8")
                original_texts[relative_path] = source

            self.assertEqual(check_text_contracts(context).failures, [])
            for relative_path, source in original_texts.items():
                destination = root / relative_path
                for required_path in required_paths:
                    with self.subTest(skill=relative_path, missing=required_path):
                        destination.write_text(source.replace(required_path, ""), encoding="utf-8")
                        self.assertIn(
                            f"siw-issue-creator-reservation-helper: no registered contract match in {relative_path}",
                            check_text_contracts(context).failures,
                        )
                destination.write_text(source, encoding="utf-8")


class MalformedRegistryShapeTest(unittest.TestCase):
    def test_text_contracts_reports_malformed_entries_without_crashing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            context = LintContext(
                root=Path(tmp_dir),
                registry={
                    "text_contracts": [
                        "not-an-object",
                        {"extract_regex": "x"},
                        {"name": "missing-fields"},
                        {"name": "bad-paths", "extract_regex": "x", "paths": "not-a-list"},
                        {"name": "bad-path-entry", "extract_regex": "x", "paths": [1, "ok.md"]},
                        {"name": "empty-path-entry", "extract_regex": "x", "paths": [""]},
                    ]
                },
                schema={},
            )

            result = check_text_contracts(context)

        self.assertEqual(
            result.failures,
            [
                "text_contracts[0]: entry must be an object",
                "text_contracts[1]: entry missing required string key 'name'",
                "text_contracts[1]: entry missing required list key 'paths'",
                "missing-fields: entry missing required string key 'extract_regex'",
                "missing-fields: entry missing required list key 'paths'",
                "bad-paths: entry missing required list key 'paths'",
                "bad-path-entry: 'paths' entries must be strings",
                "bad-path-entry: registered path is missing: ok.md",
                "empty-path-entry: 'paths' entries must be non-empty strings",
            ],
        )

    def test_ordered_heading_contracts_reports_malformed_entries_without_crashing(self) -> None:
        context = LintContext(
            root=Path("/tmp/repo"),
            registry={
                "ordered_heading_contracts": [
                    {"name": "toc"},
                    {"name": "toc2", "headings": "nope", "paths": ["a.md"]},
                ]
            },
            schema={},
        )

        result = check_ordered_heading_contracts(context)

        self.assertEqual(
            result.failures,
            [
                "toc: entry missing required list key 'headings'",
                "toc: entry missing required list key 'paths'",
                "toc2: entry missing required list key 'headings'",
            ],
        )

    def test_required_file_contracts_reports_malformed_entries_without_crashing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            (root / "c.md").write_text("hello world", encoding="utf-8")
            context = LintContext(
                root=root,
                registry={
                    "required_file_contracts": [
                        {"path": "a.md"},
                        {
                            "name": "c",
                            "path": "c.md",
                            "frontmatter": "nope",
                            "contains": [1, "ok-missing-text"],
                        },
                    ]
                },
                schema={},
            )

            result = check_required_file_contracts(context)

        self.assertEqual(
            result.failures,
            [
                "required_file_contracts[0]: entry missing required string key 'name'",
                "required_file_contracts[0]: registered path is missing: a.md",
                "c: 'frontmatter' contract must be an object",
                "c: 'contains' entries must be strings",
                "c: c.md is missing required text 'ok-missing-text'",
            ],
        )


class JsonObjectLoaderTest(unittest.TestCase):
    def test_linter_entry_point_rejects_a_non_object_registry(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            script = str(SCRIPTS_DIR / "lint-skill-contracts.py")
            path = Path(tmp_dir) / "registry.yaml"
            path.write_text("[]", encoding="utf-8")
            with (
                patch.object(sys, "path", sys.path.copy()),
                patch.object(sys, "argv", [script, "--registry", str(path)]),
                self.assertRaisesRegex(SystemExit, r"registry must be a JSON object; received array\."),
            ):
                runpy.run_path(script, run_name="__main__")

            result = subprocess.run(
                [sys.executable, "-I", script, "--registry", str(path)],
                cwd=tmp_dir,
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 1, result.stderr)
            self.assertIn("registry must be a JSON object; received array.", result.stderr)

    def test_unreadable_file_raises_systemexit_with_path_context(self) -> None:
        path = Path("config/registry.yaml")
        with patch.object(Path, "read_text", side_effect=PermissionError("permission denied")):
            with self.assertRaises(SystemExit) as ctx:
                load_json_object(path, "registry")

        message = str(ctx.exception)
        self.assertIn(str(path), message)
        self.assertIn("cannot read registry", message)
        self.assertIn("permission denied", message)


class DefaultContractSchemaTest(unittest.TestCase):
    def test_unreadable_default_schema_reports_error_without_crashing(self) -> None:
        original_path = schema_module.DEFAULT_CONTRACT_SCHEMA_PATH
        with tempfile.TemporaryDirectory() as tmp_dir:
            missing_path = Path(tmp_dir) / "missing-schema.json"
            schema_module.DEFAULT_CONTRACT_SCHEMA_PATH = missing_path
            try:
                schema, error = schema_module._load_default_contract_schema_with_error()
            finally:
                schema_module.DEFAULT_CONTRACT_SCHEMA_PATH = original_path

        self.assertEqual(schema, {})
        assert error is not None
        self.assertIn(str(missing_path), error)
        self.assertIn("cannot read", error)

    def test_non_object_default_schema_reports_error(self) -> None:
        original_path = schema_module.DEFAULT_CONTRACT_SCHEMA_PATH
        with tempfile.TemporaryDirectory() as tmp_dir:
            array_path = Path(tmp_dir) / "schema.json"
            array_path.write_text("[]", encoding="utf-8")
            schema_module.DEFAULT_CONTRACT_SCHEMA_PATH = array_path
            try:
                schema, error = schema_module._load_default_contract_schema_with_error()
            finally:
                schema_module.DEFAULT_CONTRACT_SCHEMA_PATH = original_path

        self.assertEqual(schema, {})
        self.assertIn("must be a JSON object", error or "")

    def test_load_contract_schema_surfaces_default_schema_error_on_fallback(self) -> None:
        original_error = schema_module.DEFAULT_CONTRACT_SCHEMA_ERROR
        schema_module.DEFAULT_CONTRACT_SCHEMA_ERROR = "default contract schema: sentinel failure"
        try:
            failures: list[str] = []
            schema = schema_module.load_contract_schema(
                Path("/tmp/repo"),
                {"contract_schema": "does-not-exist.json"},
                failures,
            )
        finally:
            schema_module.DEFAULT_CONTRACT_SCHEMA_ERROR = original_error

        self.assertEqual(schema, schema_module.DEFAULT_CONTRACT_SCHEMA)
        self.assertTrue(any("cannot read" in failure for failure in failures))
        self.assertIn("default contract schema: sentinel failure", failures)
