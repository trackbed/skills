from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

if __package__:
    from .script_loader import load_script
else:
    from script_loader import load_script

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "generate-protected-artifacts.py"
generator = load_script("generate_protected_artifacts", SCRIPT)


class GenerateProtectedArtifactsTest(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.catalog = self.root / generator.CATALOG
        self.output = self.root / "hooks/confirm-review-artifacts.txt"
        self.catalog.parent.mkdir(parents=True)
        self.output.parent.mkdir()

    def run_generator(self, command: str) -> tuple[int, str]:
        stderr = io.StringIO()
        with redirect_stdout(io.StringIO()), redirect_stderr(stderr):
            status = generator.main([command], plugin_root=self.root)
        return status, stderr.getvalue()

    def test_catalog_edit_fails_check_until_regenerated(self) -> None:
        artifacts: list[dict[str, object]] = [
            {"id": "plan", "path": "PR_PLAN_*.md", "producer": "plan", "protect_basename": True},
            {"id": "visual", "path": "siw/PLAN.html", "producer": "plan", "protect_basename": True},
            {"id": "cache", "path": "cache/", "producer": "plan"},
        ]
        self.catalog.write_text(json.dumps({"artifacts": artifacts}), encoding="utf-8")
        status, stderr = self.run_generator("--check")
        self.assertEqual(status, 1, stderr)
        self.assertFalse(self.output.exists())

        status, stderr = self.run_generator("--write")
        self.assertEqual(status, 0, stderr)
        original = self.output.read_bytes()
        self.assertEqual(self.patterns(), ["PR_PLAN_*.md", "PLAN.html"])

        artifacts[1]["path"] = "siw/UPDATED_PLAN.html"
        self.catalog.write_text(json.dumps({"artifacts": artifacts}), encoding="utf-8")
        status, stderr = self.run_generator("--check")
        self.assertEqual(status, 1, stderr)
        self.assertIn("out of sync", stderr)
        self.assertEqual(self.output.read_bytes(), original)

        status, stderr = self.run_generator("--write")
        self.assertEqual(status, 0, stderr)
        self.assertEqual(self.patterns(), ["PR_PLAN_*.md", "UPDATED_PLAN.html"])
        status, stderr = self.run_generator("--check")
        self.assertEqual(status, 0, stderr)

    def patterns(self) -> list[str]:
        return [
            line for line in self.output.read_text(encoding="utf-8").splitlines() if line and not line.startswith("#")
        ]
