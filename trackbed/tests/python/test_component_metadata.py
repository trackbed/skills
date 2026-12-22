from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import cast

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from lint_skill_contracts.checks.invocation_graph import check_invocation_graph, skill_inventory
from lint_skill_contracts.checks.mechanical import check_agent_frontmatter, check_mechanical
from lint_skill_contracts.checks.routing_distinctness import check_routing_distinctness
from lint_skill_contracts.checks.types import LintContext
from lint_skill_contracts.frontmatter import (
    frontmatter_block,
    frontmatter_string_value,
    frontmatter_type_errors,
    frontmatter_values,
)
from lint_skill_contracts.readme import load_agent_references, load_skill_references
from lint_skill_contracts.registry_types import Registry

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "component-scalars.json"
SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
MANIFEST_SPEC = importlib.util.spec_from_file_location(
    "generate_frontmatter_manifest", SCRIPTS / "generate-frontmatter-manifest.py"
)
assert MANIFEST_SPEC is not None
assert MANIFEST_SPEC.loader is not None
generate_frontmatter_manifest = importlib.util.module_from_spec(MANIFEST_SPEC)
sys.modules[MANIFEST_SPEC.name] = generate_frontmatter_manifest
MANIFEST_SPEC.loader.exec_module(generate_frontmatter_manifest)


def run_manifest_generator(*args: str) -> tuple[int, str]:
    stdout = io.StringIO()
    with redirect_stdout(stdout):
        code = generate_frontmatter_manifest.main(list(args))
    return code, stdout.getvalue()


