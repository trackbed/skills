"""Exercise the private collection lifecycle without starting any investigations."""

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

if __package__:
    from .script_loader import load_script
else:
    from script_loader import load_script

SKILL = Path(__file__).resolve().parents[2] / "skills" / "product:investigation-prompts"
collection = load_script("investigation_prompts", SKILL / "scripts" / "collection.py")


class CollectionTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = json.loads((SKILL / "references/example.json").read_text())
        self.first = self.root / "pilot-r1.json"
        self.second = self.root / "pilot-r2.json"

    def run_cli(self, path: Path, *args: str) -> None:
        path.write_text(json.dumps(self.data))
        with patch.object(sys, "argv", ["collection.py", str(path), *args]), contextlib.redirect_stdout(io.StringIO()):
            collection.main()

    def reject(self, path: Path, message: str, *args: str) -> None:
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors), self.assertRaises(SystemExit) as result:
            self.run_cli(path, *args)
        self.assertEqual(result.exception.code, 2)
        self.assertIn(message, errors.getvalue())

    def test_merge_duplicate_keep_reverse_check_reorder_and_export(self) -> None:
        a, b = self.data["prompts"]
        duplicate = dict(a, id=3, title="Availability promise", demo="Switch cards and verify the pickup claim.")
        self.data["prompts"].append(duplicate)
        self.run_cli(self.first, "--count", "3")
        self.assertFalse(self.first.with_suffix(".zip").exists())
        self.data.update(prompts=[b, a], retired=[3], changes="Merged 003 into 001. Retain reverse trace 002.")
        for item in (a, b):
            item.update(minutes=720, phases=[60, 300, 120, 90, 150])
        args = ("--count", "2", "--deep", "--previous", str(self.first))
        self.run_cli(self.second, *args)
        self.run_cli(self.second, *args, "--check", "--zip")
        folder = self.second.with_suffix("")
        index = (folder / "pilot-r2.md").read_text()
        self.assertLess(index.index("(002.md)"), index.index("(001.md)"))
        self.assertNotIn("(003.md)", index)
        self.assertIn("24.00 planned agent-hours", index)
        self.assertIn("Retired IDs — 003", index)
        self.assertIn("shared observation once", index)
        self.assertTrue((self.root / "pilot-r1/003.md").exists())
        with ZipFile(self.second.with_suffix(".zip")) as archive:
            self.assertCountEqual(archive.namelist(), ["pilot-r2.md", "001.md", "002.md"])
            for name in archive.namelist():
                self.assertEqual(archive.read(name), (folder / name).read_bytes())
        for item in (a, b):
            body = (folder / f"{item['id']:03d}.md").read_text()
            for field in ("question", "context", "baseline", "permissions"):
                self.assertIn(self.data[field], body)
            for field in collection.DETAIL.split():
                if field != "priority":
                    self.assertIn(item[field], body)
            for text in (
                "no change or insufficient evidence",
                "Never require a defect",
                "Conductor Artifact",
                "offline HTML",
            ):
                self.assertIn(text, body)
        self.data["prompts"].append(duplicate)
        self.data["retired"] = []
        self.reject(self.root / "pilot-r3.json", "preserve retired", "--previous", str(self.second))

    def test_prompts_open_with_the_sustain_command_of_their_host(self) -> None:
        a, b = self.data["prompts"]
        a.update(minutes=720, phases=[60, 300, 120, 90, 150])
        b.update(minutes=90, phases=[10, 30, 20, 10, 20])
        cases = {
            "claude": (
                "/trackbed:workflow-sustain-work 12h\n\n# 001",
                "/trackbed:workflow-sustain-work 1h30m\n\n# 002",
            ),
            "codex": ("$trackbed:workflow:sustain-work 12h\n\n# 001", "$trackbed:workflow:sustain-work 1h30m\n\n# 002"),
            "none": ("# 001", "# 002"),
        }
        for revision, (agent, expected) in enumerate(cases.items(), 1):
            with self.subTest(agent=agent):
                self.data["agent"] = agent
                draft = self.root / f"host-r{revision}.json"
                self.run_cli(draft)
                for name, start in zip(("001.md", "002.md"), expected, strict=True):
                    self.assertTrue((draft.with_suffix("") / name).read_text().startswith(start))
        b.update(minutes=5, phases=[1, 1, 1, 1, 1])
        self.data["agent"] = "claude"
        self.reject(self.first, "10 to 1440")
        self.data["agent"] = "gemini"
        self.reject(self.first, "agent must be")

    def test_deep_builds_need_an_agent_but_older_collections_still_check(self) -> None:
        for item in self.data["prompts"]:
            item.update(minutes=720, phases=[60, 300, 120, 90, 150])
        del self.data["agent"]
        self.reject(self.first, "needs an agent", "--deep")
        self.assertFalse(self.first.with_suffix("").exists())
        self.run_cli(self.first)
        self.run_cli(self.first, "--deep", "--check", "--zip")

    def test_invalid_inputs_never_create_output(self) -> None:
        self.reject(self.first, "count mismatch", "--count", "3")
        self.reject(self.first, "phase budgets", "--deep")
        self.reject(self.root / "bad name.json", "regular draft")
        a, b = self.data["prompts"]
        for key, value, error in [
            ("id", 1, "duplicate"),
            ("id", "../junk", "integer"),
            ("minutes", 61, "phase budgets"),
            ("phases", [0, 25, 10, 10, 15], "integer"),
            ("demo", a["demo"], "tailor"),
            ("fallback", " ", "missing text"),
            ("round", 3, "consecutive"),
        ]:
            with self.subTest(key=key):
                self.data["prompts"][1] = dict(b, **{key: value})
                self.reject(self.first, error)
        self.assertFalse(self.first.with_suffix("").exists())

    def test_check_refuses_drift_and_unlisted_files(self) -> None:
        self.run_cli(self.first)
        folder = self.first.with_suffix("")
        extra = folder / "notes.md"
        extra.write_text("private")
        self.reject(self.first, "file list", "--check", "--zip")
        extra.unlink()
        (folder / "001.md").write_text("manual edit")
        self.reject(self.first, "file changed", "--check", "--zip")
        self.assertFalse(self.first.with_suffix(".zip").exists())

    def test_check_refuses_changed_draft_and_missing_record(self) -> None:
        self.run_cli(self.first)
        original = self.data["changes"]
        self.data["changes"] = "Edited after the build."
        self.reject(self.first, "draft changed", "--check", "--zip")
        self.data["changes"] = original
        record = self.first.with_suffix(".record.json")
        record.write_text("[]")
        self.reject(self.first, "invalid build record", "--check", "--zip")
        record.unlink()
        self.reject(self.first, "missing or unsafe build record", "--check", "--zip")
        self.assertFalse(self.first.with_suffix(".zip").exists())

    def test_build_refuses_leftover_record_without_partial_output(self) -> None:
        record = self.first.with_suffix(".record.json")
        record.write_text("{}")
        self.reject(self.first, "already exists")
        self.assertEqual(record.read_text(), "{}")
        self.assertFalse(self.first.with_suffix("").exists())

    def test_unchanged_collection_exports_after_template_update(self) -> None:
        self.run_cli(self.first)
        folder = self.first.with_suffix("")
        before = {path.name: path.read_bytes() for path in folder.iterdir()}
        updated = self.root / "updated-plugin"
        for name in ("assets/prompt.md", "references/coordination.md"):
            (updated / name).parent.mkdir(parents=True)
            shutil.copy(SKILL / name, updated / name)
            with (updated / name).open("a") as handle:
                handle.write("\nReworded by a later release.\n")
        with patch.object(collection, "ROOT", updated):
            self.run_cli(self.first, "--check", "--zip")
        with ZipFile(self.first.with_suffix(".zip")) as archive:
            self.assertEqual({name: archive.read(name) for name in archive.namelist()}, before)

    def test_existing_archive_is_verified_without_overwrite(self) -> None:
        self.run_cli(self.first, "--zip")
        target = self.first.with_suffix(".zip")
        with ZipFile(target, "a") as archive:
            archive.writestr("extra", "unlisted")
        self.reject(self.first, "archive differs", "--check", "--zip")
        target.unlink()
        target.symlink_to(self.first)
        self.reject(self.first, "unsafe archive", "--check", "--zip")