class ComponentMetadataTest(unittest.TestCase):
    def test_registry_negative_forms_return_diagnostics(self):
        for section, check, fields in [
            (
                "mechanical",
                check_mechanical,
                [
                    "max_skill_lines",
                    "warn_skill_lines",
                    "skill_line_report_limit",
                    "max_description_chars",
                    "warn_description_chars",
                    "skill_description_report_limit",
                    "allow_line_count_over",
                    "required_frontmatter",
                    "skill_glob",
                    "agent_glob",
                ],
            ),
            ("routing_distinctness", check_routing_distinctness, ["pair_report_limit", "stopwords", "skill_glob"]),
        ]:
            for bad in [False, 3, [], "invalid"]:
                result = check(LintContext(Path("/unused"), cast(Registry, {section: bad}), {}))
                self.assertTrue(result.failures, (section, bad))
            for field in fields:
                for bad in [None, True, {}, 1.5]:
                    with self.subTest(section=section, field=field, bad=bad):
                        result = check(LintContext(Path("/unused"), cast(Registry, {section: {field: bad}}), {}))
                        self.assertTrue(any(field in failure for failure in result.failures), result.failures)

    def test_agent_schema_preserves_inherit_and_tool_forms(self):
        for tools in ["Read, Grep", "[Read, Grep]", "\n  - Read\n  - Grep"]:
            text = (
                "---\nname: reviewer\nmodel: inherit\ncolor: blue\ndescription: Reviews code\n"
                f"capabilities: []\ntools: {tools}\nomitClaudeMd: true\n---\n"
            )
            self.assertEqual(frontmatter_type_errors(frontmatter_values(text), component="agent"), [])
        for field in [
            "name",
            "description",
            "model",
            "color",
            "tools",
            "disallowedTools",
            "capabilities",
            "omitClaudeMd",
        ]:
            errors = frontmatter_type_errors(
                frontmatter_values(f"---\n{field}:\n  bad: value\n---\n"), component="agent"
            )
            self.assertIn(field, [key for key, _ in errors])

    def test_array_fields_reject_a_literal_scalar_that_looks_like_a_list(self):
        self.assertIn(
            ("capabilities", "an array of strings"),
            frontmatter_type_errors(frontmatter_values("---\ncapabilities: |\n  []\n---\n"), component="agent"),
        )

    def test_shared_valid_agent_forms(self):
        fixtures = json.loads(FIXTURES.with_name("agent-metadata.json").read_text())
        for case in fixtures:
            with self.subTest(case=case["name"]):
                text = "---\n" + case["frontmatter"] + "\n---\n"
                self.assertEqual(frontmatter_type_errors(frontmatter_values(text), component="agent"), [])

    def test_decoded_identity_invocation_and_argument_consumers(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for style in ("|-", ">-"):
                agent = root / "agents/example.md"
                agent.parent.mkdir(exist_ok=True)
                agent.write_text(
                    f"---\nname: {style}\n  example\ndescription: Reviews\nmodel: inherit\ncolor: blue\n---\n"
                )
                result = check_agent_frontmatter(LintContext(root, {"mechanical": {"agent_glob": "agents/*.md"}}, {}))
                self.assertEqual(result.failures, [])
            child = root / "skills/target/SKILL.md"
            child.parent.mkdir(parents=True)
            child.write_text(
                "---\nname: |-\n  target\ndescription: Target\n"
                "disable-model-invocation: |-\n  true\nuser-invocable: |-\n  false\n---\n"
            )
            parent = root / "skills/parent/SKILL.md"
            parent.parent.mkdir(parents=True)
            parent.write_text(
                "---\nname: parent\ndescription: Parent\nuser-invocable: true\n"
                'argument-hint: |-\n  "literal"\n---\nInvoke `trackbed:target`.\n'
            )
            failures: list[str] = []
            inventory, _ = skill_inventory(root, "skills/*/SKILL.md", failures)
            self.assertEqual(failures, [])
            self.assertTrue(inventory["trackbed:target"].model_disabled)
            self.assertFalse(inventory["trackbed:target"].user_invocable)
            context = LintContext(
                root, {"invocation_graph": {"skill_glob": "skills/*/SKILL.md", "scan_globs": ["skills/**/*.md"]}}, {}
            )
            self.assertTrue(
                any(
                    "sets disable-model-invocation: true" in failure
                    for failure in check_invocation_graph(context).failures
                )
            )
            self.assertEqual(load_skill_references(root, "skills", [])["trackbed:parent"].arguments, '"literal"')

    def test_block_scalar_consumers(self):
        for case in json.loads(FIXTURES.read_text()):
            with self.subTest(case=case["name"]), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                text = (
                    "---\nname: example\nuser-invocable: true\ndisable-model-invocation: false\ndescription: "
                    + case["source"]
                    + "\n---\n"
                )
                self.assertEqual(frontmatter_string_value(frontmatter_values(text), "description"), case["expected"])
                self.assertEqual(frontmatter_type_errors(frontmatter_values(text)), [])
                (root / "skills/example").mkdir(parents=True)
                (root / "skills/example/SKILL.md").write_text(text)
                (root / "agents").mkdir()
                (root / "agents/example.md").write_text(text)
                failures: list[str] = []
                skill = load_skill_references(root, "skills", failures)["trackbed:example"]
                agent = load_agent_references(root, "agents", failures)["trackbed:example"]
                self.assertEqual(failures, [])
                self.assertEqual(skill.description, case["expected"])
                self.assertEqual(agent.description, case["expected"])


class FrontmatterManifestTest(unittest.TestCase):
    def test_values_follow_the_converter_yaml_reading(self):
        text = (
            "---\n"
            'name: "Quoted: name"\n'
            "description: [draft]\n"
            "argument-hint: [path] [--base <branch>]\n"
            "user-invocable: true\n"
            "disable-model-invocation: |-\n  false\n"
            "attempts: 3\nratio: -2.5\nversion: +1\nempty:\nfallback: ~\n"
            "tags: [alpha, 'beta:two', false, 2, .5, !!str 1, &anchor codex, [nested], {key: value}]\n"
            "alias: [codex, *anchor]\n"
            "allowed-tools:\n  - Read\n  - Edit(src/**)\n  - 12\n  - key: value\n"
            "examples:\n  - name: Capture\n    description: one\n\n  - name: Replay\n    description: two\n"
            "metadata:\n  owner: platform\n"
            'summary: "first\n  second\n\n  third"\n'
            "---\nBody\n"
        )
        self.assertEqual(
            frontmatter_values(text),
            {
                "name": "Quoted: name",
                "description": "[draft]",
                "argument-hint": "[path] [--base <branch>]",
                "user-invocable": True,
                "disable-model-invocation": "false",
                "attempts": 3,
                "ratio": -2.5,
                "version": "+1",
                "empty": None,
                "fallback": None,
                "tags": ["alpha", "beta:two", False, 2, 0.5, "1", "codex", ["nested"], {"key": "value"}],
                "alias": "[codex, *anchor]",
                "allowed-tools": ["Read", "Edit(src/**)", 12, "key: value"],
                "examples": [{}, {}],
                "metadata": None,
                "summary": "first second\nthird",
            },
        )

    def test_values_decode_the_shared_scalar_fixtures(self):
        for case in json.loads(FIXTURES.read_text()):
            with self.subTest(case=case["name"]):
                values = frontmatter_values("---\ndescription: " + case["source"] + "\n---\n")
                self.assertEqual(values["description"], case["expected"])

    def test_block_preserves_text_between_converter_delimiters(self):
        self.assertEqual(frontmatter_block("---\nname: a\nmodel: b\n---\nBody\n---\n"), "name: a\nmodel: b")
        self.assertEqual(frontmatter_block("\ufeff--- \r\nname: a\u2028b\r\n--- \r\n"), "name: a\u2028b")
        for text in ["Body", "---\nname: a\n"]:
            self.assertIsNone(frontmatter_block(text))

    def test_generator_writes_checks_and_prints_manifest_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill = root / "skills/demo/SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text("---\nname: demo\ndescription: Demo\n---\nBody\n")
            (root / "skills/demo/references").mkdir()
            (root / "skills/demo/references/notes.md").write_text("---\nname: notes\n---\n")
            (root / "agents").mkdir()
            (root / "agents/reviewer.md").write_text("Reviews without frontmatter.\n")

            code, output = run_manifest_generator("--plugin-root", str(root))
            self.assertEqual(code, 1)
            self.assertIn("--write to sync", output)
            self.assertEqual(run_manifest_generator("--plugin-root", str(root), "--write")[0], 0)
            self.assertEqual(run_manifest_generator("--plugin-root", str(root))[0], 0)

            manifest = json.loads((root / "docs/frontmatter-manifest.json").read_text())
            self.assertEqual(manifest["generated_by"], "trackbed/scripts/generate-frontmatter-manifest.py")
            self.assertEqual(list(manifest["components"]), ["agents/reviewer.md", "skills/demo/SKILL.md"])
            self.assertEqual(
                manifest["components"]["skills/demo/SKILL.md"],
                {
                    "frontmatter_sha256": hashlib.sha256(b"name: demo\ndescription: Demo").hexdigest(),
                    "frontmatter": {"name": "demo", "description": "Demo"},
                },
            )
            self.assertEqual(
                manifest["components"]["agents/reviewer.md"],
                {"frontmatter_sha256": hashlib.sha256(b"").hexdigest(), "frontmatter": {}},
            )

            skill.write_text("---\nname: demo\ndescription: Edited\n---\nBody\n")
            self.assertEqual(run_manifest_generator("--plugin-root", str(root))[0], 1)
            code, output = run_manifest_generator("--plugin-root", str(root), "--stdout", "skills/demo/SKILL.md")
            self.assertEqual(code, 0)
            printed = json.loads(output)["components"]
            self.assertEqual(list(printed), ["skills/demo/SKILL.md"])
            self.assertEqual(printed["skills/demo/SKILL.md"]["frontmatter"]["description"], "Edited")

    def test_generator_rejects_files_outside_stdout_mode(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            generate_frontmatter_manifest.main(["--write", "skills/demo/SKILL.md"])

    def test_committed_manifest_is_in_sync(self):
        code, output = run_manifest_generator()
        self.assertEqual(code, 0, output)
